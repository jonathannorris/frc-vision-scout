"""ball_area.py <out folder> ...: from the camera fits alone, the ball area the shots stage works out and the cap it then takes (shots_detect.auto_area_info). Reads only."""
import os,sys,glob,statistics as S,subprocess
if len(sys.argv)==2:
    os.environ["FRC_OUT_DIR"]=os.path.abspath(sys.argv[1])
    from frc_vision_scout import shots_detect as D
    M=[p.split("/")[-2] for p in glob.glob(sys.argv[1]+"/2026*/calibration.json")]; a=[D.auto_area_info(m) for m in M]; b=[x["ball_area_px"] for x in a if x.get("ball_area_px")]
    print(sys.argv[1],len(b),"ball px",min(b),S.median(b),max(b),"cap",sorted({x["cap"] for x in a}))
else:
    for v in sys.argv[1:]: subprocess.run([sys.executable,__file__,v])
