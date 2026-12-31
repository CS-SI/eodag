# -*- coding: utf-8 -*-
# Copyright 2018, CS GROUP - France, https://www.csgroup.eu/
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

import datetime as dt
import functools
import hashlib
import logging
import os
import shutil
import tarfile
import tempfile
import zipfile
from abc import abstractmethod
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from time import sleep
from typing import TYPE_CHECKING, Any, Callable, Iterator, Literal, TypeVar
from urllib.parse import urlparse

from concurrent.futures import ThreadPoolExecutor, as_completed

from eodag.api.product.metadata_mapping import ONLINE_STATUS
from eodag.plugins.base import PluginTopic
from eodag.utils import (
    DEFAULT_DOWNLOAD_TIMEOUT,
    DEFAULT_DOWNLOAD_WAIT,
    ProgressCallback,
    StreamResponse,
    guess_file_type,
    sanitize,
    uri_to_path,
)
from eodag.utils.cache import (
    CacheWriteTransaction,
    atomic_replace_directory,
    atomic_write_text,
    cache_read_lock,
    cache_write_lock,
)
from eodag.utils.exceptions import (
    AuthenticationError,
    MisconfiguredError,
    NotAvailableError,
)
from eodag.utils.notebook import NotebookWidgets

if TYPE_CHECKING:
    from mypy_boto3_s3.service_resource import S3ServiceResource
    from requests.auth import AuthBase

    from eodag.api.product._product import EOProduct
    from eodag.api.search_result import SearchResult
    from eodag.config import PluginConfig
    from eodag.types.download_args import DownloadConf
    from eodag.utils import DownloadedCallback, Unpack


logger = logging.getLogger("eodag.download.base")

T = TypeVar("T")

_CURRENT_CACHE_TX: ContextVar[CacheWriteTransaction | None] = ContextVar(
    "eodag_current_cache_tx", default=None
)


def _asset_value(asset: Any, key: str, default: Any = None) -> Any:
    """Read an asset value from mapping data or instance attributes."""
    getter = getattr(asset, "get", None)
    if callable(getter):
        value = getter(key, None)
        if value is not None:
            return value
    return getattr(asset, key, default)


def _get_current_cache_transaction() -> CacheWriteTransaction | None:
    """Return the cache write transaction active in the current context, if any."""
    return _CURRENT_CACHE_TX.get()


def _cache_transaction(func: Callable[..., T]) -> Callable[..., T]:
    """Decorate a download method to run it inside a cache write transaction."""

    @functools.wraps(func)
    def wrapper(self: Any, product: Any, *args: Any, **kwargs: Any) -> T:
        with self._product_cache_transaction(product, wait_for_readers=False, **kwargs):
            return func(self, product, *args, **kwargs)

    return wrapper  # type: ignore[return-value]


class _LockedIterator(Iterator[bytes]):
    """Iterator releasing a cache read lock when exhausted or closed."""

    def __init__(self, iterator: Iterator[bytes], lock: Any) -> None:
        self._iterator = iter(iterator)
        self._lock = lock
        self._closed = False

    def __iter__(self) -> _LockedIterator:
        return self

    def __next__(self) -> bytes:
        if self._closed:
            raise StopIteration
        try:
            return next(self._iterator)
        except StopIteration:
            self.close()
            raise
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        """Close the underlying iterator and release the read lock."""
        if self._closed:
            return
        self._closed = True
        close_method = getattr(self._iterator, "close", None)
        if callable(close_method):
            try:
                close_method()
            except Exception:  # pragma: no cover - defensive
                pass
        try:
            self._lock.close()
        except Exception:  # pragma: no cover - defensive
            pass

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:  # pragma: no cover - defensive
            pass


