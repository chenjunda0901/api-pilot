"""导入器纯函数单元测试：Apifox 请求体解析、内容类型映射、统一解析入口。"""

import json

import pytest

from app.services.apifox_importer import (
    _content_type_to_body_type,
    _extract_body,
    _generate_default_from_schema,
    _parse_servers,
)
from app.services.uni_importer import _parse_json_or_yaml, _safe_json_list, _strip_bom


def test_generate_default_from_schema_nested():
    schema = {
        "type": "object",
        "properties": {
            "id": {"type": "integer"},
            "price": {"type": "number"},
            "on": {"type": "boolean"},
            "tags": {"type": "array"},
            "name": {},
        },
    }
    assert _generate_default_from_schema(schema) == {
        "id": 0,
        "price": 0.0,
        "on": False,
        "tags": [],
        "name": "",
    }
    assert _generate_default_from_schema(None) == ""


@pytest.mark.parametrize(
    ("content_type", "expected"),
    [
        ("application/json", "json"),
        ("application/x-www-form-urlencoded", "form-urlencoded"),
        ("multipart/form-data", "form-data"),
        ("application/xml", "xml"),
        ("text/plain", "raw"),
        ("application/octet-stream", "raw"),
    ],
)
def test_content_type_mapping(content_type, expected):
    assert _content_type_to_body_type(content_type) == expected


def test_extract_body_prefers_examples_then_data_then_schema():
    assert _extract_body({"type": "application/json", "examples": [{"value": '{"a":1}'}]})["content"] == '{"a":1}'
    assert _extract_body({"type": "application/json", "data": '{"b":2}'})["content"] == '{"b":2}'
    schema = {"type": "object", "properties": {"x": {"type": "integer"}}}
    body = _extract_body({"type": "application/json", "jsonSchema": schema})
    assert json.loads(body["content"]) == {"x": 0}


def test_extract_body_empty_form_uses_array_literal():
    assert _extract_body({"type": "multipart/form-data"})["content"] == "[]"
    assert _extract_body({"type": "application/json"})["content"] == ""
    assert _extract_body(None)["type"] == "none"


def test_parse_servers_filters_default_and_non_url():
    servers = [
        {"id": "default", "name": "https://ignore.me"},
        {"id": "dev", "name": "https://dev.api.com"},
        {"id": "bad", "name": "not-a-url"},
    ]
    result = _parse_servers(servers)
    assert [s["url"] for s in result] == ["https://dev.api.com"]


def test_strip_bom():
    assert _strip_bom("\ufeff{}") == "{}"
    assert _strip_bom("{}") == "{}"
    assert _strip_bom("") == ""


def test_safe_json_list_variants():
    assert _safe_json_list([1, 2]) == [1, 2]
    assert _safe_json_list('["a"]') == ["a"]
    assert _safe_json_list("not-json") == []
    assert _safe_json_list("") == []
    assert _safe_json_list(None) == []


def test_parse_json_or_yaml_json_and_yaml():
    assert _parse_json_or_yaml('{"a": 1}') == {"a": 1}
    assert _parse_json_or_yaml('{"a": 1}\n') == {"a": 1}
    assert _parse_json_or_yaml("a: 1\nb: two") == {"a": 1, "b": "two"}
    assert _parse_json_or_yaml('["x"]') == {"_raw_list": ["x"]}


def test_parse_json_or_yaml_rejects_empty_and_garbage():
    with pytest.raises(ValueError, match="文件内容为空"):
        _parse_json_or_yaml("   ")
    with pytest.raises(ValueError, match="无法解析文件"):
        _parse_json_or_yaml("{{{:::[[[")
