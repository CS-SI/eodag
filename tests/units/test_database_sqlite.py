# -*- coding: utf-8 -*-
# Copyright 2026, CS GROUP - France, https://www.csgroup.eu/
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
"""SQLite database layer tests."""

from __future__ import annotations

import os
import sqlite3
import unittest
from contextlib import closing
from typing import Any
from unittest import mock

import orjson
import pytest
import shapely.geometry

from eodag.api.collection import Collection, CollectionsDict
from eodag.config import ProviderConfig
from eodag.databases.sqlite import (
    SQLiteDatabase,
    _adapt_collection,
    _adapt_dict,
    _convert_collection,
    _convert_dict,
    _make_spatial_func,
    _st_makeenvelope,
    _strip_accents,
    create_collections_federation_backends_table,
    create_collections_table,
    create_federation_backends_table,
    register_custom_functions,
)
from eodag.databases.sqlite_cql2 import compile_node, cql2_json_to_sql
from eodag.databases.sqlite_fts import stac_q_to_fts5


def _norm(sql: str) -> str:
    """Collapse whitespace for SQL comparison."""
    return " ".join(sql.split())


# ---------------------------------------------------------------------------
# Fixture - one unified set of collections
#
#   ONE   - full properties, open-ended temporal, tags=earth+observation
#   TWO   - full properties, closed temporal,     tags=ml+observation
#   THREE - full properties, closed temporal,     tags=earth, accented desc
#   FOUR  - no license / tags / count / score,    open-ended temporal
# ---------------------------------------------------------------------------

COLLECTIONS: list[dict[str, Any]] = [
    {
        "type": "Collection",
        "id": "ONE",
        "_id": "ONE",
        "title": "Optical satellite one",
        "extent": {
            "spatial": {"bbox": [[0.0, 0.0, 10.0, 10.0]]},
            "temporal": {"interval": [["2020-01-01T00:00:00Z", None]]},
        },
        "license": "proprietary",
        "description": "sample one",
        "keywords": ["optical", "satellite"],
        "tags": ["earth", "observation"],
        "count": 10,
        "score": 3.5,
    },
    {
        "type": "Collection",
        "id": "TWO",
        "_id": "TWO",
        "title": "Radar satellite two",
        "extent": {
            "spatial": {"bbox": [[20.0, 20.0, 30.0, 30.0]]},
            "temporal": {
                "interval": [["2021-01-01T00:00:00Z", "2021-12-31T23:59:59Z"]]
            },
        },
        "license": "MIT",
        "description": "sample two",
        "keywords": ["radar", "satellite"],
        "tags": ["ml", "observation"],
        "count": 5,
        "score": 2.0,
    },
    {
        "type": "Collection",
        "id": "THREE",
        "_id": "THREE",
        "title": "Climate reanalysis three",
        "extent": {
            "spatial": {"bbox": [[40.0, 40.0, 50.0, 50.0]]},
            "temporal": {
                "interval": [["2022-01-01T00:00:00Z", "2022-12-31T23:59:59Z"]]
            },
        },
        "license": "CC-BY-4.0",
        "description": "Région de Chișinău",
        "keywords": ["climate", "reanalysis"],
        "tags": ["earth"],
        "count": 3,
        "score": 9.0,
    },
    {
        "type": "Collection",
        "id": "FOUR",
        "_id": "FOUR",
        "title": "Radar generation four",
        "extent": {
            "spatial": {"bbox": [[60.0, 60.0, 70.0, 70.0]]},
            "temporal": {"interval": [["2023-01-01T00:00:00Z", None]]},
        },
        "description": "no license field",
        "keywords": ["radar", "satellite"],
    },
]

ALL_IDS = {c["id"] for c in COLLECTIONS}


# ---------------------------------------------------------------------------
# CQL2 JSON builders (reduce repetition in test cases)
# ---------------------------------------------------------------------------


def _cmp(op: str, prop: str, val):
    """Property-literal comparison."""
    return {"op": op, "args": [{"property": prop}, val]}


def _casei_cmp(op: str, prop: str, val: str):
    """Case-insensitive comparison using casei()."""
    return {
        "op": op,
        "args": [
            {"op": "casei", "args": [{"property": prop}]},
            {"op": "casei", "args": [val]},
        ],
    }


def _accenti_cmp(op: str, prop: str, val: str):
    """Accent-insensitive comparison using accenti()."""
    return {
        "op": op,
        "args": [
            {"op": "accenti", "args": [{"property": prop}]},
            {"op": "accenti", "args": [val]},
        ],
    }


def _spatial(op: str, geom):
    """Spatial predicate: op(geometry, geom_literal)."""
    return {"op": op, "args": [{"property": "geometry"}, geom]}


def _prop_prop(op: str, left: str, right: str):
    """Property-property comparison."""
    return {"op": op, "args": [{"property": left}, {"property": right}]}


def _temporal(op: str, prop: str, val):
    """Temporal predicate.  *val* is a timestamp string or an interval dict."""
    if isinstance(val, str):
        literal = {"timestamp": val}
    elif isinstance(val, (list, tuple)):
        literal = {"interval": list(val)}
    else:
        literal = val
    return {"op": op, "args": [{"property": prop}, literal]}


def _array_op(op: str, prop: str, values: list):
    return {"op": op, "args": [{"property": prop}, values]}


def _arith(arith_op: str, prop: str, operand, cmp_op: str, value):
    """Arithmetic expression inside a comparison: (prop arith_op operand) cmp_op value."""
    return {
        "op": cmp_op,
        "args": [
            {"op": arith_op, "args": [{"property": prop}, operand]},
            value,
        ],
    }


def _make_coll_fb(provider: str, collection_id: str) -> tuple[str, str, dict]:
    """Create a (collection_id, fb_name, plugins_config) tuple for the
    private :meth:`SQLiteDatabase._upsert_collections_federation_backends`.
    """
    return (collection_id, provider, {"search": {"type": "StacSearch"}})


def _register_fb_and_collections(
    db: SQLiteDatabase, coll_fb_tuples: list[tuple[str, str, dict]]
) -> None:
    """Register federation backends + their per-collection configs and
    refresh the denormalized columns. Mirrors what :meth:`SQLiteDatabase.upsert_fb_configs`
    does internally, but works directly from the lightweight test tuples.
    """
    fb_names = sorted({fb_name for _, fb_name, _ in coll_fb_tuples})
    if not fb_names:
        return
    fb_configs: list[
        tuple[str, dict[str, dict[str, Any]], int, dict[str, Any], bool]
    ] = [(name, {"search": {"type": "StacSearch"}}, 0, {}, True) for name in fb_names]
    with db._con:
        db._upsert_federation_backends(fb_configs)
        db._upsert_collections_federation_backends(coll_fb_tuples)
        db._refresh_collections_denorm(fb_names)


