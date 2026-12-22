# M2-D Preflight Review — 2026-12-23

**Status:** Preflight review updated 2026-12-23. The owner accepted the original-file retention lifecycle in ADR-0024 / DEC-OPS-04; the numeric period remains open as DEC-OPS-05. ADR-0018 remains Proposed. No authorization for historical customer-data ingestion is implied.
**Branch:** `feature/mvp-demo-slice`
**Latest CI baseline:** [Run #373](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51181121653) on `216173ae1a844d20ab341f4c4ed2775eb0934d10`, all four jobs successful: 190 Python, 30 PostgreSQL 18, 15 Node.

## 1. Current implementation boundary

The production backend image is `python:3.13.18-slim-bookworm`. In `compose.yaml`, both `api` and `worker` are `read_only: true` and currently receive only a temporary `/tmp`; the Nginx `proxy` mounts the static `web` directory and TLS material read-only. The only declared persistent Compose volume is `idtp_pgdata`. Nginx currently permits request bodies up to 8 MiB, but this is only a transport ceiling, not a completed upload contract.

There is no private upload volume, upload API, file metadata table, CSV/XLSX parser, or import Worker handler. The only registered business handler is `synthetic.generate`. M2-C3's `ImportBatch` and measurement tables support the synthetic-generation path; the `historical_import` batch type remains closed by M0b.

## 2. ADR-0018 coverage review

The core safety rule should remain unchanged: production and downtime coverage are independent. Absence of downtime is meaningful only inside explicitly declared downtime coverage; an empty downtime file with headers only can assert a covered interval with no downtime. A production file alone must never establish downtime coverage.

The proposed states `valid`, `invalid_rejected_rows`, `confirmed_after_review`, and `voided`, and the rule that partial-row rejection blocks coverage until an explicit Factory Manager review, are directionally sound.

### Clarifications needed before acceptance

1. **Intersection is not necessarily complete coverage.** The current production rule asks for at least one record intersecting each planned production interval. If records may cover only part of a planned interval, a small overlap could satisfy the test while leaving a time gap. Define whether rows are required to match declared slots exactly, or whether the union of accepted record intervals must cover the full planned interval without gaps. Explicit `total_count = 0` remains a real, accepted record, not a missing record.
2. **Freeze the interpretation context.** Specify which published factory-model version and calendar revision define the machine scope and planned production intervals for each imported period. If coverage is deliberately re-evaluated against the current calendar, record that behavior and its effect on historical KPI reproducibility.
3. **Specify boundaries and partial overlaps.** Use half-open intervals `[start, end)`; state whether a row crossing the declared coverage boundary is rejected rather than clipped. Keep factory timezone and UTC normalization rules aligned with `docs/import-templates.md`.
4. **Void and concurrency.** Recompute only the same coverage type from non-voided, accepted batches. Define the transactional lock/serialization rule so two concurrent void/confirm operations cannot publish inconsistent coverage. Do not delete measurement or audit history as a side effect of voiding.

**Recommendation:** retain the two-axis design and the conservative meaning of missing data, but resolve these clarifications in ADR-0018 before creating a coverage table or enabling M2-D.

## 3. Private file-storage proposal

A safe target topology is a named volume such as `idtp_uploads`, mounted only into:
- `api`: read/write, to stream and atomically finalize incoming files;
- `worker`: read-only, to inspect and parse staged files;
- `proxy`: not mounted at all.

Use a server-generated opaque storage key (random UUID/128-bit identifier), not the user filename or raw client path. Store SHA-256, byte size, detected format, uploader, factory scope, batch state, timestamps, and the opaque key as metadata. Keep the original filename only as sanitized display metadata if product requirements justify it. The Worker payload should contain a batch ID only; it must resolve the storage key through trusted database state and never accept a free-form filesystem path.

Write to a temporary file with restrictive permissions, calculate the digest while streaming, enforce compressed upload limits, then atomically rename into the staged namespace. The parser must independently inspect ZIP entries and enforce entry-count, per-entry/total uncompressed size, compression-ratio, allowed-member, and path-safety limits before parsing XML. The 8 MiB Nginx setting is not a substitute for application-level and decompressed-size limits.

**Backup alignment:** The runbook now follows ADR-0024: immutable original bytes use a server-generated opaque storage key, while SHA-256 remains integrity metadata and is included in the backup manifest. A backup must contain every referenced file and fail if any referenced object is missing.

**Owner-approved retention lifecycle (DEC-OPS-04):** keep the original through processing and the batch retention period; do not delete on success, failure, or Void. Cleanup is permitted only after the retention period expires and a successful integrity-verified backup contains that exact object and matching digest. Cleanup must coordinate with backup snapshots and active Worker leases; retain metadata and audit history after removing the primary copy.

**Still open (DEC-OPS-05):** the numeric retention duration. It must be explicitly configured before production ingestion is enabled; no arbitrary default is assumed.

## 4. XLSX reader evaluation (as of 2026-12-23)

### `python-calamine` 0.11.0

- Published 2026-12-17; MIT license; Python >=3.11, with CPython 3.13 Linux glibc x86-64 and ARM64 wheels available.
- Its published Python usage exposes sheet values via `to_python()`; formula inspection is not part of the documented API.
- Upstream [PR #137: optional formula-reading support](https://github.com/dimastbk/python-calamine/pull/137) is still open. That is a blocker for relying on this binding alone to detect every formula cell under `FORMULA_CELL`.

### `openpyxl` 3.1.5 + `defusedxml` 0.7.1

- `openpyxl` 3.1.5 is MIT-licensed; PyPI lists its release date as 2024-06-28. Its API distinguishes formula text from cached values with `data_only`; formula inspection requires the default `data_only=False`.
- Read-only mode uses lazy loading and much less memory, but the workbook must be explicitly closed. Formula cells can be rejected while iterating `ReadOnlyCell` values by checking the formula data type; the spike tests this behavior.
- Openpyxl's own documentation warns that XML entity/billion-laughs protections are not enabled by default and recommends `defusedxml`. Its source selects defused XML parsing when that optional dependency is installed and enabled.
- `defusedxml` 0.7.1 is PSF-licensed but its latest stable PyPI release is dated 2021-03-08. This age is a maintenance consideration to record, not a reason to omit XML hardening.
- Neither read-only mode nor XML hardening replaces ZIP-bomb controls. Those must be enforced before handing the archive to the workbook parser.

**Spike result (Run #373):** the three tests in `backend/tests/test_xlsx_reader_spike.py` were executed as part of the Python CI suite. `openpyxl` detected an actual formula in read-only mode; `openpyxl.xml.DEFUSEDXML` was `True`; the Calamine binding did not expose formula text through its current Python API. Run #373 passed all four CI jobs: 190 Python, 30 PostgreSQL 18, and 15 Node tests, with PyPA/OSV audits and Ruff green.

**Recommendation:** retain `openpyxl` + `defusedxml` as the leading reader candidate because formula-cell detection is a hard acceptance criterion. Keep both libraries in the development-only spike for now; do not add either to the production runtime image until the remaining ZIP/XML/resource-limit tests pass and the dependency/license review is completed.

## 5. Spike acceptance checklist

- Formula cell is rejected even when its cached result is missing; literal text beginning with `=` remains ordinary text unless the XLSX cell is actually a formula.
- Formula detection works in read-only mode and with Python 3.13.
- XML DTD/entity payloads are rejected through the configured safe parser.
- ZIP preflight limits reject too many members, excessive expanded size, extreme compression ratio, encrypted entries, traversal names, and unexpected macro/external-link parts.
- Sheet name must exactly match the selected template; reject macros and unsupported workbook types.
- Enforce row, column, cell, memory, and processing-time limits independently of worksheet-declared dimensions.
- Dependency audit, license inventory, clean-wheel install, and offline image build remain green.

## 6. Scope and next gate

No import endpoint, production parser dependency, upload volume, coverage table, or historical-data write path is introduced by this review. M0b remains closed. The retention lifecycle principle is accepted in ADR-0024, but DEC-OPS-05 (numeric duration), ADR-0018, the private-volume implementation, and the remaining XLSX ZIP/XML/resource-limit tests must be completed before production ingestion or the M2-D design is frozen.
