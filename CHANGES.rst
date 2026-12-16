===============
Release history
===============


v4.12.1 (2026-12-16)
====================

Bug Fixes
---------

* **crunch**: Do not mutate the cruncher configuration (`#2499`_, `27eed9c`_)

* **crunch**: Keep the most recent product in FilterLatestByName (`#2501`_, `c678c91`_)

* **download**: Malformed error message when a single asset returns 404 (`#2506`_, `99bdd5b`_)

* **download**: Retry an http 429 on asset downloads (`#2492`_, `ee6b909`_)

* **mapping**: Keep last day in interval_to_datetime_dict when end time is earlier (`#2491`_,
  `1276c85`_)

* **meteoblue**: Resolve collection from query domain (`#2509`_, `3d3af7c`_)

* **plugins**: Do not recreate common S3 key directories in AwsDownload (`#2494`_, `b570bee`_)

* **plugins**: Include the requested cloud cover value in StaticStacSearch (`#2502`_, `5787718`_)

* **utils**: Avoid splitting operator-prefixed words in free-text search (`#2487`_, `fdf525d`_)

Continuous Integration
----------------------

* Clear pinned pytest version for benchmark compatibility (`#2510`_, `fa0325a`_)

* Retry gh pages deployments without re-uploading artifacts (`#2505`_, `1fb2e4f`_)

* Stabilize benchmark comparisons with warmups (`#2511`_, `dbccf8d`_)

* Update PR title lint workflow (`#2496`_, `1a475a1`_)

* **benchmarks**: Add core/cube scenarios and finer-grained asset and search benchmarks (`#2489`_,
  `0e10e06`_)

* **benchmarks**: Measure warm gateway initialization (`#2495`_, `6c8d8ec`_)

* **docs**: Install pandoc via apt instead of GitHub API (`#2500`_, `2540198`_)

Testing
-------

* **search**: Validate count searches with successful responses (`#2498`_, `04943dc`_)

.. _#2487: https://github.com/CS-SI/eodag/pull/2487
.. _#2489: https://github.com/CS-SI/eodag/pull/2489
.. _#2491: https://github.com/CS-SI/eodag/pull/2491
.. _#2492: https://github.com/CS-SI/eodag/pull/2492
.. _#2494: https://github.com/CS-SI/eodag/pull/2494
.. _#2495: https://github.com/CS-SI/eodag/pull/2495
.. _#2496: https://github.com/CS-SI/eodag/pull/2496
.. _#2498: https://github.com/CS-SI/eodag/pull/2498
.. _#2499: https://github.com/CS-SI/eodag/pull/2499
.. _#2500: https://github.com/CS-SI/eodag/pull/2500
.. _#2501: https://github.com/CS-SI/eodag/pull/2501
.. _#2502: https://github.com/CS-SI/eodag/pull/2502
.. _#2505: https://github.com/CS-SI/eodag/pull/2505
.. _#2506: https://github.com/CS-SI/eodag/pull/2506
.. _#2509: https://github.com/CS-SI/eodag/pull/2509
.. _#2510: https://github.com/CS-SI/eodag/pull/2510
.. _#2511: https://github.com/CS-SI/eodag/pull/2511
.. _04943dc: https://github.com/CS-SI/eodag/commit/04943dc5ee4c06a8d14ea6a36ec9d15952ce8c88
.. _0e10e06: https://github.com/CS-SI/eodag/commit/0e10e0636c2d8303299dcb8719f66fa8c6ee7034
.. _1276c85: https://github.com/CS-SI/eodag/commit/1276c8580a64f997c09cae998b4153b119ba5581
.. _1a475a1: https://github.com/CS-SI/eodag/commit/1a475a1ac84e5a50ce408581d54d2a26e4a4d3a2
.. _1fb2e4f: https://github.com/CS-SI/eodag/commit/1fb2e4f973fb3535905f7499def04164240f92c3
.. _2540198: https://github.com/CS-SI/eodag/commit/2540198905c7ce13628e42354a5ca957b47c684a
.. _27eed9c: https://github.com/CS-SI/eodag/commit/27eed9ce2577a2342e61b7e2834780fa814ed82f
.. _3d3af7c: https://github.com/CS-SI/eodag/commit/3d3af7c2072217b2441c81fbdb1c9532a0004b8a
.. _5787718: https://github.com/CS-SI/eodag/commit/5787718797084d85015d35c91b3e4421eb5c0e1d
.. _6c8d8ec: https://github.com/CS-SI/eodag/commit/6c8d8ec0e3302f2406c08a4b1f5a809c4c5fda0f
.. _99bdd5b: https://github.com/CS-SI/eodag/commit/99bdd5bc773b3dff921761c62119c4d20e785d70
.. _b570bee: https://github.com/CS-SI/eodag/commit/b570beeb31d758730e70fb96ca342812b5edea75
.. _c678c91: https://github.com/CS-SI/eodag/commit/c678c91e2fc429b2a3679e5c9314743561c70c11
.. _dbccf8d: https://github.com/CS-SI/eodag/commit/dbccf8dea27e70e0bf5fe72e929e96d71466b3d7
.. _ee6b909: https://github.com/CS-SI/eodag/commit/ee6b909a000884d9974955edf591d61e4276c284
.. _fa0325a: https://github.com/CS-SI/eodag/commit/fa0325ab94fce8cfb3d08c8214fa8885673745d0
.. _fdf525d: https://github.com/CS-SI/eodag/commit/fdf525d7cce7851f5906753812b03914d9990566


v4.12.0 (2026-11-30)
====================

Features
--------

* **core**: Accept python-style names in search sort_by (`#2463`_, `6ced4b9`_)

* **providers**: PKCE authorization flow for eumetsat_ds (`#2474`_, `e5d931c`_)

* **search**: Add retryable single-page fetching (`#2466`_, `1ca807f`_)

Bug Fixes
---------

* **deps**: Replace deprecated jsonpath-ng and shapely usage (`#2472`_, `4a8c1a2`_)

* **download**: Do not repeat a sanitized product id in the output path (`#2478`_, `0f75c55`_)

* **download**: Retry a http session-limit 429 (`#2479`_, `8a2d862`_)

* **providers**: Correct meteoblue collection field mappings (`#2485`_, `5ff3d46`_)

* **providers**: Pagination for wekeo_main provider (`#2480`_, `f3d19ac`_)

* **providers**: Restore matching_conf on creodias_s3 and cop_dataspace_s3 auth (`#2483`_,
  `e3df672`_)

* **search**: Honor raise_errors during search preparation (`#2465`_, `7165244`_)

* **search**: Reject form-only queryable values outside the form list (`#2468`_, `ae0d1d0`_)

* **typing**: Handle JSONPath types and configuration errors (`#2469`_, `6c6bdee`_)

Build System
------------

* Add python 3.15 support (`#2464`_, `98a340b`_)

Continuous Integration
----------------------

* Fixed SonarQube PR eligibility and coverage setup (`#2473`_, `986401d`_)

* Remove incompatible tox-gh-actions plugin (`#2458`_, `d1964ad`_)

Performance Improvements
------------------------

* Avoid rebuilding metadata model during serialization (`#2484`_, `9aaf49a`_)

Refactoring
-----------

* Reduce provider configuration debug logs (`#2460`_, `0a9fee4`_)

* **collections**: Update sentinel-5 metadata_mapping for wekeo_main (`#2457`_, `2f58365`_)

* **providers**: Optimized creodias search by id (`#2467`_, `907ff48`_)

* **providers**: Optimized creodias search by id (`#2462`_, `43e20f9`_)

* **providers**: Update GHS_UCDB download links (`#2459`_, `4aeb1ce`_)

.. _#2457: https://github.com/CS-SI/eodag/pull/2457
.. _#2458: https://github.com/CS-SI/eodag/pull/2458
.. _#2459: https://github.com/CS-SI/eodag/pull/2459
.. _#2460: https://github.com/CS-SI/eodag/pull/2460
.. _#2462: https://github.com/CS-SI/eodag/pull/2462
.. _#2463: https://github.com/CS-SI/eodag/pull/2463
.. _#2464: https://github.com/CS-SI/eodag/pull/2464
.. _#2465: https://github.com/CS-SI/eodag/pull/2465
.. _#2466: https://github.com/CS-SI/eodag/pull/2466
.. _#2467: https://github.com/CS-SI/eodag/pull/2467
.. _#2468: https://github.com/CS-SI/eodag/pull/2468
.. _#2469: https://github.com/CS-SI/eodag/pull/2469
.. _#2472: https://github.com/CS-SI/eodag/pull/2472
.. _#2473: https://github.com/CS-SI/eodag/pull/2473
.. _#2474: https://github.com/CS-SI/eodag/pull/2474
.. _#2478: https://github.com/CS-SI/eodag/pull/2478
.. _#2479: https://github.com/CS-SI/eodag/pull/2479
.. _#2480: https://github.com/CS-SI/eodag/pull/2480
.. _#2483: https://github.com/CS-SI/eodag/pull/2483
.. _#2484: https://github.com/CS-SI/eodag/pull/2484
.. _#2485: https://github.com/CS-SI/eodag/pull/2485
.. _0a9fee4: https://github.com/CS-SI/eodag/commit/0a9fee428e10c60b5dd132a439df20bddffdd653
.. _0f75c55: https://github.com/CS-SI/eodag/commit/0f75c55fd19a2f08c7e24f677c7a7283bfde2330
.. _1ca807f: https://github.com/CS-SI/eodag/commit/1ca807fd0cc62c33046b69f4ee8bfab752ddf93f
.. _2f58365: https://github.com/CS-SI/eodag/commit/2f58365b6fddfd9564907367743108859789e335
.. _43e20f9: https://github.com/CS-SI/eodag/commit/43e20f941bd1538fb2dcdff2c2443273c71031fd
.. _4a8c1a2: https://github.com/CS-SI/eodag/commit/4a8c1a276df047b86d6085e4c3d256a6588396f8
.. _4aeb1ce: https://github.com/CS-SI/eodag/commit/4aeb1ce2c8700d0635ec75af10ca3a4f48fc35f9
.. _5ff3d46: https://github.com/CS-SI/eodag/commit/5ff3d4606ec7ec462fd2e37c3a7b9630fe536751
.. _6c6bdee: https://github.com/CS-SI/eodag/commit/6c6bdee80115af23ccd11510d695fc2d9b53d37c
.. _6ced4b9: https://github.com/CS-SI/eodag/commit/6ced4b93163b4ba6deb5123a692637889fcb7eb7
.. _7165244: https://github.com/CS-SI/eodag/commit/7165244a026897064e2234cf96ca41ec5e5e3f08
.. _8a2d862: https://github.com/CS-SI/eodag/commit/8a2d862083f23680891b3a4f683694ab6085c694
.. _907ff48: https://github.com/CS-SI/eodag/commit/907ff48dca0bee517faa821880b97c09e2899d2a
.. _986401d: https://github.com/CS-SI/eodag/commit/986401d7b8159d4944914f73c35675bbcf3d378b
.. _98a340b: https://github.com/CS-SI/eodag/commit/98a340b1778413ce0668807ccf2bc1a5e9ed2b6c
.. _9aaf49a: https://github.com/CS-SI/eodag/commit/9aaf49a5b1cad41b64015c871c526c66fbdc131c
.. _ae0d1d0: https://github.com/CS-SI/eodag/commit/ae0d1d064b12bcf1f01a8a175286fae53648d694
.. _d1964ad: https://github.com/CS-SI/eodag/commit/d1964adef2885928dde72b1f55d173fb8a9ff050
.. _e3df672: https://github.com/CS-SI/eodag/commit/e3df672e082d0578945e244251e22d459a36f813
.. _e5d931c: https://github.com/CS-SI/eodag/commit/e5d931c2c9ee2e1806bf0cedb88d9f0064f6293a
.. _f3d19ac: https://github.com/CS-SI/eodag/commit/f3d19acb3b5bd7a62b59d960ee4db49f6fdd1bc3


v4.11.0 (2026-11-16)
====================

Features
--------

* **cli**: Download single asset through CLI (`#2368`_, `14bf40d`_)

* **core**: Download only assets matching given roles (`#2442`_, `0a39671`_)

Bug Fixes
---------

* **cli**: Show a one-line message instead of a traceback on errors (`#2449`_, `f24eca2`_)

* **core**: Validate start and end dates before search (`#2435`_, `f58105f`_)

* **crunch**: Use datetime when products have no start or end datetime (`#2441`_, `83b2d46`_)

* **deps**: Raise minimum versions for vulnerable packages (`#2417`_, `8420c52`_)

* **download**: Allow asset downloads without product URL (`#2438`_, `efaeebe`_)

* **download**: Allow AWS asset downloads without product URL (`#2439`_, `516327c`_)

* **mapping**: Update wekeo_main COP-DEM collections metadata mapping (`#2448`_, `5d07b7a`_)

* **streamresponse**: Preserve existing signal handlers (`#2452`_, `eef5373`_)

Build System
------------

* Drop python 3.9 support (`#2432`_, `5eb75fc`_)

Chores
------

* **lint**: Migrate linting and formatting to ruff (`#2436`_, `d739e14`_)

Refactoring
-----------

* Modernize typing and stdlib usage for python 3.10 (`#2434`_, `17ae0b6`_)

* **collections**: Updated licenses and providers (`#2433`_, `c0e9dba`_)

* **queryables**: Remove dead condition and fix get_search_param typing (`#2444`_, `8efc426`_)

* **typing**: Migrate from mypy to Pyrefly (`#2453`_, `4afbaf7`_)

.. _#2368: https://github.com/CS-SI/eodag/pull/2368
.. _#2417: https://github.com/CS-SI/eodag/pull/2417
.. _#2432: https://github.com/CS-SI/eodag/pull/2432
.. _#2433: https://github.com/CS-SI/eodag/pull/2433
.. _#2434: https://github.com/CS-SI/eodag/pull/2434
.. _#2435: https://github.com/CS-SI/eodag/pull/2435
.. _#2436: https://github.com/CS-SI/eodag/pull/2436
.. _#2438: https://github.com/CS-SI/eodag/pull/2438
.. _#2439: https://github.com/CS-SI/eodag/pull/2439
.. _#2441: https://github.com/CS-SI/eodag/pull/2441
.. _#2442: https://github.com/CS-SI/eodag/pull/2442
.. _#2444: https://github.com/CS-SI/eodag/pull/2444
.. _#2448: https://github.com/CS-SI/eodag/pull/2448
.. _#2449: https://github.com/CS-SI/eodag/pull/2449
.. _#2452: https://github.com/CS-SI/eodag/pull/2452
.. _#2453: https://github.com/CS-SI/eodag/pull/2453
.. _0a39671: https://github.com/CS-SI/eodag/commit/0a39671ea4248cd89f4db41ebbea91005d8be855
.. _14bf40d: https://github.com/CS-SI/eodag/commit/14bf40de3d0fa34bb2aa54fcdd68933288ff6865
.. _17ae0b6: https://github.com/CS-SI/eodag/commit/17ae0b6cccccd6b833d3b251ce7a35115ddecfeb
.. _4afbaf7: https://github.com/CS-SI/eodag/commit/4afbaf774bb7acfa6b8b0cdc36888d2bba1a929b
.. _516327c: https://github.com/CS-SI/eodag/commit/516327c60292ce9ec99e6f10e0bf61fb76d46373
.. _5d07b7a: https://github.com/CS-SI/eodag/commit/5d07b7a97519fc5a860f67b71cc060baf9d67c51
.. _5eb75fc: https://github.com/CS-SI/eodag/commit/5eb75fc605a04c941f024f4f3f0a955cc372ec75
.. _83b2d46: https://github.com/CS-SI/eodag/commit/83b2d4655f61ea2695c19fc3eb3f40bd7220d1c0
.. _8420c52: https://github.com/CS-SI/eodag/commit/8420c526cedbfc1b26f30fda2fdee5d7ee02c66c
.. _8efc426: https://github.com/CS-SI/eodag/commit/8efc4265294d83de1c5176e09220f167d47329c3
.. _c0e9dba: https://github.com/CS-SI/eodag/commit/c0e9dba529814536c249d4ed015afa20109d5ad8
.. _d739e14: https://github.com/CS-SI/eodag/commit/d739e148272d3779e3ba7c93e8241f66d9813053
.. _eef5373: https://github.com/CS-SI/eodag/commit/eef5373ed3325c053ab775f158ad4517218a50a3
.. _efaeebe: https://github.com/CS-SI/eodag/commit/efaeebeec0c8b287172545510dfc3a369f7bf269
.. _f24eca2: https://github.com/CS-SI/eodag/commit/f24eca2551a793aa6ce35dbe1a776436a54437fb
.. _f58105f: https://github.com/CS-SI/eodag/commit/f58105fb798780f9a7cc10bf188658a79122bc05


v4.10.4 (2026-11-03)
====================

Bug Fixes
---------

* **http**: Close responses after use (`#2425`_, `bd4bb25`_)

Continuous Integration
----------------------

* Fix deployment git authentication using USER_TOKEN (`#2422`_, `aee6ebd`_)

* Optimize tox dependency installs and uv caching (`#2429`_, `ffd3b2f`_)

* Use pytest-benchmark fixed version (`#2430`_, `c907bdb`_)

Refactoring
-----------

* **collections**: Update dt climate zarr collections for dedl provider (`#2426`_, `05e4461`_)

Testing
-------

* Optimize tox coverage reporting (`#2428`_, `859f7f6`_)

* Reduce unit test setup overhead (`#2427`_, `eeab211`_)

.. _#2422: https://github.com/CS-SI/eodag/pull/2422
.. _#2425: https://github.com/CS-SI/eodag/pull/2425
.. _#2426: https://github.com/CS-SI/eodag/pull/2426
.. _#2427: https://github.com/CS-SI/eodag/pull/2427
.. _#2428: https://github.com/CS-SI/eodag/pull/2428
.. _#2429: https://github.com/CS-SI/eodag/pull/2429
.. _#2430: https://github.com/CS-SI/eodag/pull/2430
.. _05e4461: https://github.com/CS-SI/eodag/commit/05e44619fe0114633d23e5fd8c309e587a275e43
.. _859f7f6: https://github.com/CS-SI/eodag/commit/859f7f63070f20f4063ecacbc289280fa78f5fd0
.. _aee6ebd: https://github.com/CS-SI/eodag/commit/aee6ebd55d7444debd60b2c083c539ecc1ca5273
.. _bd4bb25: https://github.com/CS-SI/eodag/commit/bd4bb25ed502023f60794ed6e850665607414e90
.. _c907bdb: https://github.com/CS-SI/eodag/commit/c907bdb6cc235465a9c2f5a6578efb96dc3acf7b
.. _eeab211: https://github.com/CS-SI/eodag/commit/eeab211b1246f30830a123dd88b5357204702926
.. _ffd3b2f: https://github.com/CS-SI/eodag/commit/ffd3b2fc98f1453837e7b4b6dfa94b73a120ecf9


v4.10.3 (2026-10-30)
====================

Bug Fixes
---------

* **queryables**: Preserve wekeo choices and correct format mapping (`#2420`_, `37ab5d5`_)

Build System
------------

* **deps**: Update runtime minimums and test them in CI (`#2419`_, `47d53bb`_)

Refactoring
-----------

* Remove deprecated collection DT_CLIMATE_ADAPTATION (`#2405`_, `81e9cac`_)

.. _#2405: https://github.com/CS-SI/eodag/pull/2405
.. _#2419: https://github.com/CS-SI/eodag/pull/2419
.. _#2420: https://github.com/CS-SI/eodag/pull/2420
.. _37ab5d5: https://github.com/CS-SI/eodag/commit/37ab5d54cb48a36e1398b90b5ac04db55c1c769c
.. _47d53bb: https://github.com/CS-SI/eodag/commit/47d53bb7a648c3586fc8824a887b83900a3437ee
.. _81e9cac: https://github.com/CS-SI/eodag/commit/81e9cacfedfcad64dc39f2fbcc0e344647716c1a


v4.10.2 (2026-10-28)
====================

Bug Fixes
---------

* **collections**: Correct bbox extent of some SPACENET collections (`#2393`_, `050dcb2`_)

* **deps**: Require certifi >= 2026.10.19 (`#2416`_, `81436b4`_)

* **plugins**: Extract all files of a flat archive when archive_depth > 1 (`#2395`_, `c281aa6`_)

* **plugins**: Preserve DEDL next-page query body (`#2388`_, `28c6e46`_)

* **settings**: Accept plain providers whitelist env values (`#2390`_, `59d038e`_)

Continuous Integration
----------------------

* Pin pytest below 9.2 for benchmarks (`#2415`_, `9d44977`_)

.. _#2388: https://github.com/CS-SI/eodag/pull/2388
.. _#2390: https://github.com/CS-SI/eodag/pull/2390
.. _#2393: https://github.com/CS-SI/eodag/pull/2393
.. _#2395: https://github.com/CS-SI/eodag/pull/2395
.. _#2415: https://github.com/CS-SI/eodag/pull/2415
.. _#2416: https://github.com/CS-SI/eodag/pull/2416
.. _050dcb2: https://github.com/CS-SI/eodag/commit/050dcb2d3a687503ac0912409ac74f7d55633b6f
.. _28c6e46: https://github.com/CS-SI/eodag/commit/28c6e46ad447c7579bd4cd8f92e55af8b0a373da
.. _59d038e: https://github.com/CS-SI/eodag/commit/59d038e12827abae68587b93d3c872f630dfc399
.. _81436b4: https://github.com/CS-SI/eodag/commit/81436b434dccb5eae97b1b9d9c0f5b968b5dc02a
.. _9d44977: https://github.com/CS-SI/eodag/commit/9d44977c1b37ef5d331ca18b0cba5128e1222f2c
.. _c281aa6: https://github.com/CS-SI/eodag/commit/c281aa627f0f39b36fc465c76164e3d5538d6d0d


v4.10.1 (2026-10-19)
====================

Bug Fixes
---------

* **docker**: Pin Python to 3.14 to restore container startup (`#2402`_, `6a756c2`_)

.. _#2402: https://github.com/CS-SI/eodag/pull/2402
.. _6a756c2: https://github.com/CS-SI/eodag/commit/6a756c2acfb69a81d7b9e3f9e1286df60a28a1ed


v4.10.0 (2026-10-19)
====================

Features
--------

* **cli**: Add queryables command (`#2383`_, `7ee8007`_)

* **mapping**: Allow chained converters (`#2394`_, `42e8051`_)

* **queryables**: QueryablesDict.get_model_json_schema method (`#2358`_, `1d6d9b0`_)

Bug Fixes
---------

* **mapping**: Jsonpath-ng 1.11.0 compatibility (`#2400`_, `19de18c`_)

* **plugins**: Extract AwsDownload downloaded files (`#2399`_, `aeff266`_)

* **plugins**: Use order_link as matching_url for offline products (`#2384`_, `5c028e7`_)

* **providers**: Remove invalid escape sequence in earth_search mapping (`#2398`_, `ba9c0c5`_)

* **s3**: Remote s3 zip64 files read support (`#2389`_, `932db4f`_)

Documentation
-------------

* Links to rioxarray api ref update (`#2391`_, `8401cb5`_)

Refactoring
-----------

* Align to_xarray with eodag-cube (`#2397`_, `d43fe8e`_)

* **providers**: Update multiobs carbon surface collection (`#2392`_, `e79b6a0`_)

.. _#2358: https://github.com/CS-SI/eodag/pull/2358
.. _#2383: https://github.com/CS-SI/eodag/pull/2383
.. _#2384: https://github.com/CS-SI/eodag/pull/2384
.. _#2389: https://github.com/CS-SI/eodag/pull/2389
.. _#2391: https://github.com/CS-SI/eodag/pull/2391
.. _#2392: https://github.com/CS-SI/eodag/pull/2392
.. _#2394: https://github.com/CS-SI/eodag/pull/2394
.. _#2397: https://github.com/CS-SI/eodag/pull/2397
.. _#2398: https://github.com/CS-SI/eodag/pull/2398
.. _#2399: https://github.com/CS-SI/eodag/pull/2399
.. _#2400: https://github.com/CS-SI/eodag/pull/2400
.. _19de18c: https://github.com/CS-SI/eodag/commit/19de18c4388e74932b16a6d728cf9e9494354bd4
.. _1d6d9b0: https://github.com/CS-SI/eodag/commit/1d6d9b0cf376ba4a8362758e9666dd9450b70459
.. _42e8051: https://github.com/CS-SI/eodag/commit/42e80519721696cece94d49dfb4207797c9d234f
.. _5c028e7: https://github.com/CS-SI/eodag/commit/5c028e731f9de41fc7bb4cc547e3ed72637d3ae6
.. _7ee8007: https://github.com/CS-SI/eodag/commit/7ee80074357ec3c8435a24790781a7fb72b8bd65
.. _8401cb5: https://github.com/CS-SI/eodag/commit/8401cb525e02e891665731192949f5065a51b23e
.. _932db4f: https://github.com/CS-SI/eodag/commit/932db4f3700664beb96ea3295ea55129515f674b
.. _aeff266: https://github.com/CS-SI/eodag/commit/aeff26698d1b77abedec85c8c2d1dff05aa06cab
.. _ba9c0c5: https://github.com/CS-SI/eodag/commit/ba9c0c5c5170db294a46a86add4b8cb576342b33
.. _d43fe8e: https://github.com/CS-SI/eodag/commit/d43fe8e549243002d7c9f7fe4527325df03cca1f
.. _e79b6a0: https://github.com/CS-SI/eodag/commit/e79b6a000a30562674d8679070b20dcb1c2da1b7


v4.9.2 (2026-10-07)
===================

Bug Fixes
---------

* **plugins**: SASAuth per collection cached token (`#2374`_, `8530060`_)