class TestCQL2JsonToSql(unittest.TestCase):
    """Comprehensive CQL2 JSON → SQLite conformance tests.

    CQL2 tests are organized by conformance class as defined in OGC 21-065r2
    Annex A.

    * https://docs.ogc.org/is/21-065r2/21-065r2.html

    A single in-memory database is created once for the entire class,
    loaded with :data:`COLLECTIONS`.
    """

    conn: sqlite3.Connection

    @classmethod
    def setUpClass(cls) -> None:
        # Use a fresh in-memory SQLite DB (faster and isolated between tests)
        cls.conn = sqlite3.connect(":memory:")

        # Register custom functions and create the collections table
        register_custom_functions(cls.conn)
        create_collections_table(cls.conn)
        cls.conn.executemany(
            """
            INSERT INTO collections (content) VALUES (jsonb(?))
            ON CONFLICT(id) DO UPDATE SET content = excluded.content;
            """,
            [(orjson.dumps(c),) for c in COLLECTIONS],
        )
        cls.conn.commit()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.conn.close()

    # -- helpers ----------------------------------------------------------

    def assert_filter(
        self,
        cql2_json: dict[str, Any],
        expected_ids: list[str],
        expected_where: str | None = None,
    ) -> str:
        """Assert the WHERE clause and query results."""
        where_sql, params = cql2_json_to_sql(cql2_json)

        if expected_where is not None:
            rendered_parts = where_sql.split("?")
            self.assertEqual(len(rendered_parts) - 1, len(params))
            rendered = rendered_parts[0]
            for part, param in zip(rendered_parts[1:], params, strict=True):
                if isinstance(param, str):
                    rendered_param = "'" + param.replace("'", "''") + "'"
                elif param is None:
                    rendered_param = "NULL"
                elif param is True:
                    rendered_param = "1"
                elif param is False:
                    rendered_param = "0"
                else:
                    rendered_param = str(param)
                rendered += rendered_param + part
            self.assertEqual(
                _norm(rendered.replace("(", "").replace(")", "")),
                _norm(expected_where.replace("(", "").replace(")", "")),
            )

        rows = self.conn.execute(
            f"SELECT id FROM collections WHERE {where_sql} ORDER BY id",
            params,
        ).fetchall()
        self.assertSetEqual({r[0] for r in rows}, set(expected_ids))

        return where_sql

    # -- A.1 - Basic CQL2 (comparison, isNull, and/or/not) ---------------

    def test_a1_basic_comparison(self):
        """A.1 - All six comparison operators with property-literal."""
        cases = [
            ("eq", "=", "id", "ONE", ["ONE"], "id = 'ONE'"),
            ("neq", "<>", "id", "ONE", ["FOUR", "THREE", "TWO"], "id <> 'ONE'"),
            (
                "gte",
                ">=",
                "datetime",
                "2021-01-01T00:00:00Z",
                ["FOUR", "THREE", "TWO"],
                "datetime >= '2021-01-01T00:00:00Z'",
            ),
            (
                "lte",
                "<=",
                "datetime",
                "2021-01-01T00:00:00Z",
                ["ONE", "TWO"],
                "datetime <= '2021-01-01T00:00:00Z'",
            ),
            (
                "gt",
                ">",
                "datetime",
                "2021-01-01T00:00:00Z",
                ["FOUR", "THREE"],
                "datetime > '2021-01-01T00:00:00Z'",
            ),
            (
                "lt",
                "<",
                "datetime",
                "2021-01-01T00:00:00Z",
                ["ONE"],
                "datetime < '2021-01-01T00:00:00Z'",
            ),
        ]
        for name, op, prop, val, ids, where in cases:
            with self.subTest(name):
                self.assert_filter(_cmp(op, prop, val), ids, where)

    def test_a1_basic_is_null(self):
        """A.1 - isNull on a JSON property that may be absent."""
        self.assert_filter(
            {"op": "isNull", "args": [{"property": "license"}]},
            ["FOUR"],
            "json_extract(content, '$.\"license\"') IS NULL",
        )

    def test_compiler_binds_literals_and_matches_exact_unknown_property_keys(self):
        """Literals and arbitrary JSON property names are bound, not interpolated."""
        property_name = "a:b"
        literal = "x' OR 1 = 1 --"
        sql, params = cql2_json_to_sql(_cmp("=", property_name, literal))

        self.assertIn("(json_extract(content, ?)", sql)
        self.assertNotIn(property_name, sql)
        self.assertNotIn(literal, sql)
        self.assertEqual(params, [f'$."{property_name}"', literal])

        con = sqlite3.connect(":memory:")
        try:
            con.execute("CREATE TABLE collections (content TEXT)")
            con.execute(
                "INSERT INTO collections VALUES (?)",
                (orjson.dumps({property_name: literal, "a": {"b": literal}}).decode(),),
            )
            matching = con.execute(
                f"SELECT 1 FROM collections WHERE {sql}",
                params,
            ).fetchall()
            self.assertEqual(matching, [(1,)])
        finally:
            con.close()

    def test_compiler_rejects_invalid_property_names(self):
        """Property nodes must have a nonempty name without NUL characters."""
        for property_name in ("", "bad\x00name"):
            with self.subTest(property_name=property_name):
                with self.assertRaises(ValueError):
                    compile_node({"property": property_name})

    def test_a1_basic_logical(self):
        """A.1 - and, or, not."""
        cases = [
            (
                "and",
                {
                    "op": "and",
                    "args": [
                        _cmp("=", "id", "ONE"),
                        _cmp(">=", "datetime", "2020-01-01T00:00:00Z"),
                    ],
                },
                ["ONE"],
                "id = 'ONE' AND datetime >= '2020-01-01T00:00:00Z'",
            ),
            (
                "or",
                {
                    "op": "or",
                    "args": [
                        _cmp("=", "id", "ONE"),
                        _cmp("=", "id", "TWO"),
                    ],
                },
                ["ONE", "TWO"],
                "id = 'ONE' OR id = 'TWO'",
            ),
            (
                "not",
                {"op": "not", "args": [_cmp("=", "id", "ONE")]},
                ["FOUR", "THREE", "TWO"],
                "NOT id = 'ONE'",
            ),
        ]
        for name, cql2_json, ids, where in cases:
            with self.subTest(name):
                self.assert_filter(cql2_json, ids, where)

    # -- A.2 - Advanced Comparison (like, between, in) --------------------

    def test_a2_advanced_comparison(self):
        """A.2 - like, between, in operators."""
        cases = [
            (
                "like",
                {"op": "like", "args": [{"property": "id"}, "T%"]},
                ["THREE", "TWO"],
                "id LIKE 'T%' ESCAPE '\\'",
            ),
            (
                "between",
                {
                    "op": "between",
                    "args": [
                        {"property": "datetime"},
                        "2021-01-01T00:00:00Z",
                        "2022-12-31T23:59:59Z",
                    ],
                },
                ["THREE", "TWO"],
                "datetime BETWEEN '2021-01-01T00:00:00Z' AND '2022-12-31T23:59:59Z'",
            ),
            (
                "in",
                {"op": "in", "args": [{"property": "id"}, ["ONE", "TWO"]]},
                ["ONE", "TWO"],
                "id IN ('ONE', 'TWO')",
            ),
        ]
        for name, cql2_json, ids, where in cases:
            with self.subTest(name):
                self.assert_filter(cql2_json, ids, where)

    # -- A.5 - Case-insensitive Comparison (casei) ------------------------

    def test_a5_case_insensitive(self):
        """A.5 - casei() wrapping property and/or literal operands."""
        cases = [
            (
                "eq_lower",
                _casei_cmp("=", "id", "one"),
                ["ONE"],
                "lower(id) = lower('one')",
            ),
            (
                "eq_upper",
                _casei_cmp("=", "id", "ONE"),
                ["ONE"],
                "lower(id) = lower('ONE')",
            ),
            (
                "eq_mixed",
                _casei_cmp("=", "id", "One"),
                ["ONE"],
                "lower(id) = lower('One')",
            ),
            (
                "like_lower",
                _casei_cmp("like", "id", "t%"),
                ["THREE", "TWO"],
                "lower(id) LIKE lower('t%') ESCAPE '\\'",
            ),
            (
                "like_upper",
                _casei_cmp("like", "id", "T%"),
                ["THREE", "TWO"],
                "lower(id) LIKE lower('T%') ESCAPE '\\'",
            ),
        ]
        for name, cql2_json, ids, where in cases:
            with self.subTest(name):
                self.assert_filter(cql2_json, ids, where)

    # -- A.6 - Accent-insensitive Comparison (accenti) --------------------

    def test_a6_accent_insensitive(self):
        """A.6 - accenti() wrapping property and/or literal operands."""
        cases = [
            (
                "eq_no_accents",
                _accenti_cmp("=", "description", "Region de Chisinau"),
                ["THREE"],
                "strip_accents((json_extract(content, '$.\"description\")')"
                " = strip_accents('Region de Chisinau')",
            ),
            (
                "eq_with_accents",
                _accenti_cmp("=", "description", "Région de Chișinău"),
                ["THREE"],
                "strip_accents((json_extract(content, '$.\"description\")')"
                " = strip_accents('Région de Chișinău')",
            ),
            (
                "like_no_accents",
                _accenti_cmp("like", "description", "Region%"),
                ["THREE"],
                "strip_accents((json_extract(content, '$.\"description\")')"
                " LIKE strip_accents('Region%')",
            ),
            (
                "like_with_accents",
                _accenti_cmp("like", "description", "Région%"),
                ["THREE"],
                "strip_accents((json_extract(content, '$.\"description\")')"
                " LIKE strip_accents('Région%')",
            ),
        ]
        for name, cql2_json, ids, where in cases:
            with self.subTest(name):
                self.assert_filter(cql2_json, ids, where)

    # -- A.7 - Basic Spatial (s_intersects with point & bbox) -------------

    def test_a7_basic_spatial(self):
        """A.7 - s_intersects with Point and bbox literals."""
        cases = [
            (
                "point",
                _spatial("s_intersects", {"type": "Point", "coordinates": [5.0, 5.0]}),
                ["ONE"],
            ),
            (
                "bbox",
                _spatial("s_intersects", {"bbox": [5.0, 5.0, 25.0, 25.0]}),
                ["ONE", "TWO"],
            ),
        ]
        for name, cql2_json, ids in cases:
            with self.subTest(name):
                self.assert_filter(cql2_json, ids)

    # -- A.8/A.9 - Spatial Functions (full predicate set) -----------------

    def test_a8_a9_spatial_functions(self):
        """A.8/A.9 - Full spatial predicate set with arbitrary geometry types."""
        # fmt: off
        cases = [
            ("s_intersects",
             _spatial("s_intersects", {
                 "type": "Polygon",
                 "coordinates": [[[5, 5], [15, 5], [15, 15], [5, 15], [5, 5]]],
             }),
             ["ONE"]),

            ("s_equals",
             _spatial("s_equals", {
                 "type": "Polygon",
                 "coordinates": [[[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]],
             }),
             ["ONE"]),

            ("s_disjoint",
             _spatial("s_disjoint", {
                 "type": "Polygon",
                 "coordinates": [[[100, 100], [110, 100], [110, 110],
                                  [100, 110], [100, 100]]],
             }),
             ALL_IDS),

            ("s_within",
             _spatial("s_within", {
                 "type": "Polygon",
                 "coordinates": [[[-10, -10], [80, -10], [80, 80],
                                  [-10, 80], [-10, -10]]],
             }),
             ALL_IDS),

            ("s_contains",
             _spatial("s_contains", {
                 "type": "Point", "coordinates": [5.0, 5.0],
             }),
             ["ONE"]),

            ("s_overlaps",
             _spatial("s_overlaps", {
                 "type": "Polygon",
                 "coordinates": [[[5, 5], [25, 5], [25, 25], [5, 25], [5, 5]]],
             }),
             ["ONE", "TWO"]),

            ("s_touches",
             _spatial("s_touches", {
                 "type": "Polygon",
                 "coordinates": [[[10, 0], [20, 0], [20, 10], [10, 10], [10, 0]]],
             }),
             ["ONE"]),

            ("s_crosses",
             _spatial("s_crosses", {
                 "type": "LineString",
                 "coordinates": [[5.0, -5.0], [5.0, 15.0]],
             }),
             ["ONE"]),
        ]
        # fmt: on
        for name, cql2_json, ids in cases:
            with self.subTest(name):
                self.assert_filter(cql2_json, ids)

    # -- A.10 - Property-Property Comparisons -----------------------------

    def test_a10_property_property(self):
        """A.10 - Both sides of a comparison may be property references."""
        cases = [
            (
                "eq",
                _prop_prop("=", "datetime", "end_datetime"),
                [],
                "datetime = end_datetime",
            ),
            (
                "neq",
                _prop_prop("<>", "datetime", "end_datetime"),
                ALL_IDS,
                "datetime <> end_datetime",
            ),
            (
                "lt",
                _prop_prop("<", "datetime", "end_datetime"),
                ALL_IDS,
                "datetime < end_datetime",
            ),
            (
                "vs_json",
                _prop_prop("<>", "id", "license"),
                ["ONE", "THREE", "TWO"],
                "id <> json_extract(content, '$.\"license\"')",
            ),
        ]
        for name, cql2_json, ids, where in cases:
            with self.subTest(name):
                self.assert_filter(cql2_json, ids, where)

    # -- A.11 - Temporal Functions ----------------------------------------

    # In this SQLite schema, `datetime` and `end_datetime` are separate
    # timestamp-valued properties generated from the start and end of the STAC
    # temporal extent, respectively. Thus `datetime` denotes an instant here;
    # use INTERVAL(datetime, end_datetime) when a CQL2 interval is intended.
    # This test and the next one cover the five operators that accept instant operands; the
    # other ten temporal operators require intervals and are tested below.
    def test_a11_temporal_timestamp(self):
        """A.11 - Operators that accept instant operands (instant vs instant)."""
        ts = "2021-01-01T00:00:00Z"
        cases = [
            ("t_after", ["FOUR", "THREE"]),
            ("t_before", ["ONE"]),
            ("t_equals", ["TWO"]),
            ("t_intersects", ["TWO"]),
            ("t_disjoint", ["FOUR", "ONE", "THREE"]),
        ]
        for op, ids in cases:
            with self.subTest(op=op):
                self.assert_filter(_temporal(op, "datetime", ts), ids)

    def test_a11_temporal_instant_vs_interval(self):
        """The five mixed-operand operators compare a timestamp to an interval."""
        iv = ["2020-06-01T00:00:00Z", "2021-06-01T00:00:00Z"]
        # In this SQLite schema, datetime is the collection extent's start
        # timestamp: a single instant, not the entire interval. The interval
        # test combines it with end_datetime, the extent's end timestamp.
        # CQL2 1.0 section 7.8.2 allows mixed instant/interval operands only
        # for these five operators. The other temporal operators require two
        # intervals and are exercised in test_a11_temporal_interval.
        # https://docs.ogc.org/is/21-065r2/21-065r2.html#_temporal_functions
        cases = [
            ("t_after", ["FOUR", "THREE"]),
            ("t_before", ["ONE"]),
            ("t_disjoint", ["FOUR", "ONE", "THREE"]),
            ("t_equals", []),
            ("t_intersects", ["TWO"]),
        ]
        for op, ids in cases:
            with self.subTest(op=op):
                self.assert_filter(_temporal(op, "datetime", iv), ids)

    def test_a11_temporal_interval(self):
        """A.11 - All 15 temporal operators applied to intervals."""
        iv = ["2020-06-01T00:00:00Z", "2021-06-01T00:00:00Z"]
        query_interval = {"interval": iv}
        collection_interval = {
            "interval": [
                {"property": "datetime"},
                {"property": "end_datetime"},
            ]
        }
        # fmt: off
        # By default the query interval is first; reverse=True swaps the operands.
        # The query interval overlaps TWO, while TWO is overlapped by the query
        # interval. With the same operand order, the opposite relation is false.
        cases = [
            ("t_after", False, []),
            ("t_before", False, ["FOUR", "THREE"]),
            ("t_contains", False, []),
            ("t_disjoint", False, ["FOUR", "THREE"]),
            ("t_during", False, ["ONE"]),
            ("t_equals", False, []),
            ("t_finishedby", False, []),
            ("t_finishes", False, []),
            ("t_intersects", False, ["ONE", "TWO"]),
            ("t_meets", False, []),
            ("t_metby", False, []),
            ("t_overlappedby", False, []),
            ("t_overlappedby", True, ["TWO"]),
            ("t_overlaps", False, ["TWO"]),
            ("t_overlaps", True, []),
            ("t_startedby", False, []),
            ("t_starts", False, []),
        ]

        # fmt: on
        for op, reverse, ids in cases:
            with self.subTest(op=op, reverse=reverse):
                operands = (
                    [collection_interval, query_interval]
                    if reverse
                    else [query_interval, collection_interval]
                )
                self.assert_filter({"op": op, "args": operands}, ids)

    # -- A.12 - Array Functions -------------------------------------------

    def test_a12_array_functions(self):
        """A.12 - a_contains, a_containedby, a_equals, a_overlaps."""
        cases = [
            (
                "a_contains_both",
                _array_op("a_contains", "tags", ["earth", "observation"]),
                ["ONE"],
            ),
            (
                "a_contains_single",
                _array_op("a_contains", "tags", ["observation"]),
                ["ONE", "TWO"],
            ),
            (
                "a_containedby",
                _array_op("a_containedby", "tags", ["earth", "observation", "ml"]),
                ["ONE", "THREE", "TWO"],
            ),
            ("a_equals", _array_op("a_equals", "tags", ["earth"]), ["THREE"]),
            (
                "a_equals_two",
                _array_op("a_equals", "tags", ["earth", "observation"]),
                ["ONE"],
            ),
            ("a_overlaps_ml", _array_op("a_overlaps", "tags", ["ml"]), ["TWO"]),
            (
                "a_overlaps_earth",
                _array_op("a_overlaps", "tags", ["earth", "ml"]),
                ["ONE", "THREE", "TWO"],
            ),
        ]
        for name, cql2_json, ids in cases:
            with self.subTest(name):
                self.assert_filter(cql2_json, ids)

    # -- A.13 - Arithmetic ------------------------------------------------

    def test_a13_arithmetic(self):
        """A.13 - Arithmetic operators: +, -, *, /, %, ^, div."""
        cases = [
            ("+", _arith("+", "count", 1, "=", 6), ["TWO"]),
            ("-", _arith("-", "count", 2, "=", 3), ["TWO"]),
            ("*", _arith("*", "count", 2, ">", 15), ["ONE"]),
            ("/", _arith("/", "count", 2, "<", 3), ["THREE", "TWO"]),
            ("%", _arith("%", "count", 3, "=", 1), ["ONE"]),
            ("^", _arith("^", "score", 2, "=", 4), ["TWO"]),
            ("div", _arith("div", "count", 3, "=", 3), ["ONE"]),
        ]
        for name, cql2_json, ids in cases:
            with self.subTest(name):
                self.assert_filter(cql2_json, ids)

    # -- Unsupported conformance classes ----------------------------------

    def test_unsupported_operators(self):
        """Operators from unsupported classes must raise NotImplementedError."""
        with self.assertRaises(NotImplementedError) as ctx:
            cql2_json_to_sql(
                {
                    "op": "=",
                    "args": [{"op": "upper", "args": [{"property": "id"}]}, "X"],
                }
            )
        self.assertIn("Unsupported CQL2 operators", str(ctx.exception))


@pytest.mark.parametrize(
    "op,reverse", [("t_overlaps", False), ("t_overlappedby", True)]
)
@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason=(
        "Interval-valued properties are not translated to their bounds; "
        "see https://github.com/developmentseed/cql2-rs/issues/261"
    ),
)
def test_cql2_temporal_interval_valued_property(op, reverse):
    """A bare CQL2 property can represent an interval, not just an instant."""
    # Model the property as a CQL2 JSON interval; unlike the generated scalar
    # `datetime` column, both interval bounds belong to this single property.
    # This tests the EODAG/cql2 integration, not cql2-rs in isolation: SQLite
    # also needs to extract the bounds from this chosen JSON representation.
    content = {
        "validity": {"interval": ["2021-01-01T00:00:00Z", "2021-12-31T23:59:59Z"]}
    }
    query_interval = {"interval": ["2020-06-01T00:00:00Z", "2021-06-01T00:00:00Z"]}
    property_interval = {"property": "validity"}
    operands = (
        [property_interval, query_interval]
        if reverse
        else [query_interval, property_interval]
    )
    where_sql = cql2_json_to_sql({"op": op, "args": operands})

    with closing(sqlite3.connect(":memory:")) as con:
        # A bound JSON document stands in for one row's interval property.
        result = con.execute(
            f"SELECT {where_sql} FROM (SELECT ? AS content)",
            (orjson.dumps(content).decode(),),
        ).fetchone()

    assert result == (1,)


