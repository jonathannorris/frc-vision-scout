"""Measured competition mechanisms on the existing Kit drive base.

The robot frame is right-handed. +X is the scoop. The blocks take metres
in this frame. Names describe visible features rather than claims about
how a particular team's internal mechanism works. The job builder keeps
the contact footprint, pose and identity of the replay. No image assets.
"""
from __future__ import annotations

from math import cos, pi, sin
import numpy as np
from scipy.optimize import minimize

import robot_kit as RK
import sleeve


SURFACES = {
    "vinyl": dict(color=[.941,.919,.895], rough=.67, emission=4.65),
    # No emission in the bins. The lamps behind and above the tray are
    # screened by mechanisms, fabric and the neighbouring balls.
    "held_foam": dict(color=[.94,.559,.076],rough=.57),
    "powder": dict(color=[.874,.841,.825], rough=.43, metallic=.13, emission=1.12),
    "machined": dict(color=[.795,.778,.82], rough=.235, metallic=.58),
    "brushed": dict(color=[.64,.625,.69], rough=.37, metallic=.36),
    "newsprint": dict(color=[.908,.86,.787], rough=.69, emission=3.15),
    "fabricator": dict(color=[.31,.302,.326], rough=.34, metallic=.64),
    "black_oxide": dict(color=[.012,.010,.014], rough=.37, metallic=.39),
    "abs": dict(color=[.018,.015,.022], rough=.52),
    "shroud": dict(color=[.006,.005,.008], rough=.89, cloth=.34),
    "net_cord": dict(color=[.012,.009,.011], rough=.82),
    "rib_red": dict(color=[.659,.066,.047], rough=.67),
    "orange_print": dict(color=[.87,.089,.025], rough=.48),
    "intake_blue": dict(color=[.019,.034,.076], rough=.64),
    "salmon": dict(color=[.80,.27,.26], rough=.68),
    "gum": dict(color=[.92,.64,.095], rough=.62),
    "coax": dict(color=[.015,.013,.016], rough=.42),
    "frost": dict(color=[.49,.50,.52], rough=.12, alpha=.15),
    "rose": dict(color=[.573,.337,.347], rough=.173, alpha=.326),
    "clear_guard": dict(color=[.726,.709,.81], rough=.18, alpha=.211),
    "tinted": dict(color=[.22,.199,.209], rough=.145, alpha=.18),
    "ink_screen": dict(color=[.093,.065,.079], rough=.235,metallic=.19),
    "perforated": dict(color=[.678,.688,.693], rough=.27,metallic=.39,emission=1.4),
    "punched_rail": dict(color=[.847,.864,.908], rough=.292,metallic=.51,emission=2.35),
    "laser": dict(color=[.93,.827,.51], rough=.315,metallic=.27,emission=1.15),
    "lamp_tail": dict(color=[1.,.105,.036], emission=78., rough=.32),
    "lamp_amber": dict(color=[1.,.396,.088], emission=63., rough=.3),
    "lamp_ice": dict(color=[.575,.80,1.], emission=70., rough=.28),
    "lamp_green": dict(color=[.055,1.,.61], emission=57., rough=.25),
    "lamp_blue": dict(color=[.19,.19,1.], emission=53., rough=.25),
}
CLEAR = {"rose", "frost", "tinted", "clear_guard", "veil", "smoke_panel"}


class Assembly(RK.Kit):
    """Retain sub-mm edges on the lettering. Discard coincident edges after quantization."""
    def add(self, mat, verts, faces):
        vs, fs = self.v.setdefault(mat, []), self.f.setdefault(mat, [])
        n = len(vs)
        vv = np.round(np.asarray(verts, float), 4)
        if not np.isfinite(vv).all():
            raise ValueError(f"Non-finite vertices on {mat}")
        vs.extend(vv.tolist())
        for face in faces:
            fs.append([n+int(i) for i in face])

    def parts(self):
        out = super().parts()
        for p in out:
            if p['mat'] in CLEAR:
                p['through'] = True
        return out

    def roller(self, x, z, r, mat, y=.31, ribs=0, rib='black_oxide'):
        self.cyl(mat, (x,-y,z), (x,y,z), r, 16)
        for y0 in (np.arange(ribs)+.5)*(2*y/max(1, ribs))-y:
            self.cyl(rib, (x,y0-.006,z), (x,y0+.006,z), r+.003, 12)
        for s in (-1., 1.):
            self.cyl('machined', (x,s*y,z), (x,s*(y+.018),z), r*.48)
            self.cyl('black_oxide', (x,s*(y+.018),z), (x,s*(y+.021),z), r*.21, 6)

    def gear(self, x, y, z, radius, color='machined', bore='black_oxide', teeth=7):
        s = np.sign(y) or 1
        self.cyl(color, (x,y,z), (x,y+s*.009,z), radius, 16)
        self.cyl('fabricator', (x,y+s*.009,z), (x,y+s*.014,z), radius*.38)
        self.cyl('powder', (x,y+s*.014,z), (x,y+s*.018,z), .0054, 6)
        for a in np.linspace(0, 2*pi, teeth, endpoint=False):
            cx, cz = x+cos(a)*radius*.675, z+sin(a)*radius*.675
            self.cyl(bore, (cx,y+s*.009,cz), (cx,y+s*.010,cz), radius*.164, 6)

    def gusset(self, y, tri, color, sign):
        self.extrude(color, [(x,y,z) for x,z in tri], [0,.006*sign,0])
        mid = np.mean(tri, axis=0)
        for x, z in mid + .67*(np.asarray(tri)-mid):
            self.cyl("black_oxide" if color != 'abs' else 'machined',
                     (x,y+.006*sign,z), (x,y+.011*sign,z), .0051, 6)

    def card(self, pos, n, w, h, ink, seed, emblem=1.):
        """Sticker-scale contrasting islands and fine type bars, no source graphics."""
        center, normal = np.array(pos), np.asarray(n)
        u, v = np.cross([0,0,1.], normal)*w, np.array([0,0,h])
        gen = np.random.default_rng(seed)
        pale, dark = 'newsprint', 'abs'
        def quadrangle(color, x, y, width, height, layer=1, slant=0.):
            self.sheet(color, [center+normal*.0014*layer + u*(x+width*i+slant*j) + v*(y+height*j)
                               for i,j in ((-.5,-.5), (.5,-.5), (.5,.5), (-.5,.5))])
        def badge(x, y, size, base, face, sides=9):
            # Stickers a few pixels across, with a border, centre and slash.
            for j,r,color in [(2,1,base),(3,.78,face),(4,.39,base)]:
                self.sheet(color, [center+normal*.0014*j + u*(x+r*size*h/w*cos(a)) + v*(y+r*size*sin(a))
                                   for a in np.linspace(0,2*pi,sides,endpoint=False)])
            quadrangle(base,x,y+.01,1.3*size*h/w,.235*size,5,size)

        def legend(x,y,width,ht,count,paper=False,italic=False):
            # Abstract strokes and counters. No words, insignia or source pixels.
            color = dark if paper else pale
            if paper:
                quadrangle(pale,x,y,width*1.13,ht*1.48,2)
            for i in range(count):
                dx = width/count
                at = x+dx*(i-(count-1)/2)
                a = ht*gen.uniform(.63,1.09)
                sy = y+(a-ht)*.41
                shear = ht*.20 if italic else 0
                quadrangle(color,at,sy,dx*.81,a,3,shear)
                kind = gen.integers(0,5)
                if kind:
                    trim = pale if paper else dark
                    dirx = .21*dx if kind == 2 else 0
                    diry = (.28*ht if kind == 3 else -.28*ht if kind == 1 else 0)
                    quadrangle(trim,at+dirx,sy+diry,dx*.45,a*.48,4,shear*.6)
        if ink == 'white':
            quadrangle(pale,0,0,1,1)
            badge(-.31,.285,.084,dark,pale,6)
            legend(.075,.29,.51,.097,5,False,True)
            quadrangle('fabricator',.06,.29,.62,.12,2)
            for j in (0,1):
                quadrangle(dark,.018,.16-.065*j,.77-.125*j,.019,2)
            badge(.02,-.07,.101,'brushed',pale,5)
            quadrangle('fabricator',0,-.25,.48,.021,2)
            quadrangle('fabricator',.02,-.32,.269,.025,2)
        elif ink in ('rear', 'placard'):
            if ink == 'placard' and normal[1] > 0:
                u *= -1
            quadrangle('anod_red', .021,.082,.283*emblem,.522*emblem,1,-.15*emblem)
            quadrangle('rib_red', .027,.048,.207*emblem,.373*emblem,2,-.12*emblem)
            quadrangle('black_oxide', .021-.084*emblem,.06,.146*emblem,.38*emblem,3,-.154*emblem)
            badge(-.375,.36,.069,pale,dark)
            legend(-.193,.362,.265,.079,7,False,True)
            legend(-.284,.177,.276,.149,3)
            legend(-.302,.038,.29,.077,6)
            badge(.236,.087,.072,pale,dark,6)
            legend(.196,-.087,.36,.107,5,False,True)
            legend(-.3,-.131,.236,.093,5)
            badge(-.238,-.294,.091,pale,dark,5)
            legend(.047,-.283,.286,.041,7,True)
            legend(.043,-.369,.249,.039,9)
            badge(.325,-.302,.082,pale,dark)
        elif ink == 'bold':
            # A few big names down one side of a dark clear plate, one wide name below and a red mark.
            if normal[1] > 0:
                u *= -1
            quadrangle('anod_red',.03,.16,.12,.30,1,-.10)
            quadrangle('rib_red',.045,.18,.07,.19,2,-.07)
            badge(-.02,-.02,.10,pale,dark,8)
            legend(-.27,.355,.37,.088,6)
            legend(-.33,.215,.20,.115,3)
            legend(-.27,.075,.33,.075,6)
            legend(-.05,-.215,.44,.125,5)
            badge(-.37,-.10,.085,pale,dark,7)
            badge(-.38,-.32,.080,pale,dark,5)
            legend(-.06,-.365,.30,.085,4,False,True)
            legend(.33,-.33,.16,.05,4)
        elif ink == 'box':
            legend(-.248,.275,.179,.047,6)
            legend(-.252,.165,.206,.086,7,False,True)
            legend(-.212,.079,.171,.061,6)
            legend(.036,.296,.286,.082,7,False,True)
            legend(.023,.116,.235,.122,4,True)
            legend(.298,.151,.203,.061,6,True)
            badge(.279,.295,.093,pale,dark)
            legend(-.159,-.211,.226,.083,5,True)
            badge(.018,-.218,.105,pale,dark,6)
            quadrangle('fabricator',-.191,-.315,.123,.021,2)
        elif ink == 'side':
            quadrangle('anod_red',.209,.155,.246,.362,1,.164)
            badge(-.234,.266,.113,pale,dark,5)
            legend(-.173,.059,.41,.064,6)
            legend(-.105,-.068,.595,.071,6,False,True)
            legend(.03,-.205,.372,.063,4)
            legend(.017,-.291,.303,.035,8)
            badge(.317,-.274,.069,pale,dark)
        else:
            raise ValueError(ink)


