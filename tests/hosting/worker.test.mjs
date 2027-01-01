// hosting/src/worker.js: the Data page's ZIPs, and that the match files are answered as before. Run: node --test tests/hosting/*.test.mjs
import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import worker from "../../hosting/src/worker.js";

const SITE = "https://frcscout.app";
let store, asked, cached;
const object = (key, body) => body && { body: new Response(store[key]).body, size: store[key].length, httpEtag: `"${key}"`, uploaded: new Date(0), httpMetadata: { contentType: "application/json" } };
const env = { DATA: { get: async (k) => { asked.push(["get", k]); return object(k, store[k]); }, head: async (k) => { asked.push(["head", k]); return object(k, store[k]); } }, PUBLIC: { get: async () => null, head: async () => null } };
beforeEach(() => {
  store = { "downloads/2026aa.zip": "PK-zip", "downloads/index.json": "{}", "2026aa_qm1/meta.json": "{}" };
  asked = []; cached = [];
  globalThis.caches = { default: { match: async () => undefined, put: async (r) => { cached.push(r.url); } } };
});
const ask = (path, init) => worker.fetch(new Request(SITE + path, init), env, { waitUntil() {} });

test("a ZIP is sent whole, for a year with its version, and never through the cache", async () => {
  const r = await ask("/data/downloads/2026aa.zip?v=0123456789ab");
  assert.equal(r.status, 200);
  assert.equal(await r.text(), "PK-zip");
  const want = { "content-type": "application/zip", "content-length": "6", "cache-control": "public, max-age=31536000, immutable", "x-content-type-options": "nosniff", "cross-origin-resource-policy": "same-origin", "x-robots-tag": "noindex", "x-data-source": "r2" };
  for (const [k, v] of Object.entries(want)) assert.equal(r.headers.get(k), v, k);
  assert.equal(r.headers.get("access-control-allow-origin"), null);
  assert.deepEqual(cached, []);
  assert.equal((await ask("/data/downloads/2026aa.zip")).headers.get("cache-control"), "public, max-age=300");
});

test("HEAD and an unchanged copy send no body", async () => {
  const h = await ask("/data/downloads/2026aa.zip", { method: "HEAD" });
  assert.deepEqual([h.status, h.headers.get("content-length"), await h.text()], [200, "6", ""]);
  assert.deepEqual(asked, [["head", "downloads/2026aa.zip"]]);
  assert.equal((await ask("/data/downloads/2026aa.zip", { headers: { "If-None-Match": '"downloads/2026aa.zip"' } })).status, 304);
});

test("a ZIP is served only as downloads/<event>.zip, and only to this site or a direct request", async () => {
  Object.assign(store, { "2026aa.zip": "x", "downloads/x/2026aa.zip": "x", "downloads/all.zip": "x", "_sync/2026aa.zip": "x" });
  for (const p of ["2026aa.zip", "downloads/x/2026aa.zip", "downloads/all.zip", "_sync/2026aa.zip", "downloads/2026AA.zip", "downloads/2026aa.zip/", "downloads/%2e%2e/2026aa.zip"]) assert.equal((await ask(`/data/${p}`)).status, 404, p);
  assert.deepEqual(asked, []);
  assert.equal((await ask("/data/downloads/2026bb.zip")).status, 404);
  assert.equal((await ask("/data/downloads/2026aa.zip", { headers: { Referer: "https://example.com/" } })).status, 403);
  assert.equal((await ask("/data/downloads/2026aa.zip", { method: "POST" })).status, 405);
});

test("JSON files are cached as before", async () => {
  const r = await ask("/data/2026aa_qm1/meta.json?v=2026-12-01");
  assert.deepEqual([r.status, r.headers.get("content-type"), cached.length], [200, "application/json", 1]);
  assert.equal((await ask("/data/downloads/index.json")).headers.get("cache-control"), "public, max-age=300");
  store["queue.json"] = "{}";
  assert.equal((await ask("/data/queue.json")).headers.get("cache-control"), "public, max-age=300");   // new every hour, asked for without a version
});

