# Industrial Digital Twin Platform

An offline-capable, on-premise platform foundation for modelling configurable factories and production lines. The active implementation is maintained on `feature/mvp-demo-slice`.

> **Product boundary:** the platform does not connect to PLC/SCADA or machine controllers and does not issue equipment commands. M1 factory modelling is accepted. M2 is implementing controlled ingestion and synthetic-data foundations; KPI analytics and simulation remain later phases and are not represented as industrially validated capabilities.

## Current status (2026-12-24)

- **Active branch:** `feature/mvp-demo-slice`; this is the current development baseline and default branch. The historical `main` branch is not the delivery baseline.
- **Latest verified checkpoint:** `e8df87da48c1623f9e088c7f60e2826f42d857e6`. It includes the station/buffer collision-layout fix and its regression test.
- **Latest green CI:** [Run #406](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51652876704), four of four jobs successful: 240 Python tests, 32 PostgreSQL 18 integration tests, 16 Node tests, Ruff, FastAPI security-floor check, four PyPA/OSV dependency audits, Compose/HTTPS/offline-image-install smoke checks, six-image SBOM generation, and Grype reporting.
- **M0a:** implementation and CI evidence exist, but final Project Owner acceptance remains pending. Remaining release gates include vulnerability triage, the dependency/license review (including Psycopg's declared LGPL-3.0-only license), immutable image-digest pinning, a disconnected target-host installation rehearsal, and the remaining authorization-matrix review.
- **M1:** **Accepted by the Project Owner on 2026-12-22**. Scope and limits are recorded in [the M1 acceptance record](docs/reviews/M1-owner-acceptance-2026-12-22.md).
- **M2:** **In Progress.** M2-B1, M2-C1, M2-C2, M2-C3, M2-D0/D1, Migration 0014 ingestion-batch schema, and the XLSX archive preflight spike are CI-verified. This does not mean historical file ingestion is available: the upload API, production parser, `ingestion.validate` handler, and coverage services remain outstanding.
- **Local PostgreSQL acceptance (2026-12-24):** the Windows-hosted PostgreSQL 18 database `idtp_mvp` was verified through the local API and browser. Login, readiness, the factory, draft model, published Version 1, product catalog, and all 12 machine/product parameters passed their read-only checks. The user also verified the repaired board layout and a manual draft edit/save. See [the local acceptance record](docs/reviews/MVP-POSTGRES-LOCAL-ACCEPTANCE-2026-12-24.md).
- **Native Windows test note:** the full local pytest run reported 229 passed, 14 failed, and 32 skipped. All 14 failures were isolated to POSIX-only file-storage checks: 13 calls to `os.geteuid()`, plus one symlink test blocked by Windows `WinError 1314`. The corresponding Linux CI suite passed; do not treat the native Windows run as green.
- **Product boundary:** this is a demonstrable factory/production-line modelling foundation with synthetic-data infrastructure. It is not yet a fully validated industrial digital twin. No PLC/SCADA or machine-controller integration, KPI/OEE dashboard, simulation runtime, or historical customer-data ingestion is available in this MVP slice. M0b remains closed.
- **Grype qualification:** container vulnerability reporting is report-only. Run #406 validated six image reports with 1,623 package/advisory matches, 40 CPE-fallback matches, and unique-severity counts of 5 Critical, 45 High, 102 Medium, 18 Low, 60 Negligible, and 1 Unknown. These are scanner matches for triage, not proof of exploitability or a security certification.

### M2 implementation slices

- **M2-B1:** PostgreSQL-backed jobs, `SKIP LOCKED`, lease/heartbeat/Fencing, retry handling, and graceful Worker shutdown. The explicit task-handler allowlist currently registers `synthetic.generate` only; historical-import handlers remain absent until M0b is accepted.
- **M2-C1:** products and effective-dated machine/product cycle-time parameters, with factory scoping, audit events, Decimal precision, and PostgreSQL overlap protection.
- **M2-C2:** four deterministic synthetic preview profiles: `steady`, `frequent_downtime`, `high_waste`, and `bottleneck_station`. The preview is not a KPI, simulation result, real measurement, or calibrated industrial model.

### Project source of truth

Use these files for current status and engineering decisions:

- [Project state](docs/PROJECT_STATE.md)
- [MVP demo runbook](docs/runbooks/mvp-demo.md)
- [Local PostgreSQL acceptance record](docs/reviews/MVP-POSTGRES-LOCAL-ACCEPTANCE-2026-12-24.md)
- [M2 implementation roadmap](docs/roadmap/M2-IMPLEMENTATION-BREAKDOWN.md)
- [Architecture](docs/architecture.md)
- [Decision and ADR register](docs/decisions/README.md)
- [Dependency and licence inventory](docs/dependencies.md)

---

## Local development (SQLite)

Requirements: Python 3.13, Node.js 24.16.0, npm, and the pinned backend/frontend dependencies.

The React/TypeScript frontend is developed from `web/`. Start the Vite server and point its API proxy at the local FastAPI service:

```powershell
cd web
npm install
$env:IDTP_API_PROXY_TARGET = "http://127.0.0.1:8001"
npm run dev
```

For a production bundle, run `npm install` and `npm run build` from `web/`. The Vite development server proxies `/api` and `/health`; it does not replace FastAPI.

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

Requires Docker Engine and the Docker Compose plugin. Build the static frontend bundle before building the Nginx image:

```bash
cd web && npm install && npm run build && cd ..
```

The offline image export script performs this build automatically.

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

On native Windows, the private file-storage tests require POSIX ownership/mode and symlink behavior that is not available in the same form. Use the Linux CI result as the verified execution environment for those tests; do not weaken the storage security checks merely to make the POSIX-specific tests pass on Windows. The 2026-12-24 local Windows result and exact failures are recorded in the local acceptance report.

A GitHub Actions workflow is supplied at `.github/workflows/ci.yml`. Python tests, security checks, and lint run in a job independent of Docker; PostgreSQL integration and Compose smoke tests run in separate container-dependent jobs. The workflow file itself is not evidence of a successful CI run; use the linked run records above.

## Current implementation boundaries

- PostgreSQL Row-Level Security (RLS) remains deferred. Organization/factory isolation is enforced through application authorization, scoped queries, composite foreign keys, database constraints, and negative tests.
- The PostgreSQL queue and Worker foundation are implemented; `synthetic.generate` is the only registered business handler. Historical-ingestion handlers remain absent while M0b is closed.
- The domain synthetic generator remains pure and in-memory; M2-C3 adds durable `synthetic` batches and measurement rows through a fenced Worker transaction. It does not activate data coverage or create historical-import records.
- The private upload volume, storage primitives, immutable source metadata, and ingestion-batch schema are present. Upload API/orchestration, production CSV/XLSX parsing and validation, coverage services, backup-gated cleanup, and ingestion UI remain pending in M2-D/M2-E/M2-F.
- `imported_historical` customer data must remain blocked server-side until the M0b gate is satisfied and accepted by the Project Owner.
- KPI/OEE analytics belong to M3. The simulation runtime and immutable model-version linkage belong to M4.
- No live equipment connection, telemetry ingestion, PLC/SCADA integration, or controller actuation is part of the current release boundary.
- Encrypted backup/restore and audit-retention/purge controls remain subject to M0b and the open operational/security decisions, including `DEC-OPS-02` and `DEC-SEC-02`.

## Source tree

- `backend/app/`: application, API, security and identity services.
- `backend/migrations/`: Alembic database migration.
- `backend/tests/`: SQLite tests, deployment-contract checks, and PostgreSQL integration test.
- `deploy/`: backend image, Nginx proxy and PostgreSQL role bootstrap.
- `web/`: React 19 / TypeScript / Vite frontend with Tailwind CSS 4, retaining the existing Arabic/English RTL-ready factory editor during the staged migration. No runtime CDN.
- `scripts/`: environment, local TLS, and offline image bundle helpers.
- `docs/`: approved product documentation, ADR/DEC records, project state and execution reports.


## Historical M0a review

The independent M0a review dated 2026-11-24 is retained in the project review history. Its environment-specific observations are historical and are superseded where later implementation and CI evidence are recorded in [Project state](docs/PROJECT_STATE.md) and [the changelog](docs/changelog.md).
