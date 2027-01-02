// The processing queue (dashboard/js/queue.js, queuepage.js): the stage words, the places in line, the search, and that index.json wins over queue.json.
import test from "node:test"; import assert from "node:assert/strict";
import { findQueued, infoOf, lineOf, nth, readQueue, shortName, STAGE, stageSay, stageWords, STEPS, stepsDone, teamIn, waiting } from "../../dashboard/js/queue.js";
import { foundHtml, hoursHtml, updatedSay } from "../../dashboard/js/queuepage.js";

const ev = (event, name, stage, more = {}) => ({ event, name, start: "2026-03-12", place: "MI, USA", stage, matches: 90, videos: 90, expected: 88, view: "good", teams: [1, 177], ...more });
const RAW = { format: 1, updated: "2026-12-28T09:42-05:00", on_site: { matches: 10 }, processed: 4726, expected_total: 16805, last24: 745, hours_counted: 20.7, by_hour: [["2026-12-27T13:00-05:00", 2], ["2026-12-27T14:00-05:00", 81], ["2026-12-27T16:00-05:00", 5]],
  queue: [ev("2026aaa", "Aaa Regional", "cameras"), ev("2026bbb", "Bbb Regional", "naming", { total: 80, named: 20, found: 80 }), ev("2026mitry", "FIM District Troy Event", "waiting", { teams: [33] }), ev("2026tuis", "İstanbul Regional", "next", { place: "Türkiye" }),
    ev("2026mitr2", "FIM District Troy Event #2", "waiting", { view: "weak" }), ev("2026vtbur", "NE District UVM Event", "hold"), ev("2026isde2", "ISR District Event #2", "unusable", { view: "unusable" }), ev("2026isde9", "ISR District Event #9", "novideo", { view: "none", teams: [], matches: 0, expected: 0 })],
  added: [{ event: "2026cthar", name: "NE District Hartford Event", matches: 88, processed: "2026-12-28T06:56-05:00" }] };
const q = readQueue(RAW), none = { events: {}, teams: {} }, all = waiting(q, none), at = (k, list = all) => list.find((e) => e.key === k);

test("a file that is no queue is none, and a broken entry does not take the others with it", () => {
  for (const bad of [null, [], "x", {}, { queue: {} }]) assert.equal(readQueue(bad), null);
  const some = readQueue({ queue: [null, { event: "<b>" }, { event: "2026aaa", stage: "constructor-x" }, { event: "2026bbb", name: "B", start: 5, teams: null }] });
  assert.deepEqual(some.events.map((e) => [e.key, e.name, e.stage, e.teams.length]), [["2026aaa", "2026aaa", "waiting", 0], ["2026bbb", "B", "waiting", 0]]);
  assert.equal(some.perDay, 0); assert.deepEqual(waiting(null, none), []);
});

test("work under way first, then the line, then what is in no line", () => {
  assert.deepEqual(all.map((e) => e.key), ["2026bbb", "2026aaa", "2026tuis", "2026mitry", "2026mitr2", "2026vtbur", "2026isde2", "2026isde9"]);
  assert.deepEqual(all.map((e) => e.at || 0), [0, 0, 1, 2, 3, 0, 0, 0]);
  assert.equal(at("2026mitry").ahead, 3); assert.equal(at("2026mitry").matchesAhead, 88 * 3);
});

test("index.json wins: an event that is on the site is not in the queue any more, and the others move up", () => {
  const live = waiting(q, { events: { "2026tuis": {}, "2026aaa": {} } });
  assert.ok(!at("2026tuis", live) && !at("2026aaa", live)); assert.equal(at("2026mitry", live).at, 1); assert.equal(at("2026mitry", live).matchesAhead, 88);
});

test("every stage has its words, and none promises a day", () => {
  for (const [k, s] of Object.entries(STAGE)) { assert.ok(s.word, k); assert.ok(!/\bsoon\b|tomorrow|today|\bAI\b|machine|PC\b/i.test(`${s.word} ${s.say}`), k); }
  assert.equal(stageWords(at("2026mitry")), "In line, 2nd"); assert.equal(stageWords(at("2026isde9")), "No video");
  assert.equal(stageSay(at("2026mitry")), "It is 2nd in line, after the 2 being worked on. About 260 matches come before it.");
  assert.match(stageSay(at("2026isde2")), /trying other ways to follow the robots\.$/); assert.match(stageSay(at("2026vtbur")), /on hold/);
  assert.deepEqual([1, 2, 3, 4, 11, 12, 13, 21, 111, 122].map(nth), ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "111th", "122nd"]);
});

test("the bar of an event under way: the steps before are full, the present one by its count where there is one", () => {
  assert.equal(STEPS.length, 4); assert.deepEqual(stepsDone(at("2026bbb")), [1, 1, 0.25, 0]); assert.deepEqual(stepsDone(at("2026aaa")), [null, 0, 0, 0]);
});

