// Scoring attempts, and season files from before and after the re-match of December 2026 (js/data.js attemptsOf, js/stats.js,
// js/home.js behind, js/seasonnumbers.js countedIn, js/teampage.js averageAt, js/eventcharts.js teamGames).
import test from "node:test";
import assert from "node:assert/strict";
import { attemptsOf, doubtShort, doubtText, doubtWhy, idMark, teamText, PASS_NOTE, SLOTS, shootingAt, shootingKept, isHidden, hiddenSay, throwsNote } from "../../dashboard/js/data.js";
import { behind } from "../../dashboard/js/home.js";
import { countedIn, seasonFigures } from "../../dashboard/js/seasonnumbers.js";
import { allianceTotal, compareHtml, compareNote, scoutingTable, cameraNote, robotDetail } from "../../dashboard/js/stats.js";
import { averageAt } from "../../dashboard/js/teampage.js";
import { teamGames, strips } from "../../dashboard/js/eventcharts.js";

const meta = (launches) => ({ id: "2026x_qm1", robots: Object.fromEntries(SLOTS.map((s, i) => [s, { slot: s, team: String(100 + i), alliance: s[0] === "R" ? "red" : "blue" }])),
  tables: { scouting_summary: SLOTS.map((slot) => ({ slot, total_fuel_est: 50, total_fuel_low: 40, total_fuel_high: 60, auto_fuel_est: 5, auto_fuel_low: 4, auto_fuel_high: 6, distance_m: 100 })), robot_summary: [], ...(launches ? { robot_launches: launches } : {}) } });
const row = (slot, shots, o = {}) => ({ slot, period: "total", source: "alliance_view", shots, shots_low: shots && shots - 5, shots_high: shots && shots + 9, ...o });
const figs = (pass) => ({ get: () => ({ pass_own: pass, def_s: 3 }) });

