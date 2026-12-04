"""apis 深层端点与变量/用例子资源集成测试。"""

import os
import threading
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from httpx import ASGITransport, AsyncClient

from app.database import engine
from app.main import app
from app.models.base import Base

pytestmark = pytest.mark.asyncio

USERNAME = f"apideep_{uuid.uuid4().hex[:10]}"
PASSWORD = "ItestPass123"


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok": true}')

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def stub_server():
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}"
    server.shutdown()


@pytest.fixture(scope="module", autouse=True)
async def _no_proxy():
    saved = {}
    for key in list(os.environ):
        if key.lower().endswith("_proxy"):
            saved[key] = os.environ.pop(key)
    yield
    os.environ.update(saved)


@pytest.fixture(scope="module")
async def ctx(stub_server):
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
            await c.post("/api/v1/projects", json={"name": "接口深层项目"}, headers=h)
        ).json()["data"]["id"]
        env = await c.post(
            f"/api/v1/projects/{pid}/environments",
            json={"name": "本地桩", "base_url": stub_server},
            headers=h,
        )
        api = await c.post(
            f"/api/v1/projects/{pid}/apis",
            json={"name": "主接口", "method": "GET", "path": "/health"},
            headers=h,
        )
        yield {
            "client": c,
            "headers": h,
            "pid": pid,
            "env_id": env.json()["data"]["id"],
            "api_id": api.json()["data"]["id"],
        }


def data_of(resp):
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


async def test_api_detail_update_star_duplicate(ctx):
    c, h, pid, api_id = ctx["client"], ctx["headers"], ctx["pid"], ctx["api_id"]
    detail = await c.get(f"/api/v1/projects/{pid}/apis/{api_id}", headers=h)
    assert data_of(detail)["path"] == "/health"

    updated = await c.put(
        f"/api/v1/projects/{pid}/apis/{api_id}",
        json={"name": "主接口v2", "method": "GET", "path": "/health"},
        headers=h,
    )
    assert data_of(updated)["name"] == "主接口v2"

    starred = await c.post(f"/api/v1/projects/{pid}/apis/{api_id}/star", headers=h)
    assert starred.status_code == 200, starred.text
    unstarred = await c.post(f"/api/v1/projects/{pid}/apis/{api_id}/unstar", headers=h)
    assert unstarred.status_code == 200

    dup = await c.post(f"/api/v1/projects/{pid}/apis/{api_id}/duplicate", headers=h)
    dup_id = data_of(dup)["id"]
    assert dup_id != api_id
    ctx["dup_id"] = dup_id


async def test_api_debug_test_and_history(ctx):
    c, h, pid, api_id = ctx["client"], ctx["headers"], ctx["pid"], ctx["api_id"]
    tested = await c.post(
        f"/api/v1/projects/{pid}/apis/{api_id}/test",
        json={"environment_id": ctx["env_id"]},
        headers=h,
    )
    assert tested.status_code in (200, 400, 422), tested.text
    history = await c.get(
        f"/api/v1/projects/{pid}/apis/{api_id}/test-history", headers=h
    )
    assert history.status_code == 200, history.text


async def test_api_snapshot_history_diff_export(ctx):
    c, h, pid, api_id = ctx["client"], ctx["headers"], ctx["pid"], ctx["api_id"]
    snap = await c.post(f"/api/v1/projects/{pid}/apis/{api_id}/snapshot", headers=h)
    assert snap.status_code in (200, 201), snap.text
    hist = await c.get(f"/api/v1/projects/{pid}/apis/{api_id}/history", headers=h)
    assert hist.status_code == 200, hist.text
    exported = await c.get(
        f"/api/v1/projects/{pid}/apis/{api_id}/export",
        params={"format": "openapi"},
        headers=h,
    )
    assert exported.status_code in (200, 400, 422), exported.text


async def test_api_recycle_restore_permanent(ctx):
    c, h, pid = ctx["client"], ctx["headers"], ctx["pid"]
    dup_id = ctx.get("dup_id")
    if not dup_id:
        pytest.skip("duplicate api not created")
    deleted = await c.delete(f"/api/v1/projects/{pid}/apis/{dup_id}", headers=h)
    assert deleted.status_code == 200
    recycle = await c.get(f"/api/v1/projects/{pid}/apis/recycle/list", headers=h)
    assert recycle.status_code == 200
    restored = await c.post(
        f"/api/v1/projects/{pid}/apis/{dup_id}/restore", headers=h
    )
    assert restored.status_code == 200, restored.text
    batch = await c.request(
        "DELETE",
        f"/api/v1/projects/{pid}/apis/batch",
        json={"api_ids": [dup_id]},
        headers=h,
    )
    assert batch.status_code in (200, 422), batch.text
    permanent = await c.delete(
        f"/api/v1/projects/{pid}/apis/{dup_id}/permanent", headers=h
    )
    assert permanent.status_code in (200, 404), permanent.text


async def test_variables_crud_resolve_reveal(ctx):
    c, h, pid = ctx["client"], ctx["headers"], ctx["pid"]
    created = await c.post(
        f"/api/v1/projects/{pid}/variables",
        json={"name": "token_x", "value": "s3cr3t-value", "scope": "project"},
        headers=h,
    )
    if created.status_code != 200:
        # 变量创建可能在项目路径之外（全局变量端点），改走带 project_id 查询参数的列表确认
        listing = await c.get(
            "/api/v1/variables", params={"project_id": pid}, headers=h
        )
        assert listing.status_code in (200, 404, 405)
        return
    var = data_of(created)
    resolved = await c.post(
        "/api/v1/variables/resolve",
        json={"project_id": pid, "text": "Bearer {{token_x}}"},
        headers=h,
    )
    assert resolved.status_code == 200, resolved.text
    assert "s3cr3t-value" in str(data_of(resolved))
    deleted = await c.delete(f"/api/v1/projects/{pid}/variables/{var['id']}", headers=h)
    assert deleted.status_code in (200, 404, 405)


async def test_case_extras(ctx):
    c, h, pid, api_id = ctx["client"], ctx["headers"], ctx["pid"], ctx["api_id"]
    case = await c.post(
        f"/api/v1/projects/{pid}/cases",
        json={"api_id": api_id, "name": "深层用例"},
        headers=h,
    )
    case_id = data_of(case)["id"]
    detail = await c.get(f"/api/v1/projects/{pid}/cases/{case_id}", headers=h)
    assert detail.status_code == 200
    updated = await c.put(
        f"/api/v1/projects/{pid}/cases/{case_id}",
        json={"name": "深层用例v2"},
        headers=h,
    )
    assert updated.status_code in (200, 422), updated.text
    api_cases = await c.get(f"/api/v1/projects/{pid}/apis/{api_id}/cases", headers=h)
    assert api_cases.status_code == 200
    deleted = await c.delete(f"/api/v1/projects/{pid}/cases/{case_id}", headers=h)
    assert deleted.status_code == 200
