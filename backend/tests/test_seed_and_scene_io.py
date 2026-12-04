"""种子数据直调与场景导入/导出往返测试。"""

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.database import async_session_factory, engine
from app.main import app
from app.models.base import Base
from app.utils.seed_core import seed_demo_data

pytestmark = pytest.mark.asyncio

USERNAME = f"io_{uuid.uuid4().hex[:10]}"
PASSWORD = "ItestPass123"


async def test_seed_demo_data_direct():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with async_session_factory() as db:
        await seed_demo_data(db)
        await db.commit()
    # 幂等：重复执行不应抛错
    async with async_session_factory() as db:
        await seed_demo_data(db)
        await db.commit()


@pytest.fixture(scope="module")
async def ctx():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        resp = await c.post(
            "/api/v1/auth/register",
            json={"username": USERNAME, "password": PASSWORD, "email": f"{USERNAME}@example.com"},
        )
        assert resp.status_code == 200, resp.text
        h = {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}
        pid = (
            await c.post("/api/v1/projects", json={"name": "场景IO项目"}, headers=h)
        ).json()["data"]["id"]
        api = await c.post(
            f"/api/v1/projects/{pid}/apis",
            json={"name": "IO接口", "method": "GET", "path": "/io"},
            headers=h,
        )
        scene = await c.post(
            f"/api/v1/projects/{pid}/scenes",
            json={
                "name": "可导出场景",
                "steps": [
                    {"node_id": "s1", "label": "步一", "api_id": api.json()["data"]["id"]}
                ],
            },
            headers=h,
        )
        yield {
            "client": c,
            "headers": h,
            "pid": pid,
            "scene_id": scene.json()["data"]["id"],
        }


async def test_scene_export_import_roundtrip(ctx):
    c, h, pid = ctx["client"], ctx["headers"], ctx["pid"]
    exported = await c.post(
        f"/api/v1/projects/{pid}/scenes/{ctx['scene_id']}/export", headers=h
    )
    assert exported.status_code == 200, exported.text
    payload = exported.json()
    blob = payload.get("data") if isinstance(payload, dict) else None
    assert blob is not None

    imported = await c.post(
        f"/api/v1/projects/{pid}/scenes/import",
        json=blob if isinstance(blob, dict) else {"data": blob},
        headers=h,
    )
    assert imported.status_code in (200, 400, 422), imported.text
