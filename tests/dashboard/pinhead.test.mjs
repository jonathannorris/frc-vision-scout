// The header that sticks (dashboard/js/pinhead.js) and the links to The Blue Alliance beside the names.
import test from "node:test"; import assert from "node:assert/strict";
import { eventMark, teamMark } from "../../dashboard/js/tba.js";

test("the links beside an event's and a team's name", () => {
  assert.match(eventMark("2026cacac"), /href="https:\/\/www\.thebluealliance\.com\/event\/2026cacac"[^>]*>TBA</);
  assert.match(teamMark("610"), /href="https:\/\/www\.thebluealliance\.com\/team\/610[^>]*>TBA</);
  assert.equal(teamMark("9999B"), "");
});
test("it sticks with all but its tabs out of sight, and only the header drawn last is followed", async () => {
  const on = {}, seen = new Set(), put = {};
  globalThis.window = { scrollY: 0, addEventListener: (k, f) => { on[k] = f; }, matchMedia: () => ({ matches: false }), scrollTo: (o) => { put.to = o.top; } };
  globalThis.ResizeObserver = class { observe(e) { seen.add(e); } unobserve(e) { seen.delete(e); } };
  globalThis.getComputedStyle = () => ({ position: "sticky" });
  globalThis.document = { querySelector: () => ({ offsetHeight: 50 }), documentElement: { style: { setProperty: (k, v) => { put[k] = v; } } } };
  const make = () => { const name = {}, e = { offsetHeight: 140, style: {}, stuck: null, name, getBoundingClientRect: () => ({ top: -50 }), classList: { toggle: (c, v) => { e.stuck = v; } }, querySelector: (s) => (s === ".subtabs" ? { offsetHeight: 40 } : name) }; return e; };
  const { pinHead } = await import("../../dashboard/js/pinhead.js"), a = make(), b = make();
  pinHead(a); assert.equal(a.style.top, "-50px"); assert.equal(put["--pinned"], "90px"); assert.equal(a.stuck, false);
  window.scrollY = 300; on.scroll(); assert.equal(a.stuck, true);
  pinHead(b); assert.deepEqual([...seen], [b]); assert.equal(b.stuck, true);
  b.name.onclick({ preventDefault() {}, stopPropagation() {} }); assert.equal(put.to, 0);
});
