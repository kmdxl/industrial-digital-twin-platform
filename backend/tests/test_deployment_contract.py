from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

NGINX_BASE_DIGEST = "sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce"
NGINX_BASE_IMAGE = f"nginx:1.30-alpine@{NGINX_BASE_DIGEST}"
NGINX_IMAGE_TAG = "idtp-nginx:1.30-alpine-security1"


def _dockerfile_instructions(relative_path: str) -> list[str]:
    """Return Dockerfile instructions with comments and line continuations removed.

    Whitespace is collapsed, so assertions do not depend on formatting or line wrapping.
    """
    lines = (ROOT / relative_path).read_text(encoding="utf-8").splitlines()
    uncommented = "\n".join(line for line in lines if not line.lstrip().startswith("#"))
    joined = re.sub(r"\\[ \t]*\n", " ", uncommented)
    return [re.sub(r"\s+", " ", line).strip() for line in joined.splitlines() if line.strip()]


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
    assert "./web:/srv/web:ro" not in proxy
    dockerfile = (ROOT / "deploy/nginx.Dockerfile").read_text(encoding="utf-8")
    assert "COPY web/dist /srv/web" in dockerfile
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


def test_backend_image_clears_only_the_mount_setuid_bit_and_fails_closed():
    instructions = _dockerfile_instructions("deploy/backend.Dockerfile")
    hardening = [instruction for instruction in instructions if "chmod" in instruction]
    assert len(hardening) == 1, "exactly one RUN instruction may change file modes"
    run = hardening[0]
    assert run.startswith("RUN ")

    # Narrow change: one chmod, clearing only the user setuid bit, on /usr/bin/mount only.
    chmod_commands = [command.strip() for command in re.findall(r"\bchmod\b[^;&|]*", run)]
    assert chmod_commands == ["chmod u-s /usr/bin/mount"]

    # Conditional on the file existing, so an absent executable is not an error.
    exists = re.search(r"(?:\[ -e /usr/bin/mount \]|test -e /usr/bin/mount)", run)
    assert exists is not None
    assert exists.start() < run.index("chmod u-s /usr/bin/mount")

    # Fail-closed: abort on any command failure, then fail if the setuid bit remains.
    assert re.search(r"\bset -[a-z]*e[a-z]*\b", run)
    setuid_check = re.search(r"(?:\[ -u /usr/bin/mount \]|test -u /usr/bin/mount)", run)
    assert setuid_check is not None
    assert setuid_check.start() > run.index("chmod u-s /usr/bin/mount")
    assert "exit 1" in run[setuid_check.end():]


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
    entry = (ROOT / "web/src/main.tsx").read_text(encoding="utf-8")
    assert 'dir="rtl"' in html
    assert 'href="https://' not in html and 'src="https://' not in html
    assert "https://" not in js
    assert "https://" not in css
    assert 'src="/src/main.tsx"' in html
    assert 'import "../assets/app.js"' in entry
    assert 'import "../assets/app.css"' in entry


def test_audit_privilege_boundary_is_declared_in_init_sql_and_migration():
    roles_sql = (ROOT / "deploy/postgres-init/001-roles.sql").read_text(encoding="utf-8")
    migration = (ROOT / "backend/migrations/versions/0001_m0a_identity_security.py").read_text(encoding="utf-8")
    assert "CREATE ROLE app_owner NOLOGIN" in roles_sql
    assert "GRANT app_owner TO app_migrator" in roles_sql
    assert "app_runtime" in roles_sql and "app_backup" in roles_sql and "app_maintenance" in roles_sql
    assert "REVOKE UPDATE, DELETE, TRUNCATE ON TABLE audit_log FROM app_runtime" in migration
    assert "trg_audit_log_no_update_delete" in migration


def test_worker_uses_the_postgresql_queue_and_explicit_handler_registry():
    worker = (ROOT / "backend/app/worker.py").read_text(encoding="utf-8")
    queue = (ROOT / "backend/app/services/job_queue.py").read_text(encoding="utf-8")
    handlers = (ROOT / "backend/app/job_handlers.py").read_text(encoding="utf-8")
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")

    assert "claim_next_job(" in worker
    assert "JOB_HANDLERS" in worker and "allowed_task_types=tuple(handlers)" in worker
    assert "with_for_update(skip_locked=True)" in queue
    assert "lease_token" in queue and "heartbeat_job(" in queue
    assert "JOB_HANDLERS: dict[str, JobHandler] = {" in handlers
    assert '"synthetic.generate": _handle_synthetic_generation' in handlers
    assert "app_runtime" in compose
    assert 'IDTP_JOB_LEASE_SECONDS: "60"' in compose
    assert 'IDTP_JOB_HEARTBEAT_SECONDS: "15"' in compose


def test_job_queue_migration_grants_runtime_crud_and_backup_read_only():
    migration = (ROOT / "backend/migrations/versions/0010_m2_job_queue.py").read_text(encoding="utf-8")
    assert 'REVOKE ALL ON TABLE jobs FROM PUBLIC' in migration
    assert 'GRANT SELECT, INSERT, UPDATE ON TABLE jobs TO app_runtime' in migration
    assert 'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE jobs TO app_runtime' not in migration
    assert 'GRANT SELECT ON TABLE jobs TO app_backup' in migration
    assert 'REVOKE ALL ON TABLE jobs FROM app_maintenance' in migration



def test_private_upload_volume_is_api_writable_worker_read_only_and_hidden_from_proxy():
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    dockerfile = (ROOT / "deploy/backend.Dockerfile").read_text(encoding="utf-8")

    api = compose.split("  api:\n", 1)[1].split("\n  worker:\n", 1)[0]
    worker = compose.split("  worker:\n", 1)[1].split("\n  proxy:\n", 1)[0]
    proxy = compose.split("  proxy:\n", 1)[1].split("\nnetworks:\n", 1)[0]

    assert "- idtp_uploads:/var/lib/idtp/uploads\n" in api
    storage_init = compose.split("  storage-init:\n", 1)[1].split("\n  api:\n", 1)[0]
    assert "- idtp_uploads:/var/lib/idtp/uploads:ro\n" in worker
    assert "idtp_uploads" not in proxy
    assert 'user: "0:0"' in storage_init
    assert "network_mode: none" in storage_init
    assert "cap_drop: [ALL]" in storage_init
    assert "cap_add: [CHOWN, DAC_OVERRIDE, FOWNER]" in storage_init
    assert "read_only: true" in storage_init
    assert "storage-init:" in api and "service_completed_successfully" in api
    assert "storage-init:" in worker and "service_completed_successfully" in worker
    assert "  idtp_uploads:\n" in compose
    assert (
        "install -d -o 10001 -g 10001 -m 0700 "
        "/var/lib/idtp/uploads/staging /var/lib/idtp/uploads/objects"
    ) in dockerfile
