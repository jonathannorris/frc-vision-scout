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

test("a ZIP is sent whole, kept briefly even with ?v=, and never through the cache", async () => {
  const r = await ask("/data/downloads/2026aa.zip?v=0123456789ab");
  assert.equal(r.status, 200);
  assert.equal(await r.text(), "PK-zip");
  const want = { "content-type": "application/zip", "content-length": "6", "cache-control": "public, max-age=300", "x-content-type-options": "nosniff", "cross-origin-resource-policy": "same-origin", "x-robots-tag": "noindex", "x-data-source": "r2" };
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

test("a verified export is cached for a year, ordinary JSON for five minutes", async () => {
  store["2026aa_qm1/meta.json"] = JSON.stringify({ exported_at: "2026-12-01" });
  const r = await ask("/data/2026aa_qm1/meta.json?v=2026-12-01");
  assert.deepEqual([r.status, r.headers.get("content-type"), cached.length], [200, "application/json", 1]);
  assert.equal(r.headers.get("cache-control"), "public, max-age=31536000, immutable");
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

test("the Worker allows only the four calendars, their summary and the team lists under lists", async () => {
  const calendars = [2024, 2025, 2026, 2027].map((y) => `lists/season-${y}.json`).concat([2024, 2025, 2027].map((y) => `lists/teams-${y}.json`));
  const others = ["lists/season-2028.json", "lists/season-202.json", "lists/teams-2026.json", "lists/start.json", "lists/scores.json", "lists/teams.json", "lists/data.json", "lists/event-search.json", "lists/2026aa.json", "br/lists/season-2026.json", "lists/seasons.json/x"];
  for (const name of [...calendars, "lists/seasons.json", ...others]) store[name] = "{}";
  assert.equal((await ask("/data/lists/seasons.json")).headers.get("Cache-Control"), "public, max-age=60");
  for (const key of calendars) assert.equal((await ask("/data/" + key)).status, 200);
  asked = [];
  for (const key of others) assert.equal((await ask("/data/" + key)).status, 404);
  assert.deepEqual(asked, []);
});

const id = "2026aa_qm1", key = `${id}/meta.json`, old = "2026-12-01T00:00:00+00:00", next = "2026-12-31T00:00:00+00:00";
const path = (v) => `/data/${key}?v=${encodeURIComponent(v)}`, year = "public, max-age=31536000, immutable";
const index = (exported_at) => JSON.stringify({ matches: [{ id, exported_at }], events: { "2026aa": { name: "Aa" } } });
const meta = (exported_at, score) => JSON.stringify({ id, exported_at,
  tba: { winner: "red", red: { score, teams: [1, 2, 3] }, blue: { score: 111, teams: [4, 5, 6] } },
  robots: Object.fromEntries(["R1", "R2", "R3", "B1", "B2", "B3"].map((s, i) => [s, { team: i + 1, alliance: i < 3 ? "red" : "blue" }])) });
const page = (method = "GET") => ask(`/_md/match/${id}`, { method, headers: { Accept: "text/markdown" } });
function publish(listed, file) {
  store["index.json"] = index(listed);
  store[key] = file;
  env.ASSETS = { fetch: async () => new Response(null) };
  const entries = new Map();
  globalThis.caches.default = {
    match: async (r) => entries.get(r.url)?.clone(),
    put: async (r, v) => entries.set(r.url, v),
  };
  return entries;
}
async function updating(method) {
  const r = await page(method);
  assert.equal(r.status, 503);
  assert.equal(r.headers.get("cache-control"), "no-store");
  assert.ok(+r.headers.get("retry-after") > 0);
  assert.equal(await r.text(), method === "HEAD" ? "" : "This match is being updated. Try again in a few minutes.\n");
}

test("index first: no earlier score under the new URL, then the right export stays cached", async () => {
  const entries = publish(next, meta(old, 350));
  const early = await ask(path(next), { headers: { "If-None-Match": `"${key}"` } });
  assert.equal(early.status, 503);
  assert.equal(early.headers.get("cache-control"), "no-store");
  await updating();
  assert.equal([...entries.keys()].filter((k) => k.includes(key)).length, 0);
  store[key] = meta(next, 349);
  assert.match(await (await page()).text(), /red 349 to blue 111/);
  const r = await ask(path(next));
  assert.equal(r.headers.get("x-data-source"), "cache");
  assert.equal(r.headers.get("cache-control"), year);
  assert.equal(await r.text(), store[key]);
  assert.equal((await ask(path(next), { headers: { "If-None-Match": `"${key}"` } })).status, 304);
});

test("file first: an old index or tab cannot keep the replacement as the old version", async () => {
  const entries = publish(old, meta(next, 349));
  await updating();
  store["index.json"] = index(next);
  for (const k of entries.keys()) if (k.endsWith("/index.json")) entries.delete(k); // one minute later
  assert.match(await (await page()).text(), /red 349 to blue 111/);
  const oldTab = await ask(path(old));
  assert.equal(oldTab.status, 503);
  assert.equal(oldTab.headers.get("cache-control"), "no-store");
  assert.equal((await ask(path(next))).headers.get("x-data-source"), "cache");
});

test("previous cache keys are unreachable, a wrong copy at today's key costs one bucket read and is replaced", async () => {
  const entries = publish(next, meta(next, 349)), wrong = new Response(meta(old, 350), { headers: { "Cache-Control": year } });
  entries.set(SITE + path(next), wrong);
  assert.equal(await (await ask(path(next))).text(), store[key]);
  const freshKey = [...entries.keys()].find((k) => k !== SITE + path(next));
  assert.equal(entries.get(freshKey).headers.get("cache-control"), year);
  entries.set(freshKey, wrong);
  asked = [];
  assert.match(await (await page()).text(), /red 349 to blue 111/);
  assert.equal(asked.filter(([, k]) => k === key).length, 1);
  assert.equal((await ask(path(next))).headers.get("x-data-source"), "cache");
});

test("listed match missing or without a matching export: retry, including HEAD, then recover", async () => {
  publish(next, null);
  await updating();
  await updating("HEAD");
  store[key] = JSON.stringify({ nested: { exported_at: next }, exported_at: old });
  await updating();
  store[key] = "{}";
  await updating();
  store[key] = "{";
  await updating();
  store[key] = meta(next, 349);
  assert.match(await (await page()).text(), /red 349 to blue 111/);
});

test("only the file's own version earns a year, even on a cache hit", async () => {
  publish(next, meta(next, 349));
  for (const k of ["season.json", "season_matches.json", "library/index.json", "library/2026aa.json"]) {
    store[k] = JSON.stringify({ generated_at: "then", version: "v1" }, null, 1);
    const url = `/data/${k}?v=v1`;
    for (let i = 0; i < 2; i++) assert.equal((await ask(url)).headers.get("cache-control"), year, k);
    assert.equal((await ask(`/data/${k}?v=then`)).headers.get("cache-control"), "no-store");
  }
  for (const k of [`${id}/frames.json`, "tba/2026aa.json", "downloads/index.json", "library/2026aa/1/a.jpg"]) {
    store[k] = JSON.stringify({ generated_at: "v1", items: [{ version: "v1" }] });
    for (let i = 0; i < 2; i++) assert.equal((await ask(`/data/${k}?v=v1`)).headers.get("cache-control"), "public, max-age=300", k);
  }
});

test("a tab can still read its own verified export after replacement", async () => {
  publish(old, meta(old, 350));
  assert.equal(await (await ask(path(old))).text(), meta(old, 350));
  store[key] = meta(next, 349);
  assert.equal(await (await ask(path(next))).text(), meta(next, 349));
  const r = await ask(path(old));
  assert.equal(r.headers.get("x-data-source"), "cache");
  assert.equal(await r.text(), meta(old, 350));
});

test("verification reads a bounded prefix across chunks and leaves the stream intact", async () => {
  const text = meta(next, 349), bytes = new TextEncoder().encode(text);
  let writer;
  const body = new ReadableStream({ start(c) { writer = c; c.enqueue(bytes.slice(0, 35)); c.enqueue(bytes.slice(35, 256)); } });
  const bucket = { get: async () => ({ body, uploaded: new Date(0), httpEtag: '"test"' }) };
  const r = await worker.fetch(new Request(SITE + path(next)), { PUBLIC: bucket }, { waitUntil() {} });
  assert.equal(r.headers.get("cache-control"), year);
  writer.enqueue(bytes.slice(256));
  writer.close();
  assert.equal(await r.text(), text);
});

test("a simulated match's video is saved, whole or from where it broke off, and nothing else of that bucket is served", async () => {
  const name = "sim_2026oncmp_f1m2_dec28_broadcast_1080p.mp4", body = "0123456789", got = [];
  const file = { size: 10, httpEtag: '"v"', uploaded: new Date(0) };
  const VIDEOS = { head: async (k) => (got.push(k), k === name ? file : null), get: async (k, o) => ({ ...file, body: new Response(o.range ? body.slice(o.range.offset, o.range.offset + o.range.length) : body).body }) };
  const get = (p, headers = {}, method = "GET") => worker.fetch(new Request(`${SITE}/data/videos/${p}`, { headers, method }), { ...env, VIDEOS }, { waitUntil() {} });
  const r = await get(name);
  assert.deepEqual([r.status, r.headers.get("content-disposition"), r.headers.get("content-length"), await r.text()], [200, `attachment; filename="${name}"`, "10", body]);
  const part = await get(name, { Range: "bytes=4-" }); assert.deepEqual([part.status, part.headers.get("content-range"), await part.text()], [206, "bytes 4-9/10", "456789"]);
  assert.equal((await get(name, { Range: "bytes=4-", "If-Range": '"old"' })).status, 200); assert.equal((await get(name, { Range: "bytes=10-" })).status, 416);
  assert.deepEqual([(await get(name, {}, "HEAD")).headers.get("content-length"), (await get(name, { "If-None-Match": '"v"' })).status], ["10", 304]);
  assert.equal((await get(name, { Referer: "https://example.com/" })).status, 403);
  assert.equal((await get("sim_2026oncmp_f1m3_dec28_broadcast_1080p.mp4")).status, 404); got.length = 0;
  for (const p of ["clip.mp4", "sim_2026oncmp_f1m2_data.zip", `x/${name}`, `${name}.txt`, `..%2f${name}`, "training/x.tar"]) assert.equal((await get(p)).status, 404, p);
  assert.deepEqual([got, cached], [[], []]);
});
