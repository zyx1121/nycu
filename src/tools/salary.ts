import { z } from "zod";
import { pushFlag } from "../core/argv.ts";
import { scriptTool, type ToolboxTool } from "../core/tool.ts";

const script = "salary.py";
/** salaryweb's own account (secret kilo/nycu-salaryweb) + headless Chromium, macOS or Linux. Works off campus. */
const requires = ["binary:uv"];
const envelope = true;
// One sign-in, one query, then one PDF pay slip per item, 8 at a time: about 45s for 3 years.
const timeoutMs = 180000;

const day = z.string().regex(/^\d{4}-\d{2}-\d{2}$/);

export const salaryTools: ToolboxTool[] = [
  scriptTool({
    name: "nycu_list_salary",
    description:
      "List every pay item NYCU's salary and income tax system (salaryweb) shows between two dates: lecture fees, travel reimbursements, honoraria, scholarships and cashier payments, each with the pay date, type, memo, gross, deductions and net in TWD, the receiving bank and account's last 4 digits, and the pay slip's lines. Use it for university deposits that nycu_list_payments does not list. salaryweb keeps about the last 3 years.",
    inputSchema: {
      from: day.optional().describe("First day, YYYY-MM-DD. Default: January 1 of this year."),
      to: day.optional().describe("Last day, YYYY-MM-DD. Default: today."),
      details: z.boolean().optional().describe("Read each pay slip for its lines and account. Default: true; false is faster."),
    },
    annotations: { readOnlyHint: true, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["list"];
      pushFlag(argv, "--from", input.from);
      pushFlag(argv, "--to", input.to);
      if (input.details === false) argv.push("--no-details");
      return argv;
    },
  }),
];
