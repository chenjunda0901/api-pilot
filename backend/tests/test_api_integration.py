"""API 集成测试：通过 ASGI 传输层走完整请求链路（中间件→路由→服务→DB）。

覆盖核心资源的主干流程：注册/登录/鉴权、项目、环境、目录、接口、用例、
场景、变量、系统指标。此前 CI 仅有冒烟测试（应用可导入 + 健康探针），
业务功能验证全靠前端 e2e；本文件补上后端侧的功能级回归网。
"""

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.database import engine
from app.main import app
from app.models.base import Base

pytestmark = pytest.mark.asyncio

USERNAME = f"itest_{uuid.uuid4().hex[:10]}"
PASSWORD = "ItestPass123"


@pytest.fixture(scope="module", autouse=True)
async def _create_tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


@pytest.fixture(scope="module")
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c


@pytest.fixture(scope="module")
async def auth(client) -> dict:
    """注册一个全新用户，返回 (client 已带 token 的 headers, user_id)。"""
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "username": USERNAME,
            "password": PASSWORD,
            "nickname": "集成测试",
            "email": f"{USERNAME}@example.com",
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    token = data["access_token"]
    return {"headers": {"Authorization": f"Bearer {token}"}, "user_id": data["user"]["id"]}


def data_of(resp):
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def items_of(resp):
    """列表接口统一分页结构 {items, total, page, page_size}，兼容裸列表。"""
    data = data_of(resp)
    if isinstance(data, dict) and "items" in data:
        return data["items"]
    return data


# ---------------------------------------------------------------------------
# 鉴权
# ---------------------------------------------------------------------------


async def test_register_duplicate_rejected(client, auth):
    # auth 夹具已注册 USERNAME，同名同邮箱再次注册必须被拒
    resp = await client.post(
        "/api/v1/auth/register",
        json={"username": USERNAME, "password": PASSWORD, "email": f"{USERNAME}@example.com"},
    )
    assert resp.status_code != 200


async def test_login_wrong_password_rejected(client):
    resp = await client.post(
        "/api/v1/auth/login", json={"username": USERNAME, "password": "wrong-pass"}
    )
    assert resp.status_code != 200


async def test_login_and_me(client, auth):
    resp = await client.post(
        "/api/v1/auth/login", json={"username": USERNAME, "password": PASSWORD}
    )
    data = data_of(resp)
    assert data["access_token"]

    me = await client.get("/api/v1/auth/me", headers=auth["headers"])
    assert data_of(me)["username"] == USERNAME

    anon = await client.get("/api/v1/auth/me")
    assert anon.status_code in (401, 403)


