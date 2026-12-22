"""Optional venue details, added after event_look. All surfaces are generated locally.

Distances and Gaussian widths in the event file use the same world coordinates
(in metres) as the field. No broadcast pixels are inputs to this module.
"""
from __future__ import annotations

import hashlib

import cv2
import numpy as np

import field_model as FM


def rubber(rng, shape, density):
    """Soft changes of nap, little hooked skids from the swerve wheels,
    short white scrapes and darkening where wheels cross the trenches.

    The wear represents a day of driving. It is fixed for a given venue and
    seed, independent of the animation of the current match.
    """
    h, w = shape
    mask = np.zeros(shape, np.float32)
    for i in range(535):
        x = rng.uniform(0.1, FM.L-.1)
        if i % 3:
            y = rng.normal(rng.choice([.76, FM.CY, FM.W-.76]), .59 if i % 2 else 1.5)
        else:
            y = rng.uniform(.05, FM.W-.05)
        a = rng.uniform(-np.pi, np.pi)
        if min(y, FM.W-y)<1.35:
            a = rng.normal(0, .29)
        length = min(.97, rng.exponential(.245)+.032)
        t = np.linspace(-.5, .5, 15)
        line = t*length
        hook = rng.normal(0, .41)*length*t*t
        width = rng.uniform(.017, .069)
        gain = rng.uniform(-.27, .123)
        for dx in ([-.285,.285] if i%5 == 0 else [0.]):
            for _ in range(rng.integers(1, 6)):
                offset = hook + dx + rng.uniform(-width/2,width/2)
                u = (x-FM.CX + np.cos(a)*line - np.sin(a)*offset)*density + w/2.
                v = (FM.CY-y - np.sin(a)*line - np.cos(a)*offset)*density + h/2.
                stroke = np.rint(np.column_stack([u, v])).astype(np.int32)
                # Individual streaks have ragged edges and slightly different lengths.
                stroke = stroke[rng.integers(0,4):rng.integers(11,16)]
                cv2.polylines(mask, [stroke], False, gain*rng.uniform(.28,1.25),
                              max(1, round(density*width*rng.uniform(.05,.6))))
    mask = cv2.GaussianBlur(mask,(0,0),density*.0047)
    for i in range(2800):
        u,v = rng.integers([w,h])
        dx,dy = rng.normal(size=2)*rng.choice([.004,.007,.023])*density
        k = rng.uniform(.16,1.07) if i%3 == 0 else rng.uniform(-.55,.07)
        cv2.line(mask,(u,v),(round(u+dx),round(v+dy)),k,2 if i%12==0 else 1)
    return mask


def soil(rng, shape, density, cfg):
    """Optional day's dirt: soft dark blots, darker where robots turn, and curled black skids of a wheel's width."""
    h, w = shape
    mask = np.zeros(shape, np.float32)
    for _ in range(cfg['blots']):
        u, v = rng.uniform(0, w), rng.uniform(0, h)
        r = density*(.03+rng.gamma(1.6, .055))
        axes = (max(1, round(r*rng.uniform(.6, 1.6))), max(1, round(r*rng.uniform(.4, 1.))))
        layer = rng.uniform(-.17, .045)
        x0, x1 = int(max(0, u-3*r)), int(min(w, u+3*r+1))
        y0, y1 = int(max(0, v-3*r)), int(min(h, v+3*r+1))
        patch = np.zeros((y1-y0, x1-x0), np.float32)
        cv2.ellipse(patch, (round(u)-x0, round(v)-y0), axes, rng.uniform(0, 180), 0, 360, layer, -1)
        mask[y0:y1, x0:x1] += cv2.GaussianBlur(patch, (0, 0), max(1., .33*r))
    for _ in range(cfg['skids']):
        u, v = rng.uniform(0, w), rng.uniform(0, h)
        R = density*rng.uniform(.08, .55)
        a = rng.uniform(0, 360)
        cv2.ellipse(mask, (round(u), round(v)), (round(R), round(R*rng.uniform(.7, 1.))), 0, a, a+rng.uniform(25, 140),
                    rng.uniform(-.24, -.06), max(1, round(density*rng.uniform(.006, .028))), cv2.LINE_AA)
    for _ in range(cfg.get('creases', 0)):
        # Carpet laid loose over a gym floor ruckles. The folds wander, mostly along the rolls.
        u, v = rng.uniform(0, w), rng.uniform(0, h)
        a = rng.normal(0, .45) + (np.pi/2 if rng.random() < .28 else 0)
        n = rng.integers(5, 12)
        turn = a + np.cumsum(rng.normal(0, .38, n))
        step = density*rng.uniform(.06, .19)
        pts = np.column_stack([u+np.cumsum(np.cos(turn))*step, v+np.cumsum(np.sin(turn))*step])
        cv2.polylines(mask, [np.rint(pts).astype(np.int32)], False, rng.uniform(-.17, -.05), max(1, round(density*rng.uniform(.006, .018))), cv2.LINE_AA)
    return cv2.GaussianBlur(mask, (0, 0), density*.006)*cfg.get('depth', 1.)


