# Signet.ai — Backend Process

> **The complete architectural blueprint and phased implementation guide for the
> Signet.ai Python + FastAPI backend.**
>
> This document is the single source of truth for how the backend is built,
> why each decision was made, and what every phase delivers. Read it end to end
> before writing code. The frontend's `ApiClient` interface
> (`lib/api/types.ts`) is the contract — the backend must satisfy every method,
> return every shape, and honour every invariant documented in `CLAUDE.md`,
> `docs/data-model.md`, and the specs.

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [System Architecture](#2-system-architecture)
3. [Technology Stack & Tooling](#3-technology-stack--tooling)
4. [Project Structure](#4-project-structure)
5. [Phase 0 — Foundation & Scaffolding](#5-phase-0--foundation--scaffolding)
6. [Phase 1 — Database Schema & Migrations](#6-phase-1--database-schema--migrations)
7. [Phase 2 — Core CRUD (Projects, Presets, Recipients)](#7-phase-2--core-crud-projects-presets-recipients)
8. [Phase 3 — File Upload & Storage](#8-phase-3--file-upload--storage)
9. [Phase 4 — Job Engine & Background Workers](#9-phase-4--job-engine--background-workers)
10. [Phase 5 — Report Parsing Pipeline](#10-phase-5--report-parsing-pipeline)
11. [Phase 6 — Analysis Generation](#11-phase-6--analysis-generation)
12. [Phase 7 — Script Generation](#12-phase-7--script-generation)
13. [Phase 8 — Video Generation](#13-phase-8--video-generation)
14. [Phase 9 — Email Generation](#14-phase-9--email-generation)
15. [Phase 10 — Communication Package & Send](#15-phase-10--communication-package--send)
16. [Phase 11 — Analytics & Dashboard Stats](#16-phase-11--analytics--dashboard-stats)
17. [Phase 12 — Workspace Settings & Usage](#17-phase-12--workspace-settings--usage)
18. [Phase 13 — Authentication Bridge](#18-phase-13--authentication-bridge)
19. [Phase 14 — Frontend Integration (`realClient`)](#19-phase-14--frontend-integration-realclient)
20. [Phase 15 — Testing Strategy](#20-phase-15--testing-strategy)
21. [Phase 16 — Deployment & Infrastructure](#21-phase-16--deployment--infrastructure)
22. [Phase 17 — AI Integration Preparation](#22-phase-17--ai-integration-preparation)
23. [API Reference — Full Endpoint Map](#23-api-reference--full-endpoint-map)
24. [Error Handling Contract](#24-error-handling-contract)
25. [Security Principles](#25-security-principles)
26. [Non-Negotiable Backend Rules](#26-non-negotiable-backend-rules)
27. [Appendix A — Domain Type to Database Table Map](#27-appendix-a--domain-type-to-database-table-map)
28. [Appendix B — Job State Machine](#28-appendix-b--job-state-machine)
29. [Appendix C — Environment Variables](#29-appendix-c--environment-variables)

---

## 1. Executive Summary

Signet.ai's backend is a **Python + FastAPI** service that sits behind the
frontend's `ApiClient` seam. It replaces the mock adapter (`lib/api/mock/`)
with real data persistence, file storage, background job processing, and — once
this document's phases are complete — pluggable AI integrations.

### What the backend is responsible for

| Concern | Owner |
|---|---|
| Projects, Recipients, Presets, Packages CRUD | PostgreSQL via SQLAlchemy |
| Report file upload + storage | Local disk (dev) / S3-compatible (prod) |
| Report parsing (PDF/DOCX to text) | Background worker (Celery/ARQ) |
| Analysis, Script, Email generation | Background worker to AI provider (pluggable) |
| Video generation | Background worker to AI video provider (pluggable) |
| Job progress tracking | Redis-backed job store |
| Package assembly & sending | Orchestrated background job to Email service |
| Analytics aggregation | SQL aggregates, computed server-side |
| Workspace settings & usage | Per-workspace PostgreSQL rows |

### What the backend is NOT responsible for

| Concern | Owner |
|---|---|
| Authentication (signup, login, logout, sessions) | **Next.js frontend** (`lib/auth/`). Already real, already deployed. |
| Workflow step ordering, resume logic | **Next.js frontend** (`lib/workflow.ts`). Pure function, tested separately. |
| Draft edits, UI state | **Zustand stores** in the browser. |
| Current step tracking | **The URL**. Not stored server-side. |

### The contract

The backend must return JSON shapes that match `types/domain.ts` exactly. The
frontend never adapts what it receives — the API shapes ARE the domain shapes.
Any mismatch between a backend response and a TypeScript interface is a backend
bug, not a frontend adaptation opportunity.

---

## 2. System Architecture

```
+---------------------------------------------------------------------+
|                        Client (Browser)                              |
|  Next.js 16 . React 19 . TanStack Query . Zustand                   |
|                                                                      |
|  lib/api/real/index.ts --- fetch() ---+                              |
|  lib/auth/ --- Server Actions (unchanged) ---+                       |
+----------------------------------------------++----- ---------------+
                                               ||
+----------------------------------------------++---------------------+
|                    API Gateway / Proxy         ||                     |
|  (Next.js proxy.ts handles auth, forwards to  ||                     |
|   FastAPI for data operations)                 ||                     |
+----------------------------------------------++---------------------+
                                               ||
+----------------------------------------------++---------------------+
|                  FastAPI Backend               ||                     |
|                                                ||                     |
|  +--------------+  +--------------+  +---------+|                    |
|  |   Routers    |  |  Services    |  |  Models  |                    |
|  | (endpoints)  |--|  (business   |--| (SQLAlch |                    |
|  |              |  |   logic)     |  |  +Pydan) |                    |
|  +--------------+  +------+-------+  +----------+                    |
|                           |                                          |
|                    +------+-------+                                   |
|                    |  Job Engine  |                                   |
|                    | (Celery/ARQ) |                                   |
|                    +------+-------+                                   |
|                           |                                          |
|  +--------------+  +------+-------+  +----------+                    |
|  |  File Store  |  |    Redis     |  |PostgreSQL|                    |
|  | (S3 / local) |  | (job queue   |  |(all data)|                    |
|  |              |  |  + cache)    |  |          |                    |
|  +--------------+  +--------------+  +----------+                    |
|                                                                      |
|  +------------------------------------------------------------------+
|  |       AI Provider Adapters (Phase 17+)                            |
|  |  +---------+ +----------+ +-----------+                           |
|  |  | Gemini  | | OpenAI   | | HeyGen /  |                           |
|  |  | (text)  | | (text)   | | D-ID      |                           |
|  |  |         | |          | | (video)   |                           |
|  |  +---------+ +----------+ +-----------+                           |
|  +------------------------------------------------------------------+
+----------------------------------------------------------------------+
```

### Request flow

1. Browser calls `api.getProject(id)`.
2. `lib/api/real/index.ts` sends `GET /api/v1/projects/{id}` to the FastAPI
   backend, with the session cookie for auth context.
3. FastAPI validates the request, queries PostgreSQL, returns the `Project` JSON.
4. For long-running operations (report upload, analysis, video, email, send):
   - The endpoint creates a `Job` record, enqueues a background task, and
     returns the `Job` immediately.
   - The frontend polls `GET /api/v1/jobs/{id}` every 2 seconds (via
     `useJobPolling`) until the job reaches a terminal state.
   - The background worker updates `progress`, `stage`, and final `result` or
     `error` in Redis + PostgreSQL as it progresses.

---

## 3. Technology Stack & Tooling

| Layer | Choice | Rationale |
|---|---|---|
| **Language** | Python 3.12+ | ML/AI ecosystem, FastAPI's type system |
| **Framework** | FastAPI 0.115+ | Async, auto-generated OpenAPI docs, Pydantic v2 |
| **ORM** | SQLAlchemy 2.0+ (async) | Mature, PostgreSQL-native, async support |
| **Migrations** | Alembic | Industry standard, integrates with SQLAlchemy |
| **Validation** | Pydantic v2 | FastAPI-native, matches TypeScript shapes |
| **Database** | PostgreSQL 16+ | JSONB for preset configs, full-text search for projects |
| **Cache / Queue** | Redis 7+ | Job state, Celery broker, response caching |
| **Task Queue** | Celery 5.4+ (or ARQ) | Distributed workers, retry logic, monitoring |
| **File Storage** | MinIO / S3 (prod), local (dev) | Reports, videos, poster frames |
| **PDF Parsing** | PyMuPDF (fitz) + python-docx | Report text extraction |
| **Email** | SMTP (stdlib) / SendGrid / Resend | Package delivery |
| **Testing** | pytest + pytest-asyncio + httpx | Async test client, fixtures |
| **Linting** | Ruff | Fast, replaces flake8+isort+black |
| **Type Checking** | mypy (strict) | Mirrors frontend's `strict: true` |
| **Containerisation** | Docker + docker-compose | Postgres, Redis, API, worker in one command |
| **Package Manager** | uv | Fast, lock-file based |

---

## 4. Project Structure

```
server/
  BACKEND_PROCESS.md          <-- this file
  pyproject.toml              <-- uv project config, all dependencies
  uv.lock                    <-- deterministic lock file
  Dockerfile                  <-- multi-stage build: API + worker
  docker-compose.yml          <-- postgres + redis + api + worker
  alembic.ini                 <-- migration config
  alembic/
    env.py
    versions/               <-- numbered migration files
  app/
    __init__.py
    main.py                 <-- FastAPI app factory, lifespan, CORS
    config.py               <-- pydantic-settings: env var loading
    database.py             <-- async engine, session factory
    dependencies.py         <-- Depends() for DB session, current user
    exceptions.py           <-- ApiError, NOT_FOUND, error handlers
    models/                 <-- SQLAlchemy ORM models
      __init__.py           <-- re-exports all models
      base.py               <-- declarative base, common mixins
      project.py
      report.py
      recipient.py
      analysis.py
      script.py
      video.py
      email_draft.py
      package.py
      preset.py
      job.py
      workspace_settings.py
      usage.py
    schemas/                <-- Pydantic v2 schemas (request/response)
      __init__.py
      project.py
      report.py
      recipient.py
      analysis.py
      script.py
      video.py
      email_draft.py
      package.py
      preset.py
      job.py
      settings.py
      analytics.py
      common.py             <-- shared types, pagination
    routers/                <-- FastAPI routers (thin: validate, delegate)
      __init__.py
      projects.py           <-- /api/v1/projects/*
      jobs.py               <-- /api/v1/jobs/*
      presets.py             <-- /api/v1/presets/*
      recipients.py         <-- /api/v1/recipients/*
      packages.py           <-- /api/v1/packages/*
      analytics.py          <-- /api/v1/analytics
      settings.py           <-- /api/v1/settings
      usage.py              <-- /api/v1/usage
      health.py             <-- /api/v1/health (liveness, readiness)
    services/               <-- Business logic (the thick layer)
      __init__.py
      project_service.py
      report_service.py
      analysis_service.py
      script_service.py
      video_service.py
      email_service.py
      package_service.py
      preset_service.py
      recipient_service.py
      job_service.py
      analytics_service.py
      settings_service.py
      usage_service.py
    workers/                <-- Celery / ARQ task definitions
      __init__.py
      celery_app.py         <-- Celery instance config
      parse_report.py       <-- PDF/DOCX to text extraction
      analyze_report.py     <-- report + recipient to analysis
      generate_script.py    <-- analysis to script
      generate_video.py     <-- script + avatar + voice to video
      generate_email.py     <-- project context to email draft
      send_package.py       <-- package to email service to sent
    ai/                     <-- AI provider adapters (Phase 17)
      __init__.py
      base.py               <-- abstract interfaces
      stub.py               <-- returns plausible mock data
      gemini.py             <-- Google Gemini adapter
      openai_adapter.py     <-- OpenAI adapter
      video_provider.py     <-- HeyGen / D-ID / Synthesia adapter
    storage/                <-- File storage abstraction
      __init__.py
      base.py               <-- abstract interface
      local.py              <-- local filesystem (dev)
      s3.py                 <-- S3 / MinIO (prod)
    utils/
      __init__.py
      ids.py                <-- UUID / ULID generation
      time.py               <-- ISO 8601 helpers
      pagination.py         <-- cursor / offset helpers
  tests/
    conftest.py             <-- fixtures: test DB, test client, factories
    factories.py            <-- model factories for test data
    test_projects.py
    test_jobs.py
    test_presets.py
    test_recipients.py
    test_packages.py
    test_analytics.py
    test_settings.py
    test_report_parsing.py
    test_workers.py
  scripts/
    seed.py                 <-- dev data seeding (mirrors mock fixtures)
    healthcheck.py          <-- container health probe
```

### The three-layer rule

Every request passes through exactly three layers:

1. **Router** — validates input (Pydantic), extracts auth, delegates to service.
   No SQL here. No business logic.
2. **Service** — orchestrates business rules, calls the ORM, enqueues jobs.
   The thick layer. All the rules from `CLAUDE.md` are enforced here.
3. **Model** — SQLAlchemy ORM. Defines the schema, relationships, and
   constraints. No business logic.

A router that queries the DB directly is a bug. A service that imports
`fastapi.Request` is a bug. A model that sends email is a bug.

---

## 5. Phase 0 — Foundation & Scaffolding

> **Deliverable:** A running FastAPI server with health checks, CORS, error
> handling, and docker-compose bringing up Postgres + Redis.

### 5.1 Steps

1. **Initialise the Python project**

   ```bash
   cd server
   uv init --python 3.12
   ```

2. **Install core dependencies**

   ```bash
   uv add fastapi uvicorn[standard] sqlalchemy[asyncio] asyncpg \
          alembic pydantic-settings redis celery python-multipart
   uv add --dev pytest pytest-asyncio httpx ruff mypy
   ```

3. **Create `app/main.py`** — the FastAPI application factory

   ```python
   from contextlib import asynccontextmanager
   from fastapi import FastAPI
   from fastapi.middleware.cors import CORSMiddleware
   from app.config import settings
   from app.routers import health

   @asynccontextmanager
   async def lifespan(app: FastAPI):
       # Startup: create DB pool, Redis connection
       yield
       # Shutdown: close pools

   def create_app() -> FastAPI:
       app = FastAPI(
           title="Signet.ai API",
           version="0.1.0",
           lifespan=lifespan,
       )
       app.add_middleware(
           CORSMiddleware,
           allow_origins=[settings.FRONTEND_URL],
           allow_credentials=True,
           allow_methods=["*"],
           allow_headers=["*"],
       )
       app.include_router(health.router, prefix="/api/v1")
       return app

   app = create_app()
   ```

4. **Create `app/config.py`** — environment variable loading with Pydantic

   ```python
   from pydantic_settings import BaseSettings

   class Settings(BaseSettings):
       DATABASE_URL: str = "postgresql+asyncpg://signet:signet@localhost:5432/signet"
       REDIS_URL: str = "redis://localhost:6379/0"
       FRONTEND_URL: str = "http://localhost:3000"
       STORAGE_BACKEND: str = "local"  # "local" | "s3"
       STORAGE_PATH: str = "./uploads"
       S3_BUCKET: str = ""
       S3_ENDPOINT: str = ""
       S3_ACCESS_KEY: str = ""
       S3_SECRET_KEY: str = ""
       AI_PROVIDER: str = "stub"  # "stub" | "gemini" | "openai"
       DEBUG: bool = True

       model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

   settings = Settings()
   ```

5. **Create `docker-compose.yml`**

   ```yaml
   services:
     postgres:
       image: postgres:16-alpine
       environment:
         POSTGRES_USER: signet
         POSTGRES_PASSWORD: signet
         POSTGRES_DB: signet
       ports:
         - "5432:5432"
       volumes:
         - pgdata:/var/lib/postgresql/data

     redis:
       image: redis:7-alpine
       ports:
         - "6379:6379"

     api:
       build: .
       command: uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
       ports:
         - "8000:8000"
       environment:
         DATABASE_URL: postgresql+asyncpg://signet:signet@postgres:5432/signet
         REDIS_URL: redis://redis:6379/0
       depends_on:
         - postgres
         - redis
       volumes:
         - .:/app
         - uploads:/app/uploads

     worker:
       build: .
       command: celery -A app.workers.celery_app worker -l info -c 4
       environment:
         DATABASE_URL: postgresql+asyncpg://signet:signet@postgres:5432/signet
         REDIS_URL: redis://redis:6379/0
       depends_on:
         - postgres
         - redis
       volumes:
         - uploads:/app/uploads

   volumes:
     pgdata:
     uploads:
   ```

6. **Create `app/exceptions.py`** — error contract matching `lib/api/errors.ts`

   ```python
   from fastapi import Request
   from fastapi.responses import JSONResponse

   class ApiError(Exception):
       def __init__(self, code: str, message: str, status: int = 400,
                    retryable: bool = False):
           self.code = code
           self.message = message
           self.status = status
           self.retryable = retryable

   class NotFoundError(ApiError):
       def __init__(self, entity: str, id: str):
           super().__init__(
               code="NOT_FOUND",
               message=f"{entity} '{id}' not found",
               status=404,
               retryable=False,
           )

   async def api_error_handler(request: Request, exc: ApiError) -> JSONResponse:
       return JSONResponse(
           status_code=exc.status,
           content={"code": exc.code, "message": exc.message,
                    "retryable": exc.retryable},
       )
   ```

   > **Critical:** The `code: "NOT_FOUND"` value must match what
   > `isNotFoundError()` in `lib/api/errors.ts` checks for. This is the
   > contract that lets the frontend distinguish "no such project" from "the
   > network failed".

### 5.2 Verification

```bash
docker-compose up -d
curl http://localhost:8000/api/v1/health
# { "status": "ok", "database": "connected", "redis": "connected" }
```

---

## 6. Phase 1 — Database Schema & Migrations

> **Deliverable:** All PostgreSQL tables created, Alembic migrations generated,
> seed script producing the same seven-project fixture the mock adapter uses.

### 6.1 Table Design Principles

- Every `id` column is a **UUID** (v7 for time-ordering where useful, v4
  elsewhere). The frontend already uses opaque string IDs.
- Timestamps are `TIMESTAMPTZ`, serialised as ISO 8601 strings in the API.
- `Preset.config` is `JSONB` — the frontend treats it as
  `Record<string, unknown>`, so the database must too.
- `Recipient.businessPriorities` is a `TEXT[]` PostgreSQL array.
- **Soft-delete for presets** (`archived_at` column), **hard-delete for
  recipients** — matching `specs/008 §3.3` and `§3.4` exactly.
- A `workspace_id` column on every table that holds user data (projects,
  presets, recipients, settings) for future multi-tenancy. For now it can
  default to a single workspace UUID.

### 6.2 Tables

| Table | Primary Key | Key Columns | Notes |
|---|---|---|---|
| `workspaces` | `id UUID` | `name`, `created_at` | Future multi-tenancy anchor |
| `projects` | `id UUID` | `workspace_id`, `name`, `status`, `created_at`, `updated_at` | `status` is an enum: draft, analysing, video_pending, email_pending, ready_for_review, sent, failed |
| `reports` | `id UUID` | `project_id FK`, `file_name`, `file_type`, `size_bytes`, `page_count`, `status`, `excerpt`, `storage_url`, `uploaded_at` | `status`: uploading, parsing, parsed, failed |
| `recipients` | `id UUID` | `workspace_id`, `project_id FK (nullable)`, `name`, `role`, `company`, `email`, `industry`, `business_priorities TEXT[]`, `personalisation` | Hard-deleted, never archived |
| `analyses` | `id UUID` | `project_id FK`, `executive_summary`, `key_insights JSONB`, `talking_points JSONB`, `generated_at`, `edited_by_user` | JSONB for the arrays of Insight and TalkingPoint |
| `scripts` | `id UUID` | `project_id FK`, `body`, `estimated_duration_sec`, `style_id`, `edited_by_user` | |
| `video_assets` | `id UUID` | `project_id FK`, `job_id`, `avatar_id`, `voice_id`, `format`, `captions`, `branding_id`, `playback_url`, `poster_url`, `duration_sec` | |
| `email_drafts` | `id UUID` | `project_id FK`, `subject`, `greeting`, `body`, `cta_id`, `signature_id`, `edited_by_user` | |
| `packages` | `id UUID` | `project_id FK`, `recipient_snapshot JSONB`, `email_snapshot JSONB`, `video_snapshot JSONB`, `report_snapshot JSONB`, `status`, `approved_at`, `approved_by`, `sent_at` | **Snapshots, not FK refs.** A package is a sealed record of what was sent. |
| `presets` | `id UUID` | `workspace_id`, `kind`, `name`, `description`, `is_default`, `thumbnail_url`, `config JSONB`, `archived_at` | `kind` is an enum of 8 values. **Never deleted.** |
| `jobs` | `id UUID` | `workspace_id`, `project_id`, `kind`, `status`, `progress`, `stage`, `result JSONB`, `error JSONB`, `started_at`, `finished_at` | `kind`: parse, analysis, script, video, email, send |
| `workspace_settings` | `workspace_id UUID PK` | `tracking JSONB`, `retention JSONB` | One row per workspace. Defaults all tracking to `false`. |
| `usage_records` | `id UUID` | `workspace_id`, `period_start`, `period_end`, `videos_generated`, `video_quota`, `emails_sent`, `email_quota`, `spend_minor_units`, `currency` | Read-only from the API |
| `saved_recipients` | `id UUID` | `workspace_id`, `name`, `role`, `company`, `email`, `industry`, `business_priorities TEXT[]`, `personalisation` | The addressbook; separate from per-project recipients |

### 6.3 Why packages snapshot instead of joining

A `CommunicationPackage` is a historical record of exactly what was sent. If
the user later edits the recipient's email address, the package must still show
the address it was sent TO. If a preset is archived and its config changes, the
package must still show the CTA that was IN the email. JSONB snapshots make
this trivial and auditable — no joins, no "what did this look like at send
time?" queries.

### 6.4 Migration commands

```bash
cd server
alembic revision --autogenerate -m "initial schema"
alembic upgrade head
python scripts/seed.py  # mirrors the 7-project mock fixture
```

---

## 7. Phase 2 — Core CRUD (Projects, Presets, Recipients)

> **Deliverable:** The six project endpoints, seven preset endpoints, and three
> recipient endpoints, all returning shapes that match `types/domain.ts`.

### 7.1 Projects

| Endpoint | Method | Maps to `ApiClient` |
|---|---|---|
| `/api/v1/projects` | `GET` | `listProjects(options?)` |
| `/api/v1/projects` | `POST` | `createProject(name?)` |
| `/api/v1/projects/{id}` | `GET` | `getProject(id)` |
| `/api/v1/stats` | `GET` | `getStats()` |

**Rules:**
- `listProjects` accepts `?status=` and `?query=` query params.
- `query` searches `Project.name` only. **Never** `Recipient` fields (rule 11,
  `specs/004 §4`).
- Results are ordered by `updated_at DESC`.
- `getProject` returns the full project with all sub-resources eagerly loaded
  (report, recipient, analysis, script, video, email, package).
- `createProject` generates a UUID, sets `status: "draft"`, names the project
  "Untitled project" if no name is given, and returns it immediately.
- `getStats` derives counts from the projects table:
  - `activeProjects`: count where status NOT IN ('sent', 'failed')
  - `videosGenerated`: count of video_assets
  - `emailsSent`: count of packages where status = 'sent'

### 7.2 Presets

| Endpoint | Method | Maps to `ApiClient` |
|---|---|---|
| `/api/v1/presets?kind={kind}` | `GET` | `listPresets(kind, options?)` |
| `/api/v1/presets` | `POST` | `createPreset(kind, input)` |
| `/api/v1/presets/{id}` | `PATCH` | `updatePreset(id, input)` |
| `/api/v1/presets/{id}/archive` | `POST` | `archivePreset(id)` |
| `/api/v1/presets/{id}/restore` | `POST` | `restorePreset(id)` |
| `/api/v1/presets/{id}/default` | `POST` | `setDefaultPreset(id)` |

**Rules:**
- `listPresets` excludes archived unless `?include_archived=true`.
- Results are ordered: defaults first, then by name.
- `setDefaultPreset` clears `is_default` on all other presets of the same `kind`
  in a single transaction. Two defaults is a silent bug.
- `archivePreset` sets `archived_at` to now. There is **no delete endpoint.**
- `createPreset`: if it's the first preset of its kind, it becomes the default
  automatically.
- An archived preset cannot be set as default (reject with 409).

### 7.3 Recipients (Saved address book)

| Endpoint | Method | Maps to `ApiClient` |
|---|---|---|
| `/api/v1/recipients` | `GET` | `listRecipients()` |
| `/api/v1/recipients` | `POST` | `saveRecipient(input)` |
| `/api/v1/recipients/{id}` | `DELETE` | `deleteRecipient(id)` |

**Rules:**
- `deleteRecipient` is a **hard delete**. The one exception to the archive rule.
  A sent package holds its own copy, so history survives.
- Recipient data is PII: **never log it**, never return it in error messages,
  never expose it in analytics aggregates.

---

## 8. Phase 3 — File Upload & Storage

> **Deliverable:** Report file upload via multipart/form-data, stored to local
> disk or S3, with type and size validation.

### 8.1 Endpoint

| Endpoint | Method | Maps to `ApiClient` |
|---|---|---|
| `/api/v1/projects/{id}/report` | `POST` (multipart) | `uploadReport(projectId, file)` |

### 8.2 Validation (server-side, matching frontend rule 12)

```python
ALLOWED_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
}
MAX_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB

async def validate_upload(file: UploadFile):
    if file.content_type not in ALLOWED_TYPES:
        raise ApiError("INVALID_FILE_TYPE",
                        "Only PDF and DOCX files are accepted")
    content = await file.read()
    if len(content) > MAX_SIZE_BYTES:
        raise ApiError("FILE_TOO_LARGE",
                        f"Maximum file size is {MAX_SIZE_BYTES // (1024*1024)} MB")
    await file.seek(0)
    return content
```

### 8.3 Storage abstraction

```python
class StorageBackend(ABC):
    @abstractmethod
    async def upload(self, key: str, data: bytes,
                     content_type: str) -> str:
        """Returns the storage URL."""

    @abstractmethod
    async def download(self, key: str) -> bytes: ...

    @abstractmethod
    async def delete(self, key: str) -> None: ...
```

Two implementations: `LocalStorage` (writes to `./uploads/{key}`) and
`S3Storage` (writes to the configured S3 bucket).

### 8.4 Flow

1. Endpoint validates the file.
2. Generates a storage key: `reports/{project_id}/{uuid}.{ext}`.
3. Uploads to storage backend.
4. Creates a `Report` record with `status: "uploading"`.
5. Creates a `Job` record with `kind: "parse"`, `status: "queued"`.
6. Enqueues the `parse_report` background task.
7. Returns the `Job<Report>` immediately.

---

## 9. Phase 4 — Job Engine & Background Workers

> **Deliverable:** A Celery-based job system that advances `progress` and
> `stage` through Redis, matching the `Job<T>` envelope the frontend polls.

### 9.1 The Job lifecycle

```
                              +---- cancel ----+
                              |                |
    +--------+  start   +-----v---+   done   +---------+
    | queued  |-------->| running |-------->| succeeded|
    +--------+          +----+----+          +---------+
                              |
                              | error
                              v
                         +--------+
                         | failed |
                         +--------+
```

- A job starts `queued` when the endpoint enqueues it.
- The worker sets it to `running` when it picks it up.
- Progress updates (0-100) are written to Redis for fast polling reads.
- The final state (`succeeded` with `result`, or `failed` with `error`) is
  written to both Redis and PostgreSQL.
- `cancelJob` sets the job to `failed` with `error.code: "CANCELLED"` (not a
  separate status — `specs/007 §3.7`).

### 9.2 Polling endpoint

| Endpoint | Method | Maps to `ApiClient` |
|---|---|---|
| `/api/v1/jobs/{id}` | `GET` | `getJob(jobId)` |
| `/api/v1/jobs/{id}/cancel` | `POST` | `cancelJob(jobId)` |

**Rules:**
- `getJob` reads from **Redis first** (for in-flight progress) and falls back
  to PostgreSQL (for terminal jobs).
- The response shape is always `Job<T>`. The `result` field is only present
  when `status === "succeeded"`.
- The frontend polls every 2 seconds and stops on terminal status. The backend
  must never change a terminal job's status.

### 9.3 Worker base class

```python
class BaseWorker:
    """Every background task inherits this for consistent job updates."""

    async def update_progress(self, job_id: str, progress: int,
                              stage: str):
        """Write to Redis for the next poll to pick up."""

    async def complete(self, job_id: str, result: dict):
        """Mark succeeded in Redis + PostgreSQL."""

    async def fail(self, job_id: str, code: str, message: str,
                   retryable: bool = True):
        """Mark failed in Redis + PostgreSQL."""
```

### 9.4 Typical job durations (matching mock adapter)

| Job Kind | Target Duration | Progress Stages |
|---|---|---|
| `parse` | ~3 seconds | "Uploading file" - "Extracting text" - "Counting pages" - "Done" |
| `analysis` | ~6 seconds | "Reading report" - "Identifying key insights" - "Building summary" - "Generating talking points" - "Done" |
| `script` | ~4 seconds | "Loading analysis" - "Applying style" - "Drafting script" - "Estimating duration" - "Done" |
| `video` | ~25 seconds | "Preparing script" - "Synthesising voice" - "Rendering avatar" - "Compositing video" - "Generating poster" - "Encoding" - "Done" |
| `email` | ~4 seconds | "Loading context" - "Drafting subject" - "Writing body" - "Applying signature" - "Done" |
| `send` | ~3 seconds | "Validating package" - "Preparing email" - "Sending" - "Confirming delivery" - "Done" |

---

## 10. Phase 5 — Report Parsing Pipeline

> **Deliverable:** PDF and DOCX files parsed to plain text, excerpt extracted,
> page count determined.

### 10.1 Worker: `parse_report`

```python
@celery.task
async def parse_report(job_id: str, project_id: str, report_id: str):
    worker = BaseWorker()

    await worker.update_progress(job_id, 10, "Downloading file")
    file_bytes = await storage.download(report.storage_url)

    await worker.update_progress(job_id, 30, "Extracting text")
    if report.file_type == "pdf":
        text, page_count = extract_pdf(file_bytes)
    else:
        text, page_count = extract_docx(file_bytes)

    await worker.update_progress(job_id, 80, "Generating excerpt")
    excerpt = text[:500]

    # Update the Report record
    report.status = "parsed"
    report.page_count = page_count
    report.excerpt = excerpt

    # Store the full extracted text for later analysis
    await storage.upload(f"extracted/{project_id}/text.txt",
                         text.encode(), "text/plain")

    await worker.complete(job_id, report.to_api_dict())
```

### 10.2 Text extraction

- **PDF:** `PyMuPDF` (`fitz`). Extracts text page-by-page, preserving structure.
- **DOCX:** `python-docx`. Iterates paragraphs, extracts headings and body.
- Both write the full text to storage (for the analysis phase to read).
- Both count pages / sections for `pageCount`.

### 10.3 Error handling

- Corrupt files: `failed` with `code: "PARSE_ERROR"`, `retryable: false`.
- Password-protected PDFs: `failed` with `code: "ENCRYPTED_FILE"`,
  `retryable: false`.
- Timeouts: `failed` with `code: "TIMEOUT"`, `retryable: true`.

---

## 11. Phase 6 — Analysis Generation

> **Deliverable:** Extracted report text + recipient context produces executive
> summary, key insights, and talking points.

### 11.1 Endpoint

| Endpoint | Method | Maps to `ApiClient` |
|---|---|---|
| `/api/v1/projects/{id}/analyze` | `POST` | `analyzeReport(projectId, recipient)` |

**Request body:** The `Recipient` object (the frontend sends the full recipient
with the analyze call).

### 11.2 Worker: `analyze_report`

1. Load the extracted text from storage.
2. Load the recipient context from the request.
3. Call the AI provider adapter:
   - **Stub mode:** Returns a plausible analysis with 3 insights and 5 talking
     points, derived from the report's excerpt.
   - **Real mode (Phase 17):** Sends the full text + recipient context to the
     LLM with a structured output prompt.
4. Save the `Analysis` record to PostgreSQL.
5. Update the project status to `"analysing"` while running, then back to
   `"draft"` once analysis is complete but video not yet started.
6. Also save the `Recipient` to the project (this is the step that attaches a
   recipient to a project).

### 11.3 The AI adapter interface

```python
class TextAIProvider(ABC):
    @abstractmethod
    async def analyze_report(
        self,
        report_text: str,
        recipient: RecipientSchema,
    ) -> AnalysisResult:
        """Returns structured analysis: summary, insights, talking points."""

    @abstractmethod
    async def generate_script(
        self, analysis: AnalysisSchema, style: PresetConfig
    ) -> ScriptResult: ...

    @abstractmethod
    async def generate_email(
        self, project_context: ProjectContext
    ) -> EmailResult: ...
```

The stub adapter returns deterministic, plausible data so every endpoint works
without an AI key.

---

## 12. Phase 7 — Script Generation

> **Deliverable:** Analysis + script style preset produces a video script with
> estimated duration.

| Endpoint | Method | Maps to `ApiClient` |
|---|---|---|
| `/api/v1/projects/{id}/script` | `POST` | `generateScript(projectId, analysis)` |

### 12.1 Worker: `generate_script`

1. Load the project's `Analysis`.
2. Load the selected `scriptStyle` preset config.
3. Call `ai_provider.generate_script(analysis, style)`.
4. Calculate `estimated_duration_sec` based on word count (~150 words/minute).
5. Save the `Script` record.
6. Return the job with the `Script` as result.

---

## 13. Phase 8 — Video Generation

> **Deliverable:** Script + avatar + voice produces a rendered video asset with
> playback URL and poster frame.

| Endpoint | Method | Maps to `ApiClient` |
|---|---|---|
| `/api/v1/projects/{id}/video` | `POST` | `generateVideo(projectId, opts)` |

**Request body:** `VideoOptions` — `avatarId`, `voiceId`, `scriptStyleId`,
`format`, `captions`.

### 13.1 Worker: `generate_video`

1. Validate that the project has a `Script`.
2. Load the avatar and voice presets.
3. Create a `VideoAsset` record immediately (with `playback_url: null`) — this
   is why the frontend checks `video.playbackUrl` for completion, not `video`
   existence.
4. Call `video_provider.render(script, avatar, voice, format, captions)`.
5. Upload the rendered video to storage, set `playback_url`.
6. Generate a poster frame (first frame or key frame), set `poster_url`.
7. Update the `VideoAsset` record.
8. Update project status to `"video_pending"` while running, then clear once
   done.

### 13.2 The video provider interface

```python
class VideoProvider(ABC):
    @abstractmethod
    async def render(
        self,
        script_text: str,
        avatar_config: dict,
        voice_config: dict,
        format: Literal["landscape", "portrait"],
        captions: bool,
    ) -> VideoRenderResult:
        """Returns the video bytes and poster frame bytes."""
```

**Stub mode:** Returns a 10-second placeholder video (a static frame with text
"Signet.ai Preview" and the script's first line), so the workflow is
completable without a real video API.

---

## 14. Phase 9 — Email Generation

> **Deliverable:** Project context produces a personalised email draft with
> subject, greeting, body, CTA reference, and signature reference.

| Endpoint | Method | Maps to `ApiClient` |
|---|---|---|
| `/api/v1/projects/{id}/email` | `POST` | `generateEmail(projectId)` |

### 14.1 Worker: `generate_email`

1. Load the full project context: recipient, analysis, script, video poster URL.
2. Load the workspace's default CTA and signature presets.
3. Call `ai_provider.generate_email(context)`.
4. Save the `EmailDraft` record with `cta_id` and `signature_id` set to the
   defaults.
5. Update project status.

### 14.2 Email shape

The `EmailDraft` returned must have:
- `subject`: Personalised subject line
- `greeting`: e.g., "Hi Sarah,"
- `body`: The email body (plain text, the frontend renders it)
- `ctaId`: Reference to the CTA preset to use
- `signatureId`: Reference to the signature preset
- `editedByUser: false` (set to `true` by a future edit endpoint)

---

## 15. Phase 10 — Communication Package & Send

> **Deliverable:** Package assembly from a complete project, and the guarded
> send flow.

### 15.1 Endpoints

| Endpoint | Method | Maps to `ApiClient` |
|---|---|---|
| `/api/v1/projects/{id}/package` | `POST` | `buildPackage(projectId)` |
| `/api/v1/packages` | `GET` | `listPackages()` |
| `/api/v1/packages/{id}` | `GET` | `getPackage(id)` |
| `/api/v1/packages/{id}/send` | `POST` | `sendPackage(packageId)` |

### 15.2 `buildPackage` rules

1. Validate the project has ALL required assets:
   - `report` with `status: "parsed"`
   - `recipient`
   - `analysis`
   - `video` with `playbackUrl`
   - `email`
2. If any is missing, reject with `ApiError("INCOMPLETE_PROJECT", ...)`.
3. **Snapshot** the current state of the recipient, email, video, and report
   into the package's JSONB columns. These are sealed copies.
4. Set `package.status = "ready"`.
5. Update `project.status = "ready_for_review"`.

### 15.3 `sendPackage` rules

This is the backend half of **CLAUDE.md Rule 2**.

1. Validate the package exists and has `status: "ready"` or `"approved"`.
2. Create a `Job` with `kind: "send"`.
3. Enqueue the `send_package` worker.
4. Return the `Job<CommunicationPackage>` immediately.

The worker:
1. Marks the package `status: "sending"`.
2. Composes the actual email (HTML with video poster, CTA link, report
   attachment).
3. Sends via the configured email service (SMTP / SendGrid / Resend).
4. On success: `package.status = "sent"`, `package.sent_at = now()`,
   `project.status = "sent"`.
5. On failure: `package.status = "failed"`, the job gets `retryable: true`.

### 15.4 `listPackages` rules

- Returns only packages in terminal send state: `"sent"` and `"failed"`.
- Ordered by `sent_at DESC`.
- Mid-workflow packages are NOT included (they belong to a project, not to
  history — `specs/005 §3.6`).

### 15.5 `getPackage` rules

- Keyed by `package.id`, NOT `project.id` (`specs/005 §3.2`).
- Raises `NOT_FOUND` for unknown IDs.

---

## 16. Phase 11 — Analytics & Dashboard Stats

> **Deliverable:** Aggregate metrics computed server-side, returning the exact
> `AnalyticsSummary` shape.

| Endpoint | Method | Maps to `ApiClient` |
|---|---|---|
| `/api/v1/analytics?range={range}` | `GET` | `getAnalytics(range)` |
| `/api/v1/stats` | `GET` | `getStats()` |

### 16.1 Analytics computation rules

All values come from SQL aggregates. **No per-recipient data ever crosses
this API** (rule 11).

- `range` is one of `"7d"`, `"30d"`, `"90d"`, `"all"`.
- `from` and `to` are inclusive ISO bounds.
- `sentOverTime` includes **empty buckets** — a gap is data.
- `bucket` is `"day"` for 7d/30d, `"week"` for 90d/all.
- `projectsByStatus` includes **every** `ProjectStatus` including zeroes, and
  is NOT filtered by range (it's a present-tense question).
- `successRate` is `null` (not `0`) when the period holds no sends.
- `medianHoursToSend` is `null` when there are no sends.

### 16.2 Performance

Analytics queries can be expensive. Strategies:
1. **Materialised view** refreshed by a periodic Celery beat task.
2. **Redis cache** with 60-second TTL for the dashboard stats.
3. **Incremental counters** updated on package send.

Start with option 2 (Redis cache). Upgrade to materialised views when the
dataset justifies it.

---

## 17. Phase 12 — Workspace Settings & Usage

> **Deliverable:** Settings read/write and usage read-only endpoints.

| Endpoint | Method | Maps to `ApiClient` |
|---|---|---|
| `/api/v1/settings` | `GET` | `getSettings()` |
| `/api/v1/settings` | `PATCH` | `updateSettings(patch)` |
| `/api/v1/usage` | `GET` | `getUsage()` |

### 17.1 Settings rules

- One row per workspace. Created with all-false tracking defaults on first
  access (upsert pattern).
- `PATCH` does a shallow merge: only the fields present in the request body
  are updated.
- `retention.reportDays: 0` means "keep forever".

### 17.2 Usage rules

- **Read-only.** No write endpoint. A control that changed a quota would be a
  billing action, and this product has no billing (`specs/008 §3.5`).
- `spendMinorUnits` is in minor units (cents), so no floating-point money.
- Usage records are populated by the workers as they complete jobs.

---

## 18. Phase 13 — Authentication Bridge

> **Deliverable:** The FastAPI backend validates the same `jose`-signed session
> cookie that `lib/auth/session.ts` creates.

### 18.1 The bridge, not a replacement

Authentication lives in the Next.js frontend. The backend does NOT implement
signup, login, or session creation. It only **validates** the session cookie
that the frontend already sets.

```python
# app/dependencies.py
from jose import jwt

async def get_current_user(request: Request) -> WorkspaceUser:
    """Reads the session cookie set by Next.js lib/auth/session.ts."""
    token = request.cookies.get("session")
    if not token:
        raise ApiError("UNAUTHORIZED", "No session", status=401)
    try:
        payload = jwt.decode(token, settings.SESSION_SECRET,
                             algorithms=["HS256"])
        return WorkspaceUser(
            account_id=payload["accountId"],
            workspace_id=payload.get("workspaceId",
                                     DEFAULT_WORKSPACE_ID),
        )
    except JWTError:
        raise ApiError("UNAUTHORIZED", "Invalid session", status=401)
```

### 18.2 The shared secret

`SESSION_SECRET` in `.env.local` must be the same value for both the Next.js
frontend (`lib/auth/session.ts`) and the FastAPI backend (`app/config.py`).

### 18.3 Dependency injection

Every router that needs auth uses:

```python
@router.get("/projects")
async def list_projects(
    user: WorkspaceUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await project_service.list_projects(db, user.workspace_id)
```

---

## 19. Phase 14 — Frontend Integration (`realClient`)

> **Deliverable:** `lib/api/real/index.ts` replaced with actual HTTP calls that
> satisfy the `ApiClient` interface.

### 19.1 The real adapter

```typescript
// lib/api/real/index.ts
import type { ApiClient } from "@/lib/api/types";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    credentials: "include",  // sends the session cookie
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw body;  // { code, message, retryable } matches isNotFoundError()
  }
  return res.json();
}

export const realClient: ApiClient = {
  listProjects: (opts) =>
    request(`/api/v1/projects?${new URLSearchParams(opts as any)}`),

  getProject: (id) =>
    request(`/api/v1/projects/${id}`),

  createProject: (name) =>
    request("/api/v1/projects", {
      method: "POST",
      body: JSON.stringify({ name }),
    }),

  uploadReport: (projectId, file) => {
    const form = new FormData();
    form.append("file", file);
    return fetch(`${BASE}/api/v1/projects/${projectId}/report`, {
      method: "POST",
      credentials: "include",
      body: form,
    }).then(r => r.json());
  },

  // ... every other method follows the same pattern
};
```

### 19.2 The swap

```typescript
// lib/api/index.ts — unchanged
export const api: ApiClient =
  process.env.NEXT_PUBLIC_USE_MOCKS === "false" ? realClient : mockClient;
```

Set `NEXT_PUBLIC_USE_MOCKS=false` and `NEXT_PUBLIC_API_URL=http://localhost:8000`
in `.env.local`. Nothing else changes. 243 frontend tests still pass against
the mock adapter.

---

## 20. Phase 15 — Testing Strategy

> **Deliverable:** Comprehensive test suite covering API endpoints, services,
> workers, and integration with the frontend.

### 20.1 Test pyramid

```
                    +----------+
                    |   E2E    |  <-- Playwright: full frontend + backend
                    |  (few)   |
                  +-+----------+-+
                  | Integration  |  <-- httpx + test DB: API endpoints
                  |  (medium)    |
                +-+--------------+-+
                |    Unit Tests    |  <-- Services, models, utils
                |   (many)         |
                +------------------+
```

### 20.2 Test infrastructure

```python
# tests/conftest.py
import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession

@pytest.fixture
async def db():
    """Per-test database with rollback."""
    engine = create_async_engine("postgresql+asyncpg://..._test")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSession(engine) as session:
        yield session
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

@pytest.fixture
async def client(db):
    """Test client with database override."""
    app.dependency_overrides[get_db] = lambda: db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport,
                           base_url="http://test") as c:
        yield c
```

### 20.3 What to test

| Area | Test Count Target | What |
|---|---|---|
| Projects CRUD | ~15 | Create, list, filter, search, get, not-found |
| Presets | ~20 | CRUD, archive/restore, default exclusivity, archive guards |
| Recipients | ~8 | Create, list, hard-delete, PII not logged |
| Jobs | ~12 | Create, poll, progress updates, cancel, terminal immutability |
| Report parsing | ~8 | PDF, DOCX, corrupt files, encrypted, oversized |
| Package assembly | ~10 | Incomplete project rejection, snapshot integrity |
| Send | ~6 | Happy path, failure + retry, double-send prevention |
| Analytics | ~10 | Empty buckets, null vs 0, all statuses present |
| Settings | ~6 | Default values, shallow merge, tracking all-false |
| Auth bridge | ~5 | Valid cookie, expired, missing, tampered |

**Total: ~100+ backend tests.**

### 20.4 Commands

```bash
cd server
pytest                          # all tests
pytest tests/test_projects.py   # one file
pytest -k "test_create"         # pattern match
pytest --cov=app                # with coverage
```

---

## 21. Phase 16 — Deployment & Infrastructure

> **Deliverable:** Production-ready deployment configuration.

### 21.1 Docker

```dockerfile
# server/Dockerfile
FROM python:3.12-slim AS base
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN pip install uv && uv sync --frozen --no-dev

FROM base AS api
COPY app/ app/
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM base AS worker
COPY app/ app/
CMD ["celery", "-A", "app.workers.celery_app", "worker", "-l", "info", "-c", "4"]
```

### 21.2 Health checks

```python
@router.get("/health")
async def health(db: AsyncSession = Depends(get_db)):
    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    redis_ok = await redis.ping()

    status = "ok" if (db_ok and redis_ok) else "degraded"
    return {
        "status": status,
        "database": "connected" if db_ok else "disconnected",
        "redis": "connected" if redis_ok else "disconnected",
    }
```

### 21.3 Deployment options

| Option | Best For |
|---|---|
| **Railway / Render** | Quick deploy, managed Postgres + Redis |
| **Fly.io** | Multi-region, competitive pricing |
| **AWS ECS / Fargate** | Enterprise, full control |
| **GCP Cloud Run** | Serverless containers, auto-scaling |

---

## 22. Phase 17 — AI Integration Preparation

> **Deliverable:** Pluggable AI adapters ready for real providers.

### 22.1 The adapter pattern

Every AI operation goes through an abstract interface. The `stub` adapter ships
with the backend and produces plausible data without any API key.

```python
# app/ai/base.py
from abc import ABC, abstractmethod
from app.schemas.analysis import AnalysisResult
from app.schemas.script import ScriptResult
from app.schemas.email_draft import EmailResult

class TextAIProvider(ABC):
    """Text generation: analysis, scripts, emails."""

    @abstractmethod
    async def analyze_report(self, report_text: str,
                             recipient: RecipientSchema) -> AnalysisResult: ...

    @abstractmethod
    async def generate_script(self, analysis: AnalysisSchema,
                              style_config: dict) -> ScriptResult: ...

    @abstractmethod
    async def generate_email(self,
                             context: ProjectContext) -> EmailResult: ...


class VideoAIProvider(ABC):
    """Video rendering: avatar + voice + script to video."""

    @abstractmethod
    async def render_video(self, script: str, avatar: dict,
                           voice: dict, format: str,
                           captions: bool) -> VideoRenderResult: ...
```

### 22.2 Provider selection

```python
# app/ai/__init__.py
from app.config import settings

def get_text_provider() -> TextAIProvider:
    match settings.AI_PROVIDER:
        case "stub":
            from app.ai.stub import StubTextProvider
            return StubTextProvider()
        case "gemini":
            from app.ai.gemini import GeminiProvider
            return GeminiProvider(api_key=settings.GEMINI_API_KEY)
        case "openai":
            from app.ai.openai_adapter import OpenAIProvider
            return OpenAIProvider(api_key=settings.OPENAI_API_KEY)
        case _:
            raise ValueError(f"Unknown AI provider: {settings.AI_PROVIDER}")
```

### 22.3 What to build per provider (future work)

| Provider | What | When |
|---|---|---|
| **Google Gemini** | Analysis, script, email text generation | Phase 17a |
| **OpenAI GPT-4** | Alternative text generation | Phase 17b |
| **HeyGen / D-ID / Synthesia** | AI avatar video rendering | Phase 17c |
| **SendGrid / Resend** | Email delivery | Phase 17d |
| **ElevenLabs** | Voice cloning | Phase 17e |

---

## 23. API Reference — Full Endpoint Map

Every endpoint the backend must implement, mapped 1:1 to the frontend's
`ApiClient`.

| # | Method | Path | `ApiClient` Method | Phase |
|---|---|---|---|---|
| 1 | `GET` | `/api/v1/health` | — | 0 |
| 2 | `GET` | `/api/v1/projects` | `listProjects` | 2 |
| 3 | `POST` | `/api/v1/projects` | `createProject` | 2 |
| 4 | `GET` | `/api/v1/projects/{id}` | `getProject` | 2 |
| 5 | `GET` | `/api/v1/stats` | `getStats` | 2 |
| 6 | `POST` | `/api/v1/projects/{id}/report` | `uploadReport` | 3 |
| 7 | `POST` | `/api/v1/projects/{id}/analyze` | `analyzeReport` | 6 |
| 8 | `POST` | `/api/v1/projects/{id}/script` | `generateScript` | 7 |
| 9 | `POST` | `/api/v1/projects/{id}/video` | `generateVideo` | 8 |
| 10 | `POST` | `/api/v1/projects/{id}/email` | `generateEmail` | 9 |
| 11 | `GET` | `/api/v1/jobs/{id}` | `getJob` | 4 |
| 12 | `POST` | `/api/v1/jobs/{id}/cancel` | `cancelJob` | 4 |
| 13 | `GET` | `/api/v1/presets` | `listPresets` | 2 |
| 14 | `POST` | `/api/v1/presets` | `createPreset` | 2 |
| 15 | `PATCH` | `/api/v1/presets/{id}` | `updatePreset` | 2 |
| 16 | `POST` | `/api/v1/presets/{id}/archive` | `archivePreset` | 2 |
| 17 | `POST` | `/api/v1/presets/{id}/restore` | `restorePreset` | 2 |
| 18 | `POST` | `/api/v1/presets/{id}/default` | `setDefaultPreset` | 2 |
| 19 | `GET` | `/api/v1/recipients` | `listRecipients` | 2 |
| 20 | `POST` | `/api/v1/recipients` | `saveRecipient` | 2 |
| 21 | `DELETE` | `/api/v1/recipients/{id}` | `deleteRecipient` | 2 |
| 22 | `POST` | `/api/v1/projects/{id}/package` | `buildPackage` | 10 |
| 23 | `GET` | `/api/v1/packages` | `listPackages` | 10 |
| 24 | `GET` | `/api/v1/packages/{id}` | `getPackage` | 10 |
| 25 | `POST` | `/api/v1/packages/{id}/send` | `sendPackage` | 10 |
| 26 | `GET` | `/api/v1/analytics` | `getAnalytics` | 11 |
| 27 | `GET` | `/api/v1/settings` | `getSettings` | 12 |
| 28 | `PATCH` | `/api/v1/settings` | `updateSettings` | 12 |
| 29 | `GET` | `/api/v1/usage` | `getUsage` | 12 |

**Total: 29 endpoints across 17 phases.**

---

## 24. Error Handling Contract

The backend MUST return errors in this shape, which matches `lib/api/errors.ts`:

```json
{
  "code": "NOT_FOUND",
  "message": "Project 'abc-123' not found",
  "retryable": false
}
```

### Standard error codes

| Code | HTTP Status | Retryable | When |
|---|---|---|---|
| `NOT_FOUND` | 404 | No | Entity does not exist |
| `VALIDATION_ERROR` | 422 | No | Pydantic validation failed |
| `INVALID_FILE_TYPE` | 400 | No | Not PDF or DOCX |
| `FILE_TOO_LARGE` | 400 | No | Exceeds size limit |
| `INCOMPLETE_PROJECT` | 400 | No | Package assembly with missing assets |
| `PARSE_ERROR` | 500 | No | Corrupt file |
| `ENCRYPTED_FILE` | 400 | No | Password-protected PDF |
| `TIMEOUT` | 504 | Yes | Worker timed out |
| `CANCELLED` | 200 | No | User cancelled a job |
| `AI_ERROR` | 502 | Yes | AI provider returned an error |
| `SEND_FAILED` | 502 | Yes | Email delivery failed |
| `UNAUTHORIZED` | 401 | No | Missing or invalid session |
| `CONFLICT` | 409 | No | e.g., archiving a preset that is the default |
| `INTERNAL_ERROR` | 500 | Yes | Unhandled exception |

---

## 25. Security Principles

1. **Recipient data is PII** (rule 11). Never log it. Never include it in
   error messages. Never return it in analytics aggregates. The only places
   it appears: the project's recipient field, the package snapshot, and the
   saved recipients list.

2. **`sendPackage` is guarded**. The backend must not allow sending a package
   that isn't in `"ready"` or `"approved"` status. It must not allow sending
   twice. But the PRIMARY guard is the frontend (rule 2) — the backend is the
   second lock, not the first.

3. **Session cookies are httpOnly, secure, sameSite=lax**. The backend reads
   them but never sets them. The frontend owns the auth lifecycle.

4. **File upload validation is server-side too**. The frontend validates
   client-side (rule 12), but a malicious client can bypass that. The backend
   re-validates type and size.

5. **CORS is locked to the frontend origin**. No wildcard `*`.

6. **No PII in URLs**. Recipient fields never appear in query strings, path
   parameters, or log entries.

7. **Preset soft-delete protects history**. Archived presets are excluded from
   listings but never destroyed, because sent packages reference them.

---

## 26. Non-Negotiable Backend Rules

These mirror `CLAUDE.md`'s fourteen rules, translated for the backend:

| # | Rule | Backend Obligation |
|---|---|---|
| 1 | Config belongs in Settings | Presets are workspace-level. The video endpoint accepts 5 controls, not 25. |
| 2 | Never auto-send | `sendPackage` requires an explicit POST with a valid package ID. No webhook, no cron job, no "auto-send on package ready". |
| 3 | State split is fixed | Server owns projects/jobs/presets. It does NOT store current step or UI draft state. |
| 4 | All AI output is editable | Every AI result is stored as mutable fields. Update endpoints exist for analysis, script, email body. |
| 5 | Generation is a job | Every AI call returns a `Job<T>` envelope with progress. No synchronous AI calls. |
| 6 | Tailwind v4 only | N/A (backend) |
| 7 | Don't wrap shadcn | N/A (backend) |
| 8 | Server Components by default | N/A (backend) |
| 9 | Four states always | Every endpoint returns a clear success shape or a structured error. |
| 10 | Accessibility floor | N/A (backend) |
| 11 | Recipient data is PII | Never log, never in URLs, never in analytics. |
| 12 | Validate uploads server-side | PDF/DOCX only, size-capped, validated on the backend too. |
| 13 | Disclose AI; record consent | Fields for AI disclosure and consent recording must exist in the schema. |
| 14 | Claims trace to report | Analysis should include source references when AI supports it. |

---

## 27. Appendix A — Domain Type to Database Table Map

| TypeScript Type | PostgreSQL Table | Notes |
|---|---|---|
| `Project` | `projects` | Eagerly loads all sub-resources |
| `Report` | `reports` | FK to `projects` |
| `Recipient` | `recipients` (per-project), `saved_recipients` (address book) | |
| `Analysis` | `analyses` | `key_insights` and `talking_points` are JSONB |
| `Insight` | (embedded in `analyses.key_insights` JSONB) | |
| `TalkingPoint` | (embedded in `analyses.talking_points` JSONB) | |
| `Script` | `scripts` | FK to `projects` |
| `Preset` | `presets` | `config` is JSONB |
| `Avatar` | `presets` where `kind = 'avatar'` | `preview_url` in config JSONB |
| `Voice` | `presets` where `kind = 'voice'` | `sample_url` in config JSONB |
| `CTA` | `presets` where `kind = 'cta'` | `label` and `url` in config JSONB |
| `VideoOptions` | (request body, not stored) | |
| `VideoAsset` | `video_assets` | FK to `projects` |
| `EmailDraft` | `email_drafts` | FK to `projects` |
| `CommunicationPackage` | `packages` | Snapshots in JSONB |
| `Job<T>` | `jobs` + Redis | `result` is JSONB |
| `WorkspaceSettings` | `workspace_settings` | `tracking` and `retention` JSONB |
| `Usage` | `usage_records` | Read-only |
| `DashboardStats` | (computed from `projects`) | No dedicated table |
| `AnalyticsSummary` | (computed via SQL aggregates) | No dedicated table |

---

## 28. Appendix B — Job State Machine

```
 +----------------------------------------------------------------+
 |                        JOB STATES                               |
 |                                                                 |
 |   +--------+     Worker picks up     +---------+                |
 |   | queued  | ---------------------->| running |                |
 |   +--------+                         +----+----+                |
 |                                           |                     |
 |                              +------------+------------+        |
 |                              |            |            |        |
 |                              v            |            v        |
 |                        +----------+       |      +--------+    |
 |                        |succeeded |       |      | failed |    |
 |                        |          |       |      |        |    |
 |                        | result:T |       |      | error: |    |
 |                        +----------+       |      | {code, |    |
 |                                           |      |  msg,  |    |
 |                         cancel -----------+      |  retry}|    |
 |                         (sets code:CANCELLED)    +--------+    |
 |                                                                 |
 |   INVARIANTS:                                                   |
 |   . Terminal states (succeeded, failed) are IMMUTABLE           |
 |   . progress is 0-100, always meaningful, never indeterminate   |
 |   . stage is a human-readable string, never empty               |
 |   . result is ONLY present when succeeded                       |
 |   . error is ONLY present when failed                           |
 |   . cancel resolves to failed with code "CANCELLED"             |
 +----------------------------------------------------------------+
```

### Progress update frequency

Workers update progress at meaningful milestones, not on a timer. Each update
writes to Redis with a 60-second TTL. The frontend polls every 2 seconds.

---

## 29. Appendix C — Environment Variables

### Backend (`server/.env`)

| Variable | Required | Default | Description |
|---|---|---|---|
| `DATABASE_URL` | Yes | `postgresql+asyncpg://signet:signet@localhost:5432/signet` | Async PostgreSQL connection |
| `REDIS_URL` | Yes | `redis://localhost:6379/0` | Redis for jobs + cache |
| `SESSION_SECRET` | Yes | — | **Must match** the frontend's `SESSION_SECRET` |
| `FRONTEND_URL` | Yes | `http://localhost:3000` | CORS origin |
| `STORAGE_BACKEND` | No | `local` | `local` or `s3` |
| `STORAGE_PATH` | No | `./uploads` | Local file storage path |
| `S3_BUCKET` | No | — | S3 bucket name (when `STORAGE_BACKEND=s3`) |
| `S3_ENDPOINT` | No | — | S3/MinIO endpoint URL |
| `S3_ACCESS_KEY` | No | — | S3 access key |
| `S3_SECRET_KEY` | No | — | S3 secret key |
| `AI_PROVIDER` | No | `stub` | `stub`, `gemini`, or `openai` |
| `GEMINI_API_KEY` | No | — | Google Gemini API key |
| `OPENAI_API_KEY` | No | — | OpenAI API key |
| `VIDEO_PROVIDER` | No | `stub` | `stub`, `heygen`, `d-id` |
| `VIDEO_API_KEY` | No | — | Video provider API key |
| `EMAIL_PROVIDER` | No | `stub` | `stub`, `smtp`, `sendgrid`, `resend` |
| `SMTP_HOST` | No | — | SMTP server host |
| `SMTP_PORT` | No | `587` | SMTP server port |
| `SMTP_USER` | No | — | SMTP username |
| `SMTP_PASSWORD` | No | — | SMTP password |
| `SENDGRID_API_KEY` | No | — | SendGrid API key |
| `DEBUG` | No | `true` | Enable debug mode |

### Frontend additions (`.env.local`)

| Variable | Value |
|---|---|
| `NEXT_PUBLIC_USE_MOCKS` | `false` (to use the real backend) |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` |

---

## Execution Order Summary

```
Phase 0  -->  Scaffolding, docker-compose, health check
Phase 1  -->  Database schema, Alembic migrations, seed data
Phase 2  -->  Projects, Presets, Recipients CRUD
Phase 3  -->  File upload + storage abstraction
Phase 4  -->  Job engine + Celery workers
Phase 5  -->  Report parsing (PDF/DOCX to text)
Phase 6  -->  Analysis generation (stub AI)
Phase 7  -->  Script generation (stub AI)
Phase 8  -->  Video generation (stub provider)
Phase 9  -->  Email generation (stub AI)
Phase 10 -->  Package assembly + send
Phase 11 -->  Analytics + dashboard stats
Phase 12 -->  Settings + usage
Phase 13 -->  Auth bridge (validate Next.js session cookie)
Phase 14 -->  Frontend realClient integration
Phase 15 -->  Full test suite (100+ tests)
Phase 16 -->  Docker deployment config
Phase 17 -->  AI provider adapters (Gemini, OpenAI, HeyGen...)
```

**Each phase is independently deployable.** The frontend continues to work with
mocks while any phase is in progress. The swap happens in Phase 14 by setting
one environment variable.

---

> **This document is the backend's `CLAUDE.md`.** When a decision needs making,
> check here first. When a shape needs defining, check `types/domain.ts`. When
> a rule needs enforcing, check `CLAUDE.md`. The backend serves the frontend's
> contract — it does not invent its own.
