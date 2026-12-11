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
    description: "Use to find classrooms free to book for a time slot on one campus (教室借用); returns each free room with its building. Book one with classroom_book.",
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
  scriptTool({
    name: "classroom_list_reasons",
    description: "Use to see the booking reasons (借用事由) the classroom system offers, with whether each carries a fee and its discount; classroom_book takes one of their ids.",
    inputSchema: {},
    annotations: readOnly,
    script: "classroom.py",
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["reasons"],
  }),
  scriptTool({
    name: "classroom_book",
    description: "Use when the student wants to book a classroom (借教室) for a block of periods on one day. Without confirm it only previews: the room, the time, the reason, the fee and whether the room's office must review it; nothing is sent. With confirm=true it sends the booking, and a reviewed booking notifies that office. If the booking profile has no mobile number, pass phone; confirm then saves it to the profile as the website does. Preview first, show it to the student, then confirm. A real booking has not been tested yet.",
    inputSchema: {
      date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).describe("YYYY-MM-DD."),
      periods: z.string().regex(/^[1-9a-dnA-DN]+$/).describe("Consecutive period codes, e.g. 34 (10:10 to 12:00) or 5678. Codes: 1-4, n (noon), 5-9, a-d."),
      room: z.string().describe("Room code from classroom_find_free, e.g. EC015."),
      reason: z.string().describe("Reason id from classroom_list_reasons."),
      notes: z.string().optional().describe("What the room is for (用途說明). Required to send."),
      campus: z.string().optional().describe("Part of a room group name, e.g. 光復, 陽明, 博愛. Default: 光復."),
      phone: z.string().regex(/^\d{8,12}$/).optional().describe("Contact mobile, digits only. Needed when the booking profile has none."),
      confirm: z.boolean().optional().describe("true sends the booking. Omit to preview."),
    },
    annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: false, openWorldHint: true },
    script: "classroom.py",
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["book"];
      pushFlag(argv, "--date", input.date);
      pushFlag(argv, "--periods", input.periods);
      pushFlag(argv, "--room", input.room);
      pushFlag(argv, "--reason", input.reason);
      pushFlag(argv, "--notes", input.notes);
      pushFlag(argv, "--campus", input.campus);
      pushFlag(argv, "--phone", input.phone);
      pushFlag(argv, "--confirm", input.confirm);
      return argv;
    },
  }),
  scriptTool({
    name: "classroom_cancel_booking",
    description: "Use when the student wants to cancel one of their classroom bookings. Without confirm it only shows the booking; with confirm=true it cancels it. Not yet tested against a real booking.",
    inputSchema: {
      booking_id: z.string().describe("Booking id from classroom_list_bookings."),
      reason: z.string().optional().describe("Why it is cancelled. Required to cancel."),
      confirm: z.boolean().optional().describe("true cancels it. Omit to preview."),
    },
    annotations: { readOnlyHint: false, destructiveHint: true, idempotentHint: true, openWorldHint: true },
    script: "classroom.py",
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["cancel"];
      pushFlag(argv, "--id", input.booking_id);
      pushFlag(argv, "--reason", input.reason);
      pushFlag(argv, "--confirm", input.confirm);
      return argv;
    },
  }),
  scriptTool({
    name: "card_get_cards",
    description: "Use to check the student's physical cards at the card office (卡務, 學生證): serial number, card type such as 悠遊卡, identity, issue date, whether it has a stored-value purse, and any loss reports (掛失) with their status.",
    inputSchema: {},
    annotations: readOnly,
    script: "card.py",
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["cards"],
  }),
  scriptTool({
    name: "card_report_loss",
    description: "Use when the student wants to report their student card lost or damaged (學生證掛失). Without confirm it only previews: the card, the reason, and for a card with a stored-value purse the contact details taken from their card office profile; nothing is sent. With confirm=true it reports the card, and the card office blocks it. A purse refund by bank transfer is only on the website. Preview first, show it to the student, then confirm. A real report has not been tested yet.",
    inputSchema: {
      serial_no: z.string().describe("The card's serial_no from card_get_cards."),
      reason: z.enum(["lost", "damaged"]).optional().describe("lost (遺失) or damaged (損壞). Default: lost."),
      confirm: z.boolean().optional().describe("true sends the report. Omit to preview."),
    },
    annotations: { readOnlyHint: false, destructiveHint: true, idempotentHint: false, openWorldHint: true },
    script: "card.py",
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["report-loss"];
      pushFlag(argv, "--serial", input.serial_no);
      pushFlag(argv, "--reason", input.reason);
      pushFlag(argv, "--confirm", input.confirm);
      return argv;
    },
  }),
  scriptTool({
    name: "card_cancel_loss",
    description: "Use when the student wants to cancel a card loss report that is still pending (申請中). Without confirm it only shows the report; with confirm=true it cancels it. A report the card office already processed cannot be cancelled here. Not yet tested against a real report.",
    inputSchema: {
      report_id: z.string().describe("Loss report id from card_get_cards."),
      confirm: z.boolean().optional().describe("true cancels it. Omit to preview."),
    },
    annotations: { readOnlyHint: false, destructiveHint: true, idempotentHint: true, openWorldHint: true },
    script: "card.py",
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["cancel-loss"];
      pushFlag(argv, "--id", input.report_id);
      pushFlag(argv, "--confirm", input.confirm);
      return argv;
    },
  }),
];
