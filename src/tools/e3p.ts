import { z } from "zod";
import { pushFlag, pushPos } from "../core/argv.ts";
import { scriptTool, type ToolboxTool } from "../core/tool.ts";

const script = "e3p.py";
/** Pure HTTP against Moodle; the only host dependency is the uv runtime. */
const requires: string[] = [];
const envelope = true;
const timeoutMs = 60000;

/** Every call hits the NYCU E3 Moodle API with a stored token. */
const read = { readOnlyHint: true, openWorldHint: true } as const;

export const e3pTools: ToolboxTool[] = [
  scriptTool({
    name: "e3p_logout",
    description: "Use only when the user asks to sign out of E3; deletes the stored E3 token so every e3p tool fails until `npx -y @zyx1121/nycu login e3`, and needs confirm=true.",
    inputSchema: { confirm: z.literal(true).describe("Required explicit confirmation.") },
    annotations: { readOnlyHint: false, destructiveHint: true, openWorldHint: false },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["logout"],
  }),
  scriptTool({
    name: "e3p_whoami",
    description: "Use to check that E3 is logged in and the token still works; returns the E3 user and site info.",
    inputSchema: {},
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["whoami"],
  }),
  scriptTool({
    name: "e3p_list_courses",
    description: "Use to find a course and its courseid; returns the enrolled E3 courses newest first with enrolment counts, and show_hidden=true adds past courses E3 hides.",
    inputSchema: { show_hidden: z.boolean().optional().describe("Include hidden/archived courses.") },
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["courses"];
      pushFlag(argv, "--hidden", input.show_hidden);
      return argv;
    },
  }),
  scriptTool({
    name: "e3p_list_assignments",
    description: "Use to see what assignments a course has; returns the assignments of one course or all courses, and status=true adds your submission status at one extra API call each, so scope it with courseid.",
    inputSchema: { courseid: z.number().optional().describe("Course ID. Omit for all courses."), status: z.boolean().optional().describe("Also fetch submission status per assignment.") },
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    truncationHint: "pass courseid to scope to one course, or drop status",
    buildArgs: (input) => {
      const argv = ["assignments"];
      pushPos(argv, input.courseid);
      pushFlag(argv, "--status", input.status);
      return argv;
    },
  }),
  scriptTool({
    name: "e3p_list_due",
    description: "Use for what is due soon; returns upcoming E3 deadlines and events, only the ones E3 itself tracks.",
    inputSchema: {
      days: z.number().optional().describe("Look-ahead days. Default: 14."),
      limit: z.number().optional().describe("Maximum events. Default: 50."),
      include_overdue: z.boolean().optional().describe("Include overdue unsubmitted items from the past N days. Default: false."),
    },
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    truncationHint: "lower days or limit",
    buildArgs: (input) => {
      const argv = ["due"];
      pushFlag(argv, "--days", input.days);
      pushFlag(argv, "--limit", input.limit);
      pushFlag(argv, "--overdue", input.include_overdue);
      return argv;
    },
  }),
  scriptTool({
    name: "e3p_list_announcements",
    description: "Use to read course announcements; returns recent announcement posts newest first with full text and attachment URLs for e3p_download_file, with replies left to e3p_get_discussion.",
    inputSchema: {
      courseid: z.number().optional().describe("Course ID. Omit for all visible courses."),
      days: z.number().optional().describe("Look-back days. Default: 30."),
      limit: z.number().optional().describe("Maximum posts per course. Default: 20."),
    },
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    truncationHint: "pass courseid to scope to one course, or lower days",
    buildArgs: (input) => {
      const argv = ["announcements"];
      pushPos(argv, input.courseid);
      pushFlag(argv, "--days", input.days);
      pushFlag(argv, "--limit", input.limit);
      return argv;
    },
  }),
  scriptTool({
    name: "e3p_get_discussion",
    description: "Use to read a whole forum thread after e3p_list_announcements; returns every post oldest first with parentid, full text and attachment URLs.",
    inputSchema: { discussionid: z.number().describe("Discussion ID.") },
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => ["discussion", String(input.discussionid)],
  }),
  scriptTool({
    name: "e3p_list_updates",
    description: "Use for what changed in a course lately; returns activities added or changed in the last N days newest first, at two API calls per course, so scope it with courseid.",
    inputSchema: {
      courseid: z.number().optional().describe("Course ID. Omit for all visible courses."),
      days: z.number().optional().describe("Look-back days. Default: 7."),
    },
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    truncationHint: "pass courseid to scope to one course, or lower days",
    buildArgs: (input) => {
      const argv = ["updates"];
      pushPos(argv, input.courseid);
      pushFlag(argv, "--days", input.days);
      return argv;
    },
  }),
  scriptTool({
    name: "e3p_list_notifications",
    description: "Use to read the E3 notification bell; returns notifications newest first with the unread count, without marking them read.",
    inputSchema: {
      limit: z.number().optional().describe("Maximum notifications. Default: 20."),
      unread: z.boolean().optional().describe("Only unread notifications."),
    },
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    truncationHint: "lower limit or pass unread",
    buildArgs: (input) => {
      const argv = ["notifications"];
      pushFlag(argv, "--limit", input.limit);
      pushFlag(argv, "--unread", input.unread);
      return argv;
    },
  }),
  scriptTool({
    name: "e3p_list_quizzes",
    description: "Use to find quiz open and close times; returns the quizzes of one course or all courses, and status=true adds your attempts at one extra API call each.",
    inputSchema: {
      courseid: z.number().optional().describe("Course ID. Omit for all visible courses."),
      status: z.boolean().optional().describe("Also fetch your attempts per quiz."),
    },
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    truncationHint: "pass courseid to scope to one course, or drop status",
    buildArgs: (input) => {
      const argv = ["quizzes"];
      pushPos(argv, input.courseid);
      pushFlag(argv, "--status", input.status);
      return argv;
    },
  }),
  scriptTool({
    name: "e3p_get_submission",
    description: "Use to check one assignment's submission; returns its detailed submission and grading status.",
    inputSchema: { assignid: z.number().describe("Assignment ID.") },
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => ["submission", String(input.assignid)],
  }),
  scriptTool({
    name: "e3p_list_grades",
    description: "Use to check grades; returns the gradebook items of one course or all courses, where grades not yet released read as empty.",
    inputSchema: { courseid: z.number().optional().describe("Course ID. Omit for all courses.") },
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    truncationHint: "pass courseid to scope to one course",
    buildArgs: (input) => {
      const argv = ["grades"];
      pushPos(argv, input.courseid);
      return argv;
    },
  }),
  scriptTool({
    name: "e3p_get_content",
    description: "Use to browse a course's materials; returns the course outline with sections, activities and file URLs for e3p_download_file, truncated for long semesters.",
    inputSchema: { courseid: z.number().describe("Course ID.") },
    annotations: read,
    script,
    requires,
    envelope,
    timeoutMs,
    truncationHint: "read the outline section by section",
    buildArgs: (input) => ["content", String(input.courseid)],
  }),
  scriptTool({
    name: "e3p_download_file",
    description: "Use to save an E3 file whose pluginfile.php URL came from another e3p tool; returns the saved file, since a plain fetch of that URL only gets a login page.",
    inputSchema: { url: z.string().describe("pluginfile.php URL."), out: z.string().optional().describe("Output path. Default: URL basename.") },
    annotations: { readOnlyHint: false, destructiveHint: false, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["download", input.url];
      pushFlag(argv, "--out", input.out);
      return argv;
    },
  }),
];
