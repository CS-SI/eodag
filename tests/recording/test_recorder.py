"""Unit tests of de ``eodag.utils.recording`` (without pytest integration)."""

import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

import pytest
import yaml
from shapely import wkt

from eodag.utils.exceptions import NotAvailableError, RequestError, TimeOutError
from eodag.utils.recording import (
    DuplicateKeyError,
    EodagRecorder,
    EodagRecordingConfigError,
    EodagRecordingError,
    EodagRecordingWarning,
    NoMatchingRecordError,
)
from eodag.utils.recording.cassette import Cassette
from tests.recording import fake_provider as fake


def _symlinks_supported() -> bool:
    """False e.g. on Windows without Developer Mode."""
    with tempfile.TemporaryDirectory() as tmp:
        try:
            os.symlink(tmp, os.path.join(tmp, "link"), target_is_directory=True)
        except (OSError, NotImplementedError):
            return False
    return True


requires_symlinks = pytest.mark.skipif(
    not _symlinks_supported(), reason="symbolic links are not available"
)


@pytest.fixture(autouse=True)
def fake_provider(monkeypatch):
    monkeypatch.delenv("FAKE_FORBID", raising=False)
    fake.install(monkeypatch)


@pytest.fixture
def cassette(tmp_path):
    return tmp_path / "c.yaml"


@pytest.fixture
def gateway(tmp_path):
    return fake.make_gateway(tmp_path / "default_out")


def recorder(mode, cassette, tmp_path, **kw):
    return EodagRecorder(
        mode, kw.pop("cassettes", [cassette]), tmp_path / "archive", **kw
    )


def record(mode, cassette, tmp_path, fn, save=True, **kw):
    rec = recorder(mode, cassette, tmp_path, **kw)
    with rec.patched():
        out = fn()
    rec.finalize(save)
    return out


def replay(cassette, tmp_path, fn, mode="none", **kw):
    rec = recorder(mode, cassette, tmp_path, **kw)
    with rec.patched():
        return fn()


# ------------------------------------------------------------------ search --
def test_search_roundtrip(gateway, cassette, tmp_path):
    def call():
        return gateway.search(collection="C", start="2024-01-01", limit=2, count=True)

    real = record("all", cassette, tmp_path, call)
    assert len(fake.CALLS["search"]) == 1

    os.environ["FAKE_FORBID"] = "1"
    try:
        replayed = replay(cassette, tmp_path, call)
    finally:
        del os.environ["FAKE_FORBID"]

    assert len(replayed) == len(real) == 3
    assert replayed.number_matched == 6
    for a, b in zip(real, replayed, strict=False):
        assert a.properties["id"] == b.properties["id"]
        assert a.provider == b.provider == "fake_provider"
        assert a.collection == b.collection == "C"
        assert a.geometry.equals(b.geometry)
        assert b.search_intersection.equals(wkt.loads(fake.INTERSECTION))
        assert "eodag:download_link" not in b.properties
        assert b.properties["nested"] == a.properties["nested"]
        assert b.properties["datetime"] == "2024-01-01T00:00:00Z"


def test_search_strict_matching(gateway, cassette, tmp_path):
    record("all", cassette, tmp_path, lambda: gateway.search(collection="C", limit=2))
    # defaults not applied : page=1 explicit = other request
    with pytest.raises(NoMatchingRecordError) as err:
        replay(
            cassette, tmp_path, lambda: gateway.search(collection="C", limit=2, page=1)
        )
    msg = str(err.value)
    assert "page" in msg and "not in recording" in msg
    # modified parameter
    with pytest.raises(NoMatchingRecordError, match="limit"):
        replay(cassette, tmp_path, lambda: gateway.search(collection="C", limit=3))


def test_positional_equals_keyword(gateway, cassette, tmp_path):
    record("all", cassette, tmp_path, lambda: gateway.search(2, collection="C"))
    res = replay(cassette, tmp_path, lambda: gateway.search(page=2, collection="C"))
    assert res[0].properties["id"] == "C_p2_0"


