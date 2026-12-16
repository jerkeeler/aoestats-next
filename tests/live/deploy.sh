#!/bin/sh
# Exercise ops/deploy against a temporary origin with simulated services. No Docker or registry needed.
set -eu
cd "$(dirname "$0")/../.."
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
export GIT_AUTHOR_NAME=fixture GIT_AUTHOR_EMAIL=fixture@example.com
export GIT_COMMITTER_NAME=fixture GIT_COMMITTER_EMAIL=fixture@example.com
export LOG="$stage/log" PATH="$stage/bin:$PATH"
mkdir -p "$stage/bin" "$stage/seed/ops" "$stage/apps/stats-config"

cat > "$stage/bin/docker" <<'MOCK'
#!/bin/sh
case "$1 $2" in
  'ps -aq') test -z "${NO_OWNER:-}" && echo owner-container ;;
  'inspect -f') echo ghcr.io/jerkeeler/aoestats-next-web:sha-previous ;;
  'image inspect') echo ghcr.io/jerkeeler/aoestats-next-fixture@sha256:fixture ;;
esac
MOCK
printf '#!/bin/sh\necho "python3 $*" >> "$LOG"\n' > "$stage/bin/python3"
cp ops/deploy "$stage/seed/ops/"
for name in preflight smoke; do
  printf '#!/bin/sh\necho "%s $RELEASE $STATS_CONFIG" >> "$LOG"\n' "$name" > "$stage/seed/ops/$name"
done
cat > "$stage/seed/ops/stack" <<'MOCK'
#!/bin/sh
echo "stack $*" >> "$LOG"
case "$*" in
  *' pull '*) exit "${FAIL_PULL:-0}";;
  *' current --check-heads') exit "${FAIL_MIGRATION:-0}";;
esac
MOCK
chmod +x "$stage"/bin/* "$stage"/seed/ops/*

git init -q -b main "$stage/seed"
git -C "$stage/seed" add -A
git -C "$stage/seed" commit -qm old
old=$(git -C "$stage/seed" rev-parse HEAD)
mkdir "$stage/seed/backend"
touch "$stage/seed/backend/alembic.ini"
git -C "$stage/seed" add backend
git -C "$stage/seed" commit -qm new
new=$(git -C "$stage/seed" rev-parse HEAD)
git -C "$stage/seed" switch -q -c side
git -C "$stage/seed" commit -q --allow-empty -m side
side=$(git -C "$stage/seed" rev-parse HEAD)
git clone -q --bare "$stage/seed" "$stage/origin.git"
git clone -q "$stage/origin.git" "$stage/apps/aoestats-next"
app="$stage/apps/aoestats-next"
git -C "$app" reset -q --hard "$old"

deploy() { : > "$LOG"; (cd / && "$app/ops/deploy" "$@") > "$stage/out" 2>&1; }
refuse() {
  if deploy "$@"; then echo "FAIL deployed: $*"; exit 1; fi
  if [ -s "$LOG" ]; then echo "FAIL touched services: $*"; exit 1; fi
}
at() { git -C "$app" rev-parse HEAD; }

deploy
test "$(at)" = "$new" && test "$(git -C "$app" branch --show-current)" = main
config="$stage/apps/stats-config"
test "$(cat "$LOG")" = "python3 ops/check_topology.py --siblings
preflight $new $config
stack owner pull init web admin
stack owner up -d --no-build --pull never
stack owner run --rm --no-deps -T init /app/.venv/bin/alembic current --check-heads
stack owner ps -a
smoke $new $config"
grep -q "Previous release command: ops/deploy previous" "$stage/out"
grep -q "Z $new previous=previous ghcr.io/" "$config/deploys.log"

deploy "$old"
if grep -q alembic "$LOG"; then echo 'FAIL used Alembic with a legacy image'; exit 1; fi
test "$(at)" = "$old" && test -z "$(git -C "$app" branch --show-current)"
deploy
test "$(at)" = "$new"

NO_OWNER=1 deploy
grep -q 'stack aoe pull init web$' "$LOG"
grep -q 'stack aoe run .*alembic current --check-heads' "$LOG"

if FAIL_MIGRATION=1 deploy; then echo 'FAIL accepted outdated schema'; exit 1; fi
if grep -q '^smoke ' "$LOG"; then echo 'FAIL ran smoke on outdated schema'; exit 1; fi

refuse "$side"
grep -q 'is not on origin/main' "$stage/out"
refuse 0000000
touch "$app/ops/local"
refuse
rm "$app/ops/local"
mkdir "$app/.git/deploy.lock"
refuse
rmdir "$app/.git/deploy.lock"

# An unpublished image stops the release before any service restarts.
if FAIL_PULL=1 deploy; then echo 'FAIL deployed without images'; exit 1; fi
if grep -q ' up ' "$LOG"; then echo 'FAIL restarted without images'; exit 1; fi
test ! -e "$app/.git/deploy.lock"
test "$(wc -l < "$config/deploys.log")" -eq 4
echo 'PASS deploy latest, schema verification, rollback, owner detection, refusals and unpublished images'
