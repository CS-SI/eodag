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
import tempfile
import warnings
from importlib.resources import files as res_files
from inspect import isclass
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Generator, Literal, Mapping, Optional, Union, cast, get_type_hints

import orjson
import requests
import yaml
import yaml.parser
from annotated_types import Gt
from jsonpath_ng import JSONPath
from pydantic import (
    AliasChoices,
    BeforeValidator,
    Field,
    computed_field,
    model_validator,
)
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from typing_extensions import TypedDict

from eodag.api.product.metadata_mapping import mtd_cfg_as_conversion_and_querypath
from eodag.utils import (
    AUTH_TOPIC_KEYS,
    HTTP_REQ_TIMEOUT,
    PLUGINS_TOPIC_KEYS,
    USER_AGENT,
    CredsStoreType,
    cast_scalar_value,
    deepcopy,
    dict_items_recursive_apply,
    merge_mappings,
    slugify,
    sort_dict,
    string_to_jsonpath,
    uri_to_path,
)
from eodag.utils.exceptions import MisconfiguredError, ValidationError
from eodag.utils.yaml import cached_yaml_load, cached_yaml_load_all

if TYPE_CHECKING:
    from collections.abc import ItemsView, Iterator, ValuesView

    from typing_extensions import Self

    from eodag.plugins.manager import PluginManager

logger = logging.getLogger("eodag.config")

EXT_COLLECTIONS_CONF_URI = (
    "https://cs-si.github.io/eodag/eodag/resources/ext_collections.json"
)

# Bundled resources
RESOURCES_DIR = Path(str(res_files("eodag") / "resources"))
DEFAULT_COLLECTIONS_FILE = RESOURCES_DIR / "collections.yml"
DEFAULT_PROVIDERS_DIR = RESOURCES_DIR / "providers"
USER_CONFIG_TEMPLATE_FILE = RESOURCES_DIR / "user_conf_template.yml"
LOCATIONS_CONFIG_TEMPLATE_FILE = RESOURCES_DIR / "locations_conf_template.yml"
SHAPEFILES_TEMPLATE_DIR = RESOURCES_DIR / "shp"


def default_config_dir() -> Path:
    """Get the default EODAG configuration directory path."""
    return Path(os.path.expanduser("~")) / ".config" / "eodag"


def comma_separated_str_to_list(value: object) -> object:
    """Convert a comma-separated string to a list."""
    if not isinstance(value, str):
        return value

    try:
        decoded = orjson.loads(value)
    except orjson.JSONDecodeError:
        decoded = value

    if isinstance(decoded, list):
        return decoded
    if isinstance(decoded, str):
        value = decoded

    return [item.strip() for item in value.split(",") if item.strip()]


class EODAGSettings(BaseSettings):
    """Global EODAG configuration parameters."""

    cfg_dir: Path = Field(
        default_factory=default_config_dir,
        description=(
            "Base EODAG configuration directory. Created automatically if it does not exist."
        ),
    )

    cfg_file: Path | None = Field(
        default=None,
        description="Path to the main EODAG user configuration file. If not set, defaults to ``<cfg_dir>/eodag.yml``.",
    )

    locations_cfg_file: Path | None = Field(
        default=None,
        validation_alias="EODAG_LOCS_CFG_FILE",
        description="Path to the locations configuration file. If not set, defaults to ``<cfg_dir>/locations.yml``.",
    )

    collections_cfg_file: Path = Field(
        default=DEFAULT_COLLECTIONS_FILE,
        description=(
            "Path to the collections configuration file. Defaults to the bundled EODAG collections definition."
        ),
    )

    providers_cfg_file: Path | None = Field(
        default=None,
        description=(
            "Legacy single provider configuration file. Deprecated since ``v4.5.0``; "
            "use :attr:`providers_cfg_dir` instead."
        ),
    )

    providers_cfg_dir: Path = Field(
        default=DEFAULT_PROVIDERS_DIR,
        description=(
            "Directory containing provider configuration files. "
            "All ``*.yml`` files in this directory are loaded. "
            "Ignored if :attr:`providers_cfg_file` is set."
        ),
    )

    ext_collections_cfg_uri: str = Field(
        default=EXT_COLLECTIONS_CONF_URI,
        validation_alias=AliasChoices(
            "EODAG_EXT_COLLECTIONS_CFG_URI",
            "EODAG_EXT_COLLECTIONS_CFG_FILE",
        ),
        description=(
            "URI of the external collections configuration. "
            "Supports HTTP(S), ``file://`` URIs and local filesystem paths."
        ),
    )

    strict_collections: bool = Field(
        default=False,
        description=("Enable strict collection synchronization."),
    )

    providers_whitelist: Annotated[
        list[str], NoDecode, BeforeValidator(comma_separated_str_to_list)
    ] = Field(
        default_factory=list,
        description=(
            "List of provider names to whitelist. Can be set as a comma-separated string."
        ),
    )

    validate_collections: bool = Field(
        default=False, description="Log collections validation errors as warning."
    )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def resolved_cfg_file(self) -> Path:
        """Get the resolved path to the main EODAG user configuration file."""
        return self.cfg_file or self.cfg_dir / "eodag.yml"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def resolved_locations_cfg_file(self) -> Path:
        """Get the resolved path to the locations configuration file."""
        return self.locations_cfg_file or self.cfg_dir / "locations.yml"

    model_config = SettingsConfigDict(
        env_prefix="EODAG_",
        validate_by_name=True,
    )

    @model_validator(mode="after")
    def warn_deprecated_settings(self) -> Self:
        """Warn about deprecated settings."""
        if "providers_cfg_file" in self.model_fields_set:
            warnings.warn(
                "EODAG_PROVIDERS_CFG_FILE is deprecated since v4.5.0. Use EODAG_PROVIDERS_CFG_DIR instead.",
                DeprecationWarning,
                stacklevel=5,
            )
        if "EODAG_EXT_COLLECTIONS_CFG_FILE" in os.environ:
            warnings.warn(
                "EODAG_EXT_COLLECTIONS_CFG_FILE is deprecated. Use EODAG_EXT_COLLECTIONS_CFG_URI instead.",
                DeprecationWarning,
                stacklevel=5,
            )
        return self


def ensure_user_config_exists(config_file: Path) -> None:
    """Create a default user configuration file if it does not exist.

    The file is initialized from the bundled EODAG template.

    :param config_file: Path to the user configuration file to create.
    """
    if config_file.exists():
        return

    if not USER_CONFIG_TEMPLATE_FILE.is_file():
        raise FileNotFoundError(
            f"Missing bundled resource {USER_CONFIG_TEMPLATE_FILE} to create user configuration file"
        )

    config_file.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    shutil.copy(
        USER_CONFIG_TEMPLATE_FILE,
        config_file,
    )


def ensure_cfg_dir_exists(config_dir: Path) -> Path:
    """Ensure the EODAG configuration directory exists.

    If the configured directory cannot be created, fall back to a
    temporary directory.
    """
    try:
        config_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.debug(exc)

        requested_dir = config_dir
        fallback_dir = Path(tempfile.gettempdir()) / ".config" / "eodag"

        logger.warning(
            "Cannot create configuration directory %s. Falling back to temporary directory %s.",
            requested_dir,
            fallback_dir,
        )

        fallback_dir.mkdir(parents=True, exist_ok=True)

        config_dir = fallback_dir

    return config_dir


def ensure_locations_config_exists(
    locations_cfg_file: Path,
    cfg_dir: Path,
) -> None:
    """Create the default locations configuration if it does not exist.

    The generated configuration is initialized from the bundled EODAG
    locations template. Sample shapefiles are copied to ``<cfg_dir>/shp``
    and template paths are rewritten accordingly.

    :param locations_cfg_file: Target locations configuration file.
    :param cfg_dir: EODAG configuration directory.
    """
    if locations_cfg_file.exists():
        return

    if not LOCATIONS_CONFIG_TEMPLATE_FILE.is_file():
        raise FileNotFoundError(
            f"Missing bundled resource: {LOCATIONS_CONFIG_TEMPLATE_FILE}"
        )

    if not SHAPEFILES_TEMPLATE_DIR.is_dir():
        raise FileNotFoundError(
            f"Missing bundled resource directory: {SHAPEFILES_TEMPLATE_DIR}"
        )

    locations_cfg_file.parent.mkdir(parents=True, exist_ok=True)

    shapefiles_dir = cfg_dir / "shp"

    with (
        LOCATIONS_CONFIG_TEMPLATE_FILE.open(encoding="utf-8") as infile,
        locations_cfg_file.open("w", encoding="utf-8") as outfile,
    ):
        for line in infile:
            outfile.write(
                line.replace(
                    "/path/to/locations/",
                    f"{shapefiles_dir}{os.path.sep}",
                )
            )

    shutil.copytree(SHAPEFILES_TEMPLATE_DIR, shapefiles_dir, dirs_exist_ok=True)


