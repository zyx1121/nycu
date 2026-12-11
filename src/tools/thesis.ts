import { scriptTool, type ToolboxTool } from "../core/tool.ts";

const script = "thesis.py";
/** Rides the portal SSO layer; works off campus. */
const requires: string[] = [];

export const thesisTools: ToolboxTool[] = [
  scriptTool({
    name: "thesis_get_status",
    description: "Use to check the student's thesis submission (博碩士論文提交) progress; returns the status (e.g. 未送審), degree and department, the 9 steps from similarity check to done with the current one, past rejections with reasons, and the file log. Uploading and submitting stay on the website.",
    inputSchema: {},
    annotations: { readOnlyHint: true, openWorldHint: true },
    script,
    requires,
    envelope: true,
    timeoutMs: 120000,
    buildArgs: () => ["status"],
  }),
];
