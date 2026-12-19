# M0a Debian Trixie Base-Image Evaluation

**Evaluation date:** 2026-12-19  
**Status:** Evaluation only. Not accepted for M0a and not approved for production.  
**Evaluation branch:** `eval/debian-trixie-base-images`  
**Evaluation commit:** `d4a880745bf3ef7dfb5aa18b5ea383fa6e90a42f`  
**Baseline branch:** `fix/m0a-nginx-alpine-security`  
**Baseline commit:** `df880b8d496e497b4fdd8d307688b407815cb139`

## 1. Objective

Evaluate a coherent Debian Bookworm-to-Trixie migration for the PostgreSQL and Python runtime images. The goal was to verify whether Trixie resolves the outstanding Bookworm findings for SQLite CVE-2025-7458 and glibc CVE-2026-5450 without breaking M0a runtime, PostgreSQL integration, HTTPS, network isolation, or offline deployment.

This branch is intentionally isolated. No production branch was changed, no findings were ignored, and no merge was performed.

## 2. Changes under evaluation

Exactly five files differ from the baseline:

- `.github/workflows/ci.yml`
- `backend/tests/test_deployment_contract.py`
- `compose.yaml`
- `deploy/backend.Dockerfile`
- `deploy/postgres.Dockerfile`

Image changes:

- PostgreSQL: `postgres:18.7-bookworm` → `postgres:18.7-trixie`
- Python: `python:3.13.18-slim-bookworm` → `python:3.13.18-slim-trixie`
- Compose PostgreSQL image tag: `idtp-postgres:18.7-trixie-eval1`
- Nginx Alpine image and Dockerfile remain unchanged.

The Dockerfiles enforce Debian Trixie identity and package floors:

- `libc-bin` and `libc6`: `2.41-12+deb13u6`
- `libsqlite3-0`: `3.46.1-7+deb13u2`

The PostgreSQL image also retains the PostgreSQL 18.7 version assertion. CI checks the Trixie codename and package floors inside the PostgreSQL, API, migrate, and worker images.

## 3. CI and compatibility results

