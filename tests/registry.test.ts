import { test, expect, beforeEach } from "bun:test";
import type { ZodType } from "zod";
import { allTools } from "../src/tools/index.ts";
import { selectRunnableTools } from "../src/core/tool.ts";
import { clearRequirementCache } from "../src/core/requires.ts";

beforeEach(clearRequirementCache);
/** Write tools whose call without confirm=true only returns a preview. */
const PREVIEW_FIRST = ["leave_apply", "leave_withdraw", "cos_plan_course", "cos_unplan_course", "cos_add_course", "cos_drop_course", "cos_withdraw_course", "cos_cancel_withdrawal", "cos_answer_survey", "policyhub_submit_suggestion", "e3p_send_mail", "classroom_book", "classroom_cancel_booking", "card_report_loss", "card_cancel_loss"];
test("macOS registers 79 tools; Linux registers all but the 3 attendance tools", async () => {
  const mac = await selectRunnableTools(allTools, { check: async r => ["platform:darwin", "binary:uv"].includes(r) });
  expect(mac.registered).toHaveLength(79);
  expect(mac.hidden).toHaveLength(0);
  clearRequirementCache();
  const linux = await selectRunnableTools(allTools, { check: async r => ["platform:linux", "binary:uv"].includes(r) });
  expect(linux.registered).toHaveLength(76);
  expect([...new Set(linux.registered.map(t => t.name.split("_")[0]))].sort()).toEqual(["card", "classroom", "cos", "dsid", "e3p", "eportfolio", "leave", "library", "mail", "nycu", "phonebook", "policyhub", "regist", "saoffice", "thesis", "timetable", "tuition"]);
  expect(linux.hidden.map(t => t.tool).sort()).toEqual(["parttime_get_status", "parttime_sign_in", "parttime_sign_out"]);
});
test("failed dependency probes hide tools without crashing the server", async () => {
  const selected = await selectRunnableTools(allTools, { check: async () => { throw Error("missing dependency"); } });
  expect(selected.registered).toHaveLength(76);
  expect(selected.hidden.map(t => t.tool).sort()).toEqual(["parttime_get_status", "parttime_sign_in", "parttime_sign_out"]);
});
test("a host without uv still lists the tools, so the client can show why calls fail", () => {
  for (const tool of allTools) expect(tool.requires ?? []).not.toContain("binary:uv");
});
test("tool names stay unique and destructive operations retain confirmation", () => {
  expect(new Set(allTools.map(t => t.name)).size).toBe(allTools.length);
  const previewFirst = new Set(PREVIEW_FIRST);
  for (const tool of allTools) {
    if (tool.annotations.destructiveHint && !previewFirst.has(tool.name)) {
      expect((tool.inputSchema.confirm as ZodType).safeParse(true).success).toBe(true);
      expect((tool.inputSchema.confirm as ZodType).safeParse(false).success).toBe(false);
      expect((tool.inputSchema.confirm as ZodType).safeParse(undefined).success).toBe(false);
    }
  }
});
test("every tool that writes to a campus system previews unless confirm=true", () => {
  for (const name of PREVIEW_FIRST) {
    const tool = allTools.find(t => t.name === name);
    expect([name, tool?.annotations.readOnlyHint]).toEqual([name, false]);
    const confirm = tool!.inputSchema.confirm as ZodType;
    expect(confirm.safeParse(undefined).success).toBe(true);
    expect(confirm.safeParse(true).success).toBe(true);
  }
});
test("every script a tool runs is executable, since the server spawns it directly", async () => {
  const { readdir, readFile, stat } = await import("node:fs/promises");
  const tools = new URL("../src/tools/", import.meta.url);
  const scripts = new Set<string>();
  for (const file of await readdir(tools)) {
    for (const match of (await readFile(new URL(file, tools), "utf8")).matchAll(/const script = "([\w.-]+\.py)"/g)) scripts.add(match[1]!);
  }
  expect(scripts.size).toBeGreaterThan(5);
  for (const script of scripts) {
    const { mode } = await stat(new URL(`../scripts/${script}`, import.meta.url));
    expect([script, (mode & 0o111) !== 0]).toEqual([script, true]);
  }
});
