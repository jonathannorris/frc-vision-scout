"""Reusable open frames, panelled baskets and folding pickup shafts.

All dimensions in metres in the intake-forward body frame. Use a shared
profile for the visible rollers, turret pivots and simulated ball exits.
"""
from math import cos, sin, pi
import numpy as np

import robot_kit as RK


def cradle(k, spec, rng):
    from competition_kit import beacon, cables, launcher_frame, swivel

    frame = spec['cradle']
    bank = spec.get('working_shooter', spec['shooter'])
    points = list(bank['outlets'].values())
    x = points[0][0]
    width, top = frame['half_width'], frame['height']
    rail, trim = frame['rail'], frame['trim']
    launcher_frame(k, x, width, top, rail, rng, trim, braces=frame.get('cross', True))
    # Rear shafts, flanged bearings, tension pulleys and their drive belts.
    for j in range(frame.get('shafts', 2)):
        z = .211 + j * .077
        k.roller(x-.079, z, .025, rail if j % 2 else 'tyre', width-.012, 6, trim)
        for s in (-1, 1):
            k.gear(x-.079, s*(width+.018), z, .028, trim)
            if j:
                for a in (-.025,.025):
                    k.bar('belt',(x-.079+a,s*(width+.026),z-.077),(x-.079+a,s*(width+.026),z),.006,.009)
    for s in (-1,1):
        y=s*(width+.04)
        if frame.get('plate'):
            k.gusset(y,[(x-.099,top),(x-.08,.176),(x+.124,.184),(x+.075,top-.073)],rail,s)
            k.gear(x-.042,y+s*.009,top-.084,.034,trim)
        if frame.get('side_label'):
            w,h=frame['side_label']
            k.card((x+.01,y+s*.013,.315),(0,s,0),w,h,'white',int(rng.integers(1,900)))
        if frame.get('arch'):
            path=[(x-.071,y,.21),(x-.077,y,top-.03),(x+.01,y,top+.023),(x+.11,y,top+.012),
                  (x+.16,y,top-.02),(.199,y,.325)]
            k.tube(rail,path,[.012]*len(path),7,ref=(0,1,0))
        if frame.get('brace'):
            k.bar(trim,(x-.073,y,.177),(.137,y,.266),.019,.014)
            k.bar(rail,(x+.062,y,top),(.14,y,.264),.017,.021)
            cables(k,x+.081,y,.156,.089,.144,rng,5,trim)
    if frame.get('cover'):
        k.box(frame['cover'],x-.108,0,(top+.16)/2,.014,2*width,top-.16)
        k.card((x-.116,0,(top+.16)/2),(-1,0,0),width*1.89,(top-.16)*.94,'box',31)
    if frame.get('rear_label'):
        k.card((x-.114,0,.272),(-1,0,0),width*1.85,.082,'white',7)
    if 'belt' in frame:
        # Full-width return belt over two drums. The hinge and edge plates
        # stay on the fixed frame clear of the loaded basket.
        b = frame['belt']
        w, r = b['width']/2, b['radius']
        u = x-.106
        for z in (.19+r,top-r):
            k.cyl('black_oxide',(u,-w,z),(u,w,z),r-.002,18)
            for s in (-1,1):
                k.cyl(rail,(u,s*w,z),(u,s*(w+.023),z),r*.94,16)
                k.gear(u,s*(w+.027),z,r*.38,'black_oxide')
        for s in (-1,1):
            k.bar(rail,(u,s*(w+.011),.19+r),(u,s*(w+.011),top-r),.019,.019)
        path = [(u+r*cos(a),z+r*sin(a)) for z,t in ((top-r,0.),(.19+r,pi))
                for a in np.linspace(t,t+pi,13)]
        for (a,h),(c,d) in zip(path,path[1:]+path[:1]):
            k.sheet(b['mat'],[(a,-w,h),(a,w,h),(c,w,d),(c,-w,d)])
    beacon(k,(x-.073,width-.015,top-.021),frame.get('light','lamp_amber'))
    for a,b,mat,r in frame.get('bars',[]):
        k.bar(mat,a,b,r)
    for material,corners in frame.get('panels',[]):
        k.sheet(material,corners)
    for row in frame.get('wheel_rows',[]):
        u, z = row['centre']
        w, r, half = row['width']/2, row['radius'], row['tread']/2
        k.cyl('machined',(u,-w,z),(u,w,z),.009,8)
        for y in np.linspace(-w+half,w-half,row['count']):
            k.cyl(row['mat'],(u,y-half,z),(u,y+half,z),r,14)
            k.cyl(row.get('rib','tyre'),(u,y-.004,z),(u,y+.004,z),r+.001,14)
    if bank['kind'] == 'turret':
        moving=[]
        for name, centre in bank['outlets'].items():
            a,b,z=centre
            joint, head=swivel(k,name,centre,bank['turret_radius'])
            for s in (-1,1):
                v=b+s*.12
                k.bar(rail,(a+.066,v,.17),(a+.066,v,z-.205),.022)
                k.bar('fabricator',(a-.09,v,.17),(a+.066,v,z-.211),.021)
                head.bar(trim,(-.067,s*.113,z-.151),(-.053,s*.113,z-.059),.022)
                head.gear(-.046,s*.114,z-.075,.031,trim)
            if frame.get('halo'):
                arc=[(.13*cos(t),.13*sin(t),z-.113) for t in np.linspace(-pi,pi,27)]
                head.tube(frame['halo'],arc,[.009]*len(arc),7,ref=(0,0,1))
            if frame.get('crest'):
                head.roller(-.085,z-.062,.022,trim,.088,3,rail)
                head.bar(trim,(-.107,-.101,z-.102),(-.107,.101,z-.102),.027)
            moving.append((joint,head))
        return moving
    if frame.get('canopy'):
        for j in range(9):
            path=[(x-.084+.16*u,width*(j-4)/4,top+.023-.18*(1-u)**2)
                  for u in np.linspace(0,1,7)]
            k.tube(trim,path,[.006]*len(path),6,ref=(0,1,0))
    if frame.get('lip'):
        k.roller(x+.093,top-.038,.032,trim,width,10,rail)


