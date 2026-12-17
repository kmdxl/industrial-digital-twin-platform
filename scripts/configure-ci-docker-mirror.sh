#!/usr/bin/env bash
set -Eeuo pipefail

# Configure Google's pull-through cache for public Docker Hub images on
# GitHub-hosted Ubuntu runners. Docker falls back to Docker Hub on cache miss.
daemon_config="/etc/docker/daemon.json"

sudo install -d -m 0755 /etc/docker
sudo python3 - "$daemon_config" <<'PY'
import json
import sys
from pathlib import Path

config_path = Path(sys.argv[1])
if config_path.exists():
    config = json.loads(config_path.read_text(encoding="utf-8"))
else:
    config = {}

mirrors = config.setdefault("registry-mirrors", [])
if not isinstance(mirrors, list):
    raise SystemExit("/etc/docker/daemon.json: registry-mirrors must be a JSON array.")

mirror = "https://mirror.gcr.io"
if mirror not in mirrors:
    mirrors.insert(0, mirror)

config_path.write_text(
    json.dumps(config, indent=2, sort_keys=True) + "\n",
    encoding="utf-8",
)
PY

sudo systemctl restart docker

ready=0
for attempt in $(seq 1 30); do
    if docker info >/dev/null 2>&1; then
        ready=1
        break
    fi
    sleep 2
done

if [ "$ready" -ne 1 ]; then
    echo "Docker daemon did not restart successfully after mirror configuration." >&2
    sudo journalctl --unit=docker --no-pager --lines=80 || true
    exit 1
fi

docker_info="$(docker info)"
if ! grep --fixed-strings --quiet "https://mirror.gcr.io" <<<"$docker_info"; then
    echo "Docker daemon does not report the Google Artifact Registry mirror." >&2
    printf '%s\n' "$docker_info"
    exit 1
fi

printf '%s\n' "Docker Hub pull-through cache configured: https://mirror.gcr.io"