# ===========================================================================
# STAC ``q`` → FTS5 expression tests
# ===========================================================================

# ---------------------------------------------------------------------------
# FTS fixtures - real STAC collections inserted via create_collections_table
# triggers, exercising the actual title/description/keywords extraction.
# ---------------------------------------------------------------------------

FTS_COLLECTIONS = [
    {
        "type": "Collection",
        "id": "S2_L2A",
        "title": "Sentinel-2 Level-2A",
        "description": "Surface reflectance imagery over Europe",
        "keywords": ["optical", "satellite", "copernicus"],
        "extent": {
            "spatial": {"bbox": [[0, 0, 1, 1]]},
            "temporal": {"interval": [["2020-01-01T00:00:00Z", None]]},
        },
    },
    {
        "type": "Collection",
        "id": "S1_GRD",
        "title": "Sentinel-1 GRD",
        "description": "Ground range detected SAR imagery",
        "keywords": ["radar", "satellite", "copernicus"],
        "extent": {
            "spatial": {"bbox": [[0, 0, 1, 1]]},
            "temporal": {"interval": [["2020-01-01T00:00:00Z", None]]},
        },
    },
    {
        "type": "Collection",
        "id": "L8_C2",
        "title": "Landsat 8 Collection 2",
        "description": "Multispectral imagery from Landsat program",
        "keywords": ["optical", "satellite", "landsat"],
        "extent": {
            "spatial": {"bbox": [[0, 0, 1, 1]]},
            "temporal": {"interval": [["2020-01-01T00:00:00Z", None]]},
        },
    },
    {
        "type": "Collection",
        "id": "ERA5",
        "title": "ERA5 Reanalysis",
        "description": "Global climate reanalysis dataset",
        "keywords": ["climate", "reanalysis", "temperature"],
        "extent": {
            "spatial": {"bbox": [[0, 0, 1, 1]]},
            "temporal": {"interval": [["2020-01-01T00:00:00Z", None]]},
        },
    },
    {
        "type": "Collection",
        "id": "MODIS",
        "title": "MODIS Terra",
        "description": "Moderate resolution imaging from Terra satellite",
        "keywords": ["optical", "moderate", "resolution"],
        "extent": {
            "spatial": {"bbox": [[0, 0, 1, 1]]},
            "temporal": {"interval": [["2020-01-01T00:00:00Z", None]]},
        },
    },
]

FTS_ACCENT_COLLECTIONS = [
    {
        "type": "Collection",
        "id": "DONNEES",
        "title": "Données satellitaires",
        "description": "Résolution élevée",
        "keywords": ["données", "satellite"],
        "extent": {
            "spatial": {"bbox": [[0, 0, 1, 1]]},
            "temporal": {"interval": [["2020-01-01T00:00:00Z", None]]},
        },
    },
    {
        "type": "Collection",
        "id": "SATDATA",
        "title": "Satellite data",
        "description": "High resolution",
        "keywords": ["data", "satellite"],
        "extent": {
            "spatial": {"bbox": [[0, 0, 1, 1]]},
            "temporal": {"interval": [["2020-01-01T00:00:00Z", None]]},
        },
    },
]


def _make_fts_conn(collections: list[dict[str, Any]]) -> sqlite3.Connection:
    """Create an in-memory DB with collections table + FTS triggers, insert collections."""
    # Use a fresh in-memory SQLite DB (faster and isolated between tests)
    conn = sqlite3.connect(":memory:")
    register_custom_functions(conn)
    create_collections_table(conn)
    conn.executemany(
        "INSERT INTO collections (content) VALUES (jsonb(?))",
        [(orjson.dumps(c),) for c in collections],
    )
    conn.commit()
    return conn


