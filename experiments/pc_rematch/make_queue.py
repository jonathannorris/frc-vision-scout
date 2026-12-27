"""make_queue.py <root> <event ...> | <root> plan.json [--matches m,...]: on the PC. queue.json and queue_page.json of the re-match in <root>.
plan.json: a list of queue entries ({"event": ..., "matches": [...], ...}, docs/season-queue.md) or {"events": [...], "env": {...}, "queue": {...}}.
A value in it that starts with ~/ is a place in the home folder."""
import json, sys
from pathlib import Path

H = Path.home(); R = H / "frc-rematch"; T = H / "frc-train"; N = H / "nas/Backup"; V = N / "FRC 2026 Match Videos"; TO = N / "FRC Match Tracker Data/rematch_20261223"
NAMES = {"2026ontor": "Humber (Toronto)", "2026onosh": "Durham (Oshawa)", "2026onosh-more": "Durham (Oshawa), 24 further matches", "2026ontor-more": "Humber (Toronto), 3 further matches", "2026iscmp-try": "Israel District Championship, trial of 3 matches", "2026iscmp": "Israel District Championship", "2026casnf": "San Francisco", "2026casnv": "Silicon Valley", "2026onham": "McMaster (Hamilton)", "2026onnob": "North Bay", "2026onwat": "Waterloo", "2026onbar": "Georgian (Barrie)",
         "2026onwin": "Windsor", "2026onwel": "Niagara", "2026oncmp1": "Ontario provincials, Science division", "2026oncmp2": "Ontario provincials, Technology division",
         "2026oncmp": "Ontario provincials, finals", "2026cahal": "Half Moon Bay", "2026nccab": "Cabarrus", "2026utwv": "Utah", "2026micmp1": "Michigan, DTE division", "2026micmp2": "Michigan, Consumers Energy division", "2026micmp3": "Michigan, Hemlock division", "2026micmp4": "Michigan, Aptiv division", "2026incmp": "Indiana", "2026capin": "Pinnacles", "2026caclv": "Central Valley", "2026casac": "Sacramento", "2026ncash": "UNC Asheville",
         **{f"2026{k}": f"{v} Division (Houston)" for k, v in dict(arc="Archimedes", mil="Milstein", gal="Galileo", hop="Hopper", joh="Johnson", new="Newton", dal="Daly", cur="Curie").items()}, "2026cmptx": "Einstein (Houston)"}
NEW = ("2026caclv", "2026casac", "2026ncash", "2026casnf", "2026casnv", "2026iscmp", "2026incmp", "2026wicmp",
       "2026utwv", "2026micmp1", "2026micmp2", "2026micmp3", "2026micmp4", "2026mrcmp", "2026flta", "2026nytr", "2026txcmp1", "2026txcmp2", "2026tuak2", "2026njski", "2026mifen")      # never on the site before this run; add each further new event
ENV = {"PATH": f"{T}/identity/venv/bin:/usr/local/bin:/usr/bin:/bin", "VIRTUAL_ENV": f"{T}/identity/venv", "PYTHONPATH": f"{R}/code/src",
       "OMP_NUM_THREADS": 2, "MKL_NUM_THREADS": 2, "OPENBLAS_NUM_THREADS": 2, "YOLO_OFFLINE": 1, "HF_HOME": f"{T}/identity/hf", "HF_HUB_OFFLINE": 1,
       "TRANSFORMERS_OFFLINE": 1, "USE_HUB_KERNELS": "NO", "FRC_NAS_DIR": f"{V}", "FRC_MATCHER_MODEL": f"{R}/models/v2_a", "FRC_MATCHER_CKPT": "ckpt_step001000_raw.pt",
       "FRC_MATCHER_GATE": f"{R}/models/gate_model.npz", "FRC_MATCHER_BASE_LIBRARY": f"{R}/models/base_empty",
       "FRC_IDENTITY_ADAPTER": f"{R}/models/ft_legible_r8_ckpt_step003200.pt", "FRC_IDENTITY_ENDVIEW": 1, "FRC_IDENTITY_MARGIN": 10,
       # the fuel split, all cameras and the headings are the code's defaults since 177fe1f
       "FRC_KEEP_SIGHTINGS": 1, "FRC_STAGE_LIMIT": 4}


def main(root: str, *what: str) -> None:
    r = Path(root).expanduser(); trial = r != R; plan = {}
    if "--matches" in what:
        ms = what[what.index("--matches") + 1].split(","); events = [{"event": e, "matches": [m for m in ms if m.startswith(e + "_")]} for e in dict.fromkeys(m.split("_")[0] for m in ms)]
    elif what and what[0].endswith(".json"):
        plan = json.loads(Path(what[0]).read_text().replace('"~/', f'"{H}/')); plan = plan if isinstance(plan, dict) else {"events": plan}; events = plan["events"]
    else:
        events = [{"event": e} for e in what]
    out = []
    for e in events:
        sd = R / "seeds" / (e.get("run") or e["event"])      # further matches of an event are a run of their own
        have = sorted(p.name for p in sd.iterdir()) if sd.exists() else []
        e = {"matches": have, "seed_from": f"{sd}", "seed_until": "cameras", "overlap_group": 5, "pack": not trial, **e}
        if not e["matches"] or set(e["matches"]) - set(have): raise SystemExit(f"{e['event']}: no seeds for {sorted(set(e['matches']) - set(have))[:5] or 'it'}")
        out.append(e)
    if not out: raise SystemExit("no events given")
    q = {"python": f"{T}/identity/venv/bin/python", "env": {**ENV, **plan.get("env", {})}, "need_path": f"{V}/manifest_all.csv", "overlap": True, "gpu_pause_s": 20, "min_free_gb": 30.0,
         "packs_to": f"{TO}/packs", "pack_direct": True, **plan.get("queue", {}), "events": out}
    m = r / "data/work/models"
    if trial and not m.exists(): m.parent.mkdir(parents=True, exist_ok=True); m.symlink_to(R / "data/work/models")
    (r / "queue.json").write_text(json.dumps(q, indent=1))
    if not trial:
        was = json.loads((r / "queue_page.json").read_text()).get("site", {}) if (r / "queue_page.json").exists() else {}      # events published since stay so
        (r / "queue_page.json").write_text(json.dumps({"path": f"{V}/REMATCH.md", "downloads": False, "title": "Final run of all matches: the home PC's share", "names": NAMES,
            "site": {**{e["event"]: "older" for e in out if e["event"] not in NEW}, **{k: v for k, v in was.items() if v == "new"}}, "paused": "The run is paused. It goes on where it stopped.",
            "notes": ["Everything is computed again from the videos. Only the camera setups and the corrections entered by hand are kept."]}, indent=1))
    print("queue.json:", ", ".join(f"{e.get('run') or e['event']} {len(e['matches'])}" for e in out), "=", sum(len(e["matches"]) for e in out), "matches")


if __name__ == "__main__":
    main(*sys.argv[1:])
