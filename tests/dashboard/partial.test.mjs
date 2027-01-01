import test from "node:test";
import assert from "node:assert/strict";
import { matchTable } from "../../dashboard/js/pages.js";
import { readFileSync } from "node:fs";

test("the match list marks just the partial replay", () => {
  const row = { label: "Qual 1", t: { id: "2026aa_qm1", teams: {} } };
  const html = () => matchTable([row], {ek: "2026aa"});
  assert.doesNotMatch(html(), /partial-mark/);
  row.t.partial = "view";
  assert.match(html(), /aria-label="Partial video"/);
});
test("the warning is next to playback and documented", () => {
  const read = f => readFileSync(new URL("../../dashboard/" + f, import.meta.url),"utf8");
  assert.match(read("app.html"), /id="partialNote"[^]*?id="videoWrap"/);
  assert.match(read("js/datapage.js"), /<code>partial<\/code>/);
});
