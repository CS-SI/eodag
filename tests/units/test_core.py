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

import copy
import datetime as dt
import glob
import json
import logging
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
import yaml
from concurrent.futures import ThreadPoolExecutor
from lxml import html
from pydantic import ValidationError as PydanticValidationError
from requests import RequestException
from shapely import wkt
from shapely.geometry import LineString, MultiPolygon, Polygon

from eodag import __version__ as eodag_version
from eodag.api.collection import Collection, CollectionsDict, CollectionsList
from eodag.databases.sqlite import SQLiteDatabase
from eodag.plugins.manager import PluginManager
from eodag.types.queryables import QueryablesDict
from eodag.utils import GENERIC_COLLECTION
from eodag.utils.exceptions import ValidationError
from eodag.utils.yaml import cached_yaml_load_all
from tests import TEST_RESOURCES_PATH, TEST_RESOURCES_PROVIDERS_PATH
from tests.context import (
    DEFAULT_LIMIT,
    DEFAULT_MAX_LIMIT,
    AuthenticationError,
    CommonQueryables,
    EODataAccessGateway,
    EOProduct,
    MisconfiguredError,
    NoMatchingCollection,
    PluginImplementationError,
    Provider,
    ProviderConfig,
    Queryables,
    RequestError,
    SearchResult,
    UnsupportedProvider,
    get_geometry_from_various,
    load_provider_configs,
    makedirs,
    mock,
    model_fields_to_annotated,
)
from tests.utils import write_eodag_conf_with_fake_credentials


class TestUserConfTemplate(unittest.TestCase):
    def test_user_conf_template_keeps_priority_and_credentials(self):
        """The user configuration template should not include runtime settings."""
        from importlib.resources import files as res_files

        template_path = res_files("eodag") / "resources" / "user_conf_template.yml"
        with template_path.open(encoding="utf-8") as file:
            user_conf = yaml.safe_load(file)

        for provider_conf in user_conf.values():
            self.assertIn("priority", provider_conf)
            self.assertTrue(
                set(provider_conf).issubset(
                    {"priority", "auth", "search_auth", "download_auth", "api"}
                )
            )
            if "api" in provider_conf:
                self.assertEqual(set(provider_conf["api"]), {"credentials"})


class TestQueryablesDict(unittest.TestCase):
    def test_queryables_dict_get_model_json_schema_ecmwf_date(self):
        """ECMWF date bounds remain in the schema without restricting valid subranges."""
        from typing import Annotated, Literal

        from pydantic import AliasChoices, Field

        date_field = Field(
            validation_alias=AliasChoices("ecmwf:date", "date"),
            serialization_alias="ecmwf:date",
            title="Date",
            description="date formatted like yyyy-mm-dd/yyyy-mm-dd",
        )
        date_field.metadata.append("json_schema_required")
        queryables = QueryablesDict(
            ecmwf_date=Annotated[
                Literal["2004-01-01/2026-10-08", "2004-02-01/2026-10-08"],
                date_field,
            ],
        )

        for by_alias in (False, True):
            with self.subTest(by_alias=by_alias):
                schema = queryables.get_model_json_schema(by_alias=by_alias)
                key = "ecmwf:date" if by_alias else "ecmwf_date"
                self.assertEqual(schema["required"], [key])
                self.assertEqual(
                    schema["properties"][key],
                    {
                        "description": "date formatted like yyyy-mm-dd/yyyy-mm-dd",
                        "enum": ["2004-01-01/2026-10-08", "2004-02-01/2026-10-08"],
                        "title": "Date",
                        "type": "string",
                    },
                )

        model = queryables.get_model()
        for alias in ("ecmwf:date", "date"):
            self.assertEqual(
                model.model_validate({alias: "2026-10-01/2026-10-02"}).ecmwf_date,
                "2026-10-01/2026-10-02",
            )
        with self.assertRaises(PydanticValidationError):
            model.model_validate({"ecmwf:date": "2026-10-09"})

    def test_queryables_dict_required_aliases(self):
        """Required names follow property names in both JSON schema modes."""
        from typing import Annotated

        from pydantic import AliasChoices, AliasPath, Field

        queryables = QueryablesDict(
            simple=Annotated[
                str, Field("default", alias="simple:alias"), "json_schema_required"
            ],
            choices=Annotated[
                str,
                Field(
                    "default",
                    validation_alias=AliasChoices(
                        AliasPath("nested", "value"), "input"
                    ),
                    serialization_alias="output",
                ),
                "json_schema_required",
            ],
            path=Annotated[
                str,
                Field("default", validation_alias=AliasPath("path:alias")),
                "json_schema_required",
            ],
        )
        model = queryables.get_model()
        for by_alias in (False, True):
            for mode in ("validation", "serialization"):
                with self.subTest(by_alias=by_alias, mode=mode):
                    schema = model.model_json_schema(by_alias=by_alias, mode=mode)
                    expected = {"simple", "choices", "path"}
                    if by_alias:
                        expected = {
                            "simple:alias",
                            "input" if mode == "validation" else "output",
                            "path",
                        }
                    self.assertEqual(set(schema["required"]), expected)
                    self.assertEqual(set(schema["properties"]), expected)


class TestCoreBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Mock home and eodag conf directory to tmp dir
        cls.tmp_home_dir = TemporaryDirectory()
        cls.expanduser_mock = mock.patch(
            "os.path.expanduser", autospec=True, return_value=cls.tmp_home_dir.name
        )
        cls.expanduser_mock.start()
        # Use a fresh in-memory SQLite DB (faster and isolated between tests)
        cls.sqlite_mock = mock.patch(
            "eodag.api.core.SQLiteDatabase",
            side_effect=lambda db_path: SQLiteDatabase(":memory:"),
        )
        cls.sqlite_mock.start()

        # create eodag conf dir in tmp home dir
        eodag_conf_dir = os.path.join(cls.tmp_home_dir.name, ".config", "eodag")
        os.makedirs(eodag_conf_dir, exist_ok=False)
        # use empty config file with fake credentials in order to have full
        # list for tests and prevent providers to be disabled
        write_eodag_conf_with_fake_credentials(
            os.path.join(eodag_conf_dir, "eodag.yml")
        )

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        # stop Mock and remove tmp config dir
        cls.sqlite_mock.stop()
        cls.expanduser_mock.stop()
        cls.tmp_home_dir.cleanup()
        # reset logging
        logger = logging.getLogger("eodag")
        logger.handlers = []
        logger.level = 0


