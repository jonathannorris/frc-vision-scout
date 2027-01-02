"""Chezy Champs' screen (2026cc): a bar of its own over the field picture, and a results screen of its own, read by seasons/y2026/chezy_bar.py."""
import cv2
import numpy as np

from frc_vision_scout import layout as L, overlay as O
from frc_vision_scout.seasons.y2026 import chezy_bar as C, results_screen as RS, view_balls as VB, view_launches as VL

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


CELLS = [f"{al}_team{k}" for al in ("red", "blue") for k in (1, 2, 3)]
WHITE, YELLOW, CARD_RED, BLUE_GROUND, GREY = (255, 255, 255), (20, 212, 245), (68, 50, 238), (252, 126, 31), (60, 60, 60)      # blue, green, red


def _cells(**colour):
    f = np.full((1080, 1920, 3), 60, np.uint8)
    for k in CELLS:
        x0, y0, x1, y1 = C.AT[k]
        f[y0:y1, x0:x1] = colour.get(k, WHITE)
    return f


def test_a_team_with_a_card_does_not_hide_the_bar(monkeypatch):
    """2026cc qm30: 841's number, the middle one of blue, stands on yellow all match."""
    monkeypatch.setattr(O, "bar_visible", lambda f: True)
    there = lambda f: C.Reader().quick(f)[0]      # noqa: E731
    assert there(_cells())
    assert all(there(_cells(**{k: c})) for k in CELLS for c in (YELLOW, CARD_RED))
    assert there(_cells(red_team1=YELLOW, red_team2=YELLOW, red_team3=YELLOW))      # a card of the playoffs is the whole alliance's


def test_a_card_s_colour_alone_makes_no_bar(monkeypatch):
    monkeypatch.setattr(O, "bar_visible", lambda f: True)
    there = lambda f: C.Reader().quick(f)[0]      # noqa: E731
    assert not there(np.full((1080, 1920, 3), 60, np.uint8))
    assert not any(there(_cells(blue_team2=YELLOW, **{k: c})) for k in CELLS if k != "blue_team2" for c in (GREY, BLUE_GROUND))      # beside it all the others have to be there
    assert not there(_cells(red_team2=GREY))
    monkeypatch.setattr(O, "bar_visible", lambda f: False)
    assert not there(_cells(blue_team2=YELLOW))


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


# ---------------------------------------------------------------------------- the results screen, drawn with the reader's own digits
def _write(img, kind, text, x, y0, y1, dark, gap=3):
    """text into the rows y0..y1 from x on; dark: on white, else white"""
    X, y = C.Reader().kinds[kind]
    for c in text:
        v = X[[str(k) for k in y].index(c)]
        h = max(3, round(float(v[-2]) * (y1 - y0)))
        g = cv2.resize(v[:-3].reshape(O.GLYPH_H, O.GLYPH_W), (max(2, round(float(v[-3]) * h)), h), interpolation=cv2.INTER_AREA)
        top = y0 + round(float(v[-1]) * (y1 - y0) - h / 2)
        a = img[top:top + h, x:x + g.shape[1]]
        a[:] = (a * (1 - g[..., None]) + (20 if dark else 255) * g[..., None]).clip(0, 255).astype(np.uint8)
        x += g.shape[1] + gap
    return x


def _screen(red, blue, letters=15, number="5", down=0, between=None):
    """red, blue: (score, auto fuel, auto tower, teleop fuel, teleop tower, foul)"""
    f = np.full((1080, 1920, 3), 120, np.uint8)
    f[240:420, 461:960], f[240:420, 960:1459] = (68, 67, 251), (252, 126, 31)
    f[420:800, 461:1459], f[800:862, 461:1459] = 254, 68
    for al, v in (("red", red), ("blue", blue)):
        x0, y0, _, y1 = C.HEADS[al]
        _write(f, "score", str(v[0]), x0 + 60, y0, y1, dark=False)
        for y, n in zip(C.ROW_Y, v[1:]):
            _write(f, "team", str(n), C.CELLS[al][0] + 12, y + down - C.HALF, y + down + C.HALF, dark=True)
    x = C.FOOT[2] + 6
    for _ in range(letters):
        f[822:842, x:x + 7] = 255
        x += 10
    for k, n in enumerate([number] if between is None else number):      # between: px from one digit's place to the next
        _write(f, "team", n, x + 10 + k * (between or 0), *C.FOOT[:2], dark=False)
    return f


RED, BLUE = (543, 95, 0, 448, 0, 0), (633, 105, 0, 468, 0, 60)


def test_scoring_attempts_are_counted_in_the_field_picture():
    """Its alliance views end 1 m above the hub: too little of a flight."""
    flat = L.spec_from({"field_y0": 105, "bar": "chezy", "end_views": False})      # a recording without the views
    for s in (SPEC, flat):
        area = VB.field_area(s)
        assert VL.one_camera(s) and area.rows == (105, 645) and VL.field_pane(s).bottom == 538
    assert not VL.one_camera(L.STANDARD) and VB.field_area(L.STANDARD).rows == L.camera_rows(L.STANDARD)


