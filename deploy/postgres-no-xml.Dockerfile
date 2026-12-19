# Experimental PostgreSQL 18.7 build without SQL/XML or PL/Perl.
# This image is a compatibility/security evaluation only, not production-approved.

FROM debian:trixie-slim AS postgres-builder

ARG PG_VERSION=18.7
ARG PG_SHA256=441dfae4280cae3e0425e5f876f80559fb0731c140f1aae22b3e5a54d0411bfd

ENV DEBIAN_FRONTEND=noninteractive

RUN set -eux; \
    apt-get update; \
    apt-get install --yes --no-install-recommends \
        ca-certificates \
        curl \
        build-essential \
        bison \
        flex \
        gettext \
        perl \
        python3 \
        pkg-config \
        libreadline-dev \
        zlib1g-dev \
        libssl-dev \
        libicu-dev \
        libkrb5-dev \
        libldap2-dev \
        libcurl4-openssl-dev \
        liburing-dev \
        liblz4-dev \
        libzstd-dev \
        libnuma-dev \
        uuid-dev \
        libpam0g-dev \
        libselinux1-dev \
        libsystemd-dev; \
    rm -rf /var/lib/apt/lists/*

WORKDIR /usr/src/postgresql

RUN set -eux; \
    curl --fail --silent --show-error --location \
        --output postgresql.tar.bz2 \
        "https://ftp.postgresql.org/pub/source/v${PG_VERSION}/postgresql-${PG_VERSION}.tar.bz2"; \
    echo "${PG_SHA256}  postgresql.tar.bz2" | sha256sum --check --strict; \
    tar --extract --file postgresql.tar.bz2 --strip-components=1; \
    rm postgresql.tar.bz2

RUN set -eux; \
    ./configure \
        --enable-option-checking=fatal \
        --enable-nls \
        --enable-thread-safety \
        --disable-rpath \
        --with-uuid=e2fs \
        --with-pgport=5432 \
        --with-system-tzdata=/usr/share/zoneinfo \
        --prefix=/usr/local \
        --with-gssapi \
        --with-icu \
        --with-ldap \
        --with-libcurl \
        --with-liburing \
        --with-lz4 \
        --with-openssl \
        --with-zstd \
        --with-libnuma \
        --with-pam \
        --with-selinux \
        --with-systemd \
        --without-libxml; \
    make --jobs="$(nproc)" world-bin; \
    make install-world-bin; \
    make --directory=contrib install; \
    test "$(/usr/local/bin/postgres --version)" = "postgres (PostgreSQL) ${PG_VERSION}"; \
    /usr/local/bin/pg_config --configure

FROM postgres:18.7-trixie

ARG PG_VERSION=18.7

ENV PATH="/usr/local/bin:/usr/local/sbin:${PATH}"
ENV PG_VERSION=${PG_VERSION}

COPY --from=postgres-builder /usr/local /usr/local

RUN set -eux; \
    . /etc/os-release; \
    test "$VERSION_CODENAME" = trixie; \
    apt-get update; \
    apt-get install --yes --only-upgrade --no-install-recommends libc-bin libc6; \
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
    install --directory /etc/ld.so.conf.d; \
    printf '%s\\n' /usr/local/lib > /etc/ld.so.conf.d/postgresql-local.conf; \
    ldconfig; \
    test "$(command -v postgres)" = /usr/local/bin/postgres; \
    test "$(postgres --version)" = "postgres (PostgreSQL) ${PG_VERSION}"; \
    configure="$(pg_config --configure)"; \
    printf '%s\\n' "$configure" | grep --fixed-strings -- '--without-libxml'; \
    if printf '%s\\n' "$configure" | grep --extended-regexp -- '--with-(libxml|libxslt|perl)([ =]|$)'; then \
        echo 'The experimental PostgreSQL build unexpectedly enabled XML or PL/Perl.' >&2; \
        exit 1; \
    fi; \
    if ldd "$(command -v postgres)" | grep --extended-regexp 'libxml2|libxslt'; then \
        echo 'The experimental PostgreSQL server still links to XML libraries.' >&2; \
        exit 1; \
    fi; \
    packages_to_purge=''; \
    for package in \
        postgresql-18 \
        postgresql-18-jit \
        postgresql-client-18 \
        postgresql-common \
        postgresql-client-common \
        libxml2 \
        libxslt1.1 \
        libsqlite3-0 \
        libperl5.40 \
        perl \
        perl-modules-5.40; do \
        status="$(dpkg-query --show --showformat='${db:Status-Status}' "$package" 2>/dev/null || true)"; \
        if [ "$status" = installed ]; then \
            packages_to_purge="$packages_to_purge $package"; \
        fi; \
    done; \
    if [ -n "$packages_to_purge" ]; then \
        apt-get purge --yes --no-install-recommends $packages_to_purge; \
    fi; \
    apt-get clean; \
    rm -rf /var/lib/apt/lists/*; \
    rm -f /etc/apt/sources.list.d/pgdg.list /usr/local/share/keyrings/postgres.gpg.asc; \
    if dpkg-query --show --showformat='${db:Status-Status}' libxml2 2>/dev/null | grep --quiet --exact-match installed; then \
        echo 'libxml2 remains installed in the no-XML image.' >&2; \
        exit 1; \
    fi; \
    if dpkg-query --show --showformat='${db:Status-Status}' libsqlite3-0 2>/dev/null | grep --quiet --exact-match installed; then \
        echo 'libsqlite3-0 remains installed in the no-XML image.' >&2; \
        exit 1; \
    fi; \
    if find /usr/share/perl /usr/lib -type f -path '*/Module/Load.pm' -print -quit 2>/dev/null | grep --quiet .; then \
        echo 'Module::Load.pm remains installed in the no-PL/Perl image.' >&2; \
        exit 1; \
    fi; \
    if ldd "$(command -v postgres)" | grep --extended-regexp 'libxml2|libxslt|libsqlite3|libperl'; then \
        echo 'The experimental PostgreSQL server still links to a removed optional library.' >&2; \
        exit 1; \
    fi; \
    sample_config="$(pg_config --sharedir)/postgresql.conf.sample"; \
    test -f "$sample_config"; \
    sed --in-place --regexp-extended "s!^#?(listen_addresses)[[:space:]]*=[[:space:]]*[^[:space:]]+.*!\\1 = '*'!" "$sample_config"; \
    grep --fixed-strings "listen_addresses = '*'" "$sample_config"; \
    pg_config --version; \
    pg_config --configure; \
    apt-get clean; \
    rm -rf /var/lib/apt/lists/*
