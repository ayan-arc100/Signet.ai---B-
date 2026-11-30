import json
import uuid
from datetime import UTC, datetime
from typing import Any

import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.exceptions import ApiError
from app.models.job import Job
from app.schemas.job import JobError, JobSchema


class JobService:
    def __init__(self) -> None:
        self.redis_url = settings.REDIS_URL

    async def _get_redis(self) -> aioredis.Redis | None:
        try:
            r = aioredis.from_url(self.redis_url, socket_timeout=1.0, decode_responses=True)
            await r.ping()
            return r
        except (aioredis.RedisError, OSError):
            return None

    def _job_to_schema(self, job: Job) -> JobSchema[Any]:
        err = JobError(**job.error) if job.error else None
        return JobSchema[Any](
            id=job.id,
            kind=job.kind,  # type: ignore[arg-type]
            status=job.status,  # type: ignore[arg-type]
            progress=job.progress,
            stage=job.stage,
            result=job.result,
            error=err,
            started_at=job.started_at.isoformat(),
            finished_at=job.finished_at.isoformat() if job.finished_at else None,
        )

    async def create_job(
        self,
        db: AsyncSession,
        workspace_id: str,
        project_id: str | None,
        kind: str,
        stage: str = "Queued",
        job_id: str | None = None,
    ) -> Job:
        new_id = job_id or str(uuid.uuid4())
        job = Job(
            id=new_id,
            workspace_id=workspace_id,
            project_id=project_id,
            kind=kind,
            status="queued",
            progress=0,
            stage=stage,
            started_at=datetime.now(UTC),
        )
        db.add(job)
        await db.commit()
        await db.refresh(job)

        r = await self._get_redis()
        if r:
            try:
                mapping_data: dict[str, str | int] = {
                    "id": job.id,
                    "kind": job.kind,
                    "status": job.status,
                    "progress": str(job.progress),
                    "stage": job.stage,
                    "started_at": job.started_at.isoformat(),
                    "project_id": job.project_id or "",
                    "workspace_id": job.workspace_id,
                }
                await r.hset(f"job:{job.id}", mapping=mapping_data)  # type: ignore[arg-type]
                await r.expire(f"job:{job.id}", 3600)  # 1 hour
            except aioredis.RedisError:
                pass
            finally:
                await r.aclose()

        return job

    async def get_job(
        self,
        db: AsyncSession,
        job_id: str,
        workspace_id: str,
    ) -> JobSchema[Any]:
        r = await self._get_redis()
        if r:
            try:
                cached: dict[str, str] = await r.hgetall(f"job:{job_id}")  # type: ignore[assignment]
                if cached and cached.get("workspace_id") == workspace_id:
                    status = cached.get("status", "queued")
                    result_raw = cached.get("result")
                    error_raw = cached.get("error")
                    result = json.loads(result_raw) if result_raw else None
                    error = json.loads(error_raw) if error_raw else None
                    err_schema = JobError(**error) if error else None
                    return JobSchema[Any](
                        id=str(cached["id"]),
                        kind=cached["kind"],  # type: ignore[arg-type]
                        status=status,  # type: ignore[arg-type]
                        progress=int(cached.get("progress", 0)),
                        stage=str(cached.get("stage", "")),
                        result=result,
                        error=err_schema,
                        started_at=str(cached.get("started_at", datetime.now(UTC).isoformat())),
                        finished_at=str(cached["finished_at"]) if cached.get("finished_at") else None,
                    )
            except (aioredis.RedisError, ValueError, json.JSONDecodeError):
                pass
            finally:
                await r.aclose()

        stmt = select(Job).where(Job.id == job_id, Job.workspace_id == workspace_id)
        result = await db.execute(stmt)
        job = result.scalar_one_or_none()
        if not job:
            raise ApiError("NOT_FOUND", f"Job '{job_id}' not found", status=404)

        return self._job_to_schema(job)

    async def cancel_job(
        self,
        db: AsyncSession,
        job_id: str,
        workspace_id: str,
    ) -> JobSchema[Any]:
        stmt = select(Job).where(Job.id == job_id, Job.workspace_id == workspace_id)
        res = await db.execute(stmt)
        job = res.scalar_one_or_none()
        if not job:
            raise ApiError("NOT_FOUND", f"Job '{job_id}' not found", status=404)

        if job.status not in ("queued", "running"):
            return self._job_to_schema(job)

        now = datetime.now(UTC)
        job.status = "failed"
        job.error = {"code": "CANCELLED", "message": "Job cancelled by user", "retryable": False}
        job.finished_at = now
        await db.commit()
        await db.refresh(job)

        r = await self._get_redis()
        if r:
            try:
                mapping_update: dict[str, str] = {
                    "status": "failed",
                    "error": json.dumps(job.error),
                    "finished_at": now.isoformat(),
                }
                await r.hset(f"job:{job_id}", mapping=mapping_update)  # type: ignore[arg-type]
            except aioredis.RedisError:
                pass
            finally:
                await r.aclose()

        return self._job_to_schema(job)
