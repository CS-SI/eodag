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
"""CQL2 to SQLite SQL translator for EODAG's SQLite backend."""

from __future__ import annotations

import logging
from typing import Any

import cql2
import orjson

from eodag.databases.base import (
    BASE_COLLECTION_TABLE_COLUMNS,
    validate_supported_ops,
)


def _geojson_bounds(geojson_str: str) -> tuple[float, float, float, float] | None:
    """Extract (minx, miny, maxx, maxy) from a GeoJSON literal string."""
    try:
        geojson = orjson.loads(geojson_str)
    except Exception:
        return None
    bbox = geojson.get("bbox")
    if bbox and len(bbox) >= 4:
        return (float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3]))
    coords = geojson.get("coordinates")
    if coords is None:
        return None
    points: list[tuple[float, float]] = []

    def _flatten(item: Any) -> None:
        if isinstance(item, list) and item and isinstance(item[0], (int, float)):
            points.append((float(item[0]), float(item[1])))
        elif isinstance(item, list):
            for sub in item:
                _flatten(sub)

    _flatten(coords)
    if not points:
        return None
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return (min(xs), min(ys), max(xs), max(ys))  # minx, miny, maxx, maxy


def _rtree_filter(
    bounds: tuple[float, float, float, float],
) -> tuple[str, list[float]]:
    """Build a parameterized R-tree sub-query filter for bbox intersection."""
    minx, miny, maxx, maxy = bounds
    return (
        "key IN (SELECT id FROM collections_rtree WHERE "
        "minx <= ? AND maxx >= ? AND miny <= ? AND maxy >= ?)",
        [maxx, minx, maxy, miny],
    )


# transformation of CQL operators to SQL operators
_COMPARISON_SQL = {
    "=": "=",
    "<>": "<>",
    "!=": "!=",
    "<": "<",
    "<=": "<=",
    ">": ">",
    ">=": ">=",
    "like": "LIKE",
}
_SPATIAL_FUNCTIONS = {
    "s_intersects": "st_intersects",
    "s_equals": "st_equals",
    "s_disjoint": "st_disjoint",
    "s_within": "st_within",
    "s_contains": "st_contains",
    "s_overlaps": "st_overlaps",
    "s_touches": "st_touches",
    "s_crosses": "st_crosses",
}
_TEMPORAL_INSTANT_OPS = {
    "t_after": ">",
    "t_before": "<",
    "t_equals": "=",
    "t_meets": "=",
    "t_metby": "=",
    "t_intersects": "=",
    "t_disjoint": "<>",
}
_TEMPORAL_INSTANT_FALSE_OPS = {
    "t_contains",
    "t_during",
    "t_finishedby",
    "t_finishes",
    "t_overlappedby",
    "t_overlaps",
    "t_startedby",
    "t_starts",
}
_ARRAY_OPERATORS = {"a_containedby", "a_contains", "a_equals", "a_overlaps"}
_ARITHMETIC_SQL = {
    "+": "+",
    "-": "-",
    "*": "*",
    "/": "/",
    "%": "%",
    "^": "pow",
    "div": "div",
}


def _literal_value(node: Any) -> Any:
    """Return a scalar value represented by a CQL2 literal node."""
    if isinstance(node, dict) and set(node) == {"timestamp"}:
        return node["timestamp"]
    if node is None or isinstance(node, (str, int, float, bool)):
        return node
    raise ValueError(f"Expected a CQL2 scalar literal, got {node!r}")


def _compile_logical(op: str, args: list[Any]) -> tuple[str, list[Any]]:
    """Process logical operators (NOT, AND, OR)"""
    if op == "not":
        if len(args) != 1:
            raise ValueError("CQL2 operator 'not' requires one argument")
        sql, params = compile_node(args[0])
        return f"(NOT {sql})", params
    if len(args) < 2:
        raise ValueError(f"CQL2 operator {op!r} requires at least two arguments")
    compiled = [compile_node(arg) for arg in args]
    joiner = " AND " if op == "and" else " OR "
    return (
        "(" + joiner.join(sql for sql, _ in compiled) + ")",
        [param for _, params in compiled for param in params],
    )


def _compile_comparison(op: str, args: list[Any]) -> tuple[str, list[Any]]:
    """process several arguments cobined with comparison operators (=, <=, IN, etc.)"""
    if op in _COMPARISON_SQL:
        if len(args) != 2:
            raise ValueError(f"CQL2 operator {op!r} requires two arguments")
        left_sql, left_params = compile_node(args[0])
        right_sql, right_params = compile_node(args[1])
        return (
            f"({left_sql} {_COMPARISON_SQL[op]} {right_sql})",
            left_params + right_params,
        )
    if op == "between":
        if len(args) != 3:
            raise ValueError("CQL2 operator 'between' requires three arguments")
        compiled = [compile_node(arg) for arg in args]
        return (
            f"({compiled[0][0]} BETWEEN {compiled[1][0]} AND {compiled[2][0]})",
            [param for _, params in compiled for param in params],
        )
    if op == "in":
        if len(args) != 2 or not isinstance(args[1], list):
            raise ValueError("CQL2 operator 'in' requires a property and a list")
        left_sql, left_params = compile_node(args[0])
        if not args[1]:
            return f"({left_sql} IN (SELECT NULL WHERE 0))", left_params
        values = [_literal_value(value) for value in args[1]]
        placeholders = ", ".join("?" for _ in values)
        return f"({left_sql} IN ({placeholders}))", left_params + values
    if len(args) != 1:
        raise ValueError("CQL2 operator 'isNull' requires one argument")
    sql, params = compile_node(args[0])
    return f"({sql} IS NULL)", params


