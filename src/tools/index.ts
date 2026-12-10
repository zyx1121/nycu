import { e3pTools } from "./e3p.ts";
import { nycuTools } from "./nycu.ts";
import { parttimeTools } from "./parttime.ts";
import { paymentsTools } from "./payments.ts";
import { salaryTools } from "./salary.ts";
import { timetableTools } from "./timetable.ts";
export const allTools = [...e3pTools, ...nycuTools, ...paymentsTools, ...salaryTools, ...parttimeTools, ...timetableTools];
