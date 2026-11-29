"""请求构建器单元测试：URL 组装、Header 合并、Body 解析、路径遍历与 SSRF 防护。"""

import json
import os

import pytest

os.environ.setdefault("API_PILOT_SECRET_KEY", "ci-test-secret-key")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./data/api_pilot_test.db")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("MOCK_ECOMMERCE_ENABLED", "false")

from app.services.executor.request_builder import (
    _validate_file_path,
    build_headers,
    build_url,
    parse_body,
)


def test_build_url_with_path_and_query_vars():
    url = build_url(
        base_url="http://localhost:5000",
        path="/api/v1/users/{user_id}/orders/{{order_id}}",
        query_params=[
            {"key": "page", "value": "{{page}}", "enabled": True},
            {"key": "disabled_param", "value": "1", "enabled": False},
        ],
        variables={"user_id": "42", "order_id": "99", "page": "2"},
    )
    assert url == "http://localhost:5000/api/v1/users/42/orders/99?page=2"


def test_build_url_rejects_disallowed_external_host():
    with pytest.raises(ValueError, match="SSRF"):
        build_url(
            base_url="http://169.254.169.254",
            path="/latest/meta-data/",
            query_params=[],
            variables={},
        )


def test_build_headers_merges_env_and_step():
    headers = build_headers(
        step_headers=[
            {"key": "Authorization", "value": "Bearer {{token}}", "enabled": True},
            {"key": "X-Skip", "value": "nope", "enabled": False},
        ],
        env_headers=[
            {"key": "X-Env", "value": "staging", "enabled": True},
            {"key": "Authorization", "value": "Bearer old", "enabled": True},
        ],
        variables={"token": "fresh-token"},
    )
    assert headers["X-Env"] == "staging"
    assert headers["Authorization"] == "Bearer fresh-token"
    assert "X-Skip" not in headers


def test_parse_body_variants():
    assert parse_body("", {}) == (None, None, None)
    assert parse_body(json.dumps({"type": "none", "content": ""}), {}) == (None, None, None)

    json_body = json.dumps({"type": "json", "content": '{"id": {{id}}}'})
    body_send, data_send, files_send = parse_body(json_body, {"id": 7})
    assert body_send == '{"id": 7}'
    assert data_send is None
    assert files_send is None

    form_body = json.dumps(
        {
            "type": "x-www-form-urlencoded",
            "content": [{"key": "name", "value": "{{user}}", "enabled": True}],
        }
    )
    body_send, data_send, files_send = parse_body(form_body, {"user": "alice"})
    assert body_send is None
    assert data_send == {"name": "alice"}
    assert files_send is None


def test_validate_file_path_blocks_traversal():
    with pytest.raises(ValueError):
        _validate_file_path("../../etc/passwd")

    with pytest.raises(ValueError):
        _validate_file_path("%2e%2e/secret.txt")
