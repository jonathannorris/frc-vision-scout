// season.json and season_matches.json are read only when index.json names them (js/home.js, js/landing.js): hosting/sync.py --hold-unchecked
// takes the entries out and leaves the files of the last upload in the bucket.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { loadFigures, loadSeason } from "../../dashboard/js/home.js";

test("a file of a newer build than the page's index is not used: its slots may be other teams'", async () => {
  globalThis.fetch = async () => ({ ok: true, json: async () => ({ version: "new", season: {}, fields: [], slots: [], matches: {} }) });
  const index = { season: { file: "season.json", version: "old" }, season_matches: { file: "season_matches.json", version: "old" }, matches: [] };
  await assert.rejects(loadSeason(index), /load the page again/);
  globalThis.fetch = async () => ({ ok: true, json: async () => ({ version: "new", season: {}, fields: [], slots: [], matches: {} }) });
  const { loadFigures: fresh } = await import("../../dashboard/js/home.js?again"); assert.equal(await fresh(index), null);
});

test("no entry in the index: no numbers, and nothing is asked for", async () => {
  const asked = []; globalThis.fetch = async (url) => { asked.push(url); return { ok: true, json: async () => ({ version: url.split("?v=")[1], season: {}, fields: ["def_s"], slots: ["R1"], matches: { "2026x_qm1": { s: [[7]] } } }) }; };
  await assert.rejects(loadSeason({}), /not in this version/);
  assert.equal(await loadFigures({}), null);
  assert.deepEqual(asked, []);
  const index = { season: { file: "season.json", version: "a1" }, season_matches: { file: "season_matches.json", version: "b2" }, matches: [{ id: "2026x_qm1", exported_at: "t1" }] };
  await loadSeason(index); const figs = await loadFigures(index);
  // beside a match file of a newer export, with maybe another team in the slot, there are no numbers
  assert.deepEqual([figs.get("2026x_qm1", "R1"), figs.get("2026x_qm1", "R1", "t1"), figs.get("2026x_qm1", "R1", "t2")], [{ def_s: 7 }, { def_s: 7 }, null]);
  assert.deepEqual(asked, ["/data/season.json?v=a1", "/data/season_matches.json?v=b2"]);
  assert.doesNotMatch(readFileSync(new URL("../../dashboard/js/landing.js", import.meta.url), "utf8"), /\|\| "season\.json"/);
});
