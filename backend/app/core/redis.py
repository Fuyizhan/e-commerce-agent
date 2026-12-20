import redis.asyncio as aioredis

from app.config import get_settings

_settings = get_settings()
redis_client = aioredis.from_url(_settings.redis_url, decode_responses=True)


def get_redis():
    return redis_client


async def reset_redis() -> None:
    global redis_client
    await redis_client.aclose()
    redis_client = aioredis.from_url(_settings.redis_url, decode_responses=True)