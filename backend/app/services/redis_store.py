"""分布式状态后端（可选 Redis）。

单进程部署用内存实现即可；多 worker / 多副本时，幂等键与限流计数必须共享，
否则同一个 Idempotency-Key 打到不同 worker 会重复执行。

约定：
- 只依赖标准库 + 可选 ``redis`` 包；未安装或未配置 ``REDIS_URL`` 时自动降级内存实现。
- 值统一 JSON 序列化，bytes 字段用 base64 包装，避免 pickle 反序列化带来的代码执行面。
"""

from __future__ import annotations

import base64
import json
import logging
from typing import Any

from app.services.idempotency import IdempotencyError, IdempotencyStore

logger = logging.getLogger("service.redis_store")

_KEY_PREFIX = "apipilot:idem:"


def _encode(value: Any) -> str:
    def _default(obj: Any) -> Any:
        if isinstance(obj, (bytes, bytearray)):
            return {"__b64__": base64.b64encode(bytes(obj)).decode("ascii")}
        if isinstance(obj, (set, tuple)):
            return list(obj)
        return str(obj)

    return json.dumps(value, default=_default, ensure_ascii=False)


def _decode(raw: str | bytes | None) -> Any:
    if raw is None:
        return None
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return _restore_bytes(data)


def _restore_bytes(value: Any) -> Any:
    if isinstance(value, dict):
        if set(value.keys()) == {"__b64__"}:
            try:
                return base64.b64decode(value["__b64__"])
            except Exception:
                return value
        return {k: _restore_bytes(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_restore_bytes(v) for v in value]
    return value


class RedisIdempotencyStore:
    """Redis 实现的幂等键存储，接口与 IdempotencyStore 的异步方法一致。"""

    def __init__(self, url: str, default_ttl: int = 86400) -> None:
        import redis.asyncio as aioredis  # 延迟导入，未配置 Redis 时无需安装

        self.default_ttl = default_ttl
        self._redis = aioredis.from_url(url, decode_responses=False)

    @staticmethod
    def _key(key: str) -> str:
        return f"{_KEY_PREFIX}{key}"

    async def aget(self, key: str) -> Any | None:
        if not key:
            raise IdempotencyError("key 不能为空")
        return _decode(await self._redis.get(self._key(key)))

    async def aset(self, key: str, result: Any, ttl_seconds: int | None = None) -> None:
        if not key:
            raise IdempotencyError("key 不能为空")
        ttl = ttl_seconds if ttl_seconds is not None else self.default_ttl
        payload = _encode(result)
        if ttl > 0:
            await self._redis.setex(self._key(key), ttl, payload)
        else:
            await self._redis.set(self._key(key), payload)

    async def adelete(self, key: str) -> None:
        if key:
            await self._redis.delete(self._key(key))

    async def aget_or_set(self, key: str, fingerprint: str) -> tuple[bool, Any | None]:
        """SET NX 占位，命中时校验指纹。"""
        placeholder = _encode(
            {
                "status_code": 0,
                "body": b"",
                "fingerprint": fingerprint,
                "content_type": "application/json",
            }
        )
        created = await self._redis.set(
            self._key(key), placeholder, nx=True, ex=60
        )
        if created:
            return True, None
        cached = _decode(await self._redis.get(self._key(key))) or {}
        if cached.get("fingerprint") != fingerprint:
            raise IdempotencyError("fingerprint mismatch")
        return False, cached

    async def aclose(self) -> None:
        await self._redis.aclose()


def build_idempotency_store(url: str | None = None) -> Any:
    """按配置构造幂等存储：Redis 可用则用它，否则回落到进程内实现。"""
    from app.config import settings

    redis_url = url if url is not None else settings.REDIS_URL
    if not redis_url:
        return IdempotencyStore()
    try:
        store = RedisIdempotencyStore(redis_url)
        logger.info("Idempotency store: redis (%s)", redis_url.split("@")[-1])
        return store
    except Exception as exc:  # pragma: no cover - 依赖缺失时
        logger.warning("Redis 幂等存储不可用，降级内存实现: %s", exc)
        return IdempotencyStore()
