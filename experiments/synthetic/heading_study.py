"""Estimate intake headings from a small study rendered once per team.

Render --atlas as regular numbered Cycles stills with the ID pass on, field
camera only, no motion blur. The floor and six full models are synthetic.
--estimate uses local one-frame seeks, never writes a real image to a job.
Use the resulting track with build_job.py --headings-file before running
contacts, suspension, floor fuel or projections. A weak match is downweighted
in the temporal fit. These are pose estimates, not match annotations.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

import synth_camera as SC
from realism_refs import caption, crop, grid, load_match, seek


def atlas(source, out, step=15, loads=(0,.30,.69,1.), original=None, elevation=13.):
    """Make each frame a row of six robots at the same relative azimuth."""
    data = json.loads((source/'job.json').read_bytes())
    if any('load' not in bot for bot in data['robots']):
        raise ValueError('Render the angle bank from the new robot descriptions')
    if original is not None:
        # Matched-lighting control. The old machines carry a fixed load.
        # Render just one turn and reuse the answers for each fill level.
        old = json.loads((original/'job.json').read_bytes())
        if old['match'] != data['match'] or old['id_colors'] != data['id_colors']:
            raise ValueError('Use an original job with identical match and label codes')
        data['robots'] = old['robots']
        data['materials'] = {**old['materials'], **data['materials']}
        loads = (0.,)
    samples = [(a,frac) for frac in loads for a in range(-180,180,step)]
    times = [1+i for i in range(len(samples))]
    centre = np.array([8.27,4.035,.265])
    dist, tilt = 23., np.deg2rad(elevation)
    back, right = np.array([0,np.cos(tilt),np.sin(tilt)]), np.array([-1.,0,0])
    mw = np.eye(4)
    mw[:3,:3] = np.column_stack([right,np.cross(back,right),back])
    eye = mw[:3,3] = centre+dist*back
    n = len(data['robots'])
    cell, metres = 302, 1.86
    pin = SC.PinholePlan(n*cell,194,dist*cell/metres,1.)
    deck = dict(kind='box',name='study_carpet',role='field',mat='carpet',
                loc=[centre[0],centre[1],-.018],size=[23.,17.,.036])
    keys, bots = {}, []
    # Only the gym studies posed tray loads independently of the live feed.
    # Other studies used the original keyed feeder parts in their galleries.
    gym = data.get('event_look', {}).get('event') in {
        '2026onham', '2026onnob', '2026ontor', '2026onosh'
    }
    for i,bot in enumerate(data['robots']):
        name = bot['name']
        x, y = centre[:2]+[metres*((n-1)/2-i),0]
        angle = np.arctan2(eye[1]-y,eye[0]-x)
        keys[name] = [[f,x,y,0.,angle-np.radians(az)] for f,(az,_) in zip(times,samples)]
        cap = max((p.get('load_from',0) for p in bot['parts'] if p['kind']=='ball'),default=0)
        bot['load'] = [round(frac*cap) for az,frac in samples]
        if gym and 'tray_load' in bot:
            # Atlas poses have no outgoing flights or indexed feeder samples.
            bot['tray_load'] = bot['load']
            bot['parts'] = [p for p in bot['parts'] if 'feed_at' not in p]
        for j in bot.get('joints',[]):
            if j['motion']=='slide':
                keys[name+'_'+j['name']] = [[f,j['travel']*(.37+.61*frac)-.041,0.,0.,0.]
                                             for f,(_,frac) in zip(times,samples)]
            elif j['motion']=='fold':
                keys[name+'_'+j['name']] = [[f,*j['loc'],0.,-1.39 if frac in (0.,1.) else 0.]
                                             for f,(_,frac) in zip(times,samples)]
            else:
                keys[name+'_'+j['name']] = [[f,*j['loc'],.26] for f in times]
        bots.append(dict(team=bot['team'],slot=bot['slot'],alliance=bot['alliance'],
                         cap=cap,colour=data['id_colors'][name]))
    job = dict(match=data['match'],fps=data['fps'],camera=dict(matrix_world=mw.tolist(),pinhole=pin.to_dict()),
               materials=data['materials'],lights=data['lights'],world=data['world'],views=[],
               static=[deck],keys=keys,floor_balls=dict(points=[]),flight_balls=[],visible={},
               source_frames=[None]*len(samples),blender_frames=times,robots=data['robots'],id_colors=data['id_colors'],
               study='Field angle study only. Not a replay.')
    out.mkdir(parents=True,exist_ok=False)
    (out/'job.json').write_text(json.dumps(job,separators=(',',':')))
    (out/'atlas.json').write_text(json.dumps(dict(bots=bots,samples=samples,metres=metres,original=bool(original),
                                                 elevation=elevation)))
    print('Render indices 0 through',len(samples)-1,flush=True)


def sample_times(first,last,fps,every,exclude):
    """Independent evenly spaced calibration times. Leave the evaluation frames untouched."""
    slots = np.arange(first+.5*every*fps,last+1,every*fps)
    guard = max(2,round(.16*fps))
    avoid = np.array(sorted(exclude))
    for start in np.rint(slots).astype(int):
        for shift in range(guard*2+2):
            f = int(start+shift)
            if f <= last and np.all(abs(avoid-f)>guard):
                yield f
                break


def references(video, ref, first, last, match, every, exclude, dashboard=None):
    fr,_ = load_match(match,dashboard)
    (ref/match).mkdir(parents=True,exist_ok=True)
    times = list(sample_times(first,last,fr['fps'],every,exclude))
    print(len(times),'sparse input frames',flush=True)
    for f in times:
        img=ref/match/f'real_f{f}.png'
        if not img.exists():
            seek(video,img,f/fr['fps'])
    return times


# Centre at chassis height, and use physical scale, not apparent box width.
PW, PH, ACROSS = 32, 22, 1.37


def features(im, real):
    """Bright strokes, dark profiles, chroma and colour transitions at the matcher scale."""
    f = im.astype(np.float32)
    if real:
        # Undo the small magenta cast of the field and separate cloth from carpet.
        b,g,r = cv2.split(f)
        b,g,r = b-.11*g, g, r-.034*g
    else:
        b,g,r = cv2.split(f)
    lum = .25*r+.60*g+.15*b
    dark = np.clip(((116. if real else 112.)-lum)/69.,-.52,1)
    white = np.clip((lum-(147. if real else 153.))/76.,0,1)
    yellow = np.clip((np.minimum(r,g)-b-22)/(73. if real else 82.),0,1)
    red = np.clip((r-np.maximum(g,b)-23.)/88.,0,1.)
    blue = np.clip((b-r-16.)/67.,0,1.)
    soft = cv2.GaussianBlur(lum,(0,0),1.3)
    hp = soft-cv2.GaussianBlur(lum,(0,0),5.3)
    broad = soft-cv2.GaussianBlur(lum,(0,0),11.2)
    # Black panels have little internal contrast. A pile or set of bars
    # can have similar mean brightness, but their local range is high.
    hi = cv2.dilate(soft,np.ones((10,10),np.uint8))
    lo = cv2.erode(soft,np.ones((10,10),np.uint8))
    dark_panel = np.clip(((106. if real else 96.)-hi)/67.,0,1)
    texture = np.clip((hi-lo-49)/110.,-.18,1.)
    return np.stack([.81*dark,1.10*white*(1-.61*yellow),.91*yellow,red,1.02*blue,
                     .67*np.clip(hp/49,-1,1),.74*np.clip(broad/53,-1,1),
                     1.26*dark_panel,.56*texture],axis=2)


def pool(val):
    # INTER_AREA accepts at most four channels per call.
    return np.concatenate([cv2.resize(x,(PW,PH),interpolation=cv2.INTER_AREA)
                           for x in np.array_split(val, (val.shape[-1]+3)//4, axis=-1)],axis=2)


def bank(render):
    import finish
    meta=json.loads((render.parent/'atlas.json').read_bytes())
    conf=json.loads((render/'timing.json').read_bytes())
    if conf.get('device')!='OPTIX' or len(conf['frames'])!=len(meta['samples']):
        raise ValueError('Expected a complete OptiX still bank')
    templates={bot['team']:[] for bot in meta['bots']}
    crops={t:[] for t in templates}
    for k in range(len(meta['samples'])):
        img=cv2.imread(str(render/f'beauty_{k:05d}.png'))
        masks=cv2.imread(str(render/f'id_{k:05d}.png'))
        cell=img.shape[1]/len(meta['bots'])
        for i,bot in enumerate(meta['bots']):
            t=bot['team']
            idbgr=np.array(bot['colour'][::-1])*255
            centre=[(i+.5)*cell,img.shape[0]/2]
            radius=int(np.rint(cell*ACROSS/meta['metres']/2))
            size=(2*radius,round(2*radius*PH/PW))
            tile=crop(img,centre,size)
            m=finish.robot_mask(crop(masks,centre,size),idbgr).astype('float32')
            if m.sum() < 500:
                raise ValueError(f'Missing pose {k}/{t}')
            color=features(cv2.GaussianBlur(tile,(0,0),1.55),False)
            val=color*(.03+.97*cv2.GaussianBlur(m,(0,0),1.6))[:,:,None]
            templates[t].append(pool(val))
            crops[t].append(cv2.resize(tile,(160,110),interpolation=cv2.INTER_AREA))
    return {k:np.array(a) for k,a in templates.items()}, np.array(meta['samples']),crops


def samples_for(fr, t, frames, camera, ref):
    """Cache the sparse single seeks; ignore small, predicted and partly clipped boxes."""
    from realism_refs import boxes
    eye=SC.blender_matrix_world(camera)[:3,3]
    track=fr['tracks'][t]
    targets=boxes(track)
    assigned=np.array([np.nan if v is None else v for v in track['sp']])
    rows,weights,tiles=[],[],[]
    for f in frames:
        i=f-fr['tracks_f0']
        if not 0 <= i < len(targets) or track['status'][i]!='d':
            continue
        box=targets[i]
        w,h=box[2:]-box[:2]
        if not (55 < w < 174 and 37 < h < 121):
            continue
        x,y=track['x'][i],track['y'][i]
        if x is None or y is None:
            continue
        xyz=np.array([x,y,.265])
        vec=eye-xyz
        az=np.arctan2(vec[1],vec[0])
        right=np.array([-np.sin(az),np.cos(az),0.])
        p0,left,right=SC.project(camera,[xyz,xyz-.5*right,xyz+.5*right])
        ppm=np.linalg.norm(right-left)
        if not (40 < ppm < 160):
            continue
        centre=(box[2:]+box[:2])*.5
        weight=min(1.,w/(ppm*1.06),h/(ppm*.67),1.32*ppm/w)
        weight*=np.clip(1.17-np.linalg.norm(centre-p0)/47,.3,1.)
        weight*=np.clip(1.22-(assigned[i] or 0.)*.12,.48,1.)
        if not np.isfinite(weight):
            continue
        tiles.append((f,centre,ppm))
        rows.append([i,az])
        weights.append(weight)
    return np.array(rows), np.array(weights), tiles


def aligned(fr,frames,camera,ref):
    values={s:samples_for(fr,s,frames,camera,ref) for s in fr['tracks']}
    by_frame={}
    for s,(_,_,regions) in values.items():
        for i,(f,p,ppm) in enumerate(regions):
            by_frame.setdefault(f,[]).append((s,i,p,ppm))
    for f,regions in by_frame.items():
        im=cv2.imread(str(ref/f'real_f{f}.png'))
        if im is None:
            raise OSError(f)
        for slot,i,centre,ppm in regions:
            tile=crop(im[:540],centre,(round(ppm*1.76),round(ppm*1.24)))
            values[slot][2][i]=cv2.resize(tile,(176,124),interpolation=cv2.INTER_LINEAR)
    return values


def similarities(templates, tiles):
    """Cosine match over small alignment, settling-height and range errors."""
    sample=np.asarray(templates,np.float32)
    # Weight down the foreground, particularly carpet beside the bumper.
    xx,yy=np.meshgrid(np.linspace(-1,1,PW),np.linspace(-1,1,PH))
    weight=np.clip(1.4-.59*xx**2-.48*yy**2,.23,1.)[...,None].astype('float32')
    theory=(sample*weight).reshape(len(sample),-1)
    theory/=np.maximum(.01,np.linalg.norm(theory,axis=1))[:,None]
    features_actual=[features(img,True) for img in tiles]
    best=np.full((len(tiles),len(templates)),-1.,np.float32)
    for w,h in [(136,94),(146,99),(128,87)]:
        crops=[]
        for im in features_actual:
            h0,w0=im.shape[:2]
            p=(h0-h)//2
            q=(w0-w)//2
            for dy in (-8,0,8):
                for dx in (-10,0,10):
                    crops.append(pool(im[p+dy:p+h+dy,q+dx:q+w+dx]))
        a=(np.asarray(crops)*weight).reshape(len(crops),-1)
        a/=np.maximum(.01,np.linalg.norm(a,axis=1))[:,None]
        scores=(a@theory.T).reshape(len(tiles),9,-1)
        scores[:,4]+=.012
        best=np.maximum(best,scores.max(1))
    return best


def wrap(rads):
    return (rads+np.pi)%(2*np.pi)-np.pi


def evidence(angles, samples, similarities, weights):
    """Convert each camera's image-angle likelihood to the same field azimuths."""
    from scipy.ndimage import gaussian_filter1d
    bins = np.unique(samples[:,0])
    likelihood = similarities.reshape(len(angles),-1,len(bins))
    cues = .88*likelihood.max(1)+.12*likelihood.mean(1)
    margin = cues.max(1)-np.median(cues,axis=1)
    confidence = weights*np.clip((cues.max(1)-.157)*3.65,.21,1.)*np.clip(margin/.084,.4,1)
    score = gaussian_filter1d(cues,.45,axis=1,mode='wrap')
    score = (score-score.mean(1)[:,None])*confidence[:,None]
    states = np.deg2rad(np.arange(-180,180,5))
    az = angles[:,1,None]-states[None,:]
    unary = np.array([np.interp(obs,np.deg2rad(bins),row,period=2*np.pi) for obs,row in zip(az,score)])
    return unary, confidence, states


