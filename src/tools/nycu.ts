import { z } from "zod";
import { pushFlag } from "../core/argv.ts";
import { scriptTool, type ToolboxTool } from "../core/tool.ts";

const script = "nycu.py";
/** Reads the portal secrets (macOS Keychain, or the kilo secrets store on Linux) and drives headless Chromium. */
const requires = ["binary:uv"];
const envelope = true;
const timeoutMs = 60000;

const read = { readOnlyHint: true, openWorldHint: true } as const;

export const nycuTools: ToolboxTool[] = [
  scriptTool({
    name: "nycu_setup",
    description: "Use once on a new machine before the first portal tool; installs the headless Chromium the portal login needs and returns where it went.",
    inputSchema: {},
    annotations: { readOnlyHint: false, destructiveHint: false, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs: 120000,
    buildArgs: () => ["setup"],
  }),
  scriptTool({
    name: "nycu_whoami",
    description: "Use to check the NYCU portal login; returns the signed-in portal user, logging in with headless Chromium on the first call (about 20 seconds).",
    inputSchema: {},
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["whoami"],
  }),
  scriptTool({
    name: "nycu_list_systems",
    description: "Use to find a portal sub-system or its sysDirect value; returns the systems reachable through portal sign-on, filtered by query.",
    inputSchema: { query: z.string().optional().describe("Case-insensitive substring match on name/name_en/direct.") },
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["systems"];
      pushFlag(argv, "--query", input.query);
      return argv;
    },
  }),
  scriptTool({
    name: "nycu_list_events",
    description: "Use to see the user's upcoming NYCU portal events; returns the portal event list.",
    inputSchema: {},
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["events"],
  }),
  scriptTool({
    name: "nycu_logout",
    description: "Use only to clear the cached portal session; deletes the cached portal token while the stored credentials stay, so the next call logs in again, and needs confirm=true.",
    inputSchema: { confirm: z.literal(true).describe("Required explicit confirmation.") },
    annotations: { readOnlyHint: false, destructiveHint: true, openWorldHint: false },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["logout", "--yes"],
  }),
];
