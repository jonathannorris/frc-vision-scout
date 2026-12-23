//! 2. view_launches.fit: the best flight per source through one arc.

type P3 = [f64; 3];
type Row6 = [[f64; 2]; 6];

/// view_launches' constants, in the order of native.py's _constants.
mod c {
    pub const G: usize = 0;
    pub const BALL: usize = 1;
    pub const FPS: usize = 2;
    pub const HUBS: usize = 3;
    pub const HUBZ: usize = 7;
    pub const OWN: usize = 8;
    pub const T_HUB: usize = 10;
    pub const RISE: usize = 11;
    pub const RISE_SD: usize = 12;
    pub const PASS_TO: usize = 13;
    pub const PASS_S: usize = 14;
    pub const PASS_MAX: usize = 15;
    pub const PASS_SD: usize = 16;
    pub const NEAR: usize = 19;
    pub const NOT_THEIRS: usize = 20;
    pub const REACH: usize = 21;
    pub const SPEEDS: usize = 22;
    pub const SIZE_SD: usize = 24;
    pub const SIZE_MAX: usize = 25;
    pub const LENGTH: usize = 26;
    pub const ROBOT: usize = 27;
}

/// Entry of a packed symmetric 3x3 block (xx xy xz yy yz zz).
const A3: [[usize; 3]; 3] = [[0, 1, 2], [1, 3, 4], [2, 4, 5]];

enum Lens { View { k1: f64, k2: f64 }, Field { t: P3, k: P3 } }

pub struct Camera { f: f64, c: P3, r: [P3; 3], lens: Lens, ball: f64 }

impl Camera {
    pub fn new(a: &[f64], cons: &[f64]) -> Self {
        let p = |i: usize| [a[i], a[i + 1], a[i + 2]];
        let lens = if a[0] == 0.0 { Lens::View { k1: a[14], k2: a[15] } } else { Lens::Field { t: p(14), k: p(17) } };
        Camera { f: a[1], c: p(2), r: [p(5), p(8), p(11)], lens, ball: cons[c::BALL] }
    }

    /// Radius in px of a ball at x; None where the camera does not see it.
    fn radius(&self, x: P3) -> Option<f64> {
        let q = if let Lens::View { .. } = self.lens { [x[0] - self.c[0], x[1] - self.c[1], x[2] - self.c[2]] } else { x };
        let mut p = self.r.map(|r| r[0] * q[0] + r[1] * q[1] + r[2] * q[2]);
        if let Lens::Field { t, .. } = self.lens { for a in 0..3 { p[a] += t[a]; } }
        if p[2] < 0.3 { return None; }
        let size = self.ball * self.f / (p[0] * p[0] + p[1] * p[1] + p[2] * p[2]).sqrt().max(0.3);
        match self.lens {
            Lens::View { k1, k2 } => {
                let (a, b) = (p[0] / p[2], p[1] / p[2]);
                let r2 = a * a + b * b;
                let w = 1.0 + r2;
                (r2 <= 1.1).then(|| size * ((1.0 + 3.0 * k1 * r2 + 5.0 * k2 * r2 * r2) * w).min((1.0 + k1 * r2 + k2 * r2 * r2) * w.sqrt()))
            }
            Lens::Field { k, .. } => {
                let th = (p[0] * p[0] + p[1] * p[1]).sqrt().atan2(p[2]);
                let u = th * th;
                let td = th * (1.0 + u * (k[0] + u * (k[1] + u * k[2])));
                let along = 1.0 + u * (3.0 * k[0] + u * (5.0 * k[1] + u * 7.0 * k[2]));
                (th <= 1.2).then(|| size * along.min(td / th.sin().max(1e-9)))
            }
        }
    }
}

pub struct Sources<'a> {
    pub c: &'a [f64], pub xy: &'a [[f64; 12]], pub f0: f64, pub loose: &'a [[f64; 6]], pub fixed: &'a [P3], pub sd: &'a [P3],
    pub homeward: bool, pub like: &'a [f64],
}

