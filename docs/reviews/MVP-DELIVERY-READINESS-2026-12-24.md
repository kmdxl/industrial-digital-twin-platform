# MVP Delivery Readiness Review

**Date:** 2026-12-24  
**Repository:** `kmdxl/industrial-digital-twin-platform`  
**Branch:** `feature/mvp-demo-slice`  
**Verified checkpoint:** `e8df87da48c1623f9e088c7f60e2826f42d857e6`  
**CI evidence:** [Run #406](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51652876704)

## 1. Executive conclusion

**University demonstration readiness: READY WITH SCOPE LIMITS.** The current slice can demonstrate local authentication, a factory and production-line model, draft editing, immutable published Version 1, a PostgreSQL-backed product catalogue and machine/product cycle-time parameters through the API. The user verified the board layout correction and manual drag/save flow on the local PostgreSQL-backed application.

**Production/customer-data readiness: NOT READY.** M0a has not received final Owner acceptance; M0b remains closed. Encrypted backup/restore, historical file ingestion, data coverage, KPI/OEE, simulation and real equipment integration are not available as completed end-to-end features.

The application should be presented as a configurable digital production-line modelling platform with analysis/simulation foundations, not as an industrially validated digital twin.

## 2. Evidence reviewed

### Automated CI

Run #406 on the verified checkpoint completed all four jobs successfully:

| Job | Result |
|---|---:|
| Python Quality/Security | 240 tests passed |
| PostgreSQL 18 Integration | 32 tests passed |
| Web Quality | 16 Node tests passed |
| Compose Smoke | Passed |

Additional evidence from the same run:
- Python compilation, Ruff, and the FastAPI patched-version floor check passed.
- PyPA and OSV audits for runtime and development Python dependencies completed without known Python dependency vulnerabilities in the databases queried.
- PostgreSQL tests covered role separation, migration ownership, concurrent initial-admin setup, concurrent last-admin protection, audit-log append-only privileges/trigger, queue leases/fencing, ingestion-batch constraints and data-source scope.
- Compose smoke built and started deployment services, checked HTTPS/readiness and first-admin setup, exported the image bundle, removed the local image references, reloaded the images from the archive, and reinstalled without image pulls or Dockerfile builds.
- Six image SBOM/Grype reports were validated.

### Vulnerability-report qualification

Run #406 Grype output recorded:
- 1,623 package/advisory matches across six image reports.
- 40 CPE-fallback matches.
- Unique severity counts: 5 Critical, 45 High, 102 Medium, 18 Low, 60 Negligible and 1 Unknown.
- Nginx had zero matches in this run; PostgreSQL had 583 matches; API, migrate, storage-init and Worker each had 260.

Grype remains report-only. These matches require triage and are not proof that each finding is exploitable. The run is not a certification that the images are vulnerability-free.

### Local functional acceptance

The local Windows-hosted PostgreSQL 18 database `idtp_mvp` was verified on 2026-12-24:
- API readiness and administrator login succeeded.
- `IDTP Demo Factory` loaded successfully.
- Draft revision 2 contained 29 assets and 14 flow links.
- Published Version 1 rendered as read-only.
- Product `PKG-UNIT-001` loaded through the API.
- Twelve machine/product parameters returned with `ideal_cycle_time_ms=1250`.
- After the board fix was copied to the local temporary frontend and the browser cache was bypassed, station and buffer cards no longer overlapped. The user also confirmed the manual drag/save action succeeded.

The local acceptance details are in [MVP-POSTGRES-LOCAL-ACCEPTANCE-2026-12-24.md](MVP-POSTGRES-LOCAL-ACCEPTANCE-2026-12-24.md).

## 3. Feature readiness matrix

| Capability | Status | What can be demonstrated |
|---|---|---|
| Local authentication and factory access | Implemented; tested | Sign in and open the demo factory |
| Factory hierarchy and packaging template | Implemented; tested | Department, production line, 8 stations, 12 machines, 7 buffers |
| 2D board and material-flow links | Implemented; tested | Inspect, drag/reposition, add/edit model elements and links; station/buffer layout collision fix is included |
| Draft persistence and concurrency protection | Implemented; tested | Edit and save the draft using revision/ETag controls |
| Published model version | Implemented; tested | Read-only Version 1 with immutable snapshot integrity |
| Product catalogue and machine/product parameters | Backend API implemented; locally verified | Read product and 12 cycle-time parameters via authenticated API; no dedicated full UI is claimed |
| Factory calendar | Implemented; CI-verified | Calendar API/editor exists; KPI consumption remains M3 |
| Synthetic-data generation | Backend API/Worker implemented; CI-verified | Generation foundation exists; no complete generation/review UI is claimed |
| CSV/XLSX historical file ingestion | Not implemented end-to-end | Private file storage, source metadata, ingestion schema and development-only parser/security spikes exist; no upload API, production row parser, validation handler or coverage service |
| KPI/OEE dashboard | Not implemented | M3 |
| Simulation engine and scenario comparison | Not implemented | M4 |
| Bottleneck analytics, export and printable reports | Not implemented | Later phase (M5) |
| Encrypted backup and restore | Not implemented | Required before M0b/customer-data gate |
| PLC/SCADA and machine-controller connection | Out of scope | No live equipment connection or control commands |

## 4. Remaining gates and risks

### M0a: final acceptance is pending

The following are still open:
1. Triage the five unique Critical findings and 40 CPE-fallback matches from Run #406; retain evidence and avoid unsupported ignore rules.
2. Complete the dependency/license review, including the declared `LGPL-3.0-only` license for Psycopg; ADR-0013 remains Proposed. This report does not make a legal determination.
3. Pin immutable Docker image digests for every release image.
4. Perform and record an installation rehearsal on the intended target host with the network physically disconnected. CI's offline-bundle reinstall test is strong evidence but is not that host rehearsal.
5. Complete the remaining authorization-matrix review. PostgreSQL integration now covers the first-admin race and last-admin concurrency, but this does not establish every permission cell.

### M0b: remain closed

Encrypted backup/recovery-key confirmation, full restore rehearsal and audit-retention controls are not complete. Do not ingest real customer data or claim M0b acceptance.

### Local Windows test distinction

The native Windows pytest run reported `229 passed, 14 failed, 32 skipped`. All 14 failures came from POSIX-specific file-storage tests: 13 `os.geteuid()` errors and one symbolic-link creation blocked by `WinError 1314`. The Linux CI suite passed 240 Python tests, including the file-storage checks. Do not weaken the storage security checks to hide this platform difference.

## 5. Recommended delivery sequence

1. Freeze feature scope for the university demonstration; avoid adding unfinished ingestion/KPI/simulation features into the presentation.
2. Rehearse the documented flow: sign in, open the factory, inspect station details and material-flow links, edit/reposition one draft element, save, then show published Version 1 as read-only.
3. Demonstrate the product and machine parameters through authenticated Swagger GET requests only.
4. Prepare the academic report and slides using the verified feature matrix and the boundaries in this review.
5. Keep M0a/M0b production gates as a separate engineering backlog; do not imply they are closed by the university demo.

## 6. Source records

- [GitHub Actions Run #406](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51652876704)
- [Project state](../PROJECT_STATE.md)
- [MVP demo runbook](../runbooks/mvp-demo.md)
- [Local PostgreSQL acceptance record](MVP-POSTGRES-LOCAL-ACCEPTANCE-2026-12-24.md)
- [Requirements](../requirements.md)
- [Traceability matrix](../traceability.md)
- [Dependencies and licenses](../dependencies.md)