class TestStacQToFts5(unittest.TestCase):
    """Comprehensive tests for :func:`stac_q_to_fts5`.

    FTS tests exercise the STAC ``q`` → FTS5 expression translation.

    * https://github.com/radiantearth/stac-api-spec/tree/main/fragments/free-text
    * https://www.sqlite.org/fts5.html

    Uses real collections inserted via ``create_collections_table`` triggers
    so the FTS index is populated exactly as in production.
    """

    conn: sqlite3.Connection

    @classmethod
    def setUpClass(cls) -> None:
        cls.conn = _make_fts_conn(FTS_COLLECTIONS)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.conn.close()

    # -- helpers ----------------------------------------------------------

    def assert_fts(
        self,
        q: str,
        expected_ids: list[str],
        expected_expr: str | None = None,
    ) -> str:
        """Assert the FTS5 expression string and its query results."""
        expr = stac_q_to_fts5(q)

        if expected_expr is not None:
            self.assertEqual(_norm(expr), _norm(expected_expr))

        rows = self.conn.execute(
            "SELECT c.id FROM collections c"
            " JOIN collections_fts cf ON cf.rowid = c.key"
            " WHERE collections_fts MATCH ? ORDER BY c.id",
            (expr,),
        ).fetchall()
        self.assertEqual(sorted(r[0] for r in rows), sorted(expected_ids))

        return expr

    # -- expression + DB result tests (parametrized) ----------------------

    def test_fts_queries(self):
        """Parametrized: expression string **and** DB results."""
        cases = [
            # -- single terms
            (
                "single: satellite",
                "satellite",
                ["L8_C2", "MODIS", "S1_GRD", "S2_L2A"],
                '"satellite"',
            ),
            ("single: climate", "climate", ["ERA5"], '"climate"'),
            ("single: optical", "optical", ["L8_C2", "MODIS", "S2_L2A"], '"optical"'),
            ("single: nonexistent", "nonexistent", [], '"nonexistent"'),
            # -- implicit OR (STAC default)
            (
                "implicit OR: 2 terms",
                "climate radar",
                ["ERA5", "S1_GRD"],
                '("climate") OR ("radar")',
            ),
            (
                "implicit OR: 3 terms",
                "climate radar landsat",
                ["ERA5", "L8_C2", "S1_GRD"],
                '(("climate") OR ("radar")) OR ("landsat")',
            ),
            # -- explicit AND
            (
                "AND",
                "optical AND satellite",
                ["L8_C2", "MODIS", "S2_L2A"],
                '("optical") AND ("satellite")',
            ),
            ("AND no match", "climate AND optical", [], '("climate") AND ("optical")'),
            # -- explicit OR
            ("OR", "climate OR radar", ["ERA5", "S1_GRD"], '("climate") OR ("radar")'),
            # -- NOT treated as bare term
            ("NOT bare", "not", [], '"not"'),
            (
                "NOT between terms",
                "satellite NOT radar",
                ["L8_C2", "MODIS", "S1_GRD", "S2_L2A"],
                '(("satellite") OR ("NOT")) OR ("radar")',
            ),
            # -- quoted phrases
            (
                "phrase match",
                '"Surface reflectance"',
                ["S2_L2A"],
                '"Surface reflectance"',
            ),
            ("phrase no match", '"reflectance surface"', [], '"reflectance surface"'),
            (
                "phrase + term",
                '"SAR imagery" climate',
                ["ERA5", "S1_GRD"],
                '("SAR imagery") OR ("climate")',
            ),
            # -- parentheses / grouping
            (
                "(OR) AND",
                "(climate OR radar) AND satellite",
                ["S1_GRD"],
                '(("climate") OR ("radar")) AND ("satellite")',
            ),
            (
                "nested parens",
                "((optical AND satellite) OR climate)",
                ["ERA5", "L8_C2", "MODIS", "S2_L2A"],
                '(("optical") AND ("satellite")) OR ("climate")',
            ),
            # -- precedence: AND > OR
            (
                "AND before OR",
                "climate OR optical AND satellite",
                ["ERA5", "L8_C2", "MODIS", "S2_L2A"],
                '("climate") OR (("optical") AND ("satellite"))',
            ),
            (
                "parens override",
                "(climate OR optical) AND satellite",
                ["L8_C2", "MODIS", "S2_L2A"],
                '(("climate") OR ("optical")) AND ("satellite")',
            ),
            # -- complex
            (
                "complex",
                "optical AND (climate OR radar)",
                [],
                '("optical") AND (("climate") OR ("radar"))',
            ),
        ]
        for name, q, ids, expected_expr in cases:
            with self.subTest(name):
                self.assert_fts(q, ids, expected_expr)

    # -- expression-only tests (no DB needed) -----------------------------

    def test_expression_only(self):
        """Parametrized: expression string only (no DB execution)."""
        cases = [
            ("4 implicit OR", "a b c d", '((("a") OR ("b")) OR ("c")) OR ("d")'),
            ("AND chain", "a AND b AND c", '(("a") AND ("b")) AND ("c")'),
            (
                "mixed ops",
                "a AND b OR c AND d",
                '(("a") AND ("b")) OR (("c") AND ("d"))',
            ),
            ("case and", "optical and satellite", '("optical") AND ("satellite")'),
            ("case Or", "optical Or satellite", '("optical") OR ("satellite")'),
            ("internal quotes", 'foo"bar', '("foo") OR ("bar")'),
        ]
        for name, q, expected_expr in cases:
            with self.subTest(name):
                self.assertEqual(_norm(stac_q_to_fts5(q)), _norm(expected_expr))

    # -- unsupported operators (+, -) -------------------------------------

    def test_unsupported_operators(self):
        """Parametrized: +/- prefix operators raise ValueError."""
        cases = [
            ("plus", "+satellite"),
            ("minus", "-satellite"),
            ("mixed signs", "+optical -landsat"),
        ]
        for name, q in cases:
            with self.subTest(name):
                with self.assertRaises(ValueError) as ctx:
                    stac_q_to_fts5(q)
                self.assertIn("Unsupported operator", str(ctx.exception))

    # -- error handling ---------------------------------------------------

    def test_errors(self):
        """Parametrized: invalid input raises ValueError."""
        cases = [
            ("unbalanced open", "(optical AND satellite", "Unbalanced parentheses"),
            ("unbalanced close", "optical) AND satellite", "Unbalanced parentheses"),
        ]
        for name, q, msg in cases:
            with self.subTest(name):
                with self.assertRaises(ValueError) as ctx:
                    stac_q_to_fts5(q)
                self.assertIn(msg, str(ctx.exception))

    # -- empty input ------------------------------------------------------

    def test_empty_input(self):
        """Parametrized: empty / whitespace input returns empty string."""
        for q in ("", "   "):
            with self.subTest(q=repr(q)):
                self.assertEqual(stac_q_to_fts5(q), "")

    # -- BM25 ranking -----------------------------------------------------

    def test_ranking(self):
        """BM25 ranking: title > description > keywords (10, 3, 1)."""
        conn = _make_fts_conn(
            [
                {
                    "type": "Collection",
                    "id": "TITLE_HIT",
                    "title": "satellite overview",
                    "description": "general description",
                    "keywords": ["misc"],
                    "extent": {
                        "spatial": {"bbox": [[0, 0, 1, 1]]},
                        "temporal": {"interval": [["2020-01-01T00:00:00Z", None]]},
                    },
                },
                {
                    "type": "Collection",
                    "id": "DESC_HIT",
                    "title": "overview",
                    "description": "satellite imagery description",
                    "keywords": ["misc"],
                    "extent": {
                        "spatial": {"bbox": [[0, 0, 1, 1]]},
                        "temporal": {"interval": [["2020-01-01T00:00:00Z", None]]},
                    },
                },
                {
                    "type": "Collection",
                    "id": "KW_HIT",
                    "title": "overview",
                    "description": "general description",
                    "keywords": ["satellite", "misc"],
                    "extent": {
                        "spatial": {"bbox": [[0, 0, 1, 1]]},
                        "temporal": {"interval": [["2020-01-01T00:00:00Z", None]]},
                    },
                },
            ]
        )
        fts = stac_q_to_fts5("satellite")
        rows = conn.execute(
            "SELECT c.id FROM collections c"
            " JOIN collections_fts cf ON cf.rowid = c.key"
            " WHERE collections_fts MATCH ?"
            " ORDER BY bm25(collections_fts, 10.0, 3.0, 1.0) ASC",
            (fts,),
        ).fetchall()
        # title hit first, then description, then keywords
        self.assertListEqual([r[0] for r in rows], ["TITLE_HIT", "DESC_HIT", "KW_HIT"])
        conn.close()

    # -- diacritics / accent handling -------------------------------------

    def test_diacritics(self):
        """Parametrized: remove_diacritics=2 matches accented/unaccented."""
        conn = _make_fts_conn(FTS_ACCENT_COLLECTIONS)
        cases = [
            ("unaccented→accented", "donnees", ["DONNEES"]),
            ("accented→accented", "données", ["DONNEES"]),
            ("accented→unaccented", "résolution", ["DONNEES", "SATDATA"]),
        ]
        for name, q, ids in cases:
            with self.subTest(name):
                fts = stac_q_to_fts5(q)
                rows = conn.execute(
                    "SELECT c.id FROM collections c"
                    " JOIN collections_fts cf ON cf.rowid = c.key"
                    " WHERE collections_fts MATCH ?",
                    (fts,),
                ).fetchall()
                self.assertEqual(sorted(r[0] for r in rows), sorted(ids))
        conn.close()


# ===========================================================================
# collections_search integration tests
# ===========================================================================


