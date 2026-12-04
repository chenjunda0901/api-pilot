"""集中注册所有 FastAPI 路由。"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fastapi import FastAPI

from app.config import settings
from app.routers import (
    apis,
    assertions,
    auth,
    cases,
    categories,
    data_schemas,
    datasets,
    debug_history,
    docs,
    environments,
    health,
    import_export,
    members,
    mock,
    projects,
    reports,
    run,
    scene_categories,
    scenes,
    search,
    system,
    tags,
    variables,
)

logger = logging.getLogger("api_pilot.routers")

API_V1_PREFIX = "/api/v1"

_V1_ROUTERS = (
    auth.router,
    projects.router,
    categories.router,
    apis.router,
    environments.router,
    system.router,
    cases.router,
    scenes.router,
    scene_categories.router,
    reports.router,
    reports.public_router,
    run.router,
    mock.router,
    mock.mock_request_router,
    mock.mock_test_router,
    import_export.router,
    search.router,
    debug_history.router,
    members.router,
    docs.router,
    docs.shared_router,
    data_schemas.router,
    datasets.router,
    assertions.router,
    variables.router,
    tags.router,
)


def register_routers(app: FastAPI) -> None:
    """将业务路由、健康检查路由及条件路由统一挂载到 FastAPI 应用。"""
    for router in _V1_ROUTERS:
        app.include_router(router, prefix=API_V1_PREFIX)

    # 健康检查与心跳探针（无 /api/v1 前缀）
    app.include_router(health.router)

    # 电商 Mock 路由（模拟外部 API）：默认开启，测试环境直接可用
    if settings.MOCK_ECOMMERCE_ENABLED:
        from app.routers.mock_ecommerce import router as mock_ecommerce_router

        app.include_router(mock_ecommerce_router)
        logger.info("电商 Mock 路由已注册（MOCK_ECOMMERCE_ENABLED=true）")

    # 调试路由（仅开发/测试环境，生产环境不注册）
    if not settings.is_production:
        from app.routers.debug import router as debug_router

        app.include_router(debug_router, prefix=API_V1_PREFIX)
