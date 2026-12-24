"""FRC_READ_AHEAD: the reader's main view of the next matches runs while the card would stand idle; decisions, photo store and everything behind them keep
their order. The batch's real scheduler (Runner, batch_matcher) with simulated tasks and a simulated clock: no models, no video."""
import heapq
import sys
import types

from frc_vision_scout import batch, identity_combine, identity_library as IL, identity_match as IM, layout

EV = "2099tst"
MS = [f"{EV}_qm{i}" for i in range(1, 9)]
SEC = {"trk": 3, "match": 8, "identify": 52, "pretrack": 35, "identify_end": 35, "balls": 33, "track": 30, "post": 45}


def _run(tmp_path, monkeypatch, ahead, workers=2, fail=(), one_camera=False):
    """(what happened: [(time, "start" | "end", kind, match)], photos seen by each decision, photos in the store at the end)"""
    from test_identity_match import _args, _dirs

    _dirs(tmp_path, monkeypatch)
    for k, v in (("FRC_IDENTITY_AUTO", "1"), ("FRC_IDENTITY_MODE", "combined"), ("FRC_BATCH_PRETRACK_CPU", "1" if one_camera is False else "0"), ("FRC_IDENTITY_END_PRETRACK", "always"), ("FRC_READ_AHEAD", str(ahead))):
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(layout, "has_end_views", lambda m: one_camera is False or m in one_camera)
    r = batch.Runner(MS, _args(workers=workers))
    assert r.mf and r.cb
    r.det_q, r.split_main, r.split_pre, log, seen, store = [], {}, {}, [], {}, []
    monkeypatch.setattr(r, "refresh", lambda m: None)
    monkeypatch.setattr(r, "log", lambda *a: None)
    monkeypatch.setattr(batch, "save_status", lambda st: None)
    monkeypatch.setattr(batch, "balls_early", lambda m, w: True)
    monkeypatch.setattr(identity_combine, "step_failure_marker", lambda m, failed: None)
    monkeypatch.setattr(IM, "matcher_files", lambda: {"model_id": "x"})
    now = [0]

    class Store:
        def __init__(self, *a): pass
        def seed_index(self, m): return 1
        def record(self, m): return {"reader_ran": True} if m in store else None
    monkeypatch.setattr(IL, "Store", Store)
    monkeypatch.setattr(IL, "Library", lambda ev, files, as_of=None, **k: list(store))
    monkeypatch.setattr(IM, "decide", lambda m, lib, seed: (seen.__setitem__(m, lib), log.append((now[0], "end", "decide", m)), {"seed_index": 1})[-1])
    monkeypatch.setattr(IL, "library_update", lambda m, *a, **k: (store.append(m), log.append((now[0], "end", "library", m)), {})[-1])
    for m in MS:
        r.st[m] = {"match": m, "stages": {k: {"status": "ok"} for k in ("precheck", "overlay", "calibration", "detect")}, "info": {}}
        r.mf_after_detect(m)
    running, seq = [], 0
    while True:
        r.mf_decide_ready()
        gpu = sum(x[2] in batch.GPU_KINDS for x in running)
        while r.cpu_q and len(running) - gpu < workers:
            _, _, kind, args = r.cpu_q.pop(0)
            m = args[0]
            name = "track" if kind == "post" and list(args[1]) == ["track"] else kind
            seq += 1
            heapq.heappush(running, (now[0] + SEC[name], seq, kind, m, args))
            log.append((now[0], "start", name, m))
        if r.det_q and not gpu:
            kind, m = r.det_q.pop(0)
            seq += 1
            heapq.heappush(running, (now[0] + SEC[kind], seq, kind, m, None))
            log.append((now[0], "start", kind, m))
        if not running:
            assert not r.cpu_q and not r.det_q
            break
        now[0], _, kind, m, args = heapq.heappop(running)
        ok = {"status": "ok", "seconds": 1, "result": {}}
        if (kind, m) in fail:
            fail = tuple(x for x in fail if x != (kind, m))
            ok = {"status": "failed", "error": "boom"}
        stage = {"trk": lambda: args[1], "post": lambda: args[1], "identify_end": lambda: "identify", "balls": lambda: []}.get(kind, lambda: kind)()
        if kind == "identify" and ok["status"] == "ok" and one_camera is False:
            ok = {**ok, "result": {"pending_end_view": True}}
        log.append((now[0], "end", "track" if kind == "post" and list(args[1]) == ["track"] else kind, m))
        r.finish(kind, m, {"seconds": 1} if kind == "balls" else {"stages": {s: dict(ok) for s in ([stage] if isinstance(stage, str) else stage)}})
    return types.SimpleNamespace(log=log, seen=seen, store=store, t=now[0], r=r)