Build System
------------

* Jsonpath-ng update (`#2380`_, `f3d4ae9`_)

Documentation
-------------

* Update registration info for dedl provider (`#2379`_, `66d2d05`_)

Refactoring
-----------

* **providers**: Update wekeo_main metadata mapping (`#2361`_, `f89e751`_)

Testing
-------

* Adapt to shapely 2.2.0 (`#2378`_, `d0e0c5b`_)

.. _#2361: https://github.com/CS-SI/eodag/pull/2361
.. _#2374: https://github.com/CS-SI/eodag/pull/2374
.. _#2378: https://github.com/CS-SI/eodag/pull/2378
.. _#2379: https://github.com/CS-SI/eodag/pull/2379
.. _#2380: https://github.com/CS-SI/eodag/pull/2380
.. _66d2d05: https://github.com/CS-SI/eodag/commit/66d2d05b9a92bdfcc11645d7bf10bcf55aba1a0d
.. _8530060: https://github.com/CS-SI/eodag/commit/853006005031d4de3e22f83e87da4fb1177a87b5
.. _d0e0c5b: https://github.com/CS-SI/eodag/commit/d0e0c5b8f5dfdc1ecb65d49c3d8a39c89209a1fd
.. _f3d4ae9: https://github.com/CS-SI/eodag/commit/f3d4ae9ef654454b3f7084b2091deeb26e1d0793
.. _f89e751: https://github.com/CS-SI/eodag/commit/f89e7510ecb16a855a0beaa6136bbe2a6995d766


v4.9.1 (2026-09-23)
===================

Bug Fixes
---------

* **core**: Ext collections fetch env var (`#2362`_, `cc50938`_)

* **plugins**: Aws prefix filtering for siblings and dir markers (`#2342`_, `7ab8858`_)

* **plugins**: Creodias and creodias_s3 auth errors handling (`#2357`_, `4bbf5bb`_)

.. _#2342: https://github.com/CS-SI/eodag/pull/2342
.. _#2357: https://github.com/CS-SI/eodag/pull/2357
.. _#2362: https://github.com/CS-SI/eodag/pull/2362
.. _4bbf5bb: https://github.com/CS-SI/eodag/commit/4bbf5bbbe2eaf6b7289f144cce6da69897395201
.. _7ab8858: https://github.com/CS-SI/eodag/commit/7ab885874059f560e819a37d636b7dcdeb90ca95
.. _cc50938: https://github.com/CS-SI/eodag/commit/cc509387abb1f8baa4c99f1039a76d3d0b827d17


v4.9.0 (2026-09-16)
===================

Features
--------

* **product**: Keep STAC item links in EOProduct (`#2352`_, `99473fb`_)

Bug Fixes
---------

* **plugins**: Strip undesired headers from HTTPDownload.stream_download (`#2354`_, `37042c7`_)

Testing
-------

* Add more PluginManager tests (`#2353`_, `14589c5`_)

.. _#2352: https://github.com/CS-SI/eodag/pull/2352
.. _#2353: https://github.com/CS-SI/eodag/pull/2353
.. _#2354: https://github.com/CS-SI/eodag/pull/2354
.. _14589c5: https://github.com/CS-SI/eodag/commit/14589c520213eb3f3990dae46c71cdd75bebe4a8
.. _37042c7: https://github.com/CS-SI/eodag/commit/37042c7d913398fd1e0f71b2e89d1b9693247d2f
.. _99473fb: https://github.com/CS-SI/eodag/commit/99473fb2756fbd3b5cef797ae157e03e3400b5d5


v4.8.0 (2026-09-11)
===================

Features
--------

* **core**: Explicit error messages and doc for not-available providers (`#2341`_, `fc3deb4`_)

* **core**: Standardize global settings using pydantic (`#2337`_, `071d3a4`_)

Bug Fixes
---------

* **core**: Avoid s3 fsspec storage options for http assets (`#2345`_, `2037290`_)

* **providers**: Complete removal of deprecated eocat configuration (`#2339`_, `086ad68`_)

Documentation
-------------

* Fixed cop_ads tuto and updated overview schema (`#2346`_, `a8776a7`_)

* Updated EODataAccessGateway docstring (`#2348`_, `758b6b4`_)

Refactoring
-----------

* **plugins**: Add new ecmwf property (`#2343`_, `f6267d3`_)

.. _#2337: https://github.com/CS-SI/eodag/pull/2337
.. _#2339: https://github.com/CS-SI/eodag/pull/2339
.. _#2341: https://github.com/CS-SI/eodag/pull/2341
.. _#2343: https://github.com/CS-SI/eodag/pull/2343
.. _#2345: https://github.com/CS-SI/eodag/pull/2345
.. _#2346: https://github.com/CS-SI/eodag/pull/2346
.. _#2348: https://github.com/CS-SI/eodag/pull/2348
.. _071d3a4: https://github.com/CS-SI/eodag/commit/071d3a46b51e3196762492b21cd8903d38e5efcc
.. _086ad68: https://github.com/CS-SI/eodag/commit/086ad687017488420fd844617226d3ed94d9025c
.. _2037290: https://github.com/CS-SI/eodag/commit/20372905b5f20742920f730f8099ced1137fd6ce
.. _758b6b4: https://github.com/CS-SI/eodag/commit/758b6b480165b800ae7b2eda7e62dc9d1589df85
.. _a8776a7: https://github.com/CS-SI/eodag/commit/a8776a780d7ec25d64c4ad346b8474cd1680d86c
.. _f6267d3: https://github.com/CS-SI/eodag/commit/f6267d3a4c3f5b9fc951a6ad5e66b1cbc358e48b
.. _fc3deb4: https://github.com/CS-SI/eodag/commit/fc3deb48070e5c17fd42d9302bb150bea88d7de4


v4.7.2 (2026-08-28)
===================

Bug Fixes
---------

* **plugins**: CSWSearch products build and supported geometries (`#2325`_, `a00249b`_)

* **plugins**: Retry PostJsonSearch requests (`#2328`_, `8edf378`_)

* **providers**: Cop_dataspace_s3 and creodias_s3 auth matching url (`#2332`_, `f368e7c`_)

* **providers**: Disable ssl verify on fedeo_ceda (`#2331`_, `5ddd4e4`_)

Continuous Integration
----------------------

* Always use PR target branch as benchmark reference (`#2317`_, `fafcb36`_)

* Empty fetched product types fix (`#2333`_, `8239d4b`_)

Refactoring
-----------

* **config**: Simplify user config template (`#2321`_, `c808210`_)

Testing
-------

* Add more tests for core, plugins and utils (`#2326`_, `df8bb25`_)

.. _#2317: https://github.com/CS-SI/eodag/pull/2317
.. _#2321: https://github.com/CS-SI/eodag/pull/2321
.. _#2325: https://github.com/CS-SI/eodag/pull/2325
.. _#2326: https://github.com/CS-SI/eodag/pull/2326
.. _#2328: https://github.com/CS-SI/eodag/pull/2328
.. _#2331: https://github.com/CS-SI/eodag/pull/2331
.. _#2332: https://github.com/CS-SI/eodag/pull/2332
.. _#2333: https://github.com/CS-SI/eodag/pull/2333
.. _5ddd4e4: https://github.com/CS-SI/eodag/commit/5ddd4e41011bc74488eef6f6f2e6382f22db72e3
.. _8239d4b: https://github.com/CS-SI/eodag/commit/8239d4b2e2a00c1208fb61e800a40c16772078a7
.. _8edf378: https://github.com/CS-SI/eodag/commit/8edf378467ce7e20af7acf6582923e78121bdef6
.. _a00249b: https://github.com/CS-SI/eodag/commit/a00249b42fbec89345f902b3ecf1560a0b576052
.. _c808210: https://github.com/CS-SI/eodag/commit/c8082108834159c83b21fda94048ddcc952dc4b7
.. _df8bb25: https://github.com/CS-SI/eodag/commit/df8bb2590f8edcc673200f135bb2c46d1bf834d1
.. _f368e7c: https://github.com/CS-SI/eodag/commit/f368e7c11f8017a0247903b667afe369b0ceb91a
.. _fafcb36: https://github.com/CS-SI/eodag/commit/fafcb3663925e5fd8b85d5d8845b787bc00b81c3


v4.7.1 (2026-08-20)
===================

Performance Improvements
------------------------

* **core**: Optimize AssetsDict batch updates (`#2314`_, `4783588`_)

.. _#2314: https://github.com/CS-SI/eodag/pull/2314
.. _4783588: https://github.com/CS-SI/eodag/commit/4783588f865255124671af8e2fec45ffbfaac3d5


v4.7.0 (2026-08-19)
===================

Features
--------

* **core**: Sort assets and remove private fields (`#2309`_, `3e97a4d`_)

Bug Fixes
---------

* **logging**: Logs handling through tqdm (`#1640`_, `48c3891`_)

Continuous Integration
----------------------

* Tox and uv conf cleanup (`#2300`_, `8f6e915`_)

Documentation
-------------

* Update provider registration introduction (`#2302`_, `cb4e4d6`_)

.. _#1640: https://github.com/CS-SI/eodag/pull/1640
.. _#2300: https://github.com/CS-SI/eodag/pull/2300
.. _#2302: https://github.com/CS-SI/eodag/pull/2302
.. _#2309: https://github.com/CS-SI/eodag/pull/2309
.. _3e97a4d: https://github.com/CS-SI/eodag/commit/3e97a4d4fb7169392e6892707377d47b7243286d
.. _48c3891: https://github.com/CS-SI/eodag/commit/48c38912bb5d24cae599769951db7e4550b223b1
.. _8f6e915: https://github.com/CS-SI/eodag/commit/8f6e915d831f73effabe139ca828f89f718c3008
.. _cb4e4d6: https://github.com/CS-SI/eodag/commit/cb4e4d64b23173289eefafddaa740bbfaff4a7ee


v4.6.0 (2026-08-11)
===================

Features
--------

* **core**: Get ffspec storage options from EOProduct (`#2276`_, `ef76038`_)

* **plugins**: Basic auth support for OIDC-protected assets and 404 error handling (`#2112`_,
  `66581d4`_)

* **plugins**: Expose provider collection in metadata mapping (`#2288`_, `ea79adc`_)

* **providers**: Add dt climate collections to dedl provider (`#2280`_, `ee17213`_)

* **providers**: Add provider dedt_leonardo and update other dedt providers (`#2277`_, `398ee73`_)

Performance Improvements
------------------------

* **s3**: Reduce stream memory footprint and add backpressure limit (`#1822`_, `078e629`_)

Bug Fixes
---------

* **plugins**: Add datetime to queryables (`#2247`_, `6f7d9bd`_)

* **plugins**: Avoid parsing empty order status response (`#2279`_, `cfa6e3c`_)

* **plugins**: Don't send empty values in HTTP headers with SASAuth plugin (`#2282`_, `9febaa0`_)

* **plugins**: Update properties after EcmwfSearch search by id (`#2283`_, `c6e9d15`_)

* **providers**: Cop_dem search by id on wekeo_main (`#2201`_, `41d87e2`_)

* **providers**: Dedt order_id in response case and path (`#2292`_, `a1fabc4`_)

* **providers**: Wekeo_cmems broken conf update (`#2289`_, `d5e9281`_)

* **queryables**: Prevent type update to be skipped (`#2281`_, `cff2224`_)

Continuous Integration
----------------------

* Collections fetch conf update (`#2294`_, `fe493bb`_)

* Common env vars for all fetch collections jobs (`#2295`_, `d9f7f7b`_)

* Update pre-commit hooks versions (`#2274`_, `9532f7e`_)

Refactoring
-----------

* Deprecate SearchArgs (`#2286`_, `8d5df52`_)

* Remove no more available eocat provider (`#2298`_, `57c649a`_)

.. _#1822: https://github.com/CS-SI/eodag/pull/1822
.. _#2112: https://github.com/CS-SI/eodag/pull/2112
.. _#2201: https://github.com/CS-SI/eodag/pull/2201
.. _#2247: https://github.com/CS-SI/eodag/pull/2247
.. _#2274: https://github.com/CS-SI/eodag/pull/2274
.. _#2276: https://github.com/CS-SI/eodag/pull/2276
.. _#2277: https://github.com/CS-SI/eodag/pull/2277
.. _#2279: https://github.com/CS-SI/eodag/pull/2279
.. _#2280: https://github.com/CS-SI/eodag/pull/2280
.. _#2281: https://github.com/CS-SI/eodag/pull/2281
.. _#2282: https://github.com/CS-SI/eodag/pull/2282
.. _#2283: https://github.com/CS-SI/eodag/pull/2283
.. _#2286: https://github.com/CS-SI/eodag/pull/2286
.. _#2288: https://github.com/CS-SI/eodag/pull/2288
.. _#2289: https://github.com/CS-SI/eodag/pull/2289
.. _#2292: https://github.com/CS-SI/eodag/pull/2292
.. _#2294: https://github.com/CS-SI/eodag/pull/2294
.. _#2295: https://github.com/CS-SI/eodag/pull/2295
.. _#2298: https://github.com/CS-SI/eodag/pull/2298
.. _078e629: https://github.com/CS-SI/eodag/commit/078e629b614e6d65570d7b65c863a720c692c31e
.. _398ee73: https://github.com/CS-SI/eodag/commit/398ee73a4e4fb890dea926bae3ecfb100a8db642
.. _41d87e2: https://github.com/CS-SI/eodag/commit/41d87e2f60c683d15299912f90497f405799a3ef
.. _57c649a: https://github.com/CS-SI/eodag/commit/57c649af47cf17be0f1f3ac346c55d7fc8b31a19
.. _66581d4: https://github.com/CS-SI/eodag/commit/66581d44b5b5e330d84d2fb0c982467bd77d0c5a
.. _6f7d9bd: https://github.com/CS-SI/eodag/commit/6f7d9bd66496817a023de18e4440d2b0c37eb721
.. _8d5df52: https://github.com/CS-SI/eodag/commit/8d5df52269d833c671e6b4cd9efdf322c671e7be
.. _9532f7e: https://github.com/CS-SI/eodag/commit/9532f7e5b52d11a8085cb939e8401c45eef6b9f2
.. _9febaa0: https://github.com/CS-SI/eodag/commit/9febaa07e3e205b07811c8ca1a0b8ce468f1f799
.. _a1fabc4: https://github.com/CS-SI/eodag/commit/a1fabc4efc551f90be6223b1ad6d4228d5832174
.. _c6e9d15: https://github.com/CS-SI/eodag/commit/c6e9d15cde993f9966ce34835f9f8962d58edf53
.. _cfa6e3c: https://github.com/CS-SI/eodag/commit/cfa6e3cdcdda2ff404a48d8c37121ec8df736a56
.. _cff2224: https://github.com/CS-SI/eodag/commit/cff22247ef03d172d9853784e06c4f331766d3fe
.. _d5e9281: https://github.com/CS-SI/eodag/commit/d5e9281d9e7f2f7533949ff19ff2f4fec0ee0ace
.. _d9f7f7b: https://github.com/CS-SI/eodag/commit/d9f7f7b41c35f265493f4d424ff119742d801888
.. _ea79adc: https://github.com/CS-SI/eodag/commit/ea79adc0deb83e5a7df28aab9e25deb98158a2c4
.. _ee17213: https://github.com/CS-SI/eodag/commit/ee17213e376f23e58d5a0cc3f9cf05dd4f625a6a
.. _ef76038: https://github.com/CS-SI/eodag/commit/ef76038423ab1de504501a8e5fb8e2baac4f2fc4
.. _fe493bb: https://github.com/CS-SI/eodag/commit/fe493bb1383bbd953e36f3802ed7652104cadece


v4.5.0 (2026-07-10)
===================

Features
--------

* **conf**: Split providers.yml file (`#2228`_, `2e6ac19`_)

* **config**: Removed yaml tags and faster loader (`#2251`_, `bd74e12`_)

* **plugins**: New OGC API Records search plugin (`#2250`_, `0563530`_)

* **plugins**: normalize_config method for pre-build conf init (`#2266`_, `2669f17`_)

* **providers**: Eumetsat datastore collections update (`#2256`_, `071c06b`_)

Bug Fixes
---------

* **core**: Expose config module through lazy imports (`#2246`_, `a907691`_)

* **core**: StreamResponse.headers as CaseInsensitiveDict (`#2267`_, `79382c6`_)

* **plugins**: Accept HH_MM format for EcmwfSearch time param (`#2255`_, `eb60ee8`_)

* **plugins**: Dedl required queryables (`#2241`_, `719b2ab`_)

* **plugins**: Do no sort query parameters content (`#2259`_, `a88b1e4`_)

* **plugins**: GHS_ESM download_link in CopGhslSearch (`#2238`_, `3166496`_)

* **plugins**: Handle queryables with empty details in form (`#2270`_, `03c3c64`_)

* **providers**: Constraints url for DT_CLIMATE_ADAPTATION and DT_EXTREMES (`#2244`_, `beae94a`_)

* **providers**: Sentinel and CLMS datasets mapping updates for wekeo (`#2116`_, `e0d1058`_)

* **queryables**: Required parameters, defaults and allowed combinations (`#2148`_, `ee7d579`_)

Continuous Integration
----------------------

* Conda test github action (`#2248`_, `d567547`_)

Documentation
-------------

* Add Docker quickstart (`#2240`_, `8aa461b`_)

* Remove stale params mapping CSV tables (`#2239`_, `e6cbe8b`_)

Testing
-------

* More metadata converters tests (`#2264`_, `87c4c7a`_)

.. _#2116: https://github.com/CS-SI/eodag/pull/2116
.. _#2148: https://github.com/CS-SI/eodag/pull/2148
.. _#2228: https://github.com/CS-SI/eodag/pull/2228
.. _#2238: https://github.com/CS-SI/eodag/pull/2238
.. _#2239: https://github.com/CS-SI/eodag/pull/2239
.. _#2240: https://github.com/CS-SI/eodag/pull/2240
.. _#2241: https://github.com/CS-SI/eodag/pull/2241
.. _#2244: https://github.com/CS-SI/eodag/pull/2244
.. _#2246: https://github.com/CS-SI/eodag/pull/2246
.. _#2248: https://github.com/CS-SI/eodag/pull/2248
.. _#2250: https://github.com/CS-SI/eodag/pull/2250
.. _#2251: https://github.com/CS-SI/eodag/pull/2251
.. _#2255: https://github.com/CS-SI/eodag/pull/2255
.. _#2256: https://github.com/CS-SI/eodag/pull/2256
.. _#2259: https://github.com/CS-SI/eodag/pull/2259
.. _#2264: https://github.com/CS-SI/eodag/pull/2264
.. _#2266: https://github.com/CS-SI/eodag/pull/2266
.. _#2267: https://github.com/CS-SI/eodag/pull/2267
.. _#2270: https://github.com/CS-SI/eodag/pull/2270
.. _03c3c64: https://github.com/CS-SI/eodag/commit/03c3c6449e9bade01ad902c43849b6853fd02e7f
.. _0563530: https://github.com/CS-SI/eodag/commit/05635304f03945c31a64887d12d74fef79696a68
.. _071c06b: https://github.com/CS-SI/eodag/commit/071c06b95356559b174fac7b84d51d43cf58a8c6
.. _2669f17: https://github.com/CS-SI/eodag/commit/2669f174c041a173af927f82a614112cb942d3b1
.. _2e6ac19: https://github.com/CS-SI/eodag/commit/2e6ac19d43d7b3d16dd5444cbc6330bc02a89a81
.. _3166496: https://github.com/CS-SI/eodag/commit/31664960b2fda40aca8112bef4713bfc273f7e6f
.. _719b2ab: https://github.com/CS-SI/eodag/commit/719b2ab46d34e6e1eb411c7956b3fbc9044ef9d0
.. _79382c6: https://github.com/CS-SI/eodag/commit/79382c6284ffe55b2f2f7d68274433b02cfd654f
.. _87c4c7a: https://github.com/CS-SI/eodag/commit/87c4c7ad77525994c96389bf62952c70ff5328e4
.. _8aa461b: https://github.com/CS-SI/eodag/commit/8aa461b33916e818c95d412606584478bb0aeb36
.. _a88b1e4: https://github.com/CS-SI/eodag/commit/a88b1e4d17beeaf5694cf05b93cd8f7b4dbaec5d
.. _a907691: https://github.com/CS-SI/eodag/commit/a907691198e9c17e547238c97c56629eb76e209b
.. _bd74e12: https://github.com/CS-SI/eodag/commit/bd74e12df87f76340c742bd41df238c337f51c3f
.. _beae94a: https://github.com/CS-SI/eodag/commit/beae94a958fa6d2c4967a2c73b12b16f67fc72db
.. _d567547: https://github.com/CS-SI/eodag/commit/d567547b4dd16ffcabe158b902fcbd52270b93ff
.. _e0d1058: https://github.com/CS-SI/eodag/commit/e0d1058e578288259e9ef0d3dbd09bb3cc46095c
.. _e6cbe8b: https://github.com/CS-SI/eodag/commit/e6cbe8bc2595fa3e6eca27b50802e7cea600f2d0
.. _eb60ee8: https://github.com/CS-SI/eodag/commit/eb60ee897fb2d37ef1513c5ba8f6c7cb52ac41ab
.. _ee7d579: https://github.com/CS-SI/eodag/commit/ee7d579e189a6d8701294c682ecee57fb01029d7


v4.4.0 (2026-06-12)
===================

Features
--------

* **providers**: Add Data Terra THEIA provider (`#2136`_, `c37dddf`_)

* **providers**: Add DLR EOC Geoservice Provider (`#2057`_, `70b2d4b`_)

Performance Improvements
------------------------

* **cli**: Improve the load time of eodag (`#2097`_, `0b219ce`_)

Bug Fixes
---------

* **core**: Check plugin conf tag in providers.yml (`#2226`_, `160d347`_)

* **mapping**: Remove arbitrary download_link for STAC providers (`#2229`_, `34f65ef`_)

* **providers**: Dedl pagination (`#2212`_, `1053ec6`_)

* **stream**: Make signal handler registration explicit and main-thread only (`#2234`_, `f22efcc`_)

* **typing**: Avoid eodag-cube EOProduct type mismatch in plugins (`#2219`_, `07c2f3f`_)

Continuous Integration
----------------------

* Benchmark for perf regression check (`#2222`_, `8411444`_)

* Compare median time in benchmarks (`#2225`_, `54ad977`_)

Testing
-------

* Add more benchmarks for perf regression checks (`#2223`_, `9da3ebf`_)

.. _#2057: https://github.com/CS-SI/eodag/pull/2057
.. _#2097: https://github.com/CS-SI/eodag/pull/2097
.. _#2136: https://github.com/CS-SI/eodag/pull/2136
.. _#2212: https://github.com/CS-SI/eodag/pull/2212
.. _#2219: https://github.com/CS-SI/eodag/pull/2219
.. _#2222: https://github.com/CS-SI/eodag/pull/2222
.. _#2223: https://github.com/CS-SI/eodag/pull/2223
.. _#2225: https://github.com/CS-SI/eodag/pull/2225
.. _#2226: https://github.com/CS-SI/eodag/pull/2226
.. _#2229: https://github.com/CS-SI/eodag/pull/2229
.. _#2234: https://github.com/CS-SI/eodag/pull/2234
.. _07c2f3f: https://github.com/CS-SI/eodag/commit/07c2f3f47d49919c22a9fc5a53269297281a360c
.. _0b219ce: https://github.com/CS-SI/eodag/commit/0b219ce5dba86f4338192eed38aacbdd0c725dd4
.. _1053ec6: https://github.com/CS-SI/eodag/commit/1053ec6a8725c22a71feb23e5e9bb17cc1353c18
.. _160d347: https://github.com/CS-SI/eodag/commit/160d3473358256c0372f2fea3d25aa87f3f35f8c
.. _34f65ef: https://github.com/CS-SI/eodag/commit/34f65ef5ea398d1c60fab56e716c724627d878e2
.. _54ad977: https://github.com/CS-SI/eodag/commit/54ad977e2548fe136c7d6433ce497c8bbaa8689c
.. _70b2d4b: https://github.com/CS-SI/eodag/commit/70b2d4b9fe47402f4ef5da2f9e87bb59841dc62f
.. _8411444: https://github.com/CS-SI/eodag/commit/841144480606f6a4549807cb88fbdb3690f1411e
.. _9da3ebf: https://github.com/CS-SI/eodag/commit/9da3ebfead36ff035ce6d372697172c94422b89f
.. _c37dddf: https://github.com/CS-SI/eodag/commit/c37dddffeb1aa9ac970a14df19bed0031a04fbb3
.. _f22efcc: https://github.com/CS-SI/eodag/commit/f22efcca4073a086f21c53edaee26631551c97de


v4.3.1 (2026-06-01)
===================

Bug Fixes
---------

* **collections**: Normalize internal collections STAC processing levels (`#2199`_, `d4bd034`_)

* **plugins**: Do not sort EcmwfSearch area parameter (`#2200`_, `5f13374`_)

Build System
------------

* Update pydantic minimal required version (`#2211`_, `b8d02fe`_)

Continuous Integration
----------------------

* Adapt github actions to permissions (`#2206`_, `3e4174d`_)

Documentation
-------------

* Add features_overview to notebooks list (`#2209`_, `7c547d9`_)

Testing
-------

* Fixed tests and stac-validator warnings (`#2205`_, `0c890c5`_)

* Fixes requirements tests for extension packages (`#2210`_, `2b3828f`_)

* Update OIDC discovery response as expected by pyjwt (`#2204`_, `b56000e`_)

