// The Teams page (js/teamlist.js): the places to compare in, the order of the teams, and the hill of dots.
import test from "node:test";
import assert from "node:assert/strict";
import { places, ranking, stack } from "../../dashboard/js/teamlist.js";
import { standing, averageAt } from "../../dashboard/js/teampage.js";
import { ICON_BASE, iconHtml, loadIcons, robotIcon } from "../../dashboard/js/teamicons.js";

const T = (n, fuel, events = {}) => ({ season: { n, fuel, auto: 1, def_s: 4, def_n: n }, events });
const season = { min_matches: 3,
  events: { "2026onnob": { name: "ONT District North Bay Event", start_date: "2026-03-20" }, "2026cahal": { name: "CA District Half Moon Bay Event", start_date: "2026-03-06" }, "2026arc": { name: "Archimedes Division", start_date: "2026-04-29" } },
  teams: { 610: T(20, 150, { "2026onnob": { n: 10, fuel: 120, auto: 9 }, "2026arc": { n: 10, fuel: 180, auto: 9 } }), 1690: T(12, 340, { "2026arc": { n: 12, fuel: 340, auto: 60 } }), 8: T(2, 900, { "2026cahal": { n: 2, fuel: 900, auto: 1 } }), 254: T(9, 150, { "2026cahal": { n: 9, fuel: 150, auto: 5 } }) } };

test("places: every event first, then Ontario, the championship and the other districts", () => {
  const p = places(season);
  assert.deepEqual(p.map((x) => x.name), ["All events", "Ontario", "Championship", "California"]);
  assert.equal(p[0].eks, null); assert.deepEqual(p[1].eks, ["2026onnob"]);
});
test("ranking: highest first, teams with too few matches left out, equal numbers share a place, a place uses only its events", () => {
  assert.deepEqual(ranking(season, "fuel", null).map((r) => [r.team, r.pos]), [["1690", 1], ["254", 2], ["610", 2]]);
  const on = ranking(season, "fuel", ["2026onnob"]);
  assert.deepEqual(on.map((r) => [r.team, r.v]), [["610", 120]]);
});
test("the Teams and team pages rank regional averages at season precision", () => {
  // [team, total, matches, Python round(total / matches, 1), place]. The first team has only local events.
  const check = (k, cases) => {
    const s = { teams: {} }, numbers = new Map(), eks = ["tx"];
    for (const [team, total, n, v] of cases) {
      if (team === cases[0][0]) s.teams[team] = { season: { n, [k]: v }, events: { tx: { n } } };
      else {
        s.teams[team] = { season: { n: n + 1 }, events: { tx: { n }, other: { n: 1 } } };
        numbers.set(team, Array.from({ length: n }, (_, i) => ({ ek: "tx", [k]: Math.floor(total / n) + (i < total % n ? 1 : 0) })));
      }
    }
    assert.deepEqual(ranking(s, k, eks, numbers).map((r) => [r.team, r.v, r.pos]), cases.map(([t, , , v, pos]) => [t, v, pos]));
    for (const [team, , , v, pos] of cases) {
      const m = standing(s, team, eks, numbers).find((x) => x.k === k);
      assert.deepEqual([m.v, m.rank, m.of], [v, pos, cases.length]);
    }
  };
  check("fuel", [["457", 2456, 30, 81.9, 1], ["3035", 3930, 48, 81.9, 1]]);
  // 2.45 and 2.15 fall either side of halfway in binary. 1.75 and 1.25 are exact halves.
  check("auto", [["1", 10, 4, 2.5, 1], ["2", 49, 20, 2.5, 1], ["3", 43, 20, 2.1, 3], ["4", 7, 4, 1.8, 4], ["5", 5, 4, 1.2, 5]]);
});
test("regional averages keep Python's sum, speed precision and rounding without match rows", () => {
  const t = { events: { a: { n: 3, fuel: 1 }, b: { n: 1, fuel: 2 }, c: { n: 1 } } };
  const rows = [0.1, 0.1, 0.1, 0.3].map((def_s, i) => ({ ek: i < 3 ? "a" : "b", def_s, spd_p95: i < 2 ? 1.12 : 1.13 }));
  const x = averageAt(t, ["a", "b"], rows);
  assert.deepEqual([x.def_s, x.spd_p95, averageAt(t, ["a", "b"]).fuel], [0.1, 1.12, 1.2]);
});
test("the hill: every dot inside the picture, in order of the number, none on top of another", () => {
  const rows = Array.from({ length: 500 }, (_, i) => ({ team: String(i), v: (i * 37) % 200 })), S = stack(rows, 343, 190, true);
  for (const r of rows) assert.ok(r.x >= 0 && r.x <= 343 && r.y >= 0 && r.y <= 190, JSON.stringify(r));
  assert.equal(new Set(rows.map((r) => `${r.bin}/${r.level}`)).size, 500);
  assert.ok(rows.every((a) => rows.every((b) => a.v <= b.v || a.x >= b.x)));
  assert.equal(S.lo, 0);
});
test("a team without an icon gets a drawn robot, the same every time, also when the icons did not load", () => {
  const I = { at: new Map([["610", "3fa9c1d2"]]), light: new Set(["610"]) };
  assert.equal(iconHtml(I, 610), `<img class="ico lt" src="${ICON_BASE}610.png?v=3fa9c1d2" data-icon="610" width="40" height="40" alt="">`);
  assert.match(iconHtml(I, "610", true), / loading="lazy">$/);
  assert.match(iconHtml(I, 1), /ico gen/); assert.match(iconHtml(null, 610), /ico gen/);
  assert.match(iconHtml(undefined, 610), /class="ico"/); assert.doesNotMatch(iconHtml(undefined, 610), /gen|img/); // still loading: no wrong picture
  assert.equal(iconHtml(I, 1), iconHtml(null, 1));
  const many = new Set(Array.from({ length: 200 }, (_, i) => iconHtml(null, i + 1)));
  assert.ok(many.size > 180, `${many.size} different robots of 200`);
});
test("the list of icons is read once; one that does not load, or may not, becomes the drawn robot for the rest of the visit", async () => {
  let asked = 0, failed;
  globalThis.document = { addEventListener(what, run, capture) { assert.deepEqual([what, capture], ["error", true]); failed = run; } };
  globalThis.fetch = async () => { asked++; return { ok: true, json: async () => ({ icons: { 610: "3fa9c1d2", 254: "aa" }, light: [254] }) }; };
  const I = await loadIcons(); await loadIcons();
  assert.equal(asked, 1); assert.match(iconHtml(I, 254), /ico lt/); assert.match(iconHtml(I, 610), /<img/);
  const el = { dataset: { icon: "610" } };
  failed({ target: el }); failed({ target: { dataset: {} } }); failed({ target: globalThis }); await 0;
  assert.equal(el.outerHTML, robotIcon("610")); assert.equal(iconHtml(I, 610), robotIcon("610")); assert.match(iconHtml(I, 254), /<img/);
  delete globalThis.document; delete globalThis.fetch;
});
