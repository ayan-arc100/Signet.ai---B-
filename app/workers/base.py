import json
from datetime import UTC, datetime
from typing import Any

import redis.asyncio as aioredis
from sqlalchemy import select

from app.config import settings
from app.database import async_session_factory
from app.models.job import Job


class BaseWorker:
    """Worker base class providing synchronized progress tracking to Redis and Postgres."""

    def __init__(self) -> None:
        self.redis_url = settings.REDIS_URL

    async def _get_redis(self) -> aioredis.Redis | None:
        try:
            r = aioredis.from_url(self.redis_url, socket_timeout=1.0, decode_responses=True)
            await r.ping()
            return r
        except (aioredis.RedisError, OSError):
            return None

    async def update_progress(self, job_id: str, progress: int, stage: str) -> None:
        # Fast write to Redis
        r = await self._get_redis()
        if r:
            try:
                await r.hset(
                    f"job:{job_id}",
                    mapping={
                        "status": "running",
                        "progress": str(progress),
                        "stage": stage,
                    },
                )
            except aioredis.RedisError:
                pass
            finally:
                await r.aclose()

        # Update DB periodically or on stage change
        async with async_session_factory() as session:
            stmt = select(Job).where(Job.id == job_id)
            res = await session.execute(stmt)
            job = res.scalar_one_or_none()
            if job:
                job.status = "running"
                job.progress = progress
                job.stage = stage
                await session.commit()

    async def complete(self, job_id: str, result: dict[str, Any]) -> None:
        now = datetime.now(UTC)

        # Write final state to Postgres
        async with async_session_factory() as session:
            stmt = select(Job).where(Job.id == job_id)
            res = await session.execute(stmt)
            job = res.scalar_one_or_none()
            if job:
                job.status = "succeeded"
                job.progress = 100
                job.stage = "Done"
                job.result = result
                job.finished_at = now
                await session.commit()

        # Write to Redis
        r = await self._get_redis()
        if r:
            try:
                await r.hset(
                    f"job:{job_id}",
                    mapping={
                        "status": "succeeded",
                        "progress": "100",
                        "stage": "Done",
                        "result": json.dumps(result),
                        "finished_at": now.isoformat(),
                    },
                )
            except aioredis.RedisError:
                pass
            finally:
                await r.aclose()

    async def fail(
        self,
        job_id: str,
        code: str,
        message: str,
        retryable: bool = False,
    ) -> None:
        now = datetime.now(UTC)
        error_payload = {
            "code": code,
            "message": message,
            "retryable": retryable,
        }

        async with async_session_factory() as session:
            stmt = select(Job).where(Job.id == job_id)
            res = await session.execute(stmt)
            job = res.scalar_one_or_none()
            if job:
                job.status = "failed"
                job.stage = "Failed"
                job.error = error_payload
                job.finished_at = now
                await session.commit()

        r = await self._get_redis()
        if r:
            try:
                await r.hset(
                    f"job:{job_id}",
                    mapping={
                        "status": "failed",
                        "stage": "Failed",
                        "error": json.dumps(error_payload),
                        "finished_at": now.isoformat(),
                    },
                )
            except aioredis.RedisError:
                pass
            finally:
                await r.aclose()

