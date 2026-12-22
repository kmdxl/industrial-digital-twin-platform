# M1 Owner Acceptance Record

**Project:** Industrial Digital Twin Platform  
**Repository:** `kmdxl/industrial-digital-twin-platform`  
**Working branch:** `feature/mvp-demo-slice`  
**Decision date:** 2026-12-22  
**Decision:** **Accepted by the Project Owner**

## Owner decision

After reviewing the M1 implementation evidence, the known verification limits, and the boundaries reserved for later phases, the Project Owner explicitly approved closing M1 in the conversation dated 2026-12-22.

The approval closes the M1 phase gate. It does not imply that every downstream requirement is implemented, that the product is an industrially validated Digital Twin, or that every proposed ADR has been separately ratified.

## Accepted M1 scope

- M1-A1/A2/A3: core factory-model schema, revisioned draft workflow, and versioned Packaging sample template.
- M1-B: structural/capability validation and immutable published model versions.
- M1-C: bilingual SVG model board, editing and publication workflow.
- M1-D: production-line calendar domain, API, persistence and bilingual editor.
- FR-ORG-01: factory language and display-unit profile.
- FR-MOD-03: template/version/kind-scoped system-owned asset attribute schemas.
- FR-MOD-06: historical snapshot validation and v1→v2 read-time upcasting.
- FR-I18N-01: Arabic/English UI contract and RTL/LTR direction behavior.

## Verification evidence reviewed

| Evidence | Verified scope |
|---|---|
| [Run #285](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51068830054) on `3fda667a8ea8052431bc1c43e9cb918f5b0de6e1` | All four jobs passed; 153 Python, 10 PostgreSQL, 15 Node tests; Ruff; PyPA/OSV audits; Compose/offline image install; SBOM and Grype report artifacts. |
| [Run #283](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51065512282) | FR-MOD-06 historical snapshot readers/upcaster, golden fixture, digest validation and PostgreSQL JSONB behavior. |
| [Run #281](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51060961014) | FR-MOD-03 typed template-scoped attributes and immutable schema registry. |
| [Run #275](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51050689075) | FR-ORG-01 factory language and display-unit profile. |
| [Run #272](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50907481917) | M1-D calendar implementation and PostgreSQL integration. |
| [Run #226](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50896884359) and [Run #220](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50889558596) | M1-C board, M1-B reachability and earlier factory-model contracts. |

Run #285 is the latest overall verification checkpoint. Feature-specific older runs are cited for the increments they first verified; their counts are not combined into a synthetic total.

## Accepted limits and deferred work

The Project Owner accepted M1 with the following boundaries visible and retained in the roadmap:

1. The automated bilingual UI contract is not a full visual end-to-end matrix across all browsers and devices.
2. The current model board does not provide a dedicated UI workflow for asset archive/reactivation, although the backend draft/API and database rules enforce archive/reactivation and machine-sequence constraints. This is a known UI follow-up, not represented as implemented.
3. M3 remains responsible for integrating production-line calendar availability into KPI computation and dashboards.
4. M4 remains responsible for simulation runtime gates, affected-period calendar enforcement, unsupported-topology refusal, and persisting an immutable factory-model-version reference on every simulation run.
5. No placeholder simulation-run table is introduced in M1.

## What this approval does not change

- M0a remains pending its separate Project Owner acceptance.
- ADR-0003, ADR-0004, ADR-0008, ADR-0022 and ADR-0023 retain their current `Proposed` status until each decision is explicitly reviewed and accepted or revised.
- This approval does not establish industrial certification, live equipment integration, or controller actuation.

## Next phase

M1 is closed. M2 (ingestion and synthetic data) is the next phase to plan. M2 implementation has not started as of this record. Its initial bounded plan must address source provenance, strict separation of synthetic/demo and real historical data, CSV/Excel parsing and validation, audit evidence, and the real background job queue before import workflows are implemented.
