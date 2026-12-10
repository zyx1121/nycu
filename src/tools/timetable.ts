import { z } from "zod";
import { pushFlag } from "../core/argv.ts";
import { scriptTool, type ToolboxTool } from "../core/tool.ts";

const script = "timetable.py";
/** Pure HTTP against timetable.nycu.edu.tw; the only host dependency is the uv runtime. */
const requires: string[] = [];
const envelope = true;
const timeoutMs = 60000;

/** Every call hits the public, unauthenticated NYCU timetable API. */
const read = { readOnlyHint: true, openWorldHint: true } as const;

export const timetableTools: ToolboxTool[] = [
  scriptTool({
    name: "timetable_list_semesters",
    description: "Use to get a semester code such as 1151 for the other timetable tools; returns every semester code newest first, with no login.",
    inputSchema: {},
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["semesters"],
  }),
  scriptTool({
    name: "timetable_search_courses",
    description: "Use to find when and where a course meets by name, teacher or course code; returns day, period, room, seat limit, registered count and seats left per course; broad Chinese names return many duplicates, so narrow with by=code or acysem.",
    inputSchema: {
      query: z.string().describe("Search text: course name, teacher name, or course code, depending on `by`."),
      by: z.enum(["name", "teacher", "code"]).optional().describe("Field to search. Default: name."),
      acysem: z.string().optional().describe("Semester code like 1151. Default: the semester in session today."),
    },
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    truncationHint: "narrow with by=code, or add acysem to scope one semester",
    buildArgs: (input) => {
      const argv = ["search", input.query];
      pushFlag(argv, "--by", input.by);
      pushFlag(argv, "--acysem", input.acysem);
      return argv;
    },
  }),
  scriptTool({
    name: "timetable_lookup_courses",
    description: "Use to get meeting times and seats for known courses, by cos_id or by E3 shortname like 1151.535702 (up to 20); returns day, period, room, seats left per course and lists the IDs that did not match.",
    inputSchema: {
      cos_ids: z.array(z.union([z.string(), z.number()])).max(20).describe("Course IDs like 535702, or E3 shortnames like 1151.535702 that carry their own semester. Max 20 per call."),
      acysem: z.string().optional().describe("Semester code like 1151. Default: the semester in session today."),
    },
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["lookup", ...input.cos_ids.map(String)];
      pushFlag(argv, "--acysem", input.acysem);
      return argv;
    },
  }),
  scriptTool({
    name: "timetable_get_syllabus",
    description: "Use to read a course syllabus before choosing or studying for it; returns outline, prerequisites, textbook, grading, teaching method, office hours and contact, with no login.",
    inputSchema: {
      cos_id: z.union([z.string(), z.number()]).describe("Course ID like 535702, or an E3 shortname like 1151.535702."),
      acysem: z.string().optional().describe("Semester code like 1151, for a bare cos_id. Default: the semester in session today."),
    },
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["syllabus"];
      pushFlag(argv, "--acysem", input.acysem);
      argv.push(String(input.cos_id));
      return argv;
    },
  }),
  scriptTool({
    name: "timetable_get_periods",
    description: "Use to turn period codes (1-9, y, z, n, a-d) and day letters into clock times and weekdays; returns a static table with no network call.",
    inputSchema: {},
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["periods"],
  }),
];
