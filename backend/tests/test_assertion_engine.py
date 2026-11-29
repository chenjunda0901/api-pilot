"""断言引擎单元测试：覆盖 status / header / cookie / body / json / contains / regex / response_time / ReDoS 防护。"""

import os

os.environ.setdefault("API_PILOT_SECRET_KEY", "ci-test-secret-key")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./data/api_pilot_test.db")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("MOCK_ECOMMERCE_ENABLED", "false")

from app.services.executor.assertion_engine import (
    evaluate_assertion,
    jsonpath_get,
    run_assertions,
)


def test_jsonpath_get_basic():
    data = {"data": {"items": [{"id": 101, "name": "alpha"}, {"id": 102, "name": "beta"}]}}
    assert jsonpath_get(data, "$.data.items[0].id") == 101
    assert jsonpath_get(data, "$.data.items[1].name") == "beta"
    assert jsonpath_get(data, "$.data.missing") is None


def test_evaluate_status_assertions():
    passed, actual, _expected, diff = evaluate_assertion(
        {"type": "status", "operator": "eq", "value": 200},
        response_status=200,
        response_body={},
        response_headers={},
    )
    assert passed is True
    assert actual == 200
    assert diff is None

    # 字符串与数字智能对齐
    passed_str, *_ = evaluate_assertion(
        {"type": "status_code", "operator": "eq", "value": "200"},
        response_status=200,
        response_body={},
        response_headers={},
    )
    assert passed_str is True

    failed, actual_f, expected_f, diff_f = evaluate_assertion(
        {"type": "status", "operator": "eq", "value": 201},
        response_status=500,
        response_body={},
        response_headers={},
    )
    assert failed is False
    assert actual_f == 500
    assert expected_f == 201
    assert diff_f is not None


def test_evaluate_header_and_cookie():
    headers = {"content-type": "application/json", "X-Request-Id": "abc-123"}
    cookies = {"session_id": "xyz"}

    passed_h, *_ = evaluate_assertion(
        {"type": "header", "header": "Content-Type", "operator": "contains", "value": "json"},
        response_status=200,
        response_body={},
        response_headers=headers,
    )
    assert passed_h is True

    passed_c, *_ = evaluate_assertion(
        {"type": "cookie", "cookie": "session_id", "operator": "eq", "value": "xyz"},
        response_status=200,
        response_body={},
        response_headers=headers,
        response_cookies=cookies,
    )
    assert passed_c is True


def test_evaluate_body_jsonpath_and_numeric_operators():
    body = {"code": 0, "data": {"total": 42, "tags": ["fast", "reliable"]}}

    assert evaluate_assertion(
        {"type": "body", "path": "$.data.total", "operator": "gte", "value": 40},
        200,
        body,
        {},
    )[0] is True

    assert evaluate_assertion(
        {"type": "json_path", "path": "$.data.total", "operator": "lt", "value": 100},
        200,
        body,
        {},
    )[0] is True

    assert evaluate_assertion(
        {"type": "contains", "operator": "contains", "value": "reliable"},
        200,
        body,
        {},
    )[0] is True


def test_evaluate_regex_and_redos_protection():
    body = {"order_no": "ORD-20261129-001"}
    assert evaluate_assertion(
        {"type": "regex", "operator": "regex", "value": r"ORD-\d{8}-\d{3}"},
        200,
        body,
        {},
    )[0] is True

    # 超长正则应被 ReDoS 防护安全拒绝而不挂起
    long_pattern = "a" * 120
    passed, *_ = evaluate_assertion(
        {"type": "regex", "operator": "regex", "value": long_pattern},
        200,
        "a" * 120,
        {},
    )
    assert passed is False


def test_run_assertions_batch_with_duration_and_malformed_items():
    assertions = [
        {"type": "status", "operator": "eq", "value": 200},
        {"type": "response_time", "operator": "lt", "value": 500},
        "not-a-dict",  # 应跳过
        {"operator": "eq", "value": 1},  # 缺少 type 应跳过
    ]
    results = run_assertions(
        assertions,
        response_status=200,
        response_body={"ok": True},
        response_headers={},
        duration=120.5,
    )
    assert len(results) == 2
    assert all(r["passed"] for r in results)
    assert results[1]["actual"] == 120.5
