# M1 Implementation Breakdown and Engineering Gates

**Project:** Industrial Digital Twin Platform  
**Updated:** 2026-12-22  
**Status:** M1 Accepted by the Project Owner on 2026-12-22. Acceptance record: `docs/reviews/M1-owner-acceptance-2026-12-22.md`. Evidence remains the latest Run #285 plus the feature-specific checkpoints listed below. M2 is unblocked for planning but has not started. The future simulation-run-to-model-version association remains an M4 responsibility; KPI/calendar consumers remain M3/M4.
**Working branch:** `feature/mvp-demo-slice`; latest verified code/test checkpoint is `3fda667a8ea8052431bc1c43e9cb918f5b0de6e1`.
**Continuity parent:** `a35d468212341e61cbc17eb3464a36d337dd6a8a`

This document translates the existing requirements and architecture into reviewable M1 implementation increments. It does not replace the approved requirements, permission matrix, ADRs, or simulation semantics. An implementation is not considered complete until its acceptance tests and CI checks pass.

---

## 1. M1 boundary

The architecture defines M1 as: organization/factory foundations, factory model and versions, diagram board, Packaging template, and calendar.

M1 requirements:
- `FR-ORG-01`: explicit valid IANA timezone per factory, plus factory language/units/demo identity.
- `FR-MOD-01` through `FR-MOD-04`: typed factory hierarchy, material-flow graph, typed properties, and Packaging template.
- `FR-MOD-06`: immutable published snapshots, canonical SHA-256 digest, schema version, and snapshot history.
- `FR-MOD-07`: structural validation and Capability Profile warnings/violations at the correct lifecycle stage.
- `FR-MOD-08`: 2D board whose source of truth is persisted model data; presentation coordinates are optional and excluded from computational snapshot hashing.
- `FR-MOD-09`: explicit `shared_queue` policy only; unsupported or missing policy makes downstream KPI/simulation capability unavailable with a clear reason.
- `FR-CAL-01`: one production-line calendar with weekly shifts, exceptions, planned stops, IANA timezone conversion, and explicit DST ambiguity behavior.
- `FR-I18N-01`: Arabic/English acceptance paths and correct RTL/LTR behavior.

`FR-MOD-05` (products and machine/product cycle-time parameters) is mapped by traceability to M2/M3, not part of the first M1 model-builder increment. Do not silently pull it into M1.

M1 is still a Digital Model. It must not be marketed in the UI as a validated industrial Digital Twin or be connected to controller actuation.

---

## 2. Existing repository facts

At the current implementation checkpoint:
- Backend is FastAPI + SQLAlchemy + Alembic + Psycopg; PostgreSQL is production, SQLite is development/test.
- Domain ORM now includes `AssetType`, `Asset`, `FlowLink`, and `FactoryModelDraft`; Alembic revisions 0002 and 0003 support the fresh-install and upgrade paths.
- Separate factory-model GET/PUT API and transactional domain service exist. The bilingual M1-C board is implemented in the existing static HTML/CSS/Vanilla JS frontend using native SVG; no frontend framework or runtime graph package was added.
- `ROLE_PERMISSIONS` already defines `edit_model` and `publish_model`. Do not invent Admin's implicit factory access.
- `require_factory_access(db, context, factory_id, action)` filters factory by authenticated organization, active status, and explicit factory membership; denial is audited and concealed as not-found.
- The current UI is static HTML/CSS/Vanilla JS with Arabic/English language toggle and an SVG factory-model board. The board keeps material-flow direction left-to-right while the surrounding shell supports RTL/LTR.
- Keep the current static frontend for this MVP increment. Do not add React, Vite, n8n, or dependencies unless the owner explicitly changes the architecture decision.
- M0a image hardening was completed and validated by Run #159. Run #160 verified the preceding documentation checkpoint. The Trixie evaluation branch remains independent.

---

## 3. M1 implementation increments

### M1-A: Draft factory-model domain, persistence, and API

Deliver a working backend draft-model workflow.

**Domain and persistence**
- Use the architecture's generic concepts: `asset_type`, `asset`, and `flow_link`, or document a functionally equivalent normalized design before implementation.
- Represent the hierarchy: Factory → Department → Production Line → Station → Machine, with Buffers between stations.
- Keep the hierarchy relationship distinct from the directed material-flow graph. The material graph may have cycles and self-loops while it is a draft.
- Every model asset carries `organization_id` and `factory_id`; use composite foreign keys so parent, source, and target references cannot cross either boundary.
- Entity `code` is unique within a factory, including archived entities unless the owner explicitly changes the written requirement.
- Machine `sequence` is an integer ≥ 1 and unique only among non-archived machines in the same station. The same value is allowed in another station. Archived machines are excluded. Reactivation collisions must be rejected, with no automatic renumbering.
- Keep engine-relevant fields typed in SQL columns; use JSON/JSONB only for schema-validated extensions.
- Station parallel policy must be represented explicitly. `shared_queue` is the only supported policy in the first release; missing/other values must not be silently treated as supported.
- Buffer capacity and node kinds must be validated against the relevant asset type/schema.
- Layout coordinates are optional presentation fields only. They must not alter material-flow semantics or snapshot digest.

**Draft lifecycle**
- Saving a draft accepts arbitrary directed material-flow topology, including cycles and self-loops.
- Structural data validity (IDs, references, entity-kind relationships, required typed fields, uniqueness) is checked; do not reject a draft merely because the graph is cyclic.
- Draft changes are transactionally consistent. No partial graph save.
- Draft can be read after a fresh HTTP request/page reload and reconstructed from stored data.

