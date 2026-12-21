# Technology Stack
## Industrial Digital Twin Platform

**Last reviewed:** 2026-12-21  
**Repository branch reviewed:** `feature/mvp-demo-slice`  
**Scope:** Current M0a and M1-C implementation, plus the documented target architecture.

> This document distinguishes technologies that are present in the repository today from technologies that are planned, proposed, or still awaiting a decision. A technology appearing in the target architecture does not mean it has already been implemented.

---

## 1. Architecture at a glance

The platform uses a **Modular Monolith** architecture. The backend is written in Python and exposes an HTTP API through FastAPI. PostgreSQL is the primary database. The current browser interface is a static HTML/CSS/JavaScript application served by Nginx.

The first deployment target is **on-premise with Docker Compose**. Core functionality is intended to be offline-capable and must not require continuous access to cloud services.

The platform is not connected to industrial controllers and does not issue equipment-control commands.

## 2. Current implementation

The following technologies and versions are declared in the current repository.

### Backend runtime

| Technology | Declared version | Purpose | Status |
|---|---:|---|---|
| Python | 3.13.x; CI and container base use 3.13.18 | Backend language and runtime | In use |
| FastAPI | 0.168.1 | HTTP API framework | In use |
| Starlette | 1.10.0 | ASGI / HTTP foundation used by FastAPI | In use |
| Uvicorn | 0.48.0 | ASGI application server | In use |
| Pydantic | 2.13.5 | Data validation and settings | In use |
| SQLAlchemy | 2.0.50 | ORM and database access | In use |
| Alembic | 1.18.4 | Database schema migrations | In use |
| Psycopg (binary extra) | 3.3.9 | PostgreSQL driver | In use; licensing review remains open |
| argon2-cffi | 25.1.0 | Password hashing | In use |

The backend's supported Python range is `>=3.13,<3.14`, as declared in `backend/pyproject.toml`.

### Database

| Technology | Declared version | Purpose | Status |
|---|---:|---|---|
| PostgreSQL | 18.7; derived deployment image | Primary relational database | In use |
| SQLite | Python/SQLAlchemy-supported local test mode | Local development and unit tests | In use for development/tests only |

PostgreSQL is the production/deployment database. SQLite is not a substitute for PostgreSQL integration testing and does not validate PostgreSQL roles, locking, or migration ownership.

### Frontend currently present

| Technology | Purpose | Status |
|---|---|---|
| HTML5 | Page structure | In use |
| CSS3 | Styling and responsive layout | In use |
| Vanilla JavaScript | Browser-side behavior and API requests | In use |
| Nginx static-file serving | Delivers the frontend assets | In use |

Current frontend source:

- `web/index.html`
- `web/assets/app.css`
- `web/assets/app.js`
- `web/assets/model-board.mjs`
- `web/tests/model-board.test.mjs`
- `web/tests/ui-contract.test.mjs`

**M1-C delivery:** The bilingual factory-model board uses native SVG and Vanilla JavaScript. `model-board.mjs` computes deterministic fallback positions from persisted model data; SVG is a view, not a second database. Layout coordinates are optional presentation metadata and are excluded from computational snapshot hashing. No graph-rendering package or browser runtime dependency was added.

Node.js 24.16.0 is used **only in GitHub Actions** to syntax-check the browser ES modules and run the built-in `node:test` suites. Node.js/npm are not required by the deployed application, and there is no npm package manifest or frontend build step.

### Infrastructure and deployment

| Technology | Declared image / version | Purpose | Status |
|---|---|---|---|
| Docker Engine | Host-installed version | Container runtime | In use |
| Docker Compose | Host-installed plugin version | Local multi-service deployment | In use |
| Nginx | `idtp-nginx:1.30-alpine-security1` (based on `nginx:1.30-alpine@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce`) | HTTPS proxy and frontend delivery | In use; Run #99 verified |
| Python container | `python:3.13.18-slim-bookworm` | Backend image base | In use |
| PostgreSQL container | `idtp-postgres:18.7-bookworm-security1` (based on `postgres:18.7-bookworm`) | Database service image with targeted Debian security updates | In use |

