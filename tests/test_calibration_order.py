"""batch.nearest: which calibrated match a camera fit is taken from first."""
import itertools

from frc_vision_scout import batch


def test_a_run_over_part_of_an_event_still_asks_the_nearest_match_first():
    roots = ["2026aa_qm2", "2026aa_qm30", "2026aa_qm9", "2026aa_sf1m1"]
    order = {"2026aa_qm10": 0, "2026aa_qm11": 1}      # the run; none of the fits is in it
    for r in itertools.permutations(roots):           # whatever order the disk gives them in
        assert batch.nearest("2026aa_qm10", list(r), order)[0] == "2026aa_qm9"
        assert batch.nearest("2026aa_qm10", list(r), order) == batch.nearest("2026aa_qm10", roots, order)


def test_a_run_over_the_whole_event_is_as_before():
    order = {f"2026aa_qm{i}": i for i in range(1, 9)}
    assert batch.nearest("2026aa_qm5", ["2026aa_qm1", "2026aa_qm8", "2026aa_qm3", "2026aa_qm7"], order) == ["2026aa_qm3", "2026aa_qm7", "2026aa_qm8", "2026aa_qm1"]
