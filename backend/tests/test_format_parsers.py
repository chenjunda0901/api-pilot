"""format_parsers 单元测试：格式检测与各格式解析器的结构契约。

只断言解析器的公开契约（返回三元组、api 字典关键字段、方法/路径归一化），
不断言内部实现细节。
"""

import pytest

from app.services.format_parsers import (
    ConflictStrategy,
    ImportFormat,
    _body_type,
    _detect_apifox_project,
    _extract_body,
    _generate_default_from_schema,
    _parse_apifox_api,
    _parse_apipost,
    _parse_bruno,
    _parse_curl,
    _parse_eolink,
    _parse_general_json,
    _parse_har,
    _parse_openapi_spec,
    _parse_postman_collection,
    _parse_yapi,
    detect_format,
    extract_variable_references,
)

API_KEYS = {
    "name",
    "method",
    "path",
    "headers",
    "params",
    "body",
    "auth_type",
    "status",
}


def assert_api_shape(api):
    assert API_KEYS <= set(api.keys())
    assert api["method"] in {
        "GET",
        "POST",
        "PUT",
        "DELETE",
        "PATCH",
        "HEAD",
        "OPTIONS",
    }
    assert isinstance(api["headers"], list)
    assert isinstance(api["params"], list)
    assert isinstance(api["body"], dict)


# ---------------------------------------------------------------------------
# 格式检测
# ---------------------------------------------------------------------------


def test_detect_apifox_project_variants():
    assert _detect_apifox_project({"apifoxProject": "1.0.0"}) is True
    assert _detect_apifox_project({"$schema": {"app": "apifox"}}) is True
    assert _detect_apifox_project({"apiCollection": []}) is True
    assert _detect_apifox_project({"foo": 1}) is False
    assert _detect_apifox_project("not-a-dict") is False


