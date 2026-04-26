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

import base64
import datetime as dt
import hashlib
import pickle
import time
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock
from urllib.parse import urlencode

import boto3
import jwt
import requests
import responses
from concurrent.futures import ThreadPoolExecutor
from mypy_boto3_s3.service_resource import BucketObjectsCollection
from pystac.utils import now_in_utc
from requests import Request, Response, Timeout
from requests.auth import AuthBase
from requests.exceptions import RequestException

from eodag.api.product._product import EOProduct
from eodag.plugins.authentication import sas_auth
from eodag.plugins.authentication.eoiam import _EOIAMSessionAuth
from eodag.plugins.authentication.openid_connect import OIDCAuthorizationCodeFlowAuth
from eodag.utils import MockResponse
from tests.context import (
    HTTP_REQ_TIMEOUT,
    USER_AGENT,
    AuthenticationError,
    CodeAuthorizedAuth,
    HeaderAuth,
    MisconfiguredError,
    OIDCTokenExchangeAuth,
    PluginConfig,
    RequestError,
    TimeOutError,
    build_provider_configs,
    make_plugins_manager,
    raise_if_auth_error,
)


class BaseAuthPluginTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.plugins_manager = make_plugins_manager()
        cls.auth_plugins = {}

    def tearDown(self):
        super().tearDown()
        # remove credentials set during tests
        for provider in self.plugins_manager._db.get_federation_backends():
            self.get_auth_plugin(provider).config.__dict__.pop("credentials", None)

    def get_auth_plugin(self, provider):
        if provider in self.auth_plugins:
            return self.auth_plugins[provider]
        auth_plugin = next(self.plugins_manager.get_auth_plugins(provider))
        self.auth_plugins[provider] = auth_plugin
        return auth_plugin


class TestAuthPluginTokenAuth(BaseAuthPluginTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        providers = build_provider_configs(
            {
                "provider_text_token_simple_url": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "TokenAuth",
                        "auth_uri": "http://foo.bar",
                    },
                },
                "provider_text_token_format_url": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "TokenAuth",
                        "auth_uri": "http://foo.bar?username={username}",
                    },
                },
                "provider_text_token_header": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "TokenAuth",
                        "auth_uri": "http://foo.bar",
                        "headers": {
                            "Content-Type": "application/json;charset=UTF-8",
                            "Accept": "application/json",
                            "foo": "{foo}",
                        },
                    },
                },
                "provider_text_token_retrieve_header": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "TokenAuth",
                        "auth_uri": "http://foo.bar",
                        "headers": {
                            "Content-Type": "application/json;charset=UTF-8",
                            "Accept": "application/json",
                            "foo": "{foo}",
                        },
                        "retrieve_headers": {
                            "Authorization": "Bearer {auth_for_token}",
                        },
                    },
                },
                "provider_json_token_simple_url": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "TokenAuth",
                        "auth_uri": "http://foo.bar",
                        "token_type": "json",
                        "token_key": "token_is_here",
                    },
                },
                "provider_json_token_with_expiration": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "TokenAuth",
                        "auth_uri": "http://foo.bar",
                        "token_type": "json",
                        "token_key": "token_is_here",
                        "token_expiration_key": "token_expiration",
                    },
                },
                "provider_json_token_with_refresh": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "TokenAuth",
                        "auth_uri": "http://foo.bar",
                        "refresh_uri": "http://baz.qux",
                        "token_type": "json",
                        "token_key": "token_is_here",
                        "refresh_token_key": "refresh_token_is_here",
                        "token_expiration_key": "token_expiration",
                    },
                },
                "provider_text_token_req_data": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "TokenAuth",
                        "auth_uri": "http://foo.bar",
                        "req_data": {"grant_type": "client_credentials"},
                    },
                },
                "provider_text_token_get_method": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "TokenAuth",
                        "auth_uri": "http://foo.bar",
                        "request_method": "GET",
                        "auth_tuple": ["username", "password1", "password2"],
                    },
                },
                "provider_text_token_auth_error_code": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "TokenAuth",
                        "auth_uri": "http://foo.bar",
                        "auth_error_code": 401,
                    },
                },
                "provider_text_token_post_credentials_true": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "TokenAuth",
                        "auth_uri": "http://foo.bar?username={username}",
                        "post_credentials": True,
                    },
                },
                "provider_text_token_post_credentials_false": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "TokenAuth",
                        "auth_uri": "http://foo.bar",
                        "post_credentials": False,
                    },
                },
            }
        )

        cls.plugins_manager = make_plugins_manager(providers)

    def test_plugins_auth_tokenauth_validate_credentials_empty(self):
        """TokenAuth.validate_credentials must raise an error on empty credentials"""
        auth_plugin = self.get_auth_plugin("provider_text_token_simple_url")
        self.assertRaises(
            MisconfiguredError,
            auth_plugin.validate_config_credentials,
        )

    def test_plugins_auth_tokenauth_validate_credentials_ok(self):
        """TokenAuth.validate_credentials must be ok on non-empty credentials"""
        auth_plugin = self.get_auth_plugin("provider_text_token_simple_url")

        auth_plugin.config.credentials = {"foo": "bar"}
        auth_plugin.validate_config_credentials()

    def test_plugins_auth_tokenauth_validate_credentials_format_url_missing(self):
        """TokenAuth.validate_credentials must raise an error if cannot format url"""
        auth_plugin = self.get_auth_plugin("provider_text_token_format_url")

        auth_plugin.config.credentials = {"foo": "bar"}
        self.assertRaises(
            MisconfiguredError,
            auth_plugin.validate_config_credentials,
        )

    def test_plugins_auth_tokenauth_validate_credentials_format_url_ok(self):
        """TokenAuth.validate_credentials must be ok if it can format url"""
        auth_plugin = self.get_auth_plugin("provider_text_token_format_url")

        auth_plugin.config.credentials = {"foo": "bar", "username": "john"}
        auth_plugin.validate_config_credentials()

    @mock.patch(
        "eodag.plugins.authentication.token.requests.Session.request", autospec=True
    )
    def test_plugins_auth_tokenauth_authenticate_format_url_ok(self, mock_request):
        """TokenAuth.authenticate must be ok if it can format url"""
        auth_plugin = self.get_auth_plugin("provider_text_token_format_url")

        auth_plugin.config.credentials = {"foo": "bar", "username": "jo{hn"}
        auth_plugin.authenticate()

        # validate_config_credentials should have been called a 2nd time in authenticate
        # to format already parsed auth_uri (would fail as credentials contain a non-escaped '{' character)
        auth_plugin.authenticate()

    @mock.patch(
        "eodag.plugins.authentication.token.requests.Session.request", autospec=True
    )
    def test_plugins_auth_tokenauth_text_token_authenticate(self, mock_requests_post):
        """TokenAuth.authenticate must return a RequestsTokenAuth object using text token"""
        auth_plugin = self.get_auth_plugin("provider_text_token_header")

        auth_plugin.config.credentials = {"foo": "bar", "baz": "qux"}

        # mock token post request response
        mock_requests_post.return_value = mock.Mock()
        mock_requests_post.return_value.text = "this_is_test_token"

        # check if returned auth object is an instance of requests.AuthBase
        auth = auth_plugin.authenticate()
        self.assertTrue(isinstance(auth, AuthBase))

        # token was set in the plugin
        self.assertEqual(auth_plugin.token, "this_is_test_token")

        # check token post request call arguments
        args, kwargs = mock_requests_post.call_args
        self.assertEqual(kwargs["url"], auth_plugin.config.auth_uri)
        self.assertDictEqual(kwargs["data"], {"foo": "bar", "baz": "qux"})
        self.assertNotIn("auth", kwargs)
        self.assertDictEqual(
            kwargs["headers"], dict(auth_plugin.config.headers, **USER_AGENT)
        )

        # check if token is integrated to the request
        req = mock.Mock(headers={})
        auth(req)
        self.assertEqual(req.headers["Authorization"], "Bearer this_is_test_token")
        self.assertEqual(req.headers["foo"], "bar")

    @mock.patch(
        "eodag.plugins.authentication.token.requests.Session.request", autospec=True
    )
    def test_plugins_auth_tokenauth_text_token_retrieve_authenticate(
        self, mock_requests_post
    ):
        """TokenAuth.authenticate must return a RequestsTokenAuth object using text token and a retrieve headers"""
        auth_plugin = self.get_auth_plugin("provider_text_token_retrieve_header")

        auth_plugin.config.credentials = {
            "foo": "bar",
            "baz": "qux",
            "auth_for_token": "a_token",
        }

        # mock token post request response
        mock_requests_post.return_value = mock.Mock()
        mock_requests_post.return_value.text = "this_is_test_token"

        # check if returned auth object is an instance of requests.AuthBase
        auth = auth_plugin.authenticate()
        self.assertTrue(isinstance(auth, AuthBase))

        # check token post request call arguments
        args, kwargs = mock_requests_post.call_args
        self.assertEqual(kwargs["url"], auth_plugin.config.auth_uri)
        self.assertDictEqual(
            kwargs["data"], {"foo": "bar", "baz": "qux", "auth_for_token": "a_token"}
        )
        self.assertNotIn("auth", kwargs)
        self.assertDictEqual(
            kwargs["headers"], dict(auth_plugin.config.retrieve_headers, **USER_AGENT)
        )

        # check if token is integrated to the request
        req = mock.Mock(headers={})
        auth(req)
        self.assertEqual(req.headers["Authorization"], "Bearer this_is_test_token")
        self.assertEqual(req.headers["foo"], "bar")

    @mock.patch(
        "eodag.plugins.authentication.token.requests.Session.request", autospec=True
    )
    def test_plugins_auth_tokenauth_json_token_authenticate(self, mock_requests_post):
        """TokenAuth.authenticate must return a RequestsTokenAuth object using json token"""
        auth_plugin = self.get_auth_plugin("provider_json_token_with_expiration")

        auth_plugin.config.credentials = {"foo": "bar", "baz": "qux"}

        # mock token post request response
        mock_requests_post.return_value = mock.Mock()
        mock_requests_post.return_value.json.return_value = {
            "not_token": "this_is_not_test_token",
            "token_is_here": "this_is_test_token",
            "token_expiration": 1000,
        }

        # check if returned auth object is an instance of requests.AuthBase
        auth = auth_plugin.authenticate()
        self.assertIsInstance(auth, AuthBase)

        # check if token is integrated to the request
        req = mock.Mock(headers={})
        auth(req)
        self.assertEqual(req.headers["Authorization"], "Bearer this_is_test_token")

    @mock.patch(
        "eodag.plugins.authentication.token.requests.Session.request", autospec=True
    )
    def test_plugins_auth_tokenauth_json_token_with_expiration_time(
        self, mock_requests_post
    ):
        """TokenAuth.authenticate must return a RequestsTokenAuth object using json token
        If there is an existing, valid token this token must be used
        """
        auth_plugin = self.get_auth_plugin("provider_json_token_with_expiration")
        auth_plugin.__init__(
            auth_plugin.provider, auth_plugin.config
        )  # ensure that variables are reset

        auth_plugin.config.credentials = {"foo": "bar", "baz": "qux"}

        # mock token post request response
        mock_requests_post.return_value = mock.Mock()
        mock_requests_post.return_value.json.return_value = {
            "not_token": "this_is_not_test_token",
            "token_is_here": "this_is_test_token",
            "token_expiration": 1000,
        }

        # check if returned auth object is an instance of requests.AuthBase
        auth = auth_plugin.authenticate()
        self.assertTrue(isinstance(auth, AuthBase))
        self.assertEqual("this_is_test_token", auth_plugin.token)
        # token request should be sent
        mock_requests_post.assert_called_once_with(
            mock.ANY,
            method="POST",
            url=auth_plugin.config.auth_uri,
            timeout=HTTP_REQ_TIMEOUT,
            headers=USER_AGENT,
            data=auth_plugin.config.credentials,
            verify=True,
        )
        mock_requests_post.reset_mock()
        # second call should use existing token
        auth = auth_plugin.authenticate()
        self.assertTrue(isinstance(auth, AuthBase))
        mock_requests_post.assert_not_called()
        # reset expiration -> token should be fetched again
        auth_plugin.token_expiration = dt.datetime.now()
        mock_requests_post.return_value.json.return_value = {
            "not_token": "this_is_not_test_token",
            "token_is_here": "this_is_a_new_token",
            "token_expiration": 1000,
        }
        auth = auth_plugin.authenticate()
        self.assertTrue(isinstance(auth, AuthBase))
        self.assertEqual("this_is_a_new_token", auth_plugin.token)
        mock_requests_post.assert_called_once_with(
            mock.ANY,
            method="POST",
            url=auth_plugin.config.auth_uri,
            timeout=HTTP_REQ_TIMEOUT,
            headers=USER_AGENT,
            data=auth_plugin.config.credentials,
            verify=True,
        )

    @mock.patch(
        "eodag.plugins.authentication.token.requests.Session.request", autospec=True
    )
    def test_plugins_auth_tokenauth_json_token_with_refresh(self, mock_requests_post):
        """
        TokenAuth.authenticate must return a RequestsTokenAuth object using json token.
        This token can be refreshed.
        """
        auth_plugin = self.get_auth_plugin("provider_json_token_with_refresh")

        auth_plugin.config.credentials = {
            "foo": "bar",
            "baz": "qux",
            "client_id": "id",
            "client_secret": "secret",
        }

        # mock token post request response
        mock_requests_post.return_value = mock.Mock()
        mock_requests_post.return_value.json.return_value = {
            "not_token": "this_is_not_test_token",
            "token_is_here": "this_is_test_token",
            "refresh_token_is_here": "first_refresh_token",
            "token_expiration": 1000,
        }

        # check if returned auth object is an instance of requests.AuthBase
        auth = auth_plugin.authenticate()
        self.assertIsInstance(auth, AuthBase)

        # check if token is integrated to the request
        req = mock.Mock(headers={})
        auth(req)
        self.assertEqual(req.headers["Authorization"], "Bearer this_is_test_token")

        # token request should be sent
        mock_requests_post.assert_called_once_with(
            mock.ANY,
            method="POST",
            url=auth_plugin.config.auth_uri,
            timeout=HTTP_REQ_TIMEOUT,
            headers=USER_AGENT,
            data=auth_plugin.config.credentials,
            verify=True,
        )

        # Serialize then deserialize the auth plugin, check that it still works the same
        auth_plugin = pickle.loads(pickle.dumps(auth_plugin))

        mock_requests_post.reset_mock()
        # second call should use existing token
        auth = auth_plugin.authenticate()
        self.assertIsInstance(auth, AuthBase)
        mock_requests_post.assert_not_called()

        # reset expiration -> token should be fetched again
        # The refresh token mechanism will be used.
        auth_plugin.token_expiration = dt.datetime.now()
        mock_requests_post.return_value.json.return_value = {
            "not_token": "this_is_not_test_token",
            "token_is_here": "this_is_a_refreshed_token",
            "refresh_token_is_here": "second_refresh_token",  # used to refresh again the token (not used in this test)
            "token_expiration": 1000,
        }
        auth = auth_plugin.authenticate()

        self.assertIsInstance(auth, AuthBase)
        req = mock.Mock(headers={})
        auth(req)
        self.assertEqual(
            req.headers["Authorization"], "Bearer this_is_a_refreshed_token"
        )

        mock_requests_post.assert_called_once_with(
            mock.ANY,
            method="POST",
            url=auth_plugin.config.refresh_uri,
            timeout=HTTP_REQ_TIMEOUT,
            headers=USER_AGENT,
            # only client_id and secret are passed + the refresh token from the first call
            # and the grant type
            data={
                "grant_type": "refresh_token",  # hardcoded
                "client_id": "id",
                "client_secret": "secret",
                "refresh_token": "first_refresh_token",
            },
            verify=True,
            json=None,
        )

    @mock.patch(
        "eodag.plugins.authentication.token.requests.Session.request", autospec=True
    )
    def test_plugins_auth_tokenauth_with_data_authenticate(self, mock_requests_post):
        """TokenAuth.authenticate must return a RequestsTokenAuth object when 'data' request argument is required"""
        auth_plugin = self.get_auth_plugin("provider_text_token_req_data")

        auth_plugin.config.credentials = {"foo": "bar", "baz": "qux"}

        # mock token post request response
        mock_requests_post.return_value = mock.Mock()
        mock_requests_post.return_value.text = "this_is_test_token"

        # check if returned auth object is an instance of requests.AuthBase
        auth = auth_plugin.authenticate()
        self.assertTrue(isinstance(auth, AuthBase))

        # check token post request call arguments
        args, kwargs = mock_requests_post.call_args
        self.assertEqual(kwargs["url"], auth_plugin.config.auth_uri)
        self.assertDictEqual(
            kwargs["data"],
            {"grant_type": "client_credentials", "foo": "bar", "baz": "qux"},
        )
        self.assertNotIn("auth", kwargs)
        self.assertDictEqual(kwargs["headers"], USER_AGENT)

        # check if token is integrated to the request
        req = mock.Mock(headers={})
        auth(req)
        self.assertEqual(req.headers["Authorization"], "Bearer this_is_test_token")

    @mock.patch(
        "eodag.plugins.authentication.token.requests.Session.request", autospec=True
    )
    def test_plugins_auth_tokenauth_get_method_auth_tuple(self, mock_requests_get):
        """TokenAuth.authenticate must return a RequestsTokenAuth object with 'GET' method request and auth tuple"""
        auth_plugin = self.get_auth_plugin("provider_text_token_get_method")

        auth_plugin.config.credentials = {
            "username": "bar",
            "password1": "qux",
            "password2": "quux",
        }

        # mock token get request response
        mock_requests_get.return_value = mock.Mock()
        mock_requests_get.return_value.text = "this_is_test_token"

        # check if returned auth object is an instance of requests.AuthBase
        auth = auth_plugin.authenticate()
        self.assertTrue(isinstance(auth, AuthBase))

        # check token get request call arguments
        args, kwargs = mock_requests_get.call_args
        self.assertEqual(kwargs["url"], auth_plugin.config.auth_uri)
        self.assertNotIn("data", kwargs)
        self.assertTupleEqual(kwargs["auth"], ("bar", "qux", "quux"))
        self.assertDictEqual(kwargs["headers"], USER_AGENT)

        # check if token is integrated to the request
        req = mock.Mock(headers={})
        auth(req)
        self.assertEqual(req.headers["Authorization"], "Bearer this_is_test_token")

    @mock.patch(
        "eodag.plugins.authentication.token.requests.Session.request", autospec=True
    )
    def test_plugins_auth_tokenauth_get_method_auth_tuple_incomplete(
        self, mock_requests_get
    ):
        """TokenAuth.authenticate must fail with 'GET' method request and incomplete auth tuple"""
        auth_plugin = self.get_auth_plugin("provider_text_token_get_method")

        auth_plugin.config.credentials = {"username": "bar", "password1": "qux"}

        # mock token get request response
        mock_requests_get.return_value = mock.Mock()
        mock_requests_get.return_value.text = "this_is_test_token"

        # check if returned auth object is an instance of requests.AuthBase
        with self.assertRaisesRegex(
            MisconfiguredError,
            r"Missing credentials inputs for provider provider_text_token_get_method: \['password2'\]",
        ):
            auth_plugin.authenticate()

    @mock.patch(
        "eodag.plugins.authentication.token.requests.Session.request", autospec=True
    )
    def test_plugins_auth_tokenauth_post_credentials_true(self, mock_requests_post):
        """TokenAuth.authenticate must post credentials when post_credentials is True even if creds are in URI"""
        auth_plugin = self.get_auth_plugin("provider_text_token_post_credentials_true")

        auth_plugin.config.credentials = {"username": "bar", "baz": "qux"}

        # mock token post request response
        mock_requests_post.return_value = mock.Mock()
        mock_requests_post.return_value.text = "this_is_test_token"

        auth = auth_plugin.authenticate()
        self.assertTrue(isinstance(auth, AuthBase))

        # credentials must be in data even though they are embedded in auth_uri
        args, kwargs = mock_requests_post.call_args
        self.assertDictEqual(kwargs["data"], {"username": "bar", "baz": "qux"})

    @mock.patch(
        "eodag.plugins.authentication.token.requests.Session.request", autospec=True
    )
    def test_plugins_auth_tokenauth_post_credentials_false(self, mock_requests_post):
        """TokenAuth.authenticate must not post credentials when post_credentials is False"""
        auth_plugin = self.get_auth_plugin("provider_text_token_post_credentials_false")

        auth_plugin.config.credentials = {"foo": "bar", "baz": "qux"}

        # mock token post request response
        mock_requests_post.return_value = mock.Mock()
        mock_requests_post.return_value.text = "this_is_test_token"

        auth = auth_plugin.authenticate()
        self.assertTrue(isinstance(auth, AuthBase))

        # credentials must NOT be in data even though they are not in auth_uri
        args, kwargs = mock_requests_post.call_args
        self.assertDictEqual(kwargs["data"], {})

    @mock.patch(
        "eodag.plugins.authentication.token.requests.Session.request", autospec=True
    )
    def test_plugins_auth_tokenauth_post_credentials_default(self, mock_requests_post):
        """TokenAuth.authenticate must not post credentials by default when they are already in auth_uri"""
        auth_plugin = self.get_auth_plugin("provider_text_token_format_url")

        # use a single credential whose value will appear in the formatted auth_uri
        auth_plugin.config.credentials = {"username": "bar"}

        # mock token post request response
        mock_requests_post.return_value = mock.Mock()
        mock_requests_post.return_value.text = "this_is_test_token"

        auth = auth_plugin.authenticate()
        self.assertTrue(isinstance(auth, AuthBase))

        # credentials must NOT be in data because all values are in auth_uri
        args, kwargs = mock_requests_post.call_args
        self.assertDictEqual(kwargs["data"], {})

    def test_plugins_auth_tokenauth_request_error(self):
        """TokenAuth.authenticate must raise an AuthenticationError if a request error occurs"""
        auth_plugin = self.get_auth_plugin("provider_text_token_auth_error_code")

        auth_plugin.config.credentials = {"foo": "bar", "baz": "qux"}

        with self.assertRaisesRegex(
            AuthenticationError,
            "('Could no get authentication token', '404 .* 'test error message')",
        ):
            # mock token post request response with a different status code from the one in the provider auth config
            with responses.RequestsMock(
                assert_all_requests_are_fired=True
            ) as mock_requests_post:
                mock_requests_post.add(
                    responses.POST,
                    auth_plugin.config.auth_uri,
                    status=404,
                    body=b"test error message",
                )
                self.assertNotEqual(auth_plugin.config.auth_error_code, 404)
                auth_plugin.authenticate()

    def test_plugins_auth_tokenauth_wrong_credentials_request_error(self):
        """TokenAuth.authenticate must raise an AuthenticationError with a
        specific message if a request error occurs due to wrong credentials"""
        provider = "provider_text_token_auth_error_code"
        auth_plugin = self.get_auth_plugin(provider)

        auth_plugin.config.credentials = {"foo": "bar", "baz": "qux"}

        with self.assertRaisesRegex(
            AuthenticationError,
            f"('Please check your credentials for {provider}.', 'HTTP Error 401 returned.', 'test error message')",
        ):
            # mock token post request response with the same status code as the one in the provider auth config
            with responses.RequestsMock(
                assert_all_requests_are_fired=True
            ) as mock_requests_post:
                mock_requests_post.add(
                    responses.POST,
                    auth_plugin.config.auth_uri,
                    status=401,
                    body=b"test error message",
                )
                self.assertEqual(auth_plugin.config.auth_error_code, 401)
                auth_plugin.authenticate()