def orient(track, angles, samples, similarities, weights, fps, camera, own, turret, other=None,
           fire_through_front=False, aim_weight=.021, lit=None, activity=None):
    """Maximise appearance and soft driving cues with a turn penalty in field coordinates."""
    from scipy.ndimage import gaussian_filter1d
    idx=angles[:,0].astype(int)
    frames=np.arange(len(track['x']))
    xy=np.array([track['x'],track['y']],float)
    for a in xy:
        good=np.isfinite(a)
        a[:]=np.interp(frames,frames[good],a[good])
    unary,confidence,states = evidence(angles,samples,similarities,weights)
    if other is not None:
        unary += other
    xs,ys=gaussian_filter1d(xy,3,axis=1)
    vx,vy=np.gradient(xs)*fps,np.gradient(ys)*fps
    speed=np.hypot(vx,vy)
    if activity:
        # The largest gap in the images can be the actual turn into a
        # pile. Give the solver places to turn even without an observation.
        import field_model as FM
        half = max(1,round(.49*fps))
        holes = [np.arange(a+half,b-half*.52,half,dtype=int)
                 for a,b in zip(idx[:-1],idx[1:]) if b-a>half*1.65]
        # The organised starting pile is useful only before it disperses.
        # Prefer the intake pointing in as the path approaches it. Avoid
        # forcing it to point out when the robot backs away carrying fuel.
        dx,dy = FM.CX-xs,FM.CY-ys
        d = np.hypot(dx,dy)
        towards = np.clip((vx*dx+vy*dy)/np.maximum(d,1e-3),0,1.5)/1.5
        approach = (np.clip((3.15-abs(dx))/1.82,0,1)*np.clip((4.25-abs(dy))/1.12,0,1)
                    *towards*np.clip((11.-frames/fps)/4.,0,1))
        support = np.zeros(len(frames))
        support[idx] = confidence
        support = gaussian_filter1d(support,.38*fps)*half
        approach *= np.clip((.52-support)/.36,0.,1.)
        extra = np.concatenate(holes+[np.array([0],int)])
        grid = np.union1d(idx,extra[approach[extra]>.03])
        expanded = np.zeros((len(grid),len(states)))
        expanded[np.searchsorted(grid,idx)] = unary
        idx,unary = grid,expanded
        look = np.minimum(idx+round(.17*fps),frames[-1])
        target = np.arctan2(dy[look],dx[look])
        unary += activity['gather']*approach[look,None]*np.cos(states-target[:,None])
        if not turret and activity.get('firing') is not None:
            firing = gaussian_filter1d(np.asarray(activity['firing'],float),.35*fps)
            preferred = np.arctan2(own[1]-ys[idx],own[0]-xs[idx])
            preferred += 0 if fire_through_front else np.pi
            near = .5*(1.+np.cos(states-preferred[:,None]))
            unary += activity['shoot']*firing[idx,None]*near**6
    travel=np.arctan2(vy,vx)[idx]
    away=np.arctan2(ys[idx]-own[1],xs[idx]-own[0])
    # Swerve drives can travel backwards and sideways. Intake is only a weak prior.
    unary+=.009*np.clip(speed[idx,None]/2,0,1)*np.cos(states-travel[:,None])
    if not turret:
        preference = np.clip(1.-speed[idx]/1.3,0,1)
        if lit is not None:
            distance = np.hypot(xs[idx]-own[0],ys[idx]-own[1])
            preference *= np.clip((distance-1.02)/.87,0,1)*np.clip((6.15-distance)/1.32,0,1)
            preference *= np.where(lit[idx],1.,.15)
        preferred = away+np.pi if fire_through_front else away
        unary+=aim_weight*preference[:,None]*np.cos(states-preferred[:,None])
    diff=np.abs(wrap(states[:,None]-states[None,:]))
    best=unary[0]
    parents=[]
    for i in range(1,len(idx)):
        dt=(idx[i]-idx[i-1])/fps
        fast=np.clip(np.percentile(speed[idx[i-1]:idx[i]+1],75)/1.8,0,1)
        turn=(.024-.014*fast)*diff/np.sqrt(dt)+.003*(diff/dt)**2
        turn+=.17*np.maximum(0,diff/dt-3.35)
        scores=best[:,None]-turn
        parents.append(np.argmax(scores,axis=0))
        best=scores.max(axis=0)+unary[i]
    path=[int(np.argmax(best))]
    for choices in parents[::-1]:
        path.append(choices[path[-1]])
    yaw=np.unwrap(states[path[::-1]])
    row=np.interp(frames,idx,yaw)
    # Limit angular velocity in both directions to retain turn centres.
    rate=np.radians(205)/fps
    for v in (row,row[::-1]):
        for i in np.where(np.abs(np.diff(v))>rate)[0]:
            j=i
            while j+1<len(v) and abs(v[j+1]-v[j])>rate+1e-9:
                v[j+1]=v[j]+np.clip(v[j+1]-v[j],-rate,rate)
                j+=1
    return gaussian_filter1d(row,.104*fps),confidence