def test_detect_format_priority():
    assert detect_format({"apifoxProject": "1.0.0"}) is ImportFormat.APIFOX_PROJECT
    assert detect_format({"apiItems": []}) is ImportFormat.APIFOX_COLLECTION
    postman = {
        "info": {"schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
        "item": [],
    }
    assert detect_format(postman) is ImportFormat.POSTMAN
    assert detect_format({"openapi": "3.0.0", "paths": {}}) is ImportFormat.OPENAPI
    assert detect_format({"swagger": "2.0", "paths": {}}) in (
        ImportFormat.OPENAPI,
        ImportFormat.SWAGGER,
    )
    assert detect_format({"projectName": "x", "apiList": []}) is ImportFormat.EOLINK


def test_detect_format_unknown_for_empty():
    assert detect_format({}) in (ImportFormat.UNKNOWN, ImportFormat.GENERAL_JSON)


def test_conflict_strategy_values():
    assert ConflictStrategy.UPDATE.value == "update"
    assert ConflictStrategy.SKIP.value == "skip"


# ---------------------------------------------------------------------------
# 辅助函数
# ---------------------------------------------------------------------------


def test_body_type_mapping():
    assert _body_type("application/json") == "json"
    assert _body_type("application/x-www-form-urlencoded") == "form-urlencoded"
    assert _body_type("text/plain") == "raw"


def test_generate_default_from_schema_types():
    assert _generate_default_from_schema({"type": "integer"}) == 0
    assert _generate_default_from_schema({"type": "string"}) == ""
    assert _generate_default_from_schema({"type": "boolean"}) is False
    assert _generate_default_from_schema({"type": "array"}) == []
    assert _generate_default_from_schema(None) == ""
    out = _generate_default_from_schema(
        {"type": "object", "properties": {"a": {"type": "integer"}}}
    )
    assert out == {"a": 0}


def test_extract_body_json_and_none():
    assert _extract_body(None) == {"type": "none", "content": ""}
    body = _extract_body({"mode": "raw", "raw": "{}", "options": {"raw": {"language": "json"}}})
    assert body["type"] in ("json", "raw")


def test_extract_variable_references():
    assert extract_variable_references("http://{{host}}/{{version}}/users") == [
        "host",
        "version",
    ]
    assert extract_variable_references("no vars here") == []
    assert extract_variable_references("") == []


# ---------------------------------------------------------------------------
# Postman
# ---------------------------------------------------------------------------

POSTMAN = {
    "info": {"name": "Demo Collection", "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
    "item": [
        {
            "name": "Users",
            "item": [
                {
                    "name": "List users",
                    "request": {
                        "method": "get",
                        "header": [{"key": "Accept", "value": "application/json"}],
                        "url": {
                            "raw": "https://api.example.com/users?page=1",
                            "query": [{"key": "page", "value": "1"}],
                        },
                    },
                },
                {
                    "name": "Create user",
                    "request": {
                        "method": "POST",
                        "header": [],
                        "url": "https://api.example.com/users",
                        "body": {"mode": "raw", "raw": "{\"name\": \"a\"}"},
                        "auth": {"type": "bearer"},
                    },
                },
            ],
        },
        {
            "name": "Ping",
            "request": {"method": "FETCH", "url": "https://api.example.com/ping"},
        },
    ],
}


def test_parse_postman_collection():
    categories, apis, name = _parse_postman_collection(POSTMAN)
    assert name == "Demo Collection"
    assert len(categories) == 1 and categories[0]["name"] == "Users"
    assert len(apis) == 3
    for api in apis:
        assert_api_shape(api)
    list_api = apis[0]
    assert list_api["method"] == "GET"  # 小写归一化
    assert list_api["headers"][0]["key"] == "Accept"
    assert list_api["params"][0]["key"] == "page"
    assert apis[1]["auth_type"] == "bearer"
    assert apis[2]["method"] == "GET"  # 非法方法回退 GET


def test_parse_postman_empty():
    categories, apis, name = _parse_postman_collection({})
    assert categories == [] and apis == [] and name == ""


# ---------------------------------------------------------------------------
# OpenAPI（format_parsers 内部实现）
# ---------------------------------------------------------------------------

OPENAPI = {
    "openapi": "3.0.0",
    "info": {"title": "Pet Store", "version": "1.0"},
    "servers": [{"url": "https://api.example.com/v1"}],
    "paths": {
        "/pets": {
            "get": {
                "summary": "List pets",
                "tags": ["pets"],
                "parameters": [
                    {"name": "limit", "in": "query", "schema": {"type": "integer"}}
                ],
                "responses": {"200": {"description": "ok"}},
            },
            "post": {
                "summary": "Create pet",
                "tags": ["pets"],
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "properties": {"name": {"type": "string"}},
                            }
                        }
                    }
                },
                "responses": {"201": {"description": "created"}},
            },
        },
        "/pets/{id}": {
            "parameters": [
                {"name": "id", "in": "path", "required": True, "schema": {"type": "integer"}}
            ],
            "delete": {"summary": "Delete pet", "responses": {"204": {"description": "gone"}}},
        },
    },
}


def test_parse_openapi_spec():
    categories, apis, name = _parse_openapi_spec(OPENAPI)
    assert len(apis) == 3
    for api in apis:
        assert_api_shape(api)
    methods = {(a["method"], a["path"]) for a in apis}
    assert ("GET", "/pets") in methods
    assert ("POST", "/pets") in methods
    assert ("DELETE", "/pets/{id}") in methods


def test_parse_openapi_empty():
    categories, apis, name = _parse_openapi_spec({})
    assert apis == []


# ---------------------------------------------------------------------------
# YAPI / Eolink / Apipost / Bruno
# ---------------------------------------------------------------------------


def test_parse_yapi_menu_structure():
    data = {
        "project": {"name": "YAPI Demo"},
        "menu": [
            {
                "name": "用户",
                "_id": 11,
                "list": [
                    {
                        "title": "获取用户",
                        "method": "get",
                        "path": "/user/get",
                        "_id": 101,
                        "req_headers": [{"name": "Token", "value": "x"}],
                        "req_params": [{"name": "id", "value": "1"}],
                    }
                ],
            }
        ],
    }
    categories, apis, name = _parse_yapi(data)
    assert name == "YAPI Demo"
    assert len(categories) == 1
    assert len(apis) == 1
    assert_api_shape(apis[0])
    assert apis[0]["method"] == "GET"
    assert apis[0]["headers"][0]["key"] == "Token"


