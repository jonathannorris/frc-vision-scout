//! 3. view_launches._follow_arcs: every chain of detections that moves smoothly (a Kalman filter per chain).

pub struct Params {
    big: f64, sbig: f64, seed_big: f64, vmin: f64, vmax: f64, seed_a: f64, seed_av: f64, gravity: f64, s0: f64, sr: f64, sv: f64, drift: f64,
    gate: f64, miss: u32, rlo: f64, rhi: f64, nmin: usize,
}

impl Params {
    /// In the order of native.py's _LINK.
    pub fn new(p: &[f64]) -> Self {
        let &[big, sbig, seed_big, vmin, vmax, seed_a, seed_av, gravity, s0, sr, sv, drift, gate, miss, rlo, rhi, nmin] = p else { panic!("link parameters") };
        Params { big, sbig, seed_big, vmin, vmax, seed_a, seed_av, gravity, s0, sr, sv, drift, gate, miss: miss as u32, rlo, rhi, nmin: nmin as usize }
    }

    /// Variance of a ball's centre: its size r, and how fast it moves.
    fn spread(&self, r: f64, v: [f64; 2]) -> f64 {
        let s = self.s0 + self.sr * r + self.sbig * (r - self.big).max(0.0) + self.sv * (v[0] * v[0] + v[1] * v[1]).sqrt();
        s * s
    }

    fn alike(&self, q: f64) -> bool { q > self.rlo && q < self.rhi }
}

/// s: position, velocity, acceleration; c: their covariance; last: its last two balls; tail: its last node.
#[derive(Clone, Copy)]
struct Chain { s: [[f64; 2]; 3], c: [[f64; 3]; 3], r: f64, err: f64, last: (usize, usize), tail: usize, missed: u32, size: usize, dropped: bool }

/// A ball of a chain and the node before it.
struct Node { ball: usize, prev: usize }

struct Found<'a> { err: &'a mut [f64], start: &'a mut [i64], det: &'a mut [i64], chains: usize, balls: usize }

impl Found<'_> {
    /// None when the space given is full.
    fn add(&mut self, h: &Chain, nodes: &[Node]) -> Option<()> {
        *self.err.get_mut(self.chains)? = h.err;
        *self.start.get_mut(self.chains)? = self.balls as i64;
        let mut k = h.tail;
        for x in self.det.get_mut(self.balls..self.balls + h.size)?.iter_mut().rev() {
            *x = nodes[k].ball as i64;
            k = nodes[k].prev;
        }
        self.chains += 1;
        self.balls += h.size;
        Some(())
    }
}

