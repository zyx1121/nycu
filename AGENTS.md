# nycu

An MCP server published to npm as `@zyx1121/nycu` and shipped as a Claude Code and Codex plugin. The server (`src/`, bundled by Bun for Node to `dist/server.js`) runs Python scripts (`scripts/`) through `uv run --script`. Read [README.md](README.md) first.

## Rules

- A tool that writes (attendance, logout) needs `confirm=true`, and attendance tools also take `dry_run`. Keep both.
- A tool that writes to a campus system (leave, course selection, course surveys, suggestions, and later forms) returns a preview unless `confirm=true`. List it in `PREVIEW_FIRST` in `tests/registry.test.ts`, and add a gate test with a fake opener that proves the submit request is never sent without confirm.
- Test campus writes live only up to the preview. A real submit needs the owner's approval first; until then the tool description and README say it is untested.
- Never pass a password or a TOTP secret through an MCP tool. Scripts read them through `secret()` in `lib/_nycu_portal.py`: first the store `nycu init` writes (`lib/_store.py`), then the older Keychain items and kilo secrets store.
- Never print a token, a token URL or a password in tool output, errors or logs.
- Keep tool names, parameters and output schemas stable. A change to any of them is a breaking change.
- `plugin.json` and `mcp.json` are the manifest sources. Do not hand-edit the generated `.claude-plugin/plugin.json`, `.mcp.json` or `dist/server.js`.
- Repository documents and code comments are English.
- Fixtures and test data are synthetic or scrubbed. See CONTRIBUTING.md.

## Where to run things

In Loki's environment, the MacBook is for editing and git only. Run `bun install`, the build and the tests on `ssh sandbox` in a login shell (`bash -lc`). Do not install dependencies in the iCloud clone.

## Verify

```sh
bun install --frozen-lockfile
bun run check
```

- Build with the Bun version that CI uses (`bun-version` in `.github/workflows/check.yml`). Another version produces a different `dist/server.js`, and the CI diff step fails.
- Do not test attendance writes against the real system. Use `dry_run`.

## Release

Release Please owns versions (`release-please-config.json`, `.release-please-manifest.json`). Never edit a version by hand.

1. Merge pull requests with Conventional Commit titles. Release Please keeps one release pull request open with the next version in `package.json`, `plugin.json`, `.claude-plugin/plugin.json` and `server.json`.
2. Merge the release pull request. `release-please.yml` tags `vX.Y.Z`, creates the GitHub release, publishes to npm through trusted publishing (OIDC, provenance) and publishes `server.json` to the official MCP registry.
3. Pin the new commit in [zyx1121/marketplace](https://github.com/zyx1121/marketplace) (see its AGENTS.md).

The server reads its version from `package.json` at run time, so a version bump does not change `dist/server.js`.
