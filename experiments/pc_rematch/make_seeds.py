"""make_seeds.py [event ...]: on the PC. seeds/<event>/<match>/ for a run that takes over no old result.

Per match: match.json, the approved camera fit with its landmarks, and what was entered by hand (HAND, one file for all matches). status.json is written new
and names the camera fit only. No score bar, detection, read or photo comes along. Sources, read only: SRC below. Writes MANIFEST.sha256 and SEEDS.csv."""
import csv, hashlib, json, shutil, sys, tarfile
from pathlib import Path

H = Path.home(); R = H / "frc-rematch"; Q = H / "frc-season-queue"; N = H / "nas/Backup/FRC Match Tracker Data"
HAND = N / "exp91_season_queue_20261221/inputs/hand_entries_959_matches.json"
CAMERA = ("match.json", "calibration.json", "calibration_batch.json", "calibration_reuse_check.json", "landmarks.json", "landmark_picks.json")
EVENTS = "2026ontor 2026onosh 2026onham 2026onnob 2026onwat 2026onbar 2026onwin 2026onwel 2026oncmp1 2026oncmp2 2026oncmp 2026cahal 2026nccab 2026capin".split()
COUNT = dict(zip(EVENTS, (70, 37, 57, 61, 78, 77, 81, 69, 111, 109, 2, 66, 71, 70)))
SRC = {"2026cahal": [Q / "seed_v5/2026cahal"], "2026capin": [R / "tmp_capin/out"]}
NOT_ASKED = {"2026onham_qm14": "calibration_batch.json"}       # left over from 4 Dec with "needs_review"; the match uses qm22's fit like its neighbours
OTHER_CAMERA = {"2026capin_qm42": [[206, 245]]}


def capin() -> None:
    """The 70 Pinnacles fits lie in the packs of 22 Dec: the small files only, the newest pack last."""
    P = N / "exp91_season_queue_20261221/packs"; to = R / "tmp_capin"
    for t in [P / "2026capin_old_reader_part1.tar.gz", *sorted(P.glob("2026capin_part*.tar.gz")), P / "2026capin.tar.gz"]:
        with tarfile.open(t, "r|gz") as z:
            for i in z:
                p = i.name.split("/")
                if i.isfile() and len(p) == 3 and p[0] == "out" and p[1].startswith("2026capin_") and p[2] in (*CAMERA, "status.json"):
                    d = to / i.name; d.parent.mkdir(parents=True, exist_ok=True); d.write_bytes(z.extractfile(i).read())


def main() -> int:
    hand = json.loads(HAND.read_text()); events = sys.argv[1:] or EVENTS; rows, bad = [], []
    for ev in events:
        if ev == "2026capin" and not (R / "tmp_capin/out").exists():
            capin()
        src = SRC.get(ev, [Q / "seed_v4" / ev, N / "rerun_20261215/out"])
        site = set(json.loads((R / "matches959.json").read_text())[ev])
        assert len(site) == COUNT[ev], (ev, len(site))
        for m in sorted(site):
            s = next((x / m for x in src if (x / m / "calibration.json").exists()), None)
            if s is None:
                bad.append(f"{m}: no camera fit found"); continue
            st = json.loads((s / "status.json").read_text()); cal = st["stages"].get("calibration") or {}
            d = R / "seeds" / ev / m; shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True)
            full = N / "rerun_20261215/out" / m                      # seed_v4 left some side files out; the same fit has them there
            same = (full / "calibration.json").exists() and (full / "calibration.json").read_bytes() == (s / "calibration.json").read_bytes()
            for f in CAMERA:
                p = next((x / f for x in (s, *([full] if same else [])) if (x / f).exists()), None)
                if p and NOT_ASKED.get(m) != f:
                    shutil.copyfile(p, d / f)
            for k, f in (("no_show_checks", "no_show_checks.json"), ("bumper_reads", "bumper_reads.json")):
                if m in hand[k]:
                    (d / f).write_text(json.dumps(hand[k][m], indent=1))
                elif (s / f).exists():
                    bad.append(f"{m}: {f} is in {s} but not in the hand entries file")
            if m in OTHER_CAMERA:
                (d / "other_camera.json").write_text(json.dumps({"_doc": "The broadcast shows another camera, turned round, in these frames. Seen by a Claude agent (experiment 91), not confirmed by a person.",
                                                                "frames": OTHER_CAMERA[m]}, indent=1))
            info = {k: v for k, v in (st.get("info") or {}).items() if k in ("teams_schedule", "calibration")}
            (d / "status.json").write_text(json.dumps({"match": m, "event_key": ev, "stages": {"calibration": cal}, "info": info}, indent=1))
            b = json.loads((d / "calibration_batch.json").read_text()) if (d / "calibration_batch.json").exists() else {}
            if cal.get("status") not in ("ok", "adopted", "skipped"): bad.append(f"{m}: camera fit stage is {cal.get('status')}")
            if b.get("needs_review") and not b.get("approved"): bad.append(f"{m}: its camera fit is not approved")
            if (info.get("calibration") or {}).get("root_needs_review"): bad.append(f"{m}: the fit it uses is marked needs_review")
            t = json.loads((d / "match.json").read_text())["teams"]; absent = [x["team"] for x in (hand["no_show_checks"].get(m) or {"absent": []})["absent"]]
            if any(a not in t["red"] + t["blue"] for a in absent): bad.append(f"{m}: absent team {absent} is not in the match")
            rows.append([m, str(s), " ".join(sorted(p.name for p in d.iterdir()))])
        print(ev, len(list((R / "seeds" / ev).iterdir())), "matches", flush=True)
    with open(R / "SEEDS.csv", "w", newline="") as fh:
        csv.writer(fh).writerows([["match", "from", "files"], *rows])
    fs = sorted(p for p in (R / "seeds").rglob("*") if p.is_file())
    (R / "SEEDS.sha256").write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(R)}\n" for p in fs))
    print(len(fs), "files,", round(sum(p.stat().st_size for p in fs) / 2 ** 20), "MB; problems:", len(bad)); print("\n".join(bad[:40]))
    return len(bad)


if __name__ == "__main__":
    raise SystemExit(min(main(), 100))