class TestCollectionsSearch(unittest.TestCase):
    """Integration tests for :meth:`SQLiteDatabase.collections_search`.

    Uses the shared :data:`COLLECTIONS` fixture.  Exercises sortby, geometry,
    datetime, limit, q, cql2, and their combinations.
    """

    db: SQLiteDatabase

    @classmethod
    def setUpClass(cls) -> None:
        # Use a fresh in-memory SQLite DB (faster and isolated between tests)
        cls.db = SQLiteDatabase(":memory:")
        cls.db._con.executemany(
            "INSERT INTO collections (content) VALUES (jsonb(?))",
            [(orjson.dumps(c),) for c in COLLECTIONS],
        )
        cls.db._con.commit()

        # Federation backends:
        #   ONE   -> ["backend_a", "backend_b"]
        #   TWO   -> ["backend_b"]
        #   THREE -> (none)
        #   FOUR  -> (none)
        _register_fb_and_collections(
            cls.db,
            [
                _make_coll_fb("backend_a", "ONE"),
                _make_coll_fb("backend_b", "ONE"),
                _make_coll_fb("backend_b", "TWO"),
            ],
        )

    def _ids(self, result: tuple[list[dict[str, Any]], int]) -> list[str]:
        """Extract ordered list of ids from collections_search result."""
        return [c["id"] for c in result[0]]

    def _matched(self, result: tuple[list[dict[str, Any]], int]) -> int:
        return result[1]

    def test_no_params(self):
        """Default (with_fbs_only=True) returns only collections that have at least one
        federation backend, ordered by id ASC.  with_fbs_only=False returns everything.
        """
        # Fixture: ONE & TWO have backends; THREE & FOUR do not.
        result = self.db.collections_search()
        self.assertListEqual(self._ids(result), ["ONE", "TWO"])
        self.assertEqual(self._matched(result), 2)

        result_all = self.db.collections_search(with_fbs_only=False)
        # Ordering: priority DESC (ONE/TWO have priority=0 from their backends;
        # THREE/FOUR have priority=NULL → sorted last), then id ASC within each tier.
        self.assertListEqual(self._ids(result_all), ["ONE", "TWO", "FOUR", "THREE"])
        self.assertEqual(self._matched(result_all), 4)

    def test_returns_dicts(self):
        """collections_search returns list of dicts with 'id' keys."""
        collections, _ = self.db.collections_search(limit=1)
        self.assertIsInstance(collections, list)
        self.assertIsInstance(collections[0], dict)
        self.assertIn("id", collections[0])

    def test_limit(self):
        """Limit caps the page size; total matched reflects the full result set.

        with_fbs_only=True (default) - only ONE & TWO visible (matched=2).
        with_fbs_only=False           - all four collections visible (matched=4).
        """
        # each case has a name, limit, with_fbs_only, expected_page_len and expected_matched
        cases = [
            ("limit=2 with_fbs_only=True", 2, True, 2, 2),
            ("limit=1 with_fbs_only=True", 1, True, 1, 2),
            ("limit=2 with_fbs_only=False", 2, False, 2, 4),
            ("limit=1 with_fbs_only=False", 1, False, 1, 4),
        ]
        for name, limit, with_fbs_only, expected_len, expected_matched in cases:
            with self.subTest(name):
                result = self.db.collections_search(
                    limit=limit, with_fbs_only=with_fbs_only
                )
                self.assertEqual(len(result[0]), expected_len)
                self.assertEqual(self._matched(result), expected_matched)

    def test_datetime(self):
        cases = [
            ("single instant", "2021-06-01T00:00:00Z", {"ONE", "TWO"}),
            (
                "closed range",
                "2021-06-01T00:00:00Z/2022-06-01T00:00:00Z",
                {"ONE", "THREE", "TWO"},
            ),
            ("open start", "../2020-06-01T00:00:00Z", {"ONE"}),
            ("open end", "2022-06-01T00:00:00Z/..", {"FOUR", "ONE", "THREE"}),
        ]
        for name, dt, expected_ids in cases:
            with self.subTest(name):
                result = self.db.collections_search(datetime=dt, with_fbs_only=False)
                self.assertSetEqual(set(self._ids(result)), expected_ids)

    def test_geometry(self):
        cases = [
            ("point in ONE", shapely.geometry.Point(5.0, 5.0), {"ONE"}),
            (
                "box ONE+TWO",
                shapely.geometry.box(5.0, 5.0, 25.0, 25.0),
                {"ONE", "TWO"},
            ),
            ("no match", shapely.geometry.Point(100.0, 100.0), set()),
        ]
        for name, geom, expected_ids in cases:
            with self.subTest(name):
                result = self.db.collections_search(geometry=geom)
                self.assertSetEqual(set(self._ids(result)), expected_ids)

    def test_sortby(self):
        all_cases = [
            (
                "id asc all",
                [{"field": "id", "direction": "asc"}],
                ["FOUR", "ONE", "THREE", "TWO"],
            ),
            (
                "id desc all",
                [{"field": "id", "direction": "desc"}],
                ["TWO", "THREE", "ONE", "FOUR"],
            ),
            (
                "datetime asc all",
                [{"field": "datetime", "direction": "asc"}],
                ["ONE", "TWO", "THREE", "FOUR"],
            ),
            (
                "datetime desc all",
                [{"field": "datetime", "direction": "desc"}],
                ["FOUR", "THREE", "TWO", "ONE"],
            ),
            (
                "end_datetime asc all",
                [{"field": "end_datetime", "direction": "asc"}],
                [
                    "TWO",
                    "THREE",
                    "ONE",
                    "FOUR",
                ],  # ONE (priority=0) before FOUR (NULL) in tie-break
            ),
        ]
        for name, sortby, expected_ids in all_cases:
            with self.subTest(name):
                result = self.db.collections_search(sortby=sortby, with_fbs_only=False)
                self.assertListEqual(self._ids(result), expected_ids)

    def test_sortby_errors(self):
        cases = [
            (
                "invalid field",
                [{"field": "title", "direction": "asc"}],
                "Unsupported sortby field",
            ),
            (
                "invalid direction",
                [{"field": "id", "direction": "sideways"}],
                "Invalid sortby direction",
            ),
            ("missing field", [{"direction": "asc"}], "Unsupported sortby field"),
        ]
        for name, sortby, msg in cases:
            with self.subTest(name):
                with self.assertRaises(ValueError) as ctx:
                    self.db.collections_search(sortby=sortby)
                self.assertIn(msg, str(ctx.exception))

    def test_q(self):
        cases = [
            ("radar", "radar", {}, {"FOUR", "TWO"}),
            ("no match", "nonexistent", {}, set()),
            (
                "satellite + datetime",
                "satellite",
                {"datetime": "../2021-06-01T00:00:00Z"},
                {"ONE", "TWO"},
            ),
        ]
        for name, q, kwargs, expected_ids in cases:
            with self.subTest(name):
                result = self.db.collections_search(q=q, with_fbs_only=False, **kwargs)
                self.assertSetEqual(set(self._ids(result)), expected_ids)

    def test_q_sortby_overrides_bm25(self):
        """Explicit sortby overrides BM25 ranking order."""
        result = self.db.collections_search(
            q="satellite",
            sortby=[{"field": "id", "direction": "desc"}],
            with_fbs_only=False,
        )
        # satellite in keywords: ONE, TWO, FOUR → sorted id desc
        self.assertListEqual(self._ids(result), ["TWO", "ONE", "FOUR"])

    def test_cql2(self):
        cases = [
            ("json match", {"cql2_json": _cmp("=", "id", "ONE")}, ["ONE"]),
            ("text match", {"cql2_text": "id = 'TWO'"}, ["TWO"]),
            (
                "json match no backend",
                {"cql2_json": _cmp("=", "id", "THREE")},
                ["THREE"],
            ),
            ("text match no backend", {"cql2_text": "id = 'THREE'"}, ["THREE"]),
        ]
        for name, kwargs, expected_ids in cases:
            with self.subTest(name):
                result = self.db.collections_search(with_fbs_only=False, **kwargs)
                self.assertListEqual(self._ids(result), expected_ids)

    def test_cql2_text_and_json_raises(self):
        with self.assertRaisesRegex(
            ValueError, "Cannot provide both cql2_text and cql2_json"
        ):
            self.db.collections_search(
                cql2_text="id = 'ONE'",
                cql2_json=_cmp("=", "id", "ONE"),
            )

    def test_all_combined(self):
        """Geometry + datetime + CQL2 + sortby + limit."""
        result = self.db.collections_search(
            geometry=shapely.geometry.box(-10, -10, 80, 80),  # covers all
            datetime="2021-06-01T00:00:00Z/2022-06-01T00:00:00Z",
            cql2_json=_cmp("<>", "id", "THREE"),
            sortby=[{"field": "datetime", "direction": "desc"}],
            limit=10,
        )
        # Spatial: all 4.  Temporal: ONE, TWO, THREE.  CQL2: not THREE → ONE, TWO.
        # Sorted datetime desc: TWO(2021), ONE(2020)
        self.assertListEqual(self._ids(result), ["TWO", "ONE"])
        self.assertEqual(self._matched(result), 2)

    def test_federation_backends(self):
        """Filter collections by federation_backends."""
        # each case has a name, fb_filter, extra_kwargs, expected_ids and expected_matched
        cases = [
            (
                "no filter - with_fbs_only=False returns all",
                None,
                {"with_fbs_only": False},
                ALL_IDS,
                4,
            ),
            ("single backend", ["backend_a"], {}, {"ONE"}, 1),
            ("shared backend", ["backend_b"], {}, {"ONE", "TWO"}, 2),
            (
                "multiple backends (union)",
                ["backend_a", "backend_b"],
                {},
                {"ONE", "TWO"},
                2,
            ),
            ("nonexistent backend", ["backend_z"], {}, set(), 0),
            (
                "with geometry",
                ["backend_a"],
                {"geometry": shapely.geometry.box(-5, -5, 15, 15)},
                {"ONE"},
                1,
            ),
            (
                "with datetime",
                ["backend_b"],
                {"datetime": "2021-01-01T00:00:00Z/.."},
                {"ONE", "TWO"},
                2,
            ),
        ]
        for name, fb, kwargs, expected_ids, expected_matched in cases:
            with self.subTest(name):
                result = self.db.collections_search(federation_backends=fb, **kwargs)
                self.assertSetEqual(set(self._ids(result)), expected_ids)
                self.assertEqual(self._matched(result), expected_matched)

    def test_ids_filter_keeps_with_fbs_only_constraint(self):
        """Ids filtering must not bypass the default federation backend constraint."""
        result_all = self.db.collections_search(
            ids=["ONE", "THREE"], with_fbs_only=False
        )
        self.assertSetEqual({c["id"] for c in result_all[0]}, {"ONE", "THREE"})
        self.assertEqual(result_all[1], 2)

        result_with_backends = self.db.collections_search(ids=["ONE", "THREE"])
        self.assertEqual([c["id"] for c in result_with_backends[0]], ["ONE"])
        self.assertEqual(result_with_backends[1], 1)

    def test_empty_q_is_ignored(self):
        """Blank free-text search must behave like no q parameter."""
        result = self.db.collections_search(q="   ", with_fbs_only=False)
        self.assertEqual(result[1], len(COLLECTIONS))

    def test_federation_backends_denormalization_update(self):
        """Adding backends incrementally keeps the denormalized column in sync."""
        # Use a fresh in-memory SQLite DB (faster and isolated between tests)
        db = SQLiteDatabase(":memory:")
        db._con.executemany(
            "INSERT INTO collections (content) VALUES (jsonb(?))",
            [(orjson.dumps(c),) for c in COLLECTIONS[:1]],  # only ONE
        )
        db._con.commit()

        cases = [
            ("initially empty", [], ["backend_x"], 0),
            ("after adding backend_x", [("backend_x", "ONE")], ["backend_x"], 1),
            (
                "after adding backend_y, backend_x still matches",
                [("backend_y", "ONE")],
                ["backend_x"],
                1,
            ),
            ("backend_y also matches", [], ["backend_y"], 1),
            ("both together match", [], ["backend_x", "backend_y"], 1),
        ]
        for name, to_add, fb_filter, expected_matched in cases:
            with self.subTest(name):
                if to_add:
                    _register_fb_and_collections(
                        db, [_make_coll_fb(prov, coll) for prov, coll in to_add]
                    )
                result = db.collections_search(federation_backends=fb_filter)
                self.assertEqual(self._matched(result), expected_matched)

        db.close()


def _collection(collection_id: str, **kwargs: Any) -> Collection:
    """Build a minimal Collection using the public model constructor."""
    return Collection(id=collection_id, title=collection_id, **kwargs)


def _collection_from_fixture(data: dict[str, Any], **overrides: Any) -> Collection:
    """Build a Collection from a fixture without injecting private _id data."""
    collection_data = {key: value for key, value in data.items() if key != "_id"}
    collection_data.update(overrides)
    return Collection(**collection_data)


def _collections_dict(*collections: Collection) -> CollectionsDict:
    """Build the typed collection container expected by upsert_collections."""
    return CollectionsDict(list(collections))


def _make_memory_db(collections: list[dict[str, Any]] | None = None) -> SQLiteDatabase:
    """Create an in-memory SQLite database for method-level tests."""
    db = SQLiteDatabase(":memory:")
    if collections:
        db.upsert_collections(
            CollectionsDict([_collection_from_fixture(item) for item in collections])
        )
    return db


def _provider_config(mapping: dict[str, Any]) -> ProviderConfig:
    """Create the concrete ProviderConfig expected by upsert_fb_configs."""
    return ProviderConfig.from_mapping(mapping)


