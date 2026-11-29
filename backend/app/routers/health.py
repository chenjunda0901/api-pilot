"""健康检查路由（无 /api/v1 前缀）。"""

import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import settings
from app.database import engine
from app.services.health import ComponentStatus, HealthChecker
from app.utils.response import success
from app.utils.scheduler import scheduler as ap_scheduler

logger = logging.getLogger("api_pilot.routers.health")
router = APIRouter(tags=["Health"])


@router.head("/api/v1/ping", summary="心跳检测", include_in_schema=False)
@router.get("/api/v1/ping", summary="心跳检测", include_in_schema=False)
async def ping():
    """前端连接保活检测。返回空 200 即可。"""
    return ""


async def _check_db() -> ComponentStatus:
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return ComponentStatus(name="db", status="ok")
    except Exception as exc:  # pragma: no cover - 仅在数据库不可用时触发
        return ComponentStatus(name="db", status="down", detail=str(exc))


async def _collect() -> tuple[dict, bool]:
    """汇总依赖状态，返回 (body, healthy)。"""
    checker = HealthChecker(scheduler=ap_scheduler)
    db_status = await _check_db()
    scheduler_status = await checker.check_scheduler()
    # DB 是关键依赖：不可用则整体 down（503）；调度器只影响定时任务，降级但仍可服务
    if db_status.status == "down":
        overall = "down"
    elif scheduler_status.status == "down":
        overall = "degraded"
    else:
        overall = "ok"
    body = {
        "status": overall,
        "components": {
            "db": db_status.to_dict(),
            "scheduler": scheduler_status.to_dict(),
        },
    }
    return body, overall != "down"


@router.get("/api/health", summary="Docker 健康检查别名", include_in_schema=False)
@router.get("/health", summary="综合健康检查")
async def health():
    """返回服务整体健康状态（含各依赖）。依赖不健康时返回 503，便于编排器摘流量。"""
    body, healthy = await _collect()
    body["version"] = "1.0.0"
    body["environment"] = settings.ENVIRONMENT
    resp = success(body)
    resp.status_code = 200 if healthy else 503
    return resp


@router.get("/metrics", summary="Prometheus 指标（根路径别名）", include_in_schema=False)
async def metrics_alias():
    """Prometheus 抓取惯例是无前缀 /metrics；实现复用 /api/v1/metrics。"""
    from app.routers.system import metrics as system_metrics

    return await system_metrics()


@router.get("/health/live", summary="Liveness 探针")
async def health_live():
    """Liveness：仅判断应用是否存活，不做依赖检查。"""
    return {"status": "ok"}


@router.get("/health/ready", summary="Readiness 探针（含依赖）")
async def health_ready():
    """Readiness：检查 DB / scheduler 等依赖是否就绪。依赖不健康时返回 503。"""
    body, healthy = await _collect()
    return JSONResponse(status_code=200 if healthy else 503, content=body)
