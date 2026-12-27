"""FRC_SHOTS_BLOB_CENTRE: the 2x2 openings of the launch finder move every blob 2 px right and down; the switch takes that off again, on every way
the blobs are found, and changes nothing else."""
import cv2
import numpy as np
import pytest

from frc_vision_scout import config as cfg
from frc_vision_scout import native
from frc_vision_scout import shots_detect as SD
from frc_vision_scout import shots_fastfit as FAST

M = "2026zzz_qm1"
R = 5


def _centres(i):
    """Where the fuel of frame i really is."""
    return [(100 + 140 * k + 9 * i, 440 - 8 * i + 9 * k) for k in range(8)]


def _video(n=40):
    out = []
    for i in range(n):
        fr = np.full((1080, 1920, 3), 90, np.uint8)
        fr[500:530, 1500:1600] = (0, 220, 230)             # lies still: background
        for c in _centres(i):
            cv2.circle(fr, c, R, (10, 200, 220), -1)
        out.append((i, fr))
    return out


@pytest.fixture
def match(tmp_path, monkeypatch):
    for k, d in (("OUT_DIR", "out"), ("WORK_DIR", "work"), ("VIDEO_DIR", "videos")):
        monkeypatch.setattr(cfg, k, tmp_path / d)
    monkeypatch.delenv("FRC_NAS_DIR", raising=False)
    monkeypatch.setenv("FRC_SHOTS_AREA_MAX", "0")
    for c in (cfg._FPS_CACHE, cfg._STEP_CACHE):
        c.clear()
    (tmp_path / "videos").mkdir()
    (tmp_path / "videos" / f"{M}.mp4").write_bytes(b"video")
    (tmp_path / "out" / M).mkdir(parents=True)
    (tmp_path / "out" / M / "match.json").write_text('{"video_frame_step": 1}')
    vid = _video()
    monkeypatch.setattr(SD, "iter_frames", lambda m, start=0, stop=None, step=1: ((i, f) for i, f in vid if i >= start and (stop is None or i < stop)))
    monkeypatch.setattr(FAST, "MASK_THREADS", 2)
    return tmp_path


def _found(monkeypatch, centre, fast="0"):
    monkeypatch.setenv(SD.CENTRE_ENV, centre)
    monkeypatch.setenv("FRC_SHOTS_FAST", fast)
    return list(SD.detect_blobs(M, 8, 30))


def _off(found):
    """Distance of every blob from the fuel nearest to it, both axes."""
    d = []
    for f, bl in found:
        c = np.array(_centres(f), float)
        for u, v, *_ in bl:
            e = np.array([u, v]) - c
            d.append(e[np.argmin(np.hypot(*e.T))])
    return np.array(d)


@pytest.mark.parametrize("fast", ["0", "prefetch,pipe,mpool,cc"])
def test_two_px_and_none(match, monkeypatch, fast):
    today, right = _found(monkeypatch, "0", fast), _found(monkeypatch, "1", fast)
    a, b = _off(today), _off(right)
    assert len(a) == len(b) > 100
    assert np.allclose(a, 2, atol=0.2) and np.allclose(b, 0, atol=0.2)
    assert [(f, [x[2:] for x in bl]) for f, bl in today] == [(f, [x[2:] for x in bl]) for f, bl in right]      # count, order, area, width, height


def test_as_found_unless_asked(match, monkeypatch):
    monkeypatch.delenv(SD.CENTRE_ENV, raising=False)
    monkeypatch.setenv("FRC_SHOTS_FAST", "0")
    unset = list(SD.detect_blobs(M, 8, 30))
    assert unset == _found(monkeypatch, "0") == list(SD._found_blobs(M, 8, 30))
    with pytest.raises(ValueError, match=SD.CENTRE_ENV):
        _found(monkeypatch, "perhaps")


def test_the_same_as_an_opening_that_does_not_move():
    """Taking 2 px off gives what openings with the dilation turned round (anchor 0, 0) find, away from the picture's edge."""
    k2, k3, r = np.ones((2, 2), np.uint8), np.ones((3, 3), np.uint8), np.random.RandomState(3)
    m = np.zeros((540, 1920), np.uint8)
    m[20:520, 20:1900] = (cv2.GaussianBlur(r.rand(500, 1880).astype(np.float32), (0, 0), 2.0) > 0.53) * 255
    still = lambda x: cv2.dilate(cv2.erode(x, k2), k2, anchor=(0, 0))      # noqa: E731
    found = SD.frame_blobs(cv2.morphologyEx(m, cv2.MORPH_OPEN, k2), np.zeros_like(m), k3, k2)
    _, _, st, cen = cv2.connectedComponentsWithStats(still(still(m)), connectivity=8)
    want = SD.components_list(st, cen)
    assert len(found) == len(want) > 200
    assert np.allclose([(u - SD._opened_px, v - SD._opened_px, *x) for u, v, *x in found], want, atol=1e-9)


def test_kept_as_found_and_good_for_both(match, monkeypatch):
    """Sightings kept with either setting serve the other one, without the video."""
    today, right, search = _found(monkeypatch, "0"), _found(monkeypatch, "1"), SD._detect_blobs
    monkeypatch.setenv("FRC_KEEP_SIGHTINGS", "1")
    p = match / "work" / M / "shots" / SD.KEPT_FILE
    for first in ("0", "1"):
        p.unlink(missing_ok=True)
        monkeypatch.setattr(SD, "_detect_blobs", search)
        _found(monkeypatch, first)
        assert p.exists() and list(SD.load_kept(M, 8, 30)) == today
        monkeypatch.setattr(SD, "_detect_blobs", None)               # from here on only the kept file
        assert _found(monkeypatch, "0") == today and _found(monkeypatch, "1") == right


def test_card_code_moves_the_same(match, monkeypatch):
    torch = pytest.importorskip("torch")
    from frc_vision_scout import shots_gpu as SG

    m = np.zeros((60, 80), np.uint8)
    cv2.circle(m, (30, 25), R, 255, -1)
    mo = SG._Morph(torch)
    x = mo.open2(mo.open2(torch.from_numpy((m > 0).astype(np.uint8))[None]))[0].numpy()
    y, u = np.nonzero(x > 0.5)
    assert (u.mean(), y.mean()) == (30 + SD._opened_px, 25 + SD._opened_px)


@pytest.mark.skipif(not native.LIB.exists(), reason="native_src/build.sh has not been run")
def test_blood_and_python_link_the_same(match, monkeypatch):
    """The linker looks at differences only: the same chains, moved; Blood's kernel and Python agree on them with either setting."""
    chains = {}
    for centre in ("0", "1"):
        fb = _found(monkeypatch, centre)
        lk, py = SD.Linker(), []
        for f, b in fb:
            py += lk.step(f, b)
        py += lk.flush()
        bl = native.link_blobs([f for f, _ in fb], [b for _, b in fb])
        assert len(py) == len(bl) >= 8
        for a, b in zip(py, bl):
            assert all(list(a[k]) == list(b[k]) for k in "fuva")
        chains[centre] = py
    for a, b in zip(chains["0"], chains["1"]):
        assert a["f"] == b["f"] and a["a"] == b["a"]
        assert np.allclose(np.array(a["u"]) - SD._opened_px, b["u"]) and np.allclose(np.array(a["v"]) - SD._opened_px, b["v"])