class TestSQLiteModuleHelpers(unittest.TestCase):
    """Tests for SQLite helper functions used by SQLiteDatabase."""

    def test__adapt_collection_stores_internal_id_separately(self):
        """_adapt_collection stores alias as id and private id as _id."""
        collection = _collection(
            "S2_MSI_L1C",
            alias="S2_MSI_ALIAS",
            **{"federation:backends": ["backend_a"]},
        )

        adapted = _adapt_collection(collection)
        stored = orjson.loads(adapted)

        self.assertEqual(stored["id"], "S2_MSI_ALIAS")
        self.assertEqual(stored["_id"], "S2_MSI_L1C")
        self.assertNotIn("federation:backends", stored)
        self.assertNotIn("federation_backends", stored)

    def test__convert_collection_restores_internal_id_as_id(self):
        """_convert_collection remaps stored _id to id for Collection rebuilds."""
        stored = {"id": "S2_MSI_ALIAS", "_id": "S2_MSI_L1C", "title": "S2"}

        converted = _convert_collection(orjson.dumps(stored))

        self.assertEqual(converted["id"], "S2_MSI_L1C")
        self.assertNotIn("_id", converted)

    def test__adapt_dict_and__convert_dict_roundtrip_json(self):
        """Dict adapters round-trip nested JSON values."""
        original = {"search": {"type": "StacSearch"}, "priority": 1}

        adapted = _adapt_dict(original)
        adapted_bytes = adapted if isinstance(adapted, bytes) else adapted.encode()

        self.assertDictEqual(_convert_dict(adapted_bytes), original)

    def test_text_and_spatial_helpers(self):
        """Text, envelope, and spatial helpers expose deterministic behavior."""
        envelope = _st_makeenvelope(0.0, 0.0, 10.0, 10.0)
        point = orjson.dumps({"type": "Point", "coordinates": [5.0, 5.0]}).decode()
        intersects = _make_spatial_func("intersects")

        self.assertEqual(_strip_accents("Région de Chișinău"), "Region de Chisinau")
        self.assertEqual(orjson.loads(envelope)["type"], "Polygon")
        self.assertEqual(intersects(envelope, point), 1)
        self.assertIsNone(intersects(None, point))

    def test_register_custom_functions(self):
        """register_custom_functions installs SQL functions used by CQL2 queries."""
        con = sqlite3.connect(":memory:")
        try:
            register_custom_functions(con)
            envelope = con.execute("SELECT st_makeenvelope(0, 0, 10, 10)").fetchone()[0]
            point = orjson.dumps({"type": "Point", "coordinates": [5, 5]}).decode()

            row = con.execute(
                "SELECT strip_accents(?), div(7, 2), div(7, 0), st_intersects(?, ?)",
                ("Région", envelope, point),
            ).fetchone()

            self.assertEqual(row, ("Region", 3, None, 1))
        finally:
            con.close()

    def test_create_collections_table_creates_indexes_and_triggers(self):
        """create_collections_table creates searchable collection side tables."""
        con = sqlite3.connect(":memory:")
        try:
            create_collections_table(con)
            # A second call must not fail because the helper uses
            # CREATE ... IF NOT EXISTS for the table, indexes, and triggers.
            create_collections_table(con)

            collection = dict(COLLECTIONS[0])
            con.execute(
                "INSERT INTO collections (content) VALUES (jsonb(?))",
                (orjson.dumps(collection),),
            )

            indexed_bbox_count = con.execute(
                "SELECT COUNT(*) FROM collections_rtree"
            ).fetchone()[0]
            fts_match_count = con.execute(
                "SELECT COUNT(*) FROM collections_fts WHERE collections_fts MATCH ?",
                ('"optical"',),
            ).fetchone()[0]
            self.assertEqual(indexed_bbox_count, 1)
            self.assertEqual(fts_match_count, 1)

            updated = dict(collection)
            updated["title"] = "Updated title"
            updated["extent"] = {
                "spatial": {"bbox": [[100.0, 100.0, 110.0, 110.0]]},
                "temporal": collection["extent"]["temporal"],
            }
            con.execute(
                "UPDATE collections SET content = jsonb(?) WHERE id = 'ONE'",
                (orjson.dumps(updated),),
            )

            minx = con.execute("SELECT minx FROM collections_rtree").fetchone()[0]
            updated_fts_count = con.execute(
                "SELECT COUNT(*) FROM collections_fts WHERE collections_fts MATCH ?",
                ('"updated"',),
            ).fetchone()[0]
            self.assertEqual(minx, 100.0)
            self.assertEqual(updated_fts_count, 1)

            con.execute("DELETE FROM collections WHERE id = 'ONE'")
            remaining_rtree_rows = con.execute(
                "SELECT COUNT(*) FROM collections_rtree"
            ).fetchone()[0]
            remaining_fts_rows = con.execute(
                "SELECT COUNT(*) FROM collections_fts WHERE collections_fts MATCH ?",
                ('"updated"',),
            ).fetchone()[0]
            self.assertEqual(remaining_rtree_rows, 0)
            self.assertEqual(remaining_fts_rows, 0)
        finally:
            con.close()

    def test_create_federation_tables_and_indexes(self):
        """Federation table helpers create tables and lookup index."""
        con = sqlite3.connect(":memory:")
        try:
            create_federation_backends_table(con)
            create_collections_federation_backends_table(con)
            # Both helpers should be safe to call more than once.
            create_federation_backends_table(con)
            create_collections_federation_backends_table(con)

            schema_objects = {
                row[0]
                for row in con.execute(
                    "SELECT name FROM sqlite_master WHERE type IN ('table', 'index')"
                ).fetchall()
            }

            self.assertIn("federation_backends", schema_objects)
            self.assertIn("collections_federation_backends", schema_objects)
            self.assertIn("idx_cfb_backend_collection", schema_objects)
        finally:
            con.close()


class TestSQLiteDatabaseConnection(unittest.TestCase):
    """Tests for connection handling and execution helpers."""

    def setUp(self) -> None:
        """Create an isolated in-memory database."""
        self.db = SQLiteDatabase(":memory:")

    def tearDown(self) -> None:
        """Close the in-memory database."""
        self.db.close()

    def test_close_closes_underlying_connection(self):
        """Close makes later SQLite operations fail on the closed connection."""
        self.db.close()

        with self.assertRaises(sqlite3.ProgrammingError):
            self.db._con.execute("SELECT 1")

    def test__execute_binds_parameters(self):
        """_execute forwards bound parameters to sqlite3."""
        row = self.db._execute("SELECT ? AS value", ("ok",)).fetchone()

        self.assertEqual(row["value"], "ok")

    def test__execute_rolls_back_on_database_error(self):
        """_execute rolls back pending writes if sqlite3 raises an error."""
        self.db._execute("CREATE TABLE rollback_test (id INTEGER)")
        self.db._con.commit()

        self.db._execute("INSERT INTO rollback_test VALUES (1)")
        with self.assertRaises(sqlite3.DatabaseError):
            self.db._execute("INSERT INTO missing_table VALUES (2)")

        rows_after_error = self.db._execute(
            "SELECT COUNT(*) FROM rollback_test"
        ).fetchone()[0]
        self.assertEqual(rows_after_error, 0)

    def test__executemany_rolls_back_on_database_error(self):
        """_executemany rolls back all pending writes on sqlite3 errors."""
        self.db._execute("CREATE TABLE rollback_many_test (id INTEGER)")
        self.db._con.commit()

        self.db._executemany(
            "INSERT INTO rollback_many_test VALUES (?)",
            [(1,), (2,)],
        )
        with self.assertRaises(sqlite3.DatabaseError):
            self.db._executemany("INSERT INTO missing_table VALUES (?)", [(3,), (4,)])

        rows_after_error = self.db._execute(
            "SELECT COUNT(*) FROM rollback_many_test"
        ).fetchone()[0]
        self.assertEqual(rows_after_error, 0)


class TestSQLiteDatabaseCollections(unittest.TestCase):
    """Tests for collection insertion, updates, and deletion."""

    def setUp(self) -> None:
        """Create an isolated in-memory database."""
        self.db = SQLiteDatabase(":memory:")

    def tearDown(self) -> None:
        """Close the in-memory database."""
        self.db.close()

    def test_upsert_collections_skips_generic_collection(self):
        """Calling upsert_collections ignores the generic placeholder."""
        self.db.upsert_collections(
            _collections_dict(
                _collection("ONE"),
                _collection("GENERIC_PRODUCT_TYPE"),
            )
        )

        stored_ids = [
            row["id"]
            for row in self.db._execute("SELECT id FROM collections").fetchall()
        ]
        self.assertListEqual(stored_ids, ["ONE"])

    def test_upsert_collections_updates_existing_collection(self):
        """Calling upsert_collections replaces content for an existing id."""
        self.db.upsert_collections(_collections_dict(_collection("ONE")))
        self.db.upsert_collections(
            _collections_dict(_collection("ONE", description="Updated title"))
        )

        description = self.db._execute(
            "SELECT json_extract(content, '$.description') AS description "
            "FROM collections WHERE id = 'ONE'"
        ).fetchone()["description"]
        self.assertEqual(description, "Updated title")

    def test_upsert_collections_replaces_alias_conflict_with_latest_collection(self):
        """Two Collections sharing an alias leave only the most recent internal id."""
        self.db.upsert_collections(
            _collections_dict(_collection("S2_MSI_L1C", alias="S2_MSI_ALIAS"))
        )
        self.db.upsert_collections(
            _collections_dict(_collection("S2_MSI_L2A", alias="S2_MSI_ALIAS"))
        )

        rows = self.db._execute(
            "SELECT id, internal_id FROM collections ORDER BY key"
        ).fetchall()
        self.assertListEqual(
            [(row["id"], row["internal_id"]) for row in rows],
            [("S2_MSI_ALIAS", "S2_MSI_L2A")],
        )

    def test_delete_collections_empty_raises(self):
        """Calling delete_collections rejects empty input."""
        with self.assertRaises(ValueError):
            self.db.delete_collections([])

    def test_delete_collections_removes_collection_and_mappings(self):
        """Calling delete_collections removes collection rows and mappings."""
        self.db.upsert_collections(
            _collections_dict(_collection("ONE"), _collection("TWO"))
        )
        _register_fb_and_collections(
            self.db,
            [_make_coll_fb("backend_a", "ONE"), _make_coll_fb("backend_b", "TWO")],
        )

        self.db.delete_collections(["ONE"])

        remaining_ids = [
            row["id"]
            for row in self.db._execute("SELECT id FROM collections").fetchall()
        ]
        remaining_mappings = [
            row["collection_id"]
            for row in self.db._execute(
                "SELECT collection_id FROM collections_federation_backends"
            ).fetchall()
        ]
        self.assertEqual(remaining_ids, ["TWO"])
        self.assertEqual(remaining_mappings, ["TWO"])

    def test_delete_collections_matches_internal_id(self):
        """Calling delete_collections accepts the internal id behind an alias."""
        self.db.upsert_collections(
            _collections_dict(_collection("ONE_INTERNAL", alias="ONE_ALIAS"))
        )
        _register_fb_and_collections(
            self.db, [_make_coll_fb("backend_a", "ONE_INTERNAL")]
        )

        self.db.delete_collections(["ONE_INTERNAL"])

        collection_count = self.db._execute(
            "SELECT COUNT(*) FROM collections"
        ).fetchone()[0]
        mapping_count = self.db._execute(
            "SELECT COUNT(*) FROM collections_federation_backends"
        ).fetchone()[0]
        self.assertEqual(collection_count, 0)
        self.assertEqual(mapping_count, 0)

    def test_delete_collections_federation_backends_empty_is_noop(self):
        """Calling delete_collections_federation_backends accepts empty input."""
        self.db.delete_collections_federation_backends([])

        mapping_count = self.db._execute(
            "SELECT COUNT(*) FROM collections_federation_backends"
        ).fetchone()[0]
        self.assertEqual(mapping_count, 0)

    def test_delete_collections_federation_backends_removes_selected(self):
        """Calling delete_collections_federation_backends removes requested ids."""
        self.db.upsert_collections(
            _collections_dict(_collection("ONE"), _collection("TWO"))
        )
        _register_fb_and_collections(
            self.db,
            [_make_coll_fb("backend_a", "ONE"), _make_coll_fb("backend_a", "TWO")],
        )

        self.db.delete_collections_federation_backends(["ONE"])

        remaining_mappings = [
            row["collection_id"]
            for row in self.db._execute(
                "SELECT collection_id FROM collections_federation_backends "
                "ORDER BY collection_id"
            ).fetchall()
        ]
        self.assertEqual(remaining_mappings, ["TWO"])


