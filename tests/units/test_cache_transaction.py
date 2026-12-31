# -*- coding: utf-8 -*-
# Copyright 2026, CS GROUP - France, https://www.csgroup.eu/
#
# This file is part of EODAG project
#     https://www.github.com/CS-SI/EODAG
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
from __future__ import annotations

import io
import multiprocessing
import os
import threading
import time
import zipfile
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Iterator
from unittest import mock
from urllib.parse import urlparse

import pytest

from eodag.api.product._product import EOProduct
from eodag.config import PluginConfig
from eodag.plugins.download.http import HTTPDownload
from eodag.utils import ProgressCallback, path_to_uri
from eodag.utils.cache import (
    AtomicFile,
    atomic_open,
    atomic_write_bytes,
    atomic_write_text,
    cache_read_lock,
    cache_write_lock,
)


def _make_plugin(output_dir: str, *, extract: bool = False) -> HTTPDownload:
    config = PluginConfig()
    config.output_dir = output_dir
    config.extract = extract
    config.delete_archive = True
    return HTTPDownload("test_provider", config)


def _make_product(
    title: str,
    *,
    product_id: str | None = None,
    collection: str = "test_collection",
    url: str = "",
    assets: dict[str, Any] | None = None,
) -> EOProduct:
    product = EOProduct(
        "test_provider",
        {
            "geometry": "POINT (0 0)",
            "title": title,
            "id": product_id or title,
        },
    )
    product.collection = collection
    product.location = product.remote_location = url
    if assets:
        product.assets.update(assets)
    return product


def _zip_bytes(name: str, content: bytes) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr(name, content)
    return buffer.getvalue()


def _leftover_temp_files(root: str | os.PathLike[str]) -> list[str]:
    leftovers: list[str] = []
    for path in Path(root).rglob("*"):
        if not path.is_file():
            continue
        if path.name.endswith(".tmp") or path.name.endswith("~"):
            leftovers.append(str(path))
    return leftovers


@contextmanager
def _http_server(
    payload: bytes,
    *,
    filename: str = "product.bin",
    chunk_size: int = 16 * 1024,
    chunk_delay: float = 0.0,
) -> Iterator[tuple[str, ThreadingHTTPServer]]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            if urlparse(self.path).path != "/download":
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            with self.server.lock:  # type: ignore[attr-defined]
                self.server.request_count += 1  # type: ignore[attr-defined]
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header(
                "Content-Disposition", f'attachment; filename="{filename}"'
            )
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                for offset in range(0, len(payload), chunk_size):
                    self.wfile.write(payload[offset : offset + chunk_size])
                    self.wfile.flush()
                    if chunk_delay:
                        time.sleep(chunk_delay)
            except (BrokenPipeError, ConnectionResetError):
                pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.lock = threading.Lock()  # type: ignore[attr-defined]
    server.request_count = 0  # type: ignore[attr-defined]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address[:2]
        yield f"http://{host}:{port}/download", server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


class _RaisingProgressCallback(ProgressCallback):
    def __init__(self, fail_at: int) -> None:
        super().__init__(disable=True)
        self.total_seen = 0
        self.fail_at = fail_at

    def __call__(self, increment: int, total: int | None = None) -> None:
        self.total_seen += increment
        if self.total_seen >= self.fail_at:
            raise KeyboardInterrupt("simulated interruption")
        super().__call__(increment, total=total)


def _mp_increment_worker(path: str, iterations: int) -> None:
    for _ in range(iterations):
        with cache_write_lock(path, wait_for_readers=False) as tx:
            tx.wait_for_readers()
            try:
                value = int(Path(path).read_text())
            except (FileNotFoundError, ValueError):
                value = 0
            time.sleep(0.005)
            atomic_write_text(path, str(value + 1))


def _mp_crashing_writer(path: str, ready_file: str) -> None:
    tx = cache_write_lock(path, wait_for_readers=False)
    tx.__enter__()
    Path(ready_file).write_text("ready")
    os._exit(0)


def _mp_reader_worker(path: str, acquired_file: str, release_file: str) -> None:
    with cache_read_lock(path):
        Path(acquired_file).write_text("acquired")
        while not Path(release_file).exists():
            time.sleep(0.01)


def _mp_download_worker(
    url: str,
    output_dir: str,
    title: str,
    start_event: Any,
    result_queue: Any,
) -> None:
    try:
        plugin = _make_plugin(output_dir, extract=False)
        product = _make_product(title, url=url)
        start_event.wait(timeout=30)
        result = plugin.download(product, output_dir=output_dir, extract=False)
        result_queue.put(("ok", result))
    except BaseException as exc:  # pragma: no cover - reported to parent
        result_queue.put(("error", repr(exc)))


