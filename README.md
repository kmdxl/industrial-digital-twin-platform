# Industrial Digital Twin Platform

An offline-capable, on-premise platform foundation for modelling configurable factories and production lines. The active implementation is maintained on `feature/mvp-demo-slice`.

> **Product boundary:** the platform does not connect to PLC/SCADA or machine controllers and does not issue equipment commands. M1 factory modelling is accepted. M2 is implementing controlled ingestion and synthetic-data foundations; KPI analytics and simulation remain later phases and are not represented as industrially validated capabilities.

## Current status (2026-12-22)

- **Active branch:** `feature/mvp-demo-slice`. The default `main` branch is not the current development baseline.
- **M0a:** implementation and CI evidence exist, but final Project Owner acceptance remains pending.
- **M1:** **Accepted by the Project Owner on 2026-12-22**. The accepted scope and limits are recorded in [the M1 acceptance record](docs/reviews/M1-owner-acceptance-2026-12-22.md).
- **M2:** **In Progress**. M2-B1, M2-C1 and the M2-C2 preview core are CI-verified. M2-C3 (durable synthetic generation, provenance guards, API and Worker integration) is implemented in code but awaits a complete green CI run.
- **Latest green checkpoint:** [Run #308](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51115980282), with all four jobs successful: 183 Python tests, 24 PostgreSQL 18 integration tests, 15 Node tests, Ruff, FastAPI security-floor check, PyPA/OSV audits, Compose/HTTPS/offline-install smoke checks, SBOM generation and container vulnerability reporting.
- **Latest verified correction:** Run #308 confirms the bottleneck-station profile selects only from stations with eligible machine/product pairs. A regression test covers the one-eligible-station case.
- **M2-C2 boundary:** the deterministic domain generator remains pure and preview-only. **M2-C3** wraps it with durable batch/measurement persistence, API enqueue/status endpoints and the `synthetic.generate` Worker handler. The C3 code has not yet received a full green CI verification.
- **Latest CI attempt:** [Run #357](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51139424042), including a retry, could not allocate GitHub-hosted runners (`runner_id=0`, no steps). This is not a test result; C3 remains unverified until a run actually executes.
- **Run #308 security evidence:** SBOM artifact `17571516737`; Grype report artifact `17571027780`. Grype is report-only: 1,351 package/advisory matches across five images; these findings are triage evidence, not proof of exploitability.
- **M2-D through M2-F:** CSV/XLSX intake, parser validation, declared data coverage, historical import and the bilingual ingestion UI have not started. Real historical customer data remains server-side blocked until M0b requirements are met and M0b is accepted.

### M2 implementation slices

- **M2-B1:** PostgreSQL-backed jobs, `SKIP LOCKED`, lease/heartbeat/Fencing, retry handling, and graceful Worker shutdown. The explicit task-handler allowlist currently registers `synthetic.generate` only; historical-import handlers remain absent until M0b is accepted.
- **M2-C1:** products and effective-dated machine/product cycle-time parameters, with factory scoping, audit events, Decimal precision, and PostgreSQL overlap protection.
- **M2-C2:** four deterministic synthetic preview profiles: `steady`, `frequent_downtime`, `high_waste`, and `bottleneck_station`. The preview is not a KPI, simulation result, real measurement, or calibrated industrial model.

### Project source of truth

Use these files for current status and engineering decisions:

- [Project state](docs/PROJECT_STATE.md)
- [M2 implementation roadmap](docs/roadmap/M2-IMPLEMENTATION-BREAKDOWN.md)
- [Architecture](docs/architecture.md)
- [Decision and ADR register](docs/decisions/README.md)
- [Dependency and licence inventory](docs/dependencies.md)

---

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

## Current implementation boundaries

- PostgreSQL Row-Level Security (RLS) remains deferred. Organization/factory isolation is enforced through application authorization, scoped queries, composite foreign keys, database constraints, and negative tests.
- The PostgreSQL queue and Worker foundation are implemented, but the business-handler registry is intentionally empty.
- The domain synthetic generator remains pure and in-memory; M2-C3 adds durable `synthetic` batches and measurement rows through a fenced Worker transaction. It does not activate data coverage or create historical-import records.
- CSV/XLSX intake, file staging, parser validation, declared coverage, historical-import persistence, batch voiding, and their UI workflows remain pending in M2-D/M2-E/M2-F.
- `imported_historical` customer data must remain blocked server-side until the M0b gate is satisfied and accepted by the Project Owner.
- KPI/OEE analytics belong to M3. The simulation runtime and immutable model-version linkage belong to M4.
- No live equipment connection, telemetry ingestion, PLC/SCADA integration, or controller actuation is part of the current release boundary.
- Encrypted backup/restore and audit-retention/purge controls remain subject to M0b and the open operational/security decisions, including `DEC-OPS-02` and `DEC-SEC-02`.

## Source tree

- `backend/app/`: application, API, security and identity services.
- `backend/migrations/`: Alembic database migration.
- `backend/tests/`: SQLite tests, deployment-contract checks, and PostgreSQL integration test.
- `deploy/`: backend image, Nginx proxy and PostgreSQL role bootstrap.
- `web/`: local Arabic/English RTL-ready frontend, no runtime CDN.
- `scripts/`: environment, local TLS, and offline image bundle helpers.
- `docs/`: approved product documentation, ADR/DEC records, project state and execution reports.


## Historical M0a review

The independent M0a review dated 2026-11-24 is retained in the project review history. Its environment-specific observations are historical and are superseded where later implementation and CI evidence are recorded in [Project state](docs/PROJECT_STATE.md) and [the changelog](docs/changelog.md).
