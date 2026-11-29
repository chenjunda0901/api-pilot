"""可观测性单元测试：Prometheus 指标聚合与渲染格式。"""

from app.middleware.metrics import DURATION_BUCKETS, MetricsRegistry


def _new_registry() -> MetricsRegistry:
    return MetricsRegistry()


def test_observe_http_counts_and_buckets():
    reg = _new_registry()
    reg.observe_http("GET", 200, 0.003, "/api/v1/apis")
    reg.observe_http("GET", 200, 0.08, "/api/v1/apis")
    reg.observe_http("POST", 500, 2.0, "/api/v1/apis")
    reg.observe_http("DELETE", 204, 12.0, "/api/v1/apis/{id}")

    assert reg.requests_total == 4
    assert reg.by_status["200"] == 2
    assert reg.by_status["500"] == 1
    assert reg.by_method["GET"] == 2
    assert reg.slow_requests == 2
    assert reg.duration_count == 4
    assert reg.by_route["/api/v1/apis"] == 3
    # 12s 超出最大桶，只进入 +Inf
    assert sum(reg.duration_buckets.values()) == 3


def test_render_contains_required_series():
    reg = _new_registry()
    reg.observe_http("GET", 200, 0.01, "/x")
    text = reg.render_http()
    assert "api_pilot_http_requests_total 1" in text
    assert 'api_pilot_http_responses_total{status="200"} 1' in text
    assert 'api_pilot_http_requests_by_method_total{method="GET"} 1' in text
    assert "api_pilot_http_request_duration_seconds_bucket" in text
    assert 'le="+Inf"' in text
    assert "api_pilot_http_request_duration_seconds_sum" in text
    assert "api_pilot_http_request_duration_seconds_count 1" in text
    assert "api_pilot_scene_runs_total 0" in text
    # HELP/TYPE 必须成对，Prometheus 才能解析
    help_count = text.count("# HELP")
    type_count = text.count("# TYPE")
    assert help_count == type_count


def test_bucket_is_cumulative_in_render():
    reg = _new_registry()
    for _ in range(3):
        reg.observe_http("GET", 200, 0.002, "/x")
    reg.observe_http("GET", 200, 0.2, "/x")
    text = reg.render_http()
    first = f'api_pilot_http_request_duration_seconds_bucket{{le="{DURATION_BUCKETS[0]}"}} 3'
    last = 'api_pilot_http_request_duration_seconds_bucket{le="+Inf"} 4'
    assert first in text
    assert last in text


def test_observe_scene_counts_failures():
    reg = _new_registry()
    reg.observe_scene(1.5, True)
    reg.observe_scene(2.5, False)
    assert reg.scene_runs_total == 2
    assert reg.scene_failures == 1
    assert reg.scene_duration_sum == 4.0


def test_render_escapes_route_quotes():
    reg = _new_registry()
    reg.observe_http("GET", 200, 0.01, '/weird"path')
    text = reg.render_http()
    assert '\\"path' in text
