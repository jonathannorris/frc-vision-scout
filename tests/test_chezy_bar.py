"""Chezy Champs' screen (2026cc): a bar of its own over the field picture, read by seasons/y2026/chezy_bar.py."""
import numpy as np

from frc_vision_scout import layout as L, overlay as O
from frc_vision_scout.seasons.y2026 import chezy_bar as C

SPEC = L.COMPOSITES["chezy_split"]


def test_only_its_own_event_asks_for_it():
    assert L.event_layout("2026cc") == "chezy_split"
    assert all(L.event_layout(e) is None for e in ("2026onwel", "2026iri", "2026cacc", "2025cc"))


def test_the_spec_and_the_views():
    assert L.spec_from(SPEC.as_dict()) == SPEC and L.open_end_views(SPEC)
    f = np.random.default_rng(1).integers(0, 255, (1080, 1920, 3), np.uint8)
    out = L.normalise(f, SPEC)
    assert (out[150:540] == f[255:645]).all()                      # the field window, below what the bar covers
    for dst, src in L.more_boxes(SPEC):
        assert (out[dst[1]:dst[3], dst[0]:dst[2]] == f[src[1]:src[3], src[0]:src[2]]).all()




def test_without_the_wide_bar_it_says_nothing():
    r = C.Reader()
    there, ring, say = r.quick(np.full((1080, 1920, 3), 60, np.uint8))
    assert not there and ring == (0.0, 0.0) and say == {}


def test_the_templates_have_every_digit():
    r = C.Reader()
    assert {"timer", "score", "fuel", "team"} <= set(r.kinds)
    for X, y in r.kinds.values():
        assert len(X) == len(y) and set("0123456789") <= {str(c) for c in y}


def test_the_usual_reader_stays_for_every_other_bar(monkeypatch):
    monkeypatch.setattr(L, "match_spec", lambda m: L.STANDARD)
    assert type(O.reader("2026onwel_qm1")) is O.GlyphClassifier
    monkeypatch.setattr(L, "match_spec", lambda m: SPEC)
    assert type(O.reader("2026cc_qm1")) is C.Reader