.. _#2199: https://github.com/CS-SI/eodag/pull/2199
.. _#2200: https://github.com/CS-SI/eodag/pull/2200
.. _#2204: https://github.com/CS-SI/eodag/pull/2204
.. _#2205: https://github.com/CS-SI/eodag/pull/2205
.. _#2206: https://github.com/CS-SI/eodag/pull/2206
.. _#2209: https://github.com/CS-SI/eodag/pull/2209
.. _#2210: https://github.com/CS-SI/eodag/pull/2210
.. _#2211: https://github.com/CS-SI/eodag/pull/2211
.. _0c890c5: https://github.com/CS-SI/eodag/commit/0c890c5608d6a4bb4255f1e7d57fefcc90955ae1
.. _2b3828f: https://github.com/CS-SI/eodag/commit/2b3828f537135dfbedad715d49960a0c55addd87
.. _3e4174d: https://github.com/CS-SI/eodag/commit/3e4174dde094031c715c2cb8ed0c470fb24c2409
.. _5f13374: https://github.com/CS-SI/eodag/commit/5f13374ae3634efd8c821912860004c1500dcbcc
.. _7c547d9: https://github.com/CS-SI/eodag/commit/7c547d9b9da3d921410add1e5927358fdfaae960
.. _b56000e: https://github.com/CS-SI/eodag/commit/b56000e8d8413083ca4156adb1bb40723bcc2277
.. _b8d02fe: https://github.com/CS-SI/eodag/commit/b8d02fea2d91f8def962f37b3020508db3b4eabd
.. _d4bd034: https://github.com/CS-SI/eodag/commit/d4bd034b4abd7875c3b7fbd47258cb4ce5b7d5fd


v4.3.0 (2026-05-20)
===================

Features
--------

* **plugins**: Usgs advanced search for geom and scene_filter (`#2192`_, `e9e528d`_)

* **providers**: Add dedt Phase 2 DT Climate Adaptation collections (`#2153`_, `dae39d7`_)

Bug Fixes
---------

* **mapping**: Timestamps extension and eocat title mapping (`#2189`_, `749c928`_)

* **plugins**: Check already downloaded in sanitized paths (`#2188`_, `87f66b2`_)

* **plugins**: Cop_marine asset urls (`#2173`_, `ca650bd`_)

* **providers**: Add missing usgs queryables (`#2194`_, `b8a39ed`_)

* **queryables**: Check duplicates in queryables AliasChoices (`#2193`_, `ebfad86`_)

Documentation
-------------

* Eocat tutorial (`#2190`_, `43c0010`_)

.. _#2153: https://github.com/CS-SI/eodag/pull/2153
.. _#2173: https://github.com/CS-SI/eodag/pull/2173
.. _#2188: https://github.com/CS-SI/eodag/pull/2188
.. _#2189: https://github.com/CS-SI/eodag/pull/2189
.. _#2190: https://github.com/CS-SI/eodag/pull/2190
.. _#2192: https://github.com/CS-SI/eodag/pull/2192
.. _#2193: https://github.com/CS-SI/eodag/pull/2193
.. _#2194: https://github.com/CS-SI/eodag/pull/2194
.. _43c0010: https://github.com/CS-SI/eodag/commit/43c0010172d2f3563cc0bb7989f86b2d3c5a8ea2
.. _749c928: https://github.com/CS-SI/eodag/commit/749c928600fee659c6de97db13f5f3281cb80e24
.. _87f66b2: https://github.com/CS-SI/eodag/commit/87f66b2debba83451708e0f6cf4c20c6c7dc06c1
.. _b8a39ed: https://github.com/CS-SI/eodag/commit/b8a39ed73951cc82b8322b99827db34e074e2414
.. _ca650bd: https://github.com/CS-SI/eodag/commit/ca650bde0bb01371c2049551c950b86ccee2bea5
.. _dae39d7: https://github.com/CS-SI/eodag/commit/dae39d7167b9102f5053794b1aac3501377d6493
.. _e9e528d: https://github.com/CS-SI/eodag/commit/e9e528d11a3e52849f23c3feaeb7743e45f451e2
.. _ebfad86: https://github.com/CS-SI/eodag/commit/ebfad863737680a7606e894676b46c6269664e61


v4.2.1 (2026-05-11)
===================

Bug Fixes
---------

* **collections**: Renamed MULTIOBS_GLO_PHY_W_3D_REP_015_007 cop_marine collection (`#2164`_,
  `12ecaf2`_)

* **mapping**: Normalize bands when product has raster:bands but no eo:bands (`#2171`_, `a058e6c`_)

* **queryables**: Do not use provider pattern on known queryable (`#2176`_, `18bcb46`_)

.. _#2164: https://github.com/CS-SI/eodag/pull/2164
.. _#2171: https://github.com/CS-SI/eodag/pull/2171
.. _#2176: https://github.com/CS-SI/eodag/pull/2176
.. _12ecaf2: https://github.com/CS-SI/eodag/commit/12ecaf2f6c8d17a91388da9d48738bdb7bb76e15
.. _18bcb46: https://github.com/CS-SI/eodag/commit/18bcb4681818a32a5f3c84ce58ffd0b339a97a8a
.. _a058e6c: https://github.com/CS-SI/eodag/commit/a058e6c2c7fb082c80bc5015e495dade6c87ae1b


v4.2.0 (2026-04-29)
===================

Features
--------

* **core**: Add new STAC extensions, keep None properties and adapt queryables (`#2079`_,
  `cc205b1`_)

* **mapping**: Enrich assets STAC metadata (`#2045`_, `30ab7f8`_)

* **mapping**: Normalize bands to STAC 1.1.0 (`#2050`_, `f38dc4b`_)

* **providers**: Add ``cop_dataspace_s3`` as new provider (`#1819`_, `f4614d2`_)

* **providers**: Add ``cop_ghsl`` provider (`#1876`_, `56f1292`_)

* **providers**: Add spacenet collections to dedl (`#1857`_, `638658b`_)

* **providers**: Bypass custom parameters validation for dedt providers (`#2149`_, `ee0d3ad`_)

* **providers**: Geodes order status (`#2154`_, `d58c241`_)

Bug Fixes
---------

* **plugins**: EcmwfSearch custom geometries handling (`#2167`_, `d3bebe0`_)

* **plugins**: EcmwfSearch pre-processing of date parameters (`#2152`_, `252acad`_)

* **plugins**: Remove EcmwfSearch default dates (`#2008`_, `c63a6a3`_)

* **plugins**: Remove EOIAMAuth lazy login causing silent errors (`#2151`_, `82687ea`_)

* **providers**: Config for DT_CLIMATE_G1_CMIP6_HIST_IFS_FESOM_R1 collection (`#1926`_, `07b1a5d`_)

Continuous Integration
----------------------

* Do not fetch collections on every PR merge (`#2157`_, `a1de542`_)

* SonarQube scan action (`#2163`_, `0d0a152`_)

Documentation
-------------

* Added downloads badge (`#2137`_, `269ea04`_)

* Fixes badges display issues (`#2141`_, `c81ec6a`_)

* Updated readme (`#2138`_, `dc47630`_)

Refactoring
-----------

* Dates parsing and handling harmonization (`#2150`_, `e8f38a3`_)

* Quotas errors handling and order-status message (`#2139`_, `36c16eb`_)

.. _#1819: https://github.com/CS-SI/eodag/pull/1819
.. _#1857: https://github.com/CS-SI/eodag/pull/1857
.. _#1876: https://github.com/CS-SI/eodag/pull/1876
.. _#1926: https://github.com/CS-SI/eodag/pull/1926
.. _#2008: https://github.com/CS-SI/eodag/pull/2008
.. _#2045: https://github.com/CS-SI/eodag/pull/2045
.. _#2050: https://github.com/CS-SI/eodag/pull/2050
.. _#2079: https://github.com/CS-SI/eodag/pull/2079
.. _#2137: https://github.com/CS-SI/eodag/pull/2137
.. _#2138: https://github.com/CS-SI/eodag/pull/2138
.. _#2139: https://github.com/CS-SI/eodag/pull/2139
.. _#2141: https://github.com/CS-SI/eodag/pull/2141
.. _#2149: https://github.com/CS-SI/eodag/pull/2149
.. _#2150: https://github.com/CS-SI/eodag/pull/2150
.. _#2151: https://github.com/CS-SI/eodag/pull/2151
.. _#2152: https://github.com/CS-SI/eodag/pull/2152
.. _#2154: https://github.com/CS-SI/eodag/pull/2154
.. _#2157: https://github.com/CS-SI/eodag/pull/2157
.. _#2163: https://github.com/CS-SI/eodag/pull/2163
.. _#2167: https://github.com/CS-SI/eodag/pull/2167
.. _07b1a5d: https://github.com/CS-SI/eodag/commit/07b1a5d5c7e68cba67683e42ebe38031ee7c5222
.. _0d0a152: https://github.com/CS-SI/eodag/commit/0d0a1521f39c540da2ff17279585dc9c66f3e070
.. _252acad: https://github.com/CS-SI/eodag/commit/252acadebe7ec7d880a21b2f959087d330449879
.. _269ea04: https://github.com/CS-SI/eodag/commit/269ea047c94c81d4bfedfe1081c9629ba35ae2a6
.. _30ab7f8: https://github.com/CS-SI/eodag/commit/30ab7f8d5cee06cec26d37ca138d4465e2da5f38
.. _36c16eb: https://github.com/CS-SI/eodag/commit/36c16eb22d0b4a4b499f96b9a51af09e99327006
.. _56f1292: https://github.com/CS-SI/eodag/commit/56f12920815ec14bead80f45ed8cc32436fdaabe
.. _638658b: https://github.com/CS-SI/eodag/commit/638658b9fda4079b6e4c0854b904b38acb3d5c35
.. _82687ea: https://github.com/CS-SI/eodag/commit/82687eab06068b67f31eeb21a64b638ea54bfd2a
.. _a1de542: https://github.com/CS-SI/eodag/commit/a1de5422132a56f7160d6ce16af9fe12dd6a0ae6
.. _c63a6a3: https://github.com/CS-SI/eodag/commit/c63a6a36031cbda8db27aae634237bc5d827da22
.. _c81ec6a: https://github.com/CS-SI/eodag/commit/c81ec6ac80af540c1c182175315de905de4c0796
.. _cc205b1: https://github.com/CS-SI/eodag/commit/cc205b1279d7719e21f550c02ffe45086dcaaeb9
.. _d3bebe0: https://github.com/CS-SI/eodag/commit/d3bebe0365503dfb13fdf90f246ac4607fd415ec
.. _d58c241: https://github.com/CS-SI/eodag/commit/d58c241de549ce0b7ecafd7ecc50b5bbec890dd6
.. _dc47630: https://github.com/CS-SI/eodag/commit/dc47630c410959c76e1b042eba7fa2c8f2beaf7e
.. _e8f38a3: https://github.com/CS-SI/eodag/commit/e8f38a3b9137caa5e4b4f41c56c6c459abf0f4cc
.. _ee0d3ad: https://github.com/CS-SI/eodag/commit/ee0d3adfedf95868f017ea7c777e3cdf18f6423c
.. _f38dc4b: https://github.com/CS-SI/eodag/commit/f38dc4bb66865fd4ad8738a2ab51563757e87a7e
.. _f4614d2: https://github.com/CS-SI/eodag/commit/f4614d290d6954475836423190a1cdece0545a08


v4.1.0 (2026-04-08)
===================

Features
--------

* **core**: Exposed stream_download method (`#2021`_, `241bc8a`_)

* **core**: New (de)serialization methods (`#2121`_, `f19b7a9`_)

* **core**: Pystac interfaces (`#2129`_, `69efba9`_)

* **providers**: Add eocat provider (`#1811`_, `7d68327`_)

* **plugins**: Configurable TokenAuth auth_tuple (`#2132`_, `7705137`_)

* **plugins**: Control how credentials are post using TokenAuth (`#2133`_, `9764be1`_)

Refactoring
-----------

* Remove peps provider (`#2114`_, `42bf3ab`_)

Bug Fixes
---------

* **core**: Issue with extract from uppercase filename extension (`#2108`_, `e505ba8`_)

* **core**: Serialized search results fixes (`#2126`_, `0d8d742`_)

* **drivers**: Do not guess asset key when filename is not in href (`#2134`_, `94a285c`_)

* **models**: Collection fields defaults and STAC validator offline tests (`#2127`_, `e3216b6`_)

* **plugins**: Cop_marine search by id (`#2111`_, `d1427a8`_)

* **plugins**: EOIAMAuth missing consent link in some auth errors (`#2123`_, `84fce43`_)

* **plugins**: Merged generic_collection_unparsable_properties on fetched collections (`#2131`_,
  `b1457b0`_)

* **plugins**: Missing order:status with CopMarineSearch (`#2110`_, `7d7198a`_)

* **plugins**: Parse conf using credentials only once in TokenAuth (`#2130`_, `da19bcf`_)

* **providers**: Add default altitude for CAMS_SOLAR_RADIATION (`#2055`_, `b7e494f`_)

* **providers**: Wekeo order id suffixes (`#2118`_, `faff3b2`_)

Chores
------

* Update download progress bar when asset is skipped (`#2117`_, `df71993`_)

Continuous Integration
----------------------

* Skip doc build on draft PRs (`#2124`_, `18b68c3`_)

Testing
-------

* Remove warnings and test skip (`#2125`_, `74aeec5`_)

* Use uv instead of pip from build command (`#2109`_, `cd9359f`_)

.. _#1811: https://github.com/CS-SI/eodag/pull/1811
.. _#2021: https://github.com/CS-SI/eodag/pull/2021
.. _#2055: https://github.com/CS-SI/eodag/pull/2055
.. _#2108: https://github.com/CS-SI/eodag/pull/2108
.. _#2109: https://github.com/CS-SI/eodag/pull/2109
.. _#2110: https://github.com/CS-SI/eodag/pull/2110
.. _#2111: https://github.com/CS-SI/eodag/pull/2111
.. _#2114: https://github.com/CS-SI/eodag/pull/2114
.. _#2117: https://github.com/CS-SI/eodag/pull/2117
.. _#2118: https://github.com/CS-SI/eodag/pull/2118
.. _#2121: https://github.com/CS-SI/eodag/pull/2121
.. _#2123: https://github.com/CS-SI/eodag/pull/2123
.. _#2124: https://github.com/CS-SI/eodag/pull/2124
.. _#2125: https://github.com/CS-SI/eodag/pull/2125
.. _#2126: https://github.com/CS-SI/eodag/pull/2126
.. _#2127: https://github.com/CS-SI/eodag/pull/2127
.. _#2129: https://github.com/CS-SI/eodag/pull/2129
.. _#2130: https://github.com/CS-SI/eodag/pull/2130
.. _#2131: https://github.com/CS-SI/eodag/pull/2131
.. _#2132: https://github.com/CS-SI/eodag/pull/2132
.. _#2133: https://github.com/CS-SI/eodag/pull/2133
.. _#2134: https://github.com/CS-SI/eodag/pull/2134
.. _0d8d742: https://github.com/CS-SI/eodag/commit/0d8d7429df6bae06bf023892aa4432d5e641330d
.. _18b68c3: https://github.com/CS-SI/eodag/commit/18b68c3396ece4db73ee1026e8320aa23b292930
.. _241bc8a: https://github.com/CS-SI/eodag/commit/241bc8ad5293bb5304a11e253ddb0c3c348b9e4f
.. _42bf3ab: https://github.com/CS-SI/eodag/commit/42bf3ab6a690ac4cd65a932b66ee309d07601149
.. _69efba9: https://github.com/CS-SI/eodag/commit/69efba9d977cd6b3baf0b0b4d47b73492c1e89e6
.. _74aeec5: https://github.com/CS-SI/eodag/commit/74aeec58b3f8a95b7a36e30508ba93717ea02945
.. _7705137: https://github.com/CS-SI/eodag/commit/77051373c525b5892a2ed51c9304f2aa41f22e03
.. _7d68327: https://github.com/CS-SI/eodag/commit/7d68327a9fb532fcf4eaee1e2554094480d01be8
.. _7d7198a: https://github.com/CS-SI/eodag/commit/7d7198af23d6e452536c1089da7c9b6f93506b1e
.. _84fce43: https://github.com/CS-SI/eodag/commit/84fce43917f8db7ec37b93eafc4126c3ac0e5d1c
.. _94a285c: https://github.com/CS-SI/eodag/commit/94a285c3f1bf9a83e9a42e616c693579a91d9dd8
.. _9764be1: https://github.com/CS-SI/eodag/commit/9764be17308f80ee783e43fcf9663c542e1167cc
.. _b1457b0: https://github.com/CS-SI/eodag/commit/b1457b0b33ace75d53548f64e2979303548a00eb
.. _b7e494f: https://github.com/CS-SI/eodag/commit/b7e494f544d3f311e60527900ed38af59cd8bbc6
.. _cd9359f: https://github.com/CS-SI/eodag/commit/cd9359fbf22bc2b0a7724bac0806dde3bbf39732
.. _d1427a8: https://github.com/CS-SI/eodag/commit/d1427a8da6a96d3e058156aeaf286122788073b9
.. _da19bcf: https://github.com/CS-SI/eodag/commit/da19bcfc0ee0c7db7c60b5dab828c13062d40db5
.. _df71993: https://github.com/CS-SI/eodag/commit/df7199344f83eb9f793a3286d274d9d73893e306
.. _e3216b6: https://github.com/CS-SI/eodag/commit/e3216b67ab803e855a4994f95d0f2727060e7c5a
.. _e505ba8: https://github.com/CS-SI/eodag/commit/e505ba8400c73c2a4e85cd08283313c313b7b0a7
.. _f19b7a9: https://github.com/CS-SI/eodag/commit/f19b7a99aa58e99069227395846ae2dcd189be7f
.. _faff3b2: https://github.com/CS-SI/eodag/commit/faff3b20a9238d7e752311fe6bb4fecb81b5e5ce


v4.0.2 (2026-03-23)
===================

Bug Fixes
---------

* **crunch**: Minor fixes and improved crunches test coverage (`#2001`_, `c638016`_)

* **plugins**: Order of values of EcmwfSearch bbox is N-W-S-E (`#2056`_, `b56678c`_)

* **plugins**: Replace deprecated items_per_page in CopMarineSearch (`#2100`_, `b2df124`_)

* **providers**: Queried orbit number parsing (`#2104`_, `bb03961`_)

Build System
------------

* Fixed deprecated project.license expression (`#2105`_, `b595765`_)

* Updated package discovery pattern (`#2103`_, `64b22c7`_)

Documentation
-------------

* Tutorials typos fixes (`#1996`_, `5026718`_)

Performance Improvements
------------------------

* **plugins**: Stop fetching when search page limit is reached on CopMarineSearch (`#2014`_,
  `a6eaa0a`_)

.. _#1996: https://github.com/CS-SI/eodag/pull/1996
.. _#2001: https://github.com/CS-SI/eodag/pull/2001
.. _#2014: https://github.com/CS-SI/eodag/pull/2014
.. _#2056: https://github.com/CS-SI/eodag/pull/2056
.. _#2100: https://github.com/CS-SI/eodag/pull/2100
.. _#2103: https://github.com/CS-SI/eodag/pull/2103
.. _#2104: https://github.com/CS-SI/eodag/pull/2104
.. _#2105: https://github.com/CS-SI/eodag/pull/2105
.. _5026718: https://github.com/CS-SI/eodag/commit/5026718b7d812e04cb630fe28726bb124babbf37
.. _64b22c7: https://github.com/CS-SI/eodag/commit/64b22c70a2cf0c37ecf6ad681daaa40734b4b815
.. _a6eaa0a: https://github.com/CS-SI/eodag/commit/a6eaa0ac30a38934b22453e9c0eae990cedabe56
.. _b2df124: https://github.com/CS-SI/eodag/commit/b2df12454fe565e64a3b270a0490c09f394a9e59
.. _b56678c: https://github.com/CS-SI/eodag/commit/b56678cf67f581a6ae095fcbbdc227215cc51ce2
.. _b595765: https://github.com/CS-SI/eodag/commit/b595765b397772e7010bc550c4f0f4d516e5c4d0
.. _bb03961: https://github.com/CS-SI/eodag/commit/bb03961083f3815a0787cb98882e3dd2a63e9daa
.. _c638016: https://github.com/CS-SI/eodag/commit/c6380163b38e18f8181b9f521ee38524ec8c34ff


v4.0.1 (2026-03-18)
===================

Bug Fixes
---------

* **core**: Empty datetime handling in serialization (`#2095`_, `91c6709`_)

.. _#2095: https://github.com/CS-SI/eodag/pull/2095
.. _91c6709: https://github.com/CS-SI/eodag/commit/91c67092ea5da1e005c2adcb1a6fbc84d9ca1b07


v4.0.0 (2026-03-16)
===================

|:loudspeaker:| Major changes since last stable minor version (`v3.10.0 <changelog.rst#v3-10-0-2025-10-20>`_)
-------------------------------------------------------------------------------------------------------------

Features
^^^^^^^^

* **core**: STAC formatted properties (`#1730`_, `743d7b5`_)

* **core**: STAC formatted serialization (`#1940`_, `cdb3a17`_)

* **core**: Search validation (`#1877`_, `a157358`_)

* **core**: Collections representation classes (`#1731`_, `4b57160`_)

* **core**: Providers representation classes (`#1902`_, `fa5f42b`_)

* **core**: Search pagination using next_page iterator (`#1745`_, `9abe670`_)

Build System
^^^^^^^^^^^^

* Add docker image (`#1971`_, `0c5ed7c`_)

Performance Improvements
^^^^^^^^^^^^^^^^^^^^^^^^

* Download products and assets in parallel (`#1890`_, `b0b3799`_)

Refactoring
^^^^^^^^^^^

* Remove deprecated code (`#1781`_, `09e14fe`_), converters and plugins (`#1789`_, `edff5fe`_), OAuth
  (`#1839`_, `3b749e2`_), server-mode (`#1840`_, `266471b`_), CreodiasS3Download (`#1886`_, `ea0a817`_), legacy driver
  (`#1891`_, `2500af7`_)

* **core**: Adapt search filters to STAC API (`#1994`_, `2d53cec`_)

Remaining changes since `v4.0.0b1 <changelog.rst#v4-0-0b1-2026-02-03>`_
-----------------------------------------------------------------------

Bug Fixes
^^^^^^^^^

* **core**: Advanced assets harmonisation using properties (`#2003`_, `49e8f9f`_)

* **core**: Check if platform is str in sentinel drivers (`#2051`_, `d88f651`_)

* **core**: Jsonpath-ng 1.8.0 Index indices (`#2059`_, `07ed6b0`_)

* **core**: List queryables for custom collections (`#2023`_, `d548ac0`_)

* **core**: Make get_quicklook return empty str on error (`#2063`_, `d67ea0d`_)

* **crunch**: Filter_latest_intersect used geometry (`#2030`_, `780eabf`_)

* **download**: Wrong filename with dl_url_params (`#2064`_, `572920e`_)

* **providers**: Dedl collections discovery config (`#2053`_, `95a617c`_)

* **providers**: Update wekeo config for CLMS global collections (`#1985`_, `8762d3a`_)

* **queryables**: Remove optional typing for extension fields (`#2058`_, `da1039b`_)

Build System
^^^^^^^^^^^^

* Avoid jsonpath-ng 1.8.0 which breaks assets parsing (`#2078`_, `541ad54`_)

* Bump alpine version on Dockerfile to prevent certificate error on geodes (`#2004`_, `9cf737b`_)

* Fixed package build warnings (`#2033`_, `ce877a6`_)

* Setup.cfg to pyproject.toml (`#2037`_, `5cfd0ac`_)

Chores
^^^^^^

* Citation.cff file (`#2038`_, `17ca92f`_)

* Pytest cfg to pyproject.toml (`#2043`_, `8664eb2`_)

Documentation
^^^^^^^^^^^^^

* Add doi and zenodo badge (`#2040`_, `727fb09`_)

* Better crunch documentation (`#2046`_, `e119d93`_)

* Document constants in API ref (`#2044`_, `8f46614`_)

* Plugins architecture schema (`#2066`_, `aba7e2b`_)

Refactoring
^^^^^^^^^^^

* **providers**: Queryables form_url for dedt_lumi and dedt_mn5 (`#2018`_, `42f77a3`_)

* **providers**: Use hda v2 endpoint in dedl (`#2041`_, `5a72707`_)

Testing
^^^^^^^

* EODataAccessGateway handling and unittest usage (`#2042`_, `c630b30`_)

* Geodes whole search results parsing (`#2080`_, `3245a92`_)

* Headers as requests CaseInsensitiveDict (`#2054`_, `708fd41`_)

* Use responses instead of custom download mock (`#2062`_, `8af8318`_)

