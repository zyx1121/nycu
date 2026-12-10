import { test, expect, beforeEach } from "bun:test";
import type { ZodType } from "zod";
import { allTools } from "../src/tools/index.ts";
import { selectRunnableTools } from "../src/core/tool.ts";
import { clearRequirementCache } from "../src/core/requires.ts";

beforeEach(clearRequirementCache);
test("macOS registers 39 tools; Linux registers all but the 3 attendance tools", async () => {
  const mac = await selectRunnableTools(allTools, { check: async r => ["platform:darwin", "binary:uv"].includes(r) });
  expect(mac.registered).toHaveLength(39);
  expect(mac.hidden).toHaveLength(0);
  clearRequirementCache();
  const linux = await selectRunnableTools(allTools, { check: async r => ["platform:linux", "binary:uv"].includes(r) });
  expect(linux.registered).toHaveLength(36);
  expect([...new Set(linux.registered.map(t => t.name.split("_")[0]))].sort()).toEqual(["cos", "e3p", "leave", "nycu", "phonebook", "regist", "timetable"]);
  expect(linux.hidden.map(t => t.tool).sort()).toEqual(["parttime_get_status", "parttime_sign_in", "parttime_sign_out"]);
});
test("failed dependency probes hide tools without crashing the server", async () => {
  const selected = await selectRunnableTools(allTools, { check: async () => { throw Error("missing dependency"); } });
  expect(selected.registered).toHaveLength(36);
  expect(selected.hidden.map(t => t.tool).sort()).toEqual(["parttime_get_status", "parttime_sign_in", "parttime_sign_out"]);
});
test("a host without uv still lists the tools, so the client can show why calls fail", () => {
  for (const tool of allTools) expect(tool.requires ?? []).not.toContain("binary:uv");
});
test("tool names stay unique and destructive operations retain confirmation", () => {
  expect(new Set(allTools.map(t => t.name)).size).toBe(39);
  for (const tool of allTools) {
    if (tool.annotations.destructiveHint) {
      expect((tool.inputSchema.confirm as ZodType).safeParse(true).success).toBe(true);
      expect((tool.inputSchema.confirm as ZodType).safeParse(false).success).toBe(false);
      expect((tool.inputSchema.confirm as ZodType).safeParse(undefined).success).toBe(false);
    }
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
