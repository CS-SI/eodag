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
import json
import os
import tempfile
import unittest

from requests.exceptions import RequestException

from eodag.api.search_result import SearchResult
from eodag.databases.sqlite import SQLiteDatabase
from eodag.utils import MockResponse
from tests import TEST_RESOURCES_PATH
from tests.context import (
    USER_AGENT,
    CodeAuthorizedAuth,
    EODataAccessGateway,
    EOProduct,
    HeaderAuth,
    NoMatchingCollection,
    RequestError,
    USGSError,
    mock,
)

# Mocked OIDC discovery response as expected by pyjwt.
_OIDC_CONFIG = {
    "jwks_uri": "https://example.com/jwks",
    "token_endpoint": "https://example.com/token",
    "authorization_endpoint": "https://example.com/authorize",
    "id_token_signing_alg_values_supported": ["RS256"],
}


class TestCoreSearch(unittest.TestCase):
    def setUp(self):
        super(TestCoreSearch, self).setUp()
        # Mock home and eodag conf directory to tmp dir
        self.tmp_home_dir = tempfile.TemporaryDirectory()
        self.expanduser_mock = mock.patch(
            "os.path.expanduser", return_value=self.tmp_home_dir.name
        )
        self.expanduser_mock.start()
        # Use a fresh in-memory SQLite DB (faster and isolated between tests)
        self.sqlite_mock = mock.patch(
            "eodag.api.core.SQLiteDatabase",
            side_effect=lambda db_path: SQLiteDatabase(":memory:"),
        )
        self.sqlite_mock.start()
        # load fake credentials to prevent providers needing auth for search to be disabled
        config_path = os.path.join(TEST_RESOURCES_PATH, "wrong_credentials_conf.yml")
        self.dag = EODataAccessGateway(user_conf_file_path=config_path)

    def tearDown(self):
        super(TestCoreSearch, self).tearDown()
        self.dag.db.close()
        # stop Mock and remove tmp config dir
        self.expanduser_mock.stop()
        self.sqlite_mock.stop()
        self.tmp_home_dir.cleanup()

    @mock.patch(
        "eodag.plugins.authentication.token.TokenAuth.authenticate", return_value=None
    )
    @mock.patch("eodag.plugins.search.qssearch.PostJsonSearch._request", autospec=True)
    def test_core_search_next_page_wekeo_main(self, mock_request, mock_authenticate):
        """Verify that wekeo requests the next page with the correct offset."""
        page_ids = (["product-1", "product-2"], ["product-3"])
        mock_request.return_value.json.side_effect = [
            {
                "properties": {"totalResults": 3},
                "features": [
                    {
                        "id": product_id + ".SAFE",
                        "geometry": {"type": "Point", "coordinates": [0, 0]},
                        "properties": {},
                    }
                    for product_id in ids
                ],
            }
            for ids in page_ids
        ]

        first_page = self.dag.search(
            provider="wekeo_main",
            collection="S2_MSI_L1C",
            limit=2,
            validate=False,
            raise_errors=True,
        )
        self.assertEqual(
            [product.properties["id"] for product in first_page], page_ids[0]
        )
        self.assertEqual(
            [
                [product.properties["id"] for product in page]
                for page in first_page.next_page(update=False)
            ],
            [page_ids[1]],
        )
        self.assertEqual(
            [
                (params["startIndex"], params["itemsPerPage"])
                for params in (
                    request.args[1].query_params
                    for request in mock_request.call_args_list
                )
            ],
            [(0, 2), (2, 2)],
        )

    @mock.patch(
        "eodag.plugins.authentication.token.TokenAuth.authenticate", return_value=None
    )
    @mock.patch("eodag.plugins.search.qssearch.PostJsonSearch._request", autospec=True)
    def test_core_search_by_id_wekeo_main_sentinel2(
        self, mock_request, mock_authenticate
    ):
        """Verify that wekeo search-by-id uses the sensing hour for Sentinel-2 L1C and L2A."""
        mock_request.return_value.json.return_value = {
            "properties": {"totalResults": 0},
            "features": [],
        }

        for collection, level in (("S2_MSI_L1C", "L1C"), ("S2_MSI_L2A", "L2A")):
            with self.subTest(collection=collection):
                mock_request.reset_mock()
                self.dag.search(
                    provider="wekeo_main",
                    collection=collection,
                    id=f"S2A_MSI{level}_20250402T175741_N0511_R141_T14ULD_20250403T022035",
                    validate=False,
                    raise_errors=True,
                )

                mock_request.assert_called_once()
                params = mock_request.call_args.args[1].query_params
                self.assertEqual(params["startdate"], "2025-04-02T17%3A00%3A00Z")
                self.assertEqual(params["enddate"], "2025-04-02T17%3A59%3A59Z")

    @mock.patch(
        "eodag.plugins.search.qssearch.requests.Session.get",
        autospec=True,
        side_effect=RequestException,
    )
    @mock.patch(
        "eodag.api.core.EODataAccessGateway.fetch_collections_list", autospec=True
    )
    @mock.patch(
        "eodag.plugins.authentication.qsauth.HttpQueryStringAuth.authenticate",
        autospec=True,
    )
    def test_core_search_errors_qssearch(
        self, mock_authenticate, mock_fetch_collections_list, mock_get
    ):
        # QueryStringSearch / sara
        self.dag.set_preferred_provider("sara")
        self.assertRaises(
            RequestError, self.dag.search, collection="foo", raise_errors=True
        )
        # search iterator
        self.assertRaises(
            RequestError, next, self.dag.search_iter_page(collection="foo")
        )

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.sessions.Session.request",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.requests.Session.post",
        autospec=True,
        side_effect=RequestException,
    )
    @mock.patch(
        "eodag.api.core.EODataAccessGateway.fetch_collections_list", autospec=True
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.QueryStringSearch.query",
        autospec=True,
    )
    def test_core_search_errors_stacsearch(
        self,
        mock_query,
        mock_fetch_collections_list,
        mock_post,
        mock_auth_session_request,
    ):
        mock_query.return_value = ([], 0)
        # StacSearch / earth_search
        self.dag.set_preferred_provider("earth_search")
        self.assertRaises(
            RequestError, self.dag.search, raise_errors=True, validate=False
        )
        # search iterator
        self.assertRaises(RequestError, next, self.dag.search_iter_page(validate=False))

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.sessions.Session.request",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.requests.Session.post",
        autospec=True,
        side_effect=RequestException,
    )
    @mock.patch(
        "eodag.api.core.EODataAccessGateway.fetch_collections_list", autospec=True
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.QueryStringSearch._request",
        autospec=True,
    )
    def test_core_search_errors_postjson(
        self,
        mock_request,
        mock_fetch_collections_list,
        mock_post,
        mock_auth_session_request,
    ):
        mock_request.return_value = MockResponse({"results": []})
        # PostJsonSearch / aws_eos
        self.dag.set_preferred_provider("aws_eos")
        self.assertRaises(
            RequestError, self.dag.search, raise_errors=True, validate=False
        )
        # search iterator
        self.assertRaises(RequestError, next, self.dag.search_iter_page(validate=False))

    @mock.patch(
        "eodag.plugins.authentication.qsauth.HttpQueryStringAuth.authenticate",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.urlopen",
        autospec=True,
        side_effect=RequestException,
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.requests.get",
        autospec=True,
        side_effect=RequestException,
    )
    @mock.patch(
        "eodag.api.core.EODataAccessGateway.fetch_collections_list", autospec=True
    )
    def test_core_search_errors_odata(
        self, mock_fetch_collections_list, mock_get, mock_urlopen, mock_authenticate
    ):
        # ODataV4Search / creodias
        self.dag.set_preferred_provider("creodias")
        self.assertRaises(
            RequestError, self.dag.search, collection="foo", raise_errors=True
        )
        # search iterator
        self.assertRaises(
            RequestError, next, self.dag.search_iter_page(collection="foo")
        )

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.sessions.Session.request",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.apis.usgs.api.scene_search", autospec=True, side_effect=USGSError
    )
    @mock.patch("eodag.plugins.apis.usgs.api.login", autospec=True)
    @mock.patch(
        "eodag.api.core.EODataAccessGateway.fetch_collections_list", autospec=True
    )
    def test_core_search_errors_usgs(
        self,
        mock_fetch_collections_list,
        mock_login,
        mock_scene_search,
        mock_auth_session_request,
    ):
        # UsgsApi / usgs
        self.dag.set_preferred_provider("usgs")
        self.assertRaises(
            NoMatchingCollection, self.dag.search, raise_errors=True, validate=False
        )
        self.assertRaises(
            RequestError,
            self.dag.search,
            raise_errors=True,
            collection="foo",
            validate=False,
        )
        # search iterator
        self.assertRaises(
            RequestError,
            next,
            self.dag.search_iter_page(collection="foo", validate=False),
        )

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.sessions.Session.request",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.QueryStringSearch._request",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.requests.Session.post",
        autospec=True,
        side_effect=RequestException,
    )
    @mock.patch(
        "eodag.plugins.authentication.qsauth.HttpQueryStringAuth.authenticate",
        autospec=True,
    )
    @mock.patch(
        "eodag.api.core.EODataAccessGateway.fetch_collections_list", autospec=True
    )
    def test_core_search_errors_buildpost(
        self,
        mock_fetch_collections_list,
        mock_authenticate,
        mock_post,
        mock_request,
        mock_auth_session_request,
    ):
        mock_request.return_value = MockResponse({"results": []})
        # MeteoblueSearch / meteoblue
        self.dag.set_preferred_provider("meteoblue")
        self.assertRaises(
            RequestError, self.dag.search, raise_errors=True, validate=False
        )
        # search iterator
        self.assertRaises(RequestError, next, self.dag.search_iter_page(validate=False))

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.get",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.authentication.token.TokenAuth.authenticate",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.requests.Request",
        autospec=True,
        side_effect=RequestException,
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.requests.Session.post",
        autospec=True,
        side_effect=RequestException,
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.requests.Session.get",
        autospec=True,
        side_effect=RequestException,
    )
    def test_core_search_fallback_find_nothing(
        self, mock_get, mock_post, mock_request, mock_auth_token, mock_auth_oidc
    ):
        """Core search must loop over providers until finding a non empty result"""
        mock_auth_oidc.return_value.json.return_value = _OIDC_CONFIG
        collection = "S1_SAR_SLC"
        available_providers = self.dag.get_providers(
            collection=collection, enabled=True
        ).names
        self.assertListEqual(
            available_providers,
            [
                "cop_dataspace",  # requests.Request
                "creodias",  # requests.Request
                "dedl",  # requests.get
                "geodes",  # requests.post
                "sara",  # requests.get
                "wekeo_main",  # requests.post
            ],
        )

        search_result = self.dag.search(collection="S1_SAR_SLC", count=True)
        self.assertEqual(len(search_result), 0)
        self.assertEqual(search_result.number_matched, 0)
        self.assertEqual(
            mock_get.call_count + mock_post.call_count + mock_request.call_count,
            len(available_providers),
            "all available enabled providers must have been requested",
        )

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.get",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.authentication.token.TokenAuth.authenticate",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.requests.Request",
        autospec=True,
        side_effect=RequestException,
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.requests.Session.get",
        autospec=True,
        side_effect=RequestException,
    )
    def test_core_search_fallback_raise_errors(
        self, mock_get, mock_request, mock_auth_token, mock_auth_get
    ):
        """Core search fallback mechanism must halt loop on error if raise_errors is set"""
        mock_auth_get.return_value.json.return_value = _OIDC_CONFIG
        collection = "S1_SAR_SLC"
        available_providers = self.dag.get_providers(
            collection=collection, enabled=True
        ).names
        self.assertListEqual(
            available_providers,
            [
                "cop_dataspace",
                "creodias",
                "dedl",
                "geodes",
                "sara",
                "wekeo_main",
            ],
        )

        self.assertRaises(
            RequestError, self.dag.search, collection="S1_SAR_SLC", raise_errors=True
        )
        self.assertEqual(
            mock_get.call_count + mock_request.call_count,
            1,
            "only 1 provider must have been requested",
        )

    @mock.patch(
        "eodag.plugins.search.qssearch.QueryStringSearch.query",
        autospec=True,
    )
    def test_core_search_fallback_find_on_first(self, mock_query):
        """Core search must loop over providers until finding a non empty result"""
        collection = "S1_SAR_SLC"
        available_providers = self.dag.get_providers(
            collection=collection, enabled=True
        ).names
        self.assertListEqual(
            available_providers,
            [
                "cop_dataspace",
                "creodias",
                "dedl",
                "geodes",
                "sara",
                "wekeo_main",
            ],
        )
        mock_query.return_value = SearchResult(
            [EOProduct("cop_dataspace", dict(geometry="POINT (0 0)", id="a"))],
            number_matched=1,
        )

        search_result = self.dag.search(collection="S1_SAR_SLC", count=True)
        self.assertEqual(len(search_result), 1)
        self.assertEqual(search_result.number_matched, 1)
        self.assertEqual(
            mock_query.call_count,
            1,
            f"only 1 provider out of {len(available_providers)} must have been requested",
        )

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.get",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.requests.Session.get",
        autospec=True,
        # fail on providers without dont_quote
        side_effect=RequestException,
    )
    # cop_dataspace and creodias use dont_quote: requests.Request then urllib with HTTPAdapter.build_response
    @mock.patch(
        "eodag.plugins.search.qssearch.requests.adapters.HTTPAdapter.build_response",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.urlopen",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.requests.Request",
        autospec=True,
    )
    def test_core_search_fallback_find_on_second(
        self, mock_request, mock_urlopen, mock_httpadapter, mock_get, mock_auth_get
    ):
        """Core search must loop over providers until finding a non empty result"""
        mock_auth_get.return_value.json.return_value = _OIDC_CONFIG
        collection = "S1_SAR_SLC"
        available_providers = self.dag.get_providers(
            collection=collection, enabled=True
        ).names
        self.assertListEqual(
            available_providers,
            [
                "cop_dataspace",
                "creodias",
                "dedl",
                "geodes",
                "sara",
                "wekeo_main",
            ],
        )

        # creodias comes 2nd by priority
        creodias_resp_search_file = os.path.join(
            TEST_RESOURCES_PATH, "eodag_search_result_creodias.json"
        )
        with open(creodias_resp_search_file, encoding="utf-8") as f:
            creodias_resp_search_file_content = json.load(f)
        creodias_resp_search_results_count = len(
            creodias_resp_search_file_content["value"]
        )

        # cop_dataspace returns empty, creodias returns results
        cop_dataspace_empty_resp = {"@odata.context": "", "value": []}
        mock_httpadapter.return_value.json.side_effect = [
            cop_dataspace_empty_resp,
            creodias_resp_search_file_content,
        ]

        search_result = self.dag.search(collection="S1_SAR_SLC", count=True)
        self.assertEqual(len(search_result), creodias_resp_search_results_count)
        self.assertEqual(
            mock_request.call_count,
            2,
            "there must have been 2 requests",
        )

    @mock.patch(
        "eodag.plugins.search.qssearch.QueryStringSearch.query",
        autospec=True,
    )
    def test_core_search_fallback_find_on_second_empty_results(self, mock_query):
        """Core search must loop over providers until finding a non empty result"""
        collection = "S1_SAR_SLC"
        available_providers = self.dag.get_providers(
            collection=collection, enabled=True
        ).names
        self.assertListEqual(
            available_providers,
            [
                "cop_dataspace",
                "creodias",
                "dedl",
                "geodes",
                "sara",
                "wekeo_main",
            ],
        )
        mock_query.side_effect = [
            SearchResult([], number_matched=0),
            SearchResult(
                [EOProduct("creodias", dict(geometry="POINT (0 0)", id="a"))],
                number_matched=1,
            ),
        ]

        search_result = self.dag.search(collection="S1_SAR_SLC", count=True)
        self.assertEqual(len(search_result), 1)
        self.assertEqual(search_result.number_matched, 1)
        self.assertEqual(
            mock_query.call_count,
            2,
            f"2 provider out of {len(available_providers)} must have been requested",
        )

    @mock.patch(
        "eodag.plugins.search.qssearch.QueryStringSearch.query",
        autospec=True,
    )
    def test_core_search_fallback_given_provider(self, mock_query):
        """Core search must not loop over providers if a provider is specified"""
        collection = "S1_SAR_SLC"
        available_providers = self.dag.get_providers(
            collection=collection, enabled=True
        ).names
        self.assertListEqual(
            available_providers,
            [
                "cop_dataspace",
                "creodias",
                "dedl",
                "geodes",
                "sara",
                "wekeo_main",
            ],
        )

        mock_query.return_value = ([], 0)

        search_result = self.dag.search(
            collection="S1_SAR_SLC", provider="creodias", count=True
        )
        self.assertEqual(len(search_result), 0)
        self.assertEqual(search_result.number_matched, 0)
        self.assertEqual(
            mock_query.call_count,
            1,
            f"only 1 provider out of {len(available_providers)} must have been requested",
        )

    @mock.patch(
        "eodag.plugins.search.qssearch.StacSearch.query",
        autospec=True,
    )
    @mock.patch(
        "eodag.api.core.EODataAccessGateway.fetch_collections_list", autospec=True
    )
    def test_core_search_auths_matching(self, mock_fetch_collections_list, mock_query):
        """Core search must set and use appropriate auth plugins"""

        self.dag.add_provider(
            "foo",
            "https://foo.bar/search",
            auth={
                "type": "GenericAuth",
                "matching_url": "https://foo.bar",
                "credentials": {"username": "a-username", "password": "a-password"},
            },
            search_auth={
                "type": "GenericAuth",
                "matching_conf": {"something": "special"},
                "credentials": {
                    "username": "another-username",
                    "password": "another-password",
                },
            },
            download_auth={
                "type": "GenericAuth",
                "matching_url": "https://somewhere",
                "credentials": {
                    "username": "yet-another-username",
                    "password": "yet-another-password",
                },
            },
        )

        # auth plugin without match configuration
        self.dag.add_provider(
            "provider_without_match_configured",
            "https://foo.bar/baz/search",
            search={"need_auth": True},
            auth={
                "type": "GenericAuth",
                "credentials": {
                    "username": "some-username",
                    "password": "some-password",
                },
            },
        )
        self.dag.search(provider="provider_without_match_configured", validate=False)
        self.assertEqual(mock_query.call_args[0][1].auth.username, "some-username")
        mock_query.reset_mock()

        # search endpoint matching
        self.dag.add_provider(
            "provider_matching_search_api",
            "https://foo.bar/baz/search",
            search={"need_auth": True},
        )
        self.dag.search(provider="provider_matching_search_api", validate=False)
        self.assertEqual(mock_query.call_args[0][1].auth.username, "a-username")
        mock_query.reset_mock()

        # plugin conf matching
        self.dag.add_provider(
            "provider_matching_another_search_api",
            "https://fooooo.bar/search",
            search={"need_auth": True, "something": "special"},
        )
        self.dag.search(provider="provider_matching_another_search_api", validate=False)
        self.assertEqual(mock_query.call_args[0][1].auth.username, "another-username")
        mock_query.reset_mock()

        # download link matching
        self.dag.add_provider(
            "provider_matching_download_link",
            "https://foo.bar/baz/search",
        )
        download_link_product = EOProduct(
            "provider_matching_download_link",
            dict(geometry="POINT (0 0)", id="a"),
        )
        download_link_product.remote_location = "https://somewhere/to/download"
        mock_query.side_effect = [
            SearchResult([download_link_product], 1),
        ]
        results = self.dag.search(
            provider="provider_matching_download_link", validate=False
        )
        self.assertEqual(
            results.data[0].downloader_auth.config.credentials["username"],
            "yet-another-username",
        )
        mock_query.reset_mock()

        # order link matching
        self.dag.add_provider(
            "provider_matching_order_link",
            "https://foo.bar/baz/search",
        )
        offline_product = EOProduct(
            "provider_matching_download_link",
            dict(geometry="POINT (0 0)", id="a"),
        )
        offline_product.assets.update(
            {
                "download_link": {
                    "href": "",
                    "eodag:order_link": "https://somewhere/to/download",
                    "order:status": "orderable",
                }
            }
        )
        mock_query.side_effect = [SearchResult([offline_product], 1)]
        results = self.dag.search(
            provider="provider_matching_download_link", validate=False
        )
        self.assertEqual(
            results.data[0].downloader_auth.config.credentials["username"],
            "yet-another-username",
        )
        mock_query.reset_mock()

        # first asset matching
        self.dag.add_provider(
            "provider_matching_asset",
            "https://foo.bar/baz/search",
        )
        product_with_assets = EOProduct(
            "provider_matching_asset", dict(geometry="POINT (0 0)", id="a")
        )
        product_with_assets.assets.update(
            {"aa": {"href": "https://foo.bar/download/asset"}}
        )
        mock_query.side_effect = [SearchResult([product_with_assets], 1)]
        results = self.dag.search(provider="provider_matching_asset", validate=False)
        self.assertEqual(
            results.data[0].downloader_auth.config.credentials["username"], "a-username"
        )

    @mock.patch("eodag.plugins.authentication.header.HTTPHeaderAuth.authenticate")
    @mock.patch("eodag.plugins.download.http.requests.request", autospec=True)
    def test_core_search_ecwmfsearch_by_id(self, mock_request, mock_auth):
        """search by id should return properties based on status response"""

        product_id = "123456"
        auth = HeaderAuth({"h1": "azer"})
        mock_auth.return_value = auth
        status_response = {
            "processID": "reanalysis-era5-single-levels",
            "type": "process",
            "jobID": "123456",
            "status": "successful",
            "created": "2025-03-18T15:08:57.095337",
            "started": "2025-03-18T15:09:02.073302",
            "finished": "2025-03-18T15:09:02.866406",
            "updated": "2025-03-18T15:09:02.866406",
            "links": [
                {
                    "href": "https://cds.climate.copernicus.eu/api/retrieve/v1/jobs/123456",
                    "rel": "self",
                    "type": "application/json",
                },
                {
                    "href": "https://cds.climate.copernicus.eu/api/retrieve/v1/jobs/123456/results",
                    "rel": "results",
                },
            ],
            "metadata": {
                "request": {
                    "ids": {
                        "day": ["01"],
                        "time": ["09:00"],
                        "year": ["1940"],
                        "month": ["01"],
                        "dataset": "reanalysis-era5-single-levels",
                        "variable": "10m_u_component_of_wind",
                        "data_format": "grib",
                        "collection": "reanalysis",
                        "download_format": "zip",
                    },
                    "labels": {
                        "dataset": "reanalysis-era5-single-levels",
                        "Collection": ["Reanalysis"],
                        "Variable": ["10m u-component of wind"],
                        "Year": ["1940"],
                        "Month": ["January"],
                        "Day": ["01"],
                        "Time": ["09:00"],
                        "Geographical area": ["Whole available region"],
                        "Data format": ["GRIB"],
                        "Download format": ["Zip"],
                    },
                },
                "origin": "api",
            },
        }
        mock_res_status = MockResponse(
            json_data=status_response, status_code=200, headers={}
        )
        results_response = {
            "asset": {
                "value": {
                    "type": "application/zip",
                    "href": "https://test.zip",
                    "file:checksum": "789654",
                    "file:size": 1919376,
                    "file:local_path": "s3://test.zip",
                }
            }
        }
        mock_res_results = MockResponse(
            json_data=results_response, status_code=200, headers={}
        )
        mock_request.side_effect = [mock_res_status, mock_res_results]
        result = self.dag.search(provider="cop_cds", id=product_id)
        mock_request.assert_has_calls(
            [
                mock.call(
                    method="GET",
                    url="https://cds.climate.copernicus.eu/api/retrieve/v1/jobs/123456?request=true",
                    headers=USER_AGENT,
                    auth=auth,
                    timeout=30,
                    allow_redirects=False,
                    json=None,
                ),
                mock.call(
                    method="GET",
                    url="https://cds.climate.copernicus.eu/api/retrieve/v1/jobs/123456/results",
                    headers=USER_AGENT,
                    auth=auth,
                    timeout=30,
                    allow_redirects=False,
                    json=None,
                ),
            ]
        )
        self.assertEqual(1, len(result))
        self.assertEqual("123456", result[0].properties["id"])
        self.assertEqual(
            "REANALYSIS-ERA5-SINGLE-LEVELS_123456", result[0].properties["title"]
        )
        download_link = result[0].assets["download_link"]
        self.assertNotIn("eodag:order_status", download_link)
        self.assertNotIn("_order_status", download_link)
        self.assertEqual("succeeded", download_link["order:status"])
        self.assertIn("eodag:request_params", result[0].properties)
        req_params = result[0].properties["eodag:request_params"]
        for k, v in status_response["metadata"]["request"]["ids"].items():
            self.assertIn(k, req_params)
            self.assertEqual(v, req_params[k])

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.get",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth.authenticate"
    )
    @mock.patch("eodag.plugins.download.http.requests.request", autospec=True)
    def test_core_search_dedtlumi_search_by_id(
        self, mock_request, mock_auth, mock_auth_config_request
    ):
        """search by id should return properties based on status response"""
        mock_auth_config_request.return_value.json.return_value = _OIDC_CONFIG
        product_id = "123-456"
        auth = CodeAuthorizedAuth(token="123", where="header")
        mock_auth.return_value = auth
        status_response = {
            "contentLength": 3136349,
            "contentType": "application/x-grib",
            "location": "https://download-polytope.lumi.apps.dte.destination-earth.eu/default/d20e465e.grib",
        }
        mock_res_status = MockResponse(
            json_data=status_response, status_code=200, headers={}
        )
        mock_request.return_value = mock_res_status
        result = self.dag.search(provider="dedt_lumi", id=product_id)
        mock_request.assert_called_with(
            method="GET",
            url="https://polytope.lumi.apps.dte.destination-earth.eu/api/v1/requests/123-456",
            headers=USER_AGENT,
            auth=auth,
            timeout=5,
            allow_redirects=False,
            json=None,
        )
        self.assertEqual(1, len(result))
        self.assertEqual("123-456", result[0].properties["id"])
        self.assertEqual("DEDT_LUMI_123-456", result[0].properties["title"])

    @mock.patch(
        "eodag.plugins.search.qssearch.requests.Session.post",
        autospec=True,
    )
    @mock.patch(
        "eodag.api.core.EODataAccessGateway.fetch_collections_list", autospec=True
    )
    def test_core_search_geodes(
        self,
        mock_fetch_collections_list,
        mock_post,
    ):
        """Search geodes with mocked response"""
        geodes_resp_search_file = os.path.join(
            TEST_RESOURCES_PATH, "provider_responses", "geodes_search.json"
        )
        with open(geodes_resp_search_file, encoding="utf-8") as f:
            geodes_resp_search_file_content = json.load(f)

        mock_post.return_value = MockResponse(geodes_resp_search_file_content)

        search_result = self.dag.search(
            collection="S2_MSI_L1C", provider="geodes", count=True
        )
        self.assertEqual(len(search_result), 1)
        self.assertEqual(search_result.number_matched, 37273723)

        product = search_result[0]
        self.assertEqual(product.provider, "geodes")
        self.assertEqual(
            product.properties["id"],
            "S2A_MSIL1C_20250402T175741_N0511_R141_T14ULD_20250403T022035",
        )
        self.assertEqual(
            product.properties["title"],
            "S2A_MSIL1C_20250402T175741_N0511_R141_T14ULD_20250403T022035",
        )
        self.assertAlmostEqual(product.properties["eo:cloud_cover"], 67.55, places=2)
        self.assertEqual(
            product.properties["start_datetime"], "2025-04-02T17:57:41.024Z"
        )
        self.assertEqual(product.properties["end_datetime"], "2025-04-02T17:57:41.024Z")
        self.assertEqual(product.properties["sat:relative_orbit"], 141)
        self.assertEqual(product.properties["sat:absolute_orbit"], 51075)
        self.assertEqual(product.properties["sat:orbit_state"], "descending")
        self.assertEqual(product.properties["grid:code"], "MGRS-14ULD")
        self.assertIsNotNone(product.geometry)
        # download link from assets
        self.assertIn("api/download", product.assets["download_link"]["href"])
        # quicklook from assets
        self.assertIn(
            "api/quicklook", product.assets.get("quicklook", {}).get("href", "")
        )
