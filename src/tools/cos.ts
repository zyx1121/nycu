import { z } from "zod";
import { pushBoolFlag, pushFlag } from "../core/argv.ts";
import { scriptTool, type ToolboxTool } from "../core/tool.ts";

const script = "cos.py";
/** Rides the portal SSO layer; works off campus. */
const requires: string[] = [];
const envelope = true;
const timeoutMs = 120000;
const semester = z.string().regex(/^\d{3}[12X]$/);
const readOnly = { readOnlyHint: true, openWorldHint: true } as const;

export const cosTools: ToolboxTool[] = [
  scriptTool({
    name: "cos_get_status",
    description: "Use to check course selection (選課) timing; returns whether selection is open, the withdrawal window and limit, and the semester codes the student can view.",
    inputSchema: {},
    annotations: readOnly,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["status"],
  }),
  scriptTool({
    name: "cos_list_courses",
    description: "Use to see which courses the student is enrolled in for a semester; returns course id, names, credits, teachers, time code, seat limit and registered count.",
    inputSchema: {
      semester: semester.optional().describe("Semester code like 1151. Default: the latest the site offers."),
    },
    annotations: readOnly,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["courses"];
      pushFlag(argv, "--semester", input.semester);
      return argv;
    },
  }),
  scriptTool({
    name: "cos_list_wishes",
    description: "Use to see the student's wish lists for lottery categories (PE, college common courses); returns each category with its filled wish slots and limits.",
    inputSchema: {
      all: z.boolean().optional().describe("Include categories with no wishes. Default: false."),
    },
    annotations: readOnly,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["wishes"];
      pushBoolFlag(argv, "--all", input.all);
      return argv;
    },
  }),
  scriptTool({
    name: "cos_list_withdrawals",
    description: "Use to check course withdrawal (停修) applications; returns each course withdrawn or pending, its sign-off state and the application time.",
    inputSchema: {
      semester: semester.optional().describe("Semester code like 1151. Default: the latest the site offers."),
    },
    annotations: readOnly,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["withdrawals"];
      pushFlag(argv, "--semester", input.semester);
      return argv;
    },
  }),
];
