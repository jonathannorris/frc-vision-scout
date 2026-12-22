"""The two side views of the Houston and California layout "cmp2026" (experiment 97). No video is read.
Run: python -m pytest tests (or the repository's no-pytest runner)."""
import numpy as np

from frc_vision_scout import layout as L, views as V

CMP = L.COMPOSITES["cmp2026"]


def _noise():
    return np.random.default_rng(97).integers(0, 255, (1080, 1920, 3), np.uint8)


# ---------------------------------------------------------------------------- the picture of the side views
def test_side_views_are_not_covered_by_the_pasted_bar():
    f = _noise()
    plain, side = L.normalise(f, CMP), L.normalise(f, CMP, side_views=True)
    assert np.array_equal(side[704:], f[704:])            # as broadcast
    assert np.array_equal(side[:704], plain[:704])        # the field window and the rest: the same
    assert not np.array_equal(plain[704:], f[704:])       # the fault: ten bar pieces lie on the views


def test_other_layouts_do_not_change():
    f = _noise()
    assert L.normalise(f, L.STANDARD, side_views=True) is f
    specs = [L.COMPOSITES["cmp2026_full"], L.COMPOSITES["large_full_top"]]
    specs += [L.Spec(field_y0=y, bar=b, bar_swap=s, end_views=y == 0) for y in (0, 250) for b in L.BAR_STYLES for s in (False, True)]
    for s in specs:
        assert np.array_equal(L.normalise(f, s), L.normalise(f, s, side_views=True)), s


def _with_banner(box, n=12):
    """Noisy frames with stone between the views and a dark text box drawn over them."""
    x0, y0, x1, y1 = box
    out = []
    for k in range(n):
        f = np.random.default_rng(k).integers(60, 255, (1080, 1920, 3), np.uint8)
        f[y0:y1, x0:x1] = 18
        f[y0 + 12:y1 - 12, x0 + 40:x0 + 200] = 240      # text
        out.append(f)
    return out


def test_banner_is_measured_in_each_match():
    for box in ((510, 982, 1410, 1057), (623, 1012, 1297, 1064), (398, 1012, 1521, 1064)):   # Houston, Central Valley, Pinnacles
        got = L.side_views_banner(_with_banner(box))
        assert np.abs(np.subtract(got, box)).max() <= 5, (box, got)
        c = L.SIDE_VIEW_BANNER                          # used when nothing is found: covers every known one
        assert c[0] <= box[0] and c[1] <= box[1] and c[2] >= box[2] and c[3] >= box[3]
    assert L.side_views_banner([_noise()] * 8) is None and L.side_views_banner([]) is None
    assert V.layout_views(CMP)["masks"] == [L.SIDE_VIEW_BANNER]      # and no mask for bar pieces that are not there any more
