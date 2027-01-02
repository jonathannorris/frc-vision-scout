import test from "node:test";
import assert from "node:assert/strict";
import { matchSpan } from "../../dashboard/js/playback.js";

test("a phone's timeline runs from just before the match to just after it", () => {
  const m = (events) => ({ n: 6000, fps: 30, meta: { events } });
  assert.deepEqual(matchSpan(m({ match_start: 300, match_end: 5100 })), [240, 5250]);
  assert.deepEqual(matchSpan(m({ match_start: 0, match_end: 5990 })), [0, 5999]);
  assert.deepEqual(matchSpan(m({})), [0, 5999]);
  assert.deepEqual(matchSpan(m({ match_start: 300, match_end: 400 })), [0, 5999]); // not a match's length: the whole video
});
