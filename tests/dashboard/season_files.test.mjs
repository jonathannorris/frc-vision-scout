// season.json and season_matches.json are read only when index.json names them (js/home.js, js/landing.js): hosting/sync.py --hold-unchecked
// takes the entries out and leaves the files of the last upload in the bucket.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { loadFigures, loadSeason } from "../../dashboard/js/home.js";

test("no entry in the index: no numbers, and nothing is asked for", async () => {
  const asked = []; globalThis.fetch = async (url) => { asked.push(url); return { ok: true, json: async () => ({ season: {}, fields: [], slots: [] }) }; };
  await assert.rejects(loadSeason({}), /not in this version/);
  assert.equal(await loadFigures({}), null);
  assert.deepEqual(asked, []);
  const index = { season: { file: "season.json", version: "a1" }, season_matches: { file: "season_matches.json", version: "b2" } };
  await loadSeason(index); assert.ok(await loadFigures(index));
  assert.deepEqual(asked, ["/data/season.json?v=a1", "/data/season_matches.json?v=b2"]);
  assert.doesNotMatch(readFileSync(new URL("../../dashboard/js/landing.js", import.meta.url), "utf8"), /\|\| "season\.json"/);
});
