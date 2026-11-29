"""cURL 解析器与 JSONPath 服务单元测试。"""

import os

import pytest

os.environ.setdefault("API_PILOT_SECRET_KEY", "ci-test-secret-key")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./data/api_pilot_test.db")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("MOCK_ECOMMERCE_ENABLED", "false")

from app.services.curl_parser import parse_curl
from app.services.jsonpath import JSONPathError, JSONPathService


def test_parse_curl_post_json_multiline():
    raw = """
    curl -X POST 'https://api.example.com/v1/orders?dry_run=true' \\
      -H 'Content-Type: application/json' \\
      -H 'Authorization: Bearer token123' \\
      -d '{"item_id": 10, "qty": 2}'
    """
    parsed = parse_curl(raw)
    assert parsed.method == "POST"
    assert parsed.path == "/v1/orders"
    assert any(p["key"] == "dry_run" and p["value"] == "true" for p in parsed.params)
    assert any(h["key"] == "Authorization" and h["value"] == "Bearer token123" for h in parsed.headers)
    assert parsed.body["type"] == "json"
    assert '"item_id": 10' in parsed.body["content"]


def test_parse_curl_basic_auth_and_cookies():
    raw = 'curl -u admin:secret -b "sid=abc; theme=dark" https://api.example.com/profile'
    parsed = parse_curl(raw)
    assert parsed.method == "GET"
    assert parsed.auth["type"] == "basic"
    assert parsed.auth["username"] == "admin"
    assert parsed.auth["password"] == "secret"
    assert len(parsed.cookies) == 2


def test_jsonpath_service_extract_set_exists():
    jp = JSONPathService()
    payload = {"user": {"name": "Alice", "roles": ["admin", "qa"]}}

    assert jp.extract(payload, "$.user.roles[*]") == ["admin", "qa"]
    assert jp.extract_first(payload, "$.user.name") == "Alice"
    assert jp.extract_first(payload, "$.user.missing", default="N/A") == "N/A"
    assert jp.exists(payload, "$.user.name") is True
    assert jp.exists(payload, "$.user.missing") is False

    updated = jp.set_value(payload, "$.user.name", "Bob")
    assert updated["user"]["name"] == "Bob"
    assert payload["user"]["name"] == "Alice"  # 不修改原对象

    with pytest.raises(JSONPathError):
        jp.compile("")
