import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { registerTools, selectRunnableTools, summariseHidden } from "./core/tool.ts";
import { augmentedEnv, scriptArgv, setScriptsDirectory } from "./core/exec.ts";
import { allTools } from "./tools/index.ts";

const INSTRUCTIONS = [
  "NYCU (National Yang Ming Chiao Tung University) tools: E3 coursework, the public course timetable, the portal, part-time attendance, university payments and the salary system.",
  "Timetable tools need no login.",
  "If a tool reports missing credentials or 'not logged in', tell the user to run `npx -y @zyx1121/nycu init` in their own terminal. It asks for the student ID, password and TOTP secret there and stores them on their machine.",
  "Never ask the user to type a password or TOTP secret into the chat, and never pass one to a tool.",
  "Tools that write (attendance, logout) need confirm=true; run attendance with dry_run=true first. Campus write tools (leave, course selection, course surveys, suggestions) return a preview without confirm=true: show it to the user, then call again with confirm=true only after they agree.",
].join(" ");

const HELP = `Usage: npx -y @zyx1121/nycu [command]

  (no command)   start the MCP server on stdio
  init           store your NYCU secrets, test a login, print the client config
  login e3       get an E3 token with other E3 credentials
  reset          remove the stored secrets and login tokens
  parttime ...   part-time attendance: status, sign-in --yes, sign-out --yes
                 (add --dry-run to stop before submitting; see docs/parttime-schedule.md)
  --version      print the version
`;

// Read at run time, so a release pull request that only bumps the version
// leaves dist/server.js unchanged.
const version: string = JSON.parse(readFileSync(new URL("../package.json", import.meta.url), "utf8")).version;

setScriptsDirectory(fileURLToPath(new URL("../scripts/", import.meta.url)));
const command = process.argv[2];

if (command === "--version" || command === "-v") {
  console.log(version);
} else if (command === "--help" || command === "-h" || command === "help") {
  console.log(HELP);
} else if (command === "init" || command === "login" || command === "reset" || command === "parttime") {
  const [bin, ...args] = command === "parttime" ? scriptArgv("parttime.py", process.argv.slice(3)) : scriptArgv("init.py", process.argv.slice(2));
  const result = spawnSync(bin!, args, { stdio: "inherit", env: augmentedEnv() as NodeJS.ProcessEnv });
  if (result.error) {
    console.error("nycu needs uv to run its Python scripts. Install it: https://docs.astral.sh/uv/getting-started/installation/");
    process.exitCode = 1;
  } else {
    process.exitCode = result.status ?? 1;
  }
} else if (command) {
  console.error(`Unknown command: ${command}\n\n${HELP}`);
  process.exitCode = 2;
} else {
  const server = new McpServer({ name: "nycu", version }, { instructions: INSTRUCTIONS });
  const { registered, hidden } = await selectRunnableTools(allTools);
  registerTools(server, registered);
  console.error(`[nycu-mcp] registered ${registered.length}, hidden ${hidden.length}${hidden.length ? ` (${summariseHidden(hidden)})` : ""}`);
  await server.connect(new StdioServerTransport());
}
