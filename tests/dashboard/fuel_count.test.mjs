// The official fuel count beside ours (dashboard/js/fuelcount.js).
import test from "node:test";
import assert from "node:assert/strict";
import { matchCounts, countsHtml, diffWords, ourCount, skippedNote, countCell, hasCounts, countKey } from "../../dashboard/js/fuelcount.js";

const meta = (r, b) => ({ tba: { red: { hub: { totalCount: 219 } }, blue: { hub: { totalCount: 249 } } }, final: { red_fuel: r, blue_fuel: b } });
const rows = [{ t: { id: "a" } }, { t: { id: "b" } }, { t: null }], figs = { matches: { a: { off: [219, 249], bar: [218, 244] }, b: { off: [30, 40], bar: [30, null] } } };

test("a match: both counts per alliance, and nothing without an official one", () => {
  assert.deepEqual(matchCounts(meta(218, 244)).map((x) => [x.a, x.off, x.ours]), [["red", 219, 218], ["blue", 249, 244]]);
  assert.match(countsHtml(meta(218, null)), /1 fewer[\s\S]*–[\s\S]*not read/);
  assert.deepEqual([countsHtml({ final: { red_fuel: 1, blue_fuel: 2 } }), countsHtml({ tba: null })], ["", ""]);
});
test("the difference in words", () => assert.deepEqual([diffWords(10, 10), diffWords(10, 8), diffWords(10, 11), diffWords(10, null)], ["the same", "2 fewer", "1 more", ""]));
test("the lists: only with the official count in the data", () => {
  assert.deepEqual([hasCounts(rows, figs), hasCounts(rows, { matches: { a: { bar: [1, 2] } } }), hasCounts(rows, null), hasCounts([], figs)], [true, false, false, false]);
  assert.match(countCell(figs.matches.a, 1), /<b>249<\/b><small[^>]*>244</);
  assert.match(countCell(figs.matches.b, 1), /<b>40<\/b><small[^>]*>–</);
  assert.match(countCell(null, 0), /–/);
  assert.match(countKey(rows, figs), /Ours is 2 lower on average\./);
});
test("a video of a play that was replayed: said, not compared", () => {
  const html = countsHtml({ ...meta(300, 333), video_of_replayed_play: true });
  assert.match(html, /played twice.*official score is from the replay/); assert.doesNotMatch(html, /300|219|more/);
  const f = { matches: { a: figs.matches.a, b: { off: [197, 401], bar: [300, 333], video_of_replayed_play: true } } };
  assert.match(countCell(f.matches.b, 0), /<b>197<\/b><small title="the video shows[^"]*">–</);
  assert.match(countKey(rows, f), /Ours is 3 lower on average.*A dash: the video/); assert.match(countKey(rows, figs), /A dash: the score could not be read\./);
  const both = { matches: { a: { off: [10, 20], bar: [9, null] }, b: f.matches.b } }; assert.match(countKey(rows, both), /A dash: the video shows a play that was later replayed, or the score could not be read\./);
  assert.doesNotMatch(countKey([rows[0]], figs), /A dash/);
});
test("the result screen in the video: used where the pipeline used it, and said", () => {
  const S = (red, blue) => ({ ...meta(210, 240), results_screen: { red, blue } }), ok = (n) => ({ auto: 20, teleop: n - 20, bar: n - 9, added: 9 });
  assert.deepEqual(matchCounts(S(ok(219), ok(249))).map((x) => [x.ours, x.screen]), [[219, true], [249, true]]);
  assert.match(countsHtml(S(ok(219), ok(249))), /same as the official count\. They are read from the result screen/); assert.doesNotMatch(countsHtml(S(ok(219), ok(249))), /<table|<h2/, "short when both agree"); assert.match(countsHtml(S(ok(219), ok(250))), /<table[\s\S]*read from the result screen/); assert.doesNotMatch(countsHtml(S(ok(219), ok(249))), /buzzer/);
  assert.deepEqual(ourCount(S(ok(219), { ...ok(400), why: "too many" }), "blue"), { n: 240, screen: false });
  assert.match(countsHtml(S(ok(219), { ...ok(400), why: "too many" })), /stops at the buzzer/);
  assert.deepEqual(ourCount({ ...meta(210, 240), results_screen: { why: "no results screen in the video" } }, "red"), { n: 210, screen: false });
  assert.deepEqual(ourCount({ ...S(ok(219), ok(249)), final: { red_fuel: 210, blue_fuel: null } }, "blue"), { n: 249, screen: true }, "the bar unread at the end, the screen read");
  const lost = countsHtml(meta(null, null)); assert.match(lost, /could not be read to the end/); assert.doesNotMatch(lost, /null|NaN|>0</);
});
test("a recording that skips the end of the match: said from 2 seconds, not for a bar that stood still", () => {
  const W = (s, red = 17, more = {}) => ({ match_window: { bar: { clock_vs_video_s: s, blind_s: 0 }, closing: { red: { balls: red }, blue: { balls: 0 } }, ...more } });
  assert.match(skippedNote(W(12.2)), /about the last 12 seconds of this match\. The score bar still gives each alliance's total.*most of that fuel is split between the robots by estimate\.$/);
  assert.equal(skippedNote(W(8.8, 0)), "The recording skips about the last 9 seconds of this match.", "no fuel came in those seconds");
  assert.match(skippedNote(W(2.3)), /last 2 seconds/);
  assert.deepEqual([W(1.5), W(-5), W(0), W(null), W(12.2, 17, { applied: false }), {}, { match_window: { bar: null } }].map(skippedNote), ["", "", "", "", "", "", ""]);
});
test("a match that names its gaps itself (meta.clock_gaps): its sentences, and not ours", () => {
  const old = { match_window: { bar: { clock_vs_video_s: 12.2 }, closing: { red: { balls: 17 } } } };
  const a = { note: "39 seconds are missing from the recording (clock 2:09 to 1:30). The 45 red and 50 blue fuel scored in that time is not given to any robot." }, b = { note: "12 seconds are missing from the recording (clock 0:12 to 0:00)." };
  assert.equal(skippedNote({ ...old, clock_gaps: [a] }), a.note);
  assert.equal(skippedNote({ clock_gaps: [a, b] }), `${a.note} ${b.note}`);
  for (const g of [[], null, [{}]]) assert.match(skippedNote({ ...old, clock_gaps: g }), /skips about the last 12 seconds/);
});
