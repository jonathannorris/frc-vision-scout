"""Camera conversions between the pipeline's fitted broadcast camera and what a renderer can produce.

The pipeline camera (frc_vision_scout.field.Camera) is a Kannala-Brandt fisheye with separate fx / fy, a free
principal point and three distortion terms. No renderer takes that directly, so two routes are provided:

1. pinhole + warp (works in every engine, exact): render an ordinary perspective image looking down the same
   optical axis, large enough to cover every ray of the broadcast picture, then resample it with `warp_maps` so each
   output pixel takes the colour of the ray the fitted camera assigns to it. `PinholePlan` holds the render size and
   focal length.
2. Cycles "fisheye lens polynomial" (Cycles only, approximate): `cycles_polynomial` fits Blender's 4th-degree
   theta(r) polynomial to the fitted lens and reports the fit error in pixels.

Pure numpy; importable without Blender and without the pipeline package.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

OUT_W, OUT_H = 1920, 540   # the broadcast's field view (top half of the 1920x1080 frame)


def kb_distort(theta, k):
    t2 = theta * theta
    poly, tp = 1.0, 1.0
    for ki in k:
        tp = tp * t2
        poly = poly + ki * tp
    return theta * poly


def kb_valid_theta(k, limit=np.radians(88.0)) -> float:
    """Largest angle up to which the fitted lens polynomial keeps increasing. Some stored fits turn over before the
    picture corners (the field never reaches them); beyond this angle the model has no meaning."""
    th = np.linspace(0, limit, 4000)
    d = np.diff(kb_distort(th, k))
    bad = np.nonzero(d <= 0)[0]
    return float(th[bad[0]] if len(bad) else limit)


def kb_undistort(theta_d, k):
    """Inverse of kb_distort on its increasing branch, by table lookup (robust where Newton steps are not).
    Values beyond the valid range are clamped to the last valid angle."""
    th = np.linspace(0, kb_valid_theta(k), 20000)
    return np.interp(np.asarray(theta_d, float), kb_distort(th, k), th)


def valid_mask(cam: dict, out_size=None):
    """True for output pixels inside the lens model's valid range."""
    W, H = out_size or (OUT_W, OUT_H)
    uu, vv = np.meshgrid(np.arange(W, dtype=float), np.arange(H, dtype=float))
    thd = np.hypot((uu - cam["cx"]) / cam["fx"], (vv - cam["cy"]) / cam["fy"])
    return thd < kb_distort(kb_valid_theta(cam["k"]), cam["k"]) * 0.999


def cam_rays(cam: dict, uv):
    """Camera-frame ray directions (x right, y down, z forward; z = 1) for full-frame pixels uv (N,2)."""
    uv = np.atleast_2d(np.asarray(uv, float))
    xd = (uv[:, 0] - cam["cx"]) / cam["fx"]
    yd = (uv[:, 1] - cam["cy"]) / cam["fy"]
    thd = np.hypot(xd, yd)
    th = kb_undistort(thd, cam["k"])
    s = np.where(thd > 1e-12, np.tan(th) / np.maximum(thd, 1e-12), 1.0)
    return np.c_[xd * s, yd * s, np.ones_like(xd)]


def rodrigues(rvec):
    r = np.asarray(rvec, float)
    th = np.linalg.norm(r)
    if th < 1e-12:
        return np.eye(3)
    k = r / th
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(th) * K + (1 - np.cos(th)) * K @ K


def project(cam: dict, xyz, *, pointwise=False):
    """World points (N,3) -> full-frame pixels (N,2), the same maths as field.Camera.project."""
    xyz = np.atleast_2d(np.asarray(xyz, float))
    R = rodrigues(cam["rvec"])
    # Batched 1x3 products preserve the rounding of separate single-point
    # calls. A single Nx3 GEMM can change the last bit of unrounded truth.
    rotated = (xyz[:, None, :] @ R.T)[:, 0] if pointwise else xyz @ R.T
    Xc = rotated + np.asarray(cam["tvec"], float)
    z = Xc[:, 2]
    a, b = Xc[:, 0] / z, Xc[:, 1] / z
    r = np.hypot(a, b)
    thd = kb_distort(np.arctan(r), cam["k"])
    s = np.where(r > 1e-12, thd / np.maximum(r, 1e-12), 1.0)
    uv = np.c_[cam["fx"] * a * s + cam["cx"], cam["fy"] * b * s + cam["cy"]]
    uv[z <= 0] = np.nan
    return uv


def blender_matrix_world(cam: dict) -> np.ndarray:
    """4x4 world matrix for a Blender camera object (looks along its -Z, +Y up) matching the fitted pose.
    The world frame is the field frame (metres, z up)."""
    R = rodrigues(cam["rvec"])                     # world -> camera (x right, y down, z forward)
    C = -R.T @ np.asarray(cam["tvec"], float)
    M = np.eye(4)
    M[:3, :3] = R.T @ np.diag([1.0, -1.0, -1.0])   # columns: camera right, up, back in world
    M[:3, 3] = C
    return M


