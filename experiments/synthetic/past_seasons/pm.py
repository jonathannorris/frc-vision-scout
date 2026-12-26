"""shared by the past-season match tools: python <tool>.py <match>; a match's settings"""
import sys,json,csv,cv2,numpy as np
R=str(__import__('pathlib').Path(__file__).resolve().parents[3])+'/'; sys.path[:0]=[R+'experiments/synthetic',R+'src']
import synth_camera as SC
W_=__import__('os').environ['SYNTH_WORK']+'/'; TR=__import__('os').environ['SYNTH_TRACKS']+'/'
ALL={
 '2024oncmp_f1m1':dict(year=2024,dir=W_+'past2024/',out='m1/',boxes=dict(field=(5,5,1915,528),red=(5,549,955,1075),blue=(965,549,1915,1075)),cover=[(555,922,1366,1036)],amp=[(188,966,556,1036),(1364,966,1733,1036)],
   blue=((92,132),80,45),red=((9,168),95,55),bar=dict(red=(782,972,130,58),blue=(1008,972,130,58)),ampbox=dict(red=(300,975),blue=(1600,975)),clock=(918,1006,84,26),cams='ref/cameras.json'),
 '2024cmptx_f1m1':dict(year=2024,dir=W_+'past2024e/',out='m1/',boxes=dict(field=(16,13,1912,515),blue=(18,527,946,1065),red=(957,527,1910,1065)),cover=[(480,922,1440,1036)],amp=[(112,966,481,1036),(1439,966,1810,1036)],
   blue=((98,125),110,60),red=((9,168),110,50),bar=dict(blue=(782,972,130,58),red=(1008,972,130,58)),ampbox=dict(blue=(300,975),red=(1600,975)),clock=(918,1006,84,26),cams='ref/cameras.json'),
 '2025cmptx_f1m1':dict(year=2025,dir=W_+'past2025e/',out='m1/',boxes=dict(field=(0,166,1920,718),blue=(0,737,948,1080),red=(970,737,1916,1080),blue_late=(0,737,564,1080),red_late=(1363,737,1920,1080),mid_late=(582,737,1290,1080)),cover=[(585,990,1335,1080)],amp=[],
   blue=((102,122),120,50),red=((9,170),120,70),late=4315,early=4290,bar=dict(blue=(782,68,116,54),red=(1022,68,116,54),blue_coral=(62,74,86,40),blue_algae=(212,74,86,40),red_algae=(1622,74,86,40),red_coral=(1772,74,86,40)),clock=(902,68,116,54),cams='ref/cameras.json'),
}
ALL['2024oncmp_f1m2']={**ALL['2024oncmp_f1m1'],'dir':W_+'past2024b/'}
ALL['2025oncmp_f1m2']=dict(year=2025,dir=W_+'past2025b/',out='m1/',boxes=dict(field=(0,150,1920,628),red=(0,652,950,1078),blue=(976,652,1918,1078),red_late=(0,652,950,1078),blue_late=(976,652,1918,1078)),cover=[(620,1008,1300,1080)],amp=[],
   blue=((98,122),125,55),red=((9,171),115,70),late=4242,early=4230,bar=dict(red=(782,55,116,50),blue=(1022,55,116,50),red_coral=(62,64,86,40),red_algae=(212,64,86,40),blue_algae=(1622,64,86,40),blue_coral=(1772,64,86,40)),clock=(902,55,116,50),cams='ref/cameras.json')
M=next((a for a in sys.argv[1:] if a in ALL),None)
if M:
    C=ALL[M]; D=C['dir']; O=D+C['out']; import os; os.makedirs(O+'ref',exist_ok=True)
    CAM=json.load(open(D+C['cams'])); I=json.load(open(TR+M+'/info.json')); S0,S1=I['video_frames']['match_start'],I['video_frames']['match_end']; VID=D+f'ref/{M}.mp4'
    RED,BLUE=I['teams']['red'],I['teams']['blue']; RED,BLUE=[str(t) for t in RED],[str(t) for t in BLUE]; AL={**{t:'red' for t in RED},**{t:'blue' for t in BLUE}}; TEAMS=RED+BLUE
    L,WD=I['field_m']; EYE={k:-SC.rodrigues(c['rvec']).T@np.array(c['tvec']) for k,c in CAM.items()}
    FT=np.array(I['field_m'])
wrap=lambda a:(np.asarray(a)+180)%360-180
def cams_at(f):
    if 'late' not in C: return [k for k in C['boxes']]
    if f<=C['early']: return ['field','blue','red']
    if f>=C['late']: return [k for k in('field','blue_late','red_late','mid_late') if k in C['boxes']]
    return ['field']
def tracks():
    P={}
    for r in csv.DictReader(open(TR+M+'/positions_headings.csv')): P.setdefault(r['team'],{})[int(r['frame'])]=r
    return P
def inside(uv,b): return (uv[:,0]>b[0])&(uv[:,0]<b[2]-2)&(uv[:,1]>b[1])&(uv[:,1]<b[3]-2)
