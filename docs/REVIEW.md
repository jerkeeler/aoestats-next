# Production readiness review

**Updated 15 December 2026.** Three reviewers signed off on the earlier local rehearsal. The shared login and AoE image workflow were subsequently tested separately. The current release still needs the [cutover checks](ROLLOUT.md). No live authentication, DNS changes, server access or production deployment were part of these tests.

![Single-server architecture](architecture.png)

## Findings and decisions

| Boundary | Initial finding | Control and evidence |
| --- | --- | --- |
| Public application | The router could ship owner URLs and the web login could write sessions, news and patch edits. | Separate route trees, images, credentials and networks. Anonymous browser tests check HTML, loaded JS, methods, data URLs and cookies. The public image omits owner routes. The optional owner build shares the HTTPS origin and authenticates each owner request on a separate backend. |
| SQL | The web process could read more than published statistics. Ingestion used the database owner. Queries include dynamic clauses. | The bootstrap provisions separate roles, rejects shared passwords and grants SELECT on explicit views to the web login. Workers have table-specific grants. Only bootstrap needs superuser access in the app. Request values use parameters. Sort, grouping, predicates and column expressions come from controlled branches. Tests verify denials even in a read-write transaction. |
| Ingestion | Opaque matches were kept for retries. URLs and alerts could contain private details. | New AoE inbox records retain IDs, a normalized error and at most a validated build ID. Retry fetches by ID. SQL logging hides parameters. Worker logs and notifications omit credential URLs. Historical rows remain unchanged. |
| Downloads | Private schemas could enter public downloads. | AoE allows two Parquet schemas, validates manifests and rejects symlinks. Public exports omit player profile IDs and raw data. Test downloads matched both digests. AoM retains its existing export format. |
| Private code | The collectors need access to game-specific operations. | Steam login lives in relic-token-server. AoE decoding lives in relic-match-codec. Only selected collectors receive read-only provider mounts. The public image contains neither provider code nor session volumes. |
| Proxy and network | Forwarded client claims were trusted unconditionally. Internal ports remained mapped and the second site could activate too early. | Caddy manages forwarding headers. Separate proxy networks and explicit service memberships isolate databases, caches and the AoE task broker. Only Caddy binds public ports. The second virtual host requires activation. Test fixtures verified both configurations, permitted downloads and negative paths. |
| Runtime | Older Steam dependencies had known advisories. Session readers must be isolated. | Locked dependency overrides, offline compatibility tests, one worker with two locked volumes, restricted file mode and UID, no listening token API. One Steam authentication supplies both games. Each game has its own ticket, retry state and renewal deadlines. |
| QA | Views broke a tournament grouping query and client navigation intercepted an API example. | Fixed both, updated browser checks, verified production builds and captured a synthetic walkthrough. |

## Verification record

- Security reviewer passed 53 backend tests, Ruff and two provisioning runs on an isolated PostgreSQL 17 demo with 18,016 games. Verified runtime logins and public, owner and worker permissions.
- Shared worker verification passed 26 token tests including independent renewal, retries, rotation, writer locks and Steam message compatibility. The offline image test used synthetic values in disposable named volumes. Each reader saw only its title. Nine private AoE codec tests passed.
- QA reviewer passed 28 AoE frontend unit tests, both Svelte checks, seven public Chrome suites and mocked Steam owner workflows. Coverage included 390, 840 and 1440 pixel widths, public ranking and detail controls, tournaments, API, CSP and downloads.
- The [branch workflow](../.github/workflows/images.yml) built the three AoE images and passed the isolated Compose pipeline. It tested delayed delivery, duplicate prevention, eight ladders, database denials, downloads and rollback of simulated route changes. Caddy tests passed with existing AoM filenames and private paths blocked. The AoM repository returned to its original release process and existing token-client commit. Earlier experimental AoM changes and their test counts are excluded.
- AoE npm audit and pinned production Python audit returned no known findings. The token registry audit passed after dependency overrides. The Git Steam fork, operating system layers, whole AoM dependency graph and historical repository contents were outside that result. Recheck release artifacts and advisories before deployment.

## Residual risk

- The host and Docker administrators can access all containers, mounts, secrets and databases. Isolate Docker access, keep backups encrypted off-host, monitor storage and plan for a full host outage. There is no automatic host failover.
- The AoE footer intentionally counts games across the database. Public ranked exports still include match IDs. AoM publishes its existing player, leaderboard and replay data. Confirm those publication policies before opening traffic. Review the existing AoM CSV and replay fields before accepting them for publication. Keep private archives outside the public mounts. Previously published copies cannot be recalled by these changes.
- AoMStats continues to use its own build and deploy scripts. Caddy blocks AoM administration and routes AoE administration to the owner service. Only AoE has separate public and owner images. Existing AoM features, client route metadata and data policies remain under the AoM release process.
- A failure of the single Steam connection can affect both consumers. Validate that the chosen account holds both game licenses, that each title accepts its ticket and that each session refreshes without invalidating the other.
- The owner service shares the public browser origin and uses outbound Steam authentication. Keep admin and login responses out of CDN caches. Use a dedicated browser profile. Real provider acceptance, renewal, TLS, restore time, capacity and production query latency remain site checks. A clean audit cannot guarantee the absence of SQL injection or undiscovered defects.

The review criteria included [OWASP on SQL parameters, allowlists and least privilege](https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html), [Docker network isolation](https://docs.docker.com/compose/how-tos/networking/), [Compose override behavior](https://docs.docker.com/reference/compose-file/merge/) and [Caddy forwarding headers](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy#defaults).
