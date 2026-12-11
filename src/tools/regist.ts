import { z } from "zod";
import { pushFlag } from "../core/argv.ts";
import { scriptTool, type ToolboxTool } from "../core/tool.ts";

const script = "regist.py";
/** Rides the portal SSO layer; works off campus. */
const requires: string[] = [];
const envelope = true;
// Cold path is a ~25s portal login; the pages themselves answer in about a second.
const timeoutMs = 120000;
const semester = z.string().regex(/^\d{3}[12X]$/);
const readOnly = { readOnlyHint: true, openWorldHint: true } as const;

export const registTools: ToolboxTool[] = [
  scriptTool({
    name: "regist_list_semesters",
    description: "Use to see a student's academic record per semester; returns each semester's code (e.g. 1142), status, credits taken and earned, GPA and class rank from the registrar.",
    inputSchema: {},
    annotations: readOnly,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["semesters"],
  }),
  scriptTool({
    name: "regist_list_grades",
    description: "Use to read official course grades; returns each course's id, name, required or elective, credits, letter grade, grade status and teachers, plus the semester totals when one semester is asked.",
    inputSchema: {
      semester: semester.optional().describe("Semester code like 1142 (from regist_list_semesters). Omit for every semester."),
    },
    annotations: readOnly,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["grades"];
      pushFlag(argv, "--semester", input.semester);
      return argv;
    },
  }),
  scriptTool({
    name: "regist_get_certificate",
    description: "Use when the student needs an enrollment certificate (在學證明); saves the registrar's free certificate as a JPEG (as issued) or a PDF wrap, and returns the absolute path and format.",
    inputSchema: {
      out: z.string().optional().describe("File or directory to save to. Default: ~/Downloads, else the server's working directory. Never overwrites: an existing name gets a numbered one. A file name with a suffix must match the format."),
      format: z.enum(["jpg", "pdf"]).optional().describe("jpg is the file the registrar issues; pdf wraps the same image. Default: jpg."),
    },
    annotations: { readOnlyHint: false, destructiveHint: false, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["certificate"];
      pushFlag(argv, "--out", input.out);
      pushFlag(argv, "--format", input.format);
      return argv;
    },
  }),
];
