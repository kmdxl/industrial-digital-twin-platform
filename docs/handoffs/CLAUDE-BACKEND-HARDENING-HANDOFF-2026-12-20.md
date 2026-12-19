# Claude Task: Backend Image SUID Hardening

## Important: no GitHub or repository access

You do not have access to the GitHub repository or the user's local filesystem. Work only from the exact source-file contents included below. Do not claim to have inspected the real Docker image, run Docker, run tests, or verified GitHub Actions unless the user separately provides such evidence.

Return a proposed patch only. Do not claim that files have been changed in the repository.

## Project and baseline

Repository: `kmdxl/industrial-digital-twin-platform`
Target branch: `feature/mvp-demo-slice`
Source snapshot commit: `fa0e1290e57b1d0ecdd43e97f3e4ec9eb5ef1790`

The source files below were fetched directly from that commit. Their blob SHAs are:
- `deploy/backend.Dockerfile`: `22bd98d61c0db653eb5fd66b9399672f9cba31db`
- `backend/tests/test_deployment_contract.py`: `7a8486187e25f7b7e7e887727022c211783f5a74`
- `.github/workflows/ci.yml`: `b3949b55846d506df1d9a1f25a3ed1e00d35c747`

## Objective

Propose a narrowly-scoped change to remove only the setuid bit from `/usr/bin/mount` in the Bookworm backend image, if that file exists, and add regression coverage.

The setuid bit was observed in the separate Debian Trixie evaluation. Its presence and mode in the Bookworm image have NOT yet been established. The Dockerfile uses `python:3.13.18-slim-bookworm`. The app and scripts do not invoke mount. Compose applies `no-new-privileges:true` to backend services and runs them as a non-root user.

## Required design

1. In `deploy/backend.Dockerfile`, conditionally inspect `/usr/bin/mount`; if it exists, remove only the setuid bit, not execute permissions or other mode bits.
2. Add a build-time assertion that fails if the setuid bit remains when the file exists. Handle the file-absent case safely.
3. Add a focused test in `backend/tests/test_deployment_contract.py` that verifies the Dockerfile includes the intended conditional hardening and fail-closed assertion. Do not overfit tests to arbitrary whitespace.
4. In `.github/workflows/ci.yml`, add a runtime assertion after backend images are built for `api`, `worker`, and `migrate`. It must inspect the actual image filesystem, not just the Dockerfile text. For each service, assert that `/usr/bin/mount` is absent or present without SUID. Make the diagnostic output clear.
5. Avoid checking only running service containers if the migration container has already exited; inspecting the service image directly is acceptable and preferred.
6. Do not remove other SUID binaries, packages, capabilities, or utilities.
7. Do not change Bookworm to Trixie and do not touch unrelated services or security findings.
8. Do not start Factory Model (M1) or implement other roadmap work.

## Output format

Return:
- A unified Git diff covering only the three supplied files.
- A short explanation of how the conditional behavior handles an absent file.
- Any potential issues with the proposed shell/Dockerfile syntax.
- A test plan with exact commands and CI assertions still required.

Do not fabricate test results. State explicitly that image inspection, test execution, and GitHub Actions must be performed after the patch is applied to the actual repository.

Wait for the owner/ChatGPT review before any additional work.

---

# Source files


## FILE: deploy/backend.Dockerfile

```
FROM python:3.13.18-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY backend/requirements.txt /app/requirements.txt
RUN apt-get update \
    && apt-get upgrade --yes --no-install-recommends \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --no-cache-dir --requirement /app/requirements.txt \
    && groupadd --system --gid 10001 idtp \
    && useradd --system --uid 10001 --gid idtp --home-dir /nonexistent --shell /usr/sbin/nologin idtp

COPY --chown=10001:10001 backend /app/backend
WORKDIR /app/backend
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]

```

## FILE: backend/tests/test_deployment_contract.py

