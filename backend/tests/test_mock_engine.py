"""Mock 引擎单元测试：Schema 生成、场景路由、Faker/变量模板替换。"""

import pytest

from app.services.mock_engine import (
    ChineseDataGenerator,
    MockScenario,
    SmartMockEngine,
    get_default_engine,
    process_mock_functions,
    resolve_faker_templates,
)


@pytest.fixture()
def engine() -> SmartMockEngine:
    return SmartMockEngine(seed=20261129)


def test_generate_object_with_required_properties(engine):
    schema = {
        "type": "object",
        "required": ["id", "name", "active"],
        "properties": {
            "id": {"type": "integer", "minimum": 10, "maximum": 20},
            "name": {"type": "string"},
            "active": {"type": "boolean"},
        },
    }
    data = engine.generate_from_schema(schema)
    assert isinstance(data, dict)
    assert 10 <= data["id"] <= 20
    assert isinstance(data["name"], str)
    assert isinstance(data["active"], bool)


def test_enum_and_const_take_precedence(engine):
    assert engine.generate_from_schema({"type": "string", "enum": ["a", "b"]}) == "a"
    assert engine.generate_from_schema({"type": "integer", "const": 7}) == 7


def test_array_items_and_length(engine):
    data = engine.generate_from_schema(
        {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 4}
    )
    assert isinstance(data, list)
    assert 2 <= len(data) <= 4
    assert all(isinstance(x, int) for x in data)


def test_string_format_email_and_pattern(engine):
    email = engine.generate_from_schema({"type": "string", "format": "email"})
    assert "@" in email
    patterned = engine.generate_from_schema({"type": "string", "pattern": "^[A-Z]{3}$", "minLength": 3, "maxLength": 3})
    assert isinstance(patterned, str) and len(patterned) == 3
    assert "T" in engine.generate_from_schema({"type": "string", "format": "date-time"})


def test_non_dict_schema_returns_none(engine):
    assert engine.generate_from_schema("not-a-schema") is None


def test_chinese_data_generator_known_fields():
    gen = ChineseDataGenerator()
    assert gen.generate("user_name")
    assert "@" in gen.generate("email")
    assert gen.generate("phone")
    assert gen.generate("unknown_field") is None


def test_route_matches_nested_body_and_priority(engine):
    engine.add_scenario(
        MockScenario(
            name="low",
            match={"body.user.id": 1},
            response_status=200,
            response_body={"level": "low"},
            priority=1,
        )
    )
    engine.add_scenario(
        MockScenario(
            name="high",
            match={"body.user.id": 1},
            response_status=201,
            response_body={"level": "high"},
            priority=5,
        )
    )
    result = engine.route(api_id=1, request={"body": {"user": {"id": 1}}})
    assert result["matched"] == "high"
    assert result["status"] == 201


def test_route_list_match_and_disabled_scenario(engine):
    engine.add_scenario(
        MockScenario(name="disabled", match={"query.type": "x"}, enabled=False, response_status=500)
    )
    engine.add_scenario(
        MockScenario(name="ok", match={"query.type": ["x", "y"]}, response_status=200)
    )
    result = engine.route(1, {"query": {"type": "y"}})
    assert result["matched"] == "ok"
    assert result["status"] == 200


def test_route_no_match_returns_empty(engine):
    result = engine.route(1, {"query": {"type": "nope"}})
    assert result == {"matched": None, "status": 200, "headers": {}, "body": None}


def test_validate_expectation(engine):
    assert engine.validate_expectation({"header.token": "abc"}, {"headers": {"token": "abc"}})
    assert engine.validate_expectation({"query.id": 3}, {"query": {"id": 3}})
    assert not engine.validate_expectation({"header.token": "abc"}, {"headers": {"token": "def"}})


def test_build_response_from_scenario_generates_schema(engine):
    sc = MockScenario(name="s", response_body={"type": "object", "properties": {"id": {"type": "integer"}}})
    body = engine.build_response_from_scenario(sc)
    assert isinstance(body, dict) and isinstance(body["id"], int)
    plain = MockScenario(name="p", response_body={"ok": True})
    assert engine.build_response_from_scenario(plain) == {"ok": True}


def test_process_mock_functions_replaces_known_placeholders():
    out = process_mock_functions('{"id": $randomInt(), "ts": {{timestamp}}, "raw": $nope()}')
    assert "$randomInt()" not in out
    assert "{{timestamp}}" not in out
    assert "$nope()" in out


def test_process_mock_functions_skips_oversized_body():
    body = "x" * 1_000_001
    assert process_mock_functions(body) is body


def test_resolve_faker_templates_known_and_unknown():
    assert "@" in resolve_faker_templates("{{faker.email}}")
    assert resolve_faker_templates("{{faker.not_a_type}}") == "{{faker.not_a_type}}"


def test_default_engine_is_singleton():
    assert get_default_engine() is get_default_engine()