**API and security**
- Use a separate factory-model router and service/domain module; do not append a large feature directly to the existing identity router.
- Scope every query/mutation by authenticated `organization_id` and requested `factory_id`.
- Use existing permission vocabulary and matrix:
  - draft read/write: `edit_model` for Factory Manager and Process Engineer / Analyst;
  - published-model read (once M1-B exists): `view_analytics` for Manager, Analyst, and Viewer;
  - publish: `publish_model` for Factory Manager only.
- Admin has no implicit factory data access. Admin must hold an explicit factory membership for factory-scoped access.
- Use `record_event` for lifecycle events defined by the audit contract. Do not write a noisy audit event for every draft keystroke/save; the security document says publication and archive events are recorded.
- Add negative tests for cross-organization/factory IDs, missing membership, and every relevant role denial.

**Packaging template**
- Supply a clearly-labelled sample Packaging line containing 6–8 sequential stations, several parallel-machine stations, and buffers between stations.
- It is illustrative demo data only; do not claim it represents a real or industrially validated factory.
- Template creation must be safe against accidental duplicate application or destructive overwrite. Define the conflict behavior explicitly.
- Some parallel stations should have `shared_queue` declared. The UI must show that policy.

**M1-A tests**
- Unique asset code within a factory, same code in another factory/organization as allowed by the contract.
- Machine sequence missing, zero/negative, duplicate within same active station, same sequence in another station, archive exclusion, conflicting reactivation, non-conflicting reactivation.
- Valid and invalid hierarchy parent-kind relationships.
- Flow link reference integrity and same-tenant/factory scope.
- Draft cycle and self-loop save succeeds.
- Atomicity/rollback on invalid batch.
- Packaging template station count, parallel stations, buffer placement, and idempotency/conflict behavior.
- PostgreSQL migration/constraint behavior in addition to SQLite tests.
- Role and IDOR checks.

M1-A does not yet include snapshots/publish, calendar, or frontend canvas. Those remain explicit M1 work, not silently completed by a backend draft API.

### M1-A1: Core ORM schema and migration foundation (Completed)

Keep the first coding increment deliberately narrow:
- Extend the ORM with `asset_type`, `asset`, and `flow_link` core tables (or an equivalent normalized schema that is justified against the architecture).
- Add one forward Alembic migration after M0a. Keep historical `0001` unchanged.
- Add SQLite schema/constraint tests and PostgreSQL privilege/FK/partial-index integration tests.
- Ensure the migration handles both a clean install where the current 0001 `Base.metadata.create_all()` may already have created M1 metadata tables, and an existing database already at the old 0001 revision where M1 tables are absent.
- Scope only schema, migration, and tests. No API endpoints, templates, frontend, publish snapshots, or calendar in this subtask.
- Review the schema before progressing to M1-A2 (domain services and draft API).

**Recommended schema constraints for M1-A1:**
- A global, system-owned asset-type catalog may omit `organization_id`; it is reference metadata, not customer data. Runtime may read it but must not mutate it.
- All actual model assets and flow links are tenant-owned and carry `organization_id` and `factory_id`.
- Asset parent, source-asset, and target-asset composite foreign keys must bind to the same organization and factory.
- Asset code uniqueness is per factory and applies to archived assets too.
- Store machine `sequence` in a typed integer column; constrain machine sequence to ≥ 1 and use a partial unique index for active (non-archived) machines within the same parent station. Do not impose factory-wide sequence uniqueness.
- Store station `parallel_policy` as an explicit nullable string; do not silently coerce missing/unknown policy to `shared_queue`. The first-release supported value is `shared_queue`.
- Store buffer capacity in a typed numeric/integer column with positive-value validation when present; extension properties remain JSON/JSONB and are schema-validated in the next service layer.
- Store optional layout coordinates separately from material flow.
- Flow-link kind in this first release is `material_flow`. No database constraint or validator may reject cycles or self-loops in a draft.
- Do not add `model_version` in M1-A1; it is handled in M1-B with its own immutability and runtime privilege controls.

**M1-A1 acceptance:** clean and upgrade migration paths pass, schema constraints are tested on SQLite and PostgreSQL, role grants are verified, and all existing M0a tests still pass.

### M1-A3: Packaging sample template (Implemented and CI-verified)

- Deliver a clearly labelled, illustrative Packaging line containing 6–8 sequential stations, several stations with parallel machines, and buffers between stations.
- Keep hierarchy separate from directed material flow. A buffer belongs to the production line and is connected into the process through material-flow links.
- Declare `shared_queue` explicitly for parallel-machine stations. Do not silently treat an unset or unsupported policy as supported.
- Mark all generated data as sample/demo; do not imply that it represents a real customer factory or an industrially validated process.
- Define safe repeat-application behavior. Recommended contract: applying the same template version again is idempotent; applying it to a non-empty unrelated draft returns a conflict and never implicitly overwrites or archives user-created data.
- Persist a stable template identifier/version or equivalent application marker so idempotency can be verified after reload. Do not rely only on display names.
- Apply the template assets and links atomically. A failed application must not alter the draft or increment its revision.
- Test station count and ordering, parallel-machine groups, buffers and flow placement, explicit policy, repeat idempotency, non-empty-draft conflict, rollback, SQLite and PostgreSQL.

