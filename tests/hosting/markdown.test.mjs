// hosting/src/markdown.js: which requests get markdown, the headers, unknown pages, and that its numbers are the site's own. Run: node --test tests/hosting/*.test.mjs
// The numbers are checked on the real files in data/dashboard (or the folder in DASHBOARD_DATA); without them those tests are skipped.
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import worker from "../../hosting/src/worker.js";
import * as M from "../../hosting/src/markdown.js";
import { SLOTS, sortIndex, toFt, unofficialEvents } from "../../dashboard/js/data.js";
import { TBA, nickname } from "../../dashboard/js/tba.js";
import { robotNumbers } from "../../dashboard/js/stats.js";
import { teamEvents, seasonOf, throwsWords } from "../../dashboard/js/teampage.js";
import { eventRows } from "../../dashboard/js/pages.js";
import { fx, int } from "../../dashboard/js/home.js";

const SITE = "https://frcscout.app", MD = { Accept: "text/markdown" }, root = new URL("../../", import.meta.url);
const HTML_HEADERS = { "Content-Type": "text/html; charset=utf-8", Vary: "Accept", "Content-Security-Policy": "default-src 'self'", "Referrer-Policy": "strict-origin-when-cross-origin" };
globalThis.caches = { default: { match: async () => undefined, put: async () => {} } };
function site(read) {
  const asked = [], env = {
    PUBLIC: { get: async () => null },
    DATA: { get: async (k) => { asked.push(k); const b = read(k); return b && { body: new Response(b).body, size: b.length, httpEtag: '"x"', uploaded: new Date(0), httpMetadata: { contentType: "application/json" } }; } },
    ASSETS: { fetch: async (r) => { const p = new URL(r.url).pathname; return p.startsWith("/img/") ? new Response(fs.readFileSync(new URL(`dashboard${p}`, root))) : new Response(r.method === "HEAD" ? null : `<html>${p}`, { headers: HTML_HEADERS }); } },
  };
  return { asked, ask: (path, headers = MD, method = "GET") => worker.fetch(new Request(`${SITE}/_md${path}`, { headers, method }), env, { waitUntil() {} }) };
}

// ------------------------------------------------------------------ a site with one event, one match and one team that has a troublesome name
const slot = (n) => [n, n, n, n, null, null, n, n, "A", n, n, n, n, 0, n];
const small = {
  "index.json": { generated_at: "2026-12-26T00:00:00+00:00", matches: [{ id: "2026aa_qm1", exported_at: "2026-12-26T00:00:00+00:00", youtube_id: "abc", teams: { R1: "1", R2: "2", R3: "3", B1: "4", B2: "5", B3: "6" }, event_key: "2026aa", tba_match_key: "2026aa_qm1", tba_label: "Qual 1" }],
    teams: { 1: [{ match: "2026aa_qm1", slot: "R1", alliance: "red" }] }, events: { "2026aa": { file: "tba/2026aa.json", name: "Aa Regional", short_name: "Aa", start_date: "2026-03-05", end_date: "2026-03-07" } }, season: { file: "season.json", version: "s1" }, season_matches: { file: "season_matches.json", version: "m1" } },
  "season.json": { generated_at: "x", version: "s1", min_matches: 3, match_ids: ["2026aa_qm1"], season: { matches: 1, levels: { qm: 1, playoff: 0 }, totals: {}, teams: 1, events: 1 }, events: { "2026aa": { matches: 1, name: "Aa Regional", teams: 1 } }, teams: { 1: { season: { n: 1, fuel: null, fuel_lo: null, fuel_hi: null, auto: null, tele: null }, events: { "2026aa": { n: 1, fuel: null, fuel_lo: null, fuel_hi: null, auto: null, tele: null } } } } },
  "season_matches.json": { version: "m1", slots: SLOTS, fields: ["fuel", "fuel_lo", "fuel_hi", "auto", "pass_own", "pass_own_land", "dead_s", "dist_m", "grade", "def_s", "att", "att_lo", "att_hi", "att_few", "defd_s"], matches: { "2026aa_qm1": { bar: [1, 2], s: [slot(null), slot(1), slot(2), slot(3), slot(4), slot(5)] } } },
  "tba/2026aa.json": { event: { name: "Aa Regional" }, teams: { 1: { nickname: "A | [b](http://x) <i>*c*" } }, matches: [], rankings: null },
};
const mini = (space) => site((k) => small[k] && JSON.stringify(small[k], null, space));