**GitHub Actions run:** [Run #122](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50539274661)  
**Result:** Success, all 3 jobs completed.

- Python quality/security: 13/13 steps passed.
- PostgreSQL integration: 15/15 steps passed.
- Compose smoke: 25/25 steps passed.

Validated behaviors:

- Compose configuration and all runtime image builds.
- Trixie OS identity and glibc/SQLite package floors in all four Debian-derived images.
- Python SQLite runtime reports version 3.46.1.
- Production API and Worker continue using PostgreSQL with the `app_runtime` role, not SQLite.
- PostgreSQL migrations, roles, concurrency, and audit integration tests.
- Module::Load exposure diagnostics:
  - PostgreSQL image has Module::Load 0.36 at `/usr/share/perl/5.40/Module/Load.pm`.
  - PL/Perl and PL/PerlU are unavailable as PostgreSQL extensions.
  - API, migrate, and worker images cannot import Module::Load.
  - No Module::Load references were found in Python source.
- XML diagnostic confirms `app_runtime` can execute the XML helper and benign XML expression probes. The XML exposure is therefore still present.
- HTTPS readiness, first-run admin setup, proxy publication, and network isolation.
- Offline image export, deletion of local image tags, image reload, and reinstall using `--pull never --no-build`.
- SPDX/native Syft SBOM generation and Grype scans for all five images.

## 4. Grype comparison

Baseline and Trixie scans used the same Grype version and vulnerability database:

- Grype: `v0.122.1`
- Database: `v6.1.11`
- Database build timestamp: `2026-12-19T06:18:18Z`
- Five deployment images in each scan.
- Zero ignored findings in both scans.

| Metric | Bookworm baseline | Trixie evaluation |
|---|---:|---:|
| Raw package/advisory matches | 1,316 | 978 |
| Unique CVE IDs | 221 | 161 |
| Unique package-vulnerability findings | 579 | 397 |
| Unique Critical CVEs | 5 | 3 |
| Unique High CVEs | 45 | 32 |
| Ignored matches | 0 | 0 |

The Trixie scan has 338 fewer raw matches, 60 fewer unique CVE IDs, 182 fewer unique package-vulnerability findings, and two fewer unique Critical CVEs. The raw High match count is not directly comparable to the unique-High count: package-level match records can repeat across images and packages.

Trixie also introduces nine CVE IDs that were not present in the baseline scan: seven are classified High by Grype, one Low, and one Negligible. These are retained in the report and are not ignored. Examples include findings attributed to Cyrus SASL, GnuPG, util-linux, and SQLite. Debian currently marks several of these Trixie issues as `<no-dsa>` / minor, which is not the same as a claim that the underlying package is patched. They require package-level and feature-level review before any acceptance.

## 5. Status of the five previously reviewed CVEs

| CVE | Trixie Grype result | Evaluation |
|---|---|---|
| CVE-2025-7458 (SQLite) | No match in the Trixie image reports | Resolved for this specific CVE by the Trixie package version. Other SQLite CVEs remain. |
| CVE-2026-5450 (glibc) | No match in the Trixie image reports | Resolved for this specific CVE by the Trixie glibc package version. |
| CVE-2026-151128 (Module::Load) | Still reported in the PostgreSQL image and as package-level Perl matches in backend images | PostgreSQL contains Module::Load 0.36, below 0.40. Backend matches are not confirmed module exposure: the module is unavailable there and there are no Python call sites. Keep the raw Grype findings. |
| CVE-2026-151129 (Module::Load) | Same pattern as above | Same assessment. The module remains present in PostgreSQL; the backend package attribution is not evidence that Module::Load can be imported there. |
| CVE-2026-6653 (libxml2) | Still reported against libxml2 in PostgreSQL | Not resolved by Trixie. The runtime role still has XML helper execution privilege and the benign XML expression probes succeed. |

### Additional SQLite exposure after the migration

The specific Bookworm finding CVE-2025-7458 is gone, but Trixie's `libsqlite3-0 3.46.1-7+deb13u2` is still reported for several later SQLite issues. For example, Grype reports CVE-2026-119373, CVE-2026-119374, and CVE-2026-119379 as High package findings across the Debian images. The Debian tracker lists these as vulnerable in Trixie (no DSA); CVE-2026-119374 is explicitly marked vulnerable in Trixie despite being fixed for Bookworm.

Some SQLite advisories depend on particular build features, extensions, SQL behavior, database files, or command-line tooling. This evaluation did not establish the presence or reachability of every affected feature. The project-level production boundary remains unchanged: API and Worker use PostgreSQL and do not accept arbitrary SQLite SQL or database-file imports. Do not treat that boundary as a reason to suppress package findings.

## 6. Artifacts

For Run #122:

- SBOM artifact: `m0a-container-sboms-d4a880745bf3ef7dfb5aa18b5ea383fa6e90a42f`
  - Artifact ID: `17330188539`
  - SHA-256: `9cb057fbb5e1cae7dda9e51ac620de62c10be77dbdf24a30f295b18b752b0356`
- Grype reports: `m0a-container-vulnerability-reports-d4a880745bf3ef7dfb5aa18b5ea383fa6e90a42f`
  - Artifact ID: `17330525978`
  - SHA-256: `8e8ba1d23530559af28b51cb5fd546ed7b6fbc05a94a937e2c27fc2bfb6a5146`

Bookworm comparison source:

- Run #115 vulnerability reports artifact ID: `17328876807`
- SHA-256: `ef9d8b4c1952d9aad7bbf331c19d81f84a14967d015e659a49a78bc6c19831ce`

## 7. Recommendation

**Do not merge this branch or switch M0a production images yet.**

The Trixie migration is technically compatible with the tested M0a deployment paths and clearly reduces the overall Grype inventory. It resolves the two targeted Bookworm CVEs, but it does not close the remaining three Critical CVEs. It also surfaces nine CVE IDs not present in the baseline scan, including seven High Grype classifications. Several new findings have Debian `no-dsa` notes and require applicability analysis rather than automatic package removal or ignore rules.

Before an owner acceptance decision:

1. Resolve or formally accept the remaining PostgreSQL Module::Load and libxml2 findings.
2. Review the seven newly observed High CVE IDs against Debian tracker status, package configuration, and actual runtime reachability.
3. Review SQLite build options and affected extension/CLI feature availability; retain the current no-arbitrary-SQL production boundary.
4. Run a final vulnerability comparison against the then-current Grype database, because this report is a dated snapshot.

The branch remains an evaluation experiment only. The baseline M0a branch and its project state are unchanged.
