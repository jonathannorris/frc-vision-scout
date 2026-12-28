// The fade at the edge of a row that scrolls sideways (dashboard/js/scrollcue.js).
import test from "node:test";
import assert from "node:assert/strict";
import { edges, scrollFor } from "../../dashboard/js/scrollcue.js";

const row = (scrollLeft, scrollWidth = 600, clientWidth = 300) => ({ scrollLeft, scrollWidth, clientWidth });
test("only the edges that have more, and none for rounding", () => {
  assert.deepEqual([row(0), row(150), row(300), row(0, 300), row(0.5, 301)].map((r) => Object.values(edges(r)).join()), ["false,true", "true,true", "true,false", "false,false", "false,false"]);
});
test("the pressed choice: the row stays at its start where the choice is in view, else moves as little as needed", () => {
  assert.equal(scrollFor(row(0), 50, 80), 0);
  assert.equal(scrollFor(row(0), 280, 80), 100);
  assert.equal(scrollFor(row(0), 520, 80), 300, "not past the end");
  assert.equal(scrollFor(row(300), 10, 80), 0, "not before the start");
});