def _compile_wrapper(op: str, args: list[Any]) -> tuple[str, list[Any]]:
    """remove accents or set to lower case"""
    if len(args) != 1:
        raise ValueError(f"CQL2 operator {op!r} requires one argument")
    sql, params = compile_node(args[0])
    function = "lower" if op == "casei" else "strip_accents"
    return f"{function}({sql})", params


def _compile_arithmetic(op: str, args: list[Any]) -> tuple[str, list[Any]]:
    """process nodes cobined with arithmetic operators"""
    if len(args) != 2:
        raise ValueError(f"CQL2 arithmetic operator {op!r} requires two arguments")
    left_sql, left_params = compile_node(args[0])
    right_sql, right_params = compile_node(args[1])
    sql_operator = _ARITHMETIC_SQL[op]
    if op in {"^", "div"}:
        sql = f"{sql_operator}({left_sql}, {right_sql})"
    else:
        sql = f"({left_sql} {sql_operator} {right_sql})"
    return sql, left_params + right_params


def _compile_spatial(op: str, args: list[Any]) -> tuple[str, list[Any]]:
    """process nodes with spatial operators (INTERSECTS, OVERLAPS, etc)"""
    if len(args) != 2:
        raise ValueError(f"CQL2 spatial operator {op!r} requires two arguments")
    if args[0].get("property", None) != "geometry":
        raise ValueError("Property for spatial operator must be geometry")
    left_sql, left_params = compile_node(args[0])
    geometry = args[1]
    if not isinstance(geometry, dict):
        raise ValueError(f"CQL2 spatial operator {op!r} requires a geometry literal")
    if "bbox" in geometry:
        bbox = geometry["bbox"]
        if not isinstance(bbox, list) or len(bbox) < 4:
            raise ValueError(
                "CQL2 bbox literals must contain at least four coordinates"
            )
        bounds = (
            float(bbox[0]),
            float(bbox[1]),
            float(bbox[2]),
            float(bbox[3]),
        )
        geometry_sql = "st_makeenvelope(?, ?, ?, ?)"
        geometry_params: list[Any] = list(bounds)
    else:
        geometry_json = orjson.dumps(geometry).decode()
        bounds = _geojson_bounds(geometry_json)
        geometry_sql = "st_geomfromgeojson(?)"
        geometry_params = [geometry_json]

    spatial_sql = f"{_SPATIAL_FUNCTIONS[op]}({left_sql}, {geometry_sql})"
    if bounds is not None and op != "s_disjoint":
        rtree_sql, rtree_params = _rtree_filter(bounds)
        spatial_sql = f"({rtree_sql} AND {spatial_sql})"
        return spatial_sql, rtree_params + left_params + geometry_params
    return spatial_sql, left_params + geometry_params


def _compile_array(op: str, args: list[Any]) -> tuple[str, list[Any]]:
    """process nodes with array functions (A_CONTAINS, A_EQUALS, ...)"""
    if len(args) != 2:
        raise ValueError("CQL array operators require two arguments")
    if not isinstance(args[1], list):
        args[1] = [args[1]]
        logging.warning(
            f"CQL2 array operator {op!r} requires an array literal, convert to list"
        )
    left_sql, left_params = compile_node(args[0])
    values = [_literal_value(value) for value in args[1]]
    placeholders = ", ".join("?" for _ in values)
    if op == "a_overlaps":
        sql = (
            f"EXISTS (SELECT 1 FROM json_each({left_sql}) AS array_item "
            f"WHERE array_item.value IN ({placeholders}))"
        )
        return sql, left_params + values
    if op == "a_contains":
        sql = (
            "NOT EXISTS (SELECT 1 FROM json_each(json_array("
            f"{placeholders})) AS expected_item "
            f"WHERE expected_item.value NOT IN (SELECT actual_item.value "
            f"FROM json_each({left_sql}) AS actual_item))"
        )
        return sql, values + left_params

    contained_sql = (
        f"({left_sql} IS NOT NULL AND NOT EXISTS "
        f"(SELECT 1 FROM json_each({left_sql}) AS actual_item "
        f"WHERE actual_item.value NOT IN ({placeholders})))"
    )
    contained_params = left_params + left_params + values
    if op == "a_containedby":
        return contained_sql, contained_params
    equals_expected_sql = (
        "NOT EXISTS (SELECT 1 FROM json_each(json_array("
        f"{placeholders})) AS expected_item "
        f"WHERE expected_item.value NOT IN (SELECT actual_item.value "
        f"FROM json_each({left_sql}) AS actual_item))"
    )
    return (
        f"({contained_sql} AND {equals_expected_sql})",
        contained_params + values + left_params,
    )


