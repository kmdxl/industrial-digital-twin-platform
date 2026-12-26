#!/usr/bin/env sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
OUT=${1:-"$ROOT/offline-images"}
mkdir -p "$OUT"
cd "$ROOT"
# Build the local frontend bundle before creating the Nginx image.
npm --prefix "$ROOT/web" install --no-audit --no-fund
npm --prefix "$ROOT/web" run build
# The proxy is a derived image built locally from this exact upstream base.
# Keep this reference identical to the FROM line in deploy/nginx.Dockerfile.
NGINX_BASE_IMAGE='nginx:1.30-alpine@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce'
# Pull only the upstream Nginx base explicitly; the database, backend and proxy images are
# built locally, so Compose must not try to pull any of its own services.
docker pull "$NGINX_BASE_IMAGE"
docker compose --env-file .env build
docker compose --env-file .env config --images | sort -u > "$OUT/images.txt"
grep -Fxq 'idtp-nginx:1.30-alpine-security1' "$OUT/images.txt" || { echo "idtp-nginx:1.30-alpine-security1 is missing from images.txt." >&2; exit 1; }
# Docker save accepts multiple image references; the list is kept as an auditable manifest.
set --
while IFS= read -r image; do [ -z "$image" ] || set -- "$@" "$image"; done < "$OUT/images.txt"
[ "$#" -gt 0 ] || { echo "No images resolved from Compose." >&2; exit 1; }
docker save --output "$OUT/idtp-images.tar" "$@"
sha256sum "$OUT/idtp-images.tar" > "$OUT/idtp-images.tar.sha256"
echo "Images exported. Transfer the tar and manifest using the customer's approved offline media process."