class TestAuthPluginAwsAuth(BaseAuthPluginTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.aws_access_key_id = "my_access_key"
        cls.aws_secret_access_key = "my_secret_key"
        cls.aws_session_token = "my_session_token"
        cls.profile_name = "my_profile"
        providers = build_provider_configs(
            {
                "provider_with_auth_keys": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "AwsAuth",
                        "credentials": {
                            "aws_access_key_id": cls.aws_access_key_id,
                            "aws_secret_access_key": cls.aws_secret_access_key,
                        },
                        "s3_endpoint": "https://s3.abc.test.com",
                    },
                },
                "provider_with_auth_keys_session": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "AwsAuth",
                        "credentials": {
                            "aws_access_key_id": cls.aws_access_key_id,
                            "aws_secret_access_key": cls.aws_secret_access_key,
                            "aws_session_token": cls.aws_session_token,
                        },
                    },
                },
                "provider_with_auth_profile": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "AwsAuth",
                        "credentials": {
                            "aws_profile": cls.profile_name,
                        },
                    },
                },
            }
        )
        cls.plugins_manager = make_plugins_manager(providers)

    @mock.patch(
        "eodag.plugins.authentication.aws_auth.create_s3_session", autospec=True
    )
    @mock.patch(
        "eodag.plugins.authentication.aws_auth.AwsAuth.get_s3_client", autospec=True
    )
    def test_plugins_auth_aws_authenticate(self, mock_s3_client, mock_create_session):
        """AwsAuth.authenticate must return an S3AuthContextPool containing available auth contexts"""

        class MockSession:
            def __init__(
                self,
                profile_name: str = None,
                aws_access_key_id: str = None,
                aws_secret_access_key: str = None,
                aws_session_token: str = None,
            ):
                self.profile_name = profile_name
                self.aws_access_key_id = aws_access_key_id
                self.aws_secret_access_key = aws_secret_access_key
                self.aws_session_token = aws_session_token
                self.resource = mock.MagicMock()

            def get_credentials(self):
                return self.__dict__

        mock_create_session.return_value = MockSession(
            aws_access_key_id=self.aws_access_key_id,
            aws_secret_access_key=self.aws_secret_access_key,
        )
        plugin_auth_keys = self.get_auth_plugin("provider_with_auth_keys")
        plugin_auth_keys.authenticate()
        mock_create_session.assert_called_once_with(
            aws_access_key_id=self.aws_access_key_id,
            aws_secret_access_key=self.aws_secret_access_key,
        )

        keys_dict = {
            "aws_access_key_id": self.aws_access_key_id,
            "aws_secret_access_key": self.aws_secret_access_key,
        }
        self.assertDictEqual(keys_dict, plugin_auth_keys.config.credentials)
        mock_create_session.reset_mock()

        mock_create_session.return_value = MockSession(
            aws_access_key_id=self.aws_access_key_id,
            aws_secret_access_key=self.aws_secret_access_key,
            aws_session_token=self.aws_session_token,
        )
        plugin_auth_keys_session = self.get_auth_plugin(
            "provider_with_auth_keys_session"
        )
        plugin_auth_keys_session.authenticate()
        mock_create_session.assert_called_once_with(
            aws_access_key_id=self.aws_access_key_id,
            aws_secret_access_key=self.aws_secret_access_key,
            aws_session_token=self.aws_session_token,
        )

        keys_dict = {
            "aws_access_key_id": self.aws_access_key_id,
            "aws_secret_access_key": self.aws_secret_access_key,
            "aws_session_token": self.aws_session_token,
        }
        self.assertDictEqual(keys_dict, plugin_auth_keys_session.config.credentials)
        mock_create_session.reset_mock()

        mock_create_session.return_value = MockSession(profile_name=self.profile_name)
        plugin_auth_profile = self.get_auth_plugin("provider_with_auth_profile")
        plugin_auth_profile.authenticate()
        mock_create_session.assert_called_once_with(profile_name=self.profile_name)

        keys_dict = {"aws_profile": self.profile_name}
        self.assertDictEqual(keys_dict, plugin_auth_profile.config.credentials)

    @mock.patch(
        "eodag.plugins.authentication.aws_auth.create_s3_session", autospec=True
    )
    @mock.patch(
        "eodag.plugins.authentication.aws_auth.AwsAuth.get_s3_client", autospec=True
    )
    @mock.patch(
        "eodag.plugins.authentication.aws_auth.AwsAuth._get_authenticated_objects",
        autospec=True,
    )
    def test_plugins_auth_aws_authenticate_objects(
        self, mock_get_authenticated_objects, mock_s3_client, mock_session
    ):
        """authenticate_objects should return the available objects per accessible bucket"""

        # no authenticated objects -> error
        plugin = self.get_auth_plugin("provider_with_auth_keys")
        buckets_prefixes = [("a", "b/c/x.png"), ("a", "b/c/y.json")]
        mock_get_authenticated_objects.side_effect = AuthenticationError("problem")
        with self.assertRaises(AuthenticationError):
            plugin.authenticate_objects(buckets_prefixes)

        auth_objects_a = mock.Mock(spec=BucketObjectsCollection)
        auth_objects_b = mock.Mock(spec=BucketObjectsCollection)
        # one authenticated
        plugin = self.get_auth_plugin("provider_with_auth_keys_session")
        buckets_prefixes = [("a", "b/c/x.png"), ("b", "b/c/y.json")]
        mock_get_authenticated_objects.side_effect = [
            AuthenticationError("problem"),
            auth_objects_b,
        ]
        auth_objects = plugin.authenticate_objects(buckets_prefixes)
        self.assertDictEqual({"b": auth_objects_b}, auth_objects)
        # both buckets authenticated
        plugin = self.get_auth_plugin("provider_with_auth_profile")
        buckets_prefixes = [("a", "b/c/x.png"), ("b", "b/c/y.json")]
        mock_get_authenticated_objects.side_effect = [auth_objects_a, auth_objects_b]
        auth_objects = plugin.authenticate_objects(buckets_prefixes)
        self.assertDictEqual({"a": auth_objects_a, "b": auth_objects_b}, auth_objects)

    @mock.patch(
        "eodag.plugins.authentication.aws_auth.AwsAuth._create_s3_resource",
        autospec=True,
    )
    def test_plugins_auth_aws_get_bucket_objects_requester_pays(
        self, mock_create_s3_resource
    ):
        """get_bucket_objects must configure requester-pays collections."""
        plugin = self.get_auth_plugin("provider_with_auth_keys")
        plugin.config.requester_pays = True
        plugin.s3_resource = None
        bucket_objects = (
            mock_create_s3_resource.return_value.Bucket.return_value.objects
        )

        objects = plugin.get_bucket_objects("requester-pays-bucket")

        mock_create_s3_resource.return_value.Bucket.assert_called_once_with(
            "requester-pays-bucket"
        )
        bucket_objects.filter.assert_called_once_with(RequestPayer="requester")
        self.assertIs(objects, bucket_objects.filter.return_value)

    @mock.patch(
        "eodag.plugins.authentication.aws_auth.AwsAuth._create_s3_resource",
        autospec=True,
    )
    def test_plugins_download_aws_presigned_url(self, mock_s3_resource):
        """should create a presigned url to download from S3"""
        # provider with no credentials required
        provider = "provider_with_auth_keys"
        collection = "foo_product"
        product = EOProduct(
            provider,
            dict(
                geometry="POINT (0 0)",
                title="dummy_product",
                id="dummy",
            ),
            collection=collection,
        )
        product.assets.update({"a1": {"href": "https://s3.abc.test.com/b1/a1/a1.json"}})
        product.assets.update({"a2": {"href": "https://s3.abc.test.com/b1/a2/a2.json"}})
        mock_s3_resource.return_value = boto3.resource(
            service_name="s3",
            endpoint_url="https://s3.abc.test.com",
            aws_access_key_id=self.aws_access_key_id,
            aws_secret_access_key=self.aws_secret_access_key,
        )

        auth_plugin = self.get_auth_plugin("provider_with_auth_keys")
        auth_plugin.authenticate()
        url = auth_plugin.presign_url(product.assets["a1"])
        self.assertIn("https://s3.abc.test.com/b1/a1/a1.json", url)
        self.assertIn("AWSAccessKeyId=my_access_key", url)
        self.assertIn("Expires", url)


