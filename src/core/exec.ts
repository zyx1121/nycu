import { spawn } from "node:child_process";
import { dirname, join } from "node:path";
import { homedir } from "node:os";
import { fileURLToPath } from "node:url";
import type { ToolRunResult } from "./result.ts";
import { truncateStructured } from "./truncate.ts";

export interface RunScriptOptions {
  script: string;
  args: string[];
  envelope: boolean;
  timeoutMs: number;
  truncationHint?: string;
  env?: Record<string, string | undefined>;
}

export const DEFAULT_TRUNCATION_HINT = "narrow the request or rerun writing the full output to a file";

interface EnvelopeSuccess {
  success: true;
  data: unknown;
  metadata?: Record<string, unknown>;
}

interface EnvelopeFailure {
  success: false;
  error?: { message?: string; why?: string | null; hint?: string | null };
}

type Envelope = EnvelopeSuccess | EnvelopeFailure;

let SCRIPTS_DIR = join(dirname(fileURLToPath(import.meta.url)), "..", "..", "scripts");

export function setScriptsDirectory(directory: string): void { SCRIPTS_DIR = directory; }

export const EXEC_GRACE_MS = 2000;

let spawner: typeof spawn = spawn;
/** Swap the process spawner in tests; call with no argument to restore it. */
export function setSpawnerForTests(fn?: typeof spawn): void { spawner = fn ?? spawn; }

function scriptPath(script: string): string {
  return join(SCRIPTS_DIR, script);
}

export function augmentedEnv(env: Record<string, string | undefined> = process.env): Record<string, string | undefined> {
  const home = homedir();
  const sep = process.platform === "win32" ? ";" : ":";
  const extra = [join(home, ".bun", "bin"), "/opt/homebrew/bin", join(home, ".local", "bin"), join(home, ".cargo", "bin")];
  const key = Object.keys(env).find((name) => name.toUpperCase() === "PATH") ?? "PATH";
  return { ...env, [key]: `${extra.join(sep)}${sep}${env[key] ?? ""}` };
}

/** Run a Python script through uv, so neither the shebang nor the exec bit matters (Windows has neither). */
export function scriptArgv(script: string, args: string[]): string[] {
  return ["uv", "run", "--quiet", "--script", scriptPath(script), ...args];
}

function isEnvelope(value: unknown): value is Envelope {
  return typeof value === "object" && value !== null && "success" in value && typeof (value as { success: unknown }).success === "boolean";
}

function collect(stream: NodeJS.ReadableStream | null): { text: () => string } {
  let text = "";
  stream?.setEncoding("utf8");
  stream?.on("data", (chunk: string) => { text += chunk; });
  stream?.on("error", () => {});
  return { text: () => text };
}

async function waitExitedUntil(exited: Promise<number>, deadlineAt: number): Promise<number> {
  const remainingMs = Math.max(0, deadlineAt - Date.now());
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([exited, new Promise<number>((resolve) => { timer = setTimeout(() => resolve(-1), remainingMs); })]);
  } finally { clearTimeout(timer); }
}

interface ScriptRun {
  stdout: string;
  stderr: string;
  exitCode: number;
  timedOut: boolean;
  timeoutMs: number;
  argv0: string;
}

/** Cap string leaves so one call cannot swallow the caller's context; records what was cut. */
function finalize(result: ToolRunResult, hint: string): ToolRunResult {
  const { value, truncation } = truncateStructured(result.structuredContent, hint);
  if (!truncation) return result;
  return { isError: result.isError, structuredContent: { ...value, _truncation: truncation } };
}

export function mapScriptOutput(envelope: boolean, run: ScriptRun, truncationHint: string = DEFAULT_TRUNCATION_HINT): ToolRunResult {
  return finalize(mapRawScriptOutput(envelope, run), truncationHint);
}

/**
 * Every failure of an envelope-speaking script reports the same shape.
 *
 * This is not cosmetic: the MCP client validates structuredContent against the
 * declared outputSchema even when isError is set, so a one-off failure shape
 * turns a readable error into a protocol error.
 */
function envelopeFailure(message: string, why: string | null, hint: string | null): ToolRunResult {
  return { isError: true, structuredContent: { error: { message, why, hint } } };
}

function streamTail(run: ScriptRun): string | null {
  const tail = [run.stderr.trim(), run.stdout.trim()].filter(Boolean).join("\n").slice(-800);
  return tail || null;
}

function mapRawScriptOutput(envelope: boolean, run: ScriptRun): ToolRunResult {
  if (run.timedOut) {
    const message = `script '${run.argv0}' timed out after ${run.timeoutMs}ms and was killed`;
    if (envelope) {
      return envelopeFailure(message, streamTail(run), "narrow the request, or the target host may be unreachable");
    }
    return {
      isError: true,
      structuredContent: {
        stdout: run.stdout,
        stderr: run.stderr,
        exit_code: run.exitCode,
        timed_out: true,
        message,
      },
    };
  }

  if (!envelope) {
    return {
      isError: run.exitCode !== 0,
      structuredContent: { stdout: run.stdout, stderr: run.stderr, exit_code: run.exitCode },
    };
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(run.stdout);
  } catch {
    return envelopeFailure(
      `script '${run.argv0}' produced no JSON envelope (exit ${run.exitCode})`,
      streamTail(run),
      "the script likely crashed before emitting output; run it directly to see the traceback",
    );
  }

  if (!isEnvelope(parsed)) {
    return envelopeFailure(
      `script '${run.argv0}' emitted JSON that is not an envelope (exit ${run.exitCode})`,
      streamTail(run),
      "the script must emit {success, data, metadata} or {success: false, error}",
    );
  }

  if (parsed.success) {
    return {
      isError: false,
      structuredContent: { data: parsed.data, metadata: parsed.metadata ?? {} },
    };
  }

  const error = parsed.error ?? {};
  return envelopeFailure(error.message ?? "script reported failure with no error detail", error.why ?? null, error.hint ?? null);
}

export async function runScript(options: RunScriptOptions): Promise<ToolRunResult> {
  const [command, ...rest] = scriptArgv(options.script, options.args);
  const argv0 = scriptPath(options.script);
  const timeoutMs = options.timeoutMs;
  const env = options.env ?? augmentedEnv();
  let proc: ReturnType<typeof spawn>;
  let exited: Promise<number>;
  try {
    proc = spawner(command!, rest, { stdio: ["ignore", "pipe", "pipe"], env: env as NodeJS.ProcessEnv, windowsHide: true });
    exited = new Promise<number>((resolve, reject) => {
      proc.once("error", reject);
      proc.once("close", (code) => resolve(code ?? -1));
    });
    await Promise.race([exited, new Promise((resolve) => proc.once("spawn", resolve))]);
  } catch (error) {
    return envelopeFailure("Could not start the NYCU script", String(error), "Install uv (https://docs.astral.sh/uv/), then try again.");
  }

  const stdout = collect(proc.stdout);
  const stderr = collect(proc.stderr);
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    proc.kill();
  }, timeoutMs);
  const deadlineAt = Date.now() + timeoutMs + EXEC_GRACE_MS;

  try {
    const exitCode = await waitExitedUntil(exited.catch(() => -1), deadlineAt);
    return mapScriptOutput(options.envelope, { stdout: stdout.text(), stderr: stderr.text(), exitCode, timedOut, timeoutMs, argv0 }, options.truncationHint ?? DEFAULT_TRUNCATION_HINT);
  } finally {
    clearTimeout(timer);
  }
}
