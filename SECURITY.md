# Security

## Report a concern privately

Use [GitHub's private reporting form](https://github.com/jerkeeler/aoestats-next/security/advisories/new) when available. If the form is unavailable, ask [the maintainer](https://github.com/jerkeeler) for a private contact channel. A public issue requesting contact should contain no details about the concern.

Include the affected revision, component, impact and a minimal example using generated data. Remove credentials, cookies, request URLs with query strings, player information and private provider details. Keep logs, database dumps and screenshots of real sessions out of public issues and pull requests.

If a secret was disclosed, revoke or rotate it immediately. Identify affected services and review access logs privately. Removing a file in a new commit leaves earlier copies in history. Coordinate any cleanup of branches, tags, pull requests, cached copies and workflow logs with the repository owner. See [GitHub's removal guide](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository).

## Before pushing

Use the [generated demo](README.md#run-locally) or the synthetic provider in `tests/live`. Keep the live provider, session files, credentials, machine-specific overlays and private archives outside tracked files and image build contexts. Files in `frontend/static` can be served directly during development.

Review staged paths and inspect the diff privately. With Gitleaks installed, run these checks from the repository root.

```sh
git diff --cached --name-only
git ls-files -ci --exclude-per-directory=.gitignore
gitleaks git --staged --redact --ignore-gitleaks-allow
```

The second command should print nothing. The [workflow](.github/workflows/images.yml) also checks commit history after a push. Detection has limits, especially for proprietary code, personal information and unfamiliar credential formats.

## Before changing visibility

- Review all branches, tags and pull request heads in a fresh checkout. Check commit messages, author and committer addresses, binary metadata, licenses and permission to redistribute third-party assets. Review operational documentation for information intended only for maintainers.
- Run `gitleaks git --redact --ignore-gitleaks-allow --log-opts="--all --full-history -m"` and `git log --all --format=%B | gitleaks stdin --redact --ignore-gitleaks-allow`. Check deleted files and historically used development credentials. Rotate any credentials still in use.
- Review issues, PR discussions, releases, packages, artifacts, job summaries and [Actions history and logs](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/setting-repository-visibility#making-a-repository-public). Repeat the check for runs created during review.
- Verify branch protection for `main`, required checks, fork workflow approvals, least-privilege Actions permissions and access to registry packages. Enable private reporting, Dependabot alerts, secret scanning and push protection as availability permits. Verify the reporting form from a contributor account.

## Logs and deployment

Log operation names, status, counts and route templates. Keep exception payloads, authentication callbacks, webhook URLs, HTTP headers, SQL parameters and expanded Compose settings out of shared logs. Check the private provider, PostgreSQL, proxy and CDN separately. Confirm that access logs omit query strings and cookies, limit retention and restrict log access. Use synthetic values to check failure paths.

Use [the rollout checks](docs/AGENT-ROLLOUT.md) to verify the public and owner boundaries. Keep recovery archives separate from [weekly public downloads](MIGRATION.md#backups-and-recovery).
