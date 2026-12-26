"""experiments/pc_rematch/colour_check.py: teams seen much less in one alliance colour."""
import importlib.util
from pathlib import Path

p = Path(__file__).parents[1] / "experiments/pc_rematch/colour_check.py"
CC = importlib.util.module_from_spec(s := importlib.util.spec_from_file_location("colour_check", p))
s.loader.exec_module(CC)


def write(out, match, rows):
    d = out / f"2026x_{match}"
    d.mkdir(parents=True)
    d.joinpath("tracks.csv").write_text("team,alliance,status\n" + "".join(f"{t}.0,{a},{'detected' if i < n else 'coasted'}\n" for t, a, n in rows for i in range(10)) + "9.0,red,absent\n")


def test_a_team_seen_less_in_one_colour(tmp_path):
    for i in range(3):
        write(tmp_path, f"qm{i}", [(67, "red", 9), (1, "red", 9), (2, "red", 9), (3, "blue", 8)])
        write(tmp_path, f"qm{i + 10}", [(67, "blue", 4), (1, "blue", 8), (2, "blue", 8), (3, "red", 9)])
    S = CC.shares(tmp_path, "2026x")
    got = CC.uneven(S)
    assert [x[0] for x in got] == [67] and got[0][5] and [m for _, m, _ in got[0][6]] == ["qm10", "qm11", "qm12"]     # the others: the event's usual difference
    assert 9 not in S                                                                       # absent rows are no robot time
