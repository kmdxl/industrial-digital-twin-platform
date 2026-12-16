# Industrial Digital Twin Platform

M0a foundation: local identity, organization/factory isolation, administration governance, PostgreSQL role separation, audit foundation, and an offline-capable deployment scaffold.

> **Product boundary:** this release is a digital production-line model foundation for later analytics and simulation. It is not connected to real machine controllers and does not issue equipment control commands. No industrial KPI, import engine, model-versioning workflow, job queue, or simulation engine is implemented in M0a.

## Current status

- Documentary baseline: v0.5, approved by the owner on 2026-11-23.
- Technical baseline: `DEC-M0A-01`, approved by the owner on 2026-11-23.
- M0a: **In Progress**; the stage has not been accepted by the owner. The last fully green pre-upgrade validation was Run #67 on `c5586af`. After the FastAPI/Starlette security update, Run #74 passed the Python/security job (31 tests, one non-blocking Starlette deprecation warning, security-floor check, both dependency audits, and Ruff). PostgreSQL and Compose jobs were blocked before application tests by Docker Hub image-pull rate limiting.
- M0b and later phases have not been started.

### Validation evidence (2026-12-16)

- **Run #67:** all M0a CI jobs passed, including PostgreSQL roles/migrations/integration tests, Compose network isolation, HTTPS/API/first-admin smoke tests, and offline image-bundle export verification. This run predates the FastAPI/Starlette upgrade.
- **Run #74:** the independent Python/security job passed: 31 tests, the FastAPI patched-version guard, PyPA and OSV dependency audits (both reported no known vulnerabilities), and Ruff. Pytest emitted one non-blocking Starlette deprecation warning about the legacy HTTPX integration in `TestClient`. The PostgreSQL and Compose jobs could not start their checks because Docker Hub returned HTTP 429 while the runner attempted to pull images.
- A fresh fully green PostgreSQL/Compose run against the upgraded dependencies is still required. Offline installation/upgrade acceptance and the remaining SBOM/licensing work are also open.

See [`docs/PROJECT_STATE.md`](docs/PROJECT_STATE.md) and [`docs/reviews/M0a-implementation-report-2026-11-23.md`](docs/reviews/M0a-implementation-report-2026-11-23.md).

## Local development (SQLite)

Requirements: Python 3.13 and the pinned backend dependencies.

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
python -m pip install -r backend/requirements-dev.txt
cd backend
python -m app.cli init-dev-db
python -m uvicorn app.main:app --reload
```

The local SQLite mode is for development and unit tests only. It does not validate PostgreSQL roles, row locking, migration ownership, or Docker deployment.

## Local deployment (Docker Compose)

Requires Docker Engine and the Docker Compose plugin.

```bash
python scripts/init-env.py
sh scripts/create-local-tls.sh
# Start from the repository root
docker compose --env-file .env up --build --detach
# Issue the one-time first-admin setup token. Display it once and share it only with the installer.
docker compose --env-file .env exec api python -m app.cli issue-setup-token
```

Open `https://localhost:8443`. The generated TLS certificate is self-signed for local evaluation only. Replace it with the customer's approved certificate or internal CA chain before production use. The `.env` file contains credentials and a security pepper; do not commit, email, or place it in an unprotected shared folder.

Only the HTTPS proxy publishes a host port. PostgreSQL, API, migration and worker services stay on the internal Compose network. Do not publish their ports directly.

## Host-operator commands

Run from repository root, using the `api` service container and the correct production environment:

```bash
# Initial installation token (one-time, displayed once)
docker compose --env-file .env exec api python -m app.cli issue-setup-token

# Recover an existing active organization Admin; the generated temporary password is displayed once.
docker compose --env-file .env exec api python -m app.cli reset-admin-password \
  --organization-slug <organization-slug> --email <admin-email>
```

The recovery operation invalidates all existing sessions for the target account and forces a password change at next sign-in. Store the one-time credential using the customer's approved secure process.

## Offline image preparation

Run the image export script on a connected staging/build host with Docker access. It pulls/builds the images, exports them as a tar archive and writes a SHA-256 manifest:

```bash
sh scripts/export-offline-images.sh ./offline-images
```

Transfer both the archive and checksum over the customer's approved offline media process. Verify the checksum before loading images on the target host. This script prepares an image bundle; it is not, by itself, proof that an offline installation or upgrade has been tested. No automatic cloud calls, telemetry or CDN assets are part of the runtime design.

## Tests

```bash
cd backend
PYTHONPATH=. pytest -q
python -m compileall -q app migrations tests
node --check ../web/assets/app.js
```

Locally, the PostgreSQL integration test is skipped unless both `IDTP_POSTGRES_TEST_URL` and `IDTP_MIGRATION_DATABASE_URL` point to a dedicated disposable test database with the M0a roles and migration already provisioned. CI provisions a disposable PostgreSQL service for this job. Never point concurrency tests at customer data.

A GitHub Actions workflow is supplied at `.github/workflows/ci.yml`. Python tests, security checks, and lint run in a job independent of Docker; PostgreSQL integration and Compose smoke tests run in separate container-dependent jobs. The workflow file itself is not evidence of a successful CI run; use the linked run records above.

## Deliberate M0a limits

- No PostgreSQL Row-Level Security (RLS); tenant/factory scope is enforced by application authorization and composite foreign keys, with negative tests.
- No real job queue until M2. The Worker process is an idle deployment placeholder in M0a.
- No encrypted backup/restore implementation until M0b and decisions `DEC-OPS-02` / `DEC-SEC-02`.
- No audit-retention/purge workflow until `DEC-SEC-02` is decided.
- No industrial model, import, KPI or simulation behavior is implemented in this phase.
- No measured/historical/manual/simulated/synthetic production data is ingested in M0a.

## Source tree

- `backend/app/`: application, API, security and identity services.
- `backend/migrations/`: Alembic database migration.
- `backend/tests/`: SQLite tests, deployment-contract checks, and PostgreSQL integration test.
- `deploy/`: backend image, Nginx proxy and PostgreSQL role bootstrap.
- `web/`: local Arabic/English RTL-ready frontend, no runtime CDN.
- `scripts/`: environment, local TLS, and offline image bundle helpers.
- `docs/`: approved product documentation, ADR/DEC records, project state and execution reports.


## مراجعة M0a المستقلة التاريخية (2026-11-24)

- الحالة لا تزال `In Progress`؛ لا يوجد قبول للمرحلة ولا بدء لـ M0b.
- أُعيد تشغيل Pytest: `34 passed, 1 skipped` (تكامل PostgreSQL متخطى لغياب قاعدة الاختبار).
- يحتوي Compose خمسة تعريفات: أربع عمليات دائمة (`db`, `api`, `worker`, `proxy`) ومهمة `migrate` لمرة واحدة.
- لا تتوفر Docker/PostgreSQL أو Git metadata/remote في مساحة التنفيذ الحالية؛ workflow موجود لكنه لم يُشغّل.
- في تاريخ هذه المراجعة كان FastAPI 0.128.2 ضمن نطاق التنبيه `GHSA-f56c-v883-vx8r`. عولجت هذه النقطة لاحقاً برفع FastAPI إلى 0.168.1 وStarlette إلى 1.10.0؛ راجع تحديث 2026-12-16 في `docs/dependencies.md`.
