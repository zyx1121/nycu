---
name: nycu-setup
description: Walk a user through the first-run setup of the NYCU MCP server (npx -y @zyx1121/nycu init) without ever seeing their password or TOTP secret. Use when an nycu tool reports missing credentials or "not logged in", or when the user asks to set up, log in to, reset or remove the NYCU tools.
---

# NYCU setup

The secrets are the user's student ID, portal password and TOTP secret. They stay on the user's machine. You never see them.

## Rules

1. Never ask the user to type a password, a TOTP code or a TOTP secret into the chat.
2. Never pass a secret to a tool, a command line or an environment variable you write.
3. If the user pastes a secret into the chat anyway, tell them to change the portal password and re-enrol two-step verification. Do not reuse the pasted value.

## Steps

1. Check the prerequisites: Node.js 20 or later (`node -v`) and uv (`uv --version`).
   - Install uv from https://docs.astral.sh/uv/getting-started/installation/ when it is missing.
2. Ask the user to run this in their own terminal, not through your shell tool:

   ```sh
   npx -y @zyx1121/nycu init
   ```

   - In Claude Code, the user can type `! npx -y @zyx1121/nycu init` so it runs in their session with a real prompt.
   - init asks for the student ID, the password (hidden) and the TOTP secret (hidden).
3. Tell the user where the TOTP secret comes from.
   - It is the otpauth:// URI in the QR code of the NYCU portal's two-step verification setup, or the secret key text shown beside it.
   - Re-enrolling two-step verification replaces the old authenticator entry, so the user should add the new one to their authenticator app too.
4. Read the result init prints.
   - "Portal login works" and "E3 works" mean setup is done.
   - A portal failure prints a hint. Help with the hint, then have the user run init again.
   - An E3 failure means the E3 password differs. Have the user run `npx -y @zyx1121/nycu login e3`.
5. Add the server to the client with the command init printed, then start a new session.
6. Verify with `timetable_list_semesters` (no login), then `nycu_whoami` and `e3p_whoami`.

## Remove everything

Ask the user to run `npx -y @zyx1121/nycu reset` in their terminal. It deletes the stored secrets and the cached portal and E3 tokens.