```
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

NGINX_BASE_DIGEST = "sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce"
NGINX_BASE_IMAGE = f"nginx:1.30-alpine@{NGINX_BASE_DIGEST}"
NGINX_IMAGE_TAG = "idtp-nginx:1.30-alpine-security1"


def test_compose_pins_runtime_images_and_persists_postgres_18_data_root():
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    postgres_dockerfile = (ROOT / "deploy/postgres.Dockerfile").read_text(encoding="utf-8")
    assert "idtp-postgres:18.7-bookworm-security1" in compose
    assert "FROM postgres:18.7-bookworm" in postgres_dockerfile
    assert NGINX_IMAGE_TAG in compose
    assert "idtp_pgdata:/var/lib/postgresql\n" in compose
    assert "idtp_pgdata:/var/lib/postgresql/data" not in compose
    assert "internal: true" in compose
    assert "postgresql+psycopg://app_runtime:" in compose
    assert "postgresql+psycopg://app_migrator:" in compose


def test_postgres_security_image_updates_only_verified_packages_and_keeps_server_version():
    dockerfile = (ROOT / "deploy/postgres.Dockerfile").read_text(encoding="utf-8")
    assert "--only-upgrade" in dockerfile
    assert "apt-get upgrade" not in dockerfile
    assert "postgres --version" in dockerfile
    required_package_floors = (
        "libpam-modules '1.5.2-6+deb12u3'",
        "libpam-modules-bin '1.5.2-6+deb12u3'",
        "libpam-runtime '1.5.2-6+deb12u3'",
        "libpam0g '1.5.2-6+deb12u3'",
        "login '1:4.13.1+dfsg1-0+deb12u1'",
        "passwd '1:4.13.1+dfsg1-0+deb12u1'",
        "zlib1g '1:1.2.13.dfsg-1+deb12u1'",
    )
    for package_floor in required_package_floors:
        assert package_floor in dockerfile


def test_offline_export_pulls_upstream_nginx_base_before_building_local_images():
    exporter = (ROOT / "scripts/export-offline-images.sh").read_text(encoding="utf-8")
    pull_base = 'docker pull "$NGINX_BASE_IMAGE"'
    build_all = "docker compose --env-file .env build"
    assert f"NGINX_BASE_IMAGE='{NGINX_BASE_IMAGE}'" in exporter
    assert pull_base in exporter
    assert build_all in exporter
    assert exporter.index(pull_base) < exporter.index(build_all)
    # The derived proxy and all other services are built locally; Compose never pulls them.
    assert "docker compose --env-file .env pull" not in exporter
    assert "pull proxy" not in exporter
    # The final locally built Nginx image must be in the manifest that feeds docker save.
    assert f"grep -Fxq '{NGINX_IMAGE_TAG}' \"$OUT/images.txt\"" in exporter
    assert 'config --images | sort -u > "$OUT/images.txt"' in exporter
    assert 'docker save --output "$OUT/idtp-images.tar"' in exporter
    assert 'sha256sum "$OUT/idtp-images.tar" > "$OUT/idtp-images.tar.sha256"' in exporter


def test_proxy_is_a_locally_built_nginx_image_with_unchanged_runtime_contract():
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    start = compose.index("  proxy:\n")
    end = compose.index("\nnetworks:\n", start)
    proxy = compose[start:end]
    assert f"    image: {NGINX_IMAGE_TAG}\n" in proxy
    assert "image: nginx:1.30-alpine" not in compose
    assert "    build:\n      context: .\n      dockerfile: deploy/nginx.Dockerfile\n" in proxy
    assert '"${IDTP_HTTPS_PORT:-8443}:8443"' in proxy
    assert "./deploy/nginx/default.conf:/etc/nginx/conf.d/default.conf:ro" in proxy
    assert "./deploy/tls:/etc/nginx/tls:ro" in proxy
    assert "./web:/srv/web:ro" in proxy
    assert "condition: service_healthy" in proxy
    assert "read_only: true" in proxy
    for tmpfs_path in ("- /tmp", "- /var/cache/nginx", "- /var/run"):
        assert tmpfs_path in proxy
    assert "no-new-privileges:true" in proxy
    assert "- idtp-private" in proxy and "- idtp-edge" in proxy


def test_nginx_security_image_pins_base_and_keeps_nginx_and_alpine_lines():
    dockerfile = (ROOT / "deploy/nginx.Dockerfile").read_text(encoding="utf-8")
    exporter = (ROOT / "scripts/export-offline-images.sh").read_text(encoding="utf-8")
    from_lines = [line for line in dockerfile.splitlines() if line.startswith("FROM ")]
    assert from_lines == [f"FROM {NGINX_BASE_IMAGE}"]
    assert f"NGINX_BASE_IMAGE='{NGINX_BASE_IMAGE}'" in exporter
    assert "NGINX_VERSION:-}\" = '1.30.9'" in dockerfile
    assert "*'nginx/1.30.9'*) ;;" in dockerfile
    assert "case \"$alpine_release\" in" in dockerfile
    assert "3.24.*) ;;" in dockerfile
    assert "nginx -t;" in dockerfile


def test_nginx_security_image_upgrades_only_verified_packages_with_apk_version_floors():
    dockerfile = (ROOT / "deploy/nginx.Dockerfile").read_text(encoding="utf-8")
    assert "apk upgrade" not in dockerfile
    assert "apk add --no-cache --upgrade" in dockerfile
    start = dockerfile.index("apk add --no-cache --upgrade")
    add_command = dockerfile[start: dockerfile.index(";", start)]
    assert re.findall(r"'([^']+)'", add_command) == [
        "busybox>=1.37.0-r34",
        "busybox-binsh>=1.37.0-r34",
        "zlib>=1.4-r0",
    ]
    assert "ssl_client" not in add_command
    assert 'apk version -t "$actual" "$minimum"' in dockerfile
    for package_floor in (
        "check_package_version busybox '1.37.0-r34';",
        "check_package_version busybox-binsh '1.37.0-r34';",
        "check_package_version zlib '1.4-r0';",
    ):
        assert package_floor in dockerfile
    assert "rm -rf /var/cache/apk/*" in dockerfile



def test_only_proxy_publishes_a_host_port():
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    assert "  proxy:\n" in compose
    assert '"${IDTP_HTTPS_PORT:-8443}:8443"' in compose
    for service in ("db", "migrate", "api", "worker"):
        block_start = compose.index(f"  {service}:\n")
        next_service = compose.find("\n  ", block_start + 4)
        block = compose[block_start: next_service if next_service != -1 else len(compose)]
        assert "ports:" not in block, f"{service} must not publish a host port"


def test_backend_container_is_non_root_and_read_only_in_compose():
    dockerfile = (ROOT / "deploy/backend.Dockerfile").read_text(encoding="utf-8")
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    assert "USER 10001:10001" in dockerfile
    assert compose.count("read_only: true") >= 3
    assert compose.count("no-new-privileges:true") >= 4


def test_api_trusts_real_ip_only_when_explicitly_behind_the_proxy():
    config = (ROOT / "backend/app/config.py").read_text(encoding="utf-8")
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    assert "trusted_proxy_header: bool = False" in config
    assert 'trusted_proxy_header=_bool_env("IDTP_TRUSTED_PROXY_HEADER", False)' in config
    assert 'IDTP_TRUSTED_PROXY_HEADER: "true"' in compose


def test_frontend_has_no_external_runtime_assets_or_cdn_references():
    html = (ROOT / "web/index.html").read_text(encoding="utf-8")
    js = (ROOT / "web/assets/app.js").read_text(encoding="utf-8")
    css = (ROOT / "web/assets/app.css").read_text(encoding="utf-8")
    assert 'dir="rtl"' in html
    assert 'href="https://' not in html and 'src="https://' not in html
    assert "https://" not in js
    assert "https://" not in css
    assert 'src="/assets/app.js"' in html
    assert 'href="/assets/app.css"' in html


def test_audit_privilege_boundary_is_declared_in_init_sql_and_migration():
    roles_sql = (ROOT / "deploy/postgres-init/001-roles.sql").read_text(encoding="utf-8")
    migration = next((ROOT / "backend/migrations/versions").glob("*.py")).read_text(encoding="utf-8")
    assert "CREATE ROLE app_owner NOLOGIN" in roles_sql
    assert "GRANT app_owner TO app_migrator" in roles_sql
    assert "app_runtime" in roles_sql and "app_backup" in roles_sql and "app_maintenance" in roles_sql
    assert "REVOKE UPDATE, DELETE, TRUNCATE ON TABLE audit_log FROM app_runtime" in migration
    assert "trg_audit_log_no_update_delete" in migration


def test_worker_is_deliberately_idle_until_m2():
    worker = (ROOT / "backend/app/worker.py").read_text(encoding="utf-8")
    assert "job queue execution is scheduled for M2" in worker
    assert "app_runtime" in (ROOT / "compose.yaml").read_text(encoding="utf-8")

```

