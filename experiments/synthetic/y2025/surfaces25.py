"""Einstein-specific field finishes. No frame or crop is used as a map."""
import cv2
import numpy as np

from y2025 import field25 as F

L, W, CX, CY = F.L, F.W, F.CX, F.CY

FIELD_MATERIALS = {
    'floor25':dict(color=(.096, .096, .098), rough=.974, specular=.24, pile=.24, depth=.00155,
                   occlusion=[.128, .52], weave_map=dict(image='floor.png', span=list(F.CARPET), centre=[CX, CY])),
    'seam_tape':dict(color=(.081, .079, .081), rough=.91, specular=.22, worn=dict(rough=.17, tone=.28)),
    'join':dict(color=(.068, .066, .066), rough=.89, specular=.2),
    'tape_red':dict(color=(.68, .102, .118), rough=.52),
    'tape_blue':dict(color=(.094, .25, .69), rough=.54),
    'truss_alu':dict(color=(.94, .92, .96), metallic=.92, rough=.152, coat=.28, worn=dict(scale=12, rough=.27, tone=1.8)),
    'rail_alu':dict(color=(.70, .69, .70), metallic=.808, rough=.22, worn=dict(scale=11, rough=.22, tone=1.65)),
    'chain':dict(color=(.74, .71, .69), metallic=.75, rough=.245),
    'hdpe_black':dict(color=(.0096, .0085, .0088), rough=.29, specular=.35, worn=dict(rough=.24, tone=.94)),
    'fence_black':dict(color=(.004, .004, .005), rough=.52, specular=.2),
    'reef_purple':dict(color=(.28, .094, .213), rough=.36, coat=.17),
    'reef_red':dict(color=(.214, .047, .053), rough=.197, emission=1.94, worn=dict(scale=6, rough=.38, tone=3.1)),
    'reef_blue':dict(color=(.028, .061, .167), rough=.211, emission=1.9, worn=dict(scale=6, rough=.38, tone=3.02)),
    'coral':dict(color=(.91, .86, .886), rough=.425, emission=1.1),
    'coral_in':dict(color=(.48, .37, .35), rough=.65),
    'algae':dict(color=(.021, .443, .421), person=dict(image='algae.png', gain=.985),
                 rough=.39, specular=.536, emission=1.75),
    'polycarb':dict(color=(.17, .178, .209), alpha=.076, rough=.085),
    'reef_clear':dict(color=(.17, .156, .175), alpha=.037, rough=.092),
    'station_clear':dict(color=(.12, .132, .199), rough=.089, alpha=.102, sheet=dict(gain=.38, wave=.06, haze=.32)),
    'lower_clear':dict(color=(.091, .086, .1), alpha=.018, rough=.158, sheet=dict(gain=.86, power=2, wave=.032, haze=.16)),
    'mesh_plate':dict(color=(.387, .373, .374), metallic=.42, rough=.354, person=dict(image='mesh.png', gain=1.125, cut=True)),
    'plate_back':dict(color=(.052, .05, .05), metallic=.5, rough=.42),
    'barge_face':dict(color=(.195, .39, .613), rough=.55, emission=6.7),
    'barge_wave':dict(color=(.009, .132, .28), rough=.51, emission=4.),
    'barge_ink':dict(color=(.0008, .001, .0025), specular=.09, rough=.72),
    'barge_back':dict(color=(.051, .049, .05), metallic=.37, rough=.52),
    'barge_clear':dict(color=(.34, .37, .49), alpha=.085, rough=.105),
    'barge_blue':dict(color=(.029, .105, .92), rough=.52, emission=31.),
    'barge_red':dict(color=(.96, .043, .053), rough=.51, emission=29.),
    'red_led':dict(color=(1., .134, .082), emission=144.),
    'blue_led':dict(color=(.137, .53, 1.), emission=165.),
    'net_red':dict(color=(.513, .086, .093), emission=7., rough=.54),
    'net_blue':dict(color=(.067, .079, .606), emission=7., rough=.54),
    'knots':dict(color=(.056, .048, .05), rough=.7, person=dict(image='trough.png', gain=.67, cut=True)),
    'net_lining':dict(color=(.083, .075, .088), rough=.61, metallic=.32,
                      person=dict(image='net.png', gain=.73, cut=True)),
}


