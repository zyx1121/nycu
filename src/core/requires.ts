import { accessSync, constants, statSync } from "node:fs";
import { platform } from "node:os";
import { delimiter, join } from "node:path";
import { augmentedEnv } from "./exec.ts";

export interface EvaluateOptions {
  check?: (requirement: string) => Promise<boolean>;
  timeoutMs?: number;
}
const cache = new Map<string, Promise<boolean>>();
export function clearRequirementCache(): void { cache.clear(); }

async function checkRequirement(requirement: string): Promise<boolean> {
  const [kind, value] = requirement.split(":", 2);
  if (!value) return false;
  if (kind === "platform") {
    const forced = process.env.NYCU_FORCE_PLATFORM ?? process.env.UTILS_FORCE_PLATFORM;
    return (forced?.trim() || platform()) === value;
  }
  if (kind === "binary") return which(value);
  return false;
}

/** Whether an executable named `name` is on the augmented PATH. */
export function which(name: string, env: Record<string, string | undefined> = augmentedEnv()): boolean {
  const pathValue = Object.entries(env).find(([key]) => key.toUpperCase() === "PATH")?.[1] ?? "";
  const extensions = process.platform === "win32" ? (env.PATHEXT ?? ".EXE;.CMD;.BAT").split(";") : [""];
  for (const dir of pathValue.split(delimiter)) {
    if (!dir) continue;
    for (const ext of extensions) {
      const candidate = join(dir, name + ext);
      try {
        if (!statSync(candidate).isFile()) continue;
        accessSync(candidate, constants.X_OK);
        return true;
      } catch { /* keep looking */ }
    }
  }
  return false;
}

export async function evaluateRequirements(requirements: string[], options: EvaluateOptions = {}) {
  const results = await Promise.all(requirements.map(requirement => {
    let pending = cache.get(requirement);
    if (!pending) {
      pending = (async () => {
        let timer: ReturnType<typeof setTimeout> | undefined;
        try {
          return await Promise.race([
            Promise.resolve().then(() => (options.check ?? checkRequirement)(requirement)),
            new Promise<boolean>(resolve => { timer = setTimeout(() => resolve(false), options.timeoutMs ?? 4000); }),
          ]);
        } catch { return false; }
        finally { clearTimeout(timer); }
      })();
      cache.set(requirement, pending);
    }
    return pending;
  }));
  const failed = requirements.filter((_, index) => !results[index]);
  return { ok: failed.length === 0, failed };
}
