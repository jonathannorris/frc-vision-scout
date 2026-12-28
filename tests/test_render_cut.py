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


def test_every_picture_leaves_out_the_cut_frames(monkeypatch, tmp_path):
    ov = pd.DataFrame({"frame": range(100, 200)})
    tr = ov.assign(slot="R1")
    monkeypatch.setattr(stalls, "frame_map", lambda m, od=None: stalls.FrameMap([(120, 150)]))
    for name, value in (("load_tracks", tr), ("load_summary", {"events": {"match_start": 100, "match_end": 200}}), ("slot_teams", {}), ("load_overlay", ov), ("out_dir", tmp_path)):
        monkeypatch.setattr(render, name, lambda *a, _v=value: _v)
    monkeypatch.setattr(render.cfg, "use_match", lambda m: None)
    seen = {}
    for name in ("plot_paths", "plot_heatmaps", "plot_zones"):
        monkeypatch.setattr(render, name, lambda *a, _n=name: seen.update({_n: [len(x) for x in a if isinstance(x, pd.DataFrame)]}))
    render.run("m", video=False)
    assert seen == {"plot_paths": [70], "plot_heatmaps": [70], "plot_zones": [70, 70]}
