import { z } from "zod";
import { pushFlag, pushPos } from "../core/argv.ts";
import { scriptTool, type ToolboxTool } from "../core/tool.ts";

const script = "policyhub.py";
/** Rides the portal SSO layer; works off campus. */
const requires: string[] = [];
const envelope = true;
const timeoutMs = 120000;
const readOnly = { readOnlyHint: true, openWorldHint: true } as const;

export const policyhubTools: ToolboxTool[] = [
  scriptTool({
    name: "policyhub_list_suggestions",
    description: "Use to check the student's suggestions to the university (校務建言); returns each suggestion with its status, and a count of open and closed ones.",
    inputSchema: { page: z.number().int().positive().optional().describe("Page number. Default: 1.") },
    annotations: readOnly,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["list"];
      pushFlag(argv, "--page", input.page);
      return argv;
    },
  }),
  scriptTool({
    name: "policyhub_get_suggestion",
    description: "Use to read one of the student's suggestions to the university; returns the suggestion and its handling log.",
    inputSchema: { suggestion_id: z.string().regex(/^[\w-]{4,64}$/).describe("uid from policyhub_list_suggestions.") },
    annotations: readOnly,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["get"];
      pushPos(argv, input.suggestion_id);
      return argv;
    },
  }),
  scriptTool({
    name: "policyhub_list_announcements",
    description: "Use to read the active announcements of the university's policy recommendation system (校務建言).",
    inputSchema: {},
    annotations: readOnly,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["announcements"],
  }),
  scriptTool({
    name: "policyhub_submit_suggestion",
    description: "Use when the student wants to send a suggestion to the university (校務建言). Without confirm it previews the subject, text and attachments; with confirm=true it sends them, and the university's offices read it. The site has no draft, so a send is final. Not yet tested with a real send.",
    inputSchema: {
      subject: z.string().describe("Subject."),
      description: z.string().describe("The suggestion itself."),
      attachments: z.array(z.string()).optional().describe("Absolute paths of files to attach."),
      confirm: z.boolean().optional().describe("true sends it. Omit to preview."),
    },
    annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: false, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["submit"];
      pushFlag(argv, "--subject", input.subject);
      pushFlag(argv, "--description", input.description);
      pushFlag(argv, "--attach", input.attachments);
      pushFlag(argv, "--confirm", input.confirm);
      return argv;
    },
  }),
];
