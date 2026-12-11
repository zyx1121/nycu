import { z } from "zod";
import { pushFlag, pushPos } from "../core/argv.ts";
import { scriptTool, type ToolboxTool } from "../core/tool.ts";

const script = "leave.py";
/** Rides the portal SSO layer. The leave system only answers campus addresses: off campus it needs the NYCU VPN. */
const requires: string[] = [];
const envelope = true;
const timeoutMs = 120000;
const formId = z.string().regex(/^\d{6,}$/).describe("Form id from leave_list_forms.");
const day = z.string().regex(/^\d{4}-\d{2}-\d{2}$/);

export const leaveTools: ToolboxTool[] = [
  scriptTool({
    name: "leave_list_forms",
    description: "Use to check the student's class leave forms (請假); returns each form's id, leave type, reason, dates, status (pending, approved, rejected) and link. Needs campus network or VPN.",
    inputSchema: {
      status: z.enum(["pending", "approved", "rejected", "all"]).optional().describe("Only this status. Default: all."),
    },
    annotations: { readOnlyHint: true, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["list"];
      pushFlag(argv, "--status", input.status);
      return argv;
    },
  }),
  scriptTool({
    name: "leave_get_form",
    description: "Use to check one class leave form's progress (請假進度); returns its type, reason, dates, days counted, attachment names, status and each sign-off step (signer, course, result, note). Needs campus network or VPN.",
    inputSchema: { form_id: formId },
    annotations: { readOnlyHint: true, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["get"];
      pushPos(argv, input.form_id);
      return argv;
    },
  }),
  scriptTool({
    name: "leave_apply",
    description: "Use when the student wants to apply for class leave (請假申請). Without confirm it only previews: days counted, approvers, the courses in the period with a key each, and what is missing; nothing is sent. With confirm=true it sends the form, which notifies the picked teachers and the department head, and returns the new form id. Preview first, show it to the student, then confirm. Needs campus network or VPN.",
    inputSchema: {
      from: day.describe("First day of leave, YYYY-MM-DD. At most 7 days in the past."),
      to: day.describe("Last day of leave, YYYY-MM-DD."),
      type: z.enum(["personal", "sick", "official", "funeral", "maternity", "wedding", "menstrual", "official_abroad", "mental_health"]).describe("Leave type: 事假, 病假, 公假, 喪假, 產假/陪產假, 婚假, 生理假, 公假(出國), 心理調適假."),
      reason: z.string().optional().describe("The reason the teachers read (事由). Required to send."),
      phone: z.string().regex(/^\d+$/).optional().describe("Contact phone, digits only. Required to send."),
      courses: z.array(z.string()).optional().describe("Courses whose teachers sign, by key or course number from the preview. Pick only the courses missed."),
      attachments: z.array(z.string()).optional().describe("Absolute paths of proof files, PDF or JPEG under 2 MB each."),
      exam_period: z.boolean().optional().describe("Mental health leave only: the leave falls in an exam period."),
      concern: z.number().int().min(1).max(3).optional().describe("Mental health leave only: the form's concern level 1 to 3. Default: 1."),
      mental_reasons: z.array(z.enum(["生涯議題", "學業壓力", "情緒議題", "家庭議題", "感情議題", "性別議題", "生命意義", "身心症狀", "自我照顧", "人際議題", "其他"])).optional().describe("Mental health leave only: the topics, optional."),
      confirm: z.boolean().optional().describe("true sends the form. Omit to preview."),
    },
    annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: false, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["apply"];
      pushFlag(argv, "--from", input.from);
      pushFlag(argv, "--to", input.to);
      pushFlag(argv, "--type", input.type);
      pushFlag(argv, "--reason", input.reason);
      pushFlag(argv, "--phone", input.phone);
      pushFlag(argv, "--course", input.courses);
      pushFlag(argv, "--attach", input.attachments);
      pushFlag(argv, "--exam", input.exam_period);
      pushFlag(argv, "--concern", input.concern);
      pushFlag(argv, "--mental-reason", input.mental_reasons);
      pushFlag(argv, "--confirm", input.confirm);
      return argv;
    },
  }),
  scriptTool({
    name: "leave_withdraw",
    description: "Use when the student wants to withdraw (撤回) a pending class leave form. Without confirm it only shows the form; with confirm=true it withdraws it. Not yet tested against a real pending form. Needs campus network or VPN.",
    inputSchema: {
      form_id: formId,
      confirm: z.boolean().optional().describe("true withdraws the form. Omit to preview."),
    },
    annotations: { readOnlyHint: false, destructiveHint: true, idempotentHint: true, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["withdraw"];
      pushPos(argv, input.form_id);
      pushFlag(argv, "--confirm", input.confirm);
      return argv;
    },
  }),
];