def test_geometry_normalisation(gateway, cassette, tmp_path):
    from shapely.geometry import box

    record(
        "all",
        cassette,
        tmp_path,
        lambda: gateway.search(geom=box(0, 0, 1, 1), collection="C"),
    )
    replay(
        cassette, tmp_path, lambda: gateway.search(geom=box(0, 0, 1, 1), collection="C")
    )
    replay(
        cassette,
        tmp_path,
        lambda: gateway.search(geom=box(0, 0, 1, 1).wkt, collection="C"),
    )
    with pytest.raises(NoMatchingRecordError):
        replay(
            cassette,
            tmp_path,
            lambda: gateway.search(geom=box(0, 0, 2, 2), collection="C"),
        )


def test_pure_function_repeated_calls(gateway, cassette, tmp_path):
    def call():
        return gateway.search(collection="C")

    record("all", cassette, tmp_path, lambda: (call(), call()))
    assert len(fake.CALLS["search"]) == 2  # repeated real calls
    data = yaml.safe_load(cassette.read_text())
    assert len(data["search"]) == 1  # only one entry (the first wins)
    rec = recorder("none", cassette, tmp_path)
    with rec.patched():
        for _ in range(3):  # endless replay, stateless
            assert len(call()) == 3


def test_errors_in_result_recorded(gateway, cassette, tmp_path):
    record("all", cassette, tmp_path, lambda: gateway.search(collection="PARTIAL"))
    res = replay(cassette, tmp_path, lambda: gateway.search(collection="PARTIAL"))
    assert len(res.errors) == 1  # le TimeOutError n'est pas enregistré
    provider, exc = res.errors[0]
    assert provider == "other_provider" and type(exc) is RequestError
    assert "partial failure" in str(exc)


@pytest.mark.parametrize(
    "collection, exc_type", [("BOOM", RequestError), ("UNAVAILABLE", NotAvailableError)]
)
def test_raised_errors_recorded(gateway, cassette, tmp_path, collection, exc_type):
    def call():
        with pytest.raises(exc_type):
            gateway.search(collection=collection)

    record("all", cassette, tmp_path, call)
    os.environ["FAKE_FORBID"] = "1"
    try:
        replay(cassette, tmp_path, call)
    finally:
        del os.environ["FAKE_FORBID"]


def test_timeout_not_recorded(gateway, cassette, tmp_path):
    def call():
        with pytest.raises(TimeOutError):
            gateway.search(collection="TIMEOUT")

    record("all", cassette, tmp_path, call)
    assert not cassette.exists()  # rien à écrire


# -------------------------------------------------------------- search_all --
def test_search_all_single_entry(gateway, cassette, tmp_path):
    def call():
        return gateway.search_all(collection="C", start="2024-01-01")

    real = record("all", cassette, tmp_path, call)
    assert len(real) == 6
    data = yaml.safe_load(cassette.read_text())
    assert list(data) == [
        "version",
        "search_all",
    ]  # le search() interne n'est pas enregistré
    assert len(data["search_all"]) == 1

    os.environ["FAKE_FORBID"] = "1"
    try:
        replayed = replay(cassette, tmp_path, call)
    finally:
        del os.environ["FAKE_FORBID"]
    assert [p.properties["id"] for p in replayed] == [p.properties["id"] for p in real]
    assert replayed.number_matched == 6


# ---------------------------------------------------------------- download --
def _clean_windows_symlink_pathnames(pathname: str) -> str:
    """
    Workaround symlink pathname under windows.
    See: https://github.com/python/cpython/issues/87123
    """
    _PREFIX = "\\\\?\\"
    if pathname.startswith(_PREFIX):
        return pathname[len(_PREFIX) :]
    return pathname


def test_clean_windows_symlink_pathnames():
    """
    Workaround we cannot test the function from from its docstring with doctest :(
    """
    assert _clean_windows_symlink_pathnames("") == ""

    path = "D:\\a\\eodag\\eodag"
    assert _clean_windows_symlink_pathnames(path) == path

    winsympath = "\\\\?\\D:\\a\\eodag\\eodag"
    assert _clean_windows_symlink_pathnames(winsympath) == path


