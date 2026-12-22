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
