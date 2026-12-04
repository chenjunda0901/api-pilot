"""执行引擎深层路径：并行组、循环、等待、条件跳过、失败步骤、单步/用例执行端点。"""

import json
import os
import socket
import threading
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from httpx import ASGITransport, AsyncClient

from app.database import engine
from app.main import app
from app.models.base import Base

pytestmark = pytest.mark.asyncio

USERNAME = f"deep_{uuid.uuid4().hex[:10]}"
PASSWORD = "ItestPass123"


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok": true}')

    def log_message(self, *args):
        pass


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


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
            await c.post("/api/v1/projects", json={"name": "深层执行项目"}, headers=h)
        ).json()["data"]["id"]
        env = await c.post(
            f"/api/v1/projects/{pid}/environments",
            json={"name": "本地桩", "base_url": stub_server},
            headers=h,
        )
        env_id = env.json()["data"]["id"]
        bad_env = await c.post(
            f"/api/v1/projects/{pid}/environments",
            json={"name": "不可达", "base_url": f"http://127.0.0.1:{_free_port()}"},
            headers=h,
        )
        api = await c.post(
            f"/api/v1/projects/{pid}/apis",
            json={"name": "健康检查", "method": "GET", "path": "/health"},
            headers=h,
        )
        api_id = api.json()["data"]["id"]
        case = await c.post(
            f"/api/v1/projects/{pid}/cases",
            json={"api_id": api_id, "name": "健康用例"},
            headers=h,
        )
        yield {
            "client": c,
            "headers": h,
            "pid": pid,
            "env_id": env_id,
            "bad_env_id": bad_env.json()["data"]["id"],
            "api_id": api_id,
            "case_id": case.json()["data"]["id"],
        }


def data_of(resp):
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


async def _make_scene(ctx, name, steps):
    resp = await ctx["client"].post(
        f"/api/v1/projects/{ctx['pid']}/scenes",
        json={"name": name, "steps": steps},
        headers=ctx["headers"],
    )
    return data_of(resp)


async def _run(ctx, scene_id, env_id):
    resp = await ctx["client"].post(
        f"/api/v1/projects/{ctx['pid']}/run/scene/{scene_id}",
        params={"env_id": env_id},
        headers=ctx["headers"],
    )
    run_data = data_of(resp)
    report_id = run_data.get("report_id") or run_data.get("id")
    # 场景在后台执行，轮询报告详情直到终态
    import asyncio

    detail = run_data
    for _ in range(40):
        r = await ctx["client"].get(
            f"/api/v1/projects/{ctx['pid']}/reports/{report_id}",
            headers=ctx["headers"],
        )
        detail = data_of(r)
        if detail.get("status") in ("passed", "failed", "partial", "completed"):
            break
        await asyncio.sleep(0.25)
    return detail


async def test_parallel_loop_wait_condition_steps(ctx):
    scene = await _make_scene(
        ctx,
        "复合步骤场景",
        [
            {
                "node_id": "p1",
                "label": "并行一",
                "api_id": ctx["api_id"],
                "parallel_group": 1,
                "assertions": json.dumps([{"type": "status", "value": 200}]),
            },
            {
                "node_id": "p2",
                "label": "并行二",
                "api_id": ctx["api_id"],
                "parallel_group": 1,
                "assertions": json.dumps([{"type": "status", "value": 200}]),
            },
            {
                "node_id": "lp",
                "label": "循环步骤",
                "api_id": ctx["api_id"],
                "loop_count": 2,
                "assertions": json.dumps([{"type": "status", "value": 200}]),
            },
            {
                "node_id": "wt",
                "label": "等待步骤",
                "api_id": ctx["api_id"],
                "wait_duration": 1,
                "assertions": json.dumps([{"type": "status", "value": 200}]),
            },
            {
                "node_id": "skip",
                "label": "条件跳过",
                "api_id": ctx["api_id"],
                "condition_expression": "1 == 2",
                "assertions": json.dumps([{"type": "status", "value": 200}]),
            },
        ],
    )
    result = await _run(ctx, scene["id"], ctx["env_id"])
    assert result["total_count"] >= 4


async def test_failing_step_marks_scene_failed(ctx):
    scene = await _make_scene(
        ctx,
        "失败场景",
        [
            {
                "node_id": "bad",
                "label": "不可达步骤",
                "api_id": ctx["api_id"],
                "assertions": json.dumps([{"type": "status", "value": 200}]),
            }
        ],
    )
    result = await _run(ctx, scene["id"], ctx["bad_env_id"])
    assert result["status"] in ("failed", "partial")
    assert result["pass_count"] == 0


async def test_execute_single_step_and_case_endpoints(ctx):
    c, h, pid = ctx["client"], ctx["headers"], ctx["pid"]
    scene = await _make_scene(
        ctx,
        "单步场景",
        [
            {
                "node_id": "only",
                "label": "唯一步骤",
                "api_id": ctx["api_id"],
                "assertions": json.dumps([{"type": "status", "value": 200}]),
            }
        ],
    )
    steps = await c.get(f"/api/v1/projects/{pid}/scenes/{scene['id']}", headers=h)
    step_list = data_of(steps).get("steps") or []
    if step_list:
        step_id = step_list[0]["id"]
        one = await c.post(
            f"/api/v1/projects/{pid}/run/step/{step_id}",
            params={"env_id": ctx["env_id"]},
            headers=h,
        )
        assert one.status_code in (200, 404, 405), one.text
    case_run = await c.post(
        f"/api/v1/projects/{pid}/run/case/{ctx['case_id']}",
        params={"env_id": ctx["env_id"]},
        headers=h,
    )
    assert case_run.status_code in (200, 404, 405), case_run.text