impl Sources<'_> {
    fn row(&self, f: f64) -> usize { ((f.round_ties_even() - self.f0).max(0.0) as usize).min(self.xy.len() - 1) }

    fn robots(&self, f: f64) -> &Row6 { self.xy[self.row(f)].as_chunks::<2>().0.try_into().unwrap() }

    /// Is x on the own side of robot z's alliance?
    fn own(&self, z: usize, x: f64) -> bool { if z < 3 { x >= self.c[c::OWN] } else { x <= self.c[c::OWN + 1] } }

    fn hub(&self, blue: usize) -> [f64; 2] { [self.c[c::HUBS + 2 * blue], self.c[c::HUBS + 2 * blue + 1]] }

    /// (launch point, its spread, chi2 a wider one costs) of source z at frame f
    fn start(&self, z: usize, f: f64) -> (P3, P3, f64) {
        let (mut sd, mut cost) = (self.sd[z], 0.0);
        let p = if z < 6 {
            let [x, y] = self.robots(f)[z];
            sd[0] = self.loose[self.row(f)][z];
            sd[1] = sd[0];
            cost = 4.0 * (sd[0] / self.c[c::ROBOT]).ln();
            [x, y, self.c[c::ROBOT + 1]]
        } else {
            self.fixed[z - 6]
        };
        (p.map(|x| if x.is_finite() { x } else { 1e3 }), sd, cost)
    }

    /// Velocity prior (mean, spread) of source z at p: as in an earlier launch (like), or toward the hub.
    fn velocity(&self, z: usize, p: P3) -> (P3, P3) {
        let (c, none) = (self.c, ([0.0; 3], [30.0; 3]));
        if let &[k, v0, v1, v2, s0, s1, s2] = self.like {
            return if z as f64 == k { ([v0, v1, v2], [s0, s1, s2]) } else { none };
        }
        if z >= 6 { return none; }
        let red = z < 3;
        if self.own(z, p[0]) {
            let h = self.hub(usize::from(!red));
            let (dx, dy) = (h[0] - p[0], h[1] - p[1]);
            let s = 0.45 + 0.22 * (dx * dx + dy * dy).sqrt();
            ([dx / c[c::T_HUB], dy / c[c::T_HUB], c[c::RISE]], [s, s, c[c::RISE_SD]])
        } else if self.homeward && p[0] < 100.0 {
            let far = if red { c[c::LENGTH] - p[0] } else { p[0] };
            let v = ((far - c[c::PASS_TO]) / c[c::PASS_S]).clamp(0.0, c[c::PASS_MAX]);
            ([if red { v } else { -v }, 0.0, c[c::RISE]], [c[c::PASS_SD], c[c::PASS_SD + 1], c[c::PASS_SD + 2]])
        } else {
            none
        }
    }
}

#[derive(Default)]
struct Sums { s: [[f64; 6]; 3], b: [f64; 6], c: f64 }

struct Obs { t: f64, noise: f64, rqr: f64, depth: f64, qr: P3, q: [f64; 6] }

fn sums(obs: &[Obs], f: f64) -> Sums {
    let mut o = Sums::default();
    for e in obs {
        let r = f / e.depth / e.noise;
        let w = r * r;
        let (w1, w2) = (w * e.t, w * e.t * e.t);
        for p in 0..6 {
            o.s[0][p] += w * e.q[p];
            o.s[1][p] += w1 * e.q[p];
            o.s[2][p] += w2 * e.q[p];
        }
        for a in 0..3 {
            o.b[a] += w * e.qr[a];
            o.b[3 + a] += w1 * e.qr[a];
        }
        o.c += w * e.rqr;
    }
    o
}

/// One hypothesis: source z launched `back` frames before the arc's start; th = position and velocity at the arc's start.
#[derive(Clone, Copy)]
struct Try { z: usize, back: f64, chi: f64, th: [f64; 6] }

impl Try {
    fn new(z: usize, back: f64) -> Self { Try { z, back, chi: 0.0, th: [0.0; 6] } }

    fn solve(&mut self, s: &Sums, src: &Sources, start: f64) {
        let (g, lead) = (src.c[c::G], -self.back / src.c[c::FPS]);
        let (p, sd, cost) = src.start(self.z, start - self.back);
        let (m, v) = src.velocity(self.z, p);
        let mut n = [[0.0; 6]; 6];
        for a in 0..3 {
            for b in 0..3 {
                n[a][b] = s.s[0][A3[a][b]];
                n[3 + a][b] = s.s[1][A3[a][b]];
                n[3 + a][3 + b] = s.s[2][A3[a][b]];
            }
        }
        let (mut r, mut chi) = ([0.0; 6], s.c + cost);
        let fall = [(0.0, 0.0), (0.0, 0.0), (0.5 * g * lead * lead, g * lead)];
        for a in 0..3 {
            let (w, wv) = (1.0 / (sd[a] * sd[a]), 1.0 / (v[a] * v[a]));
            let (y, yv) = (p[a] - fall[a].0, m[a] - fall[a].1);
            n[a][a] += w + 1e-6;
            n[3 + a][a] += lead * w;
            n[3 + a][3 + a] += lead * lead * w + wv + 1e-6;
            r[a] = s.b[a] + w * y;
            r[3 + a] = s.b[3 + a] + lead * w * y + wv * yv;
            chi += w * y * y + wv * yv * yv;
        }
        let mut th = r;
        for j in 0..6 {
            for k in 0..j { n[j][j] -= n[j][k] * n[j][k]; }
            n[j][j] = n[j][j].sqrt();
            let inv = 1.0 / n[j][j];
            for i in j + 1..6 {
                for k in 0..j { n[i][j] -= n[i][k] * n[j][k]; }
                n[i][j] *= inv;
            }
        }
        for i in 0..6 {
            for k in 0..i { th[i] -= n[i][k] * th[k]; }
            th[i] /= n[i][i];
        }
        for i in (0..6).rev() {
            for k in i + 1..6 { th[i] -= n[k][i] * th[k]; }
            th[i] /= n[i][i];
        }
        for j in 0..6 { chi -= r[j] * th[j]; }
        (self.chi, self.th) = (chi, th);
    }