def slots(spec, radius, rng, loose=0):
    """Settle a randomised pack in the bin once. Earlier balls mostly fill the floor first.

    The centres stay attached to the chassis. The replay tells us the count,
    not the motion inside the hopper. Do not draw two intersecting spheres.
    """
    hp = spec['hopper']
    cols, cap = hp['columns'], hp['capacity']
    pitch = .1535
    xy = np.array([cols*pitch+.014,.645])/2-radius
    z0, z1 = hp['bottom']+radius, hp.get('ceiling',.555)-radius
    bounds = [(-xy[0],xy[0]),(-xy[1],xy[1]),(z0,z1)]*cap
    sites = []
    for tier in range(3):
        nx, ny = cols-tier%2, 4-tier%2
        for a in range(nx):
            for b in range(ny):
                sites.append([(a-(nx-1)/2)*pitch,(b-(ny-1)/2)*pitch,z0+tier*.112])
    if len(sites) < cap:
        raise ValueError(f'Insufficient space for {cap} balls')
    lattice = np.array(sites[:cap])
    a,b = np.triu_indices(cap,1)
    mass = rng.uniform(.93,1.12,cap)
    # A stationary bin may wrap around the turret feed. Reserve those
    # pockets during settling, using robot coordinates and centre distances.
    pockets=hp.get('keep_clear',())
    if pockets:
        holes=np.asarray(pockets,dtype=float)
        centres=holes[:,:3]-[hp['center'],0,0]
        radii=holes[:,3]

    def energy(v):
        p = v.reshape(cap,3)
        delta = p[a]-p[b]
        gaps = np.sqrt(np.sum(delta*delta,axis=1)+1e-15)
        mask = gaps < diameter
        overlap = gaps[mask]-diameter
        forces = delta[mask]*(overlap/gaps[mask])[:,None]
        grad = np.zeros_like(p)
        np.add.at(grad,a[mask],forces)
        np.add.at(grad,b[mask],-forces)
        grad[:,2] += weight*mass
        if pockets:
            disp=p[:,None,:]-centres
            dist=np.sqrt(np.sum(disp**2,axis=2)+1.e-15)
            depth=np.minimum(dist-radii,0)
            grad+=((depth/dist)[:,:,None]*disp).sum(axis=1)
            overlap=np.concatenate((overlap,depth.ravel()))
        return .5*(overlap@overlap) + weight*((p[:,2]-z0)@mass), grad.ravel()

    packed = None
    for attempt in range(loose):
        # A tipped-in heap: no rows. Fall from anywhere in the bin, settle under
        # weight, then let go of the last overlaps. A very full bin may not
        # fit this way. It then keeps the layered pack below.
        p = np.c_[rng.uniform(-xy[0],xy[0],cap),rng.uniform(-xy[1],xy[1],cap),rng.uniform(z0,z1,cap)]
        for grow, weight in ((.002,.004),(.0015,.0012),(.001,.0003),(.0006,.00006),(.0003,.00001),(.0002,0)):
            diameter = 2*radius+grow
            p = minimize(energy,p.ravel(),method='L-BFGS-B',jac=True,bounds=bounds,
                         options=dict(gtol=1e-8,ftol=1e-13,maxiter=600)).x.reshape(-1,3)
        if np.all(np.linalg.norm(p[a]-p[b],axis=1) > 2*radius+.00002):
            packed = p
            break
    for attempt in range(7 if packed is None else 0):
        # Random start, soft contacts under gravity, relax final overlaps.
        p = lattice+rng.uniform(-1,1,lattice.shape)*[.069,.07,.036]*(.87**attempt)
        for diameter, weight in [(2*radius+.003,.0015),(2*radius+.0004,.00008),(2*radius+.00018,0)]:
            result = minimize(energy,p.ravel(),method='L-BFGS-B',jac=True,bounds=bounds,
                              options=dict(gtol=1e-7,ftol=1e-12,maxiter=250))
            p = result.x.reshape(-1,3)
        if np.all(np.linalg.norm(p[a]-p[b],axis=1) > 2*radius+.00002):
            break
    else:
        if packed is None:
            raise ValueError(f'Unable to fit {cap} balls in hopper')
        p = packed
    # Low loads in a deployed intake can be seen at the lip. Cross
    # feed machines often keep a row in front even during a burst.
    order = np.argsort(p[:,2]+rng.uniform(-.022,.022,len(p))-hp.get('front_bias',-.041)*p[:,0])
    p[:,0] += hp['center']
    pos = np.round(p[order],5)
    if np.any(np.linalg.norm(pos[a]-pos[b],axis=1) < 2*radius):
        raise ValueError('Overlapping load')
    if pockets and np.any(np.linalg.norm(pos[:,None,:]-holes[:,:3],axis=2)<radii-.0001):
        raise ValueError('Held load intrudes on launcher feed')
    return [dict(kind="ball", mat="held_foam", r=radius, loc=v.tolist(), load_from=i+1)
            for i, v in enumerate(pos)]


def yarns(length, width, pitch, weave):
    """Paths of the cords in the flat cover, in unit coordinates."""
    if weave == 'diamond':
        # Slice the rectangle by the two families of 45 degree diagonals.
        for j in range(1, round((length+width)/(pitch*np.sqrt(2)))):
            d = j*pitch*np.sqrt(2)
            x0, x1 = max(0., d-width), min(length,d)
            x = np.linspace(x0,x1,max(3,round((x1-x0)*np.sqrt(2)/.028)+1))
            u, v = x/length, (d-x)/width
            yield u, v, False
            yield u, 1-v, False
    for across, dim, span in ((False,width,length),(True,length,width)):
        count = round(dim/pitch)
        for j in range(count+1):
            edge = j in (0,count)
            if not edge and weave == 'diamond':
                continue
            steps = np.linspace(0,1,round(span/.028)+1)
            d = np.full_like(steps,j/count)
            u, v = (d,steps) if across else (steps,d)
            yield u,v,edge


def net(spec, bounds, balls):
    """The net hangs below the rim when empty and stretches over the current pack.

    Use a few precomputed shapes with disjoint visibility intervals, exactly
    like held fuel. No opacity trick in the mask or need for cloth simulation.
    """
    hp = spec['hopper']
    if not hp['cord']:
        return []
    x0,x1,y,top,lip = bounds
    n = hp['columns']
    first, second = n*4, n*4+(n-1)*3
    levels = {0,hp['capacity']+1}
    # Finer steps in the last tier. Support the cords as soon as a
    # ball arrives without outlining half a dozen future balls.
    levels.update(k for k in (first+1,second+1,*range(second+4,hp['capacity']+1,3))
                  if k<=hp['capacity'])
    if hp.get('front_bias', 0) > .5:
        # A queue at the intake can reach a second tier before the
        # entire bottom row is filled. Keep the empty net slack.
        levels.update(range(5, hp['capacity']+1, 4))
    levels = sorted(levels)
    out = []
    for low, high in zip(levels, levels[1:]):
        k = Assembly()
        active = np.array([p['loc'] for p in balls[:high-1]]).reshape(-1,3)
        # The next switch happens *before* any ball would poke through.
        sag = hp.get('sag',.09)*(1-.67*low/hp['capacity'])
        def cloth(u,v):
            x, yy = x0+(x1-x0)*u, (2*v-1)*y
            shape = np.maximum(0,4*u*(1-u))**.7*(.27+.73*4*v*(1-v))
            z = top*(1-u)+lip*u-sag*shape
            wave = hp.get('ruffle', .007)
            z += wave*np.sin(pi*v)*np.sin(2*pi*u)+.004*np.sin(5*pi*v+1.7*u)
            if 'edge_sag' in hp:
                z -= hp['edge_sag']*np.abs(2*v-1)**3*np.sin(np.pi*u)
            if len(active):
                # Envelope over each sphere, tangent extension to soften tight valleys.
                d = np.hypot(x[:,None]-active[:,0],yy[:,None]-active[:,1])
                R = balls[0]['r']+.006
                tangent = np.sqrt(R*R-np.minimum(d,.76*R)**2)-1.17*np.maximum(0,d-.76*R)
                supported = np.max(active[:,2]+tangent,axis=1)
                z = np.maximum(z,supported)
            return np.c_[x,yy,z]

        if hp.get('veil'):
            # Fine knitted mesh reads as smoky cloth at this distance. The
            # sheet is see-through in the mask, like every clear panel.
            nu, nv = 13, 11
            U,V = np.meshgrid(np.linspace(0,1,nu),np.linspace(0,1,nv),indexing='ij')
            k.add('veil',cloth(U.ravel(),V.ravel())+[0,0,.0015],
                  [[i*nv+j,(i+1)*nv+j,(i+1)*nv+j+1,i*nv+j+1] for i in range(nu-1) for j in range(nv-1)])
        for u,v,edge in yarns(x1-x0,2*y,hp['pitch'],hp.get('weave','square')):
            r = hp['cord']*(1.69 if edge else 1.)
            k.tube('net_cord',cloth(u,v),[r]*len(u),4,ref=(0,0,1.))
        # Carry the side knots with the *actual* loaded edge. Fixed thread
        # coordinates left short spikes above slack nets at low loads.
        if hp['wall'] in ('mesh','sling'):
            for side in (0.,1.):
                count = 14 if hp['wall']=='mesh' else 9
                u = np.linspace(.012,.92,count)
                for j,(x,yy,z) in enumerate(cloth(u,np.full_like(u,side))):
                    toe = (min(x+.052,x1), yy, hp['bottom']+.017)
                    k.wire('net_cord',(x,yy,z),toe,.019,.00195)
                    if 'mesh_skirt' in spec['details'] and j < count//2:
                        k.wire('net_cord',(x,yy,z),(x-.056,yy,.193),.014,.0020)
        if hp.get('drawstring'):
            v = np.linspace(.0,1.,11)
            for x,yy,z in cloth(np.ones_like(v),v):
                k.wire('net_cord',(x,yy,z),(x-.011,yy*.96,lip-.048),.012,.0021)
            k.wire('net_cord',(x1-.011,-y*.96,lip-.048),(x1-.011,y*.96,lip-.048),.021,.0039)
        if 'front_mesh' in hp:
            # A curtain between the top net and the intake cross tube.
            # Follow the moving top edge and leave the roller mouth open.
            front = hp['front_mesh']
            bottom = lip - front['drop']
            if bottom <= hp['bottom'] + 2*balls[0]['r'] or bottom >= lip:
                raise ValueError('Front mesh must clear the feed opening')
            if not .012 <= front['pitch'] <= lip-bottom or not 0 < front['cord'] < .005:
                raise ValueError('Expected a positive cord radius and spacing for the front mesh')
            for u, v, edge in yarns(lip-bottom, 2*y, front['pitch'], hp.get('weave','diamond')):
                upper = cloth(np.ones_like(u), v)
                lower = np.c_[np.full_like(u,x1+.004), (2*v-1)*y, bottom-.007*np.sin(pi*v)]
                drape = upper*(1-u[:,None]) + lower*u[:,None]
                drape[:,0] += .006*np.sin(pi*u)*np.sin(pi*v)
                thickness = front['cord']*(1.55 if edge else 1.)
                k.tube('net_cord',drape,[thickness]*len(u),4,ref=(1,0,0))
        for p in k.parts():
            p.update(load_from=low,load_until=high)
            out.append(p)
    return out