def _compile_temporal(op: str, args: list[Any]) -> tuple[str, list[Any]]:
    """process nodes with temporal operators (T_CONTAINS, T_OVERLAPS, <=, >, etc)"""
    if len(args) != 2:
        raise ValueError(f"CQL2 temporal operator {op!r} requires two arguments")
    left_sql, left_params = compile_node(args[0])
    temporal_value = args[1]
    if isinstance(temporal_value, dict) and set(temporal_value) == {"interval"}:
        interval = temporal_value["interval"]
        if not isinstance(interval, list) or len(interval) != 2:
            raise ValueError("CQL2 intervals must contain two endpoints")
        start, end = interval
        if start is not None:
            start = _literal_value(start)
        if end is not None:
            end = _literal_value(end)
        if op == "t_after":
            return (
                (f"({left_sql} > ?)", left_params + [end])
                if end is not None
                else ("(0)", [])
            )
        if op == "t_before":
            return (
                (f"({left_sql} < ?)", left_params + [start])
                if start is not None
                else ("(0)", [])
            )
        if op in {"t_during", "t_intersects", "t_overlaps"}:
            clauses: list[str] = []
            params: list[Any] = []
            if start is not None:
                clauses.append(f"({left_sql} >= ?)")
                params.extend(left_params)
                params.append(start)
            if end is not None:
                clauses.append(f"({left_sql} <= ?)")
                params.extend(left_params)
                params.append(end)
            return (
                ("(" + " AND ".join(clauses) + ")", params) if clauses else ("(1)", [])
            )
        if op == "t_disjoint":
            clauses = []
            params: list[Any] = []
            if start is not None:
                clauses.append(f"({left_sql} < ?)")
                params.extend(left_params)
                params.append(start)
            if end is not None:
                clauses.append(f"({left_sql} > ?)")
                params.extend(left_params)
                params.append(end)
            return (
                ("(" + " OR ".join(clauses) + ")", params) if clauses else ("(0)", [])
            )
        return "(0)", []

    timestamp = (
        temporal_value["timestamp"]
        if isinstance(temporal_value, dict) and set(temporal_value) == {"timestamp"}
        else _literal_value(temporal_value)
    )
    if op in _TEMPORAL_INSTANT_OPS:
        return f"({left_sql} {_TEMPORAL_INSTANT_OPS[op]} ?)", left_params + [timestamp]
    if op in _TEMPORAL_INSTANT_FALSE_OPS:
        return "(0)", []
    raise ValueError(f"Unsupported CQL2 temporal operator {op!r}")


def compile_node(node: Any) -> tuple[str, list[Any]]:
    """Compile a CQL2 JSON node into SQLite SQL and bound parameters."""
    # handle scalars and timestamps
    if not isinstance(node, dict):
        return "?", [_literal_value(node)]

    if set(node) == {"timestamp"}:
        return "?", [node["timestamp"]]

    # handle property keys used in the query
    if "property" in node:
        if set(node) != {"property"} or not isinstance(node["property"], str):
            raise ValueError(
                "A CQL2 property node must contain one string property name"
            )
        property_name = node["property"]
        if not property_name or "\x00" in property_name:
            raise ValueError("CQL2 property names cannot be empty or contain NUL")

        # handle properties which are table columns
        column = BASE_COLLECTION_TABLE_COLUMNS.get(property_name)
        if column is not None:
            return column, []

        # handle properties in 'content' column
        path = "$" + "".join(
            f".{orjson.dumps(part).decode()}" for part in property_name.split(".")
        )
        return "json_extract(content, ?)", [path]

    # handle several nodes combined with operators
    op = node.get("op")
    if not isinstance(op, str):
        raise ValueError(f"Invalid CQL2 node: {node!r}")
    op = op.lower()
    args = node.get("args")
    if not isinstance(args, list):
        raise ValueError(f"CQL2 operator {op!r} must have an args list")

    if op in {"and", "or", "not"}:
        return _compile_logical(op, args)

    if op in {*_COMPARISON_SQL, "between", "in", "isnull"}:
        return _compile_comparison(op, args)

    if op in {"casei", "accenti"}:
        return _compile_wrapper(op, args)

    if op in _ARITHMETIC_SQL:
        return _compile_arithmetic(op, args)

    if op in _SPATIAL_FUNCTIONS:
        return _compile_spatial(op, args)

    if op in _ARRAY_OPERATORS:
        return _compile_array(op, args)

    if op in _TEMPORAL_INSTANT_OPS or op in _TEMPORAL_INSTANT_FALSE_OPS:
        return _compile_temporal(op, args)

    raise ValueError(f"Unsupported CQL2 operator: {op}")


def cql2_json_to_sql(cql2_json: dict[str, Any]) -> tuple[str, list[Any]]:
    """Validate CQL2 JSON and return SQLite-compatible WHERE SQL and parameters."""
    validate_supported_ops(cql2_json)
    cql2.parse_json(orjson.dumps(cql2_json).decode())
    return compile_node(cql2_json)