class Download(PluginTopic):
    """Base Download Plugin.

    A Download plugin has two download methods that it must implement:

    - ``download``: download a single :class:`~eodag.api.product._product.EOProduct`
    - ``download_all``: download multiple products from a :class:`~eodag.api.search_result.SearchResult`

    They must:

    - download data in the ``output_dir`` folder defined in the plugin's
      configuration or passed through kwargs
    - extract products from their archive (if relevant) if ``extract`` is set to ``True``
      (``True`` by default)
    - save a product in an archive/directory (in ``output_dir``) whose name must be
      the product's ``title`` property
    - update the product's ``location`` attribute once its data is downloaded (and
      eventually after it's extracted) to the product's location given as a file URI
      (e.g. ``file:///tmp/product_folder`` on Linux or
      ``file:///C:/Users/username/AppData/Local/Temp`` on Windows)
    - save a *record* file in the directory ``{output_dir}/.downloaded`` whose name
      is built on the MD5 hash of the product's ``collection`` and ``properties['id']``
      attributes (``hashlib.md5((product.collection+"-"+product.properties['id']).encode("utf-8")).hexdigest()``)
      and whose content is the product's ``remote_location`` attribute itself.
    - not try to download a product whose ``location`` attribute already points to an
      existing file/directory
    - not try to download a product if its *record* file exists as long as the expected
      product's file/directory. If the *record* file only is found, it must be deleted
      (it certainly indicates that the download didn't complete)

    :param provider: An eodag providers configuration dictionary
    :param config: Path to the user configuration file
    """

    def __init__(self, provider: str, config: PluginConfig) -> None:
        super(Download, self).__init__(provider, config)
        self._authenticate = bool(getattr(self.config, "authenticate", False))

    @classmethod
    def normalize_config(cls, provider: str, config: PluginConfig) -> PluginConfig:
        """Normalize plugin config defaults.

        Subclasses can override this method to apply plugin-specific defaults
        before plugin instantiation.
        """
        if not getattr(config, "output_dir", None):
            config.output_dir = tempfile.gettempdir()
        if not getattr(config, "delete_archive", None):
            config.delete_archive = True
        return config

    @abstractmethod
    def download(
        self,
        product: EOProduct,
        auth: AuthBase | S3ServiceResource | None = None,
        progress_callback: ProgressCallback | None = None,
        executor: ThreadPoolExecutor | None = None,
        wait: float = DEFAULT_DOWNLOAD_WAIT,
        timeout: float = DEFAULT_DOWNLOAD_TIMEOUT,
        **kwargs: Unpack[DownloadConf],
    ) -> str | None:
        r"""
        Base download method. Not available, it must be defined for each plugin.

        :param product: The EO product to download
        :param auth: (optional) authenticated object
        :param progress_callback: (optional) A progress callback
        :param executor: (optional) An executor to download assets of ``product`` in parallel if it has any
        :param wait: (optional) If download fails, wait time in minutes between two download tries
        :param timeout: (optional) If download fails, maximum time in minutes before stop retrying
                        to download
        :param kwargs: `output_dir` (str), `extract` (bool), `delete_archive` (bool)
                        and `dl_url_params` (dict) can be provided as additional kwargs
                        and will override any other values defined in a configuration
                        file or with environment variables.
        :returns: The absolute path to the downloaded product in the local filesystem
            (e.g. ``/tmp/product.zip`` on Linux or
            ``C:\\Users\\username\\AppData\\Local\\Temp\\product.zip`` on Windows)
        """
        raise NotImplementedError(
            "A Download plugin must implement a method named download"
        )

    @abstractmethod
    def stream_download(
        self,
        product: EOProduct,
        auth: AuthBase | S3ServiceResource | None = None,
        byte_range: tuple[int | None, int | None] = (None, None),
        compress: Literal["zip", "raw", "auto"] = "auto",
        wait: float = DEFAULT_DOWNLOAD_WAIT,
        timeout: float = DEFAULT_DOWNLOAD_TIMEOUT,
        **kwargs: Unpack[DownloadConf],
    ) -> StreamResponse:
        r"""
        Base stream_download method. Not available, it must be defined for each plugin.

        :param product: The EO product to download
        :param auth: (optional) authenticated object
        :param progress_callback: (optional) A progress callback
        :param wait: (optional) If download fails, wait time in minutes between two download tries
        :param timeout: (optional) If download fails, maximum time in minutes before stop retrying
                        to download
        :param kwargs: ``output_dir`` (str), ``extract`` (bool), ``delete_archive`` (bool)
                        and ``dl_url_params`` (dict) can be provided as additional kwargs
                        and will override any other values defined in a configuration
                        file or with environment variables.
        :returns: Dictionary of :class:`~fastapi.responses.StreamingResponse` keyword-arguments
        """
        raise NotImplementedError(
            "Download streaming must be implemented using a method named stream_download"
        )

    def _compute_download_cache_paths(
        self,
        product: EOProduct,
        output_dir: str,
        output_extension: str,
    ) -> tuple[str, str, str, str, str, str, str]:
        """Compute all cache paths associated with a product download."""
        prefix = os.path.abspath(output_dir)
        sanitized_title = sanitize(product.properties["title"])
        sanitized_id = sanitize(str(product.properties["id"]))
        # Skip the id suffix when the title is already safe, or when sanitizing
        # the title yields the id. Hydroweb ids contain "@" and ":", so the
        # suffix used to repeat the directory name past Windows MAX_PATH (#1881).
        if (
            sanitized_title == product.properties["title"]
            or sanitized_title == sanitized_id
        ):
            collision_avoidance_suffix = ""
        else:
            collision_avoidance_suffix = "-" + sanitized_id
        fs_path = os.path.join(
            prefix,
            f"{sanitized_title}{collision_avoidance_suffix}{output_extension}",
        )
        fs_dir_path = (
            fs_path.replace(output_extension, "") if output_extension else fs_path
        )
        # check also path without collision suffix that may be used as path dir
        fs_path_without_suffix = os.path.join(
            prefix, f"{sanitize(product.properties['title'])}{output_extension}"
        )
        fs_dir_path_without_suffix = (
            fs_path_without_suffix.replace(output_extension, "")
            if output_extension
            else fs_path_without_suffix
        )
        download_records_dir = os.path.join(prefix, ".downloaded")
        record_filename = os.path.join(
            download_records_dir, self.generate_record_hash(product)
        )
        return (
            prefix,
            fs_path,
            fs_dir_path,
            fs_path_without_suffix,
            fs_dir_path_without_suffix,
            download_records_dir,
            record_filename,
        )

    def _cache_keys_for_download_paths(
        self,
        product: EOProduct,
        prefix: str,
        fs_path: str,
        fs_dir_path: str,
        fs_path_without_suffix: str,
        fs_dir_path_without_suffix: str,
        record_filename: str,
        *extra_paths: str,
    ) -> list[str]:
        """Build the set of cache entry keys involved in a product download."""
        keys = [
            record_filename,
            fs_path,
            fs_dir_path,
            fs_path_without_suffix,
            fs_dir_path_without_suffix,
            os.path.join(prefix, sanitize(product.properties["title"])),
        ]
        keys.extend(extra_paths)
        try:
            path_obj = Path(fs_path)
            if path_obj.parent.is_dir():
                keys.extend(
                    str(path) for path in path_obj.parent.glob(f"{path_obj.stem}.*")
                )
        except OSError:  # pragma: no cover - defensive
            pass
        return keys

    @contextmanager
    def _cache_write_scope(
        self,
        keys: Any,
        *,
        wait_for_readers: bool,
    ) -> Iterator[CacheWriteTransaction]:
        """Reuse the active cache transaction or create a new one."""
        current = _CURRENT_CACHE_TX.get()
        if current is not None:
            current.add_keys(keys)
            yield current
            return
        tx = cache_write_lock(keys, wait_for_readers=wait_for_readers)
        token = _CURRENT_CACHE_TX.set(tx)
        try:
            with tx:
                yield tx
        finally:
            _CURRENT_CACHE_TX.reset(token)

    @contextmanager
    def _product_cache_transaction(
        self,
        product: EOProduct,
        *,
        wait_for_readers: bool = False,
        extra_keys: Any = (),
        **kwargs: Any,
    ) -> Iterator[CacheWriteTransaction]:
        """Open a cache write transaction covering a product cache entry."""
        current = _CURRENT_CACHE_TX.get()
        if current is not None:
            if extra_keys:
                current.add_keys(extra_keys)
            yield current
            return
        output_dir = (
            kwargs.get("output_dir")
            or getattr(self.config, "output_dir", tempfile.gettempdir())
            or tempfile.gettempdir()
        )
        output_extension = kwargs.get("output_extension") or getattr(
            self.config, "output_extension", ""
        )
        (
            prefix,
            fs_path,
            fs_dir_path,
            fs_path_without_suffix,
            fs_dir_path_without_suffix,
            _,
            record_filename,
        ) = self._compute_download_cache_paths(product, output_dir, output_extension)
        keys = self._cache_keys_for_download_paths(
            product,
            prefix,
            fs_path,
            fs_dir_path,
            fs_path_without_suffix,
            fs_dir_path_without_suffix,
            record_filename,
            *extra_keys,
        )
        with self._cache_write_scope(keys, wait_for_readers=wait_for_readers) as tx:
            yield tx

    def _write_record(self, record_filename: str, content: str) -> None:
        """Atomically write a ``.downloaded`` record file."""
        tx = _CURRENT_CACHE_TX.get()
        if tx is not None:
            tx.add_key(record_filename)
            atomic_write_text(
                record_filename,
                content,
                before_replace=tx.wait_for_readers,
            )
        else:
            with cache_write_lock(record_filename, wait_for_readers=True) as local_tx:
                atomic_write_text(
                    record_filename,
                    content,
                    before_replace=local_tx.wait_for_readers,
                )
        logger.debug("Download recorded in %s", record_filename)

    def _prepare_download(
        self,
        product: EOProduct,
        progress_callback: ProgressCallback | None = None,
        download_assets: bool = False,
        **kwargs: Unpack[DownloadConf],
    ) -> tuple[str | None, str | None]:
        """Check if file has already been downloaded, and prepare product download

        :param product: The EO product to download
        :param progress_callback: (optional) A progress callback
        :param download_assets: (optional) Allow preparation without a product URL when downloadable assets exist
        :returns: fs_path, record_filename
        """
        if product.location != product.remote_location:
            fs_path = uri_to_path(product.location)
            # The fs path of a product is either a file (if 'extract' config is False) or a directory
            if os.path.isfile(fs_path) or os.path.isdir(fs_path):
                logger.info(
                    f"Product already present on this platform. Identifier: {fs_path}",
                )
                # Do not download data if we are on site. Instead give back the absolute path to the data
                return fs_path, None

        url = product.remote_location
        has_downloadable_assets = download_assets and any(
            "href" in asset for asset in product.assets.values()
        )
        if not url and not has_downloadable_assets:
            logger.debug(
                f"Unable to get download url for {product}, skipping download",
            )
            return None, None
        if url:
            logger.info(
                f"Download url: {url}",
            )

        output_dir = (
            kwargs.pop("output_dir", None)
            or getattr(self.config, "output_dir", tempfile.gettempdir())
            or tempfile.gettempdir()
        )
        output_extension = kwargs.get("output_extension") or getattr(
            self.config, "output_extension", ""
        )

        (
            prefix,
            fs_path,
            fs_dir_path,
            fs_path_without_suffix,
            fs_dir_path_without_suffix,
            download_records_dir,
            record_filename,
        ) = self._compute_download_cache_paths(product, output_dir, output_extension)
        keys = self._cache_keys_for_download_paths(
            product,
            prefix,
            fs_path,
            fs_dir_path,
            fs_path_without_suffix,
            fs_dir_path_without_suffix,
            record_filename,
        )
        with self._cache_write_scope(keys, wait_for_readers=True) as cache_tx:
            try:
                os.makedirs(download_records_dir)
            except OSError as exc:
                import errno

                if exc.errno != errno.EEXIST:  # Skip error if dir exists
                    import traceback as tb

                    logger.warning(
                        f"Unable to create records directory. Got:\n{tb.format_exc()}",
                    )
            if url:
                url_hash = hashlib.md5(url.encode("utf-8")).hexdigest()
                old_record_filename = os.path.join(download_records_dir, url_hash)
                if os.path.isfile(old_record_filename):
                    cache_tx.add_key(old_record_filename)
                    cache_tx.wait_for_readers()
                    os.replace(old_record_filename, record_filename)

            # path with or without extension
            path_obj = Path(fs_path)
            matched_paths = list(path_obj.parent.glob(f"{path_obj.stem}.*"))
            fs_path_with_ext = matched_paths[0] if matched_paths else fs_path
            if (
                os.path.isfile(record_filename)
                and fs_path_with_ext
                and os.path.isfile(fs_path_with_ext)
            ):
                logger.info(
                    f"Product already downloaded: {fs_path_with_ext}",
                )
                return (
                    self._finalize(
                        str(fs_path_with_ext),
                        progress_callback=progress_callback,
                        _cache_hit=True,
                        **kwargs,
                    ),
                    None,
                )
            elif os.path.isfile(record_filename) and (
                os.path.isdir(fs_dir_path) or os.path.isdir(fs_dir_path_without_suffix)
            ):
                logger.info(
                    f"Product already downloaded: {fs_dir_path}",
                )
                return (
                    self._finalize(
                        fs_dir_path,
                        progress_callback=progress_callback,
                        _cache_hit=True,
                        **kwargs,
                    ),
                    None,
                )
            # Remove the record file if fs_path is absent (e.g. it was deleted while record wasn't)
            elif os.path.isfile(record_filename):
                logger.debug(
                    f"Record file found ({record_filename}) but not the actual file",
                )
                logger.debug(
                    f"Removing record file : {record_filename}",
                )
                cache_tx.wait_for_readers()
                os.remove(record_filename)

            return fs_path, record_filename

    def generate_record_hash(self, product: EOProduct) -> str:
        """Generate the record hash of the given product.

        The MD5 hash is built from the product's ``collection`` and ``properties['id']`` attributes
        (``hashlib.md5((product.collection+"-"+product.properties['id']).encode("utf-8")).hexdigest()``)

        :param product: The product to calculate the record hash
        :returns: The MD5 hash
        """
        # In some unit tests, `product.collection` is `None` and `product.properties["id"]` is `ìnt`
        product_hash = str(product.collection) + "-" + str(product.properties["id"])
        return hashlib.md5(product_hash.encode("utf-8")).hexdigest()

    def _resolve_archive_depth(self, product_path: str) -> str:
        """Update product_path using archive_depth from provider configuration.

        Handle depth levels in the product archive. For example, if the downloaded archive was
        extracted to: ``/top_level/product_base_dir`` and ``archive_depth`` was configured to 2, the product
        location will be ``/top_level/product_base_dir``.
        WARNING: A strong assumption is made here: there is only one subdirectory per level.
        Descending stops at the first level that does not contain a single subdirectory.

        :param product_path: The path to the extracted product
        :returns: The path to the extracted product with the right depth
        """
        archive_depth = getattr(self.config, "archive_depth", 1)
        count = 1
        while count < archive_depth:
            entries = os.listdir(product_path)
            if len(entries) != 1 or not os.path.isdir(
                os.path.join(product_path, entries[0])
            ):
                break
            product_path = os.path.join(product_path, entries[0])
            count += 1
        return product_path

    def _finalize(
        self,
        fs_path: str,
        progress_callback: ProgressCallback | None = None,
        *,
        _cache_hit: bool = False,
        **kwargs: Unpack[DownloadConf],
    ) -> str:
        """Finalize the download process.

        :param fs_path: The path to the local zip archive downloaded or already present
        :param progress_callback: (optional) A progress callback
        :returns: The absolute path to the product
        """
        # progress bar init
        if progress_callback is None:
            progress_callback = ProgressCallback(
                unit="file",
                unit_scale=False,
                position=2,
            )
            # one shot progress callback to close after download
            close_progress_callback = True
        else:
            close_progress_callback = False
            progress_callback.unit = "file"
            progress_callback.unit_scale = False
            progress_callback.refresh()

        extract = kwargs.pop("extract", None)
        extract = (
            extract if extract is not None else getattr(self.config, "extract", True)
        )
        if not extract:
            logger.info("Extraction not activated. The product is available as is.")
            progress_callback(1, total=1)
            return fs_path

        delete_archive = kwargs.pop("delete_archive", None)
        delete_archive = (
            delete_archive
            if delete_archive is not None
            else getattr(self.config, "delete_archive", True)
        )
        cache_hit = _cache_hit
        product_path, _ = os.path.splitext(fs_path)
        keys = [fs_path, product_path]
        with self._cache_write_scope(keys, wait_for_readers=True) as cache_tx:
            result = self._finalize_locked(
                fs_path,
                product_path,
                delete_archive,
                cache_hit,
                progress_callback,
                cache_tx,
                **kwargs,
            )

        # close progress bar if needed
        if close_progress_callback:
            progress_callback.close()

        return result

    def _finalize_locked(
        self,
        fs_path: str,
        product_path: str,
        delete_archive: bool,
        cache_hit: bool,
        progress_callback: ProgressCallback,
        cache_tx: CacheWriteTransaction,
        **kwargs: Any,
    ) -> str:
        """Finalize extraction while the cache transaction is held."""
        product_path_exists = os.path.exists(product_path)
        replacing_dir = False
        if product_path_exists and os.path.isfile(product_path):
            logger.info(
                f"Remove existing partially downloaded file: {product_path}"
                f" ({os.stat(product_path).st_size}/{os.stat(fs_path).st_size})"
            )
            os.remove(product_path)
        elif (
            product_path_exists
            and os.path.isdir(product_path)
            and len(os.listdir(product_path)) == 0
        ):
            logger.info(f"Remove existing empty destination directory: {product_path}")
            os.rmdir(product_path)
        elif (
            product_path_exists
            and os.path.isdir(product_path)
            and len(os.listdir(product_path)) > 0
        ):
            if cache_hit:
                logger.info(
                    f"Extraction cancelled, destination directory already exists and is not empty: {product_path}"
                )
                progress_callback(1, total=1)
                return product_path
            replacing_dir = True
        output_dir = kwargs.pop("output_dir", None) or self.config.output_dir

        fs_path_lower = fs_path.lower()
        is_archive = (
            fs_path_lower.endswith(".zip")
            or fs_path_lower.endswith(".tar")
            or fs_path_lower.endswith(".tar.gz")
            or fs_path_lower.endswith(".tgz")
        )
        if not os.path.exists(product_path) or (replacing_dir and is_archive):
            logger.info("Extraction activated")
            progress_callback.desc = (
                f"Extracting files from {os.path.basename(fs_path)}"
            )
            progress_callback.refresh()

            product_dir = os.path.join(output_dir, product_path)
            product_dir_parent = (
                os.path.dirname(os.path.abspath(product_dir)) or os.curdir
            )
            os.makedirs(product_dir_parent, exist_ok=True)
            staging_root = tempfile.mkdtemp(
                prefix=".eodag-",
                suffix=".tmp",
                dir=product_dir_parent,
            )
            extract_complete = False
            commit_src: str | None = None
            try:
                extraction_dir = os.path.join(
                    staging_root, os.path.basename(product_dir)
                )
                if fs_path_lower.endswith(".zip"):
                    with zipfile.ZipFile(fs_path, "r") as zfile:
                        fileinfos = zfile.infolist()

                        progress_callback.reset(total=len(fileinfos))

                        for fileinfo in fileinfos:
                            zfile.extract(
                                fileinfo,
                                path=extraction_dir,
                            )
                            progress_callback(1)
                    # in some cases, only a lone file is extracted without being in a directory
                    # then, we create a directory in which we place this file
                    product_extraction_path = self._resolve_archive_depth(
                        extraction_dir
                    )
                    if os.path.isfile(product_extraction_path):
                        final_stage = os.path.join(staging_root, "final")
                        os.makedirs(final_stage)
                        shutil.move(
                            product_extraction_path,
                            os.path.join(
                                final_stage, os.path.basename(product_extraction_path)
                            ),
                        )
                        commit_src = final_stage
                    else:
                        commit_src = product_extraction_path
                    extract_complete = True
                elif (
                    fs_path_lower.endswith(".tar")
                    or fs_path_lower.endswith(".tar.gz")
                    or fs_path_lower.endswith(".tgz")
                ):
                    with tarfile.open(fs_path, "r") as zfile:
                        progress_callback.reset(total=1)
                        zfile.extractall(path=extraction_dir)
                        progress_callback(1)
                    # in some cases, only a lone file is extracted without being in a directory
                    # then, we create a directory in which we place this file
                    product_extraction_path = self._resolve_archive_depth(
                        extraction_dir
                    )
                    if os.path.isfile(product_extraction_path):
                        final_stage = os.path.join(staging_root, "final")
                        os.makedirs(final_stage)
                        shutil.move(
                            product_extraction_path,
                            os.path.join(
                                final_stage, os.path.basename(product_extraction_path)
                            ),
                        )
                        commit_src = final_stage
                    else:
                        commit_src = product_extraction_path
                    extract_complete = True
                else:
                    progress_callback(1, total=1)

                if commit_src is not None:
                    cache_tx.wait_for_readers()
                    atomic_replace_directory(commit_src, product_path)
            finally:
                shutil.rmtree(staging_root, ignore_errors=True)

            if delete_archive and os.path.isfile(fs_path) and extract_complete:
                logger.info(f"Deleting archive {os.path.basename(fs_path)}")
                os.unlink(fs_path)
            elif os.path.isfile(fs_path):
                logger.info(
                    f"Archive deletion is deactivated, keeping {os.path.basename(fs_path)}"
                )
        else:
            progress_callback(1, total=1)

        return product_path

    def _resolve_local_product_path(self, product: EOProduct) -> str | None:
        """Return an existing local path referenced by product.location, if any."""
        location = product.location
        if not isinstance(location, str) or not location:
            return None
        if location.startswith("file:"):
            try:
                path = uri_to_path(location)
            except ValueError:
                return None
        elif os.path.exists(location):
            path = location
        else:
            return None
        if os.path.exists(path):
            return os.path.abspath(path)
        return None

    def _resolve_local_asset_path(self, asset: Any, base_dir: str | None) -> str | None:
        """Return the local cached path of an asset when it exists."""
        href = _asset_value(asset, "href")
        if not isinstance(href, str) or not href:
            return None
        if href.startswith("file:"):
            try:
                path = uri_to_path(href)
            except ValueError:
                path = None
            if path and os.path.isfile(path):
                return os.path.abspath(path)
        elif os.path.isabs(href) and os.path.isfile(href):
            return os.path.abspath(href)
        if base_dir and os.path.isdir(base_dir):
            parts = [
                sanitize(part)
                for part in urlparse(href).path.strip("/").split("/")
                if part
            ]
            candidates: list[str] = []
            if parts:
                candidates.append(os.path.join(base_dir, *parts))
                candidates.append(os.path.join(base_dir, parts[-1]))
            filename = _asset_value(asset, "filename")
            if isinstance(filename, str) and filename:
                sanitized_filename = sanitize(filename)
                candidates.append(os.path.join(base_dir, sanitized_filename))
                if parts:
                    candidates.append(
                        os.path.join(base_dir, *parts[:-1], sanitized_filename)
                    )
            for candidate in candidates:
                if os.path.isfile(candidate):
                    return os.path.abspath(candidate)
        return None

    def _stream_local_file(
        self,
        path: str,
        *,
        byte_range: tuple[int | None, int | None] = (None, None),
        filename: str | None = None,
        media_type: str | None = None,
        arcname: str | None = None,
        lock_paths: list[str] | None = None,
        headers: dict[str, str] | None = None,
    ) -> StreamResponse:
        """Build a :class:`StreamResponse` serving a local cached file under a read lock."""
        keys = lock_paths or [path]
        lock = cache_read_lock(keys)
        lock.__enter__()
        try:
            if not os.path.isfile(path):
                raise FileNotFoundError(path)
            actual_size = os.path.getsize(path)
            start, end = byte_range
            if start is not None or end is not None:
                start_i = 0 if start is None else max(0, start)
                end_i = actual_size - 1 if end is None else min(actual_size - 1, end)
                size = max(0, end_i - start_i + 1) if actual_size > 0 else 0
                effective_range: tuple[int | None, int | None] = (start_i, end_i)
            else:
                size = actual_size
                effective_range = (None, None)
            iterator = _LockedIterator(
                self._iterate_file_chunks(path, effective_range), lock
            )
        except BaseException:
            lock.close()
            raise
        response_headers = {"Content-Type": guess_file_type(path)}
        if headers:
            response_headers.update(headers)
        return StreamResponse(
            content=iterator,
            filename=filename or os.path.basename(path),
            size=size,
            headers=response_headers,
            media_type=media_type,
            arcname=arcname,
        )

    @staticmethod
    def _iterate_file_chunks(
        path: str,
        byte_range: tuple[int | None, int | None] = (None, None),
        chunk_size: int = 64 * 1024,
    ) -> Iterator[bytes]:
        """Yield chunks from a local file, optionally restricted to a byte range."""
        start, end = byte_range
        with open(path, "rb") as fhandle:
            if start is not None:
                fhandle.seek(start)
            remaining = None
            if end is not None:
                start_i = start if start is not None else 0
                remaining = max(0, end - start_i + 1)
            while True:
                read_size = chunk_size
                if remaining is not None:
                    if remaining <= 0:
                        break
                    read_size = min(read_size, remaining)
                chunk = fhandle.read(read_size)
                if not chunk:
                    break
                if remaining is not None:
                    remaining -= len(chunk)
                yield chunk

    def _stream_local_assets_zip(
        self, resolved: list[tuple[Any, str]], lock_paths: list[str], product: EOProduct
    ) -> StreamResponse:
        """Stream multiple local cached assets as a zip archive."""
        from zipstream import ZipStream

        lock = cache_read_lock(lock_paths)
        lock.__enter__()
        try:
            zip_stream = ZipStream(sized=True)
            for asset, path in resolved:
                rel_path = _asset_value(asset, "rel_path")
                arcname = (
                    rel_path
                    if isinstance(rel_path, str) and rel_path
                    else os.path.basename(path)
                )
                zip_stream.add(
                    self._iterate_file_chunks(path),
                    arcname=arcname,
                    size=os.path.getsize(path),
                )
            zip_length = len(zip_stream)
            outputs_filename = sanitize(
                str(
                    product.properties.get("title")
                    or product.properties.get("id")
                    or "download"
                )
            )
            iterator = _LockedIterator(iter(zip_stream), lock)
        except BaseException:
            lock.close()
            raise
        return StreamResponse(
            content=iterator,
            media_type="application/zip",
            filename=f"{outputs_filename}.zip",
            size=zip_length,
        )

    def _stream_local_directory(
        self,
        directory: str,
        *,
        byte_range: tuple[int | None, int | None] = (None, None),
    ) -> StreamResponse:
        """Stream the files of a local cached product directory as a zip archive."""
        from zipstream import ZipStream

        lock = cache_read_lock(directory)
        lock.__enter__()
        try:
            files = sorted(
                path for path in Path(directory).rglob("*") if path.is_file()
            )
            if not files:
                raise FileNotFoundError(f"No files found in {directory}")
            zip_stream = ZipStream(sized=True)
            for file_path in files:
                arcname = file_path.relative_to(directory).as_posix()
                zip_stream.add(
                    self._iterate_file_chunks(str(file_path)),
                    arcname=arcname,
                    size=file_path.stat().st_size,
                )
            zip_length = len(zip_stream)
            filename = f"{os.path.basename(os.path.normpath(directory))}.zip"
            iterator = _LockedIterator(iter(zip_stream), lock)
        except BaseException:
            lock.close()
            raise
        return StreamResponse(
            content=iterator,
            media_type="application/zip",
            filename=filename,
            size=zip_length,
        )

    def _try_stream_local_cached(
        self,
        product: EOProduct,
        *,
        assets_values: list[Any] | None = None,
        byte_range: tuple[int | None, int | None] = (None, None),
        compress: Literal["zip", "raw", "auto"] = "auto",
        **kwargs: Any,
    ) -> StreamResponse | None:
        """Serve a locally cached product or asset under a cache read lock.

        Returns ``None`` when nothing matching the request is cached locally so
        callers can fall back to remote streaming.
        """
        product_path = self._resolve_local_product_path(product)
        if assets_values:
            base_dir = (
                product_path if product_path and os.path.isdir(product_path) else None
            )
            resolved: list[tuple[Any, str]] = []
            missing_asset = False
            for asset in assets_values:
                asset_path = self._resolve_local_asset_path(asset, base_dir)
                if asset_path is None:
                    missing_asset = True
                    break
                resolved.append((asset, asset_path))
            if missing_asset and base_dir and len(assets_values) == 1:
                candidates = [
                    str(path) for path in Path(base_dir).rglob("*") if path.is_file()
                ]
                if len(candidates) == 1:
                    resolved = [(assets_values[0], candidates[0])]
                    missing_asset = False
            if missing_asset or not resolved:
                return None
            lock_paths = [path for _, path in resolved]
            if base_dir:
                lock_paths.append(base_dir)
            if len(resolved) == 1:
                asset, path = resolved[0]
                filename = _asset_value(asset, "filename")
                arcname = _asset_value(asset, "rel_path")
                headers: dict[str, str] = {}
                asset_type = _asset_value(asset, "type")
                if isinstance(asset_type, str) and asset_type:
                    headers["Content-Type"] = asset_type
                return self._stream_local_file(
                    path,
                    byte_range=byte_range,
                    filename=(
                        filename
                        if isinstance(filename, str) and filename
                        else os.path.basename(path)
                    ),
                    arcname=arcname if isinstance(arcname, str) else None,
                    lock_paths=lock_paths,
                    headers=headers or None,
                )
            return self._stream_local_assets_zip(resolved, lock_paths, product)
        if product_path:
            if os.path.isfile(product_path):
                filename = getattr(product, "filename", None)
                return self._stream_local_file(
                    product_path,
                    byte_range=byte_range,
                    filename=(
                        filename
                        if isinstance(filename, str) and filename
                        else os.path.basename(product_path)
                    ),
                )
            if os.path.isdir(product_path):
                return self._stream_local_directory(product_path, byte_range=byte_range)
        return None

    def download_all(
        self,
        products: SearchResult,
        auth: AuthBase | S3ServiceResource | None = None,
        downloaded_callback: DownloadedCallback | None = None,
        progress_callback: ProgressCallback | None = None,
        executor: ThreadPoolExecutor | None = None,
        wait: float = DEFAULT_DOWNLOAD_WAIT,
        timeout: float = DEFAULT_DOWNLOAD_TIMEOUT,
        **kwargs: Unpack[DownloadConf],
    ) -> list[str]:
        """
        Base download_all method.

        This specific implementation uses the :meth:`~eodag.api.product._product.EOProduct.download` method
        implemented by the plugin to **sequentially** attempt to download products.

        :param products: Products to download
        :param auth: (optional) authenticated object
        :param downloaded_callback: (optional) A method or a callable object which takes
                                    as parameter the ``product``. You can use the base class
                                    :class:`~eodag.utils.DownloadedCallback` and override
                                    its ``__call__`` method. Will be called each time a product
                                    finishes downloading
        :param progress_callback: (optional) A progress callback
        :param executor: (optional) An executor to download products in parallel which may
                         be reused to also download assets of these products in parallel.
        :param wait: (optional) If download fails, wait time in minutes between two download tries
        :param timeout: (optional) If download fails, maximum time in minutes before stop retrying
                        to download
        :param kwargs: `output_dir` (str), `extract` (bool), `delete_archive` (bool)
                        and `dl_url_params` (dict) can be provided as additional kwargs
                        and will override any other values defined in a configuration
                        file or with environment variables.
        :returns: List of absolute paths to the downloaded products in the local
            filesystem (e.g. ``['/tmp/product.zip']`` on Linux or
            ``['C:\\Users\\username\\AppData\\Local\\Temp\\product.zip']`` on Windows)
        """
        if self._has_asset_filter(kwargs):
            # A product whose asset filter matches nothing is retried until
            # ``timeout`` is reached, so check the filter first and fail fast.
            for product in products:
                product.assets.get_values(
                    kwargs.get("asset") or "", roles=kwargs.get("roles")
                )

        # Products are going to be removed one by one from this sequence once
        # downloaded.
        products = products[:]
        paths: list[str] = []
        # initiate retry loop
        start_time = dt.datetime.now()
        stop_time = start_time + dt.timedelta(minutes=timeout)
        nb_products = len(products)
        retry_count = 0
        # another output for notebooks
        nb_info = NotebookWidgets()

        # create an executor if not given
        executor = ThreadPoolExecutor() if executor is None else executor
        # set thread name prefix so that the EOProduct download() method can identify
        # whether the executor was created during parallel product downloads or not
        self._config_executor(executor, "eodag-download-all")

        for product in products:
            product.next_try = start_time

        # progress bar init
        if progress_callback is None:
            progress_callback = ProgressCallback(
                total=nb_products,
                unit="product",
                desc="Downloaded products",
                unit_scale=False,
            )
            product_progress_callback = None
        else:
            product_progress_callback = progress_callback.copy()
            progress_callback.reset(total=nb_products)
            progress_callback.unit = "product"
            progress_callback.desc = "Downloaded products"
            progress_callback.unit_scale = False
        progress_callback.refresh()

        # anticipate nested tasks to download assets in parallel for at least one product
        nested_asset_downloads = any(
            product
            for product in products
            if (
                product.downloader
                and product.downloader.config.type == "AwsDownload"
                or len(product.assets) > 0
                and (
                    not getattr(self.config, "ignore_assets", False)
                    or self._has_asset_filter(kwargs)
                )
            )
        )

        with progress_callback as bar:
            # Loop until all products are download or timeout is reached
            while True:
                # try downloading each product in parallel before retry

                # Download products in batches to handle nested tasks to download assets in parallel.
                # We avoid having less workers in the executor than the number of products to download in parallel
                # to prevent deadlocks. This could happen by submiting and waiting for a task within a task.
                # We ensure at least one thread is available for these tasks and at least one product is downloaded
                # at a time.
                # If there is only one worker, a specific process at assets download level is used to avoid deadlocks.
                batch_size = len(products)
                if nested_asset_downloads and executor._max_workers <= batch_size:
                    batch_size = max(executor._max_workers - 1, 1)

                products_batch = products[:batch_size]
                futures = {}

                for idx, product in enumerate(products_batch):
                    if dt.datetime.now() >= product.next_try:
                        products[idx].next_try += dt.timedelta(minutes=wait)
                        future = executor.submit(
                            product.download,
                            progress_callback=product_progress_callback,
                            executor=executor,
                            wait=wait,
                            timeout=-1,
                            **kwargs,  # type: ignore
                        )
                        futures[future] = product

                for future in as_completed(futures.keys()):
                    product = futures[future]
                    try:
                        result = future.result()
                        paths.append(result)

                        if downloaded_callback:
                            downloaded_callback(product)

                        # product downloaded, to not retry it
                        products.remove(product)
                        bar(1)

                        # reset stop time for next product
                        stop_time = dt.datetime.now() + dt.timedelta(minutes=timeout)

                    except NotAvailableError as e:
                        logger.info(e)
                        continue

                    except (AuthenticationError, MisconfiguredError):
                        logger.exception(
                            f"Stopped because of credentials problems with provider {self.provider}"
                        )
                        raise

                    except (RuntimeError, Exception):
                        import traceback as tb

                        logger.error(
                            f"A problem occurred during download of product: {product}. Skipping it"
                        )
                        logger.debug(f"\n{tb.format_exc()}")

                        # product skipped, to not retry it
                        products.remove(product)

                if (
                    len(products) > 0
                    and dt.datetime.now() < products[0].next_try
                    and dt.datetime.now() < stop_time
                ):
                    wait_seconds = (products[0].next_try - dt.datetime.now()).seconds
                    retry_count += 1
                    info_message = (
                        f"[Retry #{retry_count}, {nb_products - len(products)}/{nb_products} D/L] "
                        f"Waiting {wait_seconds}s until next download try (retry every {wait}' for {timeout}')"
                    )

                    logger.info(info_message)
                    nb_info.display_html(info_message)
                    sleep(wait_seconds + 1)
                elif len(products) > 0 and dt.datetime.now() >= stop_time:
                    logger.warning(
                        f"{len(products)} products could not be downloaded: "
                        + str([prod.properties["title"] for prod in products])
                    )
                    break
                elif len(products) == 0:
                    break

        # Shutdown executor at the end
        executor.shutdown(wait=True)

        return paths

    def _order_download_retry(
        self, product: EOProduct, wait: float, timeout: float
    ) -> Callable[[Callable[..., T]], Callable[..., T]]:
        """
        Order download retry decorator.

        Retries the wrapped order_download method after ``wait`` minutes if a
        ``NotAvailableError`` exception is thrown until ``timeout`` minutes.

        :param product: The EO product to download
        :param wait: If download fails, wait time in minutes between two download tries
        :param timeout: If download fails, maximum time in minutes before stop retrying
                        to download
        :returns: decorator
        """

        def decorator(order_download: Callable[..., T]) -> Callable[..., T]:
            def download_and_retry(*args: Any, **kwargs: Unpack[DownloadConf]) -> T:
                # initiate retry loop
                start_time = dt.datetime.now()
                stop_time = start_time + dt.timedelta(minutes=timeout)
                product.next_try = start_time
                retry_count = 0
                not_available_info = "The product could not be downloaded"
                # another output for notebooks
                nb_info = NotebookWidgets()

                # Loop until all products are download or timeout is reached
                while True:
                    datetime_now = dt.datetime.now()

                    if datetime_now >= product.next_try:
                        product.next_try += dt.timedelta(minutes=wait)
                        try:
                            download = order_download(*args, **kwargs)
                        except NotAvailableError as e:
                            not_available_info = str(e)
                        else:
                            if (
                                product.properties.get("order:status", ONLINE_STATUS)
                                == ONLINE_STATUS
                            ) or timeout <= 0:
                                return download

                        if not getattr(self.config, "order_enabled", False):
                            raise NotAvailableError(
                                f"Product is not available for download and order is not supported for"
                                f" {self.provider}, {not_available_info}"
                            )

                    if datetime_now >= product.next_try and datetime_now < stop_time:
                        wait_seconds: float | int = (
                            datetime_now - product.next_try + dt.timedelta(minutes=wait)
                        ).seconds
                        retry_count += 1
                        retry_info = (
                            f"[Retry #{retry_count}] Waited {wait_seconds}s, checking order status again"
                            f" (retry every {wait}' for {timeout}')"
                        )
                        logger.info(not_available_info)
                        # Retry-After info from Response header
                        if hasattr(product, "_stream"):
                            retry_server_info = product._stream.headers.get(
                                "Retry-After", ""
                            )
                            if retry_server_info:
                                logger.debug(
                                    f"[{self.provider} response] Retry-After: {retry_server_info}"
                                )
                        logger.debug(retry_info)
                        nb_info.display_html(retry_info)
                        product.next_try = datetime_now
                    elif datetime_now < product.next_try and datetime_now < stop_time:
                        wait_seconds = (product.next_try - datetime_now).seconds + (
                            product.next_try - datetime_now
                        ).microseconds / 1e6
                        retry_count += 1
                        retry_info = (
                            f"[Retry #{retry_count}] Waiting {wait_seconds}s until next order status check"
                            f" (retry every {wait}' for {timeout}')"
                        )
                        logger.info(not_available_info)
                        # Retry-After info from Response header
                        if hasattr(product, "_stream"):
                            retry_server_info = product._stream.headers.get(
                                "Retry-After", ""
                            )
                            if retry_server_info:
                                logger.debug(
                                    f"[{self.provider} response] Retry-After: {retry_server_info}"
                                )
                        logger.debug(retry_info)
                        nb_info.display_html(retry_info)
                        sleep(wait_seconds)
                    elif datetime_now >= stop_time and timeout > 0:
                        if "order:status" not in product.properties:
                            product.properties["order:status"] = "N/A status"
                        logger.info(not_available_info)
                        raise NotAvailableError(
                            f"{product.properties['title']} is not available ({product.properties['order:status']})"
                            f" and order was not successfull, timeout reached"
                        )
                    elif datetime_now >= stop_time:
                        raise NotAvailableError(not_available_info)

                return order_download(*args, **kwargs)

            return download_and_retry

        return decorator

    @staticmethod
    def _has_asset_filter(kwargs: DownloadConf) -> bool:
        """Tell whether the download is restricted to some assets (``asset`` and/or ``roles``).

        :param kwargs: download keyword arguments
        :returns: ``True`` if assets have to be filtered, ``False`` if all of them are downloaded
        """
        return kwargs.get("asset") is not None or kwargs.get("roles") is not None

    def _config_executor(
        self, executor: ThreadPoolExecutor, thread_name_prefix: str | None = None
    ) -> None:
        """
        Configure a ThreadPoolExecutor instance.

        This method ensures that a ThreadPoolExecutor is correctly set for downloads by adjusting its
        maximum number of workers if necessary. It also configures the thread name prefix to identify
        threads created by the executor, which is useful for distinguishing between executors created
        for parallel product downloads versus those created for other purposes.

        :param executor: A ThreadPoolExecutor instance.
        :param thread_name_prefix: (optional) A prefix for naming threads created by the executor.
                                   When provided, threads will be named using this prefix to help
                                   identify the executor's purpose (e.g., "eodag-download-all").
        """
        if (
            max_workers := getattr(self.config, "max_workers", executor._max_workers)
        ) < executor._max_workers:
            executor._max_workers = max_workers

        if thread_name_prefix:
            executor._thread_name_prefix = "eodag-download-all"


__all__ = ["Download"]
