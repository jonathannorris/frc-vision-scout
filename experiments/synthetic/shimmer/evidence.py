"""Save the checked settings, GPU evidence, timings and label comparisons with the report."""
from pathlib import Path
import os,json,hashlib
W,D=(Path(os.environ[key]) for key in ('W','D'))
def read(p):
    return json.loads(p.read_bytes())
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
runs={}
for p in sorted((W/'pull').glob('*/*/meta.json')):
    d=p.parent
    run=d.parent.name+'_'+d.name
    m=read(p)
    workers=[]
    prefix='aa'+run.replace('_','')+'p'
    wall=(d/(prefix+'.wall')).read_text().split()
    assert wall[2]=='success'
    telemetry=(d/(prefix+'.gpu')).read_text().splitlines()
    frames=[]
    for i in range(m['parts']):
        f=d/f'{i}.json'
        t=read(f)
        indices=[r['index'] for r in t['frames']]
        frames.extend(indices)
        seq=t['sequence']
        assert seq['via']=='ba.render.sequence'
        assert seq['devices']==m['device'] and seq['devices'][0]=='CYCLES:OPTIX'
        assert t['engine']=='CYCLES' and t['device']=='GPU'
        assert json.loads(t['notes'][0])==json.loads(m['notes'][0])
        workers.append(dict(tag=t['tag'],first=indices[0],last=indices[-1],devices=seq['devices'],
                            via=seq['via'],timing_sha256=sha(f)))
    assert frames==list(range(m['lo'],m['lo']+m['n']))
    assert len((d/'rgb.txt').read_text().splitlines())>=m['n']
    runs[run]=dict(rendered=m['n'],wall_seconds=m['wall'],base_samples=m['samples'],
                   field_cycles=json.loads(m['notes'][0]),shutter=m['shutter'],
                   raster=m['raster_px'],border=m['border_px'],readback_notes=m['notes'][1:],
                   seconds_per_frame_inside_worker=m['avg'],workers=workers,
                   peak_card_mib=max(int(line.split(',')[1]) for line in telemetry),
                   rgb_list_sha256=sha(d/'rgb.txt'))
labels={p.stem:read(p) for pat in ('*_labels.json','*_vs_verify.json') for p in sorted((W/'results').glob(pat))}
review=D/'for_owner/Waterloo_Q10_shimmer.mp4'
out=dict(render_runs=runs,label_checks=labels,review_sha256=sha(review),
         review_test=(W/'clipcheck.log').read_text().splitlines())
(D/'EVIDENCE.json').write_text(json.dumps(out,indent=2)+'\n')
print(len(runs),'GPU trials',sum(len(t['workers']) for t in runs.values()),'workers',
      len(labels),'label comparisons',out['review_sha256'])
