#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
project="aoe-offline-$(date +%s)-$$"
export PG_PORT=0 CACHE_PORT=0 WEB_PORT=0
export WEB_DB_PASSWORD="$(openssl rand -hex 32)" POSTGRES_PASSWORD="$(openssl rand -hex 32)" LADDERS=3,4,13,14,1,2,15,16 PAGES_PER_LADDER=1
stack() {
    docker compose -p "$project" -f compose.yaml -f compose.live.yaml -f tests/live/compose.yaml --profile live "$@"
}
trap 'stack down -v' EXIT
stack build init web
stack up -d --no-build
stack exec -T maintenance /app/.venv/bin/python -c 'from aoestats.workers.jobs import sweep, weekly; sweep.delay(); weekly.delay()'
for i in $(seq 1 45); do
    if [ "$(stack exec -T postgres psql -U postgres -d aoe -Atc "
        select count(*)=1 and bool_and(id=777001 and attempts=2 and state='done')
        and (select count(*) from game)=1
        and (select count(*) from poll_page)=8 from live_match")" = t ]; then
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
          for (const query of ["select * from inbox", "select profile_id from seat", "select * from live_match"]) {
            try { await db.query(query); throw Error("unexpected permission") }
            catch (err) { if (err.code !== "42501") throw err }
          }
          await db.end()
          for (const path of ["/","/civs/magyars","/maps/arabia","/insights","/sitemap.xml","/api/healthcheck"]) {
            const res = await fetch("http://127.0.0.1:3000"+path)
            if (!res.ok) throw Error(path+" "+res.status)
          }
          console.log("PASS: restricted frontend role and public pages")'

        stack exec -T web node --input-type=module -e '
          import { createHash } from "node:crypto"
          const base = "http://127.0.0.1:3000"
          const html = await (await fetch(base+"/backups")).text()
          const urls = [...new Set(html.match(/\/backups\/[0-9-]+\/(?:matches|players)\.parquet/g))]
          if (urls.length !== 2) throw Error("Missing weekly export")
          for (const url of urls) {
            const bytes = Buffer.from(await (await fetch(base+url)).arrayBuffer())
            const hash = createHash("sha256").update(bytes).digest("hex")
            if (!html.includes(hash) || bytes.subarray(0,4).toString() !== "PAR1") throw Error(url)
          }
          console.log("PASS: weekly task and both public checksums")'
        exit 0
    fi
    sleep 1
done
stack logs --tail 15
exit 1