@dataclass
class PinholePlan:
    width: int
    height: int
    f_px: float          # focal length of the pinhole render in its own pixels
    supersample: float

    @property
    def cx(self):        # optical axis at the picture centre, in pixel-index coordinates
        return (self.width - 1) / 2

    @property
    def cy(self):
        return (self.height - 1) / 2

    def lens_mm(self, sensor_width: float = 36.0) -> float:
        return self.f_px * sensor_width / self.width

    def to_dict(self):
        return dict(width=self.width, height=self.height, f_px=self.f_px, supersample=self.supersample,
                    sensor_width_mm=36.0, lens_mm=self.lens_mm())


def pinhole_plan(cam: dict, supersample: float = 1.3, out_size=(OUT_W, OUT_H), margin_px: int = 8) -> PinholePlan:
    """Smallest centred pinhole render that covers every ray of the output picture with at least `supersample`
    source pixels per output pixel at the picture centre and no fewer than 1 anywhere."""
    W, H = out_size
    u = np.r_[np.linspace(0, W - 1, 200), np.full(60, 0), np.full(60, W - 1), np.linspace(0, W - 1, 200)]
    v = np.r_[np.full(200, 0), np.linspace(0, H - 1, 60), np.linspace(0, H - 1, 60), np.full(200, H - 1)]
    d = cam_rays(cam, np.c_[u, v])
    th_max = float(np.arctan(np.hypot(d[:, 0], d[:, 1])).max())
    # output pixels per radian is at most fx * d(theta_d)/d(theta); the pinhole gives at least f_px per radian
    th = np.linspace(0, th_max, 200)
    k = cam["k"]
    deriv = 1 + sum((2 * i + 1) * ki * th ** (2 * i) for i, ki in enumerate(k, start=1))
    f_px = float(supersample * max(cam["fx"], cam["fy"]) * max(1.0, deriv.max()))
    hx = float(np.abs(d[:, 0]).max()) * f_px
    hy = float(np.abs(d[:, 1]).max()) * f_px
    width = 2 * (int(np.ceil(hx)) + margin_px)
    height = 2 * (int(np.ceil(hy)) + margin_px)
    return PinholePlan(width, height, f_px, supersample)


def warp_maps(cam: dict, plan: PinholePlan, out_size=(OUT_W, OUT_H)):
    """(map_x, map_y) float32 for cv2.remap: output pixel -> position in the pinhole render."""
    W, H = out_size
    uu, vv = np.meshgrid(np.arange(W, dtype=float), np.arange(H, dtype=float))
    d = cam_rays(cam, np.c_[uu.ravel(), vv.ravel()])
    mx = (plan.f_px * d[:, 0] + plan.cx).reshape(H, W).astype(np.float32)
    my = (plan.f_px * d[:, 1] + plan.cy).reshape(H, W).astype(np.float32)
    return mx, my


def raster_maps(mx, my, plan: PinholePlan, raw_size, border=None):
    """Project a horizontal-fit camera on the *integer* Blender raster.

    Both axes use the sensor scale from the actual width. The optical
    centre remains the centre of the actual raster even if Blender
    truncates the width and height differently. A render border changes
    only the array origin. It never changes the focal length or framing.
    Border uses top-left, right/bottom exclusive pixel coordinates.
    """
    w,h = raw_size
    x,y,x1,y1 = border or (0,0,w,h)
    if not (0 <= x < x1 <= w and 0 <= y < y1 <= h):
        raise ValueError(f"Invalid border {border} for {raw_size}")
    scale = w/plan.width
    u = ((mx.astype(float)-plan.cx)*scale + (w-1)/2 - x).astype(np.float32)
    v = ((my.astype(float)-plan.cy)*scale + (h-1)/2 - y).astype(np.float32)
    if not (0 <= u.min() and u.max() <= x1-x-1 and 0 <= v.min() and v.max() <= y1-y-1):
        raise ValueError("Render border does not cover all output samples")
    return u, v


