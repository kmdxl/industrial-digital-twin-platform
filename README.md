# Industrial Digital Twin Platform

M0a foundation: local identity, organization/factory isolation, administration governance, PostgreSQL role separation, audit foundation, and an offline-capable deployment scaffold.

> **Product boundary:** this release is a digital production-line model foundation for later analytics and simulation. It is not connected to real machine controllers and does not issue equipment control commands. No industrial KPI, import engine, model-versioning workflow, job queue, or simulation engine is implemented in M0a.

## Current status

- Documentary baseline: v0.5, approved by the owner on 2026-11-23.
- Technical baseline: DEC-M0A-01, approved by the owner on 2026-11-23.
- M0a: **In Progress**. Latest complete CI revalidation: [Run #88](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50051982104), all three jobs passed. It repeated PostgreSQL/Compose validation, offline image reload/install, SPDX and native Syft JSON SBOM generation, and Grype scanning. Vulnerability counts remained identical to the Run #87 baseline. The stage has not been formally accepted by the owner.
- M0b and later phases have not been started.

### Latest CI evidence (2026-12-17)

- **Run #88** on commit de52e7c: Python/Security, PostgreSQL integration, and Compose smoke all **Success**; it reproduced the Run #87 vulnerability baseline.
- **Python and security:** 31 tests passed with one non-blocking Starlette TestClient deprecation warning. The FastAPI patched-version guard, PyPA audit, OSV audit, and Ruff passed. Both dependency audits reported no known vulnerabilities in the runtime Python dependencies examined.
- **PostgreSQL integration:** role separation, Alembic migration as app_migrator, migration-context diagnostics, and role/concurrency/audit integration test passed.
- **Compose and offline install:** all services built and started; proxy publication and backend isolation passed; HTTPS readiness, homepage HTTP 200, and first-admin setup HTTP 201 passed. CI then exported the five images, removed them from the Docker daemon, reloaded them from TAR, and reinstalled with --pull never --no-build; readiness and first-admin setup passed after reload.
- **SBOMs:** Syft v1.57.2 generated one SPDX JSON plus one native Syft JSON document for each deployment image, covering the final squashed filesystems. The SPDX reports contain 628 package entries in total (not necessarily unique), 599 with license metadata. Native Syft JSON preserves additional metadata; Go symbol capture found 2,884 symbols across four Go binaries in the PostgreSQL image.
- **Container vulnerabilities:** Grype v0.122.1 scanned the five native Syft JSON reports using a valid v6.1.11 database. Results: 1,473 raw matches, 227 unique CVE IDs, and 718 unique package/CVE/version findings. The unique CVE severity distribution is 6 Critical, 50 High, 91 Medium, 20 Low, and 60 Negligible. This is a report-only baseline, not a clean-image assertion; 30 matches use CPE fallback and require manual review.
- The initial SPDX-only scan reported 66 Go advisories because SPDX did not preserve Syft's Go symbol metadata. The native Syft JSON scan captured 2,884 symbols and reported zero Go-module matches; this improves matching precision but does not remediate operating-system CVEs.
- **Artifacts:** SBOM artifact ID 17115910073 (SHA-256 b1882e2820dc5fad1a46aeae77e11043be7396edeb790d3531f8af21feb8baa9) and vulnerability reports artifact ID 17115985286 (SHA-256 1c3e01d943c715d645166c7ea1db41350ec65f361c1a678898d5784958785651). Both expire 2027-03-17.
- **Remaining:** triage and rebuild for fixable CVEs, applicability review for unresolved findings/CPE matches, LGPL-3.0-only license review for Psycopg, immutable image digest pinning, and an installation test on the intended customer host with its network physically disconnected. M0a remains In Progress and ADR-0013 remains Proposed.

See docs/PROJECT_STATE.md, TECH_STACK.md, docs/dependencies.md, and reviews/M0a-container-vulnerability-review-2026-12-17.md.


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
