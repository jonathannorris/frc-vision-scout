"""Profile-driven launcher mounts, hood plates and sliding tray fittings.

The robot frame, intake and axes are those in competition_kit. The dimensions
of each base, each named rotating head and the moving intake are independent.
All colours and moving components share the normal colour and ID geometry.
"""
import numpy as np


def lattice(k, p, q, height, divisions, mat, gauge=.012):
    """Two rails with Warren truss webbing and rivets along both chords."""
    a,b = np.array(p),np.array(q)
    dz = np.array([0,0,height])
    for shift in (0,dz):
        k.bar(mat,a+shift,b+shift,gauge*1.35)
    for i,(u,v) in enumerate(zip(np.linspace(a,b,divisions+1),np.linspace(a,b,divisions+1)[1:])):
        k.bar(mat,u+dz*(i%2),v+dz*(1-i%2),gauge)
        k.ball('fabricator',u+dz*(i%2),[gauge*.73]*3,6,4)


def fittings(k, spec, bounds):
    x0,x1,w,top,lip=bounds
    tray=spec['mount']
    trim=tray['trim']
    if 'canopy' in tray:
        # A loose fabric roof stretched between the basket corners.
        depth,height,rise,skin=tray['canopy']
        rows,cols=9,13
        fabric=[]
        for u in np.linspace(0,1,rows):
            for v in np.linspace(-1,1,cols):
                ridge=(1-v*v)*np.sin(np.pi*u)
                pleat=.006*np.sin(12*v+5*u)*np.cos(7*u)
                fabric.append((x1-depth*u,v*(w+.025+.011*np.sin(7*u)),height+rise*ridge+pleat))
        k.add(skin,fabric,[[i,i+1,i+cols+1,i+cols] for i in range((rows-1)*cols)
                            if i%cols!=cols-1])
        for side in (0,cols-1):
            edge=fabric[side::cols]
            for a,b in zip(edge,edge[1:]):
                k.bar(skin,a,b,.006,.013)
            for x,y,z in (edge[0],edge[-1]):
                k.bar(trim,(x,y,.17),(x,y,z),.013)
                k.box('fabricator',x,y,z-.012,.032,.025,.015)
    if 'cover' in tray:
        depth,height,pitch,skin=tray['cover']
        k.bar(skin,(x1-depth,0,height+pitch),(x1,0,height),2*w,.011)
        for s in (-1,1):
            for x,z in ((x1-depth,height+pitch),(x1,height)):
                k.bar('black_oxide',(x,s*w,.177),(x,s*w,z),.016)
                k.box('powder',x,s*w,z,.034,.039,.012)
    if 'front_panel' in tray:
        low,high,skin,bolt=tray['front_panel']
        x=x1+.024
        k.sheet(skin,[(x,-w,low),(x,w,low),(x,w,high),(x,-w,high)])
        for y in np.linspace(.033-w,w-.033,3):
            for z in [low+.034,high-.047]:
                k.cyl('black_oxide',(x,y,z),(x+.006,y,z),bolt,10)
                k.cyl('brushed',(x+.006,y,z),(x+.009,y,z),bolt*.44,8)
    if 'apron_posts' in tray:
        count,z,cap,stock=tray['apron_posts']
        for y in np.linspace(-w+.02,w-.02,count):
            k.bar(stock,(x1+.016,y,z),(x1+.016,y,cap),.014)
            k.cyl('black_oxide',(x1+.021,y,z+.018),(x1+.026,y,z+.018),.009,8)
    if 'apron' in tray:
        width,height,z,ink=tray['apron']
        x=x1+.013
        k.box('abs' if ink!='white' else 'powder',x,0,z-height/2,.009,width,height)
        k.card((x+.006,0,z),(1,0,0),width,height,ink,27)
        for side in [-1,1]:
            y=side*(width*.5-.014)
            k.bar(trim,(x-.005,y,z-height/2),(x1-.016,y,.194),.012)
            k.bar(trim,(x-.005,y,z+height/2),(x0+.028,y,top-.017),.011,.015)
            k.cyl('machined',(x+.006,y,z),(x+.011,y,z),.006,8)
    for y,z,width,height,stock in tray.get('decals',[]):
        k.card((x1+.027,y,z),(1,0,0),width,height,stock,28)
    for s in [-1,1]:
        y=s*(w+.013)
        if 'side_arch' in tray:
            radius,gauge,h,stock=tray['side_arch']
            cx=x1-radius
            edge=y+s*.018
            for a,b in zip(np.linspace(0,np.pi,21),np.linspace(0,np.pi,21)[1:]):
                def point(t,r):
                    return (cx+r*np.cos(t),edge,h+r*np.sin(t))
                k.extrude(stock,[point(a,radius),point(b,radius),point(b,radius-gauge),
                                 point(a,radius-gauge)],[0,.011*s,0])
            k.bar(stock,(x1,edge,h),(x1-.014,edge,.185),gauge)
            k.gear(cx,edge,h,.036,'machined')
            for dx in (-radius,radius):
                k.bar(trim,(cx,edge,h),(cx+dx,edge,h),.013)
        if 'frame_panels' in tray:
            n,h,gauge,stock=tray['frame_panels']
            edge=y+s*.018
            for height in (.183,h):
                k.bar(stock,(x0,edge,height),(x1,edge,height),gauge)
            for x in np.linspace(x0,x1,n+1):
                k.bar(stock,(x,edge,.178),(x,edge,h),gauge)
                for z in np.linspace(.201,h-.02,9):
                    k.cyl('abs',(x,edge+s*gauge*.48,z),(x,edge+s*gauge*.55,z),gauge*.223,6)
        if 'fasteners' in tray:
            n,r,depth=tray['fasteners']
            for x in np.linspace(x0+.022,x1-.025,n):
                for z in (.211,lip-depth):
                    k.cyl('black_oxide',(x,y,z),(x,y+s*.009,z),r,9)
                    k.cyl('brushed',(x,y+s*.009,z),(x,y+s*.014,z),r*.48,7)
        if tray.get('rail'):
            k.bar(tray['rail'],(x0,y,top-.006),(x1,y,lip-.005),.018,.016)
            k.bar(trim,(x1,y,.193),(x1,y,lip),.012)
        if 'strip' in tray:
            h,thick,ink=tray['strip']
            k.box(ink,(x1+x0)*.5,y+s*.008,h-thick/2,x1-x0,.009,thick)
            k.card(((x1+x0)*.5,y+s*.015,h),(0,s,0),x1-x0,thick,
                   'white' if ink in ('newsprint','powder') else 'box',13+s)
        if 'slide' in tray:
            h,mat=tray['slide']
            k.bar(mat,(x0-.01,y,h),(x1+.018,y,.205),.029,.025)
            k.gear(x0,y+.013*s,h,.027,mat)
            k.bar('black_oxide',(x0,y,h-.018),(x1+.018,y,.187),.009,.009)
        if 'tray_truss' in tray:
            lattice(k,(x0,y,.191),(x1,y,.191),*tray['tray_truss'])
        if 'sprockets' in tray:
            h,r,n,mat=tray['sprockets']
            for x in np.linspace(x0+r,x1-r,n):
                k.gear(x,y+s*.018,h,r,mat,teeth=10)
            for a in (-1,1):
                k.bar('black_oxide',(x0+r,y+s*.019,h+a*r),(x1-r,y+s*.019,h+a*r),.007)
        if 'tray_drive' in tray:
            z,a,r,colour=tray['tray_drive']
            k.bar('brushed',(x0,y,.214),(x1,y,.222),.038,.017)
            k.gear(x0+a,y+s*.011,z,r,colour,teeth=12)
            k.gear(x1-.045,y+s*.011,z-.017,r*.46,'brushed')
            k.bar('black_oxide',(x0+a,y+s*.01,z+r),(x1-.045,y+s*.01,z-.017+r*.46),.008)
        if 'tray_light' in tray:
            z,span,colour=tray['tray_light']
            k.bar(colour,(x0,y+s*.018,z),(x0+span,y+s*.018,z),.012)
        if 'sticker' in tray:
            span,height,z,ink=tray['sticker']
            k.card((x1-.5*span,y+s*.019,z),(0,s,0),span,height,ink,21+s)
        for x,z,r in tray.get('roundels',[]):
            for j,(mat,scale) in enumerate([('newsprint',1.),('fabricator',.64),('powder',.42)]):
                u=y+s*(.02+.002*j)
                k.cyl(mat,(x,u,z),(x,u+s*.002,z),r*scale,16)
    if 'comb' in tray:
        z,c,r,count=tray['comb']
        k.roller(x1,z,r,c,.317,count,'black_oxide')


