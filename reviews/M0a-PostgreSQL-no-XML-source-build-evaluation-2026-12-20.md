# M0a PostgreSQL 18.7 No-XML Source-Build Evaluation

**Evaluation date:** 2026-12-20  
**Status:** Technically validated in CI; evaluation branch only; not production-approved.  
**Branch:** `eval/postgres18-no-xml-trixie`  
**Validated code commit:** `6dde8745bbf866d8f5787e7e8e88ce26767254e6`  
**M0a baseline branch:** `fix/m0a-nginx-alpine-security`  
**M0a baseline commit:** `df880b8d496e497b4fdd8d307688b407815cb139`

## 1. Executive result

The custom PostgreSQL 18.7 image built from the official PostgreSQL source archive with SQL/XML disabled. The final image contains no libxml2 or libxslt runtime package and the PostgreSQL server binary does not link to either library. The application runtime images also no longer contain Python's `_sqlite3` extension.

The full validation workflow succeeded:

- Python Quality & Security: **13/13 steps**
- PostgreSQL Integration: **16/16 steps**
- Compose Smoke: **26/26 steps**

Run: [GitHub Actions #145](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50544852769)

This is a successful compatibility/security experiment, not an owner acceptance of M0a and not approval to deploy or merge the image.

## 2. PostgreSQL source build

The evaluation builds PostgreSQL **18.7** from the official source tarball:

- Source: `postgresql-18.7.tar.bz2`
- Pinned SHA-256: `441dfae4280cae3e0425e5f876f80559fb0731c140f1aae22b3e5a54d0411bfd`
- Builder base: `debian:trixie-slim`
- Final runtime base: `postgres:18.7-trixie`

Key configure profile:

- `--without-libxml`
- No `--with-libxslt`
- No `--with-perl`
- No `--with-llvm` (therefore PostgreSQL JIT/LLVM support is not built)

The build retains the selected core capabilities required by the current project, including OpenSSL, GSSAPI, LDAP, ICU, libcurl, liburing, LZ4, Zstandard, NUMA, PAM, SELinux, systemd and UUID support.

The final stage overlays the source-built `/usr/local` PostgreSQL 18.7 installation onto the official Trixie runtime base, verifies the version and configure options, updates the dynamic linker configuration, removes the PGDG server packages and removes optional XML/Perl runtime packages.

### XML behavior

The PostgreSQL catalog may still contain the XML helper function as a stub entry. The evaluation therefore does not rely on catalog absence as the security criterion. Under `app_runtime`, CI verifies that all three functional probes fail:

- Calling `xml_is_well_formed_document`
- Executing `XMLPARSE(DOCUMENT ...)`
- Casting XML text to the PostgreSQL XML type

Additionally:

- `pg_config --configure` reports `--without-libxml`.
- The `postgres` executable has no dynamic link to `libxml2` or `libxslt`.
- Runtime packages `libxml2` and `libxslt1.1` are absent.

This removes the libxml2 parser implementation from the database server image rather than attempting to restrict only SQL privileges.

### Perl behavior

- `Module::Load.pm` is absent from the PostgreSQL image.
- The Perl command/runtime is not available in the final database image.
- PL/Perl and PL/PerlU are unavailable as PostgreSQL extensions.
- The application and migration source trees have no Module::Load call sites.

The Debian `perl-base` package remains in the minimal runtime OS and is still matched by Grype, as described in section 5. The vulnerable Module::Load module file itself is not present.

## 3. Python production images and SQLite

The production backend Dockerfile now:

- Removes Python's `_sqlite3` extension after installing the runtime requirements.
- Verifies that `import sqlite3` fails in the final image.
- Copies only `backend/app`, `backend/migrations` and `backend/alembic.ini`.
- Excludes the test tree from production images.

Live Compose checks confirm:

- API and Worker use PostgreSQL with role `app_runtime`.
- The one-shot migration container uses PostgreSQL with role `app_migrator`.
- API, Migrate and Worker images cannot import `_sqlite3`.

### Why `libsqlite3-0` remains

The system package `libsqlite3-0 3.46.1-7+deb13u2` remains in the Trixie images. The dependency chain includes `util-linux` and `liblastlog2-2`; attempting to purge the SQLite shared library causes APT dependency resolution to remove required system packages. The experiment deliberately does not force-remove OS packages or corrupt Debian's dependency state.

The PostgreSQL server executable is not linked to `libsqlite3`. The application-facing Python SQLite binding is absent, but package-level SQLite findings remain open because the shared OS library is still installed.

## 4. Runtime and deployment validation

Run #145 succeeded across the full CI pipeline:

- PostgreSQL 18.7 source build and runtime startup.
- PostgreSQL role bootstrap and role separation.
- Alembic migration as `app_migrator`.
- PostgreSQL role, concurrency and audit integration tests.
- Debian Trixie package floors:
  - `libc-bin` and `libc6` at least `2.41-12+deb13u6`
  - `libsqlite3-0` at least `3.46.1-7+deb13u2`
- SQL/XML functional probes under `app_runtime`.
- Module::Load and PL/Perl absence checks.
- GnuPG TPM2 daemon package/executable absence.
- Cyrus SASL DIGEST-MD5 plugin absence.
- Linux process capability checks: effective capabilities zero and `NoNewPrivs=1`; the container cannot write `/sys/fs/cgroup/cgroup.procs`.
- No `X-mount.*` configuration in the container `/etc/fstab`.
- Compose network isolation, HTTPS readiness and first-admin setup.
- Offline image export, removal from the Docker daemon, reload, and deployment using `--pull never --no-build`.
- SPDX SBOM generation and Grype scanning for all five deployment images.

## 5. Grype comparison with the Trixie baseline

The comparison uses the same Grype version and database:

- Grype: `v0.122.1`
- Vulnerability database: `v6.1.11`
- Database build time: `2026-12-19T06:18:18Z`
- Five deployment images in each scan.
- Zero ignored findings in both scans.

| Metric | Trixie baseline | PostgreSQL no-XML |
|---|---:|---:|
| Raw package/advisory matches | 978 | 918 |
| Unique CVE IDs | 161 | 137 |
| Unique package-vulnerability findings | 397 | 337 |
| Unique Critical CVEs | 3 | 2 |
| Unique High CVEs | 32 | 26 |
| Unique Medium CVEs | 60 | 53 |
| Unique Low CVEs | 14 | 10 |
| Unique Negligible CVEs | 52 | 46 |
| Ignored findings | 0 | 0 |

The custom image removes **24 CVE IDs** from the Trixie baseline and introduces **zero new CVE IDs** in this scan. The removed matches were confined to packages removed from the final PostgreSQL image: libxml2, libxslt1.1 and libLLVM19.

The removed IDs are:

`CVE-2015-9019`, `CVE-2024-7883`, `CVE-2025-10911`, `CVE-2025-11731`, `CVE-2026-11979`, `CVE-2026-13573`, `CVE-2026-13574`, `CVE-2026-137067`, `CVE-2026-137068`, `CVE-2026-137069`, `CVE-2026-137072`, `CVE-2026-137073`, `CVE-2026-137074`, `CVE-2026-137075`, `CVE-2026-137082`, `CVE-2026-6653`, `CVE-2026-74860`, `CVE-2026-76781`, `CVE-2026-86138`, `CVE-2026-86140`, `CVE-2026-86141`, `CVE-2026-86142`, `CVE-2026-86143`, `CVE-2026-86144`.

### Previously reviewed CVEs

| CVE | Result in no-XML scan | Assessment |
|---|---|---|
| CVE-2026-6653 (libxml2) | No match | Removed from the PostgreSQL image; XML parser operations fail and the server has no libxml2 linkage. |
| CVE-2026-151128 (Module::Load) | Still Critical | Grype matches `perl-base 5.40.1-6+deb13u1` as an exact indirect source-package match. Module::Load.pm and the Perl runtime are absent. Keep the finding visible; do not ignore it. |
| CVE-2026-151129 (Module::Load) | Still Critical | Same `perl-base` attribution pattern. The affected Module::Load module file is absent. Keep visible; do not ignore. |
| CVE-2025-7458 (SQLite) | No match | Resolved for this specific CVE by the Trixie package version. |
| CVE-2026-5450 (glibc) | No match | Resolved for this specific CVE by the Trixie glibc package version. |

### Remaining package findings that need review

The no-XML scan still contains 26 unique High CVE IDs. Relevant groups include:

- **SQLite:** CVE-2026-119373, CVE-2026-119374, CVE-2026-119379, CVE-2026-119586, CVE-2026-154739 and CVE-2026-154740 on `libsqlite3-0`. The Python extension is absent from production images, but the OS shared library remains as a system dependency. These package findings remain Open.
- **Cyrus SASL:** CVE-2026-107161 remains matched to `libsasl2-2` and `libsasl2-modules-db` in the PostgreSQL image. The optional `libsasl2-modules` package and DIGEST-MD5 plugin are absent. The finding remains visible; no ignore rule was added.
- **GnuPG:** CVE-2026-24882 remains matched to GnuPG packages. The affected `tpm2daemon` executable/package is absent from the image. Keep the source-package finding visible pending a formal package applicability review.
- **util-linux:** CVE-2026-76642 and CVE-2026-78408/78409/78410 remain matched to util-linux packages. CI found no `X-mount.*` fstab configuration, zero effective Linux capabilities and `NoNewPrivs=1`. These facts reduce the tested runtime exposure but do not remove the package findings.
- Other High findings remain on ncurses, GCC/libstdc++, Kerberos, glibc, libacl and perl-base. They have not all received a separate applicability review.

The two remaining unique Critical IDs are CVE-2026-151128 and CVE-2026-151129, both attributed to `perl-base`. There are no Grype ignore rules.

## 6. SBOM and scan artifacts

Run #145:

- **SPDX/Syft SBOM artifact**
  - Artifact ID: `17332069453`
  - SHA-256: `a96cec6abdff6b9d7b24676bd8a66bd1684c145e3768b168bd7afd8acf5414ec`
- **Grype vulnerability reports artifact**
  - Artifact ID: `17332926555`
  - SHA-256: `bbcd372fa9c8971fe0b714f09702d7bfa70d3e330101cc4526ed32b8729ae0df`

The SBOM contains 142 package artifacts for the custom PostgreSQL image and identifies the source-built executable as a generic `postgresql 18.7` binary at `/usr/local/bin/postgres`. The final PostgreSQL image digest observed in this run is:

`sha256:777eec3361f6091ccf235f4c08950c313ac6727a3945ad6ea0693ab9f7098a0d`

Trixie comparison run: [Run #126](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50541165159).  
No-XML validation run: [Run #145](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50544852769).

## 7. Trade-offs and production blockers

This build changes the optional PostgreSQL feature profile. Before adoption, the owner must explicitly accept that SQL/XML, XSLT, PL/Perl and JIT/LLVM are not provided by this image. The current M0a tests do not require these features, but future customer extensions may.

The source build also introduces additional maintenance obligations:

1. Pin the builder and final base images by digest; the evaluation currently uses mutable Trixie tags.
2. Add upstream source signature verification in addition to the pinned source SHA-256.
3. Maintain a documented PostgreSQL source-build and security-update process.
4. Keep an eye on upstream PostgreSQL security releases because the server binary is built from source rather than installed as a Debian package. Syft does identify the custom binary, but distro package matching alone is not sufficient for PostgreSQL server CVE coverage.
5. Review the remaining Critical perl-base matches and the 26 High IDs. Do not silence them with ignore rules.
6. Decide whether the product requires any SQL/XML, XSLT, PL/Perl or JIT functionality before accepting this image profile.

## 8. Recommendation

**Do not merge this branch or change the M0a production image yet.**

The no-XML PostgreSQL 18.7 build is compatible with the tested M0a database and deployment paths and removes the libxml2 Critical finding from the final image. It also removes 24 CVE IDs relative to the Trixie baseline without introducing new IDs in this scan.

However, two Critical package-attribution findings remain on `perl-base`, SQLite and other High package findings remain, and the custom source-build maintenance/security process needs formal ownership and digest/signature hardening. The result is therefore a strong candidate for owner review, not an accepted production image.

The original M0a branch remains unchanged at `df880b8d496e497b4fdd8d307688b407815cb139`. No branch was merged and no finding was ignored.
