import json
import time
from uuid import uuid4

from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from app.core.errors import AppError


class Cache:
    def __init__(self, url: str):
        self.client = Redis.from_url(
            url, decode_responses=True, socket_timeout=2, socket_connect_timeout=2,
            retry=Retry(NoBackoff(), 0),
        )

    def get(self, key: str):
        try:
            raw = self.client.get(key)
            return json.loads(raw) if raw else None
        except (RedisError, ValueError):
            return None

    def put(self, key: str, value, ttl: int):
        try:
            self.client.set(key, json.dumps(value, ensure_ascii=False), ex=ttl)
        except RedisError:
            pass

    def poke_worker(self):
        try:
            self.client.set("nexusai:worker:wake", "1", ex=15)
        except RedisError:
            pass

    def worker_notified(self) -> bool:
        try:
            return bool(self.client.delete("nexusai:worker:wake"))
        except RedisError:
            return False

    def rate_limit(self, scope: str, subject: str, limit: int):
        key = f"nexusai:rate:{scope}:{subject}:{int(time.time()) // 60}"
        try:
            with self.client.pipeline() as pipe:
                count, _ = pipe.incr(key).expire(key, 90).execute()
        except RedisError as exc:
            raise AppError(503, "rate_store_unavailable", "请求频率服务暂不可用，请稍后重试") from exc
        if count > limit:
            raise AppError(429, "rate_limit", "请求太频繁，请稍后重试")

    def acquire_summary(self, user_id: str) -> str:
        key = f"nexusai:summary:active:{user_id}"
        owner = str(uuid4())
        try:
            acquired = self.client.set(key, owner, nx=True, ex=330)
        except RedisError as exc:
            raise AppError(503, "rate_store_unavailable", "任务状态服务暂不可用，请稍后重试") from exc
        if not acquired:
            raise AppError(409, "summary_active", "已有总结正在生成，请完成后再试")
        return owner

    def release_summary(self, user_id: str, owner: str):
        key = f"nexusai:summary:active:{user_id}"
        try:
            with self.client.pipeline() as pipe:
                pipe.watch(key)
                if pipe.get(key) == owner:
                    pipe.multi()
                    pipe.delete(key)
                    pipe.execute()
        except RedisError:
            # The lease expires if Redis becomes unavailable.
            pass
