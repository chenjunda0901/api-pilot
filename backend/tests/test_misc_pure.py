"""杂项纯模块单元测试：diff、template、json_helpers、response、json_schema_validator、
idempotency 存储、结构化日志工具。"""

import pytest

from app.services.diff import JSONDiffer, diff
from app.services.idempotency import IdempotencyError, IdempotencyStore
from app.services.json_schema_validator import (
    JSONSchemaError,
    JSONSchemaValidator,
    validate,
)
from app.services.template import TemplateEngine, render
from app.utils.json_helpers import safe_json_dumps, safe_json_load, try_parse_json
from app.utils.logging import (
    LogLevel,
    RequestLogger,
    StructuredLogger,
    configure_logging,
    get_logger,
    get_request_logger,
)
from app.utils.response import fail, success

# ---------------------------------------------------------------------------
# diff
# ---------------------------------------------------------------------------


def test_diff_equal_and_changed():
    assert diff({"a": 1}, {"a": 1}) == []
    ops = diff({"a": 1}, {"a": 2})
    assert len(ops) == 1
    assert ops[0].path in ("a", "$.a", "$")


def test_diff_added_removed_and_nested():
    ops = diff({"a": 1, "b": {"c": 1}}, {"a": 1, "b": {"c": 2, "d": 3}, "e": 4})
    paths = {o.path for o in ops}
    assert len(ops) >= 3
    removed = diff({"x": 1, "y": 2}, {"x": 1})
    assert len(removed) == 1


def test_diff_lists_and_type_change():
    assert diff([1, 2], [1, 2]) == []
    assert len(diff([1, 2], [1, 3])) == 1
    assert len(diff({"a": 1}, {"a": "1"})) >= 1
    assert diff(None, None) == []
    assert len(diff(None, {"a": 1})) >= 1


def test_json_differ_class():
    differ = JSONDiffer()
    assert differ.diff({"k": "v"}, {"k": "v"}) == []
    assert len(differ.diff({"k": "v"}, {"k": "w"})) == 1


# ---------------------------------------------------------------------------
# template
# ---------------------------------------------------------------------------


def test_template_render_basic():
    assert render("Hello {{ name }}!", {"name": "World"}) == "Hello World!"
    engine = TemplateEngine()
    assert engine.render("{{ a + 1 }}", {"a": 1}) == "2"


def test_template_supported_channels():
    channels = TemplateEngine.supported_channels()
    assert isinstance(channels, list) and channels


def test_template_render_default_channel():
    engine = TemplateEngine()
    out = engine.render_default(
        "feishu",
        "plan.run.completed",
        {"status": "passed", "plan_id": 7, "pass_count": 3, "fail_count": 0, "duration_ms": 42},
    )
    assert "7" in out
    # 未知渠道走 generic 模板（需提供 status）
    generic = engine.render_default("sms", "whatever", {"status": "ok"})
    assert "whatever" in generic


# ---------------------------------------------------------------------------
# json_helpers / response
# ---------------------------------------------------------------------------


def test_safe_json_load_variants():
    assert safe_json_load('{"a": 1}') == {"a": 1}
    assert safe_json_load("[1, 2]") == [1, 2]
    assert safe_json_load("not json", default=[]) == []
    assert safe_json_load(None, default={}) == {}
    assert safe_json_load({"already": "dict"}) == {"already": "dict"}
    assert try_parse_json('{"x": true}') == {"x": True}
    assert try_parse_json("nope") is None or try_parse_json("nope") == "nope"


def test_safe_json_dumps():
    assert safe_json_dumps({"a": 1}) == '{"a": 1}'
    assert isinstance(safe_json_dumps([1, "x"]), str)


def test_response_helpers():
    ok = success({"id": 1})
    assert ok.status_code == 200
    bad = fail(400, "参数错误")
    assert bad.status_code == 400
    ok2 = success(message="done")
    assert ok2.status_code == 200


# ---------------------------------------------------------------------------
# json_schema_validator
# ---------------------------------------------------------------------------


def test_json_schema_validator_valid_and_invalid():
    schema = {
        "type": "object",
        "properties": {"age": {"type": "integer", "minimum": 0}},
        "required": ["age"],
    }
    v = JSONSchemaValidator()
    assert v.is_valid({"age": 3}, schema) is True
    result = v.validate({"age": -1}, schema)
    assert result.valid is False and result.errors
    assert result.errors[0].path == "$.age"
    assert v.validate({}, schema).valid is False
    assert validate({"age": 1}, schema).valid is True


def test_json_schema_validator_str_and_errors():
    v = JSONSchemaValidator()
    out = v.validate_str('{"a": 1}', '{"type": "object"}')
    assert out.valid is True
    with pytest.raises(JSONSchemaError):
        v.validate_str("{bad", "{}")
    with pytest.raises(JSONSchemaError):
        v.validate({}, "not-a-dict")


def test_json_schema_format_path():
    assert JSONSchemaValidator._format_path([]) == "$"
    assert JSONSchemaValidator._format_path(["a", 0, "b"]) == "$.a[0].b"


# ---------------------------------------------------------------------------
# idempotency store
# ---------------------------------------------------------------------------


def test_idempotency_store_roundtrip_and_ttl():
    store = IdempotencyStore(default_ttl=60)
    assert store.get("k1") is None
    store.set("k1", {"r": 1})
    assert store.get("k1") == {"r": 1}
    store.delete("k1")
    assert store.get("k1") is None
    with pytest.raises(IdempotencyError):
        store.get("")


def test_idempotency_store_expiry(monkeypatch):
    import app.services.idempotency as idem

    now = [1000.0]
    monkeypatch.setattr(idem.time, "time", lambda: now[0])
    store = IdempotencyStore(default_ttl=10)
    store.set("k", "v")
    assert store.get("k") == "v"
    now[0] = 1011.0
    assert store.get("k") is None  # TTL 到期
    # ttl<=0 表示永不过期
    store.set("forever", "v", ttl_seconds=0)
    now[0] = 99999.0
    assert store.get("forever") == "v"


def test_idempotency_store_capacity_eviction():
    store = IdempotencyStore(default_ttl=60, capacity=3)
    for i in range(5):
        store.set(f"k{i}", i)
    assert store.get("k0") is None  # LRU 淘汰
    assert store.get("k4") == 4


@pytest.mark.asyncio
async def test_idempotency_store_async_api():
    store = IdempotencyStore(default_ttl=60)
    await store.aset("a", 1)
    assert await store.aget("a") == 1
    await store.adelete("a")
    assert await store.aget("a") is None


# ---------------------------------------------------------------------------
# utils/logging（结构化日志工具）
# ---------------------------------------------------------------------------


def test_structured_logger_outputs():
    logger = StructuredLogger("test", json_format=True)
    logger.set_context(request_id="r1")
    msg = logger._format_message("INFO", "hello", extra=1)
    assert "hello" in msg
    logger.clear_context()
    logger.info("i")
    logger.warning("w")
    logger.error("e", exc_info=ValueError("x"))
    logger.debug("d")
    logger.critical("c")


def test_request_logger_and_factories():
    rl = RequestLogger("req")
    rl.log_request("GET", "/x", "rid")
    rl.log_response("GET", "/x", "rid", 200, 12.5)
    assert isinstance(get_logger("a"), StructuredLogger)
    assert isinstance(get_request_logger(), RequestLogger)
    assert LogLevel.INFO.value in ("INFO", "info")
    configure_logging(json_format=True, level="INFO")
