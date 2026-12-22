# M2-D Preflight Review — 2026-12-23

**Status:** Updated 2026-12-23. The owner accepted ADR-0018 v0.4 / DEC-ING-01 and ADR-0024 retention lifecycle / DEC-OPS-04, including the 12-calendar-month default retention duration / DEC-OPS-05. No authorization for historical customer-data ingestion is implied.
**Branch:** `feature/mvp-demo-slice`
**Latest CI baseline:** [Run #391](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51196246074) on `fa8ee3a99b69d73a78d9ef56c9f0aec49bf2df47`, all four jobs successful: 237 Python, 31 PostgreSQL 18, 15 Node. Ruff, FastAPI security floor, and all four PyPA/OSV audits passed.

## 1. Current implementation boundary

The production backend image is `python:3.13.18-slim-bookworm`. In `compose.yaml`, `api` and `worker` remain `read_only: true`; the API mounts `idtp_uploads` read/write and the Worker mounts it read-only. Nginx `proxy` has no mount to this volume. Persistent volumes are `idtp_pgdata` and `idtp_uploads`. Nginx currently permits request bodies up to 8 MiB, but this is only a transport ceiling, not a completed upload contract.

The private `idtp_uploads` volume, one-shot permission initializer, standard-library storage primitives, and immutable `data_sources` metadata table (Migration 0013) are implemented and CI-verified in Run #387. There is still no upload API, ingestion-batch lifecycle, CSV/XLSX parser, or import Worker handler. The only registered business handler is `synthetic.generate`. M2-C3's `ImportBatch` and measurement tables support the synthetic-generation path; the `historical_import` batch type remains closed by M0b.

## 2. ADR-0018 coverage review

The core safety rule should remain unchanged: production and downtime coverage are independent. Absence of downtime is meaningful only inside explicitly declared downtime coverage; an empty downtime file with headers only can assert a covered interval with no downtime. A production file alone must never establish downtime coverage.

The proposed states `valid`, `invalid_rejected_rows`, `confirmed_after_review`, and `voided`, and the rule that partial-row rejection blocks coverage until an explicit Factory Manager review, are directionally sound.

### Owner-approved semantics (ADR-0018 v0.4 / DEC-ING-01)

The owner approved the following rules on 2026-12-23:

1. **Complete interval coverage:** a mere intersection is insufficient. The union of accepted, non-voided production-record intervals must cover every scheduled-work instant for each in-scope machine inside the declared coverage window, with no gaps. A `total_count = 0` record covers its complete interval.
2. **Pinned interpretation context:** each coverage evaluation is bound to the published factory-model version/digest and the production-line calendar identifier, revision, and reproducible snapshot/digest. A historical import must not be silently reinterpreted against a later calendar revision.
3. **Time boundaries:** intervals are half-open `[start, end)` and normalized to UTC. Records crossing the declared coverage boundary are rejected, not silently clipped. Imported downtime events do not reduce production-coverage requirements.
4. **Independent axes:** production and downtime coverage remain independent. A production import cannot establish that no downtime occurred.
5. **Review and Void:** rejected-row coverage remains invalid until an authorized, audited Factory Manager confirmation. Confirmation does not restore rejected rows. Void/confirmation/recalculation are serialized by scope and coverage type and published atomically.

The accepted semantic contract is not an implementation claim. Coverage tables, API/service logic, transaction locking, and concurrency tests remain unimplemented and must be delivered and verified within M2-D.

## 3. Private file-storage and metadata foundation (implemented + CI-verified; ingestion not enabled)

The implemented topology uses a named volume `idtp_uploads`, mounted only into:
- `api`: read/write, to stream and atomically finalize incoming files;
- `worker`: read-only, to inspect and parse staged files;
- `proxy`: not mounted at all.

A short-lived `storage-init` container runs before API/Worker. It has no network, a read-only container filesystem, and only `CHOWN`, `DAC_OVERRIDE`, and `FOWNER` capabilities; it validates the three directory paths, then sets owner UID/GID `10001:10001` and mode `0700`. API and Worker depend on its successful exit. Source objects use mode `0600`. A Compose smoke assertion verifies API write access, Worker read-only enforcement (`EROFS`), and proxy non-visibility. No always-on service was added.

Use a server-generated opaque storage key (random UUID/128-bit identifier), not the user filename or raw client path. Store SHA-256, byte size, detected format, uploader, factory scope, batch state, timestamps, and the opaque key as metadata. Keep the original filename only as sanitized display metadata if product requirements justify it. The Worker payload should contain a batch ID only; it must resolve the storage key through trusted database state and never accept a free-form filesystem path.

The implemented `PrivateFileStorage` accepts a binary stream and an explicit positive byte limit, writes to a random temporary file in `staging`, calculates SHA-256 while streaming, and publishes the immutable object atomically under a server-generated 128-bit opaque key. It accepts no original filename or client path. Object reads validate the key, reject symlinked shard paths, and use `O_NOFOLLOW` where available. No delete method is exposed. Migration 0013 adds immutable, factory-scoped `data_sources` metadata for the storage key, SHA-256, byte size, CSV/XLSX format, uploader, and timestamp; PostgreSQL grants `app_runtime` SELECT/INSERT only and `app_backup` SELECT only, with append-only guards. The metadata table is not yet linked to an ingestion batch, and there is still no upload API, parser, format validation pipeline, compressed archive inspection, or database-to-filesystem write coordinator. The parser must independently inspect ZIP entries and enforce entry-count, per-entry/total uncompressed size, compression-ratio, allowed-member, and path-safety limits before parsing XML. The 8 MiB Nginx setting is not a substitute for application-level and decompressed-size limits.

**Backup alignment:** The runbook now follows ADR-0024: immutable original bytes use a server-generated opaque storage key, while SHA-256 remains integrity metadata and is included in the backup manifest. A backup must contain every referenced file and fail if any referenced object is missing.

**Owner-approved retention lifecycle (DEC-OPS-04):** keep the original through processing and the batch retention period; do not delete on success, failure, or Void. Cleanup is permitted only after the retention period expires and a successful integrity-verified backup contains that exact object and matching digest. Cleanup must coordinate with backup snapshots and active Worker leases; retain metadata and audit history after removing the primary copy.

**DEC-OPS-05 accepted:** 12 calendar months from the batch terminal-state timestamp, configurable by an explicit per-installation Host Operator override. Storage-volume implementation, validated configuration, backup-manifest verification, and cleanup coordination remain unimplemented.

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

## 5. XLSX ZIP/XML security spike (development-only; CI-verified)

A standard-library-only archive preflight prototype and tests have been added under `backend/tests/xlsx_archive_security_spike.py` and `test_xlsx_archive_security_spike.py`; [Run #391](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51196246074) passed all 237 Python tests, including this spike. The provisional budgets are 8 MiB compressed input, 512 archive entries, 16 MiB per expanded member, 64 MiB total expanded content, and 100:1 maximum compression ratio. These are test budgets only, not owner-approved production limits; they must be calibrated against representative workbooks.

The spike checks member path safety, duplicate names, encryption flags, symlink entries, supported compression methods, macro/external/embedded active content, required workbook parts, safe root-relative OPC relationship targets (including percent-encoded traversal rejection), bounded decompression with CRC/actual-size verification, and XML parsing through `defusedxml`. An openpyxl-generated workbook with a valid root-relative `/xl/...` relationship passes. It deliberately does not extract archive members, parse worksheet rows, or run in the production application. Run #391 verified the suite; production limits and parser-level row/column/cell/time guards remain open.

## 6. Spike acceptance checklist

- Formula cell is rejected even when its cached result is missing; literal text beginning with `=` remains ordinary text unless the XLSX cell is actually a formula.
- Formula detection works in read-only mode and with Python 3.13.
- XML DTD/entity payloads are rejected through the configured safe parser.
- ZIP preflight limits reject too many members, excessive expanded size, extreme compression ratio, encrypted entries, traversal names, and unexpected macro/external-link parts.
- Sheet name must exactly match the selected template; reject macros and unsupported workbook types.
- Enforce row, column, cell, memory, and processing-time limits independently of worksheet-declared dimensions.
- Dependency audit, license inventory, clean-wheel install, and offline image build remain green.

**Run #391 Grype v0.122.1 (report-only):** 6 image SBOMs scanned. Per-image package/advisory match counts: Nginx 0; PostgreSQL 577; API, migrate, storage-init, and Worker 258 each. Unique vulnerability IDs by severity: 5 Critical, 44 High, 102 Medium, 18 Low, 60 Negligible (229 unique IDs total). These are scanner matches for triage, not proof of exploitability or a pass/fail security certification. SBOM artifact `17603489958`; vulnerability reports artifact `17605877996`.

## 7. Scope and next gate

No import endpoint, production parser dependency, coverage table, or historical-data write path is introduced by this slice. The private volume, storage primitive, and immutable metadata schema are infrastructure only; no uploaded customer file can yet enter the system. Run #387 verified the D0/D1 foundations and Run #391 verified the isolated ZIP/XML preflight; neither enabled upload or production parsing. ADR-0018 semantics are owner-accepted, but coverage implementation and concurrency tests remain open. M0b remains closed. ingestion-batch linkage and upload API integration, retention-aware cleanup with verified backup and Worker-lease coordination, and the remaining XLSX ZIP/XML/resource-limit tests must be completed before production ingestion or the M2-D design is frozen.
