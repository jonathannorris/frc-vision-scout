"""remote.py: the Mac's side of a match run on rented machines. State per machine in <work>/machines/<label>.json.

  remote.py --work DIR offers [--gpus "RTX 5070 Ti,RTX 5080"]          free: live offers that fit this job
  remote.py --work DIR rent LABEL OFFER --minutes 120                  creates it and starts the guard that destroys it after that time
  remote.py --work DIR send LABEL PATH[:NAME] ...                      a file or folder to /root/fvs/NAME (tar through ssh), then compared
  remote.py --work DIR videos LABEL lanes.json                         the videos of those lanes from the NAS, 8 at a time, then compared by size
  remote.py --work DIR ssh LABEL "command"                             one command
  remote.py --work DIR bring LABEL REMOTE LOCAL [--no-pictures]        a folder from /root/fvs, then every file compared by sha256
  remote.py --work DIR destroy LABEL                                   and check that it is gone; prints hours and dollars

No key, token or password is ever sent: the machine gets files from here and fetches only public packages and models.
"""
import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

KEY = str(Path.home() / ".ssh/vast_ed25519")
IMAGE = "pytorch/pytorch:2.6.0-cuda12.4-cudnn9-runtime"      # on most hosts already; the venv brings its own torch
NAS = Path(os.environ.get("FRC_SHARE_DIR") or Path.home() / "nas/Backup") / "FRC 2026 Match Videos"
QUERY = ("num_gpus=1 verified=true rentable=true reliability>0.97 direct_port_count>=1 inet_down>=500 cuda_max_good>=13.2 "
         "disk_space>=60 gpu_ram>=15 cpu_ram>=30")
QUERY_NO_CARD = "num_gpus=1 verified=true rentable=true reliability>0.97 direct_port_count>=1 inet_down>=400 disk_space>=60 cpu_ram>=30"      # score bars and camera fits: any card, it is not used


def vast(*a: str) -> str:
    r = subprocess.run(["vastai", *a], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"vastai {a[0]} {a[1] if len(a) > 1 else ''}: {(r.stderr or r.stdout)[-400:]}")
    return r.stdout


def ram_gb(o: dict) -> float:
    return o["cpu_ram"] / 1000 * min(1.0, o["cpu_cores_effective"] / max(o.get("cpu_cores") or 1, 1))


def offers(a) -> None:
    rows = [o for o in json.loads(vast("search", "offers", QUERY, "--limit", "3000", "--raw"))
            if (o.get("cpu_cores_effective") or 0) >= a.cores and o["dph_total"] <= a.max_price
            and (not a.gpus or o["gpu_name"] in [g.strip() for g in a.gpus.split(",")])]
    for o in sorted(rows, key=lambda o: o["dph_total"])[:a.top]:
        print(f"{o['id']} {o['gpu_name']:<13} ${o['dph_total']:.3f}/h  {(o.get('cpu_name') or '')[:30]:<30} {o['cpu_cores_effective']:.0f} threads "
              f"{o.get('cpu_ghz') or 0:.1f} GHz  {ram_gb(o):.0f} GB  down {o['inet_down']:.0f} up {o['inet_up']:.0f} Mbit/s  "
              f"traffic ${o.get('internet_down_cost_per_tb') or 0:.0f}/{o.get('internet_up_cost_per_tb') or 0:.0f} per TB  CUDA {o['cuda_max_good']}  {o.get('geolocation')}")


class Box:
    def __init__(self, work: Path, label: str):
        self.f = work / "machines" / f"{label}.json"
        self.label, self.d = label, json.loads(self.f.read_text()) if self.f.exists() else {}

    def save(self, **kw) -> None:
        self.d.update(kw)
        self.f.parent.mkdir(parents=True, exist_ok=True)
        self.f.write_text(json.dumps(self.d, indent=1))

    def ssh(self) -> list[str]:
        return ["ssh", "-i", KEY, "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes", "-o", "LogLevel=ERROR", "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=15",
                "-o", f"UserKnownHostsFile={self.f.parent / 'known_hosts'}", "-o", "ServerAliveInterval=30", "-p", str(self.d["port"]), f"root@{self.d['host']}"]

    def run(self, cmd: str, **kw) -> subprocess.CompletedProcess:
        return subprocess.run([*self.ssh(), cmd], capture_output=True, text=True, stdin=subprocess.DEVNULL, **kw)


