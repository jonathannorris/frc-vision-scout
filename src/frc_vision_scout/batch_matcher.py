"""Matcher first, reader as fallback, in the batch runner (FRC_IDENTITY_MODE=matcher_first with --identity).

The steps are in identity_match.py's docstring. This module is the runner's state machine for them (a mixin of
batch.Runner, used only when the mode is on) and the worker tasks:

  after detect   track_noreads (CPU worker) -> match (GPU process) -> match_decide (main process, IN SCHEDULE ORDER per
                 event: it waits until every earlier match of the event in this run has settled its library update)
                 -> track_matched (CPU, skipped when a reason to read is already known) -> rule (main) ->
                 rule fired:     identify (GPU; with FRC_BATCH_PRETRACK_CPU the usual three tasks) -> track (CPU,
                                 the reader's reads, alone) -> library (main) -> shots ... trim (one CPU task)
                 rule not fired: identify "skipped", track = the track_matched pass (its files are the published
                                 ones) -> library (main) -> shots ... trim
A failed matcher step (track_noreads, match, match_decide, track_matched) sends the match to the reader ("failed");
it is never a failed: verdict by itself. The CPU tracker task between two GPU tasks has the same shape as
FRC_BATCH_PRETRACK_CPU's (a high-priority CPU task whose end queues the next GPU task at the front).

GPU queue order with matcher first: identify (and its end views) first, then match, then detect, first come first
served within a kind (experiment 28's order: the chain that unblocks the next match goes first).
"""
from __future__ import annotations

import json
import time
import traceback

from . import config as cfg, offseason
from . import timing as TM
from .config import offseason_match

GPU_PRIO = {"identify": 0, "identify_end": 0, "match": 1, "detect": 2}
CPU_PRIO = {"track_noreads": -1, "track_matched": -2}
FINAL_TRACK_PRIO = -2
IDENTIFY_OVER = {"end_pretrack": "always"}   # the reader's end views tie to its own tracker pre-pass (as experiment 28)


# ============================================================================ worker tasks
def task_track_pass(m: str, stage: str) -> dict:
    """CPU worker: tracker pass `track_noreads` (no automatic reads, no identity sheet) or `track_matched` (the matcher
    reads, identity sheet); its published files are then saved under data/work/<m>/matcher/<stage>/."""
    from . import batch, cli
    from . import identity_match as IM

    res: dict = {}
    with batch.match_log(m, f"matcher first: {stage}"):
        def fn():
            with TM.part(TM.LOADING):
                from . import track as T

            cli.check_inputs("track", m)
            went_by = {"colours": offseason.colours_now(m)} if offseason_match(m) else {}
            if stage == "track_noreads":
                rep = T.run(m, sheet=False, auto_identity=False)
            else:
                rep = T.run(m, sheet=True, auto_identity=True, identity_source="matcher")
            with TM.part("putting the pass aside"):
                IM.save_track_pass(m, stage)
            pl = rep.get("pipeline_log", {})
            return {"runtime_s": rep.get("runtime_s"), "peak_rss_mb": rep.get("peak_rss_mb"),
                    "solver_status": pl.get("milp_status"), "tracklets": pl.get("tracklets"),
                    "no_show": {al: (v or {}).get("decision") for al, v in (pl.get("no_show") or {}).items()
                                if al in ("red", "blue")}, **went_by}
        batch.run_stage_fn(stage, fn, res)
    return {"stages": res}


_MODELS: dict = {}


