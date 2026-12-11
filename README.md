<div align="center">

<h1>NYCU</h1>

<p><strong>NYCU E3, timetable, portal and campus systems as MCP tools for your agent.</strong></p>

[![CI](https://img.shields.io/github/actions/workflow/status/zyx1121/nycu/check.yml?branch=main&style=flat-square&label=CI)](https://github.com/zyx1121/nycu/actions)
[![npm](https://img.shields.io/npm/v/@zyx1121/nycu?style=flat-square)](https://www.npmjs.com/package/@zyx1121/nycu)
[![Glama](https://img.shields.io/badge/Glama-MCP%20server-blue?style=flat-square)](https://glama.ai/mcp/servers/zyx1121/nycu)
[![Contributions welcome](https://img.shields.io/badge/contributions-welcome-2ea44f?style=flat-square)](CONTRIBUTING.md)
[![License](https://img.shields.io/github/license/zyx1121/nycu?style=flat-square)](LICENSE)

**English** | [繁體中文](README.zh-TW.md) | [简体中文](README.zh-CN.md)

</div>

```console
$ timetable_list_semesters
{"data": ["1152", "1151", "114X", "1142", "1141", ...], "metadata": {"count": 83}}
```

NYCU (陽明交大) students juggle E3, the course timetable, the portal and several campus systems. This MCP server gives Claude, Codex, VS Code and Cursor 79 tools for them, and your password and TOTP secret never leave your machine.

## Features

- **Reads E3**: courses, assignments, deadlines, grades, feedback, forums and material downloads (15 tools).
- **Searches the public timetable**: courses, class times, seats left and syllabi, with no login (5 tools).
- **Reads the registrar**: semester GPA and rank, course grades, and the enrollment certificate (3 tools).
- **Handles course selection**: enrolled courses, wish lists, withdrawals and windows, plus plan, add, drop, withdraw and cancel a withdrawal, and the end-of-term course survey, each with a preview first (14 tools).
- **Handles class leave**: lists forms, checks each sign-off step, applies for leave and withdraws a pending form, with a preview before anything is sent (4 tools).
- **Reads E3 early warnings and handles E3 mail**: mid-term warnings, the E3 mailbox teachers use for notices, and writing a message after a preview (4 tools).
- **Searches the library**: books, theses and articles with shelf and availability, with no login, plus your loans, holds and fines (2 tools).
- **Sends suggestions to the university**: lists yours and their handling, and submits a new one after a preview (4 tools).
- **Checks thesis submission**: progress through the 9 steps, rejections and the file log (1 tool).
- **Books classrooms**: room groups per campus, rooms free for a slot, booking reasons, your bookings, and booking or cancelling a room after a preview (6 tools).
- **Reads student affairs**: conduct score with rewards and penalties, financial aid windows and applications, graduation requirements, and the digital student ID (4 tools).
- **Handles your student card**: your cards and loss reports, and reporting a card lost or cancelling a pending report after a preview (3 tools).
- **Checks the mail room**: registered letters and parcels waiting for you (1 tool).
- **Gets tuition documents**: bills, payment notes and payment receipts (2 tools).
- **Searches the phone directory**: units and staff with their extensions, with no login (1 tool).
- **Uses the portal session**: identity, systems and events through NYCU single sign-on (5 tools).
- **Signs part-time attendance**: status, sign-in and sign-out, with `confirm` and `dry_run` (3 tools, macOS), plus an [opt-in schedule](docs/parttime-schedule.md).
- **Lists university payments**: cashier reimbursements with their voucher memo, and payroll batches (1 tool).
- **Lists every pay item**: lecture fees, travel reimbursements and other income from the salary system (1 tool).

## Quick start

You need [Node.js](https://nodejs.org) 20 or later and [uv](https://docs.astral.sh/uv/getting-started/installation/). uv installs Python by itself.

1. Run the setup in your terminal. It asks for your student ID, password and TOTP secret, then tests a login:

   ```sh
   npx -y @zyx1121/nycu init
   ```

2. Add the server to your client:

   | Client | Install |
   |--------|---------|
   | Claude Code | `claude mcp add --scope user --transport stdio nycu -- npx -y @zyx1121/nycu` |
   | Claude Code plugin | `claude plugin marketplace add zyx1121/marketplace`, then `claude plugin install nycu@zyx1121` |
   | Codex | `codex mcp add nycu -- npx -y @zyx1121/nycu` |
   | Muse Code | `muse mcp add nycu --user -- npx -y @zyx1121/nycu` (writes `~/.config/muse/settings.json`) |
   | Claude Desktop | add the JSON below to `claude_desktop_config.json` (Settings, Developer, Edit Config) |
   | VS Code | [![Install in VS Code](https://img.shields.io/badge/VS_Code-Install_Server-0098FF?style=flat-square&logo=visualstudiocode&logoColor=white)](https://insiders.vscode.dev/redirect/mcp/install?name=nycu&config=%7B%22command%22%3A%22npx%22%2C%22args%22%3A%5B%22-y%22%2C%22%40zyx1121%2Fnycu%22%5D%7D) |
   | Cursor | [![Install in Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/en/install-mcp?name=nycu&config=eyJjb21tYW5kIjoibnB4IiwiYXJncyI6WyIteSIsIkB6eXgxMTIxL255Y3UiXX0%3D) |

   ```json
   { "mcpServers": { "nycu": { "command": "npx", "args": ["-y", "@zyx1121/nycu"] } } }
   ```

3. Start a new session and ask "Which E3 assignments are due this week?".

> [!NOTE]
> **Security**: your credentials stay on your machine. init stores them in the OS credential store (macOS Keychain, Windows Credential Manager or Linux Secret Service), or in a mode 600 file when none is available. No tool takes a password, so an agent never sees one. `npx -y @zyx1121/nycu reset` removes everything.

## Setup

`npx -y @zyx1121/nycu init` does 4 things:

1. Asks for your student ID, portal password and TOTP secret at hidden prompts.
2. Stores them in the OS credential store, under the service name `nycu`.
3. Installs Chromium for the portal login, logs in once, and gets an E3 token with the same password.
4. Prints the install command for each client and marks the ones it found.

**The TOTP secret**: it is the `otpauth://` URI inside the QR code the portal showed when you set up two-step verification. init accepts the URI or the base32 secret in it. Some authenticator apps can export it; otherwise look in the portal's two-step verification settings, and keep your authenticator app in step with any change there.

**Salary system**: salaryweb has its own password, with your national ID number as the user name. init asks for it at the end, and you can skip it. salaryweb locks the account after 6 wrong passwords.

**Agents**: the [`nycu-setup` skill](skills/nycu-setup/SKILL.md) tells an agent how to walk you through init. You type the secrets in your terminal, never in the chat.

**Meta Muse**: the Muse agent runs on its own cloud VM, so it can install and run nycu there. Paste this prompt into Muse:

```text
Install the NYCU MCP server (npm package @zyx1121/nycu) on your VM and use it for my NYCU questions.
1. Install Node.js 20 or later and uv (https://docs.astral.sh/uv/).
2. Check which NYCU systems your VM can reach: run curl -s -o /dev/null -w "%{http_code}\n" on https://portal.nycu.edu.tw/, https://e3p.nycu.edu.tw/, https://timetable.nycu.edu.tw/ and https://cos.nycu.edu.tw/, and tell me the results.
3. Ask me for NYCU_STUDENT_ID, NYCU_PASSWORD and NYCU_TOTP through your secure credentials prompt. Never ask for them in chat, never print them, and give them to nycu only as environment variables.
4. With those variables set, run npx -y @zyx1121/nycu login e3 to get an E3 token.
5. Run npx -y @zyx1121/nycu as an MCP server over stdio, list its tools, and call timetable_list_semesters to check that it works.
```

> [!WARNING]
> This prompt has not been tried in Muse yet. With it, your password and TOTP secret live on Meta's VM, not on your machine. nycu reads them from `NYCU_STUDENT_ID`, `NYCU_PASSWORD` and `NYCU_TOTP` (an `otpauth://` URI or the base32 secret) only when nothing is stored. Some NYCU systems do not answer outside Taiwan; see [Limits](#limits).

| Stored item | Where | Remove with |
|-------------|-------|-------------|
| Student ID, password, TOTP secret, salary password | OS credential store, service `nycu`, or `~/.config/nycu/credentials.json` (mode 600) | `npx -y @zyx1121/nycu reset` |
| Portal token cache | `~/.config/nycu/portal.json` | `nycu_logout` or `reset` |
| E3 token | `~/.config/nycu/e3p.json` | `e3p_logout` or `reset` |

## Usage

| Service | Tools | Needs |
|---------|-------|-------|
| E3 | `e3p_whoami`, `e3p_list_courses`, `e3p_list_assignments`, `e3p_list_due`, `e3p_list_announcements`, `e3p_get_discussion`, `e3p_list_discussions`, `e3p_list_updates`, `e3p_list_notifications`, `e3p_list_quizzes`, `e3p_get_submission`, `e3p_list_grades`, `e3p_get_content`, `e3p_download_file`, `e3p_logout` | an E3 token |
| Timetable | `timetable_list_semesters`, `timetable_search_courses`, `timetable_lookup_courses`, `timetable_get_syllabus`, `timetable_get_periods` | nothing |
| Registrar | `regist_list_semesters`, `regist_list_grades`, `regist_get_certificate` | init |
| Course selection | `cos_get_status`, `cos_list_courses`, `cos_list_wishes`, `cos_list_withdrawals`, `cos_list_planned`, `cos_plan_course`, `cos_unplan_course`, `cos_add_course`, `cos_drop_course`, `cos_withdraw_course`, `cos_cancel_withdrawal`, `cos_list_surveys`, `cos_get_survey`, `cos_answer_survey` | init |
| Class leave | `leave_list_forms`, `leave_get_form`, `leave_apply`, `leave_withdraw` | init and the campus network or VPN |
| E3 warnings | `e3p_list_warnings` | init |
| E3 mail | `e3p_list_mail`, `e3p_get_mail`, `e3p_send_mail` | init |
| Library | `library_search`, `library_get_account` | nothing for search, init for the account |
| Suggestions | `policyhub_list_suggestions`, `policyhub_get_suggestion`, `policyhub_list_announcements`, `policyhub_submit_suggestion` | init |
| Thesis | `thesis_get_status` | init |
| Classrooms | `classroom_list_campuses`, `classroom_find_free`, `classroom_list_reasons`, `classroom_list_bookings`, `classroom_book`, `classroom_cancel_booking` | init |
| Student card | `card_get_cards`, `card_report_loss`, `card_cancel_loss` | init |
| Student affairs | `saoffice_get_conduct`, `saoffice_list_aid`, `eportfolio_get_portfolio`, `dsid_get_card` | init |
| Mail room | `mail_list_pending` | init |
| Tuition | `tuition_list_bills`, `tuition_download` | init and the campus network or VPN |
| Phone directory | `phonebook_search` | nothing |
| Portal | `nycu_setup`, `nycu_whoami`, `nycu_list_systems`, `nycu_list_events`, `nycu_logout` | init and Chromium |
| Payments | `nycu_list_payments` | init |
| Salary | `nycu_list_salary` | the salary password from init |
| Attendance | `parttime_get_status`, `parttime_sign_in`, `parttime_sign_out` | init, macOS and the campus network |

- **Attendance writes are real**: `parttime_sign_in` and `parttime_sign_out` need `confirm=true`. Run them with `dry_run` first.
- **Attendance is tested without submitting**: the sign-in and sign-out flow is checked up to the confirmation page, not with a real record.
- **The enrollment certificate is an image**: the registrar issues a free JPEG. `regist_get_certificate` saves it as is, or wraps it in a PDF with `format=pdf`.
- **Campus writes preview first**: the leave, course selection, course survey, suggestion, E3 mail, classroom booking and card loss write tools only return a preview until you pass `confirm=true`.
- **Course selection writes are partly tested**: planning and unplanning a course ran for real (a draft nobody sees). Add, drop, withdraw and cancel ran up to the preview; selection was closed.
- **Leave writes are tested without sending**: the apply preview runs against the real system; the final submit and `leave_withdraw` have not been sent for real yet.
- **Survey and suggestion sends are untested**: `cos_answer_survey` and `policyhub_submit_suggestion` ran up to the preview; neither has sent for real yet.
- **Mail, booking and card loss sends are untested**: `e3p_send_mail`, `classroom_book`, `classroom_cancel_booking`, `card_report_loss` and `card_cancel_loss` ran up to the preview against the real systems; none has sent for real yet.
- **The E3 mail preview makes a draft**: it opens a draft to look up the recipients, then discards it.
- **Library renewal is not built**: Primo's renew request has not been captured from a real loan yet.
- **Reading E3 mail marks it read**: `e3p_get_mail` opens the message as the website does.
- **Mail search uses your name**: `mail_list_pending` searches the mail room by name, so a namesake's letters can appear.
- **Other E3 credentials**: when E3 rejects your portal password, run `npx -y @zyx1121/nycu login e3`.

## Configuration

| Setting | Where | Default |
|---------|-------|---------|
| Portal token | `NYCU_PORTAL_CONFIG` | `~/.config/nycu/portal.json` |
| E3 token | `NYCU_E3P_CONFIG` | `~/.config/nycu/e3p.json` |
| E3 overrides | `NYCU_E3P_TOKEN`, `NYCU_E3P_USERID`, `NYCU_E3P_BASE`, `NYCU_E3P_SERVICE` | from the E3 token file |
| Credential store | `NYCU_CREDENTIAL_STORE=file` forces the mode 600 file | the OS credential store |
| Secrets without init | `NYCU_STUDENT_ID`, `NYCU_PASSWORD`, `NYCU_TOTP`, and `NYCU_NATIONAL_ID`, `NYCU_SALARY_PASSWORD` for salaryweb; read only when nothing is stored | unset |
| Platform override, tests only | `NYCU_FORCE_PLATFORM` | the real platform |

Token files follow `XDG_CONFIG_HOME`. Older setups still work: the Keychain items `kilo/nycu-portal`, `kilo/nycu-totp`, `kilo/nycu-salaryweb` and `kilo/national-id` on macOS, and the same names in the kilo secrets store on Linux.

## How it works

```mermaid
flowchart LR
  A[MCP client] -->|stdio| B[Node MCP server]
  B -->|uv run| C[Python script]
  C --> D[NYCU sites]
  E[OS credential store] --> C
```

The Node server registers the tools for the platform at startup, without logging in. Each call runs a Python script through uv, and each script declares its packages inline (PEP 723). The scripts read the secrets from the credential store, and the portal login runs in headless Chromium because the portal checks reCAPTCHA.

## Limits

- Attendance needs the campus network, so its tools register on macOS only.
- Outside Taiwan, some systems do not answer. From a US cloud host, E3, class leave, the phone directory, salaryweb and attendance timed out, and the registrar answered 403. The portal, timetable, course selection and payments answered. From a Taiwan home connection, all answered.
- The class leave and tuition systems only answer campus addresses. Off campus, connect to the NYCU VPN first.
- The portal's own events service sometimes answers with an empty body after about 20 seconds. `nycu_list_events` then fails with a clear error.
- The payment system sometimes stalls or answers 500. `nycu_list_payments` tries 3 times, so a call can take about a minute.
- `nycu_list_salary` signs in once per call and never retries a rejected sign-in. A 3 year range takes about 45 seconds.

## Contributing

Issues and pull requests are welcome, including support for more NYCU systems. Read [CONTRIBUTING.md](CONTRIBUTING.md) first: the tests run offline with fixtures, so you need no NYCU account.

## For AI agents

Facts for coding agents and LLM tools. The rules for changing the code are in [AGENTS.md](AGENTS.md).

- **Summary**: MCP server with 79 tools for NYCU E3, the public timetable, the portal, the registrar, course selection and course surveys, class leave, E3 early warnings and mail, the library, suggestions to the university, thesis submission, classroom booking, the student card, conduct, financial aid, the learning portfolio, the digital student ID, the mail room, tuition, the phone directory, part-time attendance, university payments and the salary system.
- **Type**: mcp
- **Interfaces**: MCP `nycu` (stdio, `npx -y @zyx1121/nycu`); CLI `nycu init`, `nycu login e3`, `nycu reset`, `nycu parttime`
- **Install**: `claude mcp add --scope user --transport stdio nycu -- npx -y @zyx1121/nycu`
- **Run**: the host starts the MCP server; the user runs `npx -y @zyx1121/nycu init` once
- **Verify**: call `timetable_list_semesters`, which needs no login
- **Config**: `NYCU_PORTAL_CONFIG`, `NYCU_E3P_CONFIG`, `NYCU_E3P_TOKEN`, `NYCU_E3P_USERID`, `NYCU_E3P_BASE`, `NYCU_E3P_SERVICE`, `NYCU_CREDENTIAL_STORE`
- **Secrets**: student ID, password and TOTP secret in the OS credential store (service `nycu`) or `~/.config/nycu/credentials.json`; tokens in `~/.config/nycu/`. Never ask a user for them in chat.
- **Limits**: attendance writes are real and need `confirm=true`. Leave, course selection, survey and suggestion writes preview until `confirm=true`. Attendance tools are macOS only.

## Development

```sh
git clone https://github.com/zyx1121/nycu && cd nycu
bun install --frozen-lockfile
bun run check
```

CI builds with Bun 1.3.13, runs the tests on Bun and Node, and fails when the committed `dist/server.js` or manifests differ from the build.

## License

[MIT](LICENSE)
