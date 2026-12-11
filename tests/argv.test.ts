import { describe, expect, test } from "bun:test";
import type { ToolboxTool } from "../src/core/tool.ts";
import { allTools } from "../src/tools/index.ts";
import { setSpawnerForTests } from "../src/core/exec.ts";
import { EventEmitter } from "node:events";
import { PassThrough } from "node:stream";
function getTool(name: string): ToolboxTool {
  const tool = allTools.find((candidate) => candidate.name === name);
  if (!tool) throw new Error(`missing test tool ${name}`);
  return tool;
}

function fakeProcess() {
  const proc = Object.assign(new EventEmitter(), { stdout: new PassThrough(), stderr: new PassThrough(), kill() {} });
  queueMicrotask(() => {
    proc.emit("spawn");
    proc.stdout.end();
    proc.stderr.end();
    proc.emit("close", 0);
  });
  return proc;
}

async function runCaptured(name: string, input: Record<string, unknown>): Promise<{ argv: string[] }> {
  let captured: string[] | undefined;
  setSpawnerForTests(((_command: string, args: string[]) => {
    // uv run --quiet --script <script.py> <script args...>
    captured = args.slice(args.findIndex((arg) => arg.endsWith(".py")) + 1);
    return fakeProcess();
  }) as unknown as Parameters<typeof setSpawnerForTests>[0]);
  try {
    await getTool(name).run(input);
    if (!captured) throw new Error("argv was not captured");
    return { argv: captured };
  } finally {
    setSpawnerForTests();
  }
}

async function expectRejected(name: string, input: Record<string, unknown>): Promise<void> {
  setSpawnerForTests((() => {
    throw new Error("spawn should not be reached");
  }) as unknown as Parameters<typeof setSpawnerForTests>[0]);
  try {
    await expect(getTool(name).run(input)).rejects.toThrow();
  } finally {
    setSpawnerForTests();
  }
}

describe("NYCU confirmation and argv compatibility", () => {
  test("attendance gates run before any process starts", async () => {
    for (const name of ["parttime_sign_in", "parttime_sign_out", "nycu_logout", "e3p_logout"]) {
      await expectRejected(name, {});
      await expectRejected(name, { confirm: false });
    }
  });
  test("attendance preserves row zero and dry-run confirmation flags", async () => {
    expect((await runCaptured("parttime_sign_in", { row: 0, dry_run: true, confirm: true })).argv).toEqual(["sign-in", "--row", "0", "--dry-run", "--yes"]);
    expect((await runCaptured("parttime_sign_out", { row: 2, confirm: true })).argv).toEqual(["sign-out", "--row", "2", "--yes"]);
  });
  test("E3 and timetable preserve optional scoping and mixed course IDs", async () => {
    expect((await runCaptured("e3p_list_assignments", { courseid: 123, status: true })).argv).toEqual(["assignments", "123", "--status"]);
    expect((await runCaptured("e3p_list_assignments", { upcoming: true })).argv).toEqual(["assignments", "--upcoming"]);
    expect((await runCaptured("timetable_lookup_courses", { cos_ids: [123, "456"], acysem: "1151" })).argv).toEqual(["lookup", "123", "456", "--acysem", "1151"]);
  });
  test("a missing uv returns a readable error instead of crashing", async () => {
    setSpawnerForTests((() => {
      const proc = Object.assign(new EventEmitter(), { stdout: null, stderr: null, kill() {} });
      queueMicrotask(() => proc.emit("error", Object.assign(new Error("spawn uv ENOENT"), { code: "ENOENT" })));
      return proc;
    }) as unknown as Parameters<typeof setSpawnerForTests>[0]);
    try {
      const result = await getTool("timetable_get_periods").run({});
      expect(result.isError).toBe(true);
      expect(JSON.stringify(result.structuredContent)).toContain("Install uv");
    } finally {
      setSpawnerForTests();
    }
  });
});