def _at(log, what, kind, m):
    return next(t for t, w, k, x in log if (w, k, x) == (what, kind, m))


def test_every_decision_sees_the_same_photos(tmp_path, monkeypatch):
    a = _run(tmp_path / "a", monkeypatch, 0)
    for ahead in (1, 2, 3):
        b = _run(tmp_path / f"b{ahead}", monkeypatch, ahead)
        assert a.seen == b.seen == {m: MS[:i] for i, m in enumerate(MS)}          # exactly the matches before it, in order
        assert a.store == b.store == MS
        assert all(b.r.phase[m] == "done" for m in MS) and not b.r.ahead and not b.r.split_main


def test_only_the_main_view_runs_ahead(tmp_path, monkeypatch):
    b = _run(tmp_path, monkeypatch, 2)
    early = [m for m in MS if _at(b.log, "start", "identify", m) < _at(b.log, "end", "decide", m)]
    assert early == MS[1:]
    for m in MS:                      # what uses the decision starts after it, and the chain of a match keeps its order
        t = [_at(b.log, "end", "decide", m)] + [_at(b.log, "start", k, m) for k in ("pretrack", "identify_end", "track", "post")]
        assert t == sorted(t) and _at(b.log, "end", "identify", m) <= t[1]
        assert _at(b.log, "end", "track", m) <= _at(b.log, "end", "library", m) <= _at(b.log, "start", "post", m)
        assert sum((w, k, x) == ("start", "identify", m) for _, w, k, x in b.log) == 1          # read once


def test_it_is_faster_and_off_by_default(tmp_path, monkeypatch):
    a, b = _run(tmp_path / "a", monkeypatch, 0), _run(tmp_path / "b", monkeypatch, 2)
    assert b.t < 0.8 * a.t                       # 8 matches with their start; behind that 100 s a match instead of 152
    order = [x for x in a.log if x[1] == "start" and x[2] in ("identify", "pretrack", "identify_end", "track")]
    assert [m for _, _, _, m in order] == [m for m in MS for _ in range(4)]                     # as before: one match after the other


def test_a_failed_read_ahead_is_read_again_after_the_decision(tmp_path, monkeypatch):
    b = _run(tmp_path, monkeypatch, 2, fail=(("identify", MS[3]),))
    second = [t for t, w, k, x in b.log if (w, k, x) == ("start", "identify", MS[3])][1]
    assert second >= _at(b.log, "end", "decide", MS[3]) and not b.r.ahead           # one early try, the next after its decision
    assert b.seen == {m: MS[:i] for i, m in enumerate(MS)} and b.store == MS
    assert [w for _, w, k, x in b.log if (k, x) == ("identify", MS[3])] == ["start", "end", "start", "end"]
    assert b.r.st[MS[3]]["stages"]["track"]["status"] == "ok"


def test_a_layout_without_alliance_views_is_read_ahead_whole(tmp_path, monkeypatch):
    a, b = _run(tmp_path / "a", monkeypatch, 0, one_camera=()), _run(tmp_path / "b", monkeypatch, 2, one_camera=())
    assert a.seen == b.seen == {m: MS[:i] for i, m in enumerate(MS)} and a.store == b.store == MS and not b.r.ahead
    assert b.t < 0.8 * a.t                       # the card reads while the match before is in its final track
    for m in MS:
        assert sum((w, k, x) == ("start", "identify", m) for _, w, k, x in b.log) == 1          # read once
        t = [_at(b.log, "end", "decide", m)] + [_at(b.log, "start", k, m) for k in ("track", "post")]
        assert t == sorted(t) and _at(b.log, "end", "identify", m) <= t[1] and b.r.phase[m] == "done"
    # a read that fails before the decision is made again after it; after the decision a failure stops the match, as without reading ahead
    monkeypatch.setattr(sys.modules[__name__], "SEC", {**SEC, "track": 90})
    c = _run(tmp_path / "c", monkeypatch, 2, fail=(("identify", MS[3]),), one_camera=())
    assert [w for _, w, k, x in c.log if (k, x) == ("identify", MS[3])] == ["start", "end", "start", "end"] and c.store == MS


def test_alliance_views_read_in_one_go_are_not_read_ahead(tmp_path, monkeypatch):
    b = _run(tmp_path, monkeypatch, 2, one_camera=tuple(MS))      # not split, but with alliance views: the pass inside uses the decision
    assert all(_at(b.log, "start", "identify", m) >= _at(b.log, "end", "decide", m) for m in MS)
