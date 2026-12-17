#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
project="aoe-offline-$(date +%s)-$$"
export PG_PORT=0 CACHE_PORT=0 WEB_PORT=0
WORKER_DB_PASSWORD=$(openssl rand -hex 32)
WEB_DB_PASSWORD=$(openssl rand -hex 32)
POSTGRES_PASSWORD=$(openssl rand -hex 32)
export WORKER_DB_PASSWORD WEB_DB_PASSWORD POSTGRES_PASSWORD
export ADMIN_DB_PASSWORD="" DISCORD_WEBHOOK_URL=""
prebuilt=${1:-}
case "$prebuilt" in
    --prebuilt) : "${AOE_RELEASE:?Specify the image tag built by ops/build}";;
    "") export AOE_RELEASE="$project" AOE_IMAGE_BASE=aoestats;;
    *) echo "Expected --prebuilt or no arguments" >&2; exit 2;;
esac
export LADDERS=3,4,13,14,1,2,15,16 PAGES_PER_LADDER=1
stack() {
    docker compose --env-file /dev/null -p "$project" -f compose.yaml -f compose.live.yaml -f tests/live/compose.yaml --profile live "$@"
}
# shellcheck disable=SC2329  # Invoked by the EXIT trap.
cleanup() {
    stack down -v
    if [ -z "$prebuilt" ]; then
        docker image rm "aoestats-data:$project" "aoestats-web:$project" >/dev/null 2>&1 || :
    fi
}
trap cleanup EXIT
if [ -z "$prebuilt" ]; then stack build init web; fi
stack pull postgres redis broker --policy missing
stack up -d --wait --no-build --pull never postgres
alembic() { stack run --rm --no-deps -T init /app/.venv/bin/alembic "$@"; }
# Check the packaged migrations and rollback before the normal release path.
stack run --rm --no-deps -T init
alembic downgrade 0001
stack up -d --no-build --pull never
alembic current --check-heads
alembic check
echo 'PASS: Alembic bootstrap, downgrade, upgrade and SQLAlchemy schema comparison'
stack exec -T maintenance /app/.venv/bin/python -c 'from aoestats.workers.jobs import sweep, weekly; sweep.delay(); weekly.delay()'
for _ in $(seq 1 45); do
    if [ "$(stack exec -T postgres psql -U postgres -d aoe -Atc "
        select count(*)=1 and bool_and(id=777001 and attempts=2 and state='done')
        and (select count(*)=1 and bool_and(patch=188329) from game)
        and (select count(*)=1 and bool_and(number=188329 and published) from published.patch)
        and (select count(*) from poll_page)=8 from live_match")" = t ]; then
        if [ "$(stack exec -T redis redis-cli --raw get aoe:match-count:aoe)" != 1 ]; then
            sleep 1
            continue
        fi
        stack exec -T web node -e '
          fetch("http://127.0.0.1:3000/api/stats").then(async response => {
            const data = await response.json()
            if (response.status !== 200 || data.matches !== 1 || data.rows.civs.length !== 2) process.exit(1)
            console.log("PASS: one ranked match, two civilizations, delayed history, eight ladders")
          })'
        stack exec -T web node --input-type=module -e '
          import pg from "pg"
          const db = new pg.Client({connectionString:process.env.DATABASE_URL})
          await db.connect()
          const {rows:[r]}=await db.query("select current_user")
          if (r.current_user !== "aoestats_web") throw Error("privileged web login")
          for (const query of ["select * from public.inbox", "select profile_id from public.seat",
                               "select * from public.mastery_pick",
                               "select * from public.live_match", "select * from public.users",
                               "select * from public.admin_session", "select * from public.patch_review"]) {
            try { await db.query(query); throw Error("unexpected permission") }
            catch (err) { if (err.code !== "42501") throw err }
          }
          await db.query("select * from mastery(null,null,null,null,null,null,null,false)")
          await db.query("select * from mastery_summary")
          await db.query("begin read write")
          try { await db.query("delete from public.news where false"); throw Error("unexpected write permission") }
          catch (err) { if (err.code !== "42501") throw err }
          await db.query("rollback")
          await db.end()
          for (const path of ["/admin","/admin/patches","/admin/changelog","/login","/login/callback"]) {
            const res = await fetch("http://127.0.0.1:3000"+path,{redirect:"manual"})
            if (res.status !== 404 || res.headers.has("set-cookie")) throw Error(path+" "+res.status)
          }
          for (const path of ["/","/civs/magyars","/maps/arabia","/insights","/sitemap.xml","/api/healthcheck"]) {
            const res = await fetch("http://127.0.0.1:3000"+path)
            if (!res.ok) throw Error(path+" "+res.status)
          }
          console.log("PASS: restricted frontend role and public pages")'

        stack exec -T web node --input-type=module -e '
          import { createHash } from "node:crypto"
          const base = "http://127.0.0.1:3000"
          // The synthetic game starts exactly at midnight UTC on November 1.
          for (const [date, matches] of [["2026-10-31", 0], ["2026-11-01", 1], ["2026-11-02", 0]]) {
            const report = await fetch(base+"/api/stats?from="+date+"&to="+date+"&interval=week")
            if (!report.ok || (await report.json()).matches !== matches) throw Error("Wrong count on "+date)
          }
          console.log("PASS: UTC day boundaries on the restricted ranked API")
          const count = await fetch(base+"/api/match-count")
          if (!count.ok || (await count.json()).total !== 1) throw Error("Incorrect match total")
          const html = await (await fetch(base+"/backups")).text()
          const urls = [...new Set(html.match(/\/backups\/[0-9-]+\/(?:matches|players)\.parquet/g))]
          if (urls.length !== 2) throw Error("Missing weekly export")
          for (const url of urls) {
            const bytes = Buffer.from(await (await fetch(base+url)).arrayBuffer())
            const hash = createHash("sha256").update(bytes).digest("hex")
            if (!html.includes(hash) || bytes.subarray(0,4).toString() !== "PAR1") throw Error(url)
          }
          console.log("PASS: weekly task and both public checksums")'
        sh tests/live/edge.sh "$project"
        exit 0
    fi
    sleep 1
done
stack ps -a
exit 1