## FILE: .github/workflows/ci.yml

```
name: M0a validation

on:
  push:
  pull_request:
  workflow_dispatch:

permissions:
  contents: read

jobs:
  python-quality-security:
    runs-on: ubuntu-latest
    env:
      PIP_DISABLE_PIP_VERSION_CHECK: "1"
      PYTHONDONTWRITEBYTECODE: "1"
    steps:
      - uses: actions/checkout@v6
      - uses: actions/setup-python@v6
        with:
          python-version: "3.13.18"
          cache: pip
          cache-dependency-path: backend/requirements*.txt
      - name: Install pinned Python dependencies
        working-directory: backend
        run: python -m pip install --requirement requirements-dev.txt
      - name: Compile Python source
        run: python -m compileall -q backend/app backend/migrations backend/tests scripts
      - name: Run SQLite application and deployment-contract tests
        working-directory: backend
        run: python -m pytest -q tests/test_identity_security.py tests/test_deployment_contract.py
      - name: Enforce minimum patched FastAPI security version
        run: python scripts/check_fastapi_security_floor.py
      - name: Audit runtime dependencies against the PyPA advisory database
        run: pip-audit --strict --vulnerability-service pypi --requirement backend/requirements.txt
      - name: Audit runtime dependencies against OSV
        run: pip-audit --strict --vulnerability-service osv --requirement backend/requirements.txt
      - name: Lint Python source
        working-directory: backend
        run: ruff check app migrations tests ../scripts/check_fastapi_security_floor.py

  postgres-integration:
    runs-on: ubuntu-latest
    env:
      APP_MIGRATOR_PASSWORD: ci-migrator-password-not-for-production
      APP_RUNTIME_PASSWORD: ci-runtime-password-not-for-production
      APP_BACKUP_PASSWORD: ci-backup-password-not-for-production
      APP_MAINTENANCE_PASSWORD: ci-maintenance-password-not-for-production
      PIP_DISABLE_PIP_VERSION_CHECK: "1"
      PYTHONDONTWRITEBYTECODE: "1"
    steps:
      - uses: actions/checkout@v6
      - uses: actions/setup-python@v6
        with:
          python-version: "3.13.18"
          cache: pip
          cache-dependency-path: backend/requirements*.txt
      - name: Install pinned Python dependencies
        working-directory: backend
        run: python -m pip install --requirement requirements-dev.txt
      - name: Configure Google Artifact Registry Docker Hub cache
        run: bash scripts/configure-ci-docker-mirror.sh
      - name: Validate Docker mirror helper shell syntax
        run: bash -n scripts/configure-ci-docker-mirror.sh
      - name: Start PostgreSQL service container
        shell: bash
        run: |
          docker pull postgres:18.7-bookworm
          docker run --detach --name idtp-postgres \
            --env POSTGRES_DB=idtp \
            --env POSTGRES_USER=idtp_bootstrap \
            --env POSTGRES_PASSWORD=bootstrap-ci-password-only \
            --publish 5432:5432 \
            --health-cmd "pg_isready -U idtp_bootstrap -d idtp" \
            --health-interval 5s \
            --health-timeout 3s \
            --health-retries 20 \
            postgres:18.7-bookworm

          ready=0
          for attempt in $(seq 1 60); do
            health="$(docker inspect --format '{{.State.Health.Status}}' idtp-postgres 2>/dev/null || true)"
            if [ "$health" = "healthy" ]; then
              ready=1
              break
            fi
            if [ "$health" = "unhealthy" ]; then
              docker logs idtp-postgres
              exit 1
            fi
            sleep 2
          done
          if [ "$ready" -ne 1 ]; then
            docker logs idtp-postgres || true
            echo "PostgreSQL did not become healthy within 120 seconds."
            exit 1
          fi
      - name: Initialize PostgreSQL role separation
        shell: bash
        run: |
          container_id="$(docker inspect --format '{{.Id}}' idtp-postgres)"
          test -n "$container_id"
          docker exec -i \
            -e APP_MIGRATOR_PASSWORD="$APP_MIGRATOR_PASSWORD" \
            -e APP_RUNTIME_PASSWORD="$APP_RUNTIME_PASSWORD" \
            -e APP_BACKUP_PASSWORD="$APP_BACKUP_PASSWORD" \
            -e APP_MAINTENANCE_PASSWORD="$APP_MAINTENANCE_PASSWORD" \
            "$container_id" \
            psql -v ON_ERROR_STOP=1 -U idtp_bootstrap -d idtp < deploy/postgres-init/001-roles.sql
      - name: Apply production Alembic migration as app_migrator
        env:
          IDTP_MIGRATION_DATABASE_URL: postgresql+psycopg://app_migrator:ci-migrator-password-not-for-production@127.0.0.1:5432/idtp
        working-directory: backend
        run: alembic -c alembic.ini upgrade head
      - name: Diagnose PostgreSQL migration schema and role context
        env:
          PGPASSWORD: ${{ env.APP_MIGRATOR_PASSWORD }}
        run: |
          psql -h 127.0.0.1 -U app_migrator -d idtp -v ON_ERROR_STOP=1 <<'SQL'
          SELECT session_user, current_user, current_schema(), current_setting('search_path');
          SELECT schemaname, tablename
          FROM pg_tables
          ORDER BY schemaname, tablename;
          SQL
      - name: Run PostgreSQL role, concurrency, and audit integration tests
        env:
          IDTP_POSTGRES_TEST_URL: postgresql+psycopg://app_runtime:ci-runtime-password-not-for-production@127.0.0.1:5432/idtp
          IDTP_MIGRATION_DATABASE_URL: postgresql+psycopg://app_migrator:ci-migrator-password-not-for-production@127.0.0.1:5432/idtp
        working-directory: backend
        run: python -m pytest -q tests/test_postgres_integration.py
      - name: Remove PostgreSQL service container
        if: always()
        run: docker rm --force idtp-postgres 2>/dev/null || true

  compose-smoke:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
      - uses: actions/setup-python@v6
        with:
          python-version: "3.13.18"
      - name: Configure Google Artifact Registry Docker Hub cache
        run: bash scripts/configure-ci-docker-mirror.sh
      - name: Validate Docker mirror helper shell syntax
        run: bash -n scripts/configure-ci-docker-mirror.sh
      - name: Prepare random local credentials and TLS certificate
        run: |
          python scripts/init-env.py
          sh scripts/create-local-tls.sh
      - name: Validate Compose configuration
        run: docker compose --env-file .env config --quiet
      - name: Build and start all M0a services
        run: docker compose --env-file .env up --build --detach
      - name: Verify SQLite is not used by production API or Worker for CVE-2025-7458
        shell: bash
        run: |
          set -Eeuo pipefail

          for service in api worker; do
            docker compose --env-file .env exec --no-TTY "$service" python -c 'import sqlite3; from sqlalchemy.engine import make_url; from app.config import get_settings; settings = get_settings(); url = make_url(settings.database_url); assert settings.environment == "production"; assert url.drivername == "postgresql+psycopg" and url.username == "app_runtime"; print("environment=" + settings.environment + "; driver=" + url.drivername + "; role=" + url.username + "; bundled_sqlite_version=" + sqlite3.sqlite_version)'
          done

      - name: Verify Perl Module::Load exposure boundary for CVE-2026-151128 and CVE-2026-151129
        shell: bash
        run: |
          set -Eeuo pipefail

          echo "=== PostgreSQL image: Module::Load version and file presence ==="
          module_load_version="$(docker compose --env-file .env exec --no-TTY db perl -MModule::Load -e 'print "$Module::Load::VERSION\n"')"
          printf 'postgres_module_load_version=%s\n' "$module_load_version"
          test -n "$module_load_version"
          docker compose --env-file .env exec --no-TTY db test -f /usr/share/perl/5.36.0/Module/Load.pm

          echo "=== PostgreSQL image: PL/Perl extensions are unavailable ==="
          available_plperl="$(
            docker compose --env-file .env exec --no-TTY db sh -ec 'export PGPASSWORD="$POSTGRES_PASSWORD"; exec psql --host 127.0.0.1 --username idtp_bootstrap --dbname idtp --no-psqlrc --tuples-only --no-align' <<'SQL'
          SELECT count(*)
          FROM pg_available_extensions
          WHERE name IN ('plperl', 'plperlu');
          SQL
          )"
          available_plperl="$(printf '%s' "$available_plperl" | tr -d '[:space:]')"
          printf 'available_plperl_extensions=%s\n' "$available_plperl"
          test "$available_plperl" = "0"

          echo "=== Backend images: Module::Load is not importable ==="
          for service in api migrate worker; do
            image_id="$(docker compose --env-file .env images --quiet "$service" | head -n 1)"
            test -n "$image_id"
            docker run --rm --entrypoint sh "$image_id" -ec '
              command -v perl >/dev/null 2>&1
              if perl -MModule::Load -e 1 >/dev/null 2>&1; then
                echo "Module::Load is unexpectedly importable in this backend image." >&2
                exit 1
              fi
              test ! -f /usr/share/perl/5.36.0/Module/Load.pm
            '
            printf '%s: Module::Load unavailable\n' "$service"
          done

          echo "=== Python application source: no Module::Load call sites ==="
          if grep -R -n -E 'Module::Load|load_remote|autoload_remote' backend --include='*.py'; then
            echo "Unexpected Module::Load integration found in backend Python source." >&2
            exit 1
          fi
          echo "backend_python_module_load_references=none"

      - name: Diagnose PostgreSQL XML parser exposure for CVE-2026-6653
        shell: bash
        run: |
          set -Eeuo pipefail

          echo "=== PostgreSQL XML function availability and runtime-role privilege ==="
          docker compose --env-file .env exec --no-TTY db sh -ec 'export PGPASSWORD="$APP_RUNTIME_PASSWORD"; exec psql --host 127.0.0.1 --username app_runtime --dbname idtp --no-psqlrc --set ON_ERROR_STOP=1' <<'SQL'
          SELECT current_user AS database_role,
                 has_function_privilege(
                     current_user,
                     'pg_catalog.xml_is_well_formed_document(text)',
                     'EXECUTE'
                 ) AS can_execute_xml_helper
          \gset
          \echo database_role=app_runtime
          \echo can_execute_xml_helper=:can_execute_xml_helper
          \if :can_execute_xml_helper
          SELECT pg_catalog.xml_is_well_formed_document('<root/>') AS benign_xml_function_probe;
          SELECT XMLPARSE(DOCUMENT '<root/>') IS NOT NULL AS benign_xmlparse_expression_probe;
          SELECT '<root/>'::pg_catalog.xml IS NOT NULL AS benign_xml_cast_probe;
          \else
          \echo "The runtime role cannot execute the XML helper function; parser-expression probes skipped."
          \endif
          SQL
      - name: Verify proxy edge publication and backend isolation
        shell: bash
        run: |
          proxy_id="$(docker compose --env-file .env ps -q proxy)"
          test -n "$proxy_id"
          proxy_networks="$(docker inspect "$proxy_id" --format '{{range $name, $_ := .NetworkSettings.Networks}}{{$name}} {{end}}')"
          case "$proxy_networks" in
            *idtp-private*) ;;
            *) echo "Proxy is missing idtp-private network"; exit 1 ;;
          esac
          case "$proxy_networks" in
            *idtp-edge*) ;;
            *) echo "Proxy is missing idtp-edge network"; exit 1 ;;
          esac

          for service in api db worker migrate; do
            service_id="$(docker compose --env-file .env ps --all --quiet "$service")"
            test -n "$service_id"
            networks="$(docker inspect "$service_id" --format '{{range $name, $_ := .NetworkSettings.Networks}}{{$name}} {{end}}')"
            case "$networks" in
              *idtp-private*) ;;
              *) echo "$service is missing idtp-private network"; exit 1 ;;
            esac
            case "$networks" in
              *idtp-edge*) echo "$service unexpectedly joined idtp-edge"; exit 1 ;;
            esac
          done

          published_port="$(docker compose --env-file .env port proxy 8443)"
          printf 'Published HTTPS endpoint(s):\n%s\n' "$published_port"
          test -n "$published_port"
      - name: Smoke-test HTTPS, API readiness, and first-run setup
        shell: bash
        run: |
          ready=0
          for attempt in $(seq 1 60); do
            if curl --silent --insecure --fail https://127.0.0.1:8443/health/ready >/dev/null; then
              ready=1
              break
            fi
            sleep 2
          done
          if [ "$ready" -ne 1 ]; then
            docker compose --env-file .env ps
            echo "=== Host TCP check for HTTPS port 8443 ==="
            timeout 5 bash -c '</dev/tcp/127.0.0.1/8443' && echo "TCP connection succeeded" || echo "TCP connection failed"
            echo "=== HTTPS/TLS diagnostic ==="
            curl --verbose --insecure --max-time 10 https://127.0.0.1:8443/health/ready || true
            echo "=== Effective Nginx configuration ==="
            docker compose --env-file .env exec --no-TTY proxy nginx -T 2>&1 || true
            echo "=== Proxy, API, and database logs ==="
            docker compose --env-file .env logs --no-color proxy api db || true
            exit 1
          fi
          curl --silent --show-error --insecure --fail --max-time 15 https://127.0.0.1:8443/health/ready

          root_body="$RUNNER_TEMP/idtp-root-response.txt"
          root_status="$(curl --silent --show-error --insecure --output "$root_body" --write-out '%{http_code}' --max-time 15 https://127.0.0.1:8443/)"
          echo "Root endpoint HTTP status: $root_status"
          head -c 1000 "$root_body" || true
          test "$root_status" = "200"
          grep -q 'Industrial Digital Twin Platform' "$root_body"

          setup_token="$(docker compose --env-file .env exec --no-TTY api python -m app.cli issue-setup-token | tail -n 1)"
          test -n "$setup_token"
          setup_body="$RUNNER_TEMP/idtp-setup-response.json"
          setup_status="$(curl --silent --show-error --insecure --output "$setup_body" --write-out '%{http_code}' --max-time 30 \
            -H 'Content-Type: application/json' \
            -H "X-Setup-Token: $setup_token" \
            -d '{"organization_name":"CI Org","organization_slug":"ci-org","admin_name":"CI Admin","admin_email":"admin@ci.example","password":"CI-Admin-Strong-Password-2026"}' \
            https://127.0.0.1:8443/api/v1/setup/initial-admin)"
          echo "Initial-admin endpoint HTTP status: $setup_status"
          cat "$setup_body"
          test "$setup_status" = "201"
          python -c 'import json,sys; assert json.load(open(sys.argv[1]))["organization_slug"] == "ci-org"' "$setup_body"
      - name: Export, reload, and install from offline image bundle
        shell: bash
        run: |
          set -euo pipefail
          offline_dir="$RUNNER_TEMP/idtp-offline-images"
          sh scripts/export-offline-images.sh "$offline_dir"

          (
            cd "$offline_dir"
            sha256sum --check idtp-images.tar.sha256
            tar -tf idtp-images.tar >/dev/null
            test -s images.txt
          )

          echo "=== Stop the connected deployment and remove its persistent data ==="
          docker compose --env-file .env down --volumes --remove-orphans

          echo "=== Remove every exported image reference from the Docker daemon ==="
          while IFS= read -r image; do
            [ -n "$image" ] || continue
            docker image rm --force "$image"
          done < "$offline_dir/images.txt"

          while IFS= read -r image; do
            [ -n "$image" ] || continue
            if docker image inspect "$image" >/dev/null 2>&1; then
              echo "Image was not removed before offline reload: $image" >&2
              exit 1
            fi
          done < "$offline_dir/images.txt"

          echo "=== Load the deployment images only from the transferred archive ==="
          docker load --input "$offline_dir/idtp-images.tar"

          while IFS= read -r image; do
            [ -n "$image" ] || continue
            docker image inspect "$image" >/dev/null
          done < "$offline_dir/images.txt"

          echo "=== Reinstall without image pulls or Dockerfile builds ==="
          docker compose --env-file .env up --detach --pull never --no-build

          ready=0
          for attempt in $(seq 1 60); do
            if curl --silent --insecure --fail https://127.0.0.1:8443/health/ready >/dev/null; then
              ready=1
              break
            fi
            sleep 2
          done
          if [ "$ready" -ne 1 ]; then
            docker compose --env-file .env ps
            docker compose --env-file .env logs --no-color proxy api db || true
            echo "Offline image-bundle deployment did not become ready." >&2
            exit 1
          fi

          curl --silent --show-error --insecure --fail --max-time 15 \
            https://127.0.0.1:8443/health/ready
          root_body="$RUNNER_TEMP/idtp-offline-root-response.txt"
          root_status="$(curl --silent --show-error --insecure --output "$root_body" \
            --write-out '%{http_code}' --max-time 15 https://127.0.0.1:8443/)"
          test "$root_status" = "200"
          grep -q 'Industrial Digital Twin Platform' "$root_body"

          setup_token="$(docker compose --env-file .env exec --no-TTY api \
            python -m app.cli issue-setup-token | tail -n 1)"
          test -n "$setup_token"
          setup_body="$RUNNER_TEMP/idtp-offline-setup-response.json"
          setup_status="$(curl --silent --show-error --insecure --output "$setup_body" \
            --write-out '%{http_code}' --max-time 30 \
            -H 'Content-Type: application/json' \
            -H "X-Setup-Token: $setup_token" \
            -d '{"organization_name":"Offline CI Org","organization_slug":"offline-ci-org","admin_name":"Offline CI Admin","admin_email":"offline-admin@ci.example","password":"Offline-CI-Strong-Password-2026"}' \
            https://127.0.0.1:8443/api/v1/setup/initial-admin)"
          echo "Offline first-admin endpoint HTTP status: $setup_status"
          test "$setup_status" = "201"
          python -c 'import json,sys; assert json.load(open(sys.argv[1]))["organization_slug"] == "offline-ci-org"' "$setup_body"
      - name: Download pinned Syft
        id: syft
        uses: anchore/sbom-action/download-syft@dfcb83b97731532d72be422cbc51ee64adb6fd56
        with:
          syft-version: v1.57.2
      - name: Generate and validate SPDX and native Syft SBOMs
        shell: bash
        env:
          SYFT_CMD: ${{ steps.syft.outputs.cmd }}
          SYFT_VERSION: v1.57.2
          SYFT_GOLANG_CAPTURE_SYMBOLS: all
          IMAGE_LIST: ${{ runner.temp }}/idtp-offline-images/images.txt
          SBOM_DIR: ${{ runner.temp }}/idtp-sbom
          GIT_COMMIT: ${{ github.sha }}
        run: |
          set -Eeuo pipefail
          test -s "$IMAGE_LIST"
          mkdir -p "$SBOM_DIR"

          while IFS= read -r image; do
            [ -n "$image" ] || continue
            safe_name="$(printf '%s' "$image" | sed 's/[^A-Za-z0-9._-]/_/g')"
            sbom_file="$SBOM_DIR/$safe_name.spdx.json"
            syft_json_file="$SBOM_DIR/$safe_name.syft.json"
            echo "Generating SPDX and native Syft JSON SBOMs for $image"
            "$SYFT_CMD" "$image" --scope squashed \
              --output "spdx-json=$sbom_file" \
              --output "json=$syft_json_file"
            test -s "$sbom_file"
            test -s "$syft_json_file"
          done < "$IMAGE_LIST"

          python - <<'PY'
          import hashlib
          import json
          import os
          import re
          import subprocess
          from pathlib import Path

          image_list = Path(os.environ["IMAGE_LIST"])
          sbom_dir = Path(os.environ["SBOM_DIR"])
          commit = os.environ["GIT_COMMIT"]
          syft_version = os.environ["SYFT_VERSION"]

          images = [
              line.strip()
              for line in image_list.read_text(encoding="utf-8").splitlines()
              if line.strip()
          ]
          if not images:
              raise SystemExit("No deployment images were provided for SBOM generation.")
          if len(images) != len(set(images)):
              raise SystemExit("The deployment image list contains duplicate references.")

          records = []
          for image in images:
              safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", image)
              sbom_path = sbom_dir / f"{safe_name}.spdx.json"
              if not sbom_path.is_file():
                  raise SystemExit(f"Missing SBOM for image: {image}")

              document = json.loads(sbom_path.read_text(encoding="utf-8"))
              packages = document.get("packages")
              if not document.get("spdxVersion", "").startswith("SPDX-"):
                  raise SystemExit(f"Invalid SPDX document version for {image}")
              if not isinstance(packages, list) or not packages:
                  raise SystemExit(f"SBOM contains no packages for {image}")

              syft_json_path = sbom_dir / f"{safe_name}.syft.json"
              if not syft_json_path.is_file():
                  raise SystemExit(f"Missing native Syft JSON for image: {image}")
              syft_document = json.loads(syft_json_path.read_text(encoding="utf-8"))
              syft_artifacts = syft_document.get("artifacts")
              if not isinstance(syft_artifacts, list) or not syft_artifacts:
                  raise SystemExit(f"Native Syft JSON contains no artifacts for {image}")

              go_binary_artifacts = []
              go_symbol_artifacts = []
              go_symbol_count = 0
              for artifact in syft_artifacts:
                  metadata = artifact.get("metadata") or {}
                  if metadata.get("goCompiledVersion"):
                      go_binary_artifacts.append(artifact)
                      symbols = metadata.get("symbols") or {}
                      if isinstance(symbols, dict) and symbols:
                          go_symbol_artifacts.append(artifact)
                          go_symbol_count += sum(
                              len(symbol_names)
                              for symbol_names in symbols.values()
                              if isinstance(symbol_names, list)
                          )

              inspect = subprocess.run(
                  ["docker", "image", "inspect", image],
                  check=True,
                  capture_output=True,
                  text=True,
              )
              image_metadata = json.loads(inspect.stdout)[0]
              license_metadata_packages = sum(
                  1
                  for package in packages
                  if (
                      package.get("licenseDeclared") not in (None, "", "NOASSERTION", "NONE")
                      or package.get("licenseConcluded") not in (None, "", "NOASSERTION", "NONE")
                      or package.get("licenseInfoInFiles")
                  )
              )
              records.append(
                  {
                      "image_reference": image,
                      "image_id": image_metadata["Id"],
                      "repository_digests": image_metadata.get("RepoDigests") or [],
                      "sbom_file": sbom_path.name,
                      "sbom_sha256": hashlib.sha256(sbom_path.read_bytes()).hexdigest(),
                      "syft_json_file": syft_json_path.name,
                      "syft_json_sha256": hashlib.sha256(syft_json_path.read_bytes()).hexdigest(),
                      "syft_json_artifact_count": len(syft_artifacts),
                      "go_binary_package_count": len(go_binary_artifacts),
                      "go_symbol_package_count": len(go_symbol_artifacts),
                      "go_symbol_count": go_symbol_count,
                      "spdx_version": document["spdxVersion"],
                      "package_count": len(packages),
                      "packages_with_license_metadata": license_metadata_packages,
                  }
              )

          manifest = {
              "schema_version": 1,
              "git_commit": commit,
              "sbom_tool": "Anchore Syft",
              "sbom_tool_version": syft_version,
              "format": "SPDX JSON",
              "vulnerability_scan_format": "native Syft JSON",
              "scope": "squashed final image filesystem",
              "golang_symbol_capture": os.environ.get("SYFT_GOLANG_CAPTURE_SYMBOLS", "none"),
              "images": records,
          }
          manifest_path = sbom_dir / "sbom-manifest.json"
          manifest_path.write_text(
              json.dumps(manifest, indent=2, sort_keys=True) + "\n",
              encoding="utf-8",
          )
          print(f"Validated {len(records)} SPDX and native Syft JSON SBOM pairs for commit {commit}.")
          for record in records:
              print(
                  f"{record['image_reference']}: "
                  f"{record['package_count']} SPDX packages; "
                  f"{record['packages_with_license_metadata']} with license metadata; "
                  f"{record['go_binary_package_count']} Go binaries; "
                  f"{record['go_symbol_package_count']} with captured symbols "
                  f"({record['go_symbol_count']} symbols)"
              )
          PY
      - name: Upload container SBOM artifacts
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9
        with:
          name: m0a-container-sboms-${{ github.sha }}
          path: ${{ runner.temp }}/idtp-sbom/
          if-no-files-found: error
          retention-days: 90
      - name: Download pinned Grype
        id: grype
        # Anchore scan-action v7.4.3, pinned to its verified commit; Grype binary version is pinned separately.
        uses: anchore/scan-action/download-grype@11983a512817154c80a9db660c1a184be7513ed6
        with:
          grype-version: v0.122.1
      - name: Scan deployment SBOMs for known vulnerabilities
        shell: bash
        env:
          GRYPE_CMD: ${{ steps.grype.outputs.cmd }}
          GRYPE_VERSION: v0.122.1
          GRYPE_DB_AUTO_UPDATE: "true"
          GRYPE_CHECK_FOR_APP_UPDATE: "false"
          IMAGE_LIST: ${{ runner.temp }}/idtp-offline-images/images.txt
          SBOM_DIR: ${{ runner.temp }}/idtp-sbom
          VULNERABILITY_DIR: ${{ runner.temp }}/idtp-vulnerability-reports
          GIT_COMMIT: ${{ github.sha }}
        run: |
          set -Eeuo pipefail
          test -x "$GRYPE_CMD"
          test -s "$IMAGE_LIST"
          test -s "$SBOM_DIR/sbom-manifest.json"
          mkdir -p "$VULNERABILITY_DIR"

          "$GRYPE_CMD" version --output json > "$VULNERABILITY_DIR/grype-version.json"

          while IFS= read -r image; do
            [ -n "$image" ] || continue
            safe_name="$(printf '%s' "$image" | sed 's/[^A-Za-z0-9._-]/_/g')"
            syft_json_file="$SBOM_DIR/$safe_name.syft.json"
            report_file="$VULNERABILITY_DIR/$safe_name.grype.json"
            test -s "$syft_json_file"
            echo "Scanning native Syft JSON SBOM for $image"
            "$GRYPE_CMD" --output json "sbom:$syft_json_file" > "$report_file"
            test -s "$report_file"
          done < "$IMAGE_LIST"

          "$GRYPE_CMD" db status --output json > "$VULNERABILITY_DIR/grype-db-status.json"

          python - <<'PY'
          import hashlib
          import json
          import os
          import re
          from collections import Counter
          from pathlib import Path

          sbom_dir = Path(os.environ["SBOM_DIR"])
          report_dir = Path(os.environ["VULNERABILITY_DIR"])
          commit = os.environ["GIT_COMMIT"]
          grype_version = os.environ["GRYPE_VERSION"]

          manifest = json.loads((sbom_dir / "sbom-manifest.json").read_text(encoding="utf-8"))
          image_records = manifest.get("images")
          if not isinstance(image_records, list) or not image_records:
              raise SystemExit("SBOM manifest has no image records.")

          expected_images = [
              line.strip()
              for line in Path(os.environ["IMAGE_LIST"]).read_text(encoding="utf-8").splitlines()
              if line.strip()
          ]
          manifest_images = [record.get("image_reference") for record in image_records]
          if len(expected_images) != len(set(expected_images)) or set(expected_images) != set(manifest_images):
              raise SystemExit("The exported image list and SBOM manifest do not match.")

          severity_names = ("critical", "high", "medium", "low", "negligible", "unknown")
          severity_rank = {name: rank for rank, name in enumerate(reversed(severity_names))}
          total_severities = {name: 0 for name in severity_names}
          unique_vulnerabilities = {}
          unique_package_findings = set()
          match_detail_types = Counter()
          matches_with_cpe_fallback = 0
          go_module_match_count = 0
          reports = []

          for image_record in image_records:
              image = image_record["image_reference"]
              safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", image)
              sbom_path = sbom_dir / image_record["sbom_file"]
              syft_json_path = sbom_dir / image_record["syft_json_file"]
              report_path = report_dir / f"{safe_name}.grype.json"
              if not sbom_path.is_file() or not syft_json_path.is_file() or not report_path.is_file():
                  raise SystemExit(f"Missing SPDX SBOM, native Syft JSON, or Grype report for {image}.")
              sbom_sha256 = hashlib.sha256(sbom_path.read_bytes()).hexdigest()
              if sbom_sha256 != image_record.get("sbom_sha256"):
                  raise SystemExit(f"SPDX SBOM checksum mismatch for {image}.")
              syft_json_sha256 = hashlib.sha256(syft_json_path.read_bytes()).hexdigest()
              if syft_json_sha256 != image_record.get("syft_json_sha256"):
                  raise SystemExit(f"Native Syft JSON checksum mismatch for {image}.")

              report = json.loads(report_path.read_text(encoding="utf-8"))
              matches = report.get("matches")
              ignored_matches = report.get("ignoredMatches") or []
              if not isinstance(matches, list) or not isinstance(ignored_matches, list):
                  raise SystemExit(f"Grype report has an invalid match structure for {image}.")

              severities = {name: 0 for name in severity_names}
              image_vulnerability_ids = set()
              for match in matches:
                  vulnerability = match.get("vulnerability") or {}
                  artifact = match.get("artifact") or {}
                  vulnerability_id = str(vulnerability.get("id") or "").strip()
                  if not vulnerability_id or not artifact.get("name") or not artifact.get("version"):
                      raise SystemExit(f"Grype match is missing a vulnerability ID or package identity for {image}.")

                  severity = str(vulnerability.get("severity") or "unknown").strip().lower()
                  if severity not in severities:
                      severity = "unknown"
                  severities[severity] += 1
                  total_severities[severity] += 1
                  image_vulnerability_ids.add(vulnerability_id)

                  current = unique_vulnerabilities.get(vulnerability_id)
                  if current is None or severity_rank[severity] > severity_rank[current]:
                      unique_vulnerabilities[vulnerability_id] = severity

                  unique_package_findings.add(
                      (
                          str(vulnerability.get("namespace") or ""),
                          vulnerability_id,
                          str(artifact.get("type") or ""),
                          str(artifact.get("name") or ""),
                          str(artifact.get("version") or ""),
                      )
                  )

                  if artifact.get("type") == "go-module":
                      go_module_match_count += 1

                  match_details = match.get("matchDetails") or []
                  for detail in match_details:
                      detail_type = str(detail.get("type") or "unknown")
                      match_detail_types[detail_type] += 1
                  if any(detail.get("type") == "cpe-match" for detail in match_details):
                      matches_with_cpe_fallback += 1

              target = (report.get("source") or {}).get("target") or {}
              reports.append(
                  {
                      "image_reference": image,
                      "image_manifest_digest": target.get("manifestDigest"),
                      "sbom_file": sbom_path.name,
                      "sbom_sha256": sbom_sha256,
                      "scan_input_format": "native Syft JSON",
                      "scan_input_file": syft_json_path.name,
                      "scan_input_sha256": syft_json_sha256,
                      "go_binary_package_count": image_record.get("go_binary_package_count", 0),
                      "go_symbol_package_count": image_record.get("go_symbol_package_count", 0),
                      "go_symbol_count": image_record.get("go_symbol_count", 0),
                      "report_file": report_path.name,
                      "report_sha256": hashlib.sha256(report_path.read_bytes()).hexdigest(),
                      "match_count": len(matches),
                      "unique_vulnerability_count": len(image_vulnerability_ids),
                      "matches_by_severity": severities,
                      "ignored_match_count": len(ignored_matches),
                  }
              )

          unique_severities = {name: 0 for name in severity_names}
          for severity in unique_vulnerabilities.values():
              unique_severities[severity] += 1

          unique_ids = list(unique_vulnerabilities)
          unique_cve_count = sum(identifier.startswith("CVE-") for identifier in unique_ids)
          unique_go_advisory_count = sum(identifier.startswith("GO-") for identifier in unique_ids)

          db_status_path = report_dir / "grype-db-status.json"
          version_path = report_dir / "grype-version.json"
          db_status = json.loads(db_status_path.read_text(encoding="utf-8"))
          version_info = json.loads(version_path.read_text(encoding="utf-8"))

          summary = {
              "schema_version": 1,
              "git_commit": commit,
              "scanner": "Anchore Grype",
              "scanner_version": grype_version,
              "source_format": "native Syft JSON",
              "compliance_sbom_format": "SPDX JSON",
              "scan_policy": "report-only; no vulnerability severity threshold is configured",
              "vulnerability_database_status_file": db_status_path.name,
              "vulnerability_database_status": db_status,
              "scanner_version_file": version_path.name,
              "scanner_version_info": version_info,
              "image_count": len(reports),
              "total_match_count": sum(record["match_count"] for record in reports),
              "total_ignored_match_count": sum(record["ignored_match_count"] for record in reports),
              "total_matches_by_severity": total_severities,
              "unique_vulnerability_count": len(unique_vulnerabilities),
              "unique_cve_count": unique_cve_count,
              "unique_go_advisory_count": unique_go_advisory_count,
              "unique_vulnerabilities_by_severity": unique_severities,
              "unique_package_vulnerability_finding_count": len(unique_package_findings),
              "match_detail_observations_by_type": dict(sorted(match_detail_types.items())),
              "matches_with_cpe_fallback_count": matches_with_cpe_fallback,
              "go_module_match_count": go_module_match_count,
              "golang_symbol_capture": manifest.get("golang_symbol_capture", "not-recorded"),
              "images": reports,
          }
          summary_path = report_dir / "grype-summary.json"
          summary_path.write_text(
              json.dumps(summary, indent=2, sort_keys=True) + "\n",
              encoding="utf-8",
          )
          print(f"Validated {len(reports)} Grype JSON reports for commit {commit}.")
          for record in reports:
              print(
                  f"{record['image_reference']}: {record['match_count']} matches; "
                  f"{record['matches_by_severity']}"
              )
          print(f"Total package/advisory matches across image reports: {summary['total_match_count']}")
          print(
              f"Unique vulnerability IDs: {summary['unique_vulnerability_count']} "
              f"(CVE: {unique_cve_count}; Go advisories: {unique_go_advisory_count}); "
              f"unique package findings: {summary['unique_package_vulnerability_finding_count']}"
          )
          print(f"Unique vulnerabilities by severity: {unique_severities}")
          print(
              f"Matches using CPE fallback: {matches_with_cpe_fallback}; "
              f"Go-module match records: {go_module_match_count}; "
              f"Go symbol capture: {summary['golang_symbol_capture']}"
          )
          print(
              "Captured Go symbols by image: "
              + json.dumps(
                  {
                      record["image_reference"]: {
                          "go_binaries": record["go_binary_package_count"],
                          "symbol_packages": record["go_symbol_package_count"],
                          "symbols": record["go_symbol_count"],
                      }
                      for record in reports
                  },
                  sort_keys=True,
              )
          )
          PY
      - name: Upload container vulnerability reports
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9
        with:
          name: m0a-container-vulnerability-reports-${{ github.sha }}
          path: ${{ runner.temp }}/idtp-vulnerability-reports/
          if-no-files-found: error
          retention-days: 90
      - name: Clean containers, volumes, and generated credentials
        if: always()
        run: |
          docker compose --env-file .env down --volumes --remove-orphans || true
          rm -rf .env deploy/tls "$RUNNER_TEMP/idtp-offline-images"

```
