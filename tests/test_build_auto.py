"""The automatic camera fit's own steps (field_landmarks.build_auto), without a video: what the reference picture belongs to, and which start is kept."""
import json

import numpy as np
import pytest

from frc_vision_scout import config, field as F, field_landmarks as FL, layout as L

TAG = {k: v for k, v in zip(("tl", "tr", "br", "bl"), ([900.0, 200.0], [920.0, 200.0], [920.0, 220.0], [900.0, 220.0]))}


class Stop(Exception):
    pass


@pytest.fixture
def match(monkeypatch, tmp_path):
    m = "2026x_qm1"
    monkeypatch.setattr(config, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(config, "WORK_DIR", tmp_path / "work")
    video = tmp_path / f"{m}.mp4"
    video.write_bytes(b"one")
    monkeypatch.setattr(config, "video_path", lambda _m: video)
    monkeypatch.setattr(config, "video_frame_step", lambda _m: 1)
    od = config.out_dir(m)
    built = []

    def reference(_m, save_samples=True, start=0, stop=None):
        built.append((start, stop))
        im = np.zeros((540, 1920, 3), np.uint8)
        for f in ("reference_field.png", "reference_prematch.png"):
            FL.cv2.imwrite(str(od / f), im)
        return [im], im, im

    monkeypatch.setattr(FL, "build_reference", reference)
    monkeypatch.setattr(FL, "detect_tags", lambda frames: {10: dict(TAG, n_detections=9)})
    return m, od, video, built


def _events(od, a, b):
    (od / "overlay_summary.json").write_text(json.dumps({"events": {"match_start": a, "match_end": b}}))


def test_tall_picture_pnp_uses_the_shrunken_focal_grid():
    field = L.FieldMap(L.Spec(field_tall=(90, 900)))
    xyz = np.random.default_rng(23).uniform([-4, -2, 5], [4, 2, 9], (20, 3))
    raw = 500 * xyz[:, :2] / xyz[:, 2:] + [960, 495]
    pixels = np.column_stack(field.to_canonical(*raw.T))
    cam, error = FL._initial_camera([dict(xyz=p, uv=q) for p, q in zip(xyz, pixels)], field.scale)
    assert error < .01
    assert (cam.cx, cam.cy, cam.fx, cam.fy) == pytest.approx((960, 270, 500 * field.scale, 500 * field.scale))


def test_the_reference_picture_is_made_again_for_another_video_layout_or_match_time(match, monkeypatch):
    m, od, video, built = match
    monkeypatch.setattr(FL, "load_picks", lambda _m: (_ for _ in ()).throw(Stop()))

    def times():
        built.clear()
        with pytest.raises(Stop):
            FL.build_auto(m, verbose=False)
        return len(built)

    _events(od, 300, 5000)
    assert (times(), times()) == (1, 0)
    (od / "match.json").write_text(json.dumps({"broadcast": L.COMPOSITES["cmp2026"].as_dict()}))
    assert (times(), times()) == (1, 0)                    # the field stands in other rows
    _events(od, 900, 5600)
    assert (times(), times()) == (1, 0)
    video.write_bytes(b"another")
    assert (times(), times()) == (1, 0)
    video.unlink()
    assert times() == 0                                    # no video: what is there is all there is
    video.write_bytes(b"a third")
    (config.work_dir(m, "field") / "reference_from.json").unlink()
    assert (times(), times()) == (1, 0)                    # made before this was written down, or by hand from the whole video


def test_a_start_that_kept_nothing_does_not_win(match, monkeypatch):
    """two cells explain as many samples of the lines, and one has no rms (nan): min() gave whichever came first"""
    m, od, _, _ = match
    cam = F._look_at_camera([8.27, -20.0, 5.0], [8.27, 4.0, 0.0], 1500.0)
    grid = [dict(yd=yd, y=-yd, z=5.0, score=9, tag_rms=0.5, f=1500.0, cam=cam) for yd in (FL.SEARCH_Y[0] + 1, FL.SEARCH_Y[1] - 1)]
    monkeypatch.setattr(FL, "load_picks", lambda _m: [])
    monkeypatch.setattr(FL, "_initial_camera", lambda pts, scale: (cam, 0.5))
    monkeypatch.setattr(FL, "position_search", lambda *a, **k: grid)
    monkeypatch.setattr(FL, "alignment_score", lambda *a, **k: {"total": 40})
    for order in ((float("nan"), 1.5), (1.5, float("nan"))):
        rms = iter((1.0, 1.0, *order))                     # both cells with the lens held, then both free
        monkeypatch.setattr(FL, "_passes", lambda *a, **k: (cam, [], [], None, None, next(rms)))
        d = FL.build_auto(m, verbose=False)
        assert [x["fit_rms_px"] for x in d["auto_log"] if x["step"] == "chosen hypothesis"] == [1.5]


def test_a_tag_seen_only_early_is_printed(match, monkeypatch, capsys):
    m, _, _, _ = match
    q = np.array([TAG[k] for k in ("br", "bl", "tl", "tr")])
    t = FL.tags_of([(0, 10, q)], 40)
    assert t[10]["early_minus_late_px"] is None
    monkeypatch.setattr(FL, "detect_tags", lambda frames: t)
    (config.work_dir(m, "field") / "reference_from.json").write_text("{}")
    FL.build(m)
    assert "not known" in capsys.readouterr().out
    assert not (config.work_dir(m, "field") / "reference_from.json").exists()      # its pictures are not build_auto's


@pytest.mark.parametrize("fps, want", [(29.97, 30), (29.6, 30), (30.0, 30), (25.0, 25)])
def test_the_robots_check_takes_its_seconds_from_the_match(monkeypatch, tmp_path, fps, want):
    """its first seconds are counted in frames; 30 stays what a match of about 30 frames/s gets"""
    from frc_vision_scout import batch

    od, end = tmp_path / "2026x_qm1", round(fps * 170)
    od.mkdir()
    monkeypatch.setattr(batch, "OUT_DIR", tmp_path)
    (od / "calibration.json").write_text(json.dumps({"camera": F._look_at_camera([8.27, -20.0, 5.0], [8.27, 4.0, 0.0], 1500.0).to_dict()}))
    (od / "detections.csv").write_text("frame,bx,by,conf,alliance\n300,900,300,0.9,red\n")
    (od / "overlay_summary.json").write_text(json.dumps({"events": {"match_start": 100, "match_end": end}, "events_t": {"match_end": round(end / fps, 3)}}))
    got = []
    monkeypatch.setattr(F, "check_robots_on_field", lambda *a, fps=30.0: got.append(fps) or ([], {}))
    batch.camera_robot_check("2026x_qm1")
    assert got == [want]


def _fit_file(od, group):
    od.mkdir(parents=True, exist_ok=True)
    cam = F._look_at_camera([8.27, -20.0, 5.0], [8.27, 4.0, 0.0], 1500.0)
    (od / "calibration.json").write_text(json.dumps({"camera": cam.to_dict(), "fit_summary": {"all": {}, "checks_not_in_fit": {group: {}, "tag13 (check only)": {}}}}))


def test_a_line_that_was_only_compared_is_never_fitted(match, monkeypatch):
    """a guardrail that bows: traced for the comparison, but the fit must not see it"""
    m, od, _, _ = match
    cam, seen = F._look_at_camera([8.27, -20.0, 5.0], [8.27, 4.0, 0.0], 1500.0), []

    def fit(pts, lines, **k):
        seen.append(sorted(x["line"] for x in lines))
        raise RuntimeError("far enough for the test")

    monkeypatch.setattr(FL, "_trace_along", lambda *a: [[900.0, 200.0]] * 5)
    monkeypatch.setattr(F, "fit", fit)
    for compared in ((), ("near_rail_top",)):
        with pytest.raises(RuntimeError):
            FL._passes({"median": None, "prematch": None}, [], cam, {}, compared=compared)
    assert "near_rail_top" in seen[0]
    assert seen[1] == [x for x in seen[0] if x != "near_rail_top"]


@pytest.mark.parametrize("landmarks_there", [False, True])
def test_every_try_of_a_pinned_fit_keeps_the_rail_out(match, monkeypatch, landmarks_there):
    """the pinned try, the first fit after it is refused, and landmarks made earlier"""
    import contextlib
    from frc_vision_scout import batch

    m, od, _, _ = match
    pin, got = "2026x_qm9", []
    _fit_file(config.out_dir(pin), "near_rail_top (check only)")
    assert F.compared_lines(pin) == ("near_rail_top",)     # the tag is no line
    if landmarks_there:
        (od / "landmarks.json").write_text(json.dumps({"lines": [{"line": "near_rail_top"}, {"line": "center_line", "check_only": False}]}))
    monkeypatch.setattr(batch, "match_log", lambda m, what: contextlib.nullcontext())
    monkeypatch.setattr(FL, "build_auto", lambda _m, **k: got.append(k["compared"]))
    monkeypatch.setattr(F, "run", lambda _m: (_ for _ in ()).throw(F.CalibrationRefused("refused for the test")))
    batch.task_autocal(m, pin)
    if landmarks_there:
        assert not got
        assert [x["check_only"] for x in json.loads((od / "landmarks.json").read_text())["lines"]] == [True, False]
    else:
        assert len(got) >= 2 and set(got) == {("near_rail_top",)}