def test_the_results_screen_is_read_when_it_adds_up():
    for down in C.LOWER:
        r = C.read_screen(_screen(RED, BLUE, down=down), "2026cc_qm5")
        assert r["named"] and {al: [r[al][k] for k in ("score", *C.ROW_NAMES)] for al in ("red", "blue")} == {"red": list(RED), "blue": list(BLUE)}
    assert C.read_screen(_screen(RED, (634, *BLUE[1:])), "2026cc_qm5") is None      # does not add up
    assert C.read_screen(np.full((1080, 1920, 3), 60, np.uint8), "2026cc_qm5") is None
    dim = (_screen(RED, BLUE) * 0.7).astype(np.uint8)                                 # fading in
    assert C.sides(dim) is None and RS.sides(_screen(RED, BLUE)) is None


def test_the_foot_names_the_match():
    def named(f, *matches):
        return [m for m in matches if C.read_screen(f, m)]
    every = ("2026cc_qm5", "2026cc_qm15", "2026cc_qm6", "2026cc_f1m5", "2026cc_sf5m1")
    assert named(_screen(RED, BLUE), *every) == ["2026cc_qm5"] and named(_screen(RED, BLUE, number="15"), *every) == ["2026cc_qm15"]
    assert named(_screen(RED, BLUE, letters=5), *every) == ["2026cc_f1m5"]


def test_the_two_ones_of_qualification_11_are_one_number():
    """9 px lie between them, as wide as a space: 2026cc_qm11's screen was not taken."""
    f = _screen(RED, BLUE, number="11", between=13)
    y0, y1, x0, x1 = C.FOOT
    g = O.segment(O.text_mask(255 - f[y0:y1, x0:x1], "d"), min_mass=3.0)
    gap = [int(b[0] - a[1]) for a, b in zip(g, g[1:])]
    assert C.WORD_GAP <= gap[-1] < C.SPACE_SHARE * gap[-2], gap
    assert [m for m in ("2026cc_qm11", "2026cc_qm1", "2026cc_qm111", "2026cc_f1m1", "2026cc_sf1m1") if C.read_screen(f, m)] == ["2026cc_qm11"]


def test_the_screen_of_another_match_is_not_taken():
    """The search goes on for minutes: what comes after may be the next match."""
    frames = [(1000, _screen(RED, BLUE, number="6")), (1030, _screen(RED, BLUE, number="6"))]
    assert "red" not in RS.find(frames, "2026cc_qm5", sides=C.sides, read=C.read_screen)
    frames += [(2000, _screen(RED, BLUE)), (2030, _screen(RED, BLUE))]
    got = RS.find(frames, "2026cc_qm5", sides=C.sides, read=C.read_screen)
    assert got["red"]["teleop_fuel"] == 448 and got["blue"]["auto_fuel"] == 105 and got["named"]


# ---------------------------------------------------------------------------- the playoffs' screen
def _playoff(number, ending=5, round_="1", to_dash=7):
    """A semifinal's screen: the alliances' coloured boxes from row 459 on, and the line "Match 2 – Round 1 Upper". to_dash: px between the number and the dash."""
    f = _screen(RED, BLUE, letters=0, number="", down=18)
    f[459:707, 486:736], f[459:707, 1184:1434] = (68, 67, 251), (252, 126, 31)
    y0, y1, x, _ = C.FOOT_SF

    def word(x, n):
        for _ in range(n):
            f[822:842, x:x + 7] = 255
            x += 8
        return x - 1

    x = word(x + 18, 5) + 12
    for n in number:
        x = _write(f, "team", n, x, y0, y1, dark=False, gap=10 if number == "11" else 1)
    x += to_dash - (10 if number == "11" else 1)
    f[832:834, x:x + 15] = 255
    x = _write(f, "team", round_, word(x + 24, 5) + 10, y0, y1, dark=False, gap=10)
    word(x, ending)
    return f


SEMIS = [f"2026cc_sf{i}m1" for i in range(1, 14)]
OTHERS = [f"2026cc_qm{i}" for i in range(1, 71)] + [f"2026cc_f1m{i}" for i in (1, 2, 3)]


def test_a_semifinal_s_screen_names_its_own_match_only():
    """"Match 2" is sf2m1, never sf12m1, qualification 2 or the final."""
    for n in ("1", "2", "3", "5", "10", "11", "12", "13"):
        f = _playoff(n)
        assert C.sides(f) == ("red", "blue")
        assert [m for m in SEMIS + OTHERS if C.read_screen(f, m)] == [f"2026cc_sf{n}m1"], n


def test_the_round_of_a_semifinal_is_not_its_number():
    f = _playoff("8", round_="2")
    assert C.read_screen(f, "2026cc_sf8m1") and C.read_screen(f, "2026cc_sf2m1") is None


def test_no_other_screen_names_a_semifinal():
    for f in (_screen(RED, BLUE, number="2"), _screen(RED, BLUE, number="2", letters=5), _screen(RED, BLUE, number="12")):
        assert not any(C.read_screen(f, m) for m in SEMIS)
    no_dash = _playoff("2")
    no_dash[832:834, C.FOOT_SF[2]:C.FOOT_SF[3]] = no_dash[820, 1101]      # letters with a cut, and no dash
    assert not any(C.read_screen(no_dash, m) for m in SEMIS + OTHERS)


def test_a_playoff_screen_has_to_add_up_too():
    f = _playoff("2")
    f[280:360, 480:800] = (68, 67, 251)
    _write(f, "score", "544", 540, 280, 360, dark=False)
    assert C.read_screen(f, "2026cc_sf2m1") is None
