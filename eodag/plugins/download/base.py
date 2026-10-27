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
import glob
import hashlib
import logging
import os
import shutil
import tarfile
import tempfile
import zipfile
from abc import abstractmethod
from pathlib import Path
from threading import Lock
from time import sleep
from typing import TYPE_CHECKING, Any, Callable, Literal, Optional, TypeVar, final

import orjson
from concurrent.futures import ThreadPoolExecutor, as_completed

from eodag.api.product.metadata_mapping import ONLINE_STATUS
from eodag.plugins.base import PluginTopic
from eodag.utils import (
    DEFAULT_DOWNLOAD_TIMEOUT,
    DEFAULT_DOWNLOAD_WAIT,
    DEFAULT_MIME,
    ProgressCallback,
    StreamResponse,
    guess_extension,
    path_to_uri,
    sanitize,
    uri_to_path,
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

    from eodag.api.product import Asset, EOProduct
    from eodag.api.search_result import SearchResult
    from eodag.config import PluginConfig
    from eodag.types.download_args import DownloadConf
    from eodag.utils import DownloadedCallback, Unpack


logger = logging.getLogger("eodag.download.base")

T = TypeVar("T")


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

    directories_mutex = Lock()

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

    def _prepare_directories(self, **kwargs: Unpack[DownloadConf]) -> tuple[str, str]:
        """Prepare output and statement directories."""
        # output dir
        output_dir = kwargs.get("output_dir")
        if output_dir is None:
            output_dir = getattr(self.config, "output_dir", None)
        if output_dir is None:
            output_dir = tempfile.gettempdir()
        output_dir = os.path.abspath(output_dir)

        # statement dir
        statement_dir = os.path.join(output_dir, ".downloaded")

        Download.directories_mutex.acquire()
        if not os.path.isdir(output_dir):
            os.makedirs(output_dir)
        if not os.path.isdir(statement_dir):
            try:
                os.makedirs(statement_dir)
            except OSError:
                import traceback as tb

                logger.warning(
                    "Unable to create download directory:\n" + tb.format_exc()
                )
        Download.directories_mutex.release()

        return output_dir, statement_dir

    def _get_statement_path(self, asset: Asset, statement_dir: str) -> str:
        """Get the path to the statement file for the given asset."""
        asset_hash = "{}-{}-{}".format(
            str(asset.product.collection),
            str(asset.product.properties.get("id")),
            asset.key,
        )
        return "{}/{}.json".format(
            statement_dir, hashlib.md5(asset_hash.encode("utf-8")).hexdigest()
        )

    @final
    def set_statements(self, asset: Asset, status: dict[str, Any], **kwargs):
        """update asset statement"""
        _, statement_dir = self._prepare_directories(**kwargs)
        statement_file = self._get_statement_path(asset, statement_dir)
        logger.debug(
            "Asset {} statements recorded at {}".format(asset.key, statement_file)
        )
        with open(statement_file, "wb") as f:
            f.write(orjson.dumps(status))
        # update asset with current status
        asset.update(status)

    @final
    def get_statements(
        self,
        asset: Asset,
        **kwargs,
    ) -> dict[str, Any]:
        """Check if file has already been downloaded, and prepare asset download

        :param asset: The Asset to download
        :param kwargs: Additional download keyword arguments,`output_dir` (str), `extract` (bool),
                       `delete_archive` (bool)
        :returns: The asset statements if they exist, otherwise an empty dictionary
        """
        output_dir, statement_dir = self._prepare_directories(**kwargs)
        statement_file = self._get_statement_path(asset, statement_dir)

        # Try load statement file
        statements = {
            "href": "",
            "order:status": "",
            "file:local_path": "",
        }

        if os.path.isfile(statement_file):
            try:
                with open(statement_file, "r") as f:
                    imported_statements = orjson.loads(f.read())

                # Keep existing statements only if href hasn't changed since last download
                # means: old and new are defined and different
                if asset.get("href", "") in ["", imported_statements.get("href", "")]:
                    statements = imported_statements
                else:
                    raise Exception("Out-dated statement (href changed)")
            except Exception as e:
                logger.debug(
                    "Asset {} fail to load statement file: {}".format(asset.key, str(e))
                )
                # Corrupted or out-dated file
                try:
                    os.remove(statement_file)
                except Exception as e:
                    logger.debug(
                        "Remove corrupted asset {} statements: {}".format(asset.key, e)
                    )

        product_dir = os.path.join(
            output_dir, sanitize(asset.product.properties.get("title", ""))
        )

        statement_local_path = str(statements.get("file:local_path", ""))
        if statement_local_path and (
            os.path.isfile(statement_local_path) or os.path.isdir(statement_local_path)
        ):
            return statements

        # Generate expected local path
        local_path = os.path.join(product_dir, sanitize(asset.key))
        if not os.path.isdir(local_path):
            computed_extension: Optional[str] = None
            if asset.get("type") not in [None, "", DEFAULT_MIME]:
                computed_extension = guess_extension(asset.get("type") or DEFAULT_MIME)
            if computed_extension is None:
                computed_extension = ""
            output_extension: str = kwargs.get(
                "output_extension",
                getattr(self.config, "output_extension", computed_extension),
            )
            if (
                not isinstance(output_extension, str)
                or len(output_extension) == 0
                or not output_extension.startswith(".")
            ):
                logger.debug("Malformed output extension {}".format(computed_extension))
                output_extension = ""

            if not os.path.isdir(local_path) and not local_path.endswith(
                output_extension
            ):
                local_path = "{}{}".format(local_path.rstrip("/\\"), output_extension)
                if not os.path.isfile(local_path) and os.path.isdir(product_dir):
                    # Find matching file, excluding extension restriction
                    # When asset is a directory, result could be an archive
                    base_path = os.path.join(product_dir, sanitize(asset.key))
                    for file in os.listdir(product_dir):
                        path = os.path.join(product_dir.rstrip("/\\"), file)
                        if os.path.isfile(path) and path.startswith(f"{base_path}."):
                            local_path = path
                            statements["file:local_path"] = local_path
                            self.set_statements(asset, statements, **kwargs)
                            break

        statements["file:local_path"] = local_path

        return statements

    @final
    def check_cache(self, asset: Asset, **kwargs: Any) -> Optional[dict[str, Any]]:
        """Get asset cached download path

        :param asset: The asset to check in the download cache
        :param kwargs: Additional keyword arguments
        :returns: The asset statements if local path exists and is valid, otherwise None
        """
        # Gather current asset statements
        statements = self.get_statements(asset, **kwargs)

        local_path = statements.get("file:local_path")
        if isinstance(local_path, str) and (
            os.path.isfile(local_path) or os.path.isdir(local_path)
        ):
            logger.debug(
                "Asset {} already downloaded at {}".format(asset.key, local_path)
            )
            return statements

        if asset.key == "download_link":
            return self._migrate_legacy_record(asset, **kwargs)

        return None

    def _migrate_legacy_record(
        self, asset: Asset, **kwargs: Any
    ) -> Optional[dict[str, Any]]:
        """Convert a legacy product-level download record into ``download_link`` asset statements.

        Products downloaded with eodag < v5 have a ``.downloaded/<md5>`` record file instead of
        asset statements.

        :param asset: The ``download_link`` asset
        :param kwargs: Additional keyword arguments
        :returns: The asset statements if a legacy download was found, otherwise None
        """
        product = asset.product
        output_dir, statement_dir = self._prepare_directories(**kwargs)
        record_names = [self.generate_record_hash(product)]
        if href := asset.get("href"):
            record_names.append(hashlib.md5(href.encode("utf-8")).hexdigest())
        record_file = next(
            (
                path
                for name in record_names
                if os.path.isfile(path := os.path.join(statement_dir, name))
            ),
            None,
        )
        if record_file is None:
            return None

        fs_path, fs_dir_path, fs_dir_path_without_suffix = self._product_output_paths(
            product, output_dir, self._output_extension(**kwargs)
        )
        path_obj = Path(fs_path)
        candidates: list[Union[Path, str]] = [
            *path_obj.parent.glob(f"{glob.escape(path_obj.stem)}.*"),
            fs_path,
            fs_dir_path,
            fs_dir_path_without_suffix,
        ]
        local_path = next((str(p) for p in candidates if os.path.exists(p)), None)
        os.remove(record_file)
        if local_path is None:
            logger.debug(f"Legacy record {record_file} found but not the actual file")
            return None

        logger.debug(f"Legacy download record {record_file} migrated to {asset.key}")
        statements = {**asset.as_dict(), "file:local_path": local_path}
        self.set_statements(asset, statements, **kwargs)
        return statements

    def _select_assets(
        self,
        product: EOProduct,
        asset_filter: str | None = None,
        roles: list[str] | None = None,
    ) -> list[Asset]:
        """Select the product assets to download.

        Without filter, only the ``download_link`` asset is selected if it exists, otherwise all assets.

        :param product: The EO product to download
        :param asset_filter: (optional) regex filter on asset keys
        :returns: The assets to download
        """
        if (
            asset_filter is None
            and roles is None
            and (download_link := product.assets.get("download_link")) is not None
        ):
            return [download_link]
        return product.assets.get_values(asset_filter or "", roles=roles)

    def _output_extension(self, **kwargs: Any) -> str:
        """Get the configured output extension"""
        return str(
            kwargs.get("output_extension")
            or getattr(self.config, "output_extension", "")
        )

    def _product_output_paths(
        self, product: EOProduct, output_dir: str, output_extension: str
    ) -> tuple[str, str, str]:
        """Get the product output paths.

        :param product: The EO product
        :param output_dir: The output directory
        :param output_extension: The output extension
        :returns: file path, directory path and directory path without collision avoidance suffix
        """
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
        # path without collision suffix that may be used as path dir
        fs_path_without_suffix = os.path.join(
            prefix, f"{sanitized_title}{output_extension}"
        )
        fs_dir_path_without_suffix = (
            fs_path_without_suffix.replace(output_extension, "")
            if output_extension
            else fs_path_without_suffix
        )
        return fs_path, fs_dir_path, fs_dir_path_without_suffix

    @staticmethod
    def _local_product_path(product: EOProduct) -> Optional[str]:
        """Get the product local path if it is already available on the filesystem"""
        if (
            product.location.startswith("file:")
            and product.location != product.remote_location
        ):
            fs_path = uri_to_path(product.location)
            # The fs path of a product is either a file (if 'extract' config is False) or a directory
            if os.path.isfile(fs_path) or os.path.isdir(fs_path):
                logger.info(
                    f"Product already present on this platform. Identifier: {fs_path}",
                )
                return fs_path
        return None

    def _product_output_path(
        self, product: EOProduct, **kwargs: Unpack[DownloadConf]
    ) -> str:
        """Get the output file path of the product ``download_link``, creating the output directory.

        :param product: The EO product to download
        :param kwargs: download additional kwargs
        :returns: The output file path
        """
        output_dir, _ = self._prepare_directories(**kwargs)
        fs_path, _, _ = self._product_output_paths(
            product, output_dir, self._output_extension(**kwargs)
        )
        return fs_path

    def _cached_download_link(
        self,
        product: EOProduct,
        progress_callback: Optional[ProgressCallback] = None,
        **kwargs: Unpack[DownloadConf],
    ) -> Optional[str]:
        """Get the local path of the product if its ``download_link`` asset was already downloaded.

        A cached archive is finalized (extracted if configured) and ``product.location`` is updated.

        :param product: The EO product to download
        :param progress_callback: (optional) A progress callback
        :param kwargs: download additional kwargs
        :returns: The product local path, or ``None`` if it was not downloaded yet
        """
        if fs_path := self._local_product_path(product):
            return fs_path
        if (download_link := product.assets.get("download_link")) is None:
            return None
        per_asset_kwargs = {k: v for k, v in kwargs.items() if k != "asset"}
        if not (statements := self.check_cache(download_link, **per_asset_kwargs)):
            return None

        local_path = str(statements["file:local_path"])
        logger.info(f"Product already downloaded: {local_path}")
        if os.path.isfile(local_path):
            local_path = self._finalize(
                local_path, progress_callback=progress_callback, **kwargs
            )
        if local_path != statements["file:local_path"]:
            self._record_download_link(product, local_path, **kwargs)
        product.location = path_to_uri(local_path)
        return local_path

    def _record_download_link(
        self, product: EOProduct, product_path: str, **kwargs: Unpack[DownloadConf]
    ) -> None:
        """Record the local path of the downloaded product ``download_link`` asset.

        :param product: The downloaded EO product
        :param product_path: The product local path
        :param kwargs: download additional kwargs
        """
        if (download_link := product.assets.get("download_link")) is not None:
            per_asset_kwargs = {k: v for k, v in kwargs.items() if k != "asset"}
            self.set_statements(
                download_link,
                {**download_link.as_dict(), "file:local_path": product_path},
                **per_asset_kwargs,
            )
        product.location = path_to_uri(product_path)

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
        product_path, _ = os.path.splitext(fs_path)
        product_path_exists = os.path.exists(product_path)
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
            logger.info(
                f"Extraction cancelled, destination directory already exists and is not empty: {product_path}"
            )
            progress_callback(1, total=1)
            return product_path
        output_dir = kwargs.pop("output_dir", None) or self.config.output_dir

        if not os.path.exists(product_path):
            logger.info("Extraction activated")
            progress_callback.desc = (
                f"Extracting files from {os.path.basename(fs_path)}"
            )
            progress_callback.refresh()

            product_dir = os.path.join(output_dir, product_path)
            tmp_dir = tempfile.TemporaryDirectory()
            extraction_dir = os.path.join(tmp_dir.name, os.path.basename(product_dir))

            extract_complete = False
            fs_path_lower = fs_path.lower()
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
                product_extraction_path = self._resolve_archive_depth(extraction_dir)
                if os.path.isfile(product_extraction_path) and not os.path.isdir(
                    product_dir
                ):
                    os.makedirs(product_dir)
                shutil.move(product_extraction_path, product_dir)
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
                product_extraction_path = self._resolve_archive_depth(extraction_dir)
                if os.path.isfile(product_extraction_path) and not os.path.isdir(
                    product_dir
                ):
                    os.makedirs(product_dir)
                shutil.move(product_extraction_path, product_dir)
                extract_complete = True
            else:
                progress_callback(1, total=1)

            tmp_dir.cleanup()

            if delete_archive and os.path.isfile(fs_path) and extract_complete:
                logger.info(f"Deleting archive {os.path.basename(fs_path)}")
                os.unlink(fs_path)
            elif os.path.isfile(fs_path):
                logger.info(
                    f"Archive deletion is deactivated, keeping {os.path.basename(fs_path)}"
                )
        else:
            progress_callback(1, total=1)

        # close progress bar if needed
        if close_progress_callback:
            progress_callback.close()

        return product_path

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
                or len(product.assets) > 1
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

    @staticmethod
    def _get_order_status(product: EOProduct, asset: Optional[Asset] = None) -> str:
        """Get the asset ``order:status``

        :param product: The EO product
        :param asset: (optional) The asset carrying the order state
        :returns: The order status, ``succeeded`` if not set
        """
        if asset is None:
            return ONLINE_STATUS
        return asset.get("order:status", ONLINE_STATUS)

    def _order_download_retry(
        self,
        product: EOProduct,
        wait: float,
        timeout: float,
        asset: Optional[Asset] = None,
    ) -> Callable[[Callable[..., T]], Callable[..., T]]:
        """
        Order download retry decorator.

        Retries the wrapped order_download method after ``wait`` minutes if a
        ``NotAvailableError`` exception is thrown until ``timeout`` minutes.

        :param product: The EO product to download
        :param wait: If download fails, wait time in minutes between two download tries
        :param timeout: If download fails, maximum time in minutes before stop retrying
                        to download
        :param asset: (optional) The asset to order/download, carrying the order state
        :returns: decorator
        """
        retried: Union[EOProduct, Asset] = asset if asset is not None else product

        def decorator(order_download: Callable[..., T]) -> Callable[..., T]:
            def download_and_retry(*args: Any, **kwargs: Unpack[DownloadConf]) -> T:
                # initiate retry loop
                start_time = dt.datetime.now()
                stop_time = start_time + dt.timedelta(minutes=timeout)
                retried.next_try = start_time
                retry_count = 0
                not_available_info = "The product could not be downloaded"
                # another output for notebooks
                nb_info = NotebookWidgets()

                # Loop until all products are download or timeout is reached
                while True:
                    datetime_now = dt.datetime.now()

                    if datetime_now >= retried.next_try:
                        retried.next_try += dt.timedelta(minutes=wait)
                        try:
                            download = order_download(*args, **kwargs)
                        except NotAvailableError as e:
                            not_available_info = str(e)
                        else:
                            if (
                                self._get_order_status(product, asset) == ONLINE_STATUS
                            ) or timeout <= 0:
                                return download

                        if not getattr(self.config, "order_enabled", False):
                            raise NotAvailableError(
                                f"Product is not available for download and order is not supported for"
                                f" {self.provider}, {not_available_info}"
                            )

                    stream = getattr(retried, "_stream", None) or getattr(
                        product, "_stream", None
                    )
                    if datetime_now >= retried.next_try and datetime_now < stop_time:
                        wait_seconds: float | int = (
                            datetime_now - retried.next_try + dt.timedelta(minutes=wait)
                        ).seconds
                        retry_count += 1
                        retry_info = (
                            f"[Retry #{retry_count}] Waited {wait_seconds}s, checking order status again"
                            f" (retry every {wait}' for {timeout}')"
                        )
                        logger.info(not_available_info)
                        # Retry-After info from Response header
                        if stream is not None:
                            retry_server_info = stream.headers.get("Retry-After", "")
                            if retry_server_info:
                                logger.debug(
                                    f"[{self.provider} response] Retry-After: {retry_server_info}"
                                )
                        logger.debug(retry_info)
                        nb_info.display_html(retry_info)
                        retried.next_try = datetime_now
                    elif datetime_now < retried.next_try and datetime_now < stop_time:
                        wait_seconds = (retried.next_try - datetime_now).seconds + (
                            retried.next_try - datetime_now
                        ).microseconds / 1e6
                        retry_count += 1
                        retry_info = (
                            f"[Retry #{retry_count}] Waiting {wait_seconds}s until next order status check"
                            f" (retry every {wait}' for {timeout}')"
                        )
                        logger.info(not_available_info)
                        # Retry-After info from Response header
                        if stream is not None:
                            retry_server_info = stream.headers.get("Retry-After", "")
                            if retry_server_info:
                                logger.debug(
                                    f"[{self.provider} response] Retry-After: {retry_server_info}"
                                )
                        logger.debug(retry_info)
                        nb_info.display_html(retry_info)
                        sleep(wait_seconds)
                    elif datetime_now >= stop_time and timeout > 0:
                        order_status = self._get_order_status(product, asset)
                        if asset is None or "order:status" not in asset:
                            order_status = "N/A status"
                        logger.info(not_available_info)
                        raise NotAvailableError(
                            f"{product.properties['title']} is not available ({order_status})"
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
