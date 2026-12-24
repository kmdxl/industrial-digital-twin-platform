# MVP Delivery Plan and Continuity Record

**Project:** Industrial Digital Twin Platform  
**Last updated:** 2026-12-24  
**Document status:** Active working plan; owner approval is recorded in the project conversation.  
**Primary working branch:** `feature/mvp-demo-slice`

This document is the durable continuity checkpoint for the MVP delivery track. It records the agreed direction, current branch boundaries, implementation order, constraints, and the required collaboration workflow. It supplements rather than replaces the requirements, architecture, security, simulation, and decision records elsewhere in `docs/`.

---

## 1. Delivery objective

Build a credible, runnable first product slice that can be demonstrated to a university instructor. Prioritize a working user journey over additional rounds of low-value security investigation, while retaining necessary security controls and documenting unresolved risk honestly.

**Original university delivery window:** the recorded one-week target was 13–19 December 2026 and has elapsed. No renewed university deadline is recorded in this plan; do not treat the original window as an active countdown.

The first demonstrable product must be described accurately: it is a **digital production-line model with analysis and simulation foundations**, not yet a fully validated industrial digital twin. It does not integrate with or issue commands to industrial controllers.

The product should remain:
- Generic and configurable, with sector-specific behavior supplied through templates rather than hard-coded into the core.
- Offline-capable and suitable for on-premise deployment.
- A Modular Monolith with clear module boundaries.
- Securely scoped by organization and factory.
- Arabic/English, with correct RTL/LTR behavior.
- Honest about synthetic/demo data, model limitations, and unsupported topology.

## 2. Collaboration and implementation protocol

The owner is the final decision-maker.

**Direct implementation workflow (owner-approved 2026-12-21):** ChatGPT is the default engineering executor. Claude is optional and is used only when the owner explicitly requests it or a specific capability is unavailable here.

The working split is:
1. Owner: final product, scope, risk, and acceptance decisions.
2. ChatGPT: requirements analysis, architecture, implementation, review, tests, GitHub commits, CI verification, and continuity records.
3. Optional external tools: used only when explicitly requested or materially required.

Claude is not a required part of this project workflow. ChatGPT performs analysis, architecture, implementation, code review, test design, GitHub commits, CI verification, and continuity updates directly. Claude or another external tool is optional and used only if the owner explicitly requests it or a specific capability is unavailable.

Before each code increment, verify the live branch HEAD and exact source files. Implement a bounded change, validate it against requirements and security contracts, commit with a compare-and-swap branch update, and verify GitHub Actions. Prefer maintained, compatible open-source libraries already in the pinned stack; the budget is zero, so do not introduce paid APIs, SaaS, hosting, or unnecessary dependencies. Distinguish actual tests from skipped or unverified checks. A successful vulnerability scan does not mean zero vulnerabilities.

## 3. Current repository checkpoint

As of 2026-12-24 (live GitHub checkpoint):