test("Accept: markdown only when it is named and not ranked below HTML", () => {
  for (const a of ["text/markdown", "Text/Markdown", "text/markdown, */*", "text/markdown, text/html, */*", "text/markdown;q=0.9, text/html;q=0.8", "text/html;q=0.5,text/markdown ; q=0.7", "text/markdown;variant=GFM"]) assert.equal(M.wantsMarkdown(a), true, a);
  for (const a of ["", null, "*/*", "text/*", "text/html", "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,*/*;q=0.8", "text/markdown;q=0", "text/html, text/markdown;q=0.9", "text/markdown;q=0.5, */*", "text/markdownx", "text/markdown;q=x"]) assert.equal(M.wantsMarkdown(a), false, String(a));
});

test("the answer's headers, for GET and HEAD, with the HTML page's policy", async () => {
  const S = mini();
  for (const method of ["GET", "HEAD"]) {
    const r = await S.ask("/team/1", MD, method), want = { "content-type": "text/markdown; charset=utf-8", vary: "Accept", "x-content-type-options": "nosniff", "content-security-policy": "default-src 'self'", "referrer-policy": "strict-origin-when-cross-origin", "access-control-allow-origin": null };
    assert.equal(r.status, 200);
    for (const [k, v] of Object.entries(want)) assert.equal(r.headers.get(k), v, k);
    assert.equal((await r.text()) === "", method === "HEAD");
  }
  assert.equal((await S.ask("/events", MD, "POST")).status, 405);
});

test("a request that ranks HTML higher gets the page, one that never named markdown gets nothing here", async () => {
  const S = mini(), r = await S.ask("/team/1", { Accept: "text/html, text/markdown;q=0.5" });
  assert.deepEqual([r.status, r.headers.get("content-type"), r.headers.get("vary"), await r.text()], [200, "text/html; charset=utf-8", "Accept", "<html>/team/1"]);
  for (const h of [{}, { Accept: "*/*" }, { Accept: "text/html" }]) assert.equal((await S.ask("/team/1", h)).status, 404);
  assert.deepEqual(S.asked, []);
});

test("unknown pages are a 404 in markdown, and say nothing of what they are", async () => {
  const S = mini();
  for (const p of ["/x", "/review/", "/review", "/training", "/data/", "/data/index.json", "/event", "/event/2026zz", "/event/2026AA", "/event/2026aa/x", "/team/2", "/team/01", "/team/1x", "/match/2026aa_qm2", "/match/2026aa", "/match/2026aa_qm1/x", "/constructor", "/toString", "/__proto__", "/constructor/x", "/team/%", "/teams/1", '/match/2026aa_qm1","x'])
    { const r = await S.ask(p); assert.deepEqual([r.status, r.headers.get("content-type")], [404, "text/markdown; charset=utf-8"], p); assert.doesNotMatch(await r.text(), /review/i); }
  // a match whose file is in the bucket but which the site does not list
  const hidden = site((k) => (k === "2026aa_qm9/meta.json" ? "{}" : small[k] && JSON.stringify(small[k])));
  assert.equal((await hidden.ask("/match/2026aa_qm9")).status, 404);
  assert.deepEqual(hidden.asked, ["index.json"]);
});

