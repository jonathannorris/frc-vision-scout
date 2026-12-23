"""bring_events.warnings: a lane that loses its work without failing is reported."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "experiments" / "vast_rematch"))
import bring_events as B  # noqa: E402

WHY = "only 0.5 GB of memory available"


def test_warnings():
    seen, d = {}, {"stops": [], "full": 3}
    assert B.warnings(d, seen) == []
    d["stops"] = [["2026-12-23T01:00:00+00:00", WHY], ["2026-12-23T02:30:00+00:00", WHY]]
    assert B.warnings(d, seen) == [f"stopped to give way 2 times, 1 in the last hour: {WHY}"]
    assert B.warnings(d, seen) == []                  # said once
    d["stops"] += [["2026-12-23T02:40:00+00:00", WHY], ["2026-12-23T03:00:00+00:00", WHY]]
    assert B.warnings(d, seen)[0].startswith("WARNING stopped to give way 4 times, 3 in the last hour")
    d["full"] = 25
    assert B.warnings(d, seen) == ["WARNING the card was full 25 times"] and B.warnings(d, seen) == []
