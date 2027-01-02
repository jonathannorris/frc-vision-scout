// Where the data files are (js/datahome.js): the public address on the site, /data/ on any other server.
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dataUrl, fetchJson, loadFailed, loadHelpHtml, mailTo, PUBLIC_DATA } from "../../dashboard/js/datahome.js";
import { FILES, KEYS, script } from "../../dashboard/js/datapage.js";

test("the site reads from the public address, other servers from their own /data/", () => {
  assert.equal(dataUrl("a/meta.json", "2026-12-01T00:00:00+00:00", "frcscout.app"), "https://data.frcscout.app/a/meta.json?v=2026-12-01T00%3A00%3A00%2B00%3A00");
  assert.equal(dataUrl("index.json", null, "frcscout.app"), "https://data.frcscout.app/index.json");
  for (const h of ["localhost", "127.0.0.1", ""]) assert.equal(dataUrl("index.json", null, h), "/data/index.json");
});
test("the site's policy lets the pages read from it, and no page asks for /data/ by itself but for the photos and the video downloads", () => {
  const read = (f) => readFileSync(new URL(`../../dashboard/${f}`, import.meta.url), "utf8");
  assert.match(read("server.py"), /DATA_HOST = "https:\/\/data\.frcscout\.app"/); assert.match(read("server.py"), /connect-src 'self' \{DATA_HOST\};/);
  assert.equal(PUBLIC_DATA, "https://data.frcscout.app/");
  for (const f of readdirSync(new URL("../../dashboard/js/", import.meta.url)).filter((f) => f.endsWith(".js") && !["datahome.js", "training.js"].includes(f)))
    assert.ok(!/["'`]\/?data\/[\w$.]/.test(read(`js/${f}`).replace(/^\s*\/\/.*$/gm, "").replace("`/data/videos/", "")), f);
  assert.match(script("2026onnob"), /"https:\/\/data\.frcscout\.app\/downloads\/"/);
});
test("the files named for other apps are files the site has", () => {
  const re = new RegExp(readFileSync(new URL("../../hosting/src/worker.js", import.meta.url), "utf8").match(/const KEY_RE = \/(.*)\/;/)[1]);
  for (const [, , open] of FILES) assert.ok(re.test(open) || /^downloads\/\w+\.zip$/.test(open), open);
});
test("the example names are real events and matches, in the form the files have", () => {
  for (const [k] of KEYS) assert.match(k, /^2026[a-z]+\d?(?:_(?:qm\d+|sf\d+m1|f1m\d))?$/);
  const index = process.env.DASHBOARD_DATA ? `${process.env.DASHBOARD_DATA}/index.json` : new URL("../../data/dashboard/index.json", import.meta.url);
  if (!existsSync(index)) return;
  const { matches, events } = JSON.parse(readFileSync(index, "utf8")), ids = new Set(matches.map((m) => m.id));
  for (const [k] of KEYS) assert.ok(k.includes("_") ? ids.has(k) : events[k], k);
});
test("a broken connection is tried again; a missing file is not", async () => {
  const real = globalThis.fetch; let n = 0;
  const run = (answer) => { n = 0; globalThis.fetch = async () => answer(++n); return fetchJson("/data/index.json", {}, [0, 0]); };
  const down = () => { throw new TypeError("Failed to fetch"); };
  try {
    assert.deepEqual(await run((i) => (i < 3 ? down() : { ok: true, json: async () => ({ a: 1 }) })), { a: 1 }); assert.equal(n, 3);
    await assert.rejects(run(() => ({ ok: false, status: 404 })), /HTTP 404/); assert.equal(n, 1);
    const e = await run(down).catch((x) => x); assert.equal(n, 3);
    assert.match(loadFailed(e, "frcscout.app"), /network may be blocking data\.frcscout\.app/);
    assert.match(loadFailed(e, "localhost"), /dashboard_export/);
    assert.doesNotMatch(loadFailed(new TypeError("x is undefined"), "frcscout.app"), /blocking|dashboard_export/);
  } finally { globalThis.fetch = real; }
});
test("the email begun for a visitor has the connection, never the IP address or browser", () => {
  const mail = decodeURIComponent(mailTo("fl=1\nh=frcscout.app\nip=203.0.113.9\nuag=Mozilla\ncolo=YYZ\nhttp=h3\ntls=TLSv1.3\nsni=encrypted\n", "https://frcscout.app/events"));
  assert.match(mail, /^mailto:frcvisionscout@gmail\.com\?/); assert.match(mail, /colo=YYZ, http=h3, tls=TLSv1\.3, sni=encrypted/); assert.match(mail, /Page: https:\/\/frcscout\.app\/events/);
  assert.doesNotMatch(mail, /203\.0|Mozilla/);
  assert.match(loadHelpHtml(), /data\.frcscout\.app\/cdn-cgi\/trace/);
});
