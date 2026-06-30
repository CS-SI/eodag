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
"""EODAG Command Line interface

Usage: eodag [OPTIONS] COMMAND [ARGS]...

  Earth Observation Data Access Gateway: work on EO products from any
  provider

Options:
  -v, --verbose  Control the verbosity of the logs. For maximum verbosity,
                 type -vvv
  --help         Show this message and exit.

Commands:
  discover         Fetch providers to discover collections
  download         Download a list of products from a serialized search...
  list             List supported collections
  queryables       List the queryable parameters of a provider and/or a...
  search           Search satellite images by their collections,...
  version          Print eodag version and exit

  noqa: D103
"""

from __future__ import annotations

import functools
import json
import sys
from importlib.metadata import metadata
from typing import TYPE_CHECKING, Any, Callable, Mapping
from urllib.parse import parse_qs

import click
import yaml

from eodag.utils import DEFAULT_LIMIT, DEFAULT_PAGE

if TYPE_CHECKING:
    from click import Context

    from eodag.api.search_result import SearchResult

# A list of supported crunchers that the user can choose (see --cruncher option below)
CRUNCHERS = [
    "FilterLatestByName",
    "FilterLatestIntersect",
    "FilterOverlap",
    "FilterProperty",
    "FilterDate",
]


class IndentedSafeDumper(yaml.SafeDumper):
    """PyYAML dumper that indents block sequence items under their mapping key."""

    def increase_indent(self, flow: bool = False, indentless: bool = False) -> None:
        """Force indentation for block sequence items."""
        return super().increase_indent(flow, False)


