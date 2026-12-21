"""Short, field-only application of the job's calibrated camera and codec."""
from pathlib import Path
import json,sys,subprocess as sp
import cv2 as cv
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent)]
import finish_camera as FC
import synth_camera as SC
import tag_redraw as TR
from measure import W,JOBS,folder,measure,summary
cv.setNumThreads(1)
RES=W/'results'

def prepare(k):
    j=JOBS[k]
    job=json.loads((j/'job.json').read_bytes())
    data={key:job[key] for key in ('camera','border_plan','event_look','id_colors')}
    data['static']=[s for s in job['static'] if s['kind']=='quad' and s.get('image')]
    del job
    frames=json.loads((j/'truth3d.json').read_bytes())['frames']
    data['motion']={i:[frames[i]['source_frame'],FC.velocities(frames,i)] for i in range(1740,2040)}
    (W/(k+'_finish.json')).write_text(json.dumps(data,default=float))
    print(k,'prepared',flush=True)

def maps(job,plan):
    cam=job['camera']
    p=SC.PinholePlan(**{t:cam['pinhole'][t] for t in ('width','height','f_px','supersample')})
    x,y=SC.warp_maps(cam['fitted'],p)
    return SC.raster_maps(x,y,p,plan['raster_px'],plan['border_px'])

def reader(k,directory,plan,lo,n,style=None):
    assert 1740<=lo<lo+n<=2040
    job=json.loads((W/(k+'_finish.json')).read_bytes())
    orig=job['border_plan']
    idmaps=maps(job,orig)
    color=maps(job,plan)
    larger=plan['raster_px']!=orig['raster_px']
    tags=TR.plan(job,JOBS[k],job['camera']['fitted'],(1920,540))
    cols={k:np.array(v[::-1])*255 for k,v in job['id_colors'].items()}
    ev=job['event_look']
    settings=ev['finish']
    if style: settings['field'].update(style)
    from raw_filter import SteadyRobots
    steady=SteadyRobots(directory,range(lo,lo+n),cols) if style and style.get('steady') else None
    x,y,r,b=plan['border_px']
    for i in range(lo,lo+n):
        beauty=steady.frame(i)[0] if steady else cv.imread(str(directory/f'beauty_{i:05d}.png'))
        assert beauty.shape==(b-y,r-x,3), (beauty.shape,plan)
        if larger:
            # Integrate additional samples at the scale of one native input pixel before lens remap.
            scale=plan['raster_px'][0]/orig['raster_px'][0]
            beauty=cv.GaussianBlur(beauty,(0,0),.5*np.sqrt(scale**2-1))
        raw=cv.remap(beauty,*color,cv.INTER_LINEAR)
        ids=cv.remap(cv.imread(str(folder(k)/f'id_{i:05d}.png')),*idmaps,cv.INTER_NEAREST)
        TR.apply(raw,tags,ids,True,bool(ev.get('clear_ids')))
        source,motion=job['motion'][str(i)]
        final=FC.finish_view(raw,settings,'field',source,ids,cols,motion)
        yield raw,final

def encode(path):
    return sp.Popen(['ffmpeg','-nostdin','-loglevel','error','-y','-f','rawvideo','-pix_fmt','bgr24',
        '-s','1920x540','-framerate','30','-i','-','-vf',
        'scale=iw:ih:out_color_matrix=bt709:out_range=tv,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709',
        '-x264-params','no-deblock=1','-threads','1','-c:v','libx264','-crf','24','-pix_fmt','yuv420p',str(path)],stdin=sp.PIPE)

def luma(img):
    return cv.transform(img,np.float32([[.0722,.7152,.2126]])*(219/255))+16

def process(k,tag,style=None,suffix=''):
    directory=W/'pull'/k/tag
    meta=json.loads((directory/'meta.json').read_bytes())
    lo,n=meta['lo'],meta['n']
    assert meta['device'][0]=='CYCLES:OPTIX'
    name=tag+suffix
    path=RES/f'{k}_{name}.mp4'
    with encode(path) as proc:
        def feed():
            for raw,final in reader(k,directory,meta,lo,n,style):
                proc.stdin.write(final.tobytes())
                yield luma(raw)
        measure(k,name+'_raw',lo,n,feed())
        proc.stdin.close()
        assert proc.wait()==0
    measure(k,name,lo,n)

if __name__=='__main__':
    if sys.argv[1]=='prepare':
        for k in JOBS:prepare(k)
    else:
        for tag in sys.argv[2:]:
            process(sys.argv[1],tag)