class TestSQLiteDatabaseFederationBackendDeletion(unittest.TestCase):
    """Tests for delete_federation_backends."""

    def setUp(self) -> None:
        """Create collections and backend mappings used by deletion tests."""
        self.db = _make_memory_db(COLLECTIONS)
        # ONE  -> ["backend_a", "backend_b"]
        # TWO  -> ["backend_b"]
        # THREE, FOUR -> no backends
        _register_fb_and_collections(
            self.db,
            [
                _make_coll_fb("backend_a", "ONE"),
                _make_coll_fb("backend_b", "ONE"),
                _make_coll_fb("backend_b", "TWO"),
            ],
        )

    def tearDown(self) -> None:
        """Close the in-memory database."""
        self.db.close()

    def test_delete_federation_backends_raises_on_empty_list(self):
        """Calling delete_federation_backends rejects empty input."""
        with self.assertRaises(ValueError):
            self.db.delete_federation_backends([])

    def test_delete_federation_backends_removes_single_backend(self):
        """Deleting backend_a leaves ONE reachable only through backend_b."""
        self.db.delete_federation_backends(["backend_a"])

        backend_names = {
            row["name"]
            for row in self.db._execute("SELECT name FROM federation_backends")
        }
        mapping_backends = {
            row["federation_backend_name"]
            for row in self.db._execute(
                "SELECT federation_backend_name FROM collections_federation_backends"
            )
        }
        self.assertNotIn("backend_a", backend_names)
        self.assertNotIn("backend_a", mapping_backends)

        backend_a_result = self.db.collections_search(federation_backends=["backend_a"])
        backend_b_result = self.db.collections_search(federation_backends=["backend_b"])
        self.assertEqual(backend_a_result[1], 0)
        self.assertSetEqual(
            {item["id"] for item in backend_b_result[0]}, {"ONE", "TWO"}
        )

    def test_delete_federation_backends_refreshes_shared_backend(self):
        """Deleting a shared backend removes collections with no remaining backend."""
        self.db.delete_federation_backends(["backend_b"])

        visible_ids = {item["id"] for item in self.db.collections_search()[0]}
        self.assertSetEqual(visible_ids, {"ONE"})

    def test_delete_federation_backends_removes_all_backends(self):
        """Deleting all backends leaves no reachable collection by default."""
        self.db.delete_federation_backends(["backend_a", "backend_b"])

        backend_count = self.db._execute(
            "SELECT COUNT(*) FROM federation_backends"
        ).fetchone()[0]
        mapping_count = self.db._execute(
            "SELECT COUNT(*) FROM collections_federation_backends"
        ).fetchone()[0]
        visible_count = self.db.collections_search()[1]
        self.assertEqual(backend_count, 0)
        self.assertEqual(mapping_count, 0)
        self.assertEqual(visible_count, 0)

    def test_delete_federation_backends_nonexistent_is_noop(self):
        """Deleting an unknown backend leaves existing mappings untouched."""
        self.db.delete_federation_backends(["nonexistent"])

        backend_a_count = self.db.collections_search(federation_backends=["backend_a"])[
            1
        ]
        backend_b_count = self.db.collections_search(federation_backends=["backend_b"])[
            1
        ]
        self.assertEqual(backend_a_count, 1)
        self.assertEqual(backend_b_count, 2)


class TestSQLiteDatabasePrivateBackendUpserts(unittest.TestCase):
    """Tests for private federation backend upsert helpers."""

    def setUp(self) -> None:
        """Create an isolated in-memory database."""
        self.db = SQLiteDatabase(":memory:")

    def tearDown(self) -> None:
        """Close the in-memory database."""
        self.db.close()

    def test__upsert_federation_backends_empty_is_noop(self):
        """_upsert_federation_backends accepts empty input as no-op."""
        with self.db._con:
            self.db._upsert_federation_backends([])

        self.assertEqual(self.db.get_federation_backends(), {})

    def test__upsert_federation_backends_inserts_backend(self):
        """_upsert_federation_backends stores provider-level metadata."""
        with self.db._con:
            self.db._upsert_federation_backends(
                [
                    (
                        "backend_a",
                        {"search": {"type": "StacSearch"}},
                        1,
                        {"fetchable": True},
                        True,
                    )
                ]
            )

        self.assertEqual(
            self.db.get_federation_backends(),
            {
                "backend_a": {
                    "priority": 1,
                    "enabled": True,
                    "metadata": {"fetchable": True},
                }
            },
        )

    def test__upsert_federation_backends_updates_backend(self):
        """_upsert_federation_backends replaces existing provider fields."""
        with self.db._con:
            self.db._upsert_federation_backends(
                [
                    (
                        "backend_a",
                        {"search": {"type": "StacSearch"}},
                        1,
                        {"fetchable": True},
                        True,
                    )
                ]
            )
            self.db._upsert_federation_backends(
                [
                    (
                        "backend_a",
                        {"search": {"type": "UpdatedSearch"}},
                        5,
                        {"fetchable": False},
                        False,
                    )
                ]
            )

        self.assertEqual(
            self.db.get_federation_backends(),
            {
                "backend_a": {
                    "priority": 5,
                    "enabled": False,
                    "metadata": {"fetchable": False},
                }
            },
        )

    def test__upsert_collections_federation_backends_empty_is_noop(self):
        """_upsert_collections_federation_backends accepts empty input."""
        with self.db._con:
            self.db._upsert_collections_federation_backends([])

        mapping_count = self.db._execute(
            "SELECT COUNT(*) FROM collections_federation_backends"
        ).fetchone()[0]
        self.assertEqual(mapping_count, 0)

    def test__upsert_collections_federation_backends_inserts_and_updates(self):
        """_upsert_collections_federation_backends upserts per-collection config."""
        with self.db._con:
            self.db._upsert_federation_backends(
                [("backend_a", {"search": {"type": "StacSearch"}}, 0, {}, True)]
            )
            # Initial insert.
            self.db._upsert_collections_federation_backends(
                [("ONE", "backend_a", {"search": {"first": True}})]
            )
            # Same primary key updates the stored config.
            self.db._upsert_collections_federation_backends(
                [("ONE", "backend_a", {"search": {"second": True}})]
            )

        backend_config = self.db.get_fb_config("backend_a", {"ONE"})
        self.assertEqual(backend_config["products"]["ONE"], {"second": True})


class TestSQLiteDatabaseDenormalization(unittest.TestCase):
    """Tests for refreshing denormalized collection backend fields."""

    def setUp(self) -> None:
        """Create collections used by denormalization tests."""
        self.db = _make_memory_db(COLLECTIONS[:2])

    def tearDown(self) -> None:
        """Close the in-memory database."""
        self.db.close()

    def test__refresh_collections_denorm_empty_is_noop(self):
        """_refresh_collections_denorm does nothing without changed backends."""
        self.db._refresh_collections_denorm([])

        visible_count = self.db.collections_search()[1]
        self.assertEqual(visible_count, 0)

    def test__refresh_collections_denorm_uses_enabled_backends_and_priority(self):
        """Only enabled backends are exposed and max priority drives ordering."""
        with self.db._con:
            self.db._upsert_federation_backends(
                [
                    ("low", {"search": {"type": "StacSearch"}}, 1, {}, True),
                    ("high", {"search": {"type": "StacSearch"}}, 10, {}, True),
                    ("disabled", {"search": {"type": "StacSearch"}}, 99, {}, False),
                ]
            )
            self.db._upsert_collections_federation_backends(
                [
                    _make_coll_fb("low", "ONE"),
                    _make_coll_fb("high", "ONE"),
                    _make_coll_fb("disabled", "ONE"),
                    _make_coll_fb("low", "TWO"),
                ]
            )
            self.db._refresh_collections_denorm(["low", "high", "disabled"])

        rows = self.db.collections_search(with_fbs_only=True)[0]
        backends_by_id = {row["id"]: row["federation:backends"] for row in rows}
        self.assertSetEqual(set(backends_by_id["ONE"]), {"low", "high"})
        self.assertEqual(backends_by_id["TWO"], ["low"])
        self.assertEqual(rows[0]["id"], "ONE")

    def test__refresh_collections_denorm_removes_disabled_backend(self):
        """Disabling a backend refreshes affected collection backend lists."""
        with self.db._con:
            self.db._upsert_federation_backends(
                [
                    ("low", {"search": {"type": "StacSearch"}}, 1, {}, True),
                    ("high", {"search": {"type": "StacSearch"}}, 10, {}, True),
                ]
            )
            self.db._upsert_collections_federation_backends(
                [_make_coll_fb("low", "ONE"), _make_coll_fb("high", "ONE")]
            )
            self.db._refresh_collections_denorm(["low", "high"])
            self.db._upsert_federation_backends(
                [("high", {"search": {"type": "StacSearch"}}, 10, {}, False)]
            )
            self.db._refresh_collections_denorm(["high"])

        collection = self.db.collections_search(ids=["ONE"])[0][0]
        self.assertEqual(collection["federation:backends"], ["low"])


class TestSQLiteDatabaseProviderConfigUpsert(unittest.TestCase):
    """Tests for upsert_fb_configs using concrete ProviderConfig objects."""

    def test_upsert_fb_configs_strict_mode_skips_unknown_collection(self):
        """Strict mode stores only configs for collections already in the DB."""
        db = _make_memory_db(COLLECTIONS[:1])
        try:
            provider = _provider_config(
                {
                    "name": "provider_strict",
                    "priority": 4,
                    "enabled": True,
                    "fetchable": True,
                    "search": {
                        "type": "StacSearch",
                        "api_endpoint": "https://example.test",
                    },
                    "products": {
                        "ONE": {"search_param": "known"},
                        "UNKNOWN": {"search_param": "unknown"},
                    },
                }
            )

            with mock.patch.dict(os.environ, {"EODAG_STRICT_COLLECTIONS": "true"}):
                db.upsert_fb_configs([provider])

            provider_config = db.get_fb_config("provider_strict", {"ONE", "UNKNOWN"})
            unknown_collections, unknown_count = db.collections_search(
                ids=["UNKNOWN"], with_fbs_only=False
            )
            self.assertDictEqual(
                provider_config["products"]["ONE"], {"search_param": "known"}
            )
            self.assertNotIn("UNKNOWN", provider_config["products"])
            self.assertEqual(unknown_collections, [])
            self.assertEqual(unknown_count, 0)
        finally:
            db.close()

    def test_upsert_fb_configs_permissive_mode_adds_unknown_collection(self):
        """Permissive mode creates placeholder collections for provider products."""
        db = SQLiteDatabase(":memory:")
        try:
            provider = _provider_config(
                {
                    "name": "provider_permissive",
                    "search": {"type": "StacSearch"},
                    "products": {"UNKNOWN": {"search_param": "unknown"}},
                }
            )

            with mock.patch.dict(os.environ, {"EODAG_STRICT_COLLECTIONS": "false"}):
                db.upsert_fb_configs([provider])

            placeholder_collections, placeholder_count = db.collections_search(
                ids=["UNKNOWN"], with_fbs_only=False
            )
            collection_with_backend = db.collections_search(ids=["UNKNOWN"])[0][0]
            self.assertEqual(placeholder_count, 1)
            self.assertEqual(placeholder_collections[0]["id"], "UNKNOWN")
            self.assertEqual(
                collection_with_backend["federation:backends"],
                ["provider_permissive"],
            )
        finally:
            db.close()

    def test_upsert_fb_configs_strips_plugin_credentials(self):
        """Credentials are not persisted in provider plugin config JSON."""
        db = _make_memory_db(COLLECTIONS[:1])
        try:
            provider = _provider_config(
                {
                    "name": "provider_credentials",
                    "search": {
                        "type": "StacSearch",
                        "api_endpoint": "https://example.test",
                        "credentials": {"username": "secret"},
                    },
                    "download": {
                        "type": "HTTPDownload",
                        "products": {"ONE": {"download_param": "known"}},
                        "credentials": {"password": "secret"},
                    },
                    "products": {"ONE": {"search_param": "known"}},
                }
            )

            db.upsert_fb_configs([provider])

            provider_config = db.get_fb_config("provider_credentials", {"ONE"})
            self.assertNotIn("credentials", provider_config["search"])
            self.assertNotIn("credentials", provider_config["download"])
            self.assertEqual(
                provider_config["download"]["products"]["ONE"],
                {"download_param": "known"},
            )
        finally:
            db.close()

    def test_upsert_fb_configs_api_provider_uses_api_products(self):
        """API providers store collection products under the api topic."""
        db = _make_memory_db(COLLECTIONS[:1])
        try:
            provider = _provider_config(
                {
                    "name": "provider_api",
                    "api": {"type": "Api"},
                    "products": {"ONE": {"api_param": "value"}},
                }
            )

            db.upsert_fb_configs([provider])

            provider_config = db.get_fb_config("provider_api", {"ONE"})
            self.assertIn("api", provider_config)
            self.assertEqual(provider_config["products"]["ONE"], {"api_param": "value"})
        finally:
            db.close()