class MutuallyExclusiveOption(click.Option):
    """Mutually Exclusive Options for Click
    from https://gist.github.com/jacobtolar/fb80d5552a9a9dfc32b12a829fa21c0c
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.mutually_exclusive = set(kwargs.pop("mutually_exclusive", []))
        help = kwargs.get("help", "")
        if self.mutually_exclusive:
            ex_str = ", ".join(self.mutually_exclusive)
            kwargs["help"] = help + (
                " NOTE: This argument is mutually exclusive with  arguments: ["
                + ex_str
                + "]."
            )
        super(MutuallyExclusiveOption, self).__init__(*args, **kwargs)

    def handle_parse_result(
        self, ctx: Context, opts: Mapping[str, Any], args: list[str]
    ):
        """Raise error or use parent handle_parse_result()"""
        if self.mutually_exclusive.intersection(opts) and self.name in opts:
            raise click.UsageError(
                "Illegal usage: `{}` is mutually exclusive with arguments `{}`.".format(
                    self.name, ", ".join(self.mutually_exclusive)
                )
            )

        return super(MutuallyExclusiveOption, self).handle_parse_result(ctx, opts, args)


def _deprecated_cli(message: str, version: str | None = None) -> Callable[..., Any]:
    """Decorator to mark a CLI command as deprecated and print a bold yellow warning."""
    version_msg = f" -- Deprecated since v{version}" if version else ""

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            full_message = f"DEPRECATED: {message}{version_msg}"
            click.echo(click.style(full_message, fg="yellow", bold=True), err=True)
            return func(*args, **kwargs)

        return wrapper

    return decorator


class EodagGroup(click.Group):
    """Click group that prints errors raised by its commands as a one-line message.

    The full traceback is only shown at maximum verbosity (``-vvv``).
    """

    def invoke(self, ctx: Context) -> Any:
        """Invoke the group and its commands, turning their errors into a one-line message"""
        try:
            return super().invoke(ctx)
        except (click.ClickException, click.exceptions.Exit, click.Abort):
            # already handled by click
            raise
        except Exception as e:
            if ctx.params.get("verbose", 0) >= 3:
                raise
            from eodag.utils.exceptions import EodagError

            # eodag errors have a meaningful message, show the type of other errors
            message = str(e)
            if not message:
                message = type(e).__name__
            elif not isinstance(e, EodagError):
                message = f"{type(e).__name__}: {message}"
            raise click.ClickException(message) from e


def _raise_search_error(results: SearchResult) -> None:
    """Raise a recorded error when the search returned no products."""
    if not results and results.errors:
        raise results.errors[0][1]


@click.group(cls=EodagGroup, chain=True)
@click.option(
    "-v",
    "--verbose",
    count=True,
    help="Control the verbosity of the logs. For maximum verbosity, type -vvv",
)
@click.pass_context
def eodag_cli(ctx: Context, verbose: int) -> None:
    """Earth Observation Data Access Gateway: work on EO products from any provider"""
    if ctx.obj is None:
        ctx.obj = {}
    ctx.obj["verbosity"] = verbose


@eodag_cli.command(name="version", help="Print eodag version and exit")
def version() -> None:
    """Print eodag version and exit"""
    click.echo(
        "{__title__} ({__description__}): version {__version__}".format(
            __title__=metadata("eodag")["Name"],
            __description__=metadata("eodag")["Summary"],
            __version__=metadata("eodag")["Version"],
        )
    )


@eodag_cli.command(
    name="search",
    help="Search satellite images by their collections, instruments, constellation, "
    "platform, processing level or sensor type. It is mandatory to provide "
    "at least one of the previous criteria for eodag to perform a search. "
    "Optionally crunch the search results before storing them in a geojson file",
)
@click.option(
    "-f",
    "--conf",
    help="File path to the user configuration file with its credentials, default is ~/.config/eodag/eodag.yml",
    type=click.Path(exists=True),
)
@click.option(
    "-l",
    "--locs",
    help="File path to the user locations configuration file, default is ~/.config/eodag/locations.yml",
    type=click.Path(exists=True),
)
@click.option("-p", "--provider", help="Search on this provider")
@click.option(
    "-b",
    "--box",
    type=(float,) * 4,
    default=(None,) * 4,
    cls=MutuallyExclusiveOption,
    mutually_exclusive=["geom"],
    help="Search for a product on a bounding box, providing its minlon, minlat, maxlon and maxlat (in this order).",
)
@click.option(
    "-g",
    "--geom",
    cls=MutuallyExclusiveOption,
    mutually_exclusive=["box"],
    help="Search for a product on a geometry, providing its WKT representation.",
)
@click.option(
    "-s",
    "--start",
    type=click.DateTime(),
    help="Start sensing time in ISO8601 format (e.g. '1990-11-26', '1990-11-26T14:30:10'). UTC is assumed",
)
@click.option(
    "-e",
    "--end",
    type=click.DateTime(),
    help="End sensing time in ISO8601 format (e.g. '1990-11-26', '1990-11-26T14:30:10'). UTC is assumed",
)
@click.option("-c", "--collection", help="The collection to search")
@click.option("--instruments", help="Search for products matching these instruments")
@click.option("--platform", help="Search for products matching this platform")
@click.option("--constellation", help="Search for products matching this constellation")
@click.option(
    "--processing-level", help="Search for products matching this processing level"
)
@click.option("--sensor-type", help="Search for products matching this type of sensor")
@click.option(
    "--cloud-cover",
    type=click.IntRange(0, 100),
    help="Maximum cloud cover percentage needed for the product",
)
@click.option("--id", help="Search for the product identified by this id")
@click.option(
    "--locations",
    type=str,
    help="Custom query-string argument(s) to select locations. "
    "Format :'key1=value1&key2=value2'. Example: --locations country=FRA&continent=Africa",
)
@click.option(
    "-q",
    "--query",
    type=str,
    help="Custom query-string argument(s). Format :'key1=value1&key2=value2'",
)
@click.option(
    "--cruncher",
    type=click.Choice(CRUNCHERS),
    multiple=True,
    help="A cruncher to be applied to search results. Repeat option many times to apply many crunchers",
)
@click.option(
    "--cruncher-args",
    type=(str,) * 3,
    multiple=True,
    help="Named arguments acting as the parameters of a cruncher. "
    "Enter it like this: --cruncher-args <CruncherName> <arg-name> <arg-value>. "
    "Repeat option many times to give many args to a cruncher",
)
@click.option(
    "--storage",
    type=click.Path(dir_okay=False, writable=True, readable=False),
    default="search_results.geojson",
    help="Path to the file where to store search results (.geojson extension will be "
    "automatically appended to the filename). [default: search_results.geojson]",
)
@click.option(
    "--items",
    type=int,
    show_default=False,
    help="(DEPRECATED, use limit instead) The number of items to return. Eodag is bound to "
    "whatever limitation the providers have on the number of results they return. This option "
    "allows to control how many items eodag should request "
    f"[default: {DEFAULT_LIMIT}]",
)
@click.option(
    "--limit",
    type=int,
    show_default=False,
    help="The number of items to return. Eodag is bound to whatever limitation the "
    "providers have on the number of results they return. This option allows "
    "to control how many items eodag should request "
    f"[default: {DEFAULT_LIMIT}]",
)
@click.option(
    "--page",
    type=int,
    default=DEFAULT_PAGE,
    show_default=True,
    help="Retrieve the given page",
)
@click.option(
    "--all",
    is_flag=True,
    help="Retrieve ALL the products that match the search criteria. It collects "
    "products by iterating over the results pages until no more products are available."
    "At each iteration, the maximum number of items searched is either 'items' if set, "
    "or a maximum value defined internally for the requested provider, or a default "
    "maximum value equals to 50.",
)
@click.option(
    "--count",
    is_flag=True,
    help="Make a count request together with search (Enabling count will significantly "
    "slow down search requests for some providers, and might be unavailable for some"
    "others).",
)
@click.pass_context
def search_crunch(ctx: Context, **kwargs: Any) -> None:
    """Search collections and optionnaly apply crunchers to search results"""
    # Process inputs for search
    provider = kwargs.pop("provider")
    collection = kwargs.pop("collection")
    instruments = kwargs.pop("instruments")
    platform = kwargs.pop("platform")
    constellation = kwargs.pop("constellation")
    processing_level = kwargs.pop("processing_level")
    sensor_type = kwargs.pop("sensor_type")
    id_ = kwargs.pop("id")
    locations_qs = kwargs.pop("locations")
    custom = kwargs.pop("query")
    if not any(
        [
            collection,
            instruments,
            platform,
            constellation,
            processing_level,
            sensor_type,
            id_,
        ]
    ):
        with click.Context(search_crunch) as ctx:
            click.echo("Give me some work to do. See below for how to do that:")
            click.echo()
            click.echo(search_crunch.get_help(ctx))
        sys.exit(-1)

    from eodag.api.core import EODataAccessGateway
    from eodag.utils.dates import to_iso_utc_string
    from eodag.utils.logging import setup_logging

    setup_logging(verbose=ctx.obj["verbosity"])

    if kwargs["box"] != (None,) * 4:
        rect = kwargs.pop("box")
        footprint = {
            "lonmin": rect[0],
            "latmin": rect[1],
            "lonmax": rect[2],
            "latmax": rect[3],
        }
    else:
        footprint = kwargs.pop("geom")

    start_date = kwargs.pop("start")
    stop_date = kwargs.pop("end")
    criteria: dict[str, Any] = {
        "provider": provider,
        "geometry": footprint,
        "start_datetime": None,
        "end_datetime": None,
        "eo:cloud_cover": kwargs.pop("cloud_cover"),
        "collection": collection,
        "instruments": instruments,
        "constellation": constellation,
        "platform": platform,
        "processing:level": processing_level,
        "eodag:sensor_type": sensor_type,
        "id": id_,
    }
    if custom:
        custom_dict = parse_qs(custom)
        for k, v in custom_dict.items():
            if isinstance(v, list) and len(v) == 1:
                criteria[k] = v[0]
            else:
                criteria[k] = v
    if locations_qs is not None:
        locations = {key: val[0] for key, val in parse_qs(locations_qs).items()}
    else:
        locations = None
    criteria["locations"] = locations
    if start_date:
        criteria["start_datetime"] = to_iso_utc_string(start_date)
    if stop_date:
        criteria["end_datetime"] = to_iso_utc_string(stop_date)
    conf_file = kwargs.pop("conf")
    if conf_file:
        conf_file = click.format_filename(conf_file)
    locs_file = kwargs.pop("locs")
    if locs_file:
        locs_file = click.format_filename(locs_file)

    count = kwargs.pop("count")

    # Process inputs for crunch
    cruncher_names: set[Any] = set(kwargs.pop("cruncher") or [])
    cruncher_args = kwargs.pop("cruncher_args")
    cruncher_args_dict: dict[str, dict[str, Any]] = {}
    if cruncher_args:
        for cruncher, argname, argval in cruncher_args:
            cruncher_args_dict.setdefault(cruncher, {}).setdefault(argname, argval)

    items = kwargs.pop("items")
    if items is not None:
        click.echo(
            click.style(
                "DEPRECATED: --items is deprecated, use --limit instead -- Deprecated since v4.0",
                fg="yellow",
                bold=True,
            ),
            err=True,
        )
    limit = kwargs.pop("limit") or items
    page = kwargs.pop("page") or 1

    gateway = EODataAccessGateway(
        user_conf_file_path=conf_file, locations_conf_path=locs_file
    )

    # Search
    get_all_products = kwargs.pop("all")
    if get_all_products:
        # search_all needs limit to be None if the user lets eodag determines
        # what value it should take.
        limit = None if limit is None else limit
        results = gateway.search_all(limit=limit, **criteria)
    else:
        # search should better take a value that is not None
        limit = DEFAULT_LIMIT if limit is None else limit
        results = gateway.search(count=count, page=page, limit=limit, **criteria)
    _raise_search_error(results)
    if not get_all_products and results.number_matched is not None:
        click.echo("Found a total number of {} products".format(results.number_matched))
    click.echo("Returned {} products".format(len(results)))

    # Crunch !
    crunch_args = {
        cruncher_name: cruncher_args_dict.get(cruncher_name, {})
        for cruncher_name in cruncher_names
    }
    if crunch_args:
        results = gateway.crunch(results, search_criteria=criteria, **crunch_args)

    storage_filepath = kwargs.pop("storage")
    if not storage_filepath.endswith(".geojson"):
        storage_filepath += ".geojson"
    result_storage = gateway.serialize(results, filename=storage_filepath)
    click.echo("Results stored at '{}'".format(result_storage))
    ctx.obj["search_results"] = results


@eodag_cli.command(name="list", help="List supported collections")
@click.option("-p", "--provider", help="List collections supported by this provider")
@click.option(
    "--instruments", help="List collections originating from these instruments"
)
@click.option("--platform", help="List collections originating from this platform")
@click.option(
    "--constellation",
    help="List collections originating from this constellation",
)
@click.option("--processing-level", help="List collections of processing level")
@click.option(
    "--sensor-type", help="List collections originating from this type of sensor"
)
@click.option(
    "--json",
    is_flag=True,
    cls=MutuallyExclusiveOption,
    mutually_exclusive=["yaml"],
    help="Print full collection information as JSON",
)
@click.option(
    "--yaml",
    is_flag=True,
    cls=MutuallyExclusiveOption,
    mutually_exclusive=["json"],
    help="Print full collection information as YAML",
)
@click.pass_context
def list_col(ctx: Context, **kwargs: Any) -> None:
    """Print the list of supported collections"""
    from eodag.api.collection import CollectionsList
    from eodag.api.core import EODataAccessGateway
    from eodag.utils.exceptions import NoMatchingCollection, UnsupportedProvider
    from eodag.utils.logging import setup_logging

    setup_logging(verbose=ctx.obj["verbosity"])
    dag = EODataAccessGateway()
    provider = kwargs.pop("provider")
    json_output = kwargs.pop("json")
    yaml_output = kwargs.pop("yaml")

    # Map the CLI's snake_case options to the STAC-style keys expected by
    # _build_collections_filter (processing_level -> processing:level,
    # sensor_type -> eodag:sensor_type).
    properties = {
        "instruments": kwargs.get("instruments"),
        "platform": kwargs.get("platform"),
        "constellation": kwargs.get("constellation"),
        "processing:level": kwargs.get("processing_level"),
        "eodag:sensor_type": kwargs.get("sensor_type"),
    }

    try:
        collections_filter = dag._build_collections_filter(properties)
        matching_ids: list[str] = dag.list_collections(**collections_filter).ids
    except NoMatchingCollection:
        matching_ids = []
    if not matching_ids and any(
        kwargs[arg]
        for arg in [
            "instruments",
            "constellation",
            "platform",
            "processing_level",
            "sensor_type",
        ]
    ):
        click.echo("No collection match the following criteria you provided:")
        click.echo(
            "\n".join(
                "-{param}={value}".format(**locals())
                for param, value in kwargs.items()
                if value is not None
            )
        )
        sys.exit(1)
    try:
        if matching_ids:
            collections = CollectionsList(
                [
                    col
                    for col in dag.list_collections(
                        providers=[provider] if provider else None
                    )
                    if col.id in matching_ids
                ]
            )
        else:
            collections = dag.list_collections(
                providers=[provider] if provider else None
            )
        formatted_collections = {
            collection.id: collection.model_dump(
                mode="json", exclude_none=True, exclude={"id"}
            )
            for collection in collections
        }
        if json_output:
            click.echo(json.dumps(formatted_collections))
        elif yaml_output:
            click.echo(
                yaml.dump(
                    formatted_collections,
                    Dumper=IndentedSafeDumper,
                    sort_keys=False,
                    allow_unicode=True,
                )
            )
        elif collections:
            click.echo("\n".join(collection.id for collection in collections))
    except UnsupportedProvider:
        click.echo("Unsupported provider. You may have a typo")
        click.echo("Available providers: {}".format(", ".join(dag.providers.names)))
        sys.exit(1)


@eodag_cli.command(
    name="queryables",
    help="List the queryable parameters of a provider and/or a collection",
)
@click.option("-p", "--provider", help="List the queryables of this provider")
@click.option(
    "-c", "--collection", help="List the queryables available for this collection"
)
@click.option(
    "--json",
    is_flag=True,
    cls=MutuallyExclusiveOption,
    mutually_exclusive=["yaml"],
    help="Print the detailed queryables schema as JSON.",
)
@click.option(
    "--yaml",
    is_flag=True,
    cls=MutuallyExclusiveOption,
    mutually_exclusive=["json"],
    help="Print the detailed queryables schema as YAML.",
)
@click.pass_context
def list_queryables(ctx: Context, **kwargs: Any) -> None:
    """Print the queryable parameters of a provider and/or a collection"""
    from eodag.api.core import EODataAccessGateway
    from eodag.utils.exceptions import UnsupportedProvider
    from eodag.utils.logging import setup_logging

    setup_logging(verbose=ctx.obj["verbosity"])
    dag = EODataAccessGateway()
    provider = kwargs.pop("provider")
    json_output = kwargs.pop("json")
    yaml_output = kwargs.pop("yaml")
    search_kwargs = {k: v for k, v in kwargs.items() if v}
    try:
        queryables = dag.list_queryables(provider=provider, **search_kwargs)
    except UnsupportedProvider as e:
        # unknown provider, provider not supporting the collection...: keep the details
        click.echo(str(e))
        if provider and provider not in dag.providers.names + dag.providers.groups:
            click.echo("Available providers: {}".format(", ".join(dag.providers.names)))
        sys.exit(1)

    if json_output:
        click.echo(json.dumps(queryables.get_model_json_schema()))
    elif yaml_output:
        click.echo(
            yaml.dump(
                queryables.get_model_json_schema(),
                Dumper=IndentedSafeDumper,
                sort_keys=False,
                allow_unicode=True,
            )
        )
    elif queryables:
        click.echo("\n".join(queryables))


@eodag_cli.command(name="discover", help="Fetch providers to discover collections")
@click.option("-p", "--provider", help="Fetch only the given provider")
@click.option(
    "--storage",
    type=click.Path(dir_okay=False, writable=True, readable=False),
    default="ext_collections.json",
    help="Path to the file where to store external collections configuration "
    "(.json extension will be automatically appended to the filename). "
    "[default: ext_collections.json]",
)
@click.pass_context
def discover_col(ctx: Context, **kwargs: Any) -> None:
    """Fetch external collections configuration and save result"""
    from eodag.api.core import EODataAccessGateway
    from eodag.utils.logging import setup_logging

    setup_logging(verbose=ctx.obj["verbosity"])
    dag = EODataAccessGateway()
    provider = kwargs.pop("provider")

    ext_collections_conf = (
        dag.discover_collections(provider=provider)
        if provider
        else dag.discover_collections()
    )

    storage_filepath = kwargs.pop("storage")
    if not storage_filepath.endswith(".json"):
        storage_filepath += ".json"
    with open(storage_filepath, "w") as f:
        json.dump(ext_collections_conf, f)
    click.echo("Results stored at '{}'".format(storage_filepath))


@eodag_cli.command(
    help="""Download a list of products from a serialized search result or STAC items URLs/paths

