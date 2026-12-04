"""执行引擎子模块单元测试：脚本执行器辅助函数、条件求值、报告构建、变量上下文。"""

import pytest

from app.services.executor import script_executor as se
from app.services.executor.condition_eval import evaluate_condition
from app.services.executor.report_builder import (
    _join_script_output,
    merge_persisted_vars,
    sanitize_error_message,
)
from app.services.executor.variable_context import build_variables


# ---------------------------------------------------------------------------
# script_executor 纯函数
# ---------------------------------------------------------------------------


def test_js_escape():
    assert se._js_escape('a"b') == 'a\\"b'
    assert se._js_escape("a\\b") == "a\\\\b"
    assert se._js_escape("line1\nline2") == "line1\\nline2"
    assert se._js_escape("") == ""


def test_build_pm_js_contains_api_surface():
    js = se._build_pm_js()
    assert "pm" in js
    assert "variables" in js


def test_create_request_obj_shape():
    js = se._create_request_obj(
        method="POST",
        path="/x",
        headers=[{"key": "A", "value": "1"}],
        params=[{"key": "q", "value": "v"}],
        body={"type": "json", "content": "{}"},
        auth={},
    )
    assert isinstance(js, str) and "POST" in js


def test_create_response_obj_shape():
    js = se._create_response_obj(
        {"response_status": 201, "response_body": "{\"ok\": true}", "response_headers": {}}
    )
    assert isinstance(js, str) and "201" in js


@pytest.mark.asyncio
async def test_execute_post_script_empty_and_extract():
    assert await se.execute_post_script("", {}, {}) == {}
    result = await se.execute_post_script(
        "pm.variables.set('token', 'abc');",
        {"response_status": 200, "response_body": "{}", "response_headers": {}},
        {},
    )
    assert isinstance(result, dict)
    if "extracted" in result:
        assert result["extracted"].get("token") == "abc"


@pytest.mark.asyncio
async def test_execute_pre_script_empty():
    out = await se.execute_pre_script("", "GET", "/x", [], [], {}, {}, {})
    assert out is None


def test_get_js_engine_available():
    engine, name = se._get_js_engine()
    assert name in ("quickjs", "js2py")


# ---------------------------------------------------------------------------
# condition_eval
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("expr", "variables", "expected"),
    [
        ("count > 3", {"count": 5}, True),
        ("count > 3", {"count": 2}, False),
        ("name == 'ok'", {"name": "ok"}, True),
        ("a and b", {"a": True, "b": False}, False),
        ("a or b", {"a": False, "b": True}, True),
        ("x >= 10 and y < 5", {"x": 10, "y": 4}, True),
        ("missing > 1", {}, False),  # 未定义变量 → False 不抛
        ("", {"a": 1}, False),
        ("not a", {"a": False}, True),
        ("len(a) > 1", {"a": [1, 2]}, False),  # 禁止函数调用
        ("a.__class__", {"a": 1}, False),  # 禁止属性/类型逃逸
    ],
)
def test_evaluate_condition(expr, variables, expected):
    assert evaluate_condition(expr, variables) is expected


def test_evaluate_condition_non_string():
    assert evaluate_condition(None, {}) is False
    assert evaluate_condition(123, {}) is False


# ---------------------------------------------------------------------------
# report_builder
# ---------------------------------------------------------------------------


def test_sanitize_error_message_masks_details():
    # 脱敏契约：只保留异常类型，原始消息（含路径/连接串）不得落入报告
    out = sanitize_error_message(RuntimeError("connect to /var/db.sock failed"))
    assert out.startswith("RuntimeError:")
    assert "/var/db.sock" not in out


def test_join_script_output():
    result = {"pre_script_log": "hello", "post_script_log": "world"}
    out = _join_script_output(result, "", "log")
    assert "hello" in out and "world" in out
    assert _join_script_output({}, "", "log") is None


def test_merge_persisted_vars_updates_in_place():
    existing = [{"key": "a", "value": "1"}, {"key": "b", "value": "2"}]
    merge_persisted_vars(existing, {"b": "22", "c": "3"})
    by_key = {v["key"]: v["value"] for v in existing}
    assert by_key["b"] == "22"
    assert by_key["a"] == "1"


# ---------------------------------------------------------------------------
# variable_context（异步，内存 sqlite）
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_build_variables_env_only():
    from app.models.environment import Environment

    env = Environment(
        name="dev",
        project_id=1,
        variables='[{"key": "host", "value": "example.com"}, {"key": "empty", "value": ""}, {"nokey": 1}]',
    )
    out = await build_variables(db=None, env=env, project_id=None)
    assert out["host"] == "example.com"
    assert "nokey" not in out


@pytest.mark.asyncio
async def test_build_variables_preloaded_globals_and_env_override():
    from app.models.environment import Environment

    env = Environment(
        name="prod",
        project_id=1,
        variables='[{"key": "host", "value": "prod.example.com"}]',
    )
    out = await build_variables(
        db=None,
        env=env,
        project_id=9,
        preloaded_globals={"host": "global.example.com", "region": "cn"},
    )
    assert out["host"] == "prod.example.com"  # 环境变量覆盖全局
    assert out["region"] == "cn"


@pytest.mark.asyncio
async def test_build_variables_nothing():
    assert await build_variables(db=None, env=None, project_id=None) == {}
