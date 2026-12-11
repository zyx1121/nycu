import { z } from "zod";
import { pushFlag, pushPos } from "../core/argv.ts";
import { scriptTool, type ToolboxTool } from "../core/tool.ts";

const script = "library.py";
/** Search is public; the account rides the portal SSO layer into Primo. */
const requires: string[] = [];
const envelope = true;
const timeoutMs = 120000;

export const libraryTools: ToolboxTool[] = [
  scriptTool({
    name: "library_search",
    description: "Use to find a book, thesis, e-book or article in the NYCU library (圖書館); returns each hit's title, authors, year, type, publisher, ISBN, availability, shelf location with call number, whether it is online, and a link. No login.",
    inputSchema: {
      query: z.string().min(1).describe("Words, a title, an author or an ISBN."),
      limit: z.number().int().min(1).max(50).optional().describe("Hits to return. Default: 10."),
      local_only: z.boolean().optional().describe("Only what NYCU holds, not the article index. Default: false."),
    },
    annotations: { readOnlyHint: true, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: (input) => {
      const argv = ["search"];
      pushPos(argv, input.query);
      pushFlag(argv, "--limit", input.limit);
      pushFlag(argv, "--local", input.local_only);
      return argv;
    },
  }),
  scriptTool({
    name: "library_get_account",
    description: "Use to check the student's library account (借閱紀錄); returns current loans with due dates, requests (holds), fines and blocks.",
    inputSchema: {},
    annotations: { readOnlyHint: true, openWorldHint: true },
    script,
    requires,
    envelope,
    timeoutMs,
    buildArgs: () => ["account"],
  }),
];
