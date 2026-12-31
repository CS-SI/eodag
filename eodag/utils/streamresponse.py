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

import os
import signal
import threading
import weakref
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from typing import TYPE_CHECKING, ClassVar, Iterable, Iterator, Mapping

if TYPE_CHECKING:
    from types import FrameType

    from requests.structures import CaseInsensitiveDict


def _new_case_insensitive_dict(headers: Mapping[str, str] | None = None):
    """Create headers mapping with a local import to avoid import-time overhead."""
    from requests.structures import CaseInsensitiveDict

    return CaseInsensitiveDict(headers) if headers else CaseInsensitiveDict()


class StreamResponseContent(Iterable[bytes]):
    """
    ByteIO minimal compatibility, used by boto3.upload_fileobj that's
    usually expect BytesIO object, not Iterable[bytes]
    """

    __signal_handlers: ClassVar[dict[int, Callable[[int, FrameType | None], None]]] = {}
    __instances: list["weakref.ReferenceType[StreamResponseContent]"] = []

    @staticmethod
    def install_signal_handlers() -> bool:
        """Register SIGINT/SIGTERM handlers that interrupt any live stream.

        This must be called explicitly from the main thread (typically during a
        server's startup) because :func:`signal.signal` only works there. It is
        a no-op if the handlers are still installed or if it is called outside
        of the main thread. Existing handlers are called after stream interruption
        so server shutdown and default signal behavior are preserved. Call this
        after the server registers its handlers, including on subsequent startups.

        :returns: ``True`` if any handler was installed, ``False`` otherwise.
        """
        if threading.current_thread() is not threading.main_thread():
            return False

        installed = False
        for sig in (signal.SIGINT, signal.SIGTERM):
            previous_handler = signal.getsignal(sig)
            if (
                sig in StreamResponseContent.__signal_handlers
                and previous_handler is StreamResponseContent.__signal_handlers[sig]
            ):
                continue
            handler = partial(StreamResponseContent.__handle_signal, previous_handler)
            signal.signal(sig, handler)
            StreamResponseContent.__signal_handlers[sig] = handler
            installed = True
        return installed

    @staticmethod
    def __handle_signal(
        previous_handler: Callable[[int, FrameType | None], object] | int | None,
        sig: int,
        frame: FrameType | None,
    ) -> None:
        streams, StreamResponseContent.__instances = (
            StreamResponseContent.__instances,
            [],
        )
        try:
            for stream_ref in streams:
                stream = (
                    stream_ref()
                    if isinstance(stream_ref, weakref.ReferenceType)
                    else stream_ref
                )
                if stream is not None:
                    stream.interrupt()
        finally:
            # A failed interruption must not prevent the server from shutting down.
            if callable(previous_handler):
                previous_handler(sig, frame)
            elif previous_handler is None or previous_handler == signal.SIG_DFL:
                signal.signal(sig, signal.SIG_DFL)
                os.kill(os.getpid(), sig)

    def __init__(self, content: Iterable[bytes] | bytes):
        self.buffer: bytes = b""
        self.interrupted: bool = False
        self._closed: bool = False
        StreamResponseContent.__instances.append(weakref.ref(self))
        if isinstance(content, bytes):
            content = [content]
        self.iterator: Iterator[bytes] = iter(content)

    def __iter__(self) -> Iterator[bytes]:
        if self.interrupted:
            raise InterruptedError()
        try:
            for chunk in self.iterator:
                if self.interrupted:
                    raise InterruptedError()
                yield chunk
        finally:
            self.close()

    def close(self) -> None:
        """Close the underlying iterator and release its resources."""
        if self._closed:
            return
        self._closed = True
        close_method = getattr(self.iterator, "close", None)
        if callable(close_method):
            try:
                close_method()
            except Exception:  # pragma: no cover - defensive
                pass
        try:
            StreamResponseContent.__instances = [
                ref
                for ref in StreamResponseContent.__instances
                if ref() is not None and ref() is not self
            ]
        except Exception:  # pragma: no cover - defensive
            pass

    def interrupt(self):
        if not self.interrupted:
            self.interrupted = True
            self.close()

    def read(self, size=-1) -> bytes:
        # Fill the buffer with enough bytes to fulfil the request.
        while not self.interrupted and (size < 0 or len(self.buffer) < size):
            try:
                chunk = next(self.iterator)
                self.buffer = self.buffer + chunk
            except StopIteration:
                self.close()
                break

        if self.interrupted:
            raise InterruptedError()

        result: bytes = b""
        if size < 0:
            result, self.buffer = self.buffer, b""
        else:
            result, self.buffer = self.buffer[:size], self.buffer[size:]

        return result

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:  # pragma: no cover - defensive
            pass


@dataclass
class StreamResponse:
    """Represents a streaming response"""

    content: StreamResponseContent
    _filename: str | None = field(default=None, repr=False, init=False)
    _size: int | None = field(default=None, repr=False, init=False)
    headers: CaseInsensitiveDict[str] = field(
        default_factory=_new_case_insensitive_dict
    )
    media_type: str | None = None
    status_code: int | None = None
    arcname: str | None = None

    def __init__(
        self,
        content: Iterable[bytes] | bytes,
        filename: str | None = None,
        size: int | None = None,
        headers: Mapping[str, str] | None = None,
        media_type: str | None = None,
        status_code: int | None = None,
        arcname: str | None = None,
    ):
        self.content = StreamResponseContent(content)
        self.headers = _new_case_insensitive_dict(headers)
        self.media_type = media_type
        self.status_code = status_code
        self.arcname = arcname
        # use property setters to update headers
        self.filename = filename
        self.size = size

    # filename handling
    @property
    def filename(self) -> str | None:
        """Get the filename for the streaming response.

        :returns: The filename, or None if not set
        """
        return self._filename

    @filename.setter
    def filename(self, value: str | None) -> None:
        """Set the filename and update the Content-Disposition header accordingly.

        :param value: The filename to set, or None to clear it
        """
        self._filename = value
        if value:
            outputs_filename = os.path.basename(value)
            self.headers["Content-Disposition"] = (
                f'attachment; filename="{outputs_filename}"'
            )
        elif "Content-Disposition" in self.headers:
            del self.headers["Content-Disposition"]

    # size handling
    @property
    def size(self) -> int | None:
        """Get the content size for the streaming response.

        :returns: The content size in bytes, or None if not set
        """
        return self._size

    @size.setter
    def size(self, value: int | None) -> None:
        """Set the content size and update the Content-Length header accordingly.

        :param value: The content size in bytes, or None to clear it
        """
        self._size = value
        if value is not None:
            self.headers["Content-Length"] = str(value)
        elif "Content-Length" in self.headers:
            del self.headers["Content-Length"]


__all__ = ["StreamResponse"]