def test_atomic_file_unique_temp_and_cleanup(tmp_path: Path) -> None:
    target = tmp_path / "product.bin"
    target.write_bytes(b"old")

    seen_temps: list[str] = []
    real_replace = os.replace

    def replacing(src: Any, dst: Any) -> None:
        src_str = os.fspath(src)
        dst_str = os.fspath(dst)
        seen_temps.append(src_str)
        assert os.path.dirname(os.path.abspath(src_str)) == os.path.dirname(
            os.path.abspath(dst_str)
        )
        assert src_str != dst_str
        real_replace(src, dst)

    with mock.patch("os.replace", side_effect=replacing):
        with atomic_open(target, "wb") as fh:
            fh.write(b"new-one")
        atomic_write_bytes(target, b"new-two")
        atomic_write_text(target, "text-content")

    assert target.read_bytes() == b"text-content"
    assert len(seen_temps) == 3
    assert len(set(seen_temps)) == 3
    assert not [p for p in seen_temps if os.path.exists(p)]
    assert _leftover_temp_files(tmp_path) == []

    # Failure and BaseException both preserve target and clean the temporary file
    for error in (RuntimeError("boom"), KeyboardInterrupt("stop")):
        with pytest.raises(type(error)):
            with atomic_open(target, "wb") as fh:
                fh.write(b"partial")
                raise error
        assert target.read_bytes() == b"text-content"
        assert _leftover_temp_files(tmp_path) == []

    # Closing an AtomicFile without committing cleans its temporary file
    af = AtomicFile(target, "wb")
    af.write(b"never-committed")
    af.close()
    af.abort()
    assert target.read_bytes() == b"text-content"
    assert _leftover_temp_files(tmp_path) == []


def test_http_download_atomic_replace_and_temp_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    product = _make_product("download_product", url="http://example.test/data")
    product.filename = "download_product.zip"
    payload = _zip_bytes("file.txt", b"payload")
    plugin = _make_plugin(str(tmp_path))

    def fake_stream(*args: Any, **kwargs: Any) -> Iterator[bytes]:
        yield payload[:20]
        yield payload[20:]

    monkeypatch.setattr(plugin, "_raw_stream_download", fake_stream)

    replace_calls: list[tuple[str, str]] = []
    real_replace = os.replace

    def spy_replace(src: Any, dst: Any) -> None:
        replace_calls.append((os.fspath(src), os.fspath(dst)))
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", spy_replace)
    output_path = plugin.download(product, output_dir=str(tmp_path), extract=False)
    assert output_path == str(tmp_path / "download_product.zip")
    assert Path(output_path).read_bytes() == payload

    record_dir = tmp_path / ".downloaded"
    records = list(record_dir.iterdir())
    assert len(records) == 1
    assert records[0].read_text() == "http://example.test/data"

    # Both product and record were published through unique temp files in their
    # destination directory.
    product_replace = [(src, dst) for src, dst in replace_calls if dst == output_path]
    record_replace = [
        (src, dst) for src, dst in replace_calls if dst == str(records[0])
    ]
    assert len(product_replace) == 1
    assert len(record_replace) == 1
    assert os.path.dirname(product_replace[0][0]) == str(tmp_path)
    assert os.path.dirname(record_replace[0][0]) == str(record_dir)
    assert product_replace[0][0] != output_path
    assert record_replace[0][0] != str(records[0])
    assert _leftover_temp_files(tmp_path) == []

    # A second download is served by the cache without replacing anything
    replace_calls.clear()
    cached = plugin.download(product, output_dir=str(tmp_path), extract=False)
    assert cached == output_path
    assert replace_calls == []

    # Simulate a failed regeneration: old cache stays intact and no temp remains
    records[0].unlink()
    failing_product = _make_product(
        "download_product", url="http://example.test/data-v2"
    )
    failing_product.filename = "download_product.zip"

    def failing_stream(*args: Any, **kwargs: Any) -> Iterator[bytes]:
        yield b"partial"
        raise RuntimeError("network failure")

    monkeypatch.setattr(plugin, "_raw_stream_download", failing_stream)
    with pytest.raises(RuntimeError, match="network failure"):
        plugin.download(failing_product, output_dir=str(tmp_path), extract=False)

    assert Path(output_path).read_bytes() == payload
    assert list(record_dir.iterdir()) == []
    assert _leftover_temp_files(tmp_path) == []