**A3 acceptance:** the sample is reproducible, clearly labelled, non-destructive, and passes the full M0a/A1/A2 suite.

### M1-B: Structural validation, Capability Profile, and immutable published versions

- Structural validation validates safe references, type schemas, relationships, and required values.
- Capability Profile validation is separate from structural validity. Unsupported topology such as cycles, self-loops, unreachable nodes, and unsupported parallel policy is reported as a warning at publication where required; it must not be silently fixed.
- A published version is an immutable JSON snapshot; edits continue in the draft and later publishing creates a new version.
- Implement the canonical JSON representation exactly as ADR-0003 defines: UTF-8, sorted object keys, no unnecessary whitespace, stable integer representation, fixed decimal string rules, and deterministic array ordering.
- Store SHA-256 and mandatory `snapshot_schema_version`.
- Test known canonical byte strings and known digest values, reordered object keys, repeated publication of equivalent state, and coordinate changes not affecting computational digest.
- Published snapshots cannot be changed or deleted at application or database level.
- PostgreSQL: default privileges grant runtime broad DML, so explicitly revoke UPDATE/DELETE/TRUNCATE from `app_runtime` on the version table; retain SELECT/INSERT; add a trigger to reject UPDATE/DELETE. Add privilege/trigger assertions to PostgreSQL integration tests.
- SQLite: create equivalent immutability triggers for tests.
- Every audit event for publication includes factory, version reference, digest, actor, and outcome without secrets.
- Do not mark ADR-0003 Accepted unless the owner explicitly accepts it. The ADR currently remains Proposed in the decision index.

### M1-C: Bilingual 2D model board

- Use the existing static HTML/CSS/Vanilla JS architecture for this first deliverable.
- Model data is the source of truth; SVG/canvas is a view, not a second database.
- Display material flow as a left-to-right topology even when surrounding UI is RTL.
- Support view/edit according to role. Viewer may view published state only; Manager/Analyst edit drafts; only Manager publishes.
- Rebuild board state after reload from API data; a valid graph without coordinates must still render in a deterministic fallback layout.
- Coordinates are persisted presentation fields but excluded from computational snapshot hash.
- Desktop-first and tablet-responsive behavior per DEC-UX-01. Do not rely on color alone; provide accessible labels and statuses.
- Add explicit loading, empty, error, saved, stale/conflict, unsupported-capability, and read-only states.
- All text must have Arabic and English translations; no hardcoded UI copy.

**M1-C implementation and verification (2026-12-21):** Implemented in `web/index.html`, `web/assets/app.css`, `web/assets/app.js`, and `web/assets/model-board.mjs`. The board rebuilds from the backend model, deterministically lays out models without saved coordinates, preserves saved display coordinates, and displays active stations, buffers, machines, entry markers, and material-flow links. Factory Manager and Process Engineer / Analyst edit drafts; Viewer reads published versions; only Factory Manager publishes. Draft saves use ETag/If-Match and expose stale-version conflicts instead of overwriting concurrent edits. Published snapshots remain read-only. Arabic/English strings cover the application shell and board; flow direction remains LTR within the RTL Arabic interface. The UI supports node selection and repositioning, link add/remove, property editing, and a scrollable viewport for larger models, with translated loading/empty/error/saved/stale/read-only/capability states and responsive CSS.

**Automated evidence:** Run #224 (`50895343713`) passed all four jobs on commit `f3e3e397e6e1d1d252e0ef6b61399d0c2e14fd3b`; `web-quality` passed ES-module syntax checks and 12 Node tests (7 layout/model-board and 5 frontend contract tests). Compose verified `.mjs` MIME over HTTPS, offline image installation, SBOM generation/upload, report-only Grype scanning/upload, and cleanup. Run #225 (`50896375925`) passed the shell-i18n refinement. Run #226 (`50896884359`) passed all four CI jobs on code commit `42fce6050f23559c3ee4bf6b7d76d9fe0a817b8a`, including compact multi-entry layout, 100 Python/application tests, 7 PostgreSQL integration tests, four dependency audits, Ruff, SBOM/Grype and cleanup. The automated tests cover layout and UI contracts, not a full visual browser matrix.

### M1-D: Factory calendar

Implement `FR-CAL-01` and the relevant rules in `import-templates.md` §3.4:
- One calendar per production line.
- Weekly shifts, `non_working` and `extra_working` exceptions, and `planned_stop` intervals.
- `T_sched = (weekly pattern ∪ extra_working) − non_working`; `T_plan = T_sched − union(planned_stop)`.
- Explicit overlap/identical exception conflict handling.
- IANA timezone for the factory. Do not accept fixed abbreviations or offsets as the timezone.
- A boundary that is locally ambiguous/nonexistent and is required for a specific evaluated period yields `CALENDAR_DST_UNRESOLVED`; do not silently guess, normalize, or reject the entire calendar row.
- An affected evaluation period is unavailable; unrelated periods/rows must remain usable.
- UTC offset fields are allowed only on the exception/planned-stop records where specified, not weekly shifts.
- Test overnight shifts, DST forward/backward transitions, overlapping intervals, duplicate exceptions, conflict cases, explicit offsets, and affected/unaffected ranges.
- Keep all time values unambiguous; no server-local timezone assumptions.

