"""Check the MP4 and compare pictures inside it against their labelled sources."""
from pathlib import Path
import os,subprocess as sp,sys,json
import numpy as np
import cv2 as cv
cv.setNumThreads(1)
D,W,F=(Path(os.environ[k]) for k in ('D','W','F'))
path=D/'for_owner'/'Waterloo_Q10_shimmer.mp4'
after=W/'results'/('wat_'+sys.argv[1]+'.mp4')
before=F/'final/frames.mp4'
assert path.stat().st_size<25000000
s=json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(path)]))['streams']
assert len(s)==1 and (s[0]['codec_name'],s[0]['width'],s[0]['height'])==('h264',1920,1824)
assert float(s[0]['duration'])==10 and s[0]['nb_frames']=='300' and s[0]['avg_frame_rate']=='30/1'
print(path.name,path.stat().st_size,'bytes, H.264 1920x1824, 300 frames at 30 fps')
def sample(path,start,n,h):
    with sp.Popen(['ffmpeg','-nostdin','-loglevel','error','-xerror','-threads','1','-ss',str(start/30),'-i',
                   str(path),'-frames:v',str(n),'-vf','extractplanes=y','-pix_fmt','gray','-threads','1',
                   '-f','rawvideo','-'], stdout=sp.PIPE) as proc:
        for i in range(n):
            yield np.frombuffer(proc.stdout.read(1920*h),np.uint8).reshape(h,1920)
        assert proc.wait()==0
refs={}
for i in [0,60,175,299]:
    for j,source in enumerate([before,after]):
        refs[i,j]=list(sample(source,(1740 if j==0 else 0)+i,1,540))[0]
for i,frame in enumerate(sample(path,0,300,1824)):
    if (i,0) not in refs:continue
    for j,y in enumerate([48,636]):
        field=frame[y:y+540]
        crop=frame[1224:,960*j:960*j+960]
        expected=cv.resize(refs[i,j][308:508,1392:1712],(960,600),interpolation=cv.INTER_NEAREST)
        errors=cv.absdiff(field,refs[i,j]).mean(),cv.absdiff(crop,expected).mean()
        print(i,['before','after'][j],np.round(errors,3))
        assert max(errors)<4