test("the tabs of a page are the same text; a name cannot be markup; not known is a dash, never 0", async () => {
  const S = mini(), a = await (await S.ask("/team/1")).text();
  for (const p of ["/team/1/", "/team/1/auto", "/team/1/matches"]) assert.equal(await (await S.ask(p)).text(), a, p);
  assert.match(a, /^# Team 1, A \\\| \\\[b\\\]\(http:\/\/x\) \\<i\\>\\\*c\\\*$/m);
  assert.match(a, /\| \[Qual 1\]\(https:\/\/frcscout\.app\/match\/2026aa_qm1\) \| – \| – \| – \| – \| – \| – \| – \| – \|/);
  for (const p of ["/event/2026aa", "/event/2026aa/matches", "/events", "/"]) assert.equal((await S.ask(p)).status, 200, p);
});

test("files written with spaces give the same text", async () => {
  for (const p of ["/", "/events", "/event/2026aa", "/team/1", "/teams"]) assert.equal(await (await mini(1).ask(p)).text(), await (await mini().ask(p)).text(), p);
});

test("without the data: 503; season numbers held back: the page without them", async () => {
  assert.equal((await site(() => null).ask("/events")).status, 503);
  const { season, season_matches, ...held } = small["index.json"], S = site((k) => (k === "index.json" ? JSON.stringify(held) : small[k] && JSON.stringify(small[k])));
  assert.match(await (await S.ask("/team/1")).text(), /No numbers from video/);
  assert.ok(!S.asked.includes("season.json"));
  for (const p of ["/", "/events", "/teams", "/event/2026aa"]) assert.equal((await S.ask(p)).status, 200, p);
});

test("numbers of another build than the index's are not put beside its teams, nor a replay's score beside the first play's", async () => {
  const other = (k) => site((n) => small[n] && JSON.stringify(n === k ? { ...small[n], version: "new" } : small[n]));
  assert.match(await (await other("season.json").ask("/team/1")).text(), /No numbers from video/);
  assert.doesNotMatch(await (await other("season_matches.json").ask("/team/1")).text(), /Match by match/);
  const o = { key: "2026aa_qm1", label: "Qual 1", comp_level: "qm", set: 1, number: 1, winner: "red", red: { teams: [1, 2, 3], surrogates: [], score: 130 }, blue: { teams: [4, 5, 6], surrogates: [], score: 110 } };
  const team = async (more) => { const f = structuredClone(small); f["tba/2026aa.json"].matches = [o]; Object.assign(f["season_matches.json"].matches["2026aa_qm1"], more); return (await site((k) => f[k] && JSON.stringify(f[k])).ask("/team/1")).text(); };
  assert.match(await team({}), /won 130–110/); assert.doesNotMatch(await team({ video_of_replayed_play: true }), /130/);
});

// ------------------------------------------------------------------ the real files
const D = process.env.DASHBOARD_DATA ? new URL(`file://${process.env.DASHBOARD_DATA.replace(/\/?$/, "/")}`) : new URL("data/dashboard/", root);
const has = fs.existsSync(new URL("index.json", D)), skip = has ? false : "no data/dashboard here", file = (k) => { try { return fs.readFileSync(new URL(k, D), "utf8"); } catch { return null; } };
const real = site(file), json = (k) => JSON.parse(file(k)), text = async (p) => { const r = await real.ask(p); assert.equal(r.status, 200, p); return r.text(); };
let app, season, figs;
if (has) {
  const index = sortIndex(json("index.json")), d = json("season_matches.json");
  figs = Object.assign(d, { get: (id, s) => { const m = d.matches[id], i = d.slots.indexOf(s); return m && m.s[i] ? Object.fromEntries(d.fields.map((k, j) => [k, m.s[i][j]])) : null; } });
  season = json("season.json"); app = { index, matchById: new Map(index.matches.map((m) => [m.id, m])) };
  TBA.index = index; for (const [ek, e] of Object.entries(index.events)) TBA.events[ek] = json(e.file);
}
const rowsOf = (s, part) => s.split("\n").filter((l) => l.startsWith("| ") && l.includes(part)).map((l) => l.slice(2, -2).split(" | "));
// an index without off-season events has none of either
const offEvents = () => Object.keys(app.index.events).filter((ek) => app.index.events[ek].offseason), pageTeams = () => Object.keys(app.index.teams).filter((t) => !unofficialEvents(app.index, t).length);
const TEAMS = ["1114", "610", "8349", "148", "9401"], EVENTS = ["2026oncmp", "2026oncmp2", "2026alhu", "2026arc"], MATCHES = ["2026oncmp_f1m2", "2026onnob_sf7m1", "2026txcmp2_qm6", "2026alhu_qm11", "2026oncmp2_qm75"];

test("the parts cut out of the big files are what parsing the whole file gives", { skip }, () => {
  const I = file("index.json"), S = file("season.json"), F = file("season_matches.json"), index = json("index.json"), raw = json("season_matches.json");
  assert.deepEqual(M.indexEvents(I), index.events);
  assert.deepEqual(M.seasonAll(S), season.season); assert.deepEqual(M.seasonEvents(S), season.events);
  for (const ek of Object.keys(index.events)) assert.deepEqual(M.indexMatches(I, ek), index.matches.filter((m) => m.event_key === ek), ek);
  const heads = M.seasonHeads(S); assert.deepEqual(heads.map((h) => h.team).sort(), Object.keys(season.teams).filter((t) => season.teams[t].season).sort()); // a team without an official match has no season
  for (const h of heads) for (const k of ["n", "fuel", "fuel_lo", "fuel_hi", "auto"]) assert.equal(h[k], season.teams[h.team].season[k], h.team);
  let at = 0;
  for (const t of Object.keys(season.teams)) { const p = M.seasonTeam(S, t, at); assert.deepEqual(p.v, season.teams[t], t); at = p.at; assert.deepEqual(M.indexTeam(I, t), index.teams[t]); }
  assert.deepEqual(M.figuresOf(F, Object.keys(raw.matches)).matches, raw.matches);
});

for (const ek of EVENTS) test(`event ${ek}: its teams' numbers and its matches are the site's`, { skip }, async () => {
  const s = await text(`/event/${ek}`), teams = Object.entries(season.teams).filter(([, t]) => t.events[ek]), rows = eventRows(app, ek), got = rowsOf(s, `${SITE}/team/`), head = rowsOf(s, "Scoring attempts")[0];
  assert.equal(got.length, teams.length);
  for (const [team, t] of teams) {
    const v = t.events[ek], r = Object.fromEntries(got.find((x) => x[0] === `[${team}](${SITE}/team/${team})`).map((c, i) => [head[i], c]));
    assert.equal(r.Fuel, v.fuel === null ? "–" : `${fx(v.fuel)} (${fx(v.fuel_lo)} to ${fx(v.fuel_hi)})`); assert.equal(r["Auto fuel"], fx(v.auto, 1));
    assert.equal(r["Distance, ft"], fx(toFt(v.dist_m))); assert.equal(r["Top speed, ft/s"], fx(toFt(v.spd_p95), 1)); assert.equal(r["Scoring attempts"].replace("\\*", ""), fx(v.att, 1));
  }
  assert.deepEqual([...s.matchAll(/\/match\/([a-z0-9_]+)\)/g)].map((m) => m[1]), rows.filter((r) => r.t).map((r) => r.t.id)); // the same matches in the same order
  for (const r of rows.filter((x) => x.o && x.o.red.score !== null)) assert.ok(rowsOf(s, r.t ? `/match/${r.t.id})` : `${r.label} (no replay)`).some((c) => c[3] === `${r.o.red.score}–${r.o.blue.score}`), r.label);
});