def task_match(m: str) -> dict:
    """GPU process: the matcher pass on the no-reads tracks (identity_match_model.one_match). The models stay loaded
    next to the detector and the reader."""
    from . import batch, gpu_share
    from . import identity_match as IM

    res: dict = {}
    with batch.match_log(m, "matcher first: match"):
        def fn():
            import os

            with TM.part(TM.LOADING):
                from . import identity_match_model as MM

            files = IM.matcher_files()
            if IM.combined_mode() and os.environ.get("FRC_MATCHER_DEVICE", "auto").strip().lower() in ("", "auto"):
                import torch

                if not torch.cuda.is_available() and not torch.backends.mps.is_available():
                    from .identity_combine import MatcherNoGPU

                    raise MatcherNoGPU("no GPU for the matcher (FRC_MATCHER_DEVICE=cpu would run it on the CPU)")
            load_s = 0.0
            if files["model_id"] not in _MODELS:
                t = time.time()
                _MODELS.clear()
                with TM.part("loading the matcher"):
                    _MODELS[files["model_id"]] = MM.Models(files, os.environ.get("FRC_MATCHER_DEVICE", "auto"))
                load_s = round(time.time() - t, 2)
            ev = IM.events_of(m)
            for _ in range(3):      # the matcher and the gate can each refuse Core ML once
                T = MM.one_match(_MODELS[files["model_id"]], m, IM.pass_tracks_path(m, "track_noreads"),
                                 cfg.out_dir(m) / "detections.csv", ev, str(IM.match_dir(m)), rate=IM.settings().rate)
                if not any(v.get("refused") and v["coreml"] for v in (T.get("neural_matcher") or {}).values()):
                    break
                print("matcher: a network refused Core ML in the middle of the match, which is done again without it", flush=True)
            T["model_load_s"] = load_s
            try:
                import torch

                if torch.cuda.is_available():
                    T["process_peak_reserved_gib"] = round(torch.cuda.max_memory_reserved() / 2 ** 30, 2)
            except Exception:  # noqa: BLE001
                pass
            return T
        batch.run_stage_fn("match", lambda: gpu_share.call(fn), res)
    return {"stages": res}


