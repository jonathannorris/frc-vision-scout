"""Parametric roller towers and slide-out baskets, in local metres.

The chassis holds the drive and uprights. The light strips, rails and printed
panels travel with the tray. Use the same outlet positions for geometry,
staging, launch, and the aiming pivots. No per-team geometry switches.
"""
from __future__ import annotations

import numpy as np

import robot_kit as rk
import sleeve


def badge(body, team, x, z, mat, width):
    # Rear-facing stencil on the roller guard.
    step = width / len(team)
    for j, digit in enumerate(str(team)):
        for contour in sleeve.vinyl(digit, 'sport', .26):
            body.sheet(mat, [(x, step * (len(team)/2-j-.9*u), z+.072*(v-.5))
                             for u, v in contour])


def belt_bank(k, x, span, top, ribs, accent):
    """Chain loops around a rising feeder with a radiused bottom turn."""
    for i, y in enumerate(np.linspace(-span, span, ribs)):
        path = [(x+.18, y, .188), (x+.054, y, .188), (x-.023, y, .212),
                (x-.071, y, .258), (x-.085, y, .336), (x-.085, y, top-.027),
                (x-.069, y, top), (x-.024, y, top), (x-.006, y, top-.024),
                (x-.006, y, .311), (x+.03, y, .267), (x+.18, y, .238)]
        k.tube('belt', path, [.017]*len(path), 8, ref=(0,1,0))
        sign = 1 if y >= 0 else -1
        for dy in (-.016, .016):
            k.tube(accent if i in (0,ribs-1) else 'fabricator',
                   [(u,v+dy,w) for u,v,w in path], [.012 if i in (0,ribs-1) else .007]*len(path), 6, ref=(0,1,0))
        for p, q in zip(path, path[1:]):
            for u, v, w in np.linspace(p, q, max(1, round(np.linalg.norm(np.subtract(p,q))/.023)), endpoint=False):
                k.cyl('machined', (u,v+sign*.017,w), (u,v+sign*.025,w), .004, 6)
        for u,z in [(x-.044,top-.036),(x-.042,.263),(x+.149,.214)]:
            k.gear(u,y+sign*.012,z,.031,accent)