class TestCore(TestCoreBase):
    SUPPORTED_COLLECTIONS = {
        "AERIS_IAGOS": ["dedl"],
        "AG_ERA5": ["cop_cds", "wekeo_ecmwf"],
        "CAMS_GAC_FORECAST": ["cop_ads", "dedl", "wekeo_ecmwf"],
        "CAMS_EU_AIR_QUALITY_FORECAST": ["cop_ads", "dedl", "wekeo_ecmwf"],
        "CAMS_GFE_GFAS": ["cop_ads", "dedl", "wekeo_ecmwf"],
        "CAMS_GRF": ["cop_ads", "dedl", "wekeo_ecmwf"],
        "CAMS_GRF_AUX": ["cop_ads", "dedl", "wekeo_ecmwf"],
        "CAMS_SOLAR_RADIATION": ["cop_ads", "dedl", "wekeo_ecmwf"],
        "CAMS_GREENHOUSE_EGG4_MONTHLY": ["cop_ads", "dedl", "wekeo_ecmwf"],
        "CAMS_GREENHOUSE_EGG4": ["cop_ads", "dedl", "wekeo_ecmwf"],
        "CAMS_GREENHOUSE_INVERSION": ["cop_ads", "dedl", "wekeo_ecmwf"],
        "CAMS_GLOBAL_EMISSIONS": ["cop_ads", "dedl", "wekeo_ecmwf"],
        "CAMS_EAC4": ["cop_ads", "dedl", "wekeo_ecmwf"],
        "CAMS_EAC4_MONTHLY": ["cop_ads", "dedl", "wekeo_ecmwf"],
        "CAMS_EU_AIR_QUALITY_RE": ["cop_ads", "dedl", "wekeo_ecmwf"],
        "CBERS4_AWFI_L2": ["aws_eos"],
        "CBERS4_AWFI_L4": ["aws_eos"],
        "CBERS4_MUX_L2": ["aws_eos"],
        "CBERS4_MUX_L4": ["aws_eos"],
        "CBERS4_PAN10M_L2": ["aws_eos"],
        "CBERS4_PAN10M_L4": ["aws_eos"],
        "CBERS4_PAN5M_L2": ["aws_eos"],
        "CBERS4_PAN5M_L4": ["aws_eos"],
        "CLMS_CORINE": ["dedl", "wekeo_main"],
        "CLMS_GLO_DMP_333M": ["dedl", "wekeo_main"],
        "CLMS_GLO_FAPAR_333M": ["dedl", "wekeo_main"],
        "CLMS_GLO_FCOVER_333M": ["dedl", "wekeo_main"],
        "CLMS_GLO_GDMP_333M": ["dedl", "wekeo_main"],
        "CLMS_GLO_LAI_333M": ["dedl", "wekeo_main"],
        "CLMS_GLO_NDVI_1KM_LTS": ["dedl", "wekeo_main"],
        "CLMS_GLO_NDVI_333M": ["dedl", "wekeo_main"],
        "CLMS_HRVPP_ST": ["wekeo_main"],
        "CLMS_HRVPP_ST_LAEA": ["wekeo_main"],
        "CLMS_HRVPP_VPP": ["wekeo_main"],
        "CLMS_HRVPP_VPP_LAEA": ["wekeo_main"],
        "COP_DEM_GLO30_DGED": [
            "creodias",
            "creodias_s3",
            "dedl",
            "earth_search",
            "wekeo_main",
        ],
        "COP_DEM_GLO30_DTED": ["creodias", "creodias_s3", "dedl", "wekeo_main"],
        "COP_DEM_GLO90_DGED": [
            "creodias",
            "creodias_s3",
            "dedl",
            "earth_search",
            "wekeo_main",
        ],
        "COP_DEM_GLO90_DTED": ["creodias", "creodias_s3", "dedl", "wekeo_main"],
        "DT_EXTREMES": ["dedl", "dedt_lumi"],
        "DT_CLIMATE_G2_CONT_IFS_NEMO_DAILY_HIGH": ["dedl"],
        "DT_CLIMATE_G2_CONT_IFS_NEMO_HOURLY_HIGH_MAPS": ["dedl"],
        "DT_CLIMATE_G2_CONT_IFS_NEMO_HOURLY_HIGH_TIMESERIES": ["dedl"],
        "DT_CLIMATE_G2_CONT_IFS_NEMO_HOURLY_STANDARD": ["dedl"],
        "DT_CLIMATE_G2_CONT_ICON_DAILY_HIGH": ["dedl"],
        "DT_CLIMATE_G2_CONT_ICON_HOURLY_HIGH_MAPS": ["dedl"],
        "DT_CLIMATE_G2_CONT_ICON_HOURLY_HIGH_TIMESERIES": ["dedl"],
        "DT_CLIMATE_G2_CONT_ICON_HOURLY_STANDARD": ["dedl"],
        "DT_CLIMATE_G2_CONT_IFS_FESOM_DAILY_HIGH": ["dedl"],
        "DT_CLIMATE_G2_CONT_IFS_FESOM_HOURLY_HIGH_MAPS": ["dedl"],
        "DT_CLIMATE_G2_CONT_IFS_FESOM_HOURLY_HIGH_TIMESERIES": ["dedl"],
        "DT_CLIMATE_G2_CONT_IFS_FESOM_HOURLY_STANDARD": ["dedl"],
        "DT_CLIMATE_G2_HIST_ICON_DAILY_HIGH": ["dedl"],
        "DT_CLIMATE_G2_HIST_ICON_HOURLY_HIGH_MAPS": ["dedl"],
        "DT_CLIMATE_G2_HIST_ICON_HOURLY_HIGH_TIMESERIES": ["dedl"],
        "DT_CLIMATE_G2_HIST_ICON_HOURLY_STANDARD": ["dedl"],
        "DT_CLIMATE_G2_HIST_IFS_FESOM_DAILY_HIGH": ["dedl"],
        "DT_CLIMATE_G2_HIST_IFS_FESOM_HOURLY_HIGH_MAPS": ["dedl"],
        "DT_CLIMATE_G2_HIST_IFS_FESOM_HOURLY_HIGH_TIMESERIES": ["dedl"],
        "DT_CLIMATE_G2_HIST_IFS_FESOM_HOURLY_STANDARD": ["dedl"],
        "DT_CLIMATE_G2_HIST_IFS_NEMO_DAILY_HIGH": ["dedl"],
        "DT_CLIMATE_G2_HIST_IFS_NEMO_HOURLY_HIGH_MAPS": ["dedl"],
        "DT_CLIMATE_G2_HIST_IFS_NEMO_HOURLY_HIGH_TIMESERIES": ["dedl"],
        "DT_CLIMATE_G2_HIST_IFS_NEMO_HOURLY_STANDARD": ["dedl"],
        "DT_CLIMATE_G2_SSP3_7_0_ICON_DAILY_HIGH": ["dedl"],
        "DT_CLIMATE_G2_SSP3_7_0_ICON_HOURLY_HIGH_MAPS": ["dedl"],
        "DT_CLIMATE_G2_SSP3_7_0_ICON_HOURLY_HIGH_TIMESERIES": ["dedl"],
        "DT_CLIMATE_G2_SSP3_7_0_ICON_HOURLY_STANDARD": ["dedl"],
        "DT_CLIMATE_G2_SSP3_7_0_IFS_FESOM_DAILY_HIGH": ["dedl"],
        "DT_CLIMATE_G2_SSP3_7_0_IFS_FESOM_HOURLY_HIGH_MAPS": ["dedl"],
        "DT_CLIMATE_G2_SSP3_7_0_IFS_FESOM_HOURLY_HIGH_TIMESERIES": ["dedl"],
        "DT_CLIMATE_G2_SSP3_7_0_IFS_FESOM_HOURLY_STANDARD": ["dedl"],
        "DT_CLIMATE_G2_SSP3_7_0_IFS_NEMO_DAILY_HIGH": ["dedl"],
        "DT_CLIMATE_G2_SSP3_7_0_IFS_NEMO_HOURLY_HIGH_MAPS": ["dedl"],
        "DT_CLIMATE_G2_SSP3_7_0_IFS_NEMO_HOURLY_HIGH_TIMESERIES": ["dedl"],
        "DT_CLIMATE_G2_SSP3_7_0_IFS_NEMO_HOURLY_STANDARD": ["dedl"],
        "DT_CLIMATE_G1_HIGHRESMIP_CONT_IFS_FESOM_R1": ["dedl", "dedt_leonardo"],
        "DT_CLIMATE_G1_SCENARIOMIP_SSP3_7_0_IFS_FESOM_R1": ["dedl", "dedt_leonardo"],
        "DT_CLIMATE_G2_BASELINE_CONT_IFS_NEMO_R1": ["dedl", "dedt_mn5"],
        "DT_CLIMATE_G2_BASELINE_HIST_IFS_NEMO_R1": ["dedl", "dedt_mn5"],
        "DT_CLIMATE_G2_PROJECTIONS_SSP3_7_0_IFS_NEMO_R1": ["dedl", "dedt_mn5"],
        "DT_CLIMATE_G2_STORY_NUDGING_CONT_IFS_FESOM_R1": ["dedl", "dedt_mn5"],
        "DT_CLIMATE_G2_STORY_NUDGING_CONT_IFS_FESOM_R2": ["dedl", "dedt_mn5"],
        "DT_CLIMATE_G2_STORY_NUDGING_CONT_IFS_FESOM_R3": ["dedl", "dedt_mn5"],
        "DT_CLIMATE_G2_STORY_NUDGING_CONT_IFS_FESOM_R4": ["dedl", "dedt_mn5"],
        "DT_CLIMATE_G2_STORY_NUDGING_CONT_IFS_FESOM_R5": ["dedl", "dedt_mn5"],
        "DT_CLIMATE_G2_STORY_NUDGING_HIST_IFS_FESOM_R1": ["dedl", "dedt_mn5"],
        "DT_CLIMATE_G2_STORY_NUDGING_HIST_IFS_FESOM_R2": ["dedl", "dedt_mn5"],
        "DT_CLIMATE_G2_STORY_NUDGING_HIST_IFS_FESOM_R3": ["dedl", "dedt_mn5"],
        "DT_CLIMATE_G2_STORY_NUDGING_HIST_IFS_FESOM_R4": ["dedl", "dedt_mn5"],
        "DT_CLIMATE_G2_STORY_NUDGING_HIST_IFS_FESOM_R5": ["dedl", "dedt_mn5"],
        "DT_CLIMATE_G2_STORY_NUDGING_TPLUS2_0K_IFS_FESOM_R1": ["dedl", "dedt_mn5"],
        "DT_CLIMATE_G2_STORY_NUDGING_TPLUS2_0K_IFS_FESOM_R2": ["dedl", "dedt_mn5"],
        "DT_CLIMATE_G2_STORY_NUDGING_TPLUS2_0K_IFS_FESOM_R3": ["dedl", "dedt_mn5"],
        "DT_CLIMATE_G2_STORY_NUDGING_TPLUS2_0K_IFS_FESOM_R4": ["dedl", "dedt_mn5"],
        "DT_CLIMATE_G2_STORY_NUDGING_TPLUS2_0K_IFS_FESOM_R5": ["dedl", "dedt_mn5"],
        "DT_CLIMATE_G1_CMIP6_HIST_ICON_R1": ["dedl", "dedt_lumi"],
        "DT_CLIMATE_G1_CMIP6_HIST_IFS_NEMO_R1": ["dedl", "dedt_lumi"],
        "DT_CLIMATE_G1_HIGHRESMIP_CONT_IFS_NEMO_R1": ["dedl", "dedt_lumi"],
        "DT_CLIMATE_G1_SCENARIOMIP_SSP3_7_0_ICON_R1": ["dedl", "dedt_lumi"],
        "DT_CLIMATE_G1_SCENARIOMIP_SSP3_7_0_IFS_NEMO_R1": ["dedl", "dedt_lumi"],
        "DT_CLIMATE_G1_STORY_NUDGING_CONT_IFS_FESOM_R1": ["dedl", "dedt_lumi"],
        "DT_CLIMATE_G1_STORY_NUDGING_HIST_IFS_FESOM_R1": ["dedl", "dedt_lumi"],
        "DT_CLIMATE_G1_STORY_NUDGING_TPLUS2_0K_IFS_FESOM_R1": ["dedl", "dedt_lumi"],
        "DT_CLIMATE_G1_CMIP6_HIST_IFS_FESOM_R1": ["dedl", "dedt_lumi"],
        "DT_CLIMATE_G1_SCENARIOMIP_SSP3_7_0_IFS_FESOM_R2": ["dedl", "dedt_lumi"],
        "DT_CLIMATE_G2_BASELINE_CONT_ICON_R1": ["dedl", "dedt_lumi"],
        "DT_CLIMATE_G2_BASELINE_CONT_IFS_FESOM_R1": ["dedl", "dedt_lumi"],
        "DT_CLIMATE_G2_BASELINE_HIST_ICON_R1": ["dedl", "dedt_lumi"],
        "DT_CLIMATE_G2_BASELINE_HIST_IFS_FESOM_R1": ["dedl", "dedt_lumi"],
        "DT_CLIMATE_G2_PROJECTIONS_SSP3_7_0_ICON_R1": ["dedl", "dedt_lumi"],
        "DT_CLIMATE_G2_PROJECTIONS_SSP3_7_0_IFS_FESOM_R1": ["dedl", "dedt_lumi"],
        "EEA_HRL_TCF": ["wekeo_main"],
        "EFAS_FORECAST": ["cop_ewds", "dedl"],
        "EFAS_HISTORICAL": ["cop_ewds", "dedl"],
        "EFAS_REFORECAST": ["cop_ewds", "dedl"],
        "EFAS_SEASONAL": ["cop_ewds", "dedl"],
        "EFAS_SEASONAL_REFORECAST": ["cop_ewds", "dedl"],
        "ERA5_LAND": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "ERA5_LAND_MONTHLY": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "ERA5_PL": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "ERA5_PL_MONTHLY": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "ERA5_SL": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "ERA5_SL_MONTHLY": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "EUSTAT_AVAILABLE_BEDS_HOSPITALS_NUTS2": ["dedl"],
        "EUSTAT_BATHING_SITES_WATER_QUALITY": ["dedl"],
        "EUSTAT_GREENHOUSE_GAS_EMISSION_AGRICULTURE": ["dedl"],
        "EUSTAT_POP_AGE_GROUP_SEX_NUTS3": ["dedl"],
        "EUSTAT_POP_AGE_SEX_NUTS2": ["dedl"],
        "EUSTAT_POP_CHANGE_DEMO_BALANCE_CRUDE_RATES_NUTS3": ["dedl"],
        "EUSTAT_POP_DENSITY_NUTS3": ["dedl"],
        "EUSTAT_SHARE_ENERGY_FROM_RENEWABLE": ["dedl"],
        "EUSTAT_SOIL_SEALING_INDEX": ["dedl"],
        "EUSTAT_SURFACE_TERRESTRIAL_PROTECTED_AREAS": ["dedl"],
        "FIRE_HISTORICAL": ["cop_ewds", "dedl", "wekeo_ecmwf"],
        "FIRE_SEASONAL": ["cop_ewds"],
        "GHS_BUILT_C": ["cop_ghsl"],
        "GHS_BUILT_H": ["cop_ghsl"],
        "GHS_BUILT_LAUSTAT": ["cop_ghsl"],
        "GHS_BUILT_S": ["cop_ghsl"],
        "GHS_BUILT_V": ["cop_ghsl"],
        "GHS_DUC": ["cop_ghsl"],
        "GHS_ENACT_POP": ["cop_ghsl"],
        "GHS_ESM": ["cop_ghsl"],
        "GHS_FUA": ["cop_ghsl"],
        "GHS_LAND": ["cop_ghsl"],
        "GHS_POP": ["cop_ghsl"],
        "GHS_SMOD": ["cop_ghsl"],
        "GHS_UCDB_DOMAIN": ["cop_ghsl"],
        "GHS_UCDB_REGION": ["cop_ghsl"],
        "GLACIERS_DIST_RANDOLPH": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "GLOFAS_FORECAST": ["cop_ewds", "dedl"],
        "GLOFAS_HISTORICAL": ["cop_ewds", "dedl"],
        "GLOFAS_REFORECAST": ["cop_ewds", "dedl"],
        "GLOFAS_SEASONAL": ["cop_ewds", "dedl"],
        "GLOFAS_SEASONAL_REFORECAST": ["cop_ewds", "dedl"],
        "GRIDDED_GLACIERS_MASS_CHANGE": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "GSW_CHANGE": ["dedl"],
        "GSW_EXTENT": ["dedl"],
        "GSW_OCCURRENCE": ["dedl"],
        "GSW_RECURRENCE": ["dedl"],
        "GSW_SEASONALITY": ["dedl"],
        "GSW_TRANSITIONS": ["dedl"],
        "ISIMIP_CLIMATE_FORCING_ISIMIP3B": ["dedl"],
        "ISIMIP_SOCIO_ECONOMIC_FORCING_ISIMIP3B": ["dedl"],
        "L8_OLI_TIRS_C1L1": ["aws_eos", "earth_search_gcs"],
        "LANDSAT_C2L1": [
            "dedl",
            "planetary_computer",
            "usgs",
            "usgs_satapi_aws",
        ],
        "LANDSAT_C2L2": ["dedl", "earth_search", "planetary_computer", "usgs"],
        "LANDSAT_C2L2ALB_BT": ["usgs_satapi_aws"],
        "LANDSAT_C2L2ALB_SR": ["usgs_satapi_aws"],
        "LANDSAT_C2L2ALB_ST": ["usgs_satapi_aws"],
        "LANDSAT_C2L2ALB_TA": ["usgs_satapi_aws"],
        "LANDSAT_C2L2_SR": ["usgs_satapi_aws"],
        "LANDSAT_C2L2_ST": ["usgs_satapi_aws"],
        "LANDSAT_ETM_C1": ["usgs"],
        "LANDSAT_ETM_C2L1": ["usgs"],
        "LANDSAT_ETM_C2L2": ["usgs"],
        "LANDSAT_TM_C1": ["usgs"],
        "LANDSAT_TM_C2L1": ["usgs"],
        "LANDSAT_TM_C2L2": ["usgs"],
        "METOP_AMSU_L1": ["dedl", "eumetsat_ds"],
        "METOP_ASCSZF1B": ["dedl", "eumetsat_ds"],
        "METOP_ASCSZFR02": ["dedl", "eumetsat_ds"],
        "METOP_ASCSZO1B": ["dedl", "eumetsat_ds"],
        "METOP_ASCSZOR02": ["dedl", "eumetsat_ds"],
        "METOP_ASCSZR1B": ["dedl", "eumetsat_ds"],
        "METOP_ASCSZRR02": ["dedl", "eumetsat_ds"],
        "METOP_AVHRRL1": ["dedl", "eumetsat_ds"],
        "METOP_AVHRRGACR02": ["dedl", "eumetsat_ds"],
        "METOP_AVHRDUAL0100": ["eumetsat_ds"],
        "METOP_GLB_SST_NC": ["dedl", "eumetsat_ds"],
        "METOP_GOMEL1": ["dedl", "eumetsat_ds"],
        "METOP_GOMEL1R03": ["dedl", "eumetsat_ds"],
        "METOP_HIRSL1": ["dedl", "eumetsat_ds"],
        "METOP_IASTHR011": ["dedl", "eumetsat_ds"],
        "METOP_IASSND02": ["dedl", "eumetsat_ds"],
        "METOP_IASIL1C_ALL": ["dedl", "eumetsat_ds"],
        "METOP_LSA_002": ["dedl", "eumetsat_ds"],
        "METOP_MHSL1": ["dedl", "eumetsat_ds"],
        "METOP_OSI_104": ["dedl", "eumetsat_ds"],
        "METOP_OSI_150A": ["dedl", "eumetsat_ds"],
        "METOP_OSI_150B": ["dedl", "eumetsat_ds"],
        "METOP_SOMO12": ["dedl", "eumetsat_ds"],
        "METOP_SOMO25": ["dedl", "eumetsat_ds"],
        "METOP_AVHRPWE0200": ["eumetsat_ds"],
        "METOP_GOMPMA020100": ["eumetsat_ds"],
        "METOP_IASI_NCM_L1": ["eumetsat_ds"],
        "METOP_IASPCS1C0100": ["eumetsat_ds"],
        "METOP_IASSO22X0100": ["eumetsat_ds"],
        "METOP_IASXXX1C0200": ["eumetsat_ds"],
        "METOP_MHSMWHS0200": ["eumetsat_ds"],
        "METOP_MXI_DR_O3": ["eumetsat_ds"],
        "METOP_O3M_517": ["eumetsat_ds"],
        "METOP_OAS025": ["eumetsat_ds"],
        "MSG_CLM": ["dedl", "eumetsat_ds"],
        "MSG_CLM_IODC": ["dedl", "eumetsat_ds"],
        "MSG_GSAL2R02": ["dedl", "eumetsat_ds"],
        "MSG_HRSEVIRI": ["dedl", "eumetsat_ds"],
        "MSG_HRSEVIRI_IODC": ["dedl", "eumetsat_ds"],
        "MSG_RSS_CLM": ["dedl", "eumetsat_ds"],
        "MSG_MSG15_RSS": ["dedl", "eumetsat_ds"],
        "MSG_LSA_FRM": ["dedl", "eumetsat_ds"],
        "MSG_LSA_LST_CDR": ["dedl", "eumetsat_ds"],
        "MSG_LSA_LSTDE": ["dedl", "eumetsat_ds"],
        "MSG_AMVR02": ["dedl", "eumetsat_ds"],
        "MSG_CTH": ["eumetsat_ds"],
        "MSG_CTH_IODC": ["eumetsat_ds"],
        "MFG_GSA_57": ["eumetsat_ds"],
        "MFG_GSA_63": ["eumetsat_ds"],
        "MFG_MFGAMV570IODC1": ["eumetsat_ds"],
        "MFG_MFGAMV630IODC1": ["eumetsat_ds"],
        "MFG_MTP15EASY0200_0DEG": ["eumetsat_ds"],
        "MFG_MTP15EASY0200_57DEG": ["eumetsat_ds"],
        "HIRS_FDR_1_MULTI": ["eumetsat_ds"],
        "MSG_OCA_CDR": ["eumetsat_ds"],
        "S6_RADIO_OCCULTATION": ["eumetsat_ds"],
        "MTG_LI_AF": ["eumetsat_ds"],
        "MTG_LI_LFL": ["eumetsat_ds"],
        "MTG_LI_LGR": ["eumetsat_ds"],
        "MTG_LI_AFA": ["eumetsat_ds"],
        "MTG_LI_AFR": ["eumetsat_ds"],
        "MTG_LI_LEF": ["eumetsat_ds"],
        "MTG_FCI_FDHSI": ["eumetsat_ds"],
        "MTG_FCI_HRFI": ["eumetsat_ds"],
        "MTG_FCI_ASR_BUFR": ["eumetsat_ds"],
        "MTG_FCI_ASR_NETCDF": ["eumetsat_ds"],
        "MTG_FCI_AMV_BUFR": ["eumetsat_ds"],
        "MTG_FCI_AMV_NETCDF": ["eumetsat_ds"],
        "MTG_FCI_CLM": ["eumetsat_ds"],
        "MTG_FCI_GII": ["eumetsat_ds"],
        "MTG_FCI_OCA": ["eumetsat_ds"],
        "MTG_FCI_OLR": ["eumetsat_ds"],
        "MSG_SEVIRI_RSS_AMV_CDR_V1": ["eumetsat_ds"],
        "MSG_SEVIRI_RSS_HR_IMG_L1_5_V1": ["eumetsat_ds"],
        "MSG_SEVIRI_SARAH_CDR_V003": ["eumetsat_ds"],
        "MTG_FCI_ACTIVE_FIRE_L2_V1": ["eumetsat_ds"],
        "MULT_PMW_IR_GIRAFE_PRECIP_CDR_V001": ["eumetsat_ds"],
        "MULT_AVHGAC1C0100": ["eumetsat_ds"],
        "MULT_MHSMWHS0100": ["eumetsat_ds"],
        "MULT_OLR_CM_11342_CM_6321": ["eumetsat_ds"],
        "MULT_UTH_CM_14712": ["eumetsat_ds"],
        "MODIS_MCD43A4": ["aws_eos", "planetary_computer"],
        "MO_GLOBAL_ANALYSISFORECAST_PHY_001_024": ["cop_marine", "dedl"],
        "MO_GLOBAL_ANALYSISFORECAST_BGC_001_028": ["cop_marine", "dedl"],
        "MO_GLOBAL_ANALYSISFORECAST_WAV_001_027": ["cop_marine", "dedl"],
        "MO_GLOBAL_MULTIYEAR_BGC_001_033": ["cop_marine", "dedl"],
        "MO_GLOBAL_MULTIYEAR_WAV_001_032": ["cop_marine", "dedl"],
        "MO_GLOBAL_MULTIYEAR_PHY_ENS_001_031": ["cop_marine", "dedl"],
        "MO_INSITU_GLO_PHY_UV_DISCRETE_NRT_013_048": ["cop_marine", "dedl"],
        "MO_INSITU_GLO_PHY_TS_OA_NRT_013_002": ["cop_marine", "dedl"],
        "MO_INSITU_GLO_PHY_TS_OA_MY_013_052": ["cop_marine", "dedl"],
        "MO_MULTIOBS_GLO_BIO_BGC_3D_REP_015_010": ["cop_marine", "dedl"],
        "MO_MULTIOBS_GLO_BGC_CARBON_SURFACE_MYNRT_015_008": ["cop_marine", "dedl"],
        "MO_MULTIOBS_GLO_BGC_NUTRIENTS_CARBON_PROFILES_MYNRT_015_009": [
            "cop_marine",
            "dedl",
        ],
        "MO_MULTIOBS_GLO_PHY_MYNRT_015_003": ["cop_marine", "dedl"],
        "MO_MULTIOBS_GLO_PHY_S_SURFACE_MYNRT_015_013": ["cop_marine", "dedl"],
        "MO_MULTIOBS_GLO_PHY_TSUV_3D_MYNRT_015_012": ["cop_marine", "dedl"],
        "MO_MULTIOBS_GLO_PHY_UVW_3D_MYNRT_015_007": ["cop_marine", "dedl"],
        "MO_SEAICE_GLO_SEAICE_L4_NRT_OBSERVATIONS_011_001": ["cop_marine", "dedl"],
        "MO_SEAICE_GLO_SEAICE_L4_REP_OBSERVATIONS_011_009": ["cop_marine", "dedl"],
        "MO_SEAICE_GLO_SEAICE_L4_NRT_OBSERVATIONS_011_006": ["cop_marine", "dedl"],
        "MO_SEALEVEL_GLO_PHY_L4_NRT_008_046": ["cop_marine", "dedl"],
        "MO_SEALEVEL_GLO_PHY_MDT_008_063": ["cop_marine", "dedl"],
        "MO_SST_GLO_SST_L3S_NRT_OBSERVATIONS_010_010": ["cop_marine", "dedl"],
        "MO_SST_GLO_SST_L4_NRT_OBSERVATIONS_010_001": ["cop_marine", "dedl"],
        "MO_SST_GLO_SST_L4_REP_OBSERVATIONS_010_011": ["cop_marine", "dedl"],
        "MO_SST_GLO_SST_L4_REP_OBSERVATIONS_010_024": ["cop_marine", "dedl"],
        "MO_WAVE_GLO_PHY_SPC_FWK_L3_NRT_014_002": ["cop_marine", "dedl"],
        "MO_WAVE_GLO_PHY_SWH_L3_NRT_014_001": ["cop_marine", "dedl"],
        "MO_WAVE_GLO_PHY_SWH_L4_NRT_014_003": ["cop_marine", "dedl"],
        "MO_WIND_GLO_PHY_CLIMATE_L4_MY_012_003": ["cop_marine", "dedl"],
        "MO_WIND_GLO_PHY_L3_NRT_012_002": ["cop_marine", "dedl"],
        "MO_WIND_GLO_PHY_L3_MY_012_005": ["cop_marine", "dedl"],
        "MO_WIND_GLO_PHY_L4_NRT_012_004": ["cop_marine", "dedl"],
        "MO_WIND_GLO_PHY_L4_MY_012_006": ["cop_marine", "dedl"],
        "MO_OCEANCOLOUR_GLO_BGC_L3_MY_009_107": ["cop_marine", "dedl"],
        "MO_OCEANCOLOUR_GLO_BGC_L3_NRT_009_101": ["cop_marine", "dedl"],
        "MO_OCEANCOLOUR_GLO_BGC_L3_MY_009_103": ["cop_marine", "dedl"],
        "MO_OCEANCOLOUR_GLO_BGC_L4_NRT_009_102": ["cop_marine", "dedl"],
        "MO_OCEANCOLOUR_GLO_BGC_L4_MY_009_104": ["cop_marine", "dedl"],
        "MO_OCEANCOLOUR_GLO_BGC_L4_MY_009_108": ["cop_marine", "dedl"],
        "NAIP": ["aws_eos", "earth_search", "planetary_computer"],
        "NEMSAUTO_TCDC": ["meteoblue"],
        "NEMSGLOBAL_TCDC": ["meteoblue"],
        "S1_AUX_GNSSRD": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S1_AUX_MOEORB": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S1_AUX_POEORB": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S1_AUX_PREORB": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S1_AUX_PROQUA": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S1_AUX_RESORB": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S1_SAR_GRD": [
            "aws_eos",
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "earth_search",
            "geodes",
            "geodes_s3",
            "planetary_computer",
            "sara",
            "wekeo_main",
        ],
        "S1_SAR_GRD_COG": ["cop_dataspace", "cop_dataspace_s3"],
        "S1_SAR_L3_IW_MCM": [
            "creodias",
            "cop_dataspace",
            "creodias_s3",
            "cop_dataspace_s3",
        ],
        "S1_SAR_L3_DH_MCM": [
            "creodias",
            "cop_dataspace",
            "creodias_s3",
            "cop_dataspace_s3",
        ],
        "S1_SAR_OCN": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "geodes",
            "geodes_s3",
            "sara",
            "wekeo_main",
        ],
        "S1_SAR_RAW": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "wekeo_main",
        ],
        "S1_SAR_SLC": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "geodes",
            "geodes_s3",
            "sara",
            "wekeo_main",
        ],
        "S2_MSI_L1C": [
            "aws_eos",
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "earth_search",
            "earth_search_gcs",
            "geodes",
            "geodes_s3",
            "sara",
            "usgs",
            "wekeo_main",
        ],
        "S2_MSI_L2A": [
            "aws_eos",
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "planetary_computer",
            "sara",
            "wekeo_main",
        ],
        "S2_MSI_L2A_COG": ["earth_search"],
        "S2_MSI_L2A_MAJA": ["dlr_eoc_geoservice", "geodes", "geodes_s3"],
        "S2_MSI_L2B_MAJA_SNOW": ["geodes", "geodes_s3"],
        "S2_MSI_L2B_MAJA_WATER": ["geodes", "geodes_s3"],
        "S3_EFR": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "eumetsat_ds",
            "sara",
            "wekeo_main",
        ],
        "S3_EFR_BC002": ["eumetsat_ds"],
        "S3_ERR": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "eumetsat_ds",
            "sara",
            "wekeo_main",
        ],
        "S3_ERR_BC002": ["eumetsat_ds"],
        "S3_EFRBC004": ["eumetsat_ds"],
        "S3_ERRBC004": ["eumetsat_ds"],
        "S3_LAN": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "sara",
        ],
        "S3_OLCI_L2LFR": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "sara",
            "wekeo_main",
        ],
        "S3_OLCI_L2LRR": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "sara",
            "wekeo_main",
        ],
        "S3_OLCI_L2WFR": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "eumetsat_ds",
            "sara",
            "wekeo_main",
        ],
        "S3_OLCI_L2WRR": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "eumetsat_ds",
            "sara",
            "wekeo_main",
        ],
        "S3_RAC": ["sara"],
        "S3_SLSTR_L1RBT": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "eumetsat_ds",
            "sara",
            "wekeo_main",
        ],
        "S3_SLSTR_L1RBT_BC003": ["eumetsat_ds"],
        "S3_SLSTR_L2": ["wekeo_main"],
        "S3_SLSTR_L2AOD": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "eumetsat_ds",
            "sara",
        ],
        "S3_SLSTR_L2FRP": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "eumetsat_ds",
            "sara",
        ],
        "S3_SLSTR_L2LST": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "sara",
        ],
        "S3_SLSTR_L2WST": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "eumetsat_ds",
            "sara",
        ],
        "S3_SRA": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "eumetsat_ds",
            "sara",
            "wekeo_main",
        ],
        "S3_SRA_A": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "eumetsat_ds",
            "sara",
            "wekeo_main",
        ],
        "S3_SRA_BS": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "eumetsat_ds",
            "sara",
            "wekeo_main",
        ],
        "S3_SY_AOD": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "sara",
        ],
        "S3_SY_SYN": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "sara",
        ],
        "S3_SY_V10": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "sara",
        ],
        "S3_SY_VG1": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "sara",
        ],
        "S3_SY_VGP": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "sara",
        ],
        "S3_WAT": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
            "dedl",
            "eumetsat_ds",
            "sara",
            "wekeo_main",
        ],
        "S3_LAN_HY": [
            "wekeo_main",
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S3_LAN_SI": [
            "wekeo_main",
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S3_LAN_LI": [
            "wekeo_main",
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L1B_IR_ALL": ["dedl", "wekeo_main"],
        "S5P_L2_IR_ALL": ["dedl", "wekeo_main"],
        "S3_OLCI_L2WFR_BC003": ["eumetsat_ds"],
        "S3_OLCI_L2WRR_BC003": ["eumetsat_ds"],
        "S3_SRA_1A_BC005": ["eumetsat_ds"],
        "S3_SRA_1B_BC004": ["eumetsat_ds"],
        "S3_SRA_1B_BC005": ["eumetsat_ds"],
        "S3_SRA_BS_BC004": ["eumetsat_ds"],
        "S3_SRA_BS_BC005": ["eumetsat_ds"],
        "S3_WAT_BC005": ["eumetsat_ds"],
        "S3_SLSTR_L1RBT_BC004": ["eumetsat_ds"],
        "S3_SLSTR_L2WST_BC003": ["eumetsat_ds"],
        "S5P_L1B_IR_SIR": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L1B_IR_UVN": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L1B_RA_BD1": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L1B_RA_BD2": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L1B_RA_BD3": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L1B_RA_BD4": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L1B_RA_BD5": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L1B_RA_BD6": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L1B_RA_BD7": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L1B_RA_BD8": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L2_AER_AI": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L2_AER_LH": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L2_CH4": ["cop_dataspace", "cop_dataspace_s3", "creodias", "creodias_s3"],
        "S5P_L2_CLOUD": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L2_CO": ["cop_dataspace", "cop_dataspace_s3", "creodias", "creodias_s3"],
        "S5P_L2_HCHO": ["cop_dataspace", "cop_dataspace_s3", "creodias", "creodias_s3"],
        "S5P_L2_NO2": ["cop_dataspace", "cop_dataspace_s3", "creodias", "creodias_s3"],
        "S5P_L2_NP_BD3": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L2_NP_BD6": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L2_NP_BD7": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L2_O3": ["cop_dataspace", "cop_dataspace_s3", "creodias", "creodias_s3"],
        "S5P_L2_O3_PR": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L2_O3_TCL": [
            "cop_dataspace",
            "cop_dataspace_s3",
            "creodias",
            "creodias_s3",
        ],
        "S5P_L2_SO2": ["cop_dataspace", "cop_dataspace_s3", "creodias", "creodias_s3"],
        "S6_MW_2_AMR": ["eumetsat_ds"],
        "S6_MW_2_AMR_F08": ["eumetsat_ds"],
        "S6_P4_1A_HR": ["eumetsat_ds"],
        "S6_P4_1B_HR_F08": ["eumetsat_ds"],
        "S6_P4_1B_HR_G01": ["eumetsat_ds"],
        "S6_P4_1B_LR": ["eumetsat_ds"],
        "S6_P4_1B_LR_F08": ["eumetsat_ds"],
        "S6_P4_2_HR": ["eumetsat_ds"],
        "S6_P4_2_HR_F08": ["eumetsat_ds"],
        "S6_P4_2_LR_F08": ["eumetsat_ds"],
        "S6_P4_2_LR_G01": ["eumetsat_ds"],
        "S6_P4_3_LR": ["eumetsat_ds"],
        "SATELLITE_CARBON_DIOXIDE": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "SATELLITE_FIRE_BURNED_AREA": ["cop_cds", "wekeo_ecmwf"],
        "SATELLITE_METHANE": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "SATELLITE_SEA_ICE_EDGE_TYPE": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "SATELLITE_SEA_LEVEL_GLOBAL": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "SATELLITE_SEA_ICE_CONCENTRATION": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "SATELLITE_SEA_ICE_THICKNESS": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "SEASONAL_MONTHLY_PL": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "SEASONAL_MONTHLY_SL": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "SEASONAL_ORIGINAL_PL": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "SEASONAL_ORIGINAL_SL": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "SEASONAL_POSTPROCESSED_PL": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "SEASONAL_POSTPROCESSED_SL": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "SIS_HYDRO_MET_PROJ": ["cop_cds", "dedl"],
        "CMIP6_CLIMATE_PROJECTIONS": ["cop_cds"],
        "TIGGE_CF_SFC": ["ecmwf"],
        "UERRA_EUROPE_SL": ["cop_cds", "dedl", "wekeo_ecmwf"],
        "SPACENET_BUILDINGS_DETECTION_V1": ["dedl"],
        "SPACENET_ALL_WEATHER_MAPPING": ["dedl"],
        "SPACENET_BUILDINGS_DETECTION_V2": ["dedl"],
        "SPACENET_ROADS_NETWORK_DETECTION": ["dedl"],
        "SPACENET_OFF_NADIR_BUILDING": ["dedl"],
        "SPACENET_ROADS_NETWORK_ROUTE_TRAVEL": ["dedl"],
        "SUPERSITES": ["dlr_eoc_geoservice"],
        GENERIC_COLLECTION: [
            "cop_ads",
            "cop_cds",
            "cop_dataspace",
            "cop_dataspace_s3",
            "cop_ewds",
            "cop_marine",
            "creodias",
            "creodias_s3",
            "dedl",
            "dlr_eoc_geoservice",
            "earth_search",
            "earth_search_gcs",
            "ecmwf",
            "eumetsat_ds",
            "fedeo_ceda",
            "geodes",
            "geodes_s3",
            "hydroweb_next",
            "meteoblue",
            "planetary_computer",
            "sara",
            "theia",
            "usgs",
            "usgs_satapi_aws",
            "wekeo_cmems",
        ],
    }
    SUPPORTED_PROVIDERS = [
        "aws_eos",
        "cop_ads",
        "cop_cds",
        "cop_dataspace",
        "cop_dataspace_s3",
        "cop_ewds",
        "cop_ghsl",
        "cop_marine",
        "creodias",
        "creodias_s3",
        "dedl",
        "dedt_leonardo",
        "dedt_lumi",
        "dedt_mn5",
        "dlr_eoc_geoservice",
        "earth_search",
        "earth_search_gcs",
        "ecmwf",
        "eumetsat_ds",
        "fedeo_ceda",
        "geodes",
        "geodes_s3",
        "hydroweb_next",
        "meteoblue",
        "planetary_computer",
        "sara",
        "theia",
        "usgs",
        "usgs_satapi_aws",
        "wekeo_cmems",
        "wekeo_ecmwf",
        "wekeo_main",
    ]

    def setUp(self) -> None:
        super().setUp()
        self.dag = EODataAccessGateway()
        self.conf_dir = os.path.join(os.path.expanduser("~"), ".config", "eodag")

        # store the number of collections of fetchable providers to check if they are fetched during the tests
        self.p_collections_nb: dict[str, int] = {}
        for provider in self.dag.db.get_federation_backends(
            enabled=True, fetchable=True
        ):
            # take the number matched of collections for each provider
            # since without limit, it is the same as the number returned
            self.p_collections_nb[provider] = self.dag.db.collections_search(
                federation_backends=[provider]
            )[1]

        # mock os.environ to empty env
        self.mock_os_environ = mock.patch.dict(os.environ, {}, clear=True)
        self.mock_os_environ.start()

    def tearDown(self):
        super().tearDown()
        # stop os.environ
        self.mock_os_environ.stop()

    def test_supported_providers_in_unit_test(self):
        """Every provider must be referenced in the core unittest SUPPORTED_PROVIDERS class attribute"""
        for provider in self.dag.providers.names:
            self.assertIn(provider, self.SUPPORTED_PROVIDERS)

    def test_supported_collections_in_unit_test(self):
        """Every collection must be referenced in the core unit test SUPPORTED_COLLECTIONS class attribute"""
        for collection in self.dag.list_collections():
            assert (
                collection.id in self.SUPPORTED_COLLECTIONS.keys()
                or collection._id in self.SUPPORTED_COLLECTIONS.keys()
            )

    def test_list_collections_ok(self):
        """Core api must correctly return the list of supported collections"""
        collections = self.dag.list_collections()
        self.assertIsInstance(collections, CollectionsList)
        for collection in collections:
            self.assertIsInstance(collection, Collection)
        # There should be no repeated collection in the output
        self.assertEqual(len(collections), len(set(col.id for col in collections)))
        # add alias for collection - should still work
        product = self.dag.get_collection("S2_MSI_L1C")
        assert product is not None
        self.dag.db.upsert_collections(
            CollectionsDict(
                [
                    Collection(
                        alias="S2_MSI_ALIAS", **product.model_dump(exclude={"alias"})
                    )
                ]
            )
        )

        collections = self.dag.list_collections()
        for collection in collections:
            self.assertIsInstance(collection, Collection)
        # There should be no repeated collection in the output
        self.assertEqual(len(collections), len(set(col.id for col in collections)))
        # use alias as id
        self.assertIn("S2_MSI_ALIAS", [col.id for col in collections])

        # restore the original collection instance in the config
        self.dag.db.upsert_collections(
            CollectionsDict([Collection(**product.model_dump(exclude={"alias"}))])
        )

    def test_list_collections_ko(self):
        """Core api must raise ValidationError if the input is invalid."""
        with self.assertRaisesRegex(
            ValidationError,
            "Invalid input for listing collections: Cannot provide both cql2_text and cql2_json",
        ):
            self.dag.list_collections(cql2_text="some text", cql2_json={"some": "json"})

    def test_list_collections_for_provider_ok(self):
        """Core api must correctly return the list of supported collections for a given provider"""
        collections = self.dag.list_collections(providers=self.SUPPORTED_PROVIDERS)

        self.assertIsInstance(collections, CollectionsList)
        for collection in collections:
            self.assertIsInstance(collection, Collection)
            key = (
                collection.id
                if collection.id in self.SUPPORTED_COLLECTIONS
                else collection._id
            )
            assert collection.federation_backends is not None
            backends = sorted(collection.federation_backends)
            self.assertListEqual(
                backends,
                sorted(self.SUPPORTED_COLLECTIONS[key]),
                f"missing in supported providers for {key}",
            )

    def test_list_collections_for_unsupported_provider(self):
        """Core api must raise UnsupportedProvider error for list_collections with unsupported provider"""
        unsupported_provider = "a"
        self.assertRaises(
            UnsupportedProvider,
            self.dag.list_collections,
            providers=[unsupported_provider],
        )

    @mock.patch(
        "eodag.api.core.EODataAccessGateway.fetch_collections_list", autospec=True
    )
    def test_list_collections_not_fetch_providers(self, mock_fetch_collections_list):
        """Core api must not fetch providers for new collections in list_collections"""
        self.dag.list_collections()
        assert not mock_fetch_collections_list.called
        self.dag.list_collections(providers=["cop_dataspace"])
        assert not mock_fetch_collections_list.called

    @mock.patch("eodag.api.core.EODataAccessGateway.list_collections", autospec=True)
    def test_get_collection(self, mock_list_collections):
        """get_collection must delegate to list_collections with the right parameters"""
        # without providers
        self.dag.get_collection("S2_MSI_L1C")
        mock_list_collections.assert_called_once_with(
            self.dag, ids=["S2_MSI_L1C"], providers=None
        )

        # with providers
        mock_list_collections.reset_mock()
        self.dag.get_collection("S2_MSI_L1C", providers=["cop_dataspace", "creodias"])
        mock_list_collections.assert_called_once_with(
            self.dag, ids=["S2_MSI_L1C"], providers=["cop_dataspace", "creodias"]
        )

    def test_guess_collection_with_filter(self):
        """Testing the search terms"""
        with open(
            os.path.join(TEST_RESOURCES_PATH, "ext_collections_free_text_search.json")
        ) as f:
            ext_collections_conf = json.load(f)
        self.dag.update_collections_list(ext_collections_conf)

        # Search any filter contains filter value
        filter = "ABSTRACTFOO"
        self.assertListEqual(self.dag.guess_collection(filter), ["foo"])
        # Search the exact phrase. Search is case insensitive
        filter = '"THIS IS FOO. fooandbar"'
        self.assertListEqual(self.dag.guess_collection(filter), ["foo"])

        # Free text search: match in the keywords
        filter = "LECTUS_BAR_KEY"
        self.assertListEqual(self.dag.guess_collection(filter), ["bar"])

        # Free text search: match the phrase in title
        filter = '"FOOBAR COLLECTION"'
        self.assertListEqual(self.dag.guess_collection(filter), ["foobar_alias"])

        # Free text search: Using OR term match
        filter = "FOOBAR OR BAR"
        self.assertListEqual(
            sorted(self.dag.guess_collection(filter)), ["bar", "foobar_alias"]
        )

        # Free text search: using OR term match with additional filter UNION
        filter = "FOOBAR OR BAR"
        self.assertListEqual(
            sorted(self.dag.guess_collection(filter, title="FOO")),
            ["bar", "foo", "foobar_alias"],
        )

        # Free text search: Using AND term match
        filter = "suspendisse AND FOO"
        self.assertListEqual(self.dag.guess_collection(filter), ["foo"])

        # Free text search: Parentheses can be used to group terms
        filter = "(FOOBAR OR BAR) AND titleFOOBAR"
        self.assertListEqual(self.dag.guess_collection(filter), ["foobar_alias"])

        # Free text search: multiple terms joined with param search (INTERSECT)
        filter = "FOOBAR OR BAR"
        self.assertListEqual(
            self.dag.guess_collection(filter, intersect=True, title="titleFOO*"),
            ["foobar_alias"],
        )

    def test_guess_collection_with_mission_dates(self):
        """Testing the datetime interval"""
        with open(
            os.path.join(TEST_RESOURCES_PATH, "ext_collections_free_text_search.json")
        ) as f:
            ext_collections_conf = json.load(f)
        self.dag.update_collections_list(ext_collections_conf)

        collections_ids = self.dag.guess_collection(
            title="TEST DATES",
            start_date="2013-02-01",
            end_date="2013-02-05",
        )
        self.assertListEqual(collections_ids, ["interval_end"])
        collections_ids = self.dag.guess_collection(
            title="TEST DATES",
            start_date="2013-02-01",
            end_date="2013-02-15",
        )
        self.assertListEqual(
            sorted(collections_ids),
            ["interval_end", "interval_start", "interval_start_end"],
        )
        collections_ids = self.dag.guess_collection(
            title="TEST DATES", start_date="2013-02-01"
        )
        self.assertListEqual(
            sorted(collections_ids),
            ["interval_end", "interval_start", "interval_start_end"],
        )
        collections_ids = self.dag.guess_collection(
            title="TEST DATES", end_date="2013-02-20"
        )
        self.assertListEqual(
            sorted(collections_ids),
            ["interval_end", "interval_start", "interval_start_end"],
        )

    def test_build_collections_filter(self):
        """_build_collections_filter must turn properties into list_collections kwargs"""
        # free_text is used as-is
        self.assertDictEqual(
            self.dag._build_collections_filter({}, free_text="FOO OR BAR"),
            {"q": "FOO OR BAR"},
        )
        # a single STAC-style param becomes a q term
        self.assertDictEqual(
            self.dag._build_collections_filter({"platform": "sentinel-2"}),
            {"q": "sentinel-2"},
        )
        # multi-word values are quoted as FTS5 phrases
        self.assertDictEqual(
            self.dag._build_collections_filter({"title": "FOOBAR COLLECTION"}),
            {"q": '"FOOBAR COLLECTION"'},
        )
        # already-quoted values are left untouched
        self.assertDictEqual(
            self.dag._build_collections_filter({"title": '"FOOBAR COLLECTION"'}),
            {"q": '"FOOBAR COLLECTION"'},
        )
        # several params are joined with OR by default
        self.assertDictEqual(
            self.dag._build_collections_filter(
                {"platform": "foo", "constellation": "bar"}
            ),
            {"q": "foo OR bar"},
        )
        # ... and with AND when intersect=True
        self.assertDictEqual(
            self.dag._build_collections_filter(
                {"platform": "foo", "constellation": "bar"}, intersect=True
            ),
            {"q": "foo AND bar"},
        )
        # free_text and params are combined (free_text first)
        self.assertDictEqual(
            self.dag._build_collections_filter({"platform": "foo"}, free_text="bar"),
            {"q": "bar OR foo"},
        )
        # only STAC-style and eodag known keys are supported (snake_case is ignored)
        self.assertDictEqual(
            self.dag._build_collections_filter(
                {
                    "processing_level": "L1",
                    "eodag:sensor_type": "foo",
                    "unsupported": "value",
                }
            ),
            {"q": "foo"},
        )
        # start_date and end_date build a closed interval
        self.assertDictEqual(
            self.dag._build_collections_filter(
                {"start_date": "2013-02-01", "end_date": "2013-02-05"}
            ),
            {"datetime": "2013-02-01/2013-02-05"},
        )
        # open-ended intervals
        self.assertDictEqual(
            self.dag._build_collections_filter({"start_date": "2013-02-01"}),
            {"datetime": "2013-02-01/.."},
        )
        self.assertDictEqual(
            self.dag._build_collections_filter({"end_date": "2013-02-20"}),
            {"datetime": "../2013-02-20"},
        )
        # q and datetime can be returned together
        self.assertDictEqual(
            self.dag._build_collections_filter(
                {"title": "FOO", "start_date": "2013-02-01"}
            ),
            {"q": "FOO", "datetime": "2013-02-01/.."},
        )
        # neither q terms nor datetime -> NoMatchingCollection
        with self.assertRaises(NoMatchingCollection):
            self.dag._build_collections_filter({})
        with self.assertRaises(NoMatchingCollection):
            self.dag._build_collections_filter({"unsupported": "value"})

    def test_update_collections_list(self):
        """Core api.update_collections_list must update eodag collections list"""
        provider = "earth_search"
        with open(os.path.join(TEST_RESOURCES_PATH, "ext_collections.json")) as f:
            ext_collections_conf = json.load(f)

        p_collections_id = set(
            c["id"]
            for c in self.dag.db.collections_search(federation_backends=[provider])[0]
        )

        self.assertNotIn("foo", p_collections_id)
        self.assertIsNone(self.dag.get_collection("foo"))

        self.assertNotIn("bar", p_collections_id)
        self.assertIsNone(self.dag.get_collection("bar"))

        # log a message to tell that external collections have been added to the provider config
        with self.assertLogs(level="DEBUG") as cm:
            self.dag.update_collections_list(ext_collections_conf)

        self.assertIn(f"Added 2 collections for {provider}", str(cm.output))

        # check that collections have been added to configs
        p_collections_id = set(
            c["id"]
            for c in self.dag.db.collections_search(federation_backends=[provider])[0]
        )

        self.assertIn("foo", p_collections_id)
        self.assertIsNotNone(self.dag.get_collection("foo"))

        self.assertIn("bar", p_collections_id)
        self.assertIsNotNone(self.dag.get_collection("bar"))

    def test_update_collections_list_unknown_provider(self):
        """Core api.update_collections_list on unknown provider must not crash and not update conf"""
        with open(os.path.join(TEST_RESOURCES_PATH, "ext_collections.json")) as f:
            ext_collections_conf = json.load(f)

        self.dag.db.delete_federation_backends(names=["earth_search"])

        self.dag.update_collections_list(ext_collections_conf)
        self.assertNotIn("earth_search", self.dag.providers)

    def test_update_collections_list_unsupported_provider(self):
        """Core api.update_collections_list must ignore unknown providers"""
        with open(os.path.join(TEST_RESOURCES_PATH, "ext_collections.json")) as f:
            ext_collections_conf = json.load(f)

        provider = "earth_search"

        # disable the provider for the duration of this sub-test
        cfg = ProviderConfig.from_mapping(self.dag.db.get_fb_config(provider))
        cfg.enabled = False
        self.dag.db.upsert_fb_configs([cfg])
        self.addCleanup(self.dag.db.restore_fbs)

        provider_conf = self.dag.db.get_fb_config(provider, {"foo", "bar"})

        with self.assertLogs(level="DEBUG") as cm:
            self.dag.update_collections_list(ext_collections_conf)

        # check that a log message has been emitted to tell that the provider is unknown
        self.assertIn(
            f"Ignoring external collections for unknown provider {provider}",
            str(cm.output),
        )

        # check that the provider config has not been updated
        self.assertDictEqual(
            self.dag.db.get_fb_config(provider, {"foo", "bar"}), provider_conf
        )
        self.assertIsNone(self.dag.get_collection("foo"))
        self.assertIsNone(self.dag.get_collection("bar"))

    @mock.patch(
        "eodag.plugins.search.qssearch.QueryStringSearch.discover_collections",
        autospec=True,
    )
    def test_update_collections_list_with_api_plugin(
        self, mock_plugin_discover_collections
    ):
        """Core api.update_collections_list with the api plugin must update eodag collections list"""
        with open(os.path.join(TEST_RESOURCES_PATH, "ext_collections.json")) as f:
            ext_collections_conf = json.load(f)

        # we keep the existing ext-conf to use it for a provider with an api plugin
        ext_collections_conf["ecmwf"] = ext_collections_conf.pop("earth_search")

        ecmwf_config = self.dag.db.get_fb_config("ecmwf", {"foo", "bar"})

        self.assertNotIn("foo", ecmwf_config["products"])
        self.assertIsNone(self.dag.get_collection("foo"))

        self.assertNotIn("bar", ecmwf_config["products"])
        self.assertIsNone(self.dag.get_collection("bar"))

        # update existing provider conf and check that update_collections_list() is launched for it
        self.dag.update_providers_config("""
            ecmwf:
                api:
                    discover_collections:
                        fetch_url: 'http://new-endpoint'
                    need_auth: False
            """)

        self.dag.update_collections_list(ext_collections_conf)

        ecmwf_config = self.dag.db.get_fb_config("ecmwf", {"foo", "bar"})

        self.assertIn("foo", ecmwf_config["products"])
        self.assertEqual(self.dag.get_collection("foo").license, "WTFPL")

        self.assertIn("bar", ecmwf_config["products"])
        self.assertEqual(self.dag.get_collection("bar").title, "Bar collection")

    def test_update_collections_list_without_plugin(self):
        """Core api.update_collections_list without search and api plugin do nothing"""
        with open(os.path.join(TEST_RESOURCES_PATH, "ext_collections.json")) as f:
            ext_collections_conf = json.load(f)

        earth_search_config = self.dag.db.get_fb_config("earth_search", {"foo", "bar"})

        self.assertNotIn("foo", earth_search_config["products"])
        self.assertIsNone(self.dag.get_collection("foo"))

        self.assertNotIn("bar", earth_search_config["products"])
        self.assertIsNone(self.dag.get_collection("bar"))

        # Remove search plugin from the DB record directly
        full_config = self.dag.db.get_fb_config("earth_search")
        full_config.pop("search", None)
        self.dag.db.upsert_fb_configs([ProviderConfig.from_mapping(full_config)])

        self.dag.update_collections_list(ext_collections_conf)

        earth_search_config = self.dag.db.get_fb_config("earth_search", {"foo", "bar"})

        self.assertNotIn("foo", earth_search_config["products"])
        self.assertIsNone(self.dag.get_collection("foo"))

        self.assertNotIn("bar", earth_search_config["products"])
        self.assertIsNone(self.dag.get_collection("bar"))

    def test_update_collections_list_errors_handling(self):
        """Core api.update_collections_list must skip a collection with a log if its id is not a string and
        must log a summary for a provider if an attribute (except id) of at least one of its collection has
        bad formatted attributed even if collection validation is disabled
        """
        provider = "earth_search"
        try:
            # ensure validation is disabled for collections
            os.environ["EODAG_VALIDATE_COLLECTIONS"] = "False"

            # case when an argument of the collection (except id) is wrong

            with open(os.path.join(TEST_RESOURCES_PATH, "ext_collections.json")) as f:
                ext_collections_conf = json.load(f)

            # set the external "collections_config" conf with wrong attribute "processing_level"
            ext_collections_conf[provider]["collections_config"].update(
                {"foo": {"processing_level": 100}}
            )

            processing_level_value = ext_collections_conf[provider][
                "collections_config"
            ]["foo"]["processing_level"]
            self.assertIn("processing_level", Collection.model_fields)
            self.assertNotIn("processing_level", Collection.__static_fields__)
            self.assertNotEqual(
                processing_level_value,
                Collection.model_fields["processing_level"].get_default(),
            )

            # set the external "collections_config" conf with wrong unknown attribute "qux"
            ext_collections_conf[provider]["collections_config"].update(
                {"bar": {"qux": "quux"}}
            )

            self.assertNotIn("qux", Collection.model_fields)

            # update the external conf with wrong static attribute "type" in a new collection
            ext_collections_conf[provider]["providers_config"].update(
                {
                    "foobar": {
                        "collection": "foobar",
                        "metadata_mapping": {"cloudCover": "$.null"},
                    }
                }
            )

            ext_collections_conf[provider]["collections_config"].update(
                {"foobar": {"type": "foo"}}
            )

            type_value = ext_collections_conf[provider]["collections_config"]["foobar"][
                "type"
            ]
            self.assertIn("type", Collection.__static_fields__)
            self.assertNotEqual(
                type_value, Collection.model_fields["type"].get_default()
            )

            # update the external conf with right attributes in a new collection:
            # - "keywords", which is part of the model with a not null value with a null default value
            # - "extent", which is part of the model with same not null value and default value
            # - "type", which is a static field set to the default value
            # - "stac_version", which is a static field set to None
            # - "processing:level", which is an alias of a field of the model
            ext_collections_conf[provider]["providers_config"].update(
                {
                    "qux": {
                        "collection": "qux",
                        "metadata_mapping": {"cloudCover": "$.null"},
                    }
                }
            )

            ext_collections_conf[provider]["collections_config"].update(
                {
                    "qux": {
                        "keywords": "foo",
                        "extent": {
                            "spatial": {"bbox": [[-180, -90, 180, 90]]},
                            "temporal": {"interval": [[None, None]]},
                        },
                        "type": "Collection",
                        "stac_version": None,
                        "processing:level": "L1",
                    }
                }
            )

            self.assertIn("keywords", Collection.model_fields)
            self.assertIsNone(Collection.model_fields["keywords"].get_default())

            extent_value = ext_collections_conf[provider]["collections_config"]["qux"][
                "extent"
            ]
            self.assertIn("extent", Collection.model_fields)
            # value and default value are evaluated as equal even if the default value has float elements in "bbox"
            self.assertDictEqual(
                extent_value,
                Collection.model_fields["extent"].get_default().model_dump(mode="json"),
            )

            type_value = ext_collections_conf[provider]["collections_config"]["qux"][
                "type"
            ]
            self.assertIn("type", Collection.__static_fields__)
            self.assertEqual(type_value, Collection.model_fields["type"].get_default())

            stac_version_value = ext_collections_conf[provider]["collections_config"][
                "qux"
            ]["stac_version"]
            self.assertIn("stac_version", Collection.__static_fields__)
            self.assertNotEqual(
                stac_version_value, Collection.model_fields["type"].get_default()
            )
            self.assertIsNone(stac_version_value)

            self.assertEqual(
                "processing:level",
                Collection.get_collection_alias_from_field("processing_level"),
            )

            # log a message to tell that bad attributes have been skipped on collections of the provider
            with self.assertLogs(level="DEBUG") as cm:
                self.dag.update_collections_list(ext_collections_conf)

            self.assertIn(
                f"bad formatted attributes skipped for 3 collection(s) on {provider}",
                str(cm.output),
            )

            self.assertEqual(
                len(ext_collections_conf[provider]["collections_config"]), 4
            )
            self.assertIn(f"Added 4 collections for {provider}", str(cm.output))

            # check that collections has been added to configs
            collections_id = {"foo", "bar", "foobar", "qux"}
            earth_search_config = self.dag.db.get_fb_config(
                "earth_search", collections_id
            )
            for new_coll in collections_id:
                self.assertIn(new_coll, earth_search_config["products"])
                self.assertIsNotNone(self.dag.get_collection(new_coll))

            # case when id is not a string case

            with open(os.path.join(TEST_RESOURCES_PATH, "ext_collections.json")) as f:
                ext_collections_conf = json.load(f)

            # update the external conf with an id which is not a string
            ext_collections_conf[provider]["providers_config"].update(
                {
                    100: {
                        "collection": 100,
                        "metadata_mapping": {"cloudCover": "$.null"},
                    }
                }
            )

            ext_collections_conf[provider]["collections_config"].update(
                {
                    100: {
                        "title": "Foo collection",
                    }
                }
            )

            # log a message to tell that the collection has been skipped
            with self.assertLogs(level="DEBUG") as cm:
                self.dag.update_collections_list(ext_collections_conf)

            self.assertIn(
                f"Collection 100 has been pruned on provider {provider} "
                "because its id was incorrectly parsed for eodag",
                str(cm.output),
            )

            # check that the collection has not been added to configs
            self.assertNotIn(
                100, self.dag.db.get_fb_config("earth_search", {100})["products"]
            )
            self.assertIsNone(self.dag.get_collection(100))

        finally:
            # remove the environment variable
            os.environ.pop("EODAG_VALIDATE_COLLECTIONS", None)

    @mock.patch(
        "eodag.plugins.search.qssearch.QueryStringSearch.discover_collections",
        autospec=True,
        return_value={
            "providers_config": {"foo": {"_collection": "foo"}},
            "collections_config": {"foo": {"title": "Foo collection"}},
        },
    )
    def test_discover_collections(self, mock_plugin_discover_collections):
        """Core api must fetch providers for collections"""
        ext_collections_conf = self.dag.discover_collections(provider="earth_search")
        self.assertEqual(
            ext_collections_conf["earth_search"]["providers_config"]["foo"][
                "_collection"
            ],
            "foo",
        )
        self.assertEqual(
            ext_collections_conf["earth_search"]["collections_config"]["foo"]["title"],
            "Foo collection",
        )

    @mock.patch(
        "eodag.plugins.apis.ecmwf.EcmwfApi.discover_collections",
        autospec=True,
        return_value={
            "providers_config": {"foo": {"_collection": "foo"}},
            "collections_config": {"foo": {"title": "Foo collection"}},
        },
    )
    def test_discover_collections_with_api_plugin(
        self, mock_plugin_discover_collections
    ):
        """Core api must fetch providers with api plugin for collections"""
        self.dag.update_providers_config("""
            ecmwf:
                api:
                    discover_collections:
                        fetch_url: 'http://new-endpoint'
                    need_auth: False
            """)
        ext_collections_conf = self.dag.discover_collections(provider="ecmwf")
        self.assertEqual(
            ext_collections_conf["ecmwf"]["providers_config"]["foo"]["_collection"],
            "foo",
        )
        self.assertEqual(
            ext_collections_conf["ecmwf"]["collections_config"]["foo"]["title"],
            "Foo collection",
        )

    def test_discover_collections_without_plugin(self):
        """Core api must not fetch providers without search and api plugins"""
        # Remove search plugin from earth_search in the DB
        full_config = self.dag.db.get_fb_config("earth_search")
        full_config.pop("search", None)
        self.dag.db.upsert_fb_configs([ProviderConfig.from_mapping(full_config)])

        ext_collections_conf = self.dag.discover_collections(provider="earth_search")
        self.assertEqual(ext_collections_conf, {})

    def test_discover_collections_ko(self):
        """Core api must raise an error while discovering collections
        if given provider does not pass the check or is not fetchable
        """
        # with a provider that does not pass the check, an error is expected
        unknown_name = "foo"
        self.assertNotIn(unknown_name, self.dag.get_providers().keys())
        with self.assertRaisesRegex(
            UnsupportedProvider, f"{unknown_name}: provider is not recognised by eodag"
        ):
            self.dag.discover_collections(provider=unknown_name)

        # with a provider that is not fetchable, a log message is expected
        non_fetchable_name = list(self.dag.get_providers(fetchable=False).keys())[0]
        with self.assertLogs(level="INFO") as cm:
            self.dag.discover_collections(provider=non_fetchable_name)

        self.assertIn(
            f"The requested provider is not fetchable: {non_fetchable_name}",
            str(cm.output),
        )

    @mock.patch("eodag.api.core.get_ext_collections_conf", autospec=True)
    @mock.patch(
        "eodag.api.core.EODataAccessGateway.discover_collections", autospec=True
    )
    def test_fetch_collections_list(
        self, mock_discover_collections, mock_get_ext_collections_conf
    ):
        """Core api must fetch collections list and update if needed"""
        default_ext_collections_cfg_uri = self.dag.settings.ext_collections_cfg_uri

        fetchable_providers = self.dag.db.get_federation_backends(
            enabled=True, fetchable=True
        )

        # check that no provider has already been fetched
        for provider in fetchable_providers:
            p_collections_nb = self.dag.db.collections_search(
                federation_backends=[provider]
            )[1]
            self.assertEqual(self.p_collections_nb[provider], p_collections_nb)

        # check that by default get_ext_collections_conf() is called with settings value
        self.dag.fetch_collections_list()
        mock_get_ext_collections_conf.assert_called_with(
            self.dag.settings.ext_collections_cfg_uri
        )

        # check that with an empty/mocked ext-conf, no provider has been fetched
        for provider in fetchable_providers:
            p_collections_nb = self.dag.db.collections_search(
                federation_backends=[provider]
            )[1]
            self.assertEqual(self.p_collections_nb[provider], p_collections_nb)

        # check that runtime settings override is used as get_ext_collections_conf() arg
        self.dag.settings.ext_collections_cfg_uri = "some/file"
        self.dag.fetch_collections_list()
        mock_get_ext_collections_conf.assert_called_with("some/file")
        self.dag.settings.ext_collections_cfg_uri = default_ext_collections_cfg_uri

        # check that with a non-empty ext-conf, a provider will be marked as fetched, and eodag conf updated
        mock_get_ext_collections_conf.return_value = {
            "earth_search": {
                "providers_config": {"foo": {"_collection": "foo"}},
                "collections_config": {"foo": {"title": "Foo collection"}},
            }
        }
        # add an empty ext-conf for other providers to prevent them to be fetched
        for provider in self.dag.providers.values():
            if provider != "earth_search" and provider in fetchable_providers:
                mock_get_ext_collections_conf.return_value[provider.name] = {}

        self.dag.fetch_collections_list()
        p_collections_nb = self.dag.db.collections_search(
            federation_backends=["earth_search"]
        )[1]
        self.assertGreaterEqual(p_collections_nb, self.p_collections_nb["earth_search"])
        self.assertDictEqual(
            self.dag.db.get_fb_config("earth_search", {"foo"})["products"]["foo"],
            {"_collection": "foo"},
        )
        self.assertEqual(
            self.dag.get_collection("foo"),
            Collection.create_with_dag(
                self.dag,
                id="foo",
                title="Foo collection",
                federation_backends=["earth_search"],
            ),
        )

        # update existing provider conf and check that discover_collections() is launched for it
        self.assertEqual(mock_discover_collections.call_count, 0)
        self.dag.update_providers_config("""
            earth_search:
                search:
                    discover_collections:
                        fetch_url: 'http://new-endpoint'
            """)
        self.dag.fetch_collections_list()
        mock_discover_collections.assert_called_once_with(
            self.dag, provider="earth_search"
        )

        # add new provider conf and check that discover_collections() is launched for it
        self.assertEqual(mock_discover_collections.call_count, 1)
        self.dag.update_providers_config("""
            foo_provider:
                search:
                    type: StacSearch
                    api_endpoint: https://foo.bar/search
                products:
                    GENERIC_COLLECTION:
                        _collection: '{collection}'
            """)
        self.dag.fetch_collections_list()
        mock_discover_collections.assert_called_with(self.dag, provider="foo_provider")
        # discover_collections() should have been called 2 more times
        # (once per dynamically configured provider)
        self.assertEqual(mock_discover_collections.call_count, 3)

        # now check that if provider is specified, only this one is fetched
        mock_discover_collections.reset_mock()
        self.dag.fetch_collections_list(provider="foo_provider")
        mock_discover_collections.assert_called_once_with(
            self.dag, provider="foo_provider"
        )

    @mock.patch("eodag.api.core.get_ext_collections_conf", autospec=True)
    @mock.patch(
        "eodag.api.core.EODataAccessGateway.discover_collections", autospec=True
    )
    def test_fetch_collections_list_without_ext_conf(
        self, mock_discover_collections, mock_get_ext_collections_conf
    ):
        """Core api must not fetch collections list and must discover collections without ext-conf"""
        fetchable_providers = self.dag.db.get_federation_backends(
            enabled=True, fetchable=True
        )

        # check that no provider has already been fetched
        for provider in fetchable_providers:
            p_collections_nb = self.dag.db.collections_search(
                federation_backends=[provider]
            )[1]
            self.assertEqual(self.p_collections_nb[provider], p_collections_nb)

        # check that without an ext-conf, discover_collections() is launched for it
        mock_get_ext_collections_conf.return_value = {}
        self.dag.fetch_collections_list()
        self.assertEqual(mock_discover_collections.call_count, 1)

        # check that without an ext-conf, no provider has been fetched
        for provider in fetchable_providers:
            p_collections_nb = self.dag.db.collections_search(
                federation_backends=[provider]
            )[1]
            self.assertEqual(self.p_collections_nb[provider], p_collections_nb)

    @mock.patch("eodag.api.core.get_ext_collections_conf", autospec=True)
    @mock.patch(
        "eodag.api.core.EODataAccessGateway.discover_collections", autospec=True
    )
    def test_fetch_collections_list_updated_system_conf(
        self, mock_discover_collections, mock_get_ext_collections_conf
    ):
        """fetch_collections_list must launch collections discovery for new system-wide providers"""
        from eodag.utils import PLUGINS_TOPIC_KEYS
        from tests.context import PluginConfig

        # add a new system-wide provider not listed in ext-conf
        new_default_conf = load_provider_configs()
        config_dict = new_default_conf["earth_search"].__dict__.copy()
        config_dict["name"] = "new_provider"

        for key in PLUGINS_TOPIC_KEYS:
            if key in config_dict and isinstance(config_dict[key], PluginConfig):
                config_dict[key] = config_dict[key].__dict__

        new_default_conf["new_provider"] = ProviderConfig.from_mapping(config_dict)

        with mock.patch(
            "eodag.api.core.load_provider_configs",
            return_value=new_default_conf,
            autospec=True,
        ):
            self.dag = EODataAccessGateway()
            default_ext_collections_cfg_uri = self.dag.settings.ext_collections_cfg_uri

            mock_get_ext_collections_conf.return_value = {}

            # disabled collections discovery
            self.dag.settings.ext_collections_cfg_uri = ""
            self.dag.fetch_collections_list()
            mock_get_ext_collections_conf.assert_called_with("")
            mock_discover_collections.assert_not_called()

            mock_discover_collections.reset_mock()

            self.dag.settings.ext_collections_cfg_uri = default_ext_collections_cfg_uri

            # add an empty ext-conf for other providers to prevent them to be fetched
            fetchable_providers = self.dag.db.get_federation_backends(
                enabled=True, fetchable=True
            )
            for provider in self.dag.providers.values():
                if provider != "new_provider" and provider in fetchable_providers:
                    mock_get_ext_collections_conf.return_value[provider] = {}

            self.dag.fetch_collections_list()
            mock_discover_collections.assert_called_once_with(
                self.dag, provider="new_provider"
            )

    @mock.patch(
        "eodag.api.core.EODataAccessGateway.discover_collections", autospec=True
    )
    def test_fetch_collections_list_disabled(self, mock_discover_collections):
        """An empty ext collections URI still falls back to collections discovery."""
        # configure an empty external collections URI
        self.dag.settings.ext_collections_cfg_uri = ""

        # default settings still fall back to discover_collections
        self.dag.fetch_collections_list()
        mock_discover_collections.assert_not_called()

        mock_discover_collections.reset_mock()

        # only user-defined providers must be fetched
        self.dag.update_providers_config("""
            earth_search:
                search:
                    discover_collections:
                        fetch_url: 'http://new-endpoint'
            foo_provider:
                search:
                    type: StacSearch
                    api_endpoint: https://foo.bar/search
                products:
                    GENERIC_COLLECTION:
                        _collection: '{collection}'
            """)
        self.dag.fetch_collections_list()
        self.assertEqual(
            mock_discover_collections.call_args_list,
            [
                mock.call(self.dag, provider="earth_search"),
                mock.call(self.dag, provider="foo_provider"),
            ],
        )

    def test_fetch_collections_list_ko(self):
        """Core api must raise errors while fetching collections list
        if given provider does not pass the check or is not fetchable
        """
        # with a provider that does not pass the check, an error is expected
        unknown_name = "foo"
        self.assertNotIn(unknown_name, self.dag.get_providers().keys())
        with self.assertRaisesRegex(
            UnsupportedProvider, f"{unknown_name}: provider is not recognised by eodag"
        ):
            self.dag.fetch_collections_list(provider=unknown_name)

        non_fetchable_name = list(self.dag.get_providers(fetchable=False).keys())[0]

        # with a provider that is not fetchable, a log message is expected
        with self.assertLogs(level="INFO") as cm:
            self.dag.fetch_collections_list(provider=non_fetchable_name)

        self.assertIn(
            f"The requested provider is not fetchable: {non_fetchable_name}",
            str(cm.output),
        )

    def test_core_object_set_default_locations_config(self):
        """The core object must set the default locations config on instantiation"""
        default_shpfile = os.path.join(
            self.conf_dir, "shp", "ne_110m_admin_0_map_units.shp"
        )
        self.assertIsInstance(self.dag.locations_config, list)
        self.assertEqual(
            self.dag.locations_config,
            [dict(attr="ADM0_A3_US", name="country", path=default_shpfile)],
        )

    def test_core_object_locations_file_not_found(self):
        """The core object must create a default locations file when the configured file is missing"""
        missing_locations_path = os.path.join(
            self.tmp_home_dir.name, "missing_locations.yml"
        )
        dag = EODataAccessGateway(locations_conf_path=missing_locations_path)
        self.assertTrue(os.path.exists(missing_locations_path))
        self.assertEqual(
            dag.locations_config,
            [
                {
                    "attr": "ADM0_A3_US",
                    "name": "country",
                    "path": os.path.join(
                        self.conf_dir, "shp", "ne_110m_admin_0_map_units.shp"
                    ),
                }
            ],
        )

    def test_providers_attribute_only_returns_enabled(self):
        """Providers property must only return enabled providers;
        a provider that is disabled must not appear in it
        """
        # pick a provider that is currently enabled
        provider_name = list(self.dag.providers.keys())[0]
        self.assertIn(provider_name, self.dag.providers)

        # disable it: from_mapping() always resets enabled=True, so set it after
        provider_config = ProviderConfig.from_mapping(
            self.dag.db.get_fb_config(provider_name)
        )
        provider_config.enabled = False
        self.dag.db.upsert_fb_configs([provider_config])
        # restore the provider at the end of the test, even if assertions fail
        self.addCleanup(self.dag.db.restore_fbs)

        # the disabled provider must not appear in the providers property (enabled only)
        self.assertNotIn(provider_name, self.dag.providers)

        # but it is accessible when not filtering on enabled state
        self.assertIn(provider_name, self.dag.get_providers(enabled=None))
        self.assertIn(provider_name, self.dag.get_providers(enabled=False))

    def test_get_providers(self):
        """get_providers must filter providers by name, collection, enabled, fetchable and limit"""
        all_names = set(self.dag.get_providers().keys())
        self.assertTrue(all_names)

        # --- names ---
        # single name
        result = self.dag.get_providers(names=["sara"])
        self.assertEqual(set(result.keys()), {"sara"})

        # multiple names
        result = self.dag.get_providers(names=["sara", "creodias"])
        self.assertSetEqual(set(result.keys()), {"sara", "creodias"})

        # unknown name returns empty
        result = self.dag.get_providers(names=["does_not_exist"])
        self.assertEqual(len(result), 0)

        # --- collection ---
        # a known collection is served by a subset of providers
        result_s2 = self.dag.get_providers(collection="S2_MSI_L1C")
        self.assertIn("sara", result_s2)
        self.assertLess(len(result_s2), len(all_names))
        # every returned provider must actually have that collection configured
        for provider_name in result_s2:
            provider_cfg = self.dag.db.get_fb_config(
                provider_name, collections={"S2_MSI_L1C"}
            )
            self.assertIn("S2_MSI_L1C", provider_cfg["products"])
        # providers NOT in the result must not have the collection
        for provider_name in all_names - set(result_s2.keys()):
            provider_cfg = self.dag.db.get_fb_config(
                provider_name, collections={"S2_MSI_L1C"}
            )
            self.assertNotIn("S2_MSI_L1C", provider_cfg["products"])

        # an unknown collection returns no provider
        result_unknown = self.dag.get_providers(collection="UNKNOWN_COLLECTION")
        self.assertEqual(len(result_unknown), 0)

        # --- enabled ---
        # disable one provider for the duration of this sub-test
        disabled_name = list(self.dag.get_providers().keys())[-1]
        cfg = ProviderConfig.from_mapping(self.dag.db.get_fb_config(disabled_name))
        cfg.enabled = False
        self.dag.db.upsert_fb_configs([cfg])
        self.addCleanup(self.dag.db.restore_fbs)

        # enabled=None (default): all providers, enabled and disabled
        result_all = self.dag.get_providers(enabled=None)
        self.assertIn(disabled_name, result_all)
        self.assertEqual(len(result_all), len(all_names))

        # enabled=True: only enabled providers
        result_enabled = self.dag.get_providers(enabled=True)
        self.assertNotIn(disabled_name, result_enabled)
        self.assertEqual(len(result_enabled), len(all_names) - 1)

        # enabled=False: only disabled providers
        result_disabled = self.dag.get_providers(enabled=False)
        self.assertIn(disabled_name, result_disabled)
        self.assertEqual(len(result_disabled), 1)

        # --- fetchable ---
        fetchable = self.dag.get_providers(fetchable=True, enabled=True)
        non_fetchable = self.dag.get_providers(fetchable=False, enabled=True)
        # both sets are non-empty and together cover the set of enabled providers
        self.assertTrue(len(fetchable) > 0)
        self.assertTrue(len(non_fetchable) > 0)
        self.assertSetEqual(
            set(fetchable.keys()) | set(non_fetchable.keys()),
            set(result_enabled.keys()),
        )
        # no provider appears in both
        self.assertSetEqual(set(fetchable.keys()) & set(non_fetchable.keys()), set())

        # --- limit ---
        result_limited = self.dag.get_providers(limit=1)
        self.assertEqual(len(result_limited), 1)

        result_limited_3 = self.dag.get_providers(limit=3)
        self.assertEqual(len(result_limited_3), 3)

        # --- combinations ---
        # names + enabled=True: known names, only the enabled one
        result = self.dag.get_providers(names=["sara", disabled_name], enabled=True)
        self.assertIn("sara", result)
        self.assertNotIn(disabled_name, result)

        # collection + limit: at most limit providers for that collection
        result = self.dag.get_providers(collection="S2_MSI_L1C", limit=2)
        self.assertLessEqual(len(result), 2)

        # fetchable=True + limit=1: first fetchable provider
        result = self.dag.get_providers(fetchable=True, limit=1)
        self.assertEqual(len(result), 1)
        self.assertIn(list(result.keys())[0], fetchable)

    def test_get_version(self):
        """Test if the version we get is the current one"""
        version_str = self.dag.get_version()
        self.assertEqual(eodag_version, version_str)

    def test_available_providers(self) -> None:
        """available_providers must list available provider names sorted like providers"""
        self.assertEqual(self.dag.available_providers(), self.dag.providers.names)

    def test_available_providers_for_collection(self) -> None:
        """available_providers must filter providers by collection"""
        self.assertEqual(
            self.dag.available_providers(collection="S2_MSI_L1C"),
            list(
                self.dag.db.get_federation_backends(
                    enabled=True, collection="S2_MSI_L1C"
                )
            ),
        )

    def test_set_preferred_provider(self):
        """set_preferred_provider must set the preferred provider with increasing priority"""
        self.assertEqual(self.dag.get_preferred_provider(), ("aws_eos", 0))

        self.assertRaises(
            UnsupportedProvider, self.dag.set_preferred_provider, "unknown"
        )

        self.dag.set_preferred_provider("creodias")
        self.assertEqual(self.dag.get_preferred_provider(), ("creodias", 1))

        self.dag.set_preferred_provider("cop_dataspace")
        self.assertEqual(self.dag.get_preferred_provider(), ("cop_dataspace", 2))

        self.dag.set_preferred_provider("creodias")
        self.assertEqual(self.dag.get_preferred_provider(), ("creodias", 3))

        # check that the providers are correctly ordered by priority and name in "providers" property
        self.assertListEqual(
            ["creodias", "cop_dataspace"], list(self.dag.providers.keys())[:2]
        )

    def test_set_preferred_provider_disabled(self):
        """set_preferred_provider must raise MisconfiguredError for a disabled provider."""
        # disable the provider during this test
        cfg = ProviderConfig.from_mapping(self.dag.db.get_fb_config("creodias"))
        cfg.enabled = False
        self.dag.db.upsert_fb_configs([cfg])
        self.addCleanup(self.dag.db.restore_fbs)

        self.dag._plugins_manager.disabled_providers_reasons["creodias"] = {
            "reason": "provider needing auth for search has been disabled because no credentials could be found",
            "reason_type": "missing_credentials",
        }
        try:
            self.assertRaisesRegex(
                MisconfiguredError,
                "creodias: provider needing auth for search has been disabled because no credentials could be found",
                self.dag.set_preferred_provider,
                "creodias",
            )
        finally:
            self.dag._plugins_manager.disabled_providers_reasons.pop("creodias", None)

    def test_get_preferred_provider(self):
        """get_preferred_provider must return the highest-priority enabled provider,
        respect enabled_only, and raise EodagError when no provider is enabled
        """
        from eodag.utils.exceptions import EodagError

        # default (enabled_only=True): highest-priority enabled provider
        name, priority = self.dag.get_preferred_provider()
        self.assertEqual(name, "aws_eos")
        self.assertEqual(priority, 0)

        # disable the top provider to exercise the enabled_only flag
        cfg = ProviderConfig.from_mapping(self.dag.db.get_fb_config("aws_eos"))
        cfg.enabled = False
        self.dag.db.upsert_fb_configs([cfg])
        self.addCleanup(self.dag.db.restore_fbs)

        # enabled_only=True (default): aws_eos is skipped, the next highest-priority
        # enabled provider is returned
        name_enabled, _ = self.dag.get_preferred_provider(enabled_only=True)
        self.assertNotEqual(name_enabled, "aws_eos")

        # enabled_only=False: aws_eos is included despite being disabled and wins
        # because it still holds the highest priority
        name_all, priority_all = self.dag.get_preferred_provider(enabled_only=False)
        self.assertEqual(name_all, "aws_eos")
        self.assertEqual(priority_all, 0)

        # error case: EodagError is raised when every provider is disabled
        for p_name in list(self.dag.get_providers(enabled=True).keys()):
            p_cfg = ProviderConfig.from_mapping(self.dag.db.get_fb_config(p_name))
            p_cfg.enabled = False
            self.dag.db.upsert_fb_configs([p_cfg])

        with self.assertRaises(EodagError) as ctx:
            self.dag.get_preferred_provider()
        self.assertIn("No provider enabled", str(ctx.exception))

    def test_update_providers_config(self):
        """update_providers_config accepts yaml_conf and dict_conf, handles both new and
        existing providers, updates _creds_store with credentials and re-enables a provider
        that has been disabled when its credentials are provided.
        """
        # --- yaml_conf: add a new provider ---
        new_config = """
            my_new_provider:
                search:
                    type: StacSearch
                    api_endpoint: https://api.my_new_provider/search
                products:
                    GENERIC_COLLECTION:
                        _collection: '{collection}'
            """
        self.dag.update_providers_config(new_config)
        self.assertIsInstance(self.dag.providers["my_new_provider"], Provider)
        self.assertEqual(self.dag.providers["my_new_provider"].priority, 0)

        # run a 2nd time: check that it does not raise an error
        self.dag.update_providers_config(new_config)

        # --- dict_conf: update an attribute of an existing provider ---
        original_endpoint = self.dag.db.get_fb_config("sara")["search"]["api_endpoint"]
        self.dag.update_providers_config(
            dict_conf={
                "sara": {"search": {"api_endpoint": "https://new-sara.fr/api/v1"}}
            }
        )
        self.assertEqual(
            self.dag.db.get_fb_config("sara")["search"]["api_endpoint"],
            "https://new-sara.fr/api/v1",
        )
        # restore original endpoint
        self.dag.update_providers_config(
            dict_conf={"sara": {"search": {"api_endpoint": original_endpoint}}}
        )

        # --- _creds_store: empty before credentials are added, populated after ---
        auth_provider = "my_auth_provider"
        self.assertNotIn(auth_provider, self.dag._creds_store)

        # add a provider that requires auth but supply no credentials → disabled by disable_providers
        self.dag.update_providers_config(
            dict_conf={
                auth_provider: {
                    "search": {
                        "type": "StacSearch",
                        "api_endpoint": "https://api.auth_provider/search",
                        "need_auth": True,
                    },
                    "products": {GENERIC_COLLECTION: {"_collection": "{collection}"}},
                }
            }
        )
        # no credentials → _creds_store still has nothing for this provider
        self.assertFalse(self.dag._creds_store.get(auth_provider))
        # the provider is disabled (not in the enabled-only `providers` property)
        self.assertNotIn(auth_provider, self.dag.providers)
        # the provider is listed in the disabled providers reasons because it is disabled
        self.assertIn(
            auth_provider, self.dag._plugins_manager.disabled_providers_reasons
        )

        # --- disabled → enabled: add credentials → provider becomes enabled ---
        with self.assertLogs(level="INFO") as cm:
            self.dag.update_providers_config(
                dict_conf={
                    auth_provider: {
                        "auth": {
                            "type": "HTTPBasicAuth",
                            "credentials": {
                                "username": "testuser",
                                "password": "testpass",
                            },
                        }
                    }
                }
            )
        # credentials are now in _creds_store
        self.assertIn(auth_provider, self.dag._creds_store)
        self.assertIn("auth", self.dag._creds_store[auth_provider])
        self.assertEqual(
            self.dag._creds_store[auth_provider]["auth"],
            {"username": "testuser", "password": "testpass"},
        )
        # provider is enabled
        self.assertIn(auth_provider, self.dag.providers)
        # the provider should have been restored from the disabled configurations
        self.assertNotIn(
            auth_provider, self.dag._plugins_manager.disabled_providers_reasons
        )
        # an info log should have been emitted indicating the provider was restored
        self.assertIn(
            f"{auth_provider}: provider restored from the disabled configurations",
            str(cm.output),
        )

        # --- a disabled provider stays disabled after update_providers_config ---
        # update_providers_config calls restore_fbs() internally (which temporarily
        # re-enables all disabled providers), then disable_providers() re-evaluates.
        # A provider with need_auth=True and no credentials is disabled again
        # even when update_providers_config patches it with a benign change.
        no_creds_provider = "my_no_creds_provider"
        self.dag.update_providers_config(
            dict_conf={
                no_creds_provider: {
                    "search": {
                        "type": "StacSearch",
                        "api_endpoint": "https://api.no_creds/search",
                        "need_auth": True,
                    },
                    "products": {GENERIC_COLLECTION: {"_collection": "{collection}"}},
                }
            }
        )
        # disabled immediately: need_auth=True but no credentials
        self.assertNotIn(no_creds_provider, self.dag.providers)

        # calling update_providers_config on it WITHOUT adding credentials keeps it disabled
        self.dag.update_providers_config(
            dict_conf={
                no_creds_provider: {
                    "search": {"api_endpoint": "https://api.no_creds/v2/search"}
                }
            }
        )
        # endpoint was updated in the DB...
        self.assertEqual(
            self.dag.db.get_fb_config(no_creds_provider)["search"]["api_endpoint"],
            "https://api.no_creds/v2/search",
        )
        # ...but the provider is still disabled
        self.assertNotIn(no_creds_provider, self.dag.providers)

    @mock.patch(
        "eodag.plugins.search.qssearch.requests.Session.get",
        autospec=True,
        side_effect=RequestException,
    )
    @mock.patch(
        "eodag.plugins.manager.PluginManager.get_auth_plugin",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.StacSearch.discover_queryables",
        autospec=True,
        return_value={},
    )
    def test_list_queryables(
        self,
        mock_stacsearch_discover_queryables: mock.Mock,
        mock_auth_plugin: mock.Mock,
        mock_requests_get: mock.Mock,
    ) -> None:
        """list_queryables must return queryables list adapted to provider and collection"""
        with self.assertRaises(UnsupportedProvider):
            self.dag.list_queryables(provider="not_supported_provider")

        with self.assertRaises(RequestError):
            self.dag.list_queryables(collection="not_supported_collection")

        # No provider & no collection
        queryables_none_none = self.dag.list_queryables()
        expected_result = model_fields_to_annotated(CommonQueryables.model_fields)
        self.assertEqual(len(queryables_none_none), len(expected_result))
        for key, queryable in queryables_none_none.items():
            # compare obj.__repr__
            self.assertEqual(str(expected_result[key]), str(queryable))
        self.assertTrue(queryables_none_none.additional_properties)

        # Only provider
        # when only a provider is specified, return the union of the queryables for all collections
        with mock.patch.object(
            self.dag,
            "list_collections",
            return_value=self.dag.list_collections(ids=["S1_SAR_GRD", "S2_MSI_L1C"]),
        ):
            queryables_cop_dataspace_none = self.dag.list_queryables(
                provider="cop_dataspace"
            )
        queryables_fields = Queryables.from_stac_models().model_fields
        expected_longer_result = model_fields_to_annotated(queryables_fields)
        self.assertGreater(
            len(queryables_cop_dataspace_none), len(queryables_none_none)
        )
        self.assertLess(len(queryables_cop_dataspace_none), len(expected_longer_result))
        for key, queryable in queryables_cop_dataspace_none.items():
            # compare obj.__repr__
            self.assertEqual(str(expected_longer_result[key]), str(queryable))
        self.assertTrue(queryables_cop_dataspace_none.additional_properties)

        # provider & collection
        queryables_cop_dataspace_s1grd = self.dag.list_queryables(
            provider="cop_dataspace", collection="S1_SAR_GRD"
        )
        self.assertGreater(
            len(queryables_cop_dataspace_s1grd), len(queryables_none_none)
        )
        self.assertLess(
            len(queryables_cop_dataspace_s1grd), len(expected_longer_result)
        )
        for key, queryable in queryables_cop_dataspace_s1grd.items():
            if key == "collection":
                self.assertEqual("S1_SAR_GRD", queryable.__metadata__[0].get_default())
            else:
                # compare obj.__repr__
                self.assertEqual(str(expected_longer_result[key]), str(queryable))
        self.assertTrue(queryables_cop_dataspace_s1grd.additional_properties)

        # provider & collection alias
        # result should be the same if alias is used
        original_s1grd = self.dag.get_collection("S1_SAR_GRD")
        assert original_s1grd is not None
        # add an alias to the collection in the DB (still linked to cop_dataspace via internal_id S1_SAR_GRD)
        self.dag.db.upsert_collections(
            CollectionsDict(
                [
                    Collection(
                        alias="S1_SG", **original_s1grd.model_dump(exclude={"alias"})
                    )
                ]
            )
        )
        queryables_cop_dataspace_s1grd_alias = self.dag.list_queryables(
            provider="cop_dataspace", collection="S1_SG"
        )
        self.assertEqual(
            len(queryables_cop_dataspace_s1grd),
            len(queryables_cop_dataspace_s1grd_alias),
        )
        self.assertEqual(
            "S1_SG",
            queryables_cop_dataspace_s1grd_alias["collection"]
            .__metadata__[0]
            .get_default(),
        )
        # restore the original collection in the DB
        self.dag.db.upsert_collections(
            CollectionsDict(
                [Collection(**original_s1grd.model_dump(exclude={"alias"}))]
            )
        )

        # Only collection
        # when a collection is specified but not the provider, the union of the queryables of all providers
        # having the collection in its config is returned
        queryables_none_s1grd = self.dag.list_queryables(collection="S1_SAR_GRD")
        self.assertGreaterEqual(len(queryables_none_s1grd), len(queryables_none_none))
        self.assertGreater(
            len(queryables_none_s1grd), len(queryables_cop_dataspace_none)
        )
        self.assertGreaterEqual(
            len(queryables_none_s1grd), len(queryables_cop_dataspace_s1grd)
        )
        self.assertLess(len(queryables_none_s1grd), len(expected_longer_result))
        for key, queryable in queryables_cop_dataspace_s1grd.items():
            if key == "collection":
                self.assertEqual("S1_SAR_GRD", queryable.__metadata__[0].get_default())
            else:
                # compare obj.__repr__
                self.assertEqual(str(expected_longer_result[key]), str(queryable))
            # queryables for provider cop_dataspace are in queryables for all providers
            self.assertEqual(str(queryable), str(queryables_none_s1grd[key]))
        self.assertTrue(queryables_none_s1grd.additional_properties)

        # model_validate should validate input parameters using the queryables result
        queryables_model = queryables_cop_dataspace_s1grd.get_model()
        queryables_validated = queryables_model.model_validate(
            {"collection": "S1_SAR_GRD", "gsd": 10}
        )
        self.assertIn("gsd", queryables_validated.__dict__)
        with self.assertRaises(PydanticValidationError):
            queryables_model.model_validate({"collection": "S1_SAR_GRD", "gsd": -1})

    @mock.patch(
        "eodag.plugins.search.base.Search.list_queryables",
        autospec=True,
    )
    def test_alias_in_list_queryables(self, mock_list_queryables: mock.Mock):
        """Queryables alias must be resolved in list_queryables"""
        self.dag.list_queryables(
            provider="cop_dataspace",
            collection="S2_MSI_L1C",
            start="2025-01-01",
            end="2025-01-31",
            geom=[-10, 35, 10, 45],
        )

        # plugins are constructed fresh (no cache), so compare by call args
        # skipping the plugin self argument
        call_args = mock_list_queryables.call_args
        self.assertEqual(call_args[0][0].provider, "cop_dataspace")
        self.assertDictEqual(
            call_args[0][1],
            dict(
                collection="S2_MSI_L1C",
                start_datetime="2025-01-01",
                end_datetime="2025-01-31",
                geometry=[-10, 35, 10, 45],
            ),
        )
        self.assertListEqual(
            call_args[0][2],
            [col.id for col in self.dag.list_collections(providers=["cop_dataspace"])],
        )
        self.assertDictEqual(
            call_args[0][3],
            {
                "S2_MSI_L1C": {
                    **self.dag.get_collection("S2_MSI_L1C").model_dump(
                        mode="json", exclude={"id"}
                    ),
                    "collection": "S2_MSI_L1C",
                }
            },
        )
        self.assertEqual(call_args[0][4], "S2_MSI_L1C")
        self.assertEqual(call_args[0][5], "S2_MSI_L1C")

    @mock.patch(
        "eodag.plugins.search.build_search_result.ECMWFSearch.discover_queryables",
        autospec=True,
    )
    def test_additional_properties_in_list_queryables(
        self, mock_discover_queryables: mock.Mock
    ):
        """additional_properties in queryables must be adapted to provider's configuration"""
        # Check if discover_metadata.auto_discovery is False
        self.assertFalse(
            self.dag.db.get_fb_config("cop_marine")["search"]["discover_metadata"][
                "auto_discovery"
            ]
        )
        with mock.patch.object(
            self.dag,
            "list_collections",
            return_value=self.dag.list_collections(
                ids=[
                    "MO_INSITU_GLO_PHY_TS_OA_NRT_013_002",
                    "MO_GLOBAL_ANALYSISFORECAST_PHY_001_024",
                ]
            ),
        ):
            cop_marine_queryables = self.dag.list_queryables(provider="cop_marine")
        self.assertFalse(cop_marine_queryables.additional_properties)

        item_cop_marine_queryables = self.dag.list_queryables(
            collection="MO_INSITU_GLO_PHY_TS_OA_NRT_013_002", provider="cop_marine"
        )
        self.assertFalse(item_cop_marine_queryables.additional_properties)

        # Check if discover_metadata.auto_discovery is True
        self.assertTrue(
            self.dag.db.get_fb_config("sara")["search"]["discover_metadata"][
                "auto_discovery"
            ]
        )
        with mock.patch.object(
            self.dag,
            "list_collections",
            return_value=self.dag.list_collections(ids=["S2_MSI_L1C", "S1_SAR_GRD"]),
        ):
            sara_queryables = self.dag.list_queryables(provider="sara")
        self.assertTrue(sara_queryables.additional_properties)

        item_sara_queryables = self.dag.list_queryables(
            collection="S2_MSI_L1C", provider="sara"
        )
        self.assertTrue(item_sara_queryables.additional_properties)

        # `start`/`end` from Queryables (aliased to `start_datetime`/`end_datetime`)
        # must shadow `start_datetime`/`end_datetime` from CommonStacMetadata so that
        # only the canonical short names are exposed as queryables.
        self.assertIn("start", item_sara_queryables)
        self.assertIn("end", item_sara_queryables)
        self.assertNotIn("start_datetime", item_sara_queryables)
        self.assertNotIn("end_datetime", item_sara_queryables)

        # additional_properties set to False for EcmwfSearch plugin
        with mock.patch.object(
            self.dag,
            "list_collections",
            return_value=self.dag.list_collections(ids=["ERA5_SL", "ERA5_PL"]),
        ):
            cop_cds_queryables = self.dag.list_queryables(provider="cop_cds")
        self.assertFalse(cop_cds_queryables.additional_properties)

    @mock.patch(
        "eodag.plugins.search.build_search_result.ECMWFSearch.discover_queryables",
        autospec=True,
    )
    def test_list_queryables_with_constraints(
        self, mock_discover_queryables: mock.Mock
    ):
        # default values should be added to params
        self.dag.list_queryables(provider="cop_cds", collection="ERA5_SL")
        defaults = {
            "dataset": "reanalysis-era5-single-levels",
            "collection": "ERA5_SL",
        }
        mock_discover_queryables.assert_called_once_with(mock.ANY, **defaults)
        mock_discover_queryables.reset_mock()
        # default values + additional param
        res = self.dag.list_queryables(
            provider="cop_cds", **{"collection": "ERA5_SL", "month": "02"}
        )
        params = {
            "collection": "ERA5_SL",
            "dataset": "reanalysis-era5-single-levels",
            "month": "02",
        }
        mock_discover_queryables.assert_called_once_with(mock.ANY, **params)
        self.assertFalse(res.additional_properties)
        mock_discover_queryables.reset_mock()

        # unset default values
        self.dag.list_queryables(
            provider="cop_cds", **{"collection": "ERA5_SL", "data_format": ""}
        )
        defaults = {
            "collection": "ERA5_SL",
            "dataset": "reanalysis-era5-single-levels",
            "data_format": "",
        }
        mock_discover_queryables.assert_called_once_with(mock.ANY, **defaults)

    @mock.patch(
        "eodag.plugins.search.qssearch.StacSearch.list_queryables",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.search.build_search_result.ECMWFSearch.list_queryables",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.search.build_search_result.WekeoECMWFSearch.list_queryables",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.manager.PluginManager.get_auth_plugin",
        autospec=True,
    )
    def test_list_queryables_priority_sorted(
        self,
        get_auth_plugin: mock.Mock,
        mock_wekeo_list_queryables: mock.Mock,
        mock_ecmwf_list_queryables: mock.Mock,
        mock_dedl_list_queryables: mock.Mock,
    ):
        mock_wekeo_list_queryables.return_value = QueryablesDict(
            additional_properties=False,
            additional_information="Mocked WEkEO queryables",
            property1="value_from_wekeo",
        )

        mock_ecmwf_list_queryables.return_value = QueryablesDict(
            additional_properties=False,
            additional_information="Mocked ECMWF queryables for cop_cds",
            property1="value_cds1",
            property2="value_cds2",
        )

        mock_dedl_list_queryables.return_value = QueryablesDict(
            additional_properties=False,
            additional_information="Mocked STAC queryables for dedl",
            property1="value_dedl1",
            property2="value_dedl2",
            property3="value_dedl3",
        )

        self.dag.set_preferred_provider("wekeo_ecmwf")

        queryables = self.dag.list_queryables(collection="ERA5_SL")

        self.assertEqual(queryables["property1"], "value_from_wekeo")
        self.assertEqual(queryables["property2"], "value_cds2")
        self.assertEqual(queryables["property3"], "value_dedl3")

        self.dag.set_preferred_provider("cop_cds")

        queryables = self.dag.list_queryables(collection="ERA5_SL")

        self.assertEqual(queryables["property1"], "value_cds1")
        self.assertEqual(queryables["property2"], "value_cds2")
        self.assertEqual(queryables["property3"], "value_dedl3")

        self.dag.set_preferred_provider("dedl")

        queryables = self.dag.list_queryables(collection="ERA5_SL")

        self.assertEqual(queryables["property1"], "value_dedl1")
        self.assertEqual(queryables["property2"], "value_dedl2")
        self.assertEqual(queryables["property3"], "value_dedl3")

    @mock.patch(
        "eodag.plugins.search.qssearch.StacSearch.list_queryables",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.search.build_search_result.ECMWFSearch.list_queryables",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.search.build_search_result.WekeoECMWFSearch.list_queryables",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.manager.PluginManager.get_auth_plugin",
        autospec=True,
    )
    def test_list_queryables_additional(
        self,
        get_auth_plugin: mock.Mock,
        mock_wekeo_list_queryables: mock.Mock,
        mock_ecmwf_list_queryables: mock.Mock,
        mock_dedl_list_queryables: mock.Mock,
    ):
        mock_wekeo_list_queryables.return_value = QueryablesDict(
            additional_properties=False,
            additional_information="Mocked WEkEO queryables",
        )

        mock_ecmwf_list_queryables.return_value = QueryablesDict(
            additional_properties=False,
            additional_information="Mocked ECMWF queryables for cop_cds",
        )

        mock_dedl_list_queryables.return_value = QueryablesDict(
            additional_properties=False,
            additional_information="Mocked STAC queryables for dedl",
        )

        queryables = self.dag.list_queryables(collection="ERA5_SL")

        self.assertIn(
            "cop_cds: Mocked ECMWF queryables for cop_cds",
            queryables.additional_information,
        )
        self.assertIn(
            "wekeo_ecmwf: Mocked WEkEO queryables", queryables.additional_information
        )
        self.assertIn(
            "dedl: Mocked STAC queryables for dedl", queryables.additional_information
        )

        self.assertEqual(queryables.additional_properties, False)

        mock_dedl_list_queryables.return_value = QueryablesDict(
            additional_properties=True,
            additional_information="Mocked STAC queryables for dedl",
        )
        queryables = self.dag.list_queryables(collection="ERA5_SL")

        self.assertEqual(queryables.additional_properties, True)

    @mock.patch(
        "eodag.plugins.manager.PluginManager.get_auth_plugin",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.search.build_search_result.ECMWFSearch._fetch_data",
        autospec=True,
    )
    def test_list_queryables_dynamic_discover_queryables(
        self,
        mock__fetch_data: mock.Mock,
        mock_auth_plugin: mock.Mock,
    ):
        """ECMWFSearch must dynamically get the discover queryables configuration"""
        provider = "wekeo_ecmwf"
        # get the original cop_* provider for each wekeo_ecmwf product
        original_cop_providers = {
            pt: next(p for p in providers if p.startswith("cop_"))
            for pt, providers in self.SUPPORTED_COLLECTIONS.items()
            if provider in providers
        }
        copernicus_urls = {
            "cop_ads": "ads.atmosphere.copernicus.eu",
            "cop_cds": "cds.climate.copernicus.eu",
            "cop_ewds": "ewds.climate.copernicus.eu",
        }
        for product, original_provider in original_cop_providers.items():
            self.dag.list_queryables(provider=provider, collection=product)
            self.assertEqual(mock__fetch_data.call_count, 2)
            constraints_url = mock__fetch_data.call_args_list[0][0][1]
            form_url = mock__fetch_data.call_args_list[1][0][1]
            # check if URLs in queryables_config are the copernicus ones
            original_url = copernicus_urls[original_provider]
            self.assertIn(original_url, constraints_url)
            self.assertIn(original_url, form_url)
            mock__fetch_data.reset_mock()

    @mock.patch(
        "eodag.plugins.search.qssearch.StacSearch.discover_queryables",
        autospec=True,
        return_value={},
    )
    @mock.patch("eodag.plugins.manager.PluginManager.get_auth_plugin", autospec=True)
    def test_list_queryables_logs_authentication_error(
        self, mock_get_auth_plugin, mock_discover_queryables
    ):
        """list_queryables must ignore auth errors and log them at debug level"""
        search_plugin = mock.Mock(provider="dummy_provider")
        search_plugin.config.need_auth = True
        search_plugin.list_queryables.return_value = QueryablesDict(
            additional_properties=False
        )
        auth_plugin = mock.Mock()
        auth_plugin.authenticate.side_effect = AuthenticationError("auth failed")
        mock_get_auth_plugin.return_value = auth_plugin

        with (
            mock.patch.object(
                self.dag,
                "list_collections",
                return_value=CollectionsList([Collection(id="S2_MSI_L1C")]),
            ),
            mock.patch.object(
                self.dag,
                "_attach_collection_config",
            ),
            mock.patch.object(
                self.dag._plugins_manager,
                "get_search_plugins",
                return_value=[search_plugin],
            ),
            self.assertLogs("eodag.core", level="DEBUG") as cm,
        ):
            queryables = self.dag.list_queryables(provider="dummy_provider")

        self.assertIsInstance(queryables, QueryablesDict)
        self.assertIn(
            "queryables from provider dummy_provider could not be fetched due to an authentication error",
            str(cm.output),
        )

    def test_list_queryables_s3_providers_use_own_auth_plugin(self):
        """creodias_s3 and cop_dataspace_s3 must attach their own AwsAuth plugin."""
        from eodag.plugins.authentication.aws_auth import AwsAuth

        for provider in ("creodias_s3", "cop_dataspace_s3"):
            with self.subTest(provider=provider):
                search_plugin = next(
                    self.dag._plugins_manager.get_search_plugins(
                        collection="S1_SAR_GRD", provider=provider
                    )
                )
                auth_plugin = self.dag._plugins_manager.get_auth_plugin(search_plugin)
                self.assertIsInstance(auth_plugin, AwsAuth)
                assert auth_plugin is not None
                self.assertEqual(auth_plugin.provider, provider)

                # s3://eodata URL matching without matching_conf must still work
                url_auth_plugins = list(
                    self.dag._plugins_manager.get_auth_plugins(
                        provider, matching_url="s3://eodata/path/to/asset"
                    )
                )
                self.assertGreaterEqual(len(url_auth_plugins), 1)
                self.assertIsInstance(url_auth_plugins[0], AwsAuth)
                self.assertEqual(url_auth_plugins[0].provider, provider)

                with mock.patch.object(
                    auth_plugin,
                    "authenticate",
                    return_value=mock.sentinel.s3_resource,
                ) as mock_authenticate:
                    queryables = self.dag.list_queryables(
                        collection="S1_SAR_GRD", provider=provider
                    )
                mock_authenticate.assert_called_once_with()
                self.assertIsInstance(queryables, QueryablesDict)
                self.assertIn("collection", queryables)

        # Distinct S3 endpoints must not share credentials with each other
        creodias_s3_auth = ProviderConfig.from_mapping(
            self.dag.db.get_fb_config("creodias_s3")
        ).auth
        cop_dataspace_s3_auth = ProviderConfig.from_mapping(
            self.dag.db.get_fb_config("cop_dataspace_s3")
        ).auth
        self.assertFalse(creodias_s3_auth.matches_target_auth(cop_dataspace_s3_auth))
        self.assertFalse(cop_dataspace_s3_auth.matches_target_auth(creodias_s3_auth))

    def test_queryables_repr(self):
        """The HTML representation of queryables must be correct."""
        queryables = self.dag.list_queryables(
            provider="cop_dataspace", collection="S1_SAR_GRD"
        )
        self.assertIsInstance(queryables, QueryablesDict)
        queryables_repr = html.fromstring(queryables._repr_html_())
        self.assertIn("QueryablesDict", queryables_repr.xpath("//thead/tr/td")[0].text)
        spans = queryables_repr.xpath("//tbody/tr/td/details/summary/span")
        id_present = False
        for i, span in enumerate(spans):
            if "'id'" in span.text:
                id_present = True
                self.assertIn("str", spans[i + 1].text)
                break
        self.assertTrue(id_present)

    def test_queryables_dict_get_model(self):
        """Test that QueryablesDict creates a model with the queryables as fields."""
        queryables = self.dag.list_queryables(
            provider="cop_dataspace", collection="S1_SAR_GRD"
        )
        self.assertIsInstance(queryables, QueryablesDict)

        model = queryables.get_model()

        # check that the generated model contains exactly the queryables
        self.assertEqual(set(model.model_fields), set(queryables))

    def test_queryables_dict_get_model_json_schema(self):
        """Test the default JSON schema structure returned by QueryablesDict."""
        from typing_extensions import get_args

        queryables = self.dag.list_queryables(
            provider="cop_dataspace", collection="S1_SAR_GRD"
        )
        self.assertIsInstance(queryables, QueryablesDict)

        json_schema = queryables.get_model_json_schema()

        # check additionalProperties in the JSON schema
        self.assertEqual(
            json_schema.get("additionalProperties"), queryables.additional_properties
        )
        # check aliases in the JSON schema extra information
        self.assertEqual(
            json_schema["aliases"]["sar_polarizations"], ["sar:polarizations"]
        )

        # check that a simple class is correctly represented in the JSON schema (not with a $defs entry)
        simple_class_origin = get_args(queryables["instruments"])[0].__origin__.__name__
        simple_class_arg = get_args(queryables["instruments"])[0].__args__[0].__name__
        simple_class = f"{simple_class_origin}[{simple_class_arg}]"

        self.assertEqual(simple_class, "list[str]")
        self.assertNotIn("list[str]", json_schema["$defs"])
        self.assertNotIn("list", json_schema["$defs"])
        self.assertNotIn("str", json_schema["$defs"])

        complex_class_module = (
            get_args(queryables["providers"])[0].__args__[0].__module__
        )
        complex_class_name = get_args(queryables["providers"])[0].__args__[0].__name__
        complex_class = f"{complex_class_module}.{complex_class_name}"

        # check that a complex class is correctly represented in the JSON schema (with a $defs entry)
        self.assertEqual(complex_class, "stac_pydantic.shared.Provider")
        self.assertIn("Provider", json_schema["$defs"])
        self.assertIsInstance(json_schema["$defs"]["Provider"]["properties"], dict)

    def test_queryables_dict_get_model_json_schema_options(self):
        """Test JSON schema alias options and preservation of custom schema extras."""
        from pydantic import ConfigDict

        queryables = self.dag.list_queryables(
            provider="cop_dataspace", collection="S1_SAR_GRD"
        )
        model = queryables.get_model()

        for by_alias in (False, True):
            for include_aliases in (False, True):
                with self.subTest(by_alias=by_alias, include_aliases=include_aliases):
                    json_schema = queryables.get_model_json_schema(
                        by_alias=by_alias,
                        include_aliases=include_aliases,
                        model_config=ConfigDict(
                            json_schema_extra={"custom": "preserved"}
                        ),
                    )
                    model_schema = model.model_json_schema(by_alias=by_alias)

                    # check that by_alias controls JSON schema property names
                    self.assertEqual(
                        set(json_schema["properties"]),
                        set(model_schema["properties"]),
                    )
                    # check that additionalProperties and custom schema extras are preserved
                    self.assertEqual(
                        json_schema["additionalProperties"],
                        queryables.additional_properties,
                    )
                    self.assertEqual(json_schema["custom"], "preserved")
                    # check that validation aliases are included only when requested
                    self.assertEqual("aliases" in json_schema, include_aliases)
                    if include_aliases and by_alias:
                        # check that aliases map back to the queryable names
                        self.assertEqual(
                            json_schema["aliases"]["sar:polarizations"],
                            ["sar_polarizations"],
                        )
                        self.assertEqual(
                            json_schema["aliases"]["start_datetime"],
                            ["datetime", "start"],
                        )
                    elif include_aliases:
                        self.assertEqual(
                            json_schema["aliases"]["sar_polarizations"],
                            ["sar:polarizations"],
                        )

    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.sessions.Session.request",
        autospec=True,
    )
    def test_available_sortables(self, mock_auth_session_request):
        """available_sortables must return available sortable(s) and its (their)
        maximum number dict for providers which support the sorting feature
        """
        self.maxDiff = None
        expected_result = {
            "aws_eos": None,
            "cop_ads": None,
            "cop_cds": None,
            "cop_dataspace": {
                "sortables": [
                    "start_datetime",
                    "end_datetime",
                    "published",
                    "updated",
                ],
                "max_sort_params": 1,
            },
            "cop_dataspace_s3": {
                "max_sort_params": 1,
                "sortables": [
                    "start_datetime",
                    "end_datetime",
                    "published",
                    "updated",
                ],
            },
            "cop_ewds": None,
            "cop_ghsl": None,
            "creodias": {
                "sortables": [
                    "start_datetime",
                    "end_datetime",
                    "published",
                    "updated",
                ],
                "max_sort_params": 1,
            },
            "creodias_s3": {
                "sortables": [
                    "start_datetime",
                    "end_datetime",
                    "published",
                    "updated",
                ],
                "max_sort_params": 1,
            },
            "dedl": {
                "max_sort_params": None,
                "sortables": [
                    "id",
                    "start_datetime",
                    "created",
                    "updated",
                    "platform",
                    "gsd",
                    "eo:cloud_cover",
                ],
            },
            "dedt_lumi": None,
            "dedt_leonardo": None,
            "dedt_mn5": None,
            "dlr_eoc_geoservice": {
                "sortables": [
                    "id",
                    "start_datetime",
                    "created",
                    "updated",
                    "eo:cloud_cover",
                ],
                "max_sort_params": None,
            },
            "earth_search": {
                "sortables": [
                    "id",
                    "start_datetime",
                    "created",
                    "updated",
                    "platform",
                    "gsd",
                    "eo:cloud_cover",
                ],
                "max_sort_params": None,
            },
            "earth_search_gcs": {
                "sortables": [
                    "id",
                    "start_datetime",
                    "created",
                    "updated",
                    "platform",
                    "gsd",
                    "eo:cloud_cover",
                ],
                "max_sort_params": None,
            },
            "ecmwf": None,
            "eumetsat_ds": {
                "sortables": [
                    "start_datetime",
                    "published",
                ],
                "max_sort_params": 1,
            },
            "cop_marine": {"max_sort_params": None, "sortables": []},
            "fedeo_ceda": {"max_sort_params": None, "sortables": []},
            "geodes": {
                "max_sort_params": None,
                "sortables": [
                    "id",
                    "start_datetime",
                    "end_datetime",
                    "platform",
                    "eo:cloud_cover",
                ],
            },
            "geodes_s3": {
                "max_sort_params": None,
                "sortables": [
                    "id",
                    "start_datetime",
                    "end_datetime",
                    "platform",
                    "eo:cloud_cover",
                ],
            },
            "hydroweb_next": {
                "sortables": [
                    "id",
                    "start_datetime",
                    "end_datetime",
                    "version",
                    "processing:level",
                ],
                "max_sort_params": None,
            },
            "meteoblue": None,
            "planetary_computer": {
                "sortables": [
                    "id",
                    "start_datetime",
                    "platform",
                ],
                "max_sort_params": None,
            },
            "sara": {
                "sortables": [
                    "start_datetime",
                    "end_datetime",
                    "sar:instrument_mode",
                ],
                "max_sort_params": 1,
            },
            "theia": {
                "sortables": [
                    "id",
                    "start_datetime",
                    "created",
                    "updated",
                    "eo:cloud_cover",
                ],
                "max_sort_params": None,
            },
            "usgs": None,
            "usgs_satapi_aws": {"max_sort_params": None, "sortables": []},
            "wekeo_cmems": {
                "sortables": [],
                "max_sort_params": None,
            },
            "wekeo_ecmwf": None,
            "wekeo_main": {
                "sortables": [
                    "start_datetime",
                ],
                "max_sort_params": None,
            },
        }
        sortables = self.dag.available_sortables()
        self.assertListEqual(
            sorted(list(sortables.keys())), sorted(list(expected_result.keys()))
        )
        for provider, sortable in sortables.items():
            if sortable is None:
                self.assertIsNone(expected_result[provider])
            else:
                self.assertDictEqual(
                    sortable,
                    expected_result[provider],
                    f"Expected sortables differ for provider {provider}",
                )

        # check if sortables are set to None when the provider does not support the sorting feature
        self.assertNotIn("sort", self.dag.db.get_fb_config("aws_eos")["search"])
        self.assertIsNone(sortables["aws_eos"])

        # check if sortable parameter(s) and its (their) maximum number of a provider are set
        # to their value when the provider supports the sorting feature and has a maximum number of sortables
        self.assertIn("sort", self.dag.db.get_fb_config("creodias")["search"])
        self.assertTrue(
            self.dag.db.get_fb_config("creodias")["search"]["sort"].get(
                "max_sort_params"
            )
        )
        if sortables["creodias"]:
            self.assertIsNotNone(sortables["creodias"]["max_sort_params"])

        # check if sortable parameter(s) of a provider is set to its value and its (their) maximum number is set
        # to None when the provider supports the sorting feature and does not have a maximum number of sortables
        self.assertIn("sort", self.dag.db.get_fb_config("planetary_computer")["search"])
        self.assertFalse(
            self.dag.db.get_fb_config("planetary_computer")["search"]["sort"].get(
                "max_sort_params"
            )
        )
        if sortables["planetary_computer"]:
            self.assertIsNone(sortables["planetary_computer"]["max_sort_params"])

    @mock.patch(
        "eodag.plugins.manager.PluginManager.get_auth_plugin",
        autospec=True,
    )
    @mock.patch("eodag.plugins.search.base.Search.validate", autospec=True)
    @mock.patch(
        "eodag.plugins.search.qssearch.QueryStringSearch.query",
        autospec=True,
        return_value=([], 0),
    )
    def test_search_validate(
        self,
        mock_query: mock.Mock,
        mock_validate: mock.Mock,
        mock_auth_plugin: mock.Mock,
    ) -> None:
        """Search filter must be validated if requested"""
        filter = {
            "provider": "cop_dataspace",
            "collection": "S1_SAR_GRD",
            "lorem": "ipsum",
        }
        # Validation by default
        self.dag.search(**filter)
        mock_validate.assert_called_once()
        args, kwargs = mock_validate.call_args
        # Some other default keyword may be added to the kwargs (e.g. geometry)
        self.assertEqual("S1_SAR_GRD", args[1].get("collection"))
        self.assertEqual("ipsum", args[1].get("lorem"))
        mock_validate.reset_mock()

        self.dag.search(validate=True, **filter)
        mock_validate.assert_called_once()
        mock_validate.reset_mock()

        # Don't validate request
        self.dag.search(validate=False, **filter)
        mock_validate.assert_not_called()
        mock_validate.reset_mock()

    @mock.patch(
        "eodag.plugins.manager.PluginManager.get_auth_plugin",
        autospec=True,
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.QueryStringSearch.query",
        autospec=True,
        return_value=SearchResult([]),
    )
    def test_search_validate_invalid_filter(
        self,
        mock_query: mock.Mock,
        mock_auth_plugin: mock.Mock,
    ) -> None:
        """Search must fail if validation is enabled and the filter is not valid"""
        filter = {
            "provider": "cop_dataspace",
            "collection": "S1_SAR_GRD",
            "sat:absolute_orbit": "dolorem",
        }
        # Validation by default: fails cause orbitNumber
        with self.assertRaises(ValidationError):
            self.dag.search(raise_errors=True, **filter)

        with self.assertRaises(ValidationError):
            self.dag.search(validate=True, raise_errors=True, **filter)

        # No validation, no exception
        self.dag.search(validate=False, raise_errors=True, **filter)

        # Core date validation is independent of queryable validation.
        with self.assertRaises(ValidationError):
            self.dag.search(
                provider="cop_dataspace",
                collection="S1_SAR_GRD",
                end="2023-11-31",
                validate=False,
                raise_errors=True,
            )


