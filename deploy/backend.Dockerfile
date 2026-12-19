FROM python:3.13.18-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY backend/requirements.txt /app/requirements.txt
RUN set -eux; \
    apt-get update; \
    apt-get upgrade --yes --no-install-recommends; \
    . /etc/os-release; \
    test "$VERSION_CODENAME" = trixie; \
    check_package_version() { \
        package="$1"; \
        minimum="$2"; \
        actual="$(dpkg-query --show --showformat='${Version}' "$package")"; \
        if ! dpkg --compare-versions "$actual" ge "$minimum"; then \
            echo "$package is $actual; expected at least $minimum" >&2; \
            exit 1; \
        fi; \
    }; \
    check_package_version libc-bin '2.41-12+deb13u6'; \
    check_package_version libc6 '2.41-12+deb13u6'; \
    python -m pip install --no-cache-dir --requirement /app/requirements.txt; \
    sqlite_extension="$(python -c 'import _sqlite3; print(_sqlite3.__file__)')"; \
    test -f "$sqlite_extension"; \
    rm -- "$sqlite_extension"; \
    if python -c 'import sqlite3' >/dev/null 2>&1; then \
        echo 'SQLite remains importable in the production backend image.' >&2; \
        exit 1; \
    fi; \
    apt-get purge --yes --no-install-recommends libsqlite3-0; \
    if dpkg-query --show --showformat='${db:Status-Status}' libsqlite3-0 2>/dev/null | grep --quiet --exact-match installed; then \
        echo 'libsqlite3-0 remains installed in the production backend image.' >&2; \
        exit 1; \
    fi; \
    apt-get clean; \
    rm -rf /var/lib/apt/lists/*; \
    groupadd --system --gid 10001 idtp; \
    useradd --system --uid 10001 --gid idtp --home-dir /nonexistent --shell /usr/sbin/nologin idtp

COPY --chown=10001:10001 backend/app /app/backend/app
COPY --chown=10001:10001 backend/migrations /app/backend/migrations
COPY --chown=10001:10001 backend/alembic.ini /app/backend/alembic.ini
WORKDIR /app/backend
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
