// The Data page's spreadsheets (js/datapage.js), and /data beside the files under /data/.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { SIM_PLAYLIST, simItem, slug, positionRows, POSITION_COLUMNS, robotRows, ROBOT_COLUMNS, script, simGroups, sizeOf, TEAM_COLUMNS, teamRows, toCsv, zipState } from "../../dashboard/js/datapage.js";
import { EXACT_PAGES, isAppPath } from "../../dashboard/js/route.js";

const row = (cols, r) => Object.fromEntries(cols.map((c) => [c[0], c[2](r)]));
const F = { fuel: 100, fuel_lo: 80, fuel_hi: 130, auto: 12, dist_m: 100, grade: "B", def_s: 3.4, att: 120, att_lo: 90, att_hi: 150, att_few: 0 };
const slots = { R1: F, R2: { ...F, att_few: 1 }, R3: { ...F, att: null, att_lo: null, att_hi: null, fuel: null }, B1: F, B2: F, B3: F };
const figs = { matches: { m1: { bar: [300, 200], dnp: ["B3"] }, m2: { bar: [1, 2] } }, get: (id, s) => slots[s] };
const index = { matches: [{ id: "m1", event_key: "2026a", tba_match_key: "2026a_qm1", tba_label: "Qual 1", teams: { R1: "610", B1: "1114" } }, { id: "m2", event_key: "2026b", teams: {} }] };
const events = { "2026a": { matches: [{ key: "2026a_qm1", red: { score: 310 }, blue: { score: 215 } }] } };