class TestCoreConfWithEnvVar(TestCoreBase):
    def tearDown(self):
        """Teardown run after every test"""
        if hasattr(self, "dag"):
            del self.dag

    def test_core_object_prioritize_locations_file_in_envvar(self):
        """The core object must use the locations file pointed by the EODAG_LOCS_CFG_FILE env var"""
        try:
            os.environ["EODAG_LOCS_CFG_FILE"] = os.path.join(
                TEST_RESOURCES_PATH, "file_locations_override.yml"
            )
            self.dag = EODataAccessGateway()
            self.assertEqual(
                self.dag.locations_config,
                [dict(attr="dummyattr", name="dummyname", path="dummypath.shp")],
            )
        finally:
            os.environ.pop("EODAG_LOCS_CFG_FILE", None)

    def test_core_object_prioritize_config_file_in_envvar(self):
        """The core object must use the config file pointed by the EODAG_CFG_FILE env var"""
        try:
            os.environ["EODAG_CFG_FILE"] = os.path.join(
                TEST_RESOURCES_PATH, "file_config_override.yml"
            )
            self.dag = EODataAccessGateway()
            # usgs priority is set to 5 in the test config overrides
            self.assertEqual(self.dag.get_preferred_provider(), ("usgs", 5))
            # cop_dataspace outputs prefix is set to /data
            self.assertEqual(
                self.dag.db.get_fb_config("cop_dataspace")["download"]["output_dir"],
                "/data",
            )
        finally:
            os.environ.pop("EODAG_CFG_FILE", None)

    def test_core_object_prioritize_providers_file_in_envvar(self):
        """The core object must use the providers conf file pointed by the EODAG_PROVIDERS_CFG_FILE env var"""
        try:
            os.environ["EODAG_PROVIDERS_CFG_FILE"] = os.path.join(
                TEST_RESOURCES_PROVIDERS_PATH, "file_providers_override.yml"
            )
            with pytest.warns(
                DeprecationWarning, match=r".*EODAG_PROVIDERS_CFG_FILE.*"
            ) as warnings_record:
                self.dag = EODataAccessGateway()
            self.assertEqual(warnings_record[0].filename, __file__)
            # only foo_provider in conf
            self.assertEqual(self.dag.providers.names, ["foo_provider"])
            self.assertEqual(
                self.dag.db.get_fb_config("foo_provider")["search"]["api_endpoint"],
                "https://foo.bar/search",
            )
        finally:
            os.environ.pop("EODAG_PROVIDERS_CFG_FILE", None)

    def test_core_object_prioritize_providers_dir_in_envvar(self):
        """The core object must use the providers conf file pointed by the EODAG_PROVIDERS_CFG_DIR env var"""
        try:
            os.environ["EODAG_PROVIDERS_CFG_DIR"] = os.path.join(
                TEST_RESOURCES_PATH, "providers"
            )
            self.dag = EODataAccessGateway()
            # only foo_provider in conf
            self.assertEqual(self.dag.providers.names, ["foo_provider"])
            self.assertEqual(
                self.dag.db.get_fb_config("foo_provider")["search"]["api_endpoint"],
                "https://foo.bar/search",
            )
        finally:
            os.environ.pop("EODAG_PROVIDERS_CFG_DIR", None)

    def test_core_collections_config_envvar(self):
        """Collections should be loaded from file defined in env var"""
        # setup providers config
        config_path = os.path.join(
            TEST_RESOURCES_PROVIDERS_PATH, "file_providers_override.yml"
        )
        providers_config_dict = cached_yaml_load_all(config_path)[0]
        provider_name, provider_config = next(iter(providers_config_dict.items()))
        provider_config["products"]["TEST_PRODUCT_1"] = {"_collection": "TP1"}
        provider_config["products"]["TEST_PRODUCT_2"] = {"_collection": "TP2"}

        providers_override_path = os.path.join(
            self.tmp_home_dir.name, "file_providers_override2.yml"
        )
        with open(providers_override_path, "w") as f:
            f.write(yaml.dump({provider_name: provider_config}))
        # set env variables
        os.environ["EODAG_PROVIDERS_CFG_FILE"] = providers_override_path
        os.environ["EODAG_COLLECTIONS_CFG_FILE"] = os.path.join(
            TEST_RESOURCES_PATH, "file_collections_override.yml"
        )

        # check collections
        try:
            with pytest.warns(
                DeprecationWarning, match=r".*EODAG_PROVIDERS_CFG_FILE.*"
            ):
                self.dag = EODataAccessGateway()
            col = self.dag.list_collections()
            self.assertEqual(2, len(col))
            self.assertEqual("TEST_PRODUCT_1", col[0].id)
            self.assertEqual("TEST_PRODUCT_2", col[1].id)
        finally:
            # remove env variables
            os.environ.pop("EODAG_PROVIDERS_CFG_FILE", None)
            os.environ.pop("EODAG_COLLECTIONS_CFG_FILE", None)


