# Industrial Digital Twin Platform

M0a foundation: local identity, organization/factory isolation, administration governance, PostgreSQL role separation, audit foundation, and an offline-capable deployment scaffold.

> **Product boundary:** this release is a digital production-line model foundation for later analytics and simulation. It is not connected to real machine controllers and does not issue equipment control commands. No industrial KPI, import engine, model-versioning workflow, job queue, or simulation engine is implemented in M0a.

## Current status

- Documentary baseline: v0.5, approved by the owner on 2026-11-23.
- Technical baseline: DEC-M0A-01, approved by the owner on 2026-11-23.
- M0a: **In Progress**. Latest complete CI validation: [Run #96](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50075607571) on commit `24ad471`; all three jobs passed. Backend and PostgreSQL security-remediation stages are verified, but unresolved CVEs, license review, immutable image digests, and a customer-host offline installation remain open. The stage has not been formally accepted by the owner.
- M0b and later phases have not been started.

### Latest CI evidence (2026-12-17)

- **Run #96** on commit `24ad471204c22f632877694bd8f0255d47553956`: Python/Security, PostgreSQL integration, and Compose smoke all **Success**.
- **Python and security:** compilation, application/deployment-contract tests, FastAPI security floor, PyPA audit, OSV audit, and Ruff passed.
- **PostgreSQL integration:** service startup, role initialization, Alembic migration as `app_migrator`, migration-context diagnostics, and role/concurrency/audit integration tests passed.
- **Compose and offline install:** the derived PostgreSQL image and other services built and started; network isolation, HTTPS readiness, homepage HTTP 200, and first-admin setup HTTP 201 passed. CI exported the five images, removed them, reloaded them from TAR, and reinstalled with `--pull never --no-build`; readiness and setup passed after reload.
- **PostgreSQL remediation:** `idtp-postgres:18.7-bookworm-security1` is built from `postgres:18.7-bookworm`. PAM, login/passwd, and zlib were upgraded to fixed Bookworm versions. Build-time guards confirmed the minimum package versions and preserved PostgreSQL 18.7.
- **Container vulnerabilities:** Grype v0.122.1 scanned the five native Syft JSON reports using a valid v6.1.11 database. Results: 1,302 raw matches, 213 unique CVE IDs, and 579 unique package/CVE/version findings. The unique CVE severity distribution is 6 Critical, 44 High, 85 Medium, 18 Low, and 60 Negligible. Three targeted High CVEs no longer appear in the PostgreSQL image: CVE-2025-6020, CVE-2026-150246, and CVE-2026-85091. This remains a report-only scan, not a clean-image assertion; 30 matches use CPE fallback and require manual review.
- **Artifacts:** SBOM artifact ID 17127800392 (SHA-256 3e80bb9f3139f19d0dcf559a79a0645e7dd7bdd52f0b4a1e506ba7b373386392) and vulnerability reports artifact ID 17127796374 (SHA-256 012af10eaa7119e5a040e1e9713ad885970ef3c0763e4de4f9074e03811674e2). Both expire 2027-03-17.
- **Remaining:** Nginx/Alpine security remediation, applicability review for remaining Critical findings and CPE matches, LGPL-3.0-only license review for Psycopg, immutable image digest pinning, and an installation test on the intended customer host with its network physically disconnected. M0a remains In Progress and ADR-0013 remains Proposed.

See docs/PROJECT_STATE.md, TECH_STACK.md, docs/dependencies.md, reviews/M0a-container-vulnerability-review-2026-12-17.md, and reviews/M0a-container-remediation-2026-12-17.md.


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
