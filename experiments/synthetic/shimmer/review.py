"""One labelled review file, two full-width fields plus matched 3x crops."""
import os,sys,subprocess as sp,json
from pathlib import Path
from PIL import Image,ImageFont,ImageDraw
W,D,F=map(lambda k:Path(os.environ[k]),('W','D','F'))
tag,label=sys.argv[1:3]
out=D/'for_owner'/'Waterloo_Q10_shimmer.mp4'
src=W/'results'/('wat_'+tag+'.mp4')
base=F/'final/frames.mp4'
bars=Image.new('RGB',(1920,144),'#101922')
draw=ImageDraw.Draw(bars)
def put(x,y,text,color,size=24,bold=False,right=False):
    f=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial'+(' Bold' if bold else '')+'.ttf',size)
    draw.text((x,y+24),text,fill=color,font=f,anchor='rm' if right else 'lm')
for i,(name,info,col) in enumerate([('BEFORE','Delivered   /   8 samples','#ffcc76'),('AFTER',label,'#63e2ca')]):
    y=i*48
    draw.rectangle((0,y,8,y+47),fill=col)
    put(30,y,name,col,24,True)
    put(178,y,info,'#f7f9fb')
    put(1890,y,'Waterloo   /   Qualification 10     •     Frames 1740–2039' if not i else 'Field camera     •     1920 × 540     •     30 fps','#b7c4d0',22,right=True)
    x=i*960
    draw.rectangle((x,96,x+8,143),fill=col)
    put(x+30,96,name,col,24,True)
    put(x+178,96,'5409  +  2609     /     3× detail','#f7f9fb')
bars.save(W/'bars.png')
complex_filter="""[0:v]setpts=PTS-STARTPTS,split=2[old][oc];
[1:v]setpts=PTS-STARTPTS,split=2[new][nc];
[oc]crop=320:200:1392:308,scale=960:600:flags=neighbor[oa];
[nc]crop=320:200:1392:308,scale=960:600:flags=neighbor[na];
[oa][na]hstack=inputs=2:shortest=1[detail];
[2:v]scale=iw:ih:out_color_matrix=bt709:out_range=tv,format=yuv420p,tpad=stop_mode=clone:stop=299,split=3[h1][h2][h3];
[h1]crop=1920:48:0:0[a];[h2]crop=1920:48:0:48[b];[h3]crop=1920:48:0:96[c];
[a][old][b][new][c][detail]vstack=inputs=6:shortest=1,setsar=1[out]"""
for crf in [16,19,22]:
    sp.run(['ffmpeg','-y','-nostdin','-loglevel','error','-filter_complex_threads','1','-threads','1',
            '-ss','58','-t','10','-i',str(base),'-threads','1','-i',str(src),'-framerate','30','-threads','1',
            '-i',str(W/'bars.png'),'-filter_complex',complex_filter,'-map','[out]','-an','-frames:v','300',
            '-c:v','libx264','-threads','1','-preset','veryfast','-crf',str(crf),'-pix_fmt','yuv420p','-colorspace',
            'bt709','-color_trc','bt709','-color_primaries','bt709','-movflags','+faststart',str(W/'review.mp4')],check=True)
    if (W/'review.mp4').stat().st_size<25_000_000:break
else:raise RuntimeError('review too large')
v=json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(W/'review.mp4')]))['streams'][0]
assert v['codec_name']=='h264' and v['nb_frames']=='300' and float(v['duration'])==10 and v['r_frame_rate']=='30/1'
out.write_bytes((W/'review.mp4').read_bytes())
print(out,out.stat().st_size,crf,v['width'],v['height'])