# ============================================================================ the runner's state machine
class MatcherFirstMixin:
    """Methods of batch.Runner for matcher first (self.mf True). State per match: self.phase (as the runner),
    self.lib_settled[m] (the ordering gate), self.mf_track[m] (which tracker pass a CPU task is), status.json
    info.matcher_first (mode, seed index, library version, rule, library update, main-step times)."""

    # ----------------------------------------------------------------- helpers
    def mf_init(self) -> None:
        self.lib_settled: dict[str, bool] = {}
        self.mf_track: dict[str, str] = {}
        self.mf_rule_new: dict[str, bool] = {}
        self.ahead: dict[str, str] = {}           # match -> "reading" | "read" (main view) | "whole" (a layout without alliance views: everything), before its decision (read_ahead)
        self.mf_settled_reading: set = set()      # off-season: read, and the matcher's steps made again with the robots' right alliances (mf_recoloured)
        self.ahead_tried: set = set()             # one early try a match; a failed one is read again after the decision, as usual
        self.balls: dict[str, tuple] = {}         # match -> () while its balls are looked for early, or the post task that waits for them
        self.mf_failed_now: dict[str, set] = {}   # matcher steps that failed in THIS invocation (an earlier failure
        #                                           is retried, as any failed stage of the batch)

    def mf_log_line(self) -> str:
        from . import identity_match as IM

        f = IM.matcher_files()
        return (f"; MATCHER FIRST: model {f['model_id']}, gate {f['gate']}, base library {f['base_library']}, "
                f"store {__import__('frc_vision_scout.identity_library', fromlist=['x']).store_root()}, "
                f"settings {IM.settings()}")

    def mf_info(self, m: str) -> dict:
        from .identity_match import identity_mode

        return self.st[m]["info"].setdefault("matcher_first", {"mode": identity_mode()})

    def mf_settle(self, m: str) -> None:
        self.lib_settled[m] = True

    def mf_gpu(self, kind: str, m: str) -> None:
        self.phase[m] = kind
        self.st[m]["stages"][kind if kind != "identify_end" else "identify"] = {"status": "queued", "at": _now()}
        p = GPU_PRIO[kind]
        i = len(self.det_q)
        while i > 0 and GPU_PRIO.get(self.det_q[i - 1][0], 2) > p:
            i -= 1
        self.det_q.insert(i, (kind, m))

    def mf_cpu(self, m: str, stage: str) -> None:
        self.phase[m] = stage
        self.mf_track[m] = stage
        self.st[m]["stages"][stage] = {"status": "queued", "at": _now()}
        self.push(CPU_PRIO[stage], "trk", (m, stage))

    def mf_needs(self, m: str, stage: str) -> bool:
        """needs(), except that a matcher step already done in THIS invocation is not asked again (needs() would say
        yes because its dependency ran in this invocation, before it)."""
        if stage in self.ran[m] and (self.st[m]["stages"].get(stage) or {}).get("status") in ("ok", "skipped"):
            return False
        return self.needs(m, stage)

    def mf_soft_failed(self, m: str) -> list[str]:
        from .identity_match import SOFT_STAGES

        return [s for s in SOFT_STAGES if s in self.mf_failed_now.get(m, ())
                and (self.st[m]["stages"].get(s) or {}).get("status") == "failed"]

    def mf_note_failure(self, m: str, stage: str) -> None:
        if (self.st[m]["stages"].get(stage) or {}).get("status") == "failed":
            self.mf_failed_now.setdefault(m, set()).add(stage)

    def main_step(self, m: str, name: str, fn):
        """A step in the main process with the same failure record as a stage: (ok, result or error)."""
        t = time.time()
        with TM.stage() as clock:
            try:
                out, ok = fn(), True
            except Exception as e:  # noqa: BLE001 - one bad match must not stop the runner
                out, ok = {"error": f"{type(e).__name__}: {e}", "traceback_tail": traceback.format_exc()[-1500:]}, False
            TM.task(self.st[m], {"library": "photo store", "rule": "matcher's rule"}.get(name, name), clock.doc())
        s = round(time.time() - t, 2)
        self.mf_info(m).setdefault("steps", {})[name] = {"status": "ok" if ok else "failed", "seconds": s, "at": _now(),
                                                         **({} if ok else {"error": out["error"]})}
        self.log(f"{m}: {name} {'ok' if ok else 'FAILED: ' + out['error']} ({s} s)")
        return ok, out

    def mf_stop(self, m: str, phase: str = "stopped") -> None:
        self.phase[m] = phase
        self.mf_settle(m)

    # ----------------------------------------------------------------- the chain
    def mf_after_detect(self, m: str) -> None:
        self.mf_info(m)
        self.mf_advance(m)

    def mf_advance(self, m: str) -> None:
        """Move m to its next matcher-first step (called after detect and after every step of the chain)."""
        from . import identity_match as IM

        S = self.st[m]["stages"]
        bad = self.mf_soft_failed(m)
        if not bad:
            if self.mf_needs(m, "track_noreads"):
                return self.mf_cpu(m, "track_noreads")
            if not self.wanted("match"):
                return self.mf_stop(m, "done")
            if self.mf_needs(m, "match"):
                return self.mf_gpu("match", m)
            if not self.wanted("match_decide"):
                return self.mf_stop(m, "done")
            if self.mf_needs(m, "match_decide"):
                self.phase[m] = "await_decide"
                S["match_decide"] = {"status": "waiting", "at": _now(),
                                     "note": "waits for every earlier match of the event (photo library order)"}
                return self.read_ahead()
            decision = _read_json(IM.matcher_path(m, "decision.json"))
            pre = ((decision or {}).get("pre_rule") or {}).get("fire")
            rec = S.get("track_matched") or {}
            if self.cb:   # combined (experiment 71): no pass with matcher reads alone; the final track merges both
                if rec.get("status") != "skipped":
                    S["track_matched"] = {"status": "skipped", "at": _now(),
                                          "note": "combined: the final track uses the reader's and the matcher's reads"}
            elif pre and not self.mo:
                if rec.get("status") != "skipped" or "match_decide" in self.ran[m]:
                    S["track_matched"] = {"status": "skipped", "at": _now(),
                                          "note": "a reason to call the reader was known before this pass: "
                                                  + ", ".join(decision["pre_rule"]["reasons"])}
                    self.did(m, "track_matched")
            elif not self.wanted("track_matched"):
                return self.mf_stop(m, "done")
            elif (rec.get("status") == "skipped" and "track_matched" not in self.ran[m]) \
                    or self.mf_needs(m, "track_matched"):
                return self.mf_cpu(m, "track_matched")
        if not self.wanted("identify"):
            return self.mf_stop(m, "done")
        if self.cb:   # combined: the reader runs on every match (no rule); a failed matcher step leaves the final
            #           track to the reader's reads alone, the reason in the matcher folder for track.run
            #           (identity_combine.fallback_reason; any older decide.csv.gz is then not used)
            from .identity_combine import step_failure_marker

            failed = {s: (S.get(s) or {}).get("error") or "failed" for s in IM.MATCHER_STAGES[:3]
                      if (S.get(s) or {}).get("status") == "failed"}
            code = step_failure_marker(m, failed)
            if failed:
                self.mf_info(m)["combine_fallback"] = {"code": code, "stages": sorted(failed)}
            else:
                self.mf_info(m).pop("combine_fallback", None)
            return self.mf_reader_path(m)
        rule_ = self.mf_rule(m, bad)
        if self.mo:   # matcher_only: never the reader; a match whose matcher steps failed has no final track
            if bad or not IM.matcher_path(m, "track_matched", "tracks.csv").exists():
                S["identify"] = {"status": "skipped", "at": _now(), "note": "matcher only: the reader is not allowed"}
                S["track"] = {"status": "failed", "at": _now(),
                              "error": "matcher only: a matcher step failed and the reader is not allowed"}
                self.log(f"{m}: matcher only: no final track ({', '.join(bad) or 'no track_matched pass'})")
                return self.mf_stop(m)
            return self.mf_publish_matcher(m, rule_)
        if not rule_.get("fire"):
            return self.mf_publish_matcher(m, rule_)
        return self.mf_reader_path(m)

    def mf_reader_path(self, m: str) -> None:
        """The reader path: identify (when not already done for this chain), then the final track."""
        S = self.st[m]["stages"]
        rec = S.get("identify") or {}
        early = self.ahead.pop(m, None)
        self.phase[m] = "identify"                # decided: no longer one of those read_ahead() looks for
        if early == "reading":                    # still on the card, or next: goes on as if it had been started now (batch._finish_split)
            return self.read_ahead()
        if early == "whole":
            self.log(f"{m}: was read ahead")
            return self.mf_after_identify(m)
        if early == "read" and m in self.split_main:
            self.phase[m] = "pretrack"
            self.log(f"{m}: main view was read ahead; tracker pass queued (CPU)")
            self.push(-3, "pretrack", (m,))
            return self.read_ahead()
        if m not in self.mf_settled_reading and (rec.get("status") not in ("ok", "adopted") or self.forced(m, "identify")
                or (not self.cb and not (rec.get("result") or {}).get("matcher_first"))
                or any(d in self.ran[m] for d in ("overlay", "detect"))):
            self.balls_start(m)
            return self.mf_gpu("identify", m)
        return self.mf_after_identify(m)

    def mf_rule(self, m: str, bad: list[str]) -> dict:
        """The rule for m: recomputed when a step it reads ran in this invocation or it was never made, else read."""
        from . import identity_match as IM

        p = IM.matcher_path(m, "rule.json")
        old = _read_json(p)
        if old is None or any(s in self.ran[m] for s in ("track_noreads", "match", "match_decide", "track_matched")) \
                or bad:
            decision = None if bad else _read_json(IM.matcher_path(m, "decision.json"))
            ok, out = self.main_step(m, "rule", lambda: IM.rule(m, decision, failed=bad or None, full=self.mo))
            rule_ = out if ok else {"fire": True, "reasons": ["failed"], "error": out.get("error")}
            self.mf_rule_new[m] = True
        else:
            rule_ = old
        info = self.mf_info(m)
        info["rule"] = {"fire": bool(rule_.get("fire")), "reasons": rule_.get("reasons") or [],
                        "second_pass": rule_.get("second_pass"),
                        "slots": {s: {k: v.get(k) for k in ("team", "cover", "agree_s", "disagree_s", "why")
                                      if k in v} for s, v in (rule_.get("slots") or {}).items()},
                        "short": rule_.get("short")}
        return rule_

    def mf_publish_matcher(self, m: str, rule_: dict) -> None:
        """Rule not fired: identify is skipped and the pass with matcher names is the final track."""
        from . import batch
        from . import identity_match as IM

        S = self.st[m]["stages"]
        changed = self.mf_rule_new.get(m) or "track_matched" in self.ran[m]
        if (S.get("identify") or {}).get("status") != "skipped" or changed:
            S["identify"] = {"status": "skipped", "at": _now(),
                             "note": ("matcher only: the reader is not allowed" if self.mo else
                                      "matcher first: the rule did not call the reader")}
        restored = IM.restore_track_pass(m, "track_matched")
        IM.finalise_identity(m, rule_)
        tr = S.get("track") or {}
        if changed or restored or self.forced(m, "track") or (tr.get("result") or {}).get("from") != "track_matched" \
                or tr.get("status") not in ("ok", "adopted"):
            try:
                stats = batch.track_stats(m)
            except Exception as e:  # noqa: BLE001
                stats = {"error": f"{type(e).__name__}: {e}"}
            S["track"] = {"status": "ok", "seconds": 0.0, "at": _now(),
                          "result": {**stats, "from": "track_matched", "identity_source": "matcher"},
                          "note": "the tracker pass with the matcher's names (track_matched) is the final track"}
            self.did(m, "track")
            if restored:
                self.log(f"{m}: the track_matched pass's files put back into data/out")
        self.mf_library(m, reader_ran=False)
        self.mf_post(m)

    def read_ahead(self) -> None:
        """FRC_READ_AHEAD=N: the reader's main view of the next matches (schedule order) that wait for their decision, N at most. It uses nothing of the
        decision; the tracker pass behind it does, and waits. Same inputs for every step as without the switch, only the card's idle time is used.
        Not begun while a match is in its tracker pass: the end reads of that match need the card right after it. The time from a match's end reads to the
        next match's end reads (final track, photo store, decision, tracker pass) is long enough; for that two matches have to be ahead (N=2).
        A layout without alliance views (Hemlock, Mid-Atlantic) has no tracker pass inside the reading: there the early read is the whole of it, and the
        final track follows the decision at once.
        A match leaves self.ahead at its decision (mf_reader_path, the only way on in combined naming) or when its early read fails: empty at the end."""
        import os

        from .identity import split_enabled
        from .layout import has_end_views

        try:
            n = int(os.environ.get("FRC_READ_AHEAD") or 0)
        except ValueError:
            n = 0
        if n < 1 or not self.cb or not self.wanted("identify") or "pretrack" in self.phase.values():
            return
        for m in self.matches:
            if len(self.ahead) >= n:
                return
            if self.phase.get(m) != "await_decide" or m in self.ahead_tried or not self.needs(m, "identify"):
                continue
            if not split_enabled() and has_end_views(m):      # its tracker pass runs inside the reading and uses the decision
                continue
            self.ahead[m] = "reading"
            self.ahead_tried.add(m)
            self.balls_start(m)
            self.st[m]["stages"]["identify"] = {"status": "queued", "at": _now(), "note": "main view, ahead of the decision"}
            self.det_q.append(("identify", m))    # behind everything that is waiting

    def mf_after_identify(self, m: str) -> None:
        S = self.st[m]["stages"]
        rec = S.get("identify") or {}
        if self.phase.get(m) == "await_decide":   # read ahead and through: nothing but the decision is missing; or failed (read again after the decision)
            if self.ahead.pop(m, None) and rec.get("status") == "ok":
                self.ahead[m] = "whole"
            return
        if rec.get("status") not in ("ok", "adopted"):
            self.mf_library(m, reader_ran=False)   # as experiment 28: the matcher's own photos when the reader failed
            return self.mf_stop(m)
        if rec.get("status") == "ok" and isinstance(rec.get("result"), dict):
            rec["result"]["matcher_first"] = True
        if not self.wanted("track"):
            return self.mf_stop(m, "done")
        if self.mf_recoloured(m):
            return self.mf_advance(m)
        tr = S.get("track") or {}
        # a matcher step of this run: its tracker pass has overwritten the final tracks, and the answers the names came from are others
        if (tr.get("status") not in ("ok", "adopted") or self.forced(m, "track")
                or (tr.get("result") or {}).get("identity_source") != ("combined" if self.cb else "reader")
                or any(d in self.ran[m] for d in ("overlay", "calibration", "detect", "track_noreads", "match", "match_decide", "identify"))
                or self.mf_soft_failed(m)):
            self.phase[m] = "final_track"
            S["track"] = {"status": "queued", "at": _now()}
            self.push(FINAL_TRACK_PRIO, "post", (m, ["track"], self.a.trim, not self.a.no_export, True))
            return self.read_ahead()
        return self.mf_after_final_track(m)

    def mf_recoloured(self, m: str) -> bool:
        """An off-season match whose reading found robots in the other alliance's colour (offseason.py) while the matcher had compared the robots by other
        colours (each pass notes its own, offseason.colours_now): the pass without names, the matcher and its decision are made once more. The reading stays."""
        S = self.st[m]["stages"]
        rec, was = S.get("identify") or {}, S.get("track_noreads") or {}
        col = (rec.get("result") or {}).get("colours")
        if not col or was.get("status") not in ("ok", "adopted") or (was.get("result") or {}).get("colours") == col.get("now") or self.mf_soft_failed(m):
            return False
        for s in ("track_noreads", "match", "match_decide"):
            S[s] = {"status": "outdated", "at": _now(), "note": "robots in the other alliance's colour were found after it"}
            self.ran[m].discard(s)
        self.mf_settled_reading.add(m)
        self.log(f"{m}: robots in the other alliance's colour: the matcher's steps again")
        return True

    def mf_after_final_track(self, m: str) -> None:
        S = self.st[m]["stages"]
        tr = S.get("track") or {}
        if tr.get("status") == "ok" and isinstance(tr.get("result"), dict):
            tr["result"].setdefault("identity_source", "combined" if self.cb else "reader")
            tr["result"].setdefault("from", "combined" if self.cb else "reader")
        if tr.get("status") not in ("ok", "adopted"):
            self.mf_library(m, reader_ran=False)
            return self.mf_stop(m)
        self.mf_library(m, reader_ran=True)
        self.mf_post(m)

    def mf_library(self, m: str, reader_ran: bool) -> None:
        """This match's own photos into the event library (main process); settles the ordering gate for m."""
        from . import identity_library as IL
        from . import identity_match as IM

        try:
            if (self.st[m]["stages"].get("match") or {}).get("status") not in ("ok", "adopted"):
                return
            files = IM.matcher_files()
            store = IL.Store(_event(m), files["model_id"])
            rec = store.record(m)
            ups = ("track_noreads", "match", "match_decide", "track_matched", "identify", "track")
            if rec is not None and rec.get("reader_ran") == reader_ran and not any(s in self.ran[m] for s in ups):
                return
            decision = _read_json(IM.matcher_path(m, "decision.json")) or {}
            ok, out = self.main_step(m, "library", lambda: IL.library_update(
                m, store, reader_ran, IM.settings().per_match,
                extra={"reader_ran": reader_ran, "decision_library": (decision.get("library") or {}).get("hash"),
                       "seed_index": decision.get("seed_index")}))
            if ok:
                self.mf_info(m)["library_update"] = out
        finally:
            self.mf_settle(m)

    def balls_start(self, m: str) -> None:
        """The balls of the shot counter, while the card reads this match (batch.task_balls); behind every other task in the queue."""
        from .batch import balls_early

        if m not in self.balls and self.wanted("fuel") and balls_early(m, getattr(self.a, "workers", 1)):
            self.balls[m] = ()
            self.push(5, "balls", (m,))

    def balls_done(self, m: str, result: dict) -> None:
        held = self.balls.pop(m, ())
        self.log(f"{m}: balls looked for early {result.get('seconds', 'without success: the fuel stage does it')} s")
        if held:
            self.push(*held)

    def mf_post(self, m: str) -> None:
        from .batch import POST_STAGES

        todo: list[str] = []
        for s in POST_STAGES[1:]:
            if self.needs(m, s, planned=todo):
                todo.append(s)
        if todo:
            self.phase[m] = "post"
            task = (0, "post", (m, todo, self.a.trim, not self.a.no_export, True))
            if m in self.balls:
                late = [q for q in self.cpu_q if q[2] == "balls" and q[3][0] == m]
                if not late:      # being looked for right now: the post task waits for them
                    self.balls[m] = task
                    return
                self.cpu_q.remove(late[0])      # not begun: the fuel stage does it
                self.balls.pop(m)
            self.push(*task)
        else:
            self.phase[m] = "done"

    # ----------------------------------------------------------------- decisions in schedule order
    def mf_settled(self, m: str) -> bool:
        return bool(self.lib_settled.get(m)) or self.phase.get(m) in ("stopped", "done")

    def mf_decide_ready(self) -> None:
        """match_decide for every waiting match whose earlier matches (same event, this run) have all settled."""
        for ev in self.events:
            clear = True
            for m in [x for x in self.matches if _event(x) == ev]:
                if self.phase.get(m) == "await_decide" and clear:
                    self.mf_decide(m)
                    self.refresh(m)
                if not self.mf_settled(m):
                    clear = False

    def mf_decide(self, m: str) -> None:
        from . import identity_library as IL
        from . import identity_match as IM

        t0, clock, waited = time.time(), TM.Clock(), self.waited("await_decide", m)
        S = self.st[m]["stages"]

        def go():
            files = IM.matcher_files()
            store = IL.Store(_event(m), files["model_id"])
            seed = store.seed_index(m)
            lib = IL.Library(_event(m), files, as_of=m, self_max=IM.settings().self_max, store=store)
            return IM.decide(m, lib, seed)
        try:
            doc = go()
            S["match_decide"] = {"status": "ok", "seconds": round(time.time() - t0, 2), "at": _now(),
                                 "result": {k: doc.get(k) for k in ("matcher_reads", "robot_seconds",
                                                                    "confident_seconds", "seed_index", "pre_rule")},
                                 "timing": {**clock.doc(), "waited_s": waited}}
            self.did(m, "match_decide")
            info = self.mf_info(m)
            info.update(seed_index=doc.get("seed_index"), library=doc.get("library"), pre_rule=doc.get("pre_rule"))
            if doc.get("seed_index") is not None and doc["seed_index"] <= IM.settings().seed:
                self.log(f"{m}: seed match {doc['seed_index']} of {IM.settings().seed} for {_event(m)} (counted from "
                         f"the event's library store): the reader runs")
        except Exception as e:  # noqa: BLE001 - a failed decision sends the match to the reader
            from .batch import failure_rec

            S["match_decide"] = failure_rec(t0, e, clock)
            self.mf_note_failure(m, "match_decide")
            self.log(f"{m}: match_decide FAILED ({type(e).__name__}: {e}); the reader will run")
        self.mf_advance(m)

    def mf_unstick(self) -> bool:
        """Nothing runs or waits but a match still waits for its decision: an earlier match can no longer settle
        (should not happen); mark those settled so the event goes on. True when something changed."""
        waiting = [x for x in self.matches if self.phase.get(x) == "await_decide"]
        if not waiting:
            return False
        changed = False
        for w in waiting:
            blockers = [x for x in self.matches[:self.matches.index(w)]
                        if _event(x) == _event(w) and not self.mf_settled(x)]
            if blockers:
                self.log(f"stuck: {w} waits for {blockers}; counting them as settled (their photos are not added)")
                for x in blockers:
                    self.mf_settle(x)
                changed = True
        return changed

    # ----------------------------------------------------------------- task results
    def mf_finish(self, kind: str, m: str, result: dict) -> bool:
        """Results of the matcher-first tasks; True when handled here."""
        if kind == "balls":
            self.balls_done(m, result)
            return True
        if kind == "trk":
            stage = self.mf_track.pop(m, None) or next(iter(result.get("stages") or {}), "track_noreads")
            self.update(m, result)
            rec = self.st[m]["stages"].get(stage) or {}
            self.log(f"{m}: {stage} finished -> {rec.get('status')} {rec.get('seconds', '')}s")
            if rec.get("status") != "ok":
                self.mf_note_failure(m, stage)
                self.log(f"{m}: {stage} failed: the reader will run ({rec.get('error')})")
            self.mf_advance(m)
            self.refresh(m)
            return True
        if kind == "match":
            self.update(m, result)
            rec = self.st[m]["stages"].get("match") or {}
            self.mf_note_failure(m, "match")
            self.log(f"{m}: match finished -> {rec.get('status')} {rec.get('seconds', '')}s")
            self.mf_advance(m)
            self.refresh(m)
            return True
        if kind == "post" and self.phase.get(m) == "final_track":
            self.update(m, result)
            rec = self.st[m]["stages"].get("track") or {}
            self.log(f"{m}: track (reader's reads) finished -> {rec.get('status')} {rec.get('seconds', '')}s")
            self.mf_after_final_track(m)
            self.refresh(m)
            return True
        return False


def _now() -> str:
    from .batch import now

    return now()


def _event(m: str) -> str:
    return m.split("_", 1)[0]


def _read_json(p):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None
