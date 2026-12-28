// The page for an event, team, match or address that is not here (js/missing.js).
import test from "node:test";
import assert from "node:assert/strict";
import { missingWords, robotAt } from "../../dashboard/js/missing.js";

test("the words for each kind; what was asked for is written as text, not as HTML", () => {
  assert.equal(missingWords("event", "2026nytr")[0], "We're still working on this one");
  assert.match(missingWords("event", "2026nytr")[1], /2026nytr.*thebluealliance\.com\/event\/2026nytr/);
  assert.doesNotMatch(missingWords("event", "foo")[1], /href/); // not an event key: no link made of it
  assert.match(missingWords("team", "61099")[1], /team\/61099/); assert.doesNotMatch(missingWords("team", "abc")[1], /href/);
  assert.match(missingWords("match", "2026onnob_qm999", { key: "2026onnob", name: "North Bay" })[1], /\/event\/2026onnob\/matches/);
  for (const kind of ["event", "team", "match"]) assert.doesNotMatch(missingWords(kind, "<img src=x>")[1], /<img/);
  for (const kind of ["event", "team", "match", "page"]) assert.doesNotMatch(missingWords(kind, undefined).join(" "), /undefined|null/);
});
test("the robot is always where the box has just been, and looks after it", () => {
  assert.deepEqual([robotAt(1).x, robotAt(1).y], [54, 54]); assert.ok(Math.abs(robotAt(1).turn) < 10); // the box went right
  for (let i = 0; i < 6; i++) { const a = robotAt(i), b = robotAt(i + 1); assert.ok(Math.hypot(a.x - b.x, a.y - b.y) > 60, `stop ${i}: clear of the box`); }
});
