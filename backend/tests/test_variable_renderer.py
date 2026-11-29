"""测试 app/services/executor/variable_renderer.py"""

import os

os.environ.setdefault("API_PILOT_SECRET_KEY", "ci-test-secret-key")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./data/api_pilot_test.db")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("MOCK_ECOMMERCE_ENABLED", "false")

from app.services.executor.variable_renderer import (
    find_undefined_variables,
    render_dict,
    render_template,
)


def test_render_simple_var():
    """简单变量替换 {{name}} -> 值"""
    result = render_template("Hello, {{name}}!", {"name": "World"})
    assert result == "Hello, World!"


def test_render_nested_var():
    """点号路径 {{user.name}}"""
    variables = {"user": {"name": "Alice", "age": 30}}
    result = render_template("User: {{user.name}}", variables)
    assert result == "User: Alice"


def test_render_nested_var_deep():
    """深层嵌套 {{a.b.c}}"""
    variables = {"a": {"b": {"c": "deep_value"}}}
    result = render_template("{{a.b.c}}", variables)
    assert result == "deep_value"


def test_render_missing_var():
    """未定义变量返回空字符串"""
    result = render_template("{{undefined_var}}", {})
    assert result == ""


def test_render_missing_var_with_default():
    """未定义变量使用自定义 default"""
    result = render_template("{{missing}}", {}, default="N/A")
    assert result == "N/A"


def test_render_no_placeholders():
    """无占位符字符串原样返回"""
    result = render_template("plain text", {"name": "value"})
    assert result == "plain text"


def test_render_none_template():
    """None 模板返回空字符串"""
    result = render_template(None, {})
    assert result == ""


def test_render_empty_template():
    """空字符串模板返回空字符串"""
    result = render_template("", {"name": "value"})
    assert result == ""


def test_render_multiple_vars():
    """多个变量替换"""
    variables = {"host": "localhost", "port": "8080"}
    result = render_template("{{host}}:{{port}}", variables)
    assert result == "localhost:8080"


def test_render_dict():
    """递归渲染字典中的字符串值"""
    variables = {"base_url": "https://api.example.com", "token": "abc123"}
    data = {
        "url": "{{base_url}}/endpoint",
        "headers": {"Authorization": "Bearer {{token}}"},
        "count": 42,  # 非字符串值应原样保留
    }
    result = render_dict(data, variables)
    assert result["url"] == "https://api.example.com/endpoint"
    assert result["headers"]["Authorization"] == "Bearer abc123"
    assert result["count"] == 42  # 数字不变


def test_render_dict_with_list():
    """字典中列表里的字符串也被渲染"""
    variables = {"item": "apple"}
    data = {"items": ["{{item}}", "banana", 123]}
    result = render_dict(data, variables)
    assert result["items"][0] == "apple"
    assert result["items"][1] == "banana"
    assert result["items"][2] == 123


def test_find_undefined_variables():
    """检测未定义变量列表"""
    template = "{{base_url}}/{{version}}/users/{{id}}"
    variables = {"base_url": "https://api.example.com"}
    undefined = find_undefined_variables(template, variables)
    assert "version" in undefined
    assert "id" in undefined
    assert "base_url" not in undefined


def test_find_undefined_variables_all_defined():
    """全部变量已定义，返回空列表"""
    template = "{{host}}:{{port}}"
    variables = {"host": "localhost", "port": "8080"}
    undefined = find_undefined_variables(template, variables)
    assert undefined == []


def test_find_undefined_variables_empty_template():
    """空模板返回空列表"""
    undefined = find_undefined_variables("", {})
    assert undefined == []


def test_find_undefined_variables_nested_path():
    """嵌套路径 {{user.name}} 存在时不报未定义"""
    template = "{{user.name}} {{missing.key}}"
    variables = {"user": {"name": "Alice"}}
    undefined = find_undefined_variables(template, variables)
    assert "missing.key" in undefined
    assert "user.name" not in undefined


def test_max_depth_protection():
    """循环引用保护：变量值引用自身，不应无限递归"""
    # 构造循环引用：a -> {{a}}，渲染时应安全截止而非栈溢出
    variables = {"a": "{{a}}"}
    # 不应抛出 RecursionError
    result = render_template("{{a}}", variables)
    # 循环引用被检测到，返回 default（""）或原值均可，关键是不崩溃
    assert isinstance(result, str)


def test_max_depth_chain_protection():
    """多级变量引用链不超过最大深度"""
    # 构造 a->b->c->... 超过 MAX_DEPTH 层
    variables = {}
    chain = ["z"]
    for i in range(15):
        key = f"v{i}"
        variables[key] = f"{{{{{'z' if i == 14 else f'v{i+1}'}}}}}"
        chain.append(key)
    variables["z"] = "final"

    # 渲染不应崩溃
    result = render_template("{{v0}}", variables)
    assert isinstance(result, str)
