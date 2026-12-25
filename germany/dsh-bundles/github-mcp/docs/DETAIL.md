![The DSH agent exchanges tool calls with the GitHub MCP server](preview.svg)

Connects the official `@modelcontextprotocol/server-github` MCP server over stdio (`npx -y`). After activation its tools register as `mcp__github__<tool>` — for example `mcp__github__search_repositories`, `mcp__github__list_issues`, `mcp__github__get_pull_request`, `mcp__github__create_issue`.

Authentication: set `GITHUB_PERSONAL_ACCESS_TOKEN` in the environment before launching DSH (scopes: `repo`, `read:org` as needed). Without a token the server runs anonymously — public repositories only, with lower rate limits.

## Fields

| Field | Value |
|---|---|
| serverName | `github` |
| transport | stdio |
| command | `npx -y @modelcontextprotocol/server-github` |
| token source | `process.env.GITHUB_PERSONAL_ACCESS_TOKEN` |
| startupTimeoutMs | 180000 (first npx download) |
| failOnStartupError | true |

## Operations

- Retry after failure: reinstall or reload this bundle; the entry reconnects automatically with backoff.
- Upgrade token: set `GITHUB_PERSONAL_ACCESS_TOKEN` and restart DSH, or edit the entry's config in Plugins.
