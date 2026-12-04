"""补充集成测试：鉴权扩展（刷新/登出/改密/更新资料）、断言子资源、场景分类与
复制/定时、多格式执行导入（OpenAPI/Swagger/HAR 走 UniImporter.execute）。"""

import json
import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.database import engine
from app.main import app
from app.models.base import Base

pytestmark = pytest.mark.asyncio

USERNAME = f"more_{uuid.uuid4().hex[:10]}"
PASSWORD = "ItestPass123"

SWAGGER = {
    "swagger": "2.0",
    "info": {"title": "旧版API", "version": "1.0"},
    "paths": {
        "/legacy": {
            "get": {"summary": "旧接口", "tags": ["legacy"], "responses": {"200": {"description": "ok"}}}
        }
    },
}

OPENAPI = {
    "openapi": "3.0.0",
    "info": {"title": "新版API", "version": "3.0"},
    "paths": {
        "/modern": {
            "post": {"summary": "新接口", "tags": ["modern"], "responses": {"200": {"description": "ok"}}}
        }
    },
}

HAR = {
    "log": {
        "version": "1.2",
        "entries": [
            {
                "request": {
                    "method": "GET",
                    "url": "https://api.example.com/from-har",
                    "headers": [],
                    "queryString": [],
                },
                "response": {"status": 200, "content": {}},
            }
        ],
    }
}


@pytest.fixture(scope="module", autouse=True)
async def _create_tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


@pytest.fixture(scope="module")
async def ctx():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        resp = await c.post(
            "/api/v1/auth/register",
            json={
                "username": USERNAME,
                "password": PASSWORD,
                "email": f"{USERNAME}@example.com",
            },
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()["data"]
        headers = {"Authorization": f"Bearer {data['access_token']}"}
        proj = await c.post(
            "/api/v1/projects", json={"name": "补充测试项目"}, headers=headers
        )
        pid = proj.json()["data"]["id"]
        api = await c.post(
            f"/api/v1/projects/{pid}/apis",
            json={"name": "目标接口", "method": "GET", "path": "/target"},
            headers=headers,
        )
        case = await c.post(
            f"/api/v1/projects/{pid}/cases",
            json={"api_id": api.json()["data"]["id"], "name": "目标用例"},
            headers=headers,
        )
        yield {
            "client": c,
            "headers": headers,
            "pid": pid,
            "api_id": api.json()["data"]["id"],
            "case_id": case.json()["data"]["id"],
            "refresh_cookies": resp.cookies,
        }


def data_of(resp):
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


async def test_auth_profile_update_and_password_change(ctx):
    c, h = ctx["client"], ctx["headers"]
    updated = await c.put(
        "/api/v1/auth/me", json={"nickname": "新昵称"}, headers=h
    )
    assert data_of(updated)["nickname"] == "新昵称"

    wrong = await c.put(
        "/api/v1/auth/password",
        json={"old_password": "WrongPass1", "new_password": "NewPass123"},
        headers=h,
    )
    assert wrong.status_code != 200

    changed = await c.put(
        "/api/v1/auth/password",
        json={"old_password": PASSWORD, "new_password": "NewPass123"},
        headers=h,
    )
    assert changed.status_code == 200, changed.text

    relogin = await c.post(
        "/api/v1/auth/login", json={"username": USERNAME, "password": "NewPass123"}
    )
    assert relogin.status_code == 200


async def test_auth_logout(ctx):
    c = ctx["client"]
    login = await c.post(
        "/api/v1/auth/login", json={"username": USERNAME, "password": "NewPass123"}
    )
    token = login.json()["data"]["access_token"]
    out = await c.post(
        "/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"}
    )
    assert out.status_code == 200, out.text


async def test_assertions_crud_and_test(ctx):
    c, h = ctx["client"], ctx["headers"]
    created = await c.post(
        "/api/v1/assertions",
        json={
            "owner_type": "case",
            "owner_id": ctx["case_id"],
            "assertion_type": "jsonpath",
            "expression": "$.ok",
            "operator": "eq",
            "expected_value": "true",
        },
        headers=h,
    )
    assertion = data_of(created)

    listing = await c.get(
        "/api/v1/assertions",
        params={"owner_type": "case", "owner_id": ctx["case_id"]},
        headers=h,
    )
    assert listing.status_code == 200

    tested = await c.post(
        "/api/v1/assertions/test",
        json={
            "response_json": {"ok": True},
            "assertions": [
                {
                    "assertion_type": "jsonpath",
                    "expression": "$.ok",
                    "operator": "eq",
                    "expected_value": "true",
                }
            ],
        },
        headers=h,
    )
    assert tested.status_code == 200, tested.text

    patched = await c.patch(
        f"/api/v1/assertions/{assertion['id']}",
        json={"expected_value": "false"},
        headers=h,
    )
    assert patched.status_code == 200, patched.text

    deleted = await c.delete(f"/api/v1/assertions/{assertion['id']}", headers=h)
    assert deleted.status_code == 200


async def test_scene_categories_and_duplicate_schedule(ctx):
    c, h, pid = ctx["client"], ctx["headers"], ctx["pid"]
    cat = await c.post(
        f"/api/v1/projects/{pid}/scene-categories",
        json={"name": "冒烟场景集"},
        headers=h,
    )
    cat_id = data_of(cat)["id"]
    listing = await c.get(f"/api/v1/projects/{pid}/scene-categories", headers=h)
    assert listing.status_code == 200

    scene = await c.post(
        f"/api/v1/projects/{pid}/scenes",
        json={"name": "可复制场景", "category_id": cat_id, "steps": []},
        headers=h,
    )
    scene_id = data_of(scene)["id"]

    # 批量复制步骤（scenes.py 中使用共享 session 事务的端点之一）
    scene2 = await c.post(
        f"/api/v1/projects/{pid}/scenes",
        json={"name": "复制目标场景", "category_id": cat_id, "steps": []},
        headers=h,
    )
    scene2_id = data_of(scene2)["id"]
    copied = await c.post(
        f"/api/v1/projects/{pid}/scenes/{scene2_id}/steps/batch",
        json={"source_scene_id": scene_id, "step_ids": []},
        headers=h,
    )
    assert copied.status_code in (200, 400, 422), copied.text

    sched = await c.get(
        f"/api/v1/projects/{pid}/scenes/{scene_id}/schedule", headers=h
    )
    assert sched.status_code == 200, sched.text
    upd = await c.put(
        f"/api/v1/projects/{pid}/scenes/{scene_id}/schedule",
        json={"cron": "0 9 * * *", "enabled": True},
        headers=h,
    )
    assert upd.status_code in (200, 400, 422), upd.text

    removed = await c.delete(
        f"/api/v1/projects/{pid}/scene-categories/{cat_id}", headers=h
    )
    assert removed.status_code == 200, removed.text


async def test_execute_import_swagger_openapi_har(ctx):
    c, h, pid = ctx["client"], ctx["headers"], ctx["pid"]
    for payload in (SWAGGER, OPENAPI, HAR):
        resp = await c.post(
            f"/api/v1/projects/{pid}/import/execute",
            json={"file_content": json.dumps(payload)},
            headers=h,
        )
        assert resp.status_code == 200, resp.text
    listing = await c.get(f"/api/v1/projects/{pid}/apis", headers=h)
    paths = [a["path"] for a in listing.json()["data"]["items"]]
    assert "/legacy" in paths
    assert "/modern" in paths
    assert any("from-har" in p for p in paths)