.. _#1985: https://github.com/CS-SI/eodag/pull/1985
.. _#1994: https://github.com/CS-SI/eodag/pull/1994
.. _#2003: https://github.com/CS-SI/eodag/pull/2003
.. _#2004: https://github.com/CS-SI/eodag/pull/2004
.. _#2018: https://github.com/CS-SI/eodag/pull/2018
.. _#2023: https://github.com/CS-SI/eodag/pull/2023
.. _#2030: https://github.com/CS-SI/eodag/pull/2030
.. _#2032: https://github.com/CS-SI/eodag/pull/2032
.. _#2033: https://github.com/CS-SI/eodag/pull/2033
.. _#2037: https://github.com/CS-SI/eodag/pull/2037
.. _#2038: https://github.com/CS-SI/eodag/pull/2038
.. _#2040: https://github.com/CS-SI/eodag/pull/2040
.. _#2041: https://github.com/CS-SI/eodag/pull/2041
.. _#2042: https://github.com/CS-SI/eodag/pull/2042
.. _#2043: https://github.com/CS-SI/eodag/pull/2043
.. _#2044: https://github.com/CS-SI/eodag/pull/2044
.. _#2046: https://github.com/CS-SI/eodag/pull/2046
.. _#2051: https://github.com/CS-SI/eodag/pull/2051
.. _#2053: https://github.com/CS-SI/eodag/pull/2053
.. _#2054: https://github.com/CS-SI/eodag/pull/2054
.. _#2058: https://github.com/CS-SI/eodag/pull/2058
.. _#2059: https://github.com/CS-SI/eodag/pull/2059
.. _#2062: https://github.com/CS-SI/eodag/pull/2062
.. _#2063: https://github.com/CS-SI/eodag/pull/2063
.. _#2064: https://github.com/CS-SI/eodag/pull/2064
.. _#2066: https://github.com/CS-SI/eodag/pull/2066
.. _#2078: https://github.com/CS-SI/eodag/pull/2078
.. _#2080: https://github.com/CS-SI/eodag/pull/2080
.. _07ed6b0: https://github.com/CS-SI/eodag/commit/07ed6b06f5953c772c69960e69971badf72974bc
.. _17ca92f: https://github.com/CS-SI/eodag/commit/17ca92f79dc2f580c05b25b947d87ea16563b7cc
.. _2d53cec: https://github.com/CS-SI/eodag/commit/2d53cec82a9281e42f9711d43f23e7671aebe5c7
.. _3245a92: https://github.com/CS-SI/eodag/commit/3245a9231ab2225036c7497b1afa1fa1ac82ef4b
.. _42f77a3: https://github.com/CS-SI/eodag/commit/42f77a3ad154408150fa3ff48f1e18944752607d
.. _49e8f9f: https://github.com/CS-SI/eodag/commit/49e8f9f70755edf8d32652e95306fca16f02171c
.. _541ad54: https://github.com/CS-SI/eodag/commit/541ad542bc7dfc3004f980725bb5ed9792f3ff32
.. _572920e: https://github.com/CS-SI/eodag/commit/572920ef113f9a49215a4c0aa3829af3d4474b45
.. _5a72707: https://github.com/CS-SI/eodag/commit/5a72707f169643e1008b1f9f01670df4976a35dc
.. _5cfd0ac: https://github.com/CS-SI/eodag/commit/5cfd0ac3b9c8435b921fb46bd43ae8f3b226c07f
.. _708fd41: https://github.com/CS-SI/eodag/commit/708fd419b938897250ecf97ad15380c05bc830e1
.. _727fb09: https://github.com/CS-SI/eodag/commit/727fb09e87432157ba876f484c27cd9c0c0e01f3
.. _780eabf: https://github.com/CS-SI/eodag/commit/780eabf7e600c87b8e29e5ef0be68a8fe896abed
.. _8664eb2: https://github.com/CS-SI/eodag/commit/8664eb2b4047fc3950675b5765264086901cb7ec
.. _8762d3a: https://github.com/CS-SI/eodag/commit/8762d3a610d7a29df5dcbb99e41973b05aa38c72
.. _8af8318: https://github.com/CS-SI/eodag/commit/8af8318e183e21bf2cbd04e0a334373de63d50fa
.. _8f46614: https://github.com/CS-SI/eodag/commit/8f46614b355e6f3bea81463767de99e212cc8b86
.. _95a617c: https://github.com/CS-SI/eodag/commit/95a617cd4957b8128a533cb3dcb4f6638839f0c8
.. _9cf737b: https://github.com/CS-SI/eodag/commit/9cf737b2a5637a85f9da974c42e2494582b97c5f
.. _aba7e2b: https://github.com/CS-SI/eodag/commit/aba7e2b0d047e41cb0b2beac0b1f237c2707311e
.. _c630b30: https://github.com/CS-SI/eodag/commit/c630b30b4ceedd773843927f1e729f5a8716641a
.. _ce877a6: https://github.com/CS-SI/eodag/commit/ce877a6049b5da10cd650940d5eaf4366332e9b9
.. _d548ac0: https://github.com/CS-SI/eodag/commit/d548ac088f8f74891890775a8b9bb03d71eab5e4
.. _d67aaaf: https://github.com/CS-SI/eodag/commit/d67aaafbfa4b36721df758029becdfd066e6c3e3
.. _d67ea0d: https://github.com/CS-SI/eodag/commit/d67ea0df375e3cac565e892a5c3f92526e1fd2f1
.. _d88f651: https://github.com/CS-SI/eodag/commit/d88f6510dc952f64262552207ee23f83212d60c9
.. _da1039b: https://github.com/CS-SI/eodag/commit/da1039b2c61e4c3c489ef44fd8aa4e9c611f5118
.. _e119d93: https://github.com/CS-SI/eodag/commit/e119d936a4e7cf77d79ae19b49da9b6362a44510
.. _e84f17b: https://github.com/CS-SI/eodag/commit/e84f17b7e7a3144c8f858f2e9320a4aa25e4530d


v4.0.0b1 (2026-02-03)
=====================

Features
--------

* **core**: STAC formatted serialization (`#1940`_, `cdb3a17`_)

* **providers**: Add collections to eumetsat_ds (`#1979`_, `7d72d64`_)

Bug Fixes
---------

* **core**: Add Collection property for server extended metadata (`#1947`_, `e9ffb17`_)

* **core**: Asset name harmonization with query-string (`#1983`_, `a93c2c7`_)

* **core**: TypedDict from typing_extensions required by pydantic (`#1986`_, `6ada805`_)

* **core**: Wrong credentials sharing (`#1970`_, `6ad08cb`_)

* **plugins**: Aws streamed downloads (`#1975`_, `652c927`_)

* **plugins**: Dates formatting and missing param in ECMWFSearch queryables (`#1956`_, `0fed963`_)

* **plugins**: Delete download link when order not finish (`#1952`_, `f020e24`_)

* **plugins**: Handle disabled count on cop_marine (`#1955`_, `816cf99`_)

* **plugins**: Uncomplete search validation for cop_ads and wekeo_ecmwf (`#1951`_, `3cc1d7c`_)

* **providers**: Creodias processing:version as str (`#2015`_, `3f8c56a`_)

* **providers**: Renamed THEIA collections on geodes (`#1974`_, `39d0962`_)

* **providers**: Search parameters parsing on hydroweb_next (`#1981`_, `ee21c4f`_)

* **providers** Update wekeo_ecmwf collection_fetch_url (`#1995`_, `4559f41`_)

Build System
------------

* Add docker image (`#1971`_, `0c5ed7c`_)(`#1972`_, `fa3fe3f`_)

* Add python3.14 support (`#1973`_, `07f484b`_)

* **docs**: Use sphinx 8 (`#2006`_, `811c176`_)

Chores
------

* Allow pydantic >= 2.12.0 by buiding docs with python3.13 (`#1966`_, `a8261af`_)

* Labextension conf in gitignore (`#1984`_, `b28d179`_)

* Remove remaining server-mode related code (`#1963`_, `8131264`_)

* Update assets rendering depth (`#2016`_, `c060011`_)

Continuous Integration
----------------------

* Gitleaks in pre-commit (`#1982`_, `e740d97`_)

Documentation
-------------

* Eodag-cube augment_from_xarray method (`#1989`_, `1fa56a3`_)

* Queryables guide update (`#2005`_, `c3429d8`_)

Refactoring
-----------

* **cli** Cli.py collision name on eodag (`#1993`_, `6d6f34f`_)

* **collections**: Add processor for Sentinel and MAJA collections (`#1999`_, `f9a51f0`_)

* **core** Updated STAC extensions schemas versions (`#2017`_, `5bc3f68`_)

* **core**: Use collection alias in EOProduct (`#1968`_, `b242061`_)

Testing
-------

* End-to-end tests fixes (`#1997`_, `2a238ed`_)

.. _#1940: https://github.com/CS-SI/eodag/pull/1940
.. _#1947: https://github.com/CS-SI/eodag/pull/1947
.. _#1951: https://github.com/CS-SI/eodag/pull/1951
.. _#1952: https://github.com/CS-SI/eodag/pull/1952
.. _#1955: https://github.com/CS-SI/eodag/pull/1955
.. _#1956: https://github.com/CS-SI/eodag/pull/1956
.. _#1963: https://github.com/CS-SI/eodag/pull/1963
.. _#1966: https://github.com/CS-SI/eodag/pull/1966
.. _#1968: https://github.com/CS-SI/eodag/pull/1968
.. _#1970: https://github.com/CS-SI/eodag/pull/1970
.. _#1971: https://github.com/CS-SI/eodag/pull/1971
.. _#1972: https://github.com/CS-SI/eodag/pull/1972
.. _#1973: https://github.com/CS-SI/eodag/pull/1973
.. _#1974: https://github.com/CS-SI/eodag/pull/1974
.. _#1975: https://github.com/CS-SI/eodag/pull/1975
.. _#1979: https://github.com/CS-SI/eodag/pull/1979
.. _#1981: https://github.com/CS-SI/eodag/pull/1981
.. _#1982: https://github.com/CS-SI/eodag/pull/1982
.. _#1983: https://github.com/CS-SI/eodag/pull/1983
.. _#1984: https://github.com/CS-SI/eodag/pull/1984
.. _#1986: https://github.com/CS-SI/eodag/pull/1986
.. _#1989: https://github.com/CS-SI/eodag/pull/1989
.. _#1993: https://github.com/CS-SI/eodag/pull/1993
.. _#1995: https://github.com/CS-SI/eodag/pull/1995
.. _#1997: https://github.com/CS-SI/eodag/pull/1997
.. _#1999: https://github.com/CS-SI/eodag/pull/1999
.. _#2005: https://github.com/CS-SI/eodag/pull/2005
.. _#2006: https://github.com/CS-SI/eodag/pull/2006
.. _#2015: https://github.com/CS-SI/eodag/pull/2015
.. _#2016: https://github.com/CS-SI/eodag/pull/2016
.. _#2017: https://github.com/CS-SI/eodag/pull/2017
.. _07f484b: https://github.com/CS-SI/eodag/commit/07f484bf5799866d75ca8afb6f84765820485c3f
.. _0c5ed7c: https://github.com/CS-SI/eodag/commit/0c5ed7c26200579f951596342dfddf3d214cbb55
.. _0fed963: https://github.com/CS-SI/eodag/commit/0fed9630f1965e804bad4364e5a920bec8414e62
.. _1fa56a3: https://github.com/CS-SI/eodag/commit/1fa56a3fb66de0035db14cd82b30e86d82f495a9
.. _2a238ed: https://github.com/CS-SI/eodag/commit/2a238edb621ce17eb99ae98fe28ad3fa56793ade
.. _39d0962: https://github.com/CS-SI/eodag/commit/39d096283e504c2c43eaadc039250a295edd6ac9
.. _3cc1d7c: https://github.com/CS-SI/eodag/commit/3cc1d7c85e140f03358990b3652d8c56d19e0321
.. _3f8c56a: https://github.com/CS-SI/eodag/commit/3f8c56a170d750295e0a708cd91b627d15a2408a
.. _4559f41: https://github.com/CS-SI/eodag/commit/4559f4198654338e99736046ed424612d50106be
.. _5bc3f68: https://github.com/CS-SI/eodag/commit/5bc3f68961eae2f5878f07182a0cb6624563793c
.. _652c927: https://github.com/CS-SI/eodag/commit/652c9278c04c962a7661cfbd2dcdd332a6e77e46
.. _6ad08cb: https://github.com/CS-SI/eodag/commit/6ad08cb4d7771c574401eafa41c37f4a5d898223
.. _6ada805: https://github.com/CS-SI/eodag/commit/6ada805f9d3db4b225a9c94c91fb296780e7b20d
.. _6d6f34f: https://github.com/CS-SI/eodag/commit/6d6f34fb247e9f51ed3576026ff3a90764023c38
.. _7d72d64: https://github.com/CS-SI/eodag/commit/7d72d649ae12c020052c600062585384ca0a9111
.. _811c176: https://github.com/CS-SI/eodag/commit/811c17621af246ff82670c02bb924899d887a6b3
.. _8131264: https://github.com/CS-SI/eodag/commit/8131264627b6143609868b9d3ebdcbf5b330eccd
.. _816cf99: https://github.com/CS-SI/eodag/commit/816cf99a08227201ca40df959a736128840b1947
.. _a8261af: https://github.com/CS-SI/eodag/commit/a8261afb2bb2129a152f6a498843bd015883f038
.. _a93c2c7: https://github.com/CS-SI/eodag/commit/a93c2c7ec99d5923aa550bf4a2eb76a7c9ac7e3b
.. _b242061: https://github.com/CS-SI/eodag/commit/b242061f4f7d73cc4d1681f891d1aeb0663a6504
.. _b28d179: https://github.com/CS-SI/eodag/commit/b28d179ded2588e0f44b131bfa959c7482139ff5
.. _c060011: https://github.com/CS-SI/eodag/commit/c06001160e00c8f4aa19811f5e7ec3bd85eaeb89
.. _c3429d8: https://github.com/CS-SI/eodag/commit/c3429d897e59bd8491a524d06b8c706d247a35ec
.. _cdb3a17: https://github.com/CS-SI/eodag/commit/cdb3a17047462037ea98eb31b0481e82dd62a438
.. _e740d97: https://github.com/CS-SI/eodag/commit/e740d97a1d2940d5c8f2b26393f535c3a9fdbc78
.. _e9ffb17: https://github.com/CS-SI/eodag/commit/e9ffb178ceda82c7d9f4b6f87e2eadfff6b1078e
.. _ee21c4f: https://github.com/CS-SI/eodag/commit/ee21c4fa134591f31e2b38c7db129287807688ac
.. _f020e24: https://github.com/CS-SI/eodag/commit/f020e240e0012863920e86ae670bc036b858c741
.. _f9a51f0: https://github.com/CS-SI/eodag/commit/f9a51f0347a2fc629915964e050bbf6a3befa02d
.. _fa3fe3f: https://github.com/CS-SI/eodag/commit/fa3fe3faeef275be4596f6435e5348ab3b9e833f


v4.0.0a5 (2025-12-04)
=====================

Chores
------

* Ensure locations dir exists during init (`#1958`_, `df263c2`_)

Performance Improvements
------------------------

* Download products and assets in parallel (`#1890`_, `b0b3799`_)

Refactoring
-----------

* Boto3 ServiceResource type check (`#1949`_, `90fafbe`_)

.. _#1890: https://github.com/CS-SI/eodag/pull/1890
.. _#1949: https://github.com/CS-SI/eodag/pull/1949
.. _#1958: https://github.com/CS-SI/eodag/pull/1958
.. _90fafbe: https://github.com/CS-SI/eodag/commit/90fafbe3501569ab394b14b6df14ff69f38c35f8
.. _b0b3799: https://github.com/CS-SI/eodag/commit/b0b37992c9d49d7e5743f2a638f84f47f1de440e
.. _df263c2: https://github.com/CS-SI/eodag/commit/df263c28042cc0aa4cdfeb88c24004aea9955cd5

v4.0.0a4 (2025-11-28)
=====================

Features
--------

* **core**: Providers representation classes (`#1902`_, `fa5f42b`_)

.. _#1902: https://github.com/CS-SI/eodag/pull/1902
.. _fa5f42b: https://github.com/CS-SI/eodag/commit/fa5f42b5ec0cbe172e4dd73db6906f9f7b583793


v4.0.0a3 (2025-11-27)
=====================

Bug Fixes
---------

* **core**: Handling of collections with aliases (`#1935`_, `274280a`_)

* **providers**: Geodes max_items_per_page down to 80 (`#1938`_, `abf8c71`_)

.. _#1935: https://github.com/CS-SI/eodag/pull/1935
.. _#1938: https://github.com/CS-SI/eodag/pull/1938

.. _274280a: https://github.com/CS-SI/eodag/commit/274280ae3b5df1fe7eac792d57192e633879dbcd
.. _abf8c71: https://github.com/CS-SI/eodag/commit/abf8c71bdbb7b3bcc27371b85f47261c489e3650

v4.0.0a2 (2025-11-19)
=====================

Features
--------

* **core**: Collections representation classes (`#1731`_, `4b57160`_)

* **core**: Search pagination using next_page (`#1745`_, `9abe670`_)

* **plugins**: Use original copernicus provider to list queryables of wekeo_ecmwf (`#1897`_,
  `0929a7c`_)

* **providers**: Add DEDT Marenostrum provider (`#1869`_, `650d21b`_)

* **providers**: Add DT_CLIMATE_ADAPTATION collection (`#1908`_, `cd84b88`_)

Bug Fixes
---------

* **core**: Skip None EOProduct.properties (`#1892`_, `41c2fc4`_)

* **core**: Sort queryables and ecmwf alias support (`#1894`_, `090c0bd`_)

* **plugins**: Add temporal resolution to ecmwf properties (`#1899`_, `219e669`_)

* **plugins**: Cop_marine search by id (`#1923`_, `0d42f00`_)

* **plugins**: Ecmwf geometries support (`#1924`_, `e996be9`_)

Continuous Integration
----------------------

* Better external collections summary in auto-update PR (`#1907`_, `43d9fb4`_)

* Fetch collections PR fix and refactor (`#1917`_, `0b88c50`_)

* Pre-commit replaced with faster prek (`#1914`_, `eb5dd5f`_)

Refactoring
-----------

* **collections**: CLMS and MetOp updates (`#1906`_, `9ebb872`_)

* **core**: Disable search pagination when less items got than expected (`#1920`_, `dfa18e7`_)

* **core**: Remove deprecatred legacy driver and get_data doc (`#1891`_, `2500af7`_)

* **core**: Whole world as default product geometry and shapely stubs (`#1915`_, `99df712`_)

* **providers**: Next_page_token_key added to confs (`#1921`_, `2bb99ba`_)

.. _#1731: https://github.com/CS-SI/eodag/pull/1731
.. _#1745: https://github.com/CS-SI/eodag/pull/1745
.. _#1869: https://github.com/CS-SI/eodag/pull/1869
.. _#1880: https://github.com/CS-SI/eodag/pull/1880
.. _#1891: https://github.com/CS-SI/eodag/pull/1891
.. _#1892: https://github.com/CS-SI/eodag/pull/1892
.. _#1894: https://github.com/CS-SI/eodag/pull/1894
.. _#1897: https://github.com/CS-SI/eodag/pull/1897
.. _#1899: https://github.com/CS-SI/eodag/pull/1899
.. _#1906: https://github.com/CS-SI/eodag/pull/1906
.. _#1907: https://github.com/CS-SI/eodag/pull/1907
.. _#1908: https://github.com/CS-SI/eodag/pull/1908
.. _#1914: https://github.com/CS-SI/eodag/pull/1914
.. _#1915: https://github.com/CS-SI/eodag/pull/1915
.. _#1917: https://github.com/CS-SI/eodag/pull/1917
.. _#1919: https://github.com/CS-SI/eodag/pull/1919
.. _#1920: https://github.com/CS-SI/eodag/pull/1920
.. _#1921: https://github.com/CS-SI/eodag/pull/1921
.. _#1923: https://github.com/CS-SI/eodag/pull/1923
.. _#1924: https://github.com/CS-SI/eodag/pull/1924
.. _090c0bd: https://github.com/CS-SI/eodag/commit/090c0bdee39041eb9b572112602be9477771a5fe
.. _0929a7c: https://github.com/CS-SI/eodag/commit/0929a7c7f883a5c5efcb87b903e2752a6efd789b
.. _0b88c50: https://github.com/CS-SI/eodag/commit/0b88c5041ec4d838cad64dbf864185b72325c791
.. _0d42f00: https://github.com/CS-SI/eodag/commit/0d42f00e9c237188c0ffc7de8aad3b5a0a37a6ae
.. _219e669: https://github.com/CS-SI/eodag/commit/219e669fa6e8bbbfa96357b21b964dd53c445233
.. _2500af7: https://github.com/CS-SI/eodag/commit/2500af7753cbbc1cfe6d315ea3247aebf6299859
.. _2bb99ba: https://github.com/CS-SI/eodag/commit/2bb99babf59ec2b7cf60a05148f20217ba6bfac9
.. _41c2fc4: https://github.com/CS-SI/eodag/commit/41c2fc4735df6b4498a5333dc13007ece279afce
.. _43d9fb4: https://github.com/CS-SI/eodag/commit/43d9fb442a8f33ab94873be251b230d1838d01c8
.. _4b57160: https://github.com/CS-SI/eodag/commit/4b571601b8a872265adc14c7fdb0be8e8566aa4c
.. _650d21b: https://github.com/CS-SI/eodag/commit/650d21b84e3c929eee7c1b100e6ee7ecfd0a70b8
.. _99df712: https://github.com/CS-SI/eodag/commit/99df71295a9a4c9f03bcb05cec814c4f50e43fb2
.. _9abe670: https://github.com/CS-SI/eodag/commit/9abe670945a70878ed7de5c53c46e5d5776e96c1
.. _9ebb872: https://github.com/CS-SI/eodag/commit/9ebb87297d464d06430dd5271c20b44e0df9b14c
.. _cd84b88: https://github.com/CS-SI/eodag/commit/cd84b88ff1bcb765f0b7ecd4d67fea1b06bc403e
.. _dfa18e7: https://github.com/CS-SI/eodag/commit/dfa18e7212094204000da269d039f05906dcb294
.. _e996be9: https://github.com/CS-SI/eodag/commit/e996be9ae1d7d94703452df736aed6ec8115a1f5
.. _eb5dd5f: https://github.com/CS-SI/eodag/commit/eb5dd5fb85ae17f02ac3abf8d96ff72b84358fea


v4.0.0a1 (2025-10-20)
=====================

Features
--------

* **core: STAC formatted properties** (`#1730`_, `743d7b5`_)

* **core**: Search validation (`#1877`_, `a157358`_)

Bug Fixes
---------

* Keep ext_product_types.json in v4 (`#1888`_, `d4f8379`_)

Continuous Integration
----------------------

* Run tests for v4 branch and associated PRs (`#1868`_, `a944aab`_)

Refactoring
-----------

* Remove deprecated code (`#1781`_, `09e14fe`_)

* Remove deprecated converters and plugins (`#1789`_, `edff5fe`_)

* Remove deprecated server-mode (`#1840`_, `266471b`_)

* **plugins**: Remove deprecated OAuth (`#1839`_, `3b749e2`_)

* **plugins**: Remove deprecated CreodiasS3Download (`#1886`_, `ea0a817`_)

.. _#1730: https://github.com/CS-SI/eodag/pull/1730
.. _#1781: https://github.com/CS-SI/eodag/pull/1781
.. _#1789: https://github.com/CS-SI/eodag/pull/1789
.. _#1839: https://github.com/CS-SI/eodag/pull/1839
.. _#1840: https://github.com/CS-SI/eodag/pull/1840
.. _#1868: https://github.com/CS-SI/eodag/pull/1868
.. _#1877: https://github.com/CS-SI/eodag/pull/1877
.. _#1886: https://github.com/CS-SI/eodag/pull/1886
.. _#1888: https://github.com/CS-SI/eodag/pull/1888
.. _09e14fe: https://github.com/CS-SI/eodag/commit/09e14fe91054bd3a67b572da47f283ea34309b9f
.. _266471b: https://github.com/CS-SI/eodag/commit/266471b676289ad532818986843478cac5765337
.. _3b749e2: https://github.com/CS-SI/eodag/commit/3b749e2b64f4c828f9562de7211df19ae7967736
.. _743d7b5: https://github.com/CS-SI/eodag/commit/743d7b5d25d50425de4c7f1c62c0922d7453afe2
.. _a157358: https://github.com/CS-SI/eodag/commit/a157358fa85e88b09ded3f05e02f463c05bd8cbd
.. _a944aab: https://github.com/CS-SI/eodag/commit/a944aab4675310576ba64d8bc0f634ceb95c3f4b
.. _d4f8379: https://github.com/CS-SI/eodag/commit/d4f8379b90c02346506bdb53ded4c06ef128df31
.. _ea0a817: https://github.com/CS-SI/eodag/commit/ea0a817674470685d4d5d83461c55e7ba0c52f79
.. _edff5fe: https://github.com/CS-SI/eodag/commit/edff5fe12aedf860d1d30392a7775f3d23e648db


v3.10.0 (2025-10-20)
====================

Features
--------

* **plugins**: Possibility to create presigned urls (`#1845`_, `d002c38`_)

Bug Fixes
---------

* **providers**: Added month/year mapping and default values for CMIP6_CLIMATE_PROJECT (`#1872`_,
  `dcdca60`_)

Build System
------------

* Pin pydantic < 2.12.0 to prevent sphinx failures (`#1873`_, `1b17b4a`_)

Refactoring
-----------

* **plugins**: Deprecate CreodiasS3Download (`#1884`_, `5f6966b`_)

.. _#1845: https://github.com/CS-SI/eodag/pull/1845
.. _#1872: https://github.com/CS-SI/eodag/pull/1872
.. _#1873: https://github.com/CS-SI/eodag/pull/1873
.. _#1884: https://github.com/CS-SI/eodag/pull/1884
.. _1b17b4a: https://github.com/CS-SI/eodag/commit/1b17b4af5f898ed608dd132e49477d28466f9451
.. _5f6966b: https://github.com/CS-SI/eodag/commit/5f6966bc52db1e19ad3f959bab41aca25804c3e5
.. _d002c38: https://github.com/CS-SI/eodag/commit/d002c38126f566f52903fb0e5012a22e771c3200
.. _dcdca60: https://github.com/CS-SI/eodag/commit/dcdca6012736f751418725312da736f61767ec36


v3.9.1 (2025-10-07)
===================

Bug Fixes
---------

* **plugins**: AwsAuth without credentials (`#1865`_, `ab04612`_)