def upper(k, data, bank, rng, team):
    import competition_kit as ck
    pts = np.array(list(bank['outlets'].values()))
    x, y, h = pts.mean(axis=0)
    top = h - .057
    trim, accent = data['frame'], data['accent']
    width, drive = data['span']/2, data['drive']
    rear = x-.092
    turn = bank['kind'] == 'turret'
    post = top-.184 if turn else top
    for side in (-1,1):
        b = side*width
        dx = data.get('lean',0.)
        for offset in (-.074,.071):
            k.bar(trim,(x+offset+dx,b,.156),(x+offset,b,post),.023,.026)
        k.gusset(b,[(x-.082+dx,.16),(x+.077+dx,.17),(x-.058+dx,min(.278,post))],accent,side)
        k.bar(accent,(x-.082,b,post),(x+.083,b,post),.015,.021)
        k.bar(trim,(x-.068+dx,b,.171),(x+.061,b,post-.012),.016)
        for j in range(1 if turn else 3):
            z = .21+j*.068
            u = x+dx*.66-.04+.04*j
            rk._motor(k,(u,b,z),(0,-side,0),L=.088,r=.028,cap=accent)
            k.gear(u,b+side*.012,z,.027,accent)
        ck.cables(k,x,b+side*.014,.174,.068,post-.205,rng,7,trim)
        if data.get('cheek'):
            k.extrude(data['cheek'],[(rear,b,.18),(x+.078,b,.18),(x+.073,b,post-.05),
                                     (x+.032,b,post),(rear,b,post-.028)], [0,side*.006,0])
        if data.get('strut'):
            k.bar(data['strut'],(x-.064,b,post-.024),(.065,side*.345,.167),.018,.022)
    k.bar(trim,(x,-width,.176),(x,width,.176),.037)
    if data.get('gusset_truss'):
        # Open aluminium bays below the flywheel. Keep the rear drive visible.
        mat = data['gusset_truss']
        for end in (-1,1):
            for y0,y1 in ((0.,.14),(.25,.14)):
                k.bar(mat,(x-.079,end*y0,.173),(x-.079,end*y1,post-.012),.021,.028)
            for offset in (-.086,.087):
                k.bar(mat,(x,end*width,.169),(x+offset,end*width,post),.025,.019)
        k.bar(mat,(x-.079,-width,post-.005),(x-.079,width,post-.005),.026)
    if data.get('hooks'):
        for v in (-width+.047,width-.047):
            path = [(x+.09,v,.238),(x+.09,v,.451),(x+.046,v,.539),
                    (x-.014,v,.547),(x-.053,v,.527),(x-.058,v,.493)]
            k.tube('machined',path,[.012]*len(path),8,ref=(0,1,0))
            k.bar('black_oxide',(x+.088,v,.356),(x+.012,v,.501),.023,.015)
            k.gear(x+.088,v,.356,.034,'machined')
    if data.get('top_strip'):
        lamp = data['top_strip']
        path = [(x+dx,-width+2*width*t,top+dz) for dx,t,dz in lamp['path']]
        for p,q in zip(path,path[1:]):
            k.bar(lamp['mat'],p,q,lamp.get('width',.018),.017)
    if data.get('side_cards'):
        # A removable sponsor panel can stand outside either drive plate.
        for side in (-1,1):
            v = side*(width+.036)
            for j,card in enumerate(data['side_cards']):
                u,z,w,h,ink = card
                k.bar(trim,(x,side*width,min(z,post)),(u,v,z),.012)
                k.box('newsprint',u,v,z-h/2,w,.005,h)
                k.card((u,v+side*.003,z),(0,side,0),w,h,ink,63+j)
    if data.get('spokes'):
        for side in (-1,1):
            v = side*(width+.04)
            for z,r in data['spokes']:
                k.cyl('newsprint',(x,v,z),(x,v+side*.012,z),r,20)
                k.gear(x,v+side*.012,z,r*.54,trim)
    if data.get('carriage'):
        # Guide bushings, sliding forks and crossbar of a compact climber.
        rail = data['carriage']
        for side in (-1,1):
            v = side*rail['span']/2
            k.bar(rail['frame'],(x-.065,v,top),(x+.23,v,top),.028,.031)
            for u in (x-.048,x+.166):
                k.box('machined',u,v,top-.022,.062,.048,.04)
                k.cyl('black_oxide',(u,v,top+.017),(u,v,top+.026),.008)
            k.bar(rail['frame'],(x-.066,v,top+.008),(x-.124,v,top-.063),.027,.024)
        k.roller(x+.081,top+.006,.019,'machined',rail['span']/2,3,rail['frame'])
    if data.get('placard'):
        face = data['placard']
        h = face['height']
        u = face['x']
        for side in (-1,1):
            k.bar(trim,(u,side*width,.161),(u,side*width,.199+h),.019)
            k.bar(trim,(x,side*width,post-.015),(u,side*width,.194+h),.017)
        k.box(face['mat'],u,0,.188,.012,width*2,h)
        rows = face.get('rows',1)
        for i in range(rows):
            k.card((u-.008,0,.188+h*(i+.5)/rows),(-1,0,0),
                   width*1.91,h*.94/rows,face.get('ink','rear'),37+i)
    if turn:
        for side in (-1,1):
            k.bar(trim,(x+.069*side,-width,post),(x+.069*side,width,post),.023)
        if data.get('ring'):
            for u,v,z in pts:
                r = data['ring']['radius']
                for a in np.arange(4)*np.pi/2:
                    path = [(u+r*np.cos(t),v+r*np.sin(t),z-.123)
                            for t in np.linspace(a+.07,a+1.49,13)]
                    k.tube(data['ring']['mat'],path,[.012]*len(path),7,ref=(0,0,1))
                    k.bar(trim,(u,v,post),(path[6][0],path[6][1],z-.127),.018,.013)
        return [ck.swivel(k,name,p,bank['turret_radius']) for name,p in bank['outlets'].items()]
    for z in np.linspace(.212,top-.044,data.get('shafts',3)):
        k.roller(x-.048,z,.022,'black_oxide',width,8,trim)
    if drive == 'chains':
        belt_bank(k,x,width-.018,top,data['ribs'],accent)
    elif drive == 'hoop':
        for i,b in enumerate(np.linspace(-width,width,data['ribs'])):
            path = [(rear,b,.228),(rear-.012,b,top-.121),(rear-.007,b,top-.065),
                    (rear+.014,b,top-.022),(x-.023,b,top),(x+.024,b,top-.002)]
            k.tube(trim,path,[.012]*len(path),8,ref=(0,1,0))
            if i and data.get('cover'):
                for p,q,r,s in zip(prev,prev[1:],path,path[1:]):
                    k.sheet(data['cover'],[p,q,s,r])
            prev = path
    elif drive == 'truss':
        for side in (-1,1):
            k.bar(accent,(rear,-side*width,.211),(rear,side*width,top-.128),.014,.021)
        k.bar(trim,(rear,-width,top-.13),(rear,width,top-.13),.018)
    elif drive != 'plain':
        raise ValueError(f'Unknown rack drive {drive}')
    if data.get('drum'):
        k.roller(rear,top-.045,data.get('radius',.043),data['drum'],width,
                 data.get('treads',5),data.get('tread','tyre'))
    if data.get('rear_rows'):
        row = data['rear_rows']
        for i,z in enumerate(row['heights']):
            k.roller(rear-.031+i*row.get('step',0.),z,row['radius'],row['shaft'],
                     width-.008,row['count'],row['tread'])
    if data.get('back'):
        k.box(data['back'],rear+(.032 if drive == 'truss' else -.018),0,.173,.01,2*width,post-.176)
        if data.get('decals'):
            k.card((rear-.024,0,.5*(post+.173)),(-1,0,0),width*1.88,post-.186,'rear',21)
    if data.get('stencil'):
        badge(k,team,rear-.052,top-.047,data['stencil'],width*1.44)
    if data.get('bridge'):
        # Two angled flanges support a shield above a narrow conveyor.
        cover = data['bridge']
        dx,z = cover['depth'],cover['height']
        for sign in (-1,1):
            side = sign*cover['width']/2
            k.bar(trim,(rear,side,.21),(rear,side,z),.026)
            k.bar(trim,(rear,side,z),(rear+dx,side,z),.021)
            k.bar('powder',(rear+dx,side,z),(rear+dx+.08,side,.236),.017)
        k.box(cover['face'],rear-.009,0,.184,.026,cover['width'],z-.214-cover.get('opening',0.))
        k.box(accent,rear-.025,0,z-.102,.018,cover['width']+.02,.038)
        k.bar(trim,(rear,-cover['width']/2,z),(rear,cover['width']/2,z),.025)
        k.bar('black_oxide',(rear+dx,-cover['width']/2,z),(rear+dx,cover['width']/2,z),.033)
    if data.get('beacon'):
        ck.beacon(k,(rear,width-.031,top-.052),data['beacon'])