class TestAuthPluginTokenExchange(unittest.TestCase):
    def test_plugins_auth_oidc_token_exchange_success_and_timeout(self):
        """OIDC token exchange returns a token and closes sessions on timeout."""
        plugin = OIDCTokenExchangeAuth.__new__(OIDCTokenExchangeAuth)
        response = mock.Mock()
        response.json.return_value = {"access_token": "target-token"}
        session = mock.Mock()
        session.post.return_value = response
        plugin.subject = mock.Mock(
            session=session,
            authenticate=mock.Mock(
                return_value=CodeAuthorizedAuth("subject-token", where="header")
            ),
        )
        plugin.config = SimpleNamespace(
            subject_issuer="issuer",
            token_uri="https://token.test",
            client_id="client",
            audience="audience",
            token_key="access_token",
            ssl_verify=False,
        )
        result = plugin.authenticate()
        self.assertEqual(result.token, "target-token")
        session.close.assert_called_once_with()
        self.assertEqual(
            session.post.call_args.kwargs["data"]["grant_type"], plugin.GRANT_TYPE
        )

        session.post.side_effect = requests.exceptions.Timeout()
        with self.assertRaises(TimeOutError):
            plugin.authenticate()
        self.assertEqual(session.close.call_count, 2)


class TestAwsAuthHelpers(unittest.TestCase):
    def test_plugins_auth_aws_auth_error_only_for_known_credential_errors(self):
        """AWS credential errors raise only for recognized credential messages."""
        from botocore.exceptions import ClientError

        error = ClientError(
            {
                "Error": {"Code": "AccessDenied", "Message": "bad key"},
                "ResponseMetadata": {"HTTPStatusCode": 403},
            },
            "GetObject",
        )
        with self.assertRaises(AuthenticationError):
            raise_if_auth_error(error, "provider")
        error.response["Error"]["Message"] = "not a credential problem"
        raise_if_auth_error(error, "provider")


class TestAuthPluginEOIAMAuth(BaseAuthPluginTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        providers = build_provider_configs(
            {
                "foo_provider": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "EOIAMAuth",
                        "auth_uri": "http://foo.bar",
                    },
                },
            }
        )
        cls.plugins_manager = make_plugins_manager(providers)

    def test_plugins_auth_eoiam_validate_credentials_empty(self):
        """EOIAMAuth.validate_config_credentials must raise an error on empty credentials"""
        auth_plugin = self.get_auth_plugin("foo_provider")
        self.assertRaises(
            MisconfiguredError,
            auth_plugin.validate_config_credentials,
        )

    def test_plugins_auth_eoiam_validate_credentials_missing_password(self):
        """EOIAMAuth.validate_config_credentials must raise an error when password is missing"""
        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {"username": "test_user"}
        self.assertRaises(
            MisconfiguredError,
            auth_plugin.validate_config_credentials,
        )

    def test_plugins_auth_eoiam_validate_credentials_missing_username(self):
        """EOIAMAuth.validate_config_credentials must raise an error when username is missing"""
        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {"password": "test_pass"}
        self.assertRaises(
            MisconfiguredError,
            auth_plugin.validate_config_credentials,
        )

    def test_plugins_auth_eoiam_validate_credentials_ok(self):
        """EOIAMAuth.validate_config_credentials must be ok with valid credentials"""
        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {
            "username": "test_user",
            "password": "test_pass",
        }
        auth_plugin.validate_config_credentials()

    def test_plugins_auth_eoiam_authenticate_returns_authbase(self):
        """EOIAMAuth.authenticate must return a requests.AuthBase object"""
        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {
            "username": "test_user",
            "password": "test_pass",
        }
        auth = auth_plugin.authenticate()
        self.assertIsInstance(auth, AuthBase)

    @responses.activate
    def test_plugins_auth_eoiam_authenticate_no_login_required(self):
        """EOIAMAuth should not login if not an EOIAM page"""
        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {
            "username": "test_user",
            "password": "test_pass",
        }

        # Response without EOIAM login page
        responses.add(
            responses.GET,
            "http://test.url",
            body="<html><body>Some content</body></html>",
        )

        auth = auth_plugin.authenticate()
        req = mock.Mock(headers={})
        req.url = "http://test.url"
        with mock.patch.object(auth_plugin, "_login_from_html") as mock_login_from_html:
            auth(req)
            mock_login_from_html.assert_not_called()

    @responses.activate
    def test_plugins_auth_eoiam_login_from_html_success(self):
        """EOIAMAuth._login_from_html should perform SAML login successfully"""
        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {
            "username": "test_user",
            "password": "test_pass",
        }

        # HTML with login form
        login_html = """
        <html>
            <body>
                <form action="/commonauth" method="post">
                    <input name="sessionDataKey" value="test_session_key" />
                    <input name="username" />
                    <input name="password" />
                </form>
            </body>
        </html>
        """

        # SAML response HTML
        saml_html = """
        <html>
            <body>
                <form action="http://service.provider/acs" method="post">
                    <input name="SAMLResponse" value="base64_saml_response" />
                    <input name="RelayState" value="relay_state_value" />
                </form>
            </body>
        </html>
        """

        # POST credentials -> SAML HTML response
        responses.add(
            responses.POST,
            "http://foo.bar/commonauth",
            body=saml_html,
        )
        # POST SAML -> redirect
        responses.add(
            responses.POST,
            "http://service.provider/acs",
            status=302,
            headers={"Location": "http://final.url"},
        )
        # GET final URL -> JSON
        responses.add(
            responses.GET,
            "http://final.url",
            body="{}",
            headers={"Content-Type": "application/json"},
        )

        result = auth_plugin._login_from_html(login_html, req_url="http://test.url")
        self.assertEqual(result.text, "{}")

    def test_plugins_auth_eoiam_extract_input_value_missing(self):
        """EOIAMAuth._extract_input_value should raise MisconfiguredError if input not found"""
        from lxml import html

        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {
            "username": "test_user",
            "password": "test_pass",
        }

        tree = html.fromstring("<html><body><form></form></body></html>")
        with self.assertRaisesRegex(
            MisconfiguredError, "sessionDataKey input not found"
        ):
            auth_plugin._extract_input_value(tree, "sessionDataKey")

    def test_plugins_auth_eoiam_extract_input_value_no_value(self):
        """EOIAMAuth._extract_input_value should raise MisconfiguredError if input has no value"""
        from lxml import html

        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {
            "username": "test_user",
            "password": "test_pass",
        }

        tree = html.fromstring(
            '<html><body><input name="sessionDataKey" /></body></html>'
        )
        with self.assertRaisesRegex(MisconfiguredError, "sessionDataKey has no value"):
            auth_plugin._extract_input_value(tree, "sessionDataKey")

    def test_plugins_auth_eoiam_extract_first_form_missing(self):
        """EOIAMAuth._extract_first_form should raise MisconfiguredError if no form found"""
        from lxml import html

        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {
            "username": "test_user",
            "password": "test_pass",
        }

        tree = html.fromstring("<html><body><div>No form here</div></body></html>")
        with self.assertRaisesRegex(MisconfiguredError, "Form not found"):
            auth_plugin._extract_first_form(tree)

    def test_plugins_auth_eoiam_resolve_action_missing(self):
        """EOIAMAuth._resolve_action should raise MisconfiguredError if action not found"""
        from lxml import html

        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {
            "username": "test_user",
            "password": "test_pass",
        }

        tree = html.fromstring("<html><body><form></form></body></html>")
        form = tree.xpath("//form")[0]
        with self.assertRaisesRegex(MisconfiguredError, "Form action not found"):
            auth_plugin._resolve_action(form, "http://foo.bar")

    def test_plugins_auth_eoiam_resolve_action_relative(self):
        """EOIAMAuth._resolve_action should resolve relative action URLs"""
        from lxml import html

        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {
            "username": "test_user",
            "password": "test_pass",
        }

        tree = html.fromstring(
            '<html><body><form action="/login"></form></body></html>'
        )
        form = tree.xpath("//form")[0]
        result = auth_plugin._resolve_action(form, "http://foo.bar")
        self.assertEqual(result, "http://foo.bar/login")

    @responses.activate
    def test_plugins_auth_eoiam_login_consent_required(self):
        """EOIAMAuth._login_from_html should raise AuthenticationError if consent is required"""
        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {
            "username": "test_user",
            "password": "test_pass",
        }

        login_html = """
        <html>
            <body>
                <form action="/commonauth" method="post">
                    <input name="sessionDataKey" value="test_session_key" />
                </form>
            </body>
        </html>
        """

        # POST redirects to consent page
        responses.add(
            responses.POST,
            "http://foo.bar/commonauth",
            status=302,
            headers={"Location": "http://foo.bar/consent.do?sp=TestService"},
        )
        responses.add(
            responses.GET,
            "http://foo.bar/consent.do?sp=TestService",
            body="",
        )

        with self.assertRaisesRegex(
            AuthenticationError, "Consent required for service"
        ):
            auth_plugin._login_from_html(login_html, req_url="http://test.url")

    @responses.activate
    def test_plugins_auth_eoiam_login_failed_wrong_credentials(self):
        """EOIAMAuth._login_from_html should raise MisconfiguredError on wrong credentials"""
        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {
            "username": "test_user",
            "password": "wrong_pass",
        }

        login_html = """
        <html>
            <body>
                <form action="/commonauth" method="post">
                    <input name="sessionDataKey" value="test_session_key" />
                </form>
            </body>
        </html>
        """

        # POST redirects to login page (wrong credentials)
        responses.add(
            responses.POST,
            "http://foo.bar/commonauth",
            status=302,
            headers={"Location": "http://foo.bar/login.do"},
        )
        responses.add(
            responses.GET,
            "http://foo.bar/login.do",
            body="",
        )

        with self.assertRaisesRegex(
            MisconfiguredError, "Login failed: please check your credentials"
        ):
            auth_plugin._login_from_html(login_html, req_url="http://test.url")

    @responses.activate
    def test_plugins_auth_eoiam_login_failed_eoiam_page(self):
        """EOIAMAuth._login_from_html should raise MisconfiguredError if still on EOIAM page"""
        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {
            "username": "test_user",
            "password": "test_pass",
        }

        login_html = """
        <html>
            <body>
                <form action="/commonauth" method="post">
                    <input name="sessionDataKey" value="test_session_key" />
                </form>
            </body>
        </html>
        """

        # POST stays on EOIAM page
        responses.add(
            responses.POST,
            "http://foo.bar/commonauth",
            body="Earth Observation Identity and Access Management System",
        )

        with self.assertRaisesRegex(MisconfiguredError, "Login failed"):
            auth_plugin._login_from_html(login_html, req_url="http://test.url")

    @responses.activate
    def test_plugins_auth_eoiam_saml_no_redirect(self):
        """EOIAMAuth._login_from_html should raise AuthenticationError if SAML response is not a redirect"""
        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {
            "username": "test_user",
            "password": "test_pass",
        }

        login_html = """
        <html>
            <body>
                <form action="/commonauth" method="post">
                    <input name="sessionDataKey" value="test_session_key" />
                </form>
            </body>
        </html>
        """

        saml_html = """
        <html>
            <body>
                <form action="http://service.provider/acs" method="post">
                    <input name="SAMLResponse" value="base64_saml_response" />
                </form>
            </body>
        </html>
        """

        # POST credentials -> SAML HTML
        responses.add(
            responses.POST,
            "http://foo.bar/commonauth",
            body=saml_html,
        )
        # POST SAML -> not a redirect (200)
        responses.add(
            responses.POST,
            "http://service.provider/acs",
            status=200,
        )

        with self.assertRaisesRegex(
            AuthenticationError, "Unexpected response after SAML login"
        ):
            auth_plugin._login_from_html(login_html, req_url="http://test.url")

    @responses.activate
    def test_plugins_auth_eoiam_final_redirect_missing(self):
        """EOIAMAuth._login_from_html should raise AuthenticationError if final redirect URL is missing"""
        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {
            "username": "test_user",
            "password": "test_pass",
        }

        login_html = """
        <html>
            <body>
                <form action="/commonauth" method="post">
                    <input name="sessionDataKey" value="test_session_key" />
                </form>
            </body>
        </html>
        """

        saml_html = """
        <html>
            <body>
                <form action="http://service.provider/acs" method="post">
                    <input name="SAMLResponse" value="base64_saml_response" />
                </form>
            </body>
        </html>
        """

        # POST credentials -> SAML HTML
        responses.add(
            responses.POST,
            "http://foo.bar/commonauth",
            body=saml_html,
        )
        # POST SAML -> redirect with empty Location
        responses.add(
            responses.POST,
            "http://service.provider/acs",
            status=302,
            headers={"Location": ""},
        )

        with self.assertRaisesRegex(
            AuthenticationError, "Final redirect URL not found"
        ):
            auth_plugin._login_from_html(login_html, req_url="http://test.url")

    @responses.activate
    def test_plugins_auth_eoiam_consent_required_after_redirect(self):
        """EOIAMAuth._login_from_html should raise AuthenticationError if consent required after redirect"""
        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {
            "username": "test_user",
            "password": "test_pass",
        }

        login_html = """
        <html>
            <body>
                <form action="/commonauth" method="post">
                    <input name="sessionDataKey" value="test_session_key" />
                </form>
            </body>
        </html>
        """

        saml_html = """
        <html>
            <body>
                <form action="http://service.provider/acs" method="post">
                    <input name="SAMLResponse" value="base64_saml_response" />
                </form>
            </body>
        </html>
        """

        # POST credentials -> SAML HTML
        responses.add(
            responses.POST,
            "http://foo.bar/commonauth",
            body=saml_html,
        )
        # POST SAML -> redirect
        responses.add(
            responses.POST,
            "http://service.provider/acs",
            status=302,
            headers={"Location": "http://final.url"},
        )
        # GET final URL -> consent page
        final_url = "http://final.url"
        responses.add(
            responses.GET,
            final_url,
            body="wants to access your account",
            content_type="text/html",
        )

        with self.assertRaisesRegex(
            AuthenticationError, f"Consent required: .* {final_url}"
        ):
            auth_plugin._login_from_html(login_html, req_url="http://test.url")

    @responses.activate
    def test_plugins_auth_eoiam_data_access_required(self):
        """EOIAMAuth._login_from_html should raise AuthenticationError if data access is required"""
        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {
            "username": "test_user",
            "password": "test_pass",
        }

        login_html = """
        <html>
            <body>
                <form action="/commonauth" method="post">
                    <input name="sessionDataKey" value="test_session_key" />
                </form>
            </body>
        </html>
        """

        saml_html = """
        <html>
            <body>
                <form action="http://service.provider/acs" method="post">
                    <input name="SAMLResponse" value="base64_saml_response" />
                </form>
            </body>
        </html>
        """

        # POST credentials -> SAML HTML
        responses.add(
            responses.POST,
            "http://foo.bar/commonauth",
            body=saml_html,
        )
        # POST SAML -> redirect
        responses.add(
            responses.POST,
            "http://service.provider/acs",
            status=302,
            headers={"Location": "http://final.url"},
        )
        # GET final URL -> data access required page
        final_url = "http://final.url"
        responses.add(
            responses.GET,
            final_url,
            body="not yet performed the necessary steps in order to access this data.",
            content_type="text/html",
        )

        with self.assertRaisesRegex(
            AuthenticationError, f"Data access request required: .* {final_url}"
        ):
            auth_plugin._login_from_html(login_html, req_url="http://test.url")

    def test_eoiam_session_auth_call_triggers_login_and_prepares_cookies(self):
        """_EOIAMSessionAuth.__call__ should trigger login when landing on EOIAM page"""
        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {
            "username": "test_user",
            "password": "test_pass",
        }

        # prepare a requests PreparedRequest
        req = Request("GET", "http://service.test/resource").prepare()

        # initial session.get returns EOIAM page
        initial_resp = requests.Response()
        initial_resp._content = (
            b"Earth Observation Identity and Access Management System"
        )
        initial_resp.url = "http://login"

        # login result is a normal response
        login_result = requests.Response()
        login_result._content = b"{}"

        old_session = auth_plugin.session

        with mock.patch.object(auth_plugin.session, "get", return_value=initial_resp):
            with mock.patch.object(
                auth_plugin, "_login_from_html", return_value=login_result
            ) as mock_login:
                # ensure there is a cookie jar so prepare_cookies can operate
                jar = requests.cookies.RequestsCookieJar()
                jar.set("sid", "1234", domain="service.test", path="/")
                auth_plugin.session.cookies = jar

                auth = _EOIAMSessionAuth(auth_plugin)
                with mock.patch.object(login_result, "close") as mock_close:
                    returned = auth(req)

                mock_login.assert_called_once_with(initial_resp.text, req.url)
                mock_close.assert_called_once_with()
                self.assertIs(returned, req)

        self.assertIsInstance(auth_plugin.session, requests.Session)
        self.assertIsNot(auth_plugin.session, old_session)

    def test_eoiam_session_auth_call_resets_session_on_login_error(self):
        """_EOIAMSessionAuth.__call__ should reset session even when login fails"""
        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.credentials = {
            "username": "test_user",
            "password": "test_pass",
        }

        req = Request("GET", "http://service.test/resource").prepare()
        initial_resp = requests.Response()
        initial_resp._content = (
            b"Earth Observation Identity and Access Management System"
        )
        initial_resp.url = "http://login"

        old_session = auth_plugin.session

        with mock.patch.object(auth_plugin.session, "get", return_value=initial_resp):
            with mock.patch.object(
                auth_plugin,
                "_login_from_html",
                side_effect=AuthenticationError("boom"),
            ):
                auth = _EOIAMSessionAuth(auth_plugin)
                with self.assertRaises(AuthenticationError):
                    auth(req)

        self.assertIsInstance(auth_plugin.session, requests.Session)
        self.assertIsNot(auth_plugin.session, old_session)


