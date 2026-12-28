"""The flag "conflicting_reads" of the name check: one other team, read for a while with no read of the own number in
between; not a count of stray reads (track_identity.longest_conflict and automatic_fill_and_flags)."""
import pandas as pd
import pytest

from frc_vision_scout import track_identity as ti

FPS = 30.0
TIMES = {f: f / FPS for f in range(0, 3000)}


def v(*pairs):
    return [{"frame": f, "team": t} for f, t in pairs]


def test_no_read_of_another_team():
    assert ti.longest_conflict(v((10, 1), (20, 1)), 1, TIMES) is None
    assert ti.longest_conflict([], 1, TIMES) is None


def test_the_longest_stretch_of_one_other_team():
    c = ti.longest_conflict(v((10, 1), (100, 2), (110, 2), (120, 1), (200, 2), (210, 2), (240, 2), (250, 1)), 1, TIMES)
    assert c == {"team": 2, "frames": [200, 240], "reads": 3, "seconds": 1.33}


def test_an_own_read_ends_the_stretch_even_in_the_same_frame():
    c = ti.longest_conflict(v((100, 2), (110, 2), (110, 1), (120, 2)), 1, TIMES)
    assert c["seconds"] == 0 and c["reads"] == 1


def test_two_other_teams_are_two_stretches():
    c = ti.longest_conflict(v((100, 2), (115, 3), (130, 2)), 1, TIMES)
    assert c["seconds"] == 0


def flags(monkeypatch, bad_frames, own=range(300, 2700, 10)):
    """An alliance whose three robots are well read; the reads of team 2 at bad_frames lie on the robot named 1."""
    teams = {"red": [1, 2, 3], "blue": [4, 5, 6]}
    monkeypatch.setattr(ti, "load_summary", lambda m: {"teams": teams})
    rows, reads = [], []
    for i, s in enumerate(ti.SLOTS):
        x, team = 100 + 250 * i, i + 1
        for f in sorted({*own, *bad_frames}):
            rows.append(dict(frame=f, t=f / FPS, slot=s, u_px=x, v_px=300, x0=x - 40, y0=250, x1=x + 40, y1=350,
                             status="detected"))
        reads += [dict(frame=f, u=x, v=300, team=team, margin=9.0) for f in own if s != "R1" or f not in bad_frames]
    reads += [dict(frame=f, u=100, v=300, team=2, margin=9.0) for f in bad_frames]
    out = {s: dict(team=i + 1, alliance="red" if s[0] == "R" else "blue", method="auto_read", read_frames=[1])
           for i, s in enumerate(ti.SLOTS)}
    return ti.automatic_fill_and_flags("m", pd.DataFrame(rows), out, {"reads": reads, "settings": {}})


def test_many_stray_reads_do_not_flag(monkeypatch):
    s = flags(monkeypatch, [400, 700, 1000, 1300, 1600, 1900])
    assert s["slots"]["R1"]["auto_reads_conflicting"] == 6
    assert s["alliances"]["red"]["reasons"] == [] and not s["needs_check"]


@pytest.mark.parametrize("frames, flagged", [([1000, 1010], False), ([1000, 1010, 1020], True)])
def test_a_wrong_name_for_a_while_flags_in_a_match_with_many_reads(monkeypatch, frames, flagged):
    s = flags(monkeypatch, frames)
    a = s["alliances"]["red"]
    assert a["needs_check"] is flagged and not s["alliances"]["blue"]["needs_check"]
    assert a["reasons"] == (["conflicting_reads: R1 read as 2 3 times over 0.7 s"] if flagged else [])
    if flagged:
        assert s["slots"]["R1"]["auto_conflict_longest"] == {"team": 2, "frames": [1000, 1020], "reads": 3, "seconds": 0.67}