def hopper(k, spec, outer, balls):
    hp = spec['hopper']
    width = .326
    length = .1535*hp['columns']
    x0 = hp['center'] - length/2-.009
    x1 = hp['center'] + length/2+.011
    top, low = hp['rim'], hp['bottom']
    wall = hp['wall']
    lip = top-{'black':.001,'rose':.075,'mesh':.032,'sling':.104,'clear':.048}[wall]
    # The bottom conveyors can be seen through the intake when it is empty.
    end = x1-hp.get('setback',0.)
    k.box('black_oxide', (end+x0)*.5, 0, low-.018, end-x0, 2*width, .012)
    for y in np.linspace(-.249,.249,6):
        k.bar('belt', (x0,y,low-.005), (end,y,low-.005), .04,.009)
    if end < x1:
        # The rolled edge sits above the number on a raised, clear tray.
        k.sheet('frost',[(end,-width,low),(end,width,low),
                         (x1,width,low+.022),(x1,-width,low+.022)])
        k.bar('machined',(x1,-width,low+.023),(x1,width,low+.023),.009)
    k.roller(x0+.01, low+.013, .021, 'black', .3, 8, 'rib_red')
    if wall == 'black':
        # Box extends almost to the bumper ends and hides the intake.
        x0, x1, width = x0-.034, min(outer/2-.017,x1+.056), .361
        k.sheet('shroud', [(x1+.011,-width,low), (x1+.011,width,low), (x1,width,lip),(x1,-width,lip)])
        k.bar('black_oxide', (x1,-width,lip), (x1,width,lip), .019)
        k.bar('black_oxide', (x1+.01,-width,low+.036), (x1+.01,width,low+.036), .022)
        # Fold-over fabric cap and the lower retaining strip.
        k.wire('coax',(x1+.006,-width,lip-.016),(x1+.004,width,lip-.015),.009,.0045)
        for s in (-1.,1.):
            k.wire('shroud',(x1+.004,s*.354,lip),(x1+.013,s*.344,low+.017),.017,.008)
            k.bar('black_oxide',(x1+.004,s*.335,low+.006),(x1+.004,s*.339,lip),.019)
            for zz in (.19,top-.007):
                k.cyl('brushed',(x1+.007,s*.336,zz),(x1+.016,s*.336,zz),.0043,6)
    elif wall == 'rose':
        x0 = min(x1-.15, x0+.02)
    else:
        k.sheet('tinted', [(x0,-width,low), (x0,width,low), (x0,width,top-.012), (x0,-width,top-.012)])
    for s in (-1, 1):
        y = s*width
        if wall == 'black':
            k.extrude('shroud', [(x0,y,low+.018),(x1+.011,y,low+.018),(x1,y,lip),(x0-.045,y,top)], [0,s*.004,0])
            k.bar('black_oxide', (x0-.045,y,top),(x1,y,lip),.017)
            k.gusset(y,[(x0-.042,top-.005),(x0-.071,low+.022),(x0+.019,low+.022)],'shroud',s)
            k.bar('abs',(x1,y,lip),(x1+.011,y,low+.016),.019)
            if 'side_grid' in spec['details']:
                k.card((.151,y+.008*s,top-.138), (0,s,0), .509,.302,'box',11+s)
            if 'side_patches' in spec['details']:
                from refine_kit import side_stickers
                side_stickers(k,.095,y+.0055*s,top-.145,.50,.30,s,np.random.default_rng(31+s))
            if 'braces' in spec['details']:
                k.gusset(y+s*.015,[(x1-.23,.169),(x1-.086,.216),(x1-.01,.173)],'machined',s)
                k.gear(x1-.108,y+s*.012,.182,.042,'machined')
            k.gusset(y+s*.008, [(x0+.026,.178),(x0+.195,.178),(x0+.026,.232)],'brushed',s)
            for xx in np.linspace(x0-.034, x1-.014, 10):
                k.cyl('brushed', (xx,y,top-.012), (xx,y+s*.011,top-.012), .0033,6)
        elif wall == 'rose':
            k.sheet('rose', [(x0,y,low),(x1,y,low),(x1,y,lip),(x0,y,top)])
            k.bar('machined', (x0,y,top),(x1,y,lip),.005)
            k.bar('wire_red', (x0,y,.351),(x1,y,.255), .004)
            k.gear(x0-.043,y,.285,.029,'brushed')
            k.cyl('fabricator',(x0+.014,y,.268),(x0+.114,y,.268),.016)
            k.bar('brushed',(x1,y,low+.02),(x1,y,lip),.009)
            k.bar('perforated',(x0-.018,y,.31),(x1,y,.227),.011,.030)
            for j,x in enumerate(np.linspace(x0,x1,7)):
                z=.31-(x-x0)*.083/(x1-x0)
                k.cyl('fabricator',(x,y,z),(x,y+s*.009,z),.004,6)
            k.cyl('brushed',(x0-.056,y,.26),(x0+.005,y,.291),.024,10)
            for j,x in enumerate(np.linspace(x0+.006,x1-.012,5)):
                k.cyl('machined',(x,y,lip-.021),(x,y+s*.008,lip-.021),.0046,6)
        else:
            panel = 'frost' if wall == 'clear' else 'tinted'
            k.sheet(panel, [(x0,y,low),(x1,y,low),(x1,y,lip-.009),(x0,y,top-.01)])
            k.bar('black_oxide' if wall != 'clear' else 'brushed', (x0,y,low+.015), (x0,y,top), .015)
            k.bar('abs' if wall != 'clear' else 'machined', (x1,y,low+.056), (x1,y,lip), .006)
            if wall=='clear' or not hp.get('cord'):
                k.wire('coax', (x0,y,top), (x1,y,lip), hp.get('edge_sag',.013),.0056)
            if 'side_card' in spec['details']:
                k.card((.021,y+.036*s,.286), (0,s,0), .151,.113,'white',3)
                k.box('rib_red',.029,y+.029*s,.155,.173,.009,.085)
                k.bar('black_oxide',(-.065,y+.031*s,.169),(-.072,y+.031*s,.373),.008)
            if 'front_card' in spec['details']:
                k.box('intake_blue', x0-.005, s*.287, .196, .052,.073,.263)
                k.bar('abs', (x0,y,top),(x0+.113,y,top-.017), .011)
                k.bar('abs', (x1-.084,y,lip-.017),(x1,y,lip), .009)
                # Silver mounting plates show through the black net skirt.
                k.sheet('clear_guard',[(x0,y,.192),(x0+.176,y,.189),
                                       (x0+.146,y,.391),(x0+.009,y,.425)])
                k.gusset(y+s*.004,[(x0,.173),(x0+.179,.198),(x0+.114,.307)],'machined',s)
                k.cyl('brushed',(x0+.089,y,.284),(x0+.089,y+s*.018,.284),.034,9)
                k.bar('punched_rail',(x0+.009,y,.385),(x0+.164,y,.172),.014,.013)
            if 'wrap' in spec['details']:
                for off in (0,.022):
                    pts = [(x0+.012,y,.489),(-.07,y,.435),(.015,y,.307),(.092,y,.295),
                           (.125,y,.366),(.071,y,.441),(-.011,y,.473),(-.059,y,.397),
                           (-.022,y,.348),(.048,y,.376),(.104,y,.449),(.234,y,.401)]
                    k.tube('net_cord',[(a+off,b+s*(.005+.27*off),c-.33*off) for a,b,c in pts],
                           [.0062]*len(pts),5,ref=(0,1.,0))
                k.wire('net_cord',(.151,y,.446),(.246,y,.442),.147,.0067)
                k.wire('net_cord',(.061,y+s*.014,.458),(.208,y+s*.014,.441),.176,.0075)
                k.wire('coax',(-.029,y+s*.018,.438),(.143,y+s*.018,.441),.157,.0091)
                k.wire('coax',(.067,y+s*.021,.474),(.123,y+s*.021,.377),.085,.0059)
            if 'braid' in spec['details']:
                for i, xx in enumerate(np.linspace(x0+.035,x1-.055,7)):
                    k.wire('wire_red' if not i else 'net_cord',(xx,y,.191),(xx+.055,y,.413),.021,.0025)
        k.bar('black_oxide', (x0,y,low),(end,y,low),.019)
        if end < x1:
            k.bar('brushed',(end,y,low),(x1,y,low+.024),.014)
    if 'front_card' in spec['details']:
        height = hp.get('card_z', .368)
        k.card((x1+.011,-.122,height), (1,0,0), .19,.191,'white',4)
        for yy in (-.216,-.027):
            k.bar('brushed',(x1+.01,yy,.221),(x1+.01,yy,max(.466,height+.096)),.004)
        k.wire('abs', (x1,-width,lip),(x1,width,lip),.012,.0073)
        # Thin fishing line at the outer corners of the hopper.
        for s in (-1,1):
            k.wire('coax',(x1-.017,s*width,lip),(x1-.061,s*width,.252),.019,.0037)
            k.wire('coax',(x1,s*width,lip-.056),(x1,s*.188,lip-.009),.037,.0027)
    if wall == 'rose':
        k.sheet('rose',[(x1,-width,low),(x1,width,low),(x1,width,lip),(x1,-width,lip)])
        # Translucent front flap, a red retention strip and its clear return.
        k.sheet('rose',[(x1+.013,-.31,low+.041),(x1+.013,.31,low+.041),
                        (x1+.009,.31,.359),(x1+.009,-.31,.359)])
        k.bar('anod_red',(x1+.018,-.304,.277),(x1+.018,.304,.277),.003,.017)
        k.bar('brushed',(x1+.015,-width,.225),(x1+.015,width,.225),.023,hp.get('rail_height',.037))
        k.bar('brushed',(x1+.015,-width,.381),(x1+.015,width,.381),.007,.009)
        for s in (-1,1):
            k.box('anod_red',x1+.004,s*.228,.255,.012,.074,.089)
    return (x0,x1,width,top,lip)


def tray_print(k, mark, team, x):
    """Small die-cut numbers on the clear front shield."""
    step = mark['width']/len(team)
    for j,d in enumerate(team):
        y = (j-len(team)/2)*step
        for poly in sleeve.vinyl(d, 'sport', .196):
            k.sheet(mark['mat'], [(x,y+u*step*.89,mark['rise']+(v-.5)*mark['height']) for u,v in poly])


