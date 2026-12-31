# -*- coding: utf-8 -*-
# Copyright 2025, CS GROUP - France, https://www.cs-soprasteria.com/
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

import functools
import hashlib
import json
import logging
import os
import shutil
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager
from typing import Any, Callable, Concatenate, Iterable, Iterator, ParamSpec, TypeVar

if os.name == "nt":  # pragma: no cover - exercised on Windows CI
    import msvcrt
else:  # pragma: no cover - exercised on POSIX CI
    import fcntl

logger = logging.getLogger("eodag.cache")

P = ParamSpec("P")
R = TypeVar("R")

_POLL_INTERVAL = 0.005
_MAX_POLL_INTERVAL = 0.02

_ACTIVE_TOKENS_LOCK = threading.Lock()
_ACTIVE_TOKENS: set[str] = set()

_LOCAL_LOCKS_LOCK = threading.Lock()
_LOCAL_LOCKS: dict[str, threading.RLock] = {}

_THREAD_LOCAL = threading.local()


def instance_cached_method(
    maxsize: int = 128,
) -> Callable[[Callable[Concatenate[Any, P], R]], Callable[Concatenate[Any, P], R]]:
    """
    Decorator to cache an instance method using functools.lru_cache on a per-instance basis.

    This decorator creates a separate LRU cache for each instance of the class,
    ensuring that cached results are not shared across instances.

    The cache stores up to `maxsize` entries (default 128), which matches the
    default cache size of functools.lru_cache. This default provides a good balance
    between memory consumption and cache hit rate for most use cases.

    :param maxsize: Maximum number of cached calls to store per instance.
                    Defaults to 128, consistent with functools.lru_cache.
    :return: Decorated method with per-instance caching enabled.
    """

    def decorator(
        method: Callable[Concatenate[Any, P], R],
    ) -> Callable[Concatenate[Any, P], R]:
        @functools.wraps(method)
        def wrapper(self: Any, *args: P.args, **kwargs: P.kwargs) -> R:
            cache_name = f"_cached_{method.__name__}"
            if not hasattr(self, cache_name):
                cached = functools.lru_cache(maxsize=maxsize)(
                    method.__get__(self, type(self))
                )
                setattr(self, cache_name, cached)

            cached_func = getattr(self, cache_name)
            before_hits = cached_func.cache_info().hits
            result = cached_func(*args, **kwargs)
            after_hits = cached_func.cache_info().hits

            if after_hits > before_hits:
                logger.debug(
                    f"Cache hit for {method.__qualname__} with args={args}, kwargs={kwargs}"
                )
            return result

        return wrapper

    return decorator


def _cache_lock_root() -> str:
    """Return the directory used to store internal cache coordination state."""
    root = os.environ.get("EODAG_CACHE_LOCK_DIR")
    if not root:
        root = os.path.join(tempfile.gettempdir(), "eodag-cache-locks")
    os.makedirs(root, exist_ok=True)
    return root


def _normalize_cache_key(key: str | os.PathLike[str]) -> str:
    """Return a stable canonical representation of a cache entry path."""
    path = os.fspath(key)
    if isinstance(path, bytes):  # pragma: no cover - defensive
        path = os.fsdecode(path)
    path = os.path.abspath(path)
    try:
        path = os.path.realpath(path)
    except OSError:  # pragma: no cover - defensive
        pass
    return os.path.normcase(path)


def _get_local_lock(path: str) -> threading.RLock:
    """Get or create the process-local lock associated with a lock file."""
    with _LOCAL_LOCKS_LOCK:
        lock = _LOCAL_LOCKS.get(path)
        if lock is None:
            lock = threading.RLock()
            _LOCAL_LOCKS[path] = lock
        return lock


