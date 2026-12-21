"""Optional gym walls, raised lettering and round lamps in end cameras."""
import cv2
import numpy as np


def gym(bag, cfg):
    def sign(x, direction, y0, z0, width, text):
        # Convert the strokes into horizontal strips. A wall, no imported artwork.
        glyph = np.zeros((42,450),np.uint8)
        cv2.putText(glyph,text,(3,32),cv2.FONT_HERSHEY_DUPLEX,1.3,255,3)
        xx = np.nonzero(glyph)[1]
        dx = width / (xx.max()-xx.min()+1)
        for row,data in enumerate(glyph):
            edges, = np.nonzero(np.diff(np.r_[0,data>127,0]))
            for a,b in edges.reshape(-1,2):
                y = y0+direction*dx*((a+b-1-xx.max()-xx.min())*.5)
                bag.box('gym_ink',x,y,z0+(32-row)*dx,.036,(b-a)*dx,dx*1.03)

    for side, x, direction in [('blue',cfg['west'],1), ('red',cfg['east'],-1)]:
        bag.box('hall_wall',x,1.,0.,.21,27.,10.6)
        front=x+direction*.13
        for y in np.arange(-10.,14.,3.9):
            bag.box('hall_rail',front,y,0.,.024,.063,10.)
        bag.box('gym_ink',front,1.,2.86,.071,27.,.121)
        for y in np.arange(-9.,12.,2.6):
            bag.box('drape',front,y,0.,.15,2.,2.27)
            bag.box('hall_rail',front+.1*direction,y,0.,.07,.03,2.27)
        for y in cfg.get('windows',{}).get(side,[]):
            bag.box('hall_rail',front,y,3.64,.11,2.28,1.99)
            for col in (-.51,.51):
                for h in (3.72,4.85):
                    bag.box('gym_glass',front+.063*direction,y+col,h,.08,.94,1.74 if h<4 else .65)
        if 'balcony' in cfg:
            high = cfg['balcony']
            edge = front+direction*1.23
            bag.box('hall_beam',front+direction*.62,1.,high-.14,1.31,27.,.18)
            bag.box('hall_rail',edge,1.,high+1.02,.047,27.,.05)
            bag.box('gym_rail',edge,1.,high,.028,27.,.81)
            for y in np.arange(-10.,14.,1.19):
                bag.box('hall_rail',edge,y,high,.043,.042,1.07)
                if int(y) % 3 == 0:
                    bag.box('hall_fixture',front+direction*.35,y,high-.21,.27,.76,.045)
        for y,z,w,label in cfg.get('signs',{}).get(side,[]):
            sign(front+direction*.08,direction,y,z,w,label)
        if 'stripe' in cfg:
            z,h = cfg['stripe']
            bag.box('gym_pad',front+.245*direction,1.,0.,.085,27.,z)
            bag.box('gym_band',front+.245*direction,1.,z,.08,27.,h)
            for y,z0,w,label in cfg.get('pad_print',{}).get(side,[]):
                sign(front+.31*direction,direction,y,z0,w,label)
        if side in cfg.get('end_screen',{}):
            y,z,w = cfg['end_screen'][side]
            u = front+.47*direction
            h = w*.5625
            bag.box('hall_black',u,y,z-.087,.09,w+.18,h+.19)
            bag.box('gym_screen',u+.072*direction,y,z,.071,w,h)
            for f,mat in ((-.243,'gym_red'),(.243,'gym_blue')):
                v = y+direction*w*f
                bag.box(mat,u+.12*direction,v,z+.03,.023,w*.471,h*.102)
                bag.box('gym_veil',u+.12*direction,v,z+h*.18,.023,w*.462,h*.25)
                bag.box('gym_veil',u+.12*direction,v,z+h*.51,.023,w*.471,h*.27)
                bag.box(mat,u+.14*direction,v,z+h*.56,.019,w*.034,h*.091)
        for y in cfg.get('panels', []):
            for h in (3.4,5.1):
                bag.box('gym_panel',front+.08*direction,y,h,.116,2.73,1.56)

    if 'stage' in cfg:
        stage(bag, cfg['stage'])
    bag.box('hall_back',8,-12.,5.46,56,.13,5.15)
    for x in np.arange(-12.,31.,4.):
        bag.box('gym_glass',x,-11.9,5.93,2.2,.08,1.34)
    if 'bleachers' in cfg:
        seats = cfg['bleachers']
        if 'spectators' in seats:
            from venue import fan_sections
            fan_sections(bag, np.random.default_rng(seats['seed']),
                         *seats['span'], seats['near'], seats['spectators'], tiers=True)
        for i in range(seats['rows']):
            y = seats['front']-i*.46
            z = seats['height']+.29*i
            bag.box('gym_pad',8,y,z,29.,.61,.32)
            for aisle in seats['aisles']:
                bag.box('hall_rail',aisle,y+.018,z+.02,.83,.61,.32)
    for x in np.arange(cfg['west']+2,cfg['east'],cfg['spacing']):
        for y in np.arange(-9.7,11.,cfg['spacing']):
            z = cfg['height']
            bag.tube('hall_beam',[(x,y,z+.18),(x,y,z+.45),(x,y,10.8)],[.217,.055,.018])
            bag.tube('hall_fixture',[(x,y,z+.11),(x,y,z+.21)],[.155,.224],12)