def assemble(base,sled,bounds,spec,rng):
    from competition_kit import launcher_frame, swivel, beacon
    bank=spec['working_shooter']
    m=spec['mount']
    trim,width,level=m['trim'],m['half_width'],m['deck']
    fittings(sled,spec,bounds)
    locations=bank['outlets']
    x=float(np.mean([p[0] for p in locations.values()]))
    back=x-m.get('depth',.095)
    launcher_frame(base,x,width,level,trim,rng,m.get('cable','coax'),m.get('brace',True))
    for side in (-1,1):
        y=side*width
        if 'guards' in m:
            size,h,stock=m['guards']
            base.box(stock,x,side*(width-size/2),h-.028,.242,size,.028)
            base.bar(trim,(back,y,.164),(back,y,h-.018),.024)
            base.bar(trim,(x+.097,y,.169),(x+.097,y,h-.017),.018)
        base.bar(trim,(back,y,.148),(back,y,level),.023)
        base.bar(trim,(back,y,level),(x+.076,y,level),.019)
        if 'side' in m:
            style=m['side']
            if style=='truss':
                lattice(base,(back,y,.17),(x+.105,y,.17),level-.17,4,trim)
            elif style=='shield':
                base.gusset(y+.018*side,[(back,.168),(x+.075,.174),(x+.060,level),(back,level-.018)],m.get('panel','abs'),side)
                base.card((x-.01,y+.033*side,level-.092),(0,side,0),.155,.126,'box',7+side)
            elif style=='lean':
                base.bar(trim,(back,y,.163),(x+.135,y,level+.032),.038,.032)
                base.bar('black_oxide',(x+.094,y,.176),(back,y,level),.016)
            elif style=='radial':
                hub=(x-.006,y,.297)
                for a in np.linspace(0,2*np.pi,17)[:-1]:
                    base.bar(trim,hub,(hub[0]+.133*np.cos(a),y,.301+.129*np.sin(a)),.010)
                base.gear(hub[0],y,.297,.064,'black_oxide')
                base.gear(back+.015,y,level+.032,.041,'powder')
            else:
                raise ValueError(style)
        if 'brace_light' in m:
            base.bar(m['brace_light'],(back-.003,y+.033*side,.184),(x+.106,y+.033*side,level+.026),.009,.013)
        if 'edge_light' in m:
            light=m['edge_light']
            v=y+.016*side
            base.bar(light,(back,v,.163),(back,v,level-.042),.016,.018)
            base.bar(light,(back,v,level-.042),(x+.137,v,level+.091),.019)
            for z in np.linspace(.175,level-.04,7):
                base.bar('abs',(back-.014,v,z),(back+.013,v,z),.021,.008)
        if 'harness' in m:
            colour,radius=m['harness']
            for h,c in ((0,'coax'),(.023,colour)):
                path=[(x+.02+radius*np.cos(a),y+side*(.027+h),level+h+radius*np.sin(a))
                      for a in np.linspace(-2.6,2.,15)]
                base.tube(c,[(back,y,.23),*path,(back,y,.183)],[.007]*17,6,ref=(0,1,0))
    if 'web' in m:
        lattice(base,(back,-width,.176),(back,width,.176),level-.181,*m['web'])
    else:
        base.bar(trim,(back,-width,level),(back,width,level),.024,.024)
        base.bar('fabricator',(back,-width,.175),(back,width,.175),.019)
    if 'split_back' in m:
        gap,material,edge,top=m['split_back']
        for s in (-1,1):
            base.box(material,back-.009,s*(width+gap/2)*.5,.164,.014,width-gap/2,top-.164)
            for y in (s*width,s*gap/2):
                base.bar(edge,(back-.024,y,.172),(back-.024,y,top),.026)
            for z in (.173,top):
                base.bar(edge,(back-.024,s*gap/2,z),(back-.024,s*width,z),.026)
    for j in range(m.get('posts',0)):
        y=width*(2*(j+1)/(m['posts']+1)-1)
        base.bar(trim,(back,y,.157),(back,y,level),.018,.022)
        base.cyl('abs',(back-.018,y,level-.027),(back-.010,y,level-.027),.005)
    if 'plate' in m:
        yy,z,w,h,colour,ink=m['plate']
        base.box(colour,back-.006,yy,z-h/2,.011,w,h)
        base.card((back-.013,yy,z),(-1,0,0),w,h,ink,39)
        for s in (-1,1):
            base.bar(trim,(back,yy+s*w*.36,level-.028),(back,yy+s*w*.36,z),.013)
    if 'lamp' in m:
        z,span,colour=m['lamp']
        base.box('abs',back-.012,0,z-.0165,.029,span+.015,.033)
        base.box(colour,back-.029,0,z-.009,.007,span,.018)
    beacon(base,(x+.014,width-.03,level-.023))
    if bank['kind']!='turret':
        z=max(p[2] for p in locations.values())
        if 'cowl' in m:
            mat,depth,rise=m['cowl']
            base.bar(mat,(back-.012,0,z-.074),(back+depth,0,z-.074+rise),2*width,.019)
        if 'steps' in m:
            mat,num=m['steps']
            for h in np.linspace(.209,level-.043,num):
                base.roller(back-.011,h,.026,mat,width-.021,4,'black_oxide')
        if 'drum' in m:
            mat,r,n=m['drum']
            base.roller(back,z-.098,r,mat,width-.01,n,'abs')
        for s in (-1,1):
            y=s*width
            base.bar(trim,(back,y,level-.036),(x+.068,y,z-.05),.023)
            base.bar(trim,(x+.068,y,z-.05),(x+.07,y,.203),.014)
            base.gear(back,y,z-.098,.043,trim)
            base.wire('coax',(back,y,z-.093),(x+.09,y,.246),.048,.008)
        return []
    moving=[]
    for name,centre in locations.items():
        u,y,z=centre
        pivot,head=swivel(base,name,centre,bank['turret_radius'])
        if 'ring' in m:
            base.cyl(m['ring'],(u,y,z-.210),(u,y,z-.192),.146,40)
        for s in (-1,1):
            b=s*.123
            style=m['hood']
            if style=='fan':
                for h in np.linspace(z-.164,z-.053,6):
                    head.bar(trim,(-.083,b,h),(.092,b,z-.14),.008)
                head.gear(.087,b,z-.137,.041,'black_oxide')
                head.gear(-.087,b,z-.08,.024,'brushed')
            elif style=='cheek':
                head.gusset(b,[(-.093,z-.162),(-.088,z-.081),(-.054,z-.044),
                                (.045,z-.048),(.106,z-.133),(.106,z-.169)],m.get('panel','abs'),s)
                head.gear(.077,b+s*.01,z-.134,.033,trim)
                head.gear(-.067,b+s*.01,z-.095,.021,'machined')
            elif style=='scoop':
                head.bar(trim,(-.1,b,z-.12),(-.078,b,z-.041),.022)
                head.bar(trim,(-.078,b,z-.041),(.064,b,z-.043),.02)
                head.bar(trim,(.064,b,z-.043),(.106,b,z-.141),.018)
            elif style!='bare':
                raise ValueError(style)
            if 'head_light' in m:
                head.bar(m['head_light'],(-.082,b,z-.049),(.054,b,z-.05),m.get('light_width',.016))
        if 'head_light' in m:
            head.bar(m['head_light'],(-.09,-.115,z-.06),(-.09,.115,z-.06),m.get('light_width',.016))
        moving.append((pivot,head))
    return moving


