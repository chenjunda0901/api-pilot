"""最小冒烟测试：验证应用可导入、核心探针可用。

这是 CI 的可运行性底线（应用 import、路由注册、liveness/readiness），
不覆盖业务功能逻辑；功能验证由 frontend/e2e 承担。
"""

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


def test_app_imports_and_registers_routes():
    assert len(app.routes) > 30, "路由注册数量异常，应用可能未正确初始化"


@pytest.mark.asyncio
async def test_health_live():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        resp = await client.get("/health/live")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_health_ready():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        resp = await client.get("/health/ready")
    assert resp.status_code == 200
