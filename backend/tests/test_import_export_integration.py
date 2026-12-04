"""导入/导出与周边资源集成测试：统一导入（预览/执行）、多格式导入端点、导出、标签、搜索、报告列表。

其中 test_import_preview_v2_route_exists 是回归测试：import_preview_v2 曾漏写
路由装饰器导致端点不存在、前端导入预览 404（见四维审查报告）。
"""

import json
import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.database import engine
from app.main import app
from app.models.base import Base

pytestmark = pytest.mark.asyncio

USERNAME = f"impx_{uuid.uuid4().hex[:10]}"

POSTMAN = {
    "info": {
        "name": "导入测试集合",
        "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
    },
    "item": [
        {
            "name": "订单",
            "item": [
                {
                    "name": "创建订单",
                    "request": {
                        "method": "POST",
                        "header": [{"key": "Content-Type", "value": "application/json"}],
                        "url": {"raw": "https://api.example.com/orders"},
                        "body": {"mode": "raw", "raw": "{}"},
                    },
                }
            ],
        }
    ],
}

OPENAPI = {
    "openapi": "3.0.0",
    "info": {"title": "导入测试API", "version": "1.0"},
    "paths": {
        "/things": {
            "get": {"summary": "列表", "tags": ["things"], "responses": {"200": {"description": "ok"}}}
        }
    },
}

HAR = {
    "log": {
        "version": "1.2",
        "creator": {"name": "Chrome DevTools", "version": "1.0"},
        "entries": [
            {
                "request": {
                    "method": "GET",
                    "url": "https://api.example.com/ping",
                    "headers": [],
                    "queryString": [],
                },
                "response": {"status": 200, "content": {}},
            }
        ]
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
                "password": "ItestPass123",
                "email": f"{USERNAME}@example.com",
            },
        )
        assert resp.status_code == 200, resp.text
        headers = {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}
        proj = await c.post(
            "/api/v1/projects", json={"name": "导入导出项目"}, headers=headers
        )
        assert proj.status_code == 200, proj.text
        yield {"client": c, "headers": headers, "pid": proj.json()["data"]["id"]}


def data_of(resp):
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


async def test_import_preview_v2_route_exists(ctx):
    """回归：/import/preview 必须存在且能解析 Postman 内容（曾漏装饰器 404）。"""
    resp = await ctx["client"].post(
        f"/api/v1/projects/{ctx['pid']}/import/preview",
        json={"file_content": json.dumps(POSTMAN)},
        headers=ctx["headers"],
    )
    data = data_of(resp)
    assert data["stats"]["total_apis"] == 1


async def test_import_execute_postman(ctx):
    resp = await ctx["client"].post(
        f"/api/v1/projects/{ctx['pid']}/import/execute",
        json={"file_content": json.dumps(POSTMAN)},
        headers=ctx["headers"],
    )
    data = data_of(resp)
    assert data["created_apis"] >= 1 or data.get("stats", {}).get("created_apis", 0) >= 1 or data
    listing = await ctx["client"].get(
        f"/api/v1/projects/{ctx['pid']}/apis", headers=ctx["headers"]
    )
    names = [a["name"] for a in listing.json()["data"]["items"]]
    assert "创建订单" in names


async def test_import_preview_openapi_and_invalid(ctx):
    resp = await ctx["client"].post(
        f"/api/v1/projects/{ctx['pid']}/import/preview",
        json={"file_content": json.dumps(OPENAPI)},
        headers=ctx["headers"],
    )
    assert data_of(resp)["stats"]["total_apis"] == 1

    bad = await ctx["client"].post(
        f"/api/v1/projects/{ctx['pid']}/import/preview",
        json={"file_content": "{\"unknown\": true}"},
        headers=ctx["headers"],
    )
    assert bad.status_code != 200

    empty = await ctx["client"].post(
        f"/api/v1/projects/{ctx['pid']}/import/preview",
        json={"file_content": ""},
        headers=ctx["headers"],
    )
    assert empty.status_code != 200