def lettering(k, text, mat, a, b, v, top, front):
    """Silk-screened lettering on a sloped rail, using horizontal strips."""
    import cv2
    font = cv2.FONT_HERSHEY_DUPLEX
    (width,height),_ = cv2.getTextSize(text,font,.8,2)
    mask = np.zeros((height+4,width+3),np.uint8)
    cv2.putText(mask,text,(1,height+1),font,.8,1,2)
    for r, row in enumerate(mask):
        for start,stop in np.flatnonzero(np.diff(np.r_[0,row,0])).reshape(-1,2):
            pts = []
            for col,line in ((start,r),(stop,r),(stop,r+1),(start,r+1)):
                t = .5-np.sign(v)*.89*(col/len(row)-.5)
                pts.append((a+t*(b-a),v+np.sign(v)*.007,top+t*(front-top)-.006-line*.004))
            k.sheet(mat,pts)


def lattice(k, web, a, b, v, top, front):
    """Crossing stays clipped to a trapezoid between the front and rear rails."""
    n = web['count']
    span = web.get('span', 2)
    for sign in (-1,1):
        for i in range(-span+1,n+span):
            # From the lower to the upper edge. Trim stays that meet a post.
            u = i/n
            du = sign*span/n
            lo,hi = sorted((-u/du,(1-u)/du))
            lo,hi = max(lo,0.),min(hi,1.)
            if hi-lo <= .001:
                continue
            def pt(s):
                t = u+s*du
                z = top+t*(front-top)
                return (a+t*(b-a),v+sign*.002,.203+s*(z-.203))
            k.bar(web['mat'],pt(lo),pt(hi),web['width'])