def carpet(path, seed):
    """Fine nap, seams, arcs of scrubbed pile and pairs of tyre tracks."""
    rng = np.random.default_rng([seed, 155])
    floor = cv2.imread(str(path), 0).astype('f')
    h, w = floor.shape
    sx, sy = w/F.CARPET[0], h/F.CARPET[1]
    floor = (floor-101)*.571 + 89.83
    floor += rng.standard_normal((h, w), dtype=np.float32)*5.1
    floor += cv2.resize(rng.standard_normal((h//2, w//3), dtype=np.float32), (w, h))*3.2
    for x in [2.73, 6.4, 10.08, 13.74]:
        u = round((x-CX)*sx+w/2)
        floor[:, u:u+2] *= .8
        floor[:, u-2:u] += 3.4
    for y in [1.68, 5.30]:
        v = round((CY-y)*sy+h/2)
        floor[v:v+2] *= .87
        floor[v+2:v+4] += 3.4
    wear = np.zeros_like(floor)
    for i in range(1950):
        x, y = rng.uniform(.3, L-.3), rng.uniform(.1, W-.1)
        if i%3 == 0:
            x, y = rng.choice((1.3, L-1.3))+rng.normal(0, .68), rng.choice((1.63, W-1.63))+rng.normal(0, .4)
        a = rng.uniform(0, 2*np.pi)
        t = np.linspace(-.5, .5, 14)
        arc = rng.uniform(-1.3, 1.3)*t*t
        reach = min(.69, rng.exponential(.128)+.03)
        for j in range(2 if i%4 == 0 else 1):
            u = reach*t
            v = reach*arc+.03*j+rng.normal(0, .002, len(t))
            pts = np.c_[w/2+sx*(x-CX+u*np.cos(a)-v*np.sin(a)), h/2-sy*(y-CY+u*np.sin(a)+v*np.cos(a))]
            cv2.polylines(wear, [np.int32(pts)], False, float(rng.uniform(-23., -1.2)), int(rng.integers(1, 5)))
    floor += cv2.GaussianBlur(wear, (5, 5), .84)
    floor *= np.interp(np.arange(h), [0., h*.46, h*.84, h], [1.024, 1., .968, .953]).astype('f')[:, None]
    x = (np.arange(w)-w/2)/sx
    floor *= np.interp(abs(x), [0., 2., 4.4, 7.8, 9.], [1., 1., .986, .92, .807]).astype('f')
    pic = floor[:, :, None]*np.array([.997, 1.006, .992], 'f')
    cv2.imwrite(str(path), np.clip(pic, 0, 255).astype('uint8'))


def maps(folder, seed):
    carpet(folder/'floor.png', seed)
    # Plain moulded rubber with a very fine grip, a weld and a valve.
    h, w = 512, 1024
    v, u = np.ogrid[:h, :w]
    rng = np.random.default_rng([seed, 51])
    grain = 1+.051*np.sin(u*.66+v*.36)*np.sin(v*.65)+rng.normal(0, .018, (h, w))
    grain[h//2-1:h//2+1] *= .794
    grain[h//2+1:h//2+2] *= 1.13
    algae = np.clip(grain[:, :, None]*[170, 177, 51], 0, 255).astype('uint8')
    cv2.circle(algae, (241, 312), 6, (124, 125, 20), -1)
    cv2.circle(algae, (241, 312), 3, (43, 54, 15), -1)
    # Small mould registration stripes and a batch stamp. No badge.
    for x in (256, 768):
        cv2.putText(algae, '25', (x-23, 280), cv2.FONT_HERSHEY_SIMPLEX, .83, (49, 61, 17), 3, cv2.LINE_AA)
        for j in range(16):
            y = 221+(3*j)%7
            cv2.line(algae, (x-39+5*j, y), (x-39+5*j, 244), (55, 67, 21), 1+j%3, cv2.LINE_AA)
        cv2.ellipse(algae, (x, 253), (47, 39), 0, 76, 467, (102, 108, 34), 2, cv2.LINE_AA)
        for j in range(3):
            cv2.line(algae, (x-31, 249+5*j), (x+31, 249+5*j), (37, 51, 14), 2, cv2.LINE_AA)
    cv2.imwrite(str(folder/'algae.png'), algae)
    # Knotted twine on the sloping sides of the net. Low-opacity fabric
    # between the knots mutes the painted ribs under the basket.
    v, u = np.ogrid[:1360, :207]
    a, b = u/19, v/18
    line = np.minimum(abs((a+b) % 1-.5), abs((a-b) % 1-.5))
    knot = np.exp(-(line/.036)**2)
    wav = np.sin(u*.083+np.sin(v*.021)*.86)
    value = 83+55*knot+7*wav+rng.normal(0, 7, knot.shape)
    alpha = 145+85*knot+wav*11
    cv2.imwrite(str(folder/'net.png'), np.dstack([value*1.057, value, value, alpha]).astype('uint8'))
    # Folds, tight cross stitches and shallow puckers over the lit trough.
    v, u = np.ogrid[:1440, :96]
    fold = v+2.7*np.sin(u*.045+v*.042)+1.9*np.cos(u*.073-v*.013)
    rim = np.exp(-((abs(u-48)-46)/3)**2)
    crease = np.exp(-((fold % 47-24)/1.56)**2)
    ink = 64+9*np.sin(fold*.17)-22*crease
    alpha = 8+np.clip(62*crease+102*rim+14*np.sin(fold*.051), 0, 179)
    cv2.imwrite(str(folder/'trough.png'), np.dstack([ink, ink, ink, alpha]).astype('uint8'))
    # Staggered perforations. Each hole has a bright lip and a shadow.
    v, u = np.ogrid[:768, :1536]
    a, b = u*39/1536, v*36/768
    d = np.hypot(((a+.5*(np.floor(b)%2))%1-.5), b%1-.5)
    value = np.interp(d, [.16, .25, .32, .40, .73], [22, 40, 252, 213, 147])
    alpha = np.interp(d, [.16, .25, .32, .40], [1, 12, 248, 255])
    # A dark roll at both ends and a broken strip reflection along the glass.
    falloff = np.minimum(u, 1535-u)
    value = value*(.729+.334*np.clip(falloff/237, 0, 1))
    value += 34*np.exp(-((v-207+u*.093)/39)**2)
    value += 15*np.exp(-((v-47-u*.12)/188)**2)
    im = np.dstack([value*.997, value, value, alpha])
    cv2.imwrite(str(folder/'mesh.png'), np.clip(cv2.GaussianBlur(im, (5, 5), 1.1), 0, 255).astype('uint8'))


def prints(static):
    plates = []
    for ob in static:
        if ob['name'] == 'seam_middle':
            ob['mat'] = 'join'
        if ob.get('image') == 'plate.png':
            if ob['name'].endswith('_1'):
                offset = .012 if ob['name'].startswith('blue') else -.012
                corners = [[x+offset, y, z] for x, y, z in ob['corners']]
                plates.append(dict(kind='quad', name=ob['name']+'_cover', mat='lower_clear', corners=corners, role='field'))
            del ob['image']
            ob['mat'] = 'mesh_plate' if ob['name'].endswith('_1') else 'plate_back'
        if ob['name'].startswith('end_word'):
            s = 1 if ob['name'] == 'end_word1' else -1
            y = 7.912 if s == 1 else .138
            ob.update(F.lettering(ob['name'], 'REEFSCAPE', .109, (CX, y+s*.012, 2.168),
                                  (-s, 0, 0), (0, s, 0), 'barge_ink', weight=.21, wide=.522, gap=.143))
        if ob['name'].startswith('end_wave'):
            for i, p in enumerate(ob['verts']):
                p[0] = CX+.91*(p[0]-CX)
                x = p[0]-CX
                lo = 1.89+.084*(x/.46)**4
                hi = 1.96+.033*np.sin(-x*6.4+.14)
                p[2] = max(lo+.003, hi) if i < 21 else lo
        if ob['name'].startswith('barge_back'):
            # The end camera pass already suppresses these trays by name.
            ob['loc'][2] = 1.899
            ob['size'][1] = 3.25
    static.extend(plates)
    for s, c in [(-1, 'red'), (1, 'blue')]:
        y = CY+s*1.99
        corners = [[CX+.115*i, y+1.79*j, 1.924] for i, j in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
        static.append(dict(name=f'barge_back_knots_{c}', kind='quad', corners=corners, mat='knots', role='field'))
        static.append(dict(name=f'barge_back_{c}', kind='box', loc=[CX, y, 1.907], size=[.216, 3.61, .009], mat=f'net_{c}', role='field'))
        for d in (-1, 1):
            a = [CX+.117*d, 1.923]
            b = [CX+.508*d, 2.212]
            corners = [[b[0], y+1.79, b[1]], [a[0], y+1.79, a[1]], [a[0], y-1.79, a[1]], [b[0], y-1.79, b[1]]]
            static.append(dict(name=f'barge_back_side_{c}{d}', kind='quad', corners=corners, mat='net_lining', role='field'))
    # Small screw heads and the brushed lip around the printed end face.
    for d in (-1, 1):
        for i, (dx, z) in enumerate(((.445, 2.152), (.365, 2.025))):
            static.append(dict(kind='ball', name=f'barge_bolt{d}_{i}', loc=[CX+d*dx, .121, z], r=.009, mat='barge_ink', role='field'))