def test_http_download_keyboard_interrupt_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    product = _make_product("interrupted", url="http://example.test/data")
    product.filename = "interrupted.zip"
    payload = _zip_bytes("file.txt", b"payload")
    plugin = _make_plugin(str(tmp_path))

    def interrupted_stream(*args: Any, **kwargs: Any) -> Iterator[bytes]:
        yield payload[:10]
        raise KeyboardInterrupt("interrupted")

    monkeypatch.setattr(plugin, "_raw_stream_download", interrupted_stream)
    with pytest.raises(KeyboardInterrupt):
        plugin.download(product, output_dir=str(tmp_path), extract=False)

    assert not (tmp_path / "interrupted.zip").exists()
    assert _leftover_temp_files(tmp_path) == []
    assert list((tmp_path / ".downloaded").iterdir()) == []


def test_http_assets_unique_temp_atomic_and_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    product = _make_product(
        "asset_product",
        url="http://assets.test/product",
        assets={
            "one": {"href": "http://assets.test/one"},
            "two": {"href": "http://assets.test/two"},
        },
    )
    plugin = _make_plugin(str(tmp_path))

    class FakeResponse:
        def __init__(self, name: str, content: bytes) -> None:
            self.name = name
            self.content = content
            self.status_code = 200
            self.headers = {
                "Content-Disposition": f'attachment; filename="{name}"',
                "Content-Length": str(len(content)),
            }

        def raise_for_status(self) -> None:
            return None

        def iter_content(self, chunk_size: int = 1) -> Iterator[bytes]:
            for offset in range(0, len(self.content), 4):
                yield self.content[offset : offset + 4]

        def __enter__(self) -> FakeResponse:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

    def fake_head(url: str, **kwargs: Any) -> Any:
        response = mock.Mock()
        response.headers = {"Content-Disposition": "", "Content-Length": "8"}
        response.raise_for_status.return_value = None
        return response

    def fake_get(url: str, **kwargs: Any) -> FakeResponse:
        if url.endswith("/one"):
            return FakeResponse("one.txt", b"11111111")
        return FakeResponse("two.txt", b"22222222")

    monkeypatch.setattr("eodag.plugins.download.http.requests.head", fake_head)
    monkeypatch.setattr("eodag.plugins.download.http.requests.get", fake_get)

    replace_calls: list[tuple[str, str]] = []
    real_replace = os.replace

    def spy_replace(src: Any, dst: Any) -> None:
        replace_calls.append((os.fspath(src), os.fspath(dst)))
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", spy_replace)

    result = plugin.download(product, output_dir=str(tmp_path), extract=False)
    assert result == str(tmp_path / "asset_product")
    assert Path(result, "one.txt").read_bytes() == b"11111111"
    assert Path(result, "two.txt").read_bytes() == b"22222222"

    asset_dests = {str(Path(result, "one.txt")), str(Path(result, "two.txt"))}
    asset_replaces = [(src, dst) for src, dst in replace_calls if dst in asset_dests]
    assert {dst for _, dst in asset_replaces} == asset_dests
    for src, dst in asset_replaces:
        assert src != dst
        assert os.path.dirname(src) == os.path.dirname(dst)
    record = list((tmp_path / ".downloaded").iterdir())[0]
    assert record.read_text() == "http://assets.test/product"
    assert any(dst == str(record) for _, dst in replace_calls)
    assert _leftover_temp_files(tmp_path) == []

    # Interrupt during download: temp files are removed, previous cache intact
    record.unlink()
    product.location = product.remote_location
    monkeypatch.setattr(plugin, "_get_asset_sizes", lambda *a, **k: 16)
    with mock.patch.object(
        ProgressCallback, "__call__", side_effect=KeyboardInterrupt("interrupted")
    ):
        with pytest.raises(KeyboardInterrupt):
            plugin.download(product, output_dir=str(tmp_path), extract=False)
    assert Path(result, "one.txt").read_bytes() == b"11111111"
    assert Path(result, "two.txt").read_bytes() == b"22222222"
    assert _leftover_temp_files(tmp_path) == []


