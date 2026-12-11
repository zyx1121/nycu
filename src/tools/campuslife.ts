import { z } from "zod";
import { pushFlag } from "../core/argv.ts";
import { scriptTool, type ToolboxTool } from "../core/tool.ts";

/** All ride the portal SSO layer; they work off campus. */
const requires: string[] = [];
const envelope = true;
const timeoutMs = 120000;
const readOnly = { readOnlyHint: true, openWorldHint: true } as const;

export const campusLifeTools: ToolboxTool[] = [
  scriptTool({
    name: "classroom_list_campuses",
    description: "Use to see which room groups the classroom booking system (教室借用) has, one per campus, with their booking rules.",
    inputSchema: {},
    annotations: readOnly,
    script: "classroom.py",
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["campuses"],
  }),
  scriptTool({
    name: "classroom_find_free",
    description: "Use to find classrooms free to book for a time slot on one campus (教室借用); returns each free room with its building. Booking itself stays on the website.",
    inputSchema: {
      date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).describe("YYYY-MM-DD."),
      from: z.string().regex(/^\d{2}:\d{2}$/).describe("Start, HH:MM."),
      to: z.string().regex(/^\d{2}:\d{2}$/).describe("End, HH:MM."),
      campus: z.string().optional().describe("Part of a room group name, e.g. 光復, 陽明, 博愛. Default: 光復."),
      building: z.string().optional().describe("Part of a building name, e.g. 工程三館."),
    },
    annotations: readOnly,
    script: "classroom.py",
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["free"];
      pushFlag(argv, "--date", input.date);
      pushFlag(argv, "--from", input.from);
      pushFlag(argv, "--to", input.to);
      pushFlag(argv, "--campus", input.campus);
      pushFlag(argv, "--building", input.building);
      return argv;
    },
  }),
  scriptTool({
    name: "classroom_list_bookings",
    description: "Use to check the student's classroom bookings, plus how many booking violations they have and whether booking is suspended.",
    inputSchema: {},
    annotations: readOnly,
    script: "classroom.py",
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["bookings"],
  }),
  scriptTool({
    name: "saoffice_get_conduct",
    description: "Use to check the student's conduct score (操行成績) per semester with its reward and penalty (獎懲) records.",
    inputSchema: {},
    annotations: readOnly,
    script: "saoffice.py",
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["conduct"],
  }),
  scriptTool({
    name: "saoffice_list_aid",
    description: "Use to check financial aid: the application windows for tuition waiver (學雜費減免), disadvantaged aid (弱勢助學金) and the living grant (生活助學金), and the student's applications. Applying stays on the website.",
    inputSchema: {},
    annotations: readOnly,
    script: "saoffice.py",
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["aid"],
  }),
  scriptTool({
    name: "eportfolio_get_portfolio",
    description: "Use to check graduation requirements (畢業門檻: credits, general education, language, arts, service learning), credits and GPA per term, status changes, activities and awards from the learning portfolio (學習歷程).",
    inputSchema: {},
    annotations: readOnly,
    script: "eportfolio.py",
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["portfolio"],
  }),
  scriptTool({
    name: "dsid_get_card",
    description: "Use to check whether the student has an active digital student ID (數位學生證) and their applications for one.",
    inputSchema: {},
    annotations: readOnly,
    script: "eportfolio.py",
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["student-id"],
  }),
];
