import { z } from "zod";
import { pushFlag, pushPos } from "../core/argv.ts";
import { scriptTool, type ToolboxTool } from "../core/tool.ts";

const script = "phonebook.py";
/** Public directory: no login, no portal secrets. */
const requires: string[] = [];
const envelope = true;
const timeoutMs = 60000;

export const phonebookTools: ToolboxTool[] = [
  scriptTool({
    name: "phonebook_search",
    description: "Use to find an NYCU office or staff phone number; returns matching units with campus, extension, direct line, fax and website, and their listed staff with title and extension.",
    inputSchema: {
      query: z.string().min(1).describe("Unit, person or keyword, e.g. 教務處, 註冊 or a staff name. Matches the directory's own unit names, such as 註冊一組."),
      by: z.enum(["unit", "person", "keyword"]).optional().describe("What the query names. Default: keyword."),
      limit: z.number().int().positive().optional().describe("Maximum units. Default: 20."),
    },
    annotations: { readOnlyHint: true, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["search"];
      pushFlag(argv, "--by", input.by);
      pushFlag(argv, "--limit", input.limit);
      // "--" keeps a query that starts with a dash from reading as an option.
      argv.push("--");
      pushPos(argv, input.query);
      return argv;
    },
  }),
];
