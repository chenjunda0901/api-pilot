"""importers 包单元测试：OpenAPI 3 / Swagger 2 / HAR 解析与 $ref 解析、基类工具。"""

import pytest

from app.services.importers.base_importer import BaseApiImporter
from app.services.importers.har_importer import (
    _extract_response_info,
    _parse_har_headers,
    _parse_har_post_data,
    _parse_har_query_string,
    parse_har,
)
from app.services.importers.openapi_importer import (
    _extract_parameters,
    _extract_request_body,
    _extract_responses,
    _resolve_ref,
    _resolve_refs_deep,
    parse_openapi_3,
)
from app.services.importers.swagger2_importer import (
    _build_body_from_swagger,
    _extract_swagger_parameters,
    _extract_swagger_responses,
    parse_swagger2,
)

SPEC = {
    "openapi": "3.0.0",
    "info": {"title": "Shop API", "version": "2.0"},
    "components": {
        "schemas": {
            "Item": {
                "type": "object",
                "properties": {"id": {"type": "integer"}, "name": {"type": "string"}},
            },
            "ItemList": {"type": "array", "items": {"$ref": "#/components/schemas/Item"}},
        },
        "securitySchemes": {"bearerAuth": {"type": "http", "scheme": "bearer"}},
        "parameters": {
            "PageParam": {"name": "page", "in": "query", "schema": {"type": "integer"}}
        },
    },
    "security": [{"bearerAuth": []}],
    "paths": {
        "/items": {
            "get": {
                "summary": "List items",
                "tags": ["items"],
                "parameters": [
                    {"$ref": "#/components/parameters/PageParam"},
                    {"name": "q", "in": "query", "schema": {"type": "string"}},
                    {"name": "X-Trace", "in": "header", "schema": {"type": "string"}},
                ],
                "responses": {
                    "200": {
                        "description": "ok",
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/ItemList"}
                            }
                        },
                    },
                    "404": {"description": "not found"},
                },
            },
            "post": {
                "summary": "Create item",
                "tags": ["items"],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {"$ref": "#/components/schemas/Item"},
                            "example": {"id": 1, "name": "a"},
                        }
                    },
                },
                "responses": {"201": {"description": "created"}},
            },
        },
        "/items/{itemId}": {
            "parameters": [
                {"name": "itemId", "in": "path", "required": True, "schema": {"type": "integer"}}
            ],
            "put": {"summary": "Replace", "responses": {"200": {"description": "ok"}}},
            "patch": {"summary": "Patch", "responses": {"200": {"description": "ok"}}},
            "delete": {"summary": "Remove", "responses": {"204": {"description": "gone"}}},
            "parameters_extra": "ignored",
        },
        "/health": {"get": {"responses": {"200": {"description": "ok"}}}},
    },
}


def test_resolve_ref_local_and_missing():
    assert _resolve_ref(SPEC, "#/components/schemas/Item")["type"] == "object"
    # 不存在的引用返回空 dict（不抛异常）
    assert _resolve_ref(SPEC, "#/components/schemas/Nope") == {}


def test_resolve_refs_deep_expands_and_limits_depth():
    out = _resolve_refs_deep({"$ref": "#/components/schemas/Item"}, SPEC)
    assert out["type"] == "object"
    assert _resolve_refs_deep(42, SPEC) == 42
    assert _resolve_refs_deep("s", SPEC) == "s"
    nested = {"a": {"$ref": "#/components/schemas/ItemList"}}
    out2 = _resolve_refs_deep(nested, SPEC)
    assert out2["a"]["type"] == "array"


def test_extract_parameters_splits_kinds():
    op = SPEC["paths"]["/items"]["get"]
    query, headers, path = _extract_parameters(op, [], SPEC)
    names_q = {p["key"] for p in query}
    assert "page" in names_q and "q" in names_q
    assert {h["key"] for h in headers} == {"X-Trace"}
    assert path == []


