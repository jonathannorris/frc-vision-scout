"""Flat modelling preview. Same scan converter and views as the 2025 sheet,
with depth-based contact shading, softer metal highlights and coloured LED spill.
All lighting here is for inspection only. The scene uses the Cycles materials.
"""
import cv2
import numpy as np
from y2025.robots25_preview import pixels


def contact(depth, image):
    """Darken recesses with nearer neighbours. Operates at output resolution."""
    shade = np.zeros_like(depth)
    for x, y in ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)):
        for r in (3, 9, 19):
            delta = depth - np.roll(depth, (x*r, y*r), axis=(1, 0))
            shade += np.clip((delta-.002*r)/(.004*r), 0, 1)*np.clip(1.-delta/.38, 0, 1)
    return image * (1.-cv2.GaussianBlur(shade, (0, 0), .9)[:, :, None]*.041)


def render(parts, materials, uv, depth, eye, size, aa=2):
    w = size * aa
    img = np.full((w*w, 3), [93, 88, 87], np.float32)
    buf = np.zeros(w*w)
    glass = []
    glow = np.zeros_like(img)
    light = np.array([.28, -.35, .895])
    for part in parts:
        if part['kind'] != 'mesh':
            continue
        m = materials[part['mat']]
        V = np.asarray(part['verts'])
        xy = (uv(V) + .5)*aa - .5
        points = np.column_stack((xy, 1 / depth(V)))
        faces = part['faces']
        tri = np.array([(f[0], f[j - 1], f[j]) for f in faces for j in range(2, len(f))])
        # Long straight edges bend noticeably at the edge of these fisheye views.
        # Split the largest triangles before projecting so flush print stays visible.
        pieces = V[tri]
        fixed = []
        for _ in range(4):
            big = np.max(np.ptp(pieces, axis=1), axis=1) > .105
            if not big.any():
                break
            fixed.append(pieces[~big])
            x, y, z = pieces[big].transpose(1, 0, 2)
            l, mj, r = (x + y)/2, (y + z)/2, (z + x)/2
            pieces = np.concatenate([np.stack(v, 1) for v in ((x, l, r), (l, y, mj), (r, mj, z), (mj, r, l))])
        if fixed:
            V = np.concatenate(fixed + [pieces]).reshape(-1, 3)
            tri = np.arange(len(V)).reshape(-1, 3)
            points = np.column_stack(((uv(V) + .5)*aa - .5, 1/depth(V)))
        a, b, c = V[tri].transpose(1, 0, 2)
        n = np.cross(b - a, c - a)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        view = eye - (a + b + c)/3
        view /= np.linalg.norm(view, axis=1, keepdims=True)
        half = view + light
        half /= np.linalg.norm(half, axis=1, keepdims=True)
        n *= np.where((n*view).sum(1)[:, None]<0, -1, 1)
        shine = np.maximum((n*half).sum(1), 0)**(10/m.get('rough', .5))
        metal = m.get('metallic', 0.)
        lit = .51 + .45*np.maximum(0, n@light) + .20*np.maximum(0, n[:, 2])
        lit += .16*(n*view).sum(1) + .22*np.minimum(0, n[:, 2])
        energy = m.get('emission', 0.)
        color = np.array(m['color'][::-1])
        lit += min(.65, energy*.35)
        col = color*(lit[:, None] - .15*metal)
        col += (.065 + .92*metal + .13*m.get('coat', 0))*shine[:, None]
        # A narrow strip of overhead luminaires in the polished faces.
        refl = 2*n*(n*view).sum(1)[:, None]-view
        col += metal*.48*np.exp(-((refl[:, 2:3]-.39)/.134)**2)
        if energy>5:
            col[:] = np.minimum(1., color*3+.23)
        col = 255*np.clip(col, 0, 1)**.46
        if m.get('alpha', 1) < 1:
            for i, f in enumerate(tri):
                alpha = m['alpha'] + .4*(1 - abs(n[i]@view[i]))**3
                glass.append((points[f, 2].mean(), points[f], col[i], min(alpha, 1)))
            continue
        for i in range(0, len(tri), 2500):
            idx, px, z = pixels(points[tri[i:i + 2500]], w)
            np.maximum.at(buf, px, z)
            keep = z == buf[px]
            img[px[keep]] = col[idx[keep] + i]
            glow[px[keep]] = (color**.65)*min(500, 1.9*energy) if energy>5 else 0
    for _, tri, color, al in sorted(glass, key=lambda e:e[0]):
        _, px, z = pixels(tri[None], w)
        px = px[z >= buf[px]]
        img[px] += al*(color - img[px])
    def reduce(a):
        return cv2.resize(a, (size, size), interpolation=cv2.INTER_AREA)
    im = reduce(img.reshape(w, w, 3))
    depth_buffer = np.max(buf.reshape(size, aa, size, aa), axis=(1, 3))
    im = contact(1/np.maximum(1e-5, depth_buffer), im)
    leds = reduce(glow.reshape(w, w, 3))
    im += cv2.GaussianBlur(leds, (0, 0), 3.1) + .76*cv2.GaussianBlur(leds, (0, 0), 9.)
    return np.clip(im, 0, 255).astype('uint8')


def sheet(parts, mats, size=440):
    pts = np.vstack([p['verts'] for p in parts if p['kind'] == 'mesh'])
    center = (pts.max(0) + pts.min(0))/2
    views = []
    for az in np.radians([35, 125, 215, 305]):
        d = np.array([np.cos(az)*.91, np.sin(az)*.91, .415])
        right = np.array([-np.sin(az), np.cos(az), 0.])
        basis = np.stack([right, np.cross(right, d)], axis=1)
        def depth(p):
            return 3.9 - (p - center)@d
        def project(p):
            return ((p - center)@basis)/depth(p)[:, None]
        q = project(pts)
        mid = (q.max(0) + q.min(0))/2
        scale = .94*size / np.ptp(q, axis=0).max()
        def uv(p):
            return (project(p) - mid)*scale + size*.5
        views.append(render(parts, mats, uv, depth, center + 3.9*d, size))
    return np.hstack(views)
