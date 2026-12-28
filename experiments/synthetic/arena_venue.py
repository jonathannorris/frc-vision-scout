"""Optional sideline detail for the event look.

All print is drawn from type and lines. The crew, cables and furniture are
actual objects in all three views. Nothing here takes a broadcast image.
"""
from __future__ import annotations

import hashlib

import cv2
import numpy as np

import venue


def boards(path, cfg):
    """The small repeating print on the rink boards, seen at a grazing angle."""
    rng = np.random.default_rng(cfg['seed'])
    repeats = cfg['repeat']
    step, h = 396, 420
    w = repeats*step
    img = np.empty((h,w,3), np.uint8)
    img[:] = cfg['paper'][::-1]
    ink = (44,37,41)
    for x in range(0,w,step):
        y = 86 + rng.integers(-2,3)
        cv2.rectangle(img,(x+14,y-47),(x+46,y+55),(37,39,132),-1)
        for v in range(-31,51,13):
            cv2.rectangle(img,(x+25,y+v),(x+34,y+v+7),(151,151,171),-1)
        cv2.putText(img,cfg['sponsor'],(x+73,y+30),cv2.FONT_HERSHEY_COMPLEX,
                    1.15,(58,53,103),3,cv2.LINE_AA)
        # An angular badge at this scale only resolves to a chain of dark lines.
        cx = x+307
        for p in [[(-27,3),(-34,-27),(5,-13)],[(2,-4),(23,-32),(35,-14),(16,3)]]:
            cv2.polylines(img,[np.int32(p)+np.int32([cx,y])],True,ink,6,cv2.LINE_AA)
        cv2.ellipse(img,(cx,y-11),(15,12),0,0,360,ink,5,cv2.LINE_AA)
        cv2.putText(img,cfg['event'],(cx-47,y+37),cv2.FONT_HERSHEY_DUPLEX | cv2.FONT_ITALIC,
                    1.0,ink,4,cv2.LINE_AA)
        for dx in (66,218):
            cv2.circle(img,(x+dx,y-21),3,(113,107,114),-1,cv2.LINE_AA)
        cv2.line(img,(x+2,0),(x+1,h),(160,156,156),2)
    img = cv2.GaussianBlur(img,(5,5),1.06)
    if not cv2.imwrite(str(path),img):
        raise OSError(f'Could not write {path}')
    return hashlib.sha256(path.read_bytes()).hexdigest()


def control_desk(bag, rng):
    """Pleats, paperwork, patch leads and field-facing monitor backs."""
    for x in np.arange(4.51,11.98,.097):
        d = rng.uniform(.016,.054)
        verts = [(x+u,-3.16+u*v,z) for z,v in ((.009,d*14),(.762,d*5))
                 for u in (0,.046)]
        verts.extend([(x+.097,-3.16,z) for z in (.009,.762)])
        bag.add('skirt',verts,[[0,1,3,2],[1,4,5,3]])
    for x in [4.84,5.89,6.72,8.65,9.87,10.89,11.47]:
        for _ in range(4):
            bag.box('paper',x+rng.normal(0,.031),-3.227,.787+rng.normal(0,.0016),
                    .23,.163,.007,rng.uniform(-.26,.26))
        # Small status lamps, lids and a few water bottles break up the desk edge.
        bag.box('device_dark',x+.19,-3.195,.784,.137,.127,.057)
        bag.box('screen',x+.206,-3.128,.806,.061,.007,.024)
        if rng.random()<.74:
            bag.tube('desk_plastic',[(x-.18,-3.24,z) for z in (.787,.921,.945,.969)],
                     [.036,.035,.016,.015],8)
            bag.box('screen',x-.18,-3.24,.967,.033,.032,.013)
        for k in range(2):
            u = x+.056*k
            bag.tube('tripod',[(u-.02,-3.369,.796),(u,-3.158,.793),(u+.014,-3.087,.742),
                               (u+.061,-3.061,.365),(u+.076,-3.058,.082),
                               (u+.09,-3.02,.014),(u+.34,-3.04,.007)],[.009]*7,5)
    for x in (5.24,7.85,10.41):
        bag.box('device_dark',x,-3.315,.78,.085,.116,.223)
        bag.box('device_dark',x,-3.28,.964,.469,.058,.291)
        bag.box('device_grey',x,-3.246,1.044,.186,.016,.11)
        for j in range(6):
            bag.box('rubber_mat',x-.112+j*.027,-3.239,1.186,.014,.015,.032)
    for x,mat in ((8.82,'desk_bin'),(10.47,'cart_red')):
        bag.tube(mat,[(x,-2.994,.013),(x,-2.994,.415)],[.099,.143],9)
        bag.tube(mat,[(x,-2.994,.382),(x,-2.994,.416)],[.152,.154],9)
    for x in (5.51,6.32,7.79,8.33,9.41,9.74,10.19,11.34):
        bag.box('desk_plastic',x,-3.17,.71,.121,.039,.083)
        bag.box('paper',x,-3.142,.732,.097,.012,.06)
        for z in (.738,.754,.771):
            bag.box('tripod',x,-3.131,z,.065,.008,.006)
    # Folded supports, a bright case and the tablet at the official's end.
    for x in (3.87,12.53):
        for u in (-.25,.25):
            bag.tube('steel_rail',[(x+u,-3.12,.012),(x-u,-3.12,.742)],[.018]*2,6)
        bag.box('paper',x,-3.118,.712,.85,.53,.053)
        bag.box('desk_plastic',x+.28,-3.101,.79,.095,.084,.21)
        bag.box('desk_bin',x-.21,-3.127,.48,.281,.185,.235)
        bag.box('device_dark',x,-3.08,.824,.57,.051,.38)
        bag.box('screen',x,-3.048,.846,.50,.008,.319)
        for j in range(5):
            bag.box('desk_bin',x-.109,-3.034,.877+.059*j,.18+.019*j,.006,.016)


