# Industrial Digital Twin Platform

Private GitHub repository for the Industrial Digital Twin Platform.

## Repository bootstrap status

**This repository is not yet populated with the application source baseline.** The current default branch contains only this bootstrap README. The source archive and its 84 files have not been imported into GitHub.

Repository: https://github.com/kmdxl/industrial-digital-twin-platform

A staging branch has been created:
- `baseline/import-reviewed-v0.5`

It is based on the initial repository commit and is reserved for importing the reviewed project baseline. Do not begin M0a implementation work from this repository until the actual source tree, documentation, tests, and CI workflow have been imported and verified.

## Project baseline to import

The reviewed project archive is:
`industrial-digital-twin-platform-M0a-independent-review-2026-11-24.zip`

The intended import contains:
- Backend application and Alembic migration
- PostgreSQL role bootstrap and Docker Compose deployment
- Frontend assets
- Tests and host scripts
- Approved project documentation, ADR/DEC records, and M0a review reports
- GitHub Actions CI workflow

The archive must be inspected before import. Do not include `.env`, real credentials, private TLS keys, local databases, caches, or generated runtime secrets.

## Engineering status (before repository import)

- M0a: **In Progress**, not Accepted.
- Latest reported local suite: **34 passed, 1 skipped**; PostgreSQL integration was skipped because the required test database URLs were unavailable.
- Docker Compose runtime and offline installation have not been verified.
- SBOM, dependency vulnerability audit, and Ruff have not yet been verified.
- A FastAPI dependency security advisory is recorded in the M0a independent engineering review and must be investigated before acceptance.
- M0b has not started.

These are handoff facts from the pre-import review, not newly executed GitHub CI results.

## Team workflow after import

1. Keep `main` as the reviewed baseline branch.
2. Implementation work takes place on dedicated branches and is submitted through Pull Requests.
3. Do not claim CI, PostgreSQL, Docker, or offline-installation success without actual run evidence.
4. Do not change approved architecture or scope without owner approval.
5. Do not begin M0b before the owner accepts M0a.

## Required next step

Import and verify the full reviewed source archive. Only after the import is complete should the team establish `claude/m0a-closure` from the populated baseline and continue M0a closure work.
