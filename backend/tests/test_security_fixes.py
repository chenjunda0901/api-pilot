"""后端安全修复回归测试：脚本转义、环境清理、幂等隔离、SSRF 重定向、超时 NaN、Fernet 密钥。"""

import os

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.middleware.idempotency import IdempotencyMiddleware
from app.middleware.timeout import DEFAULT_TIMEOUT_SECONDS, _parse_timeout
from app.services.executor.script_executor import (
    _create_response_obj,
    _js_escape,
    _sanitize_subprocess_env,
)
from app.services.idempotency import IdempotencyStore
from app.utils.http_client import HTTPClient, HTTPClientError


def test_js_escape_prevents_single_quote_breakout():
    payload = {"X-Test": "a'); alert(1); //"}
    code = _create_response_obj(
        {"response_status": 200, "response_body": "x'); y", "response_headers": payload}
    )
    # 单引号已被转义，无法从 JS 字符串逃逸执行
    assert "a\\'); alert(1)" in code
    assert "x\\'); y" in code
    assert "a'); alert(1)" not in code
    assert "x'); y" not in code


def test_js_escape_escapes_line_separators():
    escaped = _js_escape("a\u2028b\u2029c")
    assert "\u2028" not in escaped and "\u2029" not in escaped
    assert escaped == "a\\u2028b\\u2029c"


def test_sanitize_subprocess_env_removes_secrets(monkeypatch):
    monkeypatch.setenv("API_PILOT_SECRET_KEY", "s")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///x")
    monkeypatch.setenv("MY_TOKEN", "t")
    monkeypatch.setenv("DB_PASSWORD", "p")
    monkeypatch.setenv("HARMLESS_PORT", "5000")
    _sanitize_subprocess_env()
    assert "API_PILOT_SECRET_KEY" not in os.environ
    assert "DATABASE_URL" not in os.environ
    assert "MY_TOKEN" not in os.environ
    assert "DB_PASSWORD" not in os.environ
    assert os.environ.get("HARMLESS_PORT") == "5000"


def test_parse_timeout_rejects_nan_and_inf():
    assert _parse_timeout("nan") == DEFAULT_TIMEOUT_SECONDS
    assert _parse_timeout("inf") == DEFAULT_TIMEOUT_SECONDS
    assert _parse_timeout("-inf") == DEFAULT_TIMEOUT_SECONDS
    assert _parse_timeout("5") == 5.0


def test_fernet_key_prefers_env_and_fails_closed_in_production(monkeypatch):
    monkeypatch.setenv("FERNET_ENCRYPTION_KEY", "explicit-key")
    assert settings.FERNET_KEY == "explicit-key"

    monkeypatch.delenv("FERNET_ENCRYPTION_KEY", raising=False)
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    with pytest.raises(RuntimeError):
        _ = settings.FERNET_KEY
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    # 开发环境允许回退派生并给出有效 Fernet 密钥
    assert settings.FERNET_KEY


async def _build_idem_app(store: IdempotencyStore):
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse

    app = FastAPI()
    calls = {"count": 0}

    @app.post("/write")
    async def write(request: Request):
        calls["count"] += 1
        if request.headers.get("x-fail"):
            return JSONResponse({"error": "bad"}, status_code=400)
        return {"ok": True, "call": calls["count"]}

    app.add_middleware(IdempotencyMiddleware, store=store)
    return app, calls


async def test_idempotency_scopes_by_user_and_reclaims_non_2xx():
    store = IdempotencyStore()
    app, calls = await _build_idem_app(store)
    headers_a = {"Idempotency-Key": "same-key", "Authorization": "Bearer user-a"}
    headers_b = {"Idempotency-Key": "same-key", "Authorization": "Bearer user-b"}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        first = await c.post("/write", json={"v": 1}, headers=headers_a)
        second = await c.post("/write", json={"v": 1}, headers=headers_a)
        other = await c.post("/write", json={"v": 1}, headers=headers_b)
    assert first.status_code == 200 and second.status_code == 200 and other.status_code == 200
    assert first.json() == second.json()
    # 不同用户同 key 不得复用彼此响应
    assert other.json() != first.json()
    assert calls["count"] == 2

    fail_store = IdempotencyStore()
    fail_app, _ = await _build_idem_app(fail_store)
    fail_headers = {"Idempotency-Key": "fail-key", "Authorization": "Bearer user-a", "X-Fail": "1"}
    async with AsyncClient(transport=ASGITransport(app=fail_app), base_url="http://t") as c:
        r1 = await c.post("/write", json={"v": 1}, headers=fail_headers)
        r2 = await c.post("/write", json={"v": 1}, headers=fail_headers)
    assert r1.status_code == 400 and r2.status_code == 400
    # 非 2xx 后占位被回收，存储里不应残留 status_code=0 的占位
    assert fail_store.size() == 0


async def test_http_client_validates_redirect_target(monkeypatch):
    monkeypatch.setattr(settings, "ALLOWED_API_HOSTS", "allowed.test")

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "http://allowed.test/start":
            return httpx.Response(302, headers={"location": "http://evil.test/x"})
        return httpx.Response(200, text="ok")

    client = HTTPClient()
    await client._client.aclose()
    client._client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler), follow_redirects=False
    )
    try:
        with pytest.raises(HTTPClientError) as ei:
            await client.request("GET", "http://allowed.test/start")
        assert ei.value.status_code == 403
    finally:
        await client._client.aclose()
