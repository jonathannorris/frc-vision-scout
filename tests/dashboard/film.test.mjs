import test from "node:test"; import assert from "node:assert/strict"; import { readFileSync } from "node:fs";
import { film, filmUrl } from "../../dashboard/js/film.js";

const html = readFileSync(new URL("../../dashboard/index.html", import.meta.url), "utf8");

test("the homepage asks nothing of YouTube until the video is pressed", () => {
  assert.ok(!/<iframe|src="https/.test(html));
  assert.match(html, /<a href="https:\/\/youtu\.be\/([\w-]{11})"[^>]*data-film="\1"/);
});

test("a press opens the player in the page; with a key held the link stays a link", () => {
  let press, put = null, stopped = 0;
  const link = { dataset: { film: "abc" }, addEventListener: (_, f) => { press = f; }, replaceWith: (x) => { put = x; } };
  film({ querySelector: () => link, createElement: () => ({ focus() {} }) });
  press({ metaKey: true, preventDefault: () => stopped++ });
  assert.equal(put, null); assert.equal(stopped, 0);
  press({ preventDefault: () => stopped++ });
  assert.equal(put.src, filmUrl("abc")); assert.equal(stopped, 1);
  assert.ok(put.src.startsWith("https://www.youtube.com/"), "the only host the page may frame");
});

test("the simulated match is linked under the video and says that it is simulated", () => {
  const p = html.match(/<p class="film-sim">.*?<\/p>/s)[0];
  assert.match(p, /href="https:\/\/youtu\.be\/[\w-]{11}"/); assert.match(p, /simulated/); assert.match(p, /made up/);
  assert.ok(html.indexOf(p) > html.indexOf('id="filmBox"'), "after the player: above it, the line reads as if it described that video");
});

test("in a list one video plays at a time, and its picture comes back", async () => {
  const { films } = await import("../../dashboard/js/film.js"), on = {}, el = () => ({ focus() {}, getBoundingClientRect: () => ({ top: 0, bottom: 400 }), prepend(x) { this.player = x; }, replaceWith(x) { this.now = x; } });
  globalThis.window = { scrollBy() {}, innerHeight: 800 };
  const root = { ownerDocument: { createElement: el }, addEventListener: (k, f) => { on[k] = f; } };
  const make = (id) => { const set = new Set(), card = { set, classList: { add: (c) => set.add(c), remove: (c) => set.delete(c) }, getBoundingClientRect: () => ({ top: 0 }) }, link = { ...el(), href: `https://youtu.be/${id}`, dataset: { film: id, title: id }, card, closest: (s) => (s === "li" ? card : link) }; return link; };
  const a = make("aaa"), b = make("bbb"), stop = films(root), press = (l, more = {}) => on.click({ target: l, preventDefault() {}, ...more });
  press(a, { ctrlKey: true }); assert.equal(a.now, undefined);
  press(a); assert.ok(a.card.set.has("playing")); assert.equal(a.now.player.src, filmUrl("aaa")); assert.match(a.now.innerHTML, /youtu\.be\/aaa/);
  press(b); assert.ok(!a.card.set.has("playing") && b.card.set.has("playing")); assert.equal(a.now.now, a);
  on.toggle({ target: { open: false, contains: (c) => c === b.card } }); assert.ok(!b.card.set.has("playing")); stop();
});
