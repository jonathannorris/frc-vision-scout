// Score or pass (dashboard/js/data.js launchKind): scores come only from the robot's own alliance zone.
import test from "node:test";
import assert from "node:assert/strict";
import { launchKind } from "../../dashboard/js/data.js";

const blue = (from, to, target) => launchKind({ alliance: "blue", launch_x: from, land_x: to, target });
const red = (from, to, target) => launchKind({ alliance: "red", launch_x: 16.541 - from, land_x: to === null ? null : 16.541 - to, target });

test("the same rule for both alliances", () => {
  for (const at of [blue, red]) {
    assert.equal(at(2, 4.6, "own_hub"), "score");
    assert.equal(at(2, 0, "unknown"), "score", "anything sent off inside the zone is meant for the hub");
    assert.equal(at(8, 1, "pass"), "pass");
    assert.equal(at(8, 1, "unknown"), "pass", "from the middle toward its own end");
    assert.equal(at(8, 4.6, "own_hub"), "pass", "no scores from the middle");
    assert.equal(at(14, 9, "unknown"), "pass", "from the opponent's zone");
    assert.equal(at(8, 6.5, "unknown"), null, "less than 10 ft");
    assert.equal(at(8, 14, "unknown"), null, "the other way");
    assert.equal(at(8, null, "unknown"), null);
    assert.equal(at(5, 4.6, "own_hub"), "score", "beside its own hub");
  }
});
