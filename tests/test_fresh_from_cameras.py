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
    q.cfg, q.root, q.out, q.dash = {**SQ.DEFAULTS, "bars_beside": False}, tmp_path, tmp_path / "out", tmp_path / "dash"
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


def _run_fresh(tmp_path, monkeypatch, fitted=True):
    q, ev = _queue(tmp_path, monkeypatch)
    ev["seed_until"] = "cameras"
    q.seed(ev)
    if not fitted:
        for m in MS:
            (q.out / m / "calibration.json").unlink()
            (q.out / m / "status.json").write_text(json.dumps({"stages": {}}))
    steps, bad = [], MS[3]

    def write(m, stage, status="ok", verdict=None):
        p = q.out / m / "status.json"
        st = json.loads(p.read_text())
        st["stages"][stage], st["verdict"] = {"status": status}, verdict
        p.write_text(json.dumps(st))

    def step(name, args, gpu, timeout):
        ms = args[args.index("--matches") + 1:]
        steps.append(("bars", ms))
        for m in ms:
            write(m, "calibration")
            write(m, "overlay", *(("failed", "no_bar") if m == bad else ()))
        return 0, ""
    monkeypatch.setattr(q, "step", step)

    def detect(name, ms, *a):
        assert all(q.ok(m, "overlay", "calibration") for m in ms)
        steps.append(("detect", ms))
        for m in ms:
            write(m, "detect")
    monkeypatch.setattr(q, "gpu_batch", detect)
    q.fresh(ev)
    assert q.state["left_out"] == {bad: "no_bar"}
    good = [m for m in MS if m != bad]
    assert [m for k, ms in steps if k == "detect" for m in ms] == good and all(len(ms) <= q.cfg["detect_group"] for k, ms in steps if k == "detect")
    return steps


def test_the_card_gets_work_after_each_group_of_score_bars(tmp_path, monkeypatch):
    steps = _run_fresh(tmp_path, monkeypatch)
    bars = [ms for k, ms in steps if k == "bars"]
    assert [m for ms in bars for m in ms] == MS and all(len(ms) <= 2 for ms in bars)      # few at a time: the card waits for two score bars at most
    assert [k for k, _ in steps] == ["bars", "detect"] * len(bars) and all(d[1] == [m for m in b[1] if m != MS[3]] for b, d in zip(steps[::2], steps[1::2]))


def test_each_detection_takes_all_that_are_ready(tmp_path, monkeypatch):
    """bars_beside: the score bars are read in a process of their own, three of them during each detection run; the card waits only for the very first."""
    q, ev = _queue(tmp_path, monkeypatch)
    q.cfg["bars_beside"] = True
    ev["seed_until"] = "cameras"
    q.seed(ev)
    q.bars, left, runs, waits = None, [], [], []

    def write(m, stage):
        p = q.out / m / "status.json"
        st = json.loads(p.read_text())
        st["stages"][stage] = {"status": "ok"}
        p.write_text(json.dumps(st))

    def read(n):
        for m in left[:n]:
            write(m, "overlay")
        del left[:n]
        if not left:
            q.bars = None
    monkeypatch.setattr(q, "bars_start", lambda ms: (setattr(q, "bars", {"ms": ms}), left.extend(ms)) if q.bars is None else None)
    monkeypatch.setattr(q, "sleep", lambda s: waits.append(s), raising=False)
    monkeypatch.setattr(q, "bars_poll", lambda: read(1))
    monkeypatch.setattr(q, "gpu_batch", lambda name, ms, *a: (runs.append(list(ms)), [write(m, "detect") for m in ms], read(3)))
    q.fresh(ev)
    assert [m for r in runs for m in r] == MS and len(waits) == 1
    assert [len(r) for r in runs] == [1] + [3] * 9 + [2]


def test_an_event_that_fits_its_cameras_does_so_as_a_whole(tmp_path, monkeypatch):
    steps = _run_fresh(tmp_path, monkeypatch, fitted=False)      # a fit may come from any other match of the event
    assert steps[0] == ("bars", MS) and [k for k, _ in steps[1:]] == ["detect"] * 4
