// The small lists (dashboard/site_lists.py) as the pages read them: js/data.js openStart, loadLists; js/datahome.js fetchJson
import test from "node:test";
import assert from "node:assert/strict";
import { openStart, loadLists, matchCount, teamCount, teamEventKeys } from "../../dashboard/js/data.js";
import { loadFigures } from "../../dashboard/js/home.js";
import { fetchJson, packedUrl, PUBLIC_DATA } from "../../dashboard/js/datahome.js";

const ev = (n, v) => ({ n, start_date: "2026-03-01", list: { file: `lists/2026${v}.json`, version: v } });
const start = () => ({ season_matches: { file: "season_matches.json", version: "f1" }, events: { "2026aa": ev(2, "aa"), "2026bb": ev(1, "bb") }, teams: { 10: [2, 0, 1], 20: [1, 0] } });
const m = (id, team) => ({ id, tba_match_key: id, event_key: id.split("_")[0], exported_at: "x", teams: { R1: team } });
const FILES = {
  "lists/2026aa.json": { version: "aa", matches: [m("2026aa_qm10", "20"), m("2026aa_qm2", "10")], figures: { fields: ["fuel"], slots: ["R1"], matches: { "2026aa_qm2": { s: [[5]] } } } },
  "lists/2026bb.json": { version: "newer", matches: [] },
  "index.json": { matches: [m("2026bb_qm1", "10"), m("2026aa_qm10", "20"), m("2026aa_qm2", "10")], teams: { 10: [], 20: [] }, events: start().events },
};
function serve(files) {
  const asked = [];
  globalThis.fetch = async (url) => { const k = String(url).replace(/^\/data\/|\?.*$/g, ""); asked.push(k); return k in files ? { ok: true, status: 200, json: async () => structuredClone(files[k]) } : { ok: false, status: 404 }; };
  return asked;
}

test("a page has the counts at once and an event's matches and numbers once its list is loaded, each list asked for once", async () => {
  const asked = serve(FILES), index = openStart(start());
  assert.deepEqual([matchCount(index), teamCount(index, "10"), teamCount(index, "99"), teamEventKeys(index, "10")], [3, 2, 0, ["2026aa", "2026bb"]]);
  assert.ok(index.teams["20"] && !index.matches.length);
  await Promise.all([loadLists(index, ["2026aa"]), loadLists(index, ["2026aa", "2026zz"])]);
  assert.deepEqual(asked, ["lists/2026aa.json"]);
  assert.deepEqual(index.matches.map((x) => x.id), ["2026aa_qm2", "2026aa_qm10"]);
  assert.deepEqual(index.teams["10"], [{ match: "2026aa_qm2", slot: "R1", alliance: "red" }]);
  const figs = await loadFigures(index);
  assert.deepEqual([figs.get("2026aa_qm2", "R1", "x"), figs.get("2026aa_qm2", "R1", "older"), figs.get("2026aa_qm10", "R1")], [{ fuel: 5 }, null, null]);
});

test("a list that is missing or newer than the start file: the whole index instead, once", async () => {
  const asked = serve(FILES), index = openStart(start()), warn = console.warn, byId = index.byId;
  console.warn = () => {};
  try { await loadLists(index, ["2026bb"]); } finally { console.warn = warn; }
  assert.equal(index.partial, false);
  assert.equal(matchCount(index), 3);
  assert.equal(index.byId, byId); // app.matchById is this very map
  assert.ok(byId.has("2026aa_qm2"));
  await loadLists(index, null);
  assert.deepEqual(asked, ["lists/2026bb.json", "index.json"]);
});

test("falling back to the whole index drops match ratings from an earlier list version", async () => {
  const file = "lists/2026aa.json", fuel_epa = { "2026aa_qm3": { 10: 4.4 } };
  serve({ ...FILES, [file]: { ...FILES[file], event: "2026aa", fuel_epa } });
  const index = openStart(start());
  await loadLists(index, ["2026aa"]);
  assert.deepEqual(index.events["2026aa"].fuel_epa, fuel_epa);
  await loadLists(index, null);
  assert.equal(index.events["2026aa"].fuel_epa, undefined);
});

test("only data files on the public address have a packed twin, and the plain file is read when that fails", async () => {
  assert.equal(packedUrl(`${PUBLIC_DATA}2026aa_qm1/frames.json?v=1`), `${PUBLIC_DATA}br/2026aa_qm1/frames.json?v=1`);
  for (const u of ["/data/index.json", `${PUBLIC_DATA}downloads/2026aa.zip`]) assert.equal(packedUrl(u), u);
  const asked = [];
  for (const bad of [async () => ({ ok: false, status: 404 }), async () => { throw new TypeError("network"); }]) {
    globalThis.fetch = async (u) => { asked.push(u); return u.includes("/br/") ? bad() : { ok: true, json: async () => 7 }; };
    assert.equal(await fetchJson(`${PUBLIC_DATA}field.json`), 7);
  }
  assert.equal(asked.length, 4);
});