def stencil(k, face, x, y, z):
    """An intake shield with openings cut through it. Fuel shows through the text."""
    import cv2
    font = cv2.FONT_HERSHEY_DUPLEX
    text = face['text']
    (w,h),_ = cv2.getTextSize(text,font,1.,3)
    plate = np.ones((h+20,w+24),np.uint8)
    cv2.putText(plate,text,(12,h+7),font,1.,0,3)
    for j,row in enumerate(plate):
        for start,stop in np.flatnonzero(np.diff(np.r_[0,row,0])).reshape(-1,2):
            pts = [(x,y*(2*u/len(row)-1),z-face['height']*r/len(plate))
                   for u,r in ((start,j),(stop,j),(stop,j+1),(start,j+1))]
            k.sheet(face['mat'],pts)


def basket(k, bounds, data):
    x0,x1,y,top,lip = bounds
    rail = data['rail']
    a,b = x0+.009,x1-.007
    front = lip+data.get('lift',0.)
    for sign in (-1,1):
        v = sign*(y+.006)
        p,q = (a,v,top),(b,v,front)
        k.bar(rail,p,q,.013,.016)
        k.bar(rail,(b,v,.201),q,.012,.016)
        if data.get('web'):
            lattice(k,data['web'],a,b,v+sign*.008,top,front)
        if data.get('led'):
            size = data.get('led_width',.012)
            k.bar(data['led'],(b+.007,v+sign*.01,.19),(b+.007,v+sign*.01,front-.007),size,size)
            if data.get('diodes'):
                for z in np.arange(.207,front-.01,.023):
                    k.box('lamp_ice',b+.012,v+sign*(.01+size/2),z,size*.51,.003,.006)
        if data.get('stripes'):
            n = data['stripes']
            for u in np.linspace(a+.066,b-.028,n):
                z = top+(front-top)*(u-a)/(b-a)
                k.bar(rail,(u-.064,v,.224),(u,v,z),.011,.028)
            k.bar(rail,(a,v,.225),(b,v,.225),.017,.023)
        if data.get('diagonal'):
            k.bar(data['diagonal'],(a,v,.199),q,.014)
        if data.get('panel'):
            mat = data['panel']
            k.sheet(mat,[(a,v,.192),(b,v,.192),q,p])
            if data.get('print'):
                k.card(((a+b)/2,v+.003*sign,(.192+min(top,front))*.5),(0,sign,0),
                       (b-a)*.85,(min(top,front)-.192)*.70,data['print'],9)
        if data.get('lettering'):
            lettering(k,data['lettering'],data['legend'],a,b,v,top,front)
        elif data.get('legend'):
            # Broken strokes of a painted wordmark along the clear side.
            for j in range(18):
                u = a+.019+j*(b-a-.05)/18
                z = top+(front-top)*(u-a)/(b-a)
                k.bar(data['legend'],(u,v+sign*.007,z-.065+j%3*.008),
                      (u+.006,v+sign*.007,z-.012),.004,.013)
            k.bar(data['legend'],(a,v,top-.076),(b,v,front-.076),.006)
    k.bar(rail,(b,-y,front),(b,y,front),.013,.018)
    if data.get('stencil'):
        stencil(k,data['stencil'],b+.009,y,front)
    if data.get('rim_light'):
        z = front+data.get('light_drop',0.)
        k.bar(data['rim_light'],(b+.012,-y,z),(b+.012,y,z),.015,.024)
    if data.get('roundels'):
        for side in (-1,1):
            v = side*(y+.012)
            p = np.array([a+(b-a)*.51,v,(top+front+.4)/4])
            for layer,mat,r in [(0,'newsprint',.078),(1,'fabricator',.037),(2,'machined',.031)]:
                k.cyl(mat,p+[0,side*layer*.002,0],p+[0,side*(layer+1)*.002,0],r,20)
    for z in data.get('cross_shafts',[]):
        k.roller(b+.009,z,.015,'black_oxide',y,6,rail)
    for dx,z,r,shaft,n,tread in data.get('intake_rows',[]):
        k.roller(b+dx,z,r,shaft,y,n,tread)
        for s in (-1,1):
            k.bar(rail,(b,s*y,.217),(b+dx,s*y,z),.012,.021)
            k.gear(b+dx,s*(y+.018),z,r*.76,'machined')
    if data.get('screen'):
        k.sheet(data['screen'],[(b,-y,.21),(b,y,.21),(b,y,front),(b,-y,front)])
    if data.get('card'):
        k.card((b+.006,.076,front-.084),(1,0,0),.29,.137,data['card'],14)


def assemble(base, tray, spec, bounds, rng, team):
    data = spec['rack']
    basket(tray,bounds,data['basket'])
    return upper(base,data,spec['working_shooter'],rng,team)
