import { z } from "zod";
import { pushFlag } from "../core/argv.ts";
import { scriptTool, type ToolboxTool } from "../core/tool.ts";

const script = "leave.py";
/** Rides the portal SSO layer. The leave system only answers campus addresses: off campus it needs the NYCU VPN. */
const requires: string[] = [];
const envelope = true;
const timeoutMs = 120000;

export const leaveTools: ToolboxTool[] = [
  scriptTool({
    name: "leave_list_forms",
    description: "Use to check the student's class leave forms (請假); returns each form's id, leave type, reason, dates, status (pending, approved, rejected) and link. Needs campus network or VPN.",
    inputSchema: {
      status: z.enum(["pending", "approved", "rejected", "all"]).optional().describe("Only this status. Default: all."),
    },
    annotations: { readOnlyHint: true, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["list"];
      pushFlag(argv, "--status", input.status);
      return argv;
    },
  }),
];