The Compose database service builds `idtp-postgres:18.7-bookworm-security1` from `deploy/postgres.Dockerfile`, based on the official `postgres:18.7-bookworm` image. The Dockerfile upgrades only the verified Debian security packages and checks their minimum fixed versions while preserving PostgreSQL 18.7. The proxy service builds `idtp-nginx:1.30-alpine-security1` from `deploy/nginx.Dockerfile`, based on the multi-platform index digest `nginx:1.30-alpine@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce`. Run #99 verified Nginx 1.30.9-r1 on Alpine 3.24.4-r0, BusyBox/busybox-binsh 1.37.0-r35, and zlib 1.4-r0. The upstream Nginx base is digest-pinned; the derived local Compose image tag is not itself a registry digest. Pinning the remaining production image references by immutable digest remains a release-hardening task.

### Development, tests, and CI

| Tool | Declared version | Purpose | Status |
|---|---:|---|---|
| Pytest | 9.0.2 | Python tests | In use |
| HTTPX | 0.28.1 | HTTP-level application tests | In use |
| Ruff | 0.14.10 | Python linting | In use |
| pip-audit | 2.9.0 | Runtime dependency audits using PyPA and OSV feeds | In use in CI |
| Syft | 1.57.2 | SPDX JSON and native Syft JSON SBOM generation for all current Compose deployment images; Go symbol capture enabled | In use in CI |
| Grype | 0.122.1 | Vulnerability scanning of native Syft JSON SBOMs; per-image JSON reports and database metadata retained as CI artifacts | In use in CI; report-only baseline |
| Git | Host-installed version | Version control | In use |
| GitHub Actions | Hosted service | Automated validation | In use |

The CI workflow is defined in `.github/workflows/ci.yml`. It covers Python compilation, application/deployment-contract tests, a FastAPI patched-version policy check, dependency audits against both the PyPA advisory database and OSV, Ruff, PostgreSQL migration and integration tests, a `web-quality` job (browser ES-module syntax, 7 model-board layout tests and 5 frontend contract tests), Docker Compose smoke tests, HTTPS/API readiness, browser ES-module MIME verification, offline image-bundle verification, SPDX and native Syft JSON SBOM generation for the five deployment images, and report-only Grype vulnerability scanning of the native Syft JSON outputs with retained per-image reports. The two Docker-dependent CI jobs configure the Google Artifact Registry public Docker Hub cache on the GitHub-hosted Docker daemon; this is CI-only and does not change product deployment image names or require a Google Cloud account.

---

## 3. Target frontend architecture

The documented target architecture proposes a more structured frontend. These are **planned technologies**, not current M0a dependencies.

| Technology | Intended responsibility | Status |
|---|---|---|
| React | Component-based frontend application | Planned |
| TypeScript | Static typing for frontend code | Planned |
| Vite | Frontend development server and build tool | Planned |
| TanStack Query | Server-state and API data management | Planned |
| OpenAPI | Backend API contract | FastAPI provides the API schema; frontend type-generation workflow is not implemented yet |
| React Flow | Optional future graph-editor library | Reviewed but not selected for M1-C; native SVG preserves the approved static frontend without another runtime dependency. Reconsider only if interaction complexity or measured performance justifies it. |

The frontend migration should preserve the existing API boundary and support Arabic RTL and English LTR. It should not be treated as complete until the application, build pipeline, and automated tests exist in the repository.

Node.js and npm are not part of the production frontend runtime or current M0a build toolchain. Node.js is installed in CI only for the M1-C browser-module and frontend test job; the deployed frontend remains static HTML/CSS/ES modules.

---

## 4. Domain engines and simulation

### Simulation engine

The architecture calls for a dedicated, deterministic `SimulationEngine` with a stable input/output contract. The engine is intended to remain independent of FastAPI, SQLAlchemy, and the user interface.

| Technology / component | Intended responsibility | Status |
|---|---|---|
| `SimulationEngine` | Stable application-independent simulation contract | Architectural design |
| SimPy | Candidate discrete-event simulation library | Proposed; not installed or implemented |
| Adapter around simulation library | Prevents a library dependency from spreading through the codebase | Planned |

SimPy has not been selected as a final dependency. Its compatibility and licensing must be reviewed before adoption. The simulation engine itself is not implemented in M0a.

