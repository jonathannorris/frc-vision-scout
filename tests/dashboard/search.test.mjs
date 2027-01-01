// The two search fields: event names with the region first (js/eventnames.js searchEvent, findEvents) and the top bar's results (js/search.js).
import test from "node:test";
import assert from "node:assert/strict";
import { eventDates, eventLine, findEvents, placeOf, searchCatalog, searchEvent } from "../../dashboard/js/eventnames.js";
import { searchResults } from "../../dashboard/js/search.js";
import { meant } from "../../dashboard/js/teamlist.js";

const INFO = {
  "2026oncmp1": ["FIRST Ontario Provincial Championship - Science Division", "OPC - Science", "2026-04-16", "2026-04-19"], "2026oncmp2": ["FIRST Ontario Provincial Championship - Technology Division", "OPC - Technology", "2026-04-16", "2026-04-19"],
  "2026oncmp": ["FIRST Ontario Provincial Championship", "Ontario", "2026-04-19", "2026-04-19"], "2026micmp1": ["FIRST in Michigan State Championship - DTE Energy Foundation Division", "MSC - DTE Energy Foundation", "2026-04-16", "2026-04-18"],
  "2026incmp": ["FIRST Indiana State Championship", "Indiana", "2026-04-17", "2026-04-19"], "2026cancmp": ["FIRST California Northern State Championship", "California Northern", "2026-04-09", "2026-04-12"],
  "2026txcmp2": ["FIRST In Texas District Championship - Apollo Division", "TDC - Apollo", "2026-04-15", "2026-04-18"], "2026chcmp": ["FIRST Chesapeake District Championship presented by NASA", "Chesapeake", "2026-04-09", "2026-04-12"],
  "2026mrcmp": ["FIRST Mid-Atlantic District Championship", "Mid-Atlantic", "2026-04-15", "2026-04-18"], "2026iscmp": ["FIRST Israel District Championship", "Israel", "2026-07-06", "2026-07-08"],
  "2026onnob": ["ONT District North Bay Event", "North Bay", "2026-03-20", "2026-03-22"], "2026miken": ["FIM District Kentwood Event presented by Dematic", "Kentwood", "2026-04-09", "2026-04-11"],
  "2026mil": ["Milstein Division", "Milstein", "2026-04-29", "2026-05-02"], "2026cmptx": ["Einstein Field", "Einstein", "2026-05-02", "2026-05-02"], "2026utwv": ["Utah Regional", "Utah", "2026-04-16", "2026-04-18"],
};
const info = (k) => ({ name: INFO[k][0], short_name: INFO[k][1], start_date: INFO[k][2], end_date: INFO[k][3] }), keys = Object.keys(INFO), events = keys.map((k) => searchEvent(k, info(k), keys));
const name = (k) => events.find((e) => e.key === k).name, find = (q) => findEvents(events, q).map((e) => e.key.slice(4));