def intake(k, spec, bounds, outer, team):
    x0,x1,y,top,lip = bounds
    it = spec['intake']
    reach = outer/2
    arm, style, z = it['arm'], it['style'], it['z']
    if style == 'internal':
        k.roller(reach-.043,z+.016,.039,it['roller'],.302,5,'black_oxide' if 'plain_roller' in spec['details'] else 'salmon')
        k.roller(reach-.038,z-.053,.012,'black',.308,9,'tyre')
        for s in (-1,1):
            k.bar('black_oxide',(reach-.008,.305*s,z-.037),(reach-.081,.312*s,.19),.019)
            k.bar('rib_red',(reach-.017,.301*s,.074),(reach-.025,.301*s,.185),.086,.021)
            for r in (.11,.247):
                k.bar('black_oxide',(reach+.001,r*s,z-.03),(reach+.001,r*s,z+.057),.018,.011)
        return
    # The base stays square. The working end is either above or between the pads.
    roller_x = reach-.009 if style != 'channel' else reach-.018
    if style == 'channel':
        k.roller(roller_x,z+.002,.022,'tyre',.308,9,'black_oxide')
        k.bar('brushed',(roller_x+.019,-.318,z+.035),(roller_x+.019,.318,z+.035),.017,spec['hopper'].get('rail_height',.035))
        k.bar('rib_red',(roller_x+.023,-.29,.178),(roller_x+.023,.29,.178),.013,.009)
        front=roller_x+.019
        k.sheet('clear_guard',[(front,-.319,z+.029),(front,.319,z+.029),
                               (front,.319,z+.22),(front,-.319,z+.22)])
        if 'front_print' in spec:
            tray_print(k,spec['front_print'],str(team),front+.001)
        for yy in (-.226,.226):
            k.box(it['roller'],roller_x,yy,z+.058,.012,.072,.036)
            for zz in (.057,.163):
                k.cyl('brushed',(roller_x,yy,zz+z),(front+.003,yy,zz+z),.006,7)
        for yy in (-.11,-.075,-.04,.069,.104,.139):
            k.box('rib_red',front+.002,yy,z+.15,.003,.025,.043)
        k.bar('machined',(front,-.319,z+.22),(front,.319,z+.22),.005)
    elif style == 'apron':
        k.roller(roller_x,z+.032,.031,it['roller'],.312,11,'black_oxide')
        k.bar('powder',(roller_x+.027,-.322,z+.019),(roller_x+.027,.322,z+.019),.018,.056)
        k.roller(roller_x+.002,z-.014,.024,'tyre',.299,14,'black_oxide')
        k.bar('machined',(roller_x+.024,-.308,z+.055),(roller_x+.024,.308,z+.055),.024,.008)
        for yy in np.linspace(-.262,.262,8):
            k.cyl('black_oxide',(roller_x+.036,yy,z+.03),(roller_x+.039,yy,z+.03),.0039)
    else:
        k.roller(roller_x,z,it.get('radius',.044) if style=='comb' else .027,it['roller'],.309,
                 12,'salmon' if style == 'comb' else 'black_oxide')
        k.roller(roller_x-.006,z+.071,.011,'machined',.325)
    for s in (-1,1):
        cy = s*(y+.014)
        if style == 'bow':
            k.extrude(arm,[(.054,cy,.322),(.103,cy,.315),(roller_x+.011,cy,z+.05),
                           (roller_x+.01,cy,z-.012),(.356,cy,z+.009),(.061,cy,.269)],[0,s*.016,0])
            k.bar('machined',(.061,cy,.268),(roller_x,cy,z-.01),.011,.008)
            k.bar('punched_rail',(-.146,cy,.228),(-.077,cy,.353),.012,.022)
            k.bar('powder',(-.163,cy,.329),(.037,cy,.302),.012,.016)
            for q in (0,.048):
                k.bar('fabricator',(-.132+q,cy+s*.002,.291),(.079+q,cy+s*.008,.334),.011,.008)
                k.bar('brushed',(-.128+q,cy+s*.008,.343),(.079+q,cy+s*.002,.283),.008,.012)
            for xx in (.083,.132,roller_x-.041):
                zz=.303-(xx-.061)*(.303-z-.017)/(roller_x-.061)
                k.cyl('fabricator',(xx,cy,zz),(xx,cy+s*.022,zz),.0045,6)
            k.bar('powder',(-.318,cy,.31),(-.031,cy,.353),.017,.019)
            k.bar('machined',(-.044,cy,.354),(.072,cy,.312),.021)
            for xx in (-.154,-.077,.002):
                zz = .351-max(0,xx)*.34
                k.bar('brushed',(xx,cy,zz+.011),(xx+.092,cy,zz-.095),.009)
                k.bar('machined',(xx,cy,zz-.095),(xx+.092,cy,zz+.011),.011)
                k.gear(xx,cy,zz-.049,.021,'fabricator',teeth=4)
            k.bar('brushed',(-.306,cy,.31),(-.254,cy,.192),.024,.033)
            k.gusset(cy,[(roller_x-.060,z-.008),(roller_x+.026,z-.011),(roller_x-.002,z+.091)],arm,s)
            k.gear(-.036,cy,.351,.035,'brushed','black',6)
            k.cyl('machined',(roller_x,s*.302,z+.095),(roller_x,cy,z+.095),.013)
            k.wire('coax',(-.26,cy,.327),(.083,cy,.341),.014,.005)
            k.gear(roller_x,cy,z+.075,.023,'brushed',teeth=3)
            if 'front_mesh' in spec['hopper']:
                # The pale end cheeks carry the two silver cross tubes.
                xx = roller_x
                k.extrude(arm,[(xx-.034,cy,z-.004),(xx-.033,cy,z+.125),
                               (xx+.002,cy,z+.15),(xx+.026,cy,z+.134),
                               (xx+.026,cy,z+.002),(xx,cy,z-.018)],[0,s*.012,0])
                for dz in (.003,.071,.105,.131):
                    k.cyl('black_oxide',(xx,cy+s*.012,z+dz),(xx,cy+s*.017,z+dz),.005,8)
        elif style == 'comb':
            k.gusset(cy,[(roller_x-.172,.215),(roller_x+.019,.199),(roller_x,.308)],'brushed',s)
            k.bar('machined', (roller_x,cy,z), (roller_x-.004,cy,lip-.007),.018)
            k.wire('coax', (roller_x-.012,cy,z+.087), (x0,cy,top),.071,.005)
            k.bar('brushed',(roller_x-.121,cy,.18),(roller_x,cy,.328),.011)
            k.gear(roller_x,cy,.31,.027,'fabricator')
            for x in np.linspace(roller_x-.15,roller_x-.023,3):
                k.wire('coax',(x,cy,.429),(x+.032,cy,.22),.02,.0038)
            if 'comb_lift' in spec['details']:
                k.tube('punched_rail',[(roller_x+.015,cy,.228),(roller_x+.019,cy,.35),
                                        (roller_x+.003,cy,.426),(roller_x-.051,cy,.453)],
                       [.008,.009,.008,.005],7,ref=(0,1,0))
                k.bar('perforated',(roller_x-.034,cy,.411),(roller_x+.018,cy,.284),.012)
                k.bar('brushed',(roller_x-.026,cy,.341),(roller_x-.132,cy,.394),.009)
                k.cyl('black_oxide',(roller_x-.016,cy,.329),(roller_x-.016,cy+.021*s,.329),.009,7)
        elif style == 'channel':
            k.bar(arm,(x0-.063,cy,.33),(roller_x+.025,cy,z+.016),.022,.044)
            k.bar('machined', (roller_x,cy,z+.028),(roller_x,cy,.411),.007)
            k.bar('machined',(x0-.064,cy+s*.011,.348),(roller_x,cy+s*.011,z+.035),.008,.007)
            for u in (.119,.178,.336,.366):
                zz=.333-.115*(u-x0+.064)/(roller_x+.089-x0)
                k.cyl('fabricator',(u,cy,zz),(u,cy+s*.014,zz),.005,6)
            k.bar('gearbox',(roller_x-.032,cy,z),(roller_x-.021,cy,z+.06),.027)
            k.gear(x0-.023,cy,.309,.023,'brushed',teeth=4)
            if 'belt_drive' in spec['details']:
                # Red toothed loop, idler and short motor shaft under each slide.
                for xx,zz,r in ((x0-.077,.267,.046),(x0+.031,.222,.022)):
                    k.gear(xx,cy+.009*s,zz,r,'anod_red','fabricator',7)
                    k.gear(xx,cy+.022*s,zz,r*.68,'brushed','black_oxide',5)
                k.bar('rib_red',(x0-.064,cy+.017*s,.308),(x0+.041,cy+.017*s,.242),.008)
                k.bar('rib_red',(x0-.081,cy+.017*s,.221),(x0+.031,cy+.017*s,.199),.008)
                k.bar('perforated',(x0-.110,cy,.316),(x0-.114,cy,.215),.021,.009)
                k.bar('anod_red',(x0-.089,cy,.288),(x0-.094,cy,.182),.014,.018)
                k.wire('coax',(x0-.086,cy,.303),(x0+.145,cy,.253),.038,.004)
                k.cyl('brushed',(x0-.076,cy,.266),(x0-.074,cy-s*.112,.265),.030,10)
        elif style == 'apron':
            k.bar('black_oxide',(x0,cy,.194),(roller_x,cy,z+.009),.015,.021)
            k.wire('coax',(x0,cy,.448),(roller_x,cy,z+.059),.041,.004)
            k.gear(roller_x-.056,cy,z+.06,.034,'fabricator')
        else:
            k.bar('black_oxide',(x0,cy,.265),(roller_x,cy,z),.018,.027)
            k.wire('coax',(-.075,cy,.384),(.324,cy,.303),.069,.006)
            k.bar('rib_red',(-.086,cy,.439),(-.078,cy,.215),.016,.017)
            k.bar('black_oxide',(roller_x,cy,z),(x1-.06,cy,lip),.017)
        k.gear(roller_x,cy,z,.022,'machined',teeth=4)
    if style == 'bow':
        k.roller(roller_x+.001,z+.105,.008,'fabricator',.34)
        k.roller(roller_x+.001,z+.131,.009,'brushed',.331)
        # Bright twin cross tubes, end plates and comb fingers framing the roller.
        for s in (-1,1):
            cy=s*.344
            k.gusset(cy,[(roller_x-.071,z+.006),(roller_x+.027,z-.017),
                         (roller_x+.022,z+.13)],'powder',s)
            k.bar('brushed',(roller_x,s*.336,z+.137),(roller_x+.005,s*.334,z+.015),.02)
            for dy in (.0,.025,.05,.075):
                k.bar('brushed',(roller_x-.05,s*(.235+dy),z-.011),(roller_x-.033,s*(.235+dy),z-.053),.009)
    if style == 'comb':
        k.roller(roller_x-.018,z+.09,.008,'brushed',.314)
        for s in (-1,1):
            k.wire('coax',(roller_x,s*.293,.27),(roller_x,s*.139,.424),.029,.005)
            k.wire('net_cord',(roller_x-.017,s*.297,.392),(roller_x-.028,s*.089,.402),.082,.0047)
            k.cyl('machined',(roller_x-.023,s*.311,z+.029),(roller_x-.023,s*.311,z+.148),.009,8)
            k.bar('brushed',(roller_x+.015,s*.309,z+.026),(roller_x-.005,s*.309,z+.157),.012)
            k.cyl('punched_rail',(roller_x-.015,s*.309,z+.154),(roller_x-.015,s*.333,z+.154),.014,8)
            k.bar('machined',(roller_x-.082,s*.337,z+.056),(roller_x+.011,s*.337,z+.042),.011)
        for i, yy in enumerate(np.linspace(-.278,.278,12)):
            k.cyl('rib_red',(roller_x,yy,z-.024),(roller_x+.018,yy,z+.028+.013*(i%2)),.017,8)
    if style == 'open':
        k.roller(roller_x-.017,z+.039,.018,'brushed',.326)
        k.roller(roller_x-.022,z+.075,.008,'machined',.321)
        for yy in np.linspace(-.296,.296,6):
            k.bar('brushed',(roller_x-.054,yy,z-.021),(roller_x-.135,yy,z+.093),.016,.011)
            k.bar('black_oxide',(roller_x-.141,yy,z+.091),(roller_x-.138,yy,.222),.017,.018)
        k.roller(roller_x-.009,z-.038,.02,'tyre',.31)
        k.bar('rib_red',(x0-.041,-y,top-.018),(x0-.041,y,top-.018),.023,.023)
        k.wire('net_cord',(roller_x,-.312,.292),(roller_x,.301,.29),.062,.007)
        for s in (-1.,1.):
            k.bar('orange_print',(-.136,y*s,.458),(.279,y*s,.418),.019,.022)
            k.gusset(.322*s,[(.217,.43),(.314,.425),(.369,.305)],'rib_red',s)
            k.bar('machined',(.344,.322*s,.331),(.278,.322*s,.388),.016,.012)
            k.cyl('brushed',(.283,.32*s,.419),(.283,.34*s,.419),.017,8)
            k.bar('perforated',(.253,y*s,.269),(roller_x,y*s,.19),.016,.013)
            k.gusset(.315*s,[(.268,.253),(.371,.148),(.391,.193)],'fabricator',s)
        k.bar('machined',(.294,-.308,.389),(.294,.314,.389),.01)