test("attempts of a robot: the total row alone, null where not counted, a floor where too few were seen", () => {
  const m = meta([row("R1", 60), { ...row("R1", 60), period: "teleop" }, row("R2", null, { source: "none" }), row("R3", 12, { attempts_low: true })]);
  assert.deepEqual(attemptsOf(m, "R1"), { n: 60, lo: 55, hi: 69, few: false });
  assert.equal(attemptsOf(m, "R2"), null);
  assert.equal(attemptsOf(m, "R3").few, true);
  assert.equal(attemptsOf(meta(), "R1"), null);
});
test("the comparison: attempts and passes are columns only where they exist, and the notes say only what is there", () => {
  const old = compareHtml(meta(), figs(4), "R1"), m = meta([row("R1", 60), row("R3", 12, { attempts_low: true })]), now = compareHtml(m, figs(null), "R1");
  assert.match(old, /<span[^>]*>Passes<\/span>/); assert.doesNotMatch(old, /<span[^>]*>Attempts<\/span>/); assert.match(compareNote(meta(), figs(4)), new RegExp(PASS_NOTE));
  assert.match(now, /<span[^>]*>Attempts<\/span>/); assert.doesNotMatch(now, /<span[^>]*>Passes<\/span>/); assert.doesNotMatch(compareNote(m, figs(null)), /Passes/);
  assert.match(now, /at least <\/span>12<small>\+/); assert.match(now, /title="not counted"/);
  assert.match(compareNote(m, figs(null)), /at least that many.*A dash: not counted/);
});
test("an alliance's total: what in it no robot above has, so that the rows add up to it", () => {
  const T = (o) => { const m = meta(); m.tables.alliance_fuel = [{ alliance: "red", period: "auto", counter_balls: 5 }, { alliance: "red", period: "total", counter_balls: 170, robots_est: 150, human_player: 11, unattributed: 9, ...o }]; return m; };
  const words = (m) => { const t = allianceTotal(m, "red"); return [t.n, t.why.replace(/<[^>]+>/g, "")]; };
  assert.deepEqual(words(T()), [170, "with human player 11, not known 9"]);
  assert.deepEqual(words(T({ counter_balls: 150, human_player: 0, unattributed: 0 })), [150, ""], "nothing to explain");
  const doubt = T({ robots_in_doubt: 50 }); doubt.robots.R3.doubtful = true;
  assert.deepEqual(words(doubt), [170, "with robot left out 50, human player 11, not known 9"]);
  assert.deepEqual(words(T({ counter_balls: null, human_player: null, unattributed: null })), [null, "Not known"]);
  const dark = T(); for (const r of dark.tables.scouting_summary) r.total_fuel_est = null;
  assert.deepEqual(words(dark), [170, "Not known which robot scored how much"]);
  assert.equal(allianceTotal(T(), "blue"), null);
  const html = compareHtml(T({ counter_balls: null }), figs(4), "R1");
  assert.equal(html.split('class="r tot').length - 1, 1); assert.doesNotMatch(html, />null|undefined/);
  assert.ok(html.indexOf("R3") < html.indexOf('class="r tot') && html.indexOf('class="r tot') < html.indexOf('data-slot="B1"'), "under its own three");
});
test("the matches behind a number, from season files of both ages", () => {
  assert.equal(behind({ n: 12, pass_n: 9, dead_n: 12, extras_n: 0 }, "dead_s"), 12);
  assert.equal(behind({ n: 12, pass_n: 9, dead_n: 12, extras_n: 0 }, "pass_own"), 9);
  assert.deepEqual(["dist_m", "spd_p95"].map((k) => behind({ n: 12, extras_n: 0, dist_n: 5 }, k)), [5, 12]); // a file without the count: not "0 of 12"
  assert.equal(behind({ n: 12, extras_n: 7 }, "dead_s"), 7);
  const t = { season: { n: 9 }, events: { a: { n: 4, dead_s: 2, dead_n: 4, extras_n: 0 }, b: { n: 4, dead_s: 8, dead_n: 1, extras_n: 0 }, c: { n: 1 } } };
  assert.equal(averageAt(t, ["a", "b"]).dead_s, (2 * 4 + 8) / 5);
});
test("the season's text: passes and dead time from the new fields, from the old ones, or left out", () => {
  const old = { matches: 10, extras: { matches: 8, robot_slots: 48, passes_own: 100, dead_s: 480 } }, now = { matches: 10, extras: { matches: 0 }, attempts: { robots: 6, n: 600, few: 1 }, dead: { matches: 10, robots: 60, s: 600 } };
  assert.deepEqual(countedIn(old, "passes"), { matches: 8, robots: 48, n: 100 }); assert.equal(countedIn(old, "attempts"), null); assert.equal(countedIn(now, "passes"), null);
  assert.match(seasonFigures(old), /100 passes.*in the 8 matches checked/); assert.match(seasonFigures(old), /Dead time of about 10/);
  assert.match(seasonFigures(now), /About 100 scoring attempts per robot/); assert.doesNotMatch(seasonFigures(now), /passes to/); assert.match(seasonFigures(now), /Dead time of about 10/);
});
test("an event's charts leave out a match where too few attempts were seen", () => {
  const rows = [1, 2].map((i) => ({ t: { id: `m${i}`, teams: { R1: "7" } }, label: `Q${i}`, playoff: false })), f = { matches: {}, get: (id) => ({ fuel: 9, att: id === "m1" ? 40 : 3, att_few: id === "m1" ? 0 : 1 }) };
  const g = teamGames(rows, f);
  assert.deepEqual(g.get("7").map((x) => [x.att, x.attMin]), [[40, undefined], [null, 3]]);
  assert.equal(strips(g, "att").list[0].avg, 40);
});
test("the comparison on a phone: the distance goes first, the passes only when all seven columns are there", () => {
  const cls = ([f, launches]) => compareHtml(meta(launches), { get: () => ({ def_s: 2, ...f }) }, "R1").match(/class="(rb-cmp[^"]*)"/)[1];
  assert.deepEqual([[{}], [{ defd_s: 1, pass_own: 3 }], [{ defd_s: 1, pass_own: 3 }, [row("R1", 60)]]].map(cls), ["rb-cmp", "rb-cmp many", "rb-cmp many most"]);
});
test("the match's full table has what a phone leaves out of the comparison", () => {
  const heads = (figs) => [...scoutingTable(meta(), figs).split("</table>")[0].matchAll(/<th(?: [^>]*)?>([^<]*)/g)].map((m) => m[1]).slice(8);
  assert.deepEqual([heads({ get: () => ({ pass_own: 3, def_s: 2, defd_s: 1 }) }), heads({ get: () => ({ def_s: 2 }) }), heads(null)], [["Passes", "Defence s", "Defended s"], ["Defence s"], []]);
});
test("one camera only: said from the match's own data, about the attempts only where there are none", () => {
  const cam = (broadcast, note, launches) => cameraNote({ ...meta(launches), broadcast, alliance_views: { note } }), without = "layout without alliance views", full = { bar: "small", end_views: false, field_y0: 250 };
  assert.equal(cam(full, without), "One camera only: scoring attempts could not be counted, and robots behind the hub can be out of sight.");
  assert.equal(cam({ ...full, bar: "large_full_top" }, without, [row("R1", 60)]), "One camera only: robots behind the hub can be out of sight.");
  // close views, but nothing counted: at St. Louis, Hartford and Durham (NH), and in single matches elsewhere; with one robot counted there is no note
  const views = [[{ bar: "small_top", end_views: false }, undefined], [{ bar: "large", end_views: true }, without]], not = "Scoring attempts were not counted in this match.";
  assert.deepEqual(views.map(([b, n]) => cam(b, n)), [not, not]); assert.deepEqual(views.map(([b, n]) => cam(b, n, [row("R1", 60)])), ["", ""]);
  assert.deepEqual([cam(null, undefined), cameraNote(meta())], ["", ""]); // nothing known of the cameras
});
test("a possible no-show: one robot by itself, or an alliance in which it cannot be told which", () => {
  const m = (...d) => ({ robots: Object.fromEntries(SLOTS.map((s) => [s, { doubtful: d.includes(s) }])) });
  assert.deepEqual([doubtShort(m("R2"), "R2"), doubtShort(m("R1", "B1", "B2"), "B1")], Array(2).fill("May not have played: numbers left out"));
  const all = m("B1", "B2", "B3", "R1");
  assert.deepEqual(["B1", "B2", "B3", "R1"].map((s) => doubtShort(all, s)), ["One of these three may not have played", "Numbers left out", "Numbers left out", "May not have played: numbers left out"]);
  assert.equal(doubtShort(all, "B3", true), "One of these three may not have played");
});
test("a match whose scoreboard broke: dashes from then on, no zeros, and the auto kept", () => {
  const m = meta(), per = (period, o) => ({ slot: "R1", period, ...o }), gone = { fuel_est: null, fuel_low: null, fuel_high: null, fuel_not_known: true };
  Object.assign(m, { events: {}, hub_active_by_period: {}, tables: { ...m.tables, robot_fuel: [per("auto", { fuel_est: 7, fuel_low: 5, fuel_high: 9 }), per("shift1", gone), per("total", gone)] } });
  Object.assign(m.tables.scouting_summary[0], { total_fuel_est: null, total_fuel_low: null, total_fuel_high: null, auto_fuel_est: 7, share_of_alliance_fuel: null, fuel_not_known: true });
  const html = robotDetail(m, "R1", "heat"), n = [...html.matchAll(/<b>([^<]*)<\/b><span class="pl">/g)].map((x) => x[1]);
  assert.match(html, /Its fuel is not known: the scoreboard in the video broke\. In auto it scored about <b>7<\/b>\./); assert.doesNotMatch(html, /null|NaN|undefined/);
  assert.equal(n[0], "7"); assert.ok(n.length > 1 && n.slice(1).every((x) => x === "–"), n.join());
});
test("a part of the match the broadcast did not show: dashes, no zeros, and no word of a broken scoreboard (not_shown.py)", () => {
  const m = meta(), gone = { fuel_est: null, fuel_low: null, fuel_high: null, fuel_not_known: true, not_shown: true }, per = (period, o) => ({ slot: "R1", period, ...o });
  Object.assign(m, { events: {}, hub_active_by_period: {}, not_shown: { periods: ["auto"] }, tables: { ...m.tables, robot_fuel: [per("auto", gone), per("shift1", { fuel_est: 3, fuel_low: 2, fuel_high: 4 }), per("shift2", { fuel_est: 0, fuel_low: 0, fuel_high: 1 }), per("total", gone)] } });
  for (const t of ["scouting_summary", "robot_summary"]) for (const r of m.tables[t] || []) for (const k of Object.keys(r)) if (!["slot", "team", "alliance", "detected_frac"].includes(k)) r[k] = null;
  const html = robotDetail(m, "R1", "heat"), n = [...html.matchAll(/<b>([^<]*)<\/b><span class="pl">/g)].map((x) => x[1]);
  assert.deepEqual(n.slice(0, 3), ["–", "3", "0"]);
  for (const h of [html, compareHtml(m, figs(null), "R1"), scoutingTable(m, figs(null))]) assert.doesNotMatch(h, /scoreboard|null|NaN|undefined/);
});
test("fuel by shift where the shifts were not all read: no made-up zeros", () => {
  const per = (period, n) => ({ slot: "R1", period, fuel_est: n, fuel_low: n, fuel_high: n });
  const show = (rows) => { const m = meta(); Object.assign(m, { events: {}, hub_active_by_period: {}, tables: { ...m.tables, robot_fuel: rows } });
    return [...robotDetail(m, "R1", "heat").matchAll(/<b>([^<]*)<\/b><span class="pl">.*?<em>([^<]*)<\/em>/g)].map((x) => `${x[2]} ${x[1]}`); };
  assert.deepEqual(show([per("auto", 17), per("teleop", 134), per("total", 151)]), ["Auto 17", "Teleop 134"]);
  const l = show([per("auto", 12), per("shift1", 0), per("shift2", 3), per("shift4", 1), per("shift5", 0), per("shift6", 0), per("total", 16)]);
  assert.equal(l.length, 7); assert.equal(l[2], "Shift 1 3"); assert.equal(l[3], "Shift 2 –"); assert.equal(l[5], "Shift 4 0");
});
test("a robot known to have been on the field, but hidden, is not said to have maybe not played", () => {
  const m = { robots: Object.fromEntries(SLOTS.map((s, i) => [s, { team: String(100 + i), alliance: s[0] === "R" ? "red" : "blue", doubtful: s === "R3" || s === "B1" }])) };
  m.robots.R3.doubt_note = "On the field, but it stood hidden behind the hub all match, as far as the video shows. Its numbers are left out.";
  m.robots.B1.doubt_note = "May not have played: it is never seen, but a robot standing hidden behind the hub can't be ruled out. Its numbers are left out.";
  for (const t of [doubtShort(m, "R3"), doubtShort(m, "R3", true), doubtWhy(m, "R3").note, idMark(m, "R3"), teamText(m, "R3")]) { assert.match(t, /on the field/i); assert.doesNotMatch(t, /may not have played/i); }
  for (const t of [doubtShort(m, "B1"), doubtWhy(m, "B1").note, idMark(m, "B1"), teamText(m, "B1")]) assert.match(t, /may not have played/i);
});
test("no scoring or passing is shown for a robot whose numbers are left out", () => {
  const fr = { R1: "011", R2: "110" }, m = meta(); assert.deepEqual(shootingKept(fr, m), fr); assert.equal(shootingKept(undefined, m), null);
  m.robots.R1.doubtful = true; const shooting = shootingKept(fr, m); assert.deepEqual(shooting, { R2: "110" });
  assert.equal(shootingAt({ shooting }, "R1", 1), false); assert.equal(shootingAt({ shooting }, "R2", 1), true);
});
test("a hidden robot: the export's own field, or the note's first words in older files", () => {
  const doubt = (o) => ({ team: "1", doubtful: true, doubt_note: "Its numbers are left out.", ...o });
  assert.equal(isHidden(doubt({ hidden: true })), true); assert.equal(isHidden(doubt({ doubt_note: "On the field, but hidden." })), true);
  assert.equal(isHidden(doubt({})), false); assert.equal(isHidden({ team: "1", hidden: true }), false);
  const m = meta(); Object.assign(m.robots.R1, doubt({ hidden: true })); assert.match(doubtShort(m, "R1"), /^On the field, but out of sight/);
  const r = doubt({ doubt_note: "On the field, but it stood tilted on the near blue bump and was mostly not recognised. Its numbers are left out." });
  assert.equal(doubtText(r), "on the field, but mostly not recognised"); assert.equal(hiddenSay(r), "was on the field, but mostly not recognised.");
  assert.equal(hiddenSay(doubt({ hidden: true })), "was hidden from the camera.");
  const two = doubt({ hidden: true, doubt_note: "On the field. The fuel of 1 and 2 cannot be told apart in this match: 1 stood in front of 2 while it scored. Their numbers are left out." });
  assert.equal(doubtText(two), "on the field, but its fuel cannot be told from a partner's"); assert.equal(hiddenSay(two), "was on the field, but its fuel cannot be told from a partner's.");
  // the same where only a part of the match cannot be divided (2026mabos_qm74, 125 and 5962)
  const part = doubt({ hidden: true, doubt_note: "On the field. In autonomous 84 of the alliance's 93 fuel cannot be shared between 1 and 2: both scored at the same time. Their numbers are left out." });
  assert.equal(doubtText(part), "on the field, but its fuel cannot be told from a partner's");
  // one robot whose own fuel could not be counted, though it was in full view (2026casnv_qm16, 254)
  const own = doubt({ hidden: true, doubt_note: "On the field. It scored most of its alliance's 93 fuel in autonomous, but 89 of them could not be counted for it. Its numbers are left out." });
  assert.equal(doubtText(own), "on the field, but part of its auto fuel could not be counted"); assert.equal(hiddenSay(own), "was on the field, but part of its auto fuel could not be counted.");
  // the scoring attempts of the whole match, not only of autonomous (2026wasam_qm39, 2046; 2026nhbed_qm47, 3467)
  const tries = doubt({ hidden: true, doubt_note: "On the field, but it scored near the far wall behind the score graphic, so its scoring attempts could not be counted for it." });
  assert.equal(doubtText(tries), "on the field, but its scoring attempts could not be counted"); assert.equal(hiddenSay(tries), "was on the field, but its scoring attempts could not be counted.");
  m.robots.R1.doubt_note = "On the field, but it tipped over about 11 seconds in and lay on its side to the end. Its numbers are left out.";
  assert.equal(doubtShort(m, "R1"), "On the field, but tipped over: numbers left out"); assert.equal(doubtText(m.robots.R1), "on the field, but tipped over");
});
test("human player throws no camera shows: the export's sentence with the notes, nothing without the field", () => {
  const m = meta(), say = "No camera shows the red human player's throws here."; assert.equal(throwsNote(m), "");
  const before = compareNote(m, figs(4)); m.human_throws_not_shown = { red: say };
  assert.equal(throwsNote(m), say); assert.equal(compareNote(m, figs(4)), `${before} ${say}`);
});
test("human player throws, older exports: the list in index.json with the sentence from its notes; the match's own field first", () => {
  const m = meta(), ix = (list, notes = { human_throws_not_shown: "Not shown: {alliance}, so {alliance} is high." }) => ({ notes, matches: [{ id: m.id, human_throws_not_shown: list }] });
  assert.equal(throwsNote(m, ix(["blue"])), "Not shown: blue, so blue is high.");
  assert.equal(throwsNote(m, ix(["blue", "red"])), "Not shown: red, so red is high. Not shown: blue, so blue is high.");
  for (const none of [null, ix(undefined), ix(["green"]), { matches: [] }]) assert.equal(throwsNote(m, none), "");
  assert.equal(throwsNote(m, { ...ix(["red"]), notes: undefined }), "");
  m.human_throws_not_shown = { red: "Own words." }; assert.equal(throwsNote(m, ix(["red"])), "Own words.");
  m.human_throws_partly_shown = { blue: "Part of blue." }; assert.equal(throwsNote(m, ix([])), "Own words. Part of blue.");
});

