//! 1. shots_fastfit._solve_batch: robot-anchored flight fits, four hypothesis rows side by side.
use std::ops::{Add, Div, Mul, Sub};

const L: usize = 4;

#[derive(Clone, Copy)]
struct V([f64; L]);

macro_rules! op {
    ($t:ident, $f:ident, $o:tt) => {
        impl $t for V {
            type Output = V;
            #[inline(always)]
            fn $f(self, b: V) -> V { V(std::array::from_fn(|l| self.0[l] $o b.0[l])) }
        }
    };
}
op!(Add, add, +);
op!(Sub, sub, -);
op!(Mul, mul, *);
op!(Div, div, /);

#[inline(always)]
fn s4(x: f64) -> V { V([x; L]) }

impl V {
    #[inline(always)]
    fn sqrt(self) -> V { V(self.0.map(f64::sqrt)) }
    #[inline(always)]
    fn max(self, b: f64) -> V { V(self.0.map(|x| if x > b { x } else { b })) }
    /// self + a * b in one rounding
    #[inline(always)]
    fn mad(self, a: V, b: V) -> V { V(std::array::from_fn(|l| a.0[l].mul_add(b.0[l], self.0[l]))) }
    /// self - a * b
    #[inline(always)]
    fn msb(self, a: V, b: V) -> V { V(std::array::from_fn(|l| (-a.0[l]).mul_add(b.0[l], self.0[l]))) }
}

const PAIRS: [(usize, usize); 6] = [(0, 0), (0, 1), (0, 2), (1, 1), (1, 2), (2, 2)];

/// Solves m x = b in place for symmetric positive definite m (lower triangle used).
#[inline(always)]
fn chol6(m: &mut [[V; 6]; 6], b: &mut [V; 6]) {
    for j in 0..6 {
        for k in 0..j { m[j][j] = m[j][j].msb(m[j][k], m[j][k]); }
        m[j][j] = m[j][j].sqrt();
        let inv = s4(1.0) / m[j][j];
        for i in j + 1..6 {
            for k in 0..j { m[i][j] = m[i][j].msb(m[i][k], m[j][k]); }
            m[i][j] = m[i][j] * inv;
        }
    }
    for i in 0..6 {
        for k in 0..i { b[i] = b[i].msb(m[i][k], b[k]); }
        b[i] = b[i] / m[i][i];
    }
    for i in (0..6).rev() {
        for k in i + 1..6 { b[i] = b[i].msb(m[k][i], b[k]); }
        b[i] = b[i] / m[i][i];
    }
}

pub struct Input<'a> {
    pub d: &'a [f64], pub fr: &'a [f64], pub c: &'a [f64], pub f: f64, pub fps: f64, pub g: f64, pub sig_px: f64, pub sig_hub: f64,
    pub fl: &'a [f64], pub xy: &'a [f64], pub pri: &'a [f64], pub hub: &'a [f64], pub th_h: &'a [f64],
}

struct Point { d: [f64; 3], s: f64, dc: f64, frame: f64, sd: [f64; 6] }

#[derive(Clone, Copy)]
struct Lane { tau: V, hz: V, w: V }

struct Sums { sw: [V; 3], p: [[V; 6]; 3], hs: [V; 2], q: [[V; 3]; 2] }

/// The weighted sums over a tracklet's points that make the normal equations; three passes keep their sums in registers.
#[inline(never)]
fn gather(pts: &[Point], lanes: &[Lane], x: V, y: V) -> Sums {
    let z = s4(0.0);
    let (mut sw, mut p, mut hs, mut q) = ([z; 3], [[z; 6]; 3], [z; 2], [[z; 3]; 2]);
    for (a, b) in pts.iter().zip(lanes) {
        let w = b.w * b.w;
        let wt = w * b.tau;
        let e = s4(a.s) * s4(a.dc).msb(x, s4(a.d[0])).msb(y, s4(a.d[1])).msb(b.hz, s4(a.d[2]));
        sw[0] = sw[0] + w;
        sw[1] = sw[1] + wt;
        hs[0] = hs[0].mad(w, b.hz);
        hs[1] = hs[1].mad(wt, b.hz);
        let (we, wte) = (w * e, wt * e);
        for k in 0..3 {
            q[0][k] = q[0][k].mad(we, s4(a.d[k]));
            q[1][k] = q[1][k].mad(wte, s4(a.d[k]));
        }
    }
    for (a, b) in pts.iter().zip(lanes) {
        let w = b.w * b.w;
        let wt = w * b.tau;
        for k in 0..6 {
            p[0][k] = p[0][k].mad(w, s4(a.sd[k]));
            p[1][k] = p[1][k].mad(wt, s4(a.sd[k]));
        }
    }
    for (a, b) in pts.iter().zip(lanes) {
        let wtt = b.w * b.w * b.tau * b.tau;
        sw[2] = sw[2] + wtt;
        for k in 0..6 { p[2][k] = p[2][k].mad(wtt, s4(a.sd[k])); }
    }
    Sums { sw, p, hs, q }
}

