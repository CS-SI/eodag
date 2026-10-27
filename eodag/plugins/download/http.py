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

import logging
import os
import re
import shutil
import tarfile
import zipfile
from email.message import Message
from itertools import chain
from json import JSONDecodeError
from pathlib import Path
from time import sleep
from typing import TYPE_CHECKING, Any, Iterator, Literal, cast
from urllib.parse import parse_qs, urlparse

import geojson
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
from lxml import etree
from requests import RequestException
from requests.auth import AuthBase
from requests.structures import CaseInsensitiveDict
from typing_extensions import TypedDict
from urllib3.exceptions import InvalidHeader
from urllib3.util import Retry
from zipstream import ZipStream

from eodag.api.product.metadata_mapping import (
    FAILED_STATUS,
    NOT_AVAILABLE,
    OFFLINE_STATUS,
    ONLINE_STATUS,
    STAGING_STATUS,
    mtd_cfg_as_conversion_and_querypath,
    properties_from_json,
    properties_from_xml,
)
from eodag.plugins.download.base import Download
from eodag.utils import (
    DEFAULT_DOWNLOAD_TIMEOUT,
    DEFAULT_DOWNLOAD_WAIT,
    DEFAULT_STREAM_REQUESTS_TIMEOUT,
    HTTP_REQ_TIMEOUT,
    REQ_RETRY_BACKOFF_FACTOR,
    REQ_RETRY_TOTAL,
    USER_AGENT,
    ProgressCallback,
    StreamResponse,
    flatten_top_directories,
    guess_extension,
    guess_file_type,
    parse_header,
    rename_with_version,
    sanitize,
    uri_to_path,
)
from eodag.utils.exceptions import (
    AuthenticationError,
    DownloadError,
    MisconfiguredError,
    NotAvailableError,
    QuotaExceededError,
    TimeOutError,
    ValidationError,
)

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3ServiceResource
    from requests import Response

    from eodag.api.product import Asset, EOProduct  # type: ignore
    from eodag.config import PluginConfig
    from eodag.types.download_args import DownloadConf
    from eodag.utils import Unpack

logger = logging.getLogger("eodag.download.http")

# order fields parsed from provider responses that are stored on the ordered asset
ORDER_ASSET_FIELDS = (
    "order:",
    "eodag:order_",
    "eodag:download_",
    "eodag:status_link",
    "eodag:search_link",
    "eodag:combined_order_id",
)

# hop-by-hop / transport-specific headers that must not be forwarded from the
# provider's response to the eodag client
EXCLUDED_RESPONSE_HEADERS = {
    "connection",
    "content-encoding",
    "content-length",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
}


