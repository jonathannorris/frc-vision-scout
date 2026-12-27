// The page of robot photos (js/training.js): switching events while the photos of the last one are still on their way.
import { test } from "node:test";
import assert from "node:assert/strict";
import { TrainingView } from "../../dashboard/js/training.js";

const el = () => ({ innerHTML: "", addEventListener() {} });
const doc = (team) => ({ teams: [{ team, photos: [] }] });
function page() {
  const els = {}, v = Object.create(TrainingView.prototype), answers = {}, entry = { photos: 1, teams: 1, teams_4plus: 0, teams_1_3: 1, teams_0: 0, status: {} };
  globalThis.document = { getElementById: (id) => (els[id] ||= el()) };
  Object.assign(v, { app: { turn: 0, view: "training", index: { events: {} } }, lib: { events: { a: entry, b: entry } }, q: "", status: "all", mine: "all", source: "all",
    marks: { counts: () => ({ ok: 0, wrong: 0, unclear: 0 }), get: () => null }, loadLibrary: async () => {}, loadEvent: (ek) => new Promise((ok) => { answers[ek] = ok; }) });
  const open = (ek) => { v.app.turn++; return v.show(ek); }, soon = () => new Promise((r) => setTimeout(r));
  return { v, els, answers, open, soon };
}

test("photos of an event already left do not replace those of the event shown", async () => {
  const { v, els, answers, open, soon } = page(), a = open("a");
  await soon(); const b = open("b"); await soon();
  answers.b(doc("222")); await b; answers.a(doc("111")); await a;
  assert.equal(v.ek, "b"); assert.equal(v.doc.teams[0].team, "222");
  v.draw(); assert.match(els.libTeams.innerHTML, /222/); assert.doesNotMatch(els.libTeams.innerHTML, /111/);
});
test("while an event's photos load, a filter does not draw the last event's", async () => {
  const { v, els, answers, open, soon } = page(), a = open("a");
  await soon(); answers.a(doc("111")); await a;
  open("b"); await soon(); els.libTeams.innerHTML = ""; v.draw();
  assert.doesNotMatch(els.libTeams.innerHTML, /111/);
});
test("the list of photos arriving after the visitor left the page does not bring it back", async () => {
  const { v, els, soon } = page(); let ready;
  v.loadLibrary = () => new Promise((ok) => { ready = ok; });
  const p = v.show(undefined); v.app.turn++; await soon(); ready();
  await p; assert.equal(els["view-training"].innerHTML, "");   // it threw here before: go() to the first event's photos
});
