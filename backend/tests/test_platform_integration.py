"""平台功能集成测试：种子数据、Apifox 项目导入、Mock 规则与命中、数据集、成员、报告导出。

其中 test_datasets_crud 是回归测试：datasets 路由曾未在 register_routers 注册，
前端 src/api/dataset.ts 调用的 /projects/{id}/datasets 全部 404（见四维审查报告）。
"""

import json
import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.database import async_session_factory, engine
from app.main import app
from app.models.base import Base

pytestmark = pytest.mark.asyncio

USERNAME = f"plat_{uuid.uuid4().hex[:10]}"

APIFOX_PROJECT = {
    "apifoxProject": "1.0.0",
    "info": {"name": "Apifox示例项目"},
    "apiCollection": [
        {
            "name": "宠物",
            "items": [
                {
                    "name": "查询宠物",
                    "api": {
                        "method": "get",
                        "path": "/pets",
                        "parameters": {},
                        "requestBody": {},
                    },
                }
            ],
        }
    ],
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
                "password": "ItestPass123",
                "email": f"{USERNAME}@example.com",
            },
        )
        assert resp.status_code == 200, resp.text
        headers = {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}
        proj = await c.post(
            "/api/v1/projects", json={"name": "平台功能项目"}, headers=headers
        )
        pid = proj.json()["data"]["id"]
        api = await c.post(
            f"/api/v1/projects/{pid}/apis",
            json={"name": "待Mock接口", "method": "GET", "path": "/mocked"},
            headers=headers,
        )
        yield {
            "client": c,
            "headers": headers,
            "pid": pid,
            "api_id": api.json()["data"]["id"],
        }


def data_of(resp):
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


async def test_seed_demo_data_idempotent():
    """种子初始化可重复执行（lifespan 每次启动都会调用）。"""
    from app.utils.seed_core import seed_demo_data

    async with async_session_factory() as db:
        await seed_demo_data(db, auto_migrate=True)
    async with async_session_factory() as db:
        await seed_demo_data(db, auto_migrate=True)


async def test_apifox_project_import(ctx):
    content = json.dumps(APIFOX_PROJECT)
    preview = await ctx["client"].post(
        f"/api/v1/projects/{ctx['pid']}/import/preview",
        json={"file_content": content},
        headers=ctx["headers"],
    )
    data = data_of(preview)
    assert data["stats"]["total_apis"] >= 1

    execute = await ctx["client"].post(
        f"/api/v1/projects/{ctx['pid']}/import/execute",
        json={"file_content": content},
        headers=ctx["headers"],
    )
    assert execute.status_code == 200, execute.text
    listing = await ctx["client"].get(
        f"/api/v1/projects/{ctx['pid']}/apis", headers=ctx["headers"]
    )
    names = [a["name"] for a in listing.json()["data"]["items"]]
    assert "查询宠物" in names


async def test_mock_rule_flow_and_hit(ctx):
    c, h, pid = ctx["client"], ctx["headers"], ctx["pid"]
    created = await c.post(
        f"/api/v1/projects/{pid}/mock-rules",
        json={
            "name": "回声规则",
            "match_method": "GET",
            "match_path": "/mocked",
            "response_status": 200,
            "response_body": "{\"mocked\": true}",
            "response_headers": {"Content-Type": "application/json"},
        },
        headers=h,
    )
    rule = data_of(created)

    listing = await c.get(f"/api/v1/projects/{pid}/mock-rules", headers=h)
    assert any(r["id"] == rule["id"] for r in listing.json()["data"]["items"])

    stats = await c.get(f"/api/v1/projects/{pid}/mock-rules/statistics", headers=h)
    assert stats.status_code == 200

    # 命中 Mock 入口（/api/v1/mock/{project_id}/{path}）
    hit = await c.get(f"/api/v1/mock/{pid}/mocked", headers=h)
    assert hit.status_code == 200, hit.text
    assert "mocked" in hit.text

    logs = await c.get(f"/api/v1/projects/{pid}/mock-rules/call-logs", headers=h)
    assert logs.status_code == 200

    deleted = await c.delete(
        f"/api/v1/projects/{pid}/mock-rules/{rule['id']}", headers=h
    )
    assert deleted.status_code == 200, deleted.text


async def test_mock_generate_endpoints(ctx):
    c, h, pid = ctx["client"], ctx["headers"], ctx["pid"]
    gen = await c.post(
        f"/api/v1/projects/{pid}/mock-rules/generate-from-api/{ctx['api_id']}",
        headers=h,
    )
    assert gen.status_code == 200, gen.text

    from_schema = await c.post(
        f"/api/v1/projects/{pid}/mock-rules/generate-from-schema",
        json={
            "json_schema": {
                "type": "object",
                "properties": {"id": {"type": "integer"}, "name": {"type": "string"}},
                "required": ["id"],
            }
        },
        headers=h,
    )
    data = data_of(from_schema)
    assert isinstance(data, dict) and "id" in data


async def test_datasets_crud(ctx):
    """回归：datasets 路由必须已注册（前端数据集管理页依赖）。"""
    c, h, pid = ctx["client"], ctx["headers"], ctx["pid"]
    created = await c.post(
        f"/api/v1/projects/{pid}/datasets",
        json={"name": "用户数据集", "project_id": pid, "description": "d"},
        headers=h,
    )
    ds = data_of(created)

    rows = await c.post(
        f"/api/v1/projects/{pid}/datasets/{ds['id']}/rows",
        json={"rows": [{"data": "{\"username\": \"u1\"}"}, {"data": "{\"username\": \"u2\"}"}]},
        headers=h,
    )
    assert rows.status_code == 200, rows.text

    detail = await c.get(
        f"/api/v1/projects/{pid}/datasets/{ds['id']}", headers=h
    )
    assert detail.status_code == 200

    exported = await c.get(
        f"/api/v1/projects/{pid}/datasets/{ds['id']}/export", headers=h
    )
    assert exported.status_code == 200

    deleted = await c.delete(
        f"/api/v1/projects/{pid}/datasets/{ds['id']}", headers=h
    )
    assert deleted.status_code == 200, deleted.text


async def test_members_list(ctx):
    resp = await ctx["client"].get(
        f"/api/v1/projects/{ctx['pid']}/members", headers=ctx["headers"]
    )
    data = data_of(resp)
    items = data["items"] if isinstance(data, dict) else data
    assert any(m.get("role") == "owner" for m in items)


async def test_report_export_service_unit():
    """报告导出服务的纯函数与文件名/转义契约。"""
    from app.services.report_export_service import (
        _escape_xml,
        _generate_export_filename,
        _sanitize_cell,
    )

    assert _escape_xml("a<b>&\"'\"") == "a&lt;b&gt;&amp;&quot;&apos;&quot;" or "&lt;" in _escape_xml("a<b>")
    assert _sanitize_cell("=cmd|' /C calc'!A0") != "=cmd|' /C calc'!A0"  # 公式注入防护
    assert _sanitize_cell("普通文本") == "普通文本"
    name = _generate_export_filename("测试报告 2026", "md")
    assert name.endswith(".md") and "/" not in name