async def test_import_openapi_endpoint(ctx):
    resp = await ctx["client"].post(
        f"/api/v1/projects/{ctx['pid']}/import/openapi",
        json={"file_content": json.dumps(OPENAPI)},
        headers=ctx["headers"],
    )
    assert resp.status_code == 200, resp.text


async def test_import_curl_endpoint(ctx):
    resp = await ctx["client"].post(
        f"/api/v1/projects/{ctx['pid']}/import/curl",
        json={"curl_command": "curl -X POST https://api.example.com/login -H 'Content-Type: application/json' -d '{\"u\":1}'"},
        headers=ctx["headers"],
    )
    assert resp.status_code == 200, resp.text
    listing = await ctx["client"].get(
        f"/api/v1/projects/{ctx['pid']}/apis", headers=ctx["headers"]
    )
    paths = [a["path"] for a in listing.json()["data"]["items"]]
    assert any("/login" in p for p in paths)  # 路径不得被截断（分隔符转义缺陷回归）


async def test_import_har_endpoint(ctx):
    resp = await ctx["client"].post(
        f"/api/v1/projects/{ctx['pid']}/import/har",
        json={"file_content": json.dumps(HAR)},
        headers=ctx["headers"],
    )
    assert resp.status_code == 200, resp.text


async def test_import_tree(ctx):
    resp = await ctx["client"].get(
        f"/api/v1/projects/{ctx['pid']}/import-tree", headers=ctx["headers"]
    )
    assert resp.status_code == 200, resp.text


async def test_exports(ctx):
    pid = ctx["pid"]
    for fmt in ("postman", "pilot", "openapi", "environments"):
        resp = await ctx["client"].get(
            f"/api/v1/projects/{pid}/export/{fmt}", headers=ctx["headers"]
        )
        assert resp.status_code == 200, (fmt, resp.text[:200])
    html = await ctx["client"].get(
        f"/api/v1/projects/{pid}/export/html", headers=ctx["headers"]
    )
    assert html.status_code == 200
    full = await ctx["client"].get(
        f"/api/v1/projects/{pid}/export/full", headers=ctx["headers"]
    )
    assert full.status_code == 200
    assert full.content[:2] == b"PK"  # ZIP 魔数


async def test_tags_flow(ctx):
    pid = ctx["pid"]
    created = await ctx["client"].post(
        f"/api/v1/projects/{pid}/tags",
        json={"name": "核心链路", "color": "#f00"},
        headers=ctx["headers"],
    )
    tag = data_of(created)
    listing = await ctx["client"].get(
        f"/api/v1/projects/{pid}/tags", headers=ctx["headers"]
    )
    assert listing.status_code == 200
    updated = await ctx["client"].put(
        f"/api/v1/projects/{pid}/tags/{tag['id']}",
        json={"name": "核心链路v2"},
        headers=ctx["headers"],
    )
    assert updated.status_code == 200, updated.text
    deleted = await ctx["client"].delete(
        f"/api/v1/projects/{pid}/tags/{tag['id']}", headers=ctx["headers"]
    )
    assert deleted.status_code == 200


async def test_search_and_history(ctx):
    pid = ctx["pid"]
    resp = await ctx["client"].get(
        f"/api/v1/projects/{pid}/search",
        params={"keyword": "订单"},
        headers=ctx["headers"],
    )
    assert resp.status_code == 200, resp.text
    hist = await ctx["client"].get(
        f"/api/v1/projects/{pid}/search/history", headers=ctx["headers"]
    )
    assert hist.status_code == 200


async def test_reports_list_and_trend(ctx):
    pid = ctx["pid"]
    resp = await ctx["client"].get(
        f"/api/v1/projects/{pid}/reports", headers=ctx["headers"]
    )
    assert resp.status_code == 200, resp.text
    trend = await ctx["client"].get(
        f"/api/v1/projects/{pid}/reports/trend", headers=ctx["headers"]
    )
    assert trend.status_code == 200, trend.text
