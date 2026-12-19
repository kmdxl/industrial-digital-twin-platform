FROM postgres:18.7-trixie

# Keep the PostgreSQL 18.7 server packages inherited from the official Trixie image.
# Upgrade the selected system libraries to the Debian Trixie security floors.
RUN set -eux; \
    apt-get update; \
    upgrade_packages="libpam-modules libpam-modules-bin libpam-runtime libpam0g login passwd zlib1g libc-bin libc6 libsqlite3-0"; \
    for package in libc-l10n locales; do \
        if dpkg-query --show --showformat='${db:Status-Status}' "$package" 2>/dev/null | grep --quiet --exact-match installed; then \
            upgrade_packages="$upgrade_packages $package"; \
        fi; \
    done; \
    apt-get install --yes --only-upgrade --no-install-recommends $upgrade_packages; \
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
    check_package_version libc-bin '2.41-12+deb13u6'; \
    check_package_version libc6 '2.41-12+deb13u6'; \
    check_package_version libsqlite3-0 '3.46.1-7+deb13u2'; \
    for package in libc-l10n locales; do \
        if dpkg-query --show --showformat='${db:Status-Status}' "$package" 2>/dev/null | grep --quiet --exact-match installed; then \
            check_package_version "$package" '2.41-12+deb13u6'; \
        fi; \
    done; \
    . /etc/os-release; \
    test "$VERSION_CODENAME" = trixie; \
    case "$(postgres --version)" in \
        *' 18.7'*) ;; \
        *) echo 'The derived image must retain PostgreSQL 18.7.' >&2; exit 1 ;; \
    esac; \
    apt-get clean; \
    rm -rf /var/lib/apt/lists/*