class SimpleYamlProxyConfig:
    """A simple configuration class acting as a proxy to an underlying dict object
    as returned by yaml.load"""

    def __init__(self, conf_file_path: str) -> None:
        try:
            self.source: dict[str, Any] = cached_yaml_load(conf_file_path)
        except yaml.parser.ParserError:
            logger.error("Unable to load user configuration file")
            raise

    def __getitem__(self, item: Any) -> Any:
        return self.source[item]

    def __contains__(self, item: Any) -> Any:
        return item in self.source

    def __iter__(self) -> Iterator[str]:
        return iter(self.source)

    def items(self) -> ItemsView[str, Any]:
        """Iterate over keys and values of source."""
        return self.source.items()

    def values(self) -> ValuesView[Any]:
        """Iterate over values of source."""
        return self.source.values()

    def update(self, other: SimpleYamlProxyConfig) -> None:
        """Update a :class:`~eodag.config.SimpleYamlProxyConfig`."""
        if not isinstance(other, self.__class__):
            raise TypeError(f"'{other}' must be of type {self.__class__}")
        self.source.update(other.source)


class PluginConfig(yaml.YAMLObject):
    """Representation of a plugin config.

    This class variables describe available plugins configuration parameters.
    """

    yaml_loader = yaml.Loader
    yaml_dumper = yaml.SafeDumper
    yaml_tag = "!plugin"

    class Pagination(TypedDict):
        """Search pagination configuration."""

        #: The maximum number of items per page that the provider can handle
        max_limit: int
        #: Key path for the number of total items in the provider result
        total_items_nb_key_path: str | JSONPath
        #: Key path for the next page URL
        next_page_url_key_path: str | JSONPath
        #: Key path for the next page POST request query-object (body)
        next_page_query_obj_key_path: str | JSONPath
        # TODO: change this typing to bool and adapt code to it
        next_page_merge_key_path: str | JSONPath
        #: Template to add to :attr:`~eodag.config.PluginConfig.Pagination.next_page_url_tpl` to enable count in
        #: search request
        count_tpl: str
        #: The f-string template for pagination requests.
        next_page_url_tpl: str
        #: The query-object for POST pagination requests.
        next_page_query_obj: str
        #: Next page token key used in pagination. Can be guessed from ``KNOWN_NEXT_PAGE_TOKEN_KEYS`` (but needed by
        # ``stac-fastapi-eodag`` that cannot guess and will use ``page`` as default).
        next_page_token_key: str
        #: The endpoint for counting the number of items satisfying a request
        count_endpoint: str
        #: Index of the starting page
        start_page: int
        #: Key in the current page URL for the next page URL
        parse_url_key: str

    class Sort(TypedDict):
        """Configuration for sort during search."""

        #: Default sort settings
        sort_by_default: list[tuple[str, str]]
        #: F-string template to add to :attr:`~eodag.config.PluginConfig.Pagination.next_page_url_tpl` to sort search
        #: results
        sort_by_tpl: str
        #: Mapping between eodag and provider query parameters used for sort
        sort_param_mapping: dict[str, str]
        #: Mapping between eodag and provider sort-order parameters
        sort_order_mapping: dict[Literal["ascending", "descending"], str]
        #: Maximum number of allowed sort parameters per request
        max_sort_params: Annotated[int, Gt(0)]

    class DiscoverMetadata(TypedDict):
        """Configuration for metadata discovery (search result properties)."""

        #: Whether metadata discovery is enabled or not
        auto_discovery: bool
        #: Metadata regex pattern used for discovery in search result properties
        metadata_pattern: str
        #: Configuration/template that will be used to query for a discovered parameter
        search_param: str | dict[str, Any]
        #: list search parameters to send as is to the provider
        search_param_unparsed: list[str]
        #: Path to the metadata in search result
        metadata_path: str
        #: Use as STAC extension prefix if it does not have one already
        metadata_prefix: str
        #: Whether an error must be raised when using a search parameter which is not queryable or not
        raise_mtd_discovery_error: bool

    class DiscoverCollections(TypedDict, total=False):
        """Configuration for collections discovery."""

        #: URL from which the collections can be fetched
        fetch_url: str | None
        #: HTTP method used to fetch collections
        fetch_method: str
        #: Request body to fetch collections using POST method
        fetch_body: dict[str, Any]
        #: Maximum number of connections for concurrent HTTP requests
        max_connections: int
        #: The f-string template for pagination requests.
        next_page_url_tpl: str
        #: Index of the starting page for pagination requests.
        start_page: int
        #: Type of the provider result
        result_type: str
        #: JsonPath to the list of collections
        results_entry: str | JSONPath
        #: Mapping for the collection id
        generic_collection_id: str
        #: Mapping for collection metadata (e.g. ``description``, ``license``) which can be parsed from the provider
        #: result
        generic_collection_parsable_metadata: dict[str, str]
        #: Mapping for collection properties which can be parsed from the result and are not collection metadata
        generic_collection_parsable_properties: dict[str, str]
        #: Mapping for collection properties which cannot be parsed from the result and are not collection metadata
        generic_collection_unparsable_properties: dict[str, Any]
        #: URL to fetch data for a single collection
        single_collection_fetch_url: str
        #: Query string to be added to the fetch_url to filter for a collection
        single_collection_fetch_qs: str
        #: Mapping for collection metadata returned by the endpoint given in single_collection_fetch_url. If ``id``
        #: is redefined in this mapping, it will replace ``generic_collection_id`` value
        single_collection_parsable_metadata: dict[str, str]

    class DiscoverQueryables(TypedDict, total=False):
        """Configuration for queryables discovery."""

        #: URL to fetch the queryables valid for all collections
        fetch_url: str | None
        #: URL to fetch the queryables for a specific collection
        collection_fetch_url: str | None
        #: Type of the result
        result_type: str
        #: JsonPath to retrieve the queryables from the provider result
        results_entry: str | JSONPath
        #: :class:`~eodag.plugins.search.base.Search` Key in the json result where the constraints can be found
        constraints_entry: str
        #: :class:`~eodag.plugins.search.base.Search` URL of the constraint file used to build queryables
        constraints_url: str
        #: :class:`~eodag.plugins.search.base.Search` URL of the form file used to build queryables
        form_url: str

    class CollectionSelector(TypedDict, total=False):
        """Define the criteria to select a collection in :class:`~eodag.config.PluginConfig.DynamicDiscoverQueryables`.

        The selector matches if the field value starts with the given prefix,
        i.e. it matches if ``parameters[field].startswith(prefix)==True``
        """

        #: Field in the search parameters to match
        field: str
        #: Prefix to match in the field
        prefix: str

    class DynamicDiscoverQueryables(TypedDict, total=False):
        """Configuration for queryables dynamic discovery.

        The given configuration for queryables discovery is used if any collection selector
        matches the search parameters.
        """

        #: List of collection selection criterias
        collection_selector: list[PluginConfig.CollectionSelector]
        #: Configuration for queryables discovery to use
        discover_queryables: PluginConfig.DiscoverQueryables

    class OrderOnResponse(TypedDict, total=False):
        """Configuration for order on-response during download."""

        #: Mapping of order response fields to the ordered asset
        asset_mapping: dict[str, str | list[str]]
        #: Mapping of order response fields to product properties
        metadata_mapping: dict[str, str | list[str]]

    class OrderStatusSuccess(TypedDict):
        """Configuration to identify order status success during download.

        Order status response matching the following parameters are considered success.
        At least one is required.
        """

        #: Success value for ``status``
        status: str
        #: Success value for ``message``
        message: str
        #: Success value for status response HTTP code
        http_code: int

    class OrderStatusOrdered(TypedDict, total=False):
        """Configuration to identify order status ordered during download."""

        #: HTTP code of the order status response
        http_code: int

    class OrderStatusRequest(TypedDict, total=False):
        """Order status request configuration."""

        #: Request HTTP method
        method: str
        #: Request hearders
        headers: dict[str, Any]

    class OrderStatusOnSuccess(TypedDict, total=False):
        """Configuration for order status on-success during download."""

        #: Whether a new search is needed on success or not
        need_search: bool
        #: Return type of the success result
        result_type: str
        #: Key in the success response that gives access to the result
        results_entry: str
        #: Mapping of success result fields to the ordered asset
        asset_mapping: dict[str, str | list[str]]
        #: Mapping of success result fields to product properties
        metadata_mapping: dict[str, str | list[str]]

    class OrderStatus(TypedDict, total=False):
        """Configuration for order status during download."""

        #: Order status request configuration
        request: PluginConfig.OrderStatusRequest
        #: Mapping of order status response fields to the ordered asset
        asset_mapping: dict[str, str | list[str]]
        #: Mapping of order status response fields to product properties
        metadata_mapping: dict[str, str | list[str]]
        #: Configuration to identify order status success during download
        success: PluginConfig.OrderStatusSuccess
        #: Part of the order status response that tells there is an error
        error: dict[str, Any]
        #: Configuration to identify order status ordered during download
        ordered: PluginConfig.OrderStatusOrdered
        #: Configuration for order status on-success during download
        on_success: PluginConfig.OrderStatusOnSuccess

    class MetadataPreMapping(TypedDict, total=False):
        """Configuration which can be used to simplify further metadata extraction."""

        #: JsonPath of the metadata entry
        metadata_path: str | JSONPath
        #: Key to get the metadata id
        metadata_path_id: str
        #: Key to get the metadata value
        metadata_path_value: str

    #: :class:`~eodag.plugins.base.PluginTopic` The name of the plugin class to use to instantiate the plugin object
    name: str
    #: :class:`~eodag.plugins.base.PluginTopic` Plugin type
    type: str
    #: :class:`~eodag.plugins.base.PluginTopic` Whether the ssl certificates should be verified in the request or not
    ssl_verify: bool
    #: :class:`~eodag.plugins.base.PluginTopic` Default s3 bucket
    s3_bucket: str
    #: :class:`~eodag.plugins.base.PluginTopic` Authentication error codes
    auth_error_code: int | list[int]
    #: :class:`~eodag.plugins.base.PluginTopic` Time to wait until request timeout in seconds
    timeout: float
    #: :class:`~eodag.plugins.base.PluginTopic` :class:`urllib3.util.Retry` ``total`` parameter,
    #: total number of retries to allow
    retry_total: int
    #: :class:`~eodag.plugins.base.PluginTopic` :class:`urllib3.util.Retry` ``backoff_factor`` parameter,
    #: backoff factor to apply between attempts after the second try
    retry_backoff_factor: int
    #: :class:`~eodag.plugins.base.PluginTopic` :class:`urllib3.util.Retry` ``status_forcelist`` parameter,
    #: list of integer HTTP status codes that we should force a retry on
    retry_status_forcelist: list[int]

    # search & api -----------------------------------------------------------------------------------------------------
    # copied from ProviderConfig in PluginManager.get_search_plugins()
    priority: int
    # per collection metadata-mapping, set in core._prepare_search
    collection_config: dict[str, Any]

    #: :class:`~eodag.plugins.search.base.Search` Plugin API endpoint
    api_endpoint: str
    #: :class:`~eodag.plugins.search.base.Search` Whether Search plugin needs authentification or not
    need_auth: bool
    #: :class:`~eodag.plugins.search.base.Search` Return type of the provider result
    result_type: str
    #: :class:`~eodag.plugins.search.base.Search`
    #: Key in the provider search result that gives access to the result entries
    results_entry: str
    #: :class:`~eodag.plugins.search.base.Search` Dict containing parameters for pagination
    pagination: PluginConfig.Pagination
    #: :class:`~eodag.plugins.search.base.Search` Configuration for sorting the results
    sort: PluginConfig.Sort
    #: :class:`~eodag.plugins.search.base.Search` Configuration for the metadata auto-discovery
    discover_metadata: PluginConfig.DiscoverMetadata
    #: :class:`~eodag.plugins.search.base.Search` Configuration for the collections auto-discovery
    discover_collections: PluginConfig.DiscoverCollections
    #: :class:`~eodag.plugins.search.base.Search` Configuration for the queryables auto-discovery
    discover_queryables: PluginConfig.DiscoverQueryables
    #: :class:`~eodag.plugins.search.base.Search` The mapping between eodag metadata and the plugin specific metadata
    metadata_mapping: dict[str, str | list[str | None]]
    #: :class:`~eodag.plugins.search.base.Search` :attr:`~eodag.config.PluginConfig.metadata_mapping` got from the given
    #: collection
    metadata_mapping_from_product: str
    #: :class:`~eodag.plugins.search.base.Search` A mapping for the metadata of individual assets
    assets_mapping: dict[str, dict[str, Any]]
    #: :class:`~eodag.plugins.search.base.Search` Parameters to remove from queryables
    remove_from_queryables: list[str]
    #: :class:`~eodag.plugins.search.base.Search` Parameters to be passed as is in the search url query string
    literal_search_params: dict[str, str]
    #: :class:`~eodag.plugins.search.qssearch.QueryStringSearch` Characters that should not be quoted in the url params
    dont_quote: list[str]
    #: :class:`~eodag.plugins.search.qssearch.QueryStringSearch` Guess assets keys using their ``href``.
    #: Use their original key if ``False``
    asset_key_from_href: bool
    #: :class:`~eodag.plugins.search.qssearch.ODataV4Search` Dict describing free text search request build
    free_text_search_operations: dict[str, Any]
    #: :class:`~eodag.plugins.search.qssearch.ODataV4Search` Set to ``True`` if the metadata is not given in the search
    #: result and a two step search has to be performed
    per_product_metadata_query: bool
    #: :class:`~eodag.plugins.search.qssearch.ODataV4Search` Dict used to simplify further metadata extraction
    metadata_pre_mapping: PluginConfig.MetadataPreMapping
    #: :class:`~eodag.plugins.search.csw.CSWSearch` Search definition dictionary
    search_definition: dict[str, Any]
    #: :class:`~eodag.plugins.search.qssearch.PostJsonSearch` Whether to merge responses or not (`aws_eos` specific)
    merge_responses: bool
    #: :class:`~eodag.plugins.search.qssearch.PostJsonSearch` Collections names (`aws_eos` specific)
    _collection: list[str]
    #: :class:`~eodag.plugins.search.static_stac_search.StaticStacSearch`
    #: Maximum number of connections for concurrent HTTP requests
    max_connections: int
    #: :class:`~eodag.plugins.search.build_search_result.ECMWFSearch`
    #: Whether end date should be excluded from search request or not
    end_date_excluded: bool
    #: :class:`~eodag.plugins.search.build_search_result.ECMWFSearch`
    #: List of parameters used to parse metadata but that must not be included to the query
    remove_from_query: list[str]
    #: :class:`~eodag.plugins.search.csw.CSWSearch`
    #: OGC Catalogue Service version
    version: str
    #: :class:`~eodag.plugins.apis.ecmwf.EcmwfApi` url of the authentication endpoint
    auth_endpoint: str
    #: :class:`~eodag.plugins.search.build_search_result.WekeoECMWFSearch`
    #: Configurations for the queryables dynamic auto-discovery.
    #: A configuration is used based on the given selection criterias. The first match is used.
    #: If no match is found, it falls back to standard behaviors (e.g. discovery using
    #: :attr:`~eodag.config.PluginConfig.discover_queryables`).
    dynamic_discover_queryables: list[PluginConfig.DynamicDiscoverQueryables]

    # search & download ------------------------------------------------------------------------------------------------
    #: :class:`~eodag.plugins.search.base.Search` and :class:`~eodag.plugins.download.base.Download`
    #: Collection specific configuration
    products: dict[str, dict[str, Any]]

    # download ---------------------------------------------------------------------------------------------------------
    #: :class:`~eodag.plugins.download.base.Download` Default endpoint url
    base_uri: str
    #: :class:`~eodag.plugins.download.base.Download` Where to store downloaded products, as an absolute file path
    output_dir: str
    #: :class:`~eodag.plugins.download.base.Download`
    #: Whether the content of the downloaded file should be extracted or not
    extract: bool
    #: :class:`~eodag.plugins.download.base.Download` Whether to delete downloaded archives
    delete_archive: bool
    #: :class:`~eodag.plugins.download.base.Download` Which extension should be used for the downloaded file
    output_extension: str
    #: :class:`~eodag.plugins.download.base.Download` Whether the directory structure should be flattened or not
    flatten_top_dirs: bool
    #: :class:`~eodag.plugins.download.base.Download` Level in extracted path tree where to find data
    archive_depth: int
    #: :class:`~eodag.plugins.download.base.Download` Number of maximum workers allowed for parallel downloads
    max_workers: int
    #: :class:`~eodag.plugins.download.http.HTTPDownload` Whether the product has to be ordered to download it or not
    order_enabled: bool
    #: :class:`~eodag.plugins.download.http.HTTPDownload` HTTP request method for the order request
    order_method: str
    #: :class:`~eodag.plugins.download.http.HTTPDownload` Headers to be added to the order request
    order_headers: dict[str, str]
    #: :class:`~eodag.plugins.download.http.HTTPDownload`
    #: Dictionary containing ``asset_mapping`` for ordered asset fields and ``metadata_mapping`` for product properties
    #: parsed from the order response
    order_on_response: PluginConfig.OrderOnResponse
    #: :class:`~eodag.plugins.download.http.HTTPDownload` Order status handling
    order_status: PluginConfig.OrderStatus
    #: :class:`~eodag.plugins.download.http.HTTPDownload`
    #: Do not authenticate the download request but only the order and order status ones
    no_auth_download: bool
    #: :class:`~eodag.plugins.download.http.HTTPDownload` Parameters to be added to the query params of the request
    dl_url_params: dict[str, str]
    #: :class:`~eodag.plugins.download.aws.AwsDownload`
    #: At which level of the path part of the url the bucket can be found
    bucket_path_level: int
    #: :class:`~eodag.plugins.download.aws.AwsDownload` Whether download is done from a requester-pays bucket or not
    requester_pays: bool
    #: :class:`~eodag.plugins.download.aws.AwsDownload` S3 endpoint
    s3_endpoint: str

    # auth -------------------------------------------------------------------------------------------------------------
    #: :class:`~eodag.plugins.authentication.base.Authentication` Authentication credentials dictionary
    credentials: dict[str, str]
    #: :class:`~eodag.plugins.authentication.base.Authentication` Authentication URL
    auth_uri: str
    #: :class:`~eodag.plugins.authentication.base.Authentication`
    #: Dictionary containing all keys/value pairs that should be added to the headers
    headers: dict[str, str]
    #: :class:`~eodag.plugins.authentication.base.Authentication`
    #: Dictionary containing all keys/value pairs that should be added to the headers for token retrieve only
    retrieve_headers: dict[str, str]
    #: :class:`~eodag.plugins.authentication.base.Authentication`
    #: The key pointing to the token in the response from the token server
    token_key: str
    #: :class:`~eodag.plugins.authentication.base.Authentication`
    #: Key to get the refresh token in the response from the token server
    refresh_token_key: str
    #: :class:`~eodag.plugins.authentication.base.Authentication` URL pattern to match with search plugin endpoint or
    #: download link
    matching_url: str
    #: :class:`~eodag.plugins.authentication.base.Authentication` Part of the search or download plugin configuration
    #: that needs authentication
    matching_conf: dict[str, Any]
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCRefreshTokenBase`
    #: How the token should be used in the request
    token_provision: str
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCRefreshTokenBase` The OIDC provider's client ID
    client_id: str
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCRefreshTokenBase` The OIDC provider's client secret
    client_secret: str
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCRefreshTokenBase`
    #: The OIDC provider's ``.well-known/openid-configuration`` url.
    oidc_config_url: str
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCRefreshTokenBase` The OIDC token audiences
    allowed_audiences: list[str]
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth`
    #: Enable PKCE with S256 for authorization code exchange
    pkce: bool
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth`
    #: Refresh token lifetime in days when refresh_expires_in is absent
    refresh_token_lifetime: int
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth`
    #: Whether a user consent is needed during the authentication or not
    user_consent_needed: bool
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth`
    #: Where to look for the :attr:`~eodag.config.PluginConfig.authorization_uri`
    authentication_uri_source: str
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth`
    #: The callback url that will handle the code given by the OIDC provider
    authentication_uri: str
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth`
    #: The URL of the authentication backend of the OIDC provider
    redirect_uri: str
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth`
    #: The authorization url of the server (where to query for grants)
    authorization_uri: str
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth`
    #: The xpath to the HTML form element representing the user login form
    login_form_xpath: str
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth`
    #: The xpath to the user consent form
    user_consent_form_xpath: str
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth`
    #: The data that will be passed with the POST request on the form 'action' URL
    user_consent_form_data: dict[str, str]
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth`
    #: Additional data to be passed to the login POST request
    additional_login_form_data: dict[str, str]
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth`
    #: Key/value pairs of patterns/messages used for Authentication errors
    exchange_url_error_pattern: dict[str, str]
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth`
    #: A mapping between OIDC url query string and token handler query string params
    token_exchange_params: dict[str, str]
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth`
    #: Refers to the name of the query param to be used in the query request
    token_qs_key: str
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth`
    #: Way to pass the data to the POST request that is made to the token server
    token_exchange_post_data_method: str
    #: :class:`~eodag.plugins.authentication.OIDCTokenExchangeAuth`
    #: The url to query to get the authorized token
    token_uri: str
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth`
    #: Optional override for the token endpoint obtained from OIDC discovery
    token_endpoint_override: str
    #: :class:`~eodag.plugins.authentication.sas_auth.SASAuth` Key to get the signed url
    signed_url_key: str
    #: :class:`~eodag.plugins.authentication.token.TokenAuth`
    #: If expected, list of keys to be sent as a tuple through the 'auth' parameter of the request
    auth_tuple: list[str]
    #: :class:`~eodag.plugins.authentication.token.TokenAuth`
    #: Credentials json structure if they should be sent as POST data
    req_data: dict[str, Any]
    #: :class:`~eodag.plugins.authentication.token.TokenAuth`
    #: Whether to send credentials as POST data. If ``True``, always sent; if ``False``, never sent;
    #: if not set, sent only when credentials are not embedded in ``auth_uri``
    post_credentials: bool
    #: :class:`~eodag.plugins.authentication.token.TokenAuth`
    #: URL used to fetch the access token with a refresh token
    refresh_uri: str
    #: :class:`~eodag.plugins.authentication.token.TokenAuth`
    #: type of the token
    token_type: str
    #: :class:`~eodag.plugins.authentication.token.TokenAuth`
    #: key to get the expiration time of the token
    token_expiration_key: str
    #: :class:`~eodag.plugins.authentication.token.TokenAuth`
    #: HTTP method to use
    request_method: str
    #: :class:`~eodag.plugins.authentication.token_exchange.OIDCTokenExchangeAuth`
    #: The full :class:`~eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth` plugin configuration
    #: used to retrieve subject token
    subject: dict[str, Any]
    #: :class:`~eodag.plugins.authentication.token_exchange.OIDCTokenExchangeAuth`
    #: Identifies the issuer of the `subject_token`
    subject_issuer: str
    #: :class:`~eodag.plugins.authentication.token.TokenAuth`
    #: :class:`~eodag.plugins.authentication.openid_connect.OIDCRefreshTokenBase`
    #: Safety buffer to prevent token rejection from unexpected expiry between validity check and request.
    token_expiration_margin: int
    #: :class:`~eodag.plugins.authentication.token_exchange.OIDCTokenExchangeAuth`
    #: Audience that the token ID is intended for. :attr:`~eodag.config.PluginConfig.client_id` of the Relying Party
    audience: str
    #: :class:`~eodag.plugins.authentication.generic.GenericAuth`
    #: which authentication method should be used
    method: str

    def __or__(self, other: Self | dict[str, Any]) -> Self:
        """Return a new PluginConfig with merged values."""
        new_config: Self = self.__class__.from_mapping(self.__dict__)
        new_config.update(other)
        return new_config

    def __ior__(self, other: Self | dict[str, Any]) -> Self:
        """In-place update of the PluginConfig."""
        self.update(other)
        return self

    def __contains__(self, item: str) -> bool:
        """Check if a key is in the PluginConfig."""
        return item in self.__dict__

    @classmethod
    def from_yaml(cls, loader: yaml.Loader, node: Any) -> Generator[Self, None, None]:
        """Build a :class:`~eodag.config.PluginConfig` from Yaml."""
        cls.validate(
            tuple(node_key.value for node_key, _ in node.value), check_type=False
        )
        return loader.construct_yaml_object(node, cls)

    @classmethod
    def from_mapping(cls, mapping: dict[str, Any]) -> Self:
        """Build a :class:`~eodag.config.PluginConfig` from a mapping."""
        cls.validate(tuple(mapping.keys()), check_type=True)
        c = cls()
        c.__dict__.update(deepcopy(mapping))
        return c

    @staticmethod
    def validate(config_keys: tuple[Any, ...], check_type: bool = True) -> None:
        """Validate a :class:`~eodag.config.PluginConfig`.

        :param config_keys: The configuration keys to validate
        :param check_type: Whether to require 'type' or 'credentials' key (default True).
        Set to False for legacy YAML tag parsing.
        """
        # A plugin config must specify either:
        # - a `type` (the plugin class to instantiate), OR
        # - `credentials` only, which is valid for credentials-only overrides from user
        #   conf for any plugin section (api, search, auth, search_auth, download_auth,
        #   …). Users commonly set only credentials in their config (e.g.
        #   ``ecmwf.api.credentials``, ``aws_eos.search_auth.credentials``) without
        #   repeating the `type` that is already defined in the default providers.yml.
        #   Without this exception any such user config entry would be rejected.
        # Note: a search config (api/search) with credentials but no type will be caught later by
        # disable_providers() if no matching plugin with a type exists in the DB.
        if (
            check_type
            and "type" not in config_keys
            and "credentials" not in config_keys
        ):
            raise ValidationError(
                "A Plugin config must specify the type of Plugin it configures"
            )

    def update(self, config: Self | dict[Any, Any] | None) -> None:
        """Update the configuration parameters with values from `mapping`.

        :param mapping: The mapping from which to override configuration parameters
        """
        if config is None:
            return
        source = config if isinstance(config, dict) else config.__dict__
        merge_mappings(
            self.__dict__, {k: v for k, v in source.items() if v is not None}
        )

    def matches_target_auth(self, target_config: Self):
        """Check whether this auth configuration can share credentials with another.

        Matching criteria must be identical: when both ``matching_url`` and
        ``matching_conf`` are configured, both must match.
        """
        target_matching_conf = getattr(target_config, "matching_conf", {})
        target_matching_url = getattr(target_config, "matching_url", None)

        matching_conf = getattr(self, "matching_conf", {})
        matching_url = getattr(self, "matching_url", None)

        # both match
        if (
            target_matching_conf
            and sort_dict(target_matching_conf) == sort_dict(matching_conf)
            and target_matching_url
            and target_matching_url == matching_url
        ):
            return True

        # conf matches and no matching_url expected
        if (
            target_matching_conf
            and sort_dict(target_matching_conf) == sort_dict(matching_conf)
            and not target_matching_url
        ):
            return True

        # url matches and no matching_conf expected
        if (
            target_matching_url
            and target_matching_url == matching_url
            and not target_matching_conf
        ):
            return True

        return False


class ProviderConfig(yaml.YAMLObject):
    """EODAG configuration for a provider.

    :param name: The name of the provider
    :param priority: (optional) The priority of the provider while searching a product.
                     Lower value means lower priority. (Default: 0)
    :param roles: The roles of the provider (e.g. "host", "producer", "licensor", "processor")
    :param description: (optional) A short description of the provider
    :param url: URL to the webpage representing the provider
    :param api: (optional) The configuration of a plugin of type Api
    :param search: (optional) The configuration of a plugin of type Search
    :param products: (optional) The collections supported by the provider
    :param download: (optional) The configuration of a plugin of type Download
    :param auth: (optional) The configuration of a plugin of type Authentication
    :param search_auth: (optional) The configuration of a plugin of type Authentication for search
    :param download_auth: (optional) The configuration of a plugin of type Authentication for download
    :param kwargs: Additional configuration variables for this provider
    """

    yaml_loader = yaml.Loader
    yaml_dumper = yaml.SafeDumper
    yaml_tag = "!provider"

    name: str
    group: str
    priority: int = 0
    enabled: bool = True
    fetchable: bool
    roles: list[str]
    description: str
    url: str
    api: PluginConfig
    search: PluginConfig
    products: dict[str, dict[str, Any]]
    download: PluginConfig
    auth: PluginConfig
    search_auth: PluginConfig
    download_auth: PluginConfig

    def __setstate__(self, state: dict[str, Any]) -> None:
        """Finalize the config when building from yaml."""
        self.__dict__.update(state)
        self._finalize()

    def __contains__(self, key):
        """Check if a key is in the ProviderConfig."""
        return key in self.__dict__

    @classmethod
    def from_yaml(cls, loader: yaml.Loader, node: Any) -> Generator[Self, None, None]:
        """Build a :class:`~eodag.config.ProviderConfig` from Yaml."""
        cls.validate(
            tuple(node_key.value for node_key, _ in node.value), check_name=False
        )
        for node_key, node_value in node.value:
            if node_key.value == "name":
                node_value.value = slugify(node_value.value).replace("-", "_")
            elif node_key.value in PLUGINS_TOPIC_KEYS:
                if node_value.tag != PluginConfig.yaml_tag:
                    msg = "Provider plugin topic '%s' must be tagged with '%s'" % (
                        node_key.value,
                        PluginConfig.yaml_tag,
                    )
                    raise MisconfiguredError(msg)
        return loader.construct_yaml_object(node, cls)

    @classmethod
    def from_mapping(cls, mapping: dict[str, Any]) -> Self:
        """Build a :class:`~eodag.config.ProviderConfig` from a mapping."""
        cls.validate(mapping, check_name=True)
        # Create a deep copy to avoid modifying the input dict or its nested structures
        mapping_copy = deepcopy(mapping)
        # Slugify the provider name (normalize spaces and special characters)
        if "name" in mapping_copy:
            mapping_copy["name"] = slugify(mapping_copy["name"]).replace("-", "_")
        for key in PLUGINS_TOPIC_KEYS:
            if key not in mapping_copy or mapping_copy[key] is None:
                continue

            _mapping = mapping_copy[key]
            if not isinstance(_mapping, dict):
                _mapping = _mapping.__dict__

            mapping_copy[key] = PluginConfig.from_mapping(_mapping)
        c = cls()
        c.__dict__.update(mapping_copy)
        c._finalize()
        return c

    @staticmethod
    def validate(
        config_keys: tuple[str, ...] | dict[str, Any], check_name: bool = True
    ) -> None:
        """Validate a :class:`~eodag.config.ProviderConfig`.

        :param config_keys: The configurations keys to validate
        :param check_name: Whether to require 'name' key (default True). Set to False for legacy YAML tag parsing.
        """
        if check_name and "name" not in config_keys:
            raise ValidationError("Provider config must have name key")
        if not any(k in config_keys for k in PLUGINS_TOPIC_KEYS):
            raise ValidationError("A provider must implement at least one plugin")
        non_api_keys = [k for k in PLUGINS_TOPIC_KEYS if k != "api"]
        if "api" in config_keys and any(k in config_keys for k in non_api_keys):
            raise ValidationError(
                "A provider implementing an Api plugin must not implement any other type of plugin"
            )

    def update(self, config: Self | dict[str, Any]) -> None:
        """Update the configuration parameters with values from `mapping`.

        :param config: The config from which to override configuration parameters
        """
        source = config if isinstance(config, dict) else config.__dict__

        merge_mappings(
            self.__dict__,
            {
                key: value
                for key, value in source.items()
                if key not in PLUGINS_TOPIC_KEYS and value is not None
            },
        )
        for key in PLUGINS_TOPIC_KEYS:
            current_value: PluginConfig | None = getattr(self, key, None)
            config_value = source.get(key, {})
            if current_value is not None:
                current_value |= config_value
            elif isinstance(config_value, PluginConfig):
                setattr(self, key, config_value)
            elif config_value:
                try:
                    setattr(self, key, PluginConfig.from_mapping(config_value))
                except ValidationError as e:
                    logger.warning(
                        (
                            "Could not add %s Plugin config to %s configuration: %s. "
                            "Try updating existing %s Plugin configs instead."
                        ),
                        key,
                        self.name,
                        str(e),
                        ", ".join([k for k in PLUGINS_TOPIC_KEYS if hasattr(self, k)]),
                    )
        self._finalize()

    def _finalize(self: Self) -> None:
        """Finalize the provider config after construction or update.

        Resets the ``enabled`` flag, applies a few default values (``priority``,
        download ``output_dir``/``delete_archive``, STAC search defaults) and derives
        the ``fetchable`` attribute from the provider configuration.
        """
        # Always reset enabled to True here. disable_providers() is responsible
        # for setting it to False after the full config is built and persisted to
        # the DB. Resetting here ensures that a subsequent update() call (e.g. when
        # merging user conf on top of an already-disabled provider) does not
        # permanently lock the provider as disabled before disable_providers() runs.
        self.enabled = True

        if getattr(self, "priority", None) is None:
            self.priority = 0

        plugin_topics: tuple[tuple[str, str], ...] = (
            ("search", "eodag.plugins.search.base"),
            ("api", "eodag.plugins.apis.base"),
            ("download", "eodag.plugins.download.base"),
            ("auth", "eodag.plugins.authentication.base"),
            ("search_auth", "eodag.plugins.authentication.base"),
            ("download_auth", "eodag.plugins.authentication.base"),
        )
        topic_class_names = {
            "search": "Search",
            "api": "Api",
            "download": "Download",
            "auth": "Authentication",
            "search_auth": "Authentication",
            "download_auth": "Authentication",
        }

        for plugin_key, topic_module in plugin_topics:
            plugin_conf = getattr(self, plugin_key, None)
            plugin_type = getattr(plugin_conf, "type", None)
            if plugin_conf is None or not plugin_type:
                continue

            try:
                topic_class_name = topic_class_names[plugin_key]
                topic_class = getattr(
                    __import__(topic_module, fromlist=[topic_class_name]),
                    topic_class_name,
                )
                topic_class.ensure_plugins_loaded()
                plugin_cls = topic_class.get_plugin_by_class_name(plugin_type)
                if normalize_config := getattr(plugin_cls, "normalize_config", None):
                    normalize_config(self.name, plugin_conf)
            except Exception:
                logger.debug(
                    "Could not normalize %s config for provider %s",
                    plugin_key,
                    getattr(self, "name", None),
                )

        # fetchable is not a default but a value derived from the provider config:
        # True when the search/api plugin declares a collections discovery fetch_url.
        search_conf = getattr(self, "search", None) or getattr(self, "api", None)
        self.fetchable = bool(
            search_conf
            and getattr(search_conf, "discover_collections", {}).get("fetch_url")
        )


def parse_discovery_config_jsonpath(
    discovery_conf: PluginConfig.DiscoverCollections,
) -> PluginConfig.DiscoverCollections:
    """Parse discovery configuration jsonpath expressions into compiled jsonpath objects.

    :param discovery_conf: The discovery configuration to parse
    :returns: The discovery configuration with parsed jsonpath expressions
    """
    # care, some providers do not have result_type property
    if discovery_conf.get("result_type") != "json" or not isinstance(
        discovery_conf.get("results_entry"), str
    ):
        return discovery_conf

    # parse jsonpath expressions for common discovery configuration entries
    discovery_conf_parsed: PluginConfig.DiscoverCollections = {
        **discovery_conf,
        "results_entry": string_to_jsonpath(
            discovery_conf["results_entry"], force=True
        ),
        "generic_collection_id": mtd_cfg_as_conversion_and_querypath(
            {"foo": discovery_conf["generic_collection_id"]}
        )["foo"],
        "generic_collection_parsable_properties": mtd_cfg_as_conversion_and_querypath(
            discovery_conf["generic_collection_parsable_properties"]
        ),
        "generic_collection_parsable_metadata": mtd_cfg_as_conversion_and_querypath(
            discovery_conf["generic_collection_parsable_metadata"]
        ),
    }

    # parse jsonpath expressions for optional discovery configuration entries if they exist
    if "single_collection_parsable_metadata" in discovery_conf:
        discovery_conf_parsed[
            "single_collection_parsable_metadata"
        ] = mtd_cfg_as_conversion_and_querypath(
            discovery_conf["single_collection_parsable_metadata"]
        )

    if "metadata_mapping" in discovery_conf.get(
        "generic_collection_unparsable_properties", {}
    ):
        discovery_conf_parsed["generic_collection_unparsable_properties"] = {
            "metadata_mapping": mtd_cfg_as_conversion_and_querypath(
                discovery_conf["generic_collection_unparsable_properties"][
                    "metadata_mapping"
                ]
            )
        }

    return discovery_conf_parsed


def credentials_in_auth(auth_conf: PluginConfig) -> bool:
    """Check if credentials are set for this Authentication plugin configuration.

    :param auth_conf: Authentication plugin configuration
    :returns: True if credentials are set, else False
    """
    return any(
        c is not None for c in (getattr(auth_conf, "credentials", {}) or {}).values()
    )


def _parse_env_provider_configs() -> dict[str, dict[str, Any]]:
    """Parse ``EODAG__*`` environment variables into a config mapping."""

    def _build_mapping(env_var: str, env_value: str, mapping: dict[str, Any]) -> None:
        parts = env_var.split("__")
        iter_parts = iter(parts)
        env_type = get_type_hints(PluginConfig).get(next(iter_parts, ""), str)
        child_env_type = (
            get_type_hints(env_type).get(next(iter_parts, ""))
            if isclass(env_type)
            else None
        )
        if len(parts) == 2 and child_env_type:
            try:
                env_value = cast_scalar_value(env_value, child_env_type)
            except TypeError:
                logger.warning(
                    f"Could not convert {parts} value {env_value} to {child_env_type}"
                )
            mapping.setdefault(parts[0], {})
            mapping[parts[0]][parts[1]] = env_value
        elif len(parts) == 1:
            try:
                env_value = cast_scalar_value(env_value, env_type)
            except TypeError:
                logger.warning(
                    f"Could not convert {parts[0]} value {env_value} to {env_type}"
                )
            mapping[parts[0]] = env_value
        else:
            new_map = mapping.setdefault(parts[0], {})
            _build_mapping("__".join(parts[1:]), env_value, new_map)

    logger.debug("Loading configuration from environment variables")
    result: dict[str, dict[str, Any]] = {}
    for env_var in os.environ:
        if env_var.startswith("EODAG__"):
            _build_mapping(
                env_var[len("EODAG__") :].lower(),
                os.environ[env_var],
                result,
            )
    return result


def load_locations_config(location_cfg_file: str) -> list[dict[str, Any]]:
    """Load locations configuration.

    This configuration (YML format) will contain a shapefile list associated
    to a name and attribute parameters needed to identify the needed geometry.
    You can also configure parent attributes, which can be used for creating
    a catalogs path when using eodag as a REST server.
    Example of locations configuration file content:

    .. code-block:: yaml

        shapefiles:
            - name: country
                path: /path/to/countries_list.shp
                attr: ISO3
            - name: department
                path: /path/to/FR_departments.shp
                attr: code_insee
                parent:
                name: country
                attr: FRA
    """
    raw_locations_config = load_yml_config(location_cfg_file)

    locations_config = cast(
        list[dict[str, Any]],
        next(iter(raw_locations_config.values())),
    )

    logger.info(
        "Locations configuration loaded from %s",
        location_cfg_file,
    )

    return locations_config


def load_config(config_path: str) -> dict[str, ProviderConfig]:
    """Load the providers configuration into a dictionary from a given file.

    If EODAG_PROVIDERS_WHITELIST is set, only load listed providers.

    :param config_path: The path to the provider config file
    :returns: The default provider's configuration
    """

    try:
        # Providers configs are stored in this file as separated yaml documents
        # Load all of it as plain YAML dictionaries
        providers_configs_dicts: list[dict[str, Any] | ProviderConfig | None] = (
            cached_yaml_load_all(config_path)
        )
    except yaml.parser.ParserError as e:
        logger.error("Unable to load configuration")
        raise e

    # Convert dictionaries to ProviderConfig objects
    providers_configs: list[ProviderConfig] = []
    default_provider_name = Path(config_path).stem
    for provider_dict in providers_configs_dicts:
        if provider_dict is not None:
            if isinstance(provider_dict, ProviderConfig):
                # Legacy standalone !provider files may omit the `name` key.
                # In that case, use the file stem (e.g. wekeo_main.yml -> wekeo_main).
                provider_dict.__dict__.setdefault("name", default_provider_name)
                providers_configs.append(provider_dict)
                continue

            # Each provider YAML file has one provider at the top level
            # The dictionary will have the provider name as key and provider config as value
            for provider_name, provider_config in provider_dict.items():
                if isinstance(provider_config, dict):
                    # Add the name to the config if not already present
                    provider_config.setdefault("name", provider_name)
                    provider_obj = ProviderConfig.from_mapping(provider_config)
                    providers_configs.append(provider_obj)
                elif isinstance(provider_config, ProviderConfig):
                    # Handle legacy YAML tags where name is outside the tag (e.g., "ecmwf: !provider")
                    # Add name if missing since it was not part of the tag node
                    provider_config.__dict__.setdefault("name", provider_name)
                    providers_configs.append(provider_config)

    return {p.name: p for p in providers_configs if p is not None}


def load_yml_config(yml_path: str) -> dict[Any, Any]:
    """Load a conf dictionary from given yml absolute path.

    :returns: The yml configuration file
    """
    config = SimpleYamlProxyConfig(yml_path)
    return dict_items_recursive_apply(config.source, string_to_jsonpath)


def load_stac_config() -> dict[str, Any]:
    """Load the stac configuration into a dictionary.

    :returns: The stac configuration
    """
    return load_yml_config(str(RESOURCES_DIR / "stac.yml"))


def load_stac_api_config() -> dict[str, Any]:
    """Load the stac API configuration into a dictionary.

    :returns: The stac API configuration
    """
    return load_yml_config(str(RESOURCES_DIR / "stac_api.yml"))


def load_stac_provider_config() -> dict[str, Any]:
    """Load the stac provider configuration into a dictionary.

    :returns: The stac provider configuration
    """
    return SimpleYamlProxyConfig(str(RESOURCES_DIR / "stac_provider.yml")).source


def extract_credentials(
    providers_config: dict[str, ProviderConfig],
) -> CredsStoreType:
    """Extract credentials from provider configs (to keep in memory only).

    :returns: {provider_name: {auth_key: credentials_dict}}
    """
    store: CredsStoreType = {}

    for p in providers_config.values():
        provider_creds: dict[str, dict[str, Any]] = {}

        for auth_key in AUTH_TOPIC_KEYS:
            auth_conf = getattr(p, auth_key, None)
            if not auth_conf:
                continue

            if credentials_in_auth(auth_conf):
                provider_creds[auth_key] = dict(auth_conf.credentials)

        if provider_creds:
            store[p.name] = provider_creds

    return store


def get_ext_collections_conf(
    conf_uri: str = EXT_COLLECTIONS_CONF_URI,
) -> dict[str, Any]:
    """Read external collections conf.

    :param conf_uri: URI to local or remote configuration file
    :returns: The external collections configuration
    """
    logger.info("Fetching external collections from %s", conf_uri)
    if conf_uri.lower().startswith("http"):
        # read from remote
        try:
            response = requests.get(
                conf_uri, headers=USER_AGENT, timeout=HTTP_REQ_TIMEOUT
            )
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            logger.debug(e)
            logger.warning(
                "Could not read remote external collections conf from %s", conf_uri
            )
            return {}
    elif conf_uri.lower().startswith("file"):
        conf_uri = uri_to_path(conf_uri)

    # read from local
    try:
        with open(conf_uri, "rb") as f:
            return orjson.loads(f.read())
    except (orjson.JSONDecodeError, FileNotFoundError) as e:
        logger.debug(e)
        logger.warning(
            "Could not read local external collections conf from %s", conf_uri
        )
        return {}


def _get_whitelisted_configs(
    configs: Mapping[str, Union[ProviderConfig, dict[str, Any]]],
    whitelist: Optional[list[str]] = None,
) -> Mapping[str, Union[ProviderConfig, dict[str, Any]]]:
    """Filter configs according to the ``EODAG_PROVIDERS_WHITELIST`` env var.

    :param configs: A mapping of provider names to their configurations.
    :param whitelist: An optional list of provider names to include.
                      If provided, only the providers in this list will be added to the resulting dict.
    :return: A filtered mapping of provider names to configurations.
    """
    if whitelist is None:
        whitelist = [
            provider
            for provider in os.getenv("EODAG_PROVIDERS_WHITELIST", "").split(",")
            if provider
        ]

    if not whitelist:
        return configs
    return {name: conf for name, conf in configs.items() if name in whitelist}


def _share_credentials(configs: dict[str, ProviderConfig]) -> None:
    """Share credentials between plugins with matching criteria.

    :param configs: A mapping of provider names to their configurations.
    """
    auth_confs_with_creds: list[PluginConfig] = []
    for conf in configs.values():
        for auth_key in AUTH_TOPIC_KEYS:
            auth_conf = getattr(conf, auth_key, None)
            if auth_conf is not None and credentials_in_auth(auth_conf):
                auth_confs_with_creds.append(auth_conf)
    if not auth_confs_with_creds:
        return
    for conf in configs.values():
        for key in AUTH_TOPIC_KEYS:
            provider_auth_config = getattr(conf, key, None)
            if provider_auth_config and not credentials_in_auth(provider_auth_config):
                for conf_with_creds in auth_confs_with_creds:
                    if conf_with_creds.matches_target_auth(provider_auth_config):
                        getattr(conf, key).credentials = conf_with_creds.credentials
                        break


def merge_provider_configs(
    configs: dict[str, ProviderConfig],
    new_configs: Mapping[str, Union[ProviderConfig, dict[str, Any]]],
    whitelist: Optional[list[str]] = None,
) -> None:
    """Merge *new_configs* into *configs* in-place.

    Existing configs are updated; new ones are created.  Respects the
    ``EODAG_PROVIDERS_WHITELIST`` env-var when set.

    :param configs: Mutable dict to update.
    :param new_configs: Provider name → config mapping.
    :param whitelist: An optional list of provider names to include.
                      If provided, only the providers in this list will be added to the resulting dict.
    """
    new_configs = _get_whitelisted_configs(new_configs, whitelist)
    for name, conf in new_configs.items():
        if isinstance(conf, dict) and conf.get("name") != name:
            if "name" in conf:
                logger.debug(
                    "%s: config name '%s' overridden by dict key", name, conf["name"]
                )
            conf = {**conf, "name": name}
        elif isinstance(conf, ProviderConfig) and conf.name != name:
            raise ValidationError(
                f"ProviderConfig name '{conf.name}' must match dict key '{name}'"
            )

        try:
            if name in configs:
                configs[name].update(conf)
            elif isinstance(conf, ProviderConfig):
                configs[name] = conf
            else:
                configs[name] = ProviderConfig.from_mapping(conf)
        except Exception:
            import traceback

            operation = "updating" if name in configs else "creating"
            logger.warning("%s: skipped %s due to invalid config", name, operation)
            logger.debug("Traceback:\n%s", traceback.format_exc())

    _share_credentials(configs)


def build_provider_configs(
    configs: Mapping[str, Union[ProviderConfig, dict[str, Any]]],
    whitelist: Optional[list[str]] = None,
) -> dict[str, ProviderConfig]:
    """Build a ``dict[str, ProviderConfig]`` from a configuration mapping.

    :param configs: Provider name → config mapping.
    :param whitelist: An optional list of provider names to include.
                      If provided, only the providers in this list will be added to the resulting dict.
    :returns: A plain dict of providers.
    """
    result: dict[str, ProviderConfig] = {}
    merge_provider_configs(result, configs, whitelist)
    return result


def load_provider_configs(
    providers_cfg_file: Path | None = None,
    providers_cfg_dir: Path = DEFAULT_PROVIDERS_DIR,
    *extra_configs: Mapping[str, ProviderConfig | dict[str, Any]],
    user_cfg_file: str | None = None,
    env_override: bool = True,
    whitelist: list[str] | None = None,
) -> dict[str, ProviderConfig]:
    """Build providers by merging base, extra, user-file and env configs.

    Provider, user configuration and whitelist definitions are loaded from the source configured in
    EODAG settings.

    :param providers_cfg_file: Path to the base provider configuration file,
                               which takes precedence over the directory-based configuration.
    :param providers_cfg_dir: Path to the directory containing provider configuration files, for backward compatibility.
    :param extra_configs: Additional config mappings to merge (e.g. external plugins).
    :param user_cfg_file: Path to a YAML user configuration file.
    :param env_override: Whether to apply ``EODAG__*`` environment variable overrides.
    :param whitelist: An optional list of provider names to include.
                      If provided, only the providers in this list will be added to the resulting dict.
    :returns: A plain dict of providers.
    """
    if providers_cfg_file is not None:
        logger.debug("Loading provider configurations from file %s", providers_cfg_file)
        default_config = load_config(str(providers_cfg_file))
    else:
        logger.debug("Loading provider configurations from directory %s", providers_cfg_dir)
        providers_configs: dict[str, ProviderConfig] = {}

        for config_file in providers_cfg_dir.glob("*.yml"):
            if config_file.is_file():
                providers_configs.update(load_config(str(config_file)))

        default_config = dict(sorted(providers_configs.items()))

    providers = build_provider_configs(default_config, whitelist)

    for cfg in extra_configs:
        merge_provider_configs(providers, cfg, whitelist)

    if user_cfg_file:
        logger.info("Loading user configuration from: %s", os.path.abspath(user_cfg_file))
        try:
            with open(os.path.abspath(os.path.realpath(user_cfg_file)), "r") as fh:
                config_in_file = yaml.safe_load(fh)
        except yaml.parser.ParserError as e:
            logger.error("Unable to load configuration file %s", user_cfg_file)
            raise e
        if config_in_file:
            merge_provider_configs(providers, config_in_file, whitelist)

    if env_override:
        env_configs = _parse_env_provider_configs()
        if env_configs:
            merge_provider_configs(providers, env_configs, whitelist)

    return providers


def _has_matching_external_auth(
    name: str,
    conf: ProviderConfig,
    configs: dict[str, ProviderConfig],
) -> bool:
    """Check whether another provider exposes an auth plugin that can authenticate
    *conf*'s search/api requests.

    A provider needing authentication for search but having no auth plugin of its own
    can still be used if another provider declares an auth plugin whose
    ``matching_url`` matches this provider's search/api ``api_endpoint`` or whose
    ``matching_conf`` is a subset of this provider's search/api configuration.
    This mirrors the runtime auth resolution done by
    :meth:`~eodag.plugins.manager.PluginManager.get_auth_plugin`, which matches an
    auth plugin against the associated plugin's ``api_endpoint`` and config across
    all enabled providers, regardless of whether the associated plugin is a Search
    or an Api plugin.

    :param name: Name of the provider being checked.
    :param conf: Provider config being checked.
    :param configs: All known provider configs.
    :returns: True if a matching external auth plugin with credentials exists.
    """
    associated_conf = getattr(conf, "search", None) or getattr(conf, "api", None)
    if associated_conf is None:
        return False
    api_endpoint = getattr(associated_conf, "api_endpoint", None)

    for other_name, other_conf in configs.items():
        if other_name == name or not getattr(other_conf, "enabled", True):
            continue
        for auth_key in AUTH_TOPIC_KEYS:
            auth_conf = getattr(other_conf, auth_key, None)
            if auth_conf is None or not credentials_in_auth(auth_conf):
                continue
            # match by url against this provider's search/api api_endpoint
            plugin_matching_url = getattr(auth_conf, "matching_url", None)
            if (
                api_endpoint
                and plugin_matching_url
                and re.match(rf"{plugin_matching_url}", api_endpoint)
            ):
                return True
            # match by conf: auth matching_conf is a subset of the search/api config
            plugin_matching_conf = getattr(auth_conf, "matching_conf", None)
            if (
                plugin_matching_conf
                and associated_conf.__dict__.items() >= plugin_matching_conf.items()
            ):
                return True
    return False


def disable_providers(
    configs: dict[str, ProviderConfig],
    plugins_manager: PluginManager,
) -> None:
    """Disable providers that cannot be used due to missing plugins or credentials.

    A provider is disabled when:
    - it references a plugin class that failed to load (skipped_plugins),
    - it requires authentication but no credentials or auth plugin are configured,
    - it has no usable api/search plugin (no ``type`` key on the plugin config).

    This function mutates the ``enabled`` flag on each :class:`ProviderConfig` in
    *configs* directly; it does not return anything.

    :param configs: Provider configs dict (mutated in-place).
    :param plugins_manager: PluginManager instance containing skipped plugins.
    """
    for name, conf in configs.items():
        # Disable providers that depend on a plugin that could not be imported
        if any(
            isinstance(v, PluginConfig) and getattr(v, "type", None) in plugins_manager.skipped_plugins
            for v in conf.__dict__.values()
        ):
            conf.enabled = False
            plugins_manager.pruned_providers_reasons[name] = {
                "reason": "; ".join(
                    plugins_manager.get_skipped_plugin_messages(conf)
                ),
                "reason_type": "skipped_plugin",
            }
            logger.debug(
                "%s: provider needing unavailable plugin has been disabled", name
            )
            continue

        # Disable providers that need auth but have no usable credentials

        # Api plugin with need_auth: credentials are usually embedded in the api
        # config itself, but the provider may also rely on an auth plugin exposed by
        # another provider (matched by url/conf at runtime, see
        # PluginManager.get_auth_plugin), so check for that before disabling.
        if hasattr(conf, "api") and getattr(conf.api, "need_auth", False):
            if not credentials_in_auth(conf.api) and not _has_matching_external_auth(
                name, conf, configs
            ):
                conf.enabled = False
                logger.info(
                    "%s: provider needing auth for search has been disabled because no credentials could be found",
                    name,
                )
                reason = "provider needing auth for search was disabled because no credentials could be found"
                plugins_manager.pruned_providers_reasons[name] = {
                    "reason": reason,
                    "reason_type": "missing_credentials",
                }
                logger.info(
                    "%s: %s",
                    name,
                    reason,
                )

        # Search plugin with need_auth: a separate auth/search_auth plugin with
        # credentials is required
        elif hasattr(conf, "search") and getattr(conf.search, "need_auth", False):
            if not hasattr(conf, "auth") and not hasattr(conf, "search_auth"):
                # No auth plugin attached to this provider. It may still be usable
                # if another provider exposes an auth plugin matching this
                # provider's search endpoint (by url) or search config (by conf).
                if _has_matching_external_auth(name, conf, configs):
                    continue
                conf.enabled = False
                reason = "provider needing auth for search was disabled because no auth plugin could be found"
                plugins_manager.pruned_providers_reasons[name] = {
                    "reason": reason,
                    "reason_type": "missing_auth_plugin",
                }
                logger.info(
                    "%s: %s",
                    name,
                    reason,
                )
                continue

            # search_auth takes precedence over auth when present
            credentials_exist = (
                hasattr(conf, "search_auth") and credentials_in_auth(conf.search_auth)
            ) or (
                not hasattr(conf, "search_auth")
                and hasattr(conf, "auth")
                and credentials_in_auth(conf.auth)
            )
            if not credentials_exist:
                conf.enabled = False
                reason = "provider needing auth for search was disabled because no credentials could be found"
                plugins_manager.pruned_providers_reasons[name] = {
                    "reason": reason,
                    "reason_type": "missing_credentials",
                }
                logger.info(
                    "%s: %s",
                    name,
                    reason,
                )

        # Disable providers with no functional search/api plugin ---
        # This catches two distinct situations:
        # 1. The provider has neither an `api` nor a `search` key at all.
        # 2. The provider has an `api`/`search` key but with no `type` — typically a
        #    credentials-only entry from the user conf (e.g. ecmwf/usgs with only
        #    `api.credentials`). Such entries pass PluginConfig.validate() because
        #    credentials are present, but the PluginConfig cannot be instantiated
        #    without a `type`. We emit a distinct log message for each sub-case so
        #    users can tell whether they forgot the plugin key entirely or forgot to
        #    set the plugin type.
        elif (not hasattr(conf, "api") or getattr(conf.api, "type", None) is None) and (
            not hasattr(conf, "search") or getattr(conf.search, "type", None) is None
        ):
            conf.enabled = False
            has_plugin_key = hasattr(conf, "api") or hasattr(conf, "search")
            if has_plugin_key:
                # Plugin section exists but no type is set (credentials-only stub)
                reason = "provider has been disabled because its api or search plugin has no type configured"
                plugins_manager.pruned_providers_reasons[name] = {
                    "reason": reason,
                    "reason_type": "missing_search_plugin_type",
                }
                logger.info(
                    "%s: %s",
                    name,
                    reason,
                )
            else:
                # No api or search section at all
                reason = "provider has been disabled because no api or search plugin could be found"
                plugins_manager.pruned_providers_reasons[name] = {
                    "reason": reason,
                    "reason_type": "missing_search_plugin",
                }
                logger.info(
                    "%s: %s",
                    name,
                    reason,
                )
