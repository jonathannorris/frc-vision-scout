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

// The same for a script's own helpers: a name it calls must be declared somewhere in it, or be the browser's (22 Dec 2026: a
// removed helper broke the Auto page only when a robot was selected).
const BROWSER = new Set("if for while switch catch function return typeof await async new of in super import get set constructor var calc rgba rgb repeat minmax url clamp translate rotate scale min max fetch setTimeout clearTimeout setInterval clearInterval requestAnimationFrame cancelAnimationFrame matchMedia getComputedStyle addEventListener removeEventListener structuredClone queueMicrotask encodeURIComponent decodeURIComponent print parseInt parseFloat isNaN isFinite scrollTo".split(" "));
for (const f of files) test(`${f}: calls only helpers it declares`, () => {
  const s = code(text[f]).replace(/\/\^[^\n]*?\$\//g, "0"), known = (n) => n === "$" || BROWSER.has(n) || n in globalThis || /^[A-Z]\w*(?:Observer|Event)$/.test(n)
    || new RegExp(`(?:function\\*?|class|const|let|var) ${n}\\b|[{,(\\[]\\s*(?:\\w+ as |\\w+: )?${n}\\s*(?=[,})\\]=])|[,;]\\s*${n} = |^\\s*(?:async |static |get |set )*${n}\\([^\\n]*\\) \\{|\\{ ${n}\\(\\) \\{|(?<![\\w.])${n}\\s*=>`, "m").test(s);
  // calls inside plain words of a text are left out: a call has no space before its bracket and is not in a quoted sentence
  const called = new Set([...s.matchAll(/(?<![\w.$"'`\/#-])([A-Za-z_$][\w$]*)\(/g)].map((m) => m[1]));
  assert.deepEqual([...called].filter((n) => !known(n)), []);
});
