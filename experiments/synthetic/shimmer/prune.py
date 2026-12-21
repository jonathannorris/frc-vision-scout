"""Release only expendable colour PNGs after checks, keeping trial videos and logs."""
import sys,re,os,subprocess as sp,json
from pathlib import Path
W=Path(os.environ['W'])
key,mode,*tags=sys.argv[1:]
job={'wat':'2026onwat_qm10_v5','bar':'2026onbar_qm46_v4'}[key]
assert mode in ('remote','both','local')
dirs=[]
for tag in tags:
    assert re.fullmatch('[a-z0-9]+',tag)
    dest=W/'pull'/key/tag
    m=json.loads((dest/'meta.json').read_bytes())
    assert 'CYCLES:OPTIX' in m['device'] and 1<=m['parts']<=5
    out=W/'results'/f'{key}_{tag}'
    assert out.with_suffix('.json').exists() and out.with_suffix('.mp4').is_file()
    assert len((dest/'rgb.txt').read_text().splitlines())>=m['n']
    if 'id_s' in m['avg']:assert (W/'results'/f'{key}_{tag}_labels.json').is_file()
    for i in range(m['parts']):
        dirs.append(f'jobs/{job}/render_aa{key}{tag}p{i}')
    if mode in ('local','both'):
        for i in range(m['lo'],m['lo']+m['n']):
            (dest/f'beauty_{i:05d}.png').unlink(missing_ok=True)
if mode in ('remote','both'):
    sp.run(['ssh','frc-aa1','cd /root/blender && for d in '+' '.join(dirs)+'; do test -s "$d/timing.json" || exit 2; find "$d" -mindepth 2 -maxdepth 2 -type f -name "frame_[0-9]*.png" -delete; done; df -h .'],stdin=sp.DEVNULL,check=True)
