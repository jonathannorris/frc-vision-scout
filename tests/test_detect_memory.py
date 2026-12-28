"""What two finders beside each other need of the machine's memory: frames kept ahead of the network, and a main process without torch."""
import pickle
import pickletools
import threading
import time
import types

import numpy as np
import pytest

from frc_vision_scout import detect


@pytest.mark.parametrize("setting,most", [(None, detect.AHEAD), ("5", 5), ("0", 1)])
def test_no_more_frames_wait_than_the_setting_allows(monkeypatch, setting, most):
    monkeypatch.delenv("FRC_DETECT_AHEAD", raising=False)
    if setting is not None:
        monkeypatch.setenv("FRC_DETECT_AHEAD", setting)
    made = []

    def frames():
        for i in range(200):
            made.append(i)
            yield i, None

    it = detect._prefetched(frames())
    assert next(it)[0] == 0
    end = time.time() + 5
    while len(made) < most + 2 and time.time() < end:      # one given, `most` waiting, one in the thread's hand
        time.sleep(0.01)
    time.sleep(0.1)
    assert len(made) == most + 2
    assert [i for i, _ in it] == list(range(1, 200))      # every frame, in order


@pytest.mark.parametrize("device,fast,env,on", [("mps", False, None, True), ("mps:0", False, None, True), ("cuda:0", True, None, True), ("cuda:0", False, None, False),
                                                ("cpu", False, None, False), ("mps", False, "off", False), ("cpu", False, "on", True)])
def test_who_decodes_ahead_and_the_boxes_are_the_same(tmp_path, monkeypatch, device, fast, env, on):
    monkeypatch.delenv("FRC_DETECT_PREFETCH", raising=False)
    monkeypatch.setenv("FRC_DETECT_TWICE", "0")
    if env:
        monkeypatch.setenv("FRC_DETECT_PREFETCH", env)
    main, readers, batches = threading.get_ident(), set(), []

    def frames(m, want, start, stop, side_views=False, seen=None):
        for i in range(start, stop):
            readers.add(threading.get_ident() != main)
            yield i, np.full((4, 4, 3), i, np.uint8)

    def boxes(pictures):
        batches.append([int(p[0, 0, 0]) for p in pictures])
        return [[dict(x0=float(i), y0=1.0, x1=i + 2.0, y1=3.0, alliance="red", conf=.5, bx=i + 1.0, by=2.0)] for i in batches[-1]]
    monkeypatch.setattr(detect, "iter_frames_selected", frames)
    monkeypatch.setattr(detect, "match_video_info", lambda m: {"frames": 60})
    monkeypatch.setattr(detect, "detect_band", lambda m: (0, 4))
    monkeypatch.setattr(detect, "out_dir", lambda m: tmp_path)
    det = types.SimpleNamespace(fast=fast, device=device, detect_batch=boxes, default_batch=lambda: 8)
    got = detect.run("m", det=det).read_bytes()
    assert readers == {on} and batches[:2] == [list(range(8)), list(range(8, 16))]
    batches.clear()
    assert detect.run("m", det=det, prefetch=not on).read_bytes() == got and readers == {True, False}


def test_the_detectors_settings_do_not_bring_torch_along():
    """They go from the worker to the batch's main process, which would load torch to read them."""
    torch = pytest.importorskip("torch")
    pytest.importorskip("ultralytics")
    if not detect.DEFAULT_WEIGHTS.exists():
        pytest.skip("no weights here")
    det = detect.YoloRobotDetector(device="cpu")
    asked = {str(a) for op, a, _ in pickletools.genops(pickle.dumps(det.settings, protocol=4)) if op.name in ("GLOBAL", "SHORT_BINUNICODE")}
    assert det.settings["torch"] == str(torch.__version__) and type(det.settings["torch"]) is str
    assert not any(a.startswith("torch.") or a == "TorchVersion" for a in asked)