def cables(k, x, y, z, width, height, rng, count, accent):
    """Bundle a harness between the control electronics and motor controllers."""
    sign = np.sign(y)
    for j in range(count):
        a, b = rng.uniform(-1.,1.,2)
        d = rng.uniform(.001, .022)
        start = (x+width*a, y, z+height*.07)
        end = (x+width*b, y-sign*d, z+height)
        pts = [start, (x+width*a*.92, y+sign*.012, z+height*.21),
               (x+width*a+width*.19, y+sign*d, z+height*.54),
               (x+width*b+width*.25, y+sign*.022, z+height*.9),
               (x+width*b+.021, y, z+height*1.035), end]
        k.tube([accent,'coax','wire_red','black_oxide','wire_yellow','coax'][j%6], pts,
               [rng.uniform(.0023,.0057)]*len(pts), 5)


def beacon(k, pos, light='lamp_amber'):
    x,y,z = pos
    k.cyl('abs',(x,y,z-.016),(x,y,z),.024)
    k.cyl(light,(x,y,z),(x,y,z+.025),.017)
    k.ball(light,(x,y,z+.024),(.017,.017,.008))


def launcher_frame(k, x, width, height, accent, rng, cable, braces=True):
    for s in (-1,1):
        y = width*s
        for a in (x-.071, x+.070):
            k.bar('black_oxide',(a,y,.158),(a,y,height),.020,.028)
        k.bar(accent,(x-.071,y,height-.011),(x+.070,y,height-.011),.024)
        if braces:
            k.bar('brushed',(x-.068,y,.191),(x+.075,y,height-.014),.012,.018)
        k.gusset(y,[(x-.083,.156),(x+.08,.156),(x-.081,.233)],accent,s)
        for j in range(3):
            xx = x-.027+.033*j
            RK._motor(k,(xx,y*.94,.205+j*.059),(0,-s,0),L=.093,r=.034,cap=accent)
        cables(k,x,y+s*.009,.171,.073,height-.2,rng,10,cable)
        k.gear(x+.052,y+.016*s,height-.071,.044,accent)
        k.gear(x-.046,y+.013*s,height-.138,.031,'brushed')
        k.wire('belt',(x-.062,y+.022*s,height-.11),(x+.041,y+.022*s,height-.021),.008,.006)
    k.bar('black_oxide',(x-.045,-width,.178),(x-.045,width,.178),.032)
    k.bar(accent,(x,-width,height-.012),(x,width,height-.012),.023,.019)


def swivel(base, name, centre, reach):
    """Compact rotating upper cassette. Its own +X points along the shot.

    Keep the cable bows and side drives on the chassis. The hood rails,
    pressure roller, flywheel and their belt all turn with the upper race.
    """
    x, y, z = centre
    for off, r, h, mat in [(-.272,.103,.045,'black_oxide'),(-.227,.136,.014,'brushed'),
                          (-.213,.138,.014,'black_oxide'),(-.199,.133,.008,'machined')]:
        base.cyl(mat,(x,y,z+off),(x,y,z+off+h),r,32)
    head = Assembly()
    head.cyl('abs',(0,0,z-.191),(0,0,z-.175),.129,32)
    for t in np.linspace(0,2*pi,14,endpoint=False):
        a,b = .12*cos(t),.12*sin(t)
        head.cyl('brushed',(a,b,z-.175),(a,b,z-.169),.004,6)
    # Two transverse shafts leave a gap for the rising ball.
    front, back = reach+.039, reach-.145
    head.roller(front,z-.132,.034,'black_oxide',.089,3,'tyre')
    head.roller(back,z-.116,.031,'abs',.087,4,'tyre')
    head.bar('fabricator',(back,-.098,z-.066),(back,.098,z-.066),.014,.013)
    for s in (-1,1):
        v = s*.088
        head.gusset(v,[(back,z-.167),(front,z-.169),(back,z-.071)],'fabricator',s)
        head.gear(back,s*.097,z-.116,.024,'machined','black_oxide',6)
        head.gear(front,s*.098,z-.132,.019,'brushed','abs',5)
        for dz in (-.021,.021):
            head.bar('belt',(back,s*.106,z-.116+dz),(front,s*.106,z-.132+dz),.006,.009)
        path = [(back-.011,z-.154),(back-.012,z-.106),(back+.008,z-.074),
                (back+.038,z-.052),(reach-.052,z-.044),(reach+.012,z-.048)]
        head.sheet('clear_guard',[(u,v,h) for u,h in path] + [(front,v,z-.166)])
        head.tube('brushed',[(u,v,h) for u,h in path],[.005]*len(path),7,ref=(0,1,0))
        head.wire('coax',(back,v,z-.102),(.061,v,z-.157),.026,.004)
        head.cyl('machined',(front,v,z-.132),(front,v+s*.019,z-.132),.023,12)
        head.bar('machined',(front,v,z-.15),(path[-1][0],v,path[-1][1]),.012,.011)
        head.bar('black_oxide',(back,v,z-.075),(front,v,z-.127),.012,.013)
        for u,h in path[2:]:
            head.cyl('perforated',(u,v,h),(u,v+s*.009,h),.005,6)
            head.cyl('abs',(u,v,h),(u,v+s*.010,h),.0028,6)
    # Rolled dark hood with separate tracks and a radiused metal lip.
    # The transverse hardware sits behind the ball at release. The end
    # plates and quadrant drives are outboard of its two tangents.
    for (u,h),(u1,h1) in zip(path[:3],path[1:4]):
        head.sheet('shroud',[(u,-.087,h),(u,.087,h),(u1,.087,h1),(u1,-.087,h1)])
    head.roller(back+.033,z-.052,.008,'brushed',.08,5,'black_oxide')
    for s in (-1,1):
        for width in (.036,.073):
            rail = [(u-.006,s*width,h+.004) for u,h in path[:4]]
            head.tube('brushed',rail,[.004]*4,6,ref=(0,1,0))
        outer = [(u,s*.097,h+.005) for u,h in path[1:]]
        head.tube('machined',outer,[.0065]*len(outer),8,ref=(0,1,0))
        head.bar('brushed',(back,s*.099,z-.108),(reach-.047,s*.099,z-.045),.009,.013)
        head.bar('brushed',(front,s*.097,z-.128),(reach-.047,s*.097,z-.045),.009,.011)
        head.gear(reach-.052,s*.099,z-.061,.021,'machined','abs',5)
        head.wire('coax',(front,s*.112,z-.131),(reach-.052,s*.112,z-.061),.035,.004)
    return dict(name='head_'+name, loc=[x,y,0.], motion='aim', outlet=name), head


def exit_wheels(k, bank, printed=False, guide=None):
    """The marks on one broad shaft are wheel treads, not separate turrets."""
    trim = bank['trim']
    sign = cos(np.radians(bank['bearing_deg']))
    for x,y,z in bank['outlets'].values():
        axle = x + .064*sign
        h = z - .104
        k.cyl('fabricator',(axle,y-.079,h),(axle,y+.079,h),.012,10)
        for a in (-.045,0,.045):
            k.cyl('tyre',(axle,y+a-.018,h),(axle,y+a+.018,h),.034,16)
            k.cyl(trim,(axle,y+a-.005,h),(axle,y+a+.005,h),.035,16)
        if not printed:
            k.cyl('black_oxide',(x-.071*sign,y-.071,h-.018),(x-.071*sign,y+.071,h-.018),.037,16)
        for s in (-1,1):
            v = y+s*.078
            path = [(x-.092*sign,v,h-.074),(x-.094*sign,v,h-.014),
                    (x-.078*sign,v,h+.022),(x-.043*sign,v,h+.045),(x+.009*sign,v,h+.051)]
            k.tube(guide or trim,path,[.005]*len(path),6,ref=(0,1,0))
            k.bar('brushed',path[-1],(axle,v,h),.009,.006)
            k.cyl('machined',(axle,v,h),(axle,v-s*.007,h),.018,10)
            k.cyl('black_oxide',(axle,v,h),(axle,v+s*.002,h),.008,6)


