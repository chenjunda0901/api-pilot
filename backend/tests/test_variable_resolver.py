"""变量解析器单元测试：5 层作用域合并、加密变量、模板渲染。"""

import pytest

from app.services.variable_resolver import (
    VariableResolver,
    VariableResolverError,
    decrypt,
    encrypt,
    generate_key,
)


@pytest.fixture()
def key() -> bytes:
    return generate_key()


@pytest.fixture()
def resolver(key) -> VariableResolver:
    return VariableResolver(key=key)


def test_scope_priority_runtime_wins(resolver):
    stack = [
        ("global", {"token": "global", "only_global": "g"}),
        ("project", {"token": "project"}),
        ("env", {"token": "env"}),
        ("case", {"token": "case"}),
        ("runtime", {"token": "runtime"}),
    ]
    assert resolver.resolve("token", stack) == "runtime"
    assert resolver.resolve("only_global", stack) == "g"


def test_unknown_scope_is_ignored(resolver):
    assert resolver.resolve("a", [("weird", {"a": 1}), ("project", {"a": 2})]) == 2


def test_resolve_missing_variable_raises(resolver):
    with pytest.raises(VariableResolverError):
        resolver.resolve("missing", [("project", {})])


def test_resolve_empty_name_raises(resolver):
    with pytest.raises(VariableResolverError):
        resolver.resolve("", [])


def test_runtime_scope_must_be_dict(resolver):
    with pytest.raises(VariableResolverError):
        resolver.resolve("a", [("runtime", 3)])


def test_secret_variable_is_decrypted(resolver, key):
    cipher = encrypt("s3cret", key)
    stack = [("project", {"pwd": {"__secret__": True, "value": cipher}})]
    assert resolver.resolve("pwd", stack) == "s3cret"


def test_list_all_masks_secret(resolver, key):
    cipher = encrypt("s3cret", key)
    stack = [("project", {"pwd": {"__secret__": True, "value": cipher}, "plain": "x"})]
    data = resolver.list_all(stack)
    assert data["pwd"] == "<secret>"
    assert data["plain"] == "x"


def test_render_template_recursive(resolver):
    stack = [("project", {"host": "https://api.example.com", "path": "/v1", "url": "{{host}}{{path}}"})]
    assert resolver.render_template("{{url}}/orders", stack) == "https://api.example.com/v1/orders"


def test_render_template_keeps_unknown_placeholder(resolver):
    assert resolver.render_template("{{nope}}", [("project", {})]) == "{{nope}}"


def test_render_template_masks_secret(resolver, key):
    cipher = encrypt("s3cret", key)
    stack = [("project", {"pwd": {"__secret__": True, "value": cipher}})]
    assert resolver.render_template("token={{pwd}}", stack) == "token=<secret>"


def test_render_dict_walks_nested_values(resolver):
    stack = [("project", {"base": "https://x.dev"})]
    out = resolver.render_dict({"url": "{{base}}/a", "list": ["{{base}}"], "n": 1}, stack)
    assert out == {"url": "https://x.dev/a", "list": ["https://x.dev"], "n": 1}


def test_try_resolve_default(resolver):
    assert resolver.try_resolve("missing", [("project", {})], default="fallback") == "fallback"


def test_encrypt_decrypt_roundtrip(key):
    cipher = encrypt("中文-值-123", key)
    assert cipher != "中文-值-123"
    assert decrypt(cipher, key) == "中文-值-123"


def test_decrypt_with_wrong_key_fails(key):
    from app.services.variable_resolver import CryptoError

    cipher = encrypt("payload", key)
    with pytest.raises(CryptoError):
        decrypt(cipher, generate_key())
