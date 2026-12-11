import { z } from "zod";
import { pushBoolFlag, pushFlag, pushPos } from "../core/argv.ts";
import { scriptTool, type ToolboxTool } from "../core/tool.ts";

const script = "cos.py";
/** Rides the portal SSO layer; works off campus. */
const requires: string[] = [];
const envelope = true;
const timeoutMs = 120000;
const semester = z.string().regex(/^\d{3}[12X]$/);
const readOnly = { readOnlyHint: true, openWorldHint: true } as const;
const courseId = z.string().regex(/^\d{3,6}$/).describe("Course id (當期課號), e.g. 535654. Ids repeat across semesters: check the semester in the preview.");
const confirm = z.boolean().optional().describe("true sends it. Omit to preview.");
const department = z.string().optional().describe("Department or menu name to search when the course is not offered to the student's own class, e.g. 資訊工程學系.");
const write = (destructive: boolean) => ({ readOnlyHint: false, destructiveHint: destructive, idempotentHint: false, openWorldHint: true }) as const;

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
  scriptTool({
    name: "cos_list_planned",
    description: "Use to see the student's course plan (預排課程), the draft list the course selection site registers courses from; returns each course's semester, id, name, credits, teachers, time and seats.",
    inputSchema: {},
    annotations: readOnly,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["planned"],
  }),
  scriptTool({
    name: "cos_plan_course",
    description: "Use to put a course into the student's plan (預排), a draft nobody else sees. Without confirm it previews the course found; with confirm=true it adds it.",
    inputSchema: { course_id: courseId, department, confirm },
    annotations: write(false),
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["plan"];
      pushPos(argv, input.course_id);
      pushFlag(argv, "--department", input.department);
      pushFlag(argv, "--confirm", input.confirm);
      return argv;
    },
  }),
  scriptTool({
    name: "cos_unplan_course",
    description: "Use to remove a course from the student's plan (預排). Without confirm it previews; with confirm=true it removes it.",
    inputSchema: { course_id: courseId, confirm },
    annotations: write(false),
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["unplan"];
      pushPos(argv, input.course_id);
      pushFlag(argv, "--confirm", input.confirm);
      return argv;
    },
  }),
  scriptTool({
    name: "cos_add_course",
    description: "Use when the student wants to register a course (加選 or 登記). Without confirm it previews: whether selection is open, the course with semester, seats and time conflicts, and what blocks it. With confirm=true it plans the course if needed and registers it. Not yet tested with a real registration.",
    inputSchema: {
      course_id: courseId,
      wish: z.number().int().positive().optional().describe("Wish rank for courses assigned by wishes (PE, general education); 1 is first."),
      department,
      confirm,
    },
    annotations: write(false),
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["add"];
      pushPos(argv, input.course_id);
      pushFlag(argv, "--wish", input.wish);
      pushFlag(argv, "--department", input.department);
      pushFlag(argv, "--confirm", input.confirm);
      return argv;
    },
  }),
  scriptTool({
    name: "cos_drop_course",
    description: "Use when the student wants to drop a registered course (退選) during add/drop. Without confirm it previews the course and whether selection is open; with confirm=true it drops it. After add/drop, use cos_withdraw_course. Not yet tested with a real drop.",
    inputSchema: { course_id: courseId, confirm },
    annotations: write(true),
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["drop"];
      pushPos(argv, input.course_id);
      pushFlag(argv, "--confirm", input.confirm);
      return argv;
    },
  }),
  scriptTool({
    name: "cos_withdraw_course",
    description: "Use when the student wants to withdraw from a course (停修) after add/drop. Without confirm it previews the window, the limit and how many are used, and what blocks it; with confirm=true it applies, and the teacher and department sign it. Not yet tested with a real application.",
    inputSchema: {
      course_id: courseId,
      reason: z.string().optional().describe("Why; the teacher and department read it. Required to send."),
      semester: semester.optional().describe("Semester code. Default: the latest one."),
      confirm,
    },
    annotations: write(false),
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["withdraw"];
      pushPos(argv, input.course_id);
      pushFlag(argv, "--reason", input.reason);
      pushFlag(argv, "--semester", input.semester);
      pushFlag(argv, "--confirm", input.confirm);
      return argv;
    },
  }),
  scriptTool({
    name: "cos_cancel_withdrawal",
    description: "Use when the student wants to take back a withdrawal (停修) application. Without confirm it previews the application; with confirm=true it cancels it. Not yet tested with a real cancel.",
    inputSchema: { course_id: courseId, semester: semester.optional().describe("Semester code. Default: the latest one."), confirm },
    annotations: write(true),
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["cancel-withdrawal"];
      pushPos(argv, input.course_id);
      pushFlag(argv, "--semester", input.semester);
      pushFlag(argv, "--confirm", input.confirm);
      return argv;
    },
  }),
  scriptTool({
    name: "cos_list_surveys",
    description: "Use to see the end-of-term course feedback surveys (期末教學意見調查); returns each course and teacher with its template, whether it is open and already filled, and the survey window.",
    inputSchema: {},
    annotations: readOnly,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["surveys"],
  }),
  scriptTool({
    name: "cos_get_survey",
    description: "Use before filling a course feedback survey; returns every question of a template with its answer key, type (rating 5 to 1, choice, text) and options.",
    inputSchema: { template: z.string().regex(/^[A-Z]{1,2}$/).describe("Template code from cos_list_surveys, e.g. K.") },
    annotations: readOnly,
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["survey-form"];
      pushPos(argv, input.template);
      return argv;
    },
  }),
  scriptTool({
    name: "cos_answer_survey",
    description: "Use when the student wants to fill a course feedback survey. Without confirm it checks the answers and previews them with the question text; with confirm=true it sends them. The site has no draft, so a send is final. Ask the student for every answer; never invent ratings. Not yet tested with a real send.",
    inputSchema: {
      course_id: courseId,
      teacher_id: z.string().describe("teacher_id from cos_list_surveys."),
      answers: z.record(z.string(), z.union([z.string(), z.number(), z.array(z.union([z.string(), z.number()]))])).describe("Question key from cos_get_survey to the answer: a rating 5 to 1, a choice option value, or text up to 300 characters."),
      confirm,
    },
    annotations: write(false),
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["answer-survey"];
      pushPos(argv, input.course_id);
      pushFlag(argv, "--teacher", input.teacher_id);
      pushFlag(argv, "--answers", JSON.stringify(input.answers));
      pushFlag(argv, "--confirm", input.confirm);
      return argv;
    },
  }),
];