def twin(k, spec, rng):
    """Dual open wheel bays, curved pneumatic hoses, side bearing plates."""
    bank = spec.get('working_shooter')
    launcher_frame(k,-.264,.303,.347 if bank else .449,'machined',rng,'coax')
    for s in (-1,1):
        if not bank:
            # Two roof rails over the shooter and a pair of grooved grey flanges on the outer plate.
            for u in (.051,.259):
                k.bar('machined',(-.363,s*u,.366),(-.181,s*u,.501),.015,.022)
                k.bar('brushed',(-.327,s*u,.193),(-.334,s*u,.387),.023)
                k.bar('black_oxide',(-.188,s*u,.499),(-.177,s*u,.215),.021)
                k.bar('black_oxide',(-.323,s*u,.258),(-.187,s*u,.45),.011,.013)
                k.gusset(s*u,[(-.369,.327),(-.145,.492),(-.254,.323)],'fabricator',s)
            # Annular roller bands separated by silver bearing hardware.
            for j in range(3):
                x, z = -.332+j*.062, .292+j*.077
                k.cyl('black_oxide',(x,.041*s,z),(x,.277*s,z),.045,16)
                for y in (.074,.137,.214):
                    k.cyl('tyre',(x,y*s,z),(x,(y+.035)*s,z),.054,16)
                k.gear(x,s*.268,z,.038,'machined',teeth=6)
        for j in range(2):
            x = -.341+j*.094
            k.gear(x,s*.318,.361+.078*j,.039,'machined')
            k.bar('brushed',(x,s*.299,.415+.062*j),(x,s*.306,.282),.01)
        pts = [(-.33,s*.307,.317),(-.285,s*.343,.389),(-.18,s*.353,.408),
               (-.057,s*.362,.421),(.101,s*.361,.426),(.248,s*.352,.395),(.342,s*.335,.308)]
        if 'arcs' in spec['details']:
            pts.append((.393,s*.339,.246))
            k.tube('brushed' if bank else 'powder',pts,[.009]*len(pts),8)
            k.wire('coax',(-.172,.358*s,.329),(.045,.352*s,.301),.063,.005)
            k.gear(-.114,s*.354,.326,.032,'anod_red')
            k.wire('wire_red',(-.22,s*.323,.252),(-.042,s*.349,.356),.045,.006)
            k.gusset(s*.338,[(-.321,.29),(-.19,.222),(-.156,.366)],'brushed',s)
        if bank:
            # Translucent cheek plate over the lower drive. The top of
            # the cassette remains free to swivel inside the frame.
            v = s * .324
            k.sheet('tinted',[(-.359,v,.245),(-.34,v,.361),(-.214,v,.448),
                              (-.151,v,.407),(-.115,v,.224)])
            k.bar('machined',(-.352,v,.361),(-.218,v,.439),.015,.009)
            k.bar('brushed',(-.296,v,.302),(-.21,v,.435),.013,.017)
            k.bar('fabricator',(-.13,v,.251),(-.187,v,.413),.017,.015)
            k.wire('powder',(-.326,v,.285),(-.19,v,.332),.017,.004)
            for u in np.linspace(0,1,7):
                k.cyl('black_oxide',(-.352+.134*u,v,.361+.078*u),
                      (-.352+.134*u,v+.009*s,.361+.078*u),.004,6)
        if not bank:
            k.cyl('intake_blue',(-.17,s*.19,.188),(-.17,s*.19,.451),.038)
            for y in np.linspace(.025,.261,4):
                k.bar('fabricator',(-.311,s*y,.414),(-.184,s*y,.508),.013)
    if not bank:
        k.roller(-.201,.489,.012,'machined',.286,5,'black')
        k.roller(-.313,.386,.014,'machined',.282)
        for y in (-.254,-.204,-.148,.148,.204,.254):
            k.bar('perforated',(-.192,y,.496),(-.278,y,.426),.007,.014)
            k.cyl('black_oxide',(-.227,y,.463),(-.227,y,.478),.0054,6)
    # The launcher end reads as two dark bays with a pair of windows
    # above the rollers, a narrow post and a full-width cloth lip.
    if not bank:
        k.bar('shroud',(-.356,-.307,.487),(-.356,.307,.487),.019,.033)
    for s in (-1,1):
        k.bar('abs',(-.342,s*.298,.32),(-.35,s*.298,.371 if bank else .507),.017)
        k.sheet('tinted',[(-.368,s*.021,.352),(-.368,s*.299,.352),
                          (-.362,s*.299,.379 if bank else .485),(-.362,s*.021,.379 if bank else .485)])
        k.box('black_oxide',-.371,s*.158,.26,.018,.244,.104)
        for h in ((.335,) if bank else (.381,.433)):
            k.bar('fabricator',(-.36,s*.12,h-.025),(-.353,s*.255,h+.018),.015,.011)
            k.cyl('machined',(-.355,s*.117,h),(-.381,s*.117,h),.01,7)
        k.wire('brushed',(-.385,s*.055,.355),(-.39,s*.291,.336),.016,.004)
        for x in (-.338,-.253,-.155):
            k.wire('coax',(x,s*.32,.169),(x+.047,s*.323,.354),.031,.004)
    for s in (-1,1):
        if not bank:
            k.bar('black_oxide',(-.218,s*.284,.488),(-.034,s*.284,.511),.014)
            k.bar('machined',(-.191,s*.085,.47),(-.044,s*.085,.481),.008)
        k.gear(-.216,s*.327,.371,.026,'black_oxide')
        if not bank:
            k.wire('coax',(-.234,s*.264,.466),(-.023,s*.257,.446),.028,.007)
    k.box('abs',-.324,0,.169,.026,.527,.081)
    if 'rear_lamp' in spec['details']:
        k.box('abs',-.377,-.161,.196,.037,.058,.146)
        k.cyl('rib_red',(-.387,-.161,.301),(-.402,-.161,.301),.03,12)
        k.cyl('lamp_tail',(-.402,-.161,.301),(-.41,-.161,.301),.022,12)
        k.cyl('lamp_amber',(-.41,-.161,.301),(-.413,-.161,.301),.014,12)
        k.wire('powder',(-.362,-.126,.25),(-.362,.082,.25),.059,.0042)
    k.bar('black_oxide',(-.385,0,.186),(-.378,0,.366 if bank else .495),.025)
    k.bar('brushed',(-.376,-.318,.36),(-.376,.318,.36),.017,.013)
    for s in (-1,1):
        k.bar('brushed',(-.362,.154*s,.178),(-.362,.157*s,.371),.018)
        if 'twin_gear' in spec['details']:
            for xx,zz in ((-.278,.402),(-.212,.457)):
                k.gear(xx,.354*s,zz,.03,'machined','black_oxide',6)
            if not bank:
                # Curved edge of the shooter guide, proud of the roller stacks.
                for j in range(3):
                    y=s*(.072+j*.082)
                    k.tube('punched_rail',[(-.36,y,.354),(-.311,y,.421),(-.268,y,.478),
                                            (-.221,y,.494),(-.176,y,.502)],[.006]*5,6,ref=(0,1,0))
                    k.bar('machined',(-.321,y,.413),(-.222,y,.476),.014,.009)
                    for x,z in ((-.309,.424),(-.263,.48),(-.202,.499)):
                        k.cyl('fabricator',(x,y,z-.005),(x,y,z+.008),.0045,6)
            k.wire('powder',(-.395,.029*s,.338),(-.398,s*.268,.327),.015,.007)
            k.bar('powder',(-.392,.26*s,.348),(-.382,.355*s,.34),.017,.012)
            k.bar('machined',(-.38,.342*s,.342),(-.278,.36*s,.383),.017,.023)
            k.bar('machined',(-.278,.36*s,.383),(-.154,.361*s,.36),.014,.019)
            k.bar('black_oxide',(-.147,.359*s,.36),(-.195,.348*s,.219),.017,.021)
            k.gear(-.275,s*.359,.383,.024,'punched_rail','black',5)
            k.bar('punched_rail',(-.383,.312*s,.337),(-.336,.339*s,.297),.021,.012)
            k.cyl('brushed',(-.389,.306*s,.186),(-.389,.306*s,.336),.008,8)
            k.wire('coax',(-.397,s*.137,.181),(-.393,s*.099,.32),.04,.005)
    beacon(k,(-.305,-.294,.424))
    if bank:
        return [swivel(k, name, centre, bank['turret_radius']) for name,centre in bank['outlets'].items()]


def placard(k, spec, rng):
    """Two tall lit cheeks. A low ramp and transverse rollers span the back."""
    p=spec['placard']
    start,end=p['start'],p['start']+p['length']
    middle=(start+end)/2
    top=.172+p['rise']
    launcher_frame(k,-.279,.265,.439,'brushed',rng,'wire_red')
    k.roller(-.277,.416,.041,'black_oxide',.234,7,'tyre')
    k.roller(-.246,.335,.031,'rib_red',.263,6,'black_oxide')
    k.box('abs',-.286,0,.438,.123,.614,.051)
    if 'ramp' in spec['details']:
        k.box('brushed',-.344,0,.171,.017,.607,.132)
        for z in (.182,.289):
            k.bar('machined',(-.356,-.314,z),(-.356,.314,z),.012)
        for y in np.linspace(-.266,.266,8):
            k.cyl('black_oxide',(-.358,y,.276),(-.354,y,.276),.0043)
        k.bar('black_oxide',(-.323,0,.293),(-.298,0,.463),.027,.034)
        k.roller(-.308,.393,.023,'black',.283)
        k.roller(-.299,.466,.011,'machined',.293)
        k.bar('punched_rail',(-.358,-.293,.248),(-.358,.293,.248),.007,.011)
    for s in (-1,1):
        y=s*.349
        if 'clear_sides' in spec['details']:
            k.sheet('smoke_panel',[(start,y,.172),(end,y,.172),(end,y,top),(start,y,top)])
        else:
            k.box('ink_screen',middle,y,.172,p['length'],.009,p['rise'])
        if 'side_grid' in spec['details']:
            k.card((middle,y+s*.011,.172+p['rise']/2),(0,s,0),p['length'],p['rise']-.011,
                   'bold' if 'bold_sponsors' in spec['details'] else 'placard',62+s,
                   emblem=.55 if 'small_emblem' in spec['details'] else 1.)
        if 'edge_led' in spec['details']:
            k.bar('lamp_ice',(start,y+s*.014,top),(start+p['strip'],y+s*.014,top),.012,.016)
            k.bar('lamp_green',(start-.011,y+s*.014,top),(start+.029,y+s*.014,top),.013,.02)
        for x in (end-.077,end+.008):
            k.bar('machined',(x,y+s*.021,.171),(x,y+s*.021,.333),.009)
        for j in range(2):
            z=.17+j*.079
            k.bar('perforated',(end-.076,y+s*.022,z),(end+.006,y+s*.022,z+.074),.014)
            k.bar('brushed',(end-.076,y+s*.021,z+.074),(end+.006,y+s*.021,z),.008)
            for x in (end-.076,end+.006):
                k.cyl('perforated',(x,y+s*.022,z+.074),(x,y+s*.031,z+.074),.0094,6)
        k.bar('brushed',(start,y,top-.008),(end,y,top-.008),.012)
        k.bar('machined',(start-.007,y,.181),(start-.01,y,top),.018)
        k.bar('abs',(end-.01,y,.391),(end+.075,y,.201),.011)
        k.cyl('black_oxide',(end-.046,y,.423),(end-.046,y+s*.022,.423),.014,8)
        k.wire('coax',(-.076,y,.415),(.375,y,.402),.096,.006)
    k.roller(-.204,.476,.023,'black_oxide',.286,4,'rib_red')
    if 'ramp' in spec['details']:
        # A pair of crossed laces and the red returns behind the intake.
        for s in (-1,1):
            k.bar('machined',(-.25,.208*s,.469),(-.249,.046*s,.336),.009,.008)
            k.bar('punched_rail',(-.242,.039*s,.471),(-.242,.209*s,.344),.013,.012)
            k.bar('rib_red',(-.265,s*.27,.472),(-.195,s*.288,.492),.029,.034)
            k.wire('coax',(-.249,.071*s,.469),(-.276,.281*s,.421),.081,.004)
    beacon(k,(-.306,.203,.491))


