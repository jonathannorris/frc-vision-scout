"""dashboard/sitemap.py: what goes into sitemap.xml for a given index.json."""
import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("dashboard_sitemap", Path(__file__).resolve().parents[1] / "dashboard" / "sitemap.py")
sm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sm)

INDEX = {"events": {"2026onwat": {}, "2026arc": {}}, "teams": {"1114": [], "610": []},
         "matches": [{"id": "2026onwat_qm10"}, {"id": "2026onwat_qm2"}, {"id": "2026arc_f1m1"}]}


def locs(index):
    root = ET.fromstring(sm.sitemap(index).encode())
    ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    assert root.tag == ns + "urlset"
    return [u.find(ns + "loc").text for u in root]


def test_every_page_once_in_a_fixed_order():
    want = ["/", "/events", "/teams", "/compare", "/data", "/queue", "/event/2026arc", "/event/2026onwat", "/team/610", "/team/1114",
            "/match/2026arc_f1m1", "/match/2026onwat_qm2", "/match/2026onwat_qm10"]
    assert locs(INDEX) == ["https://frcscout.app" + p for p in want]
    turned = {"events": dict(reversed(INDEX["events"].items())), "teams": dict(reversed(INDEX["teams"].items())), "matches": INDEX["matches"][::-1]}
    assert sm.sitemap(turned) == sm.sitemap(INDEX)


def test_a_match_that_is_taken_out_leaves_the_list():
    assert not any("qm10" in u for u in locs({**INDEX, "matches": INDEX["matches"][1:]}))


def test_more_than_one_file_may_hold_stops():
    with pytest.raises(SystemExit):
        sm.sitemap({**INDEX, "matches": [{"id": f"2026onwat_qm{i}"} for i in range(50_000)]})
