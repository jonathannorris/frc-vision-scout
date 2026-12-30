// The words a visitor reads: robots score and pass; they do not shoot, fire or launch, and what they score is fuel, not balls (the
// owner's rules, 22 Dec 2026). Names in the
// code and in the data keep their old words. The 3D replay
// (js/replay3d/) has its own test at the end.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";

const dir = new URL("../../dashboard/", import.meta.url), BAD = /\b(shots?|shoot(?:s|ing|er)?|fired|firing|launch(?:es|ed|ing)?)\b/i;
const clean = (s) => s.replace(/<!--[\s\S]*?-->/g, " ").replace(/<style[\s\S]*?<\/style>/g, " ");
for (const f of ["index.html", "app.html"]) test(`${f}: no shooting words`, () => {
  const s = clean(fs.readFileSync(new URL(f, dir), "utf8")), said = [...s.matchAll(/>([^<>]+)</g), ...s.matchAll(/(?:aria-label|title|alt|placeholder|content)="([^"]*)"/g)].map((m) => m[1]);
  assert.deepEqual(said.filter((t) => BAD.test(t)).map((t) => t.trim().slice(0, 120)), []);
});
// The pages about the project that readers see. Code spans, code blocks other than drawings, links' targets and picture files are names.
const prose = (s) => clean(s).replace(/```(?!mermaid)[\s\S]*?```/g, " ").replace(/`[^`\n]*`/g, " ").replace(/\]\([^)]*\)/g, "]").replace(/https?:\/\/\S+/g, " ").replace(/src="[^"]*"/g, " ").replace(/\b\w+\.py\b/g, " ");
for (const f of ["README.md", "docs/status.md", "docs/architecture.md", "docs/architecture/index.html"]) test(`${f}: no shooting words`, () => {
  const out = prose(fs.readFileSync(new URL(`../../${f}`, import.meta.url), "utf8")).split(/\n|(?<=[.;])\s/).filter((t) => BAD.test(t));
  assert.deepEqual(out.map((t) => t.trim().slice(0, 160)), []);
});
test("scripts: no shooting words in the texts they show", () => {
  const out = [];
  for (const f of fs.readdirSync(new URL("js/", dir)).filter((n) => n.endsWith(".js"))) {
    const s = fs.readFileSync(new URL(`js/${f}`, dir), "utf8").replace(/^\s*\/\/.*$/gm, "").replace(/\s\/\/ .*$/gm, "").replace(/\/\*[\s\S]*?\*\//g, "");
    // a text: words with a space between them, in quotes or a template, outside ${...}
    for (const m of s.replace(/\$\{[^{}]*\}/g, "#").matchAll(/(["'`>])((?:(?!\1)[^<>\n"`{}=;()])*\s(?:(?!\1)[^<>\n"`{}=;()])*)/g)) if (BAD.test(m[2]) && !/\.\w+ |&&|\?\?/.test(m[2])) out.push(`${f}: ${m[2].trim().slice(0, 120)}`);
  }
  assert.deepEqual(out, []);
});
test("3D replay: no shooting words and no balls in the texts it shows", () => {
  const s = fs.readFileSync(new URL("../../replay3d/js/replay.js", import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "").replace(/\s\/\/ .*$/gm, "");
  // the text between tags, and every quoted or template text with a space or capitals in it, outside ${...}
  const said = [...s.matchAll(/>([^<>`]+)</g), ...s.replace(/\$\{[^{}]*\}/g, "#").matchAll(/"([^"\n]*)"|`([^`<\n]*)`/g)].map((m) => m[1] ?? m[2]);
  const shown = said.filter((t) => /[A-Za-z]\S* \S|^[A-Z ]{4,}$/.test(t) && !/[;=]|&&/.test(t) && !/^(replay3d:|\[perf\]|work )/.test(t));   // not what goes to the console
  assert.ok(shown.some((t) => t.includes("Scoring attempts and passes")), "the texts were found");
  assert.deepEqual(shown.filter((t) => BAD.test(t) || /\bballs?\b/i.test(t)).map((t) => t.trim().slice(0, 120)), []);
});

for (const f of ["README.md", "docs/status.md", "docs/architecture.md", "docs/architecture/index.html"]) test(`${f}: says fuel, not balls`, () => {
  const out = prose(fs.readFileSync(new URL(`../../${f}`, import.meta.url), "utf8")).split(/\n|(?<=[.;])\s/).filter((t) => /\bballs?\b/i.test(t));
  assert.deepEqual(out.map((t) => t.trim().slice(0, 160)), []);
});
test("the site's pages and scripts say fuel, not balls", () => {
  const out = [], BALL = /\bballs?\b/i;
  for (const f of ["index.html", "app.html"]) {
    const s = clean(fs.readFileSync(new URL(f, dir), "utf8"));
    for (const m of [...s.matchAll(/>([^<>]+)</g), ...s.matchAll(/(?:aria-label|title|alt|placeholder|content)="([^"]*)"/g)]) if (BALL.test(m[1])) out.push(`${f}: ${m[1].trim().slice(0, 120)}`);
  }
  for (const f of fs.readdirSync(new URL("js/", dir)).filter((n) => n.endsWith(".js"))) {
    const s = fs.readFileSync(new URL(`js/${f}`, dir), "utf8").replace(/^\s*\/\/.*$/gm, "").replace(/\s\/\/ .*$/gm, "").replace(/\/\*[\s\S]*?\*\//g, "").replace(/new Error\([^)]*\)/g, "");
    for (const m of s.replace(/\$\{[^{}]*\}/g, "#").matchAll(/(["'`>])((?:(?!\1)[^<>\n"`{}=;()])*\s(?:(?!\1)[^<>\n"`{}=;()])*)/g)) if (BALL.test(m[2]) && !/\.\w+ |&&|\?\?/.test(m[2])) out.push(`${f}: ${m[2].trim().slice(0, 120)}`);
  }
  assert.deepEqual(out, []);
});