def stage(bag, cfg):
    """Projector screens, curtaining and a flag behind the scoring table."""
    y=cfg['back']
    bag.box('hall_wall',8,y,0.,38.,.11,11.)
    for x in np.arange(-9.,27.,.29):
        bag.box('drape',x,y+.14,0.,.28,.11,4.8)
    if 'catwalk' in cfg:
        high = cfg['catwalk']
        bag.box('hall_beam',8.,y+.65,high,38.,1.28,.2)
        bag.box('hall_rail',8.,y+1.24,high+1.1,38.,.043,.044)
        if cfg.get('infill'):
            bag.box('gym_rail',8.,y+1.235,high,38.,.032,.84)
            for x in np.arange(-4.,22.,3.18):
                bag.box('hall_fixture',x,y+.78,high-.08,1.18,.21,.043)
        for x in np.arange(-9.,27.,1.12):
            bag.box('hall_rail',x,y+1.24,high,.041,.042,1.12)
    if cfg.get('banners'):
        from arena_venue import placard
        from venue import Bag
        sign = Bag()
        placard(sign)
        for x in cfg['banners']:
            for material, points in sign.v.items():
                bag.add(material, [(x+(b+4.69),y+.26+(26.745-a),.91*z-.46)
                                   for a,b,z in points], sign.f[material])
    for x in cfg['projectors']:
        w=cfg['width']
        h=w*.5625
        z=cfg['bottom']
        bag.box('hall_black',x,y+.23,z-.077,w+.16,.11,h+.15)
        bag.box('gym_screen',x,y+.31,z,w,.08,h)
        # Low-contrast projected field and colour strips. No camera image.
        for dx,mat in ((-.24,'gym_red'),(.24,'gym_blue')):
            bag.box(mat,x+dx*w,y+.36,z+.03,w*.44,.02,h*.071)
            bag.box('gym_veil',x+dx*w,y+.36,z+h*.16,w*.44,.02,h*.24)
            bag.box('gym_veil',x+dx*w,y+.36,z+h*.51,w*.475,.02,h*.29)
            bag.box(mat,x+dx*w,y+.38,z+h*.60,w*.048,.02,h*.064)
        if not cfg.get('flag',True):
            continue
        z+=h+.28
        bag.box('hall_wall',x,y+.11,z,3.04,.04,1.51)
        for s in (-1,1):
            bag.box('gym_flag',x+s*1.14,y+.15,z,.76,.041,1.51)
        for i,wid in enumerate((.046,.046,.52,.81,.95,.64,.44,.23,.14)):
            bag.box('gym_flag',x,y+.15,z+.16+i*.124,wid,.04,.126)


def curtain(bag, cfg):
    for x in np.arange(cfg['start'],cfg['end'],.192):
        bag.box(cfg['material'],x,cfg['back'],0.,.201,.063,cfg['height'])
        bag.box(cfg['material'],x+.032,cfg['back']+.041,0.,.094,.062,cfg['height'],.12)
