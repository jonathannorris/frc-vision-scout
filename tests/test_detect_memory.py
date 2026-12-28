"""What two finders beside each other need of the machine's memory: frames kept ahead of the network, and a main process without torch."""
import pickle
import pickletools
import time

import pytest

from frc_vision_scout import detect, one_pass


@pytest.mark.parametrize("setting,free,wait", [(None, 9.0, 40), (None, 2.0, 8), (None, None, 40), ("6", 9.0, 6), ("0", 9.0, 1)])
def test_frames_that_wait_for_the_fuel_search(monkeypatch, setting, free, wait):
    monkeypatch.delenv("FRC_FUEL_AHEAD", raising=False)
    if setting is not None:
        monkeypatch.setenv("FRC_FUEL_AHEAD", setting)
    monkeypatch.setattr(one_pass, "memory_free", lambda: free)
    assert one_pass.Fuel.ahead() == wait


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