* **providers**: Earth_search S2_MSI_L2A_COG assets href (`#1866`_, `f14ef6b`_)

* **providers**: Fix syntax error (`#1860`_, `d207f27`_)

* **providers**: PolarizationChannels mapping for STAC providers (`#1870`_, `819ecb2`_)

.. _#1860: https://github.com/CS-SI/eodag/pull/1860
.. _#1865: https://github.com/CS-SI/eodag/pull/1865
.. _#1866: https://github.com/CS-SI/eodag/pull/1866
.. _#1870: https://github.com/CS-SI/eodag/pull/1870
.. _819ecb2: https://github.com/CS-SI/eodag/commit/819ecb2127d7728236e32aadb1e605017c98cec6
.. _ab04612: https://github.com/CS-SI/eodag/commit/ab046125d1241adc164e8ffdec430b5d77d8193b
.. _d207f27: https://github.com/CS-SI/eodag/commit/d207f2701b472b8c6c75da5c63f0621736dedd8a
.. _f14ef6b: https://github.com/CS-SI/eodag/commit/f14ef6b1b11428f68bc1ff47e1b3081819e03d9a


v3.9.0 (2025-09-26)
===================

Features
--------

* **core**: Assets title normalized to key name (`#1826`_, `3662954`_)

* **providers**: Add CMIP6_CLIMATE_PROJECTIONS product type on cop_cds (`#1827`_, `308e0a9`_)

* **providers**: Available product types update for creodias, cop_dataspace and wekeo_main
  (`#1817`_, `04b0b55`_)

* **providers**: Send query and filter parameters as is for STAC providers (`#1828`_, `3b04096`_)

Bug Fixes
---------

* **core**: Update pattern of data roles in GenericDriver (`#1815`_, `c75351d`_)

* **providers**: CLMS_CORINE metadata mapping for wekeo (`#1846`_, `55b1ffe`_)

* **providers**: Harmonize orbitDirection properties (`#1836`_, `b428d61`_, `#1830`_, `57fecd0`_)

* **providers**: Harmonize polarizationChannels property (`#1831`_, `b85ef0f`_)

* **providers**: PlatformSerialIdentifier mapping for creodias/cop_dataspace (`#1848`_, `f890fbf`_)

* **providers**: S2_MSI_L2A_COG moved to earth_search (`#1841`_, `786c663`_)

Chores
------

* **cli,docs**: Deprecate STAC REST API server (`#1837`_, `083989e`_)

Documentation
-------------

* Documentation overhaul (`#1823`_, `df67693`_)

* Add tutorial for CCI data through fedeo_ceda (`#1832`_, `01b130a`_)

Refactoring
-----------

* **core**: Move dates utils functions to eodag.utils.dates (`#1844`_, `d2cd928`_)

* **core**: Use zipstream-ng instead of stream-zip (`#1805`_, `182cdc0`_)

* **plugins**: Dedt_lumi not-available data error message (`#1770`_, `bf8cbe1`_)

* **plugins**: Deprecate oauth plugin (`#1821`_, `1bdf8a9`_)

* **plugins**: Get_rio_env to AwsAuth (`#1838`_, `0ae4c17`_)

* **plugins**: Move aws authentication methods to AwsAuth plugin (`#1769`_, `1c072f8`_)

* **plugins**: Rename PostJsonSearchWithStacQueryables to WekeoSearch (`#1842`_, `4bfbd6d`_)

* **product-types**: S1C and S2C as available platformSerialIdentifier (`#1850`_, `7c532f4`_)

* **providers**: Use s3 alternate assets in usgs_satapi_aws (`#1851`_, `27b1ab2`_)

Testing
-------

* Add more tests to improve coverage (`#1791`_, `f7519f8`_)

.. _#1769: https://github.com/CS-SI/eodag/pull/1769
.. _#1770: https://github.com/CS-SI/eodag/pull/1770
.. _#1791: https://github.com/CS-SI/eodag/pull/1791
.. _#1805: https://github.com/CS-SI/eodag/pull/1805
.. _#1815: https://github.com/CS-SI/eodag/pull/1815
.. _#1817: https://github.com/CS-SI/eodag/pull/1817
.. _#1821: https://github.com/CS-SI/eodag/pull/1821
.. _#1823: https://github.com/CS-SI/eodag/pull/1823
.. _#1826: https://github.com/CS-SI/eodag/pull/1826
.. _#1827: https://github.com/CS-SI/eodag/pull/1827
.. _#1828: https://github.com/CS-SI/eodag/pull/1828
.. _#1830: https://github.com/CS-SI/eodag/pull/1830
.. _#1831: https://github.com/CS-SI/eodag/pull/1831
.. _#1832: https://github.com/CS-SI/eodag/pull/1832
.. _#1836: https://github.com/CS-SI/eodag/pull/1836
.. _#1837: https://github.com/CS-SI/eodag/pull/1837
.. _#1838: https://github.com/CS-SI/eodag/pull/1838
.. _#1841: https://github.com/CS-SI/eodag/pull/1841
.. _#1842: https://github.com/CS-SI/eodag/pull/1842
.. _#1844: https://github.com/CS-SI/eodag/pull/1844
.. _#1846: https://github.com/CS-SI/eodag/pull/1846
.. _#1848: https://github.com/CS-SI/eodag/pull/1848
.. _#1850: https://github.com/CS-SI/eodag/pull/1850
.. _#1851: https://github.com/CS-SI/eodag/pull/1851
.. _01b130a: https://github.com/CS-SI/eodag/commit/01b130a02a9c16fc3c76ee180bf56d1356380f82
.. _04b0b55: https://github.com/CS-SI/eodag/commit/04b0b5536b370a92843886ebf5135fac37172c18
.. _083989e: https://github.com/CS-SI/eodag/commit/083989e0d1be8878fa1da2c984c6025bc4a564f0
.. _0ae4c17: https://github.com/CS-SI/eodag/commit/0ae4c170fee95cfb2263c4f1b90a3219d502e819
.. _182cdc0: https://github.com/CS-SI/eodag/commit/182cdc0eb82e7e4ca9e073b12edf6c3e51952d39
.. _1bdf8a9: https://github.com/CS-SI/eodag/commit/1bdf8a9544717533f6ea85c7fc86f27b226a8f0f
.. _1c072f8: https://github.com/CS-SI/eodag/commit/1c072f8f857f24e08642c1cb6ddaff51fe26e52d
.. _27b1ab2: https://github.com/CS-SI/eodag/commit/27b1ab2174e9855323db26975ab347699f5d60cd
.. _308e0a9: https://github.com/CS-SI/eodag/commit/308e0a9884d4b2e3435922c89a23cc0aab1edab9
.. _3662954: https://github.com/CS-SI/eodag/commit/3662954cf31dd91dc79d740686e6557c9cbf7954
.. _3b04096: https://github.com/CS-SI/eodag/commit/3b04096ac6255f89c8eb8bb363a2b38ece1b02af
.. _4bfbd6d: https://github.com/CS-SI/eodag/commit/4bfbd6dfc11a08744935f8fdd4e3d9c321252d26
.. _55b1ffe: https://github.com/CS-SI/eodag/commit/55b1ffeae8b2ef03e5ecac35838675f9328cde90
.. _57fecd0: https://github.com/CS-SI/eodag/commit/57fecd07d32830ad12be3fb8074d5124c5797dc5
.. _786c663: https://github.com/CS-SI/eodag/commit/786c663414f42297e7ceeace2646446872160941
.. _7c532f4: https://github.com/CS-SI/eodag/commit/7c532f47fb3b17b4a39d379301134ac75f55253d
.. _b428d61: https://github.com/CS-SI/eodag/commit/b428d61405e2a24a59756016bade3788841c89dd
.. _b85ef0f: https://github.com/CS-SI/eodag/commit/b85ef0f360e805a61c2a7e9826a3cd7df4183315
.. _bf8cbe1: https://github.com/CS-SI/eodag/commit/bf8cbe1bd1ade032a1a7abdc17f3785a11fca5d9
.. _c75351d: https://github.com/CS-SI/eodag/commit/c75351d9b74ffa1cab3746a04637eb0de1a9f642
.. _d2cd928: https://github.com/CS-SI/eodag/commit/d2cd928e9e887e88db639e3ebb02d4e006c0f653
.. _df67693: https://github.com/CS-SI/eodag/commit/df67693099f72cbaf42e008f8b5b9c5af062e573
.. _f7519f8: https://github.com/CS-SI/eodag/commit/f7519f847af0253046d1329dead9d5a12b527923
.. _f890fbf: https://github.com/CS-SI/eodag/commit/f890fbfe85c514e5f6794ff7db875bfbf5798b98


v3.8.1 (2025-09-02)
===================

Bug Fixes
---------

* **core**: Guess_product_type using alias (`#1800`_, `99e6ab8`_)

* **plugins**: Filter using matching_url in SASAuth (`#1802`_, `c4e649c`_)

* **providers**: Instrument format for STAC providers (`#1803`_, `e1a56fd`_)

* **providers**: Ssl verify for fedeo_ceda (`#1801`_, `45b891a`_)

.. _#1800: https://github.com/CS-SI/eodag/pull/1800
.. _#1801: https://github.com/CS-SI/eodag/pull/1801
.. _#1802: https://github.com/CS-SI/eodag/pull/1802
.. _#1803: https://github.com/CS-SI/eodag/pull/1803
.. _45b891a: https://github.com/CS-SI/eodag/commit/45b891a6a527e0143eb23cfa1a9576cd74a56758
.. _99e6ab8: https://github.com/CS-SI/eodag/commit/99e6ab8fda3847bd8478bc8cc40688923ed13b49
.. _c4e649c: https://github.com/CS-SI/eodag/commit/c4e649cdadda539be517797d2668638c19b486c8
.. _e1a56fd: https://github.com/CS-SI/eodag/commit/e1a56fd0670d0aa4ee27cd5cc8a67b5fbea20be9


v3.8.0 (2025-08-27)
===================

Features
--------

* **providers**: New provider fedeo_ceda (`#1778`_, `4d9f091`_)

Bug Fixes
---------

* **providers**: Product types discovered properties format (`#1783`_, `7824f6a`_)

* **providers**: Remove deprecated product type (S2_MSI_L2AP) (`#1764`_, `7b1fb89`_)

* **providers**: Restore ssl verify for geodes (`#1780`_, `8b771f8`_)

* **server**: Remove duplicate host (`#1794`_, `fa22145`_)

Chores
------

* Deprecate unused code (`#1788`_, `2658e69`_)

Documentation
-------------

* Aws_eos logo added (`#1773`_, `af6d959`_)

Refactoring
-----------

* **core**: Whoosh removal (`#1741`_, `31f3c8a`_)

.. _#1741: https://github.com/CS-SI/eodag/pull/1741
.. _#1764: https://github.com/CS-SI/eodag/pull/1764
.. _#1773: https://github.com/CS-SI/eodag/pull/1773
.. _#1778: https://github.com/CS-SI/eodag/pull/1778
.. _#1780: https://github.com/CS-SI/eodag/pull/1780
.. _#1783: https://github.com/CS-SI/eodag/pull/1783
.. _#1788: https://github.com/CS-SI/eodag/pull/1788
.. _#1794: https://github.com/CS-SI/eodag/pull/1794
.. _2658e69: https://github.com/CS-SI/eodag/commit/2658e6983f64581f2364647993c4c0e6bc7bc841
.. _31f3c8a: https://github.com/CS-SI/eodag/commit/31f3c8a50b251cc2ad2d567fb6f1eb62937b5d43
.. _4d9f091: https://github.com/CS-SI/eodag/commit/4d9f09110c0fcc745d910b9c02e155aa1952b048
.. _7824f6a: https://github.com/CS-SI/eodag/commit/7824f6a1a3d3aa881532c5904f58acb73ebdca5f
.. _7b1fb89: https://github.com/CS-SI/eodag/commit/7b1fb89208537a360471a218d13b2f9865f282c4
.. _8b771f8: https://github.com/CS-SI/eodag/commit/8b771f801ef19e81297fc9fe273921702797dffc
.. _af6d959: https://github.com/CS-SI/eodag/commit/af6d959fec6fa009677ac429c70bb3004b066671
.. _fa22145: https://github.com/CS-SI/eodag/commit/fa22145056b62c8d399f254a3945e0c718834851


v3.7.0 (2025-07-31)
===================

Features
--------

* **plugins**: New search config for assets mapping (`#1711`_, `1281268`_)

* **providers**: Add 2 new MSG collections to provider ``eumetsat_ds`` (`#1742`_, `801c52c`_)

* **providers**: dedt_lumi search by geometry (`#1710`_, `efccdd0`_)

Bug Fixes
---------

* **core**: Logging issue on entrypoint loading error (`#1728`_, `6f8e6ad`_)

* **plugins**: metadata_mapping_from_product in search config (`#1737`_, `cdfe518`_)

* **providers**: Allow search by id for CLMS_CORINE with wekeo_main (`#1746`_, `bfe5e71`_)

* **providers**: Remove no-more-available theia provider (`#1736`_, `e81013b`_)

* **providers**: Update default version for CAMS_GLOBAL_EMISSIONS (`#1738`_, `81e4b90`_)

* **server**: Empty instruments mapping (`#1763`_, `11f2318`_)

* **utils**: Avoid repeated SSL context creation (`#1758`_, `f93645e`_)

Documentation
-------------

* Updated description, overview and ecosystem (`#1734`_, `ea929e4`_)

Performance Improvements
------------------------

* **plugins**: Optimize AwsDownload streaming (`#1740`_, `48f0e4c`_)

Refactoring
-----------

* Directly import urllib.parse methods (`#1761`_, `e4aca26`_)

.. _#1710: https://github.com/CS-SI/eodag/pull/1710
.. _#1711: https://github.com/CS-SI/eodag/pull/1711
.. _#1728: https://github.com/CS-SI/eodag/pull/1728
.. _#1734: https://github.com/CS-SI/eodag/pull/1734
.. _#1736: https://github.com/CS-SI/eodag/pull/1736
.. _#1737: https://github.com/CS-SI/eodag/pull/1737
.. _#1738: https://github.com/CS-SI/eodag/pull/1738
.. _#1740: https://github.com/CS-SI/eodag/pull/1740
.. _#1742: https://github.com/CS-SI/eodag/pull/1742
.. _#1746: https://github.com/CS-SI/eodag/pull/1746
.. _#1758: https://github.com/CS-SI/eodag/pull/1758
.. _#1761: https://github.com/CS-SI/eodag/pull/1761
.. _#1763: https://github.com/CS-SI/eodag/pull/1763
.. _11f2318: https://github.com/CS-SI/eodag/commit/11f2318a150982504226378110b853ca4aa644ce
.. _1281268: https://github.com/CS-SI/eodag/commit/1281268507c3a7338be9954b403a20d5156bc527
.. _48f0e4c: https://github.com/CS-SI/eodag/commit/48f0e4c8c82e80841b7b64bec60a251661a13d12
.. _6f8e6ad: https://github.com/CS-SI/eodag/commit/6f8e6ad683f786286cfb36e8e22c17cfb2daf125
.. _801c52c: https://github.com/CS-SI/eodag/commit/801c52c38124e6dfff1a5fdedeb0cbd269fc2478
.. _81e4b90: https://github.com/CS-SI/eodag/commit/81e4b903c5474894e87e6dcb9366fdfbb152398b
.. _bfe5e71: https://github.com/CS-SI/eodag/commit/bfe5e712087804d31fe7f057e5efbd1d2863fb36
.. _cdfe518: https://github.com/CS-SI/eodag/commit/cdfe518f2b392b700994f93d2c2d6cafdb46b81d
.. _e4aca26: https://github.com/CS-SI/eodag/commit/e4aca2672b156a6eb338e9e9a8277bc2895aa457
.. _e81013b: https://github.com/CS-SI/eodag/commit/e81013b262342a0621e2018a7d917145faaa2cc7
.. _ea929e4: https://github.com/CS-SI/eodag/commit/ea929e4339e976752bc61d1d305ad36ff1b78172
.. _efccdd0: https://github.com/CS-SI/eodag/commit/efccdd00fbd0880344fe294dba0f4790468fd9bc
.. _f93645e: https://github.com/CS-SI/eodag/commit/f93645ed4f09194d6c7f12a3c65b2ab3a8f9ad5a


v3.6.0 (2025-07-01)
===================

Features
--------

* **cli**: Commands chaining (`#1714`_, `754772b`_)

* **cli**: Download output directory (`#1716`_, `036b86b`_)

* **cli**: Download STAC items from their urls (`#1705`_, `5d598a9`_)

* **core**: Import stac items as SearchResult (`#1703`_, `1d49715`_)

* **providers**: Add new eurostat product types to dedl (`#1662`_, `b7192b1`_)

Bug Fixes
---------

* **core**: Do not download again unextracted products (`#1717`_, `29642e8`_)

* **queryables**: Improve date parameter parsing (`#1702`_, `9563d4b`_)

Documentation
-------------

* Cli and stac support update (`#1707`_, `c50aae1`_)

* Import_stac_items documentation update (`#1709`_, `7a04158`_)

.. _#1662: https://github.com/CS-SI/eodag/pull/1662
.. _#1702: https://github.com/CS-SI/eodag/pull/1702
.. _#1703: https://github.com/CS-SI/eodag/pull/1703
.. _#1705: https://github.com/CS-SI/eodag/pull/1705
.. _#1706: https://github.com/CS-SI/eodag/pull/1706
.. _#1707: https://github.com/CS-SI/eodag/pull/1707
.. _#1709: https://github.com/CS-SI/eodag/pull/1709
.. _#1714: https://github.com/CS-SI/eodag/pull/1714
.. _#1716: https://github.com/CS-SI/eodag/pull/1716
.. _#1717: https://github.com/CS-SI/eodag/pull/1717
.. _036b86b: https://github.com/CS-SI/eodag/commit/036b86bbefeed905c9962a7a4bf7bca8258246fb
.. _1d49715: https://github.com/CS-SI/eodag/commit/1d4971560e9b789dfe96ca09b2fcd5d88cb4e30a
.. _29642e8: https://github.com/CS-SI/eodag/commit/29642e87614b44ec3b544732ef6496ae8bf73087
.. _5d598a9: https://github.com/CS-SI/eodag/commit/5d598a9934d36390e7b6f1ef2d746f9a9030198d
.. _754772b: https://github.com/CS-SI/eodag/commit/754772b9e71700fb752cb632dfb66ef13cd2c743
.. _7a04158: https://github.com/CS-SI/eodag/commit/7a041583695f71811baf56e5616415df60750814
.. _9563d4b: https://github.com/CS-SI/eodag/commit/9563d4bccaea5a87805fff77863d14cb4b422fb7
.. _b7192b1: https://github.com/CS-SI/eodag/commit/b7192b14840d27a3558f4dc5dff0b99ea6c0d833
.. _c50aae1: https://github.com/CS-SI/eodag/commit/c50aae12b344d81f66fc20a9a930b7718e0b12b7
.. _e1db471: https://github.com/CS-SI/eodag/commit/e1db47199d47c4988eaece7628005727dba2985f


v3.5.1 (2025-06-23)
===================

Bug Fixes
---------

* **core**: Enable count with search iterator (`#1700`_, `bbcc7ba`_)

* **plugins**: Lru caching when fetching constraints with ECMWF (`#1698`_, `e23f47e`_)

Refactoring
-----------

* **core**: Register downloader using manager from search to EOProduct (`#1699`_, `fd0c149`_)

.. _#1698: https://github.com/CS-SI/eodag/pull/1698
.. _#1699: https://github.com/CS-SI/eodag/pull/1699
.. _#1700: https://github.com/CS-SI/eodag/pull/1700
.. _bbcc7ba: https://github.com/CS-SI/eodag/commit/bbcc7ba311fcf25a0231203035166276e704ec8e
.. _e23f47e: https://github.com/CS-SI/eodag/commit/e23f47ee97a50c0ba1d573801a17177c88f06eae
.. _fd0c149: https://github.com/CS-SI/eodag/commit/fd0c149277735a3ecdc11588e8ac8e166b591ae8


v3.5.0 (2025-06-20)
===================

Features
--------

* **core**: Add env variable to whitelist providers (`#1672`_, `b93c4c8`_)

* **core**: Add strict product types mode (`#1677`_, `5077fa5`_)

* **plugins**: Auth token expiration margin (`#1665`_, `ef5fc18`_)

* **server**: Added bbox filter support for collections search (`#1671`_, `5717f0d`_)

Bug Fixes
---------

* **core**: Always validate PluginConfig before loading (`#1690`_, `59ac437`_)

* **core**: Skip provider empty conf on init (`#1687`_, `0a4104e`_)

* **plugins**: Raise errors when metadata discovery is not allowed (`#1534`_, `855ffa3`_)

Build System
------------

* Update usgs to 0.3.6 (`#1688`_, `e63cfb1`_)

Continuous Integration
----------------------

* Use personal access token for deploy github action (`#1693`_, `ff777d7`_)

Documentation
-------------

* Dead-links and out-of-date param fix (`#1692`_, `445a20e`_)

.. _#1534: https://github.com/CS-SI/eodag/pull/1534
.. _#1665: https://github.com/CS-SI/eodag/pull/1665
.. _#1671: https://github.com/CS-SI/eodag/pull/1671
.. _#1672: https://github.com/CS-SI/eodag/pull/1672
.. _#1677: https://github.com/CS-SI/eodag/pull/1677
.. _#1687: https://github.com/CS-SI/eodag/pull/1687
.. _#1688: https://github.com/CS-SI/eodag/pull/1688
.. _#1690: https://github.com/CS-SI/eodag/pull/1690
.. _#1692: https://github.com/CS-SI/eodag/pull/1692
.. _#1693: https://github.com/CS-SI/eodag/pull/1693
.. _0a4104e: https://github.com/CS-SI/eodag/commit/0a4104e0518abc70e2133ca98472eea87d673a1c
.. _445a20e: https://github.com/CS-SI/eodag/commit/445a20e060730642e703615c73225c0df3cc84d0
.. _5077fa5: https://github.com/CS-SI/eodag/commit/5077fa591496811fb100c1e6b6a3e452cbdbe2a5
.. _5717f0d: https://github.com/CS-SI/eodag/commit/5717f0deddbf022f2c6d5207ade77de6afb0f9d5
.. _59ac437: https://github.com/CS-SI/eodag/commit/59ac437de01a8996d247b1f8239f332ed5dc5456
.. _855ffa3: https://github.com/CS-SI/eodag/commit/855ffa39fa9b914eb39cc20d6e5c2cbbc1b2097a
.. _b93c4c8: https://github.com/CS-SI/eodag/commit/b93c4c88f323af0eecb0950c90c6862ca9a7c3f4
.. _e63cfb1: https://github.com/CS-SI/eodag/commit/e63cfb19ca64a2ed65f500ae9678e117a2ea4cf8
.. _ef5fc18: https://github.com/CS-SI/eodag/commit/ef5fc188e515759c9227584b25805db75f537833
.. _ff777d7: https://github.com/CS-SI/eodag/commit/ff777d7a1e33f612c5227dba4fecfcec55ff18fc


v3.4.3 (2025-06-12)
===================

Bug Fixes
---------

* **core**: Queryables mismatch when list of possible values contains a single value (`#1666`_,
  `538331d`_)

* **plugins**: GenericAuth missing credentials handle (`#1678`_, `576a2ac`_)