class TestAuthPluginHTTPHeaderAuth(BaseAuthPluginTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        providers = build_provider_configs(
            {
                "provider_with_headers_in_conf": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "HTTPHeaderAuth",
                        "headers": {"X-API-Key": "{apikey}"},
                    },
                },
                "provider_with_no_header_in_conf": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "HTTPHeaderAuth",
                    },
                },
            }
        )
        cls.plugins_manager = make_plugins_manager(providers)

    def test_plugins_auth_header_validate_credentials_empty(self):
        """HTTPHeaderAuth.validate_credentials must raise an error on empty credentials"""
        auth_plugin = self.get_auth_plugin("provider_with_headers_in_conf")
        self.assertRaises(
            MisconfiguredError,
            auth_plugin.validate_config_credentials,
        )

    def test_plugins_auth_header_validate_credentials_ok(self):
        """HTTPHeaderAuth.validate_credentials must be ok on non-empty credentials"""
        auth_plugin = self.get_auth_plugin("provider_with_headers_in_conf")

        auth_plugin.config.credentials = {"foo": "bar"}
        auth_plugin.validate_config_credentials()

    def test_plugins_auth_qsauth_authenticate(self):
        """HTTPHeaderAuth.authenticate must return a HeaderAuth object"""

        # auth with headers in conf and wrong credentials
        auth_plugin = self.get_auth_plugin("provider_with_headers_in_conf")
        auth_plugin.config.credentials = {"foo": "bar"}
        self.assertRaises(
            MisconfiguredError,
            auth_plugin.authenticate,
        )

        # auth with headers in conf
        auth_plugin = self.get_auth_plugin("provider_with_headers_in_conf")
        auth_plugin.config.credentials = {"apikey": "foo"}
        auth = auth_plugin.authenticate()
        self.assertIsInstance(auth, HeaderAuth)
        self.assertDictEqual(auth.auth_headers, {"X-API-Key": "foo"})

        # auth with headers in credentials
        auth_plugin = self.get_auth_plugin("provider_with_no_header_in_conf")
        auth_plugin.config.credentials = {"X-API-Key": "foo"}
        auth = auth_plugin.authenticate()
        self.assertIsInstance(auth, HeaderAuth)
        self.assertDictEqual(auth.auth_headers, {"X-API-Key": "foo"})


class TestAuthPluginHttpQueryStringAuth(BaseAuthPluginTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        providers = build_provider_configs(
            {
                "foo_provider": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "HttpQueryStringAuth",
                        "auth_uri": "http://foo.bar",
                    },
                },
            }
        )
        cls.plugins_manager = make_plugins_manager(providers)

    def test_plugins_auth_qsauth_validate_credentials_empty(self):
        """HttpQueryStringAuth.validate_credentials must raise an error on empty credentials"""
        auth_plugin = self.get_auth_plugin("foo_provider")
        self.assertRaises(
            MisconfiguredError,
            auth_plugin.validate_config_credentials,
        )

    def test_plugins_auth_qsauth_validate_credentials_ok(self):
        """HttpQueryStringAuth.validate_credentials must be ok on non-empty credentials"""
        auth_plugin = self.get_auth_plugin("foo_provider")

        auth_plugin.config.credentials = {"foo": "bar"}
        auth_plugin.validate_config_credentials()

    @mock.patch("eodag.plugins.authentication.qsauth.requests.get", autospec=True)
    def test_plugins_auth_qsauth_authenticate(self, mock_requests_get):
        """HttpQueryStringAuth.authenticate must return a QueryStringAuth object using query string"""
        auth_plugin = self.get_auth_plugin("foo_provider")

        auth_plugin.config.credentials = {"foo": "bar"}

        # check if returned auth object is an instance of requests.AuthBase
        auth = auth_plugin.authenticate()
        self.assertIsInstance(auth, AuthBase)

        # check if requests.get has been sent with right parameters
        mock_requests_get.assert_called_once_with(
            auth_plugin.config.auth_uri,
            timeout=HTTP_REQ_TIMEOUT,
            headers=USER_AGENT,
            auth=auth,
            verify=True,
        )

        # check auth query string
        self.assertEqual(auth.parse_args, auth_plugin.config.credentials)

        # check if query string is integrated to the request
        req = Request("GET", "https://httpbin.org/get").prepare()
        auth(req)
        self.assertEqual(req.url, "https://httpbin.org/get?foo=bar")

        another_req = Request("GET", "https://httpbin.org/get?baz=qux").prepare()
        auth(another_req)
        self.assertEqual(another_req.url, "https://httpbin.org/get?baz=qux&foo=bar")

    @mock.patch("eodag.plugins.authentication.qsauth.requests.get", autospec=True)
    def test_plugins_auth_qsauth_request_error(self, mock_requests_get):
        """HttpQueryStringAuth.authenticate must raise an AuthenticationError if a request error occurs"""
        auth_plugin = self.get_auth_plugin("foo_provider")

        auth_plugin.config.credentials = {"foo": "bar"}

        # mock auth get request response
        mock_requests_get.side_effect = RequestException

        self.assertRaises(
            AuthenticationError,
            auth_plugin.authenticate,
        )