for (const team of TEAMS) test(`team ${team}: averages and matches are the site's`, { skip }, async () => {
  const s = await text(`/team/${team}`), evs = teamEvents(app, team, figs).filter((e) => e.games.length), v = season.teams[team].season, all = rowsOf(s, "All | ")[0];
  assert.ok(s.startsWith(`# Team ${team}, ${nickname(team)}`));
  assert.deepEqual(all.slice(0, 4), ["All", int(v.n), `${fx(v.fuel)} (${fx(v.fuel_lo)} to ${fx(v.fuel_hi)})`, fx(v.auto, 1)]);
  assert.equal(v.n, seasonOf(evs).reduce((n, e) => n + season.teams[team].events[e.ek].n, 0)); // the off-season matches are in none of the averages
  for (const { ek, off } of evs) {
    const row = rowsOf(s, `${SITE}/event/${ek})`)[0];
    assert.equal(row[1], int(season.teams[team].events[ek].n));
    assert.equal(s.indexOf(`/event/${ek})`) > s.indexOf("## Off-season") && s.includes("## Off-season"), !!off, ek);
    if (off) continue; // no EPA and no OPR there
    assert.deepEqual(row.slice(-2), [fx(season.teams[team].events[ek].sb?.fuel, 1), fx(TBA.events[ek].coprs?.[team]?.fuel_total, 1)]);
  }
  const games = evs.flatMap((e) => e.games), n = (x) => fx(x), got = rowsOf(s, `${SITE}/match/`);
  assert.deepEqual(got, games.map((g) => [`[${g.label}](${SITE}/match/${g.id})`, g.res ? `${g.res} ${g.score}` : "–", g.fuel === null ? "–" : `${n(g.fuel)} (${g.lo} to ${g.hi})`, n(g.auto), g.attMin ? `at least ${Math.round(g.attMin)}` : n(g.att), n(g.def_s), n(g.defd_s), n(g.dist_m), n(g.dead_s)]));
  const blind = throwsWords(games, app.matchById);
  assert.equal(/no camera shows/.test(s), !!blind);
});