test("the same note for both human players is said once", () => {
  const at = { id: "2026arc_qm38", notes: { human_throws_not_shown: "No camera shows the {alliance} human player's throws here, so each {alliance} robot's auto fuel is probably too high, often by 2 to 3." } };
  const ix = (list) => ({ matches: [{ id: at.id, human_throws_not_shown: list }], notes: at.notes });
  assert.equal(throwsNote({ id: at.id }, ix(["red", "blue"])), "No camera shows either human player's throws here, so each robot's auto fuel is probably too high, often by 2 to 3.");
  assert.equal(throwsNote({ id: at.id }, ix(["blue"])), "No camera shows the blue human player's throws here, so each blue robot's auto fuel is probably too high, often by 2 to 3.");
  const part = (a) => `The camera shows only part of the ${a} human player's throws here: people may have scored more than shown, and ${a} robots' auto fuel may be a little too high.`;
  assert.equal(throwsNote({ id: at.id, human_throws_partly_shown: { red: part("red"), blue: part("blue") } }, null),
    "The camera shows only part of either human player's throws here: people may have scored more than shown, and robots' auto fuel may be a little too high.");
  const none = "No camera shows the red human player's throws here.";      // two different sentences stay two
  assert.equal(throwsNote({ id: at.id, human_throws_not_shown: { red: none }, human_throws_partly_shown: { blue: part("blue") } }, null), `${none} ${part("blue")}`);
});