/// f sorted. Fills err (one a chain), start (one more) and det (their balls); the number of chains, or None when the space
/// given does not hold them.
pub fn follow_arcs(f: &[i64], x: &[[f64; 2]], r: &[f64], p: &Params, err: &mut [f64], start: &mut [i64], det: &mut [i64]) -> Option<usize> {
    let (f0, f1) = (*f.first()?, *f.last()?);
    let st: Vec<usize> = (f0..f1 + 2).scan(0, |i, t| { while *i < f.len() && f[*i] < t { *i += 1; } Some(*i) }).collect();
    let q0 = [1.0 / 6.0 * p.drift, 0.5 * p.drift, p.drift];
    let gate2 = p.gate * p.gate;
    let mut found = Found { err, start, det, chains: 0, balls: 0 };
    let mut ch: Vec<Chain> = Vec::new();
    let mut rank: Vec<((usize, usize), f64, usize)> = Vec::new();
    let mut nodes: Vec<Node> = Vec::with_capacity(4 * f.len());
    for w in st.windows(4) {
        let (fa, fb, fc) = (w[0]..w[1], w[1]..w[2], w[2]..w[3]);
        for h in &mut ch {
            for j in 0..2 {
                h.s[0][j] += h.s[1][j] + 0.5 * h.s[2][j];
                h.s[1][j] += h.s[2][j];
            }
            let c = &mut h.c;
            for j in 0..3 {
                c[0][j] += c[1][j] + 0.5 * c[2][j];
                c[1][j] += c[2][j];
            }
            for i in 0..3 {
                c[i][0] += c[i][1] + 0.5 * c[i][2];
                c[i][1] += c[i][2];
                for j in 0..3 { c[i][j] += q0[i] * q0[j]; }
            }
            let var = c[0][0] + p.spread(h.r, h.s[1]);
            let (mut best, mut pick) = (1e9, None);
            for i in fc.clone() {
                let (dx, dy) = (x[i][0] - h.s[0][0], x[i][1] - h.s[0][1]);
                let e = (dx * dx + dy * dy) / var;
                if e < gate2 && p.alike(r[i] / h.r) {             // the size only adds to it
                    let lg = (r[i] / h.r).clamp(0.2, 5.0).ln();
                    let e = e + 2.0 * lg * lg * 4.0;
                    if e < best { (best, pick) = (e, Some(i)); }
                }
            }
            if let Some(i) = pick.filter(|_| best < gate2) {
                let (c0, e) = (c[0], [x[i][0] - h.s[0][0], x[i][1] - h.s[0][1]]);
                for a in 0..3 {
                    let k = c[a][0] / var;
                    for j in 0..2 { h.s[a][j] += k * e[j]; }
                    for j in 0..3 { c[a][j] -= k * c0[j]; }
                }
                h.r = 0.75 * h.r + 0.25 * r[i];
                h.err += best;
                h.size += 1;
                nodes.push(Node { ball: i, prev: h.tail });
                h.tail = nodes.len() - 1;
                h.last = (h.last.1, i);
                h.missed = 0;
            } else {
                h.missed += 1;
            }
        }
        // chains with the same last two balls: keep the longest
        rank.clear();
        rank.extend(ch.iter().enumerate().map(|(i, h)| (h.last, h.err * 0.05 - h.size as f64, i)));
        rank.sort_unstable_by(|a, b| a.0.cmp(&b.0).then(a.1.total_cmp(&b.1)).then(a.2.cmp(&b.2)));
        for q in rank.windows(2) { if q[0].0 == q[1].0 { ch[q[1].2].dropped = true; } }
        let mut full = false;
        ch.retain(|h| {
            if !h.dropped && h.missed > p.miss && h.size >= p.nmin { full |= found.add(h, &nodes).is_none(); }
            !h.dropped && h.missed <= p.miss
        });
        if full { return None; }
        let old = ch.len();
        for a in fa {
            for b in fb.clone() {
                let v = [x[b][0] - x[a][0], x[b][1] - x[a][1]];
                let n1 = (v[0] * v[0] + v[1] * v[1]).sqrt();
                if !(n1 > p.vmin * 0.5 && n1 < p.vmax && p.alike(r[a] / r[b])) { continue; }
                let rm = 0.5 * (r[a] + r[b]);
                let g = p.gravity * rm;
                let to = [x[b][0] + v[0], x[b][1] + v[1] + g];
                let tol = p.seed_a + p.seed_av * n1 + 0.06 * rm + p.seed_big * (rm - p.big).max(0.0);
                for i in fc.clone() {
                    let (ex, ey) = (x[i][0] - to[0], x[i][1] - to[1]);
                    if !(ex * ex + ey * ey < tol * tol && p.alike(r[i] / rm)) || ch[..old].iter().any(|h| h.last == (b, i)) { continue; }
                    let acc: [f64; 2] = std::array::from_fn(|j| 0.25 * (x[i][j] - 2.0 * x[b][j] + x[a][j]) + if j == 1 { 0.75 * g } else { 0.0 });
                    let vel: [f64; 2] = std::array::from_fn(|j| x[i][j] - x[b][j] + 0.5 * acc[j]);
                    let s = p.spread(rm, vel);
                    let k = nodes.len();
                    nodes.extend([Node { ball: a, prev: usize::MAX }, Node { ball: b, prev: k }, Node { ball: i, prev: k + 1 }]);
                    ch.push(Chain {
                        s: [x[i], vel, acc], c: [[s, s, 0.0], [s, 1.6 * s, 0.0], [0.0, 0.0, 0.5 + 0.05 * g * (0.05 * g)]],
                        r: rm, err: 0.0, last: (b, i), tail: k + 2, missed: 0, size: 3, dropped: false,
                    });
                }
            }
        }
    }
    for h in ch.iter().filter(|h| h.size >= p.nmin) { found.add(h, &nodes)?; }
    *found.start.get_mut(found.chains)? = found.balls as i64;
    Some(found.chains)
}
