"""Two processes note things about the same match in its status.json (the season queue's score bars beside its detections; 2026cascmp, 25 Dec 2026): neither may take the
other's records back."""
import json
import subprocess
import sys
import types
from pathlib import Path

from frc_vision_scout import batch

A, B = "2026xxtst_qm1", "2026xxtst_qm2"
SRC = Path(__file__).resolve().parents[1] / "src"


def runner(ms, **kw):
    return batch.Runner(ms, types.SimpleNamespace(**{**dict(
        until=None, force=False, from_stage=None, no_export=True, trim="off", redo_calibration=False, workers=1, pre_first=False, threads_per_worker=1), **kw}))


def home(tmp_path, monkeypatch):
    for k in ("OUT_DIR", "WORK_DIR"):
        monkeypatch.setattr(batch, k, tmp_path / k)
        monkeypatch.setattr(batch.cfg, k, tmp_path / k)
    monkeypatch.setenv("FRC_IDENTITY_AUTO", "0")


def disk(m):
    return json.loads(batch.status_path(m).read_text())


def test_the_score_bars_leave_the_detections_records_alone(tmp_path, monkeypatch):
    home(tmp_path, monkeypatch)
    bars = runner([A, B], until="calibration")                        # reads both matches' status now
    for m in (A, B):
        bars.update(m, {"stages": {"overlay": {"status": "ok", "seconds": 5}}, "info": {"video": {"native_fps": 30}}})
    det = runner([A], until="detect")                                 # the first match is ready and goes to the card
    det.st[A]["stages"]["detect"] = {"status": "running"}
    det.save(A)
    rec = {"status": "ok", "seconds": 40, "timing": {"wall_s": 40}, "result": {"one_pass": {"views": "ok"}, "band": [188, 540], "band_source": "calibration", "settings": {"conf": .01}}}
    det.update(A, {"stages": {"detect": rec}})
    batch.TM.task(det.st[A], "robots check of the camera fit", {"wall_s": 1})
    det.refresh(A)
    for m in (A, B):                                                  # as at the end of a run
        bars.refresh(m)
    st = disk(A)
    assert st["stages"]["detect"] == rec and st["stages"]["overlay"]["status"] == "ok"
    assert st["info"]["detect_band"]["source"] == "calibration" and st["info"]["detector"] == {"conf": .01}
    assert [t["what"] for t in st["timing"]["tasks"]] == ["robots check of the camera fit"]
    assert "detect" not in disk(B)["stages"]


def test_both_ways_and_what_is_changed_here_stays(tmp_path, monkeypatch):
    home(tmp_path, monkeypatch)
    one, two = runner([A]), runner([A])
    one.st[A]["stages"]["overlay"] = {"status": "ok"}
    one.save(A)
    two.st[A]["stages"]["overlay"] = {"status": "failed"}
    two.st[A]["info"]["x"] = 1
    two.save(A)                                                       # the last word on a stage both changed
    batch.TM.task(one.st[A], "one", {"wall_s": 1})
    one.save(A)
    batch.TM.task(two.st[A], "two", {"wall_s": 1})
    two.save(A)
    st = disk(A)
    assert st["stages"]["overlay"] == {"status": "failed"} and st["info"]["x"] == 1
    assert [t["what"] for t in st["timing"]["tasks"]] == ["one", "two"]
    two.st[A]["stages"].pop("overlay")
    two.save(A)
    one.save(A)
    assert "overlay" not in disk(A)["stages"]


def test_another_process_running_stage_is_not_called_interrupted(tmp_path, monkeypatch):
    home(tmp_path, monkeypatch)
    bars, det = runner([A]), runner([A])
    det.st[A]["stages"]["detect"] = {"status": "running"}
    det.save(A)
    bars.save(A)
    det.st[A]["stages"]["detect"] = {"status": "ok"}
    det.save(A)
    bars.mark_interrupted(A)
    assert disk(A)["stages"]["detect"]["status"] == "ok"
    bars.st[A]["stages"]["overlay"] = {"status": "running"}
    bars.save(A)
    bars.mark_interrupted(A)
    assert disk(A)["stages"]["overlay"]["status"] == "interrupted" and disk(A)["stages"]["detect"]["status"] == "ok"


def test_many_writes_at_once(tmp_path, monkeypatch):
    home(tmp_path, monkeypatch)
    code = """
import sys, types
from pathlib import Path
from frc_vision_scout import batch
root, name = Path(sys.argv[1]), sys.argv[2]
for k in ("OUT_DIR", "WORK_DIR"):
    setattr(batch, k, root / k); setattr(batch.cfg, k, root / k)
r = batch.Runner(["2026xxtst_qm1"], types.SimpleNamespace(until=None, force=False, from_stage=None, no_export=True))
for i in range(40):
    r.st["2026xxtst_qm1"]["info"][f"{name}{i}"] = i
    r.save("2026xxtst_qm1")
"""
    ps = [subprocess.Popen([sys.executable, "-c", code, str(tmp_path), n], env={"PYTHONPATH": str(SRC), "PATH": "/usr/bin:/bin"}) for n in "ab"]
    assert [p.wait() for p in ps] == [0, 0]
    assert {f"{n}{i}" for n in "ab" for i in range(40)} <= set(disk(A)["info"])
