FROM python:3.13.18-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY backend/requirements.txt /app/requirements.txt
RUN apt-get update \
    && apt-get upgrade --yes --no-install-recommends \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --no-cache-dir --requirement /app/requirements.txt \
    && groupadd --system --gid 10001 idtp \
    && useradd --system --uid 10001 --gid idtp --home-dir /nonexistent --shell /usr/sbin/nologin idtp \
    && install -d -o 10001 -g 10001 -m 0700 /var/lib/idtp/uploads/staging /var/lib/idtp/uploads/objects

# Remove only the setuid bit from /usr/bin/mount, and only if the file exists. Nothing in this
# image invokes mount; all other mode bits and all other setuid binaries are left unchanged.
# This must stay as root, after the last apt-get step (a package upgrade can restore the mode),
# and before USER. The build fails if the setuid bit is still present afterwards.
RUN set -eu; \
    if [ -e /usr/bin/mount ]; then \
        chmod u-s /usr/bin/mount; \
    fi; \
    if [ -u /usr/bin/mount ]; then \
        echo "ERROR: /usr/bin/mount still has the setuid bit after hardening." >&2; \
        exit 1; \
    fi

COPY --chown=10001:10001 backend /app/backend
WORKDIR /app/backend
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