async def test_validation_error_shape(client):
    resp = await client.post(
        "/api/v1/auth/register", json={"username": "ab", "password": "123"}
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# 项目全流程
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
async def project(client, auth) -> dict:
    resp = await client.post(
        "/api/v1/projects",
        json={"name": "集成测试项目", "description": "由 test_api_integration 创建"},
        headers=auth["headers"],
    )
    return data_of(resp)


async def test_project_crud(client, auth, project):
    pid = project["id"]
    listing = await client.get("/api/v1/projects", headers=auth["headers"])
    assert any(p["id"] == pid for p in items_of(listing))

    detail = await client.get(f"/api/v1/projects/{pid}", headers=auth["headers"])
    assert data_of(detail)["name"] == "集成测试项目"

    updated = await client.put(
        f"/api/v1/projects/{pid}",
        json={"name": "集成测试项目-改名", "description": "d2"},
        headers=auth["headers"],
    )
    assert data_of(updated)["name"] == "集成测试项目-改名"

    missing = await client.get("/api/v1/projects/99999999", headers=auth["headers"])
    assert missing.status_code in (400, 404)


async def test_project_global_config(client, auth, project):
    pid = project["id"]
    cfg = await client.get(f"/api/v1/projects/{pid}/global-config", headers=auth["headers"])
    assert cfg.status_code == 200
    put = await client.post(
        f"/api/v1/projects/{pid}/global-variables",
        json={"key": "base_host", "value": "api.example.com"},
        headers=auth["headers"],
    )
    assert put.status_code == 200, put.text


# ---------------------------------------------------------------------------
# 环境 / 目录 / 接口 / 用例 / 场景
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
async def env(client, auth, project) -> dict:
    resp = await client.post(
        f"/api/v1/projects/{project['id']}/environments",
        json={
            "name": "测试环境",
            "base_url": "https://api.example.com",
            "variables": [{"key": "token", "value": "t0"}],
        },
        headers=auth["headers"],
    )
    return data_of(resp)


async def test_environment_flow(client, auth, project, env):
    pid, eid = project["id"], env["id"]
    listing = await client.get(
        f"/api/v1/projects/{pid}/environments", headers=auth["headers"]
    )
    assert any(e["id"] == eid for e in items_of(listing))

    add_var = await client.post(
        f"/api/v1/projects/{pid}/environments/{eid}/variables",
        json={"key": "region", "value": "cn"},
        headers=auth["headers"],
    )
    assert add_var.status_code == 200, add_var.text

    cloned = await client.post(
        f"/api/v1/projects/{pid}/environments/{eid}/clone",
        json={"name": "测试环境-克隆"},
        headers=auth["headers"],
    )
    assert cloned.status_code in (200, 201), cloned.text

    exported = await client.get(
        f"/api/v1/projects/{pid}/environments/{eid}/export", headers=auth["headers"]
    )
    assert exported.status_code == 200


@pytest.fixture(scope="module")
async def category(client, auth, project) -> dict:
    resp = await client.post(
        f"/api/v1/projects/{project['id']}/categories",
        json={"name": "用户模块"},
        headers=auth["headers"],
    )
    return data_of(resp)


@pytest.fixture(scope="module")
async def api(client, auth, project, category) -> dict:
    resp = await client.post(
        f"/api/v1/projects/{project['id']}/apis",
        json={
            "name": "获取用户",
            "method": "GET",
            "path": "/users/{id}",
            "category_id": category["id"],
            "headers": [{"key": "Accept", "value": "application/json"}],
        },
        headers=auth["headers"],
    )
    return data_of(resp)


async def test_category_and_api_flow(client, auth, project, category, api):
    pid = project["id"]
    tree = await client.get(f"/api/v1/projects/{pid}/categories", headers=auth["headers"])
    assert tree.status_code == 200

    listing = await client.get(f"/api/v1/projects/{pid}/apis", headers=auth["headers"])
    assert any(a["id"] == api["id"] for a in items_of(listing))

    detail = await client.get(
        f"/api/v1/projects/{pid}/apis/{api['id']}", headers=auth["headers"]
    )
    assert data_of(detail)["path"] == "/users/{id}"

    dup = await client.post(
        f"/api/v1/projects/{pid}/apis/{api['id']}/duplicate", headers=auth["headers"]
    )
    assert dup.status_code in (200, 201), dup.text

    renamed = await client.put(
        f"/api/v1/projects/{pid}/categories/{category['id']}",
        json={"name": "用户模块v2"},
        headers=auth["headers"],
    )
    assert renamed.status_code == 200, renamed.text


async def test_case_flow(client, auth, project, api):
    pid = project["id"]
    created = await client.post(
        f"/api/v1/projects/{pid}/cases",
        json={
            "api_id": api["id"],
            "name": "正常获取用户",
            "priority": "P1",
            "assertions": [{"type": "status", "expected": 200}],
        },
        headers=auth["headers"],
    )
    case = data_of(created)
    detail = await client.get(
        f"/api/v1/projects/{pid}/cases/{case['id']}", headers=auth["headers"]
    )
    assert data_of(detail)["name"] == "正常获取用户"

    deleted = await client.delete(
        f"/api/v1/projects/{pid}/cases/{case['id']}", headers=auth["headers"]
    )
    assert deleted.status_code == 200
    recycle = await client.get(
        f"/api/v1/projects/{pid}/cases/recycle/list", headers=auth["headers"]
    )
    assert recycle.status_code == 200
    restored = await client.post(
        f"/api/v1/projects/{pid}/cases/{case['id']}/restore", headers=auth["headers"]
    )
    assert restored.status_code == 200, restored.text


async def test_scene_flow(client, auth, project, env, api):
    pid = project["id"]
    created = await client.post(
        f"/api/v1/projects/{pid}/scenes",
        json={
            "name": "用户主流程",
            "env_id": env["id"],
            "steps": [
                {"name": "步骤1", "api_id": api["id"], "type": "api"},
            ],
        },
        headers=auth["headers"],
    )
    scene = data_of(created)
    detail = await client.get(
        f"/api/v1/projects/{pid}/scenes/{scene['id']}", headers=auth["headers"]
    )
    assert data_of(detail)["name"] == "用户主流程"
    listing = await client.get(f"/api/v1/projects/{pid}/scenes", headers=auth["headers"])
    assert any(s["id"] == scene["id"] for s in items_of(listing))


# ---------------------------------------------------------------------------
# 变量服务
# ---------------------------------------------------------------------------


async def test_variable_service_flow(client, auth, project):
    created = await client.post(
        "/api/v1/variables",
        json={
            "scope": "project",
            "scope_id": project["id"],
            "name": "api_key",
            "value": "secret-value",
            "is_secret": True,
        },
        headers=auth["headers"],
    )
    var = data_of(created)
    listing = await client.get(
        "/api/v1/variables",
        params={
            "project_id": project["id"],
            "scope": "project",
            "scope_id": project["id"],
        },
        headers=auth["headers"],
    )
    assert listing.status_code == 200, listing.text
    assert any(v["id"] == var["id"] for v in items_of(listing))

    resolved = await client.post(
        "/api/v1/variables/resolve",
        params={"project_id": project["id"]},
        json={
            "name": "api_key",
            "scope_stack": [{"scope": "project", "payload": project["id"]}],
        },
        headers=auth["headers"],
    )
    assert resolved.status_code == 200, resolved.text
    # 现状契约：found=True 并回传值。注意：secret 变量同样回传明文且 masked
    # 硬编码为 False，与全仓脱敏口径不一致——已登记进四维审查报告（安全节），
    # 属行为变更，不在本批修复范围。
    assert data_of(resolved)["found"] is True

    deleted = await client.delete(
        f"/api/v1/variables/{var['id']}", headers=auth["headers"]
    )
    assert deleted.status_code == 200, deleted.text


# ---------------------------------------------------------------------------
# 系统与指标
# ---------------------------------------------------------------------------


async def test_metrics_endpoint(client, auth):
    # system 路由无前缀挂在 /api/v1 下，指标端点为 /api/v1/metrics
    resp = await client.get("/api/v1/metrics", headers=auth["headers"])
    assert resp.status_code == 200
    assert "api_pilot" in resp.text or "# HELP" in resp.text or "# TYPE" in resp.text


async def test_openapi_document(client):
    resp = await client.get("/openapi.json")
    assert resp.status_code == 200
    paths = resp.json()["paths"]
    assert len(paths) >= 100  # 与 README 的 176 条路径口径同量级
