#!/bin/sh
# No services, registry access or private env files needed.
set -eu
cd "$(dirname "$0")/../.."
umask 077
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
export STATS_CONFIG="$stage" RELEASE=0123456789abcdef0123456789abcdef01234567
mkdir "$stage/replays" "$stage/db_dumps"
echo "AOMSTATS_DATA_DIR=$stage" > "$stage/caddy.env"
cat > "$stage/aoe.env" <<'CONFIG'
POSTGRES_PASSWORD=postgres-password-for-testing-only
WEB_DB_PASSWORD=web-password-for-testing-only
WORKER_DB_PASSWORD=worker-password-for-testing-only
ADMIN_DB_PASSWORD=owner-password-for-testing-only
ADMIN_STEAM_ID=12345678901234567
AGE2_APP_BINARY_CHECKSUM=41
AGE2_DATA_CHECKSUM=42
CONFIG
ops/preflight
if RELEASE=latest ops/preflight 2>/dev/null; then echo 'unexpected mutable tag'; exit 1; fi
if AGE2_DATA_CHECKSUM=-1 ops/preflight 2>/dev/null; then echo 'unexpected placeholder'; exit 1; fi
chmod 644 "$stage/aoe.env"
if ops/preflight 2>/dev/null; then echo 'unexpected permissive mode'; exit 1; fi
echo 'PASS invalid release settings rejected'