test("a championship starts with its region", () => {
  assert.deepEqual(["2026oncmp1", "2026oncmp2", "2026oncmp", "2026micmp1", "2026incmp", "2026cancmp", "2026txcmp2", "2026chcmp", "2026mrcmp", "2026iscmp"].map(name),
    ["ONT Provincials, Science", "ONT Provincials, Technology", "ONT Provincials, Finals", "MI State, DTE Energy", "IN State", "CA Northern State", "TX District Champs, Apollo", "FCH District Champs", "FMA District Champs", "ISR District Champs"]);
  assert.equal(searchEvent("2026oncmp", info("2026oncmp")).full, "Ontario Provincial Championship");
  assert.equal(name("2026onnob"), "North Bay"); assert.equal(name("2026mil"), "Milstein");
  assert.equal(searchEvent("2026oncmp", info("2026oncmp"), ["2026oncmp"]).name, "ONT Provincials"); // no divisions here: not only the finals
});
test("the other lists keep their names", () => {
  assert.equal(eventLine("2026oncmp1", info("2026oncmp1")).name, "Provincials, Science"); assert.equal(eventLine("2026micmp1", info("2026micmp1")).name, "Michigan champs, DTE Energy");
});
test("what people type finds what they mean", () => {
  assert.deepEqual(find("provincials"), ["oncmp1", "oncmp2", "oncmp"]);
  for (const q of ["ont", "ONT", "ontario"]) assert.deepEqual(find(q), ["onnob", "oncmp1", "oncmp2", "oncmp"], q);
  assert.deepEqual(find("michigan"), ["miken", "micmp1"]); assert.deepEqual(find("mi state"), ["micmp1"]); assert.deepEqual(find("apollo"), ["txcmp2"]);
  assert.deepEqual(find("2026onnob"), ["onnob"]); assert.deepEqual(find("oncmp1"), ["oncmp1"]); assert.deepEqual(find("mid-atlantic"), ["mrcmp"]); assert.deepEqual(find("nasa"), ["chcmp"]);
  assert.deepEqual(find("champs").slice(0, 2), ["cmptx", "mil"]); assert.equal(find("champs").length, 12); // Houston first, then every district's; no ordinary event
  assert.deepEqual(find("nothing like it"), []); assert.deepEqual(find(" "), []); assert.deepEqual(find("..."), []);
});
test("an event abroad: found by its country and without the Turkish letters, and its place names the country", () => {
  const halic = { name: "Haliç Regional", short_name: "Haliç", start_date: "2026-03-25", end_date: "2026-03-27", city: "Bakırköy / İstanbul", state_prov: "34", country: "Türkiye" };
  const utah = { ...info("2026utwv"), city: "West Valley City", state_prov: "UT", country: "USA" }, both = [searchEvent("2026tuhc", halic), searchEvent("2026utwv", utah)];
  for (const q of ["halic", "Haliç", "istanbul", "bakirkoy", "Türkiye", "turkiye", "Turkey", "turk"]) assert.deepEqual(findEvents(both, q).map((e) => e.key), ["2026tuhc"], q);
  assert.deepEqual(findEvents(both, "usa"), []); // most events are there: the country tells nothing
  assert.equal(placeOf(halic), "Bakırköy / İstanbul, Türkiye"); assert.equal(placeOf(utah), "West Valley City, UT");
  assert.equal(placeOf({ city: "North Bay", state_prov: "ON", country: "Canada" }), "North Bay, ON"); assert.equal(placeOf({ city: "Jerusalem", state_prov: "M", country: "Israel" }), "Jerusalem, Israel");
  assert.equal(placeOf({ city: "Albany", state_prov: "NY" }), "Albany, NY"); assert.equal(placeOf({}), "");
});
test("dates", () => {
  assert.equal(eventDates(info("2026oncmp1")), "Apr 16\u201319"); assert.equal(eventDates(info("2026mil")), "Apr 29 \u2013 May 2"); assert.equal(eventDates(info("2026cmptx")), "May 2"); assert.equal(eventDates({}), "");
});
const teams = [["610", "Crescent Robotics"], ["6100", "Front Line"], ["1114", "Simbotics"], ["9", "Apollo"], ["88", "Apollo Crew"]].map(([num, n]) => ({ num, name: n }));
const names = (q) => searchResults(q, teams, events).map((r) => r.name);
test("both searches find all years once, including an event also in the queue", () => {
  const data = { default: 2026, events: {} };
  for (const y of [2024, 2025, 2026, 2027]) data.events[y + "onnob"] = { ...info("2026onnob"), start_date: y + "-03-05", end_date: y + "-03-07" };
  const local = { "2026onnob": data.events["2026onnob"] };
  const all = searchCatalog(data, local, [{ ...searchEvent("2026onnob", local["2026onnob"]), soon: "In line" }]);
  assert.equal(all.length, 4);
  const hits = searchResults("north bay", [], all);
  assert.deepEqual(hits.map((r) => r.name), ["North Bay", "North Bay · 2024", "North Bay · 2025", "North Bay · 2027"]);
  assert.equal(hits[0].dates, "In line");
  assert.deepEqual(findEvents(all, "onnob").map((r) => r.name), hits.map((r) => r.name));
  for (const q of ["2025onnob", "North Bay 2025"]) assert.deepEqual(searchResults(q, [], all).map((r) => r.href), ["/event/2025onnob"]);
  assert.deepEqual(find("championship"), ["cmptx", "mil"]);
  assert.equal(findEvents(searchCatalog({ ...data, default: 2027 }), "north bay")[0].key, "2027onnob");
});
test("the top bar: numbers find teams, words find events and teams, each in a sensible order", () => {
  assert.deepEqual(names("61"), ["610", "6100"]); assert.deepEqual(names("simb"), ["1114"]);
  assert.deepEqual(names("ont"), ["North Bay", "ONT Provincials, Science", "ONT Provincials, Technology", "ONT Provincials, Finals", "6100"]); // "Front" last
  assert.deepEqual(names("apollo"), ["9", "TX District Champs, Apollo", "88"]); // a team of exactly that name comes first
  assert.equal(names("champs").length, 12); assert.deepEqual(names(""), []);
  assert.deepEqual(searchResults("science", teams, events)[0], { kind: "event", href: "/event/2026oncmp1", name: "ONT Provincials, Science", sub: "FIRST Ontario Provincial Championship - Science Division", dates: "Apr 16\u201319" });
});
test("Enter on the Teams page opens a team only when one is meant", () => {
  const n = (t) => ({ 610: "Crescent Robotics", 6100: "Front Line", 9: "Apollo", 88: "Apollo Crew" })[t] || "";
  assert.equal(meant(["610", "6100"], "610", n), "610"); assert.equal(meant(["610", "6100"], "61", n), null); assert.equal(meant(["9", "88"], "apollo", n), "9"); assert.equal(meant(["88"], "crew", n), "88"); assert.equal(meant([], "x", n), null);
});