@requires_symlinks
def test_download_symlink_roundtrip(gateway, cassette, tmp_path):
    def flow():
        product = gateway.search(collection="C")[0]
        return gateway.download(product)

    virtual = record("all", cassette, tmp_path, flow)
    default_out = tmp_path / "default_out"
    assert virtual == str(default_out / "C_p1_0")
    assert (default_out / "C_p1_0").is_symlink()
    assert (
        tmp_path / "archive" / "C_p1_0" / "data.txt"
    ).read_text() == "content of C_p1_0"
    assert fake.CALLS["download"] == ["C_p1_0"]

    # replay on another system : other outpout directory
    other = fake.make_gateway(tmp_path / "other_out")
    os.environ["FAKE_FORBID"] = "1"
    try:
        path = replay(
            cassette, tmp_path, lambda: other.download(other.search(collection="C")[0])
        )
    finally:
        del os.environ["FAKE_FORBID"]
    assert path == str(tmp_path / "other_out" / "C_p1_0")
    assert (Path(path) / "data.txt").read_text() == "content of C_p1_0"
    assert Path(path).is_symlink()
    # not a string comparison: on Windows readlink() returns a "\\?\"-prefixed path
    assert os.path.samefile(os.readlink(path), tmp_path / "archive" / "C_p1_0")

    data = yaml.safe_load(cassette.read_text())
    assert data["download"] == [
        {
            "params": {"id": "C_p1_0", "provider": "fake_provider"},
            "result": {"path": "C_p1_0"},
        }
    ]


@requires_symlinks
def test_download_explicit_output_dir_and_existing_link(gateway, cassette, tmp_path):
    out = tmp_path / "explicit"

    def flow():
        return gateway.download(gateway.search(collection="C")[1], output_dir=str(out))

    path = record("all", cassette, tmp_path, flow)
    assert path == str(out / "C_p1_1") and Path(path).is_symlink()
    # 2nd replay: link already exists -> we suppose the product downloaded
    assert replay(cassette, tmp_path, flow) == path
    # broken link: we rebuild
    Path(path).unlink()
    os.symlink(tmp_path / "nowhere", path)
    assert (Path(replay(cassette, tmp_path, flow)) / "data.txt").exists()


@requires_symlinks
def test_download_missing_archive(gateway, cassette, tmp_path):
    def flow():
        return gateway.download(gateway.search(collection="C")[0])

    record("all", cassette, tmp_path, flow)
    import shutil

    shutil.rmtree(tmp_path / "archive" / "C_p1_0")
    with pytest.raises(EodagRecordingError, match="not found"):
        replay(cassette, tmp_path, flow)


def test_download_not_archived_is_not_recorded(gateway, cassette, tmp_path):
    from eodag.api.product import EOProduct

    product = EOProduct(
        "fake_provider",
        {"id": "LOCAL_1", "title": "x", "geometry": fake.POLY},
        collection="C",
    )
    with pytest.warns(EodagRecordingWarning, match="outside of the archive directory"):
        path = record("all", cassette, tmp_path, lambda: gateway.download(product))
    assert path == "/somewhere/else/local_file"
    assert not cassette.exists()


# ------------------------------------------------------------------- modes --
def test_mode_none_missing_cassette(gateway, cassette, tmp_path):
    with pytest.raises(NoMatchingRecordError, match="No 'search' entry"):
        replay(cassette, tmp_path, lambda: gateway.search(collection="C"))
    # no eodag call, a test doesn't fail
    replay(cassette, tmp_path, lambda: None)


def test_mode_once(gateway, cassette, tmp_path):
    def call():
        return gateway.search(collection="C")

    record("once", cassette, tmp_path, call)
    assert len(fake.CALLS["search"]) == 1 and cassette.exists()
    record("once", cassette, tmp_path, call)  # exist -> replay
    assert len(fake.CALLS["search"]) == 1
    with pytest.raises(NoMatchingRecordError):  # unknown -> error
        record("once", cassette, tmp_path, lambda: gateway.search(collection="D"))


def test_mode_all_rewrites(gateway, cassette, tmp_path):
    record("all", cassette, tmp_path, lambda: gateway.search(collection="A"))
    record("all", cassette, tmp_path, lambda: gateway.search(collection="B"))
    data = yaml.safe_load(cassette.read_text())
    assert [e["params"]["collection"] for e in data["search"]] == ["B"]


def test_mode_new_episodes_completes(gateway, cassette, tmp_path):
    record("all", cassette, tmp_path, lambda: gateway.search(collection="A"))
    n = len(fake.CALLS["search"])
    record(
        "new_episodes",
        cassette,
        tmp_path,
        lambda: (gateway.search(collection="A"), gateway.search(collection="B")),
    )
    assert len(fake.CALLS["search"]) == n + 1  # only B is real
    data = yaml.safe_load(cassette.read_text())
    assert sorted(e["params"]["collection"] for e in data["search"]) == ["A", "B"]