def estimate(job,render,ref,times,out,dashboard=None):
    import field_model as FM
    truth=json.loads((job/'truth3d.json').read_bytes())
    fr,meta=load_match(truth['match'],dashboard)
    camera=truth['camera']
    templates,samples,crops=bank(render)
    out.mkdir(parents=True,exist_ok=True)
    result=dict(match=truth['match'],first=fr['tracks_f0'],fps=fr['fps'],tracks={})
    actual=aligned(fr,times,camera,ref)
    for slot,t in truth['teams'].items():
        model=truth['competition']['models'][slot]
        if t not in templates:
            continue
        angles,wt,tiles=actual[slot]
        if len(wt)<3:
            continue
        scores=similarities(templates[t],tiles)
        own=FM.G.HUB_BLUE if meta['robots'][slot]['alliance']=='blue' else FM.G.HUB_RED
        yaw,w=orient(fr['tracks'][slot],angles,samples,scores,wt,fr['fps'],camera,own,model['mechanism']=='turret')
        result['tracks'][slot]=dict(team=t,yaw=yaw.round(7).tolist(),samples=len(w),
                                     accepted=int((w>.32).sum()))
        np.savez(out/f'fit_{t}.npz',angles=angles,wt=wt,samples=samples,scores=scores,confidence=w)
        picks=[]
        for j in np.linspace(0,len(w)-1,min(len(w),24)).astype(int):
            i,az=angles[j]
            ang=int(round(np.rad2deg(wrap(az-yaw[int(i)]))))
            close=np.rad2deg(abs(wrap(az-yaw[int(i)]-np.deg2rad(samples[:,0]))))
            k=np.argmax(scores[j]-.003*close)
            real=cv2.resize(tiles[j][15:109,20:156],(160,110),interpolation=cv2.INTER_AREA)
            picks.append(caption(np.hstack([real,crops[t][k]]),f'{t}  i{int(i)}   {ang} deg   weight {w[j]:.2f}'))
        cv2.imwrite(str(out/f'pairs_{t}.jpg'),grid(picks,4),[cv2.IMWRITE_JPEG_QUALITY,96])
        print(t,len(w),'detected,',int((w>.32).sum()),'strong, weight',round(np.median(w),3),flush=True)
    (out/'headings.json').write_text(json.dumps(result,separators=(',',':')))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--job',required=True,type=Path)
    ap.add_argument('--atlas',type=Path)
    ap.add_argument('--elevation',type=float,default=13.,help='camera pitch in degrees for the bank')
    ap.add_argument('--video',type=Path)
    ap.add_argument('--ref',type=Path)
    ap.add_argument('--dashboard',type=Path,help='optional frozen dashboard export root')
    ap.add_argument('--every',type=float,default=1.,help='seconds between individual seeks')
    ap.add_argument('--exclude',default='',help='comma-separated replay indices to skip with a small margin')
    ap.add_argument('--estimate',type=Path,help='render folder of the atlas')
    ap.add_argument('--out',type=Path)
    ap.add_argument('--original-bots',type=Path,help='keep --job lighting but make an atlas of the original robots')
    a=ap.parse_args()
    if a.atlas:
        atlas(a.job,a.atlas,original=a.original_bots,elevation=a.elevation)
        return
    rec=json.loads((a.job/'pickups.json').read_bytes())
    excluded={rec['first']+int(i) for i in a.exclude.split(',') if i}
    if not a.ref or a.every<=0 or (a.estimate and not a.out):
        ap.error('Provide --ref, a positive interval, and --out when estimating')
    times=references(a.video,a.ref,rec['first'],rec['last'],rec['match'],a.every,excluded,a.dashboard)
    if a.estimate:
        estimate(a.job,a.estimate,a.ref/rec['match'],times,a.out,a.dashboard)


if __name__=='__main__':
    main()