def test_cache_local_file_stream_blocks_replacement_until_read_done(
    tmp_path: Path,
) -> None:
    plugin = _make_plugin(str(tmp_path))
    cached_file = tmp_path / "cached.bin"
    old_content = b"old-content-" * 20000
    new_content = b"new-content-" * 20000
    cached_file.write_bytes(old_content)
    product = _make_product("cached_product", url=path_to_uri(str(cached_file)))
    product.location = path_to_uri(str(cached_file))
    product.filename = "cached.bin"

    response = plugin.stream_download(product, byte_range=(None, None))
    iterator = iter(response.content)
    first_chunk = next(iterator)
    assert first_chunk

    writer_entered = threading.Event()
    writer_waiting = threading.Event()
    writer_done = threading.Event()
    written = threading.Event()

    def writer() -> None:
        with cache_write_lock(cached_file, wait_for_readers=False) as tx:
            writer_entered.set()
            tx.wait_for_readers()
            writer_waiting.set()
            atomic_write_bytes(cached_file, new_content)
            writer_done.set()

    thread = threading.Thread(target=writer, daemon=True)
    thread.start()
    assert writer_entered.wait(timeout=5)
    time.sleep(0.05)
    # Active reader holds the lock, writer cannot replace yet
    assert not writer_waiting.is_set()
    assert not writer_done.is_set()

    # A new reader must wait behind the pending writer
    new_reader_acquired = threading.Event()

    def new_reader() -> None:
        with cache_read_lock(cached_file):
            new_reader_acquired.set()
            written.set()

    reader_thread = threading.Thread(target=new_reader, daemon=True)
    reader_thread.start()
    time.sleep(0.05)
    assert not new_reader_acquired.is_set()

    # Finish old read: writer replaces, then queued reader runs
    remainder = b"".join(iterator)
    assert first_chunk + remainder == old_content
    assert writer_done.wait(timeout=5)
    assert new_reader_acquired.wait(timeout=5)
    reader_thread.join(timeout=5)
    assert written.is_set()
    assert cached_file.read_bytes() == new_content
    assert _leftover_temp_files(tmp_path) == []


def test_cached_stream_and_download_regeneration_coordinate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = _make_plugin(str(tmp_path), extract=False)
    old_payload = _zip_bytes("old.txt", b"old-" * 50000)
    new_payload = _zip_bytes("new.txt", b"new-" * 50000)

    old_product = _make_product("regenerated_product", url="http://example.test/old")
    old_product.filename = "regenerated_product.zip"
    monkeypatch.setattr(
        plugin, "_raw_stream_download", lambda *a, **k: iter([old_payload])
    )
    old_path = plugin.download(old_product, output_dir=str(tmp_path), extract=False)
    assert Path(old_path).read_bytes() == old_payload

    # Open a local cached stream and keep it active
    stream_product = _make_product("regenerated_product", url="http://example.test/old")
    stream_product.location = path_to_uri(old_path)
    stream_product.filename = "regenerated_product.zip"
    response = plugin.stream_download(stream_product)
    iterator = iter(response.content)
    first_chunk = next(iterator)
    assert old_payload.startswith(first_chunk)

    writer_generating = threading.Event()
    writer_done = threading.Event()
    writer_errors: list[BaseException] = []

    def new_stream(*args: Any, **kwargs: Any) -> Iterator[bytes]:
        writer_generating.set()
        yield new_payload[:100]
        yield new_payload[100:]

    monkeypatch.setattr(plugin, "_raw_stream_download", new_stream)
    for record in (tmp_path / ".downloaded").iterdir():
        record.unlink()

    def regenerate() -> None:
        try:
            new_product = _make_product(
                "regenerated_product", url="http://example.test/new"
            )
            new_product.filename = "regenerated_product.zip"
            plugin.download(new_product, output_dir=str(tmp_path), extract=False)
        except BaseException as exc:  # pragma: no cover - reported below
            writer_errors.append(exc)
        finally:
            writer_done.set()

    thread = threading.Thread(target=regenerate, daemon=True)
    thread.start()
    assert writer_generating.wait(timeout=5)
    time.sleep(0.1)
    # The new download generated its temp while the old reader was active, but
    # did not replace the shared file yet.
    assert not writer_done.is_set()
    assert Path(old_path).read_bytes() == old_payload

    old_data = first_chunk + b"".join(iterator)
    assert old_data == old_payload
    assert writer_done.wait(timeout=10)
    thread.join(timeout=5)
    assert writer_errors == []
    assert Path(old_path).read_bytes() == new_payload

    # New readers see the new cache content
    fresh_response = plugin.stream_download(stream_product)
    assert b"".join(fresh_response.content) == new_payload
    assert _leftover_temp_files(tmp_path) == []