**Implementation status: Complete at the M1-D calendar module boundary; CI-verified in Run #272.**
- Migration 0007 adds `ProductionLineCalendar` and `ProductionLineCalendarRow` storage, scoped by organization/factory/line composite keys. It is forward-only and preserves historical migrations.
- The API exposes authenticated calendar GET/PUT and period evaluation endpoints. GET uses a shared row lock while reading the aggregate; writes use strong ETags, `If-Match`, conditional revision updates, atomic row replacement, and audit events.
- Permission contract: Factory Manager and Process Engineer / Analyst can edit via `edit_model`; Viewer can read/evaluate via `view_analytics`; organization Admin has no implicit factory access.
- The pure calendar domain expands local IANA schedules into UTC half-open intervals and computes `T_sched` and `T_plan`. It covers overnight windows, weekly validity, extra/non-working exceptions, planned-stop unions, conflict detection, explicit offset semantics, DST gaps/overlaps, and millisecond precision.
- The bilingual HTML/CSS/Vanilla JS editor supports shift, exception, and planned-stop rows; validity ranges; note/reason; explicit offsets; server-side evaluation; reload/save; and stale-write handling. No runtime dependency was added.
- Thirty-one calendar-focused tests; Run #272 totals: 131 Python tests, 8 PostgreSQL integration tests, 13 Node tests, all four CI jobs successful.
- Run #272: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50907481917.
- Downstream limits: M3 must consume calendar availability for KPI periods; M4 must refuse simulation periods affected by unresolved calendar boundaries. This does not mark M1 as a whole complete.

---

## 4. Migration hazard inherited from 0001 (M1-D dual-path handling implemented)

`backend/migrations/versions/0001_m0a_identity_security.py` imports `app.models` and calls `Base.metadata.create_all(bind=bind)`.

When future M1 ORM classes are added to `Base.metadata`, a **fresh** install running 0001 may create M1 tables before the M1 migration executes. A database that already stopped at revision 0001 from the previous code will not rerun 0001 and will need the M1 migration to create those tables.

Therefore a naïve M1 migration with unconditional `op.create_table` can fail on fresh installs as “table already exists”, while skipping DDL entirely can fail on upgrades.

**M1-D result:** Migration 0007 checks whether both calendar tables were pre-created by the fresh-install metadata path. It fails closed on a partial state, verifies the expected columns/nullability/unique constraints when both exist, and creates both tables when upgrading a database at 0006 where they are absent. PostgreSQL Run #272 verified the resulting schema, scoped foreign keys, role grants, and head revision. The migration does not rewrite historical migration 0001.

The implementation supports both paths:
1. fresh empty database upgrading directly to head;
2. existing database already at `0001_m0a_identity` upgrading to head.

Do not silently rewrite the historical 0001 migration. Design a safe, explicit `checkfirst`/inspection strategy or another migration design, document the tradeoff, and test both paths. Ensure M1-only database triggers, partial unique indexes, and grants are applied on either path. Ask for review if the solution requires changing 0001 or changing the accepted migration policy.

---

## 5. Important security and persistence guardrails

- All tenant-owned M1 tables need `organization_id`; foreign keys must prevent cross-tenant references at the database level where possible.
- Factory-level resources must also be tied by composite keys to the same factory and organization.
- Database role separation remains unchanged. Migrations run as `app_migrator` with `SET ROLE app_owner`; API/Worker run as `app_runtime`.
- Do not give Admin implicit factory data access.
- Do not rely only on frontend validation.
- Do not put credentials, tokens, full uploaded data, or secrets in audit metadata.
- No hard delete of entities referenced by published snapshots; archive instead.
- Do not rewrite M0a migrations or change the PostgreSQL role model without a separately reviewed reason.
- No SQLite in production.
- No actual industrial control integration, no cloud dependency, no telemetry, no CDN.
- Grype stays report-only; no ignore rules or vulnerability suppression without evidence.
- Preserve the Trixie evaluation branch independently.

---

## 6. Direct implementation workflow (owner-approved 2026-12-21)

ChatGPT is the default engineering executor. Claude is optional and is used only when the owner explicitly requests it or a specific capability is unavailable. Before every write, verify the live branch HEAD and exact source files; implement one bounded increment; review requirements, security, migrations, and compatibility; commit with a compare-and-swap ref update; then verify GitHub Actions.

Use mature, maintained, compatible open-source libraries already in the pinned stack where they meet the requirement. The project budget is zero: do not add paid hosting, APIs, SaaS, subscriptions, or unnecessary dependencies. Do not chase a new library merely because it is newer; stability, security, compatibility, maintainability, and operational cost take priority.

The owner remains the final decision-maker. Report exact test counts and workflow results. Separate passed, failed, skipped, and still-running checks. A successful vulnerability scan is not a zero-vulnerability assertion.

M1-A1 and M1-A2 were implemented directly through GitHub by ChatGPT. No Claude bundle is required for future implementation increments. Historical Claude handoffs remain archived context only.

---

## 7. Current state (verified 2026-12-22; CI Run #285)

