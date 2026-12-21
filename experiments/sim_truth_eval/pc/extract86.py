"""extract86.py: copy the pipeline input (broadcast.mp4) and the small truth files of each simulated package out of
experiment 83 s zip copies (read only; SHA-256 checked against PACKAGES.md beforehand) into experiment 86 s folder,
under simulated match keys of their own. Each extracted file is checked against the zip s own SHA256SUMS."""
import hashlib, json, sys, zipfile
from pathlib import Path
X = Path("/home/deck/exp86_sim_truth_eval")
Z = Path("/home/deck/exp83_detector_prep/sim/zips")
KEYS = {"2026onham_qm47": "2026simham_qm47", "2026onnob_qm2": "2026simnob_qm2", "2026ontor_qm48": "2026simtor_qm48",
        "2026onosh_qm55": "2026simosh_qm55", "2026onwat_qm10": "2026simwat_qm10", "2026onwin_qm61": "2026simwin_qm61",
        "2026onbar_qm46": "2026simbar_qm46", "2026onwel_qm7": "2026simwel_qm7", "2026oncmp1_qm60": "2026simcmp1_qm60",
        "2026oncmp_f1m1": "2026simcmp_f1m1", "2026dal_qm45": "2026simdal_qm45", "2026cmptx_sf5m1": "2026simcmptx_sf5m1"}
SMALL = ("positions_truth.json", "scoring_truth.json", "README.txt", "views/index.json", "views/counts.json",
         "ends/index.json", "alliance/index.json", "masks/index.json", "matcher/index.json", "matcher/review.json")
out = {}
for real, sim in KEYS.items():
    z = zipfile.ZipFile(Z / f"{real}_synthetic.zip")
    top = f"{real}_synthetic/"
    sums = {}
    for line in z.read(top + "SHA256SUMS").decode().splitlines():
        h, _, name = line.partition("  ")
        sums[name.lstrip("./")] = h
    names = set(z.namelist())
    todo = [("broadcast.mp4", X / "videos" / f"{sim}.mp4")] + [(s, X / "truth" / sim / s.replace("/", "__")) for s in SMALL if top + s in names]
    rec = {}
    for name, dst in todo:
        dst.parent.mkdir(parents=True, exist_ok=True)
        h = hashlib.sha256()
        with z.open(top + name) as src, open(dst, "wb") as fh:
            while True:
                b = src.read(1 << 20)
                if not b: break
                h.update(b); fh.write(b)
        ok = sums.get(name) == h.hexdigest()
        rec[name] = {"bytes": dst.stat().st_size, "sha256_ok": ok}
        if not ok: print("CHECKSUM MISMATCH", real, name, file=sys.stderr)
    out[sim] = {"package": real, "files": rec}
    print(sim, {k: v["sha256_ok"] for k, v in rec.items()}, flush=True)
(X / "truth" / "extract_manifest.json").write_text(json.dumps(out, indent=1))