def test_cache_parallel_readers_and_serialized_writers(tmp_path: Path) -> None:
    target = tmp_path / "counter.txt"
    target.write_text("0")

    # Two readers can run concurrently
    reader_states = [threading.Event(), threading.Event()]
    reader_releases = [threading.Event(), threading.Event()]

    def reader(index: int) -> None:
        with cache_read_lock(target):
            reader_states[index].set()
            reader_releases[index].wait(timeout=5)

    reader_threads = [
        threading.Thread(target=reader, args=(i,), daemon=True) for i in range(2)
    ]
    for thread in reader_threads:
        thread.start()
    assert all(state.wait(timeout=5) for state in reader_states)
    for release in reader_releases:
        release.set()
    for thread in reader_threads:
        thread.join(timeout=5)

    # Multiple writers are serialized without lost updates
    def increment_writer() -> None:
        for _ in range(5):
            with cache_write_lock(target, wait_for_readers=False) as tx:
                tx.wait_for_readers()
                value = int(target.read_text())
                time.sleep(0.002)
                atomic_write_text(target, str(value + 1))

    writer_threads = [
        threading.Thread(target=increment_writer, daemon=True) for _ in range(4)
    ]
    for thread in writer_threads:
        thread.start()
    for thread in writer_threads:
        thread.join(timeout=15)
        assert not thread.is_alive()
    assert target.read_text() == "20"
    assert _leftover_temp_files(tmp_path) == []


def test_cache_read_lock_is_writer_fair(tmp_path: Path) -> None:
    target = tmp_path / "fair.txt"
    target.write_text("old")
    events = {
        "reader1_acquired": threading.Event(),
        "reader1_release": threading.Event(),
        "writer_entered": threading.Event(),
        "writer_proceed": threading.Event(),
        "writer_done": threading.Event(),
        "reader2_acquired": threading.Event(),
    }

    def reader1() -> None:
        with cache_read_lock(target):
            events["reader1_acquired"].set()
            events["reader1_release"].wait(timeout=10)

    def writer() -> None:
        with cache_write_lock(target, wait_for_readers=False) as tx:
            events["writer_entered"].set()
            events["writer_proceed"].wait(timeout=10)
            tx.wait_for_readers()
            atomic_write_text(target, "new")
        events["writer_done"].set()

    def reader2() -> None:
        with cache_read_lock(target):
            events["reader2_acquired"].set()

    t1 = threading.Thread(target=reader1, daemon=True)
    t1.start()
    assert events["reader1_acquired"].wait(timeout=5)
    tw = threading.Thread(target=writer, daemon=True)
    tw.start()
    assert events["writer_entered"].wait(timeout=5)
    t2 = threading.Thread(target=reader2, daemon=True)
    t2.start()
    time.sleep(0.05)
    # Writer pending prevents new readers from cutting in
    assert not events["reader2_acquired"].is_set()
    events["writer_proceed"].set()
    time.sleep(0.05)
    # Writer waits for the active reader before replacing
    assert not events["writer_done"].is_set()
    events["reader1_release"].set()
    assert events["writer_done"].wait(timeout=5)
    assert events["reader2_acquired"].wait(timeout=5)
    t1.join(timeout=5)
    tw.join(timeout=5)
    t2.join(timeout=5)
    assert target.read_text() == "new"


def test_cache_multiprocess_writers_and_stale_lock(tmp_path: Path) -> None:
    ctx = multiprocessing.get_context("spawn")
    target = tmp_path / "shared.txt"
    target.write_text("0")

    processes = [
        ctx.Process(target=_mp_increment_worker, args=(str(target), 5))
        for _ in range(3)
    ]
    for process in processes:
        process.start()
    for process in processes:
        process.join(timeout=30)
        assert process.exitcode == 0
    assert target.read_text() == "15"
    assert _leftover_temp_files(tmp_path) == []

    # A process crashing while holding the writer lock must not deadlock others
    stale_target = tmp_path / "stale.txt"
    ready_file = tmp_path / "ready"
    crashed = ctx.Process(
        target=_mp_crashing_writer, args=(str(stale_target), str(ready_file))
    )
    crashed.start()
    deadline = time.time() + 10
    while not ready_file.exists() and time.time() < deadline:
        time.sleep(0.01)
    assert ready_file.exists()
    crashed.join(timeout=10)
    assert crashed.exitcode == 0
    started = time.time()
    with cache_write_lock(stale_target, wait_for_readers=True):
        atomic_write_text(stale_target, "recovered")
    assert time.time() - started < 5
    assert stale_target.read_text() == "recovered"


