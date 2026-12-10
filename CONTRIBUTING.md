# Contributing to nycu

Thanks for helping. Issues and pull requests are welcome, from students, staff and agents. This file replaces the shared [zyx1121/.github](https://github.com/zyx1121/.github) guide for this repo.

## Before you start

- **Bug**: open a [bug report](https://github.com/zyx1121/nycu/issues/new?template=bug.yml) with the tool name and the redacted error.
- **New NYCU system**: open a [new system request](https://github.com/zyx1121/nycu/issues/new?template=new-system.yml) with its URL, so we agree on the tools before you build them.
- **Small fix**: open a pull request directly.
- Starter work carries the labels [good first issue](https://github.com/zyx1121/nycu/labels/good%20first%20issue), [help wanted](https://github.com/zyx1121/nycu/labels/help%20wanted) and [new-system](https://github.com/zyx1121/nycu/labels/new-system).

## Set up on your machine

You need [Bun](https://bun.sh) 1.3.13 (the version CI uses), [Node.js](https://nodejs.org) 20 or later, and [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/zyx1121/nycu && cd nycu
bun install --frozen-lockfile
bun run check
```

`bun run check` builds `dist/server.js`, type-checks, and runs every test. The tests use recorded fixtures and synthetic data, so they run offline and need no NYCU account. They never sign attendance.

To try your build in a client, point it at your clone:

```sh
claude mcp add nycu-dev -- node /path/to/nycu/dist/server.js
```

After any change, run `bun run build` and commit `dist/server.js`, because CI checks that the bundle is current.

Commit the rebuilt `.claude-plugin/plugin.json` and `.mcp.json` too. CI fails when they differ from a fresh build, and another Bun version builds a different `dist/server.js`.

## Add a new NYCU system

Every system has the same 3 parts. Copy the closest existing one: `payments` for a portal sign-on system, `timetable` for a public one.

1. **Login**: reuse `lib/_nycu_portal.py`. `token()` gives the portal token, and `relay()` signs in to a sub-system through the portal. Read credentials only through `secret()`.
2. **Script**: `scripts/<system>.py` is a uv script with its packages inline (PEP 723). Each command prints one JSON envelope through `lib/_envelope.py`.
3. **Tools**: `src/tools/<system>.ts` declares the tools with `scriptTool()`, and `src/tools/index.ts` lists them.
4. **Tests**: add `tests/test_<system>.py` with fixtures recorded from the real site, then scrubbed (see below). Add the script to the `test` command in `package.json`.

**Tool rules**:

- Name it `<system>_<verb>_<object>`, such as `nycu_list_payments`.
- Write the description as one sentence: when to use the tool, then what it returns.
- Declare `annotations`. A read is `readOnlyHint: true`.
- A tool that writes (signing in, selecting a course) needs `confirm=true`, and `dry_run` when the site has a confirmation step. Open an issue before you write one.
- No tool takes a password or a TOTP secret as a parameter.
- Tool names, parameters and output shapes are a public interface. Changing one is a breaking change.

## Never commit personal data

The repo is public. Before you commit a fixture, a log or a screenshot, remove:

- real names, student IDs, national ID numbers and employee numbers
- grades, scores, amounts and bank account numbers
- tokens, cookies, JWTs, `otpauth://` URIs and passwords
- HAR files, in any form (they hold every cookie of the session)

Replace each with a fake value of the same shape, such as `A123456789` or `王小明`. A test should check that the tool output never contains them.

## Pull requests

- PR titles follow [Conventional Commits](https://www.conventionalcommits.org): `feat: add regist grades`, `fix(e3p): keep hidden courses`. The subject is lowercase. We squash-merge, so the title becomes the commit on `main`, and [Release Please](https://github.com/googleapis/release-please) reads it to pick the next version and write the changelog.
- `feat` moves the minor version and `fix` moves the patch. Other types (`docs`, `test`, `refactor`, `ci`, `chore`) do not release.
- One topic per pull request. Fill in the template checklist.
- CI must be green. A maintainer merges, and the release pull request publishes to npm.

## Questions

Open an issue. For a security problem, read [SECURITY.md](https://github.com/zyx1121/.github/blob/main/SECURITY.md) instead of filing a public issue.
