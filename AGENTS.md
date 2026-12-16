# Working on aoestats Next

Start with [architecture and decisions](docs/ARCHITECTURE.md) for the path from a Relic match to a ranked page. [README](README.md) covers setup and commands. Use the guide for the task at hand.

| Task | Start here |
| --- | --- |
| Watch real games locally or diagnose processing lag | [Local lobby runbook](docs/LOCAL-LIVE.md) |
| Change filters, rankings or query performance | [Statistics decisions](docs/ARCHITECTURE.md#statistics-and-counts) and [benchmark](PERFORMANCE.md) |
| Change tables, constraints or indexes | [SQLAlchemy models and Alembic migrations](README.md#database-migrations) |
| Review builds, change patches or use the owner site | [Patch operations](PATCHES.md) |
| Import history, restore data or verify backups | [Migration and recovery](MIGRATION.md) |
| Release to the server | Run `ops/deploy` on the server. See [routine releases](docs/AGENT-ROLLOUT.md#routine-releases), the [operator plan](docs/ROLLOUT.md) and [review](docs/REVIEW.md) |

## Before starting services

- On the development Mac, use **`aoe_lobby`** for the lobby-only watch. The default Compose database `aoe` contains a separate large dataset. Verify the resolved targets for init, web and workers before starting them. Bootstrap changes schema, grants and cluster-wide role passwords.
- Check existing Compose projects and scheduled jobs. Reuse the active session producer. Keep one Beat scheduler per stack and avoid running standalone and scheduled sweeps against the same database.
- Keep private provider code, session files, credentials and workstation overrides outside Git and application images. Avoid printing expanded Compose configuration, authenticated request URLs or token contents.

## Choosing checks

Run Python commands in `backend/` with `uv run` and frontend commands in `frontend/` with npm. Run Compose and `ops/` commands at the repository root. See [verification](README.md#verification) for the environment.

- Backend tests use a dedicated database ending in `_test` and a synthetic provider. Use `uv run pytest` with the relevant files in `tests/`. The browser suites use a separate `_demo` database.
- For frontend work, run `npm test` and `npm run check`. The latter checks both route trees. Exercise the relevant `tests/e2e/*.cjs` suite for browser behavior.
- For changes across workers, SQL grants, images or queues, use `sh tests/live/run.sh`. This isolated integration suite uses fixtures. A passing run still leaves real session acceptance and renewal to verify during live operation.

Keep the decision guide current when changing data ownership, processing guarantees or public behavior. Put operational commands in the relevant runbook so there is one place to update them.
