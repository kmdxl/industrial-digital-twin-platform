# Derived Nginx image for the Industrial Digital Twin Platform proxy.
# Base: the exact upstream nginx:1.30-alpine image evaluated in GitHub Actions Run #97
# (NGINX_VERSION 1.30.9, Alpine 3.24.4). The digest pin makes the base immutable; the
# tag is kept only for readability and is ignored by Docker when a digest is present.
# Keep this reference identical to NGINX_BASE_IMAGE in scripts/export-offline-images.sh.
FROM nginx:1.30-alpine@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce

# Upgrade only the Alpine packages matched by the Run #97 Grype report.
# Floors: busybox and busybox-binsh >= 1.37.0-r34, zlib >= 1.4-r0.
# ssl_client is intentionally not listed: Run #97 did not match it to a CVE. If apk moves it
# as a dependency, the build log prints its resulting version.
# CVE-2025-60876 had no fixed version in Run #97 and is not claimed as fixed here.
RUN set -eux; \
    apk add --no-cache --upgrade \
        'busybox>=1.37.0-r34' \
        'busybox-binsh>=1.37.0-r34' \
        'zlib>=1.4-r0'; \
    installed_version() { \
        package="$1"; \
        apk list --installed "$package" \
            | awk -v package="$package" 'index($1, package "-") == 1 { version = substr($1, length(package) + 2); if (version ~ /^[0-9]/) { print version; exit } }'; \
    }; \
    check_package_version() { \
        package="$1"; \
        minimum="$2"; \
        actual="$(installed_version "$package")"; \
        if [ -z "$actual" ]; then \
            echo "$package is not installed" >&2; \
            exit 1; \
        fi; \
        comparison="$(apk version -t "$actual" "$minimum")"; \
        case "$comparison" in \
            '>'|'=') ;; \
            *) echo "$package is $actual; expected at least $minimum" >&2; exit 1 ;; \
        esac; \
        echo "$package $actual (minimum $minimum)"; \
    }; \
    check_package_version busybox '1.37.0-r34'; \
    check_package_version busybox-binsh '1.37.0-r34'; \
    check_package_version zlib '1.4-r0'; \
    echo "ssl_client resulting version: $(installed_version ssl_client)"; \
    [ "${NGINX_VERSION:-}" = '1.30.9' ] || { echo "NGINX_VERSION is '${NGINX_VERSION:-}'; expected 1.30.9" >&2; exit 1; }; \
    case "$(nginx -v 2>&1)" in \
        *'nginx/1.30.9'*) ;; \
        *) echo 'The derived image must retain Nginx 1.30.9.' >&2; exit 1 ;; \
    esac; \
    alpine_release="$(cat /etc/alpine-release)"; \
    case "$alpine_release" in \
        3.24.*) ;; \
        *) echo "Alpine is $alpine_release; expected the 3.24 release line" >&2; exit 1 ;; \
    esac; \
    nginx -t; \
    rm -rf /var/cache/apk/*