class TestSQLiteDatabaseBackendState(unittest.TestCase):
    """Tests for backend state updates exposed through public methods."""

    def setUp(self) -> None:
        """Create collections used by backend state tests."""
        self.db = _make_memory_db(COLLECTIONS[:2])

    def tearDown(self) -> None:
        """Close the in-memory database."""
        self.db.close()

    def test_restore_fbs_reenables_backends_and_refreshes_collections(self):
        """Calling restore_fbs makes disabled backends searchable again."""
        # Insert a disabled backend and associate it with a collection.
        with self.db._con:
            self.db._upsert_federation_backends(
                [
                    (
                        "disabled_backend_1",
                        {"search": {"type": "StacSearch"}},
                        1,
                        {},
                        False,
                    )
                ]
            )
            self.db._upsert_collections_federation_backends(
                [_make_coll_fb("disabled_backend_1", "ONE")]
            )
            self.db._refresh_collections_denorm(["disabled_backend_1"])

        self.assertEqual(self.db.collections_search()[1], 0)

        # Without parameters, restore_fbs will restore all disabled federation backends.
        self.db.restore_fbs()

        result = self.db.collections_search()
        backend = self.db.get_federation_backends(names={"disabled_backend_1"})[
            "disabled_backend_1"
        ]
        self.assertEqual(result[1], 1)
        self.assertEqual(result[0][0]["federation:backends"], ["disabled_backend_1"])
        self.assertTrue(backend["enabled"])

        # Insert two disabled backends and associate them with collections.
        with self.db._con:
            self.db._upsert_federation_backends(
                [
                    (
                        "disabled_backend_1",
                        {"search": {"type": "StacSearch"}},
                        1,
                        {},
                        False,
                    )
                ]
            )
            self.db._upsert_collections_federation_backends(
                [_make_coll_fb("disabled_backend_1", "ONE")]
            )
            self.db._upsert_federation_backends(
                [
                    (
                        "disabled_backend_2",
                        {"search": {"type": "StacSearch"}},
                        1,
                        {},
                        False,
                    )
                ]
            )
            self.db._upsert_collections_federation_backends(
                [_make_coll_fb("disabled_backend_2", "TWO")]
            )
            self.db._refresh_collections_denorm(
                ["disabled_backend_1", "disabled_backend_2"]
            )

        self.assertEqual(self.db.collections_search()[1], 0)

        # With a specific set of names, restore_fbs will only restore those disabled federation backends.
        self.db.restore_fbs({"disabled_backend_1"})

        result = self.db.collections_search()
        backends = self.db.get_federation_backends(
            names={"disabled_backend_1", "disabled_backend_2"}
        )
        self.assertEqual(result[1], 1)
        self.assertEqual(result[0][0]["federation:backends"], ["disabled_backend_1"])
        self.assertTrue(backends["disabled_backend_1"]["enabled"])
        self.assertFalse(backends["disabled_backend_2"]["enabled"])

    def test_set_priority_updates_backend_and_collection_order(self):
        """Calling set_priority refreshes denormalized collection ordering."""
        _register_fb_and_collections(
            self.db,
            [_make_coll_fb("backend_a", "ONE"), _make_coll_fb("backend_b", "TWO")],
        )

        self.db.set_priority("backend_b", 20)

        backend_b = self.db.get_federation_backends(names={"backend_b"})["backend_b"]
        ordered_collection_ids = [
            item["id"] for item in self.db.collections_search()[0]
        ]
        self.assertEqual(backend_b["priority"], 20)
        self.assertEqual(ordered_collection_ids, ["TWO", "ONE"])


class TestSQLiteDatabaseFederationBackendSearch(unittest.TestCase):
    """Tests for get_federation_backends filters."""

    db: SQLiteDatabase

    @classmethod
    def setUpClass(cls) -> None:
        """Create shared backend fixtures for read-only filter tests."""
        cls.db = _make_memory_db(COLLECTIONS[:2])
        with cls.db._con:
            cls.db._upsert_federation_backends(
                [
                    (
                        "backend_low",
                        {"search": {"type": "StacSearch"}},
                        1,
                        {"fetchable": False},
                        True,
                    ),
                    (
                        "backend_high",
                        {"search": {"type": "StacSearch"}},
                        10,
                        {"fetchable": True},
                        True,
                    ),
                    (
                        "backend_disabled",
                        {"search": {"type": "StacSearch"}},
                        99,
                        {"fetchable": True},
                        False,
                    ),
                ]
            )
            cls.db._upsert_collections_federation_backends(
                [
                    _make_coll_fb("backend_low", "ONE"),
                    _make_coll_fb("backend_high", "ONE"),
                    _make_coll_fb("backend_disabled", "TWO"),
                ]
            )
            cls.db._refresh_collections_denorm(
                ["backend_low", "backend_high", "backend_disabled"]
            )

    @classmethod
    def tearDownClass(cls) -> None:
        """Close the shared in-memory database."""
        cls.db.close()

    def test_get_federation_backends_orders_by_priority(self):
        """Calling get_federation_backends returns highest priority first."""
        self.assertEqual(
            list(self.db.get_federation_backends(limit=1)), ["backend_disabled"]
        )

    def test_get_federation_backends_filters_by_enabled_state(self):
        """Calling get_federation_backends filters enabled state."""
        self.assertEqual(
            set(self.db.get_federation_backends(enabled=True)),
            {"backend_high", "backend_low"},
        )
        self.assertEqual(
            set(self.db.get_federation_backends(enabled=False)),
            {"backend_disabled"},
        )

    def test_get_federation_backends_filters_by_fetchable_metadata(self):
        """Calling get_federation_backends filters on metadata.fetchable."""
        self.assertEqual(
            set(self.db.get_federation_backends(fetchable=True)),
            {"backend_disabled", "backend_high"},
        )
        self.assertEqual(
            set(self.db.get_federation_backends(fetchable=False)),
            {"backend_low"},
        )

    def test_get_federation_backends_filters_by_collection_and_names(self):
        """Calling get_federation_backends combines collection and names."""
        # with collection filter only
        self.assertSetEqual(
            set(self.db.get_federation_backends(collection="ONE")),
            {"backend_high", "backend_low"},
        )
        self.assertSetEqual(
            set(self.db.get_federation_backends(collection="UNKNOWN")),
            set(),
        )

        # with names filter only
        self.assertSetEqual(
            set(
                self.db.get_federation_backends(
                    names={"backend_low", "backend_high", "backend_disabled"}
                )
            ),
            {"backend_low", "backend_high", "backend_disabled"},
        )
        self.assertSetEqual(
            set(self.db.get_federation_backends(names={"missing"})), set()
        )

        # with both names and collection filters
        self.assertSetEqual(
            set(
                self.db.get_federation_backends(
                    names={"backend_low", "backend_high", "backend_disabled"},
                    collection="ONE",
                )
            ),
            {"backend_low", "backend_high"},
        )
        self.assertSetEqual(
            set(
                self.db.get_federation_backends(
                    names={"backend_low", "backend_high", "backend_disabled"},
                    collection="UNKNOWN",
                )
            ),
            set(),
        )


class TestSQLiteDatabaseFederationBackendConfig(unittest.TestCase):
    """Tests for reconstructing provider configs from stored rows."""

    db: SQLiteDatabase

    @classmethod
    def setUpClass(cls) -> None:
        """Create shared provider rows for read-only config tests."""
        cls.db = SQLiteDatabase(":memory:")
        with cls.db._con:
            cls.db._upsert_federation_backends(
                [
                    (
                        "backend_a",
                        {
                            "search": {"type": "StacSearch"},
                            "download": {"type": "HTTPDownload"},
                        },
                        3,
                        {"fetchable": True, "custom": "metadata"},
                        True,
                    )
                ]
            )
            cls.db._upsert_collections_federation_backends(
                [
                    (
                        "ONE",
                        "backend_a",
                        {
                            "search": {"search_param": "one"},
                            "download": {"download_param": "one"},
                        },
                    ),
                    (
                        "TWO",
                        "backend_a",
                        {
                            "search": {"search_param": "two"},
                            "download": {"download_param": "two"},
                        },
                    ),
                ]
            )

    @classmethod
    def tearDownClass(cls) -> None:
        """Close the shared in-memory database."""
        cls.db.close()

    def test_get_fb_config_provider_only(self):
        """Calling get_fb_config without collections returns provider config."""
        provider_config = self.db.get_fb_config("backend_a")

        self.assertEqual(provider_config["name"], "backend_a")
        self.assertEqual(provider_config["priority"], 3)
        self.assertTrue(provider_config["enabled"])
        self.assertEqual(provider_config["custom"], "metadata")
        self.assertEqual(provider_config["products"], {})
        self.assertEqual(provider_config["download"]["products"], {})

    def test_get_fb_config_filters_collection_products(self):
        """Calling get_fb_config returns only requested collection products."""
        provider_config = self.db.get_fb_config("backend_a", {"ONE", "TWO", "THREE"})

        self.assertDictEqual(
            provider_config["products"],
            {"ONE": {"search_param": "one"}, "TWO": {"search_param": "two"}},
        )
        self.assertEqual(
            provider_config["download"]["products"],
            {"ONE": {"download_param": "one"}, "TWO": {"download_param": "two"}},
        )

    def test_get_fb_config_missing_provider_raises(self):
        """Calling get_fb_config raises KeyError for unknown provider names."""
        with self.assertRaisesRegex(KeyError, "Provider 'missing' not found"):
            self.db.get_fb_config("missing")
