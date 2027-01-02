import test from "node:test";
import assert from "node:assert/strict";
import { openStart } from "../../dashboard/js/data.js";
import { TBA, loadScores, loadTeams, loadTeamEvents, nickname } from "../../dashboard/js/tba.js";
import { official } from "../../dashboard/js/home.js";
import { DataView } from "../../dashboard/js/datapage.js";

const entry = (name) => ({ file: `${name}.json`, version: "a" });
const summaries = Object.fromEntries(["teams", "scores", "data"].map((k) => [k, entry("lists/" + k)]));
const events = { "2026aa": { file: "tba/2026aa.json", n: 1 }, "2026bb": { file: "tba/2026bb.json", n: 0 } };
const index = openStart({ summaries, events, teams: { 1: [1, 0] }, season: entry("season"), season_matches: entry("season_matches") });
const full = { matches: [{ id: "2026aa_qm1", event_key: "2026aa", teams: { R1: "1" } }], events, teams: {} };
const files = {
  "lists/teams": { data: { "2026aa": { teams: { 1: { nickname: "A" } }, rankings: { count: 2, teams: { 1: { rank: 1, wins: 5, losses: 1, ties: 0 } } } },
    "2026bb": { teams: { 2: { nickname: "B" } } } } },
  "lists/scores": { data: { "2026aa": { matches: [["2026aa_qm1", "qm", 1, 1, true, 20, 10, "red", "Qual 1"]] }, "2026bb": { matches: [] } } },
  "lists/data": { data: { events: { "2026aa": { event: { name: "A" }, matches: [["2026aa_qm1", "v", "Qual 1"]] } },
    teams: 1, sheets: { "": { robots: 1, teams: 1, robotSize: 3456, teamSize: 123, sample: [["Sample"]] } } } },
  season: { teams: { 1: { season: { n: 1 } } } }, index: full,
  season_matches: { slots: ["R1"], fields: ["fuel"], matches: { "2026aa_qm1": { s: [[12]] } } },
  "tba/2026aa": { teams: { 1: { nickname: "A" } }, matches: [{ key: "2026aa_qm1" }] },
};
const asked = [];
globalThis.fetch = async (url) => {
  asked.push(url);
  const file = files[url.split(".json")[0].replace("/data/", "")];
  return { ok: !!file, json: async () => ({ version: "a", ...file }) };
};

test("Data shows the sample and sizes without loading a spreadsheet, then asks only for the chosen inputs", async (t) => {
  const elements = { "view-data": { addEventListener() {} }, dtEvent: { value: "" }, dtEvent2: { value: "2026aa", selectedOptions: [{ textContent: "A" }] }, dtMatch: { value: "2026aa_qm1" } };
  globalThis.location = { hostname: "localhost", hash: "", search: "" };
  const get = (id) => id ? elements[id] ||= {} : null;
  let saved;
  globalThis.document = { getElementById: get, body: { append() {} }, createElement: () => ({ click() {}, remove() {} }) };
  t.mock.method(URL, "createObjectURL", (blob) => { saved = blob; return "blob:mock"; });
  t.mock.method(globalThis, "setTimeout", (fn, ms) => { if (ms < 1000) fn(); });
  async function download(id) {
    const button = get(id), done = button.onclick();
    assert.ok(button.disabled);
    assert.equal(button.textContent, "Preparing…");
    await done;
    assert.equal(button.disabled, false);
    return saved.text();
  }
  await new DataView({ index }).show();
  assert.match(get("dtPeek").innerHTML, /Sample/);
  assert.match(get("dtSheets").innerHTML, /3 KB/);
  assert.deepEqual(asked.splice(0), ["/data/lists/data.json?v=a", "/data/downloads/index.json", "/img/landing/sim.json", "/img/landing/sim_past.json"]);
  assert.match(await download("dtTeams"), /1,A,1,/);
  assert.deepEqual(asked.splice(0), ["/data/season.json?v=a", "/data/lists/teams.json?v=a"]);
  assert.equal(official("1").w, 5);
  assert.match(await download("dtRobots"), /2026aa_qm1/);
  assert.deepEqual(asked.splice(0), ["/data/index.json", "/data/lists/scores.json?v=a", "/data/season_matches.json?v=a"]);
});

test("a summary never stands in for full details, even for a team without tracked matches", async () => {
  await loadTeams(index);
  asked.length = 0;
  assert.equal(nickname("2"), "B");
  await loadTeamEvents(index, ["1"]);
  await loadTeams(index);
  assert.equal(TBA.events["2026aa"].matches.length, 1);
  assert.deepEqual(asked.splice(0), ["/data/tba/2026aa.json"]);
  files["tba/2026bb"] = { matches: [] };
  await loadTeamEvents(index, ["2"]);
  assert.deepEqual(asked.splice(0), ["/data/tba/2026bb.json"]);
});

test("stale and missing summaries use event files and can recover", async () => {
  const key = "2026cc", old = { events: { [key]: { file: "tba/2026cc.json" } }, summaries: { scores: entry("stale"), teams: entry("missing") } };
  files.stale = { version: "old", data: { [key]: { matches: [] } } };
  files["tba/2026cc"] = { matches: [{ key: "cc" }], teams: { 3: { nickname: "C" } } };
  assert.equal((await loadScores(old, [key])).events[key].matches[0].key, "cc");
  assert.ok(await loadTeams(old));
  assert.equal(nickname("3"), "C");
  assert.deepEqual(asked.splice(0), ["/data/stale.json?v=a", "/data/tba/2026cc.json", "/data/missing.json?v=a"]);
  files.stale = { data: { [key]: { matches: [] } } };
  assert.equal((await loadScores(old, [key])).events[key].matches.length, 0);
});
