"""Produce bounded render requests for the same saved field scene."""
from pathlib import Path
import sys,json,os,math,re,shlex
W=Path(os.environ['W'])
def request(k,tag):
    p=dict(view_percentage=100,group_id=True,views=False,id=False)
    d=dict(denoising_use_gpu=True)
    cases={'control':{}, 'fixed':dict(use_animated_seed=False,seed=0),
        'animated':dict(use_animated_seed=True,seed=0),
        'wide':dict(filter_width=2.5), 'gauss':dict(pixel_filter_type='GAUSSIAN',filter_width=2.0),
        'fast':dict(denoising_prefilter='FAST'),'accurate':dict(denoising_prefilter='ACCURATE'),
        'prefnone':dict(denoising_prefilter='NONE'),
        'color':dict(denoising_input_passes='RGB'),'albedo':dict(denoising_input_passes='RGB_ALBEDO'),
        'normal':dict(denoising_input_passes='RGB_ALBEDO_NORMAL'),
        'optix':dict(denoiser='OPTIX'), 'oidn':dict(denoiser='OPENIMAGEDENOISE'),
        'adaptive':dict(use_adaptive_sampling=True,adaptive_threshold=.08,adaptive_min_samples=8)}
    if tag in ('verify','base8'):
        p.update(views=True,id=True,view_ids=True)
        if tag=='verify':p['field_aa']=dict(samples=16)
    elif tag in cases:
        d.update(cases[tag])
        if tag=='adaptive':p['samples']=64
    elif tag in ('s16','s32','s64','s24'):
        p['field_aa']=dict(samples=int(tag[1:]))
    elif tag in ('off8','off32','off64'):
        p.update(samples=int(tag[3:]),denoise=False)
    elif tag=='matte':
        p['test_matte']=True
    elif tag in ('x133','x150','x200'):
        j=json.loads((W/(k+'_finish.json')).read_bytes())
        orig=j['border_plan']
        pct={'x133':89,'x150':100,'x200':134}[tag]
        size=[j['camera']['pinhole'][name]*pct//100 for name in ('width','height')]
        edges=[f(a*size[i%2]/orig['raster_px'][i%2]) for i,(a,f) in enumerate(zip(orig['border_px'],[math.floor]*2+[math.ceil]*2))]
        p.update(percentage=pct,border_px=edges)
    else:
        raise ValueError(tag)
    p.update(cycles=d)
    return p

def command(k,tag,parameters,lo,n,parts):
    assert k in ('wat','bar') and 1740<=lo<lo+n<=2040 and 1<=parts<=5 and re.fullmatch('[a-z0-9]+',tag)
    job={'wat':'2026onwat_qm10_v5','bar':'2026onbar_qm46_v4'}[k]
    prefix='aa'+k+tag+'p'
    extra=shlex.quote(json.dumps(parameters,separators=(',',':'))[1:-1])
    print(f"""echo "Starting {prefix}"; date -u
test $(df -Pk .|tail -1|awk '{{print $4}}') -gt {6500000+n*18000}
BAKU_VERSION=0.7.5 EXTRA={extra} bash realism_range.sh {job} {prefix} {lo} {lo+n} {parts} >logs/{prefix}.out 2>&1
echo "Done {prefix}"; date -u""")
if __name__=='__main__':
    k,lo,n,parts,*tags=sys.argv[1:]
    print('set -eu\ncd /root/blender')
    for tag in tags:
        command(k,tag,request(k,tag),*map(int,(lo,n,parts)))