def salmon(k, spec, rng):
    launcher_frame(k,-.265,.291,.389,'machined',rng,'coax')
    k.box('abs',-.194,0,.157,.121,.636,.286)
    k.sheet('shroud',[(-.251,-.32,.437),(-.251,.32,.437),
                      (-.145,.35,.472),(-.145,-.35,.472)])
    for s in (-1,1):
        k.gusset(s*.33,[(-.299,.422),(-.143,.47),(-.144,.354)],'black_oxide',s)
        k.bar('fabricator',(-.314,s*.327,.418),(-.126,s*.341,.469),.009,.014)
    k.roller(-.322,.264,.047,'salmon',.276)
    k.roller(-.258,.329,.035,'black',.27,10,'tyre')
    k.bar('machined',(-.36,-.304,.212),(-.36,.304,.212),.023,.026)
    k.bar('black_oxide',(-.278,-.321,.394),(-.278,.321,.394),.065,.068)
    if 'edge_led' in spec['details']:
        k.bar('lamp_ice',(-.312,-.242,.402),(-.312,.26,.402),.013,.023)
        k.bar('lamp_green',(-.312,-.296,.402),(-.312,-.24,.402),.013,.023)
    for s in (-1,1):
        y=s*.296
        k.gusset(y,[(-.38,.166),(-.36,.317),(-.185,.46)],'brushed',s)
        k.gear(-.331,y+s*.013,.262,.038)
        k.gear(-.271,y+s*.010,.34,.026,'anod_gold')
        k.bar('black_oxide',(-.28,y,.39),(-.148,y,.483),.047,.038)
        k.bar('fabricator',(-.308,y,.171),(-.137,y,.244),.015,.022)
    beacon(k,(-.321,.283,.38))


