// Loading a match's two files (js/data.js loadMatch, loadMeta).
import { test } from "node:test";
import assert from "node:assert/strict";
import { KEEP_MATCHES, loadMatch, loadMeta, SLOTS } from "../../dashboard/js/data.js";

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