def test_no_write_when_test_failed(gateway, cassette, tmp_path):
    record(
        "all", cassette, tmp_path, lambda: gateway.search(collection="C"), save=False
    )
    assert not cassette.exists()


# --------------------------------------------------------- several cassettes --
def test_multiple_cassettes(gateway, tmp_path):
    a, b = tmp_path / "a.yaml", tmp_path / "b.yaml"
    record("all", a, tmp_path, lambda: gateway.search(collection="A"))
    record("all", b, tmp_path, lambda: gateway.search(collection="B"))
    n = len(fake.CALLS["search"])

    def both():
        return (gateway.search(collection="A"), gateway.search(collection="B"))

    replay(None, tmp_path, both, cassettes=[a, b])
    assert len(fake.CALLS["search"]) == n


def test_multiple_cassettes_write_to_required(tmp_path):
    a, b = tmp_path / "a.yaml", tmp_path / "b.yaml"
    for mode in ("all", "new_episodes", "once"):
        with pytest.raises(EodagRecordingConfigError, match="write_to"):
            EodagRecorder(mode, [a, b], tmp_path / "ar")
    EodagRecorder("none", [a, b], tmp_path / "ar")  # read only: OK
    with pytest.raises(EodagRecordingConfigError, match="shall be one of"):
        EodagRecorder("all", [a, b], tmp_path / "ar", write_to=tmp_path / "c.yaml")


def test_duplicate_key_between_cassettes(gateway, tmp_path):
    a, b = tmp_path / "a.yaml", tmp_path / "b.yaml"
    record("all", a, tmp_path, lambda: gateway.search(collection="A"))
    record("all", b, tmp_path, lambda: gateway.search(collection="A"))
    with pytest.raises(DuplicateKeyError):
        EodagRecorder("none", [a, b], tmp_path / "ar")


def test_all_ignores_other_cassettes_with_warning(gateway, tmp_path):
    a, b = tmp_path / "a.yaml", tmp_path / "b.yaml"
    record("all", a, tmp_path, lambda: gateway.search(collection="A"))
    with pytest.warns(EodagRecordingWarning, match="ignored in replay"):
        record(
            "all",
            b,
            tmp_path,
            lambda: gateway.search(collection="A"),
            cassettes=[a, b],
            write_to=b,
        )  # no DuplicateKeyError: a is ignored


def test_cassette_file_format(gateway, cassette, tmp_path):
    record(
        "all",
        cassette,
        tmp_path,
        lambda: gateway.search(collection="C", start="2024-01-01", count=True),
    )
    text = cassette.read_text()
    assert text.startswith("version: 1\n")
    assert "&id" not in text and "*id" not in text  # no YAML alias
    data = yaml.safe_load(text)
    entry = data["search"][0]
    assert entry["params"] == {"collection": "C", "start": "2024-01-01", "count": True}
    assert entry["result"]["products"][0]["geometry"] == fake.POLY
    assert Cassette.load(cassette).entries["search"]


def test_cannot_patch_twice(tmp_path, cassette):
    rec1, rec2 = (
        recorder("none", cassette, tmp_path),
        recorder("none", cassette, tmp_path),
    )
    with (
        rec1.patched(),
        pytest.raises(EodagRecordingError, match="already been patched"),
        rec2.patched(),
    ):
        pass


@requires_symlinks
def test_download_nested_path_portable(gateway, cassette, tmp_path):
    """The path stored in cassettes is ``/`` separated, on every OS."""
    from eodag.api.product import EOProduct

    product = EOProduct(
        "fake_provider",
        {"id": "NESTED_1", "title": "NESTED_1", "geometry": fake.POLY},
        collection="C",
    )
    virtual = record("all", cassette, tmp_path, lambda: gateway.download(product))
    default_out = tmp_path / "default_out"
    assert Path(virtual) == default_out / "NESTED_1" / "inner"
    assert (default_out / "NESTED_1").is_symlink()  # link on the first component only

    data = yaml.safe_load(cassette.read_text())
    assert data["download"][0]["result"]["path"] == "NESTED_1/inner"

    other = fake.make_gateway(tmp_path / "other_out")
    path = replay(cassette, tmp_path, lambda: other.download(product))
    assert Path(path) == tmp_path / "other_out" / "NESTED_1" / "inner"
    assert (Path(path) / "data.txt").read_text() == "content of NESTED_1"


