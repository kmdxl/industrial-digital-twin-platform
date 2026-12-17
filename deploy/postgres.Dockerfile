FROM postgres:18.7-bookworm

# Upgrade only Debian packages with verified Bookworm security fixes.
# Keep the PostgreSQL 18.7 server packages inherited from the official image.
RUN set -eux; \
    apt-get update; \
    apt-get install --yes --only-upgrade --no-install-recommends \
        libpam-modules \
        libpam-modules-bin \
        libpam-runtime \
        libpam0g \
        login \
        passwd \
        zlib1g; \
    check_package_version() { \
        package="$1"; \
        minimum="$2"; \
        actual="$(dpkg-query --show --showformat='${Version}' "$package")"; \
        if ! dpkg --compare-versions "$actual" ge "$minimum"; then \
            echo "$package is $actual; expected at least $minimum" >&2; \
            exit 1; \
        fi; \
    }; \
    check_package_version libpam-modules '1.5.2-6+deb12u3'; \
    check_package_version libpam-modules-bin '1.5.2-6+deb12u3'; \
    check_package_version libpam-runtime '1.5.2-6+deb12u3'; \
    check_package_version libpam0g '1.5.2-6+deb12u3'; \
    check_package_version login '1:4.13.1+dfsg1-0+deb12u1'; \
    check_package_version passwd '1:4.13.1+dfsg1-0+deb12u1'; \
    check_package_version zlib1g '1:1.2.13.dfsg-1+deb12u1'; \
    case "$(postgres --version)" in \
        *' 18.7'*) ;; \
        *) echo 'The derived image must retain PostgreSQL 18.7.' >&2; exit 1 ;; \
    esac; \
    apt-get clean; \
    rm -rf /var/lib/apt/lists/*
