// The Auto page of a match whose export has no auto (js/autoview.js showMatch): nothing of the match shown before may stay.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { AutoView } from "../../dashboard/js/autoview.js";
import { SLOTS } from "../../dashboard/js/data.js";

const track = { x: [1], y: [1], u: [], v: [], b0: [], b1: [], b2: [], b3: [], sp: [0], status: "d", zone: "0" };
test("no auto: the player is paused and everything but the note is hidden; a match with auto shows it all again", async () => {
  const classes = new Set(), note = {}, did = [];
  globalThis.document = { getElementById: (id) => (id === "autoMatch" ? { classList: { toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)) } } : id === "autoNote" ? note : { style: {} }) };
  globalThis.fetch = async (url) => { const id = url.split("/")[2], meta = { id, fps: 30, zones: [], events: {}, robots: {}, ...(id === "with" ? { auto: { a0: 0, a1: 1, fps: 30, duration_s: 20, robots: {} } } : {}) };
    return { ok: true, json: async () => (url.includes("meta") ? meta : { id, frames: 1, tracks_f0: 0, tracks_f1: 0, tracks: Object.fromEntries(SLOTS.map((s) => [s, track])) }) }; };
  const v = Object.create(AutoView.prototype);
  Object.assign(v, { app: { view: "robots" }, m: null, player: { pause: () => did.push("pause"), setMatch: () => did.push("set") }, fv: { leave: () => did.push("leave") }, renderCards() {}, renderMapKey() {}, renderPick() {} });
  await v.showMatch("with"); assert.ok(!classes.has("no-auto"));
  await v.showMatch("without");
  assert.ok(classes.has("no-auto")); assert.match(note.textContent, /No auto numbers/); assert.deepEqual(did, ["set", "pause", "leave"]);
  await v.showMatch("with"); assert.ok(!classes.has("no-auto"));
  assert.match(readFileSync(new URL("../../dashboard/style.css", import.meta.url), "utf8"), /#autoMatch\.no-auto > \*:not\(#autoNote\) \{ display: none !important; \}/);
});