for (const id of MATCHES) test(`match ${id}: each robot's numbers are the site's`, { skip }, async () => {
  const s = await text(`/match/${id}`), meta = json(`${id}/meta.json`), rows = s.split("## Robots")[1].split("\n").filter((l) => /^\| \[?[\dRB]/.test(l)).map((l) => l.slice(2, -2).split(" | "));
  assert.equal(rows.length, 6);
  SLOTS.forEach((slot, i) => {
    const n = robotNumbers(meta, slot, figs), r = rows[i], or = (v, lo, hi) => (v === null ? "not known" : `${v} (${lo} to ${hi})`);
    assert.ok(r[0].includes(meta.robots[slot].team), slot);
    if (!n) { assert.match(r[3], /did not play|left out/); return; }
    assert.equal(r[3], or(n.fuel, ...n.range.fuel)); assert.equal(r[4], or(n.auto, ...n.range.auto));
    assert.equal(r[5], n.att === null ? "–" : n.few ? `at least ${n.att}` : `${n.att} (${n.range.att.join(" to ")})`);
    assert.deepEqual([r[6], r[7]], [fx(n.def), fx(n.defd)]); assert.equal(r[8], n.ft === null ? "not known" : fx(n.ft));
  });
  assert.ok(s.includes(`red ${meta.tba.red.score} to blue ${meta.tba.blue.score}.`));
});

test("a match with parts that were not shown says so, and has no 0 for what is not known", { skip }, async () => {
  for (const id of ["2026txcmp2_qm6", "2026alhu_qm11"]) { const s = await text(`/match/${id}`); assert.match(s, /not known either|not known\./); assert.doesNotMatch(s.split("## Robots")[1], /\| 0 \|/); }
});

test("the homepage, the lists and the data page", { skip }, async () => {
  const h = await text("/"), a = season.season, n = Object.values(season.teams).filter((t) => t.season).length; // a team with withheld numbers counts too
  assert.ok(h.includes(`${int(a.matches)} matches, ${int(n)} teams and ${int(a.events)} events`));
  const e = await text("/events"); for (const ek of Object.keys(season.events)) assert.ok(rowsOf(e, `/event/${ek})`)[0][2] === int(season.events[ek].matches), ek);
  assert.match(e, /\[Ontario Provincial Championship\]\(https:\/\/frcscout\.app\/event\/2026oncmp\)/);
  const t = await text("/teams"); assert.deepEqual(t.split("## All teams by number")[1].trim().split(", ").sort(), pageTeams().sort());
  for (const ek of offEvents()) assert.ok(e.indexOf(`/event/${ek})`) > e.indexOf("## Off-season") && e.includes("## Off-season"), ek); // listed on their own
  const best = Object.entries(season.teams).filter(([, x]) => x.season?.n >= 3).sort((x, y) => y[1].season.fuel - x[1].season.fuel)[0][0]; assert.equal(rowsOf(t, "/team/")[0][1], `[${best}](${SITE}/team/${best})`);
  const d = await text("/data"); for (const [ek, z] of Object.entries(json("downloads/index.json").events)) assert.ok(d.includes(`https://data.frcscout.app/downloads/${z.file}?v=${z.version}`), ek);
});

test("the site's words, no word of the review page, and no broken values", { skip }, async () => {
  for (const p of ["/", "/events", "/teams", "/data", ...EVENTS.map((e) => `/event/${e}`), ...TEAMS.map((t) => `/team/${t}`), ...MATCHES.map((m) => `/match/${m}`), ...offEvents().flatMap((ek) => [`/event/${ek}`, `/match/${app.index.matches.find((m) => m.event_key === ek).id}`])]) {
    const s = (await text(p)).replace(/https?:\/\/\S+/g, "");
    assert.doesNotMatch(s, /\b(shots?|shooting|launch(?:es|ed)?|balls?|AI)\b/, p); assert.doesNotMatch(s, /undefined|NaN|\[object|\bnull\b/, p); assert.doesNotMatch(s, /review/i, p);
  }
});

test("/queue in markdown: the line without the events on the site, and a plain sentence without the file", async () => {
  const ev = (event, stage) => ({ event, name: `${event} | Regional`, start: "2026-03-05", place: "MI, USA", stage, matches: 80, expected: 80, view: "weak", teams: [1] });
  const queue = { updated: "2026-12-28T09:42-05:00", processed: 1, expected_total: 4, queue: [ev("2026aa", "waiting"), ev("2026bb", "waiting"), ev("2026cc", "novideo")] };
  const text = (file) => M.pageOf("/queue")({ site: SITE, index: JSON.stringify(small["index.json"]), read: async (name) => (name === "queue.json" ? file : null) }), md = await text(JSON.stringify(queue));
  assert.match(md, /25% of the 2026 season/); assert.match(md, /\| 1 \| \[2026bb \\\| Regional\]/); assert.doesNotMatch(md, /event\/2026aa\)/); assert.match(md, /2026cc.*no match videos/);
  for (const bad of [null, "[]"]) assert.match(await text(bad), /not available/);
});

test("an event that is still in the queue has a markdown page; one that is on the site keeps its own", async () => {
  const queue = JSON.stringify({ queue: [{ event: "2026bb", name: "Bb Regional", start: "2026-03-05", place: "MI, USA", stage: "waiting", matches: 80, expected: 80, view: "good", teams: [1, 2] }, { event: "2026aa", name: "Old", stage: "waiting", teams: [1] }] });
  const ask = (path) => M.pageOf(path)({ site: SITE, index: JSON.stringify(small["index.json"]), asset: async () => null, read: async (name) => (name === "queue.json" ? queue : small[name] ? JSON.stringify(small[name]) : null) });
  const bb = await ask("/event/2026bb"); assert.match(bb, /# Bb Regional/); assert.match(bb, /first in line/); assert.match(bb, /1, 2/); assert.doesNotMatch(bb, /undefined|NaN/);
  const files = { ...small, "queue.json": JSON.parse(queue), "tba/2026bb.json": { event: { name: "Bb Regional" }, teams: { 1: { nickname: "One" } }, matches: [{ key: "2026bb_qm1", comp_level: "qm", set: 1, number: 1, label: "Qual 1", played: true, red: { teams: [1, 2, 3], score: 5 }, blue: { teams: [4, 5, 6], score: 4 }, winner: "red" }], rankings: null } };
  const r = await site((k) => files[k] && JSON.stringify(files[k])).ask("/event/2026bb"), md = await r.text(); assert.equal(r.status, 200); // through the Worker, which has to serve both files
  for (const want of ["| Qual 1 | 1, 2, 3 | 4, 5, 6 | 5–4 | Red |", "https://data.frcscout.app/tba/2026bb.json", `${SITE}/queue`]) assert.ok(md.includes(want), want);
  assert.match(await ask("/event/2026aa"), /# Aa Regional/); assert.equal(await ask("/event/2026zz"), null);
  assert.match(await ask("/team/1"), /Not processed yet: \[Bb Regional\]/); const all = await ask("/events"); assert.match(all, /1 more event/); assert.match(all, /\[Bb\]\([^)]*\/event\/2026bb\) \| [^|]+ \| Not processed yet \| – \|/);
});

const calendars = {
  ...small,
  "lists/seasons.json": { default: 2026, years: {
    2024: { events: 1, tracked: 0, game: "CRESCENDO" }, 2025: { events: 1, tracked: 0, game: "REEFSCAPE" },
    2026: { events: 2, tracked: 1, game: "REBUILT" }, 2027: { events: 2, tracked: 0, game: null },
  } },
  "lists/season-2024.json": { "2024aa": { name: "Aa Regional", start_date: "2024-03-07", event_type: 0 } },
  "lists/season-2025.json": { "2025aa": { name: "Aa | Event", district: "ont", week: 0, city: "Toronto", country: "Canada", state_prov: "ON", start_date: "2025-03-01", end_date: "2025-03-02" } },
  "lists/season-2026.json": { "2026aa": { ...small["index.json"].events["2026aa"], tracked: true }, "2026bb": { name: "Bb Regional", start_date: "2026-03-10", event_type: 0, week: 1 } },
  "lists/season-2027.json": { "2027cc": { name: "Cc Regional", start_date: "2027-03-02", event_type: 0, week: 1 }, "2027aa": { name: "Aa Regional", start_date: "2027-02-28", event_type: 0, week: 0 } },
  "queue.json": { queue: [{ event: "2026bb", name: "Old name", start: "2026-03-10", stage: "waiting" }] },
};
const multiple = () => site((k) => calendars[k] && JSON.stringify(calendars[k]));

test("a season's markdown has links to the other years but reads just its own calendar", async () => {
  const S = multiple();
  const r = await S.ask("/events/2025"), page = await r.text();
  assert.equal(r.status, 200);
  assert.match(page, /REEFSCAPE/);
  assert.match(page, /haven’t tracked/);
  for (const y of [2024, 2025, 2026, 2027]) assert.ok(page.includes(`${SITE}/events/${y}`));
  assert.ok(page.includes("[Aa \\| Event](" + SITE + "/event/2025aa)"));
  assert.match(page, /Mar 1–2.*Toronto, ON/);
  assert.doesNotMatch(page, /fuel|2026aa|undefined/);
  assert.deepEqual(S.asked, ["lists/seasons.json", "lists/season-2025.json"]);
  const next = await (await S.ask("/events/2027")).text();
  assert.ok(next.indexOf("/event/2027aa") < next.indexOf("/event/2027cc"));
  assert.doesNotMatch(next, /null|starts in|REBUILT/);
  const current = await (await S.ask("/events")).text();
  assert.equal(current, await (await S.ask("/events/2026")).text());
  assert.match(current, /2026aa\) \| Week 1 \| 1 \| 1/);
  assert.match(current, /^2 events\. Matches tracked at 1 event/m);
  assert.doesNotMatch(current, /without tracking|2026bb/);
  for (const p of ["/events/2023", "/events/2025/aa", "/events/bad", "/event/2027zz"]) assert.equal((await S.ask(p)).status, 404);
});

test("a season's teams: official results or who has registered, from that one list", async () => {
  const lists = { ...calendars,
    "lists/teams-2025.json": { year: 2025, events: 1, fields: ["team", "name", "place", "epa", "wins", "losses", "ties", "events", "district", "houston"],
      teams: [[254, "Cheesy | Poofs", "San Jose, California", 92.8, 42, 7, 0, 3, null, 1], [610, "Coyotes", "Toronto, Ontario", 70.5, 47, 20, 1, 4, "ont", 0]] },
    "lists/teams-2027.json": { year: 2027, fields: ["team", "name", "place", "rookie"], teams: [[610, "Coyotes", "Toronto, Ontario", 2001], [12000, "Fresh", "Oslo, Norway", 2027]] } };
  const S = site((k) => lists[k] && JSON.stringify(lists[k]));
  const page = await (await S.ask("/teams/2025")).text();
  assert.deepEqual(S.asked, ["lists/seasons.json", "lists/teams-2025.json"]);
  for (const w of ["# 2025 teams · REEFSCAPE", `${SITE}/teams/2027`, "haven’t tracked", "| 1 | [254](https://www.thebluealliance.com/team/254/2025) | Cheesy \\| Poofs | San Jose, California | 92.8 | – | 42–7–0 | 3 |",
    "| 70.5 | 1 (Ontario) | 47–20–1 | 4 |", "254, 610", "https://data.frcscout.app/lists/teams-2025.json"]) assert.ok(page.includes(w), w);
  assert.doesNotMatch(page, /fuel|undefined|NaN/);
  const next = await (await S.ask("/teams/2027")).text();
  assert.match(next, /2 teams registered so far\. The list will grow\.[\s\S]*## New in 2027[\s\S]*\| Fresh \| Oslo, Norway \|/);
  assert.equal(await (await S.ask("/teams/2026")).text(), await (await S.ask("/teams")).text());
  assert.match(await (await S.ask("/teams/2024")).text(), /not available at the moment/);
  for (const p of ["/teams/2023", "/teams/610", "/teams/2025/x"]) assert.equal((await S.ask(p)).status, 404, p);
});

test("official events have an event page with a place, status, date and TBA link", async () => {
  const S = multiple();
  const r = await S.ask("/event/2025aa"), page = await r.text();
  assert.equal(r.status, 200);
  for (const w of ["Aa \\| Event", "Toronto, ON", "Ontario", "2025", "Week 1", "haven’t tracked", "thebluealliance.com/event/2025aa"]) assert.ok(page.includes(w), w);
  assert.doesNotMatch(page, /## Teams|## Matches|fuel/);
  assert.ok(!S.asked.includes("index.json"));
  assert.match(await (await S.ask("/event/2026bb")).text(), /Bb Regional[\s\S]*processing queue[\s\S]*first in line/);
  assert.match(await (await S.ask("/event/2026aa/matches")).text(), /Qual 1/);
});

test("a partial match carries its warning into Markdown", async () => {
  const data = structuredClone(small);
  const note = "Some robot paths have gaps.";
  data["2026aa_qm1/meta.json"] = { ...data["index.json"].matches[0], partial: {reason:"view", note},
    robots: Object.fromEntries(SLOTS.map((s,i)=>[s,{team:String(i+1),alliance:i<3?"red":"blue"}])), tables:{} };
  const r = await site(k => data[k] && JSON.stringify(data[k])).ask("/match/2026aa_qm1");
  assert.ok((await r.text()).includes(note));
});

test("off-season events: a group of their own, in no number of the season, and no page for a number that is no official team", async () => {
  const idx = structuredClone(small["index.json"]), s = structuredClone(small["season.json"]), figs = structuredClone(small["season_matches.json"]), nums = s.teams[1].season;
  const off = { file: "tba/2026zz.json", name: "Made-up Invitational", short_name: "Made-up", start_date: "2026-10-10", end_date: "2026-10-11", offseason: true, unofficial_teams: [9980] };
  idx.events["2026zz"] = off; idx.matches.push({ ...idx.matches[0], id: "2026zz_qm1", event_key: "2026zz", tba_match_key: "2026zz_qm1", teams: { ...idx.matches[0].teams, R2: "9980", R3: "12000" } });
  for (const [t, slot] of [["1", "R1"], ["9980", "R2"], ["12000", "R3"]]) (idx.teams[t] ||= []).push({ match: "2026zz_qm1", slot, alliance: "red" });
  s.match_ids.push("2026zz_qm1"); s.events["2026zz"] = { matches: 1, name: off.name, teams: 3 }; s.teams[1].events["2026zz"] = { ...nums, fuel: 77 };
  for (const t of ["9980", "12000"]) s.teams[t] = { season: null, events: { "2026zz": { ...nums, fuel: 66 } } };
  figs.matches["2026zz_qm1"] = figs.matches["2026aa_qm1"];
  const robots = Object.fromEntries(SLOTS.map((k) => [k, { slot: k, team: idx.matches[1].teams[k], alliance: k[0] === "R" ? "red" : "blue" }]));
  const files = { ...calendars, "index.json": idx, "season.json": s, "season_matches.json": figs, "tba/2026zz.json": { event: { name: off.name, type: "Offseason" }, teams: { 9980: { nickname: "Off-Season Demo Team 9980" }, 12000: { nickname: "New" } }, matches: [], rankings: null } };
  const S = site((k) => files[k] && JSON.stringify(files[k])), ask = async (p) => { const r = await S.ask(p); return r.status === 200 ? r.text() : r.status; };
  const list = await ask("/events"), at = list.indexOf("## Off-season"); assert.ok(at > list.indexOf("/event/2026aa")); assert.ok(list.indexOf("/event/2026zz") > at);
  const ev = await ask("/event/2026zz"); assert.match(ev, /Off-season event: not counted in the season's numbers/); assert.match(ev, /\| 9980 \| Not an official team \|/); assert.doesNotMatch(ev, /Week|team\/9980|undefined|NaN/); assert.match(ev, /\[12000\]/);
  const team = await ask("/team/1"), [season, rest] = team.split("## Off-season"); assert.doesNotMatch(season, /\| 77/); assert.match(rest, /2026zz\) \|.*77/); assert.match(rest, /### Made-up Invitational \(off-season\)/);
  assert.match(await ask("/team/12000"), /No numbers from official events for this team yet/); assert.equal(await ask("/team/9980"), 404);
  assert.doesNotMatch(await ask("/teams"), /9980|12000/);
  robots.R1.bumper_colour = "blue"; robots.B1.bumper_number = "9999";
  files["2026zz_qm1/meta.json"] = { id: "2026zz_qm1", exported_at: idx.matches[1].exported_at, event_key: "2026zz", tba_match_key: "2026zz_qm1", frames: 1, fps: 30, events: {}, robots, teams_schedule: {}, warnings: [], sources: {} };
  const match = await ask("/match/2026zz_qm1"); assert.match(match, /Wore blue bumpers in this match, played for red\./); assert.match(match, /Its bumpers showed 9999; the match list says 4\./); assert.doesNotMatch(match, /team\/9980/);
});
