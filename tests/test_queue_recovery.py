"""What the season queue does when something is not as it should be: videos that cannot be listed, a reboot in the middle of a file, half an export, a second process on the card
while the queue only waits. No daemon, no video."""
import json
import os
import time
import types

import pytest

from frc_vision_scout import batch
from frc_vision_scout import season_queue as SQ

MS = ["2026demo_qm1", "2026demo_qm2"]
OK = {"status": "ok"}


@pytest.fixture
def q(tmp_path, monkeypatch):
    (tmp_path / "queue.json").write_text(json.dumps({"events": [{"event": "2026demo"}], "kernel_log": False, "game_pattern": f"[s]tandin-{os.getpid()}", "lock": str(tmp_path / "gpu"),
                                                     "min_free_gb": 0, "load_max": 1e6, "gpu_pause_s": 0}))
    monkeypatch.setattr(SQ.os, "sync", lambda: None)
    monkeypatch.setattr(SQ, "POLL_S", 0.01)
    q = SQ.Queue(tmp_path)
    q.ev = q.cfg["events"][0]
    monkeypatch.setattr(q, "wait_clear", lambda: None)
    return q


def put(q, m, **stages):
    (q.out / m).mkdir(parents=True, exist_ok=True)
    (q.out / m / "status.json").write_text(json.dumps({"match": m, "stages": stages}))


def stages(q, m):
    return json.loads((q.out / m / "status.json").read_text())["stages"]


@pytest.mark.parametrize("ms", [None, MS])
def test_an_event_does_not_end_without_its_matches_when_they_could_not_be_prepared(q, monkeypatch, ms):
    if ms:
        q.ev["matches"] = ms
    monkeypatch.setattr(q, "step", lambda *a, **k: (2, "no NAS manifest"))
    with pytest.raises(RuntimeError, match="could not be prepared"):
        q.fresh(q.ev)
    assert not q.state["left_out"] and not (q.root / "lists").exists()


def test_an_event_without_a_single_video_is_an_error(q, monkeypatch):
    monkeypatch.setattr(q, "step", lambda *a, **k: (0, ""))
    with pytest.raises(RuntimeError, match="no video of this event"):
        q.fresh(q.ev)
    assert not (q.root / "lists").exists()