Examples:

  eodag download --search-results /path/to/search_results.geojson

  eodag download --stac-item https://example.com/stac/item1.json --stac-item /path/to/item2.json
""",
)
@click.option(
    "--search-results",
    type=click.Path(exists=True, dir_okay=False),
    help="Path to a serialized search result",
)
@click.option(
    "--stac-item",
    multiple=True,
    help="URL/path of a STAC item to download (multiple values accepted)",
)
@click.option(
    "-f",
    "--conf",
    type=click.Path(exists=True),
    help="File path to the user configuration file with its credentials [default: ~/.config/eodag/eodag.yml]",
)
@click.option(
    "--quicklooks",
    is_flag=True,
    show_default=False,
    help="Download only quicklooks of products instead full set of files",
)
@click.option(
    "--asset",
    help="Regex filter to identify assets to download instead of the full product",
)
@click.option(
    "--roles",
    multiple=True,
    help="Only download the assets having at least one of these roles, combined with --asset if given "
    "(multiple values accepted)",
)
@click.option(
    "--output-dir",
    type=click.Path(dir_okay=True, file_okay=False),
    help="Products or quicklooks download directory [default: local temporary directory]",
)
@click.option(
    "--max-workers",
    type=int,
    help="The maximum number of workers to use for downloading products and assets in parallel",
)
@click.pass_context
def download(ctx: Context, **kwargs: Any) -> None:
    """Download a bunch of products from a serialized search result"""
    search_result_path = kwargs.pop("search_results")
    stac_items = kwargs.pop("stac_item")
    search_results = ctx.obj.get("search_results")
    if not search_result_path and not stac_items and search_results is None:
        with click.Context(download) as ctx:
            click.echo("Nothing to do (no search results file or stac item provided)")
            click.echo(download.get_help(ctx))
        sys.exit(1)

    from concurrent.futures import ThreadPoolExecutor

    from eodag.api.core import EODataAccessGateway
    from eodag.api.search_result import SearchResult
    from eodag.utils.exceptions import NotAvailableError
    from eodag.utils.logging import setup_logging

    setup_logging(verbose=ctx.obj["verbosity"])
    conf_file = kwargs.pop("conf")
    if conf_file:
        conf_file = click.format_filename(conf_file)

    satim_api = EODataAccessGateway(user_conf_file_path=conf_file)

    search_results = search_results or SearchResult([])
    if search_result_path:
        search_results.extend(satim_api.deserialize_and_register(search_result_path))
    if stac_items:
        search_results.extend(satim_api.import_stac_items(list(stac_items)))

    output_dir = kwargs.pop("output_dir")
    asset = kwargs.pop("asset")
    roles = kwargs.pop("roles")
    get_quicklooks = kwargs.pop("quicklooks")

    if get_quicklooks:
        # Download only quicklooks
        click.echo(
            "Flag 'quicklooks' specified, downloading only quicklooks of products"
        )

        for product in search_results:
            downloaded_file = product.get_quicklook(output_dir=output_dir)
            if not downloaded_file:
                click.echo(
                    "A quicklook may have been downloaded but we cannot locate it. "
                    "Increase verbosity for more details: `eodag -v download [OPTIONS]`"
                )
            else:
                click.echo("Downloaded {}".format(downloaded_file))

    else:
        # Download products
        executor = ThreadPoolExecutor(max_workers=kwargs.pop("max_workers"))
        download_kwargs: dict[str, Any] = {"asset": asset} if asset is not None else {}
        if roles:
            download_kwargs["roles"] = list(roles)
        try:
            downloaded_files = satim_api.download_all(
                search_results,
                output_dir=output_dir,
                executor=executor,
                **download_kwargs,
            )
        except NotAvailableError as e:
            # download_all checks the asset and roles filters before attempting any download
            click.echo(f"Error: {e}")
            sys.exit(1)
        if downloaded_files and len(downloaded_files) > 0:
            for downloaded_file in downloaded_files:
                if downloaded_file is None:
                    click.echo(
                        "A file may have been downloaded but we cannot locate it"
                    )
                else:
                    click.echo("Downloaded {}".format(downloaded_file))
        else:
            click.echo(
                "Error during download, a file may have been downloaded but we cannot locate it"
            )


if __name__ == "__main__":
    eodag_cli(obj={})