def rent(a, b: Box) -> None:
    if b.d.get("id") and not b.d.get("gone"):
        sys.exit(f"{b.label} exists already: {b.d['id']}")
    o = next((o for o in json.loads(vast("search", "offers", f"{QUERY_NO_CARD if a.no_card else QUERY} ask_contract_id={a.offer}", "--raw")) if o["id"] == a.offer), None)
    if o is None:
        sys.exit("that offer is gone or does not fit (verified, on demand, driver, memory)")
    r = json.loads(vast("create", "instance", str(a.offer), "--image", IMAGE, "--env", "-e NVIDIA_DRIVER_CAPABILITIES=all",
                        "--disk", str(a.disk), "--ssh", "--direct", "--label", b.label, "--raw"))
    i = r.get("new_contract")
    if not i:
        sys.exit(f"not created ({r}); look at `vastai show instances` for a stray one")
    # the guard first: it destroys the machine even when this session is gone (not when the Mac is off)
    g = subprocess.Popen(["nohup", "caffeinate", "-i", "sh", "-c", f"sleep {int(a.minutes * 60)}; vastai destroy instance {i} -y"],
                         stdout=open(b.f.parent / f"guard-{i}.log", "w") if b.f.parent.exists() else subprocess.DEVNULL,
                         stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    b.d = {}
    b.save(id=i, offer=a.offer, gpu=o["gpu_name"], cpu=o.get("cpu_name"), threads=o["cpu_cores_effective"], ram_gb=round(ram_gb(o)), dph=o["dph_total"],
           place=o.get("geolocation"), down_per_tb=o.get("internet_down_cost_per_tb"), up_per_tb=o.get("internet_up_cost_per_tb"),
           started=time.time(), deadline=time.time() + a.minutes * 60, guard_pid=g.pid)
    print(f"{b.label}: instance {i}, {o['gpu_name']}, ${o['dph_total']:.3f}/h, destroyed at the latest {time.strftime('%H:%M', time.localtime(b.d['deadline']))}")
    for _ in range(48):                                   # 8 minutes, then another offer
        s = json.loads(vast("show", "instance", str(i), "--raw"))
        if s.get("actual_status") == "running":
            u = re.search(r"root@([^:]+):(\d+)", vast("ssh-url", str(i)))
            b.save(host=u[1], port=int(u[2]), dph=s.get("dph_total") or b.d["dph"])      # now with the disk
            if b.run("mkdir -p /root/fvs; touch /root/.no_auto_tmux; echo up").stdout.strip().endswith("up"):
                b.save(up=time.time())
                print(f"up after {time.time() - b.d['started']:.0f} s: {b.d['host']}:{b.d['port']}")
                return
        time.sleep(10)
    destroy(a, b)
    sys.exit("no ssh within 8 minutes: destroyed, take another offer")


def put(b: Box, src: Path, name: str) -> float:
    """src (file or folder) to /root/fvs/<name>, whole; returns MB/s."""
    t0, dst = time.time(), f"/root/fvs/{name}"
    size = sum(f.stat().st_size for f in ([src] if src.is_file() else src.rglob("*")) if f.is_file())
    if src.is_file():
        q = shlex.quote(dst)
        cmd = f"mkdir -p $(dirname {q}) && cat > {q}.part && mv {q}.part {q}"
        p = subprocess.run([*b.ssh(), cmd], stdin=open(src, "rb"))
        ok = p.returncode == 0 and b.run(f"stat -c %s {q}").stdout.strip() == str(size)
    else:
        t = subprocess.Popen(["tar", "--no-mac-metadata", "--no-xattrs", "-C", str(src), "-cf", "-", "."], stdout=subprocess.PIPE)
        p = subprocess.run([*b.ssh(), f"mkdir -p {shlex.quote(dst)} && tar --no-same-owner -C {shlex.quote(dst)} -xf -"], stdin=t.stdout)
        ok = t.wait() == 0 and p.returncode == 0
    if not ok:
        raise RuntimeError(f"{src} did not arrive whole")
    return size / 1e6 / (time.time() - t0)


def videos(a, b: Box) -> None:
    ms = [m for lane in json.loads(Path(a.lanes).read_text())["lanes"] for e in lane["events"] for m in e["matches"]]
    todo = []
    for m in dict.fromkeys(ms):
        d = next(d for d in sorted(a.root.iterdir()) if d.name.split(" - ")[0] == m.split("_")[0])
        todo.append(next(d / f"{m}{x}" for x in (".webm", ".mp4", ".mkv", ".mov") if (d / f"{m}{x}").exists()))
    have = dict(x.split(" ", 1)[::-1] for x in b.run("cd /root/fvs/videos 2>/dev/null && find . -type f -printf '%s %P\\n'").stdout.splitlines())
    todo = [p for p in todo if have.get(f"{p.parent.name.split(' - ')[0]}/{p.name}") != str(p.stat().st_size)]
    t0, n = time.time(), sum(p.stat().st_size for p in todo)
    with ThreadPoolExecutor(a.streams) as ex:
        list(ex.map(lambda p: put(b, p, f"videos/{p.parent.name.split(' - ')[0]}/{p.name}"), todo))
    s = time.time() - t0
    print(f"{len(todo)} of {len(ms)} videos sent, {n / 1e6:.0f} MB in {s:.0f} s ({n * 8 / 1e6 / max(s, 1e-9):.0f} Mbit/s)")


def bring(a, b: Box) -> None:
    to = Path(a.local)
    to.mkdir(parents=True, exist_ok=True)
    ex = "-name '*.png' -o -name '*.jpg'" if a.no_pictures else "-name '.*.tmp'"
    lst = f"cd /root/fvs/{shlex.quote(a.remote)} && find . -type f ! \\( {ex} \\) ! -path './tmp/*' ! -path '*/tmp/*' ! -name '*.pt'"
    t0 = time.time()
    p = subprocess.Popen([*b.ssh(), f"{lst} -print0 | tar --null -czf - -T -"], stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
    t = subprocess.run(["tar", "-xzf", "-", "-C", str(to)], stdin=p.stdout)
    if p.wait() or t.returncode:
        sys.exit("bringing back failed")
    r = b.run(f"{lst} -print0 | xargs -0 sha256sum")
    (to / "SHA256").write_text(r.stdout)
    c = subprocess.run(["shasum", "-a", "256", "-c", "--quiet", "SHA256"], cwd=to, capture_output=True, text=True)
    n = len(r.stdout.splitlines())
    if r.returncode or c.returncode or not n:         # a list that broke off compares only its first part
        sys.exit(f"NOT the same: {(r.stderr + c.stdout + c.stderr)[:600]}")
    print(f"{n} files home and compared, {time.time() - t0:.0f} s")


def destroy(a, b: Box) -> None:
    i = b.d["id"]
    vast("destroy", "instance", str(i), "-y")
    time.sleep(4)
    if any(x["id"] == i for x in json.loads(vast("show", "instances", "--raw"))):
        sys.exit(f"{i} IS STILL THERE")
    b.save(gone=time.time())
    h = (b.d["gone"] - b.d["started"]) / 3600
    subprocess.run(["pkill", "-f", f"vastai destroy instance {i} -y"], capture_output=True)      # this machine's guard only
    print(f"{b.label} ({i}) is gone. {h:.2f} h x ${b.d['dph']:.3f} = ${h * b.d['dph']:.2f} without traffic")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", type=Path, required=True)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("offers")
    p.add_argument("--gpus", default="")
    p.add_argument("--cores", type=float, default=12)
    p.add_argument("--max-price", type=float, default=0.7)
    p.add_argument("--top", type=int, default=40)
    for c in ("rent", "send", "videos", "ssh", "bring", "destroy"):
        sub.add_parser(c).add_argument("label")
    x = sub.choices
    x["rent"].add_argument("offer", type=int)
    x["rent"].add_argument("--minutes", type=float, required=True)
    x["rent"].add_argument("--disk", type=int, default=60)
    x["rent"].add_argument("--no-card", action="store_true", help="for work on the processor only: any card will do")
    x["send"].add_argument("paths", nargs="+")
    x["videos"].add_argument("lanes")
    x["videos"].add_argument("--streams", type=int, default=8)
    x["videos"].add_argument("--root", type=Path, default=NAS, help="folder with <event> or '<event> - <name>' folders")
    x["ssh"].add_argument("command")
    x["bring"].add_argument("remote")
    x["bring"].add_argument("local")
    x["bring"].add_argument("--no-pictures", action="store_true")
    a = ap.parse_args()
    if a.cmd == "offers":
        return offers(a)
    b = Box(a.work, a.label)
    if a.cmd == "send":
        for s in a.paths:
            src, _, name = s.partition(":")
            print(f"{src}: {put(b, Path(src), name or Path(src).name):.1f} MB/s")
    elif a.cmd == "ssh":
        sys.exit(subprocess.run([*b.ssh(), a.command], stdin=subprocess.DEVNULL).returncode)
    else:
        {"rent": rent, "videos": videos, "bring": bring, "destroy": destroy}[a.cmd](a, b)


if __name__ == "__main__":
    main()