test("names and districts as on the rest of the site", () => {
  const cases = { "FIM District Troy Event #2": "Troy #2", "St. Louis Regional": "St. Louis", "Regional Monterrey": "Monterrey", "ONT District University of Waterloo Event": "University of Waterloo", "NE District UVM Event": "UVM", "ISR District Event #9": "Event #9" };
  for (const [a, b] of Object.entries(cases)) assert.equal(shortName(a), b, a);
  assert.equal(lineOf(at("2026mitry")).district, "Michigan"); assert.equal(lineOf(at("2026tuis")).district, "Regionals");
  assert.deepEqual([infoOf(at("2026mitry")).state_prov, infoOf(at("2026mitry")).country, infoOf(at("2026tuis")).state_prov, infoOf(at("2026tuis")).country], ["MI", "USA", "", "Türkiye"]);
});

test("the search: a team number, a name, a place, a key", () => {
  const find = (s) => findQueued(all, s).map((e) => e.key);
  assert.deepEqual(find("33"), ["2026mitry"]); assert.deepEqual(find("team 33"), ["2026mitry"]); assert.deepEqual(find("frc33"), ["2026mitry"]); assert.deepEqual(find("3"), []); // 3 is not 33
  assert.deepEqual(find("troy"), ["2026mitry", "2026mitr2"]); assert.deepEqual(find("istanbul"), ["2026tuis"]); assert.deepEqual(find("2026vtbur"), ["2026vtbur"]); assert.deepEqual(find("vtbur"), ["2026vtbur"]);
  assert.deepEqual(find("michigan troy"), ["2026mitry", "2026mitr2"]); assert.deepEqual(find("  "), []); assert.deepEqual(find("."), []); assert.deepEqual(find("zzz"), []);
  assert.deepEqual(["0177", "#177", "17a", "123456", "0"].map(teamIn), ["177", "177", null, null, null]);
});