def test_parse_yapi_top_level_list_and_bad_method():
    data = {"list": [{"title": "t", "method": "FETCH", "path": "http://h:1/a/b"}]}
    _, apis, _ = _parse_yapi(data)
    assert len(apis) == 1
    assert apis[0]["method"] == "GET"
    assert apis[0]["path"] == "/a/b"  # 完整 URL 只取 path


def test_parse_eolink():
    data = {
        "projectName": "Eolink Demo",
        "apiList": [
            {
                "apiName": "查询订单",
                "apiProtocol": "post",
                "apiURI": "/order/query",
                "apiRequestParams": {
                    "header": [{"name": "X-Key", "value": "v"}],
                    "query": [{"name": "page", "value": "1"}],
                },
                "apiRequestParam": {"id": 1},
            }
        ],
    }
    _, apis, name = _parse_eolink(data)
    assert name == "Eolink Demo"
    assert len(apis) == 1
    assert_api_shape(apis[0])
    assert apis[0]["method"] == "POST"
    assert apis[0]["body"]["type"] == "json"


def test_parse_apipost():
    data = {
        "projectInfo": {"name": "Apipost Demo"},
        "collections": [
            {
                "name": "认证",
                "id": "c1",
                "apiList": [
                    {
                        "name": "登录",
                        "method": "post",
                        "url": "/auth/login",
                        "headers": [{"key": "Content-Type", "value": "application/json"}],
                        "params": [],
                        "body": {"username": "a"},
                    }
                ],
            }
        ],
    }
    categories, apis, name = _parse_apipost(data)
    assert name == "Apipost Demo"
    assert len(categories) == 1
    assert len(apis) >= 1
    assert_api_shape(apis[0])
    assert apis[0]["method"] == "POST"


def test_parse_bruno():
    data = {
        "name": "Bruno Demo",
        "collections": [
            {"name": "Health", "method": "get", "url": "/health", "headers": [], "query": []}
        ],
    }
    _, apis, name = _parse_bruno(data)
    assert len(apis) >= 1
    assert_api_shape(apis[0])
    assert apis[0]["method"] == "GET"


# ---------------------------------------------------------------------------
# HAR / cURL / 通用 JSON
# ---------------------------------------------------------------------------

HAR = {
    "log": {
        "entries": [
            {
                "request": {
                    "method": "POST",
                    "url": "https://api.example.com/login?from=web",
                    "headers": [{"name": "Content-Type", "value": "application/json"}],
                    "queryString": [{"name": "from", "value": "web"}],
                    "postData": {"mimeType": "application/json", "text": "{\"u\":1}"},
                },
                "response": {"status": 200, "content": {"mimeType": "application/json"}},
            }
        ]
    }
}


def test_parse_har():
    _, apis, _ = _parse_har(HAR)
    assert len(apis) == 1
    assert_api_shape(apis[0])
    assert apis[0]["method"] == "POST"
    assert apis[0]["path"].endswith("/login")


def test_parse_har_empty():
    _, apis, _ = _parse_har({})
    assert apis == []


def test_parse_curl_basic():
    text = "curl -X POST https://api.example.com/login -H 'Content-Type: application/json' -d '{\"u\": 1}'"
    _, apis, _ = _parse_curl(text)
    assert len(apis) == 1
    assert apis[0]["method"] == "POST"
    assert "login" in apis[0]["path"]


def test_parse_curl_get_default():
    _, apis, _ = _parse_curl("curl https://api.example.com/ping")
    assert len(apis) == 1
    assert apis[0]["method"] == "GET"


def test_parse_general_json_list():
    data = {
        "apis": [
            {"name": "A", "method": "get", "url": "/a"},
            {"name": "B", "method": "post", "path": "/b"},
            {"name": "bad"},
        ]
    }
    _, apis, _ = _parse_general_json(data)
    assert len(apis) >= 2
    for api in apis:
        assert_api_shape(api)


def test_parse_apifox_api_minimal_node():
    node = {
        "name": "Get thing",
        "api": {
            "method": "get",
            "path": "/things",
            "parameters": {},
            "requestBody": {},
        },
    }
    api = _parse_apifox_api(node, "Get thing", "af_1")
    if api is not None:
        assert_api_shape(api)
