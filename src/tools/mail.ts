import { z } from "zod";
import { pushFlag } from "../core/argv.ts";
import { scriptTool, type ToolboxTool } from "../core/tool.ts";

const script = "mail.py";
/** Rides the portal SSO layer; works off campus. */
const requires: string[] = [];
const envelope = true;
const timeoutMs = 120000;

export const mailTools: ToolboxTool[] = [
  scriptTool({
    name: "mail_list_pending",
    description: "Use to check registered letters or parcels waiting at the NYCU mail room (領信, Guangfu campus); returns each letter's date, sender unit, letter number, note and where to pick it up, newest first. Searches by the student's portal name, so a namesake's letters can appear.",
    inputSchema: {
      name: z.string().optional().describe("Recipient name to search. Default: the signed-in student's name."),
      letter_no: z.string().optional().describe("Search one letter number instead of a name."),
    },
    annotations: { readOnlyHint: true, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["list"];
      pushFlag(argv, "--name", input.name);
      pushFlag(argv, "--letter-no", input.letter_no);
      return argv;
    },
  }),
];