- M0a backend image hardening remains CI-validated by Run #159; final M0a owner acceptance is still pending.
- M1-A1 core schema/Migration 0002 is implemented: generic asset catalogue, tenant/factory-scoped assets, material-flow links, dual fresh/upgrade path, SQLite constraints, PostgreSQL role/FK/index checks.
- M1-A2 draft workflow/Migration 0003 is implemented: per-factory revisioned draft state, authenticated GET/PUT API, ETag/If-Match concurrency, atomic graph replacement, hierarchy validation, archive/reactivation rules, role and IDOR protections.
- M1-A3 Packaging template/Migration 0004 is implemented: 8 stations, 12 machines, 7 buffers, 14 directed links, four explicit `shared_queue` stations, bilingual sample notice, idempotent application marker, empty-draft conflict protection, and immutable demo provenance.
- **M1-B first backend slice is implemented and CI-verified:**
  - Migration 0005 adds `factory_model_versions`, with a version sequence per factory, source draft revision, mandatory `snapshot_schema_version`, canonical snapshot digest, capability report, publisher/time provenance, composite organization-scoped foreign keys, and integrity constraints.
  - The API publishes a version with a strong `If-Match` draft revision and exposes scoped version history and version reads.
  - Snapshot schema v1 was used by the first publication increment; Snapshot schema v2 now includes `is_line_entry` in canonical content. Earlier v1 records remain immutable and are not rewritten. Layout coordinates are excluded; floats are rejected under ADR-0003.
  - Publication revalidates structure and requires an active production line. Capability Profile v2 reports cycles, self-loops, entry/reachability gaps, unsupported flow endpoints/cross-line links, and unsupported `shared_queue` policy as warnings; publication does not silently mutate or block a structurally valid draft.
  - SQLite and PostgreSQL triggers reject update/delete of published versions. PostgreSQL grants `app_runtime` SELECT/INSERT only and `app_backup` SELECT only. The publication row lock and PostgreSQL integration test verify sequential version assignment under concurrent publication.
  - Tests cover known canonical bytes/digest, key ordering, layout-independent hashes, publication/read-back/audit, capability warnings, permission separation, empty-draft rejection, immutability, and concurrency.
