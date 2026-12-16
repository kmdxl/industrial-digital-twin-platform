"""Enforce the upstream FastAPI patched-version floor for GHSA-f56c-v883-vx8r.

This explicit policy check complements vulnerability-feed scans. It verifies
both the exact FastAPI pin and the installed distribution used by CI.
"""

from __future__ import annotations

import re
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

REQUIREMENTS_FILE = Path(__file__).resolve().parents[1] / "backend" / "requirements.txt"
ADVISORY_ID = "GHSA-f56c-v883-vx8r"
MINIMUM_PATCHED_VERSION = (0, 163, 2)


def release_tuple(raw_version: str) -> tuple[int, int, int]:
    if not re.fullmatch(r"\d+\.\d+\.\d+", raw_version):
        raise SystemExit(f"Expected a stable three-part FastAPI version, received: {raw_version!r}")
    return tuple(int(part) for part in raw_version.split("."))


def main() -> int:
    requirement_lines = [
        line.split("#", maxsplit=1)[0].strip()
        for line in REQUIREMENTS_FILE.read_text(encoding="utf-8").splitlines()
    ]
    fastapi_pins = [
        match.group(1)
        for line in requirement_lines
        if (match := re.fullmatch(r"fastapi==([^\s]+)", line, flags=re.IGNORECASE))
    ]

    if len(fastapi_pins) != 1:
        raise SystemExit("requirements.txt must contain exactly one exact fastapi==X.Y.Z pin.")

    pinned_version = fastapi_pins[0]
    pinned_release = release_tuple(pinned_version)

    try:
        installed_version = version("fastapi")
    except PackageNotFoundError as exc:
        raise SystemExit("FastAPI is not installed; install the pinned runtime requirements first.") from exc

    installed_release = release_tuple(installed_version)
    if installed_version != pinned_version:
        raise SystemExit(
            f"Installed FastAPI {installed_version} does not match requirements pin {pinned_version}."
        )

    if pinned_release < MINIMUM_PATCHED_VERSION or installed_release < MINIMUM_PATCHED_VERSION:
        minimum = ".".join(str(part) for part in MINIMUM_PATCHED_VERSION)
        raise SystemExit(
            f"FastAPI {installed_version} is below the patched floor {minimum} for {ADVISORY_ID}."
        )

    print(
        f"FastAPI {installed_version} meets the {ADVISORY_ID} patched-version floor "
        f"({'.'.join(str(part) for part in MINIMUM_PATCHED_VERSION)})."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
