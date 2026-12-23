"""make_base.py: the photo stores of finished events become the library of earlier events that identity_library.Library reads."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "experiments" / "vast_rematch"))
import make_base as MB  # noqa: E402

from frc_vision_scout import identity_library as IL  # noqa: E402


def _store(root, ev, n, model="m1"):
    s = IL.Store(ev, model, root)
    for q in range(1, n + 1):
        P = pd.DataFrame({"team": [11] * 3 + [22], "source": "read", "slot0": ["R1"] * 3 + ["B2"], "frame": [1, 2, 3, 4]})
        s.write(f"{ev}_qm{q}", P, np.full((4, 5), q, np.float32), {})
    s.write(f"{ev}_qm{n + 1}", P.iloc[:0], np.zeros((0, 5), np.float32), {})      # a match without photos


def test_the_library_reads_it(tmp_path, monkeypatch):
    _store(tmp_path / "s", "2026aaa", 10)
    _store(tmp_path / "s", "2026bbb", 2)
    d, e, model = MB.build([tmp_path / "s"], per=6)
    assert model == "m1" and len(d) == len(e) == 6 + 6 + 6 + 2
    a = d[(d.event == "2026aaa") & (d.team == 11)]
    assert set(a.alliance) == {"red"} and e[a.index][0, 0] == 1 and e[a.index][-1, 0] == 10      # spread over the event, in playing order
    out = tmp_path / "base"
    out.mkdir()
    d.to_csv(out / "library.csv", index=False)
    np.savez(out / "library.npz", e=e)
    monkeypatch.setenv("FRC_MATCHER_EARLIER_EVENTS", "2026aaa")
    lib = IL.Library("2026ccc", {"model_id": "m1", "base_library": str(out)}, store=IL.Store("2026ccc", "m1", tmp_path / "own"))
    v, n = lib.base(11, "red")
    assert n == 6 and np.allclose(v, e[a.index].sum(0))
    assert lib.base(22, "red")[1] == 6      # only photos in the other colour: used


def test_models_are_not_mixed(tmp_path):
    _store(tmp_path / "s", "2026aaa", 1)
    _store(tmp_path / "s", "2026bbb", 1, "m2")
    with pytest.raises(SystemExit, match="one matcher model"):
        MB.build([tmp_path / "s"])


def test_an_empty_library_works(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["make_base.py", "none", str(tmp_path / "base")])
    MB.main()
    own = IL.Store("2026ccc", "m1", tmp_path / "own")
    P = pd.DataFrame({"team": [11], "source": "read", "slot0": ["R1"], "frame": [1]})
    own.write("2026ccc_qm1", P, np.ones((1, 256), np.float32), {})
    files = {"model_id": "m1", "base_library": str(tmp_path / "base")}
    lib = IL.Library("2026ccc", files, as_of="2026ccc_qm1", store=own)
    assert lib.proto(11, "red") == (None, 0, 0) and lib.version()["base_events"] == []
    v, n, k = IL.Library("2026ccc", files, as_of="2026ccc_qm2", store=own).proto(11, "red")
    assert (n, k) == (0, 1) and v.sum() == 256
