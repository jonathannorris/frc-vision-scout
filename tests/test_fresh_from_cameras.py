"""Season queue, "seed_until": "cameras": a match starts from its camera fit and what was entered by hand; nothing an earlier run computed comes along.
No daemon, no video."""
import json

from frc_vision_scout import season_queue as SQ

MS = [f"2026zzz_qm{i}" for i in range(1, 31)]


def _queue(tmp_path, monkeypatch):
    src = tmp_path / "seeds"
    for m in MS:
        (src / m).mkdir(parents=True)
        for f in SQ.SEED_FILES + SQ.SEED_OPTIONAL:
            (src / m / f).write_text("{}")
        (src / m / "status.json").write_text(json.dumps({
            "stages": {s: {"status": "ok"} for s in ("precheck", "overlay", "calibration", "detect", "identify", "track")},
            "info": {"overlay": {"events": {}}, "calibration": {"root": m}, "teams_schedule": {}, "detection": {}, "calibration_measure": {}}}))
    q = SQ.Queue.__new__(SQ.Queue)
    q.cfg, q.root, q.out, q.dash = {**SQ.DEFAULTS}, tmp_path, tmp_path / "out", tmp_path / "dash"
    q.state, q.ev = {"left_out": {}, "views_done": {}, "tries": {}}, None
    for k in ("save", "log", "check_stop", "wait_clear", "same_detector"):
        monkeypatch.setattr(q, k, lambda *a, **b: None, raising=False)
    return q, {"event": "2026zzz", "matches": MS, "seed_from": str(src)}


def test_only_cameras_and_hand_entries_come_along(tmp_path, monkeypatch):
    q, ev = _queue(tmp_path, monkeypatch)
    q.seed({**ev, "seed_until": "cameras"})
    have = {p.name for p in (q.out / MS[0]).iterdir()}
    assert {"match.json", "calibration.json", "landmarks.json", "landmark_picks.json", "no_show_checks.json", "bumper_reads.json", "status.json"} <= have
    assert not have & {"overlay.csv", "overlay_summary.json", "detections.csv", "calibration_robot_check.json"}
    st = json.loads((q.out / MS[0] / "status.json").read_text())
    assert list(st["stages"]) == ["calibration"] and set(st["info"]) == {"calibration", "teams_schedule"}


def test_the_older_ways_are_unchanged(tmp_path, monkeypatch):
    q, ev = _queue(tmp_path, monkeypatch)
    q.seed({**ev, "seed_until": "calibration"})
    assert (q.out / MS[0] / "overlay.csv").exists() and not (q.out / MS[0] / "detections.csv").exists()
    assert list(q.status_of(MS[0])) == ["precheck", "overlay", "calibration"]


def test_score_bars_are_read_in_groups_before_the_detector(tmp_path, monkeypatch):
    q, ev = _queue(tmp_path, monkeypatch)
    ev["seed_until"] = "cameras"
    q.seed(ev)
    steps, bad = [], MS[3]

    def write(m, stage, status="ok", verdict=None):
        p = q.out / m / "status.json"
        st = json.loads(p.read_text())
        st["stages"][stage], st["verdict"] = {"status": status}, verdict
        p.write_text(json.dumps(st))

    def step(name, args, gpu, timeout):
        ms = args[args.index("--matches") + 1:]
        steps.append(len(ms))
        for m in ms:
            write(m, "overlay", *(("failed", "no_bar") if m == bad else ()))
        return 0, ""
    monkeypatch.setattr(q, "step", step)

    def detect(name, ms, *a):
        steps.append("detect")
        for m in ms:
            write(m, "detect")
    monkeypatch.setattr(q, "gpu_batch", detect)
    q.fresh(ev)
    assert steps == [24, 6] + ["detect"] * -(-(len(MS) - 1) // q.cfg["detect_group"])
    assert q.state["left_out"] == {bad: "no_bar"}