def test_extract_request_body_json():
    body = _extract_request_body(SPEC["paths"]["/items"]["post"]["requestBody"], SPEC)
    assert body["type"] == "json"
    assert _extract_request_body(None, SPEC)["type"] == "none"


def test_extract_responses_picks_success():
    schema, examples = _extract_responses(SPEC["paths"]["/items"]["get"]["responses"], SPEC)
    assert schema is not None
    assert isinstance(examples, list)
    empty_schema, empty_examples = _extract_responses(None, SPEC)
    assert empty_schema is None and empty_examples == []


def test_parse_openapi_3_full():
    categories, apis, name = parse_openapi_3(SPEC)
    assert name == "Shop API"
    assert len(apis) == 6  # get/post items + put/patch/delete + health
    assert any(c["name"] == "items" for c in categories)
    by_key = {(a["method"], a["path"]): a for a in apis}
    assert ("GET", "/items") in by_key
    assert ("DELETE", "/items/{itemId}") in by_key
    get_api = by_key[("GET", "/items")]
    assert {p["key"] for p in get_api["params"]} >= {"page", "q"}


def test_parse_openapi_3_invalid_paths():
    assert parse_openapi_3({"info": {"title": "x"}, "paths": []}) == ([], [], "x")
    categories, apis, _name = parse_openapi_3({})
    assert apis == [] and categories == []


SWAGGER = {
    "swagger": "2.0",
    "info": {"title": "Legacy API", "version": "1.0"},
    "host": "api.example.com",
    "basePath": "/v1",
    "schemes": ["https"],
    "definitions": {
        "Widget": {
            "type": "object",
            "properties": {"size": {"type": "integer"}, "label": {"type": "string"}},
        }
    },
    "parameters": {
        "LimitParam": {"name": "limit", "in": "query", "type": "integer"}
    },
    "paths": {
        "/widgets": {
            "get": {
                "summary": "List widgets",
                "tags": ["widgets"],
                "parameters": [
                    {"$ref": "#/parameters/LimitParam"},
                    {"name": "filter", "in": "query", "type": "string"},
                ],
                "responses": {
                    "200": {
                        "description": "ok",
                        "schema": {"type": "array", "items": {"$ref": "#/definitions/Widget"}},
                    }
                },
            },
            "post": {
                "summary": "Create widget",
                "tags": ["widgets"],
                "parameters": [
                    {
                        "name": "widget",
                        "in": "body",
                        "schema": {"$ref": "#/definitions/Widget"},
                    },
                    {"name": "dry", "in": "query", "type": "boolean"},
                ],
                "responses": {"201": {"description": "created"}},
            },
        },
        "/widgets/{wid}": {
            "get": {
                "summary": "Get widget",
                "parameters": [
                    {"name": "wid", "in": "path", "required": True, "type": "string"}
                ],
                "responses": {"200": {"description": "ok"}},
            }
        },
    },
}


def test_swagger_parameters_and_body():
    op = SWAGGER["paths"]["/widgets"]["post"]
    query, _headers, _path, _body = _extract_swagger_parameters(op, [], SWAGGER)
    assert {p["key"] for p in query} == {"dry"}
    built = _build_body_from_swagger(op["parameters"][0], op, SWAGGER)
    assert built["type"] == "json"
    assert _build_body_from_swagger(None, op, SWAGGER) == {"type": "none", "content": ""}


def test_swagger_responses():
    schema, _examples = _extract_swagger_responses(
        SWAGGER["paths"]["/widgets"]["get"]["responses"], SWAGGER
    )
    assert schema is not None
    empty_schema, empty_examples = _extract_swagger_responses(None, SWAGGER)
    assert empty_schema is None and empty_examples == []


