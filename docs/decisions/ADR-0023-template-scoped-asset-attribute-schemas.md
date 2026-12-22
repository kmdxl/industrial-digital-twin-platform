# ADR-0023: Template-scoped asset attribute schemas

**Status:** Proposed; implementation CI-verified, owner approval pending  
**Date:** 2026-12-22  
**Requirements:** FR-MOD-03, FR-MOD-06  
**Related:** ADR-0003, ADR-0004, ADR-0016

## Context

The global asset-kind catalogue intentionally describes generic factory concepts. Its initial extension schemas were closed and empty, so the system could not safely accept template-specific metadata such as machine manufacturer/model, rated power, station process labels, or buffer capacity units.

Accepting arbitrary JSON would weaken the typed-property contract in FR-MOD-03. Allowing a factory user to submit or modify the schema would also let data select its own validation rules. The Packaging template already has an immutable application marker containing a template key and version, which can identify the correct system-owned schema set.

## Decision proposed for owner review

1. **Schema identity:** each schema is keyed by the exact `template_key`, `template_version`, and asset `kind`. Packaging template `1.1.0` has a system-authored JSON Schema Draft 2020-12 definition for each of the five supported asset kinds.
2. **System ownership:** schema rows are created by Alembic migration `0009_m1_asset_attrs`. The API exposes no schema-write operation and accepts no client-supplied schema identifier. Selection uses the factory's immutable template-application marker.
3. **No-template behavior:** factories without an applied template use the closed base asset-kind schema. Missing, duplicate, or incomplete schema state fails closed rather than guessing.
4. **Validation boundaries:** Draft PUT validates every asset's `attributes` before persistence. Publication revalidates the persisted aggregate before creating the immutable snapshot. The latter protects against invalid data inserted outside the normal API path.
5. **Closed objects:** unknown properties are rejected. Each value has an explicit JSON type, length/range bound, and unit enum where a unit is part of the field contract.
6. **Canonical decimal values:** fractional values that enter published snapshot attributes are represented as decimal strings (for example `"3.5"`), not JSON floating-point numbers. This follows the canonicalization requirement in ADR-0003 and avoids platform-dependent float representations.
7. **Immutability and privileges:** SQLite triggers reject UPDATE/DELETE. PostgreSQL uses an UPDATE/DELETE trigger; `app_runtime` and `app_backup` receive SELECT only. Migration 0009 is forward-only.
8. **Evolution:** incompatible schema changes require a new template version and new immutable schema records. Existing template-version schema definitions are not silently edited in place.

## Consequences and limits

- Adding a new template version requires shipping its schema definitions and a migration/seed step before that version can be applied.
- The initial Packaging schema is a first-release product contract, not an industrially certified data dictionary. A plant-specific or wider attribute model requires a reviewed future schema/version.
- Unit enums validate the declared value but do not perform physical unit conversion. Conversion remains a consumer responsibility in M2/M3 when importing quantities or computing KPIs.
- At the time this ADR was drafted, a general historical-snapshot upcaster had not yet been implemented. The v1/v2 readers, v1→v2 upcaster, and compatibility tests were subsequently implemented and CI-verified in Run #283; see ADR-0003 and the M1 implementation record. Owner review of the canonicalization, digest, and upcasting policy remains pending.

## Implementation evidence (2026-12-22)

Implemented on `feature/mvp-demo-slice`, commit `4d066b18d335e5fe47ce1f2616f3d20b5bf861b1`. GitHub Actions [Run #281](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51060961014) passed all four jobs:

- Python Quality/Security: 146 tests, FastAPI security floor, four PyPA/OSV audits, and Ruff.
- PostgreSQL Integration: 9 tests, including Migration 0009 and registry privileges/immutability.
- Web Quality: 14 Node tests and JavaScript module syntax checks.
- Compose Smoke: hardened service startup, HTTPS/readiness, offline image export/reload/install, Syft SPDX/native SBOM generation and upload, Grype report generation/upload, and cleanup.

Grype remains report-only. Its five image reports contained 1,351 package/advisory matches, 229 unique CVE identifiers, and 587 unique package/version findings (5 Critical, 44 High, 102 Medium, 18 Low, and 60 Negligible; 30 CPE fallback matches). These are scanner matches for triage, not proof of exploitability.

**Owner decision required:** approve or revise the proposed schema ownership, decimal-string representation, and version-evolution contract before treating this ADR's detailed decisions as accepted.