test("only the site's own kinds of files are served, whatever else is in the bucket", async () => {
  const mine = ["index.json", "field.json", "season.json", "season_matches.json", "2026aa_qm1/meta.json", "2026aa_qm1/frames.json", "tba/2026aa.json", "statbotics/2026aa.json", "statbotics/season_2026.json", "library/index.json", "library/2026aa.json", "replay3d/team_types.json", "downloads/index.json", "queue.json"];
  const other = ["frc-2026/season/jobs.json", "frc-2026%2Fseason%2Fjobs.json", "frc-2026/index.json", "frc-2026/2026aa_qm1/meta.json", "frc-2026/2026aa/2026aa_qm1.mp4", "tba/../frc-2026/season/jobs.json", "tba/%2e%2e/frc-2026/season/jobs.json", "jobs.json", "2026aa_qm1/other.json", "library/x/2026aa.json", "_sync/manifest.json", "_history/index.20261223T000000Z.json"];
  for (const k of [...mine, ...other.map(decodeURIComponent)]) store[k] = "{}";
  for (const k of mine) assert.equal((await ask(`/data/${k}`)).status, 200, k);
  asked = [];
  for (const k of other) for (const q of ["", "?v=1"]) assert.equal((await ask(`/data/${k}${q}`)).status, 404, k);
  assert.deepEqual(asked, []);   // refused by name: the bucket is not even asked
});

for (const year of [2024, 2025, 2026]) test(`nothing under frc-${year}/ is served: any type, any spelling, with or without a version`, async () => {
  const names = ["season/jobs.json", "season/jobs.csv", "2026aa/2026aa_qm1.mp4", "2026aa/2026aa_qm1.webm", "2026aa/2026aa_qm1.mkv", "x.jpg", "2026aa.zip", "index.json", ""];
  const paths = names.flatMap((n) => [`frc-${year}/${n}`, `frc-${year}%2F${n.replaceAll("/", "%2F")}`, `frc-${year}%2f${n}`, `FRC-${year}/${n}`, `%66rc-${year}/${n}`, `frc%2D${year}/${n}`, `/frc-${year}/${n}`, `./frc-${year}/${n}`, `library/%2e%2e/frc-${year}/${n}`]);
  for (const n of names) for (const p of [`frc-${year}/`, `FRC-${year}/`, `/frc-${year}/`]) store[p + n] = "{}";
  for (const p of paths) for (const q of ["", "?v=1"]) for (const method of ["GET", "HEAD"]) assert.equal((await ask(`/data/${p}${q}`, { method })).status, 404, p);
  assert.deepEqual([asked, cached], [[], []]);
});

test("match data comes from the public bucket, the old one only fills gaps, photos are never looked for in public", async () => {
  const seen = [];
  const both = { DATA: env.DATA, PUBLIC: { get: async (k) => { seen.push(k); return k === "field.json" ? { ...object("field.json", "x"), body: new Response("new").body } : null; } } };
  store["field.json"] = "old"; store["library/index.json"] = "{}";
  const get = (path) => worker.fetch(new Request(SITE + path), both, { waitUntil() {} });
  assert.equal(await (await get("/data/field.json")).text(), "new");
  assert.equal(await (await get("/data/2026aa_qm1/meta.json")).text(), "{}");
  assert.equal((await get("/data/library/index.json")).status, 200);
  assert.deepEqual(seen, ["field.json", "2026aa_qm1/meta.json"]);
});

test("the Worker allows only the four calendars and their summary under lists", async () => {
  const calendars = [2024, 2025, 2026, 2027].map((y) => `lists/season-${y}.json`);
  const others = ["lists/season-2028.json", "lists/season-202.json", "lists/start.json", "lists/event-search.json", "lists/2026aa.json", "br/lists/season-2026.json", "lists/seasons.json/x"];
  for (const name of [...calendars, "lists/seasons.json", ...others]) store[name] = "{}";
  assert.equal((await ask("/data/lists/seasons.json")).headers.get("Cache-Control"), "public, max-age=60");
  for (const key of calendars) assert.equal((await ask("/data/" + key)).status, 200);
  asked = [];
  for (const key of others) assert.equal((await ask("/data/" + key)).status, 404);
  assert.deepEqual(asked, []);
});
