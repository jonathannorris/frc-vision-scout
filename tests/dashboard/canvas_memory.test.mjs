// Every 2D canvas goes through draw.js context2d(): a canvas on the graphics card is emptied when the browser's graphics fail
// (Firefox on Windows showed grey boxes for maps). js/replay3d/ is a copy with its own rules.
import test from "node:test"; import assert from "node:assert/strict"; import fs from "node:fs";
import { context2d } from "../../dashboard/js/draw.js";
import { FieldView, TEXT } from "../../dashboard/js/field3d.js";

const JS = new URL("../../dashboard/js/", import.meta.url);
test("no script asks for a 2D canvas on its own", () => {
  const own = fs.readdirSync(JS).filter((f) => f.endsWith(".js") && /getContext\(["']2d/.test(fs.readFileSync(new URL(f, JS), "utf8")));
  assert.deepEqual(own, ["draw.js"]);
  assert.equal(fs.readFileSync(new URL("draw.js", JS), "utf8").match(/getContext\(/g).length, 1);
  context2d({ getContext: (kind, o) => { assert.equal(kind, "2d"); assert.equal(o.willReadFrequently, true); } });
});

test("3D view: built again after the graphics failed once, the 2D map the second time", () => {
  const make = () => { const on = {}; return { on, addEventListener: (k, f) => { on[k] = f; } }; };
  const m = { id: "a" }, calls = [];
  const v = Object.assign(Object.create(FieldView.prototype), { els: { root: { children: [] } }, m, fallback: (s, t) => calls.push(t), start: () => { calls.push("start"); } });
  const mount = () => { const c = make(); v.h = {}; v.els.root.children = [{ shadowRoot: { querySelector: () => c } }]; v.watchGraphics(v.h, m); return c; };
  const a = mount(); a.on.webglcontextlost(); a.on.webglcontextrestored();
  assert.deepEqual(calls, ["start"]);
  const b = mount(); b.on.webglcontextlost();
  assert.deepEqual(calls, ["start", TEXT.lost]);
  const c = mount(); v.h = null; c.on.webglcontextlost();          // freed by the page itself: nothing to do
  assert.equal(calls.length, 2);
});