def tripod(bag, x, y):
    """Foot locks, headset lead, pan handle, viewfinder and tally lamp."""
    for angle in (0.,2*np.pi/3,4*np.pi/3):
        c,s = np.sin(angle),-np.cos(angle)
        for k in (.25,.54):
            z = .08+1.17*k
            r = .55*(1-k)
            bag.box('device_grey',x+r*c,y+r*s,z,.052,.047,.038)
        bag.box('tripod',x+.55*c,y+.55*s,.031,.083,.086,.066)
    bag.box('tripod',x,y,1.691,.123,.092,.062)
    bag.box('cart_red',x,y+.047,1.708,.042,.01,.025)
    bag.box('screen',x,y+.309,1.565,.178,.024,.108)
    bag.box('tripod',x,y+.331,1.665,.202,.098,.024)
    bag.box('tripod',x,y+.343,1.581,.047,.057,.076)
    for s in (-1,1):
        bag.tube('tripod',[(x+s*.111,y+.04,1.332),(x+s*.154,y+.147,1.364),
                           (x+s*.17,y+.271,1.283)],[.027,.018,.018],6)
    for j in range(3):
        points = [(x-.067+j*.011,y+.196,1.49),(x-.097,y+.21,1.145),
                  (x-.194+j*.031,y+.22,.747),(x-.246,y+.265,.232),
                  (x-.314,y+.46,.042)]
        points.extend((x-.381+.53*np.cos(t), y+.529+.156*np.sin(t)+.03*j,.018)
                      for t in np.linspace(0,7.6,19))
        bag.tube('tripod',points,[.007]*len(points),5)


def sideline(bag, cfg):
    rng = np.random.default_rng(cfg['seed'])
    tripod(bag,*cfg['seating']['camera'])
    control_desk(bag,rng)
    # Soft yellow caps near the rail. The striped cable ramp has an inset lid.
    for x in np.arange(1.55,16.47,1.81):
        bag.box('cable_lid',x,8.496,-.014,.417,.187,.021)
    for y in np.arange(8.75,12.96,.43):
        bag.box('cable_rib',8.68,y,.009,.195,.167,.008)
        for j in range(4):
            bag.box('cart_red',8.607+j*.049,y,.018,.014,.104,.003)
    for x in (8.49,8.87):
        bag.box('cable_lid',x,10.874,.009,.046,4.897,.012)
    # Tripod-mounted cameras outside the two near corners.
    for x in (3.51,16.01):
        for dx,dy in ((-.186,.117),(.186,.117),(0,-.191)):
            bag.tube('tripod',[(x+dx,10.632+dy,.007),(x,10.632,1.092)],[.012,.013],5)
        bag.box('tripod',x,10.632,1.07,.075,.083,.264)
        bag.box('device_dark',x,10.58,1.319,.146,.19,.083)
    for x in (.36,16.26):
        bag.box('tripod',x,8.31,.02,.021,.022,.73)
        bag.box('device_dark',x,8.31,.619,.06,.067,.088)
        bag.box('steel_rail',x,8.31,.006,.188,.16,.022)
    # The score displays are tilted toward the rail officials. Their thin
    # edges cross the numbers of passing robots in the wide camera.
    for x in (4.24,12.27):
        bag.box('tripod',x,8.43,.01,.024,.027,1.17)
        bag.box('steel_rail',x,8.43,.01,.224,.211,.023)
        for mat,w,h,d in (('device_dark',.411,.286,0),('steel_rail',.396,.261,.009),
                          ('tripod',.368,.239,.014),('screen',.305,.181,.019),
                          ('device_dark',.283,.154,.025)):
            corners = [(x+a*w,8.43+d-b*h*.68,1.226+b*h*.73)
                       for a,b in [(-.5,-.5),(.5,-.5),(.5,.5),(-.5,.5)]]
            bag.add(mat,corners,[[0,1,2,3]])
        for j in range(3):
            bag.box('device_grey',x-.085+.085*j,8.504,1.185,.061,.014,.009)
        bag.box('paper',x,8.432,.918,.24,.008,.152)
        for d in (.957,.986,1.014):
            bag.box('device_grey',x,8.441,d,.15,.006,.006)


