# Industrial Digital Twin Platform

M0a foundation: local identity, organization/factory isolation, administration governance, PostgreSQL role separation, audit foundation, and an offline-capable deployment scaffold.

> **Product boundary:** this release is a digital production-line model foundation for later analytics and simulation. It is not connected to real machine controllers and does not issue equipment control commands. No industrial KPI, import engine, model-versioning workflow, job queue, or simulation engine is implemented in M0a.

## Current status

- Documentary baseline: v0.5, approved by the owner on 2026-11-23.
- Technical baseline: DEC-M0A-01, approved by the owner on 2026-11-23.
- M0a: **In Progress**. Latest complete CI validation: [Run #99](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50104766374) on commit `bf0aa013f8d64d99a682c40c4aae6c5f169c02ba`; all three jobs passed. Backend, PostgreSQL, and Nginx/Alpine container-remediation stages are verified by CI. The stage has not been formally accepted by the owner.
- M0b and later phases have not been started.

### Latest CI evidence (2026-12-17)

- **Run #99** on commit `bf0aa013f8d64d99a682c40c4aae6c5f169c02ba`: `python-quality-security`, `postgres-integration`, and `compose-smoke` all **Success**.
- **Python and security:** compilation, application/deployment-contract tests, FastAPI security floor, PyPA audit, OSV audit, and Ruff passed.
- **PostgreSQL integration:** service startup, role initialization, Alembic migration as `app_migrator`, migration-context diagnostics, and role/concurrency/audit integration tests passed.
- **Compose and offline install:** all services built and started; network isolation, HTTPS readiness, homepage HTTP 200, and first-admin setup HTTP 201 passed. CI exported the five images, removed their local references, reloaded them from TAR, and reinstalled with `--pull never --no-build`; readiness and setup passed after reload.
- **Nginx remediation:** Compose now builds `idtp-nginx:1.30-alpine-security1` from `deploy/nginx.Dockerfile`. Its upstream base is pinned to multi-platform index digest `sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce`. The built SBOM records Nginx `1.30.9-r1`, Alpine `3.24.4-r0`, BusyBox and `busybox-binsh` `1.37.0-r35`, and zlib `1.4-r0`; `ssl_client` also resolves to `1.37.0-r35` as a dependency.
- **Container vulnerabilities:** Grype v0.122.1 scanned the five native Syft JSON reports using a valid v6.1.11 database. Results: 1,292 raw matches, 209 unique CVE IDs, and 569 unique package/CVE/version findings. The unique CVE severity distribution is 5 Critical, 41 High, 85 Medium, 18 Low, and 60 Negligible. Compared with Run #96, this removes four unique CVE IDs and ten package/CVE/version findings across the five images. The scan remains report-only; 30 matches use CPE fallback and require manual review.
- **Nginx vulnerability result:** the Nginx image fell from 13 raw matches and five unique CVEs in Run #97 to three raw matches and one unique CVE in Run #99. CVE-2026-4738 (Critical) and CVE-2026-140044, CVE-2026-38753, and CVE-2026-38754 (High) no longer appear. CVE-2025-60876 remains Medium across `busybox`, `busybox-binsh`, and `ssl_client`; the current Grype report records no fixed version. It is not claimed as fixed or ignored.
- **Artifacts:** SBOM artifact ID 17138314084 (SHA-256 `0fb9368c0b7c3173c6bba9c8fef58e1cffd3a3069c2b4341ea8090e22778487e`) and vulnerability reports artifact ID 17141650282 (SHA-256 `b619d3db325eac0f3c6ea8769b07f46a245def8ee011550280a4af413fd06194`). Both are retained as Run #99 artifacts.
- **Remaining:** applicability/reachability review for CVE-2025-60876 and the five Critical findings still present in the overall image set; manual review of 30 CPE-fallback matches; Psycopg `LGPL-3.0-only` distribution-impact review; immutable runtime image-reference policy; and an installation test on the intended customer host with its network physically disconnected. M0a remains In Progress and ADR-0013 remains Proposed.

See `docs/PROJECT_STATE.md`, `TECH_STACK.md`, `docs/dependencies.md`, and `reviews/M0a-container-remediation-2026-12-17-run99.md`.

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