def render_border(camera: dict, percentage: int, guard: int = 16):
    """Integer, right and bottom exclusive render border for a pinhole job.

    Use exactly the same rays that finish.py samples, even for a taller
    screen layout. Keep extra coverage for interpolation and denoising.
    """
    if not 1 <= percentage <= 100 or guard < 2:
        raise ValueError('Check resolution percentage and guard pixels')
    plan = PinholePlan(**{k: camera['pinhole'][k] for k in ('width','height','f_px','supersample')})
    screen = camera.get('screen',camera)
    size = tuple(screen.get('size',(OUT_W,OUT_H)))
    w,h = plan.width*percentage//100,plan.height*percentage//100
    mx,my = warp_maps(screen['fitted'],plan,out_size=size)
    x,y = raster_maps(mx,my,plan,(w,h))
    rect = [max(0,int(np.floor(x.min()))-guard),max(0,int(np.floor(y.min()))-guard),
            min(w,int(np.ceil(x.max()))+1+guard),min(h,int(np.ceil(y.max()))+1+guard)]
    if 'screen' in camera:
        # The same float32 origin preserves nearest-neighbour ID ties.
        # Removing whole 32-pixel strips also keeps denoising aligned.
        rect = [0,0,w-(w-rect[2])//32*32,h-(h-rect[3])//32*32]
    raster_maps(mx,my,plan,(w,h),rect)
    result=dict(percentage=percentage,raster_px=[w,h],border_px=rect,guard=guard)
    if camera.get("source_ranges"):
        import timed_field
        timed_field.expand(camera,plan,result)
    return result


def polynomial_maps(cam: dict, lens: dict, raster: tuple[int, int], out_size=(OUT_W, OUT_H)):
    """(map_x, map_y) for cv2.remap: output pixel of the fitted camera -> its place in a picture of `raster` size drawn with
    `lens` (cycles_polynomial). Takes the padding off and undoes what Blender's fourth-degree polynomial misses."""
    W, H = out_size
    Wp, Hp = lens["render_size"]
    mm = lens["sensor_width_mm"] / Wp
    u, v = np.meshgrid(np.arange(W, dtype=float), np.arange(H, dtype=float))
    x, y = (u - cam["cx"]) / cam["fx"], (v - cam["cy"]) / cam["fy"]
    thd = np.hypot(x, y)
    grid = np.linspace(0, min(thd.max() * 1.001, kb_distort(kb_valid_theta(cam["k"]), cam["k"]) * .999), 4000)
    theta = np.interp(thd, grid, kb_undistort(grid, cam["k"]))
    r = np.linspace(0, thd.max() * cam["fx"] * mm * 1.15, 6000)
    th = -sum(k * r ** i for i, k in enumerate(lens["fisheye_polynomial"]))
    up = np.maximum.accumulate(th)
    far = np.interp(theta, up, r) / mm / np.maximum(thd, 1e-9)            # pixels of the full-size picture per unit of the distorted ray
    sx, sy = raster[0] / Wp, raster[1] / Hp
    return (((Wp / 2 + x * far) * sx - .5).astype(np.float32), ((Hp / 2 + y * far / lens["pixel_aspect"][1]) * sy - .5).astype(np.float32))


def cycles_polynomial(cam: dict, out_size=(OUT_W, OUT_H), sensor_width: float = 36.0) -> dict:
    """Blender Cycles FISHEYE_LENS_POLYNOMIAL settings approximating the fitted lens.

    Cycles maps a sensor position r (mm from the sensor centre) to an angle theta = -(k0 + k1 r + .. + k4 r^4), and the
    optical axis is always the picture centre. So the render is padded until the fitted principal point is the centre
    (to the nearest half pixel; the remainder is reported) and cropped afterwards. fx != fy is handled with the pixel
    aspect. Returns the settings, the crop and the polynomial's error in output pixels."""
    W, H = out_size
    # principal point in continuous picture coordinates (pixel i covers [i, i+1))
    pcx, pcy = cam["cx"] + 0.5, cam["cy"] + 0.5
    left, top = int(round(max(0.0, (W - pcx) - pcx))), int(round(max(0.0, (H - pcy) - pcy)))
    right, bottom = int(round(max(0.0, pcx - (W - pcx)))), int(round(max(0.0, pcy - (H - pcy))))
    Wp, Hp = W + left + right, H + top + bottom
    resid = (pcx + left - Wp / 2, pcy + top - Hp / 2)
    mm_per_px = sensor_width / Wp
    corners = np.array([[0, 0], [W - 1, 0], [0, H - 1], [W - 1, H - 1]], float)
    thd_max = float(np.hypot((corners[:, 0] - cam["cx"]) / cam["fx"], (corners[:, 1] - cam["cy"]) / cam["fx"]).max())
    thd_max = min(thd_max, kb_distort(kb_valid_theta(cam["k"]), cam["k"]) * 0.98)
    thd = np.linspace(0, thd_max, 400)
    th = kb_undistort(thd, cam["k"])
    r_mm = thd * cam["fx"] * mm_per_px
    A = np.c_[r_mm, r_mm ** 2, r_mm ** 3, r_mm ** 4]
    coef, *_ = np.linalg.lstsq(A, th, rcond=None)
    th_fit = A @ coef
    # error in output pixels: d(r_px)/d(theta) = fx * d(theta_d)/d(theta)
    k = cam["k"]
    deriv = 1 + sum((2 * i + 1) * ki * th ** (2 * i) for i, ki in enumerate(k, start=1))
    err_px = np.abs(th_fit - th) * cam["fx"] * deriv
    return dict(
        panorama_type="FISHEYE_LENS_POLYNOMIAL", sensor_width_mm=sensor_width,
        fisheye_polynomial=[0.0] + [float(-c) for c in coef],          # Cycles negates the sum
        fisheye_fov_rad=float(2 * th.max() * 1.05),
        render_size=[Wp, Hp], crop=[left, top, W, H],
        pixel_aspect=[1.0, float(cam["fx"] / cam["fy"])],
        principal_point_residual_px=[float(resid[0]), float(resid[1])],
        polynomial_max_error_px=float(err_px.max()), polynomial_rms_error_px=float(np.sqrt((err_px ** 2).mean())),
        theta_max_deg=float(np.degrees(th.max())),
    )
