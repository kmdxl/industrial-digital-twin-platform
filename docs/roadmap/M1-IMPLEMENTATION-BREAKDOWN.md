# M1 Implementation Breakdown and Engineering Gates

**Project:** Industrial Digital Twin Platform  
**Updated:** 2026-12-21  
**Status:** M1-A1 schema is implemented and CI-verified. M1-A2 is the next backend increment. M1 overall remains In Progress.  
**Working branch:** `feature/mvp-demo-slice`  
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

At the planning checkpoint:
- Backend is FastAPI + SQLAlchemy + Alembic + Psycopg; PostgreSQL is production, SQLite is development/test.
- The only domain ORM classes in `backend/app/models.py` are Organization, User, Factory, Membership, AuthSession, SetupState, LoginRateLimit, and AuditEvent. No factory-model tables exist.
- Existing API routes expose setup/auth/admin/factory-read/audit only. There is no factory-model router or model UI.
- `ROLE_PERMISSIONS` already defines `edit_model` and `publish_model`. Do not invent Admin's implicit factory access.
- `require_factory_access(db, context, factory_id, action)` filters factory by authenticated organization, active status, and explicit factory membership; denial is audited and concealed as not-found.
- The current UI is static HTML/CSS/Vanilla JS, Arabic/English language toggle, and has no component board yet.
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

### M1-A3: Packaging sample template (Next)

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

---

## 4. Critical migration hazard to solve before coding

`backend/migrations/versions/0001_m0a_identity_security.py` imports `app.models` and calls `Base.metadata.create_all(bind=bind)`.

When future M1 ORM classes are added to `Base.metadata`, a **fresh** install running 0001 may create M1 tables before the M1 migration executes. A database that already stopped at revision 0001 from the previous code will not rerun 0001 and will need the M1 migration to create those tables.

Therefore a naïve M1 migration with unconditional `op.create_table` can fail on fresh installs as “table already exists”, while skipping DDL entirely can fail on upgrades.

The implementation must support both paths:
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

## 7. Current state (verified 2026-12-21)

- M0a backend image hardening remains complete and validated by Run #159. M0a owner acceptance is still pending and must not be inferred from CI success.
- M1-A1 core schema and migration are implemented: `AssetType`, `Asset`, `FlowLink`, forward Migration `0002`, dual fresh/upgrade path, SQLite constraints, PostgreSQL role/FK/index checks.
- M1-A2 revisioned draft persistence and authenticated GET/PUT API are implemented: Migration `0003`, transactional graph replacement, ETag/If-Match optimistic concurrency, parent-kind and hierarchy validation, tenant/factory scoping, archive/reactivation semantics, audit events for archive transitions, and role/IDOR protection.
- Working branch: `feature/mvp-demo-slice`. Verify the live HEAD via GitHub before every write. At this checkpoint the code/test commit is `63541d964e1321f309f51b246af1b461d427c899`.
- Run #195 passed all three CI jobs on the preceding implementation checkpoint: 70 SQLite/application tests, 4 PostgreSQL integration tests, dependency audits, Ruff, Compose smoke, offline bundle, SBOM, and Grype.
- Run #197 passed all three jobs after stricter migration verification and test correction: 72 SQLite/application tests, 4 PostgreSQL integration tests, dependency audits, Ruff, Compose smoke, offline bundle, SBOM, and Grype report generation.
- Run #198 is validating the latest additional tests for cross-factory ID reuse, conflicting/non-conflicting machine reactivation, and PostgreSQL draft reads under the shared row lock. Its Python job passed 74 tests, dependency audits, and Ruff; its PostgreSQL job passed 4 tests. Compose SBOM/Grype validation was still in progress at the time of this checkpoint.
- Migration schema verification compares PostgreSQL CHECK expressions and partial-index predicates against PostgreSQL's own parse/deparse output using short-lived probe objects inside the migration transaction. It also verifies columns, types, nullability, unique/FK/check definitions, referential actions, index definitions, and seeded catalogue schema drift.
- Draft GET uses a PostgreSQL shared lock on the factory's draft revision row while reading assets and links, preventing a mixed revision/graph response under READ COMMITTED.
- Open design point: the five global asset-type seed schemas currently permit no extension attributes. A3/M1-B must define template-specific extension schemas without allowing customer mutation of the system catalogue.
- Next: M1-A3 Packaging sample-template application with explicit idempotency/conflict semantics. After it is verified, proceed to M1-B publishing, Capability Profile, and immutable model snapshots. M1-C visual board and M1-D calendar remain later increments.
- M1 remains In Progress; M0a remains pending owner acceptance. No published snapshot, Packaging template application, model board, or factory calendar has been delivered yet.
- Do not claim M1 complete after backend draft CRUD alone.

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