### Metrics and analytics

Metrics, analytics, and reporting are planned as separate domain modules. Their calculation logic should be deterministic and should not depend directly on web or database frameworks.

No industrial KPI engine or production analytics engine is implemented in M0a.

---

## 5. Background processing

A separate Python `worker` container is defined in Docker Compose. In M0a it is an **idle deployment placeholder**, not an operational job-processing system.

The proposed queue design is PostgreSQL-backed rather than Redis-backed.

The future design may use:

- `SELECT ... FOR UPDATE SKIP LOCKED`
- Job leases and heartbeats
- Retry limits and idempotent handlers
- Fencing tokens to prevent stale workers from committing results

The queue is deferred to M2 and remains subject to ADR-0002 and reliability testing.

---

## 6. Services and network topology

The current Compose deployment defines these services:

| Compose service | Responsibility | Runtime role |
|---|---|---|
| `proxy` | HTTPS termination, reverse proxy, static frontend | Persistent |
| `api` | FastAPI application | Persistent |
| `db` | PostgreSQL database | Persistent |
| `worker` | Future background processing | Persistent placeholder; idle in M0a |
| `migrate` | Runs Alembic database migrations | One-shot task |

Two Docker networks are defined:

- `idtp-private`: internal network for application services.
- `idtp-edge`: bridge network attached to the HTTPS proxy.

Nginx is attached to both networks. The API, database, worker, and migration service are attached only to `idtp-private`. Only the proxy publishes a host port (default `8443`, configurable through `IDTP_HTTPS_PORT`).

Do not expose the backend or database ports directly to the host.

---

## 7. Technologies explicitly not used

| Technology | Current decision |
|---|---|
| Laravel | Not used. The selected backend stack is Python + FastAPI. |
| n8n | Not used. Workflow automation is not required by the current core architecture. |
| Redis | Not used. PostgreSQL is the proposed future job-queue backend. |
| Microservices | Not selected. The architecture is a Modular Monolith. |
| Cloud-hosted runtime dependencies | Not required for core operation. |
| Frontend CDN dependencies | Not used in the current runtime frontend. |

These statements describe the current project scope. A future requirement must be evaluated through the architecture decision process rather than adding a service by default.

---

## 8. Dependency sources and governance

The source of truth for current dependency versions is the repository itself:

- `backend/requirements.txt`
- `backend/requirements-dev.txt`
- `backend/pyproject.toml`
- `deploy/backend.Dockerfile`
- `compose.yaml`
- `.github/workflows/ci.yml`

Runtime Python dependencies are explicitly pinned in `backend/requirements.txt`; development and test dependencies are pinned in `backend/requirements-dev.txt`.

### Open dependency-governance items

1. ADR-0013 remains Proposed.
2. A complete SBOM covering transitive runtime and build dependencies must be generated and retained.
3. The declared LGPL-3.0-only licensing of Psycopg 3.3.9 requires a documented distribution-impact review before commercial distribution. This document does not make a legal determination.
4. Production container images should be pinned by immutable digest and recorded.
5. The older inventory in `docs/dependencies.md` must be reconciled with current requirements. In particular, it records an older FastAPI version than the current `backend/requirements.txt`. The current requirements file is the version source of truth for this document; the older review must not be used as the current version inventory.

---

## 9. M0a implementation boundary

M0a establishes the deployment, identity, security, database-role, and audit foundations. It does not deliver the full industrial product.

The following are not implemented as M0a product functionality:

- Factory model editor and publication/versioning workflow
- Operational background-job queue
- Data ingestion engine
- Industrial KPI / metrics engine
- Analytics and reporting engines
- Simulation engine
- Synthetic production-data generation workflow

The presence of a container, directory, interface, or architectural description does not imply that the corresponding product capability is implemented.

---

## 10. Change control

This file is a technology inventory and implementation-status reference. It does not independently approve a new architecture decision.

Any material change to an accepted technology, dependency, service boundary, or architecture constraint must be reviewed and recorded in the relevant ADR or Decision Register.

**Document owner:** Project Owner  
**Architecture reference:** `docs/architecture.md`  
**Decision register:** `docs/decisions/README.md`  
**Dependency inventory:** `docs/dependencies.md`