def test_parse_swagger2_full():
    _categories, apis, name = parse_swagger2(SWAGGER)
    assert name == "Legacy API"
    assert len(apis) == 3
    methods = {(a["method"], a["path"]) for a in apis}
    assert ("GET", "/widgets") in methods
    assert ("POST", "/widgets") in methods
    assert ("GET", "/widgets/{wid}") in methods


def test_parse_swagger2_empty():
    _categories, apis, _name = parse_swagger2({})
    assert apis == []


HAR_DATA = {
    "log": {
        "creator": {"name": "Chrome DevTools"},
        "entries": [
            {
                "request": {
                    "method": "GET",
                    "url": "https://api.example.com/users?page=2",
                    "headers": [{"name": "Accept", "value": "application/json"}],
                    "queryString": [{"name": "page", "value": "2"}],
                },
                "response": {
                    "status": 200,
                    "content": {"mimeType": "application/json", "text": "[]"},
                },
            },
            {
                "request": {
                    "method": "POST",
                    "url": "https://api.example.com/users",
                    "headers": [{"name": "Content-Type", "value": "application/json"}],
                    "queryString": [],
                    "postData": {"mimeType": "application/json", "text": "{\"name\": \"n\"}"},
                },
                "response": {"status": 201, "content": {"mimeType": "application/json"}},
            },
            {
                # 与第一条同 method+path，应去重并更新
                "request": {
                    "method": "GET",
                    "url": "https://api.example.com/users?page=3",
                    "headers": [{"name": "Accept", "value": "text/html"}],
                    "queryString": [{"name": "page", "value": "3"}],
                },
                "response": {"status": 200, "content": {}},
            },
            {
                "request": {
                    "method": "GET",
                    "url": "https://other.example.org/ping",
                    "headers": [],
                    "queryString": [],
                },
                "response": {"status": 200, "content": {}},
            },
        ],
    }
}


def test_har_helpers():
    assert _parse_har_headers([{"name": "A", "value": "1"}]) == [
        {"key": "A", "value": "1", "enabled": True}
    ]
    assert _parse_har_query_string([{"name": "q", "value": "x"}])[0]["key"] == "q"
    assert _parse_har_post_data(None) == {"type": "none", "content": ""}
    body = _parse_har_post_data({"mimeType": "application/json", "text": "{}"})
    assert body["type"] == "json"
    form = _parse_har_post_data(
        {
            "mimeType": "application/x-www-form-urlencoded",
            "params": [{"name": "a", "value": "1"}],
        }
    )
    assert form["type"] in ("form-urlencoded", "form-data", "raw", "json")
    info = _extract_response_info({"status": 404, "content": {"mimeType": "text/plain"}})
    assert info["status"] == 404
    assert _extract_response_info(None) == {}


def test_parse_har_dedup_and_grouping():
    categories, apis, name, cases = parse_har(HAR_DATA)
    assert name == "Chrome DevTools"
    assert len(apis) == 3  # GET /users 去重
    hosts = {c["name"] for c in categories}
    assert any("api.example.com" in h for h in hosts)
    assert any("other.example.org" in h for h in hosts)
    assert isinstance(cases, list)


def test_parse_har_invalid():
    _categories, apis, _name, cases = parse_har({"log": {"entries": "nope"}})
    assert apis == [] and cases == []
    _categories, apis, _name, cases = parse_har({})
    assert apis == []


class _DummyImporter(BaseApiImporter):
    async def import_data(self, project_id, raw_data, **options):
        return dict(self.stats)


def test_base_importer_helpers():
    imp = _DummyImporter(db=None)
    assert imp._parse_json('{"a": 1}') == {"a": 1}
    with pytest.raises(ValueError):
        imp._parse_json("{bad json")
    merged = imp._merge_variables(
        [{"key": "a", "value": "1"}, {"key": "b", "value": "2"}],
        [{"key": "b", "value": "3"}, {"key": "c", "value": "4"}],
    )
    keys = [v["key"] for v in merged]
    assert keys.count("b") == 1 and "c" in keys
