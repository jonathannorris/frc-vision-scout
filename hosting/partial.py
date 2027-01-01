"""Prepare a reviewed partial run in a separate directory. Never edit the archive."""
from datetime import datetime, timezone
from pathlib import Path
import argparse
import hashlib
import json
import os
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from frc_vision_scout.dashboard_export import withhold_doubtful, without_fuel

SLOTS = ('R1','R2','R3','B1','B2','B3')
NORMAL = {'2026mitry', '2026necmp2'}
TABLET = {'2026txfor_qm9':'B3', '2026txfor_qm10':'R2'}


def mask(meta, frames, seed):
    """Measure before editing. Preserve the original detection and estimate codes."""
    rows = {r['slot']:r for r in meta['tables']['robot_summary']}
    left,top,right,bottom = meta['field_view']
    fps = frames['fps']
    first = frames['tracks_f0']
    excluded = set()
    for a,b in (seed.get('season_review',{}).get('movement') or {}).get('exclude_seconds') or []:
        excluded.update(range(int(a*fps),int(b*fps)+1))
    report = {}
    for s in SLOTS:
        t = frames['tracks'][s]
        robot = meta['robots'][s]
        row = rows.get(s,{})
        info = report[s] = dict(share=row.get('detected_frac') or 0,
                                gap=row.get('longest_coasted_gap_s') or 0)
        lost = set()
        off = []
        for i,(u,v,y) in enumerate(zip(t['u'],t['v'],t['y'],strict=True)):
            if first+i in excluded or (meta['event_key']=='2026txfor' and y is not None and y>6.30):
                lost.add(i)
            if u is not None and v is not None and TABLET.get(meta['id'])==s and abs(u-550)<24 and abs(v-600)<23:
                lost.add(i)
            outside = u is not None and v is not None and not (left<=u<right and top<=v<bottom)
            if outside and t.get('pos_state',t['status'])[i]!='v':
                off.append(i)
            elif off:
                if len(off)>fps: lost.update(off)
                off=[]
        if len(off)>fps: lost.update(off)
        auto = ((meta.get('auto') or {}).get('robots') or {}).get(s,{})
        start = auto.get('start') or {}
        if start and (start.get('other_half') or start.get('x') is None or
                      (meta['id'], str(robot.get('team'))) in {('2026micmp_sf2m1','2586'),('2026micmp_f1m1','7197')} or
                      meta['events']['match_start']-first in lost):
            auto['start']=dict(x=None,y=None,status='-',lane=None,depth_m=None,zone=None)
            info['start_removed']=True
        if not lost: continue
        info['masked']=len(lost)
        views = [j for j,c in enumerate(t.get('pos_state','')) if c=='v']
        for key,col in list(t.items()):
            if key in ('pos_view','pos_vbox'):
                values=[v for j,v in zip(views,col,strict=True) if j not in lost]
                t[key]=''.join(values) if isinstance(col,str) else values
            elif isinstance(col,str):
                t[key]=''.join('-' if i in lost else c for i,c in enumerate(col))
            else:
                for i in lost: col[i]=None
        for parent in (robot,auto):
            p=parent.get('path')
            if not p: continue
            status=list(p['status'])
            for j in range(len(status)):
                i=p['f0']+j*p['step']-first
                if i in lost:
                    p['x'][j]=p['y'][j]=None
                    status[j]='-'
            p['status']=''.join(status)
        heat=robot.get('heat')
        if heat:
            grid=[0]*len(heat['frames'])
            for x,y in zip(t['x'],t['y']):
                if x is not None and y is not None:
                    ix=max(0,min(int(x/heat['cell_m']),heat['nx']-1))
                    iy=max(0,min(int(y/heat['cell_m']),heat['ny']-1))
                    grid[iy*heat['nx']+ix]+=1
            heat['frames']=grid
        robot['zone_seconds_by_period']={}
        scout=next((r for r in meta['tables']['scouting_summary'] if r['slot']==s),{})
        for r in (row,auto,scout):
            for k in r:
                if k.startswith(('distance','s_','auto_s_','teleop_s_')) or k in ('furthest','end','mean_speed_mps','p95_speed_mps'):
                    r[k]=None
        for k in ('zones','bursts'):
            if k in auto: auto[k]=[]
    return report


