import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import engine
from app.exceptions import (
    ApiError,
    api_error_handler,
    validation_error_handler,
)
from app.routers import (
    analytics,
    health,
    jobs,
    packages,
    presets,
    projects,
    recipients,
    usage,
)
from app.routers import (
    settings as settings_router,
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    # Startup actions: automatically ensure all database tables are created
    from app.database import Base
    import app.models  # noqa: F401
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    # Shutdown actions
    await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Signet.ai API",
        version="0.1.0",
        description="FastAPI backend for Signet.ai",
        lifespan=lifespan,
    )

    # CORS configuration
    cors_origins = [settings.FRONTEND_URL]
    if "localhost" in settings.FRONTEND_URL:
        cors_origins.append(settings.FRONTEND_URL.replace("localhost", "127.0.0.1"))
    elif "127.0.0.1" in settings.FRONTEND_URL:
        cors_origins.append(settings.FRONTEND_URL.replace("127.0.0.1", "localhost"))

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_origin_regex=r"https://.*\.vercel\.app",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Exception handlers matching frontend contract
    app.add_exception_handler(ApiError, api_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]

    # Routers
    app.include_router(health.router, prefix="/api/v1")
    app.include_router(analytics.router, prefix="/api/v1")
    app.include_router(jobs.router, prefix="/api/v1")
    app.include_router(projects.router, prefix="/api/v1")
    app.include_router(packages.router, prefix="/api/v1")
    app.include_router(presets.router, prefix="/api/v1")
    app.include_router(recipients.router, prefix="/api/v1")
    app.include_router(settings_router.router, prefix="/api/v1")
    app.include_router(usage.router, prefix="/api/v1")

    # Static uploads mount for video and poster playback
    os.makedirs(settings.STORAGE_PATH, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=settings.STORAGE_PATH), name="uploads")

    return app


app = create_app()
