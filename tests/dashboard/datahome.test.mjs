// Where the data files are (js/datahome.js): the public address on the site, /data/ on any other server.
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dataUrl, PUBLIC_DATA } from "../../dashboard/js/datahome.js";
import { FILES, KEYS, script } from "../../dashboard/js/datapage.js";

test("the site reads from the public address, other servers from their own /data/", () => {
  assert.equal(dataUrl("a/meta.json", "2026-12-01T00:00:00+00:00", "frcscout.app"), "https://data.frcscout.app/a/meta.json?v=2026-12-01T00%3A00%3A00%2B00%3A00");
  assert.equal(dataUrl("index.json", null, "frcscout.app"), "https://data.frcscout.app/index.json");
  for (const h of ["localhost", "127.0.0.1", ""]) assert.equal(dataUrl("index.json", null, h), "/data/index.json");
});
test("the site's policy lets the pages read from it, and no page asks for /data/ by itself but for the photos", () => {
  const read = (f) => readFileSync(new URL(`../../dashboard/${f}`, import.meta.url), "utf8");
  assert.match(read("server.py"), /DATA_HOST = "https:\/\/data\.frcscout\.app"/); assert.match(read("server.py"), /connect-src 'self' \{DATA_HOST\};/);
  assert.equal(PUBLIC_DATA, "https://data.frcscout.app/");
  for (const f of readdirSync(new URL("../../dashboard/js/", import.meta.url)).filter((f) => f.endsWith(".js") && !["datahome.js", "training.js"].includes(f)))
    assert.ok(!/["'`]\/?data\/[\w$.]/.test(read(`js/${f}`).replace(/^\s*\/\/.*$/gm, "")), f);
  assert.match(script("2026onnob"), /"https:\/\/data\.frcscout\.app\/downloads\/"/);
});
test("the files named for other apps are files the site has", () => {
  const re = new RegExp(readFileSync(new URL("../../hosting/src/worker.js", import.meta.url), "utf8").match(/const KEY_RE = \/(.*)\/;/)[1]);
  for (const [, , open] of FILES) assert.ok(re.test(open) || /^downloads\/\w+\.zip$/.test(open), open);
});
test("the example names are real events and matches, in the form the files have", () => {
  for (const [k] of KEYS) assert.match(k, /^2026[a-z]+\d?(?:_(?:qm\d+|sf\d+m1|f1m\d))?$/);
  const index = new URL("../../data/dashboard/index.json", import.meta.url);
  if (!existsSync(index)) return;
  const { matches, events } = JSON.parse(readFileSync(index, "utf8")), ids = new Set(matches.map((m) => m.id));
  for (const [k] of KEYS) assert.ok(k.includes("_") ? ids.has(k) : events[k], k);
});
