"""Release only expendable colour PNGs after checks, keeping trial videos and logs."""
import sys,re,os,subprocess as sp,json
from pathlib import Path
W=Path(os.environ['W'])
key,mode,*tags=sys.argv[1:]
def need(true,what):      # not assert: python -O leaves those out and the pictures would go unchecked
    if not true:raise SystemExit(f'nothing more removed: {what}')
job={'wat':'2026onwat_qm10_v5','bar':'2026onbar_qm46_v4'}[key]
need(mode in ('remote','both','local'),mode)
dirs=[]
for tag in tags:
    need(re.fullmatch('[a-z0-9]+',tag),tag)
    dest=W/'pull'/key/tag
    m=json.loads((dest/'meta.json').read_bytes())
    need('CYCLES:OPTIX' in m['device'] and 1<=m['parts']<=5,f'{tag}: meta.json')
    out=W/'results'/f'{key}_{tag}'
    need(out.with_suffix('.json').exists() and out.with_suffix('.mp4').is_file(),f'{tag}: no result')
    need(len((dest/'rgb.txt').read_text().splitlines())>=m['n'],f'{tag}: too few pictures')
    if 'id_s' in m['avg']:need((W/'results'/f'{key}_{tag}_labels.json').is_file(),f'{tag}: no labels')
    for i in range(m['parts']):
        dirs.append(f'jobs/{job}/render_aa{key}{tag}p{i}')
    if mode in ('local','both'):
        for i in range(m['lo'],m['lo']+m['n']):
            (dest/f'beauty_{i:05d}.png').unlink(missing_ok=True)
if mode in ('remote','both'):
    sp.run(['ssh','frc-aa1','cd /root/blender && for d in '+' '.join(dirs)+'; do test -s "$d/timing.json" || exit 2; find "$d" -mindepth 2 -maxdepth 2 -type f -name "frame_[0-9]*.png" -delete; done; df -h .'],stdin=sp.DEVNULL,check=True)
