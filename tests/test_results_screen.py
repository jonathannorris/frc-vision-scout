"""The results screen after a match (results_screen.py): drawn with the reader's own digits, no video."""
import json

import cv2
import numpy as np
import pytest

from frc_vision_scout import results_screen as RS

BLUE, RED = (180, 95, 0), (20, 13, 231)
ROWS = list(RS.ROWS.values())


def _glyph(kind, c, height):
    X, y = RS._kind(kind)
    v = X[list(y).index(c)]
    h = max(3, round(float(v[-2]) * height))
    return cv2.resize(v[:-3].reshape(RS_H, RS_W), (max(2, round(float(v[-3]) * h)), h), interpolation=cv2.INTER_AREA), round(float(v[-1]) * height - h / 2)


from frc_vision_scout.overlay import GLYPH_H as RS_H, GLYPH_W as RS_W  # noqa: E402


def _write(img, kind, text, x, y0, y1, dark, gap=4):
    """text from x on into the rows y0..y1; returns where it ends"""
    for c in text:
        g, top = _glyph(kind, c, y1 - y0)
        a = img[y0 + top:y0 + top + g.shape[0], x:x + g.shape[1]]
        a[:] = (a * (1 - g[..., None]) + (15 if dark else 255) * g[..., None]).astype(np.uint8)
        x += g.shape[1] + gap
    return x


