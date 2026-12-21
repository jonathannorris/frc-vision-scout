// Name certainty on the match page (js/data.js smoothStates, nameAt, moveLabel, nameShares, nameBarHtml;
// js/playback.js nameKeyHtml): the export's per-frame id_state (experiment 71) shown as confirmed / probable /
// unknown, smoothed for display only, and matches without the fields left exactly as before.
// Run: node --test tests/dashboard      (Node 22 or later; nothing to install)
import { test } from "node:test";
import assert from "node:assert/strict";
import { smoothStates, nameAt, moveLabel, nameShares, nameBarHtml, teamShort } from "../../dashboard/js/data.js";
import { nameKeyHtml } from "../../dashboard/js/playback.js";

test("short runs between equal neighbours take the neighbours' state", () => {
  assert.equal(smoothStates("CCCCCUUCCCCC", 5), "CCCCCCCCCCCC");
  assert.equal(smoothStates("UUUUUUCUUUUUU", 5), "UUUUUUUUUUUUU");
  // a run as long as the limit stays
  assert.equal(smoothStates("CCCCCUUUUUCCCCC", 5), "CCCCCUUUUUCCCCC");
});

test("different neighbours: the nearer in certainty, on a tie the less certain one", () => {
  assert.equal(smoothStates("CCCCCUPPPPP", 5), "CCCCCPPPPPP");          // U next to P: P is nearer
  assert.equal(smoothStates("CCCCCCPPUUUUUU", 5), "CCCCCCUUUUUUUU");    // P between C and U: tie -> U
  assert.equal(smoothStates("UUUUUUCCPPPPPP", 5), "UUUUUUPPPPPPPP");    // C between U and P: P is nearer
});

test("runs at the ends or next to no-track stay; the length never changes", () => {
  assert.equal(smoothStates("UUCCCCCCC", 5), "UUCCCCCCC");
  assert.equal(smoothStates("CCCCCCCUU", 5), "CCCCCCCUU");
  assert.equal(smoothStates("CCCCC--UUCCCCC", 5), "CCCCC--UUCCCCC");
  assert.equal(smoothStates("----", 5), "----");
  assert.equal(smoothStates("", 5), "");
  const s = "CCCPUPCCCCCCUUUUUUUPPCUUUUUCCCCCC-CPC";
  assert.equal(smoothStates(s, 15).length, s.length);
  assert.equal(smoothStates(s, 1), s);
});

test("a flickering stretch settles to one state: the less certain one when it adds up to the limit", () => {
  assert.equal(smoothStates("CCCCCCCCPUPUPUPCCCCCCCC", 6), "CCCCCCCCUUUUUUUCCCCCCCC");
  assert.equal(smoothStates("CCCCCCCCPUPUPUPCCCCCCCC", 8), "CCCCCCCCCCCCCCCCCCCCCCC");
});

// a match shaped like data.js decode's output
function match({ named = true } = {}) {
  const meta = { id: "t_qm1", robots: { R1: { team: "1114", alliance: "red", identity_method: "auto_read" },
    R2: { team: "2056", alliance: "red", identity_method: "auto_read" }, R3: { team: null, alliance: "red" },
    B1: {}, B2: {}, B3: {} } };
  if (named) meta.identity_certainty = { robots: { R1: { named_s: 10, confirmed_s: 6, by_class_s: { a: 4, b: 2, h: 1, d: 1, f: 2 } },
    R2: { named_s: 10, confirmed_s: 2, by_class_s: { c: 2, w: 3, g: 5 } } } };
  const tr = (name) => ({ status: "dddcc", name });
  const tracks = { R1: tr(named ? "CCPUU" : null), R2: tr(named ? "--CCC" : null), R3: tr(null), B1: tr(null), B2: tr(null), B3: tr(null) };
  return { meta, f0: 10, tracks, hasNames: named };
}

test("nameAt and moveLabel: unknown shows the slot, never the number; no fields: as before", () => {
  const m = match();
  assert.equal(nameAt(m, "R1", 10), "C");
  assert.equal(nameAt(m, "R1", 12), "P");
  assert.equal(nameAt(m, "R1", 13), "U");
  assert.equal(nameAt(m, "R2", 10), null);   // "-": no name state
  assert.equal(nameAt(m, "R1", 9), null);    // before the track
  assert.deepEqual(moveLabel(m, "R1", 10), { text: "1114", name: "C" });
  assert.deepEqual(moveLabel(m, "R1", 12), { text: "1114", name: "P" });
  assert.deepEqual(moveLabel(m, "R1", 13), { text: "R1", name: "U" });
  const old = match({ named: false });
  for (const s of ["R1", "R2", "R3"]) for (let f = 8; f < 16; f++) assert.deepEqual(moveLabel(old, s, f), { text: teamShort(old.meta, s), name: null });
  assert.equal(moveLabel(old, "R3", 11).text, "R3");
});

test("per-robot shares and the bar; low confirmed share is marked; nothing without the fields", () => {
  const m = match();
  const q = nameShares(m.meta, "R1");
  assert.equal(q.C, 6); assert.equal(q.P, 2); assert.equal(q.U, 2);
  assert.ok(Math.abs(q.pc - 0.6) < 1e-9);
  assert.match(nameBarHtml(m.meta, "R1"), /<b>60%<\/b> confirmed/);
  assert.doesNotMatch(nameBarHtml(m.meta, "R1"), /name-cert low/);
  assert.match(nameBarHtml(m.meta, "R2"), /name-cert low/);
  assert.match(nameBarHtml(m.meta, "R2", { long: true }), /20%<\/b> confirmed · 30% probable · 50% unknown/);
  assert.equal(nameBarHtml(m.meta, "R3"), "");
  assert.equal(nameBarHtml(match({ named: false }).meta, "R1"), "");
  for (const s of ["R1", "R2"]) assert.doesNotMatch(nameBarHtml(m.meta, s), /\?/);
});

test("an export that names the grade of every class is summed by its own list", () => {
  const m = match(), c = m.meta.identity_certainty;
  c.class_state = { b: "C", n: "C", h: "P", k: "P", v: "U", e: "U" };   // rules 2: v and e are unknown, n and k are new
  c.robots.R1 = { named_s: 10, by_class_s: { b: 3, n: 2, k: 1, h: 1, v: 2, e: 1 } };
  const q = nameShares(m.meta, "R1");
  assert.deepEqual([q.C, q.P, q.U], [5, 2, 3]);
  delete c.class_state;   // an older export: as before, v and e probable
  c.robots.R1.by_class_s = { b: 3, h: 1, v: 2, e: 1, f: 1 };
  const o = nameShares(m.meta, "R1");
  assert.deepEqual([o.C, o.P, o.U], [3, 4, 1]);
});

test("the key exists only with the fields and never says the owner confirmed anything", () => {
  assert.equal(nameKeyHtml(match({ named: false })), "");
  const k = nameKeyHtml(match());
  assert.match(k, /Confirmed by evidence/);
  assert.match(k, /not checked by a person/);
  assert.doesNotMatch(k, />[^<]*\?[^<]*</);
});
