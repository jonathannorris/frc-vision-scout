// dashboard/robots.txt: valid under RFC 9309, blocks nothing, and names no unlisted page
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";

const text = fs.readFileSync(new URL("../../dashboard/robots.txt", import.meta.url), "utf8");
const rules = text.split("\n").map((l) => l.replace(/#.*/, "").trim()).filter(Boolean)
  .map((l) => { const i = l.indexOf(":"); return [l.slice(0, i).trim().toLowerCase(), l.slice(i + 1).trim()]; });

test("one group for every crawler, starting with its User-agent line", () => {
  assert.deepEqual(rules, [["user-agent", "*"], ["allow", "/"]]);
});

test("the unlisted review page is not given away", () => {
  assert.doesNotMatch(text, /review/i);
});