class TestAuthPluginSASAuth(BaseAuthPluginTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        providers = build_provider_configs(
            {
                "foo_provider": {
                    "products": {
                        "foo_product": {"_collection": "landsat-c2-l2"},
                    },
                    "download": {"type": "HTTPDownload"},
                    "auth": {
                        "type": "SASAuth",
                        "auth_uri": "http://foo.bar?href={url}",
                        "signed_url_key": "href",
                        "headers": {
                            "Ocp-Apim-Subscription-Key": "{apikey}",
                        },
                    },
                }
            }
        )
        cls.plugins_manager = make_plugins_manager(providers)

    def setUp(self):
        super().setUp()
        sas_auth._SAS_TOKENS.clear()
        self.addCleanup(sas_auth._SAS_TOKENS.clear)

    def test_plugins_auth_sasauth_validate_credentials_ok(self):
        """SASAuth.validate_credentials must be ok on empty or non-empty credentials"""
        auth_plugin = self.get_auth_plugin("foo_provider")

        auth_plugin.config.credentials = {}
        auth_plugin.validate_config_credentials()
        auth_plugin.config.credentials = {"apikey": "foo"}
        auth_plugin.validate_config_credentials()

    @mock.patch(
        "eodag.plugins.authentication.sas_auth.requests.Session.get", autospec=True
    )
    def test_plugins_auth_sasauth_uses_configured_retries(self, mock_requests_get):
        auth_plugin = self.get_auth_plugin("foo_provider")
        auth_plugin.config.retry_total = 5
        auth_plugin.config.retry_backoff_factor = 3
        auth_plugin.config.retry_status_forcelist = [429, 503]
        mock_requests_get.return_value = mock.Mock()
        mock_requests_get.return_value.json.return_value = {
            "href": "https://example.com/blob?sig=token"
        }

        with mock.patch(
            "eodag.plugins.authentication.sas_auth.HTTPAdapter"
        ) as mock_http_adapter:
            auth_plugin.authenticate()(mock.Mock(headers={}, url="url"))

        retries = mock_http_adapter.call_args.kwargs["max_retries"]
        self.assertEqual(retries.total, 5)
        self.assertEqual(retries.backoff_factor, 3)
        self.assertEqual(retries.status_forcelist, [429, 503])

    @mock.patch(
        "eodag.plugins.authentication.sas_auth.requests.Session.get", autospec=True
    )
    def test_plugins_auth_sasauth_text_token_authenticate_with_credentials(
        self, mock_requests_get
    ):
        """When a user has credentials, SASAuth.authenticate must return
        a RequestsSASAuth object with his subscription key in its headers
        """
        auth_plugin = self.get_auth_plugin("foo_provider")

        auth_plugin.config.credentials = {"apikey": "foo"}

        # mock full signed url get request response
        mock_requests_get.return_value = mock.Mock()
        mock_requests_get.return_value.json.return_value = {
            "msft:expiry": "this_is_test_key_expiration_date",
            "href": "this_is_test_full_signed_url",
        }

        # check if returned auth object is an instance of requests.AuthBase
        auth = auth_plugin.authenticate()
        self.assertIsInstance(auth, AuthBase)

        # check if the full signed url and the subscription key are integrated to the request
        url = "url"
        req = mock.Mock(headers={}, url=url)
        auth(req)
        self.assertEqual(req.url, "this_is_test_full_signed_url")
        self.assertEqual(req.headers["Ocp-Apim-Subscription-Key"], "foo")

        # check SAS get request call arguments
        args, kwargs = mock_requests_get.call_args
        self.assertEqual(args[1], auth_plugin.config.auth_uri.format(url=url))
        auth_plugin_headers = {"Ocp-Apim-Subscription-Key": "foo"}
        self.assertDictEqual(kwargs["headers"], dict(auth_plugin_headers, **USER_AGENT))

    @mock.patch(
        "eodag.plugins.authentication.sas_auth.requests.Session.get", autospec=True
    )
    def test_plugins_auth_sasauth_text_token_authenticate_without_credentials(
        self, mock_requests_get
    ):
        """When a user does not have credentials, SASAuth.authenticate must return
        a RequestsSASAuth object without his subscription key in its headers
        """
        auth_plugin = self.get_auth_plugin("foo_provider")

        auth_plugin.config.credentials = {"apikey": None}

        # mock full signed url get request response
        mock_requests_get.return_value = mock.Mock()
        mock_requests_get.return_value.json.return_value = {
            "msft:expiry": "this_is_test_key_expiration_date",
            "href": "this_is_test_full_signed_url",
        }

        # check if returned auth object is an instance of requests.AuthBase
        auth = auth_plugin.authenticate()
        self.assertIsInstance(auth, AuthBase)

        # check if only the full signed url is integrated to the request
        url = "url"
        req = mock.Mock(headers={}, url=url)
        auth(req)
        self.assertEqual(req.url, "this_is_test_full_signed_url")

        # check SAS get request call arguments
        args, kwargs = mock_requests_get.call_args
        self.assertEqual(args[1], auth_plugin.config.auth_uri.format(url=url))
        # check if headers only has the user agent as a request call argument
        self.assertEqual(kwargs["headers"], USER_AGENT)

    @mock.patch(
        "eodag.plugins.authentication.sas_auth.requests.Session.get", autospec=True
    )
    def test_plugins_auth_sasauth_reuses_token_for_blobs_in_container(
        self, mock_requests_get
    ):
        auth_plugin = self.get_auth_plugin("foo_provider")
        mock_requests_get.return_value = mock.Mock()
        mock_requests_get.return_value.json.return_value = {
            "href": "https://account.blob.core.windows.net/container/blob1?sig=token"
        }

        auth = auth_plugin.authenticate()
        first_request = mock.Mock(
            headers={},
            url="https://account.blob.core.windows.net/container/blob1",
        )
        second_request = mock.Mock(
            headers={},
            url="https://account.blob.core.windows.net/container/blob2",
        )

        auth(first_request)
        auth(second_request)

        self.assertEqual(
            first_request.url,
            "https://account.blob.core.windows.net/container/blob1?sig=token",
        )
        self.assertEqual(
            second_request.url,
            "https://account.blob.core.windows.net/container/blob2?sig=token",
        )
        mock_requests_get.assert_called_once()

    @mock.patch(
        "eodag.plugins.authentication.sas_auth.requests.Session.get", autospec=True
    )
    def test_plugins_auth_sasauth_shares_token_between_auth_instances(
        self, mock_requests_get
    ):
        auth_plugin = self.get_auth_plugin("foo_provider")
        mock_requests_get.return_value = mock.Mock()
        mock_requests_get.return_value.json.return_value = {
            "href": "https://account.blob.core.windows.net/container/blob1?sig=token"
        }
        url = "https://account.blob.core.windows.net/container/blob{}"

        for i in range(3):
            req = mock.Mock(headers={}, url=url.format(i))
            auth_plugin.authenticate()(req)
            self.assertEqual(req.url, url.format(i) + "?sig=token")

        mock_requests_get.assert_called_once()

    @mock.patch(
        "eodag.plugins.authentication.sas_auth.requests.Session.get", autospec=True
    )
    def test_plugins_auth_sasauth_concurrent_requests_fetch_token_once(
        self, mock_requests_get
    ):
        auth_plugin = self.get_auth_plugin("foo_provider")
        mock_requests_get.side_effect = lambda *a, **k: (
            time.sleep(0.05)
            or mock.Mock(
                json=lambda: {
                    "href": "https://account.blob.core.windows.net/container/b?sig=t"
                }
            )
        )
        url = "https://account.blob.core.windows.net/container/blob{}"

        def call_auth(i):
            req = mock.Mock(headers={}, url=url.format(i))
            auth_plugin.authenticate()(req)
            return req.url

        with ThreadPoolExecutor(max_workers=8) as executor:
            urls = list(executor.map(call_auth, range(8)))

        self.assertEqual(urls, [url.format(i) + "?sig=t" for i in range(8)])
        mock_requests_get.assert_called_once()

    @mock.patch(
        "eodag.plugins.authentication.sas_auth.requests.Session.get", autospec=True
    )
    def test_plugins_auth_sasauth_refreshes_expired_token(self, mock_requests_get):
        auth_plugin = self.get_auth_plugin("foo_provider")
        expired = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        mock_requests_get.return_value = mock.Mock()
        mock_requests_get.return_value.json.return_value = {
            "href": "https://account.blob.core.windows.net/container/b?sig=t",
            "msft:expiry": expired,
        }
        url = "https://account.blob.core.windows.net/container/blob"

        auth_plugin.authenticate()(mock.Mock(headers={}, url=url))
        auth_plugin.authenticate()(mock.Mock(headers={}, url=url))

        self.assertEqual(mock_requests_get.call_count, 2)

    @mock.patch(
        "eodag.plugins.authentication.sas_auth.requests.Session.get", autospec=True
    )
    def test_plugins_auth_sasauth_requests_collection_token(self, mock_requests_get):
        mock_requests_get.return_value = mock.Mock()
        mock_requests_get.return_value.json.return_value = {"token": "sig=token"}
        product = EOProduct(
            "foo_provider",
            {"id": "test-item"},
            collection="foo_product",
        )
        product.assets["data"] = {
            "href": "https://account.blob.core.windows.net/landsat-c2/asset.tif"
        }
        download_plugin = self.plugins_manager.get_download_plugin(product)
        auth_plugin = self.plugins_manager.get_auth_plugin(download_plugin, product)
        self.assertIsNotNone(auth_plugin)
        req = mock.Mock(
            headers={},
            url="https://account.blob.core.windows.net/landsat-c2/asset.tif",
        )

        with (
            mock.patch.object(
                auth_plugin.config,
                "auth_uri",
                "https://auth.example/token/{_collection}",
            ),
            mock.patch.object(auth_plugin.config, "signed_url_key", "token"),
        ):
            auth_plugin.authenticate()(req)

        self.assertEqual(
            mock_requests_get.call_args.args[1],
            "https://auth.example/token/landsat-c2-l2",
        )
        self.assertEqual(
            req.url,
            "https://account.blob.core.windows.net/landsat-c2/asset.tif?sig=token",
        )

    @mock.patch(
        "eodag.plugins.authentication.sas_auth.requests.Session.get", autospec=True
    )
    def test_plugins_auth_sasauth_skips_unmatched_url(self, mock_requests_get):
        auth_plugin = self.get_auth_plugin("foo_provider")
        with mock.patch.object(
            auth_plugin.config,
            "matching_url",
            r"https://[-\w\.]+.blob.core.windows.net",
            create=True,
        ):
            auth = auth_plugin.authenticate()

        req = mock.Mock(
            headers={},
            url="https://planetarycomputer.microsoft.com/api/data/v1/item/preview.png",
        )
        auth(req)

        self.assertEqual(
            req.url,
            "https://planetarycomputer.microsoft.com/api/data/v1/item/preview.png",
        )
        self.assertEqual(req.headers, {})
        mock_requests_get.assert_not_called()

    @mock.patch(
        "eodag.plugins.authentication.sas_auth.requests.Session.get", autospec=True
    )
    def test_plugins_auth_sasauth_request_error(self, mock_requests_get):
        """SASAuth.authenticate must raise an AuthenticationError if an error occurs"""
        auth_plugin = self.get_auth_plugin("foo_provider")

        auth_plugin.config.credentials = {"apikey": "foo"}

        # mock SAS get request response
        mock_requests_get.side_effect = RequestException()

        # check if returned auth object is an instance of requests.AuthBase
        auth = auth_plugin.authenticate()
        self.assertIsInstance(auth, AuthBase)

        req = mock.Mock(headers={}, url="url")
        with self.assertRaises(AuthenticationError):
            auth(req)

    @mock.patch(
        "eodag.plugins.authentication.sas_auth.requests.Session.get", autospec=True
    )
    def test_plugins_download_http_presign_url(self, mock_requests_get):
        """should create a presigned url to download via HTTP"""
        mock_requests_get.return_value = mock.Mock()
        mock_requests_get.return_value.json.return_value = {
            "href": "http://foo.bar.com/b1/a1/a1.json?sig=t"
        }
        provider = "foo_provider"
        collection = "LANDSAT_C2_L1"
        product = EOProduct(
            provider,
            dict(
                geometry="POINT (0 0)",
                title="dummy_product",
                id="dummy",
            ),
            collection=collection,
        )
        product.assets.update({"a1": {"href": "http://foo.bar.com/b1/a1/a1.json"}})
        product.assets.update({"a2": {"href": "http://foo.bar.com/b1/a2/a2.json"}})

        auth_plugin = self.get_auth_plugin("foo_provider")
        url = auth_plugin.presign_url(product.assets["a1"])
        self.assertEqual("http://foo.bar.com/b1/a1/a1.json?sig=t", url)
        self.assertEqual(
            mock_requests_get.call_args.args[1],
            "http://foo.bar?href=http://foo.bar.com/b1/a1/a1.json",
        )


class TestAuthPluginKeycloakOIDCPasswordAuth(BaseAuthPluginTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        providers = build_provider_configs(
            {
                "foo_provider": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "KeycloakOIDCPasswordAuth",
                        "oidc_config_url": "http://foo.bar/auth/realms/myrealm/.well-known/openid-configuration",
                        "client_id": "baz",
                        "realm": "qux",
                        "client_secret": "1234",
                        "token_provision": "qs",
                        "token_qs_key": "totoken",
                    },
                }
            }
        )
        cls.plugins_manager = make_plugins_manager(providers)
        oidc_config = {
            "authorization_endpoint": "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/auth",
            "token_endpoint": "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/token",
            "jwks_uri": "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/certs",
            "id_token_signing_alg_values_supported": ["RS256", "HS512"],
        }
        with mock.patch(
            "eodag.plugins.authentication.openid_connect.requests.get", autospec=True
        ) as mock_request:
            mock_request.return_value.json.side_effect = [oidc_config, oidc_config]
            plugin_test = cls()
            plugin_test.plugins_manager = cls.plugins_manager
            cls.auth_plugin = cls.get_auth_plugin(plugin_test, "foo_provider")

    def tearDown(self):
        super(TestAuthPluginKeycloakOIDCPasswordAuth, self).tearDown()
        self.auth_plugin.access_token = ""
        self.auth_plugin.refresh_token = ""

    def test_plugins_auth_keycloak_validate_credentials(self):
        """KeycloakOIDCPasswordAuth.validate_credentials must raise exception if not well configured"""
        auth_plugin = self.auth_plugin

        # credentials missing
        self.assertRaises(MisconfiguredError, auth_plugin.validate_config_credentials)

        auth_plugin.config.credentials = {"username": "john"}

        # no error
        auth_plugin.validate_config_credentials()

        # oidc_config_url missing
        oidc_config_url = auth_plugin.config.__dict__.pop("oidc_config_url")
        self.assertRaises(MisconfiguredError, auth_plugin.validate_config_credentials)
        auth_plugin.config.oidc_config_url = oidc_config_url
        # client_id missing
        client_id = auth_plugin.config.__dict__.pop("client_id")
        self.assertRaises(MisconfiguredError, auth_plugin.validate_config_credentials)
        auth_plugin.config.client_id = client_id
        # client_secret missing
        client_secret = auth_plugin.config.__dict__.pop("client_secret")
        self.assertRaises(MisconfiguredError, auth_plugin.validate_config_credentials)
        auth_plugin.config.client_secret = client_secret
        # token_provision missing
        token_provision = auth_plugin.config.__dict__.pop("token_provision")
        self.assertRaises(MisconfiguredError, auth_plugin.validate_config_credentials)
        auth_plugin.config.token_provision = token_provision

        # no error
        auth_plugin.validate_config_credentials()

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCRefreshTokenBase.decode_jwt_token",
        autospec=True,
    )
    def test_plugins_auth_keycloak_authenticate(self, mock_decode):
        """KeycloakOIDCPasswordAuth.authenticate must query and store the token as expected"""
        auth_plugin = self.auth_plugin
        auth_plugin.config.credentials = {"username": "john"}
        mock_decode.return_value = {
            "exp": (now_in_utc() + dt.timedelta(seconds=3600)).timestamp()
        }

        with responses.RequestsMock(assert_all_requests_are_fired=True) as rsps:
            url = "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/token"
            req_kwargs = {
                "client_id": "baz",
                "client_secret": "1234",
                "grant_type": "password",
                "username": "john",
            }
            rsps.add(
                responses.POST,
                url,
                status=200,
                json={"access_token": "obtained-token", "expires_in": 3600},
                match=[responses.matchers.urlencoded_params_matcher(req_kwargs)],
            )

            # check if returned auth object is an instance of requests.AuthBase
            auth = auth_plugin.authenticate()
            self.assertIsInstance(auth, AuthBase)
            self.assertEqual(auth.key, "totoken")
            self.assertEqual(auth.token, "obtained-token")
            self.assertEqual(auth.where, "qs")

        # check that token has been stored
        self.assertEqual(auth_plugin.access_token, "obtained-token")

        # check that stored token is used if available
        auth = auth_plugin.authenticate()
        # check if returned auth object is an instance of requests.AuthBase
        self.assertIsInstance(auth, AuthBase)
        self.assertEqual(auth.key, "totoken")
        self.assertEqual(auth.token, "obtained-token")
        self.assertEqual(auth.where, "qs")

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCRefreshTokenBase.decode_jwt_token",
        autospec=True,
    )
    def test_plugins_auth_keycloak_authenticate_qs(self, mock_decode):
        """KeycloakOIDCPasswordAuth.authenticate must return a AuthBase object that will inject the token in a query-string"""  # noqa
        auth_plugin = self.auth_plugin
        auth_plugin.config.credentials = {"username": "john"}
        mock_decode.return_value = {
            "exp": (now_in_utc() + dt.timedelta(seconds=3600)).timestamp()
        }

        with responses.RequestsMock(assert_all_requests_are_fired=True) as rsps:
            url = "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/token"
            rsps.add(
                responses.POST,
                url,
                status=200,
                json={"access_token": "obtained-token", "expires_in": 3600},
            )

            # check if returned auth object is an instance of requests.AuthBase
            auth = auth_plugin.authenticate()
            self.assertIsInstance(auth, AuthBase)

            # check if query string is integrated to the request
            req = Request("GET", "https://httpbin.org/get").prepare()
            auth(req)
            self.assertEqual(req.url, "https://httpbin.org/get?totoken=obtained-token")

            another_req = Request("GET", "https://httpbin.org/get?baz=qux").prepare()
            auth(another_req)
            self.assertEqual(
                another_req.url,
                "https://httpbin.org/get?baz=qux&totoken=obtained-token",
            )

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCRefreshTokenBase.decode_jwt_token",
        autospec=True,
    )
    def test_plugins_auth_keycloak_authenticate_header(self, mock_decode):
        """KeycloakOIDCPasswordAuth.authenticate must return a AuthBase object that will inject the token in the header"""  # noqa
        auth_plugin = self.auth_plugin
        auth_plugin.config.credentials = {"username": "john"}
        mock_decode.return_value = {
            "exp": (now_in_utc() + dt.timedelta(seconds=3600)).timestamp()
        }

        # backup token_provision and change it to header mode
        token_provision_qs = auth_plugin.config.token_provision
        auth_plugin.config.token_provision = "header"

        with responses.RequestsMock(assert_all_requests_are_fired=True) as rsps:
            url = "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/token"
            rsps.add(
                responses.POST,
                url,
                status=200,
                json={"access_token": "obtained-token", "expires_in": 3600},
            )

            # check if returned auth object is an instance of requests.AuthBase
            auth = auth_plugin.authenticate()
            self.assertIsInstance(auth, AuthBase)

            # check if token header is integrated to the request
            req = Request("GET", "https://httpbin.org/get").prepare()
            auth(req)
            self.assertEqual(req.url, "https://httpbin.org/get")
            self.assertEqual(req.headers, {"Authorization": "Bearer obtained-token"})

            another_req = Request(
                "GET", "https://httpbin.org/get", headers={"existing-header": "value"}
            ).prepare()
            auth(another_req)
            self.assertEqual(
                another_req.headers,
                {"Authorization": "Bearer obtained-token", "existing-header": "value"},
            )

        auth_plugin.config.token_provision = token_provision_qs

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCRefreshTokenBase.decode_jwt_token",
        autospec=True,
    )
    def test_plugins_auth_keycloak_authenticate_use_refresh_token(self, mock_decode):
        """KeycloakOIDCPasswordAuth.authenticate must query and store the token as expected"""
        auth_plugin = self.auth_plugin
        auth_plugin.config.credentials = {"username": "john"}
        mock_decode.return_value = {"exp": now_in_utc().timestamp()}

        with responses.RequestsMock(assert_all_requests_are_fired=True) as rsps:
            url = "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/token"
            req_kwargs = {
                "client_id": "baz",
                "client_secret": "1234",
                "grant_type": "password",
                "username": "john",
            }
            rsps.add(
                responses.POST,
                url,
                status=200,
                json={
                    "access_token": "obtained-token",
                    "expires_in": 0,
                    "refresh_expires_in": 1000,
                    "refresh_token": "abc",
                },
                match=[responses.matchers.urlencoded_params_matcher(req_kwargs)],
            )

            # check if returned auth object is an instance of requests.AuthBase
            auth = auth_plugin.authenticate()
            self.assertIsInstance(auth, AuthBase)
            self.assertEqual(auth.key, "totoken")
            self.assertEqual(auth.token, "obtained-token")
            self.assertEqual(auth.where, "qs")

        # check that token and refresh token have been stored
        self.assertEqual(auth_plugin.access_token, "obtained-token")
        self.assertEqual("abc", auth_plugin.refresh_token)

        # check that stored token is used if new auth request fails
        with responses.RequestsMock(assert_all_requests_are_fired=True) as rsps:
            url = "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/token"
            req_kwargs = {
                "client_id": "baz",
                "client_secret": "1234",
                "grant_type": "refresh_token",
                "refresh_token": "abc",
            }
            rsps.add(
                responses.POST,
                url,
                status=200,
                json={
                    "access_token": "new-token",
                    "expires_in": 0,
                    "refresh_expires_in": 1000,
                    "refresh_token": "abcd",
                },
                match=[responses.matchers.urlencoded_params_matcher(req_kwargs)],
            )

            # check if returned auth object is an instance of requests.AuthBase
            auth = auth_plugin.authenticate()
            self.assertIsInstance(auth, AuthBase)
            self.assertEqual(auth.key, "totoken")
            self.assertEqual(auth.token, "new-token")
            self.assertEqual(auth.where, "qs")