def _letters(img, n, x):
    """n letters that are no digits, close together"""
    for _ in range(n):
        cv2.putText(img, "K", (x, 52), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
        x += 22
    return x


def head(img, *parts, x=700):
    """the line that names the match: words of so many letters (int) and numbers (text), 14 px apart"""
    for p in parts:
        x = (_letters(img, p, x) if isinstance(p, int) else _write(img, "head", p, x, *RS.HEAD[:2], dark=False)) + 14
    return img


def screen(left, right, swap=False, line=(8, "20", 2, "50")):
    """a results screen. left, right: (score, auto fuel, auto tower, teleop fuel, teleop tower, penalty)"""
    f = np.zeros((1080, 1920, 3), np.uint8)
    f[:74] = 25
    f[74:314, 600:960], f[74:314, 960:1320] = (BLUE, RED) if swap else (RED, BLUE)
    f[314:694, 600:1320] = 217
    for y0, y1 in ((369, 476), (531, 638)):
        f[y0:y1, 600:1320] = 253
    for (x0, _), cell, v in zip(RS.SIDES, RS.CELL.values(), (left, right)):
        _write(f, "score", str(v[0]), x0 + 90, *RS.SCORE, dark=False)
        for (y0, y1), n in zip(ROWS, v[1:]):
            _write(f, "cell", str(n), cell[0] + 25, y0, y1, dark=True)
    return head(f, *line)


L, R = (306, 51, 0, 255, 0, 0), (172, 19, 0, 138, 0, 15)


def test_read_with_either_alliance_on_the_left():
    r = RS.read(screen(L, R), "2026onxyz_qm20")
    assert r["named"] and r["red"] == dict(auto_fuel=51, auto_tower=0, teleop_fuel=255, teleop_tower=0, penalty=0, score=306) and r["blue"]["teleop_fuel"] == 138
    assert RS.read(screen(L, R, swap=True), "2026onxyz_qm20")["blue"]["score"] == 306


def test_numbers_that_do_not_add_up_are_not_taken():
    assert RS.read(screen((316, 51, 0, 255, 0, 0), R), "2026onxyz_qm20") is None


def test_another_picture_or_a_half_faded_screen_is_none():
    f = screen(L, R)
    assert RS.sides(np.zeros_like(f)) is None and RS.sides((f * 0.7).astype(np.uint8)) is None and RS.sides(f[:720, :1280]) is None


def test_the_screen_of_another_match_does_not_count():
    r = RS.read(screen(L, R), "2026onxyz_qm21")
    assert r and not r["named"]
    assert RS.agrees(r, {"red": (51, 300), "blue": (19, 150)}) == "the results screen does not name this match"


@pytest.mark.parametrize("line, match, right", [
    ((8, "20", 2, "50"), "2026onxyz_qm20", True), ((8, "20", 2, "50"), "2026onxyz_qm2", False), ((8, "11", 2, "50"), "2026onxyz_qm1", False),
    ((8, "112", 2, "125"), "2026onxyz_qm112", True), ((8, "112", 2, "125"), "2026onxyz_qm12", False), ((8, "1", 2, "125"), "2026onxyz_qm1", True),
    ((8, "20", 2, "50"), "2026onxyz_sf20m1", False),
    ((5, 7, 1, 5, "1", 1, 5, "2"), "2026onxyz_sf2m1", True), ((5, 7, 1, 5, "1", 1, 5, "2"), "2026onxyz_sf1m1", False), ((5, 7, 1, 5, "5", 1, 5, "13"), "2026onxyz_sf3m1", False),
    ((5, "1"), "2026onxyz_f1m1", True), ((5, "2"), "2026onxyz_f1m1", False), ((8, 5, "1"), "2026onxyz_f1m1", True), ((8, 5, 10), "2026onxyz_f1m3", True), ((5, 9), "2026onxyz_f1m3", True), ((5, 9), "2026onxyz_f1m2", False)])
def test_names(line, match, right):
    y0, y1, x0, x1 = RS.HEAD
    assert RS.names(head(np.full((1080, 1920, 3), 25, np.uint8), *line)[y0:y1, x0:x1], match) is right


def test_the_turkish_screen():
    """2026tuhc and 2026tuis5: "UZAKTAN KONTROL" is wider than "TELEOP", and a slash stands for "of"."""
    f = np.zeros((1080, 1920, 3), np.uint8)
    f[:] = screen(L, R, line=())
    cv2.rectangle(f, (773, 496), (1148, 520), (40, 40, 40), -1)

    def line(number, total):
        g = f.copy()
        x = _write(g, "head", number, _letters(g, 8, 700) + 14, *RS.HEAD[:2], dark=False) + 12
        cv2.line(g, (x, 60), (x + 8, 24), (255, 255, 255), 3)
        _write(g, "head", total, x + 8 + 14, *RS.HEAD[:2], dark=False)
        return g

    assert RS.sides(f) == ("red", "blue")
    for n, total in (("1", "60"), ("11", "51"), ("20", "124")):
        r = RS.read(line(n, total), f"2026tuhc_qm{n}")
        assert r["named"] and r["red"]["score"] == L[0]
        assert not RS.read(line(n, total), "2026tuhc_qm7")["named"]
    assert not RS.read(line("52", "51"), "2026tuhc_qm52")["named"]


def test_a_card_takes_the_score_and_not_the_fuel():
    r = RS.read(screen((217, 57, 0, 140, 0, 20), (0, 84, 0, 271, 0, 0)), "2026onxyz_qm20")
    assert r["blue"]["score"] == 0 and r["blue"]["auto_fuel"] + r["blue"]["teleop_fuel"] == 355 and r["red"]["score"] == 217
    assert RS.agrees(r, {"red": (57, 192), "blue": (84, 351)}) == "" and RS.agrees(r, {"red": (57, 192), "blue": (70, 351)})
    assert RS.read(screen((0, 57, 0, 140, 0, 20), (0, 84, 0, 271, 0, 0)), "2026onxyz_qm20") is None          # not both
    assert RS.read(screen((218, 57, 0, 140, 0, 20), (0, 84, 0, 271, 0, 0)), "2026onxyz_qm20") is None        # the other one has to add up


def test_agrees_with_the_bar():
    r = RS.read(screen(L, R), "2026onxyz_qm20")
    assert RS.agrees(r, {"red": (51, 290), "blue": (19, 157)}) == ""
    assert "auto fuel" in RS.agrees(r, {"red": (80, 290), "blue": (19, 157)})
    assert "307 on the score bar" in RS.agrees(r, {"red": (51, 307), "blue": (19, 157)})
    assert RS.agrees({"why": "x"}, {}) == "x" and RS.agrees(None, {})


def test_find_wants_the_same_twice():
    a, b, none = screen(L, R), screen((307, 52, 0, 255, 0, 0), R), np.zeros((1080, 1920, 3), np.uint8)
    assert RS.find([(1, none), (2, a), (3, b), (4, b)], "2026onxyz_qm20")["frame"] == 4
    assert "could not be read" in RS.find([(1, a)], "2026onxyz_qm20")["why"] and "no results screen" in RS.find([(1, none)], "x")["why"]


def test_find_passes_the_screen_of_another_match():
    other, own = screen((307, 52, 0, 255, 0, 0), R, line=(8, "19", 2, "50")), screen(L, R)
    r = RS.find([(1, other), (2, other), (3, own), (4, own)], "2026onxyz_qm20")
    assert r["frame"] == 4 and r["named"]
    r = RS.find([(1, other), (2, other)], "2026onxyz_qm20")          # nothing better: as before, and agrees() refuses it
    assert r["frame"] == 2 and not r["named"]


def test_the_tail_goes_after_the_end_where_the_attempts_would_have_counted():
    F, end = 30, 1000
    inc, due = np.zeros(1300, int), np.zeros(1300)
    inc[900], due[1010:1040] = 80, 1.0
    out, n, why = RS.tail(100, inc, due, end, end, F, 6)
    assert (n, why) == (20, "") and out[1010:1040].sum() == 20 and (out[:end] == inc[:end]).all() and inc.sum() == 80
    assert RS.tail(80, inc, due, end, end, F)[1] == 0
    assert RS.tail(200, inc, due, end, end, F)[1:] == (0, "120 fuel more on the results screen than on the score bar: more than can be on its way at the buzzer")
    due[700:740] = 1.0                                         # the bar was lost before the end: the attempts from there on as well
    out, n, _ = RS.tail(200, inc, due, 700, end, F, 6)
    assert n == 120 and out[700:740].sum() > 0 and out[1010:1040].sum() > 0


def test_from_when_the_bar_was_lost():
    F, end = 30, 300
    clock, fuel = np.repeat(np.arange(10.0, -1, -1), 30)[:330], np.arange(330.0)
    assert RS.bar_lost(clock, fuel, end, F) == end
    held = np.where(np.arange(330) < 90, clock, clock[90])
    assert RS.bar_lost(held, fuel, end, F) == 90 + F            # its last second still counted
    fuel[200:] = np.nan
    assert RS.bar_lost(clock, fuel, end, F) == 200


def test_off_by_the_switch(tmp_path, monkeypatch):
    (tmp_path / RS.FILE).write_text(json.dumps({"named": True}))
    assert RS.load(tmp_path)
    monkeypatch.setenv("FRC_RESULTS_SCREEN", "0")
    assert RS.load(tmp_path) is None


def test_a_counter_that_falls_back_for_good_is_lost():
    F, end = 30, 900
    fuel = np.r_[np.linspace(0, 68, 400).round(), np.zeros(560)]
    assert RS.fell_back(fuel, end, F) == 400 and RS.bar_lost(np.full(960, np.nan), fuel, end, F) == 400
    assert RS.fell_back(np.r_[fuel[:400], np.zeros(20), np.full(540, 68.0)], end, F) is None       # a misread that comes back
    assert RS.fell_back(np.r_[fuel[:400], np.full(560, 65.0)], end, F) is None                      # a correction
    assert RS.fell_back(np.full(960, np.nan), end, F) is None


def test_without_a_final_count_no_robot_has_one():
    from frc_vision_scout.dashboard_export import without_fuel

    row = lambda al, period, **k: dict(slot="R1", alliance=al, period=period, fuel_est=9, share=0.2, confidence="A", seconds_shooting=3, **k)      # noqa: E731
    T = {"robot_fuel": [row("red", "auto"), row("red", "total"), row("blue", "total")], "alliance_fuel": [dict(alliance="red", period="total", counter_balls=68, robots_est=60)],
         "scouting_summary": [dict(slot="R1", alliance="red", auto_fuel_est=5, total_fuel_est=9, distance_m=50, confidence="A")], "robot_launches": [dict(alliance="red", shots=70)]}
    t = without_fuel(T, {"red": dict(frame=900, had=68, auto_ok=True)})
    assert [r["fuel_est"] for r in t["robot_fuel"]] == [9, None, 9] and t["robot_fuel"][1]["seconds_shooting"] == 3 and t["robot_fuel"][1]["share"] is None
    assert t["alliance_fuel"][0]["counter_balls"] is None and t["robot_launches"] == T["robot_launches"]
    s = t["scouting_summary"][0]
    assert (s["auto_fuel_est"], s["total_fuel_est"], s["distance_m"], s["fuel_not_known"]) == (5, None, 50, True)
    early = without_fuel(T, {"red": dict(frame=300, had=8, auto_ok=False)})
    assert early["robot_fuel"][0]["fuel_est"] is None and early["scouting_summary"][0]["auto_fuel_est"] is None
