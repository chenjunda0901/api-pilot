"""WS / SSE 连接管理器单元测试：房间广播、死连接清理、队列满丢弃。"""

import asyncio
import json

import pytest

from app.services.sse_manager import SSEManager
from app.services.ws_manager import WSConnectionManager


class FakeWebSocket:
    def __init__(self, fail_send: bool = False):
        self.accepted = False
        self.sent: list[str] = []
        self.fail_send = fail_send

    async def accept(self):
        self.accepted = True

    async def send_text(self, payload: str):
        if self.fail_send:
            raise RuntimeError("connection closed")
        self.sent.append(payload)


async def test_ws_connect_disconnect_rooms():
    mgr = WSConnectionManager()
    ws1, ws2 = FakeWebSocket(), FakeWebSocket()
    await mgr.connect(ws1, "room-a")
    await mgr.connect(ws2, "room-a")
    assert ws1.accepted and ws2.accepted
    assert len(mgr._rooms["room-a"]) == 2

    await mgr.disconnect(ws1, "room-a")
    assert mgr._rooms["room-a"] == [ws2]

    await mgr.disconnect(ws2, "room-a")
    assert "room-a" not in mgr._rooms

    # 断开不存在的房间不报错
    await mgr.disconnect(ws1, "no-such-room")


async def test_ws_broadcast_and_dead_cleanup():
    mgr = WSConnectionManager()
    good, dead = FakeWebSocket(), FakeWebSocket(fail_send=True)
    await mgr.connect(good, "r1")
    await mgr.connect(dead, "r1")

    await mgr.broadcast("r1", {"type": "progress", "pct": 50})
    assert len(good.sent) == 1
    payload = json.loads(good.sent[0])
    assert payload == {"type": "progress", "pct": 50}
    # 发送失败的连接被清理
    assert mgr._rooms["r1"] == [good]

    # 空房间广播直接返回
    await mgr.broadcast("empty-room", {"x": 1})


async def test_sse_subscribe_publish_unsubscribe():
    mgr = SSEManager()
    q1 = await mgr.subscribe(7)
    q2 = await mgr.subscribe(7)
    other = await mgr.subscribe(8)

    await mgr.publish(7, "ping", {"n": 1})
    for q in (q1, q2):
        item = q.get_nowait()
        assert item["event"] == "ping"
        assert json.loads(item["data"]) == {"n": 1}
    assert other.empty()

    await mgr.unsubscribe(7, q1)
    assert mgr._queues[7] == [q2]
    await mgr.unsubscribe(7, q2)
    assert 7 not in mgr._queues
    # 重复退订不报错
    await mgr.unsubscribe(7, q2)


async def test_sse_publish_notification_shape():
    mgr = SSEManager()
    q = await mgr.subscribe(3)
    await mgr.publish_notification(3, 42, "标题", "内容", notif_type="warn", link="/x")
    item = q.get_nowait()
    assert item["event"] == "notification"
    data = json.loads(item["data"])
    assert data["id"] == 42
    assert data["title"] == "标题"
    assert data["type"] == "warn"
    assert data["link"] == "/x"


async def test_sse_full_queue_dropped():
    mgr = SSEManager()
    q = await mgr.subscribe(9)
    # 灌满队列（maxsize=100）
    for i in range(100):
        q.put_nowait({"event": "filler", "data": "{}"})
    assert q.full()
    await mgr.publish(9, "overflow", {"n": i})
    # 满队列被判定为死队列并移除（用户键残留空列表，已登记为小瑕疵）
    assert mgr._queues[9] == []


@pytest.mark.asyncio
async def test_sse_publish_no_subscribers():
    mgr = SSEManager()
    await mgr.publish(404, "noop", {})