class TestAuthPluginOIDCAuthorizationCodeFlowAuth(BaseAuthPluginTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        providers = build_provider_configs(
            {
                "provider_token_provision_invalid": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "OIDCAuthorizationCodeFlowAuth",
                        "oidc_config_url": "http://auth.foo/auth/realms/myrealm/.well-known/openid-configuration",
                        "token_provision": "invalid",
                    },
                },
                "provider_token_qs_key_missing": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "OIDCAuthorizationCodeFlowAuth",
                        "oidc_config_url": "http://auth.foo/auth/realms/myrealm/.well-known/openid-configuration",
                        "token_provision": "qs",
                    },
                },
                "provider_authentication_uri_missing": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "OIDCAuthorizationCodeFlowAuth",
                        "oidc_config_url": "http://auth.foo/auth/realms/myrealm/.well-known/openid-configuration",
                        "redirect_uri": "http://provider.bar/redirect",
                        "client_id": "provider-bar-id",
                        "user_consent_needed": False,
                        "token_provision": "header",
                        "login_form_xpath": "//form[@id='form-login']",
                        "authentication_uri_source": "config",
                    },
                },
                "provider_user_consent": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "OIDCAuthorizationCodeFlowAuth",
                        "oidc_config_url": "http://auth.foo/auth/realms/myrealm/.well-known/openid-configuration",
                        "redirect_uri": "http://provider.bar/redirect",
                        "client_id": "provider-bar-id",
                        "user_consent_needed": True,
                        "user_consent_form_xpath": "//form[@id='form-user-consent']",
                        "user_consent_form_data": {
                            "const_key": "const_value",
                            "xpath_key": 'xpath(//input[@name="input_name"]/@value)',
                        },
                        "token_exchange_post_data_method": "data",
                        "token_key": "access_token",
                        "token_provision": "header",
                        "login_form_xpath": "//form[@id='form-login']",
                        "authentication_uri_source": "login-form",
                    },
                },
                "provider_client_sercret": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "OIDCAuthorizationCodeFlowAuth",
                        "oidc_config_url": "http://auth.foo/auth/realms/myrealm/.well-known/openid-configuration",
                        "redirect_uri": "http://provider.bar/redirect",
                        "client_id": "provider-bar-id",
                        "client_secret": "this-is-the-secret",
                        "user_consent_needed": False,
                        "token_exchange_post_data_method": "data",
                        "token_key": "access_token",
                        "token_provision": "header",
                        "login_form_xpath": "//form[@id='form-login']",
                        "authentication_uri_source": "login-form",
                    },
                },
                "provider_token_qs_key": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "OIDCAuthorizationCodeFlowAuth",
                        "oidc_config_url": "http://auth.foo/auth/realms/myrealm/.well-known/openid-configuration",
                        "redirect_uri": "http://provider.bar/redirect",
                        "client_id": "provider-bar-id",
                        "user_consent_needed": False,
                        "token_exchange_post_data_method": "data",
                        "token_key": "access_token",
                        "token_provision": "qs",
                        "token_qs_key": "totoken",
                        "login_form_xpath": "//form[@id='form-login']",
                        "authentication_uri_source": "login-form",
                    },
                },
                "provider_token_exchange_params": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "OIDCAuthorizationCodeFlowAuth",
                        "oidc_config_url": "http://auth.foo/auth/realms/myrealm/.well-known/openid-configuration",
                        "redirect_uri": "http://provider.bar/redirect",
                        "client_id": "provider-bar-id",
                        "user_consent_needed": False,
                        "token_exchange_post_data_method": "data",
                        "token_exchange_params": {
                            "redirect_uri": "new_redirect_uri",
                            "client_id": "new_client_id",
                        },
                        "token_key": "access_token",
                        "token_provision": "header",
                        "login_form_xpath": "//form[@id='form-login']",
                        "authentication_uri_source": "login-form",
                    },
                },
                "provider_ok": {
                    "products": {"foo_product": {}},
                    "auth": {
                        "type": "OIDCAuthorizationCodeFlowAuth",
                        "oidc_config_url": "http://auth.foo/auth/realms/myrealm/.well-known/openid-configuration",
                        "redirect_uri": "http://provider.bar/redirect",
                        "client_id": "provider-bar-id",
                        "user_consent_needed": False,
                        "token_exchange_post_data_method": "data",
                        "token_key": "access_token",
                        "token_provision": "header",
                        "login_form_xpath": "//form[@id='form-login']",
                        "authentication_uri_source": "login-form",
                        "additional_login_form_data": {
                            "const_key": "const_value",
                            "xpath_key": 'xpath(//input[@name="input_name"]/@value)',
                        },
                        "exchange_url_error_pattern": {
                            "TERMS_AND_CONDITIONS": "Terms and conditions are not accepted"
                        },
                    },
                },
            }
        )
        cls.plugins_manager = make_plugins_manager(providers)

    def get_auth_plugin(self, provider):
        with mock.patch(
            "eodag.plugins.authentication.openid_connect.requests.get", autospec=True
        ) as mock_request:
            oidc_config = {
                "authorization_endpoint": "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/auth",
                "token_endpoint": "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/token",
                "jwks_uri": "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/certs",
                "id_token_signing_alg_values_supported": ["RS256", "HS512"],
            }
            mock_request.return_value.json.return_value = oidc_config
            auth_plugin = super(
                TestAuthPluginOIDCAuthorizationCodeFlowAuth, self
            ).get_auth_plugin(provider)
            auth_plugin.access_token = ""
            auth_plugin.refresh_token = ""
            auth_plugin.access_token_expiration = datetime.min.replace(
                tzinfo=timezone.utc
            )
            auth_plugin.refresh_token_expiration = datetime.min.replace(
                tzinfo=timezone.utc
            )
            return auth_plugin

    def test_plugins_auth_codeflowauth_validate_credentials(self):
        """OIDCAuthorizationCodeFlowAuth.validate_credentials must raise an error if credentials are not valid"""
        # `token_provision` not valid
        auth_plugin = self.get_auth_plugin("provider_token_provision_invalid")
        auth_plugin.config.credentials = {"foo": "bar"}
        with self.assertRaises(MisconfiguredError) as context:
            auth_plugin.validate_config_credentials()
        self.assertTrue(
            '"token_provision" must be one of "qs", "header", or "basic"'
            in str(context.exception)
        )
        # `token_provision=="qs"` but `token_qs_key` is missing
        auth_plugin = self.get_auth_plugin("provider_token_qs_key_missing")
        auth_plugin.config.credentials = {"foo": "bar"}
        with self.assertRaises(MisconfiguredError) as context:
            auth_plugin.validate_config_credentials()
        self.assertTrue(
            '"qs" must have "token_qs_key" config parameter as well'
            in str(context.exception)
        )
        # Missing credentials
        auth_plugin = self.get_auth_plugin("provider_ok")
        with self.assertRaises(MisconfiguredError) as context:
            auth_plugin.validate_config_credentials()
        self.assertTrue("Missing credentials" in str(context.exception))

    def test_plugins_auth_codeflowauth_validate_credentials_ok(self):
        """OIDCAuthorizationCodeFlowAuth.validate_credentials must be ok on non-empty credentials"""
        auth_plugin = self.get_auth_plugin("provider_ok")

        auth_plugin.config.credentials = {"foo": "bar"}
        auth_plugin.validate_config_credentials()

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCRefreshTokenBase.decode_jwt_token",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth._get_token_with_refresh_token",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth._request_new_token",
        autospec=True,
    )
    def test_plugins_auth_codeflowauth_authenticate_ok(
        self, mock_request_new_token, mock_get_token_with_refresh_token, mock_decode
    ):
        """
        OIDCAuthorizationCodeFlowAuth.authenticate must check if the token is expired, call the correct
        function to get a new one and update the access token, all while considering the authentication
        token's expiration margin.
        """
        auth_plugin = self.get_auth_plugin("provider_ok")
        current_time = now_in_utc()
        json_response = {
            "access_token": "obtained-access-token",
            "expires_in": "3600",
            "refresh_expires_in": "7200",
            "refresh_token": "obtained-refresh-token",
        }
        mock_request_new_token.return_value = json_response
        mock_get_token_with_refresh_token.return_value = json_response
        expiration = current_time + dt.timedelta(
            seconds=float(json_response["expires_in"])
        )
        mock_decode.return_value = {"exp": expiration.timestamp()}

        def _authenticate(
            called_once: mock.Mock, not_called: mock.Mock, access_token: str
        ) -> None:
            auth = auth_plugin.authenticate()
            called_once.assert_called_once()
            not_called.assert_not_called()
            self.assertEqual(auth.token, access_token)
            called_once.reset_mock()
            not_called.reset_mock()

        # No info: first time -> new auth
        _authenticate(
            mock_request_new_token,
            mock_get_token_with_refresh_token,
            json_response["access_token"],
        )
        # Check internal `token_info`` stores the new data
        self.assertEqual(
            auth_plugin.refresh_token,
            json_response["refresh_token"],
        )
        self.assertEqual(
            auth_plugin.access_token,
            json_response["access_token"],
        )
        self.assertEqual(auth_plugin.access_token_expiration, expiration)
        # refresh token expiration is calculated during test execution -> diff to previously
        # stored current time should be > refresh_expires_in (equals for windows due to less precision)
        self.assertGreaterEqual(
            auth_plugin.refresh_token_expiration.timestamp() - current_time.timestamp(),
            7200,
        )

        # Refresh token available but expired and access token expired-> new auth
        auth_plugin.refresh_token = "old-refresh-token"
        auth_plugin.refresh_token_expiration = current_time - dt.timedelta(hours=3)
        auth_plugin.access_token = "old-access-token"
        auth_plugin.access_token_expiration = current_time - dt.timedelta(hours=4)
        _authenticate(
            mock_request_new_token,
            mock_get_token_with_refresh_token,
            json_response["access_token"],
        )

        # Refresh token available but expires in a minute (60s) and access token expired-> new auth
        # 60s = the default time for the config parameter "token_expiration_margin"
        auth_plugin.refresh_token = "old-refresh-token"
        auth_plugin.refresh_token_expiration = current_time + dt.timedelta(seconds=60)
        auth_plugin.access_token = "old-access-token"
        auth_plugin.access_token_expiration = current_time - dt.timedelta(hours=4)
        _authenticate(
            mock_request_new_token,
            mock_get_token_with_refresh_token,
            json_response["access_token"],
        )

        # Refresh token *not* available and access token expired - new auth
        auth_plugin.access_token = "old-access-token"
        auth_plugin.refresh_token = ""
        auth_plugin.access_token_expiration = current_time - dt.timedelta(hours=4)

        _authenticate(
            mock_request_new_token,
            mock_get_token_with_refresh_token,
            json_response["access_token"],
        )

        # Refresh token *not* available and access token expires in a minute (60s)- new auth
        # 60s = the default time for the config parameter "token_expiration_margin"
        auth_plugin.access_token = "old-access-token"
        auth_plugin.refresh_token = ""
        auth_plugin.access_token_expiration = current_time + dt.timedelta(seconds=60)

        _authenticate(
            mock_request_new_token,
            mock_get_token_with_refresh_token,
            json_response["access_token"],
        )

        # Refresh token available and access token expired -> refresh
        auth_plugin.refresh_token = "old-refresh-token"
        auth_plugin.refresh_token_expiration = current_time + dt.timedelta(hours=3)
        auth_plugin.access_token = "old-access-token"
        auth_plugin.access_token_expiration = current_time - dt.timedelta(hours=4)
        _authenticate(
            mock_get_token_with_refresh_token,
            mock_request_new_token,
            json_response["access_token"],
        )

        # Refresh token available and access token expires in a minute (60s)-> refresh
        # 60s = the default time for the config parameter "token_expiration_margin"
        auth_plugin.refresh_token = "old-refresh-token"
        auth_plugin.refresh_token_expiration = current_time + dt.timedelta(hours=3)
        auth_plugin.access_token = "old-access-token"
        auth_plugin.access_token_expiration = current_time + dt.timedelta(seconds=60)
        _authenticate(
            mock_get_token_with_refresh_token,
            mock_request_new_token,
            json_response["access_token"],
        )

        # Both Refresh token and access token expire in a minute (60s)-> new auth
        # 60s = the default time for the config parameter "token_expiration_margin"
        auth_plugin.refresh_token = "old-refresh-token"
        auth_plugin.refresh_token_expiration = current_time + dt.timedelta(seconds=60)
        auth_plugin.access_token = "old-access-token"
        auth_plugin.access_token_expiration = current_time + dt.timedelta(seconds=60)
        _authenticate(
            mock_request_new_token,
            mock_get_token_with_refresh_token,
            json_response["access_token"],
        )

        # Access token not expired -> use already retrieved token
        auth_plugin.refresh_token = "old-refresh-token"
        auth_plugin.refresh_token_expiration = current_time + dt.timedelta(hours=3)
        auth_plugin.access_token = "old-access-token"
        auth_plugin.access_token_expiration = current_time + dt.timedelta(hours=2)
        auth = auth_plugin.authenticate()
        mock_request_new_token.assert_not_called()
        mock_get_token_with_refresh_token.assert_not_called()
        self.assertEqual(auth.token, auth_plugin.access_token)

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCRefreshTokenBase.decode_jwt_token",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth.compute_state",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth.exchange_code_for_token",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth.authenticate_user",
        autospec=True,
    )
    def test_plugins_auth_codeflowauth_authenticate_token_qs_key_ok(
        self,
        mock_authenticate_user,
        mock_exchange_code_for_token,
        mock_compute_state,
        mock_decode,
    ):
        """OIDCAuthorizationCodeFlowAuth.authenticate must return a CodeAuthorizedAuth object with a `key`
        if `token_provision=="qs"`"""
        auth_plugin = self.get_auth_plugin("provider_token_qs_key")
        state = "1234567890123456789012"
        exchange_url = auth_plugin.config.redirect_uri
        json_response = {
            "access_token": "obtained-access-token",
            "expires_in": "3600",
            "refresh_expires_in": "0",
            "refresh_token": "obtained-refresh-token",
        }
        mock_authenticate_user.return_value = mock.Mock(url=exchange_url)
        mock_compute_state.return_value = state
        mock_exchange_code_for_token.return_value = MockResponse(json_response, 200)
        mock_decode.return_value = {
            "exp": (now_in_utc() + dt.timedelta(seconds=3600)).timestamp()
        }

        auth = auth_plugin.authenticate()

        mock_authenticate_user.assert_called_once_with(auth_plugin, state)
        mock_exchange_code_for_token.assert_called_once_with(
            auth_plugin, exchange_url, state
        )
        self.assertIsInstance(auth, CodeAuthorizedAuth)
        self.assertEqual(auth.token, json_response["access_token"])
        self.assertEqual(auth.where, "qs")
        self.assertEqual(auth.key, auth_plugin.config.token_qs_key)

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCRefreshTokenBase.decode_jwt_token",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth._request_new_token",
        autospec=True,
    )
    def test_plugins_auth_codeflowauth_authenticate_basic_ok(
        self,
        mock_request_new_token,
        mock_decode,
    ):
        """OIDCAuthorizationCodeFlowAuth.authenticate must return a basic auth object with the refresh token."""
        auth_plugin = self.get_auth_plugin("provider_ok")
        auth_plugin.config.token_provision = "basic"
        json_response = {
            "access_token": "obtained-access-token",
            "expires_in": "3600",
            "refresh_expires_in": "7200",
            "refresh_token": "obtained-refresh-token",
        }
        mock_request_new_token.return_value = json_response
        mock_decode.return_value = {
            "exp": (now_in_utc() + timedelta(seconds=3600)).timestamp()
        }

        auth = auth_plugin.authenticate()

        self.assertIsInstance(auth, CodeAuthorizedAuth)
        self.assertEqual(auth.token, json_response["access_token"])
        self.assertEqual(auth.where, "basic")
        self.assertEqual(auth.refresh_token, json_response["refresh_token"])

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth.authenticate_user",
        autospec=True,
        return_value=mock.Mock(url="http://foo.bar", text=""),
    )
    def test_plugins_auth_codeflowauth_request_new_token_no_redirect(
        self,
        mock_authenticate_user,
    ):
        """OIDCAuthorizationCodeFlowAuth.request_new_token must raise and error if the provider doesn't redirect
        to `redirect_uri`"""
        auth_plugin = self.get_auth_plugin("provider_ok")
        self.assertRaises(
            AuthenticationError,
            auth_plugin._request_new_token,
        )

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth.compute_state",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth.exchange_code_for_token",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth.authenticate_user",
        autospec=True,
    )
    def test_plugins_auth_codeflowauth_request_new_token_ok(
        self,
        mock_authenticate_user,
        mock_exchange_code_for_token,
        mock_compute_state,
    ):
        """OIDCAuthorizationCodeFlowAuth.request_new_token must return the JSON response from the auth server"""
        auth_plugin = self.get_auth_plugin("provider_ok")
        state = "1234567890123456789012"
        exchange_url = auth_plugin.config.redirect_uri
        json_response = {
            "access_token": "obtained-access-token",
            "expires_in": "3600",
            "refresh_expires_in": "0",
            "refresh_token": "obtained-refresh-token",
        }
        mock_authenticate_user.return_value = mock.Mock(url=exchange_url)
        mock_compute_state.return_value = state
        mock_exchange_code_for_token.return_value.json.return_value = json_response

        resp = auth_plugin._request_new_token()

        mock_authenticate_user.assert_called_once_with(auth_plugin, state)
        mock_exchange_code_for_token.assert_called_once_with(
            auth_plugin, exchange_url, state
        )
        # Check returned value is the server's JSON response
        self.assertEqual(resp, json_response)

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth.grant_user_consent",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth.compute_state",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth.exchange_code_for_token",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth.authenticate_user",
        autospec=True,
    )
    def test_plugins_auth_codeflowauth_request_new_token_user_consent_needed_ok(
        self,
        mock_authenticate_user,
        mock_exchange_code_for_token,
        mock_compute_state,
        mock_grant_user_consent,
    ):
        """OIDCAuthorizationCodeFlowAuth.request_new_token must call `grant_user_consent`
        if `user_consent_needed==True`"""
        auth_plugin = self.get_auth_plugin("provider_user_consent")
        state = "1234567890123456789012"
        exchange_url = auth_plugin.config.redirect_uri
        json_response = {
            "access_token": "obtained-access-token",
            "expires_in": "3600",
            "refresh_expires_in": "0",
            "refresh_token": "obtained-refresh-token",
        }
        mock_authenticate_user.return_value = mock.Mock(
            url=auth_plugin.config.redirect_uri + "/user_consent"
        )
        mock_compute_state.return_value = state
        mock_exchange_code_for_token.return_value = MockResponse(json_response, 200)
        mock_grant_user_consent.return_value = mock.Mock(url=exchange_url)

        resp = auth_plugin._request_new_token()

        mock_authenticate_user.assert_called_once_with(auth_plugin, state)
        mock_grant_user_consent.assert_called_once_with(
            auth_plugin,
            mock_authenticate_user.return_value,
        )
        mock_exchange_code_for_token.assert_called_once_with(
            auth_plugin, exchange_url, state
        )
        self.assertEqual(resp, json_response)

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth.authenticate_user",
        autospec=True,
        return_value=mock.Mock(
            url="http://auth.foo/error?err_code=TERMS_AND_CONDITIONS"
        ),
    )
    def test_plugins_auth_codeflowauth_request_new_token_exchange_url_error_pattern(
        self,
        mock_authenticate_user,
    ):
        """OIDCAuthorizationCodeFlowAuth.request_new_token must raise an error if the exchange URL matches the
        patter `exchange_url_error_pattern`"""
        auth_plugin = self.get_auth_plugin("provider_ok")
        with self.assertRaises(AuthenticationError) as context:
            auth_plugin._request_new_token()
        self.assertEqual(
            "Terms and conditions are not accepted", str(context.exception)
        )

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth.authenticate_user",
        autospec=True,
    )
    def test_plugins_auth_codeflowauth_request_new_token_invalid_authentication(
        self, mock_authenticate_user
    ):
        """OIDCAuthorizationCodeFlowAuth.request_new_token must raise an authentication error if the username
        or password is invalid"""
        auth_plugin = self.get_auth_plugin("provider_ok")

        auth_plugin.config.credentials = {"username": "foo", "password": "bar"}
        auth_plugin.config.redirect_uri = "https://correct.redirect.uri"

        mock_response = MockResponse(json_data={"some": "data"})

        mock_response.url = "https://malicious-site.com/fake-auth"
        mock_response.text = "Invalid username or password"

        mock_authenticate_user.return_value = mock_response

        with self.assertRaises(AuthenticationError):
            auth_plugin._request_new_token()

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth._request_new_token",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.Session.post",
        autospec=True,
    )
    def test_plugins_auth_codeflowauth_get_token_with_refresh_token_ok(
        self,
        mock_requests_post,
        mock_request_new_token,
    ):
        """OIDCAuthorizationCodeFlowAuth.get_token_with_refresh_token must call the token URI with a token refresh
        request and return the JSON response"""
        auth_plugin = self.get_auth_plugin("provider_ok")
        auth_plugin.refresh_token = "old-refresh-token"
        token_data = auth_plugin._prepare_token_post_data(
            {
                "refresh_token": auth_plugin.refresh_token,
                "grant_type": "refresh_token",
            }
        )
        json_response = {
            "access_token": "obtained-access-token",
            "expires_in": "3600",
            "refresh_expires_in": "0",
            "refresh_token": "obtained-refresh-token",
        }
        mock_requests_post.return_value = MockResponse(json_response, 200)

        resp = auth_plugin._get_token_with_refresh_token()
        post_request_kwargs = {
            auth_plugin.config.token_exchange_post_data_method: token_data
        }
        mock_requests_post.assert_called_once_with(
            mock.ANY,
            "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/token",
            timeout=HTTP_REQ_TIMEOUT,
            verify=True,
            **post_request_kwargs,
        )
        mock_request_new_token.assert_not_called()
        self.assertEqual(resp, json_response)

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.OIDCAuthorizationCodeFlowAuth._request_new_token",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.Session.post",
        autospec=True,
    )
    def test_plugins_auth_codeflowauth_get_token_with_refresh_token_http_exception(
        self,
        mock_requests_post,
        mock_request_new_token,
    ):
        """OIDCAuthorizationCodeFlowAuth.get_token_with_refresh_token must call `request_new_token()` if the POST
        request raises an exception other than time out"""
        auth_plugin = self.get_auth_plugin("provider_ok")
        auth_plugin.token_info = {"refresh_token": "old-refresh-token"}
        mock_requests_post.return_value = MockResponse({"err": "message"}, 500)

        auth_plugin._get_token_with_refresh_token()
        mock_request_new_token.assert_called_once()

    @mock.patch(
        "eodag.plugins.authentication.token.requests.Session.post", autospec=True
    )
    def test_plugins_auth_codeflowauth_grant_user_consent(
        self,
        mock_requests_post,
    ):
        """OIDCAuthorizationCodeFlowAuth.grant_user_consent must read the data from the config or from the consent
        form"""
        auth_plugin = self.get_auth_plugin("provider_user_consent")
        authentication_response = mock.Mock()
        authentication_response.text = """
            <html>
                <head></head>
                <body>
                    <form id="form-user-consent" method="post">
                        <input name="input_name" value="additional value" />
                    </form>
                </body>
            </html>
        """

        auth_plugin.grant_user_consent(authentication_response)
        mock_requests_post.assert_called_once_with(
            mock.ANY,
            "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/auth",
            data={"const_key": "const_value", "xpath_key": "additional value"},
            headers=USER_AGENT,
            timeout=HTTP_REQ_TIMEOUT,
            verify=True,
        )

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.Session.post",
        side_effect=[RequestException("network error"), Timeout("timeout error")],
        autospec=True,
    )
    def test_plugins_auth_codeflowauth_grant_user_consent_error(
        self, mock_requests_post
    ):
        """OIDCAuthorizationCodeFlowAuth.grant_user_consent must raise a time out or request error if the POST
        request detects a timeout or request exception"""
        auth_plugin = self.get_auth_plugin("provider_user_consent")
        authentication_response = Response()

        authentication_response._content = b"""
            <html>
                <head></head>
                <body>
                    <form id="form-user-consent" method="post">
                        <input name="input_name" value="additional value" />
                    </form>
                </body>
            </html>
        """

        with self.assertRaises(RequestError):
            auth_plugin.grant_user_consent(authentication_response)

        with self.assertRaises(TimeoutError):
            auth_plugin.grant_user_consent(authentication_response)

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.Session.get",
        autospec=True,
    )
    def test_plugins_auth_codeflowauth_authenticate_user_no_action(
        self,
        mock_requests_get,
    ):
        """OIDCAuthorizationCodeFlowAuth.authenticate_user raise an error if the authentication URI is not available.

        The configuration of the plugin used in this test instructs to retrieve the authentication URI
        from the login form of the authorization server."""
        auth_plugin = self.get_auth_plugin("provider_ok")
        auth_plugin.config.credentials = {"foo": "bar"}

        # Mock get request to the authorization URI (no action attribute in the form)
        mock_requests_get.return_value = mock.Mock()
        mock_requests_get.return_value.text = """
            <html>
                <head></head>
                <body>
                    <form id="form-login" method="post">
                        <input name="username" type="text" />
                        <input name="password" type="password" />
                        <input name="login" type="submit" value="Sign In" />
                    </form>
                </body>
            </html>
        """
        state = "1234567890123456789012"
        self.assertRaises(
            MisconfiguredError,
            auth_plugin.authenticate_user,
            state,
        )

        # First and only request: get the authorization URI
        mock_requests_get.assert_called_once_with(
            mock.ANY,
            "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/auth",
            params={
                "client_id": auth_plugin.config.client_id,
                "response_type": auth_plugin.RESPONSE_TYPE,
                "scope": auth_plugin.SCOPE,
                "state": state,
                "redirect_uri": auth_plugin.config.redirect_uri,
            },
            headers=USER_AGENT,
            timeout=HTTP_REQ_TIMEOUT,
            verify=True,
        )

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.Session.get",
        autospec=True,
    )
    def test_plugins_auth_codeflowauth_authenticate_user_no_authentication_uri(
        self,
        mock_requests_get,
    ):
        """OIDCAuthorizationCodeFlowAuth.authenticate_user raise an error if the authentication URI is not available.

        In this test the authentication URI is in the plugin configuration."""
        auth_plugin = self.get_auth_plugin("provider_authentication_uri_missing")
        auth_plugin.config.credentials = {"foo": "bar"}

        # Mock get request to the authorization URI (no action attribute in the form)
        mock_requests_get.return_value = mock.Mock()
        mock_requests_get.return_value.text = """
            <html>
                <head></head>
                <body>
                    <form id="form-login" method="post">
                        <input name="username" type="text" />
                        <input name="password" type="password" />
                        <input name="login" type="submit" value="Sign In" />
                    </form>
                </body>
            </html>
        """
        state = "1234567890123456789012"
        self.assertRaises(
            MisconfiguredError,
            auth_plugin.authenticate_user,
            state,
        )

        # First and only request: get the authorization URI
        mock_requests_get.assert_called_once_with(
            mock.ANY,
            "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/auth",
            params={
                "client_id": auth_plugin.config.client_id,
                "response_type": auth_plugin.RESPONSE_TYPE,
                "scope": auth_plugin.SCOPE,
                "state": state,
                "redirect_uri": auth_plugin.config.redirect_uri,
            },
            headers=USER_AGENT,
            timeout=HTTP_REQ_TIMEOUT,
            verify=True,
        )

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.Session.post",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.Session.get",
        autospec=True,
    )
    def test_plugins_auth_codeflowauth_authenticate_user_ok(
        self,
        mock_requests_get,
        mock_requests_post,
    ):
        """OIDCAuthorizationCodeFlowAuth.authenticate_user must pass the credentials to the the authentication URI"""
        auth_plugin = self.get_auth_plugin("provider_ok")
        auth_plugin.config.credentials = {"foo": "bar"}

        # Mock get request to the authorization URI
        mock_requests_get.return_value = mock.Mock()
        mock_requests_get.return_value.text = """
            <html>
                <head></head>
                <body>
                    <form id="form-login" method="post" action="http://auth.foo/authentication">
                        <input name="username" type="text" />
                        <input name="password" type="password" />
                        <input name="login" type="submit" value="Sign In" />
                        <input name="input_name" type="hidden" value="additional value" />
                    </form>
                </body>
            </html>
        """
        mock_requests_post.return_value = mock.Mock()
        state = "1234567890123456789012"
        auth_response = auth_plugin.authenticate_user(state)

        # First request: get the authorization URI
        mock_requests_get.assert_called_once_with(
            mock.ANY,
            "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/auth",
            params={
                "client_id": auth_plugin.config.client_id,
                "response_type": auth_plugin.RESPONSE_TYPE,
                "scope": auth_plugin.SCOPE,
                "state": state,
                "redirect_uri": auth_plugin.config.redirect_uri,
            },
            headers=USER_AGENT,
            timeout=HTTP_REQ_TIMEOUT,
            verify=True,
        )
        # Second request: post to the authentication URI
        mock_requests_post.assert_called_once_with(
            mock.ANY,
            "http://auth.foo/authentication",
            data={
                "foo": "bar",
                "const_key": "const_value",
                "xpath_key": "additional value",
            },
            headers=USER_AGENT,
            timeout=HTTP_REQ_TIMEOUT,
            verify=True,
        )
        # authenticate_user returns the authentication response
        self.assertEqual(mock_requests_post.return_value, auth_response)

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.Session.post",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.Session.get",
        autospec=True,
    )
    def test_plugins_auth_codeflowauth_authenticate_user_errors(
        self, mock_requests_get, mock_requests_post
    ):
        """OIDCAuthorizationCodeFlowAuth.authenticate_user must raise a time out or request error if the POST and GET
        requests detect a timeout or request exception"""
        auth_plugin = self.get_auth_plugin("provider_ok")

        state = "onvNjZbMkkjIpbnS"
        auth_plugin.config.credentials = {"username": "foo", "password": "bar"}

        mock_requests_get.side_effect = RequestException("network error")
        with self.assertRaises(RequestError):
            auth_plugin.authenticate_user(state)

        mock_requests_get.side_effect = Timeout("timeout error")
        with self.assertRaises(TimeoutError):
            auth_plugin.authenticate_user(state)

        mock_requests_get.return_value = mock.Mock()
        mock_requests_get.return_value.text = """
            <html>
                <head></head>
                <body>
                    <form id="form-login" method="post" action="/do_login">
                        <input name="username" type="text" />
                        <input name="password" type="password" />
                        <input name="login" type="submit" value="Sign In" />
                    </form>
                </body>
            </html>
        """
        mock_requests_get.side_effect = None

        mock_requests_post.side_effect = RequestException("network error")
        with self.assertRaises(RequestError):
            auth_plugin.authenticate_user(state)

        mock_requests_post.side_effect = Timeout("timeout error")
        with self.assertRaises(TimeoutError):
            auth_plugin.authenticate_user(state)

    def test_plugins_auth_codeflowauth_exchange_code_for_token_state_mismatch(
        self,
    ):
        """OIDCAuthorizationCodeFlowAuth.exchange_code_for_token must raise an error if the returned state is
        mismatched"""
        auth_plugin = self.get_auth_plugin("provider_ok")
        auth_plugin.config.credentials = {"foo": "bar"}

        state = "1234567890123456789012"
        authorized_url = f"{auth_plugin.config.redirect_uri}?state=mismatch"
        self.assertRaises(
            AuthenticationError,
            auth_plugin.exchange_code_for_token,
            authorized_url,
            state,
        )

    def test_plugins_auth_codeflowauth_exchange_code_for_token_missing_state_or_code(
        self,
    ):
        """Missing callback parameters raise AuthenticationError, not KeyError."""
        auth_plugin = self.get_auth_plugin("provider_ok")
        auth_plugin.config.credentials = {"foo": "bar"}

        with mock.patch.object(auth_plugin.session, "post") as mock_post:
            with self.assertRaisesRegex(AuthenticationError, "missing the state"):
                auth_plugin.exchange_code_for_token(
                    auth_plugin.config.redirect_uri, "expected-state"
                )
            with self.assertRaisesRegex(
                AuthenticationError, "missing the authorization code"
            ):
                auth_plugin.exchange_code_for_token(
                    f"{auth_plugin.config.redirect_uri}?state=expected-state",
                    "expected-state",
                )
        mock_post.assert_not_called()

    def test_plugins_auth_codeflowauth_exchange_code_for_token_oauth_error(
        self,
    ):
        """Report OAuth callback errors and their description without exchanging a code."""
        auth_plugin = self.get_auth_plugin("provider_ok")
        auth_plugin.config.credentials = {"foo": "bar"}
        authorized_url = (
            f"{auth_plugin.config.redirect_uri}?state=expected-state"
            "&error=access_denied&error_description=User+denied+access"
        )

        with mock.patch.object(auth_plugin.session, "post") as mock_post:
            with self.assertRaisesRegex(
                AuthenticationError,
                "access_denied.*User denied access",
            ):
                auth_plugin.exchange_code_for_token(authorized_url, "expected-state")
        mock_post.assert_not_called()

    @mock.patch(
        "eodag.plugins.authentication.token.requests.Session.post", autospec=True
    )
    def test_plugins_auth_codeflowauth_exchange_code_for_token_ok(
        self,
        mock_requests_post,
    ):
        """OIDCAuthorizationCodeFlowAuth.exchange_code_for_token must post to the `token_uri` the authorization code
        and the state"""
        auth_plugin = self.get_auth_plugin("provider_ok")
        mock_requests_post.return_value = mock.Mock()
        json_response = {
            "access_token": "obtained-access-token",
            "expires_in": "3600",
            "refresh_expires_in": "0",
            "refresh_token": "obtained-refresh-token",
        }
        mock_requests_post.return_value = MockResponse(json_response, 200)
        state = "1234567890123456789012"
        auth_code = "code_abcde"
        authorized_url = (
            f"{auth_plugin.config.redirect_uri}?state={state}&code={auth_code}"
        )
        auth_plugin.config.credentials = {"foo": "bar"}

        response = auth_plugin.exchange_code_for_token(authorized_url, state)
        self.assertEqual(response.json()["access_token"], json_response["access_token"])
        mock_requests_post.assert_called_once_with(
            mock.ANY,
            "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/token",
            headers=USER_AGENT,
            timeout=HTTP_REQ_TIMEOUT,
            data={
                "redirect_uri": auth_plugin.config.redirect_uri,
                "client_id": auth_plugin.config.client_id,
                "code": auth_code,
                "state": state,
                "grant_type": "authorization_code",
            },
            verify=True,
        )

    @mock.patch(
        "eodag.plugins.authentication.token.requests.Session.post", autospec=True
    )
    def test_plugins_auth_codeflowauth_exchange_code_for_token_client_secret_ok(
        self,
        mock_requests_post,
    ):
        """OIDCAuthorizationCodeFlowAuth.exchange_code_for_token must authenticated with a BASIC Auth if the
        `client_secret` is known"""
        auth_plugin = self.get_auth_plugin("provider_client_sercret")
        mock_requests_post.return_value = mock.Mock()
        json_response = {
            "access_token": "obtained-access-token",
            "expires_in": "3600",
            "refresh_expires_in": "0",
            "refresh_token": "obtained-refresh-token",
        }
        mock_requests_post.return_value = MockResponse(json_response, 200)
        state = "1234567890123456789012"
        auth_code = "code_abcde"
        authorized_url = (
            f"{auth_plugin.config.redirect_uri}?state={state}&code={auth_code}"
        )
        auth_plugin.config.credentials = {"foo": "bar"}

        response = auth_plugin.exchange_code_for_token(authorized_url, state)
        self.assertEqual(response.json()["access_token"], json_response["access_token"])
        mock_requests_post.assert_called_once_with(
            mock.ANY,
            "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/token",
            headers=USER_AGENT,
            timeout=HTTP_REQ_TIMEOUT,
            data={
                "redirect_uri": auth_plugin.config.redirect_uri,
                "client_id": auth_plugin.config.client_id,
                "auth": (
                    auth_plugin.config.client_id,
                    auth_plugin.config.client_secret,
                ),
                "client_secret": auth_plugin.config.client_secret,
                "code": auth_code,
                "state": state,
                "grant_type": "authorization_code",
            },
            verify=True,
        )

    @mock.patch(
        "eodag.plugins.authentication.token.requests.Session.post", autospec=True
    )
    def test_plugins_auth_codeflowauth_exchange_code_for_token_exchange_params_ok(
        self,
        mock_requests_post,
    ):
        """OIDCAuthorizationCodeFlowAuth.exchange_code_for_token must update the POST params if necessary"""
        auth_plugin = self.get_auth_plugin("provider_token_exchange_params")

        mock_requests_post.return_value = mock.Mock()
        json_response = {
            "access_token": "obtained-access-token",
            "expires_in": "3600",
            "refresh_expires_in": "0",
            "refresh_token": "obtained-refresh-token",
        }
        mock_requests_post.return_value = MockResponse(json_response, 200)
        state = "1234567890123456789012"
        auth_code = "code_abcde"
        authorized_url = (
            f"{auth_plugin.config.redirect_uri}?state={state}&code={auth_code}"
        )
        auth_plugin.config.credentials = {"foo": "bar"}

        response = auth_plugin.exchange_code_for_token(authorized_url, state)
        self.assertEqual(response.json()["access_token"], json_response["access_token"])
        mock_requests_post.assert_called_once_with(
            mock.ANY,
            "http://foo.bar/auth/realms/myrealm/protocol/openid-connect/token",
            headers=USER_AGENT,
            timeout=HTTP_REQ_TIMEOUT,
            data={
                auth_plugin.config.token_exchange_params[
                    "redirect_uri"
                ]: auth_plugin.config.redirect_uri,
                auth_plugin.config.token_exchange_params[
                    "client_id"
                ]: auth_plugin.config.client_id,
                "code": auth_code,
                "state": state,
                "grant_type": "authorization_code",
            },
            verify=True,
        )

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.Session.post",
        side_effect=[RequestException("network error"), Timeout("timeout error")],
        autospec=True,
    )
    def test_plugins_auth_codeflowauth_exchange_code_for_token_error(
        self, mock_requests_post
    ):
        """OIDCAuthorizationCodeFlowAuth.exchange_code_for_token must raise a time out or request error if the POST
        request detects a timeout or request exception"""
        auth_plugin = self.get_auth_plugin("provider_user_consent")

        authorized_url = "https://foo.eu?state=onvNjZbMkkjIpbnS&code=2ce1c24c"
        state = "onvNjZbMkkjIpbnS"

        with self.assertRaises(RequestError):
            auth_plugin.exchange_code_for_token(authorized_url, state)

        with self.assertRaises(TimeoutError):
            auth_plugin.exchange_code_for_token(authorized_url, state)


