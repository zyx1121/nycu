<!-- 翻译自 README.md @ docs/readme-template-v2。只翻 "For AI agents" 以上的章节，英文版更新时一起改。 -->

<div align="center">

<h1>NYCU</h1>

<p><strong>把阳明交大 E3、课表、门户网站和校内系统变成 agent 能用的 MCP 工具。</strong></p>

[![CI](https://img.shields.io/github/actions/workflow/status/zyx1121/nycu/check.yml?branch=main&style=flat-square&label=CI)](https://github.com/zyx1121/nycu/actions)
[![npm](https://img.shields.io/npm/v/@zyx1121/nycu?style=flat-square)](https://www.npmjs.com/package/@zyx1121/nycu)
[![Glama](https://img.shields.io/badge/Glama-MCP%20server-blue?style=flat-square)](https://glama.ai/mcp/servers/zyx1121/nycu)
[![Contributions welcome](https://img.shields.io/badge/contributions-welcome-2ea44f?style=flat-square)](CONTRIBUTING.md)
[![License](https://img.shields.io/github/license/zyx1121/nycu?style=flat-square)](LICENSE)

[English](README.md) | [繁體中文](README.zh-TW.md) | **简体中文**

</div>

```console
$ timetable_list_semesters
{"data": ["1152", "1151", "114X", "1142", "1141", ...], "metadata": {"count": 83}}
```

阳明交大的学生要在 E3、课表、门户网站和好几个校内系统之间切换。这个 MCP server 给 Claude、Codex、VS Code 和 Cursor 79 个工具，密码和 TOTP 密钥不会离开你的电脑。

## 功能

- **读 E3**：课程、作业、期限、成绩、老师回馈、讨论区和教材下载(15 个工具)。
- **查公开课表**：课程、上课时间、剩余名额和课纲，不用登录(5 个工具)。
- **读注册组**：各学期平均与排名、各科成绩、在学证明(3 个工具)。
- **处理选课**：已选课程、志愿、停修和时程，加上预排、加选、退选、停修、取消停修和期末课程问卷，都先预览(14 个工具)。
- **处理请假**：列假单、看每一关签核、申请请假、撤回待签核的假单，送出前先预览(4 个工具)。
- **读 E3 预警、收发站内信**：期中预警、老师发通知用的 E3 站内信，预览后写信(4 个工具)。
- **查图书馆**：书、论文和文章的馆藏与状态，不用登录；加上你的借阅、预约和罚款(2 个工具)。
- **送校务建言**：列出你的建言和处理记录，预览后送出新建言(4 个工具)。
- **查论文提交**：9 个步骤的进度、退件记录和档案记录(1 个工具)。
- **借教室**：各校区的教室群组、某时段的空教室、借用事由、你的借用记录，预览后借用或取消(6 个工具)。
- **处理学生证**：你的卡片与挂失记录，预览后挂失或取消申请中的挂失(3 个工具)。
- **读学务资料**：操行成绩与奖惩、助学金申请时程与申请记录、毕业门槛和数字学生证(4 个工具)。
- **查领信**：文书组待领的挂号信和包裹(1 个工具)。
- **拿学杂费文件**：缴费单、缴费说明和缴费证明(2 个工具)。
- **查校内电话簿**：单位和人员的分机，不用登录(1 个工具)。
- **使用门户网站登录**：通过阳明交大单一登录查身分、系统和活动(5 个工具)。
- **兼任签到**：状态、签到和签退，有 `confirm` 和 `dry_run`(3 个工具，macOS)，另有[自选的调度范例](docs/parttime-schedule.md)。
- **查学校付款**：出纳拨还(附传票摘要)和每月薪资(1 个工具)。
- **查各类薪资入帐**：演讲费、差旅费等所得，来自薪资暨所得税系统(1 个工具)。

## 快速开始

需要 [Node.js](https://nodejs.org) 20 以上和 [uv](https://docs.astral.sh/uv/getting-started/installation/)。Python 由 uv 自己安装。

1. 在终端机运行设置。它会问学号、密码和 TOTP 密钥，再试登录一次：

   ```sh
   npx -y @zyx1121/nycu init
   ```

2. 把 server 加进你的工具：

   | 工具 | 安装 |
   |------|------|
   | Claude Code | `claude mcp add --scope user --transport stdio nycu -- npx -y @zyx1121/nycu` |
   | Claude Code plugin | `claude plugin marketplace add zyx1121/marketplace`，再 `claude plugin install nycu@zyx1121` |
   | Codex | `codex mcp add nycu -- npx -y @zyx1121/nycu` |
   | Muse Code | `muse mcp add nycu --user -- npx -y @zyx1121/nycu`(写入 `~/.config/muse/settings.json`) |
   | Claude Desktop | 把下面的 JSON 加进 `claude_desktop_config.json`(设置、开发者、编辑设置) |
   | VS Code | [![Install in VS Code](https://img.shields.io/badge/VS_Code-Install_Server-0098FF?style=flat-square&logo=visualstudiocode&logoColor=white)](https://insiders.vscode.dev/redirect/mcp/install?name=nycu&config=%7B%22command%22%3A%22npx%22%2C%22args%22%3A%5B%22-y%22%2C%22%40zyx1121%2Fnycu%22%5D%7D) |
   | Cursor | [![Install in Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/en/install-mcp?name=nycu&config=eyJjb21tYW5kIjoibnB4IiwiYXJncyI6WyIteSIsIkB6eXgxMTIxL255Y3UiXX0%3D) |

   ```json
   { "mcpServers": { "nycu": { "command": "npx", "args": ["-y", "@zyx1121/nycu"] } } }
   ```

3. 开新的对话，问它「这周有哪些 E3 作业要交？」。

> [!NOTE]
> **安全**：帐密只存在你的电脑。init 把它们存进系统的凭证保存区(macOS 钥匙圈、Windows 认证管理员或 Linux Secret Service)，没有的话存成权限 600 的文件。没有任何工具接受密码，所以 agent 看不到。`npx -y @zyx1121/nycu reset` 会全部删掉。

## 设置步骤

`npx -y @zyx1121/nycu init` 做 4 件事：

1. 用隐藏提示问学号、门户网站密码和 TOTP 密钥。
2. 存进系统的凭证保存区，服务名称是 `nycu`。
3. 安装门户网站登录用的 Chromium，登录一次，再用同一组密码取得 E3 权杖。
4. 印出各工具的安装指令，并标出它找到的工具。

**TOTP 密钥**：就是你设置二阶段验证时，门户网站 QR code 里的 `otpauth://` URI。init 收 URI，也收 URI 里的 base32 密钥。有些验证器 app 可以导出它；不行的话到门户网站的二阶段验证设置找，并让验证器 app 跟着同步。

**薪资系统**：salaryweb 有自己的密码，帐号是身分证字号。init 最后会问，可以跳过。salaryweb 连错 6 次会锁帐号。

**Agent**：[`nycu-setup` skill](skills/nycu-setup/SKILL.md) 教 agent 怎么带你跑 init。帐密由你在终端机输入，不会进对话。

**Meta Muse**：Muse agent 在自己的云端 VM 上运行，可以在那里安装并运行 nycu。把这段 prompt 贴给 Muse：

```text
Install the NYCU MCP server (npm package @zyx1121/nycu) on your VM and use it for my NYCU questions.
1. Install Node.js 20 or later and uv (https://docs.astral.sh/uv/).
2. Check which NYCU systems your VM can reach: run curl -s -o /dev/null -w "%{http_code}\n" on https://portal.nycu.edu.tw/, https://e3p.nycu.edu.tw/, https://timetable.nycu.edu.tw/ and https://cos.nycu.edu.tw/, and tell me the results.
3. Ask me for NYCU_STUDENT_ID, NYCU_PASSWORD and NYCU_TOTP through your secure credentials prompt. Never ask for them in chat, never print them, and give them to nycu only as environment variables.
4. With those variables set, run npx -y @zyx1121/nycu login e3 to get an E3 token.
5. Run npx -y @zyx1121/nycu as an MCP server over stdio, list its tools, and call timetable_list_semesters to check that it works.
```

> [!WARNING]
> 这段 prompt 还没在 Muse 实际试过。照着做，你的密码和 TOTP 密钥会存在 Meta 的 VM，不在你的电脑。nycu 只在没有存放任何帐密时，才读 `NYCU_STUDENT_ID`、`NYCU_PASSWORD` 和 `NYCU_TOTP`(`otpauth://` URI 或 base32 密钥)。部分校务系统在台湾以外连不到，见[限制](#限制)。

| 存放的东西 | 位置 | 怎么删 |
|------------|------|--------|
| 学号、密码、TOTP 密钥、薪资密码 | 系统凭证保存区的服务 `nycu`，或 `~/.config/nycu/credentials.json`(权限 600) | `npx -y @zyx1121/nycu reset` |
| 门户网站权杖缓存 | `~/.config/nycu/portal.json` | `nycu_logout` 或 `reset` |
| E3 权杖 | `~/.config/nycu/e3p.json` | `e3p_logout` 或 `reset` |

## 使用方式

| 服务 | 工具 | 需要 |
|------|------|------|
| E3 | `e3p_whoami`、`e3p_list_courses`、`e3p_list_assignments`、`e3p_list_due`、`e3p_list_announcements`、`e3p_get_discussion`、`e3p_list_discussions`、`e3p_list_updates`、`e3p_list_notifications`、`e3p_list_quizzes`、`e3p_get_submission`、`e3p_list_grades`、`e3p_get_content`、`e3p_download_file`、`e3p_logout` | E3 权杖 |
| 课表 | `timetable_list_semesters`、`timetable_search_courses`、`timetable_lookup_courses`、`timetable_get_syllabus`、`timetable_get_periods` | 不需要 |
| 注册组 | `regist_list_semesters`、`regist_list_grades`、`regist_get_certificate` | init |
| 选课 | `cos_get_status`、`cos_list_courses`、`cos_list_wishes`、`cos_list_withdrawals`、`cos_list_planned`、`cos_plan_course`、`cos_unplan_course`、`cos_add_course`、`cos_drop_course`、`cos_withdraw_course`、`cos_cancel_withdrawal` | init |
| 请假 | `leave_list_forms`、`leave_get_form`、`leave_apply`、`leave_withdraw` | init，加上校内网络或 VPN |
| E3 预警 | `e3p_list_warnings` | init |
| E3 站内信 | `e3p_list_mail`, `e3p_get_mail`, `e3p_send_mail` | init |
| 图书馆 | `library_search`, `library_get_account` | 搜索不用，借阅要 init |
| 校务建言 | `policyhub_list_suggestions`, `policyhub_get_suggestion`, `policyhub_list_announcements`, `policyhub_submit_suggestion` | init |
| 论文提交 | `thesis_get_status` | init |
| 教室借用 | `classroom_list_campuses`, `classroom_find_free`, `classroom_list_reasons`, `classroom_list_bookings`, `classroom_book`, `classroom_cancel_booking` | init |
| 学生证 | `card_get_cards`, `card_report_loss`, `card_cancel_loss` | init |
| 学务 | `saoffice_get_conduct`, `saoffice_list_aid`, `eportfolio_get_portfolio`, `dsid_get_card` | init |
| 领信 | `mail_list_pending` | init |
| 学杂费 | `tuition_list_bills`、`tuition_download` | init，加上校内网络或 VPN |
| 电话簿 | `phonebook_search` | 不需要 |
| 门户网站 | `nycu_setup`、`nycu_whoami`、`nycu_list_systems`、`nycu_list_events`、`nycu_logout` | init 和 Chromium |
| 出纳 | `nycu_list_payments` | init |
| 薪资 | `nycu_list_salary` | init 里的薪资密码 |
| 签到 | `parttime_get_status`、`parttime_sign_in`、`parttime_sign_out` | init、macOS 和校内网络 |

- **签到会写入真实纪录**：`parttime_sign_in` 和 `parttime_sign_out` 需要 `confirm=true`。先用 `dry_run` 试。
- **签到只测到确认页**：签到签退流程测到确认页为止，没有实际送出过。
- **在学证明是图档**：注册组免费发 JPEG。`regist_get_certificate` 照原样存，`format=pdf` 会包成 PDF。
- **校务写入先预览**：请假、选课、问卷、建言、站内信、借教室和挂失的写入工具，没有 `confirm=true` 只回预览。
- **选课写入部分实测**：预排加入与移除真的跑过(只有自己看得到的草稿)。加选、退选、停修和取消停修只测到预览，因为选课还没开放。
- **请假写入没有真送过**：申请预览在真实系统测过；最后送出和 `leave_withdraw` 还没真的送过。
- **问卷与建言的送出还没实测**：`cos_answer_survey` 和 `policyhub_submit_suggestion` 只测到预览。
- **寄信、借教室、挂失还没真发过**：`e3p_send_mail`、`classroom_book`、`classroom_cancel_booking`、`card_report_loss`、`card_cancel_loss` 在真实系统只测到预览。
- **写信预览会开草稿**：查收件人要先开草稿，查完就丢弃。
- **图书馆续借还没做**：还没从真实借阅抓到续借请求。
- **读 E3 站内信会标成已读**：`e3p_get_mail` 和网页一样打开信件。
- **领信用姓名查**：`mail_list_pending` 用姓名搜索，同名同学的信也会出现。
- **E3 用别的账号密码**：E3 不收门户网站密码时，运行 `npx -y @zyx1121/nycu login e3`。

## 设置

| 设置 | 在哪里 | 缺省 |
|------|--------|------|
| 门户网站权杖 | `NYCU_PORTAL_CONFIG` | `~/.config/nycu/portal.json` |
| E3 权杖 | `NYCU_E3P_CONFIG` | `~/.config/nycu/e3p.json` |
| E3 覆写 | `NYCU_E3P_TOKEN`、`NYCU_E3P_USERID`、`NYCU_E3P_BASE`、`NYCU_E3P_SERVICE` | 来自 E3 权杖档 |
| 凭证保存 | `NYCU_CREDENTIAL_STORE=file` 强制用权限 600 的文件 | 系统凭证保存区 |
| 不跑 init 的账号密码 | `NYCU_STUDENT_ID`、`NYCU_PASSWORD`、`NYCU_TOTP`，薪资系统另用 `NYCU_NATIONAL_ID`、`NYCU_SALARY_PASSWORD`；只在没有存放账号密码时读 | 未设置 |
| 平台覆写，只给测试用 | `NYCU_FORCE_PLATFORM` | 实际平台 |

权杖档跟着 `XDG_CONFIG_HOME`。旧的设置仍然可用：macOS 钥匙圈项目 `kilo/nycu-portal`、`kilo/nycu-totp`、`kilo/nycu-salaryweb`、`kilo/national-id`，以及 Linux kilo secrets store 的同名项目。

## 运作方式

```mermaid
flowchart LR
  A[MCP client] -->|stdio| B[Node MCP server]
  B -->|uv run| C[Python script]
  C --> D[NYCU sites]
  E[OS credential store] --> C
```

Node server 启动时依平台注册工具，不会登录。每次调用都通过 uv 跑一支 Python script，套件写在 script 里(PEP 723)。Script 从凭证保存区读帐密；门户网站有 reCAPTCHA，所以登录在无头 Chromium 里跑。

## 限制

- 签到要校内网络，所以只在 macOS 注册。
- 在台湾以外，部分系统连不到。从美国的云端主机测，E3、请假系统、分机查找、薪资系统和签到都超时，注册组回 403；门户网站、课程时间表、选课和缴费查找有回应。从台湾家用网络测，全部有回应。
- 请假和学杂费系统只接受校内地址。在校外要先连学校 VPN。
- 门户网站自己的活动服务有时等约 20 秒后回空白。这时 `nycu_list_events` 会回清楚的错误。
- 出纳系统有时卡住或回 500。`nycu_list_payments` 最多试 3 次，一次调用可能要 1 分钟。
- `nycu_list_salary` 每次调用只登录一次，被拒绝不重试。查 3 年约 45 秒。

## 参与贡献

欢迎开 issue 和 PR，也欢迎支持更多阳明交大系统。请先读 [CONTRIBUTING.md](CONTRIBUTING.md)：测试用 fixtures 脱机跑，不需要阳明交大帐号。

## For AI agents

给 coding agent 和 LLM 工具的信息见[英文版](README.md#for-ai-agents)。

## 授权

[MIT](LICENSE)