class TestCoreInvolvingConfDir(TestCoreBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.dag = EODataAccessGateway()
        # mock os.environ to empty env
        cls.mock_os_environ = mock.patch.dict(os.environ, {}, clear=True)
        cls.mock_os_environ.start()

    @classmethod
    def tearDownClass(cls):
        # stop os.environ
        cls.mock_os_environ.stop()
        super().tearDownClass()

    def setUp(self):
        super().setUp()
        self.dag = EODataAccessGateway()

    def tearDown(self):
        super().tearDown()
        conf_dir = str(self.dag.settings.cfg_dir)
        for old_path in glob.glob(os.path.join(conf_dir, "*.old")) + glob.glob(
            os.path.join(conf_dir, ".*.old")
        ):
            if os.path.exists(old_path):
                try:
                    os.remove(old_path)
                except OSError:
                    shutil.rmtree(old_path)

    def execution_involving_conf_dir(self, inspect=None, conf_dir=None):
        """Check that the path(s) inspected (str, list) are created after the instantation
        of EODataAccessGateway. If they were already there, rename them (.old), instantiate,
        check, delete the new files, and restore the existing files to there previous name.
        """
        if inspect is not None:
            if conf_dir is None:
                conf_dir = os.path.join(os.path.expanduser("~"), ".config", "eodag")
            if isinstance(inspect, str):
                inspect = [inspect]
            olds = []
            currents = []
            for inspected in inspect:
                old = current = os.path.join(conf_dir, inspected)
                if os.path.exists(current):
                    old = os.path.join(conf_dir, "{}.old".format(inspected))
                    shutil.move(current, old)
                olds.append(old)
                currents.append(current)
            EODataAccessGateway()
            for old, current in zip(olds, currents, strict=True):
                self.assertTrue(os.path.exists(current))
                if old != current:
                    try:
                        shutil.rmtree(current)
                    except OSError:
                        os.unlink(current)
                    shutil.move(old, current)

    def test_core_object_creates_config_standard_location(self):
        """The core object must create a user config file in standard user config location on instantiation"""
        self.execution_involving_conf_dir(inspect="eodag.yml")

    def test_core_object_creates_locations_standard_location(self):
        """The core object must create a locations config file and a shp dir in standard user config location on instantiation"""  # noqa
        self.execution_involving_conf_dir(inspect=["locations.yml", "shp"])

    def test_read_only_home_dir(self):
        # standard directory
        home_dir = os.path.join(os.path.expanduser("~"), ".config", "eodag")
        self.execution_involving_conf_dir(inspect="eodag.yml", conf_dir=home_dir)

        # user defined directory
        user_dir = os.path.join(os.path.expanduser("~"), ".config", "another_eodag")
        os.environ["EODAG_CFG_DIR"] = user_dir
        self.execution_involving_conf_dir(inspect="eodag.yml", conf_dir=user_dir)
        shutil.rmtree(user_dir)
        del os.environ["EODAG_CFG_DIR"]

        # fallback temporary folder
        def ensure_cfg_dir_exists_side_effect(config_dir):
            if config_dir == Path(home_dir):
                temp_dir = Path(tempfile.gettempdir()) / ".config" / "eodag"
                makedirs(str(temp_dir))
                return temp_dir
            return config_dir

        with mock.patch(
            "eodag.api.core.ensure_cfg_dir_exists",
            side_effect=ensure_cfg_dir_exists_side_effect,
        ) as mock_ensure_cfg_dir_exists:
            # backup temp_dir if exists
            temp_dir = temp_dir_old = os.path.join(
                tempfile.gettempdir(), ".config", "eodag"
            )
            if os.path.exists(temp_dir):
                temp_dir_old = f"{temp_dir}.old"
                shutil.move(temp_dir, temp_dir_old)

            EODataAccessGateway()
            mock_ensure_cfg_dir_exists.assert_called_once_with(Path(home_dir))
            self.assertTrue(os.path.exists(temp_dir))

            # restore temp_dir
            if temp_dir_old != temp_dir:
                try:
                    shutil.rmtree(temp_dir)
                except OSError:
                    os.unlink(temp_dir)
                shutil.move(temp_dir_old, temp_dir)


class TestCoreGeometry(TestCoreBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.dag = EODataAccessGateway()

    def test_get_geometry_from_various_no_locations(self):
        """The search geometry can be set from a dict, list, tuple, WKT string or shapely geom"""
        ref_geom_as_wkt = "POLYGON ((0 50, 0 52, 2 52, 2 50, 0 50))"
        ref_geom = wkt.loads(ref_geom_as_wkt)
        # Good dict
        geometry = {
            "lonmin": 0,
            "latmin": 50,
            "lonmax": 2,
            "latmax": 52,
        }
        self.assertEqual(get_geometry_from_various([], geometry=geometry), ref_geom)
        # Bad dict with a missing key
        del geometry["lonmin"]
        self.assertRaises(
            TypeError,
            get_geometry_from_various,
            [],
            geometry=geometry,
        )
        # Tuple
        geometry = (0, 50, 2, 52)
        self.assertEqual(get_geometry_from_various([], geometry=geometry), ref_geom)
        # List
        geometry = list(geometry)
        self.assertEqual(get_geometry_from_various([], geometry=geometry), ref_geom)
        # List without 4 items
        geometry.pop()
        self.assertRaises(
            TypeError,
            get_geometry_from_various,
            [],
            geometry=geometry,
        )
        # WKT
        geometry = ref_geom_as_wkt
        self.assertEqual(get_geometry_from_various([], geometry=geometry), ref_geom)
        # Some other shapely geom
        geometry = LineString([[0, 0], [1, 1]])
        self.assertIsInstance(
            get_geometry_from_various([], geometry=geometry), LineString
        )

    def test_get_geometry_from_various_only_locations(self):
        """The search geometry can be set from a locations config file query"""
        locations_config = self.dag.locations_config
        # No query args
        self.assertIsNone(get_geometry_from_various(locations_config))
        # France
        geom_france = get_geometry_from_various(
            locations_config, locations=dict(country="FRA")
        )
        self.assertIsInstance(geom_france, MultiPolygon)
        self.assertEqual(len(geom_france.geoms), 3)  # France + Guyana + Corsica

    def test_get_geometry_from_various_locations_with_wrong_location_name_in_kwargs(
        self,
    ):
        """The search geometry is world wide if the location name is wrong"""
        locations_config = self.dag.locations_config
        # Bad location name in kwargs
        # 'country' is the expected name here, but kwargs are passed
        # to get_geometry_from_various so we can't detect a bad location name
        self.assertIsNone(
            get_geometry_from_various(locations_config, bad_query_arg="FRA")
        )

    def test_get_geometry_from_various_locations_with_wrong_location_name_in_locations_dict(
        self,
    ):
        """If the location search has a wrong location name then a ValueError must be raised"""
        locations_config = self.dag.locations_config
        # Bad location name in kwargs
        # 'country' is the expected name here, but kwargs are passed
        # to get_geometry_from_various so we can't detect a bad location name
        with self.assertRaisesRegex(ValueError, "bad_query_arg"):
            get_geometry_from_various(
                locations_config, locations=dict(bad_query_arg="FRA")
            )

    def test_get_geometry_from_various_only_locations_regex(self):
        """The search geometry can be set from a locations config file query and a regex"""
        locations_config = self.dag.locations_config
        # Pakistan + Panama (each has a unique polygon) => Multypolygon of len 2
        geom_regex_pa = get_geometry_from_various(
            locations_config, locations=dict(country="PA[A-Z]")
        )
        self.assertIsInstance(geom_regex_pa, MultiPolygon)
        self.assertEqual(len(geom_regex_pa.geoms), 2)

    def test_get_geometry_from_various_locations_no_match_raises_error(self):
        """If the location search doesn't match any of the feature attribute a ValueError must be raised"""
        locations_config = self.dag.locations_config
        with self.assertRaisesRegex(ValueError, "country.*regexmatchingnothing"):
            get_geometry_from_various(
                locations_config, locations=dict(country="regexmatchingnothing")
            )

    def test_get_geometry_from_various_geometry_and_locations(self):
        """The search geometry can be set from a given geometry and a locations config file query"""
        geometry = {
            "lonmin": 20,
            "latmin": 50,
            "lonmax": 22,
            "latmax": 52,
        }
        locations_config = self.dag.locations_config
        geom_combined = get_geometry_from_various(
            locations_config, locations=dict(country="FRA"), geometry=geometry
        )
        self.assertIsInstance(geom_combined, MultiPolygon)
        # France + Guyana + Corsica + somewhere over Poland
        self.assertEqual(len(geom_combined.geoms), 4)
        geometry = {
            "lonmin": 0,
            "latmin": 50,
            "lonmax": 2,
            "latmax": 52,
        }
        geom_combined = get_geometry_from_various(
            locations_config, locations=dict(country="FRA"), geometry=geometry
        )
        self.assertIsInstance(geom_combined, MultiPolygon)
        # The bounding box overlaps with France inland
        self.assertEqual(len(geom_combined.geoms), 3)


class TestCoreSearch(TestCoreBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Mocked OIDC discovery response as expected by pyjwt.
        cls.oidc_mock = mock.patch(
            "eodag.plugins.authentication.openid_connect.requests.get",
            autospec=True,
        )
        oidc_mock_started = cls.oidc_mock.start()
        oidc_mock_started.return_value.json.return_value = {
            "jwks_uri": "https://example.com/jwks",
            "token_endpoint": "https://example.com/token",
            "authorization_endpoint": "https://example.com/authorize",
            "id_token_signing_alg_values_supported": ["RS256"],
        }
        cls.dag = EODataAccessGateway()
        # Get a SearchResult obj with 2 S2_MSI_L1C cop_dataspace products
        search_results_file = os.path.join(
            TEST_RESOURCES_PATH, "eodag_search_result_cop_dataspace.geojson"
        )
        with open(search_results_file, encoding="utf-8") as f:
            search_results_geojson = json.load(f)
        cls.search_results = SearchResult.from_dict(search_results_geojson)
        cls.search_results_size = len(cls.search_results)
        # Change the id of these products, to emulate different products
        search_results_data_2 = copy.deepcopy(cls.search_results.data)
        search_results_data_2[0].properties["id"] = "a"
        search_results_data_2[1].properties["id"] = "b"
        cls.search_results_2 = SearchResult(search_results_data_2)
        cls.search_results_size_2 = len(cls.search_results_2)

    @classmethod
    def tearDownClass(cls):
        cls.oidc_mock.stop()
        super().tearDownClass()

    def test_guess_collection_with_kwargs(self):
        """guess_collection must return the products matching the given kwargs"""
        ext_collections_conf = {
            "earth_search": {
                "providers_config": {
                    "foobar": {
                        "collection": "foobar",
                        "metadata_mapping": {"cloudCover": "$.null"},
                    }
                },
                "collections_config": {
                    "foobar": {
                        "alias": "foobar_alias",
                    }
                },
            }
        }
        self.dag.update_collections_list(ext_collections_conf)

        kwargs = dict(
            instruments="MSI",
            constellation="SENTINEL2",
            platform="S2A",
        )
        actual = self.dag.guess_collection(**kwargs)
        expected = [
            "S2_MSI_L2B_MAJA_WATER",
            "S2_MSI_L2A_COG",
            "S2_MSI_L2A",
            "S2_MSI_L2A_MAJA",
            "S2_MSI_L2B_MAJA_SNOW",
            "S2_MSI_L1C",
            "GHS_LAND",
            "GHS_BUILT_V",
            "GHS_BUILT_H",
            "GHS_BUILT_C",
            "EEA_HRL_TCF",
            "CLMS_HRVPP_ST",
            "CLMS_HRVPP_ST_LAEA",
            "CLMS_HRVPP_VPP",
            "CLMS_HRVPP_VPP_LAEA",
        ]
        self.assertListEqual(actual, expected)

        # with collection specified

        # unkwown collection and alias
        actual = self.dag.guess_collection(collection="foo")
        self.assertListEqual(actual, ["foo"])

        # known collection which does not have an alias
        actual = self.dag.guess_collection(collection="S2_MSI_L1C")
        self.assertListEqual(actual, ["S2_MSI_L1C"])

        # known collection which has an alias
        actual = self.dag.guess_collection(collection="foobar")
        self.assertListEqual(actual, ["foobar_alias"])

        # known alias
        actual = self.dag.guess_collection(collection="foobar_alias")
        self.assertListEqual(actual, ["foobar_alias"])

        # with dates
        self.assertEqual(
            self.dag.get_collection("S2_MSI_L1C").extent.temporal.interval[0][0],
            dt.datetime(2015, 6, 23, 0, 0, tzinfo=dt.timezone.utc),
        )
        self.assertNotIn(
            "S2_MSI_L1C",
            self.dag.guess_collection(end_date="2015-06-01"),
        )
        self.assertIn(
            "S2_MSI_L1C",
            self.dag.guess_collection(end_date="2015-07-01"),
        )

        # with individual filters
        actual = self.dag.guess_collection(
            constellation="SENTINEL1", processing_level="L2", intersect=True
        )
        self.assertListEqual(actual, ["S1_SAR_OCN"])
        # without intersect, the most appropriate collection must be at first position
        actual = self.dag.guess_collection(
            constellation="SENTINEL1", processing_level="L2"
        )
        self.assertGreater(len(actual), 1)
        self.assertEqual(actual[0], "S1_SAR_OCN")

    def test_guess_collection_without_kwargs(self):
        """guess_collection must raise an exception when no kwargs are provided"""
        with self.assertRaises(NoMatchingCollection):
            self.dag.guess_collection()

    def test_guess_collection_has_no_limit(self):
        """guess_collection must run all found collections without any limit"""
        # Filter that should give more than 10 products referenced in the catalog.
        optical_collections = [
            c for c in self.dag.list_collections() if c.eodag_sensor_type == ["OPTICAL"]
        ]
        self.assertGreater(
            len(optical_collections),
            10,
            "This test requires that more than 10 products are 'OPTICAL'",
        )
        guesses = self.dag.guess_collection(
            sensor_type="OPTICAL",
        )
        self.assertGreater(len(guesses), 10)

    def test__prepare_search_no_parameters(self):
        """_prepare_search must create some kwargs even when no parameter has been provided"""
        _, prepared_search = self.dag._prepare_search()
        expected = {
            "geometry": None,
            "collection": None,
        }
        expected = set(["geometry", "collection"])
        self.assertSetEqual(expected, set(prepared_search))

    def test_search_handles_invalid_date(self):
        """Search logs date errors by default and raises them with raise_errors=True."""
        criteria = dict(
            provider="cop_dataspace",
            collection="S2_MSI_L1C",
            start="malformed_start_date",
            count=True,
        )
        message = "invalid input date: malformed_start_date"
        with self.assertLogs("eodag.core", level="ERROR") as logs:
            results = self.dag.search(**criteria)

        self.assertIn(message, logs.output[0])
        self.assertEqual(len(results), 0)
        self.assertEqual(results.number_matched, 0)
        [(provider, error)] = results.errors
        self.assertEqual(provider, "cop_dataspace")
        self.assertIsInstance(error, ValidationError)
        with self.assertRaisesRegex(ValidationError, message):
            self.dag.search(raise_errors=True, **criteria)

    def test_search_handles_preparation_error_without_provider(self):
        """Search records preparation errors under the preferred provider by default."""
        error = RequestError("could not fetch collections")
        preferred_provider, _ = self.dag.get_preferred_provider()
        with mock.patch.object(self.dag, "_prepare_search", side_effect=error):
            with self.assertLogs("eodag.core", level="ERROR") as logs:
                results = self.dag.search()
            with self.assertRaisesRegex(RequestError, "could not fetch collections"):
                self.dag.search(raise_errors=True)

        self.assertIn("could not fetch collections", logs.output[0])
        self.assertEqual(len(results), 0)
        self.assertIsNone(results.number_matched)
        self.assertEqual(results.errors, [(preferred_provider, error)])

    def test__prepare_search_dates(self):
        """_prepare_search must handle start & end dates"""
        # with start and end parameters
        base = {
            "start": "2020-01-01",
            "end": "2020-02-01",
        }
        _, prepared_search = self.dag._prepare_search(**base)
        self.assertEqual(prepared_search["start_datetime"], "2020-01-01T00:00:00.000Z")
        self.assertEqual(prepared_search["end_datetime"], "2020-02-01T00:00:00.000Z")
        # with empty start and end
        _, prepared_search = self.dag._prepare_search(start="", end="")
        self.assertIsNone(prepared_search["start_datetime"])
        self.assertIsNone(prepared_search["end_datetime"])
        # with a timezone offset
        _, prepared_search = self.dag._prepare_search(
            start_datetime="2020-01-01T02:00:00+02:00",
            end_datetime="2020-01-02T00:00:00Z",
        )
        self.assertEqual(prepared_search["start_datetime"], "2020-01-01T00:00:00.000Z")
        # with a reversed range
        with self.assertRaises(ValidationError):
            self.dag._prepare_search(start="2020-02-02", end="2020-02-01")
        with self.assertRaises(ValidationError):
            self.dag._prepare_search(datetime="2020-02-02/2020-02-01")
        # with an invalid start or end date
        with self.assertRaises(ValidationError):
            self.dag._prepare_search(start="2020-01-01", end="2023-11-31")
        with self.assertRaises(ValidationError):
            self.dag._prepare_search(start="2023-11-31", end="2023-12-01")
        # with datetime
        base = {"datetime": "2021-01-01T00:00:00Z/2021-01-02T00:00:00Z"}
        _, prepared_search = self.dag._prepare_search(**base)
        self.assertEqual(prepared_search["start_datetime"], "2021-01-01T00:00:00.000Z")
        self.assertEqual(prepared_search["end_datetime"], "2021-01-02T00:00:00.000Z")
        # with both, start/end overwrites datetime
        base = {
            "start": "2020-01-01",
            "end": "2020-02-01",
            "datetime": "2021-01-01T00:00:00Z/2021-01-02T00:00:00Z",
        }
        _, prepared_search = self.dag._prepare_search(**base)
        self.assertEqual(prepared_search["start_datetime"], "2020-01-01T00:00:00.000Z")
        self.assertEqual(prepared_search["end_datetime"], "2020-02-01T00:00:00.000Z")
        # with sort by datetime
        base = {
            "datetime": "2021-01-01T00:00:00Z/2021-01-02T00:00:00Z",
            "sort_by": [("datetime", "DESC")],
        }
        _, prepared_search = self.dag._prepare_search(**base)
        self.assertListEqual([("start_datetime", "DESC")], prepared_search["sort_by"])

    @mock.patch(
        "eodag.api.core.EODataAccessGateway.fetch_collections_list", autospec=True
    )
    @mock.patch(
        "eodag.plugins.authentication.openid_connect.requests.sessions.Session.request",
        autospec=True,
    )
    def test__prepare_search_sort_by(
        self, mock_auth_session_request, mock_fetch_collections_list
    ):
        """_prepare_search must convert python-style sort_by parameters to STAC names"""
        # python-style names
        _, prepared_search = self.dag._prepare_search(
            sort_by=[
                ("eo_cloud_cover", "ASC"),
                ("sat_absolute_orbit", "DESC"),
                ("start", "DESC"),
                ("end", "ASC"),
            ]
        )
        self.assertListEqual(
            [
                ("eo:cloud_cover", "ASC"),
                ("sat:absolute_orbit", "DESC"),
                ("start_datetime", "DESC"),
                ("end_datetime", "ASC"),
            ],
            prepared_search["sort_by"],
        )
        # STAC names and unknown parameters are left unchanged
        sort_by = [
            ("eo:cloud_cover", "ASC"),
            ("start_datetime", "DESC"),
            ("platform", "ASC"),
            ("eodagSortParam", "DESC"),
        ]
        _, prepared_search = self.dag._prepare_search(sort_by=list(sort_by))
        self.assertListEqual(sort_by, prepared_search["sort_by"])

    def test__prepare_search_geom(self):
        """_prepare_search must handle geom, box and bbox"""
        # The default way to provide a geom is through the 'geom' argument.
        base = {"geom": (0, 50, 2, 52)}
        # "geom": "POLYGON ((1 43, 1 44, 2 44, 2 43, 1 43))"
        _, prepared_search = self.dag._prepare_search(**base)
        self.assertIn("geometry", prepared_search)
        # 'box' and 'bbox' are supported for backwards compatibility,
        # The priority is geom > bbox > box
        base = {"box": (0, 50, 2, 52)}
        _, prepared_search = self.dag._prepare_search(**base)
        self.assertIn("geometry", prepared_search)
        base = {"bbox": (0, 50, 2, 52)}
        _, prepared_search = self.dag._prepare_search(**base)
        self.assertIn("geometry", prepared_search)
        base = {
            "geom": "POLYGON ((1 43, 1 44, 2 44, 2 43, 1 43))",
            "bbox": (0, 50, 2, 52),
            "box": (0, 50, 1, 51),
        }
        _, prepared_search = self.dag._prepare_search(**base)
        self.assertIn("geometry", prepared_search)
        self.assertNotIn("bbox", prepared_search)
        self.assertNotIn("bbox", prepared_search)
        self.assertIsInstance(prepared_search["geometry"], Polygon)
        base = {
            "intersects": {
                "type": "Polygon",
                "coordinates": [[[6, 53], [6, 73], [37, 73], [37, 53], [6, 53]]],
            }
        }
        _, prepared_search = self.dag._prepare_search(**base)
        self.assertIn("geometry", prepared_search)
        self.assertNotIn("intersects", prepared_search)
        self.assertIsInstance(prepared_search["geometry"], Polygon)

    def test__prepare_search_locations(self):
        """_prepare_search must handle a location search"""
        # When locations where introduced they could be passed
        # as regular kwargs. The new and recommended way to provide
        # them is through the 'locations' parameter.
        base = {"locations": {"country": "FRA"}}
        _, prepared_search = self.dag._prepare_search(**base)
        self.assertIn("geometry", prepared_search)

        # TODO: Remove this when support for locations kwarg is dropped.
        base = {"country": "FRA"}
        _, prepared_search = self.dag._prepare_search(**base)
        self.assertIn("geometry", prepared_search)
        self.assertNotIn("country", prepared_search)

    def test__prepare_search_collection_provided(self):
        """_prepare_search must handle when a collection is given"""
        base = {"collection": "S2_MSI_L1C"}
        _, prepared_search = self.dag._prepare_search(**base)
        self.assertEqual(prepared_search["collection"], base["collection"])

    def test__prepare_search_collection_guess_it(self):
        """_prepare_search must guess a collection when required to"""
        # Uses guess_collection to find the product matching
        # the best the given params.
        base = dict(
            instruments="MSI",
            constellation="SENTINEL2",
            platform="S2A",
        )
        _, prepared_search = self.dag._prepare_search(**base)
        self.assertEqual(prepared_search["collection"], "S2_MSI_L2B_MAJA_WATER")

    def test__prepare_search_remove_guess_kwargs(self):
        """_prepare_search must remove the guess kwargs"""
        # Uses guess_collection to find the product matching
        # the best the given params.
        base = dict(
            instruments="MSI",
            constellation="SENTINEL2",
            platform="S2A",
        )
        _, prepared_search = self.dag._prepare_search(**base)
        self.assertEqual(len(base.keys() & prepared_search.keys()), 0)

    def test__prepare_search_with_id(self):
        """_prepare_search must handle a search by id"""
        base = {"id": "dummy-id", "provider": "creodias"}
        _, prepared_search = self.dag._prepare_search(**base)
        expected = {"id": "dummy-id"}
        self.assertDictEqual(expected, prepared_search)

    def test__prepare_search_preserve_additional_kwargs(self):
        """_prepare_search must preserve additional kwargs"""
        base = {
            "collection": "S2_MSI_L1C",
            "eo:cloud_cover": 10,
        }
        _, prepared_search = self.dag._prepare_search(**base)
        self.assertEqual(prepared_search["collection"], base["collection"])
        self.assertEqual(prepared_search["eo:cloud_cover"], base["eo:cloud_cover"])

    def test__prepare_search_search_plugin_has_known_product_properties(self):
        """_prepare_search must attach the product properties to the search plugin"""
        prev_fav_provider = self.dag.get_preferred_provider()[0]
        try:
            self.dag.set_preferred_provider("cop_dataspace")
            base = {"collection": "S2_MSI_L1C"}
            search_plugins, _ = self.dag._prepare_search(**base)
            # Just check that the title has been set correctly. There are more (e.g.
            # description, platform, etc.) but this is sufficient to check that the
            # collection_config dict has been created and populated.
            self.assertEqual(
                search_plugins[0].config.collection_config["title"],
                "SENTINEL2 Level-1C",
            )
        finally:
            self.dag.set_preferred_provider(prev_fav_provider)

    def test__prepare_search_search_plugin_has_generic_product_properties(self):
        """_prepare_search must be able to attach the generic product properties to the search plugin"""
        prev_fav_provider = self.dag.get_preferred_provider()[0]
        try:
            self.dag.set_preferred_provider("cop_dataspace")
            base = {"collection": "product_unknown_to_eodag"}
            search_plugins, _ = self.dag._prepare_search(**base)
            # collection_config is still created if the product is not known to eodag
            # however it contains no data.
            self.assertIsNone(
                search_plugins[0].config.collection_config["title"],
            )
        finally:
            self.dag.set_preferred_provider(prev_fav_provider)

    def test__prepare_search_meteoblue_generic_collection_with_prefixed_queries(self):
        """Resolve Meteoblue collection metadata from prefixed query parameters."""
        queries = [{"domain": "NEMSGLOBAL"}]
        for param in ("queries", "meteoblue:queries", "meteoblue_queries"):
            with self.subTest(param=param):
                search_plugins, prepared_search = self.dag._prepare_search(
                    provider="meteoblue", **{param: queries}
                )
                self.assertEqual(prepared_search[param], queries)
                self.assertEqual(
                    search_plugins[0].config.collection_config["collection"],
                    "NEMSGLOBAL",
                )

    def test_prepare_search_meteoblue_rejects_missing_query_domain(self):
        """Reject malformed raw Meteoblue queries before sending a request."""
        for queries in (None, [], {}, [{}], [{"domain": ""}], [{"domain": 42}]):
            with self.subTest(queries=queries):
                with self.assertRaisesRegex(ValidationError, r"queries\[0\]"):
                    self.dag.search(
                        provider="meteoblue", raise_errors=True, queries=queries
                    )

    def test_search_falls_back_when_preferred_meteoblue_has_no_query(self):
        """Try other providers when preferred Meteoblue cannot resolve a query."""
        previous_provider = self.dag.get_preferred_provider()[0]
        try:
            self.dag.set_preferred_provider("meteoblue")
            with (
                mock.patch.object(self.dag, "fetch_collections_list"),
                mock.patch.object(
                    self.dag, "_do_search", return_value=SearchResult([])
                ) as do_search,
            ):
                self.dag.search(geom=[-1, 40, 1, 42])

            providers = [call.args[0].provider for call in do_search.call_args_list]
            self.assertEqual(providers[0], "meteoblue")
            self.assertGreater(len(providers), 1)
        finally:
            self.dag.set_preferred_provider(previous_provider)

    def test_list_queryables_meteoblue_provider_collection_without_queries(self):
        """List queryables for a provider collection without search parameters."""
        queryables = self.dag.list_queryables(
            provider="meteoblue", collection="NEMSGLOBAL"
        )
        self.assertIn("collection", queryables)

    def test__prepare_search_cop_dataspace_plugins_product_available(self):
        """_prepare_search must return the search plugins when collection is defined"""
        prev_fav_provider = self.dag.get_preferred_provider()[0]
        try:
            self.dag.set_preferred_provider("cop_dataspace")
            base = {"collection": "S2_MSI_L1C"}
            search_plugins, _ = self.dag._prepare_search(**base)
            self.assertEqual(search_plugins[0].provider, "cop_dataspace")
        finally:
            self.dag.set_preferred_provider(prev_fav_provider)

    def test__prepare_search_cop_dataspace_plugins_product_available_with_alias(self):
        """_prepare_search must return the search plugins when collection is defined and alias is used"""
        s2_msi_l1c = self.dag.get_collection("S2_MSI_L1C")
        self.dag.db.upsert_collections(
            CollectionsDict(
                [
                    Collection(
                        alias="S2_MSI_ALIAS", **s2_msi_l1c.model_dump(exclude={"alias"})
                    )
                ]
            )
        )

        prev_fav_provider = self.dag.get_preferred_provider()[0]
        try:
            self.dag.set_preferred_provider("cop_dataspace")
            base = {"collection": "S2_MSI_ALIAS"}
            search_plugins, _ = self.dag._prepare_search(**base)
            self.assertEqual(search_plugins[0].provider, "cop_dataspace")
        finally:
            self.dag.set_preferred_provider(prev_fav_provider)

        # restore the original collection instance in the config
        self.dag.db.upsert_collections(
            CollectionsDict([Collection(**s2_msi_l1c.model_dump())])
        )

    def test__prepare_search_no_plugins_when_search_by_id(self):
        """_prepare_search must not return the search and auth plugins for a search by id"""
        base = {"id": "some_id", "provider": "some_provider"}
        search_plugins, prepared_search = self.dag._prepare_search(**base)
        self.assertListEqual(search_plugins, [])
        self.assertNotIn("auth", prepared_search)

    def test__prepare_search_cop_dataspace_plugins_product_not_available(self):
        """_prepare_search can use another search plugin than the preferred one"""
        # Document a special behaviour whereby the search and auth plugins don't
        # correspond to the preferred one. This occurs whenever the searched product
        # isn't available for the preferred provider but is made available by another
        # one. In that case the first provider on the list that makes it available is used.
        prev_fav_provider = self.dag.get_preferred_provider()[0]
        try:
            self.dag.set_preferred_provider("cop_cds")
            base = {"collection": "S2_MSI_L1C"}
            search_plugins, _ = self.dag._prepare_search(**base)
            self.assertNotEqual(search_plugins[0].provider, "cop_cds")
        finally:
            self.dag.set_preferred_provider(prev_fav_provider)

    @mock.patch(
        "eodag.api.core.EODataAccessGateway.fetch_collections_list", autospec=True
    )
    def test__prepare_search_unknown_collection(self, mock_fetch_collections_list):
        """_prepare_search must not fetch collections and return generic collection
        providers config in search plugins config if collection is unknown
        """
        search_plugins, kwargs = self.dag._prepare_search(collection="foo")
        mock_fetch_collections_list.assert_not_called()
        self.assertListEqual(
            list(search_plugins[0].config.products.keys()), [GENERIC_COLLECTION]
        )

    @mock.patch(
        "eodag.api.core.EODataAccessGateway.get_collection",
        autospec=True,
        return_value=None,
    )
    @mock.patch(
        "eodag.api.core.EODataAccessGateway._do_search",
        autospec=True,
        return_value=(SearchResult([mock.Mock()], 1)),
    )
    @mock.patch("eodag.plugins.manager.PluginManager.get_auth_plugin", autospec=True)
    @mock.patch(
        "eodag.plugins.manager.PluginManager.get_search_plugins",
        autospec=True,
        return_value=[mock.Mock()],
    )
    def test__search_by_id(
        self,
        mock_get_search_plugins,
        mock_get_auth_plugin,
        mock__do_search,
        mock_get_collection,
    ):
        """_search_by_id must filter search plugins using given kwargs, clear plugin and perform search"""
        # max_limit plugin conf
        mock_config = mock.Mock()
        type(mock_config).pagination = mock.PropertyMock(
            return_value={"max_limit": 100}
        )
        type(mock_get_search_plugins.return_value[0]).config = mock.PropertyMock(
            return_value=mock_config
        )
        type(
            mock_get_search_plugins.return_value[0]
        ).next_page_query_obj = mock.PropertyMock(return_value={})
        # mocked search result id
        type(mock__do_search.return_value[0]).properties = mock.PropertyMock(
            return_value={"id": "foo"}
        )

        with self.assertLogs(level="DEBUG") as cm:
            found = self.dag._search_by_id(uid="foo", collection="bar", provider="baz")
            self.assertIn("collection bar not found", str(cm.output))
            self.assertIn("Searching product with id 'foo'", str(cm.output))

        from eodag.utils.logging import get_logging_verbose

        _ = get_logging_verbose()
        # get_search_plugins
        mock_get_search_plugins.assert_called_once_with(
            self.dag._plugins_manager, collection="bar", provider="baz"
        )

        # search plugin clear
        mock_get_search_plugins.return_value[0].clear.assert_called_once()

        # _do_search returns 1 product
        mock__do_search.assert_called_once_with(
            self.dag,
            mock_get_search_plugins.return_value[0],
            id="foo",
            collection="bar",
            raise_errors=True,
            page=1,
            limit=100,
        )
        self.assertEqual(found, mock__do_search.return_value)

        mock__do_search.reset_mock()
        # return None if more than 1 product is found
        mock__do_search.return_value = SearchResult([mock.Mock(), mock.Mock()], 2)
        type(mock__do_search.return_value[0]).properties = mock.PropertyMock(
            return_value={"id": "foo"}
        )
        type(mock__do_search.return_value[1]).properties = mock.PropertyMock(
            return_value={"id": "foo"}
        )
        with self.assertLogs(level="INFO") as cm:
            found = self.dag._search_by_id(uid="foo", collection="bar", provider="baz")
            self.assertEqual(found, SearchResult([], 0))
            self.assertIn("Several products found for this id", str(cm.output))

        mock__do_search.reset_mock()
        # return 1 result if more than 1 product is found but only 1 has the matching id
        mock__do_search.return_value = SearchResult([mock.Mock(), mock.Mock()], 2)
        type(mock__do_search.return_value[0]).properties = mock.PropertyMock(
            return_value={"id": "foo"}
        )
        type(mock__do_search.return_value[1]).properties = mock.PropertyMock(
            return_value={"id": "foooooo"}
        )
        found = self.dag._search_by_id(uid="foo", collection="bar", provider="baz")
        self.assertEqual(found.number_matched, 1)
        self.assertEqual(len(found), 1)

    @mock.patch(
        "eodag.plugins.manager.PluginManager.get_search_plugins",
        autospec=True,
    )
    def test__search_by_id_handles_plugin_exceptions(self, mock_get_search_plugins):
        """_search_by_id must store plugin exceptions and return empty results"""
        search_plugin = mock.Mock(provider="dummy_provider")
        search_plugin.config.pagination = {"max_limit": 100}
        mock_get_search_plugins.return_value = [search_plugin]

        with mock.patch.object(
            self.dag,
            "search_iter_page_plugin",
            side_effect=RequestError("search failed"),
        ):
            found = self.dag._search_by_id(uid="foo", provider="dummy_provider")

        self.assertEqual(len(found), 0)
        self.assertEqual(found.number_matched, 0)
        self.assertEqual(len(found.errors), 1)
        self.assertEqual(found.errors[0][0], "dummy_provider")
        self.assertIsInstance(found.errors[0][1], RequestError)

    @mock.patch(
        "eodag.plugins.manager.PluginManager.get_search_plugins",
        autospec=True,
    )
    def test__search_by_id_raises_plugin_exceptions(self, mock_get_search_plugins):
        """_search_by_id must raise plugin exceptions when raise_errors is True"""
        search_plugin = mock.Mock(provider="dummy_provider")
        search_plugin.config.pagination = {"max_limit": 100}
        mock_get_search_plugins.return_value = [search_plugin]

        with mock.patch.object(
            self.dag,
            "search_iter_page_plugin",
            side_effect=RequestError("search failed"),
        ):
            with self.assertRaises(RequestError):
                self.dag._search_by_id(
                    uid="foo", provider="dummy_provider", raise_errors=True
                )

    @mock.patch(
        "eodag.plugins.manager.PluginManager.get_search_plugins",
        autospec=True,
    )
    def test__search_by_id_guesses_collection_and_resets_driver(
        self, mock_get_search_plugins
    ):
        """_search_by_id must guess missing collection and reset product driver"""
        search_plugin = mock.Mock(provider="dummy_provider")
        search_plugin.config.pagination = {"max_limit": 100}
        mock_get_search_plugins.return_value = [search_plugin]
        product = EOProduct("dummy_provider", properties={"id": "foo"})
        product.collection = None
        product.properties |= {"instruments": ["MSI"]}

        initial_driver = product.driver

        with (
            mock.patch.object(
                self.dag,
                "search_iter_page_plugin",
                return_value=iter([SearchResult([product], 1)]),
            ),
            mock.patch.object(
                self.dag,
                "list_collections",
                return_value=CollectionsList([Collection(id="S2_MSI_L1C")]),
            ) as mock_list_collection,
        ):
            found = self.dag._search_by_id(uid="foo", provider="dummy_provider")

        self.assertEqual(found.number_matched, 1)
        self.assertEqual(found[0].collection, "S2_MSI_L1C")
        self.assertIsNot(found[0].driver, initial_driver)
        mock_list_collection.assert_called_once_with(q="['MSI']")

    @mock.patch("eodag.plugins.search.qssearch.QueryStringSearch", autospec=True)
    def test__do_search_support_itemsperpage_higher_than_maximum(self, search_plugin):
        """_do_search must support itemsperpage higher than maximum"""
        search_plugin.provider = "cop_dataspace"
        search_plugin.query.return_value = SearchResult(
            self.search_results.data,  # a list must be returned by .query
            self.search_results_size,
        )

        class DummyConfig:
            pagination = {"max_limit": 1}

        search_plugin.config = DummyConfig()
        with self.assertLogs(level="WARNING") as cm:
            sr = self.dag._do_search(
                count=True,
                search_plugin=search_plugin,
                limit=2,
            )
            self.assertIsInstance(sr, SearchResult)
            self.assertEqual(len(sr), self.search_results_size)
            self.assertEqual(sr.number_matched, self.search_results_size)
            self.assertIn(
                "Try to lower the value of 'limit'",
                str(cm.output),
            )

    @mock.patch("eodag.plugins.search.qssearch.QueryStringSearch", autospec=True)
    def test__do_search_params_alias(self, search_plugin):
        """_do_search must get params alias and remove provider prefix"""
        search_plugin.provider = "cop_dataspace"

        class DummyConfig:
            pagination = {}

        search_plugin.config = DummyConfig()
        search_args = dict(
            foo="bar",
            baz=None,
            eo_cloud_cover=10,
            **{"eo:snow_cover": 20},
            cop_dataspace_custom_1=30,
            **{"cop_dataspace:custom_2": 40},
            **{"ecmwf:variable": "aaa"},
            **{"ecmwf_format": "grib"},
        )

        self.dag._do_search(search_plugin=search_plugin, **search_args)

        search_plugin.query.assert_called_once_with(
            mock.ANY,
            foo="bar",
            **{
                "ecmwf:format": "grib",
                "ecmwf:variable": "aaa",
                "eo:cloud_cover": 10,
                "eo:snow_cover": 20,
                "custom_1": 30,
                "custom_2": 40,
            },
        )

    @mock.patch("eodag.plugins.search.qssearch.QueryStringSearch", autospec=True)
    def test__do_search_counts(self, search_plugin):
        """_do_search must create a count query if specified"""
        search_plugin.provider = "cop_dataspace"
        search_plugin.query.return_value = SearchResult(
            self.search_results.data,  # a list must be returned by .query
            self.search_results_size,
        )

        class DummyConfig:
            pagination = {}

        search_plugin.config = DummyConfig()
        sr = self.dag._do_search(search_plugin=search_plugin, count=True)
        self.assertIsInstance(sr, SearchResult)
        self.assertEqual(len(sr), self.search_results_size)
        self.assertEqual(sr.number_matched, self.search_results_size)

    @mock.patch("eodag.plugins.search.qssearch.QueryStringSearch", autospec=True)
    def test__do_search_without_count(self, search_plugin):
        """_do_search must be able to create a query without a count"""
        search_plugin.provider = "cop_dataspace"
        search_plugin.query.return_value = SearchResult(
            self.search_results.data,
            None,  # .query must return None if count is False
        )

        class DummyConfig:
            pagination = {}

        search_plugin.config = DummyConfig()

        sr = self.dag._do_search(search_plugin=search_plugin, count=False)
        self.assertIsNone(sr.number_matched)
        self.assertEqual(len(sr), self.search_results_size)

    @mock.patch("eodag.plugins.search.qssearch.QueryStringSearch", autospec=True)
    def test__do_search_paginated_handle_no_count_returned(self, search_plugin):
        """_do_search must return None as count if provider does not return the count"""
        search_plugin.provider = "cop_dataspace"
        search_plugin.query.return_value = SearchResult(self.search_results.data, None)

        class DummyConfig:
            pagination = {}

        search_plugin.config = DummyConfig()

        page = 4
        sr = self.dag._do_search(
            count=True,
            search_plugin=search_plugin,
            page=page,
            limit=2,
        )
        self.assertEqual(len(sr), self.search_results_size)
        self.assertIsNone(sr.number_matched)

    @mock.patch("eodag.plugins.search.qssearch.QueryStringSearch", autospec=True)
    def test__do_search_paginated_handle_null_count(self, search_plugin):
        """_do_search must return provider response even if provider returns a null count"""
        search_plugin.provider = "cop_dataspace"
        search_plugin.query.return_value = ([], 0)

        class DummyConfig:
            pagination = {}

        search_plugin.config = DummyConfig()

        page = 4
        limit = 10
        sr = self.dag._do_search(
            count=True,
            search_plugin=search_plugin,
            page=page,
            limit=limit,
        )
        self.assertEqual(len(sr), 0)
        self.assertEqual(sr.number_matched, 0)

    @mock.patch("eodag.plugins.search.qssearch.QueryStringSearch", autospec=True)
    def test__do_search_pagination_disabled_less_products(self, search_plugin):
        """_do_search must handle pagination disabled when less products than limit are returned"""
        search_plugin.provider = "cop_dataspace"
        search_plugin.query.return_value = SearchResult(
            [EOProduct("cop_dataspace", {"id": "_"})], next_page_token=2
        )

        class DummyConfig:
            pagination = {}

        search_plugin.config = DummyConfig()

        sr = self.dag._do_search(
            count=True,
            search_plugin=search_plugin,
            limit=5,
        )
        # search returns less products than limit
        self.assertEqual(len(sr), 1)
        self.assertIsNone(sr.next_page_token)

        with self.assertRaises(StopIteration):
            next(sr.next_page())

    def test__do_search_does_not_raise_by_default(self):
        """_do_search must not raise any error by default"""

        # provider attribute required internally by __do_search for logging purposes.
        class DummyConfig:
            pagination = {}

        class DummySearchPlugin:
            provider = "cop_dataspace"
            config = DummyConfig()

        sr = self.dag._do_search(
            search_plugin=DummySearchPlugin(), count=True, validate=False
        )
        self.assertIsInstance(sr, SearchResult)
        self.assertEqual(len(sr), 0)
        self.assertEqual(sr.number_matched, 0)

    def test__do_search_can_raise_errors(self):
        """_do_search must not raise errors if raise_errors=True"""

        class DummySearchPlugin:
            provider = "cop_dataspace"

        # AttributeError raised when .query is tried to be accessed on the dummy plugin.
        with self.assertRaises(AttributeError):
            self.dag._do_search(
                search_plugin=DummySearchPlugin(), raise_errors=True, validate=False
            )

    @mock.patch("eodag.plugins.search.qssearch.QueryStringSearch", autospec=True)
    def test__do_search_query_products_must_be_a_list(self, search_plugin):
        """_do_search expects that each search plugin returns a list of products."""
        search_plugin.provider = "cop_dataspace"

        # create an "invalid" SearchResult object

        class FakeSearchResult:
            def __init__(self):
                self.data = "not-a-list"  # not a list, will trigger the error
                self.number_matched = 1

        # mock query to return the invalid SearchResult
        search_plugin.query.return_value = FakeSearchResult()

        class DummyConfig:
            pagination = {}

        search_plugin.config = DummyConfig()

        with self.assertRaises(PluginImplementationError):
            self.dag._do_search(search_plugin=search_plugin, raise_errors=True)

    @mock.patch("eodag.plugins.search.qssearch.QueryStringSearch", autospec=True)
    def test__do_search_register_downloader_if_search_intersection(self, search_plugin):
        """_do_search must register each product's downloader if search_intersection is not None"""
        search_plugin.provider = "cop_dataspace"
        search_plugin.query.return_value = (
            self.search_results.data,
            self.search_results_size,
        )

        class DummyConfig:
            pagination = {}

        search_plugin.config = DummyConfig()

        sr = self.dag._do_search(search_plugin=search_plugin)
        for product in sr:
            self.assertIsNotNone(product.downloader)

    @mock.patch("eodag.plugins.search.qssearch.QueryStringSearch", autospec=True)
    def test__do_search_doest_not_register_downloader_if_no_search_intersection(
        self, search_plugin
    ):
        """_do_search must not register downloaders if search_intersection is None"""

        class DummyProduct:
            seach_intersecion = None

        class DummyConfig:
            pagination = {}

        search_plugin.config = DummyConfig()
        search_plugin.provider = "cop_dataspace"
        search_plugin.query.return_value = ([DummyProduct(), DummyProduct()], 2)
        sr = self.dag._do_search(search_plugin=search_plugin)
        for product in sr:
            self.assertIsNone(product.downloader)

    @mock.patch("eodag.api.core.EODataAccessGateway._prepare_search", autospec=True)
    @mock.patch("eodag.plugins.search.qssearch.QueryStringSearch", autospec=True)
    def test_search_iter_page_returns_iterator(self, search_plugin, prepare_seach):
        """search_iter_page must return an iterator"""
        search_plugin.provider = "cop_dataspace"
        # create first and second SearchResult with next_page_token
        first_page = SearchResult(
            products=self.search_results.data, number_matched=None
        )
        first_page.next_page_token = "token_for_page_2"

        second_page = SearchResult(
            products=self.search_results_2.data, number_matched=None
        )
        second_page.next_page_token = None  # last page
        search_plugin.query.side_effect = [first_page, second_page]

        class DummyConfig:
            pagination = {}

        search_plugin.config = DummyConfig()
        prepare_seach.return_value = ([search_plugin], {})
        page_iterator = self.dag.search_iter_page_plugin(
            limit=2, search_plugin=search_plugin
        )
        first_result_page = next(page_iterator)
        self.assertIsInstance(first_result_page, SearchResult)
        self.assertEqual(len(first_result_page.data), self.search_results_size)
        second_result_page = next(page_iterator)
        self.assertIsInstance(second_result_page, SearchResult)
        self.assertEqual(len(second_result_page.data), self.search_results_size_2)

    @mock.patch("eodag.api.core.EODataAccessGateway._do_search", autospec=True)
    def test_search_iter_page_count(self, mock_do_search):
        """search_iter_page must return an iterator"""
        first_page = copy.copy(self.search_results)
        first_page.next_page_token = "token_for_page_2"
        first_page.next_page_token_key = "next_key"
        second_page = self.search_results_2
        mock_do_search.side_effect = [
            first_page,
            second_page,
        ]

        # no count by default
        page_iterator = self.dag.search_iter_page(collection="S2_MSI_L1C")
        next(page_iterator)
        mock_do_search.assert_called_once_with(
            mock.ANY,
            mock.ANY,
            collection="S2_MSI_L1C",
            geometry=None,
            raise_errors=True,
            page=1,
            limit=DEFAULT_LIMIT,
        )

        # count only on 1st page if specified
        mock_do_search.reset_mock()
        first_page = copy.copy(self.search_results)
        first_page.next_page_token = "token_for_page_2"
        first_page.next_page_token_key = "next_key"
        second_page = self.search_results_2
        mock_do_search.side_effect = [
            first_page,
            second_page,
        ]
        page_iterator = self.dag.search_iter_page(
            collection="S2_MSI_L1C", count=True, limit=2
        )
        next(page_iterator)
        mock_do_search.assert_called_once_with(
            mock.ANY,
            mock.ANY,
            collection="S2_MSI_L1C",
            geometry=None,
            count=True,
            raise_errors=True,
            page=1,
            limit=2,
        )
        # 2nd page: no count
        next(page_iterator)
        self.assertEqual(mock_do_search.call_count, 2)
        mock_do_search.assert_called_with(
            mock.ANY,
            mock.ANY,
            collection="S2_MSI_L1C",
            geometry=None,
            count=False,
            raise_errors=True,
            next_page_token="token_for_page_2",
            next_page_token_key="next_key",
            limit=2,
            number_matched=1,
            validate=False,
        )

    @mock.patch("eodag.api.core.EODataAccessGateway._do_search", autospec=True)
    @mock.patch("eodag.api.core.EODataAccessGateway._prepare_search", autospec=True)
    def test_search_warns_on_deprecated_page_and_items_per_page(
        self, mock_prepare_search, mock_do_search
    ):
        """Search must warn when deprecated page and items_per_page are used"""
        search_plugin = mock.Mock(provider="cop_dataspace")
        search_plugin.config.pagination = {}
        mock_prepare_search.return_value = (
            [search_plugin],
            {"collection": "S2_MSI_L1C"},
        )
        mock_do_search.return_value = self.search_results

        with pytest.warns(DeprecationWarning) as warnings_records:
            self.dag.search(
                page=2,
                items_per_page=3,
                validate=False,
                collection="S2_MSI_L1C",
            )

        warning_messages = [str(record.message) for record in warnings_records]
        self.assertTrue(
            any("deprecated search parameter 'page'" in msg for msg in warning_messages)
        )
        self.assertTrue(
            any(
                "deprecated search parameter 'items_per_page'" in msg
                for msg in warning_messages
            )
        )
        mock_do_search.assert_called_once_with(
            self.dag,
            search_plugin,
            count=False,
            raise_errors=False,
            validate=False,
            collection="S2_MSI_L1C",
            page=2,
            limit=3,
        )

    @mock.patch("eodag.api.core.EODataAccessGateway.search_iter_page_plugin")
    @mock.patch("eodag.api.core.EODataAccessGateway._prepare_search")
    def test_search_iter_page_warns_on_deprecated_items_per_page(
        self, mock_prepare_search, mock_search_iter_page_plugin
    ):
        """search_iter_page must warn when deprecated items_per_page is used"""
        search_plugin = mock.Mock(provider="cop_dataspace")
        mock_prepare_search.return_value = (
            [search_plugin],
            {"collection": "S2_MSI_L1C"},
        )
        mock_search_iter_page_plugin.return_value = iter([self.search_results])

        with pytest.warns(
            DeprecationWarning, match="deprecated search parameter 'items_per_page'"
        ):
            page_iterator = self.dag.search_iter_page(
                items_per_page=3, collection="S2_MSI_L1C"
            )

        self.assertEqual(list(page_iterator), [self.search_results])
        mock_search_iter_page_plugin.assert_called_once_with(
            limit=3,
            search_plugin=search_plugin,
            collection="S2_MSI_L1C",
        )

    @mock.patch("eodag.api.core.EODataAccessGateway.search")
    def test_search_all_warns_on_deprecated_items_per_page(self, mock_search):
        """search_all must warn when deprecated items_per_page is used"""
        mock_search.return_value = SearchResult([])

        with pytest.warns(
            DeprecationWarning, match="deprecated search parameter 'items_per_page'"
        ):
            results = self.dag.search_all(
                items_per_page=3,
                collection="S2_MSI_L1C",
            )

        self.assertEqual(len(results), 0)
        mock_search.assert_called_once_with(
            limit=3,
            start=None,
            end=None,
            geom=None,
            locations=None,
            collection="S2_MSI_L1C",
        )

    @mock.patch("eodag.api.core.EODataAccessGateway._do_search", autospec=True)
    def test_search_iter_page_plugin_warns_on_deprecated_items_per_page(
        self, mock_do_search
    ):
        """search_iter_page_plugin must warn when deprecated items_per_page is used"""
        search_plugin = mock.Mock(provider="cop_dataspace")
        mock_do_search.return_value = SearchResult([])

        with pytest.warns(DeprecationWarning) as warnings_records:
            list(
                self.dag.search_iter_page_plugin(
                    search_plugin=search_plugin,
                    items_per_page=3,
                    collection="S2_MSI_L1C",
                )
            )

        warning_messages = [str(record.message) for record in warnings_records]
        self.assertTrue(
            any(
                "deprecated search parameter 'items_per_page'" in msg
                for msg in warning_messages
            )
        )
        mock_do_search.assert_called_once_with(
            self.dag,
            search_plugin,
            raise_errors=True,
            collection="S2_MSI_L1C",
            page=1,
            limit=3,
        )

    @mock.patch("eodag.api.core.EODataAccessGateway.search_iter_page_plugin")
    @mock.patch("eodag.api.core.EODataAccessGateway._prepare_search")
    def test_search_iter_page_requesterror_retry(
        self, mock_prepare_search, mock_search_plugin
    ):
        """Simulate a search with two plugins. The first one fails, the second one succeeds."""
        plugin1 = mock.Mock(provider="provider1")
        plugin2 = mock.Mock(provider="provider2")

        mock_prepare_search.return_value = (
            [plugin1, plugin2],
            {"collection": "S2_MSI_L1C"},
        )
        mock_search_plugin.side_effect = [RequestError("fail"), iter([1, 2, 3])]

        page_iterator = self.dag.search_iter_page(limit=2, collection="S2_MSI_L1C")
        results = list(page_iterator)
        self.assertEqual(results, [1, 2, 3])

        self.assertEqual(mock_search_plugin.call_count, 2)

    @mock.patch("eodag.api.core.EODataAccessGateway.search_iter_page_plugin")
    @mock.patch("eodag.api.core.EODataAccessGateway._prepare_search")
    def test_search_iter_page_requesterror_all_fail(
        self, mock_prepare_search, mock_search_plugin
    ):
        """Simulate a search with two plugins that both fail."""
        plugin1 = mock.Mock(provider="provider1")
        plugin2 = mock.Mock(provider="provider2")

        mock_prepare_search.return_value = (
            [plugin1, plugin2],
            {"collection": "S2_MSI_L1C"},
        )
        mock_search_plugin.side_effect = [RequestError("fail1"), RequestError("fail2")]

        with self.assertRaises(RequestError):
            list(self.dag.search_iter_page(limit=2, collection="S2_MSI_L1C"))

    @mock.patch("eodag.api.core.EODataAccessGateway._prepare_search", autospec=True)
    @mock.patch("eodag.plugins.search.qssearch.QueryStringSearch", autospec=True)
    def test_search_iter_page_exhaust_get_all_pages_and_quit_early(
        self, search_plugin, prepare_seach
    ):
        """search_iter_page must stop as soon as less than limit products were retrieved"""
        search_plugin.provider = "cop_dataspace"
        # create first and second SearchResult with next_page_token
        first_page = SearchResult(
            products=self.search_results.data, number_matched=None
        )
        first_page.next_page_token = "token_for_page_2"

        second_page = SearchResult(
            products=[self.search_results_2.data[0]], number_matched=None
        )
        second_page.next_page_token = None  # last page
        search_plugin.query.side_effect = [first_page, second_page]

        class DummyConfig:
            pagination = {}

        search_plugin.config = DummyConfig()
        prepare_seach.return_value = ([search_plugin], {})
        page_iterator = self.dag.search_iter_page_plugin(
            limit=2, search_plugin=search_plugin
        )
        all_page_results = list(page_iterator)
        self.assertEqual(len(all_page_results), 2)
        self.assertIsInstance(all_page_results[0], SearchResult)

    @mock.patch("eodag.api.core.EODataAccessGateway._prepare_search", autospec=True)
    @mock.patch("eodag.plugins.search.qssearch.QueryStringSearch", autospec=True)
    def test_search_iter_page_exhaust_get_all_pages_no_products_last_page(
        self, search_plugin, prepare_seach
    ):
        """search_iter_page must stop if the page doesn't return any product"""
        search_plugin.provider = "cop_dataspace"
        # create 3 SearchResult with next_page_token
        first_page = SearchResult(
            products=self.search_results.data, number_matched=None
        )
        first_page.next_page_token = "token_for_page_2"
        first_page.search_params = {"limit": 2}

        second_page = SearchResult(
            products=self.search_results_2.data, number_matched=None
        )
        second_page.next_page_token = "token_for_page_3"  # last page
        second_page.search_params = {"limit": 2}

        third_page = SearchResult(products=[], number_matched=None)
        search_plugin.query.side_effect = [first_page, second_page, third_page]

        class DummyConfig:
            pagination = {}

        search_plugin.config = DummyConfig()
        prepare_seach.return_value = ([search_plugin], {})
        page_iterator = self.dag.search_iter_page_plugin(
            limit=2, search_plugin=search_plugin
        )
        all_page_results = list(page_iterator)
        self.assertEqual(len(all_page_results), 2)
        self.assertIsInstance(all_page_results[0], SearchResult)

    @mock.patch("eodag.api.core.EODataAccessGateway._prepare_search", autospec=True)
    @mock.patch("eodag.plugins.search.qssearch.QueryStringSearch", autospec=True)
    def test_search_iter_page_does_not_handle_query_errors(
        self, search_plugin, prepare_seach
    ):
        """search_iter_page must propagate errors"""
        search_plugin.provider = "cop_dataspace"
        search_plugin.query.side_effect = AttributeError()
        page_iterator = self.dag.search_iter_page_plugin(search_plugin=search_plugin)
        with self.assertRaises(AttributeError):
            next(page_iterator)

    @mock.patch("eodag.api.core.EODataAccessGateway._prepare_search", autospec=True)
    @mock.patch("eodag.plugins.search.qssearch.QueryStringSearch", autospec=True)
    def test_finally_breaks_when_same_product_as_previous(
        self, search_plugin, prepare_seach
    ):
        """search_iter_page must stop if the next page appears to have the same products"""

        class DummyConfig:
            pagination = {"next_page_url_tpl": "tpl"}

        search_plugin.config = DummyConfig()
        search_plugin.provider = "cop_dataspace"
        search_plugin.next_page_url = "page2"
        search_plugin.next_page_query_obj = None
        search_plugin.next_page_merge = False

        same_product = mock.Mock()
        same_product.properties = {"id": "123"}
        same_product.provider = "cop_dataspace"

        result_page1 = mock.Mock()
        result_page1.number_matched = 10
        result_page1.__getitem__ = lambda self, i: [same_product, mock.Mock()][i]
        result_page1.__iter__ = lambda self: iter([same_product, mock.Mock()])
        result_page1.__len__ = lambda self: 2

        result_page2 = mock.Mock()
        result_page2.number_matched = 10
        result_page2.__getitem__ = lambda self, i: [same_product, mock.Mock()][i]
        result_page2.__iter__ = lambda self: iter([same_product, mock.Mock()])
        result_page2.__len__ = lambda self: 2

        prepare_seach.return_value = ([search_plugin], {})

        with mock.patch.object(
            self.dag,
            "_do_search",
            side_effect=[
                SearchResult(result_page1, 2, next_page_token="token_for_page_2"),
                SearchResult(result_page2, 2),
            ],
        ):
            with self.assertLogs(level="WARNING") as cm_logs:
                page_iterator = self.dag.search_iter_page_plugin(
                    limit=2, search_plugin=search_plugin
                )

                first_page = next(page_iterator)
                self.assertEqual(len(first_page), 2)

                with self.assertRaises(StopIteration):
                    next(page_iterator)

        self.assertIn(
            "stop iterating since the next page appears to have the same products",
            "".join(cm_logs.output),
        )

    @mock.patch(
        "eodag.plugins.search.qssearch.QueryStringSearch._request", autospec=True
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.QueryStringSearch.normalize_results",
        autospec=True,
    )
    def test_search_iter_page_must_reset_next_attrs_if_next_mechanism(
        self, normalize_results, _request
    ):
        """search_iter_page must reset the search plugin if the next mechanism is used"""
        # More specifically: next_page_url must be None and
        # config.pagination["next_page_url_tpl"] must be equal to its original value.
        _request.return_value.json.return_value = {
            "features": [],
            "links": [{"rel": "next", "href": "url/to/next/page"}],
        }

        p1 = EOProduct("dummy", dict(geometry="POINT (0 0)", id="1"))
        p1.search_intersection = None
        p2 = EOProduct("dummy", dict(geometry="POINT (0 0)", id="2"))
        p2.search_intersection = None
        normalize_results.side_effect = [[p1], [p2]]
        dag = EODataAccessGateway()
        dummy_provider_config = """
        dummy_provider:
            search:
                type: QueryStringSearch
                api_endpoint: https://api.my_new_provider/search
                pagination:
                    next_page_url_tpl: 'dummy_next_page_url_tpl'
                    next_page_url_key_path: '$.links[?(@.rel="next")].href'
                metadata_mapping:
                    dummy: 'dummy'
            products:
                S2_MSI_L1C:
                    _collection: '{collection}'
        """
        dag.update_providers_config(dummy_provider_config)
        dag.set_preferred_provider("dummy_provider")

        search_plugin = next(
            dag._plugins_manager.get_search_plugins(collection="S2_MSI_L1C")
        )
        self.assertIsNone(search_plugin.next_page_url)
        self.assertEqual(
            search_plugin.config.pagination["next_page_url_tpl"],
            "dummy_next_page_url_tpl",
        )

    @mock.patch("eodag.plugins.search.qssearch.PostJsonSearch._request", autospec=True)
    @mock.patch(
        "eodag.plugins.search.qssearch.QueryStringSearch._request", autospec=True
    )
    @mock.patch(
        "eodag.plugins.search.qssearch.QueryStringSearch.normalize_results",
        autospec=True,
    )
    def test_search_sort_by(
        self,
        mock_normalize_results,
        mock_qssearch__request,
        mock_postjsonsearch__request,
    ):
        """Search must sort results by sorting parameter(s) in their sorting order
        from the "sort_by" argument or by default sorting parameter if exists
        """
        mock_qssearch__request.return_value.json.return_value = {
            "properties": {"totalResults": 2},
            "features": [],
            "links": [{"rel": "next", "href": "url/to/next/page"}],
        }
        mock_postjsonsearch__request.return_value.json.return_value = {
            "meta": {"found": 2},
            "features": [],
            "links": [{"rel": "next", "href": "url/to/next/page"}],
        }

        p1 = EOProduct(
            "dummy", dict(geometry="POINT (0 0)", id="1", eodagSortParam="1")
        )
        p1.search_intersection = None
        p2 = EOProduct(
            "dummy", dict(geometry="POINT (0 0)", id="2", eodagSortParam="2")
        )
        p2.search_intersection = None
        mock_normalize_results.return_value = [p2, p1]

        dag = EODataAccessGateway()

        # with a GET mode search
        dummy_provider_config = """
        dummy_provider:
            search:
                type: QueryStringSearch
                api_endpoint: https://api.my_new_provider/search
                pagination:
                    next_page_url_tpl: '{url}?{search}'
                    total_items_nb_key_path: '$.properties.totalResults'
                sort:
                    sort_by_tpl: '&sortParam={sort_param}&sortOrder={sort_order}'
                    sort_param_mapping:
                        eodagSortParam: providerSortParam
                        eo:cloud_cover: providerCloudCover
                    sort_order_mapping:
                        ascending: asc
                        descending: desc
                metadata_mapping:
                    dummy: 'dummy'
            products:
                S2_MSI_L1C:
                    _collection: '{collection}'
        """
        dag.update_providers_config(dummy_provider_config)

        dag.search(
            provider="dummy_provider",
            collection="S2_MSI_L1C",
            sort_by=[("eodagSortParam", "DESC")],
        )

        # a provider-specific string has been created to sort by
        self.assertIn(
            "sortParam=providerSortParam&sortOrder=desc",
            mock_qssearch__request.call_args[0][1].url,
        )

        # sorting parameters can be given with their STAC or python-style name
        for sort_param in ("eo:cloud_cover", "eo_cloud_cover"):
            dag.search(
                provider="dummy_provider",
                collection="S2_MSI_L1C",
                sort_by=[(sort_param, "ASC")],
                raise_errors=True,
            )
            self.assertIn(
                "sortParam=providerCloudCover&sortOrder=asc",
                mock_qssearch__request.call_args[0][1].url,
            )

        # with a POST mode search
        dummy_provider_config = """
        other_dummy_provider:
            search:
                type: PostJsonSearch
                api_endpoint: https://api.my_new_provider/search
                pagination:
                    next_page_query_obj: '{{"limit":{limit},"page":{next_page_token}}}'
                    total_items_nb_key_path: '$.meta.found'
                sort:
                    sort_by_tpl: '{{"sort_by": [ {{"field": "{sort_param}", "direction": "{sort_order}" }} ] }}'
                    sort_param_mapping:
                        eodagSortParam: providerSortParam
                    sort_order_mapping:
                        ascending: asc
                        descending: desc
                metadata_mapping:
                    dummy: 'dummy'
            products:
                S2_MSI_L1C:
                    _collection: '{collection}'
        """
        dag.update_providers_config(dummy_provider_config)
        dag.search(
            provider="other_dummy_provider",
            collection="S2_MSI_L1C",
            sort_by=[("eodagSortParam", "DESC")],
        )

        # a provider-specific dictionary has been created to sort by
        self.assertIn(
            "sort_by", mock_postjsonsearch__request.call_args[0][1].query_params.keys()
        )
        self.assertEqual(
            [{"field": "providerSortParam", "direction": "desc"}],
            mock_postjsonsearch__request.call_args[0][1].query_params["sort_by"],
        )

        # TODO: sort by default sorting parameter and sorting order

    def test_search_sort_by_raise_errors(self):
        """Search used with "sort_by" argument must raise errors if the argument is incorrect or if the provider does
        not support a maximum number of sorting parameter, one sorting parameter or the sorting feature
        """
        dag = EODataAccessGateway()
        dummy_provider_config = """
        dummy_provider:
            search:
                type: QueryStringSearch
                api_endpoint: https://api.my_new_provider/search
                pagination:
                    next_page_url_tpl: '{url}?{search}{sort_by}&maxRecords={limit}&page={page}&exactCount=1'
                    total_items_nb_key_path: '$.properties.totalResults'
                metadata_mapping:
                    dummy: 'dummy'
            products:
                S2_MSI_L1C:
                    _collection: '{collection}'
        """
        dag.update_providers_config(dummy_provider_config)
        # raise an error with a provider which does not support sorting feature
        with self.assertLogs(level="ERROR") as cm_logs:
            dag.search(
                provider="dummy_provider",
                collection="S2_MSI_L1C",
                sort_by=[("eodagSortParam", "ASC")],
            )
            self.assertIn(
                "dummy_provider does not support sorting feature", str(cm_logs.output)
            )

        dummy_provider_config = """
        dummy_provider:
            search:
                type: QueryStringSearch
                api_endpoint: https://api.my_new_provider/search
                pagination:
                    next_page_url_tpl: '{url}?{search}{sort_by}&maxRecords={limit}&page={page}&exactCount=1'
                    total_items_nb_key_path: '$.properties.totalResults'
                sort:
                    sort_by_tpl: '&sortParam={sort_param}&sortOrder={sort_order}'
                    sort_param_mapping:
                        eodagSortParam: providerSortParam
                    sort_order_mapping:
                        ascending: asc
                        descending: desc
                metadata_mapping:
                    dummy: 'dummy'
            products:
                S2_MSI_L1C:
                    _collection: '{collection}'
        """
        dag.update_providers_config(dummy_provider_config)
        # raise an error with a parameter not sortable with a provider
        with self.assertLogs(level="ERROR") as cm_logs:
            dag.search(
                provider="dummy_provider",
                collection="S2_MSI_L1C",
                sort_by=[("otherEodagSortParam", "ASC")],
            )
            self.assertIn(
                "\\'otherEodagSortParam\\' parameter is not sortable with dummy_provider. "
                "Here is the list of sortable parameter(s) with dummy_provider: eodagSortParam",
                str(cm_logs.output),
            )

        dummy_provider_config = """
        dummy_provider:
            search:
                type: QueryStringSearch
                api_endpoint: https://api.my_new_provider/search
                pagination:
                    next_page_url_tpl: '{url}?{search}{sort_by}&maxRecords={limit}&page={page}&exactCount=1'
                    total_items_nb_key_path: '$.properties.totalResults'
                sort:
                    sort_by_tpl: '&sortParam={sort_param}&sortOrder={sort_order}'
                    sort_param_mapping:
                        eodagSortParam: providerSortParam
                        otherEodagSortParam: otherProviderSortParam
                    sort_order_mapping:
                        ascending: asc
                        descending: desc
                    max_sort_params: 1
                metadata_mapping:
                    dummy: 'dummy'
            products:
                S2_MSI_L1C:
                    _collection: '{collection}'
        """
        dag.update_providers_config(dummy_provider_config)
        # raise an error with more sorting parameters than supported by the provider
        with self.assertLogs(level="ERROR") as cm_logs:
            dag.search(
                provider="dummy_provider",
                collection="S2_MSI_L1C",
                sort_by=[("eodagSortParam", "ASC"), ("otherEodagSortParam", "ASC")],
            )
            self.assertIn(
                "Search results can be sorted by only 1 parameter(s) with dummy_provider",
                str(cm_logs.output),
            )

    @mock.patch("eodag.api.core.EODataAccessGateway._prepare_search", autospec=True)
    @mock.patch("eodag.plugins.search.qssearch.QueryStringSearch", autospec=True)
    def test_search_all_must_collect_them_all(self, search_plugin, prepare_seach):
        """search_all must return all the products available"""
        search_plugin.provider = "cop_dataspace"
        first_page = SearchResult(self.search_results.data, None)
        first_page.next_page_token = "token_for_page_2"
        second_page = SearchResult([self.search_results_2.data[0]], None)
        search_plugin.query.side_effect = [
            first_page,
            second_page,
        ]

        class DummyConfig:
            pagination = {}

        search_plugin.config = DummyConfig()

        # Infinite generator here because passing directly the dict to
        # prepare_search.return_value (or side_effect) didn't work. One function
        # would do a dict.pop("search_plugin") that would remove the item from the
        # mocked return value. Later calls would then break
        def yield_search_plugin():
            while True:
                yield ([search_plugin], {})

        prepare_seach.side_effect = yield_search_plugin()
        all_results = self.dag.search_all(limit=2)
        self.assertIsInstance(all_results, SearchResult)
        self.assertEqual(len(all_results), 3)

    @mock.patch(
        "eodag.api.core.EODataAccessGateway._do_search",
        autospec=True,
        return_value=(SearchResult([mock.Mock()], 1)),
    )
    def test_search_all_use_max_limit(self, mock__do_search):
        """search_all must use the configured parameter max_limit if available"""
        dag = EODataAccessGateway()
        dummy_provider_config = """
        dummy_provider:
            search:
                type: QueryStringSearch
                api_endpoint: https://api.my_new_provider/search
                pagination:
                    max_limit: 2
                metadata_mapping:
                    dummy: 'dummy'
            products:
                S2_MSI_L1C:
                    _collection: '{collection}'
        """
        mock__do_search.side_effect = [SearchResult([self.search_results.data[0]], 1)]
        dag.update_providers_config(dummy_provider_config)
        dag.set_preferred_provider("dummy_provider")
        dag.search_all(collection="S2_MSI_L1C")

        first_call_kwargs = mock__do_search.call_args_list[0][1]
        self.assertEqual(first_call_kwargs["limit"], 2)

    @mock.patch(
        "eodag.api.core.EODataAccessGateway._do_search",
        autospec=True,
        return_value=(SearchResult([mock.Mock()], 1)),
    )
    def test_search_all_use_default_value(self, mock__do_search):
        """search_all must use the DEFAULT_MAX_LIMIT if the provider's one wasn't configured"""
        dag = EODataAccessGateway()
        dummy_provider_config = """
        dummy_provider:
            search:
                type: QueryStringSearch
                api_endpoint: https://api.my_new_provider/search
                metadata_mapping:
                    dummy: 'dummy'
            products:
                S2_MSI_L1C:
                    _collection: '{collection}'
        """
        mock__do_search.side_effect = [SearchResult([self.search_results.data[0]], 1)]
        dag.update_providers_config(dummy_provider_config)
        dag.set_preferred_provider("dummy_provider")
        dag.search_all(collection="S2_MSI_L1C")

        self.assertEqual(
            mock__do_search.call_args_list[0].kwargs["limit"],
            DEFAULT_MAX_LIMIT,
        )

    @mock.patch(
        "eodag.api.core.EODataAccessGateway._do_search",
        autospec=True,
    )
    def test_search_all_user_limit(self, mock__do_search):
        """search_all must use the value of limit provided by the user"""
        dag = EODataAccessGateway()
        dummy_provider_config = """
        dummy_provider:
            search:
                type: QueryStringSearch
                api_endpoint: https://api.my_new_provider/search
                metadata_mapping:
                    dummy: 'dummy'
            products:
                S2_MSI_L1C:
                    _collection: '{collection}'
        """
        mock__do_search.side_effect = [SearchResult([self.search_results.data[0]], 1)]
        dag.update_providers_config(dummy_provider_config)
        dag.set_preferred_provider("dummy_provider")
        dag.search_all(collection="S2_MSI_L1C", limit=7)

        self.assertEqual(mock__do_search.call_args_list[0].kwargs["limit"], 7)

    @mock.patch(
        "eodag.plugins.manager.PluginManager.get_auth",
        autospec=True,
    )
    def test_search_all_request_error(self, mock_get_auth):
        """search_all must stop iteration and move to next provider when error occurs"""
        from collections import Counter

        collection = "S2_MSI_L1C"
        dag = EODataAccessGateway()

        # Build the list once using the real implementation.
        plugins = list(dag._plugins_manager.get_search_plugins(collection=collection))
        expected_providers = [plugin.provider for plugin in plugins]

        queried_providers = []

        def get_search_plugins_side_effect(*args, **kwargs):
            for plugin in plugins:
                plugin.discover_queryables = mock.MagicMock()

                provider = plugin.provider

                def query_side_effect(*_args, _provider=provider, **_kwargs):
                    queried_providers.append(_provider)
                    raise RequestError

                plugin.query = mock.MagicMock(side_effect=query_side_effect)

                yield plugin

        with mock.patch.object(
            dag._plugins_manager,
            "get_search_plugins",
            side_effect=get_search_plugins_side_effect,
        ):
            results = dag.search_all(collection=collection)

        self.assertEqual(len(results), 0)

        self.assertEqual(
            Counter(queried_providers),
            Counter(expected_providers),
            f"Expected query() to be called exactly once for each provider having {collection}",
        )

    @mock.patch("eodag.api.search_result.SearchResult.next_page")
    @mock.patch("eodag.api.core.EODataAccessGateway.search")
    def test_search_all_ignores_next_page_request_error(
        self, mock_search, mock_next_page
    ):
        """search_all must return partial results when pagination raises RequestError"""
        mock_search.return_value = SearchResult([self.search_results.data[0]], 1)
        mock_next_page.side_effect = RequestError("next page failed")

        with self.assertLogs("eodag.core", level="WARNING") as cm:
            results = self.dag.search_all(collection="S2_MSI_L1C")

        self.assertEqual(len(results), 1)
        self.assertEqual(results.number_matched, 1)
        self.assertTrue(results.raise_errors)
        self.assertIn("but it may be incomplete", str(cm.output))

    @mock.patch(
        "eodag.api.core.EODataAccessGateway._do_search",
        autospec=True,
        return_value=(SearchResult([mock.Mock()], 1)),
    )
    @mock.patch(
        "eodag.api.core.EODataAccessGateway.fetch_collections_list", autospec=True
    )
    def test_search_all_unknown_collection(
        self, mock_fetch_collections_list, mock__do_search
    ):
        """search_all must not fetch collections if collection is unknown"""
        self.dag.search_all(collection="foo")
        mock_fetch_collections_list.assert_not_called()
        mock__do_search.assert_called_once()

    def test_core_crunch(self):
        """Test crunch method with multiple crunchers"""
        results = mock.Mock()
        results_after_first = mock.Mock()
        results_after_second = mock.Mock()

        results.crunch.return_value = results_after_first
        results_after_first.crunch.return_value = results_after_second

        dag = EODataAccessGateway()
        cruncher_1 = mock.Mock()
        cruncher_2 = mock.Mock()

        kwargs = {
            "cruncher1": {"arg1": 1},
            "cruncher2": {"arg2": 2},
            "search_criteria": {"filter": "value"},
        }

        with mock.patch.object(
            PluginManager, "get_crunch_plugin", side_effect=[cruncher_1, cruncher_2]
        ) as mock_get_crunch_plugin:
            final_result = dag.crunch(results, **kwargs)

            mock_get_crunch_plugin.assert_has_calls(
                [
                    mock.call("cruncher1", **{"arg1": 1}),
                    mock.call("cruncher2", **{"arg2": 2}),
                ]
            )

        results.crunch.assert_called_once_with(cruncher_1, **{"filter": "value"})
        results_after_first.crunch.assert_called_once_with(
            cruncher_2, **{"filter": "value"}
        )

        self.assertEqual(final_result, results_after_second)

    def test_setup_downloader_with_auth_none(self):
        """Test _setup_downloader method when both downloader and auth need to be set up"""
        product = mock.Mock()
        product.downloader = None
        product.downloader_auth = None

        dag = EODataAccessGateway()
        downloader_mock = mock.Mock()
        auth_mock = mock.Mock()
        dag._plugins_manager.get_download_plugin = mock.Mock(
            return_value=downloader_mock
        )
        dag._plugins_manager.get_auth_plugin = mock.Mock(return_value=auth_mock)
        dag._setup_downloader(product)

        dag._plugins_manager.get_download_plugin.assert_called_once_with(product)
        dag._plugins_manager.get_auth_plugin.assert_called_once_with(
            downloader_mock, product
        )
        product.register_downloader.assert_called_once_with(downloader_mock, auth_mock)

    def test_setup_downloader_with_existing_auth(self):
        """Test _setup_downloader method when downloader needs to be set up but auth already exists"""
        product = mock.Mock()
        product.downloader = None
        auth_existing = mock.Mock()
        product.downloader_auth = auth_existing

        dag = EODataAccessGateway()
        downloader_mock = mock.Mock()
        dag._plugins_manager.get_download_plugin = mock.Mock(
            return_value=downloader_mock
        )
        dag._plugins_manager.get_auth_plugin = mock.Mock()

        dag._setup_downloader(product)
        dag._plugins_manager.get_download_plugin.assert_called_once_with(product)
        dag._plugins_manager.get_auth_plugin.assert_not_called()
        product.register_downloader.assert_called_once_with(
            downloader_mock, auth_existing
        )

    def test_get_cruncher(self):
        """Test get_cruncher method"""
        dag = EODataAccessGateway()

        expected_crunch = mock.Mock()
        expected_conf = {
            "name": "my_cruncher",
            "option1": "value1",
            "option2": "value2",
            "option_with_dash": "dash_value",
        }
        with mock.patch.object(
            PluginManager, "get_crunch_plugin", return_value=expected_crunch
        ) as mock_get_crunch_plugin:
            crunch = dag.get_cruncher(
                "my_cruncher",
                option1="value1",
                option2="value2",
                **{"option-with-dash": "dash_value"},
            )
            mock_get_crunch_plugin.assert_called_once_with(
                "my_cruncher", **expected_conf
            )
            self.assertEqual(crunch, expected_crunch)


class TestCoreDownload(TestCoreBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.dag = EODataAccessGateway()

    def test_download_local_product(self):
        """Download must skip local products"""
        product = EOProduct("dummy", dict(geometry="POINT (0 0)", id="dummy_product"))
        local_path = Path(self.tmp_home_dir.name) / "some" / "path"
        local_uri = local_path.as_uri()

        for location in (local_uri, local_uri.replace("file:///", "file:/", 1)):
            with self.subTest(location=location):
                product.location = location
                with self.assertLogs(level="INFO") as cm:
                    self.assertEqual(self.dag.download(product), str(local_path))
                self.assertIn(
                    "Local product detected. Download skipped", str(cm.output)
                )

    @mock.patch("eodag.plugins.download.base.as_completed")
    @mock.patch(
        "eodag.plugins.download.base.ThreadPoolExecutor", spec=ThreadPoolExecutor
    )
    def test_download_all_no_executor(self, mock_executor_class, mock_as_completed):
        """download_all must create its own ThreadPoolExecutor if no executor is provided"""
        mock_executor_instance = mock.Mock(spec=ThreadPoolExecutor)
        mock_executor_instance._max_workers = 5
        mock_executor_class.return_value = mock_executor_instance

        search_result = SearchResult(
            [
                EOProduct(
                    "cop_dataspace",
                    dict(
                        geometry="POINT (0 0)",
                        id="dummy_product_a",
                        title="dummy_product_a",
                    ),
                ),
                EOProduct(
                    "cop_dataspace",
                    dict(
                        geometry="POINT (0 0)",
                        id="dummy_product_b",
                        title="dummy_product_b",
                    ),
                ),
            ]
        )

        self.dag.download_all(search_result, wait=-1, timeout=-1)

        mock_executor_class.assert_called_once()
        self.assertEqual(mock_executor_instance.submit.call_count, 2)
        mock_executor_instance.submit.assert_any_call(
            search_result[0].download,
            progress_callback=None,
            executor=mock_executor_instance,
            wait=-1,
            timeout=-1,
        )
        mock_as_completed.assert_called_once()

    @mock.patch("eodag.plugins.download.base.as_completed")
    def test_download_all_with_executor(self, mock_as_completed):
        """download_all must use the provided ThreadPoolExecutor if any"""
        mock_executor = mock.Mock(spec=ThreadPoolExecutor)
        mock_executor._max_workers = 5

        search_result = SearchResult(
            [
                EOProduct(
                    "cop_dataspace",
                    dict(
                        geometry="POINT (0 0)",
                        id="dummy_product_a",
                        title="dummy_product_a",
                    ),
                ),
                EOProduct(
                    "cop_dataspace",
                    dict(
                        geometry="POINT (0 0)",
                        id="dummy_product_b",
                        title="dummy_product_b",
                    ),
                ),
            ]
        )

        self.dag.download_all(
            search_result, executor=mock_executor, wait=-1, timeout=-1
        )

        self.assertEqual(mock_executor.submit.call_count, 2)
        mock_executor.submit.assert_any_call(
            search_result[0].download,
            progress_callback=None,
            executor=mock_executor,
            wait=-1,
            timeout=-1,
        )
        mock_as_completed.assert_called_once()


class TestCoreProductAlias(TestCoreBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.dag = EODataAccessGateway()
        s2_msi_l1c = cls.dag.get_collection("S2_MSI_L1C")
        cls.dag.db.upsert_collections(
            CollectionsDict(
                [
                    Collection(
                        alias="S2_MSI_ALIAS", **s2_msi_l1c.model_dump(exclude={"alias"})
                    )
                ]
            )
        )

    def test_get_alias_from_collection(self):
        # return product alias
        self.assertEqual(
            "S2_MSI_ALIAS", self.dag.get_alias_from_collection("S2_MSI_L1C")
        )
        # collection without alias
        self.assertEqual("S1_SAR_GRD", self.dag.get_alias_from_collection("S1_SAR_GRD"))
        # not existing collection
        with self.assertRaises(NoMatchingCollection):
            self.dag.get_alias_from_collection("JUST_A_TYPE")

    def test_get_collection_from_alias(self):
        # return product id
        self.assertEqual(
            "S2_MSI_L1C", self.dag.get_collection_from_alias("S2_MSI_ALIAS")
        )
        # collection without alias
        self.assertEqual("S1_SAR_GRD", self.dag.get_collection_from_alias("S1_SAR_GRD"))
        # not existing collection
        with self.assertRaises(NoMatchingCollection):
            self.dag.get_collection_from_alias("JUST_A_TYPE")


class TestCoreStrictMode(TestCoreBase):
    def setUp(self):
        super().setUp()
        # Ensure a clean environment for each test
        self.mock_os_environ = mock.patch.dict(os.environ, {}, clear=True)
        self.mock_os_environ.start()

        # This file removes TEST_PRODUCT_2 from the main config, in order to test strict and permissive behavior
        os.environ["EODAG_COLLECTIONS_CFG_FILE"] = os.path.join(
            TEST_RESOURCES_PATH, "file_collections_modes.yml"
        )
        os.environ["EODAG_PROVIDERS_CFG_FILE"] = os.path.join(
            TEST_RESOURCES_PROVIDERS_PATH, "file_providers_override.yml"
        )

    def tearDown(self):
        self.mock_os_environ.stop()
        super().tearDown()

    def test_list_collections_strict_mode(self):
        """list_collections must only return collections from the main config in strict mode"""
        try:
            os.environ["EODAG_STRICT_COLLECTIONS"] = "true"
            with pytest.warns(
                DeprecationWarning, match=r".*EODAG_PROVIDERS_CFG_FILE.*"
            ):
                dag = EODataAccessGateway()

            # In strict mode, TEST_PRODUCT_2 should not be listed
            self.assertNotIn("TEST_PRODUCT_2", dag.list_collections().ids)

            # The provider's config should also have been disable
            foo_provider_config = dag.db.get_fb_config(
                "foo_provider", collections={"TEST_PRODUCT_1", "TEST_PRODUCT_2"}
            )
            self.assertNotIn("TEST_PRODUCT_2", foo_provider_config["products"])
            # Known collection should still be present
            self.assertIn("TEST_PRODUCT_1", foo_provider_config["products"])

        finally:
            os.environ.pop("EODAG_STRICT_COLLECTIONS", None)

    def test_list_collections_permissive_mode(self):
        """list_collections must include provider-only collections in permissive mode"""
        if "EODAG_STRICT_COLLECTIONS" in os.environ:
            del os.environ["EODAG_STRICT_COLLECTIONS"]

        with pytest.warns(DeprecationWarning, match=r".*EODAG_PROVIDERS_CFG_FILE.*"):
            dag = EODataAccessGateway()

        # In permissive mode, TEST_PRODUCT_2 should be listed
        self.assertIn("TEST_PRODUCT_2", dag.list_collections().ids)

        # The provider's config should still have TEST_PRODUCT_2
        foo_provider_config = dag.db.get_fb_config(
            "foo_provider", collections={"TEST_PRODUCT_2"}
        )
        self.assertIn("TEST_PRODUCT_2", foo_provider_config["products"])
