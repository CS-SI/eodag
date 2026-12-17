.. _cli_user_guide:

CLI User Guide
==============

Make sure you correctly followed instructions on :ref:`configure`.

Then you can start playing with it:

* Run ``eodag --help`` to display all the available options and commands:

.. command-output:: eodag --help

* Each command has its own help, see for instance the help of the ``list`` command with ``eodag list --help``.

* By default the command line interface of eodag is set to the minimum **verbosity level**. You can print more
  log messages by adding ``-v`` to eodag master command. The more ``v`` given (up to 3), the more verbose the tool is.
  This feature comes in handy when you want to inspect an error or an unexpected behaviour. 4 different verbosity levels
  are offered to you:

.. code-block:: console

        eodag list
        eodag -v list
        eodag -vv list
        eodag -vvv list

* When a command fails, eodag prints a one-line error message and exits with a non-zero status. Use the maximum
  verbosity level (``-vvv``) to also print the full Python traceback.

Search
------

.. command-output:: eodag search --help

* To search for products and crunch the results of the search:

.. code-block:: console

        eodag search \
        --conf my_conf.yml \
        --box 1 43 2 44 \
        --start 2018-01-01 --end 2018-01-31 \
        --collection S2_MSI_L1C \
        --all \
        --storage my_search.geojson

The request above searches for `S2_MSI_L1C` collections in a given bounding box, in January 2018. The command fetches
internally all the products that match these criteria. Without ``--all``, it would only fetch the products found on the
first result page. It finally saves the results in a GeoJSON file.

You can pass arguments to a cruncher on the command line by doing this (example with using ``FilterOverlap`` cruncher
which takes ``minimum_overlap`` as argument):

.. code-block:: console

        eodag search -f my_conf.yml -b 1 43 2 44 -s 2018-01-01 -e 2018-01-31 -c S2_MSI_L1C --all \
                     --cruncher FilterOverlap \
                     --cruncher-args FilterOverlap minimum_overlap 10

The request above means : "Give me all the products from `S2_MSI_L1C` collection, use ``FilterOverlap`` to keep only those
products that are contained in the bbox I gave you, or whose spatial extent overlaps at least 10% (``minimum_overlap``)
of the surface of this bbox".

You can use ``eaodag search`` with custom query parameters. Custom query parameters will be used as is in the query
string search sent to the provider. For instance, if you want to add foo=1 and bar=2 to the previous query:

.. code-block:: console

        eodag search -f my_conf.yml -b 1 43 2 44 -s 2018-01-01 -e 2018-01-31 -c S2_MSI_L1C \
                     --cruncher FilterOverlap \
                     --cruncher-args FilterOverlap minimum_overlap 10 \
                     --query "foo=1&bar=2"

* If the collection is not known, it can also be guessed by EODAG during the search based on parameters in the search
  request. The possible parameters are:

  - `instruments` (e.g. MSI)
  - `constellation` (e.g. SENTINEL2)
  - `platform` (e.g. S2A)
  - `processing-level` (e.g. L1)
  - `sensor-type` (e.g. OPTICAL)
  - `keywords` (e.g. SENTINEL2 L1C SAFE), which is case insensitive and ignores `-` or `_` characters

For example, the following search request will first search for a collection for platform SENTINEL2 and
processing:level L1 (there are several collections matching these criteria, e.g., `S2_MSI_L1C`) and then use this
collection to execute the actual search.

.. code-block:: console

        eodag search \
        --constellation SENTINEL2 \
        --processing-level L1 \
        --box 1 43 2 44 \
        --start 2021-03-01 --end 2021-03-31

Download
--------

.. command-output:: eodag download --help

* To download the result of a previous call to ``search``:

.. code-block:: console

        eodag download --conf my_conf.yml --search-results my_search.geojson

* To download STAC items from their URL or path:

.. code-block:: console

        eodag download --stac-item https://foo/collections/bar/items/item-1-id --stac-item /path/to/item2.json

* To download only the assets of the products whose asset key matches a regular expression, instead of the full
  products:

.. code-block:: console

        eodag download --search-results my_search.geojson --asset ".*B04.*"

If the pattern does not match any asset of a product, ``download`` stops with an error instead of downloading the full
product.

* To download only the assets having at least one of the given roles, repeat ``--roles``:

.. code-block:: console

        eodag download --search-results my_search.geojson --roles data --roles data-mask

When combined with ``--asset``, only the assets matching both the pattern and one of the roles are downloaded.

* Using commands chaining, ``download`` can also directly be executed after a ``search`` in a single command:

.. code-block:: console

        eodag search --collection S2_MSI_L1C --bbox 1 43 2 44 --start 2025-03-01 download

Collections
-------------

.. command-output:: eodag list --help

* To list collections currently available in EODAG's local catalog, one per line:

.. code-block:: console

        eodag list

* To include full collection information, use ``--json`` or ``--yaml``:

.. code-block:: console

        eodag list --json
        eodag list --yaml

* To list available collections on a specified supported provider. This queries the local catalog without fetching from providers.

.. code-block:: console

        eodag list -p creodias

.. warning::

   Since EODAG v5.0.0, ``eodag list --no-fetch`` no longer exists. The ``eodag list`` command
   always queries the local collections catalog and does not fetch provider collections.

* EODAG can fetch providers (all or only a given one) to discover available collections, using the following command.
  It will store result in a JSON file (defaults to `ext_collections.json`):

.. command-output:: eodag discover --help

Examples:

.. code-block:: console

        eodag discover
        eodag discover -p planetary_computer
        eodag discover -p planetary_computer --storage my_collections_conf.json

This file can then be used in EODAG by setting ``EODAG_EXT_COLLECTIONS_CFG_URI`` to its URI or path.
The older ``EODAG_EXT_COLLECTIONS_CFG_FILE`` environment variable is still accepted but deprecated.

Please note that if you did not customize EODAG with new providers settings, this command should not be useful.
For more information on the collections discovery mechanism, please see
`Python API User Guide / Providers and collections / Collections discovery <notebooks/api_user_guide/1_providers_collections_available.html#Collections-discovery>`_.

Queryables
----------

.. command-output:: eodag queryables --help

* To list the names of the queryable parameters of a provider, i.e. the parameters that can be used to search on it:

.. code-block:: console

        eodag queryables --provider creodias

* To list the queryables of a given collection on this provider. Selecting a collection gives more accurate results
  and, for some providers, the possible values of the parameters:

.. code-block:: console

        eodag queryables --provider creodias --collection S2_MSI_L1C

* Without ``--provider``, the queryables that are common to all providers are listed, or the ones available for the
  given collection:

.. code-block:: console

        eodag queryables
        eodag queryables --collection S2_MSI_L1C

* By default, only the names of the queryables are printed, one per line. To get their details (types, possible values,
  defaults, aliases, descriptions...), use ``--json`` or ``--yaml`` to print the schema returned by
  :meth:`~eodag.types.queryables.QueryablesDict.get_model_json_schema`:

.. code-block:: console

        eodag queryables --provider creodias --collection S2_MSI_L1C --json
        eodag queryables --provider creodias --collection S2_MSI_L1C --yaml

This command relies on :meth:`~eodag.api.core.EODataAccessGateway.list_queryables`.