class TestAuthPluginOIDCAuthorizationCodeFlowAuthPKCE(unittest.TestCase):
    """Test PKCE and token handling for the authorization-code plugin."""

    def setUp(self):
        """Build an isolated plugin using dummy credentials and test endpoints."""
        self.config = PluginConfig.from_mapping(
            {
                "type": "OIDCAuthorizationCodeFlowAuth",
                "oidc_config_url": "https://auth.test/discovery",
                "token_endpoint_override": "https://auth.test/oauth/token",
                "client_id": "public-client",
                "allowed_audiences": ["public-client"],
                "redirect_uri": "https://api.test/cli",
                "pkce": True,
                "refresh_token_lifetime": 30,
                "token_provision": "header",
                "token_exchange_post_data_method": "data",
                "user_consent_needed": False,
                "login_form_xpath": "//form[@id='fm1']",
                "authentication_uri_source": "config",
                "authentication_uri": "https://auth.test/login",
                "additional_login_form_data": {
                    "execution": "xpath(.//input[@name='execution']/@value)",
                    "_eventId": "xpath(.//input[@name='_eventId']/@value)",
                },
                "credentials": {"username": "test-user", "password": "test-password"},
            }
        )
        self.discovery = {
            "authorization_endpoint": "https://auth.test/authorize",
            "token_endpoint": "https://auth.test/discovered/token",
            "jwks_uri": "https://auth.test/jwks",
            "id_token_signing_alg_values_supported": ["HS256"],
        }
        with mock.patch(
            "eodag.plugins.authentication.openid_connect.requests.get"
        ) as discovery_get:
            discovery_get.return_value.json.return_value = self.discovery
            self.plugin = OIDCAuthorizationCodeFlowAuth("test-provider", self.config)
        self.addCleanup(self.plugin.session.close)

    def login_response(self):
        """Return a minimal login form with hidden fields."""
        return mock.Mock(
            text='<form id="fm1"><input name="execution" value="execution-id"/>'
            '<input name="_eventId" value="submit"/></form>'
        )

    def remove_config_key_temporarily(self, key):
        """Restore a temporarily removed config key at test cleanup."""
        value = self.config.__dict__.pop(key)
        self.addCleanup(self.config.__dict__.__setitem__, key, value)

    def test_pkce_authentication_and_refresh(self):
        """Exercise PKCE, JWT validation, and refresh-token rotation."""
        signing_key = "a-test-signing-key-with-at-least-32-bytes"  # gitleaks:allow
        expiration = datetime.now(timezone.utc) + timedelta(hours=8)
        token = jwt.encode(
            {"exp": expiration, "aud": "public-client"}, signing_key, algorithm="HS256"
        )

        def post(url, **kwargs):
            if url == self.config.authentication_uri:
                self.assertEqual(kwargs["data"]["execution"], "execution-id")
                self.assertEqual(kwargs["data"]["_eventId"], "submit")
                self.assertEqual(kwargs["data"]["username"], "test-user")
                self.assertEqual(kwargs["data"]["password"], "test-password")
                state = mock_session_get.call_args.kwargs["params"]["state"]
                return mock.Mock(
                    url=self.config.redirect_uri
                    + "?"
                    + urlencode({"code": "authorization-code", "state": state})
                )
            self.assertEqual(url, self.config.token_endpoint_override)
            data = kwargs["data"]
            if data["grant_type"] == "authorization_code":
                verifier = data["code_verifier"]
                self.assertGreaterEqual(len(verifier), 43)
                self.assertLessEqual(len(verifier), 128)
                params = mock_session_get.call_args.kwargs["params"]
                self.assertEqual(params["code_challenge_method"], "S256")
                self.assertEqual(
                    params["code_challenge"],
                    base64.urlsafe_b64encode(
                        hashlib.sha256(verifier.encode("ascii")).digest()
                    )
                    .decode("ascii")
                    .rstrip("="),
                )
                refresh_token = "first-refresh"
            else:
                self.assertEqual(data["grant_type"], "refresh_token")
                self.assertEqual(data["refresh_token"], "first-refresh")
                self.assertNotIn("code_verifier", data)
                refresh_token = "rotated-refresh"
            return mock.Mock(
                json=lambda: {
                    "access_token": token,
                    "refresh_token": refresh_token,
                    "expires_in": 28800,
                }
            )

        with (
            mock.patch.object(
                self.plugin.session, "get", return_value=self.login_response()
            ) as mock_session_get,
            mock.patch.object(
                self.plugin.session, "post", side_effect=post
            ) as mock_session_post,
            mock.patch.object(
                self.plugin.jwks_client,
                "get_signing_key_from_jwt",
                return_value=mock.Mock(key=signing_key),
            ),
        ):
            before = datetime.now(timezone.utc)
            auth = self.plugin.authenticate()
            self.assertEqual(auth.token, token)
            self.assertIsNone(self.plugin._code_verifier)
            self.assertGreaterEqual(
                self.plugin.refresh_token_expiration, before + timedelta(days=30)
            )
            self.plugin.authenticate()
            self.assertEqual(mock_session_post.call_count, 2)
            self.plugin.access_token_expiration = before - timedelta(seconds=1)
            self.plugin.authenticate()
            self.assertEqual(self.plugin.refresh_token, "rotated-refresh")
            self.assertEqual(mock_session_get.call_count, 1)
            self.assertEqual(mock_session_post.call_count, 3)

    def test_pkce_verifier_is_fresh_for_each_authorization(self):
        """Create a fresh verifier for every authorization attempt."""
        with mock.patch.object(
            self.plugin.session, "get", return_value=mock.Mock(text="<html/>")
        ):
            self.plugin.authenticate_user("first-state")
            first = self.plugin._code_verifier
            self.plugin.authenticate_user("second-state")
            self.assertNotEqual(first, self.plugin._code_verifier)

    def test_pkce_disabled_by_default(self):
        """Support authorization-code providers that do not require PKCE."""
        self.remove_config_key_temporarily("pkce")
        with (
            mock.patch.object(
                self.plugin.session, "get", return_value=mock.Mock(text="<html/>")
            ) as get,
            mock.patch.object(self.plugin.session, "post") as post,
        ):
            self.plugin.authenticate_user("state")
            self.assertNotIn("code_challenge", get.call_args.kwargs["params"])
            self.plugin.exchange_code_for_token(
                self.config.redirect_uri + "?code=code&state=state", "state"
            )
            self.assertNotIn("code_verifier", post.call_args.kwargs["data"])

    def test_pkce_missing_verifier_rejected(self):
        """Reject code exchange if PKCE is enabled but no verifier exists."""
        with mock.patch.object(self.plugin.session, "post") as post:
            with self.assertRaisesRegex(AuthenticationError, "Missing PKCE verifier"):
                self.plugin.exchange_code_for_token(
                    self.config.redirect_uri + "?code=code&state=state", "state"
                )
            post.assert_not_called()

    def test_pkce_state_mismatch_rejected(self):
        """Reject state mismatch and clear the verifier when PKCE is enabled."""
        self.plugin._code_verifier = "test-verifier"
        with mock.patch.object(self.plugin.session, "post") as post:
            with self.assertRaises(AuthenticationError):
                self.plugin.exchange_code_for_token(
                    self.config.redirect_uri + "?code=code&state=wrong", "state"
                )
            post.assert_not_called()
        self.assertIsNone(self.plugin._code_verifier)

    def test_pkce_verifier_cleared_on_exchange_error(self):
        """Clear the verifier if code exchange fails."""
        self.plugin._code_verifier = "test-verifier"
        with mock.patch.object(
            self.plugin.session, "post", side_effect=requests.ConnectionError
        ):
            with self.assertRaises(RequestError):
                self.plugin.exchange_code_for_token(
                    self.config.redirect_uri + "?code=code&state=state", "state"
                )
        self.assertIsNone(self.plugin._code_verifier)

    def test_discovered_endpoint_used_without_override(self):
        """Fall back to the discovered endpoint when there is no override."""
        self.remove_config_key_temporarily("token_endpoint_override")
        with mock.patch.object(
            OIDCAuthorizationCodeFlowAuth,
            "_get_oidc_endpoints",
            return_value=self.discovery,
        ):
            plugin = OIDCAuthorizationCodeFlowAuth("test-provider", self.config)
        self.addCleanup(plugin.session.close)
        self.assertEqual(plugin.token_endpoint, self.discovery["token_endpoint"])

    def test_refresh_lifetime_response_overrides_fallback(self):
        """Honor explicit refresh lifetimes in responses, including zero."""
        for value in (0, "0", 7200, "7200"):
            with self.subTest(value=value):
                self.plugin.access_token = ""
                self.plugin.refresh_token = ""
                before = datetime.now(timezone.utc)
                with (
                    mock.patch.object(
                        self.plugin,
                        "_request_new_token",
                        return_value={
                            "access_token": "token",
                            "refresh_token": "refresh",
                            "refresh_expires_in": value,
                        },
                    ),
                    mock.patch.object(
                        self.plugin,
                        "decode_jwt_token",
                        return_value={"exp": (before + timedelta(hours=1)).timestamp()},
                    ),
                ):
                    self.plugin.authenticate()
                self.assertGreaterEqual(
                    self.plugin.refresh_token_expiration,
                    before + timedelta(seconds=int(value)),
                )
                self.assertLessEqual(
                    self.plugin.refresh_token_expiration,
                    datetime.now(timezone.utc) + timedelta(seconds=int(value)),
                )

    def test_missing_refresh_lifetime_uses_default_fallback(self):
        """Use the configured estimate when a response omits token lifetime."""
        self.remove_config_key_temporarily("refresh_token_lifetime")
        before = datetime.now(timezone.utc)
        with (
            mock.patch.object(
                self.plugin,
                "_request_new_token",
                return_value={"access_token": "token", "refresh_token": "refresh"},
            ),
            mock.patch.object(
                self.plugin,
                "decode_jwt_token",
                return_value={"exp": (before + timedelta(hours=1)).timestamp()},
            ),
        ):
            self.plugin.authenticate()
        self.assertGreaterEqual(
            self.plugin.refresh_token_expiration, before + timedelta(days=1000)
        )

    def test_wrong_audience_still_rejected(self):
        """Keep JWT audience validation enabled for configured audiences."""
        signing_key = "a-test-signing-key-with-at-least-32-bytes"  # gitleaks:allow
        token = jwt.encode(
            {
                "aud": "other-client",
                "exp": datetime.now(timezone.utc) + timedelta(hours=1),
            },
            signing_key,
            algorithm="HS256",
        )
        with mock.patch.object(
            self.plugin.jwks_client,
            "get_signing_key_from_jwt",
            return_value=mock.Mock(key=signing_key),
        ):
            with self.assertRaises(AuthenticationError):
                self.plugin.decode_jwt_token(token)
