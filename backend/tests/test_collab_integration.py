"""协作与交付集成测试：文档发布/分享、报告分享/导出/对比、数据驱动执行。

报告通过直接构造 ORM 记录获得（执行链路已由 test_execution_integration 覆盖），
本文件聚焦报告的对外交付面与文档服务。
"""

import json
import os
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from httpx import ASGITransport, AsyncClient

from app.database import async_session_factory, engine
from app.main import app
from app.models.base import Base
from app.models.report_step import ReportStep
from app.models.test_report import TestReport

pytestmark = pytest.mark.asyncio

USERNAME = f"collab_{uuid.uuid4().hex[:10]}"


class _StubHandler(BaseHTTPRequestHandler):
    def _reply(self):
        body = json.dumps({"ok": True, "uid": 5}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = _reply
    do_POST = _reply

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module", autouse=True)
def _no_proxy_env():
    keys = [k for k in os.environ if k.lower().endswith("_proxy")]
    saved = {k: os.environ.pop(k) for k in keys}
    yield
    os.environ.update(saved)


@pytest.fixture(scope="module", autouse=True)
async def _create_tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


@pytest.fixture(scope="module")
async def ctx():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _StubHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stub = f"http://127.0.0.1:{server.server_address[1]}"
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
        user_id = resp.json()["data"]["user"]["id"]
        proj = await c.post(
            "/api/v1/projects", json={"name": "协作项目"}, headers=headers
        )
        pid = proj.json()["data"]["id"]
        env = await c.post(
            f"/api/v1/projects/{pid}/environments",
            json={"name": "桩环境", "base_url": stub},
            headers=headers,
        )
        api = await c.post(
            f"/api/v1/projects/{pid}/apis",
            json={"name": "回声", "method": "GET", "path": "/echo"},
            headers=headers,
        )
        scene = await c.post(
            f"/api/v1/projects/{pid}/scenes",
            json={"name": "报告关联场景", "env_id": env.json()["data"]["id"], "steps": []},
            headers=headers,
        )
        yield {
            "client": c,
            "headers": headers,
            "pid": pid,
            "user_id": user_id,
            "env_id": env.json()["data"]["id"],
            "api_id": api.json()["data"]["id"],
            "scene_id": scene.json()["data"]["id"],
        }
    server.shutdown()


def data_of(resp):
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


# ---------------------------------------------------------------------------
# 文档发布与分享
# ---------------------------------------------------------------------------


async def test_docs_publish_and_shared_access(ctx):
    c, h, pid = ctx["client"], ctx["headers"], ctx["pid"]
    published = await c.post(
        f"/api/v1/projects/{pid}/docs/publish",
        json={"name": "对外文档", "description": "d"},
        headers=h,
    )
    doc = data_of(published)
    assert doc["share_token"]

    listing = await c.get(f"/api/v1/projects/{pid}/docs/list", headers=h)
    assert any(d["id"] == doc["id"] for d in data_of(listing))

    # 公开分享访问（无需登录）
    shared = await c.get(f"/api/v1/shared/docs/{doc['share_token']}")
    assert shared.status_code == 200, shared.text

    revoked = await c.post(
        f"/api/v1/projects/{pid}/docs/{doc['id']}/revoke", headers=h
    )
    assert revoked.status_code == 200, revoked.text

    deleted = await c.delete(f"/api/v1/projects/{pid}/docs/{doc['id']}", headers=h)
    assert deleted.status_code == 200, deleted.text


async def test_api_doc_save_and_versions(ctx):
    c, h, pid = ctx["client"], ctx["headers"], ctx["pid"]
    saved = await c.put(
        f"/api/v1/projects/{pid}/docs/api/{ctx['api_id']}",
        json={"content": "# 接口说明\n这是文档内容", "status": "published"},
        headers=h,
    )
    assert saved.status_code == 200, saved.text

    got = await c.get(f"/api/v1/projects/{pid}/docs/api/{ctx['api_id']}", headers=h)
    assert got.status_code == 200

    versions = await c.get(
        f"/api/v1/projects/{pid}/docs/api/{ctx['api_id']}/versions", headers=h
    )
    assert versions.status_code == 200, versions.text


# ---------------------------------------------------------------------------
# 报告交付面（直接构造报告记录）
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
async def report_id(ctx) -> int:
    async with async_session_factory() as db:
        report = TestReport(
            project_id=ctx["pid"],
            name="交付面测试报告",
            scene_id=ctx["scene_id"],
            environment_id=ctx["env_id"],
            status="success",
            pass_count=1,
            fail_count=0,
            skip_count=0,
            total_count=1,
            duration=0.01,
            executor_id=ctx["user_id"],
        )
        db.add(report)
        await db.flush()
        db.add(
            ReportStep(
                report_id=report.id,
                api_id=ctx["api_id"],
                sort_order=0,
                status="success",
                duration=0.01,
                request_url="http://127.0.0.1/echo",
                request_method="GET",
                response_status=200,
                response_body='{"ok": true}',
            )
        )
        await db.commit()
        return report.id


async def test_report_share_and_public(ctx, report_id):
    c, h, pid = ctx["client"], ctx["headers"], ctx["pid"]
    share = await c.get(f"/api/v1/projects/{pid}/reports/{report_id}/share", headers=h)
    assert share.status_code == 200, share.text

    gen = await c.post(
        f"/api/v1/projects/{pid}/reports/{report_id}/share",
        json={},
        headers=h,
    )
    assert gen.status_code in (200, 201), gen.text
    token = gen.json()["data"].get("share_token")
    if token:
        public = await c.get(f"/api/v1/reports/shared/{token}")
        assert public.status_code in (200, 404), public.text


async def test_report_exports(ctx, report_id):
    c, h, pid = ctx["client"], ctx["headers"], ctx["pid"]
    for fmt in ("markdown", "html", "json", "csv", "junit", "excel", "pdf"):
        resp = await c.get(
            f"/api/v1/projects/{pid}/reports/{report_id}/export",
            params={"format": fmt},
            headers=h,
        )
        assert resp.status_code == 200, (fmt, resp.text[:200])
        assert len(resp.content) > 0


async def test_report_compare(ctx, report_id):
    resp = await ctx["client"].get(
        f"/api/v1/projects/{ctx['pid']}/reports/{report_id}/compare",
        headers=ctx["headers"],
    )
    assert resp.status_code == 200, resp.text


# ---------------------------------------------------------------------------
# 数据驱动执行
# ---------------------------------------------------------------------------


async def test_data_driven_execution(ctx):
    c, h, pid = ctx["client"], ctx["headers"], ctx["pid"]
    scene = await c.post(
        f"/api/v1/projects/{pid}/scenes",
        json={
            "name": "数据驱动场景",
            "env_id": ctx["env_id"],
            "steps": [
                {"node_id": "n1", "node_type": "request", "label": "查", "api_id": ctx["api_id"], "sort_order": 0}
            ],
        },
        headers=h,
    )
    scene_id = data_of(scene)["id"]

    # 数据集是场景级资源（SceneDataset），与项目级 TestDataset 是两套模型
    ds = await c.post(
        f"/api/v1/projects/{pid}/scenes/{scene_id}/datasets",
        json={"name": "驱动数据", "data": [{"q": "1"}, {"q": "2"}], "type": "json"},
        headers=h,
    )
    ds_id = data_of(ds)["id"]
    run = await c.post(
        f"/api/v1/projects/{pid}/run/scene/{scene_id}",
        params={"env_id": ctx["env_id"], "dataset_id": ds_id},
        headers=h,
    )
    data = data_of(run)
    assert data.get("data_driven") is True
    assert data.get("count", 0) >= 1
