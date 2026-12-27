"""render.match_time: the heat maps and zone times leave out what a frozen or replayed broadcast added."""
import pandas as pd

from frc_vision_scout import render, stalls


def test_frames_cut_from_the_match_are_not_counted(monkeypatch):
    tr = pd.DataFrame({"frame": range(100, 200), "slot": "R1"})
    monkeypatch.setattr(stalls, "frame_map", lambda m, od=None: stalls.FrameMap([(120, 150)]))
    out = render.match_time(tr, "m")
    assert len(out) == 70 and not out["frame"].between(120, 149).any()
    monkeypatch.setattr(stalls, "frame_map", lambda m, od=None: stalls.FrameMap())
    assert len(render.match_time(tr, "m")) == 100


def test_pictures_alone_need_no_video(monkeypatch, tmp_path):
    from frc_vision_scout import cli

    seen = []
    monkeypatch.setattr(cli, "check_inputs", lambda stage, m, tracks=None, video=True: seen.append(video))
    monkeypatch.setattr(cli, "stage_outputs", lambda *a, **k: [tmp_path / "missing"])
    monkeypatch.setattr(render, "run", lambda *a, **k: {})
    cli.run_stage("render", "m", no_video=True)
    cli.run_stage("render", "m", no_video=False)
    assert seen == [False, True]
