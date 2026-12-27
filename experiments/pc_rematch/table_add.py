"""table_add.py <entries.json> <backup label>: adds no-show entries to the hand-entry table; the version before is kept."""
import ast,json,os,shutil,sys
from pathlib import Path
src=(Path(__file__).parent/"absent.py").read_text(); exec(ast.unparse(next(n for n in ast.parse(src).body if getattr(n,"name","")=="enter")))      # absent.py itself runs on the PC only
T=Path(os.environ.get("FVS_WORK") or Path(__file__).resolve().parents[2]/"data/work")/"exp91_season_queue_20261221/tables/hand_entries_959_matches.json"; b=T.with_name(f"hand_entries_959_matches_before_{sys.argv[2]}.json")
if b.exists(): sys.exit("backup exists")
shutil.copy2(T,b); t=json.loads(T.read_text()); raw=T.read_text(); ns=t["no_show_checks"]; doc=ns["2026oncmp2_qm12"]["_doc"]
for m,x in json.load(open(sys.argv[1])).items():
    x=x if isinstance(x,list) else [x]; ns[m]=enter(ns.get(m,{"_doc":doc,"absent":[]}),x)
ind=1 if raw.startswith("{\n \"") else 2 if raw.startswith("{\n  \"") else None
T.write_text(json.dumps(t,indent=ind,ensure_ascii="\\u" in raw)+("\n" if raw.endswith("\n") else "")); print(len(ns),"matches with an entry; backup",b.name)
