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
  scriptTool({
    name: "e3p_send_mail",
    description: "Use when the student wants to write an E3 mail (E3 站內信) to teachers or classmates in one course. Without course it lists the courses they can write in. Without confirm it only previews: it matches each recipient by name or user id and shows what would be sent; nothing is sent. With confirm=true it sends the message, which E3 delivers at once and cannot recall. Preview first, show it to the student, then confirm. A real send has not been tested yet.",
    inputSchema: {
      course: z.string().regex(/^\d+$/).optional().describe("Course id from the list this tool returns without course."),
      to: z.array(z.string()).optional().describe("Recipients by name, part of a name, or user id from the preview."),
      cc: z.array(z.string()).optional().describe("Copy recipients, same form as to."),
      bcc: z.array(z.string()).optional().describe("Blind copy recipients, same form as to."),
      subject: z.string().optional().describe("Subject. Required to send."),
      body: z.string().optional().describe("Plain-text message. Required to send."),
      confirm: z.boolean().optional().describe("true sends the message. Omit to preview."),
    },
    annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: false, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["send-mail"];
      pushFlag(argv, "--course", input.course);
      pushFlag(argv, "--to", input.to);
      pushFlag(argv, "--cc", input.cc);
      pushFlag(argv, "--bcc", input.bcc);
      pushFlag(argv, "--subject", input.subject);
      pushFlag(argv, "--body", input.body);
      pushFlag(argv, "--confirm", input.confirm);
      return argv;
    },
  }),
];
