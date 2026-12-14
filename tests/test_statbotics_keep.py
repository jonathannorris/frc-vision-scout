"""A failed Statbotics fetch must not replace a good file (statbotics._keeps_good_copy)."""
import json

from frc_vision_scout import statbotics as SB


def test_failed_fetch_keeps_a_good_file(tmp_path):
    p = tmp_path / "2026onosh.json"
    p.write_text(json.dumps({"ok": True, "teams": {"610": {}}}))
    assert SB._keeps_good_copy(p, failed=True)
    assert not SB._keeps_good_copy(p, failed=False)


def test_failed_fetch_may_replace_a_bad_or_missing_file(tmp_path):
    p = tmp_path / "2026onosh.json"
    assert not SB._keeps_good_copy(p, failed=True)
    p.write_text(json.dumps({"ok": False, "teams": {}}))
    assert not SB._keeps_good_copy(p, failed=True)
    p.write_text("")
    assert not SB._keeps_good_copy(p, failed=True)