def basket(k, spec, bounds):
    cfg=spec.get('basket_frame',{})
    x0,x1,y,top,lip=bounds
    rail=cfg.get('rail','brushed')
    for s in (-1,1):
        v=s*(y+.023)
        if cfg.get('lattice'):
            # Triangulated sheet-metal side rails with punched fasteners.
            points=[]
            for j,x in enumerate(np.linspace(x0-.037,x1,9)):
                z=.169 if j%2==0 else .296+.043*j/8
                points.append((x,v,z))
                k.cyl('black_oxide',(x,v,z),(x,v+s*.012,z),.005,6)
            for a,b in zip(points,points[1:]):
                k.bar(rail,a,b,.013,.016)
            for a,b in ((points[0],points[-1]),(points[1],points[-2])):
                k.bar(rail,a,b,.018,.014)
        if cfg.get('panel'):
            k.gusset(v,[(x0,.18),(x0,top),(x1,lip),(x1,lip-.118),(x0+.179,.2)],cfg['panel'],s)
        if cfg.get('plate'):
            centre,z,w,h=cfg['plate']
            k.card((centre,v+s*.011,z),(0,s,0),w,h,'white',int(19+s))
        if cfg.get('rim'):
            k.bar(rail,(x0,v,top),(x1,v,lip),.019,.022)
            k.bar(rail,(x1,v,lip),(x1-.02,v,.217),.013,.015)
    if cfg.get('board'):
        z,h=cfg['board']
        k.box(rail,x1+.019,0,z,.012,.679,h+.014)
        k.card((x1+.027,0,z),(1,0,0),.66,h,'white',13)
        for s in (-1,1):
            k.bar(rail,(x1+.016,s*.326,z),(x1,s*.326,.224),.016)
    if cfg.get('curtain'):
        # Flexible vinyl gathered around an elastic drawcord across the nose.
        fabric=cfg['curtain']
        edge=[]
        for i,u in enumerate(np.linspace(-1.,1.,23)):
            line=[]
            for j,t in enumerate(np.linspace(0.,1.,7)):
                drape=(1-u*u)
                pleat=.012*sin(33*u+5*t)+.004*cos(57*u-8*t)
                x=x1+.021+drape*(.037*sin(pi*t)+pleat)
                z=.213+(lip-.213)*t-t*drape*(fabric['sag']+pleat)
                line.append((x,u*y,z))
                if i and j:
                    k.sheet(fabric['mat'],[last[j-1],line[j-1],line[j],last[j]])
            last=line
            edge.append(line[-1])
        k.tube(fabric.get('cord','brushed'),edge,[.004]*len(edge),5,ref=(1,0,0))
    for panel in cfg.get('cheeks',[]):
        for s in (-1,1):
            v=s*panel.get('offset',y+.034)
            k.gusset(v,panel['shape'],panel['mat'],s)
            for x,z in panel.get('rivets',[]):
                k.cyl('brushed',(x,v,z),(x,v+s*.01,z),.004,6)
            for x,z,w,h,mat in panel.get('strips',[]):
                k.box(mat,x,v+s*.012,z-h*.5,w,.007,h)


def fold(spec, outer):
    """A slot intake on paired arms. Angle is keyed by the deployment limit."""
    from competition_kit import Assembly
    it=spec['intake']
    k=Assembly()
    length=it['length']
    w=it['opening']/2-.02
    k.roller(length,0,.023,'tyre',w)
    for y in np.linspace(-w+.023,w-.023,it['wheels']):
        k.cyl(it['roller'],(length,y-.021,0),(length,y+.021,0),.048,14)
        k.cyl('black_oxide',(length,y-.003,0),(length,y+.003,0),.049,14)
    for s in (-1,1):
        v=s*w
        k.bar(it['arm'],(0,v,0),(length,v,0),.022,.038)
        k.gear(length,v+s*.012,0,.031)
        k.gear(0,v+s*.012,0,.037,'black_oxide')
        for z in (-.029,.029):
            k.bar('belt',(0,v+s*.018,z),(length,v+s*.018,z),.007)
    k.roller(length*.68,0,.018,'machined',w,8)
    joint=dict(name='pickup',motion='fold',travel=it['travel'],length=length,
               loc=[outer/2+it['travel']-length-.04,0,it['z']])
    return joint,k
