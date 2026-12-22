#!/usr/bin/env python3
"""Create a local .env file with cryptographically random credentials."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / ".env"


def main() -> None:
    values = {
        "POSTGRES_BOOTSTRAP_PASSWORD": secrets.token_urlsafe(36),
        "APP_MIGRATOR_PASSWORD": secrets.token_urlsafe(36),
        "APP_RUNTIME_PASSWORD": secrets.token_urlsafe(36),
        "APP_BACKUP_PASSWORD": secrets.token_urlsafe(36),
        "APP_MAINTENANCE_PASSWORD": secrets.token_urlsafe(36),
        "IDTP_SECURITY_PEPPER": secrets.token_urlsafe(48),
        "IDTP_HTTPS_PORT": "8443",
    }
    content = "# Generated locally. Keep this file secret and out of version control.\n"
    content += "\n".join(f"{key}={value}" for key, value in values.items()) + "\n"
    try:
        descriptor = os.open(TARGET, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as exc:
        raise SystemExit(".env already exists; refusing to overwrite credentials.") from exc
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(content)
    except Exception:
        TARGET.unlink(missing_ok=True)
        raise
    print("Created .env with random credentials (mode 0600). Store it in your secrets backup.")


if __name__ == "__main__":
    main()