* **plugins**: Openid_connect requests error handling (#1320) (`#1663`_, `9926083`_)

* **plugins**: Order retry (`#1676`_, `3602426`_)

* **providers**: Dedl mapping for CORINE collection (`#1661`_, `4c61b54`_)

* **providers**: Wekeo_main orderable products download (`#1670`_, `d573846`_)

Chores
------

* **deploy**: Remove deprecated common values (`154ea6d`_)

Documentation
-------------

* Configuration environment variables defaults (`#1681`_, `6e8eb6b`_)

* Updated contribution guidelines link in PR template (`#1667`_, `e5cd082`_)

Refactoring
-----------

* Typing fixes following mypy 1.16.0 (`#1673`_, `ece52c0`_)

.. _#1661: https://github.com/CS-SI/eodag/pull/1661
.. _#1663: https://github.com/CS-SI/eodag/pull/1663
.. _#1666: https://github.com/CS-SI/eodag/pull/1666
.. _#1667: https://github.com/CS-SI/eodag/pull/1667
.. _#1670: https://github.com/CS-SI/eodag/pull/1670
.. _#1673: https://github.com/CS-SI/eodag/pull/1673
.. _#1676: https://github.com/CS-SI/eodag/pull/1676
.. _#1678: https://github.com/CS-SI/eodag/pull/1678
.. _#1681: https://github.com/CS-SI/eodag/pull/1681
.. _154ea6d: https://github.com/CS-SI/eodag/commit/154ea6d035572e64c3a434bb41c095c9b4cc76b2
.. _3602426: https://github.com/CS-SI/eodag/commit/360242653ddc2a5c8587b37b3d91800459f4c243
.. _4c61b54: https://github.com/CS-SI/eodag/commit/4c61b540ee46a8ae70932d64e9d373653763eb16
.. _538331d: https://github.com/CS-SI/eodag/commit/538331d30085a814307173913ff831ca5a3397af
.. _576a2ac: https://github.com/CS-SI/eodag/commit/576a2ac95044d10367e91e5ef843fb33a921f5f5
.. _6e8eb6b: https://github.com/CS-SI/eodag/commit/6e8eb6b94eaad6294fea45d764a0e7c18a4e6823
.. _9926083: https://github.com/CS-SI/eodag/commit/99260837837c3b5f2eeac8b95dc2b2feae7a0390
.. _d573846: https://github.com/CS-SI/eodag/commit/d5738465930e08b24d562af3b7bc040464ff970a
.. _e5cd082: https://github.com/CS-SI/eodag/commit/e5cd082aa81eedb62cd48b7974362c99a6899d9c
.. _ece52c0: https://github.com/CS-SI/eodag/commit/ece52c07685e5df21cfda0b6ddc6a7416194406c


v3.4.2 (2025-05-15)
===================

Bug Fixes
---------

* **core**: Remove quotes around arrays in query param (`#1657`_, `b717e45`_)

* **plugins**: Adapt queryables additional_properties to providers config (`#1646`_, `cc6ecc9`_)

* **plugins**: Add alias to properties in cop_marine and EcmwfSearch plugins (`#1649`_, `ae93d5a`_)

* **plugins**: Ecmwfsearch orderable products search (`#1656`_, `a399a5b`_)

Continuous Integration
----------------------

* Automatic deployment (`#1655`_, `4fbdf8b`_)

.. _#1646: https://github.com/CS-SI/eodag/pull/1646
.. _#1649: https://github.com/CS-SI/eodag/pull/1649
.. _#1655: https://github.com/CS-SI/eodag/pull/1655
.. _#1656: https://github.com/CS-SI/eodag/pull/1656
.. _#1657: https://github.com/CS-SI/eodag/pull/1657
.. _4fbdf8b: https://github.com/CS-SI/eodag/commit/4fbdf8ba4d2cece05bede65e18438ecdc8029a69
.. _a399a5b: https://github.com/CS-SI/eodag/commit/a399a5b1d5457cdfcab355f8e2b4c440982ba65f
.. _ae93d5a: https://github.com/CS-SI/eodag/commit/ae93d5a6c58476dad2461d9dde663aa31356dff9
.. _b717e45: https://github.com/CS-SI/eodag/commit/b717e456fb23e59e9dfb6a99b5e30b697be73232
.. _cc6ecc9: https://github.com/CS-SI/eodag/commit/cc6ecc9979bfee420ff75cd919c3f90ae73689bb


v3.4.1 (2025-05-12)
===================

Features
--------

* **plugins**: Add queryables to cop_marine (`#1638`_, `bcc793e`_)

Bug Fixes
---------

* **plugins**: Missing datetime properties in ECMWFSearch result (`#1648`_, `9ac8d6a`_)

* **plugins**: Staticstacsearch text opener (`#1643`_, `71a51f1`_)

Documentation
-------------

* Fixed binder tutos links (`#1651`_, `5ec4421`_)

Testing
-------

* Update click>=8.2.0 exit status code (`#1650`_, `51a5f36`_)

.. _#1643: https://github.com/CS-SI/eodag/pull/1643
.. _#1648: https://github.com/CS-SI/eodag/pull/1648
.. _#1650: https://github.com/CS-SI/eodag/pull/1650
.. _#1651: https://github.com/CS-SI/eodag/pull/1651
.. _51a5f36: https://github.com/CS-SI/eodag/commit/51a5f3667b2cc0b706a7278494ee4e8bf1260210
.. _5ec4421: https://github.com/CS-SI/eodag/commit/5ec4421cf3c653e35005e4489a09cb2f22e44a9f
.. _71a51f1: https://github.com/CS-SI/eodag/commit/71a51f16ea370f542af3142fee25ec90c2a75ae3
.. _9ac8d6a: https://github.com/CS-SI/eodag/commit/9ac8d6a3f06ad1112c6dd3aeccb2f63eaa49c3c0


v3.4.0 (2025-04-30)
===================

Bug Fixes
---------

* **plugins**: Stac providers datetime queryables handling (`#1625`_, `9417fd9`_)

* **providers**: cop_ewds metadata mapping (`#1629`_, `30b5554`_)

Refactoring
-----------

* **core**: Use importlib.metadata instead of the deprecated pkg_resources (`#1631`_, `3675690`_, thanks `@avalentino <https://github.com/avalentino>`_)

.. _#1625: https://github.com/CS-SI/eodag/pull/1625
.. _#1629: https://github.com/CS-SI/eodag/pull/1629
.. _#1631: https://github.com/CS-SI/eodag/pull/1631
.. _#1638: https://github.com/CS-SI/eodag/pull/1638
.. _30b5554: https://github.com/CS-SI/eodag/commit/30b5554d96c58a0aca53849bd38db80902823bdf
.. _3675690: https://github.com/CS-SI/eodag/commit/3675690e04813de6b9402f0028277c091d0e51b0
.. _9417fd9: https://github.com/CS-SI/eodag/commit/9417fd90049ccfb8ee30f6eef7e497da2c1bea60
.. _bcc793e: https://github.com/CS-SI/eodag/commit/bcc793e83ae6c7fec3e282046e4516510e9015fb


v3.3.2 (2025-04-24)
===================

Bug Fixes
---------

* **providers**: Creodias and cop_dataspace products title mapping (`#1635`_, `850cb50`_)

Continuous Integration
----------------------

* Fixed changelog generation (`#1630`_, `3bd7a5c`_)

* Token usage for coverage report publishing (`#1633`_, `6a7e0d4`_)

* Update changelog generation (`#1627`_, `20e0ef7`_)

Refactoring
-----------

* **core**: Authentication for get_quicklook (`#1608`_, `40915e0`_)

.. _#1608: https://github.com/CS-SI/eodag/pull/1608
.. _#1627: https://github.com/CS-SI/eodag/pull/1627
.. _#1630: https://github.com/CS-SI/eodag/pull/1630
.. _#1633: https://github.com/CS-SI/eodag/pull/1633
.. _#1635: https://github.com/CS-SI/eodag/pull/1635
.. _20e0ef7: https://github.com/CS-SI/eodag/commit/20e0ef7d066b278ad2f068e1f65998c5549fdaf0
.. _3bd7a5c: https://github.com/CS-SI/eodag/commit/3bd7a5c486f28c104964d7ca11c222a5a4d9132f
.. _40915e0: https://github.com/CS-SI/eodag/commit/40915e031b4b5db2eda508fb71e5058d2a256bff
.. _6a7e0d4: https://github.com/CS-SI/eodag/commit/6a7e0d43883d862b06269dee4bff940b5112e018
.. _850cb50: https://github.com/CS-SI/eodag/commit/850cb5010058887277e19e59b2b7b3311fddd2a4


v3.3.1 (2025-04-17)
===================

Bug Fixes
---------

* **core**: Missing queryables from metadata-mapping (`#1614`_, `9789c0c`_)

* **core**: Provider queryables metadata (`#1613`_, `f1b066a`_)

* **core**: Reset errors between SearchResult instances (`#1607`_, `48b0779`_)

* **plugins**: Send client_id/client_secret with refresh_token in TokenAuth (`#1597`_, `9b626a9`_, thanks
  `@jgaucher-cs <https://github.com/jgaucher-cs>`_)

.. _#1597: https://github.com/CS-SI/eodag/pull/1597
.. _#1607: https://github.com/CS-SI/eodag/pull/1607
.. _#1613: https://github.com/CS-SI/eodag/pull/1613
.. _#1614: https://github.com/CS-SI/eodag/pull/1614
.. _48b0779: https://github.com/CS-SI/eodag/commit/48b07797b3a17c26e33f6f8ee2f51488a0829162
.. _9789c0c: https://github.com/CS-SI/eodag/commit/9789c0c4a52aa180422e1f0a0c2b8d86c373a0ee
.. _9b626a9: https://github.com/CS-SI/eodag/commit/9b626a91c7563d505632c830a98d18993ec95199
.. _f1b066a: https://github.com/CS-SI/eodag/commit/f1b066a8feffef3d1c20147776128793177fcfeb


v3.3.0 (2025-04-10)
===================


Features
--------

* **plugins**: :class:`~eodag.plugins.search.build_search_result.ECMWFSearch` search-by-id (`#1580`_, `f296c52`_)

Bug Fixes
---------

* **core**: Ensure datetime format compliance with STAC specification (`#1573`_, `7e10e3a`_)

* **plugins**: Add datetime for ecmwf search (`#1572`_, `b785e7c`_)

* **plugins**: Check expiration time in token auth (`#1590`_, `15dbcb1`_)

* **providers**: ``geodes`` datetime search (`#1592`_, `87ade04`_)

* **providers**: Rename ``EO:CLMS:DAT:CORINE`` to ``EO:EEA:DAT:CORINE`` (`#1576`_, `2d3f6da`_)

Continuous Integration
----------------------

* Automatic changelog update (`#1601`_, `0625802`_)

Testing
-------

* Fixed test for ecmwf dates (`#1588`_, `b6ca196`_)

.. _#1572: https://github.com/CS-SI/eodag/pull/1572
.. _#1573: https://github.com/CS-SI/eodag/pull/1573
.. _#1576: https://github.com/CS-SI/eodag/pull/1576
.. _#1580: https://github.com/CS-SI/eodag/pull/1580
.. _#1588: https://github.com/CS-SI/eodag/pull/1588
.. _#1590: https://github.com/CS-SI/eodag/pull/1590
.. _#1592: https://github.com/CS-SI/eodag/pull/1592
.. _#1599: https://github.com/CS-SI/eodag/pull/1599
.. _#1601: https://github.com/CS-SI/eodag/pull/1601
.. _#1603: https://github.com/CS-SI/eodag/pull/1603
.. _0625802: https://github.com/CS-SI/eodag/commit/0625802e62f5be02560f6b015c65d0643e7cb720
.. _15dbcb1: https://github.com/CS-SI/eodag/commit/15dbcb17b14becdce57087fdba5b60adeb4a7551
.. _2d3f6da: https://github.com/CS-SI/eodag/commit/2d3f6dac273cb70f55dfa9eb3c898266a4c93552
.. _548fded: https://github.com/CS-SI/eodag/commit/548fdedc7a30d488302a685c4c8361ba29c2068f
.. _6af7ce4: https://github.com/CS-SI/eodag/commit/6af7ce499d00c32af3754ce30ebcb8fc392638a9
.. _7e10e3a: https://github.com/CS-SI/eodag/commit/7e10e3aeb27220fd023f1cb00198ed2304ea3486
.. _87ade04: https://github.com/CS-SI/eodag/commit/87ade04922356eb78cf1798a8fb81bcea8057595
.. _b6ca196: https://github.com/CS-SI/eodag/commit/b6ca1968d60d6123e818f1eec06fc1fa386e465a
.. _b785e7c: https://github.com/CS-SI/eodag/commit/b785e7c15c8dc60efbe0f38ac4d6487d8917b1aa
.. _f296c52: https://github.com/CS-SI/eodag/commit/f296c526a803607e23c477a9da679b5f27e142dc


v3.2.0 (2025-04-01)
===================

Core features and fixes
-----------------------

* Fixes download of assets having keys with special characters (:pull:`1585`)

Providers and product types updates
-----------------------------------

* ``geodes`` API update (:pull:`1581`)
* Sanitize ``eumetsat_ds`` products title (:pull:`1582`)
* Updated default values for some ECMWF collections (:pull:`1575`)

Plugins new features and fixes
------------------------------

* Do not guess assets keys from their URL when inappropriate (:pull:`1584`)

Miscellaneous
-------------

* Various minor fixes and improvements (:pull:`1570`)(:pull:`1571`)
* External product types reference updates (:pull:`1567`)

v3.1.0 (2025-03-19)
===================

|:loudspeaker:| Major changes since last stable (`v3.0.1 <changelog.rst#v3-0-1-2024-11-06>`_)
---------------------------------------------------------------------------------------------

Core features and fixes
^^^^^^^^^^^^^^^^^^^^^^^

* [v3.1.0b2] Assets keys uniformization using drivers (:pull:`1488`)
* [v3.1.0b1] Updated `queryables <https://eodag.readthedocs.io/en/latest/notebooks/api_user_guide/4_queryables.html>`_
  mechanism and ecmwf-like plugins (:pull:`1397`)(:pull:`1427`)(:pull:`1462`)
* **[v3.1.0]** Customizable providers configuration file through ``EODAG_PRODUCT_TYPES_CFG_FILE`` environment
  variable (:pull:`1559`)
* [v3.1.0b1] Order and download polling times update (:pull:`1440`)

Providers and product types updates
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

* **[v3.1.0]** Removed ``onda`` provider (:pull:`1564`)
* [v3.1.0b2] default search timeout to 20s (:pull:`1505`)

Plugins new features and fixes
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

* **[v3.1.0]** :class:`~eodag.plugins.search.build_search_result.ECMWFSearch`: simplified configuration (:pull:`1433`),
  fixed queryables issues (:pull:`1509`), mapped geometry metadata (:pull:`1555`)
* [v3.1.0b1] Removed default :class:`~eodag.plugins.download.http.HTTPDownload` zip extension (:pull:`1400`)
* [v3.1.0b1] Order and poll without downloading (:pull:`1437`)

Remaining changes since `v3.1.0b2 <changelog.rst#v3-1-0b2-2025-02-03>`_
-----------------------------------------------------------------------

Core features and fixes
^^^^^^^^^^^^^^^^^^^^^^^

* Keep queryables `required` attribute even with default values (:pull:`1521`)

Providers and product types updates
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

* ``geodes``: recognize auth errors during download (:pull:`1562`), typo in ``geodes_s3`` user conf template
  (:pull:`1536`)
* ``wekeo_main`` metadata mapping update (:pull:`1549`) and COP-DEM product types update (:pull:`1516`)
* ``eumetsat_ds``: new MTG product types (:pull:`1513`), metadata mapping fix (:pull:`1502`), remove duplicate product
  types (:pull:`1514`)
* Add product types to ``dedl`` provider (:pull:`1515`)

Plugins new features and fixes
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

* :class:`~eodag.plugins.download.aws.AwsDownload`: zip partial download (:pull:`1561`), `InvalidRequest` handle
  (:pull:`1532`)
* Already authenticated user fix on openid authentication plugins (:pull:`1524`)
* Fixes missing file error on ``usgs`` authentication during attempts (:pull:`1550`)

Miscellaneous
^^^^^^^^^^^^^

* **[build]** remove dependencies max versions (:pull:`1519`)
* **[docs]** ``eodag-cube`` `Python API documentation
  <https://eodag.readthedocs.io/en/latest/notebooks/api_user_guide/8_post_process.html#Data-access-with-eodag-cube>`_
  (:pull:`1511`), ``usgs`` registration update (:pull:`1551`)
* Various minor fixes and improvements (:pull:`1502`)(:pull:`1540`)(:pull:`1541`)(:pull:`1547`)(:pull:`1552`)
  (:pull:`1566`)(:pull:`1568`)
* External product types reference updates (:pull:`1510`)(:pull:`1525`)(:pull:`1539`)(:pull:`1548`)(:pull:`1553`)
  (:pull:`1557`)(:pull:`1565`)

v3.1.0b2 (2025-02-03)
=====================

Core features and fixes
-----------------------

* Assets keys uniformization using drivers (:pull:`1488`)
* ``ssl_verify`` setting for ``get_quicklook`` (:pull:`1490`, thanks `@tromain <https://github.com/tromain>`_)
* Queryables merged by provider priority (:pull:`1431`)

Providers and product types updates
-----------------------------------

* ``geodes_s3`` as new provider (:pull:`1506`)
* default search timeout to 20s (:pull:`1505`)
* ``geodes`` ``relativeOrbitNumber`` property (:pull:`1499`) and numerical queryables fix (:pull:`1507`)

Miscellaneous
-------------

* **[docs]** Updated tutorials using ``eodag-cube`` (:pull:`1436`) and minor fixes (:pull:`1498`)(:pull:`1500`)
* **[style]** Typing update for generics (:pull:`1486`)
* Various minor fixes and improvements (:pull:`1471`)(:pull:`1472`)(:pull:`1473`)(:pull:`1475`)(:pull:`1477`)
  (:pull:`1479`)(:pull:`1480`)(:pull:`1483`)(:pull:`1492`)(:pull:`1503`)(:pull:`1504`)
* External product types reference updates (:pull:`1460`)(:pull:`1478`)(:pull:`1484`)(:pull:`1487`)(:pull:`1493`)
  (:pull:`1494`)

v3.1.0b1 (2025-01-13)
=====================

Core features and fixes
-----------------------

* Updated `queryables <https://eodag.readthedocs.io/en/latest/notebooks/api_user_guide/4_queryables.html>`_ mechanism
  and ecmwf-like plugins (:pull:`1397`)(:pull:`1427`)(:pull:`1462`)
* Order and download polling times update (:pull:`1440`)
* Do not retry downloading skipped products during download_all (:pull:`1465`)
* Renamed record files that were using previous mechanism (:pull:`1396`, thanks `@gasparakos\
  <https://github.com/gasparakos>`_)
* New ``to_lower()`` and ``to_upper()`` `parameters mapping\
  <https://eodag.readthedocs.io/en/latest/params_mapping.html#formatters>`_ methods (:pull:`1410`, thanks
  `@jgaucher-cs <https://github.com/jgaucher-cs>`_)

Providers and product types updates
-----------------------------------

* ``geodes`` updated ``id`` (:pull:`1441`) and ``tileIdentifier`` parameters (:pull:`1457`), and metadata mapping fix
  (:pull:`1468`)
* New MTG product types for ``eumetsat_ds`` (:pull:`1455`)
* ``FIRE_HISTORICAL`` on ``wekeo_ecmwf`` (:pull:`1392`)
* Various product types metadata-mapping and default values updates: for ``cop_ads`` and ``wekeo_ecmwf`` (:pull:`1389`),
  GLOFAS and EFAS product types (:pull:`1467`), ``EEA_DAILY_VI`` on ``wekeo_main`` (:pull:`1464`)

Plugins new features and fixes
------------------------------

* Removed default :class:`~eodag.plugins.download.http.HTTPDownload` zip extension (:pull:`1400`)
* Order and poll without downloading (:pull:`1437`)
* :class:`~eodag.plugins.authentication.token.TokenAuth` distinct headers for token retrieve and authentication
  (:pull:`1451`, thanks `@jgaucher-cs <https://github.com/jgaucher-cs>`_)
* Compare only offset-aware datetimes on openid authentication plugins (:pull:`1418`)
* Fixed ``creodias_s3`` search and download when no asset is available (:pull:`1425`)

Server mode
-----------

* Dedicated liveness endpoint added (:pull:`1353`)
* Processing level parsing fix in external STAC collections (:pull:`1429`)

Miscellaneous
-------------
* **[docs]** `Queryables <https://eodag.readthedocs.io/en/latest/notebooks/api_user_guide/4_queryables.html>`_
  documentation in a dedicated section (:pull:`1447`)
* Various minor fixes and improvements (:pull:`1390`)(:pull:`1403`)(:pull:`1411`)(:pull:`1415`)(:pull:`1419`)
  (:pull:`1428`)(:pull:`1430`)(:pull:`1434`)(:pull:`1445`)(:pull:`1448`)(:pull:`1458`)(:pull:`1466`)
* External product types reference updates (:pull:`1387`)(:pull:`1391`)(:pull:`1401`)(:pull:`1404`)(:pull:`1406`)
  (:pull:`1408`)(:pull:`1416`)(:pull:`1424`)(:pull:`1453`)(:pull:`1459`)

v3.0.1 (2024-11-06)
===================

Providers and product types updates
-----------------------------------

* ``geodes`` as new provider (:pull:`1357`)(:pull:`1363`)
* ``cop_ewds`` as new provider (:pull:`1331`)
* Removed ``astraea_eod`` provider (:pull:`1383`)
* Fixed ``S2_MSI_L1C`` search-by-id for ``earth_search`` (:pull:`1053`)
* MSG product types added (:pull:`1348`)
* Fixed order for some ``dedl`` product-types (:pull:`1358`)

Plugins new features and fixes
------------------------------

* Authenticate only when needed in :class:`~eodag.plugins.download.http.HTTPDownload` (:pull:`1370`)
* Various fixes for ``cop_marine`` (:pull:`1336`)(:pull:`1364`)
* OpenID token expiration fix and ``oidc_config_url`` usage (:pull:`1346`)
* Concurrent requests for ``wekeo_cmems`` product-types fetch (:pull:`1374`)
* Error is raised when :class:`~eodag.plugins.download.http.HTTPDownload` order fails (:pull:`1338`)

Miscellaneous
-------------
* **[build]** Add ``python3.13`` and drop ``python3.8`` support (:pull:`1344`)
* **[docs]** `Plugins <https://eodag.readthedocs.io/en/latest/plugins.html>`_ and `utils\
  <https://eodag.readthedocs.io/en/latest/api_reference/utils.html>`_ documention update (:pull:`1297`)
* **[docs]**  `conda optional dependencies\
  <https://eodag.readthedocs.io/en/latest/getting_started_guide/install.html#conda>`_  handling (:pull:`1343`)
* **[docs]**  Fixed ``auxdata`` reference in tutorials (:pull:`1372`, thanks `@emmanuel-ferdman\
  <https://github.com/emmanuel-ferdman>`_)
* **[ci]** Tests speedup using ``uv`` and ``tox-uv`` (:pull:`1347`)
* **[ci]** ``wekeo`` product types included in external product types reference (:pull:`1377`)
* Various minor fixes and improvements (:pull:`1298`)(:pull:`1335`)(:pull:`1340`)(:pull:`1341`)(:pull:`1351`)
  (:pull:`1367`)(:pull:`1365`)(:pull:`1368`)(:pull:`1379`)
* External product types reference updates (:pull:`1342`)(:pull:`1356`)(:pull:`1359`)(:pull:`1360`)(:pull:`1362`)
  (:pull:`1366`)(:pull:`1369`)(:pull:`1373`)(:pull:`1375`)(:pull:`1378`)(:pull:`1381`)(:pull:`1384`)

v3.0.0 (2024-10-10)
===================

|:warning:| Breaking changes since last stable (`v2.12.1 <changelog.rst#v2-12-1-2024-03-05>`_)
----------------------------------------------------------------------------------------------

* [v3.0.0b1] `search() <https://eodag.readthedocs.io/en/latest/notebooks/api_user_guide/3_search.html#search()>`_ method
  now returns only a :class:`~eodag.api.search_result.SearchResult` instead of a 2 values tuple (:pull:`1200`). It can
  optionally store the estimated total number of products in ``SearchResult.number_matched`` if the method is called
  with ``count=True`` (``False`` by  default).
* [v3.0.0b1] Packaging refactoring and new `optional dependencies
  <https://eodag.readthedocs.io/en/latest/getting_started_guide/install.html#optional-dependencies>`_ (:pull:`1108`)
  (:pull:`1219`). EODAG default installs with a minimal set of dependencies.
  New sets of extra requirements are: ``eodag[all]``, ``eodag[all-providers]``, ``eodag[ecmwf]``, ``eodag[usgs]``,
  ``eodag[csw]``, ``eodag[server]``. Previous existing sets of extra requirements are also kept:
  ``eodag[notebook]``, ``eodag[tutorials]``, ``eodag[dev]``, ``eodag[docs]``.
* [v3.0.0b3] :meth:`~eodag.api.core.EODataAccessGateway.download` / :class:`~eodag.types.download_args.DownloadConf`
  parameters ``outputs_prefix`` and ``outputs_extension`` renamed to ``output_dir`` and ``output_extension``
  (:pull:`1279`)

|:loudspeaker:| Major changes since last stable (`v2.12.1 <changelog.rst#v2-12-1-2024-03-05>`_)
-----------------------------------------------------------------------------------------------

Core features and fixes
^^^^^^^^^^^^^^^^^^^^^^^

* **[v3.0.0]** Sharable and multiple authentication plugins per provider (:pull:`1292`)(:pull:`1329`)(:pull:`1332`)
* [v3.0.0b3] New :meth:`~eodag.api.core.EODataAccessGateway.add_provider` method (:pull:`1260`)
* [v3.0.0b2] New :class:`~eodag.api.search_result.SearchResult` HTML representation for notebooks (:pull:`1243`)
* [v3.0.0b1] Search results sort feature (:pull:`943`)
* [v3.0.0b1] Providers groups (:pull:`1071`)
* [v3.0.0b1] Configurable download timeout (:pull:`1124`)

Providers and product types updates
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

* **[v3.0.0]** Updated ``cop_ads`` and ``cop_cds`` to new cds api (:pull:`1284`)
* **[v3.0.0]** ``wekeo`` split into ``wekeo_main`` and ``wekeo_ecmwf`` providers (:pull:`1214`)
* [v3.0.0b1] `dedl <https://hda.data.destination-earth.eu/ui>`_ as new provider (:pull:`750`)
* [v3.0.0b1] `dedt_lumi <https://polytope.lumi.apps.dte.destination-earth.eu/openapi>`_ as new provider (:pull:`1119`)
  (:pull:`1126`), with authentication using destine credentials (:pull:`1127`)
* [v3.0.0b1] `cop_marine <https://marine.copernicus.eu/>`_ as new provider (:pull:`1131`)(:pull:`1224`)
* [v3.0.0b1] `eumetsat_ds <https://data.eumetsat.int/>`_ as new provider (:pull:`1060`), including `METOP` product types
  (:pull:`1143`)(:pull:`1189`)
* [v3.0.0b1] `OData` API usage for ``creodias`` & ``cop_dataspace`` (:pull:`1149`)

Plugins new features and fixes
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

* [v3.0.0b1] Standardized download output tree (:pull:`746`)
* [v3.0.0b1] ``flatten_top_dirs`` download plugins option set to true by default (:pull:`1220`)
* [v3.0.0b1] ``base_uri`` download plugins setting is not systematically mandatory any more (:pull:`1230`)
* [v3.0.0b1] Allow no auth for :class:`~eodag.plugins.download.http.HTTPDownload` download requests (:pull:`1196`)

Server mode
^^^^^^^^^^^

* [v3.0.0b1] Server-mode rework and cql2 support (:pull:`966`)
* [v3.0.0b1] Offline products order handling (:pull:`918`)
* **[v3.0.0]** Browsable catalogs removed (:pull:`1306`)

Miscellaneous
^^^^^^^^^^^^^

* **[v3.0.0b1 to v3.0.0][style]** type hints fixes and ``mypy`` in ``tox`` (:pull:`1052`)(:pull:`1253`)(:pull:`1269`)
  (:pull:`1326`)
* **[v3.0.0][docs]** Developer documentation update (:pull:`1327`)

Remaining changes since `v3.0.0b3 <changelog.rst#v3-0-0b3-2024-08-01>`_
-----------------------------------------------------------------------

Core features and fixes
^^^^^^^^^^^^^^^^^^^^^^^

* Improve search and authentication errors format (:pull:`1237`)

Providers and product types updates
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

* Handle ``cop_marine`` in-situ historical data (:pull:`1301`)
* Fixes for ``wekeo``: ``GRIDDED_GLACIERS_MASS_CHANGE`` order link (:pull:`1258`), yaml issue in provider config
  (:pull:`1315`)
* Fixes for ``wekeo_ecmwf``: ``hydrological_year`` usage (:pull:`1313`), fixed default dates (:pull:`1288`)

Plugins new features and fixes
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

* Raise an error if no data available on :class:`~eodag.plugins.download.aws.AwsDownload` (:pull:`1257`)

Server mode
^^^^^^^^^^^

* Fixed *queryables* issues and parameters prefixes (:pull:`1318`)
* Send ``search_stac_items()`` in its own threadpool (:pull:`1323`)
* Fixed STAC collections metadata (:pull:`1278`)
* Updated logs format (:pull:`1238`)

Miscellaneous
^^^^^^^^^^^^^

* **[ci]** ``mypy`` in linting github action (:pull:`1326`), actions updates (:pull:`1310`)(:pull:`1314`)
* Various minor fixes and improvements (:pull:`1256`)(:pull:`1263`)(:pull:`1276`)(:pull:`1289`)(:pull:`1294`)
  (:pull:`1295`)(:pull:`1296`)(:pull:`1300`)(:pull:`1303`)(:pull:`1304`)(:pull:`1308`)(:pull:`1333`)
* External product types reference updates (:pull:`1290`)(:pull:`1316`)(:pull:`1322`)(:pull:`1334`)

v3.0.0b3 (2024-08-01)
=====================

|:warning:| Breaking changes
----------------------------

* :meth:`~eodag.api.core.EODataAccessGateway.download` / :class:`~eodag.types.download_args.DownloadConf` parameters
  ``outputs_prefix`` and ``outputs_extension`` renamed to ``output_dir`` and ``output_extension`` (:pull:`1279`)

Core features and fixes
-----------------------

* New :meth:`~eodag.api.core.EODataAccessGateway.add_provider` method (:pull:`1260`)
* Handle integers as ``locations`` shapefile attributes (:pull:`1280`)
* Renames some parameters and methods to snake_case (:pull:`1271`)
* Sorted discovered product types (:pull:`1250`)

Providers and product types updates
-----------------------------------

* Fixes ``usgs`` search by id (:pull:`1262`)
* Adds ``S1_SAR_GRD_COG`` and new odata query parameters for ``cop_dataspace`` (:pull:`1277`, thanks
  `@ninsbl <https://github.com/ninsbl>`_)
* Adds ``GRIDDED_GLACIERS_MASS_CHANGE`` on provider ``cop_cds`` (:pull:`1255`)
* Removes ``cacheable`` parameter for ``wekeo`` order requests (:pull:`1239`)

Plugins new features and fixes
------------------------------

* ``aws_session_token`` support in :class:`~eodag.plugins.authentication.aws_auth.AwsAuth` (:pull:`1267`)
* :class:`~eodag.plugins.download.http.HTTPDownload` asset ``HEAD`` check and ``ssl_verify`` (:pull:`1266`)
* Product types discovery disabled by default on :class:`~eodag.plugins.search.static_stac_search.StaticStacSearch`
  (:pull:`1259`)

Miscellaneous
-------------

* **[style]** type hints fixes and ``mypy`` in ``tox`` (:pull:`1253`)(:pull:`1269`)
* **[docs]** v3 breaking changes (:pull:`1281`), :meth:`~eodag.api.core.EODataAccessGateway.download` kwargs
  (:pull:`1282`), autosummary fixes (:pull:`1264`) and changelog update (:pull:`1254`)
* **[ci]** Github actions updates (:pull:`1249`)
* **[test]** Fixed end-to-end tests (:pull:`1236`)
* External product types reference updates (:pull:`1244`)(:pull:`1246`)(:pull:`1251`)

v3.0.0b2 (2024-06-29)
=====================

Core features and fixes
-----------------------

* New :class:`~eodag.api.search_result.SearchResult` HTML representation for notebooks (:pull:`1243`)

Plugins new features and fixes
------------------------------

* Fixed missing ``products`` configuration in ``Api`` plugin download (:pull:`1241`)
* Fixed ``pagination`` configuration to be not allways mandatory (:pull:`1240`)

Miscellaneous
-------------

* **[docs]** Custom mock search plugin example (:pull:`1242`)
* External product types reference updates (:pull:`1234`)

v3.0.0b1 (2024-06-24)
=====================

|:warning:| Breaking changes
----------------------------

* `search() <https://eodag.readthedocs.io/en/latest/notebooks/api_user_guide/3_search.html#search()>`_ method now
  returns only a :class:`~eodag.api.search_result.SearchResult` instead of a 2 values tuple (:pull:`1200`). It can
  optionally store the estimated total number of products in ``SearchResult.number_matched`` if the method is called
  with ``count=True`` (``False`` by  default).
* Packaging refactoring and new `optional dependencies
  <https://eodag.readthedocs.io/en/latest/getting_started_guide/install.html#optional-dependencies>`_ (:pull:`1108`)
  (:pull:`1219`). EODAG default installs with a minimal set of dependencies.
  New sets of extra requirements are: ``eodag[all]``, ``eodag[all-providers]``, ``eodag[ecmwf]``, ``eodag[usgs]``,
  ``eodag[csw]``, ``eodag[server]``. Previous existing sets of extra requirements are also kept:
  ``eodag[notebook]``, ``eodag[tutorials]``, ``eodag[dev]``, ``eodag[docs]``.

Core features and fixes
-----------------------

* Search results sort feature (:pull:`943`)
* Providers groups (:pull:`1071`)
* Configurable download timeout (:pull:`1124`)
* `Search by id <https://eodag.readthedocs.io/en/stable/notebooks/api_user_guide/3_search.html#id-and-provider>`_ now
  uses :meth:`~eodag.api.core.EODataAccessGateway.search_all` and
  `crunch <https://eodag.readthedocs.io/en/stable/notebooks/api_user_guide/6_crunch.html#Filter-by-property>`_
  (:pull:`1099`).
* Free text search available for all fields when `guessing a product type
  <https://eodag.readthedocs.io/en/stable/notebooks/api_user_guide/6_crunch.html#Filter-by-property>`_ (:pull:`1070`),
  mission dates filtering support (:pull:`1222`)
* Configurable requests ``ssl_verify`` (:pull:`1045`)
* Download record hash independent from provider (:pull:`1023`)
* Fixed and refactored `queryables` (:pull:`1050`)(:pull:`1097`)(:pull:`1102`)(:pull:`1157`), authentication fix
  (:pull:`1194`), support for local constraints files (:pull:`1105`)
* Fixed `metadata mapping` in templates detection (:pull:`1139`), ``format_query_params()`` fixes (:pull:`1145`) and
  refactor (:pull:`1142`). Configurable assets filtering (:pull:`1033`).

Providers and product types updates
-----------------------------------

* `dedl <https://hda.data.destination-earth.eu/ui>`_ as new provider (:pull:`750`)
* `dedt_lumi <https://polytope.lumi.apps.dte.destination-earth.eu/openapi>`_ as new provider (:pull:`1119`)
  (:pull:`1126`), with authentication using destine credentials (:pull:`1127`)
* `cop_marine <https://marine.copernicus.eu/>`_ as new provider (:pull:`1131`)(:pull:`1224`)
* `eumetsat_ds <https://data.eumetsat.int/>`_ as new provider (:pull:`1060`), including `METOP` product types
  (:pull:`1143`)(:pull:`1189`)
* `OData` API usage for ``creodias`` & ``cop_dataspace`` (:pull:`1149`), fixes for empty geometries (:pull:`1186`),
  search datetime intervals (:pull:`1158`), and removed `discover_product_types` (:pull:`1112`)
* ``cop_ads`` and ``cop_cds`` now use :class:`~eodag.plugins.search.build_search_result.BuildSearchResult` and
  :class:`~eodag.plugins.download.http.HTTPDownload` instead of move ``CdsApi`` (:pull:`1029`), `EFAS` dates formatting
  (:pull:`1178`), ``area`` metadata mapping fix (:pull:`1225`)
* ``wekeo`` now uses `hda-broker 2.0` API (:pull:`1034`), lists queryables (:pull:`1104`), has fixed pagination
  (:pull:`1098`) and CLMS search by id (:pull:`1100`)
* Adjusted timeouts (:pull:`1163`)
* Opened time intervals supported for STAC providers (:pull:`1144`)
* New product types (:pull:`1164`)(:pull:`1227`), providers and product types configuration update (:pull:`1212`)

Plugins new features and fixes
------------------------------

* Standardized download output tree (:pull:`746`)
* Refactored search plugins methods to use ``PreparedSearch`` and ``RawSearchResult`` new classes (:pull:`1191`)
* Refresh token for :class:`~eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth` plugin
  (:pull:`1138`), tests (:pull:`1135`), and fix (:pull:`1232`)
* :class:`~eodag.plugins.authentication.header.HTTPHeaderAuth` accepts headers definition in credentials (:pull:`1215`)
* ``flatten_top_dirs`` download plugins option set to true by default (:pull:`1220`)
* ``base_uri`` download plugins setting is not systematically mandatory any more (:pull:`1230`)
* Re-login in :class:`~eodag.plugins.apis.usgs.UsgsApi` plugin on api file error (:pull:`1046`)
* Allow no auth for :class:`~eodag.plugins.download.http.HTTPDownload` download requests (:pull:`1196`)
* Refactorization of ``Api`` base plugin that now inherits from ``Search`` and ``Download`` (:pull:`1051`)
* ``orderLink`` support in `build_search_result.*` plugins (:pull:`1082`), and parsing fix (:pull:`1091`)
* Fixed resume interrupted assets download using :class:`~eodag.plugins.download.http.HTTPDownload` (:pull:`1017`)

Server mode
-----------

* Server-mode rework and cql2 support (:pull:`966`)
* Offline products order handling (:pull:`918`)
* External enhanced product types metadata (:pull:`1008`)(:pull:`1171`)(:pull:`1176`)(:pull:`1180`)(:pull:`1197`)
* Collections search using updated :meth:`~eodag.api.core.EODataAccessGateway.guess_product_type` (:pull:`909`)
* Providers groups (:pull:`1192`), and fixes for listing (:pull:`1187`) and items self links (:pull:`1090`)
* ``HEAD`` requests enabled (:pull:`1120`)
* LRU caching (:pull:`1073`)
* Additional item properties (:pull:`1170`)
* ``order`` and ``storage`` extensions usage (:pull:`1117`)
* ``bbox`` in queryables (:pull:`1185`), fixed some types missing (:pull:`1083`)
* Blacklist configution for assets alternate URLs (:pull:`1213`)
* ``id`` vs ``title`` in item metadata fix (:pull:`1193`)
* Error handling fixes (:pull:`1078`)(:pull:`1103`)(:pull:`1182`)
* Other server-mode fixes  (:pull:`1065`)(:pull:`1087`)(:pull:`1094`)(:pull:`1095`)(:pull:`1096`)(:pull:`1106`)
  (:pull:`1113`)(:pull:`1115`)(:pull:`1156`)(:pull:`1174`)(:pull:`1210`)(:pull:`1221`)(:pull:`1223`)

Miscellaneous
-------------

* **[build]** Updated requirements for ``uvicorn`` (:pull:`1152`), ``shapely`` (:pull:`1155`), ``orjson`` (:pull:`1150`)
  (:pull:`1079`)
* **[build]** Remove ``requests-ftp`` (:pull:`1085`)
* **[style]** type hints related fixes and refactoring (:pull:`1052`)
* **[docs]** sphinx theme updated and removed jquery (:pull:`1054`), newlines between badges fixes (:pull:`1109`), and
  other documentation fixes and updates (:pull:`1057`)(:pull:`1059`)(:pull:`1062`)(:pull:`1063`)(:pull:`1081`)
  (:pull:`1121`)(:pull:`1122`)
* **[ci]** Fetch product types Github action updates (:pull:`1202`)(:pull:`1205`)
* Various minor fixes and improvements (:pull:`1072`)(:pull:`1077`)(:pull:`1101`)(:pull:`1111`)(:pull:`1118`)
  (:pull:`1132`)(:pull:`1141`)(:pull:`1190`)
* External product types reference updates (:pull:`1027`)(:pull:`1028`)(:pull:`1086`)(:pull:`1093`)(:pull:`1107`)
  (:pull:`1110`)(:pull:`1114`)(:pull:`1136`)(:pull:`1137`)(:pull:`1140`)(:pull:`1146`)(:pull:`1151`)(:pull:`1153`)
  (:pull:`1160`)(:pull:`1165`)(:pull:`1203`)(:pull:`1204`)(:pull:`1206`)(:pull:`1207`)(:pull:`1208`)(:pull:`1229`)

v2.12.1 (2024-03-05)
====================

* `CdsApi` queryables fix (:pull:`1048`)

v2.12.0 (2024-02-19)
====================

* Individual product asset download methods (:pull:`932`)
* New environment variable `EODAG_CFG_DIR` available for custom configuration directory (:pull:`927`)
* New `list_queryables <https://eodag.readthedocs.io/en/latest/notebooks/api_user_guide/3_search.html#Queryables>`_
  method, available through python API and server mode, and using product-types constraints if available (:pull:`911`)
  (:pull:`917`)(:pull:`974`)(:pull:`977`)(:pull:`978`)(:pull:`981`)(:pull:`1005`)
* Removes limited RPC server (:pull:`1011`)
* Product types aliases (:pull:`905`)
* New provider `creodias_s3` (:pull:`986`)(:pull:`1002`)
* `earth_search` endpoint updated from v0 to v1 (:pull:`754`)
* `wekeo` endpoint updated to *wekeo2 wekeo-broker API* (:pull:`1010`)
* New product types added for `cop_ads` and `cop_cds` (:pull:`898`)
* Adds missing `tileIdentifier` and `quicklook` for `creodias`, `creodias_s3` and `cop_dataspace` (:pull:`957`)
  (:pull:`1014`)
* HTTP download with `CdsApi` (:pull:`946`)
* Download streaming available for :class:`~eodag.plugins.download.aws.AwsDownload` plugin (:pull:`997`)
* Lists STAC alternate assets in server mode (:pull:`961`)
* `_dc_qs` used in server-mode to store `CdsApi` search criteria (:pull:`958`)(:pull:`1000`)
* New eodag exception :class:`~eodag.utils.exceptions.TimeOutError` (:pull:`982`)
* Cast loaded environment variables type using config type-hints (:pull:`987`)
* Type hints fixes (:pull:`880`)(:pull:`983`)
* Requirements updates (:pull:`1020`)(:pull:`1021`)
* Various server mode fixes (:pull:`891`)(:pull:`895`)(:pull:`947`)(:pull:`992`)(:pull:`1001`)
* Various minor fixes and improvements (:pull:`934`)(:pull:`935`)(:pull:`936`)(:pull:`962`)(:pull:`969`)(:pull:`976`)
  (:pull:`980`)(:pull:`988`)(:pull:`991`)(:pull:`996`)(:pull:`1003`)(:pull:`1009`)(:pull:`1013`)(:pull:`1016`)
  (:pull:`1019`)(:pull:`1022`)(:pull:`1024`)(:pull:`1025`)

v2.11.0 (2023-11-20)
====================

* Fallback mechanism for search (:pull:`753`)(:pull:`807`)
* `creodias` and `cop_dataspace` configuration update (from `OData` to `OpenSearch`) (:pull:`866`)(:pull:`883`)
  (:pull:`894`)(:pull:`915`)(:pull:`929`)
* Removes `mundi` provider (:pull:`890`)
* Copernicus DEM product types available through creodias (:pull:`882`)
* `wekeo` driver update and new product types (:pull:`798`)(:pull:`840`)(:pull:`856`)(:pull:`902`)
* Allows `provider` search parameter to directly search on it (:pull:`790`)
* Refresh token usage in `KeycloakOIDCPasswordAuth` (`creodias` and `cop_dataspace`) (:pull:`921`)
* Per-provider search timeout (:pull:`841`)
* New `EODAG_PROVIDERS_CFG_FILE` environment variable for custom provider configuration setting (:pull:`836`)
* Many server-mode updates and fixes: `queryables` endpoints (:pull:`795`), built-in Swagger doc update (:pull:`846`),
  exceptions handling (:pull:`794`)(:pull:`806`)(:pull:`812`)(:pull:`829`),
  provider setting (:pull:`808`) and returned information (:pull:`884`)(:pull:`879`), multithreaded requests (:pull:`843`),
  opened time intervals fixes (:pull:`837`), search-by-ids fix (:pull:`822`), intersects parameter fixes (:pull:`796`)
  (:pull:`797`)
* Adds support for Python 3.12 (:pull:`892`) and removes support for Python 3.7 (:pull:`903`)
* Fixes plugin manager rebuild (solves preferred provider issues) (:pull:`919`)
* Reformatted logs (:pull:`842`)(:pull:`885`)
* Adds static type information (:pull:`863`)
* Various minor fixes and improvements (:pull:`759`)(:pull:`788`)(:pull:`791`)(:pull:`793`)(:pull:`802`)(:pull:`804`)
  (:pull:`805`)(:pull:`813`)(:pull:`818`)(:pull:`819`)(:pull:`821`)(:pull:`824`)(:pull:`825`)(:pull:`828`)(:pull:`830`)
  (:pull:`832`)(:pull:`835`)(:pull:`838`)(:pull:`844`)(:pull:`867`)(:pull:`868`)(:pull:`872`)(:pull:`877`)(:pull:`878`)
  (:pull:`881`)(:pull:`893`)(:pull:`899`)(:pull:`913`)(:pull:`920`)(:pull:`925`)(:pull:`926`)

v2.11.0b1 (2023-07-28)
======================

* `wekeo <https://www.wekeo.eu>`_ as new provider (:pull:`772`)
* Server-mode Flask to FastAPI (:pull:`701`)
* Server-mode download streaming (:pull:`742`)
* Updated creodias authentication mechanism to Creodias-new (:pull:`763`)
* Helm Chart (:pull:`739`)
* Server-mode search by (multiples) id(s) (:pull:`776`)
* Fixed server-mode parallel requests (:pull:`741`)
* Keep origin assets in the stac server response (:pull:`681`)
* Enable single-link download for STAC providers (:pull:`757`)
* Fixes missing provider in STAC download link (:pull:`774`)
* Better documentation for `guess_product_type()\
  <https://eodag.readthedocs.io/en/latest/notebooks/api_user_guide/3_search.html#Guess-a-collection>`_ (:pull:`756`)
* Fixed issue with docker image user directory (:pull:`764`)
* Various minor fixes and improvements (:pull:`720`)(:pull:`717`)(:pull:`722`)(:pull:`723`)(:pull:`724`)(:pull:`727`)
  (:pull:`729`)(:pull:`731`)(:pull:`737`)(:pull:`738`)(:pull:`743`)(:pull:`744`)(:pull:`745`)(:pull:`749`)(:pull:`751`)
  (:pull:`762`)(:pull:`771`)(:pull:`775`)(:pull:`777`)

v2.10.0 (2023-04-18)
====================

* `hydroweb_next` (`hydroweb.next <https://hydroweb.next.theia-land.fr>`_), thematic hub for hydrology data access,
  as new provider (:pull:`711`)
* Search by tile standardized using ``tileIdentifier`` new query parameter and metadata (:pull:`713`)
* Server mode STAC API version updated to `1.0.0-rc.3` (:pull:`697`)
* Better catalogs title and description in server mode (:pull:`710`)
* Server mode advanced tests (:pull:`708`), and fixes for catalogs dates filtering (:pull:`706`), catalogs cloud-cover
  filtering (:pull:`705`), missing `sensorType` error for discovered product types (:pull:`699`), broken links through
  STAC search endpoint (:pull:`698`)
* Added links to `eodag-server <https://hub.docker.com/r/csspace/eodag-server>`_ image on Dockerhub (:pull:`715`)
* EODAG server installation update in docker image (:pull:`700`) and sigterm fix (:pull:`702`)
* STAC browser docker image update (:pull:`704`)
* Various minor fixes and improvements (:pull:`693`)(:pull:`694`)(:pull:`695`)(:pull:`696`)(:pull:`703`)(:pull:`707`)
  (:pull:`712`)(:pull:`714`)

v2.9.2 (2023-03-31)
===================

* `planetary_computer`, `Microsoft Planetary Computer <https://planetarycomputer.microsoft.com/>`_  as new provider
  (:pull:`659`)
* Fetch product types optimization (:pull:`683`)
* Fixes external product types update for unknown provider (:pull:`682`)
* Default dates and refactor for `CdsApi` and :class:`~eodag.plugins.apis.ecmwf.EcmwfApi` (:pull:`672`)(:pull:`678`)(:pull:`679`)
* `peps` `storageStatus` update (:pull:`677`)
* Customized and faster `deepcopy` (:pull:`664`)
* Various minor fixes and improvements (:pull:`665`)(:pull:`666`)(:pull:`667`)(:pull:`668`)(:pull:`669`)(:pull:`670`)
  (:pull:`675`)(:pull:`688`)(:pull:`690`)(:pull:`691`)

v2.9.1 (2023-02-27)
===================

* ``cop_dataspace``, `Copernicus Data Space <https://dataspace.copernicus.eu>`_  as new provider (:pull:`658`)
* EODAG specific `User-Agent` appended to requests headers (:pull:`656`)
* ``Sentinel-5P`` and other product types updates for ``creodias``, ``mundi`` and ``onda`` (:pull:`657`)
* Handle missing geometries through new ``defaultGeometry`` :class:`~eodag.api.product._product.EOProduct` property
  (:pull:`653`)
* ``mundi`` `GeoRSS` geometries handling (:pull:`654`)
* Fixes search errors handling (:pull:`660`)
* Various minor fixes and improvements (:pull:`649`)(:pull:`652`)

v2.9.0 (2023-02-16)
===================

* Optimizes search time mixing count and search requests when possible (:pull:`632`)
* Optimizes search time with rewritten ``JSONPath.parse`` usage now based on a
  `common_metadata_mapping_path` (:pull:`626`)
* ``creodias`` API update, from resto to OData (:pull:`623`)(:pull:`639`)
* Optimizes and updates ``onda`` search (:pull:`616`)(:pull:`636`)
* Fixes OFFLINE products order mechanism for ``mundi`` provider (:pull:`645`)
* Download progress bar adjustable refresh time (:pull:`643`)
* Simplify ``OData`` metadata mapping using pre-mapping (:pull:`622`)
* Fixes download error for single-asset products on STAC providers (:pull:`634`)
* Tests execution optimized (:pull:`631`)
* Various minor fixes and improvements (:pull:`612`)(:pull:`619`)(:pull:`620`)(:pull:`621`)(:pull:`624`)(:pull:`625`)
  (:pull:`629`)(:pull:`630`)(:pull:`635`)(:pull:`638`)(:pull:`640`)(:pull:`641`)(:pull:`642`)(:pull:`644`)(:pull:`646`)
  (:pull:`647`)

v2.8.0 (2023-01-17)
===================

* `meteoblue <https://content.meteoblue.com/en/business-solutions/weather-apis/dataset-api>`_ as new forecast provider,
  in the context of DOMINO-X (:pull:`604`)
* `SARA <https://copernicus.nci.org.au/sara.client>`_ (Sentinel Australasia Regional Access) as new provider
  (:pull:`578`, thanks `@catchSheep <https://github.com/catchSheep>`_)(:pull:`602`)
* Removes unavailable ```sobloo``` provider (:pull:`607`)
* Landsat collection-1 data no more available on `usgs` (:pull:`601`)
* `Product types catalog\
  <https://eodag.readthedocs.io/en/latest/getting_started_guide/collections.html#product-types-information-csv>`_
  more visible in documentation (:pull:`603`)
* Metadata mapping `to_geo_interface()` renamed to `to_geojson()`
  (`d7565a4 <https://github.com/CS-SI/eodag/pull/604/commits/d7565a4984d356aca20310a87c02692cb879427e>`_)
* Added support for `python3.11` (:pull:`552`)
* Improved http asset size discovery in :class:`~eodag.plugins.download.http.HTTPDownload` (:pull:`566`)
* Various minor fixes and improvements (:pull:`572`)(:pull:`574`)(:pull:`576`)(:pull:`579`)(:pull:`580`)(:pull:`582`)
  (:pull:`586`)(:pull:`588`)(:pull:`589`)(:pull:`590`)(:pull:`592`)(:pull:`593`)(:pull:`595`)(:pull:`597`)(:pull:`598`)
  (:pull:`599`)(:pull:`609`)(:pull:`610`)

v2.7.0 (2022-11-29)
===================

* Fetch external product types before searching for an unkown product type (:pull:`559`)
* Handle local assets in :class:`~eodag.plugins.download.http.HTTPDownload` plugin (:pull:`561`)
* Fetch external product types only for given provider if one is specified (:pull:`557`)
* Fixed request error handling during :meth:`~eodag.api.core.EODataAccessGateway.search_all` (:pull:`554`)
* Various minor fixes and improvements (:pull:`555`)(:pull:`558`)(:pull:`562`)

v2.6.2 (2022-11-15)
===================

* Added new methods to get assets filename from header (:pull:`542`)
* All local files URI formats are now supported (:pull:`545`)
* More tests (:pull:`539`)(:pull:`549`)
* Various minor fixes and improvements (:pull:`535`)(:pull:`540`)(:pull:`541`)(:pull:`543`)(:pull:`544`)(:pull:`553`)

v2.6.1 (2022-10-19)
===================

* Swagger UI now needs to be manually run when using python API (:pull:`529`)
* Removed `cloudCover` restriction in product types discovery (:pull:`530`)
* Some `sensorType` values changed in product types settings to align to `OpenSearch extension for Earth Observation\
  <http://docs.opengeospatial.org/is/13-026r9/13-026r9.html>`_ (:pull:`528`)
* Fixed CSS glitch in `online documentation parameters tables\
  <https://eodag.rtfd.io/en/stable/add_provider.html#parameters-mapping>`_ (:pull:`527`)
* Fixed S3 bucket extraction (:pull:`524`)
* Various minor fixes and improvements (:pull:`522`)(:pull:`523`)(:pull:`525`)(:pull:`526`)

v2.6.0 (2022-10-07)
===================

* New `product types automatic discovery\
  <https://eodag.rtfd.io/en/latest/notebooks/api_user_guide/1_providers_products_available.html#Collections-discovery>`_
  (:pull:`480`)(:pull:`467`)(:pull:`470`)(:pull:`471`)(:pull:`472`)(:pull:`473`)(:pull:`481`)(:pull:`486`)(:pull:`493`)
  (:pull:`491`)(:pull:`500`)
* New providers `cop_ads <https://ads.atmosphere.copernicus.eu>`_ and `cop_cds <https://cds.climate.copernicus.eu>`_
  for Copernicus Atmosphere and Climate Data Stores using `CdsApi` plugin, developed in
  the context of DOMINO-X (:pull:`504`)(:pull:`513`)
* :class:`~eodag.plugins.apis.usgs.UsgsApi` plugin fixed and updated (:pull:`489`)(:pull:`508`)
* Cache usage for ``jsonpath.parse()`` (:pull:`502`)
* Refactored download retry mechanism and more tests (:pull:`506`)
* Drop support of Python 3.6 (:pull:`505`)
* Various minor fixes and improvements (:pull:`469`)(:pull:`483`)(:pull:`484`)(:pull:`485`)(:pull:`490`)(:pull:`492`)
  (:pull:`494`)(:pull:`495`)(:pull:`496`)(:pull:`497`)(:pull:`510`)(:pull:`511`)(:pull:`514`)(:pull:`517`)

v2.5.2 (2022-07-05)
===================

* Fixes missing ``productPath`` property for some ``earth_search`` products (:pull:`480`)

v2.5.1 (2022-06-27)
===================

* Fixed broken :class:`~eodag.plugins.download.aws.AwsDownload` configuration for STAC providers (:pull:`475`)
* Set ``setuptools_scm`` max version for python3.6 (:pull:`477`)

v2.5.0 (2022-06-07)
===================

* `ecmwf <https://www.ecmwf.int/>`_ as new provider with new API plugin :class:`~eodag.plugins.apis.ecmwf.EcmwfApi`
  and `tutorial <https://eodag.readthedocs.io/en/latest/notebooks/tutos/tuto_ecmwf.html>`_, developed in the context
  of DOMINO-X (:pull:`452`)
* ``earth_search_gcs`` as new provider to download on
  `Google Cloud Storage public datasets <https://cloud.google.com/storage/docs/public-datasets>`_
  (:pull:`462`, thanks `@robert-werner <https://github.com/robert-werner>`_)
* STAC search on private servers needing authentication for earch (:pull:`443`)
* Do not list providers without credentials needing authentication for search (:pull:`442`)
* New packaging using `pyproject.toml` and `setup.cfg`, following `PEP 517 <https://peps.python.org/pep-0517/>`_
  recommendations and `setuptools build_meta <https://setuptools.pypa.io/en/latest/build_meta.html>`_ (:pull:`435`)
* `setuptools_scm` usage to have intermediate `dev` versions between releases (:pull:`431`)
* New options for :class:`~eodag.plugins.download.aws.AwsDownload` plugin: `requester_pays`, `base_uri`,
  and `ignore_assets` (:pull:`456`, thanks `@robert-werner <https://github.com/robert-werner>`_)
* :meth:`~eodag.api.search_result.SearchResult.filter_online` and additional convert methods added to
  :class:`~eodag.api.search_result.SearchResult` (:pull:`458`)(:pull:`450`)
* :class:`~eodag.plugins.authentication.token.TokenAuth` can now use headers and url formatting (:pull:`447`)
* All available metadata for `onda` provider is now retrieved (:pull:`440`)
* Various minor fixes and improvements (:pull:`430`)(:pull:`433`)(:pull:`434`)(:pull:`436`)(:pull:`438`)(:pull:`444`)
  (:pull:`448`)(:pull:`449`)(:pull:`451`)(:pull:`460`)(:pull:`464`)

v2.4.0 (2022-03-09)
===================

* STAC API POST requests and Query fragment handled in both
  :class:`~eodag.plugins.search.qssearch.StacSearch` client (:pull:`363`)(:pull:`367`) and server mode (:pull:`417`)
* Added ``downloaded_callback`` parameter to :meth:`~eodag.api.core.EODataAccessGateway.download_all` method
  allowing running a callback after each individual download (:pull:`381`)
* ``cloudCover`` parameter disabled for RADAR product types (:pull:`389`)
* Guess ``EOProduct.product_type`` from properties when missing (:pull:`380`)
* Keywords usage in product types configuration and guess mechanism (:pull:`372`)
* Automatic deletion of downloaded product zip after extraction (:pull:`358`)
* Crunchers are now directly attached to :class:`~eodag.api.search_result.SearchResult` (:pull:`359`)
* Import simplified for :class:`~eodag.api.product._product.EOProduct`, :class:`~eodag.api.search_result.SearchResult`,
  and `Crunchers <https://eodag.readthedocs.io/en/stable/plugins_reference/crunch.html>`_ (:pull:`356`)
* Added support for `python3.10` (:pull:`407`)
* Pytest usage instead of nosetest (:pull:`406`) and tests/coverage reports included in PR (:pull:`411`)(:pull:`416`)
* Various minor fixes and improvements (:pull:`355`)(:pull:`361`)(:pull:`366`)(:pull:`357`)(:pull:`371`)(:pull:`373`)
  (:pull:`374`)(:pull:`377`)(:pull:`379`)(:pull:`388`)(:pull:`394`)(:pull:`393`)(:pull:`405`)(:pull:`401`)(:pull:`398`)
  (:pull:`399`)(:pull:`419`)(:pull:`415`)(:pull:`410`)(:pull:`420`)

v2.3.4 (2021-10-08)
===================

* Link to the new eodag Jupyterlab extension: `eodag-labextension <https://github.com/CS-SI/eodag-labextension>`_
  (:pull:`352`)
* STAC client and server update to STAC 1.0.0 (:pull:`347`)
* Fixes :meth:`~eodag.api.product._product.EOProduct.get_quicklook` for onda provider
  (:pull:`344`, thanks `@drnextgis <https://github.com/drnextgis>`_)
* Fixed issue when downloading ``S2_MSI_L2A`` products from ``mundi`` (:pull:`350`)
* Various minor fixes and improvements (:pull:`340`)(:pull:`341`)(:pull:`345`)

v2.3.3 (2021-08-11)
===================

* Fixed issue when searching by id (:pull:`335`)
* Specified minimal `eodag-cube <https://github.com/CS-SI/eodag-cube>`_ version needed (:pull:`338`)
* Various minor fixes and improvements (:pull:`336`)(:pull:`337`)

v2.3.2 (2021-07-29)
===================

* Fixes duplicate logging in :meth:`~eodag.api.core.EODataAccessGateway.search_all` (:pull:`330`)
* Enable additional arguments like `productType` when searching by id (:pull:`329`)
* Prevent EOL auto changes on windows causing docker crashes (:pull:`324`)
* Configurable eodag logging in docker stac-server (:pull:`323`)
* Fixes missing `productType` in product properties when searching by id (:pull:`320`)
* Various minor fixes and improvements (:pull:`319`)(:pull:`321`)

v2.3.1 (2021-07-09)
===================

- Dockerfile update to be compatible with `stac-browser v2.0` (:pull:`314`)
- Adds new notebook extra dependency (:pull:`317`)
- EOProduct drivers definition update (:pull:`316`)

v2.3.0 (2021-06-24)
===================

- Removed Sentinel-3 products not available on peps any more (:pull:`304`, thanks `@tpfd <https://github.com/tpfd>`_)
- Prevent :meth:`~eodag.utils.notebook.NotebookWidgets.display_html` in ipython shell (:pull:`307`)
- Fixed plugins reload after having updated providers settings from user configuration (:pull:`306`)

v2.3.0b1 (2021-06-11)
=====================

- Re-structured and more complete documentation (:pull:`233`, and also :pull:`224`, :pull:`254`, :pull:`282`,
  :pull:`287`, :pull:`301`)
- Homogenized inconsistent paths returned by :meth:`~eodag.api.core.EODataAccessGateway.download` and
  :meth:`~eodag.api.core.EODataAccessGateway.download_all` methods (:pull:`244`)(:pull:`292`)
- Rewritten progress callback mechanism (:pull:`276`)(:pull:`285`)
- Sentinel products SAFE-format build for STAC AWS providers (:pull:`218`)
- New CLI optional `--quicklooks` flag in `eodag download` command (:pull:`279`,
  thanks `@ahuarte47 <https://github.com/ahuarte47>`_)
- New product types for Sentinel non-SAFE products (:pull:`228`)
- Creodias metadata mapping update (:pull:`294`)
- :meth:`~eodag.utils.logging.setup_logging` is now easier to import (:pull:`221`)
- :func:`~eodag.utils.logging.get_logging_verbose` function added (:pull:`283`)
- Documentation on how to request USGS M2M API access (:pull:`269`)
- User friendly parameters mapping documentation (:pull:`299`)
- Auto extract if extract is not set (:pull:`249`)
- Fixed how :meth:`~eodag.api.core.EODataAccessGateway.download_all` updates the passed list of products (:pull:`253`)
- Fixed user config file loading with settings of providers from ext plugin (:pull:`235`,
  thanks `@ahuarte47 <https://github.com/ahuarte47>`_)
- Improved and less strict handling of misconfigured user settings (:pull:`293`)(:pull:`296`)
- ISO 8601 formatted datetimes accepted by all providers (:pull:`257`)
- `GENERIC_PRODUCT_TYPE` not returned any more by :meth:`~eodag.api.core.EODataAccessGateway.list_product_types`
  (:pull:`261`)
- Warning displayed when searching with non preferred provider (:pull:`260`)
- Search kwargs used for guessing a product type not propagated any more (:pull:`248`)
- Deprecate :meth:`~eodag.api.core.EODataAccessGateway.load_stac_items`,
  :class:`~eodag.plugins.search.static_stac_search.StaticStacSearch` search plugin should be used instead (:pull:`225`)
- `ipywidgets` no more needed in :class:`~eodag.utils.notebook.NotebookWidgets` (:pull:`223`)
- Various minor fixes and improvements (:pull:`219`)(:pull:`246`)(:pull:`247`)(:pull:`258`)(:pull:`233`)(:pull:`273`)
  (:pull:`274`)(:pull:`280`)(:pull:`284`)(:pull:`288`)(:pull:`290`)(:pull:`295`)

v2.2.0 (2021-03-26)
===================

- New :meth:`~eodag.api.core.EODataAccessGateway.search_all` and
  :meth:`~eodag.api.core.EODataAccessGateway.search_iter_page` methods to simplify pagination handling (:pull:`190`)
- Docker-compose files for STAC API server with STAC-browser (:pull:`183`,
  thanks `@apparell <https://github.com/apparell>`_)
- Fixed USGS plugin which now uses M2M API (:pull:`209`)
- Windows support added in Continuous Integration (:pull:`192`)
- Fixes issue with automatically load configution from EODAG external plugins, fixes :issue:`184`
- More explicit signature for :meth:`~eodag.utils.logging.setup_logging`, fixes :issue:`197`
- Various minor fixes

v2.1.1 (2021-03-18)
===================

- Continuous Integration performed with GitHub actions
- Providers config automatically loaded from EODAG external plugins, fixes :issue:`172`
- Various minor fixes

v2.1.0 (2021-03-09)
===================

- `earth_search <https://www.element84.com/earth-search>`_ and
  `usgs_satapi_aws <https://landsatlook.usgs.gov/sat-api>`_ as new providers
- Updated :class:`~eodag.plugins.download.http.HTTPDownload` plugin, handling products with multiple assets
- New plugin :class:`~eodag.plugins.authentication.aws_auth.AwsAuth`, enables AWS authentication using no-sign-request,
  profile, ``~/.aws/*``
- New search plugin :class:`~eodag.plugins.search.static_stac_search.StaticStacSearch` and updated
  `STAC client tutorial <https://eodag.readthedocs.io/en/latest/notebooks/tutos/tuto_stac_client.html>`_
- New tutorial for `Copernicus DEM <https://eodag.readthedocs.io/en/latest/notebooks/tutos/tuto_cop_dem.html>`_
- Remove ``unidecode`` dependency
- Start/end dates passed to sobloo are now in UTC, and make it clear that search dates must be in UTC
- Locations must now be passed to :meth:`~eodag.api.core.EODataAccessGateway.search` method as a dictionary
- Metadata mapping update and uniformization, fixes :issue:`154`
- Raise a :class:`ValueError` when a location search doesn't match any record and add a new ``locations``
  parameter to :meth:`~eodag.api.core.EODataAccessGateway.search`.
- Drop support of Python 3.5

v2.0.1 (2021-02-05)
===================

- Fixes issue when rebuilding index on NFS, see :issue:`151`
- Tests can be run in parallel mode, fixes :issue:`103`

v2.0 (2021-01-28)
=================

- Add a new provider dynamically
- Allow to dynamically set download options, fixes :issue:`145` and :issue:`112`
- New tutorials for STAC and search by geometry, fixes :issue:`139`
- New crunches :class:`~eodag.plugins.crunch.filter_date.FilterDate`,
  :class:`~eodag.plugins.crunch.filter_property.FilterProperty` and updated
  :class:`~eodag.plugins.crunch.filter_overlap.FilterOverlap`, fixes :issue:`137`
- Use ``jsonpath-ng`` instead of ``jsonpath-rw`` and ``pyjq``, ``pyshp`` instead of ``fiona``
- Better wrong or missing credentials handling
- Add warning for the total number of results returned by theia
- Support regex query from locations configuration
- sort_by_extent renamed to group_by_extent
- Documentation and tutorials update
- Various minor fixes, code refactorization, and tests update

v2.0b2 (2020-12-18)
===================

- New method :meth:`~eodag.api.core.EODataAccessGateway.deserialize_and_register`, fixes :issue:`140`
- Load static stac catalogs as :class:`~eodag.api.search_result.SearchResult`
- Search on unknown product types using ``GENERIC_PRODUCT_TYPE``
- ``get_data``, drivers and rpc server moved to `eodag-cube <https://github.com/CS-SI/eodag-cube>`_
- Removed fixed dependencies, fixes :issue:`82`
- Use locations conf template by default

v2.0b1 (2020-11-17)
===================

- STAC API compliant REST server
- Common configuration for STAC providers
- astraea_eod as new STAC provider
- Search by geometry / bbox / location name, fixes :issue:`49`
- removed Python 2.7 support

v1.6.0 (2020-08-24)
===================

- Warning: last release including Python 2.7 support

v1.6.0rc2 (2020-08-11)
======================

- Queryable parameters configuration update for peps
- Fixed re-download error after original zip deletion, fixes :issue:`142`
- Fixed python-dateutil version conflict, fixes :issue:`141`
- Default user configuration file usage in CLI mode
- Fixed error when provider returns geometry as bbox with negative coords, fixes :issue:`143`

v1.6.0rc0 (2020-06-18)
======================

- Github set as default version control repository hosting service for source code and issues
- New provider for AWS: aws_eos (S2_MSI_L1C/L2A, S1_SAR_GRD, L8, CBERS-4, MODIS, NAIP), replaces aws_s3_sentinel2_l1c
- Build SAFE products for AWS Sentinel data
- New theia product types for S2, SPOT, VENUS, OSO
- New search plugin for POST requests (PostJsonSearch)
- Metadata auto discovery (for product properties and search parameter), replaces custom parameter
- Search configuration can be tweaked for each provider product type
- Fixed Lansat-8 search for onda, fixes :issue:`135`
- Advanced tutorial notebook, fixes :issue:`130`
- Various minor fixes, code refactorization, and tests update

v1.5.2 (2020-05-06)
===================

- Fix CLI download_all missing plugin configuration, fixes :issue:`134`

v1.5.1 (2020-04-08)
===================

- ``productionStatus`` parameter renamed to ``storageStatus``,
  see `Parameters Mapping documentation <https://eodag.readthedocs.io/en/latest/intro.html#parameters-mapping>`_

v1.5.0 (2020-04-08)
===================

- ``productionStatus`` parameter standardization over providers
- Not-available products download management, using ``wait``/``timeout``
  :meth:`~eodag.api.core.EODataAccessGateway.download`
  optional parameters, fixes :issue:`125`
- More explicit authentication errors messages
- Update search endoint for aws_s3_sentinel2_l1c and add RequestPayer option usage,
  fixes :issue:`131`

v1.4.2 (2020-03-04)
===================

- Skip badly configured providers in user configuration, see :issue:`129`

v1.4.1 (2020-02-25)
===================

- Warning message if an unknow provider is found in user configuration file,
  fixes :issue:`129`

v1.4.0 (2020-02-24)
===================

- Add to query the parameters set in the provider product type definition
- New :class:`~eodag.plugins.download.s3rest.S3RestDownload` plugin for mundi, fixes :issue:`127`
- S3_OLCI_L2LFR support for mundi, see :issue:`124`
- S2_MSI_L2A support for peps, see :issue:`124`
- Theia-landsat provider moved to theia, fixes :issue:`95`
- Fixed onda query quoting issues, fixes :issue:`128`
- Mundi, creodias and onda added to end-to-end tests
- Gdal install instructions and missing auxdata in ship_detection tutorial
- Sobloo and creodias quicklooks fix
- Eodag logo added and other minor changes to documentation

v1.3.6 (2020-01-24)
===================

- USGS plugin corrections, fixes :issue:`73`
- Fixed py27 encodeurl in querystring
- End-to-end tests update, fixes :issue:`119`
- Default eodag conf used in end-to-end tests, fixes :issue:`98`
- Fixed :meth:`~eodag.api.core.EODataAccessGateway.download_all` method :issue:`118`

v1.3.5 (2020-01-07)
===================

- Removed tqdm_notebook warning, fixes :issue:`117`
- Removed traceback from geom intersection warning, fixes :issue:`114`
- Documentation update for provider priorities and parametters mapping
- New test for readme/pypi syntax

v1.3.4 (2019-12-12)
===================

- Use sobloo official api endpoint, fixes :issue:`115`
- New badges in readme and CS logo
- Set owslib version to 0.18.0 (py27 support dropped)

v1.3.3 (2019-10-11)
===================

- Fixes product configuration for theia provider :issue:`113`

v1.3.2 (2019-09-27)
===================

- Fixes pagination configuration for sobloo provider :issue:`111`

v1.3.1 (2019-09-27)
===================

- Added calls graphs in documentation
- Tutorial notebooks fixes :issue:`109`,
  :issue:`110`
- Download unit display fix :issue:`108`
- Fix date format with sobloo provider :issue:`107`

v1.3.0 (2019-09-06)
===================

- Add parameters mapping in documentation
- Add new queryable parameters for sobloo :issue:`105`
- Fix custom search
- Fix sobloo cloudCoverage query :issue:`106`

v1.2.3 (2019-08-26)
===================

- Binder basic tuto Binder badge only

v1.2.2 (2019-08-23)
===================

- Binder basic tuto working

v1.2.1 (2019-08-23)
===================

- Add binder links

v1.2.0 (2019-08-22)
===================

- Add download_all support by plugins
- Fix GeoJSON rounding issue with new geojson lib

v1.1.3 (2019-08-05)
===================

- Tutorial fix

v1.1.2 (2019-08-05)
===================

- Fix dependency version issue (Jinja2)
- Tutorials fixes and enhancements

v1.1.1 (2019-07-26)
===================

- Updates documentation for custom field

v1.1.0 (2019-07-23)
===================

- Adds custom fields for query string search
- Adapts to new download interface for sobloo

v1.0.1 (2019-04-30)
===================

- Fixes :issue:`97`
- Fixes :issue:`96`

v1.0 (2019-04-26)
=================

- Adds product type search functionality
- Extends the list of search parameters with ``instrument``, ``platform``, ``platformSerialIdentifier``,
  ``processingLevel`` and ``sensorType``
- The cli arguments are now fully compliant with opensearch geo(bbox)/time extensions
- Adds functionality to search products by their ID
- Exposes search products by ID functionality on REST interface
- Exposes get quicklook functionality on REST interface
- Fixes a bug occuring when ``outputs_prefix`` config parameter is not set in user config

v0.7.2 (2019-03-26)
===================

- Fixes bug due to the new version of PyYaml
- Updates documentation and tutorial
- Automatically generates a user configuration file in ``~/.config/eodag/eodag.yml``. This path is overridable by the
  ``EODAG_CFG_FILE`` environment variable.


v0.7.1 (2019-03-01)
===================

- Creates a http rest server interface to eodag
- Switches separator of conversion functions in search parameters: the separator switches from "$" to "#"
- In the providers configuration file, an operator can now specify a conversion to be applied to metadata when
  extracting them from provider search response. See the providers.yml file (sobloo provider, specification of
  startTimeFromAscendingNode extraction) for an example usage of this feature
- The RestoSearch plugin is dismissed and merged with its parent to allow better generalization of the
  QueryStringSearch plugin.
- Simplifies the way eodag search for product types on the providers: the partial_support mechanism is removed
- The search interface is modified to return a 2-tuple, the first item being the result and the second the total
  number of items satisfying the request
- The EOProduct properties now excludes all metadata that were either not mapped or not available (mapped in the
  provider metadata_mapping but not present in the provider response). This lowers the size of the number of elements
  needed to be transferred as response to http requests for the embedded http server
- Two new cli args are added: --page and --items to precise which page is to be requested on the provider (default 1)
  and how many results to retrieve (default 20)


v0.7.0 (2018-12-04)
===================

- Creates Creodias, Mundi, Onda and Wekeo drivers
- Every provider configuration parameter is now overridable by the user configuration
- Provider configuration is now overridable by environment variables following the pattern:
  EODAG__<PROVIDER>__<CONFIG_PARAMETER> (special prefix + double underscore between configuration keys + configuration
  parameters uppercase with simple underscores preserved). There is no limit to the how fine the override can go
- New authentication plugins (keycloak with openid)


v0.6.3 (2018-09-24)
===================

- Silences rasterio's NotGeoreferencedWarning warning when sentinel2_l1c driver tries to determine the address of a
  requested band on the disk
- Changes the `DEFAULT_PROJ` constant in `eodag.utils` from a `pyproj.Proj` instance to `rasterio.crs.CRS` instance

v0.6.2 (2018-09-24)
===================

- Updates catalog url for airbus-ds provider
- Removes authentication for airbus-ds provider on catalog search

v0.6.1 (2018-09-19)
===================

- Enhance error message for missing credentials
- Enable EOProduct to remember its remote address for subsequent downloads

v0.6.0 (2018-08-09)
===================

- Add support of a new product type: PLD_BUNDLE provided by theia-landsat
- Create a new authentication plugin to perform headless OpenID connect authorisation
  code flow
- Refactor the class name of the core api (from SatImagesAPI to EODataAccessGateway)
- Set peps platform as the default provider
- Set product archive depth for peps provider to 2 (after extracting a product from peps,
  the product is nested one level inside a top level directory where it was extracted)

v0.5.0 (2018-08-02)
===================

- Make progress bar for download optional and customizable
- Fix bugs in FilterOverlap cruncher

v0.4.0 (2018-07-26)
===================

- Enable quicklook retrieval interface for EOProduct

v0.3.0 (2018-07-23)
===================

- Add docs for tutorials
- Configure project for CI/CD on Bitbucket pipelines


v0.2.0 (2018-07-17)
===================

- Prepare project for release as open source and publication on PyPI
- The get_data functionality now returns an xarray.DataArray instead of numpy.ndarray
- Sentinel 2 L1C product type driver for get_data functionality now supports products
  stored on Amazon S3
- Add tutorials


v0.1.0 (2018-06-20)
===================

- Handle different organisation of files in downloaded zip files
- Add HTTPHeaderAuth authentication plugin
- Map product metadata in providers configuration file through xpath and jsonpath
- Add an interface for sorting multiple SearchResult by geographic extent
- Index Dataset drivers (for the get_data functionality) by eodag product types
- Refactor plugin manager
- Enable SearchResult to provide a list-like interface
- Download is now resilient to download plugins failures
- Update EOProduct API
- Create ArlasSearch search plugin
- Some bug fixes


v0.0.1 (2018-06-15)
===================

- Starting to be stable for internal use
- Basic functionality implemented (search, download, crunch, get_data)