def test_cassette_uses_lf_newlines(gateway, cassette, tmp_path):
    record("all", cassette, tmp_path, lambda: gateway.search(collection="C"))
    assert b"\r\n" not in cassette.read_bytes()


@requires_symlinks
def test_symlink_failure_is_explained(gateway, cassette, tmp_path, monkeypatch):
    def flow():
        return gateway.download(gateway.search(collection="C")[0])

    record("all", cassette, tmp_path, flow)

    def deny(*args, **kwargs):
        raise OSError("privilege not held")

    monkeypatch.setattr(os, "symlink", deny)
    other = fake.make_gateway(tmp_path / "other_out")
    with pytest.raises(EodagRecordingError, match="Cannot create symbolic link"):
        replay(
            cassette, tmp_path, lambda: other.download(other.search(collection="C")[0])
        )


def test_download_on_another_drive_is_not_recorded(
    gateway, cassette, tmp_path, monkeypatch
):
    """On Windows, ``os.path.relpath`` raises ValueError between two drives."""
    from eodag.api.product import EOProduct

    def other_drive(*args, **kwargs):
        raise ValueError("path is on mount 'C:', start on mount 'D:'")

    product = EOProduct(
        "fake_provider",
        {"id": "LOCAL_2", "title": "x", "geometry": fake.POLY},
        collection="C",
    )
    monkeypatch.setattr(os.path, "relpath", other_drive)
    with pytest.warns(EodagRecordingWarning, match="outside of the archive directory"):
        record("all", cassette, tmp_path, lambda: gateway.download(product))
    assert not cassette.exists()


# -------------------------------------------------------------- pagination --
@contextmanager
def real_calls_forbidden():
    """Any actual call to the fake provider fails: proves a replay is self-sufficient."""
    os.environ["FAKE_FORBID"] = "1"
    try:
        yield
    finally:
        del os.environ["FAKE_FORBID"]


def ids(result):
    return [p.properties["id"] for p in result]


def paged_flow_with_next(gateway, limit=2):
    """First page, then every other page through ``next_page()``."""
    first = gateway.search(collection="PAGED", limit=limit)
    pages = list(first.next_page())
    return first, pages


def page_loop(gateway, limit=2):
    """Same pages, requested one by one with the deprecated ``page`` parameter."""
    pages = [gateway.search(collection="PAGED", limit=limit)]
    page = 2
    while True:
        result = gateway.search(collection="PAGED", limit=limit, page=page)
        if not result:
            return pages
        pages.append(result)
        page += 1


def entries_by_page(cassette):
    data = yaml.safe_load(cassette.read_text())
    return {e["params"].get("page", 1): e for e in data["search"]}


def test_next_page_roundtrip(gateway, cassette, tmp_path):
    first, pages = record(
        "all", cassette, tmp_path, lambda: paged_flow_with_next(gateway)
    )
    assert [len(p) for p in pages] == [2, 1]
    assert len(first) == 5  # update=True accumulates
    assert len(fake.CALLS["search"]) == 1 and fake.CALLS["do_search"] == [2, 3]

    entries = entries_by_page(cassette)
    assert sorted(entries) == [1, 2, 3]
    assert entries[2]["params"] == {"collection": "PAGED", "limit": 2, "page": 2}
    # the iteration ended by itself: only the last page is flagged
    assert [n for n, e in entries.items() if e["result"].get("last_page")] == [3]

    with real_calls_forbidden():
        first2, pages2 = replay(
            cassette, tmp_path, lambda: paged_flow_with_next(gateway)
        )
    assert ids(first2) == ids(first)
    assert [ids(p) for p in pages2] == [ids(p) for p in pages]


def test_next_page_recorded_replayed_with_page_parameter(gateway, cassette, tmp_path):
    first, _ = record("all", cassette, tmp_path, lambda: paged_flow_with_next(gateway))

    with real_calls_forbidden():
        replayed = replay(cassette, tmp_path, lambda: page_loop(gateway))
    # page 4 was never requested at recording time: an empty page is synthesized
    assert [len(p) for p in replayed] == [2, 2, 1]
    assert sum((ids(p) for p in replayed), []) == ids(first)


