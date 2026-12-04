"""执行链路集成测试：本地桩 HTTP 服务 + 场景执行 + 报告生成。

开发环境下 SSRF 校验允许 localhost（app/utils/url_validator.py），
因此可用 127.0.0.1 桩服务真实跑通 LinearExecutor 全链路：
变量渲染 → 请求构建 → HTTP 发送 → 断言 → 变量提取 → 报告落库。
这是此前覆盖率最低的核心模块（linear_executor 约 9%）。
"""

import json
import os
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from httpx import ASGITransport, AsyncClient

from app.database import engine
from app.main import app
from app.models.base import Base

pytestmark = pytest.mark.asyncio

USERNAME = f"exec_{uuid.uuid4().hex[:10]}"


class _StubHandler(BaseHTTPRequestHandler):
    def _reply(self):
        body = json.dumps({"ok": True, "token": "tok-123", "n": 42}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = _reply
    do_POST = _reply

    def log_message(self, *args):  # 静默
        pass


@pytest.fixture(scope="module", autouse=True)
def _no_proxy_env():
    """执行引擎的 httpx 客户端默认 trust_env，会读 *_proxy 环境变量；
    CI/沙箱里若设置了代理，本地桩请求会被错误转发。此处临时清除。"""
    keys = [k for k in os.environ if k.lower().endswith("_proxy")]
    saved = {k: os.environ.pop(k) for k in keys}
    yield
    os.environ.update(saved)


@pytest.fixture(scope="module")
def stub_url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _StubHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}"
    server.shutdown()


@pytest.fixture(scope="module", autouse=True)
async def _create_tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


@pytest.fixture(scope="module")
async def ctx(stub_url):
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
            "/api/v1/projects", json={"name": "执行链路项目"}, headers=headers
        )
        pid = proj.json()["data"]["id"]

        env = await c.post(
            f"/api/v1/projects/{pid}/environments",
            json={"name": "本地桩", "base_url": stub_url},
            headers=headers,
        )
        env_id = env.json()["data"]["id"]

        api = await c.post(
            f"/api/v1/projects/{pid}/apis",
            json={"name": "回声接口", "method": "GET", "path": "/echo"},
            headers=headers,
        )
        api_id = api.json()["data"]["id"]

        yield {"client": c, "headers": headers, "pid": pid, "env_id": env_id, "api_id": api_id}


def data_of(resp):
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


async def test_scene_execution_end_to_end(ctx):
    c, h, pid = ctx["client"], ctx["headers"], ctx["pid"]
    scene = await c.post(
        f"/api/v1/projects/{pid}/scenes",
        json={
            "name": "两步场景",
            "env_id": ctx["env_id"],
            "steps": [
                {
                    "node_id": "step-1",
                    "node_type": "request",
                    "label": "第一步",
                    "api_id": ctx["api_id"],
                    "sort_order": 0,
                    "assertions": json.dumps(
                        [{"type": "status", "value": 200},
                         {"type": "body", "path": "$.ok", "value": True}]
                    ),
                    "extract_vars": json.dumps(
                        [{"variable": "tok", "source": "body", "type": "jsonpath", "expression": "$.token"}]
                    ),
                },
                {
                    "node_id": "step-2",
                    "node_type": "request",
                    "label": "第二步",
                    "api_id": ctx["api_id"],
                    "sort_order": 1,
                    "condition_expression": "tok == 'tok-123'",
                },
            ],
        },
        headers=h,
    )
    scene_data = data_of(scene)

    run = await c.post(
        f"/api/v1/projects/{pid}/run/scene/{scene_data['id']}",
        params={"env_id": ctx["env_id"]},
        headers=h,
    )
    run_data = data_of(run)
    report_id = run_data["report_id"]

    report = await c.get(
        f"/api/v1/projects/{pid}/reports/{report_id}", headers=h
    )
    report_data = data_of(report)
    assert report_data["total_count"] == 2
    assert report_data["status"] == "success", report_data
    assert report_data["pass_count"] == 2, report_data
    steps = report_data.get("steps") or []
    if steps:
        assert all(s.get("status") == "success" for s in steps), steps


async def test_case_execution(ctx):
    c, h, pid = ctx["client"], ctx["headers"], ctx["pid"]
    case = await c.post(
        f"/api/v1/projects/{pid}/cases",
        json={
            "api_id": ctx["api_id"],
            "name": "单用例执行",
            "assertions": [{"type": "status", "value": 200}],
        },
        headers=h,
    )
    case_id = data_of(case)["id"]
    run = await c.post(
        f"/api/v1/projects/{pid}/run/case/{case_id}",
        params={"env_id": ctx["env_id"]},
        headers=h,
    )
    assert run.status_code == 200, run.text


async def test_run_scene_not_found(ctx):
    resp = await ctx["client"].post(
        f"/api/v1/projects/{ctx['pid']}/run/scene/99999999",
        params={"env_id": ctx["env_id"]},
        headers=ctx["headers"],
    )
    assert resp.status_code != 200
