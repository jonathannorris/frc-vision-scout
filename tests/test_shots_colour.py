"""Synthetic field pictures only. No video decoder or GPU needed."""
import json
import runpy
import sys
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import config as cfg, field, layout, one_pass, video
from frc_vision_scout.seasons.y2026 import shots, shots_colour as colour, shots_detect as SD, shots_gpu


M = "2026test_qm1"


def yellow(s, h=25, v=255):
    return cv2.cvtColor(np.uint8([[[h, s, v]]]), cv2.COLOR_HSV2BGR)[0, 0].tolist()


def picture(s=45):
    im = np.full((540, 1920, 3), 80, np.uint8)
    for x in (800, 900, 1000):
        cv2.circle(im, (x, 270), 7, yellow(s), -1)
    return im


@pytest.fixture
def match(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(cfg, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(cfg, "VIDEO_DIR", tmp_path)
    monkeypatch.setattr(cfg, "_FPS_CACHE", {M: Fraction(24)})
    monkeypatch.setattr(cfg, "_STEP_CACHE", {M: 1})
    monkeypatch.delenv("FRC_NAS_DIR", raising=False)
    monkeypatch.setenv(SD.AREA_ENV, "off")
    monkeypatch.setenv(SD.ABOVE_ENV, "0")
    monkeypatch.setenv("FRC_SHOTS_FAST", "0")
    monkeypatch.setenv("FRC_DEINTERLACE", "0")
    monkeypatch.setenv("FRC_PICTURE_TIMES", "0")
    monkeypatch.setattr(video, "open_video", lambda *_: pytest.fail("unexpected decoder"))
    cfg.video_path(M).write_bytes(b"placeholder")
    cam = field._look_at_camera([8, -10, 5], [8, 4, 0], 1350)
    field.calibration_path(M).write_text(json.dumps({"camera": cam.to_dict()}))
    events = dict(match_start=100, auto_end=580, teleop_start=650, match_end=4000)
    (cfg.out_dir(M) / "overlay_summary.json").write_text(json.dumps({"events": events, "shift_changes": []}))
    im, reads = picture(), []

    def read(m, i):
        assert m == M
        reads.append(i)
        return im

    monkeypatch.setattr(video, "read_frame", read)
    return im, reads


@pytest.mark.parametrize("s,limit", [(30, 20), (45, 20), (60, 45), (70, 70), (210, 70)])
def test_floor_fuel_and_pale_crowd(match, s, limit):
    im, reads = match
    im[:] = picture(s)
    for x in range(50, 1900, 22):
        cv2.circle(im, (x, 100), 8, yellow(32), -1)   # the crowd, outside the projected carpet
    got = SD.s_min_info(M)
    assert got["s_min"] == limit and got["pixels"] > 1000
    assert got["percentiles"] == {f"p{q}": s for q in (5, 10, 25, 50, 75, 90)}
    assert reads == [100 + t * 24 + dt for t in (0, 5, 14, 26, 60, 110) for dt in (0, 12)]


def test_touching_fuel_and_lower_quartile(match):
    im, _ = match
    im[:] = 80
    for x in range(850, 1070, 13):
        cv2.circle(im, (x, 270), 7, yellow(47 if x < 935 else 90), -1)
    got = SD.s_min_info(M)
    assert got["percentiles"]["p25"] == 47 and got["s_min"] == 20
    assert got["percentiles"]["p50"] == 90


@pytest.mark.parametrize("scene", ["wood", "boards", "graphic", "moving", "few", "no fit", "no start", "no pictures"])
def test_no_evidence_keeps_70(match, monkeypatch, scene):
    im, reads = match
    if scene == "wood":
        im[:] = yellow(50, h=20, v=200)
    elif scene == "boards":
        im[:] = 80
        for y in range(230, 330, 16):
            im[y:y + 12, 650:1250] = yellow(50, h=20, v=200)
    elif scene == "graphic":
        p = field.calibration_path(M)
        cal = json.loads(p.read_text())
        cal["camera"]["cy"] = 40
        p.write_text(json.dumps(cal))
        im[:] = 80
        for x in range(700, 1200, 25):
            cv2.circle(im, (x, 40), 7, yellow(39), -1)
    elif scene == "moving":
        second = np.roll(im, 25, axis=1)
        monkeypatch.setattr(video, "read_frame", lambda m, i: im if (i - 100) % 24 == 0 else second)
    elif scene == "few":
        im[:] = 80
        cv2.circle(im, (900, 270), 4, yellow(45), -1)
    elif scene == "no fit":
        field.calibration_path(M).unlink()
    elif scene == "no start":
        (cfg.out_dir(M) / "overlay_summary.json").write_text('{"events":{"match_start":null}}')
    else:
        cfg.video_path(M).unlink()
    got = SD.s_min_info(M)
    assert got["s_min"] == 70
    if scene == "few":
        assert 0 < got["pixels"] < 1000 and got["percentiles"]["p25"] == 45
    else:
        assert got["pixels"] == 0
    if scene.startswith("no "):
        assert not reads


def test_measure_once_then_invalidate(match, monkeypatch):
    im, reads = match
    first = SD.s_min_info(M)
    cache = cfg.work_dir(M, "shots") / "s_min.json"
    assert json.loads(cache.read_text())["measurement"] == first
    im[:] = picture(80)
    assert SD.s_min(M) == 20 and len(reads) == 12
    cfg.video_path(M).write_bytes(b"new video")
    assert SD.s_min(M) == 70 and len(reads) == 24
    p = field.calibration_path(M)
    cal = json.loads(p.read_text())
    cal["camera"]["cx"] += 1
    p.write_text(json.dumps(cal))
    im[:] = picture(55)
    assert SD.s_min(M) == 32 and len(reads) == 36
    monkeypatch.setitem(colour.RULE, "min_pixels", 100_000)
    assert SD.s_min(M) == 70 and len(reads) == 48
    assert SD.s_min(M) == 70 and len(reads) == 48
    (cfg.out_dir(M) / "overlay_summary.json").write_text('{"events":{"match_start":0}}')
    assert SD.s_min(M) == 70 and len(reads) == 60 and reads[-12] == 0


def test_gpu_table_and_opencv_agree_across_limits():
    im = np.random.default_rng(1).integers(0, 256, (65, 257, 3), np.uint8)
    im[0, :4] = [yellow(s) for s in (44, 45, 69, 70)]
    ignore = np.zeros(im.shape[:2], bool)
    ignore[2:5, 3:70] = True
    b, g, r = im.astype(np.uint32).transpose(2, 0, 1)
    code = (b << 16) | (g << 8) | r
    for limit in (70, 45, 70):
        expected = cv2.inRange(cv2.cvtColor(im, cv2.COLOR_BGR2HSV), (19, limit, 90), (34, 255, 255))
        expected[ignore] = 0
        assert np.array_equal(SD.yellow_mask(im, ignore, limit), expected)
        assert np.array_equal(shots_gpu.yellow_lut(limit)[code] & ~ignore, expected > 0)
        assert expected[0, :4].tolist() == ([0, 255, 255, 255] if limit == 45 else [0, 0, 0, 255])


def test_signatures_match_old_files_only_at_70(match):
    im, _ = match
    im[:] = picture(140)
    v = cfg.video_path(M)
    old = dict(k=1, layout=layout.STANDARD.as_dict(), H=7, TOP=540, BG_MIN=10,
               mask_rects=[[615, 10, 1300, 70]], hsv=[19, 34, 70, 90], area=[6, 360])
    shared = dict(video=v.name, size=v.stat().st_size, mtime_ns=v.stat().st_mtime_ns, **old)
    kept = dict(**old, above=0)
    assert json.dumps(SD._signature(M)) == json.dumps(shared)
    assert json.dumps(SD._kept_signature(M)) == json.dumps(kept)
    SD.save_kept(M, 10, 11, [(10, [])])
    assert list(SD.load_kept(M, 10, 11)) == [(10, [])]
    im[:] = picture(45)
    (cfg.work_dir(M, "shots") / "s_min.json").unlink()
    assert SD._signature(M) == dict(shared, hsv=[19, 34, 20, 90])
    assert SD._kept_signature(M) == dict(kept, hsv=[19, 34, 20, 90])
    assert SD.load_kept(M, 10, 11) is None


@pytest.mark.parametrize("s,usable", [(45, False), (180, True)])
def test_score_bar_pass_before_the_start_is_known(match, s, usable):
    im, reads = match
    im[:] = picture(s)
    p = cfg.out_dir(M) / "overlay_summary.json"
    summary = p.read_text()
    p.unlink()
    col = SD.BlobCollector(M)
    assert col.close(True) and not reads
    p.write_text(summary)
    assert (SD.load_shared(M, 0, 1) is not None) == usable
    assert len(reads) == 12


def test_one_pass_and_standalone_use_the_same_limit(match, monkeypatch):
    _, reads = match
    monkeypatch.setattr(shots, "stream_window", lambda m: (7, 9))
    tap = one_pass.Balls(M)
    assert len(reads) == 12  # before the stream

    def frames(above=0):
        for i in range(16):
            im = np.zeros((540 + above, 1920, 3), np.uint8)
            cv2.circle(im, (200 + 12 * i, 80 + above), 5, yellow(49), -1)
            yield i, im

    other = SD.BlobCollector("another", threads=0)
    for i, im in frames():
        tap.flushed([i], [im], [])
        other.give(i, im)
    assert other.end() == [(7, []), (8, [])] and not other.err
    assert tap.finish() == "ok"
    kept = list(SD.load_kept(M, 7, 9))
    assert len(kept) == 2 and all(len(bl) == 1 for _, bl in kept)
    monkeypatch.setattr(SD, "iter_frames", lambda *a, **kw: frames())
    assert list(SD._detect_blobs(M, 7, 9)) == kept
    monkeypatch.setattr(SD, "iter_frames_above", lambda m, above, **kw: frames(above))
    monkeypatch.setattr(SD, "above_window_rows", lambda m: 160)
    assert list(SD._detect_blobs(M, 7, 9)) == kept
    monkeypatch.setattr(SD, "above_window_rows", lambda m: 0)
    cfg.video_path(M).unlink()
    assert list(SD.detect_blobs(M, 7, 9)) == kept and len(reads) == 12


def test_report_only_changes_for_pale_fuel(match, monkeypatch):
    im, _ = match
    monkeypatch.setattr(cfg, "FPS", 24)
    monkeypatch.setattr(SD, "iter_frames", lambda *a, **kw: iter(()))
    tracks = pd.DataFrame([dict(frame=100, t=100 / 24, slot=s, team=i, x_m=i, y_m=2, status="detected",
                                alliance="red" if s.startswith("R") else "blue") for i, s in enumerate(shots.SLOTS)])
    monkeypatch.setattr(shots, "load_tracks", lambda m: tracks)

    def report():
        shots.run(M, verify=False)
        rep = json.loads((cfg.out_dir(M) / "shots_report.json").read_text())
        del rep["runtime_s"], rep["peak_rss_mb"]
        return rep

    pale = report()
    assert pale["parameters"]["detect.S_MIN"] == pale["detection_stats"].pop("s_min") == 20
    assert pale["detection_stats"].pop("s_min_pixels") == SD.s_min_info(M)["pixels"]
    im[:] = picture(190)
    cfg.video_path(M).write_bytes(b"strong fuel")
    strong = report()
    assert strong["parameters"]["detect.S_MIN"] == SD.S_MIN == 70
    pale["parameters"]["detect.S_MIN"] = 70
    assert json.dumps(pale) == json.dumps(strong)


def test_script_prints_one_measurement_per_match(match, monkeypatch, capsys):
    im, _ = match
    path = Path(__file__).parents[1] / "experiments/pale_fuel/try_limit.py"
    monkeypatch.setattr(sys, "argv", [str(path), M, "missing"])
    monkeypatch.setattr(video, "read_frame", lambda m, i: print("reader message") or im)
    runpy.run_path(str(path), run_name="__main__")
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert rows == [dict(match_id=m, **SD.s_min_info(m)) for m in (M, "missing")]
