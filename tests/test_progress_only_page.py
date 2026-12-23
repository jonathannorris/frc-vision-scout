"""season_page: "downloads": false gives a page about progress only; without it the page is the one the downloading program reads."""
from datetime import datetime

from frc_vision_scout import season_page as SP

EV = [{"key": "2026onwat", "total": 78, "done": 78, "set_aside": [], "finished": True, "now": False, "cameras": False},
      {"key": "2026onbar", "total": 77, "done": 3, "set_aside": ["2026onbar_qm9"], "finished": False, "now": True, "cameras": False}]
AT = datetime(2026, 12, 23, 9, 5)


def test_progress_only():
    t = SP.render(EV, {"downloads": False, "title": "Final run", "names": {"2026onwat": "Waterloo"}}, [], [], at=AT)
    assert t.startswith("# Final run\n") and "**81 of 155 matches done.**" in t and "| Waterloo | `2026onwat` | 78 of 78 |" in t
    assert "qualification 9 could not be processed" in t and "ownload" not in t


def test_the_download_page_keeps_its_first_sections():
    d = {"key": "2026ncash", "name": "UNC Asheville", "matches": 75, "with_video": 75}
    t = SP.render(EV, {}, [d], [], at=AT)
    assert t.startswith("# Match video queue\n") and t.index("## Download now") < t.index(SP.line(d)) < t.index("## Later") < t.index("## Progress")
    assert t.endswith(SP.END) and "matches done.**" not in t
