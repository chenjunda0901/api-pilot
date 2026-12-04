"""AssertionRunner 单元测试：6 类断言（jsonpath/jsonschema/regex/duration/header/cookie）。

该运行器服务于用例执行路径（test_runner），此前仅被整链路少量覆盖。
"""

from types import SimpleNamespace

import pytest

from app.services.assertion_runner import AssertionRunner

pytestmark = pytest.mark.asyncio


def make_response(body=None, status=200, headers=None, cookies=None):
    """模拟 httpx.Response 的断言运行器所用接口：.json() / .headers / .cookies。"""
    resp = SimpleNamespace(
        status_code=status,
        headers=headers or {},
        cookies=cookies or {},
    )
    resp.json = lambda: body
    return resp


@pytest.fixture()
def runner():
    return AssertionRunner()


async def test_jsonpath_assertions(runner):
    resp = make_response(body={"data": {"id": 7, "tags": ["a", "b"]}})
    results = await runner.run(
        resp,
        [
            {"assertion_type": "jsonpath", "expression": "$.data.id", "operator": "eq", "expected_value": "7"},
            {"assertion_type": "jsonpath", "expression": "$.data.id", "operator": "gt", "expected_value": "10"},
            {"assertion_type": "jsonpath", "expression": "$.missing", "operator": "eq", "expected_value": "x"},
        ],
    )
    assert [r.passed for r in results] == [True, False, False]
    assert results[0].actual_value == 7


async def test_jsonschema_assertion(runner):
    resp = make_response(body={"name": "n", "age": 3})
    schema = '{"type": "object", "required": ["name"], "properties": {"age": {"type": "integer"}}}'
    ok = await runner.run(
        resp,
        [{"assertion_type": "jsonschema", "expression": "", "operator": "eq", "expected_value": schema}],
    )
    assert ok[0].passed is True
    bad = await runner.run(
        make_response(body={"age": "x"}),
        [{"assertion_type": "jsonschema", "expression": "", "operator": "eq", "expected_value": schema}],
    )
    assert bad[0].passed is False


async def test_regex_assertion(runner):
    resp = make_response(body="order id: ORD-2026-001 done")
    results = await runner.run(
        resp,
        [
            {"assertion_type": "regex", "expression": r"ORD-\d+-\d+", "operator": "exists", "expected_value": ""},
            {"assertion_type": "regex", "expression": r"ZZZ-\d+", "operator": "exists", "expected_value": ""},
            {"assertion_type": "regex", "expression": r"ORD-\d+-\d+", "operator": "eq", "expected_value": "ORD-2026-001"},
        ],
    )
    assert [r.passed for r in results] == [True, False, True]


async def test_duration_assertion(runner):
    results = await runner.run(
        make_response(),
        [
            {"assertion_type": "duration", "expression": "", "operator": "lt", "expected_value": "500"},
            {"assertion_type": "duration", "expression": "", "operator": "gt", "expected_value": "500"},
        ],
        duration_ms=120.0,
    )
    assert [r.passed for r in results] == [True, False]


async def test_header_and_cookie_assertions(runner):
    resp = make_response(
        headers={"Content-Type": "application/json", "X-Total": "5"},
        cookies={"session": "abc"},
    )
    results = await runner.run(
        resp,
        [
            {"assertion_type": "header", "expression": "Content-Type", "operator": "contains", "expected_value": "json"},
            {"assertion_type": "header", "expression": "X-Total", "operator": "gt", "expected_value": "3"},
            {"assertion_type": "header", "expression": "X-Missing", "operator": "eq", "expected_value": "5"},
            {"assertion_type": "cookie", "expression": "session", "operator": "eq", "expected_value": "abc"},
        ],
    )
    assert [r.passed for r in results] == [True, True, False, True]


async def test_unknown_type_and_disabled(runner):
    results = await runner.run(
        make_response(body={}),
        [
            {"assertion_type": "nope", "expression": "", "operator": "eq", "expected_value": ""},
            {"assertion_type": "jsonpath", "expression": "$.a", "operator": "eq", "expected_value": "1", "enabled": False},
        ],
    )
    assert len(results) == 1  # disabled 被跳过
    assert results[0].passed is False
    assert "不支持" in (results[0].error or "")


async def test_status_via_objects(runner):
    """断言以 ORM 对象（属性访问）传入时同样工作。"""
    a = SimpleNamespace(
        id=1,
        assertion_type="jsonpath",
        expression="$.v",
        operator="eq",
        expected_value="2",
        enabled=1,
    )
    results = await runner.run(make_response(body={"v": 2}), [a])
    assert results[0].passed is True
    assert results[0].assertion_id == 1