class _FileLock:
    """Small cross-platform OS-level exclusive file lock helper.

    The lock is automatically released by the OS if its owner process exits
    unexpectedly, which makes stale lock recovery safe.
    """

    def __init__(
        self, path: str, *, blocking: bool = True, create: bool = True
    ) -> None:
        self.path = path
        self.blocking = blocking
        self.create = create
        self._fd: int | None = None

    def acquire(self) -> bool:
        """Acquire the lock, returning ``False`` only for non-blocking failures."""
        if self.create:
            parent = os.path.dirname(self.path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            flags = os.O_RDWR | os.O_CREAT
        else:
            flags = os.O_RDWR
        try:
            fd = os.open(self.path, flags, 0o600)
        except FileNotFoundError:
            return False
        try:
            if os.name == "nt":  # pragma: no cover - exercised on Windows CI
                try:
                    if os.fstat(fd).st_size == 0:
                        os.write(fd, b"\0")
                except OSError:
                    pass
                while True:
                    try:
                        os.lseek(fd, 0, os.SEEK_SET)
                        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                        break
                    except OSError:
                        if not self.blocking:
                            os.close(fd)
                            return False
                        time.sleep(_POLL_INTERVAL)
            else:
                lock_flags = fcntl.LOCK_EX
                if not self.blocking:
                    lock_flags |= fcntl.LOCK_NB
                try:
                    fcntl.flock(fd, lock_flags)
                except (BlockingIOError, OSError):
                    os.close(fd)
                    return False
            self._fd = fd
            return True
        except BaseException:
            try:
                os.close(fd)
            except OSError:  # pragma: no cover - defensive
                pass
            raise

    def release(self) -> None:
        """Release the lock and close its file descriptor."""
        fd, self._fd = self._fd, None
        if fd is None:
            return
        try:
            if os.name == "nt":  # pragma: no cover - exercised on Windows CI
                try:
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
            else:
                try:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                except OSError:  # pragma: no cover - defensive
                    pass
        finally:
            try:
                os.close(fd)
            except OSError:  # pragma: no cover - defensive
                pass

    def __enter__(self) -> _FileLock:
        self.acquire()
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.release()


class _Token:
    """A lock-backed liveness token held by a reader or a writer."""

    def __init__(self, tokens_dir: str) -> None:
        self.token = uuid.uuid4().hex
        self.pid = os.getpid()
        self.path = os.path.join(tokens_dir, f"{self.token}.lock")
        self._lock = _FileLock(self.path, blocking=True)
        self._lock.acquire()
        with _ACTIVE_TOKENS_LOCK:
            _ACTIVE_TOKENS.add(self.token)
        self._released = False

    def release(self) -> None:
        """Release this token, making the associated state entry stale."""
        if self._released:
            return
        self._released = True
        with _ACTIVE_TOKENS_LOCK:
            _ACTIVE_TOKENS.discard(self.token)
        self._lock.release()
        try:
            os.unlink(self.path)
        except OSError:
            pass


class _StateStore:
    """Cross-process coordination state for a single cache entry key."""

    def __init__(self, key: str) -> None:
        canonical = _normalize_cache_key(key)
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        self.key = canonical
        self.directory = os.path.join(_cache_lock_root(), digest[:2], digest)
        self.tokens_dir = os.path.join(self.directory, "tokens")
        self.gate_path = os.path.join(self.directory, "gate.lock")
        self.state_path = os.path.join(self.directory, "state.json")

    def _ensure_dirs(self) -> None:
        os.makedirs(self.tokens_dir, exist_ok=True)

    def _default_state(self) -> dict[str, Any]:
        return {"version": 1, "writer": None, "readers": [], "queue": []}

    def _load_locked(self) -> dict[str, Any]:
        try:
            with open(self.state_path, "r", encoding="utf-8") as fh:
                state = json.load(fh)
        except (FileNotFoundError, ValueError, OSError):
            return self._default_state()
        if not isinstance(state, dict):
            return self._default_state()
        state.setdefault("version", 1)
        state.setdefault("writer", None)
        if not isinstance(state.get("readers"), list):
            state["readers"] = []
        if not isinstance(state.get("queue"), list):
            state["queue"] = []
        return state

    def _write_locked(self, state: dict[str, Any]) -> None:
        tmp_path = f"{self.state_path}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as fh:
                json.dump(state, fh, separators=(",", ":"))
                fh.flush()
            if os.name == "nt":  # pragma: no cover - exercised on Windows CI
                os.replace(tmp_path, self.state_path)
            else:
                os.rename(tmp_path, self.state_path)
        except BaseException:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise

    def _token_alive(self, entry: Any) -> bool:
        if not isinstance(entry, dict):
            return False
        token = entry.get("token")
        if not isinstance(token, str) or not token:
            return False
        if entry.get("pid") == os.getpid():
            with _ACTIVE_TOKENS_LOCK:
                return token in _ACTIVE_TOKENS
        token_path = os.path.join(self.tokens_dir, f"{token}.lock")
        if not os.path.exists(token_path):
            return False
        probe = _FileLock(token_path, blocking=False, create=False)
        try:
            if probe.acquire():
                probe.release()
                try:
                    os.unlink(token_path)
                except OSError:
                    pass
                return False
            return True
        except OSError:
            return False

    def _cleanup_locked(self, state: dict[str, Any]) -> bool:
        changed = False
        writer = state.get("writer")
        if writer is not None and not self._token_alive(writer):
            state["writer"] = None
            changed = True
        readers = state.get("readers", [])
        live_readers = [r for r in readers if self._token_alive(r)]
        if len(live_readers) != len(readers):
            state["readers"] = live_readers
            changed = True
        queue = state.get("queue", [])
        live_queue = [w for w in queue if self._token_alive(w)]
        if len(live_queue) != len(queue):
            state["queue"] = live_queue
            changed = True
        return changed

    def mutate(self, callback: Callable[[dict[str, Any]], tuple[bool, R]]) -> R:
        """Run ``callback`` on the shared state while holding the gate lock."""
        self._ensure_dirs()
        local_lock = _get_local_lock(self.gate_path)
        with local_lock:
            lock = _FileLock(self.gate_path, blocking=True)
            lock.acquire()
            try:
                state = self._load_locked()
                dirty = self._cleanup_locked(state)
                callback_dirty, result = callback(state)
                if dirty or callback_dirty:
                    self._write_locked(state)
                return result
            finally:
                lock.release()


def _entry_for(token: _Token) -> dict[str, Any]:
    return {"token": token.token, "pid": token.pid}


def _next_sleep(current: float) -> float:
    return min(current * 1.25, _MAX_POLL_INTERVAL)


class _WriterSession:
    """One process/thread writer registration for a cache entry."""

    def __init__(self, key: str) -> None:
        self.key = _normalize_cache_key(key)
        self.store = _StateStore(self.key)
        self.store._ensure_dirs()
        self.token = _Token(self.store.tokens_dir)
        self._acquired = False
        self._released = False

    def acquire(self) -> None:
        if self._acquired:
            return
        entry = _entry_for(self.token)
        registered = False
        delay = _POLL_INTERVAL
        try:
            while True:

                def callback(state: dict[str, Any]) -> tuple[bool, bool]:
                    nonlocal registered
                    changed = False
                    if not registered:
                        state["queue"].append(entry)
                        registered = True
                        changed = True
                    if state.get("writer") is None:
                        queue = state["queue"]
                        if queue and queue[0].get("token") == self.token.token:
                            queue.pop(0)
                            state["writer"] = entry
                            return True, True
                    return changed, False

                if self.store.mutate(callback):
                    self._acquired = True
                    return
                time.sleep(delay)
                delay = _next_sleep(delay)
        except BaseException:
            self.release()
            raise

    def wait_for_readers(self) -> None:
        if self._released:
            return
        delay = _POLL_INTERVAL
        while True:

            def callback(state: dict[str, Any]) -> tuple[bool, bool]:
                return False, not state.get("readers")

            if self.store.mutate(callback):
                return
            time.sleep(delay)
            delay = _next_sleep(delay)

    def release(self) -> None:
        if self._released:
            return
        self._released = True
        self._acquired = False
        token = self.token.token
        try:

            def callback(state: dict[str, Any]) -> tuple[bool, None]:
                changed = False
                writer = state.get("writer")
                if isinstance(writer, dict) and writer.get("token") == token:
                    state["writer"] = None
                    changed = True
                queue = state.get("queue", [])
                live_queue = [w for w in queue if w.get("token") != token]
                if len(live_queue) != len(queue):
                    state["queue"] = live_queue
                    changed = True
                return changed, None

            self.store.mutate(callback)
        finally:
            self.token.release()


class _ReaderSession:
    """One process/thread reader registration for a cache entry."""

    def __init__(self, key: str) -> None:
        self.key = _normalize_cache_key(key)
        self.store = _StateStore(self.key)
        self.store._ensure_dirs()
        self.token = _Token(self.store.tokens_dir)
        self._acquired = False
        self._released = False

    def acquire(self) -> None:
        if self._acquired:
            return
        entry = _entry_for(self.token)
        delay = _POLL_INTERVAL
        try:
            while True:

                def callback(state: dict[str, Any]) -> tuple[bool, bool]:
                    if state.get("writer") is None and not state.get("queue"):
                        state["readers"].append(entry)
                        return True, True
                    return False, False

                if self.store.mutate(callback):
                    self._acquired = True
                    return
                time.sleep(delay)
                delay = _next_sleep(delay)
        except BaseException:
            self.release()
            raise

    def release(self) -> None:
        if self._released:
            return
        self._released = True
        self._acquired = False
        token = self.token.token
        try:

            def callback(state: dict[str, Any]) -> tuple[bool, None]:
                readers = state.get("readers", [])
                live_readers = [r for r in readers if r.get("token") != token]
                if len(live_readers) != len(readers):
                    state["readers"] = live_readers
                    return True, None
                return False, None

            self.store.mutate(callback)
        finally:
            self.token.release()


def _thread_holds() -> dict[str, Any]:
    held = getattr(_THREAD_LOCAL, "held", None)
    if held is None:
        held = {"writes": {}, "reads": {}}
        _THREAD_LOCAL.held = held
    return held


def _flatten_keys(
    paths: Iterable[str | os.PathLike[str] | Iterable[str | os.PathLike[str]]],
) -> list[str]:
    keys: list[str] = []
    seen: set[str] = set()
    for item in paths:
        if isinstance(item, (list, tuple, set, frozenset)):
            sub_items: Iterable[str | os.PathLike[str]] = item
        else:
            sub_items = [item]  # type: ignore[list-item]
        for sub_item in sub_items:
            normalized = _normalize_cache_key(sub_item)
            if normalized not in seen:
                seen.add(normalized)
                keys.append(normalized)
    return sorted(keys)


class CacheReadLock:
    """Reentrant, cross-process, writer-fair read lock over cache entries."""

    def __init__(self, *paths: Any) -> None:
        self._keys = _flatten_keys(paths)
        self._held: dict[str, tuple[_ReaderSession | None, str | None]] = {}
        self._closed = False

    def _acquire_key(self, key: str) -> tuple[_ReaderSession | None, str | None]:
        held = _thread_holds()
        writers = held["writes"]
        readers = held["reads"]
        if key in writers:
            # A thread owning the write lock may read its own entry freely.
            return None, "writer"
        holder = readers.get(key)
        if holder is not None:
            holder["refs"] += 1
            return holder["session"], None
        session = _ReaderSession(key)
        try:
            session.acquire()
        except BaseException:
            session.release()
            raise
        readers[key] = {"session": session, "refs": 1}
        return session, None

    def __enter__(self) -> CacheReadLock:
        if self._closed:
            raise RuntimeError("CacheReadLock cannot be re-entered after close")
        try:
            for key in self._keys:
                self._held[key] = self._acquire_key(key)
        except BaseException:
            self.close()
            raise
        return self

    def close(self) -> None:
        """Release the read lock and its underlying session(s)."""
        if self._closed:
            return
        self._closed = True
        held = _thread_holds()
        readers = held["reads"]
        for key, (session, borrowed) in reversed(list(self._held.items())):
            if borrowed == "writer":
                continue
            holder = readers.get(key)
            if holder is None:
                if session is not None:
                    session.release()
                continue
            holder["refs"] -= 1
            if holder["refs"] <= 0:
                readers.pop(key, None)
                holder["session"].release()
        self._held.clear()

    def release(self) -> None:
        """Release the read lock (alias for :meth:`close`)."""
        self.close()

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:  # pragma: no cover - defensive
            pass


class CacheWriteTransaction:
    """Writer-fair, cross-process write transaction over one or more cache entries."""

    def __init__(self, *paths: Any, wait_for_readers: bool = True) -> None:
        self._initial_keys = _flatten_keys(paths)
        self._keys: list[str] = []
        self._held: dict[str, bool] = {}
        self._wait_for_readers = wait_for_readers
        self._entered = False
        self._closed = False
        self._readers_drained = False

    def _acquire_key(self, key: str) -> bool:
        """Acquire writer ownership for key; return True when newly owned."""
        held = _thread_holds()
        writes = held["writes"]
        reads = held["reads"]
        holder = writes.get(key)
        if holder is not None:
            holder["refs"] += 1
            return False
        if key in reads:
            raise RuntimeError(
                "Cannot acquire a cache write lock while holding a read lock "
                "on the same entry in the same thread"
            )
        session = _WriterSession(key)
        try:
            session.acquire()
        except BaseException:
            session.release()
            raise
        writes[key] = {"session": session, "refs": 1}
        return True

    def add_keys(self, *paths: Any) -> None:
        """Register additional cache entry keys in this transaction."""
        if self._closed:
            raise RuntimeError("Cannot add keys to a closed cache transaction")
        added = False
        for key in _flatten_keys(paths):
            if key in self._held:
                continue
            owned = self._acquire_key(key)
            self._held[key] = owned
            self._keys.append(key)
            added = True
        if added:
            self._readers_drained = False
        if added and self._entered and self._wait_for_readers:
            self.wait_for_readers()

    def add_key(self, path: str | os.PathLike[str]) -> None:
        """Register an additional cache entry path in this transaction."""
        self.add_keys(path)

    def __enter__(self) -> CacheWriteTransaction:
        if self._closed:
            raise RuntimeError("CacheWriteTransaction cannot be re-entered after close")
        self._entered = True
        try:
            for key in self._initial_keys:
                if key in self._held:
                    continue
                owned = self._acquire_key(key)
                self._held[key] = owned
                self._keys.append(key)
            if self._wait_for_readers:
                self.wait_for_readers()
        except BaseException:
            self.close()
            raise
        return self

    def wait_for_readers(self) -> None:
        """Wait until all active readers of the transaction entries are done.

        New readers are already prevented from starting as soon as the writer
        owns the entries, so this method is idempotent once readers drained.
        """
        if self._closed or self._readers_drained:
            return
        held = _thread_holds()
        writes = held["writes"]
        for key in self._keys:
            holder = writes.get(key)
            if holder is not None:
                holder["session"].wait_for_readers()
        self._readers_drained = True

    def close(self) -> None:
        """Release the write transaction and its underlying session(s)."""
        if self._closed:
            return
        self._closed = True
        self._entered = False
        held = _thread_holds()
        writes = held["writes"]
        for key in reversed(self._keys):
            holder = writes.get(key)
            if holder is None:
                continue
            holder["refs"] -= 1
            if holder["refs"] <= 0:
                writes.pop(key, None)
                holder["session"].release()
        self._held.clear()
        self._keys.clear()

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:  # pragma: no cover - defensive
            pass


def cache_read_lock(
    *paths: str | os.PathLike[str] | Iterable[str | os.PathLike[str]],
) -> CacheReadLock:
    """Return a cross-process writer-fair read lock context manager.

    Concurrent readers are allowed and can run in parallel. If a writer is
    pending or active, new readers wait until the writer finishes.

    :param paths: Cache entry path(s) to protect for reading.
    :returns: A :class:`CacheReadLock` context manager.
    """
    return CacheReadLock(*paths)


def cache_write_lock(
    *paths: str | os.PathLike[str] | Iterable[str | os.PathLike[str]],
    wait_for_readers: bool = True,
) -> CacheWriteTransaction:
    """Return a cross-process writer-fair write transaction context manager.

    Writers targeting the same cache entry are serialized. As soon as a writer
    registers, new readers are queued behind it; existing readers may continue
    until :meth:`CacheWriteTransaction.wait_for_readers` is called.

    :param paths: Cache entry path(s) to protect for writing.
    :param wait_for_readers: Wait for current readers before entering the
                             context when ``True`` (default). Pass ``False``
                             to generate new data in a temporary file while
                             existing readers finish, then call
                             :meth:`CacheWriteTransaction.wait_for_readers`
                             before publishing the replacement.
    :returns: A :class:`CacheWriteTransaction` context manager.
    """
    return CacheWriteTransaction(*paths, wait_for_readers=wait_for_readers)


class AtomicFile:
    """Write a file through a unique temporary file then atomically replace it.

    The temporary file is always created in the destination directory so that
    :func:`os.replace` is atomic (same filesystem). It is removed on any
    failure, including ``BaseException`` such as ``KeyboardInterrupt``.
    """

    def __init__(
        self,
        target: str | os.PathLike[str],
        mode: str = "wb",
        *,
        encoding: str | None = None,
        before_replace: Callable[[], None] | None = None,
    ) -> None:
        self.target = os.fspath(target)
        if isinstance(self.target, bytes):  # pragma: no cover - defensive
            self.target = os.fsdecode(self.target)
        self.mode = mode
        self.encoding = encoding
        self.before_replace = before_replace
        self.temp_path: str | None = None
        self._fh: Any = None
        self._closed = False
        self._committed = False
        parent = os.path.dirname(os.path.abspath(self.target)) or "."
        os.makedirs(parent, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(prefix=".eodag-", suffix=".tmp", dir=parent)
        self.temp_path = temp_path
        try:
            self._fh = os.fdopen(fd, mode, encoding=encoding)
        except BaseException:
            os.close(fd)
            try:
                os.unlink(temp_path)
            except OSError:
                pass
            self.temp_path = None
            raise

    def write(self, data: Any) -> int:
        """Write data to the temporary file."""
        if self._fh is None or self._closed:
            raise ValueError("AtomicFile is closed")
        return self._fh.write(data)

    def writelines(self, lines: Any) -> None:
        """Write lines to the temporary file."""
        if self._fh is None or self._closed:
            raise ValueError("AtomicFile is closed")
        self._fh.writelines(lines)

    def flush(self) -> None:
        """Flush the temporary file."""
        if self._fh is not None and not self._closed:
            self._fh.flush()

    def close(self) -> None:
        """Close the temporary file without committing it."""
        if self._closed:
            return
        self._closed = True
        if self._fh is not None:
            try:
                self._fh.flush()
            finally:
                self._fh.close()
                self._fh = None

    def commit(self, before_replace: Callable[[], None] | None = None) -> None:
        """Close the temporary file and atomically move it to the target."""
        if self._committed:
            return
        self.close()
        callback = before_replace or self.before_replace
        try:
            if callback is not None:
                callback()
            if self.temp_path is None:
                raise ValueError("No temporary file to commit")
            os.replace(self.temp_path, self.target)
            self.temp_path = None
            self._committed = True
        except BaseException:
            self.abort()
            raise

    def abort(self) -> None:
        """Close and remove the temporary file if it was not committed."""
        if self._committed:
            return
        try:
            self.close()
        except Exception:  # pragma: no cover - defensive
            pass
        if self.temp_path is not None:
            try:
                os.unlink(self.temp_path)
            except OSError:
                pass
            self.temp_path = None

    def __enter__(self) -> Any:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if exc_type is not None:
            self.abort()
        else:
            self.commit()

    def __del__(self) -> None:
        try:
            self.abort()
        except Exception:  # pragma: no cover - defensive
            pass


@contextmanager
def atomic_open(
    target: str | os.PathLike[str],
    mode: str = "wb",
    *,
    encoding: str | None = None,
    before_replace: Callable[[], None] | None = None,
) -> Iterator[Any]:
    """Context manager yielding a file object written to a unique temp file.

    On successful exit the temporary file atomically replaces ``target``. On
    error or interruption the temporary file is removed and ``target`` is left
    untouched.

    :param target: Final destination path.
    :param mode: File open mode (binary or text write mode).
    :param encoding: Optional text encoding.
    :param before_replace: Optional callback invoked just before atomic
                           replacement (e.g. to wait for active readers).
    :yields: The writable temporary file handle.
    """
    af = AtomicFile(target, mode, encoding=encoding, before_replace=before_replace)
    try:
        yield af._fh
    except BaseException:
        af.abort()
        raise
    else:
        af.commit()


def atomic_write_bytes(target: str | os.PathLike[str], data: bytes) -> None:
    """Atomically write bytes to ``target`` via a unique temporary file."""
    with atomic_open(target, "wb") as fh:
        fh.write(data)


def atomic_write_text(
    target: str | os.PathLike[str],
    data: str,
    *,
    encoding: str = "utf-8",
    before_replace: Callable[[], None] | None = None,
) -> None:
    """Atomically write text to ``target`` via a unique temporary file."""
    with atomic_open(
        target, "w", encoding=encoding, before_replace=before_replace
    ) as fh:
        fh.write(data)


def make_external_temp_path(target: str | os.PathLike[str]) -> str:
    """Create and return a unique non-existing temporary path next to ``target``."""
    target_str = os.fspath(target)
    if isinstance(target_str, bytes):  # pragma: no cover - defensive
        target_str = os.fsdecode(target_str)
    parent = os.path.dirname(os.path.abspath(target_str)) or "."
    os.makedirs(parent, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(prefix=".eodag-", suffix=".tmp", dir=parent)
    os.close(fd)
    try:
        os.unlink(temp_path)
    except OSError:  # pragma: no cover - defensive
        pass
    return temp_path


@contextmanager
def atomic_external_temp_path(
    target: str | os.PathLike[str],
    *,
    before_replace: Callable[[], None] | None = None,
) -> Iterator[str]:
    """Yield a unique non-existing temporary path next to ``target``.

    This is useful for third-party downloaders that only accept a destination
    path and create the file themselves. On successful exit the produced file
    atomically replaces ``target``; on failure the temporary file is removed.

    :param target: Final destination path.
    :param before_replace: Optional callback invoked before atomic replacement.
    :yields: A unique temporary path in the target directory.
    """
    target_str = os.fspath(target)
    if isinstance(target_str, bytes):  # pragma: no cover - defensive
        target_str = os.fsdecode(target_str)
    temp_path = make_external_temp_path(target_str)
    try:
        yield temp_path
        if os.path.exists(temp_path):
            if before_replace is not None:
                before_replace()
            os.replace(temp_path, target_str)
    except BaseException:
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise


def atomic_replace_file(
    src: str | os.PathLike[str], dst: str | os.PathLike[str]
) -> None:
    """Atomically replace file ``dst`` with ``src`` using :func:`os.replace`."""
    dst_str = os.fspath(dst)
    parent = os.path.dirname(os.path.abspath(dst_str)) or "."
    os.makedirs(parent, exist_ok=True)
    os.replace(src, dst_str)


def atomic_replace_directory(
    src: str | os.PathLike[str], dst: str | os.PathLike[str]
) -> None:
    """Atomically replace destination path (file or directory) with ``src``.

    When ``dst`` does not exist ``os.replace`` is used directly. When ``dst``
    already exists it is first moved to a unique sibling backup, then ``src``
    atomically replaces it, and the backup is removed. On failure the backup is
    restored whenever possible.

    :param src: Staged file or directory path.
    :param dst: Final destination path.
    """
    src_path = os.fspath(src)
    dst_path = os.fspath(dst)
    parent = os.path.dirname(os.path.abspath(dst_path)) or "."
    os.makedirs(parent, exist_ok=True)
    if not os.path.lexists(dst_path):
        os.replace(src_path, dst_path)
        return
    backup_path = os.path.join(
        parent, f".{os.path.basename(dst_path)}.{uuid.uuid4().hex}.old"
    )
    os.replace(dst_path, backup_path)
    try:
        os.replace(src_path, dst_path)
    except BaseException:
        try:
            if not os.path.lexists(dst_path) and os.path.lexists(backup_path):
                os.replace(backup_path, dst_path)
        except OSError:  # pragma: no cover - defensive
            pass
        raise
    try:
        if os.path.isdir(backup_path) and not os.path.islink(backup_path):
            shutil.rmtree(backup_path, ignore_errors=True)
        else:
            os.unlink(backup_path)
    except OSError:  # pragma: no cover - defensive
        pass


__all__ = [
    "AtomicFile",
    "CacheReadLock",
    "CacheWriteTransaction",
    "atomic_external_temp_path",
    "atomic_open",
    "atomic_replace_directory",
    "atomic_replace_file",
    "atomic_write_bytes",
    "atomic_write_text",
    "cache_read_lock",
    "cache_write_lock",
    "instance_cached_method",
    "make_external_temp_path",
]
