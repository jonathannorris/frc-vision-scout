"""partner_reads.runs: a partner's number read again and again on another partner's track."""
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "experiments" / "vast_rematch"))
import partner_reads as R  # noqa: E402

START = 100


def _match(d: Path, reads, counts_as=True) -> Path:
    """reads: (second, track's name, number read, margin); every track has its own fixed box."""
    slots = {"1": "R1", "2": "R2", "3": "R3", "4": "B1"}
    box = {t: [100 * i, 50, 100 * i + 60, 90] for i, t in enumerate(slots)}
    (d / "auto_reads.json").write_text(json.dumps({"teams": {"red": [1, 2, 3], "blue": [4, 5, 6]}, "settings": {"read_margin": 10.0}}))
    (d / "overlay_summary.json").write_text(json.dumps({"events": {"match_start": START}}))
    head = ["frame", "x0", "y0", "x1", "y1", "pred", "margin"] + ["counts_as"] * counts_as
    with (d / "auto_read_scores.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows([START + 30 * s, *box[t], n, g] + [""] * counts_as for s, t, n, g in reads)
    with (d / "tracks.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["frame", "slot", "team", "x0", "y0", "x1", "y1", "status"])
        w.writerows([START + 30 * s, slots[t], t, *b, "detected"] for s in sorted({r[0] for r in reads}) for t, b in box.items())
    return d


def test_swapped_names_are_one_run(tmp_path):
    found = R.runs(_match(tmp_path, [(s, "1", "2", 30) for s in range(1, 11)] + [(40, "1", "1", 30)]))
    assert found == [{"slot": "R1", "name": "1", "read": "2", "n": 10, "from": 1.0, "to": 10.0, "own": 0, "partner": 0, "alone": 10}]


def test_right_names_unclear_reads_and_the_other_alliance_give_nothing(tmp_path):
    reads = [(s, "1", "1", 30) for s in range(10)] + [(s, "2", "3", 4) for s in range(10)] + [(s, "3", "4", 30) for s in range(10)]
    assert R.runs(_match(tmp_path, reads, counts_as=False)) == []


def test_a_long_gap_ends_a_run_and_own_reads_are_counted(tmp_path):
    found = R.runs(_match(tmp_path, [(1, "1", "2", 30), (2, "1", "1", 30), (3, "1", "2", 30), (60, "1", "2", 30)]))
    assert [(x["n"], x["own"]) for x in found] == [(2, 1), (1, 0)]


def test_the_partner_is_read_on_its_own_track(tmp_path):
    reads = [(s, "1", "2", 30) for s in range(10)] + [(s, "2", "2", 30) for s in range(4, 14)]
    assert [(x["n"], x["partner"], x["alone"]) for x in R.runs(_match(tmp_path, reads))] == [(10, 6, 4)]


def test_no_files(tmp_path):
    assert R.runs(tmp_path) is None