def enclosure(k, mount):
    """Closed polycarbonate shell on a drive base with a fixed internal shelf."""
    if mount.get('bare_drive'):
        from pit_hardware import bare_drive
        return bare_drive(k)
    w, height = mount['half_width'], mount['deck']
    skin, frame = mount['skin'], mount['trim']
    for s in (-1,1):
        x=s*w
        k.sheet(skin,[(x,-w,.164),(x,w,.164),(x,w,height),(x,-w,height)])
        k.sheet(skin,[(-w,x,.164),(w,x,.164),(w,x,height),(-w,x,height)])
        for z in (.167, height):
            k.bar(frame,(-w,x,z),(w,x,z),.016)
            k.bar(frame,(x,-w,z),(x,w,z),.016)
        k.card((s*(w+.003),0,.228),(s,0,0),.330,.056,'white',19)
        k.card((0,s*(w+.003),.242),(0,s,0),.334,.071,'white',12)
        if mount.get('lit_edges'):
            k.bar('lamp_tail',(-w+.018,x,.185),(w-.018,x,.185),.012)
            k.bar('lamp_tail',(x,-w+.018,.182),(x,w-.018,.182),.012)
            k.bar('lamp_amber',(-w+.018,x,height-.039),(-w+.166,x,height-.039),.013)
            k.wire('wire_red',(x*.92,.17,.284),(x*.91,-.165,.331),.061,.008)
            k.box('ink_screen',s*.13,-s*.204,.208,.19,.094,.086)
            k.gear(-.21,x*.97,.245,.051,'black_oxide')
        k.bar('lamp_tail',(x*.77,-w*.9,height-.033),(x*.77,w*.90,height-.033),.011)
        for t in (-1,1):
            y=t*w
            k.bar(frame,(x,y,.156),(x,y,height),.024)
            k.bar('lamp_amber',(x*.974,y*.974,.168),(x*.974,y*.974,height),.006)
            k.gear(s*w*.83,t*(w-.05),.224,.042,'machined')
        if mount.get('eyes'):
            for layer,mat,r in [(0,'newsprint',.036),(1,'abs',.022),(2,'powder',.006)]:
                y=s*.083-layer*.005
                z=height-.09-.009*(layer%2)
                x=w+.004+layer*.006
                k.cyl(mat,(x,y,z),(x+.006,y,z),r,20)
    k.box('salmon',0,0,.32,2*w-.06,2*w-.046,.024)
    k.box('rose',0,0,height-.007,2*w,2*w,.007)
    for j in range(4):
        x=(j-1.5)*.134
        k.bar('newsprint',(x-.023,-.186,height+.006),(x+.023,.186,height+.006),.078,.006)
        k.bar('fabricator',(x-.008,-.051,height+.011),(x+.008,.081,height+.011),.024,.005)
