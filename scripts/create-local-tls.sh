#!/usr/bin/env sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
TLS_DIR="$ROOT/deploy/tls"
mkdir -p "$TLS_DIR"
if [ -e "$TLS_DIR/tls.key" ] || [ -e "$TLS_DIR/tls.crt" ]; then
  echo "TLS key/certificate already exists; refusing to overwrite." >&2
  exit 1
fi
umask 077
openssl req -x509 -nodes -newkey rsa:3072 -sha256 -days 365 \
  -keyout "$TLS_DIR/tls.key" -out "$TLS_DIR/tls.crt" \
  -subj "/CN=localhost" \
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" \
  -addext "keyUsage=digitalSignature,keyEncipherment" \
  -addext "extendedKeyUsage=serverAuth"
chmod 600 "$TLS_DIR/tls.key"
chmod 644 "$TLS_DIR/tls.crt"
echo "Created a self-signed local certificate. Trust it only on the local test machine; replace it with a customer-managed certificate for production." 
