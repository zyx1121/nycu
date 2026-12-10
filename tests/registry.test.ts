import { test, expect, beforeEach } from "bun:test";
import type { ZodType } from "zod";
import { allTools } from "../src/tools/index.ts";
import { selectRunnableTools } from "../src/core/tool.ts";
import { clearRequirementCache } from "../src/core/requires.ts";

beforeEach(clearRequirementCache);
test("macOS registers 27 tools; Linux registers all but the 3 attendance tools", async () => {
  const mac = await selectRunnableTools(allTools, { check: async r => ["platform:darwin", "binary:uv"].includes(r) });
  expect(mac.registered).toHaveLength(27);
  expect(mac.hidden).toHaveLength(0);
  clearRequirementCache();
  const linux = await selectRunnableTools(allTools, { check: async r => ["platform:linux", "binary:uv"].includes(r) });
  expect(linux.registered).toHaveLength(24);
  expect([...new Set(linux.registered.map(t => t.name.split("_")[0]))].sort()).toEqual(["e3p", "nycu", "timetable"]);
  expect(linux.hidden.map(t => t.tool).sort()).toEqual(["parttime_get_status", "parttime_sign_in", "parttime_sign_out"]);
});
test("failed dependency probes hide tools without crashing the server", async () => {
  const selected = await selectRunnableTools(allTools, { check: async () => { throw Error("missing dependency"); } });
  expect(selected.registered).toHaveLength(0);
  expect(selected.hidden).toHaveLength(27);
});
test("tool names stay unique and destructive operations retain confirmation", () => {
  expect(new Set(allTools.map(t => t.name)).size).toBe(27);
  for (const tool of allTools) {
    if (tool.annotations.destructiveHint) {
      expect((tool.inputSchema.confirm as ZodType).safeParse(true).success).toBe(true);
      expect((tool.inputSchema.confirm as ZodType).safeParse(false).success).toBe(false);
      expect((tool.inputSchema.confirm as ZodType).safeParse(undefined).success).toBe(false);
    }
  }
});
