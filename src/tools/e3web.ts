import { scriptTool, type ToolboxTool } from "../core/tool.ts";

const script = "e3web.py";
/** Signs in to the E3 website through the portal SSO layer; no E3 token needed. */
const requires: string[] = [];
const envelope = true;
const timeoutMs = 120000;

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
];
