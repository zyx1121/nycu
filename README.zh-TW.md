<!-- 翻譯自 README.md @ docs/readme-template-v2。只翻 "For AI agents" 以上的章節，英文版更新時一起改。 -->

<div align="center">

<h1>NYCU</h1>

<p><strong>把陽明交大 E3、課表、入口網站和校內系統變成 agent 能用的 MCP 工具。</strong></p>

[![CI](https://img.shields.io/github/actions/workflow/status/zyx1121/nycu/check.yml?branch=main&style=flat-square&label=CI)](https://github.com/zyx1121/nycu/actions)
[![npm](https://img.shields.io/npm/v/@zyx1121/nycu?style=flat-square)](https://www.npmjs.com/package/@zyx1121/nycu)
[![Glama](https://img.shields.io/badge/Glama-MCP%20server-blue?style=flat-square)](https://glama.ai/mcp/servers/zyx1121/nycu)
[![Contributions welcome](https://img.shields.io/badge/contributions-welcome-2ea44f?style=flat-square)](CONTRIBUTING.md)
[![License](https://img.shields.io/github/license/zyx1121/nycu?style=flat-square)](LICENSE)

[English](README.md) | **繁體中文** | [简体中文](README.zh-CN.md)

</div>

```console
$ timetable_list_semesters
{"data": ["1152", "1151", "114X", "1142", "1141", ...], "metadata": {"count": 83}}
```

陽明交大的學生要在 E3、課表、入口網站和好幾個校內系統之間切換。這個 MCP server 給 Claude、Codex、VS Code 和 Cursor 79 個工具，密碼和 TOTP 金鑰不會離開你的電腦。

## 功能

- **讀 E3**：課程、作業、期限、成績、老師回饋、討論區和教材下載(15 個工具)。
- **查公開課表**：課程、上課時間、剩餘名額和課綱，不用登入(5 個工具)。
- **讀註冊組**：各學期平均與排名、各科成績、在學證明(3 個工具)。
- **處理選課**：已選課程、志願、停修和時程，加上預排、加選、退選、停修、取消停修和期末課程問卷，都先預覽(14 個工具)。
- **處理請假**：列假單、看每一關簽核、申請請假、撤回待簽核的假單，送出前先預覽(4 個工具)。
- **讀 E3 預警、收寄站內信**：期中預警、老師發通知用的 E3 站內信，預覽後寫信(4 個工具)。
- **查圖書館**：書、論文和文章的館藏與狀態，不用登入；加上你的借閱、預約和罰款(2 個工具)。
- **送校務建言**：列出你的建言和處理紀錄，預覽後送出新建言(4 個工具)。
- **查論文提交**：9 個步驟的進度、退件紀錄和檔案紀錄(1 個工具)。
- **借教室**：各校區的教室群組、某時段的空教室、借用事由、你的借用紀錄，預覽後借用或取消(6 個工具)。
- **處理學生證**：你的卡片與掛失紀錄，預覽後掛失或取消申請中的掛失(3 個工具)。
- **讀學務資料**：操行成績與獎懲、助學金申請時程與申請紀錄、畢業門檻和數位學生證(4 個工具)。
- **查領信**：文書組待領的掛號信和包裹(1 個工具)。
- **拿學雜費文件**：繳費單、繳費說明和繳費證明(2 個工具)。
- **查校內電話簿**：單位和人員的分機，不用登入(1 個工具)。
- **使用入口網站登入**：透過陽明交大單一登入查身分、系統和活動(5 個工具)。
- **兼任簽到**：狀態、簽到和簽退，有 `confirm` 和 `dry_run`(3 個工具，macOS)，另有[自選的排程範例](docs/parttime-schedule.md)。
- **查學校付款**：出納撥還(附傳票摘要)和每月薪資(1 個工具)。
- **查各類薪資入帳**：演講費、差旅費等所得，來自薪資暨所得稅系統(1 個工具)。

## 快速開始

需要 [Node.js](https://nodejs.org) 20 以上和 [uv](https://docs.astral.sh/uv/getting-started/installation/)。Python 由 uv 自己安裝。

1. 在終端機執行設定。它會問學號、密碼和 TOTP 金鑰，再試登入一次：

   ```sh
   npx -y @zyx1121/nycu init
   ```

2. 把 server 加進你的工具：

   | 工具 | 安裝 |
   |------|------|
   | Claude Code | `claude mcp add --scope user --transport stdio nycu -- npx -y @zyx1121/nycu` |
   | Claude Code plugin | `claude plugin marketplace add zyx1121/marketplace`，再 `claude plugin install nycu@zyx1121` |
   | Codex | `codex mcp add nycu -- npx -y @zyx1121/nycu` |
   | Muse Code | `muse mcp add nycu --user -- npx -y @zyx1121/nycu`(寫入 `~/.config/muse/settings.json`) |
   | Claude Desktop | 把下面的 JSON 加進 `claude_desktop_config.json`(設定、開發者、編輯設定) |
   | VS Code | [![Install in VS Code](https://img.shields.io/badge/VS_Code-Install_Server-0098FF?style=flat-square&logo=visualstudiocode&logoColor=white)](https://insiders.vscode.dev/redirect/mcp/install?name=nycu&config=%7B%22command%22%3A%22npx%22%2C%22args%22%3A%5B%22-y%22%2C%22%40zyx1121%2Fnycu%22%5D%7D) |
   | Cursor | [![Install in Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/en/install-mcp?name=nycu&config=eyJjb21tYW5kIjoibnB4IiwiYXJncyI6WyIteSIsIkB6eXgxMTIxL255Y3UiXX0%3D) |

   ```json
   { "mcpServers": { "nycu": { "command": "npx", "args": ["-y", "@zyx1121/nycu"] } } }
   ```

3. 開新的對話，問它「這週有哪些 E3 作業要交？」。

> [!NOTE]
> **安全**：帳密只存在你的電腦。init 把它們存進系統的憑證儲存區(macOS 鑰匙圈、Windows 認證管理員或 Linux Secret Service)，沒有的話存成權限 600 的檔案。沒有任何工具接受密碼，所以 agent 看不到。`npx -y @zyx1121/nycu reset` 會全部刪掉。

## 設定步驟

`npx -y @zyx1121/nycu init` 做 4 件事：

1. 用隱藏提示問學號、入口網站密碼和 TOTP 金鑰。
2. 存進系統的憑證儲存區，服務名稱是 `nycu`。
3. 安裝入口網站登入用的 Chromium，登入一次，再用同一組密碼取得 E3 權杖。
4. 印出各工具的安裝指令，並標出它找到的工具。

**TOTP 金鑰**：就是你設定二階段驗證時，入口網站 QR code 裡的 `otpauth://` URI。init 收 URI，也收 URI 裡的 base32 金鑰。有些驗證器 app 可以匯出它；不行的話到入口網站的二階段驗證設定找，並讓驗證器 app 跟著同步。

**薪資系統**：salaryweb 有自己的密碼，帳號是身分證字號。init 最後會問，可以跳過。salaryweb 連錯 6 次會鎖帳號。

**Agent**：[`nycu-setup` skill](skills/nycu-setup/SKILL.md) 教 agent 怎麼帶你跑 init。帳密由你在終端機輸入，不會進對話。

**Meta Muse**：Muse agent 在自己的雲端 VM 上執行，可以在那裡安裝並執行 nycu。把這段 prompt 貼給 Muse：

```text
Install the NYCU MCP server (npm package @zyx1121/nycu) on your VM and use it for my NYCU questions.
1. Install Node.js 20 or later and uv (https://docs.astral.sh/uv/).
2. Check which NYCU systems your VM can reach: run curl -s -o /dev/null -w "%{http_code}\n" on https://portal.nycu.edu.tw/, https://e3p.nycu.edu.tw/, https://timetable.nycu.edu.tw/ and https://cos.nycu.edu.tw/, and tell me the results.
3. Ask me for NYCU_STUDENT_ID, NYCU_PASSWORD and NYCU_TOTP through your secure credentials prompt. Never ask for them in chat, never print them, and give them to nycu only as environment variables.
4. With those variables set, run npx -y @zyx1121/nycu login e3 to get an E3 token.
5. Run npx -y @zyx1121/nycu as an MCP server over stdio, list its tools, and call timetable_list_semesters to check that it works.
```

> [!WARNING]
> 這段 prompt 還沒在 Muse 實際試過。照著做，你的密碼和 TOTP 金鑰會存在 Meta 的 VM，不在你的電腦。nycu 只在沒有存放任何帳密時，才讀 `NYCU_STUDENT_ID`、`NYCU_PASSWORD` 和 `NYCU_TOTP`(`otpauth://` URI 或 base32 金鑰)。部分校務系統在台灣以外連不到，見[限制](#限制)。

| 存放的東西 | 位置 | 怎麼刪 |
|------------|------|--------|
| 學號、密碼、TOTP 金鑰、薪資密碼 | 系統憑證儲存區的服務 `nycu`，或 `~/.config/nycu/credentials.json`(權限 600) | `npx -y @zyx1121/nycu reset` |
| 入口網站權杖快取 | `~/.config/nycu/portal.json` | `nycu_logout` 或 `reset` |
| E3 權杖 | `~/.config/nycu/e3p.json` | `e3p_logout` 或 `reset` |

## 使用方式

| 服務 | 工具 | 需要 |
|------|------|------|
| E3 | `e3p_whoami`、`e3p_list_courses`、`e3p_list_assignments`、`e3p_list_due`、`e3p_list_announcements`、`e3p_get_discussion`、`e3p_list_discussions`、`e3p_list_updates`、`e3p_list_notifications`、`e3p_list_quizzes`、`e3p_get_submission`、`e3p_list_grades`、`e3p_get_content`、`e3p_download_file`、`e3p_logout` | E3 權杖 |
| 課表 | `timetable_list_semesters`、`timetable_search_courses`、`timetable_lookup_courses`、`timetable_get_syllabus`、`timetable_get_periods` | 不需要 |
| 註冊組 | `regist_list_semesters`、`regist_list_grades`、`regist_get_certificate` | init |
| 選課 | `cos_get_status`、`cos_list_courses`、`cos_list_wishes`、`cos_list_withdrawals`、`cos_list_planned`、`cos_plan_course`、`cos_unplan_course`、`cos_add_course`、`cos_drop_course`、`cos_withdraw_course`、`cos_cancel_withdrawal` | init |
| 請假 | `leave_list_forms`、`leave_get_form`、`leave_apply`、`leave_withdraw` | init，加上校內網路或 VPN |
| E3 預警 | `e3p_list_warnings` | init |
| E3 站內信 | `e3p_list_mail`, `e3p_get_mail`, `e3p_send_mail` | init |
| 圖書館 | `library_search`, `library_get_account` | 搜尋不用，借閱要 init |
| 校務建言 | `policyhub_list_suggestions`, `policyhub_get_suggestion`, `policyhub_list_announcements`, `policyhub_submit_suggestion` | init |
| 論文提交 | `thesis_get_status` | init |
| 教室借用 | `classroom_list_campuses`, `classroom_find_free`, `classroom_list_reasons`, `classroom_list_bookings`, `classroom_book`, `classroom_cancel_booking` | init |
| 學生證 | `card_get_cards`, `card_report_loss`, `card_cancel_loss` | init |
| 學務 | `saoffice_get_conduct`, `saoffice_list_aid`, `eportfolio_get_portfolio`, `dsid_get_card` | init |
| 領信 | `mail_list_pending` | init |
| 學雜費 | `tuition_list_bills`、`tuition_download` | init，加上校內網路或 VPN |
| 電話簿 | `phonebook_search` | 不需要 |
| 入口網站 | `nycu_setup`、`nycu_whoami`、`nycu_list_systems`、`nycu_list_events`、`nycu_logout` | init 和 Chromium |
| 出納 | `nycu_list_payments` | init |
| 薪資 | `nycu_list_salary` | init 裡的薪資密碼 |
| 簽到 | `parttime_get_status`、`parttime_sign_in`、`parttime_sign_out` | init、macOS 和校內網路 |

- **簽到會寫入真實紀錄**：`parttime_sign_in` 和 `parttime_sign_out` 需要 `confirm=true`。先用 `dry_run` 試。
- **簽到只測到確認頁**：簽到簽退流程測到確認頁為止，沒有實際送出過。
- **在學證明是圖檔**：註冊組免費發 JPEG。`regist_get_certificate` 照原樣存，`format=pdf` 會包成 PDF。
- **校務寫入先預覽**：請假、選課、問卷、建言、站內信、借教室和掛失的寫入工具，沒有 `confirm=true` 只回預覽。
- **選課寫入部分實測**：預排加入與移除真的跑過(只有自己看得到的草稿)。加選、退選、停修和取消停修只測到預覽，因為選課還沒開放。
- **請假寫入沒有真送過**：申請預覽在真實系統測過；最後送出和 `leave_withdraw` 還沒真的送過。
- **問卷與建言的送出還沒實測**：`cos_answer_survey` 和 `policyhub_submit_suggestion` 只測到預覽。
- **寄信、借教室、掛失還沒真送過**：`e3p_send_mail`、`classroom_book`、`classroom_cancel_booking`、`card_report_loss`、`card_cancel_loss` 在真實系統只測到預覽。
- **寫信預覽會開草稿**：查收件人要先開草稿，查完就丟棄。
- **圖書館續借還沒做**：還沒從真實借閱擷取到續借請求。
- **讀 E3 站內信會標成已讀**：`e3p_get_mail` 和網頁一樣打開信件。
- **領信用姓名查**：`mail_list_pending` 用姓名搜尋，同名同學的信也會出現。
- **E3 用別的帳密**：E3 不收入口網站密碼時，執行 `npx -y @zyx1121/nycu login e3`。

## 設定

| 設定 | 在哪裡 | 預設 |
|------|--------|------|
| 入口網站權杖 | `NYCU_PORTAL_CONFIG` | `~/.config/nycu/portal.json` |
| E3 權杖 | `NYCU_E3P_CONFIG` | `~/.config/nycu/e3p.json` |
| E3 覆寫 | `NYCU_E3P_TOKEN`、`NYCU_E3P_USERID`、`NYCU_E3P_BASE`、`NYCU_E3P_SERVICE` | 來自 E3 權杖檔 |
| 憑證儲存 | `NYCU_CREDENTIAL_STORE=file` 強制用權限 600 的檔案 | 系統憑證儲存區 |
| 不跑 init 的帳密 | `NYCU_STUDENT_ID`、`NYCU_PASSWORD`、`NYCU_TOTP`，薪資系統另用 `NYCU_NATIONAL_ID`、`NYCU_SALARY_PASSWORD`；只在沒有存放帳密時讀 | 未設定 |
| 平台覆寫，只給測試用 | `NYCU_FORCE_PLATFORM` | 實際平台 |

權杖檔跟著 `XDG_CONFIG_HOME`。舊的設定仍然可用：macOS 鑰匙圈項目 `kilo/nycu-portal`、`kilo/nycu-totp`、`kilo/nycu-salaryweb`、`kilo/national-id`，以及 Linux kilo secrets store 的同名項目。

## 運作方式

```mermaid
flowchart LR
  A[MCP client] -->|stdio| B[Node MCP server]
  B -->|uv run| C[Python script]
  C --> D[NYCU sites]
  E[OS credential store] --> C
```

Node server 啟動時依平台註冊工具，不會登入。每次呼叫都透過 uv 跑一支 Python script，套件寫在 script 裡(PEP 723)。Script 從憑證儲存區讀帳密；入口網站有 reCAPTCHA，所以登入在無頭 Chromium 裡跑。

## 限制

- 簽到要校內網路，所以只在 macOS 註冊。
- 在台灣以外，部分系統連不到。從美國的雲端主機測，E3、請假系統、分機查詢、薪資系統和簽到都逾時，註冊組回 403；入口網站、課程時間表、選課和繳費查詢有回應。從台灣家用網路測，全部有回應。
- 請假和學雜費系統只接受校內位址。在校外要先連學校 VPN。
- 入口網站自己的活動服務有時等約 20 秒後回空白。這時 `nycu_list_events` 會回清楚的錯誤。
- 出納系統有時卡住或回 500。`nycu_list_payments` 最多試 3 次，一次呼叫可能要 1 分鐘。
- `nycu_list_salary` 每次呼叫只登入一次，被拒絕不重試。查 3 年約 45 秒。

## 參與貢獻

歡迎開 issue 和 PR，也歡迎支援更多陽明交大系統。請先讀 [CONTRIBUTING.md](CONTRIBUTING.md)：測試用 fixtures 離線跑，不需要陽明交大帳號。

## For AI agents

給 coding agent 和 LLM 工具的資訊見[英文版](README.md#for-ai-agents)。

## 授權

[MIT](LICENSE)
