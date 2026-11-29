"""安全工具、业务异常体系与核心 API 集成测试。"""

import os

os.environ.setdefault("API_PILOT_SECRET_KEY", "ci-test-secret-key")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./data/api_pilot_test.db")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("MOCK_ECOMMERCE_ENABLED", "false")

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.exceptions import BizError, ErrorCodes, raise_biz
from app.main import app
from app.utils.password import (
    hash_password,
    needs_rehash,
    validate_password_strength,
    verify_password,
)


def test_password_hashing_and_strength():
    hashed = hash_password("StrongPass123")
    assert verify_password("StrongPass123", hashed) is True
    assert verify_password("WrongPass123", hashed) is False
    assert needs_rehash(hashed) is False

    assert validate_password_strength("Abc12345")
    assert not validate_password_strength("short1A")
    assert not validate_password_strength("alllowercase1")
    assert not validate_password_strength("ALLUPPERCASE1")
    assert not validate_password_strength("NoDigitsHere")


def test_biz_error_translation_and_payload():
    with pytest.raises(BizError) as exc_info:
        raise_biz(ErrorCodes.API_NOT_FOUND, "接口不存在")

    err = exc_info.value
    payload = err.to_payload()
    assert err.http_status == 404
    assert "接口不存在" in payload["message"]
    assert "code" in payload


@pytest.mark.asyncio
async def test_health_and_api_health_alias():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        r_health = await client.get("/health")
        r_alias = await client.get("/api/health")
        r_ping = await client.get("/api/v1/ping")

    assert r_health.status_code == 200
    assert r_alias.status_code == 200
    assert r_ping.status_code == 200
