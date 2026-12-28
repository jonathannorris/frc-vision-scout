"""r2_fetch.py <event> "<name>" <listing.json> [match ...]: on the Mac. Videos of an event from R2 (read only, through wrangler) to the NAS: "FRC Match Tracker Data/videos_r2_2026/<event> - <name>/".
listing.json: [[file name, bytes, last modified], ...] from the Cloudflare tool. One at a time through a temporary file: size as listed, ffprobe (length 150 to 480 s, picture size, rate), copied under
another name, compared by sha256, then renamed; only then the temporary file goes. Files on the NAS with the right size are skipped; nothing there is ever replaced. manifest.csv grows by a line each.
Keeps 30 GB free on the disk of the temporary files, 4 GB on the Mac's own disk and 100 GB on the NAS."""
import csv, hashlib, json, os, shutil, subprocess, sys, time
from pathlib import Path

B, TMP, NAS = "frc-match-tracker-data", Path(__file__).resolve().parent.parent / "tmp", Path(os.environ.get("FRC_SHARE_DIR") or Path.home() / "nas/Backup") / "FRC Match Tracker Data"
ev, name, L, only = sys.argv[1], sys.argv[2], json.loads(Path(sys.argv[3]).read_text()), set(sys.argv[4:]); assert NAS.is_dir(), "the NAS is not mounted"
D = NAS / "videos_r2_2026" / (f"{ev} - {name}" if name else ev); D.mkdir(parents=True, exist_ok=True); man = D / "manifest.csv"; F = ["file", "bytes", "seconds", "width", "height", "fps", "codec", "sha256", "r2_modified", "fetched", "note"]
sha = lambda p: hashlib.file_digest(open(p, "rb"), "sha256").hexdigest(); free = lambda p: shutil.disk_usage(p).free / 1e9; done = bad = 0      # noqa: E731,E702
rec = Path(sys.argv[3]).parent / f"season_{ev}.json"; SHA = {v["key"]: v["sha256"] for v in json.loads(rec.read_text())["verified"]} if rec.exists() else {}      # the downloader's own checksums
for f, size, mod in L:
    m = f.rsplit(".", 1)[0]; dst = D / f
    if only and m not in only or ev != "extra-videos" and not m.startswith(ev + "_"): continue
    if dst.exists():
        if dst.stat().st_size != size: print("DIFFERENT SIZE on the NAS, left alone:", f); bad += 1
        continue
    while min(free(TMP) - 30, free("/") - 4, free(NAS) - 100) < 1: print("disk full: waiting", flush=True); time.sleep(300)
    t = TMP / f; r = subprocess.run(["wrangler", "r2", "object", "get", f"{B}/frc-2026/{ev}/{f}", "--remote", "--file", str(t)], capture_output=True, text=True, cwd=TMP)
    if r.returncode or not t.exists() or t.stat().st_size != size: print("NOT FETCHED", f, r.returncode, t.stat().st_size if t.exists() else None, size, r.stderr[-200:]); bad += 1; continue
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name,width,height,avg_frame_rate:format=duration", "-of", "json", str(t)], capture_output=True, text=True).stdout or "{}")
    try: s = j["streams"][0]; sec = float(j["format"]["duration"]); a, b = map(int, s["avg_frame_rate"].split("/")); fps = round(a / b, 3)
    except (KeyError, IndexError, ValueError, ZeroDivisionError): print("UNREADABLE", f); bad += 1; continue
    note = " ".join((["length"] if not 150 <= sec <= 480 else []) + (["not 1080p"] if (s["width"], s["height"]) != (1920, 1080) else [])); h = sha(t)
    if SHA.get(m, h) != h: print("NOT THE DOWNLOADER'S FILE", f); bad += 1; continue
    part = D / f".{f}.part"
    shutil.copyfile(t, part)
    if sha(part) != h: print("COPY DIFFERS", f); bad += 1; continue
    new = not man.exists(); done += 1
    with open(man, "a", newline="") as fh:
        w = csv.writer(fh); w.writerow(F) if new else None; w.writerow([f, size, round(sec, 1), s["width"], s["height"], fps, s["codec_name"], h, mod, time.strftime("%F %T"), note])
    os.replace(part, dst); t.unlink()      # after its line: a file that is there is not fetched again, one that is not is left out of manifest_all.csv
    print(m, round(sec), "s", f"{s['width']}x{s['height']}", fps, note, flush=True)
print(ev, done, "fetched,", bad, "not;", len([x for x in D.iterdir() if x.suffix in (".mp4", ".webm", ".mkv")]), "on the NAS")