test("the answers link a team that is on the site to its page, and what was typed cannot be markup", () => {
  const index = { events: { "2026cthar": { name: "NE District Hartford Event", start_date: "2026-04-01" } }, teams: { 177: [{}, {}], 5: [{}] } };
  assert.match(foundHtml("177", all, index), /href="\/team\/177"/); assert.match(foundHtml("5", all, index), /no other event/); assert.match(foundHtml("9999", all, index), /no 2026 event of team 9999/);
  assert.doesNotMatch(foundHtml("33", all, index), /href="\/team/); // no page yet: no link to one
  assert.match(foundHtml("hartford", all, index), /On the site already[\s\S]*\/event\/2026cthar/); assert.doesNotMatch(foundHtml("<img src=x>", all, index), /<img/);
});

test("an old file says so", () => {
  const t0 = Date.parse(RAW.updated); assert.match(updatedSay(t0, t0 + 3600000), /^Updated /); assert.match(updatedSay(t0, t0 + 4 * 3600000), /^Last updated .*moved on/); assert.equal(updatedSay(null), "");
});

test("the graph has a bar for every hour with matches, hours without any kept as gaps", () => {
  const svg = hoursHtml(q.hours); assert.equal((svg.match(/<rect/g) || []).length, 3); assert.match(svg, /88 matches in 4 hours, at most 81/); assert.equal(hoursHtml([]), "");
});

// ------------------------------------------------------------------ the other pages
const { missingWords } = await import("../../dashboard/js/missing.js"), { searchResults } = await import("../../dashboard/js/search.js"), { searchEvent } = await import("../../dashboard/js/eventnames.js"), { soonLinks } = await import("../../dashboard/js/queue.js");
const { resultsHtml, soonHead, statusHtml, teamsHtml } = await import("../../dashboard/js/soonpage.js"), { TBA } = await import("../../dashboard/js/tba.js"), { readFileSync } = await import("node:fs");

test("the search: what is on the site first, then the queue with its stage; a team that is only there leads to its event", () => {
  const soon = [{ ...searchEvent("2026mitry", infoOf(at("2026mitry"))), soon: "In line, 2nd" }], here = [searchEvent("2026mitrz", { name: "FIM District Troy Hall Event", start_date: "2026-04-20" })];
  const teams = [{ num: "331", name: "Troybots" }, { num: "33", name: "", soon: [at("2026mitry")] }, { num: "7", name: "", soon: [at("2026mitry"), at("2026mitr2")] }], r = (q) => searchResults(q, teams, [...soon, ...here]);
  assert.deepEqual(r("troy").map((x) => x.href), ["/event/2026mitrz", "/event/2026mitry", "/team/331"]); assert.equal(r("troy")[1].dates, "In line, 2nd");
  assert.deepEqual(r("33").map((x) => x.href), ["/event/2026mitry", "/team/331"]); assert.match(r("33")[0].sub, /not processed yet: Troy/); assert.deepEqual(r("3").map((x) => x.num), ["331", "33"]); assert.equal(r("7")[0].href, "/queue?q=7");
});

test("a missing team says where it played, with links; links are joined as words", () => {
  const [, text] = missingWords("team", "33", null, [at("2026mitry")]); assert.match(text, /href="\/event\/2026mitry">Troy<\/a>.*in line, 2nd/); assert.match(text, /not processed yet/);
  assert.match(soonLinks([at("2026mitry"), at("2026mitr2"), at("2026tuis")]), /Troy<\/a>.*\)<\/span>, <a.*Troy #2.*\)<\/span> and <a.*stanbul/);
});

test("the page of an unprocessed event: its place, official matches, and nothing of ours", () => {
  TBA.index = { teams: { 1: [{}] }, events: {} };
  const side = (teams, score, rp) => ({ teams, surrogates: [], dqs: [], score, rp }), m = (n, played = true) => ({ key: `2026mitry_qm${n}`, comp_level: "qm", set: 1, number: n, label: `Qual ${n}`, played, winner: played ? "red" : "", red: side([1, 2, 3], played ? 100 + n : null, played ? 4 : null), blue: side([4, 5, 6], played ? 50 : null, played ? 0 : null) });
  const app = { index: { matches: [], teams: { 1: [{}] }, events: {} } }, ev = { event: { name: "FIM District Troy Event" }, teams: { 1: { nickname: "One <i>" }, 2: { nickname: "Two" } }, matches: [1, 2, 3, 4, 5, 6].map((n) => m(n)).concat(m(7, false)), rankings: { teams: { 2: { rank: 1, wins: 5, losses: 0, ties: 0 }, 1: { rank: 2, wins: 4, losses: 1, ties: 1 } } } };
  const e = at("2026mitry"), R = resultsHtml(app, e, ev), all = `${soonHead(e, infoOf(e))}${statusHtml(e)}${R.html}`;
  assert.equal(R.rows.length, 7); assert.match(all, /2nd in line/); assert.match(all, /href="\/queue"/); assert.match(all, />106</);
  assert.doesNotMatch(all, /not tracked|untracked|\/match\/2026mitry"|undefined|NaN|<i>One|One <i>/); assert.equal((all.match(/not played/g) || []).length, 2); // the match without a score: its tooltip and its line
  assert.match(all, /href="\/team\/1"/); assert.doesNotMatch(all, /href="\/team\/2"/); assert.ok(R.html.indexOf(">Two<") < R.html.indexOf(">One "));
  const without = resultsHtml(app, e, null).html; assert.match(without, /thebluealliance\.com\/event\/2026mitry/); assert.doesNotMatch(without, /mtable|<h2>Every/); assert.equal(teamsHtml(at("2026isde9"), null), "");
  assert.match(statusHtml(at("2026isde9")), /No video/); assert.doesNotMatch(statusHtml(at("2026isde9")), /will be here/);
});

test("the pages ask index.json before the queue, and do not wait for the queue", () => {
  const src = (f) => readFileSync(new URL(`../../dashboard/js/${f}`, import.meta.url), "utf8"), app = src("app.js"), show = app.slice(app.indexOf("async showEvent("));
  assert.ok(show.indexOf("const known") < show.indexOf("this.waiting()")); assert.doesNotMatch(app.slice(app.indexOf("async init()"), app.indexOf("fail(msg)")), /Queue\(\)|waiting\(/);
  for (const f of ["events.js", "teampage.js", "search.js", "teamlist.js"]) assert.doesNotMatch(src(f), /await [^;]*(?:waiting|loadQueue)\(/, f);
});

test("an event outside the line says its own reason, or what its stage means", () => {
  const read = (why) => readQueue({ queue: [{ event: "2026mose", name: "City of Fountains Regional", stage: "hold", ...(why ? { why } : {}) }] }).events[0];
  assert.equal(stageSay(read("The near edge is cut off")), "The near edge is cut off."); assert.match(stageSay(read()), /^It is on hold/); assert.equal(read(7).why, "");
});

test("events that are left out are in no list: queue, calendars, search, sitemap", async () => {
  const { LEFT_OUT, listed } = await import("../../dashboard/js/eventnames.js");
  const { readQueue } = await import("../../dashboard/js/queue.js");
  assert.deepEqual(Object.keys(listed({ "2026isde2": {}, "2026isde1": {}, "2026isde3": {}, "2026isde4": {} })), ["2026isde2"]);
  const q = readQueue({ queue: ["2026isde2", "2026isde1", "2026isde3", "2026isde4"].map((event) => ({ event, name: event, place: "Israel", stage: "novideo" })) });
  assert.deepEqual(q.events.map((e) => e.key), ["2026isde2"]);
  const { readFileSync } = await import("node:fs"), at = (p) => readFileSync(new URL(`../../dashboard/${p}`, import.meta.url), "utf8");
  for (const key of LEFT_OUT) { assert.ok(!at("sitemap.xml").includes(`/event/${key}<`)); assert.ok(at("sitemap.py").includes(`"${key}"`)); }
});
