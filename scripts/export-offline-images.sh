#!/usr/bin/env sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
OUT=${1:-"$ROOT/offline-images"}
mkdir -p "$OUT"
cd "$ROOT"
# Pull only the service consumed directly from a registry; the database and backend are built locally.
docker compose --env-file .env pull proxy
docker compose --env-file .env build
docker compose --env-file .env config --images | sort -u > "$OUT/images.txt"
# Docker save accepts multiple image references; the list is kept as an auditable manifest.
set --
while IFS= read -r image; do [ -z "$image" ] || set -- "$@" "$image"; done < "$OUT/images.txt"
[ "$#" -gt 0 ] || { echo "No images resolved from Compose." >&2; exit 1; }
docker save --output "$OUT/idtp-images.tar" "$@"
sha256sum "$OUT/idtp-images.tar" > "$OUT/idtp-images.tar.sha256"
echo "Images exported. Transfer the tar and manifest using the customer's approved offline media process."