def test_cache_multiprocess_reader_blocks_writer(tmp_path: Path) -> None:
    ctx = multiprocessing.get_context("spawn")
    target = tmp_path / "cross-process.txt"
    target.write_text("old")
    acquired_file = tmp_path / "acquired"
    release_file = tmp_path / "release"
    reader = ctx.Process(
        target=_mp_reader_worker,
        args=(str(target), str(acquired_file), str(release_file)),
    )
    reader.start()
    deadline = time.time() + 10
    while not acquired_file.exists() and time.time() < deadline:
        time.sleep(0.01)
    assert acquired_file.exists()

    writer_entered = threading.Event()
    writer_done = threading.Event()

    def writer() -> None:
        with cache_write_lock(target, wait_for_readers=False) as tx:
            writer_entered.set()
            tx.wait_for_readers()
            atomic_write_text(target, "new")
        writer_done.set()

    writer_thread = threading.Thread(target=writer, daemon=True)
    writer_thread.start()
    assert writer_entered.wait(timeout=5)
    time.sleep(0.15)
    assert not writer_done.is_set()
    release_file.write_text("go")
    reader.join(timeout=10)
    assert reader.exitcode == 0
    assert writer_done.wait(timeout=10)
    writer_thread.join(timeout=5)
    assert target.read_text() == "new"


@pytest.mark.enable_socket
def test_local_http_server_concurrent_download_and_stream(tmp_path: Path) -> None:
    payload = b"concurrent-content-" * 10000
    with _http_server(payload, filename="shared_product.bin", chunk_delay=0.002) as (
        url,
        server,
    ):
        plugin = _make_plugin(str(tmp_path), extract=False)
        results: list[str] = []
        errors: list[BaseException] = []
        lock = threading.Lock()

        def download_worker() -> None:
            try:
                product = _make_product("concurrent_download", url=url)
                path = plugin.download(product, output_dir=str(tmp_path), extract=False)
                with lock:
                    results.append(path)
            except BaseException as exc:  # pragma: no cover - reported below
                with lock:
                    errors.append(exc)

        def stream_worker() -> None:
            try:
                product = _make_product("concurrent_stream", url=url)
                response = plugin.stream_download(product)
                data = b"".join(response.content)
                assert data == payload
            except BaseException as exc:  # pragma: no cover - reported below
                with lock:
                    errors.append(exc)

        threads = [
            threading.Thread(target=download_worker, daemon=True) for _ in range(3)
        ] + [threading.Thread(target=stream_worker, daemon=True) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)
            assert not thread.is_alive()
        assert errors == []
        assert len(results) == 3
        assert len(set(results)) == 1
        assert server.request_count >= 1
        assert _leftover_temp_files(tmp_path) == []
        product_dir = Path(results[0])
        assert product_dir.is_dir()
        downloaded_files = [p for p in product_dir.iterdir() if p.is_file()]
        assert len(downloaded_files) == 1
        assert downloaded_files[0].read_bytes() == payload
        records = list((tmp_path / ".downloaded").iterdir())
        assert len(records) == 1
        assert records[0].read_text() == url


@pytest.mark.enable_socket
def test_multiprocess_download_coalesces_on_local_server(tmp_path: Path) -> None:
    payload = _zip_bytes("data.txt", b"multi-process-content")
    with _http_server(payload, filename="multiprocess.zip") as (url, server):
        ctx = multiprocessing.get_context("spawn")
        start_event = ctx.Event()
        result_queue = ctx.Queue()
        processes = [
            ctx.Process(
                target=_mp_download_worker,
                args=(
                    url,
                    str(tmp_path),
                    "multiprocess_product",
                    start_event,
                    result_queue,
                ),
            )
            for _ in range(3)
        ]
        for process in processes:
            process.start()
        start_event.set()
        results = [result_queue.get(timeout=30) for _ in processes]
        for process in processes:
            process.join(timeout=30)
            assert process.exitcode == 0
        assert all(status == "ok" for status, _ in results), results
        paths = [path for _, path in results]
        assert len(set(paths)) == 1
        output_path = Path(paths[0])
        assert output_path.read_bytes() == payload
        records = list((tmp_path / ".downloaded").iterdir())
        assert len(records) == 1
        assert records[0].read_text() == url
        # Concurrent downloads of the same cache entry coalesce into one update
        assert server.request_count == 1
        assert _leftover_temp_files(tmp_path) == []
