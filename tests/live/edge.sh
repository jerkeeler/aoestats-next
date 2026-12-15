#!/bin/sh
# Use a temporary route directory and isolated AoE services. Simulate only the other projects.
set -eu
export FIXTURE_ROOT="$PWD" FIXTURE_PROJECT="${1:?provide offline Compose project}"
case "$FIXTURE_PROJECT" in aoe-offline-*) ;; *) exit 2;; esac
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/app/ops" "$stage/server-caddy/config/active"
cp ops/ready ops/edge "$stage/app/ops/"
printf fixture > "$stage/server-caddy/config/aoestats.route"
cat > "$stage/app/ops/stack" <<'MOCK'
#!/bin/sh
set -eu
case "$1" in
  caddy) case "$*" in *reload*) exit "${FAIL_RELOAD:-0}";; *) exit 0;; esac;;
  aoe)
    shift
    cd "$FIXTURE_ROOT"
    exec docker compose --env-file /dev/null -p "$FIXTURE_PROJECT" -f compose.yaml -f compose.live.yaml -f tests/live/compose.yaml --profile live "$@";;
  *) exit 1;;
esac
MOCK
chmod +x "$stage/app/ops/stack"
cd "$stage/app"
file=../server-caddy/config/active/aoestats.caddy
ops/edge publish
test -f "$file"
if FAIL_RELOAD=1 ops/edge withdraw 2>/dev/null; then exit 1; fi
test -f "$file"
ops/edge withdraw
test ! -e "$file"
echo 'PASS readiness against offline AoE and simulated route change, rollback and withdrawal'
