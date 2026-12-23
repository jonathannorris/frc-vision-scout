"""bring_events.warnings: a lane that loses its work without failing is reported."""
import hashlib
import shutil
import subprocess
from types import SimpleNamespace
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "experiments" / "vast_rematch"))
import bring_events as B  # noqa: E402

WHY = "only 0.5 GB of memory available"


def test_warnings():
    seen, d = {}, {"stops": [], "full": 3}
    assert B.warnings(d, seen) == []
    d["stops"] = [["2026-12-23T01:00:00+00:00", WHY], ["2026-12-23T02:30:00+00:00", WHY]]
    assert B.warnings(d, seen) == [f"stopped to give way 2 times, 1 in the last hour: {WHY}"]
    assert B.warnings(d, seen) == []                  # said once
    d["stops"] += [["2026-12-23T02:40:00+00:00", WHY], ["2026-12-23T03:00:00+00:00", WHY]]
    assert B.warnings(d, seen)[0].startswith("WARNING stopped to give way 4 times, 3 in the last hour")
    d["full"] = 25
    assert B.warnings(d, seen) == ["WARNING the card was full 25 times"] and B.warnings(d, seen) == []


class Here:
    """A machine that is this one: the list of files with their hashes, and commands run in a shell."""

    def __init__(self, root):
        self.root = root

    def ssh(self):
        return ["bash", "-c"]

    def run(self, _):
        fs = [p for p in sorted(self.root.rglob("*")) if p.is_file()]
        return SimpleNamespace(returncode=0, stderr="", stdout="".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(self.root)}\n" for p in fs))


def test_an_event_comes_from_its_safety_copy_and_only_the_rest_crosses_the_line(tmp_path, monkeypatch):
    lane = tmp_path / "lanes" / "L"
    for i in range(12):
        f = lane / f"data/out/2099x_qm{i}/a.csv"
        f.parent.mkdir(parents=True)
        f.write_text(f"new {i}")
    (lane / "state.json").write_text("{}")
    copy = tmp_path / "copy"
    shutil.copytree(lane, copy)
    (copy / "data/out/2099x_qm3/a.csv").write_text("old")
    (copy / "data/out/2099x_qm4/a.csv").unlink()
    sent, popen = [], subprocess.Popen

    class Spy(popen):
        def __init__(self, cmd, **kw):
            super().__init__(cmd, **kw)
            if cmd[0] == "bash":
                w = self.stdin.write
                self.stdin = SimpleNamespace(write=lambda x: (sent.extend(x.decode().split()), w(x)), close=self.stdin.close)
    monkeypatch.setattr(B.subprocess, "Popen", Spy)
    (tmp_path / "home_").mkdir()
    n = B.bring(Here(lane), str(tmp_path / "lanes"), "L", "2099x", "2099x", tmp_path / "home_", copy)
    assert n == 12 and sorted(sent) == ["data/out/2099x_qm3/a.csv", "data/out/2099x_qm4/a.csv"]
    assert all((tmp_path / f"home_/2099x/data/out/2099x_qm{i}/a.csv").read_text() == f"new {i}" for i in range(12))
    assert len((tmp_path / "home_/2099x/SHA256").read_text().splitlines()) == 12
