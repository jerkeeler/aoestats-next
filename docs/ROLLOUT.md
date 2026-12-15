# Single-server rollout for operators

**15 December 2026 · Production plan.** The two sites share Caddy and one Relic token service. They have separate release processes, databases and queues. Deploy AoE Stats Next and move public traffic in the same window. The new database collects forward. Historical migration is a separate project.

![Production design](architecture.png)

## What changes when a release ships

| Component | Build and release | What stays running |
| --- | --- | --- |
| AoE Stats Next | [GitHub Actions](../.github/workflows/images.yml) builds and tests three Linux amd64 images on branch pushes. Successful main pushes publish all three to GHCR with the commit SHA. An approved operator or agent pulls and starts that revision. | AoMStats, token service and Caddy |
| AoMStats | Its existing `./deploy.sh` and server update script handle tests, versioning, builds, registry and deployment. Its frontend joins the Caddy network and relevant processes read the Athens volume. | AoE Stats Next, token service and Caddy |
| Relic token server | Build and deploy once from its private repository. One worker uses a single Steam account and two game-specific tickets. | Both applications stay up. Session-dependent polling can pause during a credential outage. |
| Private codec | Pin an approved checkout and mount the required packages read-only into AoE collectors. Restart affected collectors after a change. | Public site, AoMStats and token service |
| Caddy | Independently managed Compose project. Validate and reload for route changes. | Both application stacks |

There is no push-triggered server deployment. The AoE workflow needs no Steam credentials, production configuration, other repositories or server login. Follow the [agent runbook](AGENT-ROLLOUT.md) for the exact checks and commands.

## Before rollout

- Use a Linux amd64 host with Docker Compose supporting `!override` and `!reset` (2.24.4+), Git, POSIX shell, curl and Python 3.11+. Keep the application services in containers. Restrict SSH and Docker access. Caddy is the public listener on TCP 80 and 443.
- Retain the current AoM installation, its data paths, named volumes, restart policies, deployment credentials and release tag. Keep the existing Caddy certificate volume and original DNS records. Verify encrypted off-host backups with a restore in disposable storage. Record free space, latency, error rates and recovery time before starting.
- Keep `aoestats-next`, `relic-match-codec` and `server-caddy` as siblings. The token repository is an independent checkout. The agent needs a read-only GHCR login on the server and access to the approved release checkouts. Record all commit IDs, registry digests and the previous release. Keep private packages readable by UID 10001 and writable only by release operators.
- Use an operator-only configuration directory, normally `/etc/stats` with mode 0700 and files with mode 0600. Use a clean shell without inherited application variables. Avoid printing resolved Compose configuration.

| Configuration | Contents |
| --- | --- |
| `caddy.env` | `AOMSTATS_DATA_DIR` set to the existing absolute AoM data path. Verify only approved CSVs and replay files are served. |
| `relic.env` | One Steam login entitled to both games. Supply `STEAM_USER`, `STEAM_PASSWORD` and one of `STEAM_SHARED_SECRET` or `STEAM_MAFILE`. See the private token repository for the optional Guard file mount. |
| Existing AoM settings | Retain the app's own environment and deploy credentials. Move old Steam login credentials, Guard files and token files outside AoM mounts. Keep the profile API key. Use the default `relic-tokens` volume or align its name with the producer. |
| `aoe.env` | Independent `POSTGRES_PASSWORD`, `WEB_DB_PASSWORD` and `WORKER_DB_PASSWORD` values generated with `openssl rand -hex 32`. Set current `AGE2_APP_BINARY_CHECKSUM` and `AGE2_DATA_CHECKSUM`. Optional settings include `DISCORD_WEBHOOK_URL` and [owner credentials](../PATCHES.md). `AGE2_VOLUME` defaults to `relic-age2-tokens`. |

## Initial cutover

1. **Shared Caddy.** Verify the existing AoM frontend through its proxy network alias before releasing the old proxy's ports. Keep the AoE route inactive. Validate TLS, public paths and private-path denials. Roll back by stopping the new proxy and restarting the retained proxy with its previous configuration.
2. **Shared token server.** Stop all former writers before authenticating. Start the single producer and check both files for fresh publication and rotation. Each consumer mounts only its game's volume read-only. Never attach both games to the same named volume. If either ticket fails, investigate the account's access before proceeding. Stop the shared producer before restoring a previous writer.
3. **AoMStats.** Use the established deployment script for the release with the Caddy alias and Athens token reader. Verify incoming lobbies after renewal, queue activity, ordinary login, downloads and replays. Use the application's existing rollback procedure with a compatible version. Avoid reintroducing a bundled proxy or second Steam login.
4. **AoE Stats Next.** Prepare DNS, CDN, TLS and the previous traffic target for rollback before starting. Launch the tested release and queue the initial ladder sweep. As soon as patch assignment and readiness checks pass, activate the AoE route on the running Caddy proxy and move public traffic. Verify both sites immediately. There is no separate private collection period. When enabled, deploy the separate owner build per [patch operations](../PATCHES.md) and verify the Steam redirect and unauthenticated denials.

## Observe and recover

After traffic moves, observe at least one scheduled 15-minute sweep and one real session renewal for both titles. Check both sites again after 24 hours and after the first Sunday export. Investigate a scan older than 90 seconds, overdue work beyond five minutes, increasing failures, repeated login rejection, low disk headroom or a latency regression. A shared Steam outage affects both collectors. Each game retries its own upstream failures independently.

During a failed AoE cutover, restore the previous traffic target, allow DNS to drain and withdraw the new route. Withdraw immediately for an access-control incident. Preserve database, broker and weekly volumes for investigation. For an application rollback select the previous published SHA, matching Compose and codec revisions and confirm schema compatibility. A private database backup is needed for data recovery. Weekly public exports cover only selected columns.

See [review scope and limitations](REVIEW.md) before signing off production.