def litter(base, rng, scale, count):
    """Shreds of paper, foam and tape left on the floor. A few pixels each from the near cameras."""
    h, w = base.shape[:2]
    for _ in range(count):
        c = rng.uniform([0, 0], [w, h])
        r = scale*rng.uniform(.0035, .0125)
        pts = c + r*rng.normal(0, 1, (rng.integers(3, 6), 2))*[rng.uniform(.6, 1.8), 1]
        tone = rng.uniform(.38, .80)
        cv2.fillPoly(base, [cv2.convexHull(np.rint(pts).astype(np.int32))], (tone, tone*.975, tone*.96))


def weave(path, cfg, layers):
    """Linear reflectance and a slowly varying, coloured incident-light
    approximation. Real Cycles lamps, shadows and indirect light still apply.
    Texture rows run down the picture, world y runs up.
    """
    rng = np.random.default_rng(cfg['seed'])
    scale = cfg['pixels_per_m']
    length, width = FM.CARPET_L, FM.CARPET_W
    w, h = round(length*scale), round(width*scale)
    x = (np.arange(w,dtype='f')[None,:]+.5-w/2)*(length/w)+FM.CX
    y = (h/2-.5-np.arange(h,dtype='f')[:,None])*(width/h)+FM.CY

    def variation(span, across):
        small = rng.standard_normal((round(width/across), round(length/span)),dtype=np.float32)
        return cv2.resize(small,(w,h),interpolation=cv2.INTER_CUBIC)

    # Two long rolls. Distinct pile direction and light wear down the seam.
    grain = np.ones((h,w),'f')
    for s, size in zip(cfg['nap'],[(.61,.49),(.16,.048),(.029,.023),(.012,.006)],strict=True):
        grain += s*variation(*size)
    grain += np.where(y>FM.CY,.016,-.016)
    grain -= .059*np.exp(-((y-FM.CY)/.089)**2)
    marks = rubber(rng,(h,w),scale)*cfg['tracks']
    grain += marks
    if 'soil' in cfg:
        grain += soil(np.random.default_rng([cfg['seed'], 5]), (h,w), scale, cfg['soil'])
    # The carpet and tape meet in the same map. Keep the actual tape
    # meshes in place for the thickness, highlights and shared ID pass.
    base = np.empty((h,w,3),'f')
    base[:] = np.array(cfg['base'],'f')*grain[:,:,None]
    for strip in layers:
        sx,sy,_ = strip['size']
        a,b,_ = strip['loc']
        col = cfg['tape'][strip['mat']]
        ix = np.flatnonzero(abs(x[0]-a)<sx/2)
        iy = np.flatnonzero(abs(y[:,0]-b)<sy/2)
        if not ix.size or not iy.size:
            raise ValueError(f"Strip outside carpet: {strip['name']}")
        k = np.ix_(iy,ix)
        dist = np.minimum(sx/2-abs(x[0,ix]-a),sy/2-abs(y[iy,0,None]-b))
        # Chips through tape at the edges, worn-on dirt in the middle.
        rag = rng.uniform(size=dist.shape)
        chips = ((dist<.006)&(rag<.34))|(rag<.012)|(marks[k]<-.20)
        light = (.95+.21*(grain[k]-1)+.045*rng.standard_normal(dist.shape)
                 +1.55*np.minimum(marks[k],0))
        dye = np.asarray(col)*np.clip(light,.38,1.16)[:,:,None]
        base[k] = np.where(chips[:,:,None],.78*base[k]+.22*dye,dye)
    # Broad, asymmetric pools measured on the two ends. The colour
    # shift near the stations differs from that over neutral ground.
    glow = np.ones_like(base)
    for (a,b),(sx,sy),rgb in cfg['pools']:
        k = np.exp(-.5*(((x-a)/sx)**2 + ((y-b)/sy)**2))
        for j,c in enumerate(rgb):
            glow[:,:,j] += k*c
    # The broad Cycles lamps wash out the narrow, stationary shade from
    # the uprights. Attenuate the incident-light map in field coordinates.
    # The penumbra widens away from the post. Moving shadows are still live.
    for (x0,y0),(x1,y1),(near,far),rgb in cfg.get('tower_shade',()):
        if not (y0 < y1 and 0 < near <= far and all(0 <= c < 1 for c in rgb)):
            raise ValueError('Invalid tower shade')
        t = np.clip((y-y0)/(y1-y0),0,1)
        axis = x0+(x1-x0)*t
        sigma = near+(far-near)*t
        distance = ((x-axis)/sigma)**2+((y-(y0+(y1-y0)*t))/sigma)**2
        k = np.exp(-.5*distance)
        for j,c in enumerate(rgb):
            glow[:,:,j] *= 1-k*c
    base *= glow
    for a,b in cfg.get('pulled_threads',()):
        # Pairs of short exposed fibres in well worn areas.
        for j in range(2):
            u = (a-FM.CX)*scale+w/2+j*1.52
            v = (FM.CY-b)*scale+h/2+j*.98
            xy = np.array([[u-4,v-1],[u-1,v+.6],[u+1,v],[u+2,v-1.8],[u+4,v-2.5]])
            cv2.polylines(base,[np.rint(xy).astype('i')],False,(.75,.73,.69),1)
    if 'soil' in cfg:
        litter(base, np.random.default_rng([cfg['seed'], 6]), scale, cfg['soil']['litter'])
    np.clip(base,.0,1.,out=base)
    encoded = np.where(base<.0031308,12.92*base,1.055*base**(1/2.4)-.055)
    pixels = np.rint(255*encoded[:,:,::-1]).astype(np.uint8)
    path.parent.mkdir(exist_ok=True)
    if not cv2.imwrite(str(path),pixels):
        raise OSError(f'Could not write generated carpet {path}')
    return dict(image=path.name, size=[w,h], span=[length,width], centre=[FM.CX,FM.CY],
                sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def aim_lamps(lights, cfg):
    """Rebalance the broad wash and the more directional overhead lamps."""
    for loc,factor in cfg.get('scale',()):
        lamp, = [row for row in lights if np.allclose(loc,row['loc'])]
        lamp['power'] *= factor
    lights.extend(cfg.get('add',()))


def carpet(job, cfg, dst):
    strips = [s for s in job['static'] if s.get('mat') in cfg['tape'] and
              s['name'].startswith(('carpet_seam','fuel_guide_','start_line_','human_line_','centre_line'))]
    floor, = [s for s in job['static'] if s['name']=='carpet']
    if not np.allclose(floor['size'][:2],[FM.CARPET_L,FM.CARPET_W]):
        raise ValueError('Expected the two-roll field_model floor')
    if 'lighting' in cfg:
        aim_lamps(job['lights'],cfg['lighting'])
    uv = weave(dst/'surfaces'/'floor.png',cfg,strips)
    for part in [floor]+strips:
        # These materials are unique to the synthetic floor. CAD rules
        # and cached materials elsewhere can keep their original meaning.
        name = part['mat']
        mat = dict(job['materials'][name], weave_map=uv, occlusion=cfg['occlusion'])
        if part is floor:
            mat.update({k:cfg[k] for k in ('sheen','rough','pile','depth')})
        else:
            mat.update(rough=.49,pile=.055,depth=.00068)
        part['mat'] = 'woven_'+name
        job['materials'][part['mat']] = mat
    return dict(map=uv, strips=len(strips), seed=cfg['seed'])


def hardware(job, cfg):
    """Made-to-measure wear on steel footplates and plastic ramp faces.

    Keep these skins within 1.5 millimetres of the measured collision faces.
    Real fasteners, net ties and liner edges are small highlights in the
    end views. Do not put highlights across the tags or the open goal.
    """
    import venue

    rng = np.random.default_rng(cfg['seed'])
    bag = venue.Bag()
    bag.precision = 5
    mats = job['materials']
    for k,v in cfg['surfaces'].items():
        mats['match_'+k] = v
    def panel(mat, x0, x1, y0, y1, z0, z1):
        bag.add('match_'+mat, [(x0,y0,z0),(x1,y0,z1),(x1,y1,z1),(x0,y1,z0)], [[0,1,2,3]])

    for plate in (FM.STEPS_RED[0],FM._turn(FM.STEPS_RED[0])):
        x0,y0,x1,y1,z = plate
        paint = 'plate' if x0 > FM.CX else 'dark_plate'
        panel(paint,x0+.004,x1-.004,y0+.018,y1-.018,z+.00065,z+.00065)
        # Scattered dark marks in the middle where the wheels drag as
        # the robot turns in to climb. The two footplates are not alike.
        for _ in range(155):
            u,v = np.clip(rng.normal(.5,[.137,.188]),.12,.88)
            x,y = x0+u*(x1-x0),y0+v*(y1-y0)
            a,b = rng.uniform(.02,.088),rng.uniform(.018,.105)
            theta = rng.uniform(-np.pi,np.pi)
            c,d = np.cos(theta),np.sin(theta)
            xy = [(0.,b),(.67*a,.63*b),(a,.15*b),(.19*a,-.57*b),(-.4*a,-b),(-a,.66*b)]
            q = [(np.clip(x+c*i-d*j,x0+.01,x1-.01),np.clip(y+d*i+c*j,y0+.023,y1-.023),z+.00082)
                 for i,j in xy]
            bag.add('match_rubber',q,[[0,1,2,3,4,5]])
        # Irregular rub-through and many short radial marks on the worn paint.
        for _ in range(265):
            x = rng.uniform(x0+.04,x1-.02)
            y = rng.uniform(y0+.037,y1-.037)
            l = min(x1-x-.01, x-x0-.01, .004+rng.exponential(.011))
            tip = l*np.clip(rng.normal(0,.82),-1.7,1.7)
            w = rng.uniform(.002,.015)
            tips = np.clip([y-tip,y+tip],y0+.026,y1-.026)
            vs = [(x-l,tips[0],z+.0011),(x,y-w,z+.0011),
                  (x+l,tips[1],z+.0011),(x,y+w,z+.0011)]
            chip = 'match_wear' if x0 > FM.CX else 'match_dull'
            bag.add(chip if rng.random()<.43 else 'match_rubber',vs,[[0,1,2,3]])

    for centre,y0,y1 in FM.bump_spans():
        name = 'red' if centre > FM.CX else 'blue'
        for d in (-1,1):
            left,right = sorted((centre+.001*d,centre+(FM.BUMP_HALF-.002)*d))
            zleft,zright = (FM.bump_ramp(abs(x-centre))+.00065 for x in (left,right))
            panel(name,left,right,y0+.004,y1-.004,zleft,zright)
            for _ in range(32):
                u = rng.uniform(left+.06,right-.06)
                v = rng.uniform(y0+.04,y1-.04)
                a,b = rng.uniform(.008,.054),rng.uniform(.001,.005)
                dz = rng.uniform(-.021,.021)
                pts = [(u-a,v-dz),(u,v-b),(u+a,v+dz),(u,v+b)]
                q = [(x,y,FM.bump_ramp(abs(x-centre))+.0014) for x,y in pts]
                bag.add('match_'+name+'_rub',q,[[0,1,2,3]])

    for al in ('blue','red'):
        point = FM.place(al)
        # A persistent amber indicator low behind the clear red face.
        # The return ramp and the path of the ball are above it.
        if al in cfg.get('indicators', {}):
            u,v,z = cfg['indicators'][al]
            a,b,c = point([FM.HX+u,FM.CY+v,z])
            bag.box('match_lens',a,b,c-.048,.058,.129,.075)
            a,b,c = point([FM.HX+u-.034,FM.CY+v,z])
            bag.box('match_amber',a,b,c-.021,.008,.069,.038)
            bag.box('match_lens',a,b,c-.042,.010,.133,.020)
        # Shallow, pressed horizontal highlights on the kick plates.
        # Leave the aluminium rails and the printed strip untouched.
        for _,y in FM.STATIONS:
            a,b,c = point([.00062,y,.022])
            bag.box('match_tread',a,b,c,.00085,1.764,.902)
            for z in np.arange(.037,.916,.032):
                a,b,c = point([.0012,y,z])
                bag.box('match_ridge',a,b,c,.00046,1.764,.0057)
        for side in (-1,1):
            # Holes in the vinyl are outside the printed image.
            y = FM.CY + side*(FM.HUB/2+.006)
            for dx in (-.551,.551):
                for z in (.115,.315,.575,.91,1.008):
                    bag.ball('match_heads',point([FM.HX+dx,y,z]),.008,6,4)
            for dx in (-.39,0.,.39):
                bag.ball('match_heads',point([FM.HX+dx,y,.205]),.009,6,4)
            # Returns sit behind the low clear opening. A metal edge follows
            # the actual bottom rail, leaving the roller slit unobstructed.
            x = FM.HX + side*(FM.HUB/2-.006)
            for h in (.088,.492):
                a,b = [point([x,FM.CY+u,h]) for u in (-.557,.557)]
                bag.tube('match_edge',[a,b],[.0065,.0065],6)
                for end in (-.53,.53):
                    bag.ball('match_heads',point([x,FM.CY+end,h]),.011,6,4)
            # Retainers at the alliance face of each clear hub window.
            px,py,pz = point([FM.HX-FM.HUB/2-.004,FM.CY+side*.534,0])
            for h in (.194,.738):
                bag.box('match_heads',px,py,h,.018,.098,.012)
            # Six ties around each sloping edge of the net.
            for t in np.linspace(.12,.96,6):
                dx = .174 + t*(.855-.174)
                a = point([FM.HX+dx,FM.CY+side*.706,1.317+2*dx])
                b = point([FM.HX+dx,FM.CY+side*.706,1.278+2*dx])
                bag.tube('match_edge',[a,b],[.007,.006],5)
            for t in np.linspace(-.36,.36,4):
                bag.ball('match_heads',point([FM.HX+side*.572,FM.CY+t,1.827]),.008,6,4)
        # A retaining loop is visible low on the alliance end rail.
        curve = [point([FM.HX-FM.HUB/2+u,FM.CY,z]) for u,z in
                 ((.018,.285),(-.003,.244),(-.003,.196),(.004,.169))]
        bag.tube('match_heads',curve,[.0055]*4,6)
    parts = bag.objects('hardware')
    job['static'].extend(dict(o,role='field') for o in parts)
    return dict(pieces=len(parts),faces=sum(len(q['faces'])for q in parts),seed=cfg['seed'])


def field(job, cfg):
    """Optics on the existing, separate clear CAD panels and printed signs."""
    if not job.get('cad') or not job['event_look'].get('clear_ids'):
        raise ValueError('Field detail needs CAD with clear panels separated for ID masks')
    for key, material in cfg.get('materials',{}).items():
        if key not in job['materials']:
            raise KeyError(f'No field material {key}')
        job['materials'][key].update(material)
    # The diagonals behind the clear faces are mirrored between hubs.
    # Reflect the blue half of the joined brace mesh about its own centre.
    # Its horizontal rails come in pairs, so the set of rails is unchanged.
    if cfg.get('hardware',{}).get('mirror_braces'):
        brace, = [p for p in job['static'] if p.get('name')=='liner_hub_brace']
        blue = {i for i,p in enumerate(brace['verts']) if p[0] < FM.CX}
        for i in blue:
            v = brace['verts'][i]
            v[0] = 2*FM.HX-v[0]
        for face in brace['faces']:
            if face[0] in blue:
                face.reverse()
    result = {k:cfg[k] for k in ('panels','print','paint') if k in cfg}
    if 'hardware' in cfg:
        result['hardware'] = hardware(job, cfg['hardware'])
    return result


def apply(job, truth, settings, level, dst):
    """Each selected level includes all preceding levels."""
    detail = {'level': level, 'carpet': carpet(job, settings['carpet'], dst)}
    if level in ('field', 'arena'):
        detail['field'] = field(job, settings['field'])
    if level == 'arena':
        import arena_venue
        detail['arena'] = arena_venue.apply(job, settings['arena'], dst)
    job['event_look']['detail'] = truth['event_look']['detail'] = detail