class HTTPDownload(Download):
    """HTTPDownload plugin. Handles product download over HTTP protocol

    :param provider: provider name
    :param config: Download plugin configuration:

        * :attr:`~eodag.config.PluginConfig.type` (``str``) (**mandatory**): ``HTTPDownload``
        * :attr:`~eodag.config.PluginConfig.base_uri` (``str``): default endpoint url
        * :attr:`~eodag.config.PluginConfig.method` (``str``): HTTP request method for the download request (``GET`` or
          ``POST``); default: ``GET``
        * :attr:`~eodag.config.PluginConfig.extract` (``bool``): if the content of the downloaded file should be
          extracted; default: ``True``
        * :attr:`~eodag.config.PluginConfig.auth_error_code` (``int``): which error code is returned in case of an
          authentication error
        * :attr:`~eodag.config.PluginConfig.dl_url_params` (``dict[str, Any]``): parameters to be
          added to the query params of the request
        * :attr:`~eodag.config.PluginConfig.archive_depth` (``int``): level in extracted path tree where to find data;
          default: ``1``
        * :attr:`~eodag.config.PluginConfig.flatten_top_dirs` (``bool``): if the directory structure should be
          flattened; default: ``True``
        * :attr:`~eodag.config.PluginConfig.timeout` (``int``): time to wait until request timeout in seconds;
          default: ``5``
        * :attr:`~eodag.config.PluginConfig.retry_total` (``int``): number of retries for HTTP 429 responses;
          default: ``3``
        * :attr:`~eodag.config.PluginConfig.retry_backoff_factor` (``int``): factor for exponential fallback delays
          after the initial ``0.5`` second wait; default: ``2``. A valid ``Retry-After`` response header takes
          precedence; fallback delays are capped by urllib3.
        * :attr:`~eodag.config.PluginConfig.ssl_verify` (``bool``): if the ssl certificates should be verified in
          requests; default: ``True``
        * :attr:`~eodag.config.PluginConfig.no_auth_download` (``bool``): if the download should be done without
          authentication; default: ``True``
        * :attr:`~eodag.config.PluginConfig.order_enabled` (``bool``): if the product has to be ordered to download it;
          if this parameter is set to true, an ``eodag:order_link`` has to be added to the orderable assets in the
          ``assets_mapping`` of the search plugin used for the provider; default: ``False``
        * :attr:`~eodag.config.PluginConfig.order_method` (``str``): HTTP request method for the order request (``GET``
          or ``POST``); default: ``GET``
        * :attr:`~eodag.config.PluginConfig.order_headers` (``[dict[str, str]]``): headers to be added to the order
          request
        * :attr:`~eodag.config.PluginConfig.order_on_response` (:class:`~eodag.config.PluginConfig.OrderOnResponse`):
                    ``asset_mapping`` updates the ordered asset, using fields like ``order:id``,
                    ``eodag:status_link`` and ``href``;
                    ``metadata_mapping`` updates product properties from the order response
        * :attr:`~eodag.config.PluginConfig.order_status` (:class:`~eodag.config.PluginConfig.OrderStatus`):
          configuration to handle the order status; contains information which method to use, how the response data is
          interpreted, which status corresponds to success, ordered and error and what should be done on success.
        * :attr:`~eodag.config.PluginConfig.products` (``dict[str, dict[str, Any]``): collection specific config; the
          keys are the collections, the values are dictionaries which can contain the key
          :attr:`~eodag.config.PluginConfig.extract` to overwrite the provider config for a specific collection

    """

    def __init__(self, provider: str, config: PluginConfig) -> None:
        super(HTTPDownload, self).__init__(provider, config)

    def _order_assets(
        self,
        product: EOProduct,
        assets: list[Asset],
        auth: AuthBase | None,
        wait: float,
        timeout: float,
    ) -> None:
        """Order the given assets that are orderable and not online yet, and poll their status

        :param product: The EO product
        :param assets: The assets to order
        :param auth: (optional) authenticated object
        :param wait: Wait time in minutes between two order status check
        :param timeout: Maximum time in minutes before stop checking order status
        """
        for asset in assets:
            if asset.get("order:status", ONLINE_STATUS) == ONLINE_STATUS or not (
                "eodag:order_link" in asset or asset.get("eodag:status_link")
            ):
                continue
            self._order_download_retry(product, wait, timeout, asset)(
                self._order_request
            )(asset, auth)

    def _use_assets(self, product: EOProduct, **kwargs: Unpack[DownloadConf]) -> bool:
        """Whether to download product assets instead of its ``download_link``

        :param product: The EO product to download
        :param kwargs: download additional kwargs
        :returns: ``True`` if assets must be downloaded one by one
        """
        if len(product.assets) == 0:
            return False
        if kwargs.get("asset") is not None or kwargs.get("roles") is not None:
            return True
        return product.assets.get(
            "download_link"
        ) is None and not self._should_ignore_assets(product)

    def _order(
        self,
        asset: Asset,
        auth: AuthBase | None = None,
    ) -> dict[str, Any] | None:
        """Send asset order request.

        It will be executed once before the download retry loop, if the asset is orderable
        and has an ``eodag:order_link``.
        Asset ordering can be configured using the following download plugin parameters:

            - :attr:`~eodag.config.PluginConfig.order_enabled`: Wether order is enabled or not (may not use this method
              if no ``eodag:order_link`` exists)

            - :attr:`~eodag.config.PluginConfig.order_method`: (optional) HTTP request method, GET (default) or POST

            - :attr:`~eodag.config.PluginConfig.order_on_response`: (optional) things to do with obtained order
              response:

              - *asset_mapping*: edit or add fields on the ordered asset
              - *metadata_mapping*: edit or add product properties

        Asset fields used for order:

            - **eodag:order_link**: order request URL

        :param asset: The asset to order
        :param auth: (optional) authenticated object
        :returns: the returned json status response
        """
        product = asset.product
        asset["order:status"] = STAGING_STATUS

        order_method = getattr(self.config, "order_method", "GET").upper()
        ssl_verify = getattr(self.config, "ssl_verify", True)
        timeout = getattr(self.config, "timeout", HTTP_REQ_TIMEOUT)
        OrderKwargs = TypedDict(
            "OrderKwargs", {"json": dict[str, Any | list[str]]}, total=False
        )
        order_kwargs: OrderKwargs = {}
        if order_method == "POST":
            # separate url & parameters
            parts = urlparse(str(asset["eodag:order_link"]))
            query_dict = {}
            # `parts.query` may be a JSON with query strings as one of values. If `parse_qs` is executed as first step,
            # the resulting `query_dict` would be erroneous.
            try:
                query_dict = geojson.loads(parts.query)
            except JSONDecodeError:
                try:
                    # due to the fact how metadata formatting works, there might be 2 {} around the string
                    query_dict = geojson.loads(parts.query[1:-1])
                except JSONDecodeError:
                    if parts.query:
                        query_dict = parse_qs(parts.query)
            order_url = parts._replace(query="").geturl()
            if query_dict:
                order_kwargs["json"] = query_dict
        else:
            order_url = asset["eodag:order_link"]
            order_kwargs = {}

        headers = {**getattr(self.config, "order_headers", {}), **USER_AGENT}
        try:
            with requests.request(
                method=order_method,
                url=order_url,
                auth=auth,
                timeout=timeout,
                headers=headers,
                verify=ssl_verify,
                **order_kwargs,
            ) as response:
                logger.debug(f"{order_method} {order_url} {headers} {order_kwargs}")
                try:
                    response.raise_for_status()
                    ordered_message = response.text
                    logger.debug(ordered_message)
                    asset["order:status"] = STAGING_STATUS
                except RequestException as e:
                    self._check_auth_exception(e)
                    QuotaExceededError.raise_if_quota_exceeded(e, self.provider)
                    msg = f"{product.properties['title']} could not be ordered"
                    if e.response is not None and e.response.status_code == 400:
                        asset["order:status"] = FAILED_STATUS
                        raise ValidationError.from_error(e, msg) from e
                    else:
                        raise DownloadError.from_error(e, msg) from e

                return self.order_response_process(response, asset)
        except requests.exceptions.Timeout as exc:
            raise TimeOutError(exc, timeout=timeout) from exc

    @staticmethod
    def _update_from_order(
        asset: Asset, asset_fields: dict[str, Any], product_fields: dict[str, Any]
    ) -> None:
        """Update the ordered asset and its product from their respective mappings.

        :param asset: The ordered asset
        :param asset_fields: Fields parsed from the asset mapping
        :param product_fields: Fields parsed from the metadata mapping
        """
        asset.update(
            {
                key: str(value) if key == "order:id" else value
                for key, value in asset_fields.items()
                if not key.startswith("_") and value != NOT_AVAILABLE
            }
        )
        asset.product.properties.update(
            {
                key: value
                for key, value in product_fields.items()
                if not key.startswith("_") and value != NOT_AVAILABLE
            }
        )

    def order_response_process(
        self, response: Response, asset: Asset
    ) -> dict[str, Any] | None:
        """Process order response

        :param response: The order response
        :param asset: The ordered asset
        :returns: the returned json status response
        """
        on_response_config = getattr(self.config, "order_on_response", {})
        on_response_am = on_response_config.get("asset_mapping", {})
        on_response_mm = on_response_config.get("metadata_mapping", {})
        on_response_mapping = {**on_response_mm, **on_response_am}
        if not on_response_mapping:
            return None

        logger.debug("Parsing order response to update asset order fields")
        on_response_mm_jsonpath = mtd_cfg_as_conversion_and_querypath(
            on_response_mapping,
        )

        json_response = response.json()

        properties_update = properties_from_json(
            {"json": json_response, "headers": response.headers},
            on_response_mm_jsonpath,
        )
        self._update_from_order(
            asset,
            {
                key: properties_update[key]
                for key in on_response_am
                if key in properties_update
            },
            {
                key: properties_update[key]
                for key in on_response_mm
                if key in properties_update
            },
        )
        product = asset.product
        # the job id becomes the product id for EcmwfSearch products
        if "ORDERABLE" in product.properties.get("id", ""):
            product.properties["id"] = asset.get("order:id", product.properties["id"])
            product.properties["title"] = (
                (product.collection or product.provider).upper()
                + "_"
                + product.properties["id"]
            )

        return json_response

    def _order_status(  # noqa: C901
        self,
        asset: Asset,
        auth: AuthBase | None = None,
    ) -> None:
        """Send asset order status request.

        It will be executed before each download retry.
        Asset order status request can be configured using the following download plugin parameters:

            - :attr:`~eodag.config.PluginConfig.order_status`: :class:`~eodag.config.PluginConfig.OrderStatus`

        In both ``order_status`` and ``order_status.on_success``, ``asset_mapping`` updates the ordered asset
        and ``metadata_mapping`` updates product properties. Both mappings are parsed together so their
        placeholders can reference each other.

        Asset fields used for order status:

            - **eodag:status_link**: order status request URL

        :param asset: The ordered asset
        :param auth: (optional) authenticated object
        """
        product = asset.product

        status_config = getattr(self.config, "order_status", {})
        success_code: int | None = status_config.get("success", {}).get("http_code")

        timeout = getattr(self.config, "timeout", HTTP_REQ_TIMEOUT)

        def _request(
            url: str,
            method: str = "GET",
            headers: dict[str, Any] | None = None,
            json: Any | None = None,
            timeout: int = HTTP_REQ_TIMEOUT,
        ) -> Response:
            """Send request and handle allow redirects"""

            logger.debug(f"{method} {url} {headers} {json}")
            try:
                response = requests.request(
                    method=method,
                    url=url,
                    auth=auth,
                    timeout=timeout,
                    headers={**(headers or {}), **USER_AGENT},
                    allow_redirects=False,  # Redirection is manually handled
                    json=json,
                )
                logger.debug(
                    f"Order download status request responded with {response.status_code}"
                )

                response.raise_for_status()  # Raise an exception if status code indicates an error

                # Handle redirection (if needed)
                if (
                    300 <= response.status_code < 400
                    and response.status_code != success_code
                ):
                    # cf: https://www.rfc-editor.org/rfc/rfc9110.html#name-303-see-other
                    if response.status_code == 303:
                        method = "GET"
                    if new_url := response.headers.get("Location"):
                        return _request(new_url, method, headers, json, timeout)
                return response
            except requests.exceptions.Timeout as exc:
                raise TimeOutError(exc, timeout=timeout) from exc

        status_request: dict[str, Any] = status_config.get("request", {})
        status_request_method = str(status_request.get("method", "GET")).upper()

        if status_request_method == "POST":
            # separate url & parameters
            parts = urlparse(str(asset["eodag:status_link"]))
            status_url = parts._replace(query="").geturl()
            query_dict = parse_qs(parts.query)
            if not query_dict and parts.query:
                query_dict = geojson.loads(parts.query)
            json_data = query_dict if query_dict else None
        else:
            status_url = asset["eodag:status_link"]
            json_data = None

        # check header for success before full status request
        skip_parsing_status_response = False
        status_dict: dict[str, Any] = {}
        config_on_success: dict[str, Any] = status_config.get("on_success", {})
        on_success_am = config_on_success.get("asset_mapping", {})
        on_success_mm = config_on_success.get("metadata_mapping", {})
        on_success_mapping = {**on_success_mm, **on_success_am}

        status_response_content_needed = any(
            "$.json" in str(value) for value in on_success_mapping.values()
        )

        if success_code:
            try:
                response = _request(
                    status_url,
                    "HEAD",
                    status_request.get("headers"),
                    json_data,
                    timeout,
                )
                if (
                    response.status_code == success_code
                    and not status_response_content_needed
                ):
                    # success and no need to get status response content
                    skip_parsing_status_response = True
            except RequestException as e:
                logger.debug(e)

        if not skip_parsing_status_response:
            # status request
            try:
                response = _request(
                    status_url,
                    status_request_method,
                    status_request.get("headers"),
                    json_data,
                    timeout,
                )
                if (
                    response.status_code == success_code
                    and not status_response_content_needed
                ):
                    # success and no need to get status response content
                    skip_parsing_status_response = True
            except RequestException as e:
                msg = (
                    f"{product.properties.get('title') or product.properties.get('id') or product} "
                    "order status could not be checked"
                )
                if e.response is not None and e.response.status_code == 400:
                    raise ValidationError.from_error(e, msg) from e
                else:
                    raise DownloadError.from_error(e, msg) from e

        if not skip_parsing_status_response:
            # status request
            json_response = response.json()
            if not isinstance(json_response, dict):
                raise RequestException("response content is not a dict")
            status_dict = json_response

            status_am = status_config.get("asset_mapping", {})
            status_mm = status_config.get("metadata_mapping", {})
            status_mapping = {**status_mm, **status_am}
            status_mm_jsonpath = (
                mtd_cfg_as_conversion_and_querypath(
                    status_mapping,
                )
                if status_mapping
                else {}
            )
            logger.debug("Parsing order status response")
            status_dict = properties_from_json(
                {"json": response.json(), "headers": response.headers},
                status_mm_jsonpath,
            )

            # display progress percentage
            if "_order_percent" in status_dict:
                status_percent = str(status_dict["_order_percent"])
                if status_percent.isdigit():
                    status_percent += "%"
                logger.info(
                    f"{product.properties['title']} order status: {status_percent}"
                )

            self._update_from_order(
                asset,
                {key: status_dict[key] for key in status_am if key in status_dict},
                {key: status_dict[key] for key in status_mm if key in status_dict},
            )

            order_status = status_dict.get("_order_status")

            status_message = status_dict.get(
                "eodag:order_message", f"request status: {order_status}"
            )

            # handle status error
            errors: dict[str, Any] = status_config.get("error", {})
            if errors and errors.items() <= status_dict.items():
                asset["order:status"] = FAILED_STATUS
                raise DownloadError(
                    f"Provider {product.provider} returned: {status_dict.get('error_message', status_message)}"
                )

        asset["order:status"] = STAGING_STATUS

        success_status: str | None = status_config.get("success", {}).get(
            "_order_status"
        )
        # if not success
        if (success_status and success_status != status_dict.get("_order_status")) or (
            success_code and success_code != response.status_code
        ):
            return None

        if not config_on_success:
            # Nothing left to do
            asset["order:status"] = ONLINE_STATUS
            return None

        # need search on success ?
        if config_on_success.get("need_search"):
            logger.debug(f"Search for new location: {asset['eodag:search_link']}")
            try:
                response = _request(asset["eodag:search_link"], timeout=timeout)
            except RequestException as e:
                logger.warning(
                    "%s order status could not be checked, request returned %s",
                    product.properties["title"],
                    e,
                )
                msg = f"{product.properties['title']} order status could not be checked"
                if e.response is not None and e.response.status_code == 400:
                    raise ValidationError.from_error(e, msg) from e
                else:
                    raise DownloadError.from_error(e, msg) from e

        result_type = config_on_success.get("result_type", "json")
        result_entry = config_on_success.get("results_entry")

        if result_type == "xml" and not result_entry:
            raise MisconfiguredError(
                "order_status.on_success.results_entry is required for XML responses"
            )
        if result_type != "xml" and result_entry:
            msg = (
                f"order_status.on_success.results_entry {result_entry!r} "
                "is not supported for JSON responses"
            )
            raise NotImplementedError(msg)

        on_success_mm_querypath = (
            mtd_cfg_as_conversion_and_querypath(on_success_mapping)
            if on_success_mapping
            else {}
        )
        try:
            if result_type == "xml":
                root_node = etree.fromstring(response.content)
                namespaces = {k or "ns": v for k, v in root_node.nsmap.items()}
                results = [
                    etree.tostring(entry)
                    for entry in root_node.xpath(
                        cast(str, result_entry),
                        namespaces=namespaces,
                    )
                ]
                if len(results) != 1:
                    raise DownloadError(
                        "Could not get a single result after order success for "
                        f"{asset['eodag:search_link']} request. "
                        f"Please search and download {product} again"
                    )
                assert isinstance(results, list), "results must be in a list"
                # single result
                result = results[0]
                if on_success_mm_querypath:
                    properties_update = properties_from_xml(
                        result,
                        on_success_mm_querypath,
                    )
                else:
                    properties_update = {}
            else:
                json_response = (
                    response.json()
                    if status_response_content_needed
                    and (
                        "application/json" in response.headers.get("Content-Type", "")
                        or "application/geo+json"
                        in response.headers.get("Content-Type", "")
                    )
                    else {}
                )
                if on_success_mm_querypath:
                    logger.debug(
                        "Parsing on-success metadata-mapping using order status response"
                    )
                    properties_update = properties_from_json(
                        {"json": json_response, "headers": response.headers},
                        on_success_mm_querypath,
                    )
                else:
                    properties_update = {}
            asset_update = {
                key: properties_update[key]
                for key in on_success_am
                if key in properties_update
            }
            product_update = {
                key: properties_update[key]
                for key in on_success_mm
                if key in properties_update
            }
            self._update_from_order(asset, asset_update, product_update)
            if "href" not in asset_update:
                self.order_response_process(response, asset)
        except Exception as e:
            asset["order:status"] = FAILED_STATUS
            if isinstance(e, DownloadError):
                raise
            logger.debug(e)
            raise DownloadError(
                f"Could not parse result after order success. Please search and download {product} again"
            ) from e

        asset["order:status"] = ONLINE_STATUS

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
        """Download a product using HTTP protocol.

        Without asset filter, the ``download_link`` asset is downloaded if it exists (and extracted if it
        is an archive), otherwise all the product assets are downloaded.
        """
        if auth is not None and not isinstance(auth, AuthBase):
            raise MisconfiguredError(f"Incompatible auth plugin: {type(auth)}")

        if progress_callback is None:
            logger.info(
                "Progress bar unavailable, please call product.download() instead of plugin.download()"
            )
            progress_callback = ProgressCallback(disable=True)

        if fs_path := self._local_product_path(product):
            return fs_path

        assets = self._select_assets(
            product, kwargs.get("asset"), roles=kwargs.get("roles")
        )
        if not assets:
            raise NotAvailableError(f"No asset available for download in {product}")

        if len(assets) == 1 and assets[0].key == "download_link":
            return self._download_link(
                product, assets[0], auth, progress_callback, wait, timeout, **kwargs
            )

        fs_path = self._download_assets(
            product,
            assets,
            auth,
            progress_callback,
            executor,
            wait,
            timeout,
            **kwargs,
        )
        return fs_path

    def _download_link(
        self,
        product: EOProduct,
        download_link: Asset,
        auth: AuthBase | None,
        progress_callback: ProgressCallback,
        wait: float,
        timeout: float,
        **kwargs: Unpack[DownloadConf],
    ) -> str:
        """Download the ``download_link`` asset as a single file, extracted if it is an archive.

        :param product: The EO product to download
        :param download_link: The ``download_link`` asset
        :param auth: (optional) authenticated object
        :param progress_callback: A progress callback
        :param wait: If download fails, wait time in minutes between two download tries
        :param timeout: If download fails, maximum time in minutes before stop retrying
        :param kwargs: download additional kwargs
        :returns: The absolute path to the downloaded product
        """
        if cached_path := self._cached_download_link(
            product, progress_callback=progress_callback, **kwargs
        ):
            return cached_path
        fs_path = self._product_output_path(product, **kwargs)

        @self._order_download_retry(product, wait, timeout, download_link)
        def download_request(
            product: EOProduct,
            auth: AuthBase,
            progress_callback: ProgressCallback,
            wait: float,
            timeout: float,
            **kwargs: Unpack[DownloadConf],
        ) -> os.PathLike:
            is_empty = True
            chunk_iterator = self._raw_stream_download(
                product, download_link, auth, progress_callback, **kwargs
            )
            ext = Path(product.filename).suffix
            path = Path(fs_path).with_suffix(ext)
            if "ORDERABLE" in path.stem and product.properties.get("title"):
                path = path.with_stem(sanitize(product.properties["title"]))

            with open(path, "wb") as fhandle:
                for chunk in chunk_iterator:
                    is_empty = False
                    progress_callback(len(chunk))
                    fhandle.write(chunk)
            product._stream.close()  # Closing response stream

            if is_empty:
                raise DownloadError(f"product {product.properties['id']} is empty")
            # make sure storage status is online
            download_link["order:status"] = ONLINE_STATUS

            return path

        path = download_request(
            product, auth, progress_callback, wait, timeout, **kwargs
        )

        if os.path.isfile(path) and not (
            zipfile.is_zipfile(path) or tarfile.is_tarfile(path)
        ):
            product_path = os.path.join(
                os.path.dirname(path),
                sanitize(product.properties["title"]),
            )
            if os.path.isfile(product_path):
                rename_with_version(product_path)
            if not os.path.isdir(product_path):
                os.makedirs(product_path)
            shutil.move(path, product_path)
        else:
            product_path = self._finalize(
                str(path),
                progress_callback=progress_callback,
                **kwargs,
            )

        self._record_download_link(product, product_path, **kwargs)
        return product_path

    def _check_stream_size(self, product: EOProduct, asset: Asset | None = None) -> int:
        stream_size = int(product._stream.headers.get("content-length", 0))
        order_status = self._get_order_status(product, asset)
        if stream_size == 0 and order_status != ONLINE_STATUS:
            raise NotAvailableError(
                "%s(initially %s) ordered, got: %s"
                % (
                    product.properties["title"],
                    order_status,
                    product._stream.reason,
                )
            )
        return stream_size

    def _check_product_filename(self, product: EOProduct) -> str:
        filename = None
        asset_content_disposition = product._stream.headers.get("Content-Disposition")
        if asset_content_disposition:
            filename = cast(
                str | None,
                parse_header(asset_content_disposition).get_param("filename", None),
            )
        if not filename:
            # default filename extracted from path
            filename = os.path.basename(product._stream.url)

            # remove http get params and anchors
            filename = filename.split("?")[0]
            filename = filename.split("#")[0]

            filename_extension = os.path.splitext(filename)[1]
            if not filename_extension:
                if content_type := getattr(product, "headers", {}).get("Content-Type"):
                    ext = guess_extension(content_type)
                    if ext:
                        filename += ext
        return filename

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
        Returns dictionary of :class:`~fastapi.responses.StreamingResponse` keyword-arguments.
        It contains a generator to streamed download chunks and the response headers.

        :param product: The EO product to download
        :param auth: (optional) authenticated object
        :param progress_callback: (optional) A progress callback
        :param wait: (optional) If download fails, wait time in minutes between two download tries
        :param timeout: (optional) If download fails, maximum time in minutes before stop retrying
                        to download
        :param kwargs: `output_dir` (str), `extract` (bool), `delete_archive` (bool)
                        and `dl_url_params` (dict) can be provided as additional kwargs
                        and will override any other values defined in a configuration
                        file or with environment variables.
        :returns: Dictionary of :class:`~fastapi.responses.StreamingResponse` keyword-arguments
        """
        if auth is not None and not isinstance(auth, AuthBase):
            raise MisconfiguredError(f"Incompatible auth plugin: {type(auth)}")

        assets_values = self._select_assets(
            product, kwargs.get("asset"), roles=kwargs.get("roles")
        )
        if not assets_values:
            raise NotAvailableError(f"No asset available for download in {product}")

        if len(assets_values) == 1 and assets_values[0].key == "download_link":
            chunk_iterator = self._raw_stream_download(
                product, assets_values[0], auth, None, **kwargs
            )

            # start reading chunks to set product.headers
            try:
                first_chunk = next(chunk_iterator)
            except StopIteration:
                # product is empty file
                logger.error("product %s is empty", product.properties["id"])
                raise NotAvailableError(
                    f"product {product.properties['id']} is empty"
                ) from None

            return StreamResponse(
                content=chain(iter([first_chunk]), chunk_iterator),
                headers=getattr(product, "headers", {}),
                filename=getattr(product, "filename", None),
                size=assets_values[0].get("file:size") or None,
            )

        self._order_assets(product, assets_values, auth, wait, timeout)
        executor = ThreadPoolExecutor(
            max_workers=getattr(self.config, "max_workers", None)
        )
        with executor:
            assets_stream_list = self._raw_stream_download_assets(
                product,
                executor,
                auth,
                None,
                assets_values,
                **kwargs,
            )

        # single asset
        if len(assets_stream_list) == 1:
            asset_stream = assets_stream_list[0]
            if assets_values[0].get("type"):
                asset_stream.headers["Content-Type"] = assets_values[0]["type"]
            return asset_stream

        # multiple assets in zip
        outputs_filename = (
            sanitize(product.properties["title"])
            if "title" in product.properties
            else sanitize(product.properties.get("id", "download"))
        )

        # do not use global size if one of the assets has no size
        missing_length = any(not asset.get("file:size") for asset in assets_values)

        zip_stream = ZipStream(sized=True) if not missing_length else ZipStream()
        for asset_stream in assets_stream_list:
            zip_stream.add(
                asset_stream.content,
                arcname=asset_stream.arcname,
                size=asset_stream.size,
            )

        zip_length = len(zip_stream) if not missing_length else None

        return StreamResponse(
            content=zip_stream,
            media_type="application/zip",
            filename=f"{outputs_filename}.zip",
            size=zip_length,
        )

    def _check_auth_exception(self, e: RequestException | None) -> None:
        # check if error is identified as auth_error in provider conf
        auth_errors = getattr(self.config, "auth_error_code", [None])
        if not isinstance(auth_errors, list):
            auth_errors = [auth_errors]
        response_text = (
            e.response.text.strip() if e is not None and e.response is not None else ""
        )
        if (
            e is not None
            and e.response is not None
            and e.response.status_code in auth_errors
        ):
            raise AuthenticationError(
                f"Please check your credentials for {self.provider}.",
                f"HTTP Error {e.response.status_code} returned.",
                response_text,
            )

    def _process_exception(
        self,
        e: RequestException | None,
        product: EOProduct,
        ordered_message: str,
        asset: Asset | None = None,
    ) -> None:
        self._check_auth_exception(e)
        if e is not None:
            QuotaExceededError.raise_if_quota_exceeded(e, self.provider)
        response_text = (
            e.response.text.strip() if e is not None and e.response is not None else ""
        )
        # product not available
        order_status = self._get_order_status(product, asset)
        if order_status != ONLINE_STATUS:
            msg = (
                ordered_message
                if ordered_message and not response_text
                else response_text
            )

            raise NotAvailableError(
                "%s(initially %s) requested, returned: %s"
                % (
                    product.properties["title"],
                    order_status,
                    msg,
                )
            )
        else:
            import traceback as tb

            if e:
                logger.error(
                    "Error while getting resource :\n%s\n%s",
                    tb.format_exc(),
                    response_text,
                )
            else:
                logger.error("Error while getting resource :\n%s", tb.format_exc())

    def _order_request(
        self,
        asset: Asset,
        auth: AuthBase | None,
    ) -> None:
        if "eodag:order_link" in asset and asset.get("order:status") == OFFLINE_STATUS:
            self._order(asset=asset, auth=auth)

        if (
            asset.get("eodag:status_link")
            and asset.get("order:status") != ONLINE_STATUS
        ):
            self._order_status(asset=asset, auth=auth)

    def order(
        self,
        product: EOProduct,
        auth: AuthBase | S3ServiceResource | None = None,
        wait: float = DEFAULT_DOWNLOAD_WAIT,
        timeout: float = DEFAULT_DOWNLOAD_TIMEOUT,
        **kwargs: Unpack[DownloadConf],
    ) -> None:
        """
        Order product assets that are not online yet and poll to check their status

        :param product: The EO product to order
        :param auth: (optional) authenticated object
        :param wait: (optional) Wait time in minutes between two order status check
        :param timeout: (optional) Maximum time in minutes before stop checking
                        order status
        :param kwargs: `asset` (str) regex filter to identify assets to order
        """
        self._order_assets(
            product,
            product.assets.get_values(kwargs.get("asset") or ""),
            auth,  # type: ignore[arg-type]
            wait,
            timeout,
        )

    def _raw_stream_download(
        self,
        product: EOProduct,
        streamed_asset: Asset,
        auth: AuthBase | None = None,
        progress_callback: ProgressCallback | None = None,
        **kwargs: Unpack[DownloadConf],
    ) -> Iterator[Any]:
        """
        Fetches the given asset of a product as a stream and returns a generator yielding
        the chunks of the file

        :param product: product for which the asset should be downloaded
        :param streamed_asset: the asset to download, usually ``download_link``
        :param auth: The configuration of a plugin of type Authentication
        :param progress_callback: A method or a callable object
                                  which takes a current size and a maximum
                                  size as inputs and handle progress bar
                                  creation and update to give the user a
                                  feedback on the download progress
        :param kwargs: additional arguments
        """
        if progress_callback is None:
            logger.info("Progress bar unavailable, please call product.download()")
            progress_callback = ProgressCallback(disable=True)

        ssl_verify = getattr(self.config, "ssl_verify", True)

        ordered_message = ""
        download_link = product.assets.get("download_link")
        # retry handled at download level
        self._order_request(streamed_asset, auth)

        params = kwargs.pop("dl_url_params", None) or getattr(
            self.config, "dl_url_params", {}
        )

        download_method = streamed_asset.get(
            "eodag:download_method"
        ) or product.properties.get("eodag:download_method", "")
        req_method = (
            download_method.lower() or getattr(self.config, "method", "GET").lower()
        )
        url = streamed_asset["href"]
        if req_method == "post":
            # separate url & parameters
            parts = urlparse(url)
            query_dict = parse_qs(parts.query)
            if not query_dict and parts.query:
                query_dict = geojson.loads(parts.query)
            req_url = parts._replace(query="").geturl()
            req_kwargs: dict[str, Any] = {"json": query_dict} if query_dict else {}
        else:
            req_url = url
            req_kwargs = {}

        if req_url.startswith(NOT_AVAILABLE):
            raise NotAvailableError("Download link is not available")

        if getattr(self.config, "no_auth_download", False):
            auth = None

        s = requests.Session()
        # HTTP 429 can indicate rate limiting or a temporary session cap;
        # retry before quota handling.
        retry_total = getattr(self.config, "retry_total", REQ_RETRY_TOTAL)
        retry_backoff_factor = getattr(
            self.config, "retry_backoff_factor", REQ_RETRY_BACKOFF_FACTOR
        )
        retry_strategy = Retry(
            total=retry_total,
            backoff_factor=retry_backoff_factor,
        )
        retry_backoff_max = getattr(
            retry_strategy,
            "backoff_max",
            getattr(retry_strategy, "BACKOFF_MAX", 120),
        )
        retry_tries = retry_total + 1
        for attempt in range(retry_tries):
            try:
                product._stream = s.request(
                    req_method,
                    req_url,
                    stream=True,
                    auth=auth,
                    params=params,
                    headers=USER_AGENT,
                    timeout=DEFAULT_STREAM_REQUESTS_TIMEOUT,
                    verify=ssl_verify,
                    **req_kwargs,
                )
            except requests.exceptions.MissingSchema:
                # location is not a valid url -> product is not available yet
                raise NotAvailableError("Product is not available yet") from None
            try:
                product._stream.raise_for_status()
            except requests.exceptions.Timeout as exc:
                raise TimeOutError(
                    exc, timeout=DEFAULT_STREAM_REQUESTS_TIMEOUT
                ) from exc
            except RequestException as e:
                if e.response is not None and e.response.status_code == 429:
                    if attempt + 1 == retry_tries:
                        self._process_exception(
                            e, product, ordered_message, streamed_asset
                        )
                        msg = f"download of product {product.properties.get('id', 'unknown')} failed"
                        raise DownloadError(msg) from e
                    retry_after_header = e.response.headers.get("Retry-After")
                    try:
                        retry_after = (
                            retry_strategy.parse_retry_after(retry_after_header)
                            if retry_after_header is not None
                            else None
                        )
                    except InvalidHeader:
                        retry_after = None
                    product._stream.close()
                    backoff = 0.5 if attempt == 0 else retry_backoff_factor * 2**attempt
                    sleep(
                        retry_after
                        if retry_after is not None
                        else min(backoff, retry_backoff_max)
                    )
                    continue
                self._process_exception(e, product, ordered_message, streamed_asset)
                msg = f"download of {product.properties.get('id', 'unknown')} is empty"
                raise DownloadError(msg) from e
            else:
                break

        # check if product was ordered
        if getattr(
            product._stream, "status_code", None
        ) is not None and product._stream.status_code == getattr(
            self.config, "order_status", {}
        ).get("ordered", {}).get("http_code"):
            streamed_asset["order:status"] = STAGING_STATUS
            self._process_exception(None, product, ordered_message, streamed_asset)
        stream_size = self._check_stream_size(product, streamed_asset) or None

        product.headers = CaseInsensitiveDict(
            {
                k: v
                for k, v in product._stream.headers.items()
                if k.lower() not in EXCLUDED_RESPONSE_HEADERS
            }
        )
        filename = self._check_product_filename(product)
        content_type = product.headers.get("Content-Type")
        guessed_content_type = (
            guess_file_type(filename) if filename and not content_type else None
        )
        if guessed_content_type is not None:
            product.headers["Content-Type"] = guessed_content_type

        progress_callback.reset(total=stream_size)
        if stream_size is not None:
            streamed_asset["file:size"] = stream_size

        product.filename = filename
        return product._stream.iter_content(chunk_size=64 * 1024)

    def _raw_stream_download_assets(
        self,
        product: EOProduct,
        executor: ThreadPoolExecutor,
        auth: AuthBase | None = None,
        progress_callback: ProgressCallback | None = None,
        assets_values: list[Asset] | None = None,
        **kwargs: Unpack[DownloadConf],
    ) -> list[StreamResponse]:
        """Stream download assets as a zip file."""

        if assets_values is None:
            assets_values = []

        if progress_callback is None:
            logger.info("Progress bar unavailable, please call product.download()")
            progress_callback = ProgressCallback(disable=True)

        # get extra parameters to pass to the query
        params = kwargs.pop("dl_url_params", None) or getattr(
            self.config, "dl_url_params", {}
        )

        total_size = self._get_asset_sizes(assets_values, executor, auth, params)

        progress_callback.reset(total=total_size or None)

        # loop for assets paths and get common_subdir
        asset_rel_paths_list = []
        for asset in assets_values:
            asset_rel_path_parts = urlparse(asset["href"]).path.strip("/").split("/")
            asset_rel_path_parts_sanitized = [
                sanitize(part) for part in asset_rel_path_parts
            ]
            asset.rel_path = os.path.join(*asset_rel_path_parts_sanitized)
            asset_rel_paths_list.append(asset.rel_path)

        assets_common_subdir = ""
        if isinstance(asset_rel_paths_list, list) and len(asset_rel_paths_list) > 1:
            # If only one asset, common subdir must not == asset dir
            assets_common_subdir = os.path.commonpath(asset_rel_paths_list)

        # product conf overrides provider conf for "flatten_top_dirs"
        product_conf = getattr(self.config, "products", {}).get(product.collection, {})
        flatten_top_dirs = product_conf.get(
            "flatten_top_dirs", getattr(self.config, "flatten_top_dirs", True)
        )
        ssl_verify = getattr(self.config, "ssl_verify", True)
        matching_url = (
            getattr(product.downloader_auth.config, "matching_url", "")
            if product.downloader_auth
            else ""
        )
        matching_conf = (
            getattr(product.downloader_auth.config, "matching_conf", None)
            if product.downloader_auth
            else None
        )

        def get_chunks_generator(asset: Asset) -> Iterator[bytes]:
            """Create a generator function that will be called by ZipStream when needed."""

            asset_href = asset.get("href")
            # This function will be called by zipstream when it needs the data
            if not asset_href or asset_href.startswith("file:"):
                logger.info(f"Local asset detected. Download skipped for {asset_href}")
                return

            # Determine auth
            if matching_conf or (matching_url and re.match(matching_url, asset_href)):
                auth_object = auth
            else:
                auth_object = None

            # Make the request inside the generator
            try:
                with requests.get(
                    asset_href,
                    stream=True,
                    auth=auth_object,
                    params=params,
                    headers=USER_AGENT,
                    timeout=DEFAULT_STREAM_REQUESTS_TIMEOUT,
                    verify=ssl_verify,
                ) as stream:
                    stream.raise_for_status()

                    # Process asset path
                    asset_rel_path = asset.rel_path
                    if flatten_top_dirs:
                        asset_rel_path = asset_rel_path.replace(
                            assets_common_subdir, ""
                        ).strip(os.sep)
                    asset_rel_dir = os.path.dirname(asset_rel_path)

                    if not getattr(asset, "filename", None):
                        # try getting filename in GET header if was not found in HEAD result
                        asset_content_disposition = stream.headers.get(
                            "Content-Disposition", None
                        )
                        if asset_content_disposition is not None:
                            asset.filename = cast(
                                str | None,
                                parse_header(asset_content_disposition).get_param(
                                    "filename", None
                                ),
                            )

                    if not getattr(asset, "filename", None):
                        # default filename extracted from path
                        asset.filename = os.path.basename(asset.rel_path)

                    asset.rel_path = os.path.join(asset_rel_dir, asset.filename)

                    for chunk in stream.iter_content(chunk_size=64 * 1024):
                        if chunk:
                            progress_callback(len(chunk))
                            yield chunk

            except requests.exceptions.Timeout as exc:
                raise TimeOutError(
                    exc, timeout=DEFAULT_STREAM_REQUESTS_TIMEOUT
                ) from exc
            except RequestException as e:
                is_single_asset = len(assets_values) == 1
                self._handle_asset_exception(e, asset, is_single_asset)

        assets_stream_list = []

        # Process each asset
        for asset in assets_values:
            asset_chunks = get_chunks_generator(asset)
            try:
                # start reading chunks to set assets attributes
                first_chunk = next(asset_chunks)
                asset_chunks = chain(iter([first_chunk]), asset_chunks)
            except StopIteration:
                # Empty generator
                asset_chunks = iter([])

            assets_stream_list.append(
                StreamResponse(
                    content=asset_chunks,
                    filename=getattr(asset, "filename", None),
                    arcname=getattr(asset, "rel_path", None),
                    size=asset.get("file:size") or None,
                )
            )

        return assets_stream_list

    def _download_assets(  # noqa: C901
        self,
        product: EOProduct,
        assets: list[Asset],
        auth: AuthBase | None = None,
        progress_callback: ProgressCallback | None = None,
        executor: ThreadPoolExecutor | None = None,
        wait: float = DEFAULT_DOWNLOAD_WAIT,
        timeout: float = DEFAULT_DOWNLOAD_TIMEOUT,
        **kwargs: Any,
    ) -> str:
        """Download the given product assets in the product directory

        :param product: The EO product to download
        :param assets: The assets to download
        :param auth: (optional) authenticated object
        :param progress_callback: (optional) A progress callback
        :param executor: (optional) An executor to download assets in parallel
        :param wait: (optional) If order is needed, wait time in minutes between two order status check
        :param timeout: (optional) If order is needed, maximum time in minutes before stop checking
        :param kwargs: download additional kwargs
        :returns: The absolute path to the product directory
        """
        if progress_callback is None:
            logger.info("Progress bar unavailable, please call product.download()")
            progress_callback = ProgressCallback(disable=True)

        output_dir, _ = self._prepare_directories(**kwargs)
        _, fs_dir_path, _ = self._product_output_paths(
            product, output_dir, self._output_extension(**kwargs)
        )

        # create an executor if not given and anticipate the possible need to shut it down
        executor, shutdown_executor = (
            (ThreadPoolExecutor(), True) if executor is None else (executor, False)
        )
        self._config_executor(executor)

        # only keep assets that need to be downloaded (not cached)
        assets_values: list[Asset] = []
        per_asset_kwargs = {k: v for k, v in kwargs.items() if k != "asset"}
        for asset in assets:
            if statements := self.check_cache(asset, **per_asset_kwargs):
                # update asset with cached statements
                asset.update(statements)
            else:
                assets_values.append(asset)

        self._order_assets(product, assets_values, auth, wait, timeout)

        # Download one uncached asset per URL; retain aliases for cache updates.
        assets_by_href: dict[str, list[Asset]] = {}
        for asset in assets_values:
            assets_by_href.setdefault(asset["href"], []).append(asset)
        # Deduplicate before opening streams or scheduling file writes.
        assets_values = [aliases[0] for aliases in assets_by_href.values()]

        assets_urls = [a["href"] for a in assets if a.get("href")]
        if not assets_urls:
            raise NotAvailableError("No assets available for %s" % product)

        assets_stream_list = self._raw_stream_download_assets(
            product, executor, auth, progress_callback, assets_values, **kwargs
        )
        assets_downloads = list(zip(assets_values, assets_stream_list, strict=False))

        # remove existing incomplete file
        if os.path.isfile(fs_dir_path):
            os.remove(fs_dir_path)
        # create product dest dir
        if not os.path.isdir(fs_dir_path):
            os.makedirs(fs_dir_path)

        # product conf overrides provider conf for "flatten_top_dirs"
        product_conf = getattr(self.config, "products", {}).get(product.collection, {})
        flatten_top_dirs = product_conf.get(
            "flatten_top_dirs", getattr(self.config, "flatten_top_dirs", True)
        )

        # Count all selected local assets, including aliases sharing a URL.
        local_assets_count = 0
        for asset in assets:
            if asset["href"].startswith("file:"):
                local_assets_count += 1
                continue

        def download_asset(asset: Asset, asset_stream: StreamResponse) -> None:
            asset_chunks = asset_stream.content
            asset_path = cast(str, asset_stream.arcname)
            asset_abs_path = os.path.join(fs_dir_path, os.path.normpath(asset_path))
            asset_abs_path_temp = asset_abs_path + "~"
            # create asset subdir if not exist
            asset_abs_path_dir = os.path.dirname(asset_abs_path)
            os.makedirs(asset_abs_path_dir, exist_ok=True)
            # remove temporary file
            if os.path.isfile(asset_abs_path_temp):
                os.remove(asset_abs_path_temp)
            if not os.path.isfile(asset_abs_path):
                logger.debug("Downloading to temporary file '%s'", asset_abs_path_temp)
                with open(asset_abs_path_temp, "wb") as fhandle:
                    for chunk in asset_chunks:
                        if chunk:
                            fhandle.write(chunk)
                logger.debug(
                    "Download completed. Renaming temporary file '%s' to '%s'",
                    os.path.basename(asset_abs_path_temp),
                    os.path.basename(asset_abs_path),
                )
                os.rename(asset_abs_path_temp, asset_abs_path)
            else:
                skipped_size = os.path.getsize(asset_abs_path)
                logger.debug(
                    "Asset already exists at '%s', skipping download", asset_abs_path
                )
                progress_callback(skipped_size)

            if not asset["href"].startswith("file:"):
                # Each alias keeps its own metadata and cache record for the shared file.
                for alias in assets_by_href[asset["href"]]:
                    self.set_statements(
                        alias,
                        {
                            **alias.as_dict(),
                            "file:local_path": asset_abs_path,
                        },
                        **per_asset_kwargs,
                    )
            return

        # use parallelization if possible
        # when products are already downloaded in parallel but the executor has only one worker,
        # we avoid submitting nested tasks to the executor to prevent deadlocks
        if (
            executor._thread_name_prefix == "eodag-download-all"
            and executor._max_workers == 1
        ):
            for asset, asset_stream in assets_downloads:
                download_asset(asset, asset_stream)
        else:
            futures = (
                executor.submit(download_asset, asset, asset_stream)
                for asset, asset_stream in assets_downloads
            )
            [f.result() for f in as_completed(futures)]

        if shutdown_executor:
            executor.shutdown(wait=True)

        # only one local asset
        if local_assets_count == len(assets_urls) and local_assets_count == 1:
            # remove empty {fs_dir_path}
            shutil.rmtree(fs_dir_path)
            # and return assets_urls[0] path
            fs_dir_path = uri_to_path(assets_urls[0])
            # do not flatten dir
            flatten_top_dirs = False
        # several local assets
        elif local_assets_count == len(assets_urls) and local_assets_count > 0:
            common_path = os.path.commonpath([uri_to_path(uri) for uri in assets_urls])
            # remove empty {fs_dir_path}
            shutil.rmtree(fs_dir_path)
            # and return assets_urls common path
            fs_dir_path = common_path
            # do not flatten dir
            flatten_top_dirs = False
        # no assets downloaded but some should have been
        elif len(os.listdir(fs_dir_path)) == 0:
            raise NotAvailableError("No assets could be downloaded")

        # flatten directory structure
        if flatten_top_dirs:
            old_dir, new_dir = flatten_top_directories(fs_dir_path)
            # update asset local paths in cache
            for asset in assets_values:
                new_asset_path = asset.get("file:local_path", "").replace(
                    old_dir, new_dir, 1
                )
                self.set_statements(
                    asset,
                    {
                        **asset.as_dict(),
                        "file:local_path": new_asset_path,
                    },
                    **per_asset_kwargs,
                )

        return fs_dir_path

    def _handle_asset_exception(
        self, e: RequestException, asset: Asset, is_single_asset: bool
    ) -> None:
        # check if error is identified as auth_error or quota_exceeded in provider conf
        self._check_auth_exception(e)
        QuotaExceededError.raise_if_quota_exceeded(e, self.provider)
        logger.error("Unexpected error at download of asset %s: %s", asset["href"], e)
        if (
            e
            and e.response is not None
            and e.response.status_code == 404
            and is_single_asset
        ):
            raise NotAvailableError("Asset {asset['href'] not found.}")
        raise DownloadError(e)

    def _get_asset_sizes(
        self,
        assets_values: list[Asset],
        executor: ThreadPoolExecutor,
        auth: AuthBase | None,
        params: dict[str, str] | None,
        zipped: bool = False,
    ) -> int:
        # Try to get sizes from metadata first
        sizes_from_metadata = [
            int(asset["file:size"])
            for asset in assets_values
            if asset.get("file:size") is not None
        ]
        # If available, use the sum of sizes from metadata to avoid making HEAD requests for each asset
        if sizes_from_metadata:
            return sum(sizes_from_metadata)

        total_size = 0

        timeout = getattr(self.config, "timeout", HTTP_REQ_TIMEOUT)
        ssl_verify = getattr(self.config, "ssl_verify", True)

        # loop for assets size & filename in parallel
        def fetch_asset_size(asset: Asset) -> None:
            nonlocal total_size

            if asset["href"] and not asset["href"].startswith("file:"):
                # HEAD request for size & filename
                try:
                    asset_headers_resp = requests.head(
                        asset["href"],
                        auth=auth,
                        params=params,
                        headers=USER_AGENT,
                        timeout=timeout,
                        verify=ssl_verify,
                    )
                    asset_headers_resp.raise_for_status()
                    asset_headers = asset_headers_resp.headers
                except RequestException as e:
                    logger.debug(f"HEAD request failed: {str(e)}")
                    asset_headers = CaseInsensitiveDict()

                # size from HEAD header / Content-Length
                size = int(asset_headers.get("Content-Length", 0))

                header_content_disposition = Message()
                if not size or not getattr(asset, "filename", 0):
                    # header Content-Disposition
                    header_content_disposition = parse_header(
                        asset_headers.get("Content-Disposition", "")
                    )
                if not size:
                    # size from HEAD header / Content-Disposition / size
                    size_str = str(header_content_disposition.get_param("size", 0))
                    size = int(size_str) if size_str.isdigit() else 0
                if not getattr(asset, "filename", 0):
                    # filename from HEAD header / Content-Disposition / size
                    asset_filename = header_content_disposition.get_param(
                        "filename", None
                    )
                    asset.filename = str(asset_filename) if asset_filename else None

                if not size:
                    # GET request for size
                    with requests.get(
                        asset["href"],
                        stream=True,
                        auth=auth,
                        params=params,
                        headers=USER_AGENT,
                        timeout=DEFAULT_STREAM_REQUESTS_TIMEOUT,
                        verify=ssl_verify,
                    ) as stream:
                        # size from GET header / Content-length
                        size = int(stream.headers.get("Content-Length", 0))
                        if not size:
                            # size from GET header / Content-Disposition / size
                            size_str = str(
                                parse_header(
                                    stream.headers.get("Content-Disposition", "")
                                ).get_param("size", 0)
                            )
                            size = int(size_str) if size_str.isdigit() else 0

                if size:
                    asset["file:size"] = size
                total_size += size

        # use parallelization if possible
        # when products are already downloaded in parallel but the executor has only one worker,
        # we avoid submitting nested tasks to the executor to prevent deadlocks
        if (
            executor._thread_name_prefix == "eodag-download-all"
            and executor._max_workers == 1
        ):
            for asset in assets_values:
                fetch_asset_size(asset)
        else:
            futures = (
                executor.submit(fetch_asset_size, asset) for asset in assets_values
            )
            [f.result() for f in as_completed(futures)]

        return total_size


__all__ = ["HTTPDownload"]
