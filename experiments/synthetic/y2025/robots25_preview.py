"""Small CPU z-buffer for the 2025 modelling sheet and fitted-camera previews."""
import cv2
import numpy as np


def spans(start, stop, size):
    # Integer sample locations for a batch of half-open intervals.
    a, b = np.clip(np.ceil([start, stop]), 0, size).astype(int)
    n = np.maximum(0, b - a)
    end = np.cumsum(n)
    idx = np.repeat(np.arange(len(n)), n)
    return idx, np.arange(len(idx)) + (a + n - end)[idx]


def pixels(tris, size):
    """Interpolate reciprocal depth over triangles, one batch of scanlines at a time."""
    order = np.argsort(tris[:, :, 1], axis=1)
    a, b, c = np.take_along_axis(tris, order[:, :, None], axis=1).transpose(1, 2, 0)
    row, y = spans(a[1], c[1], size)
    lower = y >= b[1, row]
    def intersect(first, last):
        t = (y - first[1]) / np.maximum(last[1] - first[1], 1e-9)
        return first + (last - first) * t
    A, B, C = a[:, row], b[:, row], c[:, row]
    p = intersect(A, C)
    q = intersect(np.where(lower, B, A), np.where(lower, C, B))
    line, x = spans(np.minimum(p[0], q[0]), np.maximum(p[0], q[0]), size)
    z = p[2, line] + (x - p[0, line]) * (q[2, line] - p[2, line]) / (q[0, line] - p[0, line])
    return row[line], y[line] * size + x, z


def render(parts, materials, uv, depth, eye, size, aa=2):
    w = size * aa
    img = np.full((w*w, 3), [93, 88, 87], np.float32)
    buf = np.zeros(w*w)
    glass = []
    glow = np.zeros_like(buf)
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
        shine = abs((n*half).sum(1)) ** (7 / m.get('rough', .5))
        metal = m.get('metallic', 0.)
        lit = .46 + .63*abs(n@light) + .24*abs((n*view).sum(1))
        col = np.array(m['color'][::-1]) * (lit[:, None] + min(3., m.get('emission', 0)))
        col += (.04 + .65*metal) * shine[:, None]
        col = 255*np.clip(col, 0, 1)**.455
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
            glow[px[keep]] = float(m.get('emission', 0) > 5)
    for _, tri, color, al in sorted(glass, key=lambda e:e[0]):
        _, px, z = pixels(tri[None], w)
        px = px[z >= buf[px]]
        img[px] += al*(color - img[px])
    im = cv2.resize(img.reshape(w, w, 3), (size, size), interpolation=cv2.INTER_AREA)
    bloom = cv2.GaussianBlur(glow.reshape(w, w), (0, 0), 4*aa)
    im += 115*cv2.resize(bloom, (size, size))[:, :, None]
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