    /// chi2 with what no launch does added: too slow, too fast, falling at the start.
    fn weighed(&self, k: &[f64]) -> f64 {
        let vz = self.th[5] - k[c::G] * self.back / k[c::FPS];
        let speed = (self.th[3] * self.th[3] + self.th[4] * self.th[4] + vz * vz).sqrt();
        let wrong = if self.z < 8 { vz < 1.2 } else { vz > 2.5 };
        if speed < k[c::SPEEDS] || speed > k[c::SPEEDS + 1] || wrong { self.chi + 1e4 } else { self.chi }
    }
}

fn into_hub(k: &[f64], a: P3, v: P3, hub: [f64; 2]) -> bool {
    let root = v[2] * v[2] + 2.0 * k[c::G] * (k[c::HUBZ] - a[2]);
    if root < 0.0 { return false; }
    let t = (v[2] + root.sqrt()) / -k[c::G];
    (a[0] + v[0] * t - hub[0]).hypot(a[1] + v[1] * t - hub[1]) < k[c::NEAR]
}

fn median(x: &mut [f64]) -> f64 {
    x.sort_unstable_by(f64::total_cmp);
    let n = x.len();
    if n % 2 == 1 { x[n / 2] } else { (x[n / 2 - 1] + x[n / 2]) / 2.0 }
}

fn size_cost(k: &[f64], cam: &Camera, arc: &[[f64; 4]], a: P3, v: P3, f0: f64, buf: &mut Vec<f64>) -> f64 {
    buf.clear();
    for o in arc {
        let s = (o[0] - f0) / k[c::FPS];
        let q = cam.radius([a[0] + s * v[0], a[1] + s * v[1], a[2] + s * v[2] + 0.5 * k[c::G] * s * s]);
        if let Some(q) = q.filter(|&q| q > 1.5) { buf.push(o[3] / (q * (0.93 - 0.009 * (q - 8.0)).clamp(0.72, 0.95))); }
    }
    if buf.len() < 3 { return 0.0; }
    let z = median(buf).ln() / k[c::SIZE_SD];
    (z * z * (buf.len() as f64 / 8.0).min(1.0)).min(k[c::SIZE_MAX])
}

pub struct Output<'a> { pub chi: &'a mut [f64], pub f0: &'a mut [f64], pub rms: &'a mut [f64], pub a: &'a mut [f64], pub v: &'a mut [f64] }