- **M1-B entry/reachability increment (implemented and CI-verified in Run #220):** ADR-0019 records one or more explicit active station/buffer entry nodes per production line. Migration 0006 adds the boolean marker with a SQL CHECK and defaults legacy rows to false; Packaging template 1.1.0 flags PKG-ST-01; Snapshot schema v2 includes the flag while preserving old v1 snapshots. Draft PUT requests from older clients preserve the marker when the field is omitted. Capability Profile v2 performs multi-source BFS over active stations/buffers within each line and warns on missing entry nodes, unreachable nodes, unsupported endpoints, and cross-line links. Publication remains non-blocking; runtime refusal stays in M4. Canonical decimal-string attributes and historical snapshot upcasters were subsequently implemented and CI-verified in Runs #281/#283; their owner-facing policy details remain in Proposed ADR-0003/ADR-0023.
- Working branch: `feature/mvp-demo-slice`; M1-B verified checkpoint: `67f171be9ab86558a21b1c37abb2acb8efb387ba`; M1-C verified checkpoint: `42fce6050f23559c3ee4bf6b7d76d9fe0a817b8a`.
- Run #220 passed all three CI jobs: 100 SQLite/application/API tests, 7 PostgreSQL integration tests including Migration 0006, four PyPA/OSV dependency audits, Ruff, PostgreSQL role/concurrency checks, Compose/HTTPS/readiness, offline image export/reload/install, SPDX/Syft SBOM generation, five Grype reports and cleanup.
- Run #220: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50889558596
- Grype is report-only, not a blocking vulnerability gate. Run #220's five image reports contained 230 unique vulnerability identifiers (5 critical, 45 high, 93 medium, 18 low, 60 negligible, 9 unknown; 1,352 package/advisory matches). These are scanner matches requiring triage, not proof that each issue is exploitable; reports and SBOMs are available as run artifacts.
- Migration 0004 and the Packaging sample remain unchanged. M2 must still enforce source-kind/data-boundary rules so real historical data cannot be mixed into a demo factory.
- M1-D calendar core is implemented and CI-verified in Run #272. FR-ORG-01 factory language/unit profile is implemented and CI-verified in Run #275. FR-MOD-03 template-scoped typed attributes are implemented and CI-verified in Run #281; details and constraints are recorded in ADR-0023.
- **FR-MOD-06 snapshot compatibility (implemented and CI-verified in Run #283):** a strict reader validates v1/v2 snapshot shape and types, embedded/database schema-version agreement, factory scope, canonical JSON values, and the stored SHA-256 before returning a snapshot. The versioned chain currently includes v1→v2; the v1 upcaster adds `is_line_entry=false` to every historical asset, matching Migration 0006's legacy-row semantics. Conversion operates on a deep copy and never updates the persisted JSONB, `snapshot_schema_version`, or source digest.
- **Read API contract:** the version-detail route defaults to `representation=current`; `representation=stored` returns the validated historical representation. Both responses retain the original `snapshot_schema_version` and `snapshot_digest`, and include separate `snapshot_representation_schema_version` and `snapshot_representation_digest`. Unknown versions, schema drift, factory mismatch, non-canonical values, or digest mismatch fail closed.
- **Compatibility evidence:** the immutable v1 fixture has a golden SHA-256; tests cover v1→v2 non-mutation, current/stored reads, v2 reads, unknown/mismatched versions, unexpected fields, non-canonical floats, and digest mismatch. PostgreSQL 18 verifies the same behavior against JSONB, not only SQLite.
- **Cross-phase boundary:** the requirement that each future simulation run references one exact published model version will be implemented with the simulation-run aggregate in M4. No placeholder run table or premature coupling is introduced in M1. Runtime capability refusal for affected simulation periods remains M4; KPI calendar integration remains M3.
- FR-SYN-02 screen-level labels and ingestion-time no-mixing guards remain required in M2/M3. M1 has now been accepted; these requirements are carried forward into the M2/M3 work plan.
- M1's implementation gates were CI-verified and the Project Owner accepted the phase on 2026-12-22. The M1/M4 boundary is recorded: run-to-model-version binding is M4, while KPI/calendar consumption is M3. M0a owner acceptance remains pending. ADR-0003, ADR-0004, ADR-0008, ADR-0022, and ADR-0023 remain Proposed for separate owner review; M1 acceptance does not silently change their status. This implementation does not represent an industrially validated Digital Twin.

## 14. FR-I18N-01 bilingual interface and direction contract (implemented and CI-verified 2026-12-22)

- The existing static HTML/CSS/Vanilla JS application maintains Arabic and English dictionaries. The page-level language switch updates the document `lang` (`ar`/`en`) and direction (`rtl`/`ltr`), then applies dictionary values to static `data-i18n` labels and dynamic application messages through `t()`.
- The UI contract test checks that every translation key referenced by HTML and application JavaScript exists in both dictionaries. Run #285 adds explicit assertions for language-toggle wiring, document direction updates, and logical CSS layout declarations; the ISO timestamp field preserves LTR value direction while using `text-align: start` for direction-aware alignment.
- Run #285 passed all four jobs on commit `3fda667a8ea8052431bc1c43e9cb918f5b0de6e1`: 153 Python tests, 10 PostgreSQL integration tests, and 15 Node tests; Ruff and the four PyPA/OSV audits passed. Compose validated HTTPS/readiness, offline image installation, SBOM generation, Grype report upload, and cleanup.
- No frontend dependency was added. The automated evidence validates translation contracts and direction wiring; it is not a full visual end-to-end matrix across every browser/device. The Project Owner accepted M1 with this verification boundary explicitly recorded in the M1 acceptance record.

## 8. M1-A2 implementation contract (Implemented and CI-verified at backend level)

M1-A2 delivers the first usable backend draft workflow over the A1 schema. It remains backend-only; publishing, immutable snapshots, Packaging template generation, calendar, and the diagram board are excluded.

- Add one revisioned draft-state row per factory, tied to the same organization/factory composite scope. Add a forward Alembic migration supporting both the fresh-install dynamic-metadata path and existing databases already at M1-A1.
- Seed draft-state rows for existing factories during migration. New factories receive a draft-state row in the same transaction as factory creation.
- Expose authenticated factory-scoped GET and PUT endpoints through a separate router and domain/service module.
- Require `edit_model` through `require_factory_access` for both draft reads and writes. Admin has no implicit factory data access; authorization denials remain audited by the existing helper.
- GET returns assets and flow links in deterministic order and a strong ETag for the current draft revision.
- PUT replaces the complete draft graph transactionally and requires `If-Match`. Missing precondition returns 428; stale revision returns 412. Increment the revision with a conditional update in the same transaction to prevent lost updates in PostgreSQL and SQLite.
- Validate the complete model before persistence: parent-kind relationships, parent-hierarchy acyclicity, scoped IDs, factory code uniqueness including archived rows, machine sequence rules, strict typed fields, empty extension attributes while current global seed schemas are closed, and all flow-link references. Material-flow cycles/self-loops remain valid draft data.
- Omitted assets are archived rather than hard-deleted. Previously archived rows remain archived unless explicitly reactivated and all uniqueness rules pass. Never auto-renumber machines.
- Replace flow links in the same transaction. Invalid assets/links or DB constraints must roll back all graph mutations and the revision.
- Do not emit an audit event for each draft save; use the existing audited authorization path and established lifecycle event contract.

**A2 hierarchy mapping:** department is a factory-level root; production line belongs to department; station belongs to production line; machine belongs to station; buffer belongs to production line and is positioned between stations by directed material-flow links. The hierarchy and flow graph remain distinct.

**A2 acceptance tests:** authenticated GET/PUT and reload persistence; ETag success and stale/missing If-Match behavior; Factory Manager and Process Engineer/Analyst allowed; Admin without factory membership, Data Entry, and Viewer denied; cross-org/factory IDOR concealed; parent-kind and parent-cycle validation; code/sequence/reactivation rules; flow cycles/self-loops accepted; atomic rollback on invalid batches; PostgreSQL integration and all M0a/M1-A1 tests.

**Implementation evidence (2026-12-21):** Migration `0003_m1_factory_model_drafts`, `FactoryModelDraft`, transactional domain service, and separate GET/PUT router are committed. New factories receive draft state within the factory-creation transaction; migration seeds existing factories. GET/PUT is scoped by `organization_id` and `factory_id`, uses `edit_model`, and preserves Admin's lack of implicit factory access. Draft revision uses conditional compare-and-swap updates; GET uses a shared PostgreSQL row lock while reading the aggregate. Omitted assets are archived, not deleted. Conflicting reactivation is rejected without advancing the draft revision.

Latest evidence: Run #198 passed 74 SQLite/application tests, all four dependency audits, Ruff, and 4 PostgreSQL integration tests. The Compose offline bundle and SBOM stages passed; the final Grype/report-upload step was still in progress at the time of this checkpoint.

## 9. M1-A3 Packaging template implementation contract (Implemented and CI-verified)

This section records the implemented M1-A3 contract and acceptance boundary. The first Packaging sample template is now implemented and CI-verified; later template versions must preserve these non-destructive and idempotent guarantees.

- Use a versioned, system-owned template definition. Do not add a new runtime dependency; keep the template definition in the application repository and validate it with the existing Pydantic/SQLAlchemy stack.
- Include 6–8 sequential stations (the initial template may use eight), several parallel-machine stations, and buffers between stations.
- Preserve the two separate structures: hierarchy is Factory → Department → Production Line → Station → Machine; each Buffer is a child of the Production Line and is placed in the directed `flow_links` path between consecutive stations.
- Every station with parallel machines explicitly sets `parallel_policy="shared_queue"`. Do not infer this policy from the presence of multiple machines.
- Mark the template and its application as sample/demo data. The API response must expose a clear sample label so the future UI can visibly distinguish it.
- Persist a stable `template_key` and `template_version` application marker with a database uniqueness constraint per factory/version. A repeat request for the same version is idempotent, including after later draft edits; it must never rebuild or reset the user's changed draft.
- Applying the template to a non-empty draft that has no matching application marker returns a conflict and changes neither assets, links, nor revision. Do not silently archive or replace user-authored entities.
- The template assets, links, application marker, draft revision increment, and audit event commit in one transaction. Any failure rolls all of them back.
- Use the existing `edit_model` permission and organization/factory scope. Do not add Admin implicit access.
- Add a forward Migration 0004 with the established fresh-install/pre-created-table and existing-database upgrade compatibility. The application marker must not be mutable/deletable by `app_runtime` after creation; verify PostgreSQL privileges and integrity.
- Tests must cover station count/order, number of parallel-machine stations, machine counts and sequence scope, buffer placement, flow-link chain, sample label, first application, same-version retry, retry after user edits, non-empty draft conflict, rollback, cross-factory IDOR, and PostgreSQL privileges/integration.
**M1-A3 implementation evidence (2026-12-21):**
- Added `backend/app/templates/packaging.py` as a versioned system-owned template (`packaging.line.standard@1.0.0`) with deterministic UUID5 identifiers scoped to organization and factory.
- The sample line contains 8 sequential stations, 12 machines, 7 intermediate buffers, and 14 directed material-flow links. Four stations declare `shared_queue`. Total: 29 assets. It is explicitly labelled in Arabic and English as illustrative sample data, not a real or industrially validated factory.
- Added `Factory.is_demo` and Migration `0004_m1_packaging_template`. Existing factories migrate with `is_demo=false`; template application sets it to true. A database trigger prevents a demo factory from being reclassified as a production factory.
- Added `FactoryModelTemplateApplication`, unique per factory/template key/version. PostgreSQL `app_runtime` may SELECT/INSERT but cannot UPDATE/DELETE/TRUNCATE; SQLite and PostgreSQL triggers make application provenance append-only.
- Application uses the per-factory draft row as a serialization point. Assets, flow links, application marker, demo flag, revision increment, and audit event commit atomically. Reapplying the same version returns the current draft without overwriting edits. A non-empty unrelated draft conflicts.
- Migration 0004 supports fresh-install and existing-at-0003 paths and verifies physical types, keys, foreign keys, and non-empty template key/version and positive revision CHECK constraints, matching ORM metadata.
- API endpoint: `POST /api/v1/factories/{factory_id}/templates/packaging`, restricted to the existing `edit_model` permission and explicit factory membership.
- Run #209 passed all jobs on Commit `eddbc4db2d497891585694496361305b3cca1359`: 84 SQLite/application tests; 6 PostgreSQL integration tests including concurrent duplicate application and empty identity rejection; four dependency audits; Ruff; Compose/HTTPS; offline image bundle; SPDX/Syft SBOM; Grype scan/report upload; cleanup.
- Run #209: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50861094390


## 10. M1-D delivery evidence (2026-12-22)

- Current branch: `feature/mvp-demo-slice`.
- Verified code/test commit: `e810469f860f6f6a4ddaf4a7fa57970c5f428b4f`.
- Run #272: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50907481917; all four jobs passed.
- Python Quality/Security: 131 tests passed, FastAPI security floor passed, four PyPA/OSV audits passed, Ruff passed.
- PostgreSQL Integration: 8 tests passed, including Migration 0007, tenant/factory-scope calendar foreign keys, role grants and read/write behavior.
- Web Quality: 13 Node tests passed; browser module syntax checks passed.
- Compose Smoke: container hardening, HTTPS/readiness, frontend MIME, offline image install, SPDX/Syft SBOMs, five Grype reports, uploads and cleanup passed.
- Thirty-one tests in `test_factory_calendar.py` specifically cover the M1-D domain and API contract.
- The calendar module is implemented; M3 KPI integration and M4 simulation gating are not claimed complete. FR-ORG-01 language/unit profile is implemented and CI-verified in Run #275. M1 remains In Progress pending owner acceptance review, not because the factory profile is still open.


## 11. M1-ORG: factory language and display-unit profile (2026-12-22)

- Migration `0008_m1_factory_locale_units` adds non-null `factories.language` (`ar`, `en`) and `factories.unit_system` (`metric`, `imperial`) with physical CHECK constraints and a dual-path strategy for metadata-precreated fresh installs and databases upgraded from 0007.
- Factory creation requires explicit language and unit-system values. Existing factories are backfilled with compatibility values `ar` and `metric`; no market/user preference is inferred.
- New organization-admin permission `manage_factory_settings` allows scoped `GET /api/v1/admin/factories` and `PUT /api/v1/admin/factories/{factory_id}/settings`. Both list and mutation are organization-scoped; the operation does not grant implicit model access. Factory members read the two fields through the existing `GET /api/v1/factories/{factory_id}` membership-protected route.
- Settings changes are audited with from/to values. No-op writes do not create duplicate audit events. Timezone and `is_demo` remain unchanged.
- The HTML form exposes the two options in Arabic and English. Factory language is displayed as a profile setting while the user's current UI-language toggle remains independent. Unit conversion is not performed by this metadata slice; M2/M3 import/KPI/report consumers must define quantity-specific conversions before using the profile.
- Tests: 2 migration/schema tests; 4 API authorization/scoping/audit tests; 1 additional PostgreSQL constraint test; browser translation contract coverage. Run #275 totals: 137 Python tests, 9 PostgreSQL tests, 14 Node tests; all four CI jobs passed.
- Run #275: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51050689075. Verified code/test commit: `bb1c063cf3c355ed12ebaea358d119ac75ab7116`.
- ADR-0022 records the implementation detail as Proposed pending owner confirmation. Currency remains deferred until the first monetary KPI/report. FR-MOD-03 is implemented and CI-verified in Run #281; FR-MOD-06 is implemented and CI-verified in Run #283. M1 is ready for owner acceptance review, but must not be marked Accepted before the owner's explicit decision.

## 12. FR-MOD-03 template-scoped typed asset attributes (implemented and CI-verified 2026-12-22)

- Migration `0009_m1_asset_attrs` creates the system-owned `asset_type_template_schemas` registry and seeds the five Packaging `1.1.0` asset-kind schemas. It supports both metadata-precreated fresh installs and upgrades from `0008_m1_factory_locale_units`; the revision ID intentionally remains within Alembic's 32-character `version_num` column limit.
- Schema selection is driven by the factory's immutable template-application marker (`template_key` + `template_version`). The client cannot select or upload a schema. Factories without an applied template use the closed base asset-kind schemas; an incomplete or ambiguous registry fails closed.
- Draft PUT validates every asset's `attributes` before persistence. Publication independently revalidates persisted data before generating the immutable snapshot, so invalid data inserted outside the API is not published.
- The JSON Schema definitions are versioned in `app/templates/packaging_schema_v1_1_0.py`; unknown fields are rejected. `rated_power.value` uses canonical decimal strings (for example `"3.5"`) rather than JSON floating-point numbers, preserving ADR-0003 snapshot canonicalization rules.
- The bilingual model inspector exposes a JSON-object editor. The server remains authoritative for schema validation; the browser only checks that the submitted value parses to an object.
- The registry is immutable: SQLite triggers reject UPDATE/DELETE; PostgreSQL trigger and role grants give `app_runtime` and `app_backup` SELECT only. Migration 0009 is forward-only.
- Run #281 verified the increment on commit `4d066b18d335e5fe47ce1f2616f3d20b5bf861b1`: 146 Python tests, 9 PostgreSQL integration tests, 14 Node tests, Ruff, four dependency audits, Compose/offline install, Syft SBOM, Grype report upload, and cleanup. All four CI jobs passed.
- Verification boundary: the Packaging schema is a first-release template contract, not an industrially certified data dictionary. A future incompatible schema requires a new template version and new immutable schema records.

## 13. FR-MOD-06 historical snapshot readers and upcasters (implemented and CI-verified 2026-12-22)

- Added `backend/app/services/snapshot_upcasting.py` as a dependency-free, read-time compatibility layer. It defines strict source-schema validators and an explicit version-to-version upcaster registry; it does not infer unknown versions or silently coerce malformed values.
- The initial compatibility chain is v1→v2. Snapshot v1 predates the production-line entry marker; Migration 0006 established `false` for legacy assets. The upcaster adds that exact value to each asset in a deep copy and advances the representation's embedded schema version to 2.
- Before returning a stored version, the service validates its declared schema version, embedded schema version, root/asset/link shapes, canonical JSON value types, and factory scope. It recomputes SHA-256 and compares it with the stored digest using constant-time comparison before any upcast.
- The detail API supports `representation=current` (default) and `representation=stored`. Response fields distinguish the immutable source (`snapshot_schema_version`, `snapshot_digest`) from the returned representation (`snapshot_representation_schema_version`, `snapshot_representation_digest`).
- A golden v1 JSON fixture locks the source digest. Regression tests cover non-mutation, current/stored representations, v2 reads, unknown/mismatched schema versions, unexpected fields, non-canonical floats, source digest mismatch, and PostgreSQL JSONB behavior.
- Run #283 on commit `c2ff6c740cc1116ddcb5dd61b4db7a098f5f64ea` passed all four CI jobs: 153 Python tests, 10 PostgreSQL integration tests, 14 Node tests, four PyPA/OSV audits, Ruff, Compose/offline image installation, Syft SBOM, Grype report upload, and cleanup.
- Grype remains report-only: five image reports contained 1,351 package/advisory matches, 229 unique CVE identifiers, and 587 unique package/version findings (5 Critical, 44 High, 102 Medium, 18 Low, 60 Negligible; 30 CPE fallback matches). These are scanner matches for triage, not proof of exploitability.
- Owner review remains required for ADR-0003's detailed canonicalization/upcasting policy. The future run-to-model-version reference is reserved for M4, when simulation runs are introduced.
