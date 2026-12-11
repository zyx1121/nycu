import { z } from "zod";
import { pushFlag, pushPos } from "../core/argv.ts";
import { scriptTool, type ToolboxTool } from "../core/tool.ts";

const script = "e3web.py";
/** Signs in to the E3 website through the portal SSO layer; no E3 token needed. */
const requires: string[] = [];
const envelope = true;
const timeoutMs = 120000;
const folder = z.enum(["inbox", "sent", "drafts", "starred", "trash"]);

export const e3webTools: ToolboxTool[] = [
  scriptTool({
    name: "e3p_list_warnings",
    description: "Use to check mid-term early warnings (預警) teachers raised for the student in E3; returns each warning row as the page shows it, and an empty list when there are none.",
    inputSchema: {},
    annotations: { readOnlyHint: true, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["warnings"],
  }),
  scriptTool({
    name: "e3p_list_mail",
    description: "Use to check E3 mail (E3 站內信), which teachers use for course notices; returns each message's id, sender, subject, course, time, unread and starred flags, newest first.",
    inputSchema: {
      folder: folder.optional().describe("Default: inbox."),
      offset: z.number().int().min(0).optional().describe("Skip this many messages, for the next page."),
      unread: z.boolean().optional().describe("Only unread messages."),
    },
    annotations: { readOnlyHint: true, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["mail"];
      pushFlag(argv, "--folder", input.folder);
      pushFlag(argv, "--offset", input.offset);
      pushFlag(argv, "--unread", input.unread);
      return argv;
    },
  }),
  scriptTool({
    name: "e3p_get_mail",
    description: "Use to read one E3 mail message; returns the subject, sender, recipients by role, time, body text and attachment links. Opening an unread message marks it read, as on the website.",
    inputSchema: {
      message_id: z.string().regex(/^\d+$/).describe("Message id from e3p_list_mail."),
      folder: folder.optional().describe("The folder the id came from. Default: inbox."),
    },
    annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: true, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["read-mail"];
      pushPos(argv, input.message_id);
      pushFlag(argv, "--folder", input.folder);
      return argv;
    },
  }),
];
