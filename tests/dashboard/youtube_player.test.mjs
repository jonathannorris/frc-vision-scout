// The YouTube host the player uses must be the one the security policy lets the page frame, and a refusal by YouTube
// must not be blamed on the video's owner.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const root = new URL("../../dashboard/", import.meta.url);
const player = readFileSync(new URL("js/player.js", root), "utf8"), server = readFileSync(new URL("server.py", root), "utf8");

test("the player's host is the policy's frame-src", () => {
  const host = player.match(/const YT_HOST = "([^"]+)"/)[1], frame = server.match(/YT_FRAME = "([^"]+)"/)[1];
  assert.equal(host, frame);
  assert.equal(host, "https://www.youtube.com");
});

test("errors 101 and 150 ask for a sign-in, others keep their code", async () => {
  const { youTubeProblem } = await import(new URL("js/player.js", root));
  for (const code of [101, 150]) { assert.match(youTubeProblem(code), /sign in/); assert.doesNotMatch(youTubeProblem(code), /owner/); }
  assert.match(youTubeProblem(100), /error 100: video not found or private/);
});

// a player without a page: only what onYtState and the captions need
async function bare() {
  const { Player } = await import(new URL("js/player.js", root));
  const p = Object.create(Player.prototype), calls = { cc: 0, failed: [] };
  Object.assign(p, { mode: "youtube", ytReady: true, muted: true, ytState: -1, ccUntil: 0, flaps: [], onState() {}, holdStart: () => false, reanchor() {}, youTubeFailed(w) { calls.failed.push(w); this.mode = "virtual"; } });
  p.yt = { setOption() { calls.cc++; }, unloadModule() {}, pauseVideo() {}, seekTo() {} };
  return { p, calls };
}
test("a player that keeps restarting is given up; an ordinary start and buffering are not", async () => {
  const a = await bare();
  for (const s of [3, -1, 1, 2, 3, 1, 3, 1]) a.p.onYtState(s);
  assert.deepEqual(a.calls.failed, []); clearTimeouts(a.p);
  const b = await bare();
  for (let i = 0; i < 40; i++) b.p.onYtState(i % 2 ? -1 : 3);
  assert.equal(b.calls.failed.length, 1); assert.match(b.calls.failed[0], /kept restarting/); clearTimeouts(b.p);
  const c = await bare(); let now = 0;
  for (let i = 0; i < 40; i++) assert.equal(c.p.flapping(now += 2000), false);
});
test("captions are switched off a limited number of times, also when each try makes YouTube report back", async () => {
  const { p, calls } = await bare();
  p.ytCaptionsSweep(); clearTimeouts(p);
  for (let i = 0; i < 50; i++) p.ytCaptionsOff();
  assert.equal(calls.cc, 8);
  p.mode = "virtual"; p.ccLeft = 8; p.ytCaptionsOff(); assert.equal(calls.cc, 8);
});
function clearTimeouts(p) { (p.ccTimers || []).forEach(clearTimeout); }
