"""HTTP / 执行引擎指标采集（Prometheus 文本格式自实现，无额外依赖）。

设计要点：
- 进程内聚合，零外部依赖，单 worker 精确、多 worker 时每个进程各暴露自己的分片
  （Prometheus 侧本就按 instance 聚合，符合多进程语义）。
- 只保留有限基数标签：method / status / 路由模板，避免 path 参数造成基数爆炸。
- 采样开销：一次 dict 更新 + 一次直方图累加，微秒级。
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

# 直方图桶（秒），覆盖 API 网关到慢批量查询
DURATION_BUCKETS: tuple[float, ...] = (
    0.005,
    0.01,
    0.025,
    0.05,
    0.1,
    0.25,
    0.5,
    1.0,
    2.5,
    5.0,
    10.0,
)

_MAX_ROUTE_LABELS = 200


class MetricsRegistry:
    """线程安全的进程内指标聚合器。"""

    def __init__(self) -> None:
        self.started_at = time.time()
        self._lock = threading.Lock()
        self.requests_total = 0
        self.by_status: dict[str, int] = defaultdict(int)
        self.by_method: dict[str, int] = defaultdict(int)
        self.by_route: dict[str, int] = defaultdict(int)
        self.duration_buckets: dict[float, int] = dict.fromkeys(DURATION_BUCKETS, 0)
        self.duration_sum = 0.0
        self.duration_count = 0
        self.inflight = 0
        self.max_inflight = 0
        self.slow_requests = 0
        self.scene_runs_total = 0
        self.scene_duration_sum = 0.0
        self.scene_duration_count = 0
        self.scene_failures = 0

    # ── 采集 ────────────────────────────────────────────────

    def observe_http(self, method: str, status: int, duration: float, route: str) -> None:
        bucket = next((b for b in DURATION_BUCKETS if duration <= b), None)
        with self._lock:
            self.requests_total += 1
            self.by_status[str(status)] += 1
            self.by_method[method] += 1
            if route and len(self.by_route) < _MAX_ROUTE_LABELS:
                self.by_route[route] += 1
            if bucket is not None:
                self.duration_buckets[bucket] += 1
            self.duration_sum += duration
            self.duration_count += 1
            if duration >= 1.0:
                self.slow_requests += 1

    def observe_scene(self, duration: float, success: bool) -> None:
        with self._lock:
            self.scene_runs_total += 1
            self.scene_duration_sum += duration
            self.scene_duration_count += 1
            if not success:
                self.scene_failures += 1

    # ── 渲染 ────────────────────────────────────────────────

    def render_http(self) -> str:
        with self._lock:
            total = self.requests_total
            status_items = sorted(self.by_status.items())
            method_items = sorted(self.by_method.items())
            route_items = sorted(self.by_route.items(), key=lambda kv: -kv[1])[:50]
            buckets = dict(self.duration_buckets)
            dsum = self.duration_sum
            dcount = self.duration_count
            inflight = self.inflight
            max_inflight = self.max_inflight
            slow = self.slow_requests
            scene_runs = self.scene_runs_total
            scene_sum = self.scene_duration_sum
            scene_count = self.scene_duration_count
            scene_fail = self.scene_failures

        lines = [
            "# HELP api_pilot_http_requests_total Total HTTP requests handled",
            "# TYPE api_pilot_http_requests_total counter",
            f"api_pilot_http_requests_total {total}",
        ]
        for method, count in method_items:
            lines.append(f'api_pilot_http_requests_by_method_total{{method="{method}"}} {count}')
        for status, count in status_items:
            lines.append(f'api_pilot_http_responses_total{{status="{status}"}} {count}')

        lines += [
            "# HELP api_pilot_http_request_duration_seconds Request latency histogram",
            "# TYPE api_pilot_http_request_duration_seconds histogram",
        ]
        cumulative = 0
        for bucket in DURATION_BUCKETS:
            cumulative += buckets.get(bucket, 0)
            lines.append(
                f'api_pilot_http_request_duration_seconds_bucket{{le="{bucket}"}} {cumulative}'
            )
        lines.append(f'api_pilot_http_request_duration_seconds_bucket{{le="+Inf"}} {dcount}')
        lines.append(f"api_pilot_http_request_duration_seconds_sum {dsum:.6f}")
        lines.append(f"api_pilot_http_request_duration_seconds_count {dcount}")

        lines += [
            "# HELP api_pilot_http_inflight_requests Requests currently being processed",
            "# TYPE api_pilot_http_inflight_requests gauge",
            f"api_pilot_http_inflight_requests {inflight}",
            f"api_pilot_http_max_inflight_requests {max_inflight}",
            "# HELP api_pilot_http_slow_requests_total Requests slower than 1s",
            "# TYPE api_pilot_http_slow_requests_total counter",
            f"api_pilot_http_slow_requests_total {slow}",
            "# HELP api_pilot_scene_runs_total Scene executions started",
            "# TYPE api_pilot_scene_runs_total counter",
            f"api_pilot_scene_runs_total {scene_runs}",
            f"api_pilot_scene_failures_total {scene_fail}",
            f"api_pilot_scene_duration_seconds_sum {scene_sum:.6f}",
            f"api_pilot_scene_duration_seconds_count {scene_count}",
        ]

        if route_items:
            lines.append(
                "# HELP api_pilot_route_requests_total Requests per route template (top 50)"
            )
            lines.append("# TYPE api_pilot_route_requests_total counter")
            for route, count in route_items:
                safe_route = route.replace("\\", "\\\\").replace('"', '\\"')
                lines.append(
                    f'api_pilot_route_requests_total{{route="{safe_route}"}} {count}'
                )
        return "\n".join(lines) + "\n"


registry = MetricsRegistry()


class MetricsMiddleware(BaseHTTPMiddleware):
    """最外层中间件：统计 QPS、状态码分布、延迟直方图。"""

    async def dispatch(self, request: Request, call_next) -> Response:
        from app.config import settings

        if not settings.METRICS_ENABLED:
            return await call_next(request)
        path = request.url.path
        if path in ("/metrics", "/api/v1/metrics", "/health/live", "/api/v1/ping"):
            return await call_next(request)

        registry.inflight += 1
        registry.max_inflight = max(registry.max_inflight, registry.inflight)
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            duration = time.perf_counter() - start
            registry.inflight -= 1
            route_obj = request.scope.get("route")
            route = getattr(route_obj, "path", "") or ""
            registry.observe_http(request.method, status, duration, route)