def withhold(meta,fr,row):
    """Use the scan.py total and human-player checks and the normal missing-data fields."""
    slots=row['slots']
    bad={}
    for a in ('red','blue'):
        n=row['counter'].get(a)
        total=row['official'].get(a)
        if n is None or total is None or not -25<=n-total<=1:
            bad[a]='counter outside tolerance'
    # A high share triggers review. The actual cap is two fuel per observed throw.
    for a,h in row.get('human',{}).items():
        if h.get('balls_est',0)>2*h['detected_hp_hub_launches']:
            bad[a]='human player limit exceeded'
    low={s for s,v in slots.items() if v['share']<.1 and not meta['robots'][s].get('absent')}
    for s in low:
        meta['robots'][s].update(doubtful=True,hidden=True,doubt_note='On the field, but mostly not recognised. Its numbers are left out.')
    if low:
        meta['tables']=withhold_doubtful(meta['tables'],low)
    if bad:
        tables=meta['tables']
        clean=without_fuel(tables,{a:{'auto_ok':False} for a in bad})
        clean['alliance_fuel']=tables['alliance_fuel']
        meta['tables']=clean
    hidden=low|{s for s,r in meta['robots'].items() if r['alliance'] in bad}
    for s in hidden:
        fr['fuel'][s]=[[0,None]]
        fr['shooting'][s]='-'*len(fr['shooting'][s])
        auto=((meta.get('auto') or {}).get('robots') or {}).get(s)
        if auto:
            auto.update(fuel=None,launches=[],launches_false=[],bursts=[])
            if s in low:
                auto.update(has_track=False,distance_m=None,end=None,furthest=None,zones=[])
    for key in ('robot_launches','shots_summary','robot_fuel','scouting_summary'):
        for r in meta['tables'].get(key,[]):
            if r.get('slot') in hidden:
                for k in r:
                    if k.startswith(('shots','launch','attempt','passes','grade','confidence','hub_launch','seconds_shooting','wasted_hub','after_buzzer','notes')): r[k]=None
    launches=fr.get('launches')
    if launches and hidden:
        i=launches['fields'].index('slot')
        launches['rows']=[v for v in launches['rows'] if v[i] not in hidden]
    meta['video']=None
    meta['exported_at']=datetime.now(timezone.utc).isoformat(timespec='seconds')
    long=any(v['gap']>=10 or v.get('masked',0)>=10*fr['fps'] for v in slots.values())
    normal=meta['event_key'] in NORMAL
    if bad:
        note="Some robot scores are left out because we couldn't verify the fuel counts."
    elif low or any(r.get('doubtful') for r in meta['robots'].values()):
        note="A robot was hard to follow, so its numbers are left out."
    elif long or not normal or any(v.get('masked') for v in slots.values()):
        note="Part of the field is hard to see. Some robot paths are estimated or have gaps."
    elif any(v.get('start_removed') for v in slots.values()):
        note="Some starting positions are unclear and have been left out."
    else:
        note=None
    if note:
        meta['partial']=dict(reason='fuel' if bad else 'view',note=note)
        if normal: meta['partial']['count']=True
    scores=[r['slot'] for r in meta['tables']['scouting_summary'] if r.get('total_fuel_est') is not None]
    row.update(scoring=bool(scores), scoring_slots=scores, excluded_alliances=bad,
               removed=sorted(hidden), label=(meta.get('partial') or {}).get('reason'), counts=normal)


def convert(root,policy,out):
    run=root.name
    event=run.split('-')[0]
    if event in {'2026inmis','2026sccha'}: raise ValueError('await replacement run')
    if run not in {l.split()[0] for l in policy.read_text().splitlines() if l.startswith('2026')}:
        raise ValueError('run not listed')
    out.mkdir(parents=True,exist_ok=False)
    checks=[]
    original = {}
    for line in (root/'SHA256').read_text().splitlines():
        digest, name = line.split(None,1)
        original[name.lstrip('*').removeprefix('./')] = digest

    def load(path):
        raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=original[str(path.relative_to(root))]:
            raise ValueError('archive checksum')
        return json.loads(raw)

    with (out/'audit.jsonl').open('w') as audit:
        for p in sorted((root/'staged'/run).glob('*/meta.json')):
            if os.environ.get('TMPDIR') and (Path(os.environ['TMPDIR']).parent/'MAC_STOP').exists():
                raise SystemExit('MAC_STOP')
            mid=p.parent.name
            row=dict(match=mid,scoring=False,removed=[])
            try:
                m=load(p)
                f=load(p.parent/'frames.json')
                seed=load(root/'data/out'/mid/'match.json')
                if not (m['id']==mid==f['id'] and m['event_key']==event and mid.startswith(event+'_')):
                    raise ValueError('wrong match')
                if mid in ('2026mxto_qm6','2026mitry_qm62','2026mitry_sf1m1','2026txfor_sf5m1','2026necmp1_qm14','2026necmp1_qm15','2026necmp1_qm44','2026necmp1_qm40') or mid in {f'2026necmp2_qm{v}' for v in (1,2,6,7,8,9,10,11,12,57)}:
                    raise ValueError('excluded by review')
                row['counter']={r['alliance']:r['counter_balls'] for r in m['tables']['alliance_fuel'] if r['period']=='total'}
                row['official']={a:v['auto']+v['teleop'] for a,v in m['official'].items() if a in ('red','blue') and v and v.get('auto') is not None and v.get('teleop') is not None}
                hp=load(root/'data/out'/mid/'fuel_report.json').get('human_player') or {}
                row['human']={a:{k:h[k] for k in ('balls_est','detected_hp_hub_launches')} for a,h in hp.items() if isinstance(h,dict) and 'detected_hp_hub_launches' in h}
                row['slots']=mask(m,f,seed)
                shares=[v['share'] for v in row['slots'].values()]
                row['seen']=sum(shares)/6
                row['reason']='two below 10%' if sum(x<.1 for x in shares)>=2 else 'below half' if row['seen']<.5 else ''
                if not row['reason']:
                    withhold(m,f,row)
            except (KeyError,TypeError,ValueError,IndexError,OSError) as err:
                row['reason']='review '+str(err)[:100]
            if not row['reason']:
                dest=out/'staged'/run/mid
                dest.mkdir(parents=True)
                row['sha256']={}
                for name,data in [('meta',m),('frames',f)]:
                    path=dest/(name+'.json')
                    raw=json.dumps(data,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()
                    path.write_bytes(raw)
                    row['sha256'][path.name]=hashlib.sha256(raw).hexdigest()
                    checks.append(f'{hashlib.sha256(raw).hexdigest()}  {path.relative_to(out)}\n')
            print(json.dumps(row),file=audit,flush=True)
    (out/'SHA256').write_text(''.join(checks))
    print(run,len(checks)//2,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ('archive','policy','output'):
        parser.add_argument(arg,type=Path)
    args=parser.parse_args()
    convert(args.archive,args.policy,args.output)