/// ends: 1 = red, 2 = blue, 3 = both. leads empty: search `every`. only None: every source near.
#[allow(clippy::too_many_arguments)]
pub fn fit_arc(arc: &[[f64; 4]], planes: &[[f64; 9]], cam: &Camera, ends: i32, src: &Sources, every: &[f64], leads: &[f64], only: Option<usize>, o: Output) {
    let k = src.c;
    let (g, start) = (k[c::G], arc[0][0]);
    let mut obs: Vec<Obs> = arc.iter().zip(planes).map(|(a, q)| {
        let t = (a[0] - start) / k[c::FPS];
        let h = [cam.c[0], cam.c[1], cam.c[2] - 0.5 * g * t * t];
        let qr: P3 = std::array::from_fn(|i| q[3 * i] * h[0] + q[3 * i + 1] * h[1] + q[3 * i + 2] * h[2]);
        Obs { t, noise: 1.2 + 0.06 * a[3] + 0.12 * (a[3] - 13.0).max(0.0), rqr: h[0] * qr[0] + h[1] * qr[1] + h[2] * qr[2], depth: 0.0, qr,
              q: [q[0], q[1], q[2], q[4], q[5], q[8]] }
    }).collect();
    let mut buf: Vec<f64> = arc.iter().map(|a| a[3]).collect();
    let mut cand: Vec<usize> = Vec::with_capacity(10);
    match only {
        Some(z) => cand.push(z),
        None if ends == 3 => cand.extend(0..10),
        None => {
            let end = usize::from(ends == 2);
            cand.extend((0..6).filter(|&z| {
                let x = src.robots(start)[z][0];
                (if end == 1 { x } else { k[c::LENGTH] - x }) < k[c::REACH]
            }));
            if cand.is_empty() { cand.extend(3 * end..3 * end + 3); }
            cand.extend([6 + end, 8 + end]);
        }
    }
    let grid: Vec<f64> = if leads.is_empty() { every.iter().step_by(3).copied().collect() } else { leads.to_vec() };
    let mut tries: Vec<Try> = cand.iter().flat_map(|&z| grid.iter().map(move |&b| Try::new(z, b))).collect();
    let d0 = (cam.f * k[c::BALL] / median(&mut buf)).clamp(1.0, 16.0);
    obs.iter_mut().for_each(|e| e.depth = d0);
    let s = sums(&obs, cam.f);
    let mut b = 0;
    for h in 0..tries.len() {
        tries[h].solve(&s, src, start);
        if tries[h].chi < tries[b].chi { b = h; }
    }
    let q = tries[b].th;
    for e in &mut obs {
        let t = e.t;
        let (x, y, z) = (q[0] + t * q[3] - cam.c[0], q[1] + t * q[4] - cam.c[1], q[2] + t * q[5] + 0.5 * g * t * t - cam.c[2]);
        e.depth = (x * x + y * y + z * z).sqrt().max(0.8);
    }
    let s = sums(&obs, cam.f);
    if only.is_none() && leads.is_empty() {                    // near each source's best launch frame, every frame
        let low: Vec<(f64, usize)> = tries.chunks(grid.len()).map(|c| {
            c.iter().enumerate().fold((f64::INFINITY, 0), |a, (i, h)| { let x = h.weighed(k); if x < a.0 { (x, i) } else { a } })
        }).collect();
        let best = low.iter().fold(f64::INFINITY, |a, x| a.min(x.0));
        tries.clear();
        for (&z, &(x, i)) in cand.iter().zip(&low) {
            if x < best + 90.0 { tries.extend((-2..3).map(|d| Try::new(z, (grid[i] + f64::from(d)).clamp(every[0], every[every.len() - 1])))); }
        }
    }
    let (mut at, mut best) = ([None::<Try>; 10], f64::INFINITY);
    for h in &mut tries {
        h.solve(&s, src, start);
        h.chi = h.weighed(k);
        best = best.min(h.chi);
        if at[h.z].is_none_or(|x| h.chi < x.chi) { at[h.z] = Some(*h); }
    }
    o.chi.fill(1e6);
    o.f0.fill(start);
    o.rms.fill(99.0);
    o.a.fill(0.0);
    o.v.fill(0.0);
    for h in at.into_iter().flatten() {
        let (z, q, l0, f0) = (h.z, h.th, -h.back / k[c::FPS], start - h.back);
        let a = [q[0] + q[3] * l0, q[1] + q[4] * l0, q[2] + q[5] * l0 + 0.5 * g * l0 * l0];
        let v = [q[3], q[4], q[5] + g * l0];
        let mut e = s.c;
        for i in 0..6 {
            let nq: f64 = (0..6).map(|j| s.s[i / 3 + j / 3][A3[i % 3][j % 3]] * q[j]).sum();
            e += q[i] * (nq - 2.0 * s.b[i]);
        }
        let mut chi = h.chi;
        if only.is_none() {
            if z < 6 {
                let al = z / 3;
                let theirs = ends >> (1 - al) & 1 == 1;       // does this camera look at the other alliance's hub?
                let wrong = (theirs && into_hub(k, a, v, src.hub(1 - al)))
                    || (ends == 3 && into_hub(k, a, v, src.hub(al)) && !src.own(z, src.robots(f0)[z][0]));
                if wrong { chi += k[c::NOT_THEIRS]; }
            }
            if h.chi < best + 35.0 { chi += size_cost(k, cam, arc, a, v, f0, &mut buf); }
        }
        o.chi[z] = chi;
        o.f0[z] = f0;
        o.rms[z] = (e.max(0.0) / arc.len() as f64).sqrt();
        o.a[3 * z..3 * z + 3].copy_from_slice(&a);
        o.v[3 * z..3 * z + 3].copy_from_slice(&v);
    }
}
