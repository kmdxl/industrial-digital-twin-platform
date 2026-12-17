# Industrial Digital Twin Platform

M0a foundation: local identity, organization/factory isolation, administration governance, PostgreSQL role separation, audit foundation, and an offline-capable deployment scaffold.

> **Product boundary:** this release is a digital production-line model foundation for later analytics and simulation. It is not connected to real machine controllers and does not issue equipment control commands. No industrial KPI, import engine, model-versioning workflow, job queue, or simulation engine is implemented in M0a.

## Current status

- Documentary baseline: v0.5, approved by the owner on 2026-11-23.
- Technical baseline: `DEC-M0A-01`, approved by the owner on 2026-11-23.
- M0a: **In Progress**. The latest complete CI run is **Run #82** on commit `dc8e548`; all three jobs passed, including offline image reload/deployment and generation of five validated SPDX SBOMs. The stage has not yet been formally accepted by the owner.
- M0b and later phases have not been started.

### Latest CI evidence (2026-12-17)

- **Run #82** on commit `dc8e548`: all three jobs passed.
- **Python and security:** 31 tests passed with one non-blocking Starlette deprecation warning; the FastAPI patched-version guard, PyPA audit, OSV audit, and Ruff all passed. Both dependency audits reported no known vulnerabilities in the runtime Python dependencies examined.
- **PostgreSQL integration:** PostgreSQL startup, role separation, Alembic migration as `app_migrator`, migration-context diagnostics, and PostgreSQL role/concurrency/audit integration test passed.
- **Compose smoke:** all M0a services built and started; proxy edge publication and backend network isolation passed; HTTPS readiness, API root, and first-admin setup (HTTP 201) passed.
- **Offline image-bundle deployment:** CI exported the five deployment images, verified the archive checksum, removed the image references from the Docker daemon, reloaded all five images from the TAR archive, then deployed with `docker compose up --pull never --no-build`. HTTPS readiness, the application root, and first-admin setup (HTTP 201) all passed after reloading.
- The bundle was prepared on a connected GitHub-hosted runner. The installation stage did not pull images or rebuild Dockerfiles, but a separate run on the intended customer host with its network physically disconnected remains a final deployment validation item.
- **Container SBOMs:** Syft v1.57.2 generated one SPDX JSON report per deployment image (API, Migrate, Worker, Nginx, PostgreSQL), validated each report, and uploaded them with a manifest linked to the commit and image identities. The five reports contain 628 package entries in total (not necessarily unique), 599 with license metadata. The artifact is retained for 90 days; see [Run #82](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50029822487).
- SBOM generation inventories packages and license metadata; it is not itself a vulnerability scan or a legal license opinion. The CI workflow now scans all five SPDX reports with pinned Grype v0.122.1 and uploads detailed JSON reports, database metadata, and a per-image summary. The first scan run is the baseline to review; severity-based CI blocking is deliberately not enabled until findings are triaged. The Psycopg LGPL review remains open.
- The GitHub-hosted Docker daemon checks Google's public Docker Hub cache before falling back to Docker Hub during the connected image-preparation phase. The mirror verification script captures `docker info` before matching, avoiding a `grep -q`/`pipefail` false failure. This is CI-only: customer deployment image references and behavior remain unchanged.

See [`docs/PROJECT_STATE.md`](docs/PROJECT_STATE.md), [`TECH_STACK.md`](TECH_STACK.md), and [`docs/dependencies.md`](docs/dependencies.md).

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

Transfer both the archive and checksum over the customer's approved offline media process. Verify the checksum before loading images on the target host. CI now tests the subsequent installation path: it removes the exported image references, reloads the images from the archive, and starts Compose with `--pull never --no-build`, then checks readiness and first-admin setup. This validates installation from locally loaded images without registry pulls or Dockerfile builds; it does not replace a final test on the intended customer host with its network disconnected. No automatic cloud calls, telemetry or CDN assets are part of the runtime design.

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