def test_page_parameter_recorded_replayed_with_next_page(gateway, cassette, tmp_path):
    looped = record("all", cassette, tmp_path, lambda: page_loop(gateway))
    assert fake.CALLS["do_search"] == []  # no next_page() involved at recording time

    with real_calls_forbidden():
        first, pages = replay(cassette, tmp_path, lambda: paged_flow_with_next(gateway))
    assert ids(first) == sum((ids(p) for p in looped), [])
    assert [len(p) for p in pages] == [2, 1]  # stops on the recorded empty page 4


def test_next_page_without_update_and_chaining(gateway, cassette, tmp_path):
    def flow():
        first = gateway.search(collection="PAGED", limit=2)
        pages = first.next_page(update=False)
        second = next(pages)
        pages.close()  # stops early: nothing is flagged for this iteration
        rest = list(second.next_page())  # chained on a page, not on the first result
        return len(first), ids(second), [ids(p) for p in rest]

    recorded = record("all", cassette, tmp_path, flow)
    assert recorded[0] == 2  # the first result is left untouched
    assert recorded[2] == [["PAGED_p3_0"]]
    with real_calls_forbidden():
        assert replay(cassette, tmp_path, flow) == recorded


def test_next_page_abandoned_iteration_fails_loudly_in_replay(
    gateway, cassette, tmp_path
):
    def stop_after_one_page():
        first = gateway.search(collection="PAGED", limit=2)
        pages = first.next_page()
        next(pages)
        pages.close()
        return first

    record("all", cassette, tmp_path, stop_after_one_page)
    entries = entries_by_page(cassette)
    assert not any(e["result"].get("last_page") for e in entries.values())

    with real_calls_forbidden():
        replay(cassette, tmp_path, stop_after_one_page)  # same consumption: fine
        # consuming more cannot be silently truncated
        with pytest.raises(NoMatchingRecordError, match='"page": 3'):
            replay(cassette, tmp_path, lambda: paged_flow_with_next(gateway))


@pytest.mark.parametrize("limit, requested", [(10, []), (5, [2])])
def test_next_page_when_there_is_no_further_page(
    gateway, cassette, tmp_path, limit, requested
):
    """``limit=10``: no token. ``limit=5``: a token, but the next page is empty."""
    first, pages = record(
        "all", cassette, tmp_path, lambda: paged_flow_with_next(gateway, limit)
    )
    assert pages == [] and fake.CALLS["do_search"] == requested
    assert entries_by_page(cassette)[1]["result"]["last_page"] is True  # first flagged

    with real_calls_forbidden():
        first, pages = replay(
            cassette, tmp_path, lambda: paged_flow_with_next(gateway, limit)
        )
    assert pages == [] and len(first) == 5


def test_next_page_inside_search_all_is_not_recorded_separately(
    gateway, cassette, tmp_path
):
    def flow():
        return gateway.search_all(collection="PAGED", limit=2)

    result = record("all", cassette, tmp_path, flow)
    assert len(result) == 5
    assert list(yaml.safe_load(cassette.read_text())) == ["version", "search_all"]
    with real_calls_forbidden():
        assert ids(replay(cassette, tmp_path, flow)) == ids(result)


def test_new_episodes_continues_pagination_of_a_replayed_result(
    gateway, cassette, tmp_path
):
    record(
        "all", cassette, tmp_path, lambda: gateway.search(collection="PAGED", limit=2)
    )
    searches = len(fake.CALLS["search"])

    first, pages = record(
        "new_episodes", cassette, tmp_path, lambda: paged_flow_with_next(gateway)
    )
    assert [len(p) for p in pages] == [2, 1] and len(first) == 5
    # the first page is replayed, so the missing ones are requested with ``page=``
    assert len(fake.CALLS["search"]) == searches + 1
    assert fake.CALLS["do_search"] == [3]
    assert sorted(entries_by_page(cassette)) == [1, 2, 3]

    with real_calls_forbidden():
        first2, _ = replay(cassette, tmp_path, lambda: paged_flow_with_next(gateway))
    assert ids(first2) == ids(first)


def test_fetch_next_page_roundtrip(gateway, cassette, tmp_path):
    def flow():
        first = gateway.search(collection="PAGED", limit=2)
        second = first.fetch_next_page()
        third = second.fetch_next_page()
        end = third.fetch_next_page()  # short page: no token
        return ids(second), ids(third), end

    recorded = record("all", cassette, tmp_path, flow)
    assert recorded == (["PAGED_p2_0", "PAGED_p2_1"], ["PAGED_p3_0"], None)
    entries = entries_by_page(cassette)
    assert sorted(entries) == [1, 2, 3]
    assert entries[2]["params"] == {"collection": "PAGED", "limit": 2, "page": 2}
    assert [n for n, e in entries.items() if e["result"].get("last_page")] == [3]
    with real_calls_forbidden():
        assert replay(cassette, tmp_path, flow) == recorded