| Item | Verified state |
|---|---|
| Repository | `kmdxl/industrial-digital-twin-platform` |
| MVP working branch | `feature/mvp-demo-slice` |
| Latest application-source checkpoint | `3ef7196eba668bca8fed32c2855302eda72ddb96` ([Run #513781](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51378150164), all four jobs passed); Python 240, PostgreSQL 18 integration 32, Node 15; the subsequent commits update documentation only and do not alter the verified application source |
| M1-D calendar | Migration 0007, authenticated calendar API, DST-aware evaluator, and bilingual calendar editor implemented and CI-verified |
| M1-ORG factory profile | Migration 0008, factory language (`ar/en`) and display units (`metric/imperial`), Admin-only scoped settings API and bilingual UI, CI-verified |
| M0a baseline branch | `fix/m0a-nginx-alpine-security` (kept separate) |
| Trixie evaluation branch | `eval/debian-trixie-base-images` (kept separate) |
| M0a acceptance | Pending owner acceptance |
| Backend image hardening | Implemented and fully validated by Run #159 |
| M1-A1 | Core schema and Migration 0002 implemented and CI-verified |
| M1-A2 | Revisioned draft state, service, authenticated GET/PUT API, and Migration 0003 implemented |
| M1 | **Accepted by Project Owner (2026-12-22)**. M2 plan is owner-approved. M2-B1 through M2-C3, M2-D0/D1, Migration 0014 ingestion-batch schema, and the XLSX archive preflight spike are implemented and CI-verified. ADR-0018 / DEC-ING-01 coverage semantics, ADR-0024 / DEC-OPS-04/05 source retention lifecycle, and ADR-0025 / DEC-ING-02 batch lifecycle are owner-approved. Remaining M2-D work includes ingestion lifecycle services, `ingestion.validate` Worker handling, upload API/orchestration, production CSV/XLSX parsing, coverage services, and backup-gated cleanup. M2-E/M2-F have not started. KPI/calendar consumption remains M3; simulation gating/run-to-model-version remains M4 |
| M0b | Not started / not accepted |

**Branch isolation:** Keep `eval/debian-trixie-base-images` separate. Do not merge its base-image changes or security findings into the MVP branch without a separate evidence-based decision. Do not claim Run #150 validates the MVP branch.

**Run #150:** https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50548423916

## 4. Agreed next sequence

### Step 0: Persist this plan and verify the baseline

- Keep this file in the repository as the continuity record.
- Reconfirm the working branch and HEAD before every implementation handoff.
- Do not repeat already-completed M0a or Trixie work.

### Step 1: Small backend-image hardening review (Completed)

**Status: Closed on 2026-12-20.** The implementation and full CI validation are recorded in sections 8-9 below. The following checklist is retained as the original acceptance criteria.

The Trixie evaluation's corrected diagnostics observed `/usr/bin/mount` with the setuid bit in the API and Worker images. Those containers also had `no-new-privileges=1`, no effective Linux capabilities, and no `CAP_SYS_ADMIN`. This is evidence from the **Trixie evaluation branch only**; it does not yet establish the exact mode in the Bookworm-based MVP branch.

Before changing anything:
1. Inspect the actual Bookworm backend image used by the MVP branch and verify whether `/usr/bin/mount` exists and whether its setuid bit is present.
2. Confirm whether the application, migration, or startup path has any legitimate need to invoke `mount`. The current backend Dockerfile does not explicitly invoke it, and Compose runs the backend services as a non-root user with `no-new-privileges`; API and Worker are read-only.
3. If the setuid bit is present and not required, remove only that bit. Do not blindly remove unrelated setuid binaries or packages.
4. Add a regression check at build/CI level and verify all relevant backend service images.
5. Run the full CI workflow and record the result.

**Claude handoff point:** Step 1 is the first code-writing task. Notify the owner and prepare the bounded Claude implementation brief before changing the Dockerfile, tests, scripts, or CI workflow.

Keep the Trixie evaluation branch independent while doing this work on `feature/mvp-demo-slice`.

### Step 2: M1 Factory Model vertical slice

Implement a complete, demonstrable first workflow rather than a collection of disconnected endpoints.

**Domain model**
- Factory → Department → Production Line → Station → Machine, with buffers between stations.
- Generic model entities and relationships, not packaging-specific database logic.
- Entity code unique within its factory.
- Machine sequence is an integer ≥ 1 and unique among non-archived machines within the same station. The same sequence is allowed in a different station. Archived machines are excluded from the uniqueness rule; reactivation collisions must be rejected clearly.
- Station parallel policy: support `shared_queue` only in the first release and explain that limitation in the UI.

**Drafts, validation, and immutable publication**
- Drafts may be saved even when the graph contains cycles or self-loops.
- Publishing performs structural validation and explains errors with entity/path context.
- A published version is an immutable snapshot.
- Canonicalize snapshot JSON deterministically and store its SHA-256 digest and snapshot schema version.
- Repeated hashing must remain stable regardless of JSON key ordering.
- Do not silently modify a published version; later edits create a new draft/version.

**First template**
- Add a clearly labelled sample Packaging line with 6–8 sequential stations, several stations containing parallel machines, and buffers between stations.
- The sample is illustrative demo data, not a claim about a real factory.
- Allow the model to be saved, reloaded, and rebuilt in the UI after a page refresh.

**Authorization and audit**
- Use the existing role-permission matrix in `backend/app/services/authorization.py`; do not invent new implicit Admin access.
- Scope every model query and mutation to the authenticated organization and factory.
- Use `require_factory_access` for factory-scoped actions and the exact permission names already defined (for example `edit_model` and `publish_model`).
- Record meaningful model changes and publication events in the audit log.
- Add negative tests for cross-organization/factory IDOR attempts and role denials.

**API, UI, and tests**
- Add a separate migration after `0001_m0a_identity_security.py`; do not rewrite the M0a migration.
- Keep routers, services, domain validation, repositories, and persistence responsibilities separated.
- Add API schemas and factory-model endpoints.
- Provide a usable Arabic/English model view with correct RTL/LTR direction and a readable station/parallel-machine/buffer topology.
- Preserve the current static HTML/CSS/Vanilla JS frontend for this first slice; do not introduce React, n8n, or a new frontend toolchain without an explicit architecture decision.
- Cover domain constraints, permissions, validation, publish immutability, digest stability, API behavior, and PostgreSQL integration.
- Keep business logic and future simulation/KPI engines independent from FastAPI and SQLAlchemy.

### Step 3: M2 ingestion and synthetic data

**Detailed plan:** [`docs/roadmap/M2-IMPLEMENTATION-BREAKDOWN.md`](M2-IMPLEMENTATION-BREAKDOWN.md). **Owner approved (2026-12-22); M2 is In Progress.**

**M2-B1 is implemented and CI-verified** in [Run #293](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51089644463) on `1ae77d1035a611050b99eed9cea0a5e9135bb8b3`: Migration 0010 adds the PostgreSQL `jobs` table; service/Worker implement explicit task allowlisting, claim/lease/heartbeat/Fencing, idempotent enqueue, backoff/orphan recovery, and safe queued cancellation. CI passed 170 Python, 21 PostgreSQL and 15 Node tests; Ruff/PyPA/OSV; PostgreSQL verifies business writes under the current lease; Python verifies SIGTERM/SIGINT shutdown; Compose/HTTPS/offline image install/SBOM/Grype.

**M2-C1 is implemented and CI-verified** in [Run #305](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51099697095) on `47ccaec792281bf9e7ebc82a71b3b1262f578b37`: Migration 0011 adds factory-scoped `products` and `machine_product_parameters`; typed cycle milliseconds; exact Decimal conversion; factory IANA date/time parsing; active-machine/product scope validation; PostgreSQL trigger blocks overlapping half-open periods under concurrent inserts; API supports create/list with `edit_model` authorization and audit events. Run #305 passed 175 Python, 24 PostgreSQL 18 and 15 Node tests; Ruff/PyPA/OSV/FastAPI checks; Compose/HTTPS/isolation/offline image installation and SBOM/Grype.

**M2-C2 preview generator core is implemented and CI-verified** in [Run #307](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51104859544) on `03071cf276d4cb26cc00939731ccf1add4246f86`: `backend/app/domain/synthetic_data.py` creates deterministic in-memory previews for four profiles, uses SHA-256 keyed draws, requires current schema-v2 demo-factory input and same-factory products/parameters, and records generator/version/seed/config/model digests in provenance. Run #307 passed 182 Python, 24 PostgreSQL 18 and 15 Node tests; Ruff/PyPA/OSV/FastAPI checks; Compose/HTTPS/isolation/offline image installation and SBOM/Grype.

**M2-C2 and M2-C3 boundary:** The pure deterministic generator in C2 remains independently testable and does not depend on the simulation engine. M2-C3 now wraps the generator in the synthetic-generation API and `synthetic.generate` Worker handler, persists provenance batches and synthetic measurement rows under the accepted ADR-0006 source-isolation contract, and was fully CI-verified in [Run #368](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51177787598) on `2e1269362191cb6ad7cf6f67badb1d287895dd5f`.

**Run #368 verification:** 187 Python tests, 30 PostgreSQL 18 integration tests, and 15 Node tests passed. Ruff, FastAPI security floor, and all four PyPA/OSV dependency audits passed. Compose Smoke validated build/startup, backend image boundaries, HTTPS/readiness, network isolation, offline image export/reload/install, SPDX/Syft SBOMs, Grype reports, artifact uploads, and cleanup. Artifacts: SBOM `17597227181`; vulnerability reports `17597362116`.

**Remaining M2 gates:** private local file storage and retention/cleanup/backup implementation, coverage schema/services/concurrency tests, and full XLSX ZIP/XML/resource-limit hardening remain unresolved. ADR-0018 coverage semantics and the 12-calendar-month source-file retention period are owner-approved. These gates must be closed before production file ingestion. No CSV/XLSX import routes have been opened.

**Real customer data remains blocked** by the separate M0b gate (key confirmation, tested restore, audit readiness and explicit owner acceptance). Synthetic data remains demo-factory-only and is not a real measurement feed, KPI, calibrated industrial model, or simulation result. M2 does not implement KPIs or simulation; those remain M3/M4.

### Step 4: M3 KPIs and dashboards

- Implement KPI definitions and their versioning.
- Display source, period, completeness, assumptions, and synthetic-data labels.
- Keep actual measurements separate from simulated outputs.
- Respect the product/time/calendar semantics defined in the requirements.

### Step 5: M4 deterministic simulation

- Do not start the simulation engine until the golden cases G1–G7 have automated tests and the simulation semantics are implemented exactly.
- Keep the engine pure and deterministic, outside the web/database layer.
- Clearly disclose the supported topology and limitations; no unsupported branching, merging, rework, or industrial generalization claims.

### Step 6: M5 analysis and reporting

- Add bottleneck analysis, comparisons, reports, and exports only after their underlying model, data, and KPI contracts are stable.
- Preserve assumptions, provenance, and limitations in every report.

## 5. Architecture and scope guardrails

- Backend: Python 3.13, FastAPI, SQLAlchemy, Alembic, Psycopg, PostgreSQL 18.x.
- Deployment: Docker Compose, Nginx, local HTTPS, offline image bundle.
- Frontend currently: static HTML/CSS/Vanilla JS; React/TypeScript/Vite remains a possible future decision, not current implementation.
- Architectural style: Modular Monolith.
- PostgreSQL is the production database. SQLite is for development/testing only.
- Worker has a PostgreSQL queue consumer loop and the explicit `synthetic.generate` handler from M2-C3; no import handler, Redis, or additional service has been added.
- Original import-file lifecycle follows owner-approved ADR-0024: retain through processing and for 12 calendar months after batch terminal state; this value is configurable by an explicit per-installation Host Operator override. No deletion on success/Void; cleanup only after expiration and verified backup. Storage, cleanup and backup verification implementation remain pending.
- No cloud AI dependency, telemetry, or mandatory external service.
- No industrial controller integration or actuation.
- RLS remains deferred under the accepted ADR; do not introduce it casually.
- M0a is not accepted merely because individual CI runs passed.
- Do not hide or ignore vulnerability findings without evidence. Grype remains report-only unless the owner approves a policy change.
- Keep requirements and traceability statuses honest: planned is not implemented; implemented is not verified; CI success does not mean zero vulnerabilities.

## 6. Immediate status and next action

**Current state (verified 2026-12-24):** M1 remains accepted. M2-B1 through M2-C3, M2-D0/D1, Migration 0014 ingestion-batch schema, and the XLSX archive preflight spike are implemented and CI-verified on application-source checkpoint `3ef7196eba668bca8fed32c2855302eda72ddb96`; [Run #513781](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51378150164) passed all four jobs (240 Python, 32 PostgreSQL 18, 15 Node). On 2026-12-24 the owner also verified the local PostgreSQL 18 demo database end-to-end for login, readiness, factory, draft (29 assets / 14 flow links / revision 2), published Version 1, product catalog, and 12 machine-product parameters; see `docs/reviews/MVP-POSTGRES-LOCAL-ACCEPTANCE-2026-12-24.md`. M2-D lifecycle services, validation handler, upload API/parser, coverage, and backup-gated cleanup remain outstanding. M0a acceptance remains pending; real customer data remains blocked by M0b. Native Windows pytest has 14 POSIX/symlink-related failures documented in the local acceptance record, while the Linux CI suite passed. KPI/calendar consumption remains M3 and simulation gating/run-to-model-version references remain M4.

**Run #220 completed successfully on the current checkpoint (`67f171b`):**
- Python Quality/Security: 100 SQLite/application/API tests passed; FastAPI patched-version floor passed; all four PyPA/OSV dependency audits passed with no known dependency vulnerabilities reported; Ruff passed.
- PostgreSQL Integration: 7 tests passed. Alembic applied through Migration 0006, including the entry-marker CHECK constraint; PostgreSQL role separation, concurrency and publication integrity checks passed.
- Compose Smoke: all services built and started; backend image security checks, HTTPS/readiness/first-run setup, offline image export/reload/install, SPDX and Syft SBOM generation/upload, Grype report generation/upload, and cleanup passed.
- Run #220: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50889558596

**Security report qualification:** Grype remains report-only, not a blocking vulnerability threshold. Five image reports were validated: 230 unique vulnerability identifiers (5 critical, 45 high, 93 medium, 18 low, 60 negligible, 9 unknown) across 1,352 package/advisory matches. These are scanner matches for triage, not proof that each finding is exploitable. The SBOM and vulnerability-report artifacts are attached to Run #220. The four Python dependency audits reported no known vulnerabilities.

**M1-B entry/reachability increment (implemented and CI-verified):** ADR-0019 records the owner-approved entry-node contract. Migration 0006 adds `assets.is_line_entry` (default false for existing rows) and a database CHECK restricting it to active stations/buffers. Packaging template `1.1.0` declares `PKG-ST-01` as its entry while leaving `1.0.0` applications and prior snapshots unchanged. Snapshot schema v2 hashes the flag; Capability Profile v2 performs multi-source reachability over each line's active stations/buffers and reports missing entries, unreachable nodes, unsupported endpoints, and cross-line links as warnings. Publication remains non-blocking; runtime refusal stays in M4. Tests cover migration backfill and constraints, compatibility with old draft clients, profile edge cases, a 4,999-node graph, and PostgreSQL migration/template/publication behavior.

**M1-C implementation and evidence:** The board is implemented using the existing static HTML/CSS/Vanilla JS frontend with native SVG and no graph-rendering runtime dependency. It reconstructs the view from persisted model/API data, uses deterministic fallback layout when coordinates are absent, preserves optional display coordinates, keeps material flow LTR within Arabic RTL, and applies the current role contract (Manager/Analyst edit drafts, Viewer reads published versions, Manager publishes). Draft saves use ETag/If-Match to surface concurrent edits. The board supports line/node inspection, station-machine details, property editing, entry markers, flow-link management, node repositioning and a scrollable viewport for larger models, with translated loading/empty/error/saved/stale/read-only/capability states and responsive CSS.

**Run #224 completed successfully:**

**Run #225 completed successfully:**

**Run #226 completed successfully:**

**Next work:** preserve the verified MVP demo slice and complete the university delivery package: demo rehearsal using `docs/runbooks/mvp-demo.md`, final user-facing setup instructions, and academic report/presentation material. Keep the remaining M2-D ingestion services, upload API/parser, coverage, and backup-gated cleanup as explicitly tracked follow-on work. Keep import routes closed until those gates and M0b are accepted. Do not add KPI or simulation behavior to M2.

When resuming,

## 7. Step 1 non-code inspection record (2026-12-20)

Inspected the Bookworm-based MVP branch at the baseline before any code changes.

- `deploy/backend.Dockerfile` uses `python:3.13.18-slim-bookworm`, installs/upgrades the OS package set, creates the dedicated `idtp` user (UID/GID 10001), and switches to that non-root user. It does not explicitly invoke `mount`.
- `compose.yaml` applies `no-new-privileges:true` to `migrate`, `api`, and `worker`; `migrate`, `api`, and `worker` are configured read-only. The app services use the same backend Dockerfile.
- Inspected all 21 Python/shell files under `backend/app/` and `scripts/`: no references to `mount`, `subprocess`, `os.system`, `Popen`, or `shutil.which` were found.
- Existing `backend/tests/test_deployment_contract.py` verifies non-root backend execution and read-only Compose constraints, but it does not verify the setuid bit on `/usr/bin/mount`.
- The current CI Compose smoke job builds and starts the backend images but does not explicitly assert that `mount` is absent or non-setuid.

**Evidence limitation:** The setuid observation came from the Trixie evaluation diagnostics. The exact presence and mode of `/usr/bin/mount` in the Bookworm image used by `feature/mvp-demo-slice` remain unverified. Do not assume the Trixie observation proves the Bookworm image has the same file mode.

**Decision for implementation:** The next code task is narrowly scoped: add a safe conditional removal of only the `mount` setuid bit if the binary exists, fail the build if the bit remains, and add runtime/deployment-contract regression checks for the backend images. Do not remove unrelated setuid bits, packages, or capabilities without a separate analysis.

**Claude handoff status:** Completed for this task. Claude returned a proposed patch and review report; ChatGPT reviewed and applied the accepted changes in commit `9154502a5cddf84eb42cfb51735adfebd3e30c44`. The three code files changed are `deploy/backend.Dockerfile`, `backend/tests/test_deployment_contract.py`, and `.github/workflows/ci.yml`. No M1 implementation was started.


## 8. Backend mount SUID hardening implementation (2026-12-20)

- Claude supplied a proposed patch and review bundle; it did not have repository, Docker, or GitHub access. Its sandbox checks were simulations only, not real image builds or CI.
- ChatGPT reviewed the proposal against the current GitHub branch, confirmed that the three source-file blob SHAs in the handoff still matched, and independently confirmed that `api`, `worker`, and `migrate` all build from `deploy/backend.Dockerfile` and retain their non-root, read-only, `no-new-privileges` contracts.
- Applied commit: `9154502a5cddf84eb42cfb51735adfebd3e30c44` (`fix(security): remove mount setuid from backend images`).
- Scope is exactly three files: `deploy/backend.Dockerfile`, `backend/tests/test_deployment_contract.py`, and `.github/workflows/ci.yml`.
- Dockerfile conditionally clears only the owner setuid bit on `/usr/bin/mount` when present and fails the build if the bit remains. The regression test verifies the Dockerfile contract. CI inspects the actual built images for API, Worker, and Migration, and fails if `mount` is present with SUID.
- Run #159: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50630102202
  - `python-quality-security`: Success.
  - `postgres-integration`: Success.
  - `compose-smoke`: the backend build/start, the new mount SUID assertion, HTTPS/readiness/first-admin smoke test, and offline image export/reload/install steps all passed.
  - An interim note at the time of the first update said SBOM generation and Grype were still running. This was superseded by the completed result documented in section 9.
- The new image assertion proves the final `api`, `worker`, and `migrate` images have no setuid `/usr/bin/mount`. It does not yet establish from the captured logs whether the Bookworm base image originally contained the file or whether it was already non-setuid. Preserve that distinction unless the completed job logs provide the mode output.
- Trixie evaluation branch remains separate and unchanged. No M1 Factory Model implementation has started.


## 9. Step 1 closed: backend mount SUID hardening fully validated (2026-12-20)

**Final result: SUCCESS.** GitHub Actions Run #159 completed successfully on commit `9154502a5cddf84eb42cfb51735adfebd3e30c44`.

- Run #159: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50630102202
- All three jobs completed with `success`:
  - `python-quality-security`
  - `postgres-integration`
  - `compose-smoke`
- The compose smoke job passed the explicit image-level verification that `/usr/bin/mount` is absent or does not have the setuid bit in each of the built `api`, `worker`, and `migrate` images.
- Compose build/start, HTTPS/readiness/first-admin smoke test, offline image export/reload/install, SPDX and native Syft SBOM generation, and Grype vulnerability scanning all completed successfully.
- This is a successful build, test, and vulnerability-scan workflow. It does **not** mean the images are vulnerability-free; retain the Grype findings and the report-only scanning policy.
- The documentation update that recorded this result also passed GitHub Actions Run #160: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50630320748 (all three jobs successful).

**Step 1 is closed.** Do not repeat the mount SUID change or its completed validation unless a later image/base-image change requires revalidation.

## 10. M1 Factory Model implementation sequence (Direct ChatGPT workflow)

The M1 requirements-to-implementation breakdown is recorded in `docs/roadmap/M1-IMPLEMENTATION-BREAKDOWN.md`. ChatGPT is the default implementation executor; Claude handoffs are historical and optional.

- **M1-A1 is complete:** normalized asset catalogue, tenant/factory-scoped assets, directed material-flow links, dual-path Migration 0002, SQLite constraints, and PostgreSQL role/FK/index tests.
- **M1-A2 is complete at backend code/CI level:** one revisioned draft per factory, Migration 0003, transactional GET/PUT service and router, strong ETag/If-Match concurrency, hierarchy validation, archive/reactivation semantics, audit events, and organization/factory permission isolation.
- **M1-A3 is complete at backend code/CI level:** versioned Packaging sample template, 8 stations, 12 machines, 7 buffers, four explicit `shared_queue` parallel stations, 14 flow links, immutable template-application provenance, factory demo flag, atomic/non-destructive/idempotent application, and CI tests.
- Historical migration `0001_m0a_identity_security.py` remains unchanged. Migrations 0002, 0003, and 0004 support fresh installation and their respective existing-database upgrade paths.
- **M1-B is implemented and CI-verified:** immutable published snapshots, schema-versioned canonical SHA-256, Capability Profile v2, and explicit line-entry/reachability semantics.
- **M1-C is implemented and CI-verified:** bilingual native-SVG factory-model board using the approved static frontend.
- **M1-D is implemented and CI-verified:** revisioned production-line calendars, IANA/DST-safe interval evaluation, explicit offset semantics, and bilingual calendar UI.
- **Next M1 closure gate:** complete the remaining FR-ORG-01 factory language/units requirements. After M1 closure, proceed to M2 ingestion and synthetic data.
- M1 overall remains In Progress. M3 must connect calendar availability to KPI computation; M4 must apply it to simulation windows and runtime capability refusal. The product remains a digital production-line model, not an industrially validated Digital Twin.
## 11. Historical record: first M1-A1 Claude proposal review (2026-12-20, superseded)

- The owner supplied a ZIP containing `M1-A1-REPORT.md` and `M1-A1-core-schema.patch`. The patch proposes exactly the five files allowed by the M1-A1 handoff; historical migration `0001` is untouched.
- The report transparently says it did not modify the repository or run the actual project's CI. It describes isolated patch application and SQLite/PostgreSQL 16 tests only. These are preliminary evidence, not acceptance for the repository's PostgreSQL 18 CI environment.
- Initial review confirms the normalized `asset_types`, `assets`, and `flow_links` design, tenant/factory composite foreign keys, archived-machine partial unique index, catalogue privilege boundary, and dual migration-path strategy are directionally sound.
- **Revision required before application:** SQLite uses dynamic typing, so an `INTEGER` affinity column with only a `>= 1` check still accepts fractional values (e.g. `sequence=1.5`). Add a portable integral-value check for both `sequence` and `buffer_capacity`, with SQLite regression tests.
- **Revision required before application:** migration `_verify_existing_table` currently checks column names and constraint names only. It does not verify column types/nullability, constraint definitions/column mappings, or whether an existing same-name index has the correct columns/uniqueness/predicate. Strengthen this to fail closed on semantic drift and add tests for same-name-but-wrong definitions.
- **Open design point for owner review before M1-A2:** seeded `attribute_schema` is currently closed (`additionalProperties: false`) and empty for every global asset kind. Confirm how packaging-template-specific extension schemas will be represented without making the global catalogue customer-writable.
- **Deferred M1-A2 contract:** parent/child asset kind compatibility is not enforced by the A1 database schema. The service/domain layer must validate department → production line → station → machine and the chosen buffer placement/flow relationships before saving or publishing as appropriate. The machine sequence index currently groups by `parent_id`, so this service validation is essential.
- At the time of this historical review, no part of Claude's proposal had been applied. This status was superseded on 2026-12-21 when M1-A1 was implemented directly on GitHub; it is not the current project state.


## 12. M1-A1 implemented and verified (2026-12-21)

- ChatGPT implemented M1-A1 directly on `feature/mvp-demo-slice`; no external code executor was required.
- ORM concepts: `AssetType`, `Asset`, and `FlowLink`.
- Migration `0002_m1_factory_model_core.py` preserves historical `0001` and supports fresh installations as well as existing installations at revision 0001.
- Constraints include organization/factory composite FKs, factory-scoped code uniqueness including archived assets, active-machine station-scoped partial uniqueness, integer-only machine sequence and buffer capacity including SQLite decimal rejection, typed buffer capacity, kind/status checks, and directed flow links that allow draft cycles/self-loops.
- PostgreSQL privilege boundary: `asset_types` is SELECT-only for `app_runtime`; tenant-owned asset/flow tables retain runtime DML and backup read access.
- Added SQLite schema and migration tests, schema-drift rejection tests, PostgreSQL privilege/FK/index assertions, and CI coverage.
- Final implementation checkpoint: `e0496b5ec4232b88427f9948a2b7ca1124e501da`.
- Run #174 passed all three jobs: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50837276118.
- Grype completed and uploaded vulnerability reports; a successful scan is not a zero-vulnerabilities assertion.
- Open design items: global asset-type seed schemas are closed and empty; template-specific extension schemas need a separate design. Parent/child kind compatibility is enforced in the next domain increment, not by the A1 FK schema.
- M1-A1 is complete at code/CI level. M0a owner acceptance remains pending; M1 remains In Progress.


## 13. M1-A2 implementation and hardening review (2026-12-21)

- Added `FactoryModelDraft` and Migration `0003_m1_factory_model_drafts`. New factories receive revision-0 draft state within the factory-creation transaction; existing factories are seeded during migration.
- Added `backend/app/services/factory_model.py` and separate authenticated GET/PUT routes in `backend/app/api/factory_models.py`. The API uses existing `edit_model` permission checks, requires explicit factory membership (including for Admin), returns strong ETags, and requires `If-Match` for replacement.
- Draft replacement is atomic. Parent-kind validation and parent-tree cycle rejection are separate from material-flow topology; material-flow cycles/self-loops are allowed. Omitted assets are archived, not deleted. Machine sequences are never auto-renumbered; conflicting reactivation is rejected.
- Added tests for cross-factory ID reuse, non-conflicting and conflicting machine reactivation, archive audit events, ETag conflicts, permissions/IDOR, transaction rollback, and PostgreSQL CAS behavior.
- Migration verification was hardened to compare PostgreSQL CHECK and partial-index predicates against PostgreSQL's own canonical parse/deparse output using short-lived probe objects in the migration transaction. It also checks columns, types, nullability, unique/FK/check definitions, referential actions, index definitions, and seeded catalogue schema drift.
- Draft GET takes a shared lock on the factory draft revision row while reading its assets and links, avoiding a mixed revision/graph response under PostgreSQL READ COMMITTED.
- Run #197 completed successfully on commit `4601ecf7a1cc3d70cbdf8b8c95f10990c7cf6bd0`: 72 SQLite/application tests; 4 PostgreSQL integration tests; all dependency audits and Ruff; Compose smoke, offline bundle, SBOM, and Grype.
- Run #198 on commit `63541d964e1321f309f51b246af1b461d427c899`: Python job passed 74 SQLite/application tests, all four dependency audits, and Ruff; PostgreSQL job passed 4 integration tests. Compose offline bundle and SBOM stages passed; final Grype/report-upload result must be checked before marking Run #198 fully successful.
- Run #197: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50852087767
- Run #198: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50852512973

## 14. Historical checkpoint (superseded by section 17)

- Working branch: `feature/mvp-demo-slice`.
- Historical verified implementation commit at that time: `eddbc4db2d497891585694496361305b3cca1359`.
- M0a backend hardening: complete and CI-validated; owner acceptance remains pending.
- M1-A1/A2/A3 backend increments: implemented and validated. Run #209 completed successfully on all three CI jobs: 84 SQLite/application tests, 6 PostgreSQL tests, dependency audits, Ruff, Compose smoke, offline bundle, SBOM, Grype report upload, and cleanup.
- M1-B published snapshots, M1-C board, and M1-D calendar remain outstanding. M1 overall is not complete.
- **Historical next action:** begin M1-B design/implementation, preserving all A1/A2/A3 work and their tests. This was completed and is superseded by section 17.
## 15. Run #204: strict database type verification and full CI success (2026-12-21)

- The schema verifier now compares the dialect-compiled physical SQL type rather than SQLAlchemy's generic affinity, so `JSON` vs `JSONB` and `INTEGER` vs `BIGINT` are not silently treated as equal.
- PostgreSQL's documented `FLOAT`/ `DOUBLE PRECISION` equivalence is handled narrowly. PostgreSQL `REAL` remains a different type and is rejected.
- Added a regression test for JSON/JSONB, INTEGER/BIGINT, FLOAT/DOUBLE PRECISION, and FLOAT/REAL.
- Run #204 passed all three jobs on commit `c97107f50b3489670a7f9dee60e41a16bc67b0f7`.
- Python quality/security: 75 tests passed; FastAPI security floor passed; all four runtime/development PyPI/OSV audits reported no known dependency vulnerabilities; Ruff reported all checks passed.
- PostgreSQL integration: all 4 tests passed; Alembic applied revisions 0001, 0002, and 0003 against PostgreSQL 18.7.
- Compose smoke: HTTPS/readiness/first-run setup passed; offline image bundle exported, reloaded, and installed; SPDX and native Syft SBOMs generated and uploaded; Grype scanned deployment SBOMs and uploaded reports; cleanup passed.
- Run #204: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50855774817
## 16. M1-A3 Packaging template and demo provenance implemented (2026-12-21)

- Applied Commit `40e0547fb690c788396ab359baced4a3e07b8b99` with the versioned template definition, transactional service, protected API route, model changes, and Migration 0004; followed by tests and corrections through Commit `eddbc4db2d497891585694496361305b3cca1359`.
- `Factory.is_demo` is a non-null Boolean defaulting to false. Existing factories receive false on migration; template application sets it true. A SQLite/PostgreSQL database trigger prevents a true demo marker from being cleared.
- Template application marker records organization, factory, template key/version, applied revision, actor, and creation time. A unique constraint prevents duplicate application markers for the same factory/version. `app_runtime` has SELECT/INSERT only; update/delete/truncate are revoked and database triggers make the marker append-only.
- `packaging.line.standard@1.0.0` contains 8 sequential stations, 12 machines, 7 buffers, 14 directed material-flow links, and 4 stations with explicit `shared_queue`. All 29 assets are sample-only; the API exposes bilingual label/notice fields and `is_sample_data=true`.
- The service serializes on the existing draft row. It applies only to an empty draft; retries of the same template version return the current graph without overwriting edits; an unrelated non-empty draft conflicts; template assets, links, marker, demo flag, revision, and audit event commit or roll back together.
- Migration 0004 supports fresh-install and existing-at-0003 paths and now verifies the non-empty template key/version and positive revision CHECK constraints, matching ORM metadata.
- Tests cover sample graph shape, idempotent replay after user edits, conflict on a non-empty draft, complete rollback on injected failure, role/factory scope, SQLite fresh/upgrade migration, append-only provenance, demo monotonicity, PostgreSQL grants, concurrent duplicate application, and rejection of empty template identities.
- Run #209 completed all jobs successfully on `eddbc4db2d497891585694496361305b3cca1359`: 84 SQLite/application tests and 6 PostgreSQL integration tests; four PyPI/OSV audits; Ruff; Compose/HTTPS/offline installation; SPDX/Syft SBOM; Grype scan/report upload; cleanup.
- Run #209: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50861094390
- **Remaining A3 limitation:** the template is exposed through a backend API; no graphical board or screen-level persistent demo badge exists yet. M2 must also prevent mixing real historical data with a demo factory. These are explicitly not claimed complete.


## 17. M1-B explicit entry/reachability contract implemented and fully verified (2026-12-21)

- Current branch: \`feature/mvp-demo-slice\`.
- Verified HEAD: \`67f171be9ab86558a21b1c37abb2acb8efb387ba\`.
- The owner-approved ADR-0019 defines one or more explicit entry nodes per active production line. Only active \`station\` and \`buffer\` assets may be marked as entries.
- Migration 0006 adds \`assets.is_line_entry\`, defaults legacy rows to false, and enforces the allowed kind/status with a database CHECK constraint. Migration 0002 retains its historical schema verification while allowing only the documented forward-compatible addition for pre-created current ORM schemas.
- Draft PUT remains compatible with older clients: omitting the new field preserves the stored entry marker; explicit false clears it.
- Packaging template \`1.1.0\` designates \`PKG-ST-01\` as its entry. Template \`1.0.0\` applications and already-published Snapshot v1 records are not rewritten.
- Snapshot schema v2 includes the entry marker in canonical SHA-256 content. Capability Profile v2 performs multi-source reachability over active stations and buffers within each line; it warns on missing entry nodes, unreachable nodes, unsupported endpoints, cross-line links, cycles, self-loops, and unsupported parallel policy. Publication remains non-blocking; the runtime rejection gate remains in M4.
- Validation: Run #220 passed all three jobs. Python Quality/Security: 100 tests passed, all four dependency audits passed, Ruff passed. PostgreSQL Integration: 7 tests passed, including Migration 0006 and database constraints. Compose Smoke: HTTPS/readiness, offline image installation, SBOM generation, five Grype reports, artifact uploads and cleanup passed.
- Run #220: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50889558596
- Grype report-only summary: 230 unique vulnerability identifiers across five images; 5 critical, 45 high, 93 medium, 18 low, 60 negligible, and 9 unknown; 1,352 package/advisory matches. Reports require triage and do not establish exploitability.
- Artifacts: SBOM \`m0a-container-sboms-67f171be9ab86558a21b1c37abb2acb8efb387ba\` (ID \`17477080993\`); vulnerability reports \`m0a-container-vulnerability-reports-67f171be9ab86558a21b1c37abb2acb8efb387ba\` (ID \`17475468342\`).
- Remaining M1 work: M1-D factory calendar with IANA/DST semantics. M1 as a whole remains In Progress. M0a owner acceptance also remains pending.

## 18. M1-C bilingual factory-model board delivered and CI-verified (2026-12-21)

- Verified code commit: `42fce6050f23559c3ee4bf6b7d76d9fe0a817b8a`; the current branch head is docs-only commit `7d5b5642485af29d3fcd7ab79f8ac7153343b94f`.
- ADR-0020 records the decision to use the existing HTML/CSS/Vanilla JavaScript stack with native SVG. No React, Vite, graph-rendering package, CDN, or runtime frontend dependency was introduced. Node.js 24.16.0 is used only in CI.
- The board reconstructs its view from the saved factory model/API, displays active stations and buffers plus their machine relationships and directed material-flow links, uses deterministic fallback positions when layout coordinates are absent, and persists optional layout coordinates through the existing draft API. Layout coordinates remain presentation data and are excluded from Snapshot hashing.
- The material-flow canvas remains LTR within the bilingual RTL/LTR shell. Factory Manager and Process Engineer / Analyst can edit drafts; Viewer can read published versions; only Factory Manager can publish. ETag/If-Match protects concurrent draft updates. The UI includes line selection, node inspection/editing, entry markers, flow-link management, drag/keyboard repositioning, translated states, and responsive CSS with a scrollable board viewport.
- Fallback placement groups crowded layers into bounded rows/columns, preserving deterministic ordering and avoiding overlap between multiple entry nodes and the next downstream layer.
- Run #224: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50895343713. Initial board CI passed.
- Run #225: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50896375925. Shell localization refinement passed.
- Run #226: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50896884359. Final code checkpoint passed all four jobs:
  - Web Quality: 12 Node tests passed (7 layout/model-board tests and 5 HTML/DOM/i18n/MIME contract tests); browser ES-module syntax checks passed.
  - Python Quality/Security: 100 SQLite/application/API tests passed; FastAPI security floor, all four PyPA/OSV dependency audits, and Ruff passed.
  - PostgreSQL Integration: 7 tests passed, including Migration 0006, role separation, concurrency, and publication integrity.
  - Compose Smoke: all services built; container hardening and isolation checks, HTTPS/readiness/first-run setup, `.mjs` JavaScript MIME over HTTPS, offline image export/reload/install, SBOM generation/upload, Grype scanning/report upload, and cleanup passed.
- Grype is report-only. Five deployment-image reports contain 230 unique vulnerability IDs (5 critical, 45 high, 93 medium, 18 low, 60 negligible, 9 unknown) and 1,352 package/advisory matches. These are findings for triage, not proof of exploitability. The Python dependency audits reported no known vulnerabilities.
- Artifacts for Run #226: SBOM `m0a-container-sboms-42fce6050f23559c3ee4bf6b7d76d9fe0a817b8a` (ID `17479373894`); vulnerability reports `m0a-container-vulnerability-reports-42fce6050f23559c3ee4bf6b7d76d9fe0a817b8a` (ID `17479802874`).
- Verification boundary: automated checks cover the layout algorithm, DOM/translation contracts, responsive CSS declarations, ES-module serving, and deployment smoke tests. They do not claim a full visual browser/device matrix or a real-factory validation.
- Remaining M1 work: M1-D factory calendar with IANA timezone and DST semantics. M1 remains In Progress; runtime capability refusal stays in M4, and M0a owner acceptance remains pending.


## 19. M1-D production-line calendar implemented and CI-verified (2026-12-22)

- Verified code/test commit: `e810469f860f6f6a4ddaf4a7fa57970c5f428b4f`.
- Run #272 completed successfully on all four jobs: [GitHub Actions Run #272](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50907481917).
- **Python Quality/Security:** 131 tests passed; Ruff passed; FastAPI patched-version floor passed; all four PyPA/OSV runtime/development audits reported no known dependency vulnerabilities.
- **PostgreSQL Integration:** 8 tests passed. Alembic applied through Migration 0007; role separation, tenant/factory-scoped calendar foreign keys, revision and row persistence, and read/write permission boundaries passed.
- **Web Quality:** JavaScript ES-module syntax checks passed and all 13 Node tests passed, including bilingual UI contract checks for the calendar editor.
- **Compose Smoke:** services built and started; image security/isolation, HTTPS/readiness/first-run setup, `.mjs` MIME, offline image bundle, SPDX/Syft SBOMs, five Grype reports, artifact uploads, and cleanup all passed.
- Migration 0007 creates `production_line_calendars` and `production_line_calendar_rows`, one revisioned calendar per production line, scoped to the owning organization and factory. It preserves historical migrations and handles both metadata-precreated fresh installs and upgrades where the tables are absent.
- API: authenticated GET/PUT calendar endpoints plus a server-side period evaluation endpoint. PUT uses a strong ETag/If-Match precondition, transactional revision compare-and-swap, and audited updates. Factory Manager and Process Engineer / Analyst can edit; Viewer can read; Admin has no implicit factory access.
- The domain evaluator expands weekly shifts, applies dated `non_working`/`extra_working` exceptions, unions planned stops, and evaluates `T_sched` and `T_plan` as UTC half-open intervals. It covers overnight work, overlapping stops, DST gaps/overlaps, explicit offset validation, and affected/unaffected evaluation periods without silent timezone guessing.
- The bilingual UI edits weekly shifts, dated exceptions, planned stops, validity ranges, notes/reasons, and optional UTC offsets. It evaluates a selected period through the server and protects unsaved calendar edits and concurrent writes.
- Thirty-one calendar-focused Python tests cover interval arithmetic, DST resolution, explicit-offset semantics, conflict rules, precision, permissions, API preconditions, and persistence. The full Python suite count is 131; the PostgreSQL integration count is 8.
- Run #272's Grype scans are report-only. Successful scanning and dependency audits do not establish that all container vulnerabilities are absent.
- **Verification boundary:** M1-D's calendar module is complete at its own domain/API/UI/DB boundary. M3 still must use calendar availability in KPI computation; M4 still must gate simulation periods that intersect unresolved boundaries. Full M1 is not yet closed because FR-ORG-01 language/units remain outstanding.


## 20. FR-ORG-01 factory language and unit profile implemented and CI-verified (2026-12-22)

- Verified code/test commit: `bb1c063cf3c355ed12ebaea358d119ac75ab7116`.
- GitHub Actions Run #275 completed successfully on all four jobs: [Run #275](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51050689075).
- Python Quality/Security: 137 tests passed; Ruff passed; FastAPI patched-version floor passed; all four PyPA/OSV runtime/development audits completed without known dependency vulnerabilities.
- PostgreSQL Integration: 9 tests passed, including Migration 0008, persisted factory CHECK constraints, and rejection of unsupported locale/unit values.
- Web Quality: 14 Node tests passed, including Arabic/English dictionary completeness for the new factory settings fields; ES-module syntax passed.
- Compose Smoke: HTTPS/readiness, browser MIME, offline image install, SPDX/Syft SBOM creation/upload, five Grype reports, report upload, and cleanup all passed.
- Migration 0008 adds `factories.language` (`ar`/`en`) and `factories.unit_system` (`metric`/`imperial`), with CHECK constraints. Existing factories receive compatibility values `ar` and `metric`; new API-created factories must provide both explicitly.
- Organization Admin can list factory metadata and change only language/unit display profiles, with each query constrained to the Admin's `organization_id`. Factory members can read these values through their membership; they cannot use organization settings endpoints. Admin still receives no implicit access to model or calendar data.
- Actual changes are audited; no-op updates do not create redundant events. Tests verify that timezone and `is_demo` are unchanged by profile updates.
- Factory defaults are separate from the user's active Arabic/English UI switch. The profile is metadata only: it does not convert stored quantities. Quantity-specific conversion is a future M2/M3 consumer responsibility.
- ADR-0022 records the implementation detail as Proposed pending explicit owner confirmation. Currency remains deferred until a monetary KPI/report consumes it.
- Grype is report-only: five image reports validated 229 unique vulnerability identifiers (5 critical, 44 high, 102 medium, 18 low, 60 negligible; 1,351 package/advisory matches). These are scanner findings for triage, not proof of exploitability; no severity gate or ignore rule was added.
- At the time of this FR-ORG-01 increment, FR-ORG-01, FR-MOD-03, and FR-MOD-06 were implemented and CI-verified through Run #283. M1 was later explicitly accepted by the owner on 2026-12-22; see the M1 acceptance record and the later Run #285 checkpoint. The future simulation-run-to-model-version reference belongs to M4; KPI/calendar and simulation consumers remain downstream.