def placard(bag):
    """Small hanging tournament sign beyond the other field."""
    x, y = 26.745, -4.69
    bag.box('hall_banner',x,y,3.64,.035,2.74,2.16)
    def stroke(mat, points, radius=.058, offset=.04):
        bag.tube(mat,[(x-offset,y-a,z) for a,z in points],[radius]*len(points),6,(1,0,0))
    stroke('stage_red',[(-.825,4.68),(-.453,5.341),(-.065,4.68),(-.825,4.68)], .081)
    stroke('stage_blue',[(.086,5.),(.47,5.418),(.855,5.),(.47,4.56),(.086,5.)],.083)
    stroke('hall_black',[(.362*np.cos(a),4.958+.362*np.sin(a)) for a in np.linspace(0,2*np.pi,17)],.07,.083)
    letters = [[[(0,0),(0,1),(.87,1)],[(0,.54),(.64,.54)]], [[(.24,1),(.24,0)]],
               [[(0,0),(0,1),(.72,1),(1,.78),(.63,.47),(0,.47)],[(.41,.47),(.95,0)]],
               [[(1,.91),(.18,1),(0,.69),(.93,.36),(.79,.02),(0,.04)]],
               [[(0,1),(1,1)],[(.5,1),(.5,0)]]]
    for j,paths in enumerate(letters):
        for points in paths:
            stroke('hall_black',[(a*.31+.42*j-.985+.09*b,4.04+b*.373) for a,b in points],.062)


def upper_hall(bag, cfg):
    """Stair handrails, open seats, façade above the concourse and stage rig."""
    first, rise, rows = cfg['first'], cfg['rise'], cfg['rows']
    end = first + rise * (rows-1)
    for x in cfg['stairs']:
        for dx in (-.552,.552):
            for j in range(0,rows,2):
                y,z = -20.5-j*.85, first+j*rise
                bag.box('hall_rail',x+dx,y,z,.051,.051,.97)
            bag.tube('hall_rail',[(x+dx,-20.5,first+.958),(x+dx,-20.5-.85*(rows-1),end+.958)],
                     [.033]*2,6,(1,0,0))
    y = -20.5 - rows*.85
    bag.box('hall_riser',9.,(y-33.06)/2,0.,71.,y+33.06,end)
    for x in np.arange(-23,42,2.15):
        bag.box('hall_beam',x,y,end,.041,.052,1.123)
    bag.box('hall_beam',9.,y,end+1.109,70.,.031,.058)
    # A small cluster of backlit panels. Their detail is just a few
    # individual pixels from either end camera.
    for i in range(4):
        x = 6.651 + i*.839
        bag.box('hall_black',x,y+.071,end+.396,.782,.058,.613)
        for a,b in ((-.27,.815),(.15,.75),(-.088,.66),(.10,.9)):
            bag.box('stage_cyan',x+a,y+.106,end+b,.139,.018,.079)
    if 'gallery_pose' in cfg:
        start = {m:len(v) for m,v in bag.v.items()}
    bag.box('hall_black',-24.28,-20.44,0.,.35,13.6,8.75)
    bag.box('hall_wall',-24.07,-20.66,3.75,.19,9.37,4.68)
    for i in range(9):
        yw = -24.13+i*.806
        bag.box('gallery_lit' if i%3 else 'gallery_glint',-23.94,yw,5.03,.05,.78,2.51)
        bag.box('hall_beam',-23.81,yw+.37,4.975,.163,.067,2.694)
        bag.box('hall_black',-23.875,yw,5.062,.05,.732,.16+.373*(i%3))
        if i%2:
            bag.ball('hall_black',[-23.79,yw,5.65],(.122,.128,.133),7,5)
            bag.box('hall_black',-23.75,yw,4.977,.16,.35,.588)
    for z in (4.81,7.62,7.87):
        bag.box('hall_beam',-23.78,-20.88,z,.187,9.01,.139)
    if 'gallery_pose' in cfg:
        # Place the window bank on another wall. Centre in metres, yaw in degrees.
        x,y,z,angle = cfg['gallery_pose']
        c,s = np.cos(np.radians(angle)),np.sin(np.radians(angle))
        for mat,verts in bag.v.items():
            i = start.get(mat,0)
            if i < len(verts):
                local = np.asarray(verts[i:]) - [-23.94,-20.9,6.285]
                verts[i:] = np.round(local @ [[c,s,0],[-s,c,0],[0,0,1]] + [x,y,z],4).tolist()
    # Speakers suspended from the lighting trusses, individually pitched.
    for x,y in ((-.631,-5.04),(15.681,-6.11)):
        for d in (-.26,.26):
            bag.tube('hall_black',[(x+d,y,8.71),(x+d,y,10.78)],[.025,.025],5)
        for j in range(5):
            bag.box('hall_black',x,y+j*j*.024,8.24+.219*j,.858,.518,.206)
            bag.box('stage_case',x,y+j*j*.024+.264,8.273+.219*j,.809,.019,.167)
        bag.box('hall_black',x,y,9.361,.97,.61,.053)
    placard(bag)