pub fn solve_batch(tn: usize, n: usize, rn: usize, a: &Input, out_th: &mut [f64], res: &mut [f64], rms: &mut [f64]) {
    let has_hub = !a.hub.is_empty();
    let zero = s4(0.0);
    let (half_g, fps, f, px, sig_hub) = (s4(0.5 * a.g), s4(a.fps), s4(a.f), s4(a.sig_px), s4(a.sig_hub));
    let c = [a.c[0], a.c[1], a.c[2]];
    let mut pts: Vec<Point> = Vec::with_capacity(n);
    let mut lanes = vec![Lane { tau: zero, hz: zero, w: zero }; n];
    for t in 0..tn {
        pts.clear();
        for (q, &frame) in a.d[3 * n * t..3 * n * (t + 1)].as_chunks::<3>().0.iter().zip(&a.fr[n * t..n * (t + 1)]) {
            let s = 2.0 - (q[0] * q[0] + q[1] * q[1] + q[2] * q[2]);
            pts.push(Point { d: *q, s, dc: q[0] * c[0] + q[1] * c[1] + q[2] * c[2], frame, sd: PAIRS.map(|(i, j)| s * q[i] * q[j]) });
        }
        for r0 in (0..rn).step_by(L) {
            let row: [usize; L] = std::array::from_fn(|l| t * rn + (r0 + l).min(rn - 1));
            let get = |x: &[f64], w: usize, o: usize| V(row.map(|r| x[w * r + o]));
            let (x, y, fl) = (get(a.xy, 2, 0), get(a.xy, 2, 1), get(a.fl, 1, 0));
            let (sx, z0, sz) = (s4(1.0) / get(a.pri, 3, 0), get(a.pri, 3, 1), s4(1.0) / get(a.pri, 3, 2));
            let mut mp = [[zero; 6]; 6];
            let mut bp = [zero; 6];
            let (mut th4, mut h) = (zero, [zero; 3]);
            mp[0][0] = sx * sx;
            mp[1][1] = sx * sx;
            mp[2][2] = sz * sz;
            bp[2] = z0 * sz * sz;
            if has_hub {
                th4 = get(a.th_h, 1, 0);
                h = [get(a.hub, 3, 0) - x, get(a.hub, 3, 1) - y, get(a.hub, 3, 2) - half_g * th4 * th4];
                let k = s4(1.0 / (a.sig_hub * a.sig_hub));
                for j in 0..3 {
                    mp[j][j] = mp[j][j] + k;
                    mp[3 + j][j] = k * th4;
                    mp[3 + j][3 + j] = k * th4 * th4;
                    bp[j] = bp[j] + k * h[j];
                    bp[3 + j] = k * th4 * h[j];
                }
            }
            for j in 0..6 { mp[j][j] = mp[j][j] + s4(1e-9); }
            let cmr = [s4(c[0]) - x, s4(c[1]) - y, s4(c[2])];
            let w = f / (cmr[0] * cmr[0] + cmr[1] * cmr[1] + s4((1.5 - c[2]) * (1.5 - c[2]))).sqrt() / px;
            for (p, o) in pts.iter().zip(&mut lanes) {
                let tau = (s4(p.frame) - fl) / fps;
                *o = Lane { tau, hz: half_g * tau * tau, w };
            }
            let (mut th, mut chi) = ([zero; 6], zero);
            for it in 0..2 {
                let Sums { sw, p, hs, q } = gather(&pts, &lanes, x, y);
                let mut m = mp;
                th = bp;
                for (k, &(i, j)) in PAIRS.iter().enumerate() {
                    m[j][i] = m[j][i] - p[0][k];
                    m[3 + j][3 + i] = m[3 + j][3 + i] - p[2][k];
                    m[3 + i][j] = m[3 + i][j] - p[1][k];
                    if i != j { m[3 + j][i] = m[3 + j][i] - p[1][k]; }
                }
                for i in 0..3 {
                    m[i][i] = m[i][i] + sw[0];
                    m[3 + i][i] = m[3 + i][i] + sw[1];
                    m[3 + i][3 + i] = m[3 + i][3 + i] + sw[2];
                    th[i] = th[i] + sw[0] * cmr[i] - q[0][i];
                    th[3 + i] = th[3 + i] + sw[1] * cmr[i] - q[1][i];
                }
                th[2] = th[2] - hs[0];
                th[5] = th[5] - hs[1];
                chol6(&mut m, &mut th);
                let v = [th[0] - cmr[0], th[1] - cmr[1], th[2] - cmr[2]];
                chi = zero;
                for (p, o) in pts.iter().zip(&mut lanes) {
                    let e = [v[0].mad(th[3], o.tau), v[1].mad(th[4], o.tau), v[2].mad(th[5], o.tau) + o.hz];
                    let v2 = (e[0] * e[0]).mad(e[1], e[1]).mad(e[2], e[2]);
                    let dv = (e[0] * s4(p.d[0])).mad(e[1], s4(p.d[1])).mad(e[2], s4(p.d[2]));
                    chi = chi.mad(o.w * o.w, v2.msb(s4(p.s) * dv, dv));
                    if it == 0 { o.w = f / v2.sqrt().max(1.0) / px; }
                }
            }
            let rr = (chi * s4(a.sig_px * a.sig_px / n as f64)).sqrt();
            for e in [th[0] * sx, th[1] * sx, (th[2] - z0) * sz] { chi = chi + e * e; }
            if has_hub {
                for j in 0..3 {
                    let e = (th[j] + th[3 + j] * th4 - h[j]) / sig_hub;
                    chi = chi + e * e;
                }
            }
            for l in 0..L.min(rn - r0) {
                for j in 0..6 { out_th[6 * row[l] + j] = th[j].0[l]; }
                res[row[l]] = chi.0[l];
                rms[row[l]] = rr.0[l];
            }
        }
    }
}
