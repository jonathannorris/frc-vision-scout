"""frames_same.py <match> [n]: on the PC. The frames the stages get, n places of the match, read with code/ and with code_test/: one hash each. For a change of how videos are read."""
import hashlib, os, subprocess, sys
from pathlib import Path
R = Path.home() / "frc-rematch"; m = sys.argv[1]; n = sys.argv[2] if len(sys.argv) > 2 else "40"
C = """import hashlib,sys,numpy as np
from frc_vision_scout.video import iter_frames, read_frame, match_video_info
m,n=sys.argv[1],int(sys.argv[2]); i=match_video_info(m); h=hashlib.sha256(); k=0
for a,f in iter_frames(m,step=7,start=600,stop=600+7*n): h.update(f.tobytes()); k+=1
for a in np.linspace(300,i['frames']-300,5).astype(int): h.update(read_frame(m,int(a)).tobytes())
print(k,'frames',{x:i[x] for x in ('width','height','frames','fps')},h.hexdigest()[:20])"""
for c in ("code", "code_test"):
    e = {**os.environ, "PYTHONPATH": str(R / c / "src"), "PYTHONDONTWRITEBYTECODE": "1", "FRC_OUT_DIR": str(R / "data/out"), "FRC_WORK_DIR": str(R / "data/work"), "FRC_NAS_DIR": str(next(Path.home().glob("nas/Backup")) / "FRC 2026 Match Videos")}
    r = subprocess.run([sys.executable, "-c", C, m, n], env=e, capture_output=True, text=True); print(m, c, r.stdout.strip() or r.stderr[-400:])