def outside(bag):
    # Black mats and padded equipment cases behind the station walls.
    for x, y in ((19.37,1.32),(-2.27,-.327)):
        bag.box('skirt',x,y,-.032,4.52,5.98,.013)
        for dx in (-.97,0.,1.01):
            bag.box('tripod',x+dx,y-.632,.08,.823,.592,.58)
            bag.box('chair_dark',x+dx,y-.625,.653,.84,.619,.047)
            bag.box('steel_rail',x+dx,y-.327,.441,.163,.021,.040)
            for a in (-.38,.38):
                bag.box('chair_dark',x+dx+a,y-.318,.063,.032,.031,.586)
            for a in (-.31,.31):
                bag.ball('tripod',[x+dx+a,y-.45,.056],.056,6,4)
    for x0,x1 in ((-1.,7.29),(10.11,17.01)):
        for j,x in enumerate(np.arange(x0,x1,.108)):
            bag.box('skirt',x,13.317,.16,.024+.019*(j%3),.031,.841)
        bag.box('tripod',(x0+x1)/2,13.32,.991,x1-x0,.049,.035)


def fixture_map(event, cfg):
    """Project the visible faces from the stage rig into calibrated cameras."""
    import synth_camera as SC

    for name, response in cfg.get('optics', {}).items():
        camera = event['view_fits'][name]
        style = event['finish'][name]
        style.update(response.get('response',{}))
        lights = []
        for index, sigma, rgb in response.get('glare',[]):
            x,y,z,r = cfg['seating']['hall']['spots'][index]
            center = [x,y+.15,z-.025]
            uv, top = SC.project(camera['fitted'],[center, [*center[:2],center[2]+r]])
            if not all(0 <= q < limit for q,limit in zip(uv,camera['size'])):
                continue
            radius = float(np.linalg.norm(uv-top))
            if not (0 < radius < 60 and 0 < sigma < 50 and len(rgb) == 3):
                raise ValueError('Invalid stage light dimensions')
            lights.append([*uv.tolist(),radius,sigma,rgb])
        if lights:
            style['fixture_scatter'] = lights


def apply(job, cfg, dst):
    """The board is generated after the venue cache, including on cache hits."""
    digest = boards(dst/'tags'/'venue_board.png',cfg['board'])
    fixture_map(job['event_look'],cfg)
    bag = venue.Bag()
    bag.precision = 4
    sideline(bag,cfg)
    for name,spec in cfg['materials'].items():
        job['materials'].setdefault(name, {}).update(spec)
    objects = bag.objects('sideline')
    if 'gym' in cfg:
        from district_gym import gym
        room = venue.Bag()
        gym(room,cfg['gym'])
        objects.extend(room.objects('gym',camera_only=True,views_only=not cfg['gym'].get('show_field',False)))
        if 'curtain' in cfg['gym']:
            from district_gym import curtain
            screen = venue.Bag()
            curtain(screen,cfg['gym']['curtain'])
            objects.extend(screen.objects('curtain',camera_only=True))
    if cfg.get('drape_panels'):
        drapes = venue.Bag()
        for panel in cfg['drape_panels']:
            drapes.box(*panel)
        objects.extend(drapes.objects('drapes',camera_only=True))
    if 'audience' in cfg['seating']:
        room = venue.Bag()
        upper_hall(room,cfg['seating']['audience'])
        for panel in cfg.get('gallery_panels', ()):
            room.box(*panel)
        objects.extend(room.objects('gallery',camera_only=True,views_only=True))
        extra = venue.Bag()
        outside(extra)
        objects.extend(extra.objects('foyer'))
    for obj in objects:
        # a modelled person has several surfaces, checked when people_kit.finish makes them
        if obj['kind'] != 'person' and obj['mat'] not in job['materials']:
            raise KeyError(obj['mat'])
    job['static'].extend(objects)
    if 'flags' in cfg:
        import flags
        flags.put(job,cfg['flags'],dst)
    return dict(board_sha256=digest, sideline_meshes=len(objects))
