import redis.asyncio as aioredis
from fastapi import APIRouter
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.database import engine

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check() -> dict[str, str]:
    db_status = "disconnected"
    redis_status = "disconnected"

    # Check database
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            db_status = "connected"
    except (SQLAlchemyError, OSError):
        db_status = "disconnected"

    # Check redis
    try:
        r = aioredis.from_url(settings.REDIS_URL, socket_timeout=1.0)
        pong = await r.ping()
        if pong:
            redis_status = "connected"
        await r.aclose()
    except (aioredis.RedisError, OSError):
        redis_status = "disconnected"

    overall_status = "ok" if (db_status == "connected" and redis_status == "connected") else "degraded"

    return {
        "status": overall_status,
        "database": db_status,
        "redis": redis_status,
    }


@router.get("/health/live")
async def liveness_check() -> dict[str, str]:
    return {"status": "ok"}
