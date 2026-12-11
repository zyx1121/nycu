import { z } from "zod";
import { pushFlag, pushPos } from "../core/argv.ts";
import { scriptTool, type ToolboxTool } from "../core/tool.ts";

const script = "tuition.py";
/** Rides the portal SSO layer. The tuition system only answers campus addresses: off campus it needs the NYCU VPN. */
const requires: string[] = [];
const envelope = true;
const timeoutMs = 120000;

export const tuitionTools: ToolboxTool[] = [
  scriptTool({
    name: "tuition_list_bills",
    description: "Use to see the student's tuition documents (學雜費); returns each semester's bill (繳費單), payment notes and payment receipt (繳費證明) with an id for tuition_download. A semester with a receipt is paid. Needs campus network or VPN.",
    inputSchema: {},
    annotations: { readOnlyHint: true, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["list"],
  }),
  scriptTool({
    name: "tuition_download",
    description: "Use when the student needs a tuition bill, its payment notes or a payment receipt, e.g. for a student loan; saves it and returns the absolute path. Receipts are PDF; bills and notes are HTML pages to open in a browser and print. Needs campus network or VPN.",
    inputSchema: {
      id: z.string().describe("An id from tuition_list_bills, like receipt:1142:mcs:3551."),
      out: z.string().optional().describe("File or directory to save to. Default: ~/Downloads, else the server's working directory."),
    },
    annotations: { readOnlyHint: false, destructiveHint: false, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["download"];
      pushPos(argv, input.id);
      pushFlag(argv, "--out", input.out);
      return argv;
    },
  }),
];
