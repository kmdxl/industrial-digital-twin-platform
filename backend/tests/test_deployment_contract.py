from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

NGINX_BASE_DIGEST = "sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce"
NGINX_BASE_IMAGE = f"nginx:1.30-alpine@{NGINX_BASE_DIGEST}"
NGINX_IMAGE_TAG = "idtp-nginx:1.30-alpine-security1"


def test_compose_pins_runtime_images_and_persists_postgres_18_data_root():
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    postgres_dockerfile = (ROOT / "deploy/postgres-no-xml.Dockerfile").read_text(encoding="utf-8")
    assert "idtp-postgres:18.7-trixie-no-xml-eval1" in compose
    assert "dockerfile: deploy/postgres-no-xml.Dockerfile" in compose
    assert "FROM debian:trixie-slim AS postgres-builder" in postgres_dockerfile
    assert "FROM postgres:18.7-trixie" in postgres_dockerfile
    assert NGINX_IMAGE_TAG in compose
    assert "idtp_pgdata:/var/lib/postgresql\n" in compose
    assert "idtp_pgdata:/var/lib/postgresql/data" not in compose
    assert "internal: true" in compose
    assert "postgresql+psycopg://app_runtime:" in compose
    assert "postgresql+psycopg://app_migrator:" in compose


def test_postgres_trixie_image_updates_only_verified_packages_and_enforces_security_floors():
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
        "libc-bin '2.41-12+deb13u6'",
        "libc6 '2.41-12+deb13u6'",
        "libsqlite3-0 '3.46.1-7+deb13u2'",
    )
    for package_floor in required_package_floors:
        assert package_floor in dockerfile
    assert 'test "$VERSION_CODENAME" = trixie;' in dockerfile

    backend_dockerfile = (ROOT / "deploy/backend.Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.13.18-slim-trixie" in backend_dockerfile
    for package_floor in (
        "libc-bin '2.41-12+deb13u6'",
        "libc6 '2.41-12+deb13u6'",
    ):
        assert package_floor in backend_dockerfile
    assert 'rm -- "$sqlite_extension";' in backend_dockerfile
    assert "apt-get purge --yes --no-install-recommends libsqlite3-0;" in backend_dockerfile
    assert "COPY --chown=10001:10001 backend/app /app/backend/app" in backend_dockerfile
    assert "COPY --chown=10001:10001 backend/migrations /app/backend/migrations" in backend_dockerfile
    assert "COPY --chown=10001:10001 backend/alembic.ini /app/backend/alembic.ini" in backend_dockerfile
    assert "COPY --chown=10001:10001 backend /app/backend" not in backend_dockerfile


def test_postgres_no_xml_source_build_removes_xml_and_unused_perl_runtime():
    dockerfile = (ROOT / "deploy/postgres-no-xml.Dockerfile").read_text(encoding="utf-8")
    assert "ARG PG_VERSION=18.7" in dockerfile
    assert "ARG PG_SHA256=441dfae4280cae3e0425e5f876f80559fb0731c140f1aae22b3e5a54d0411bfd" in dockerfile
    assert "https://ftp.postgresql.org/pub/source/v${PG_VERSION}/postgresql-${PG_VERSION}.tar.bz2" in dockerfile
    assert "--without-libxml" in dockerfile
    assert "--with-libxslt" not in dockerfile
    assert "--with-perl" not in dockerfile
    assert "libxml2" in dockerfile and "libxslt1.1" in dockerfile
    assert "libperl5.40" in dockerfile and "perl-modules-5.40" in dockerfile
    assert "ldd \"$(command -v postgres)\"" in dockerfile
    assert "Module::Load.pm remains installed" in dockerfile
    assert "libsqlite3-0 remains installed" in dockerfile


def test_production_backend_image_excludes_the_sqlite_extension_and_dev_tests():
    dockerfile = (ROOT / "deploy/backend.Dockerfile").read_text(encoding="utf-8")
    assert 'import _sqlite3; print(_sqlite3.__file__)' in dockerfile
    assert "import sqlite3" in dockerfile
    assert "apt-get purge --yes --no-install-recommends libsqlite3-0" in dockerfile
    assert "backend/tests" not in dockerfile
    assert "COPY --chown=10001:10001 backend/app" in dockerfile
    assert "COPY --chown=10001:10001 backend/migrations" in dockerfile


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
