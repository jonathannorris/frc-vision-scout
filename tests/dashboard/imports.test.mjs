// Every name a page script takes from another of our scripts is imported there. Without a build step nothing else says so
// before the page is opened (22 Dec 2026: a dropped import broke the match page while the event page worked).
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";

const dir = new URL("../../dashboard/js/", import.meta.url), files = fs.readdirSync(dir).filter((f) => f.endsWith(".js"));
const text = Object.fromEntries(files.map((f) => [f, fs.readFileSync(new URL(f, dir), "utf8")]));
const code = (s) => s.replace(/^\s*\/\/.*$/gm, "").replace(/\s\/\/ .*$/gm, "");
const exported = new Set(files.flatMap((f) => [...text[f].matchAll(/^export (?:async )?(?:function|class) (\w+)/gm)].map((m) => m[1])));

for (const f of files) test(`${f}: calls only what it has`, () => {
  const s = code(text[f]);
  const missing = [...exported].filter((n) => new RegExp(`(?<![\\w.$"'\`/-])${n}\\(`).test(s)
    && !new RegExp(`(?:function|class|const|let) ${n}\\b|[{,]\\s*(?:\\w+ as )?${n}\\s*(?=[,}=])|^\\s*(?:async |static )*${n}\\([^)]*\\) \\{|[(,]\\s*${n}\\s*[,)=]`, "m").test(s));
  assert.deepEqual(missing, []);
});
