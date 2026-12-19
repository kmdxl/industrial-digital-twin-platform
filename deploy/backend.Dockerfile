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
    check_package_version libsqlite3-0 '3.46.1-7+deb13u2'; \
    apt-get clean; \
    rm -rf /var/lib/apt/lists/*; \
    python -m pip install --no-cache-dir --requirement /app/requirements.txt; \
    groupadd --system --gid 10001 idtp; \
    useradd --system --uid 10001 --gid idtp --home-dir /nonexistent --shell /usr/sbin/nologin idtp

COPY --chown=10001:10001 backend /app/backend
WORKDIR /app/backend
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
