// Loading a match's two files (js/data.js loadMatch, loadMeta).
import { test } from "node:test";
import assert from "node:assert/strict";
import { KEEP_MATCHES, loadMatch, loadMeta, sameExport, SLOTS } from "../../dashboard/js/data.js";

const track = () => ({ x: [1, 2, 3], y: [1, 2, 3], u: [], v: [], b0: [], b1: [], b2: [], b3: [], sp: [0, 0, 0], status: "ddd", zone: "000" });
const files = (id) => ({ "meta.json": { id, fps: 30, frames: 13, zones: ["neutral_zone"], events: {}, robots: Object.fromEntries(SLOTS.map((s) => [s, {}])) },
  "frames.json": { id, fps: 30, frames: 13, tracks_f0: 10, tracks_f1: 12, tracks: Object.fromEntries(SLOTS.map((s) => [s, track()])), overlay: {} } });
// answer(id, name, url, times asked) -> the file, or null for an error
function serve(answer) {
  const asked = {};
  globalThis.fetch = async (url) => {
    const [, id, name] = /^\/data\/([^/]+)\/([a-z]+\.json)/.exec(url), k = `${id}/${name}`, d = answer(id, name, url, (asked[k] = (asked[k] || 0) + 1));
    return d ? { ok: true, json: async () => structuredClone(d) } : { ok: false, status: 503 };
  };
  return asked;
}

test("only the last few matches stay in memory, those looked at last", async () => {
  const asked = serve((id, name) => files(id)[name]), ids = Array.from({ length: KEEP_MATCHES + 1 }, (_, i) => `2026x_qm${i + 1}`);
  const first = await loadMatch(ids[0]);
  for (const id of ids.slice(1, -1)) await loadMatch(id);
  assert.equal(await loadMatch(ids[0]), first);          // looked at again: now the newest
  await loadMatch(ids.at(-1));                           // one too many: the second goes
  assert.equal(await loadMatch(ids[0]), first);
  await loadMatch(ids[1]);
  assert.deepEqual([asked[`${ids[0]}/frames.json`], asked[`${ids[1]}/frames.json`]], [1, 2]);
});
test("a match's file that failed once is asked for again", async () => {
  serve((id, name, url, times) => (times > 1 ? files(id)[name] : null));
  await assert.rejects(loadMeta("2026x_qm90"), /503/);
  assert.equal((await loadMeta("2026x_qm90")).id, "2026x_qm90");
});

// an export of a match in which R1 drove at x and scored fuel
const made = (id, x, fuel, team) => {
  const f = files(id), m = f["meta.json"], fr = f["frames.json"];
  fr.tracks.R1.x = [x, x + 1, x + 2]; fr.fuel = { R1: [[0, null], [10, [0, 0, 0]], [11, [fuel, fuel, fuel]], [12, null]] };
  for (const s of SLOTS) fr.fuel[s] ||= [[0, null]];
  m.robots.R1 = { team, path: { f0: 10, step: 2, x: [x, x + 2], y: [1, 3], status: "dd" } }; m.tables = { scouting_summary: SLOTS.map((s) => ({ slot: s, total_fuel_est: s === "R1" ? fuel : null })) };
  return f;
};
test("two files of one export agree; other tracks, other fuel or another match do not", () => {
  const a = made("2026x_qm1", 1, 9, "610"), is = (b) => sameExport(a["meta.json"], b["frames.json"]);
  assert.ok(is(a)); assert.ok(is(made("2026x_qm1", 1.004, 9, "610")));   // the paths are rounded
  assert.ok(!is(made("2026x_qm1", 5, 9, "610"))); assert.ok(!is(made("2026x_qm1", 1, 12, "610"))); assert.ok(!is(made("2026x_qm2", 1, 9, "610")));
  const off = (change) => { const b = made("2026x_qm1", 1, 9, "610"); change(b["frames.json"]); return is(b); };
  assert.ok(!off((f) => { f.tracks.R1.y[0] = 5; })); assert.ok(!off((f) => { f.fuel.R1 = [[0, null]]; }));   // only the y differs; the fuel is held back in one
});
test("a part of the match was not shown: no total in one file, the count up to there in the other, and still one export", () => {
  const a = made("2026x_qm1", 1, 9, "610"), m = a["meta.json"], is = () => sameExport(m, a["frames.json"]);
  m.tables.scouting_summary[0].total_fuel_est = null;
  assert.ok(!is());                                      // held back in one file only
  m.not_shown = { periods: ["shift3"] }; assert.ok(is());
  a["frames.json"].tracks.R1.x[0] = 5; assert.ok(!is()); // the tracks are still compared
});
test("a match updated since the page was opened: never the old names over the new tracks", async () => {
  const id = "2026x_qm50", old = made(id, 1, 9, "610"), now = made(id, 5, 12, "1114");
  // the old meta.json is still in a cache under its version; the bucket has the new files
  serve((_, name, url, times) => (name === "meta.json" && times === 1 ? old : now)[name]);
  const m = await loadMatch(id);
  assert.deepEqual([m.meta.robots.R1.team, m.tracks.R1.x[0]], ["1114", 5]);
  assert.equal((await loadMeta(id)).robots.R1.team, "1114");
});
test("in the seconds between the two uploads the page says so, and works at the next try", async () => {
  const id = "2026x_qm51", old = made(id, 1, 9, "610"), now = made(id, 5, 12, "1114");
  let done = false; serve((_, name) => (name === "meta.json" && !done ? old : now)[name]);
  await assert.rejects(loadMatch(id), /being updated/);
  done = true; assert.equal((await loadMatch(id)).meta.robots.R1.team, "1114");
});