def hood(k, spec, rng):
    launcher_frame(k,-.287,.264,.492,'fabricator',rng,'rib_red',False)
    k.roller(-.268,.361,.052,'tyre',.241,7,'black')
    k.roller(-.209,.446,.046,'black',.258,8,'tyre')
    # Rolled canvas over the drum. Give its silhouette a continuous
    # round turn even against the pale carpet of a near camera.
    path = [(-.39,.167),(-.395,.372)]
    path.extend([(-.267-.128*cos(a),.372+.143*sin(a)) for a in np.linspace(.12,pi/2,10)])
    path.append((-.185,.506))
    half = spec.get('shroud',{}).get('half',.245)
    low, high = span = spec.get('shroud',{}).get('span',(-half,half))
    for j, ((a,b),(c,d)) in enumerate(zip(path,path[1:])):
        k.sheet('shroud',[(a,low,b),(a,high,b),(c,high,d),(c,low,d)])
    for s in (-1,1):
        edge = span[(s+1)//2]
        k.tube(spec.get('shroud',{}).get('edge_mat','machined'),[(x,edge,z) for x,z in path],[spec.get('shroud',{}).get('edge',.008)]*len(path),8)
        if 'edge' not in spec.get('shroud',{}):
            k.tube('perforated',[(x-.002,edge+.008*s,z+.001) for x,z in path],[.004]*len(path),6)
            k.bar('machined',(-.393,edge,.17),(-.315,edge,.489),.012)
        k.sheet('frost',[(-.366,.33*s,.171),(-.367,.33*s,.475),(-.176,.33*s,.501),
                         (-.098,.33*s,.418),(-.139,.33*s,.179)])
        k.bar('brushed',(-.355,.326*s,.474),(-.162,.326*s,.493),.011)
        k.cyl('fabricator',(-.309,.327*s,.398),(-.302,.343*s,.399),.033,12)
        k.gear(-.288,.337*s,.431,.024,'perforated','black_oxide',5)
        k.bar('brushed',(-.244,s*.269,.191),(-.208,s*.269,.469),.019)
        k.gear(-.268,s*.291,.337,.047,'rib_red')
        cables(k,-.264,s*.278,.204,.063,.214,rng,8,'wire_red')
        k.cyl('anod_red',(-.329,.314*s,.192),(-.314,.311*s,.336),.02)
    if 'plenum' in spec['details']:
        k.bar('brushed',(-.307,-.254,.511),(-.307,.254,.511),.013)
        k.roller(-.199,.509,.011,'perforated',.254)
        k.bar('powder',(-.155,-.226,.361),(-.155,.226,.361),.026,.033)
        for j in range(15):
            xx = -.218+j*.03
            k.cyl('black_oxide',(-.135,xx,.365),(-.146,xx,.365),.009,6)
        for s in (-1,1):
            k.gusset(.321*s,[(-.355,.184),(-.346,.412),(-.248,.454)],'brushed',s)
            k.gear(-.253,s*.336,.306,.038,'anod_red')
            k.bar('machined',(-.328,s*.346,.462),(-.206,s*.346,.433),.012)
            k.bar('brushed',(-.206,s*.346,.433),(-.145,s*.345,.277),.01,.014)
            k.gear(-.189,s*.348,.377,.028,'rib_red','black_oxide',5)
            k.cyl('punched_rail',(-.311,s*.301,.319),(-.311,s*.344,.319),.021,7)
            k.wire('wire_red',(-.274,s*.349,.339),(-.196,s*.348,.407),.018,.0048)
            k.bar('wire_red',(-.318,s*.318,.205),(-.172,s*.302,.362),.009)
            cables(k,-.24,s*.31,.163,.09,.242,rng,11,'coax')
    beacon(k,(-.344,.283,.424))


def crossbar(k, spec, rng):
    launcher_frame(k,-.248,.297,.45,'rib_red',rng,'coax',False)
    for x,z,r,mat in [(-.337,.241,.026,'black'),(-.327,.289,.013,'powder'),(-.286,.382,.046,'rib_red'),
                      (-.227,.415,.055,'orange_print'),(-.31,.451,.021,'rib_red')]:
        k.roller(x,z,r,mat,.266)
    k.bar('rib_red',(-.239,-.325,.483),(-.239,.325,.483),.054,.032)
    k.bar('brushed',(-.342,-.27,.193),(-.342,.27,.193),.025,.012)
    for s in (-1,1):
        y = .321*s
        for a,b in [((-.321,.468),(-.107,.468)),((-.31,.466),(-.285,.24)),
                    ((-.106,.46),(-.212,.352)),((-.106,.467),(-.119,.309))]:
            k.bar('orange_print',(a[0],y,a[1]),(b[0],y,b[1]),.024,.029)
        if 'triangle' in spec['details']:
            k.gusset(y,[(-.238,.362),(-.241,.487),(-.11,.479)],'rib_red',s)
            k.bar('orange_print',(-.292,y,.455),(-.16,y,.343),.013)
            k.bar('orange_print',(-.263,y,.347),(-.126,y,.445),.014)
        k.bar('black_oxide',(-.336,y,.195),(-.33,y,.431),.018)
        k.gear(-.252,y+s*.008,.318,.059,'black_oxide','brushed')
        k.gear(-.309,y+s*.015,.398,.033,'rib_red')
        k.wire('coax',(-.309,y,.451),(-.077,y,.219),.082,.008)
        k.wire('coax',(-.312,y,.25),(-.252,y,.41),.03,.007)
        k.bar('machined',(-.324,s*.066,.223),(-.323,s*.066,.424),.013,.007)
    if 'rear_rollers' in spec['details']:
        for y in (-.26,-.033,.09,.264):
            k.bar('black_oxide',(-.372,y,.168),(-.352,y,.444),.012,.014)
        for y in (-.304,.304):
            cables(k,-.286,y,.155,.09,.272,rng,12,'coax')
            k.bar('brushed',(-.361,y*.75,.179),(-.343,y*.08,.191),.022)
        for z in (.234,.302):
            k.roller(-.362,z,.008,'machined',.241)
            for a,b in ((-.25,-.1),(.024,.259)):
                k.cyl('punched_rail',(-.368,a,z),(-.368,b,z),.009,8)
        for s in (-1,1):
            k.bar('rib_red',(-.283,s*.288,.472),(-.178,s*.147,.49),.011)
            k.bar('rib_red',(-.285,s*.128,.487),(-.121,s*.291,.476),.015)
            k.bar('powder',(-.388,s*.032,.173),(-.38,s*.241,.183),.016)
        k.wire('coax',(-.369,.221,.246),(-.372,-.185,.347),.047,.009)
        k.wire('coax',(-.361,.136,.403),(-.362,-.18,.214),.05,.006)
        k.gusset(.324,[(-.341,.482),(-.323,.352),(-.244,.459)],'rib_red',1)
        k.bar('rib_red',(-.357,.303,.174),(-.354,.306,.449),.034,.025)
        k.bar('orange_print',(-.357,.297,.214),(-.357,.202,.172),.017,.029)
        k.cyl('brushed',(-.359,.286,.345),(-.378,.286,.345),.021,8)
        k.box('rib_red',-.342,.0,.391,.061,.107,.096)
        for y in (-.262,-.092,.095,.245):
            k.gusset(y,[(-.359,.386),(-.335,.481),(-.196,.487)],'rib_red',np.sign(y))
            k.bar('perforated',(-.365,y,.225),(-.369,y,.269),.011,.007)
        k.bar('black_oxide',(-.329,-.291,.49),(-.329,.29,.49),.019)
    k.box('lamp_blue',-.361,.194,.214,.021,.021,.013)
    beacon(k,(-.28,-.312,.459))


def turret(k, spec, rng):
    """Turntable in the chassis and a separately keyed rotating head."""
    a,b = -.228,.0
    bank = spec.get('working_shooter')
    if bank:
        (name,) = bank['outlets']
        a,b,_ = bank['outlets'][name]
    for s in (-1,1):
        for x in (a+.108, a-.111):
            k.bar('brushed',(x,.147*s,.152),(x,.147*s,.357),.031)
            k.bar('rib_red',(x,.16*s,.151),(a,.142*s,.328),.012)
            RK._motor(k,(x,.145*s,.173),(0,0,1),.115,.041)
        cables(k,a-.028,.20*s,.149,.112,.177,rng,14,'rib_red')
        k.bar('machined',(a-.129,.183*s,.347),(a+.131,.183*s,.347),.029)
        k.bar('wire_red',(a-.11,.207*s,.175),(a-.21,.139*s,.319),.011)
        k.bar('wire_red',(a-.21,.139*s,.319),(a-.11,.123*s,.353),.009)
        k.bar('rib_red',(a-.138,.209*s,.153),(a+.109,.21*s,.153),.021)
        k.gear(a+.063,s*.211,.236,.044,'brushed')
        if 'braid' in spec['details']:
            cables(k,a-.013,.197*s,.185,.119,.161,rng,11,'wire_red')
            k.wire('coax',(a-.071,.188*s,.33),(a+.116,.205*s,.233),.079,.008)
        if 'flange' in spec['details']:
            k.gusset(.198*s,[(a-.112,.151),(a-.144,.327),(a-.031,.324)],'anod_red',s)
    k.cyl('black_oxide',(a,b,.166),(a,b,.342),.116,20)
    if 'rear_pod' in spec['details']:
        # The white oval and two small silver lines are conspicuous from behind.
        for y in (-.24,.222):
            k.bar('machined',(-.363,y,.172),(-.363,y,.345),.016)
            k.bar('brushed',(-.378,y,.329),(-.311,y,.354),.018)
            k.bar('rib_red',(-.359,y,.271),(-.361,.024,.187),.012)
        k.bar('brushed',(-.358,-.25,.343),(-.358,.237,.343),.012)
        k.box('abs',-.369,.195,.264,.044,.184,.107)
        k.ball('powder',(-.4,.196,.263),(.027,.089,.055))
        for yy in (.158,.235):
            k.cyl('black_oxide',(-.421,yy,.252),(-.428,yy,.252),.005,6)
        for j in range(5):
            k.wire(('coax','wire_red','brushed')[j%3],(-.366,.221-j*.029,.323),
                   (-.368,-.143-j*.015,.224+.017*j),.065-j*.008,.0048)
        RK._motor(k,(-.354,-.161,.252),(-1,0,0),.044,.043)
        k.cyl('anod_red',(-.399,-.161,.252),(-.407,-.161,.252),.027,12)
    for z,r,c in [(.325,.18,'brushed'),(.343,.188,'black_oxide'),(.358,.176,'machined')]:
        k.cyl(c,(a,b,z),(a,b,z+.016),r,36)
    head = Assembly()
    head.cyl('black_oxide',(0,0,.372),(0,0,.385),.153,32)
    for ang in np.linspace(0,2*pi,16, endpoint=False):
        x,y = .148*cos(ang), .148*sin(ang)
        head.cyl('powder',(x,y,.377),(x,y,.389),.005,6)
    head.roller(.087,.435,.030,'abs',.096,3,'rib_red')
    head.roller(-.058,.477,.045,'black',.084,3,'tyre')
    for s in (-1,1):
        y=s*.10
        pts=[(-.108,.377),(-.126,.475),(-.086,.54),(.012,.52),(.11,.448),(.133,.379),(-.108,.377)]
        for p,q in zip(pts,pts[1:]):
            head.bar('machined',(p[0],y,p[1]),(q[0],y,q[1]),.012,.012)
        for i,j in [(0,2),(0,3),(1,3),(1,5),(2,5),(0,4),(0,5)]:
            p,q=pts[i],pts[j]
            head.bar('brushed',(p[0],y,p[1]),(q[0],y,q[1]),.007,.009)
        if 'pulleys' in spec['details']:
            head.gear(.086,y,.434,.037,'gum','anod_gold',4)
            head.gear(.023,y,.490,.034,'gum','anod_gold',4)
            for x,z in ((.086,.434),(.023,.490)):
                head.cyl('black_oxide',(x,y+s*.014,z),(x,y+s*.019,z),.017,12)
                head.cyl('laser',(x,y+s*.019,z),(x,y+s*.021,z),.011,6)
            head.bar('perforated',(-.116,y,.462),(-.052,y,.54),.009)
            head.bar('perforated',(-.118,y,.407),(.018,y,.518),.010)
        head.gear(-.084,y,.469,.031,'machined')
        head.bar('black_oxide',(-.066,y,.487),(.019,y,.51),.006)
        head.wire('coax',(-.112,.102*s,.402),(.062,.093*s,.508),.043,.005)
    head.bar('machined',(-.085,-.11,.539),(-.085,.11,.539),.015)
    head.bar('machined',(-.099,-.11,.518),(-.099,.11,.518),.011)
    beacon(k,(a-.084,.215,.32))
    joint = dict(name='head', loc=[a,b,0], motion='aim')
    if bank:
        joint['outlet'] = name
        u = bank['turret_radius']
        z = bank['outlets'][name][2]
        for v in (-.082,.082):
            head.tube('brushed',[(u-.176,v,z-.13),(u-.162,v,z-.077),
                                 (u-.121,v,z-.042),(u-.025,v,z-.031)],[.006]*4,7,ref=(0,1,0))
    return joint, head


LAUNCHERS = dict(twin=twin, hood=hood, salmon=salmon, crossbar=crossbar, placard=placard, turret=turret)


def build(spec, team, alliance, outer, radius, seed=2718, *, team_shooters=False, refine=None):
    base = Assembly()
    rng = np.random.default_rng([seed, int(team)])
    materials = dict(SURFACES)
    if refine:
        # Optional second look at covers, surfaces, nets and a few mechanisms.
        import refine_kit
        spec = refine_kit.adjust(spec, refine, team)
        materials.update({k: {**SURFACES.get(k, {}), **v} for k, v in refine['surfaces'].items()})
    palette = dict(materials)
    frame = outer-2*RK.BUMPER_T
    RK._base(base,frame,rng,spec["drive_accent"])
    tray = spec.get('working_tray', {}) if team_shooters else {}
    for key in ('cloth', 'number'):
        if key in tray:
            spec = {**spec, key: {**spec[key], **tray[key]}}
    sleeve.sew(base, spec, outer, team, alliance, rng, materials, refine and refine['cover'])
    if team_shooters:
        from shooter_feed import hopper as working_hopper
        bank = spec['shooter']
        mesh = bank.get('mesh', {})
        if not mesh.keys() <= {'pitch', 'cord'}:
            raise ValueError("Expected mesh pitch or cord radius")
        hp = {**working_hopper(spec), **mesh}
        it = spec['intake'].copy()
        for name in ('front_bias', 'rail_height', 'card_z', 'edge_sag', 'sag', 'ruffle', 'front_mesh'):
            if name in tray:
                hp[name] = tray[name]
        if 'roller_z' in tray:
            it.update(z=tray['roller_z'], radius=tray['roller_r'])
        spec = dict(spec, working_shooter=bank, hopper=hp, intake=it)
    if refine:
        spec['hopper'] = refine_kit.cords(spec['hopper'], refine, team)
    balls = slots(spec,radius,np.random.default_rng([seed, int(team), 7]) if refine else rng,
                  refine.get('loose_pack', 0) if refine else 0)
    if spec['launcher'] == 'enclosed':
        from modular_launcher import enclosure
        if not team_shooters or bank['kind'] not in ('none', 'spill') or spec['intake'].get('travel'):
            raise ValueError('Expected an enclosed body without a launcher or slide')
        enclosure(base,spec['mount'])
        if bank['kind'] == 'spill':
            from preload_rack import parts as rack_parts
            balls, joints = rack_parts(bank,radius)
            return materials, base.parts()+balls, joints
        if spec['mount'].get('bare_drive'):
            return materials, base.parts(), []
        return materials, base.parts()+balls, []
    sled = Assembly()
    bounds = hopper(sled,spec,outer,balls)
    if spec.get('basket_frame'):
        from district_kit import basket
        basket(sled,spec,bounds)
    folding = spec['intake']['style']=='fold'
    if not folding and spec['intake']['style']!='inboard':
        intake(sled,spec,bounds,outer,team)
    if spec['launcher']=='side_bank':
        from batch_hardware import right_bank
        moving=right_bank(base,sled,spec,bounds,rng,team)
    elif spec['launcher']=='cantilever':
        moving=[]
    elif spec['launcher']=='cradle':
        from district_kit import cradle
        moving = cradle(base,spec,rng)
    elif spec['launcher'] == 'rack':
        from modular_rack import assemble
        moving = assemble(base, sled, spec, bounds, rng, team)
    elif spec['launcher'] == 'modular':
        from modular_launcher import assemble
        moving = assemble(base,sled,bounds,spec,rng)
    else:
        moving = LAUNCHERS[spec['launcher']](base,spec,rng)
    if folding:
        from district_kit import fold
        moving = (moving if isinstance(moving,list) else [moving] if moving else []) + [fold(spec,outer)]
    if team_shooters and spec['shooter']['kind'] != 'turret' and spec['launcher']!='side_bank':
        exit_wheels(base,spec['shooter'],printed=refine and 'red_frame' in refine_kit.select(refine,team).get('add',()),
                    guide='black_oxide' if refine else None)
    if spec.get('hardware'):
        import batch_hardware
        batch_hardware.fit(base,sled,moving,spec,bounds)
    if refine:
        refine_kit.apply(sled, base, spec, bounds, refine, team, np.random.default_rng([seed, int(team), 3]))
    moving_bin = sled.parts()+net(spec,bounds,balls)+balls
    joints = []
    travel = spec['intake'].get('travel',0.)
    if travel and not folding:
        # Paired telescoping ways engage at full extension.
        for side in (-1,1):
            y = .309*side
            base.bar('fabricator',(-.236,y,.161),(.243,y,.161),.023,.024)
            base.bar('machined',(-.087,y,.175),(.217,y,.175),.017,.009)
            base.cyl('black_oxide',(-.12,y,.167),(.273,y,.167),.007)
        joints.append(dict(name='scoop',loc=[0.,0.,0.],motion='slide',travel=travel))
        moving_bin = [dict(p,joint='scoop') for p in moving_bin]
    parts = base.parts()+moving_bin
    for joint, head in (moving if isinstance(moving,list) else [moving] if moving else []):
        joints.append(joint)
        parts += [dict(p,joint=joint['name']) for p in head.parts()]
    if team_shooters:
        bank = spec['shooter']
        expected = set(bank['outlets']) if bank['kind']=='turret' else set()
        if {j.get('outlet') for j in joints if j['motion']=='aim'} != expected:
            raise ValueError('The selected launcher and the moving exits disagree')
    # Keep a finish change on one team's components local to that robot.
    # Preserve the mask policy of its surface in mixed-material meshes.
    finishes = dict(spec.get('finishes', {}))
    opacity = {**tray.get('opacity', {}), **(refine_kit.select(refine, team).get('opacity', {}) if refine else {})}
    for name, alpha in opacity.items():
        # Only thin sheets already marked as see-through in both the
        # colour mesh and the ID pass. Never turn a solid part invisible.
        if name not in CLEAR or not 0 < alpha < 1:
            raise ValueError(f'Invalid transparent sheet finish for {name}')
        finishes.setdefault(name, {})
    for name, changes in finishes.items():
        if 'alpha' in changes or name not in palette:
            raise ValueError(f'Expected a known finish without a visibility change: {name}')
        key = f'team_{team}_{name}'
        matched = [p for p in parts if p['mat']==name]
        if not matched:
            raise ValueError(f'Unused finish: {team} {name}')
        materials[key] = {**palette[name], **changes}
        if name in opacity:
            if any(not p.get('through') for p in matched):
                raise ValueError(f'Solid component shares transparent sheet {name}')
            materials[key]['alpha'] = opacity[name]
        for p in matched:
            p['mat'] = key
    return materials, parts, joints