test("a row per robot per match: the right alliance's scores, feet, and blanks for what is not counted", () => {
  const rows = robotRows(index, figs, "2026a", events).map((r) => row(ROBOT_COLUMNS, r));
  assert.equal(rows.length, 5);                                          // B3 did not play
  assert.equal(robotRows(index, figs, "", events).length, 11);
  const maybe = { ...figs, matches: { m1: { ...figs.matches.m1, doubt: ["R2"] } } };
  assert.deepEqual(robotRows(index, maybe, "2026a", events).map((r) => r.slot), ["R1", "R3", "B1", "B2"]);   // R2 may not have played
  assert.deepEqual([rows[0].team, rows[0].alliance_fuel, rows[0].alliance_score, rows[0].opponent_score, rows[0].distance_ft], ["610", 300, 310, 215, 328]);
  assert.deepEqual([rows[3].team, rows[3].alliance, rows[3].alliance_fuel, rows[3].alliance_score, rows[3].opponent_score], ["1114", "blue", 200, 215, 310]);
  assert.deepEqual([rows[0].attempts, rows[1].attempts, rows[2].attempts, rows[2].fuel], [120, "", "", ""]);   // too few seen; not counted
});
test("a match played twice: the video is of the first play, so the second play's official score is not beside its robots", () => {
  const twice = { ...figs, matches: { m1: { ...figs.matches.m1, video_of_replayed_play: true } } }, r = row(ROBOT_COLUMNS, robotRows(index, twice, "2026a", events)[0]);
  assert.deepEqual([r.fuel, r.alliance_fuel, r.alliance_score, r.opponent_score], [100, 300, "", ""]);
});
test("team averages of an event, in team order", () => {
  const s = { n: 9, fuel: 50.25, dist_m: 10, spd_p95: 3, z_own: 0.5, z_mid: 0.3, z_bump: 0.06, z_opp: 0.14, det: 0.8 };
  const rows = teamRows({ teams: { 1114: { season: s, events: {} }, 610: { season: s, events: { "2026a": { ...s, n: 4 } } } } }, "", () => "").map((r) => row(TEAM_COLUMNS, r));
  assert.deepEqual(rows.map((r) => r.team), ["610", "1114"]);
  assert.deepEqual([rows[0].middle, rows[0].top_speed_ft_s, rows[0].attempts], [0.36, 9.8, ""]);
  assert.deepEqual(teamRows({ teams: { 1114: { season: s, events: {} }, 610: { season: s, events: { "2026a": { ...s, n: 4 } } } } }, "2026a", () => "").map((r) => [r.team, r.s.n]), [["610", 4]]);
});
test("positions: time from the match start, feet, heading by its step, seen or estimated", () => {
  const t = { x: [1, null, 1], y: [2, 2, 2], sp: [0, 1, 1], status: "dcd" };
  const fr = { tracks_f0: 10, tracks_f1: 12, tracks: { R1: t }, overlay: { phase: [[0, null], [11, "auto"]] }, headings: { f0: 10, step: 2, robots: { R1: { deg: [90, null], sure: "a-" } } } };
  const rows = positionRows({ fps: 10, events: { match_start: 10 }, robots: { R1: { team: "610" } } }, fr);
  assert.equal(rows[0].length, POSITION_COLUMNS.length);
  assert.deepEqual(rows, [[10, 0, "", "610", "red", "R1", 3.28, 6.56, 0, 90, "yes", "angle"], [12, 0.2, "auto", "610", "red", "R1", 3.28, 6.56, 3.3, "", "yes", ""]]);   // 11: no position; 12: the last frame
  assert.equal(positionRows({ fps: 10, events: { match_start: 10 }, robots: {} }, { ...fr, tracks: { R1: { ...t, x: [1, 1, 1] } } }).length, 3);
});
test("a comma, a quote or a line break in a name stays in its cell", () => {
  assert.equal(toCsv(["a", "b"], [['x, "y"', 1], ["", "p\nq"]]), 'a,b\r\n"x, ""y""",1\r\n,"p\nq"\r\n');
});
test("a team name that begins like a formula stays text in a spreadsheet; numbers are left alone", () => {
  assert.equal(toCsv(["name", "x"], [["=1+1", -3.5], ['@SUM(A1,"b")', 2], ["A-Team", 0]]), "name,x\r\n'=1+1,-3.5\r\n\"'@SUM(A1,\"\"b\"\")\",2\r\nA-Team,0\r\n");
});
test("file sizes", () => assert.deepEqual([990685, 1616401, 62891, 200].map(sizeOf), ["1 MB", "1.6 MB", "63 KB", "1 KB"]));
test("the script is for the event asked for", () => assert.match(script("2026onnob"), /^EVENTS = \["2026onnob"\]$/m));
test("an event's ZIP: its address with its version, and whether the site has newer matches", () => {
  const ms = [{ exported_at: "2026-12-23T01:00:00+00:00" }, { exported_at: "2026-12-23T09:00:00+00:00" }], zip = { file: "2026a.zip", version: "abc", bytes: 25.4e6, matches: 2, newest: "2026-12-23T09:00:00+00:00" };
  assert.deepEqual(zipState(zip, ms), { url: "/data/downloads/2026a.zip?v=abc", mb: 25, matches: 2, old: false });
  assert.equal(zipState(zip, [...ms, ms[0]]).old, true);
  assert.equal(zipState(zip, [ms[0], { exported_at: "2026-12-24T00:00:00+00:00" }]).old, true);
  assert.equal(zipState(undefined, ms), null);
});
test("/data is a page; the files under it are not", () => {
  assert.ok(isAppPath("/data")); for (const p of ["/data/", "/data/index.json", "/data/x/meta.json", "/database"]) assert.ok(!isAppPath(p), p);
  const server = readFileSync(new URL("../../dashboard/server.py", import.meta.url), "utf8").match(/EXACT_PAGES = \{([^}]*)\}/)[1];
  assert.deepEqual([...server.matchAll(/"([a-z]+)"/g)].map((m) => m[1]), EXACT_PAGES);
});
test("the simulated matches: each has its still, video, data and score, and one place in the list", () => {
  const dir = new URL("../../dashboard/img/landing/", import.meta.url), rows = JSON.parse(readFileSync(new URL("sim.json", dir), "utf8"));
  assert.equal(new Set(rows.map((r) => r.match)).size, rows.length);
  for (const r of rows) {
    assert.ok(readFileSync(new URL(`sim_${r.match}.jpg`, dir)).length > 1000, r.match);
    assert.match(r.video, new RegExp(`^https://[^/]+/sim_${r.match}_[a-z0-9]+_broadcast_1080p\\.mp4$`)); assert.match(r.data, new RegExp(`/sim_${r.match}_data\\.zip$`));
    assert.match(r.youtube, /^[\w-]{11}$/); assert.equal(r.teams.length, 6); assert.ok(r.score.every(Number.isInteger));
  }
  const html = simItem(rows[0], "Niagara <College>", "Playoff 11");
  assert.ok(html.includes(`href="/data/videos/sim_${rows[0].match}_`) && html.includes(`href="https://youtu.be/${rows[0].youtube}"`) && / download /.test(html) && html.includes(rows[0].data) && html.includes(`/match/${rows[0].match}`) && html.includes("Niagara &lt;College&gt;"));
});
test("the simulated matches fold in three groups that hold each match once", () => {
  const rows = JSON.parse(readFileSync(new URL("../../dashboard/img/landing/sim.json", import.meta.url), "utf8")), groups = simGroups(rows);
  assert.deepEqual(groups.map(([name]) => name), ["Ontario provincials", "Championship in Houston", "Ontario district events"]);
  assert.deepEqual(groups.flatMap(([, of]) => of.map((r) => r.match)).sort(), rows.map((r) => r.match).sort());
  assert.ok(groups[0][1].every((r) => r.match.startsWith("2026oncmp")) && groups[1][1].every((r) => !r.match.startsWith("2026on")));
  assert.deepEqual(simGroups([]), []);
});
test("every title of the page is a link to itself, and the homepage's link leads to one of them", () => {
  const read = (f) => readFileSync(new URL(`../../dashboard/${f}`, import.meta.url), "utf8"), src = read("js/datapage.js");
  const slugs = [...src.matchAll(/\$\{title\("([^"]+)"/g)].map((m) => slug(m[1]));
  assert.equal(slugs.length, 10); assert.equal(new Set(slugs).size, 10);
  assert.ok(!/<h2[ >]/.test(src));
  const links = [...read("index.html").matchAll(/href="\/data#([^"]+)"/g)].map((m) => m[1]);
  assert.deepEqual(links, ["how-long-a-match-takes"]); assert.ok(links.every((l) => slugs.includes(l)));
  for (const s of slugs) assert.ok(!read("app.html").includes(`id="${s}"`), s);
});
test("the finals of earlier seasons: no score, and the real match is on The Blue Alliance", () => {
  const dir = new URL("../../dashboard/img/landing/", import.meta.url), rows = JSON.parse(readFileSync(new URL("sim_past.json", dir), "utf8"));
  assert.equal(new Set(rows.map((r) => r.match)).size, 6);
  for (const r of rows) {
    assert.ok(readFileSync(new URL(`sim_${r.match}.jpg`, dir)).length > 1000, r.match);
    assert.ok(r.event.endsWith(r.match.slice(0, 4)) && r.label === `Final ${r.match.slice(-1)}` && r.teams.length === 6, r.match);
    assert.match(r.video, new RegExp(`/sim_${r.match}_(?:dec|jan)\\d+[a-z]?_broadcast_1080p\\.mp4$`));
    assert.ok([`sim_${r.match}_data.zip`, r.video.split("/").pop().replace("broadcast_1080p.mp4", "data.zip")].includes(r.data.split("/").pop()), r.data); // a match that was drawn again has the video's tag
    const html = simItem(r, r.event, r.label);
    assert.ok(html.includes(`https://www.thebluealliance.com/match/${r.match}"`) && !html.includes('href="/match/') && !/undefined|<b>/.test(html));
  }
});

test("the training pictures: every file has an address on the public bucket, and the script takes them all", async () => {
  const { TRAINING, MORE_TRAINING, trainingScript } = await import("../../dashboard/js/datapage.js"), all = [...TRAINING.tars, ...TRAINING.tables];
  assert.match(TRAINING.base, /^https:\/\/pub-[0-9a-f]+\.r2\.dev\/training\/[\w-]+$/);
  assert.equal(new Set(all).size, 17);
  assert.ok(all.every((f) => /^[\w]+\.(tar|csv\.gz|jsonl\.gz)$/.test(f)));
  for (const x of MORE_TRAINING) {
    assert.match(x.base, new RegExp(`^https://pub-[0-9a-f]+\\.r2\\.dev/training/${x.name}$`)); assert.ok([...x.tars, ...x.tables].every((f) => /^\w+\.(tar|csv\.gz)$/.test(f)) && new Set(x.tars).size === x.tars.length && x.mb > 1000);
  }
  assert.ok(trainingScript.startsWith("SET=bumper-numbers-2026\n") && !trainingScript.includes("#") && trainingScript.includes("SHA256SUMS") && `${trainingScript.match(/BASE=(\S+)\/\$SET/)[1]}/bumper-numbers-2026` === TRAINING.base);
});

test("how long a match takes: whole events add up, and then against now is the 3.3 times the page says", async () => {
  const { EVENT_TIMES, THEN_NOW } = await import("../../dashboard/js/datapage.js");
  for (const [name, , matches, minutes, s] of EVENT_TIMES) assert.ok(Math.abs((minutes * 60) / matches - s) < 1, name);
  assert.equal((178 / 54).toFixed(1), "3.3");
  const sum = (k) => THEN_NOW.reduce((a, r) => a + r[k], 0);
  assert.ok(sum(1) > 178 && sum(2) > 54, "steps overlap: they add up to more than the time a match");
});

test("the simulated matches link to their YouTube playlist", () => {
  assert.match(SIM_PLAYLIST, /^https:\/\/www\.youtube\.com\/playlist\?list=PL[\w-]+$/);
  assert.ok(readFileSync(new URL("../../dashboard/js/datapage.js", import.meta.url), "utf8").includes('href="${SIM_PLAYLIST}"'));
});

test("how accurate is it: the text and the table say the same, and the caveats are there", async () => {
  const { ACCURACY, ACCURACY_SAYS: S } = await import("../../dashboard/js/datapage.js"), found = S.found.flat().join(" "), nine = Object.fromEntries(ACCURACY);
  for (const v of ["91%", "97%", "98%", "2%", "52 of 54"]) { assert.ok(Object.values(nine).includes(v), v); assert.ok(found.includes(v), v); }
  assert.match(found, /6 inches/); assert.equal(nine["Typical error in a robot's position"], "0.5 ft"); assert.match(found, /found 94 of 100/); assert.equal(nine["Scoring attempts found, with the right robot"], "94%");
  assert.match(S.real[0], /less accurate/); assert.ok(ACCURACY.every((r) => r.length === 3)); assert.equal(slug("How accurate is it?"), "how-accurate-is-it");
  for (const id of ["how-accurate-is-it", "before-you-use-it"]) assert.ok(readFileSync(new URL("../../dashboard/js/datapage.js", import.meta.url), "utf8").includes(`href="#${id}"`), id);
});
