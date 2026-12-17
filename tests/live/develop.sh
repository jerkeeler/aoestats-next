#!/bin/sh
# Check database selection without running Docker, migrations or Vite.
set -eu
cd "$(dirname "$0")/../.."
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/ops" "$stage/frontend" "$stage/backend" "$stage/private/tailnet" "$stage/bin"
cp ops/develop "$stage/ops/"
cd "$stage"
export PATH="$stage/bin:$PATH" LOG="$stage/log"

cat > bin/docker <<'MOCK'
#!/bin/sh
set -eu
case "$1" in
  start) echo "$*" >> "$LOG" ;;
  exec)
    test "$PGPASSWORD" = fixture
    echo "exec $4" >> "$LOG"
    exit "${CHECK_STATUS:-0}" ;;
  compose)
    test "$PG_PORT" = 55439
    case "$*" in
      *'up -d postgres') echo demo >> "$LOG" ;;
      *'psql '*) echo 'aoe_demo|postgres' ;;
    esac ;;
  *) exit 1 ;;
esac
MOCK
cat > bin/npm <<'MOCK'
#!/bin/sh
set -eu
test "$REDIS_URL" = ''
echo "$DATABASE_URL $*" >> "$LOG"
MOCK
printf '#!/bin/sh\necho "$*" >> "$LOG"\n' > bin/uv
chmod +x bin/*

echo WEB_DB_PASSWORD=fixture > private/tailnet/.env
ops/develop --live --open
test "$(cat log)" = "start aoestats-next-postgres-1
exec aoestats-next-postgres-1
postgresql://aoestats_web@127.0.0.1:55438/aoe_lobby run dev -- --host 0.0.0.0 --port 5274 --strictPort --open"

if CHECK_STATUS=1 ops/develop --live; then echo 'FAIL accepted failed database check'; exit 1; fi
: > log
: > private/tailnet/.env
if ops/develop --live 2>/dev/null; then echo 'FAIL accepted missing password'; exit 1; fi
test ! -s log

echo fixture > .env.demo-password
ops/develop
test "$(cat log)" = "demo
run --frozen alembic upgrade head
postgresql://postgres:fixture@127.0.0.1:55439/aoe_demo run dev -- --host 0.0.0.0 --port 5274 --strictPort"
echo 'PASS live and demo startup'