def test_fetch_next_page_single_call_records_one_page(gateway, cassette, tmp_path):
    record(
        "all",
        cassette,
        tmp_path,
        lambda: gateway.search(collection="PAGED", limit=2).fetch_next_page(),
    )
    entries = entries_by_page(cassette)
    assert sorted(entries) == [1, 2]
    assert not any(e["result"].get("last_page") for e in entries.values())


def test_fetch_next_page_missing_in_replay_fails(gateway, cassette, tmp_path):
    record(
        "all",
        cassette,
        tmp_path,
        lambda: gateway.search(collection="PAGED", limit=2).fetch_next_page(),
    )
    with (
        real_calls_forbidden(),
        pytest.raises(NoMatchingRecordError, match='"page": 3'),
    ):
        replay(
            cassette,
            tmp_path,
            lambda: gateway.search(collection="PAGED", limit=2)
            .fetch_next_page()
            .fetch_next_page(),
        )


def test_fetch_next_page_after_last_page_is_none(gateway, cassette, tmp_path):
    record("all", cassette, tmp_path, lambda: paged_flow_with_next(gateway))
    with real_calls_forbidden():
        end = replay(
            cassette,
            tmp_path,
            lambda: gateway.search(
                collection="PAGED", limit=2, page=3
            ).fetch_next_page(),
        )
    assert end is None


def test_fetch_next_page_error_leaves_state_untouched(
    gateway, cassette, tmp_path, monkeypatch
):
    """Recording only: in replay ``fetch_next_page()`` goes through the patched
    ``search(page=n)`` and never reaches ``_do_search()``, so no error is raised."""

    def boom(*args, **kwargs):
        raise RequestError("boom")

    def flow():
        first = gateway.search(collection="PAGED", limit=2)
        with monkeypatch.context() as m:
            m.setattr(type(gateway), "_do_search", boom)
            with pytest.raises(RequestError):
                first.fetch_next_page()
        # nothing was mutated: the same result can be used to retry
        assert first.next_page_token == "2" and len(first) == 2
        return ids(first.fetch_next_page())

    assert record("all", cassette, tmp_path, flow) == ["PAGED_p2_0", "PAGED_p2_1"]
    assert sorted(entries_by_page(cassette)) == [1, 2]  # the failure was not recorded


def test_fetch_next_page_unknown_token_fails(gateway, cassette, tmp_path):
    from eodag.api.search_result import SearchResult
    from eodag.utils.recording.recorder import _CTX_ATTR

    def flow():
        first = gateway.search(collection="PAGED", limit=2)
        copy = SearchResult(
            first.data,
            search_params=first.search_params,
            next_page_token="9",
            next_page_token_key="page",
        )
        copy._dag = gateway
        setattr(copy, _CTX_ATTR, getattr(first, _CTX_ATTR))
        with pytest.raises(EodagRecordingError, match="Unknown pagination state"):
            copy.fetch_next_page()

    record("all", cassette, tmp_path, flow)
    assert fake.CALLS["do_search"] == []  # failed before any real request
    assert sorted(entries_by_page(cassette)) == [1]


def test_fetch_next_page_without_token_in_new_episodes(gateway, cassette, tmp_path):
    """A replayed ``last_page`` result (token ``None``) is not an 'unknown state'."""
    record(
        "all", cassette, tmp_path, lambda: gateway.search(collection="PAGED", limit=10)
    )
    end = record(
        "new_episodes",
        cassette,
        tmp_path,
        lambda: gateway.search(collection="PAGED", limit=10).fetch_next_page(),
    )
    assert end is None


def test_only_fetch_next_page_is_patched(cassette, tmp_path):
    from eodag.api.search_result import SearchResult

    original_next = SearchResult.next_page
    original_fetch = SearchResult.fetch_next_page
    with recorder("none", cassette, tmp_path).patched():
        assert SearchResult.next_page is original_next
        assert SearchResult.fetch_next_page is not original_fetch
    assert SearchResult.fetch_next_page is original_fetch
