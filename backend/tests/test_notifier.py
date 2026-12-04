"""Notifier 单元测试：各渠道请求构建、签名、失败路径（不发真实网络请求）。"""

import json

import pytest

from app.services.notifier import (
    CustomWebhookNotifier,
    DingTalkNotifier,
    EmailNotifier,
    FeishuNotifier,
    NotifierDispatcher,
    NotifierError,
    SlackNotifier,
    WeChatNotifier,
)

pytestmark = pytest.mark.asyncio

PAYLOAD = {"msg_type": "text", "content": {"text": "计划执行完成"}}
VARS = {"status": "passed", "plan_id": 1, "pass_count": 3, "fail_count": 0, "duration_ms": 9}


def test_feishu_build_request_and_sign():
    n = FeishuNotifier(url="https://open.feishu.cn/hook/x", secret="sec")
    method, url, _headers, body = n._build_request(PAYLOAD, VARS)
    assert method == "POST" and url.startswith("https://open.feishu.cn")
    parsed = json.loads(body)
    assert "timestamp" in parsed and "sign" in parsed  # 有 secret 时签名

    plain = FeishuNotifier(url="https://open.feishu.cn/hook/x")
    _, _, _, body2 = plain._build_request(PAYLOAD, VARS)
    assert "sign" not in json.loads(body2)

    with pytest.raises(NotifierError):
        FeishuNotifier(url="")._build_request(PAYLOAD, VARS)


def test_dingtalk_sign():
    n = DingTalkNotifier(
        url="https://oapi.dingtalk.com/robot/send?access_token=t", secret="SEC123"
    )
    _method, _url, _headers, body = n._build_request(PAYLOAD, VARS)
    parsed = json.loads(body)
    assert "timestamp" in parsed and "sign" in parsed  # 加签字段在请求体内


def test_wechat_and_slack_payloads():
    w = WeChatNotifier(url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=k")
    method, url, _headers, _body = w._build_request(PAYLOAD, VARS)
    assert url.startswith("https://qyapi.weixin.qq.com") and method == "POST"
    s = SlackNotifier(url="https://hooks.slack.com/services/x")
    _method2, url2, _, body2 = s._build_request(PAYLOAD, VARS)
    assert url2.startswith("https://hooks.slack.com")
    assert isinstance(json.loads(body2), dict)


def test_custom_webhook_payload():
    n = CustomWebhookNotifier(url="https://example.com/hook")
    method, url, _headers, _body = n._build_request(PAYLOAD, VARS)
    assert url == "https://example.com/hook" and method == "POST"


async def test_send_without_url_fails_gracefully():
    n = FeishuNotifier(url="")
    result = await n.send(PAYLOAD, VARS)
    assert result.success is False
    assert result.channel == "feishu"


async def test_send_network_error_returns_failure(monkeypatch):
    import httpx

    class _Boom:
        def __init__(self, *a, **kw):
            pass

        async def request(self, *a, **kw):
            raise RuntimeError("network down")

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    monkeypatch.setattr(httpx, "AsyncClient", _Boom)
    n = SlackNotifier(url="https://hooks.slack.com/services/x")
    result = await n.send(PAYLOAD, VARS)
    assert result.success is False


async def test_send_success_with_stubbed_client(monkeypatch):
    import httpx

    class _Resp:
        status_code = 200
        text = '{"StatusCode":0}'

    class _Ok:
        def __init__(self, *a, **kw):
            pass

        async def request(self, *a, **kw):
            return _Resp()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    monkeypatch.setattr(httpx, "AsyncClient", _Ok)
    n = WeChatNotifier(url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=k")
    result = await n.send(PAYLOAD, VARS)
    assert result.success is True
    assert result.status_code == 200


def test_dispatcher_create_channels():
    d = NotifierDispatcher()
    for channel in ("feishu", "dingtalk", "wechat", "slack", "custom", "email"):
        inst = d.create(channel, url="https://example.com/h")
        assert inst is not None and inst.channel == channel
    with pytest.raises(NotifierError):
        d.create("no-such-channel", url="https://example.com/h")


async def test_email_notifier_missing_config_fails():
    n = EmailNotifier(smtp_host="", to_addrs=[])
    result = await n.send(PAYLOAD, VARS)
    assert result.success is False


async def test_dispatch_event_without_db():
    d = NotifierDispatcher(db=None)
    assert await d.dispatch_event({"event": "plan.run.completed"}) == []
