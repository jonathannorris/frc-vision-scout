/* Rigid hollow tubes (coral) falling on the reef: gravity, contact with friction, tube against tube. coral25.py builds and calls it.
   Place and turn are in the reef's own frame: its middle at the origin, z up, metres and seconds, every mass 1.
   Pipes, and the edges a tube can lie across, are chains of small balls against the exact shape of a tube; the trough, its lip and the deck are one outline (out, height) turned round a hexagon;
   the carpet is z = 0. Contacts are stiff damped springs with Coulomb friction that can stick. The pipes' friction is set from the 2025 Ontario
   provincials' video: every coral there has slid all the way down its branch, and with more than about .15 some of ours jam on the end. */
#include <math.h>
#include <string.h>
#include <stdlib.h>

#define RINGS 7
#define ROUND 24
#define NP (RINGS * ROUND * 2)
#define NEAR 900
#define HOLD_K 4900.                                      /* a robot's hold: about 11 swings a second, no overshoot, at most 8 times the coral's weight */
#define HOLD_C 140.
#define HOLD_MAX 80.
#define PUSH_MAX 1200.                                     /* what one contact can push at most, so that a deep overlap does not blow a heap apart */
#define FASTEST 9.

typedef struct { double p[3], q[4], v[3], w[3]; double still; int awake; } Body;

static double L2, R, H;                                   /* half length, outer radius, bore radius */
static double KN = 2.5e5, CN = 260., MU_PIPE = .12, MU_TROUGH = .30, MU_TUBE = .35, G = 9.81;
static double pts[NP][3];
static int npipe;
static const double *pipe_;                               /* x, y, z, r of every ball on the pipes */
static int nout;
static const double *outline;                             /* the solid's outline, anticlockwise: (out, z) */

void setup(double length, double radius, double bore, int np, const double *balls, int no, const double *line) {
    L2 = length / 2; R = radius; H = bore; npipe = np; pipe_ = balls; nout = no; outline = line;
    int k = 0;
    for (int i = 0; i < RINGS; i++) {
        double x = -L2 + 2 * L2 * i / (RINGS - 1);
        for (int j = 0; j < ROUND; j++) {
            double a = 2 * M_PI * j / ROUND;
            for (int s = 0; s < 2; s++) { double r = s ? H : R; pts[k][0] = x; pts[k][1] = r * cos(a); pts[k][2] = r * sin(a); k++; }
        }
    }
}

static void mat(const double q[4], double M[9]) {
    double w = q[0], x = q[1], y = q[2], z = q[3];
    M[0] = 1 - 2 * (y * y + z * z); M[1] = 2 * (x * y - w * z); M[2] = 2 * (x * z + w * y);
    M[3] = 2 * (x * y + w * z); M[4] = 1 - 2 * (x * x + z * z); M[5] = 2 * (y * z - w * x);
    M[6] = 2 * (x * z - w * y); M[7] = 2 * (y * z + w * x); M[8] = 1 - 2 * (x * x + y * y);
}

/* signed distance from a tube (its own frame) and the way out of it */
static double tube(const double u[3], double n[3]) {
    double rho = sqrt(u[1] * u[1] + u[2] * u[2]), cy = rho > 1e-9 ? u[1] / rho : 1, cz = rho > 1e-9 ? u[2] / rho : 0;
    double mid = (R + H) / 2, half = (R - H) / 2, dx = fabs(u[0]) - L2, dr = fabs(rho - mid) - half, sx = u[0] < 0 ? -1 : 1, sr = rho < mid ? -1 : 1, d, a, b;
    if (dx > 0 && dr > 0) { d = sqrt(dx * dx + dr * dr); a = dx / d; b = dr / d; }
    else if (dx > dr) { d = dx; a = 1; b = 0; }
    else { d = dr; a = 0; b = 1; }
    n[0] = a * sx; n[1] = b * sr * cy; n[2] = b * sr * cz;
    return d;
}

/* signed distance from the trough and deck, and the way out */
static double trough(const double p[3], double n[3]) {
    double best = -1e9, c = 1, s = 0;
    for (int k = 0; k < 6; k++) {
        double a = k * M_PI / 3, ca = cos(a), sa = sin(a), o = ca * p[0] + sa * p[1];
        if (o > best) { best = o; c = ca; s = sa; }
    }
    double x = best, z = p[2], dmin = 1e9, nx = 0, nz = 1; int in = 0;
    for (int i = 0, j = nout - 1; i < nout; j = i++) {
        double ax = outline[2 * j], az = outline[2 * j + 1], bx = outline[2 * i], bz = outline[2 * i + 1];
        if ((az > z) != (bz > z) && x < (bx - ax) * (z - az) / (bz - az) + ax) in = !in;
        double ex = bx - ax, ez = bz - az, t = ((x - ax) * ex + (z - az) * ez) / (ex * ex + ez * ez);
        t = t < 0 ? 0 : t > 1 ? 1 : t;
        double qx = x - ax - t * ex, qz = z - az - t * ez, d = sqrt(qx * qx + qz * qz);
        if (d < dmin) { dmin = d; if (d > 1e-9) { nx = qx / d; nz = qz / d; } }
    }
    if (in) { nx = -nx; nz = -nz; dmin = -dmin; }
    n[0] = nx * c; n[1] = nx * s; n[2] = nz;
    return dmin;
}

static double I1, I2;                                     /* about the axis, across it */

static void push(double F[3], double T[3], const double r[3], const double f[3]) {
    F[0] += f[0]; F[1] += f[1]; F[2] += f[2];
    T[0] += r[1] * f[2] - r[2] * f[1]; T[1] += r[2] * f[0] - r[0] * f[2]; T[2] += r[0] * f[1] - r[1] * f[0];
}

/* force of one contact on a body. n: away from what it touches; v: slip speed; xi: the friction spring's stretch (may be 0) */
static double contact(double deep, const double n[3], const double v[3], double mu, double *xi, double dt, double f[3]) {
    double vn = v[0] * n[0] + v[1] * n[1] + v[2] * n[2], fn = KN * deep - CN * vn;
    if (fn <= 0) { f[0] = f[1] = f[2] = 0; return 0; }
    if (fn > PUSH_MAX) fn = PUSH_MAX;
    double t[3];
    for (int k = 0; k < 3; k++) t[k] = v[k] - vn * n[k];
    double ft[3], m = 0;
    if (xi) {
        double xn = xi[0] * n[0] + xi[1] * n[1] + xi[2] * n[2];
        for (int k = 0; k < 3; k++) { xi[k] += t[k] * dt - xn * n[k]; ft[k] = -.6 * KN * xi[k] - .5 * CN * t[k]; m += ft[k] * ft[k]; }
        m = sqrt(m);
        if (m > mu * fn) for (int k = 0; k < 3; k++) { ft[k] *= mu * fn / m; xi[k] = -(ft[k] + .5 * CN * t[k]) / (.6 * KN); }
    } else {
        m = sqrt(t[0] * t[0] + t[1] * t[1] + t[2] * t[2]);
        double s = fmin(mu * fn / (m + 1e-6), 600.);                                       /* nearly still: held, but not so hard that it shakes */
        for (int k = 0; k < 3; k++) ft[k] = -s * t[k];
    }
    for (int k = 0; k < 3; k++) f[k] = fn * n[k] + ft[k];
    return fn;
}

/* state: 13 numbers a body (place, turn wxyz, speed, spin), awake: 1 moves, 0 asleep until it is pushed.
   hand: places and turns (7 numbers, one row every `every` steps, nh rows) along which a robot leads the last body with a limited force, until the rows end.
   Writes the place and turn of all bodies every `every` steps; returns the steps made (it stops when all are asleep). deepest: largest overlap seen at the end. */
int run(int n, double *state, int *awake, double dt, int steps, int every, double *out, double *deepest, int nh, const double *hand) {
    I1 = (R * R + H * H) / 2; I2 = (3 * (R * R + H * H) + 4 * L2 * L2) / 12;
    double *still = calloc(n, sizeof(double)), *age = calloc(n, sizeof(double)), *xa = calloc((size_t)n * npipe * 3, sizeof(double)), *xb = calloc((size_t)n * NP * 6, sizeof(double));
    int *near = malloc(sizeof(int) * n * NEAR), *nn = calloc(n, sizeof(int)), rows = 0, i, st;
    double *F = calloc(n * 3, sizeof(double)), *T = calloc(n * 3, sizeof(double)), *M = calloc(n * 9, sizeof(double));
    for (st = 0; st < steps; st++) {
        int any = 0;
        *deepest = 0;
        for (i = 0; i < n; i++) { mat(state + 13 * i + 3, M + 9 * i); F[3 * i] = F[3 * i + 1] = 0; F[3 * i + 2] = -G; T[3 * i] = T[3 * i + 1] = T[3 * i + 2] = 0; any |= awake[i]; }
        if (st % every == 0) { for (i = 0; i < n; i++) memcpy(out + (rows * n + i) * 7, state + 13 * i, 7 * sizeof(double)); rows++; }
        if (!any) break;
        for (i = 0; i < n; i++) {
            if (!awake[i]) continue;
            double *s = state + 13 * i, *m = M + 9 * i, f[3], nw[3];
            if (st % 24 == 0) {
                nn[i] = 0;
                for (int k = 0; k < npipe && nn[i] < NEAR; k++) {
                    double dx = pipe_[4 * k] - s[0], dy = pipe_[4 * k + 1] - s[1], dz = pipe_[4 * k + 2] - s[2];
                    if (dx * dx + dy * dy + dz * dz < .23 * .23) near[i * NEAR + nn[i]++] = k;
                    else xa[(i * npipe + k) * 3] = xa[(i * npipe + k) * 3 + 1] = xa[(i * npipe + k) * 3 + 2] = 0;
                }
            }
            for (int c = 0; c < nn[i]; c++) {                                              /* the pipes */
                int k = near[i * NEAR + c]; const double *b = pipe_ + 4 * k; double d[3] = {b[0] - s[0], b[1] - s[1], b[2] - s[2]}, u[3], nl[3], *xi = xa + (i * npipe + k) * 3;
                for (int a = 0; a < 3; a++) u[a] = m[a] * d[0] + m[3 + a] * d[1] + m[6 + a] * d[2];
                double g = tube(u, nl) - b[3];
                if (g >= 0) { xi[0] = xi[1] = xi[2] = 0; continue; }
                if (-g > *deepest) *deepest = -g;
                for (int a = 0; a < 3; a++) nw[a] = -(m[3 * a] * nl[0] + m[3 * a + 1] * nl[1] + m[3 * a + 2] * nl[2]);
                double r[3] = {d[0] + nw[0] * b[3], d[1] + nw[1] * b[3], d[2] + nw[2] * b[3]};
                double v[3] = {s[7] + s[11] * r[2] - s[12] * r[1], s[8] + s[12] * r[0] - s[10] * r[2], s[9] + s[10] * r[1] - s[11] * r[0]};
                contact(-g, nw, v, b[3] > .005 && b[3] < .01 ? MU_TROUGH : MU_PIPE, xi, dt, f); push(F + 3 * i, T + 3 * i, r, f);
            }
            double reach = sqrt(L2 * L2 + R * R);
            int low = s[2] < reach, mid_ = s[2] < .82 + reach && s[2] > .40 - reach && s[0] * s[0] + s[1] * s[1] < 1.3;
            int other = 0, by[64]; for (int j = 0; j < n && other < 64; j++) if (j != i) { double *o = state + 13 * j, dx = o[0] - s[0], dy = o[1] - s[1], dz = o[2] - s[2]; if (dx * dx + dy * dy + dz * dz < 4 * reach * reach) by[other++] = j; }
            if (low || mid_ || other) for (int k = 0; k < NP; k++) {
                double r[3], p[3], *xi = xb + ((size_t)i * NP + k) * 6;
                for (int a = 0; a < 3; a++) { r[a] = m[3 * a] * pts[k][0] + m[3 * a + 1] * pts[k][1] + m[3 * a + 2] * pts[k][2]; p[a] = s[a] + r[a]; }
                double v[3] = {s[7] + s[11] * r[2] - s[12] * r[1], s[8] + s[12] * r[0] - s[10] * r[2], s[9] + s[10] * r[1] - s[11] * r[0]};
                if (p[2] < 0) { double up[3] = {0, 0, 1}; contact(-p[2], up, v, MU_TROUGH, xi + 3, dt, f); push(F + 3 * i, T + 3 * i, r, f); } else xi[3] = xi[4] = xi[5] = 0;
                if (mid_) {
                    double g = trough(p, nw);
                    if (g < 0 && g > -.05) { if (-g > *deepest) *deepest = -g; contact(-g, nw, v, MU_TROUGH, xi, dt, f); push(F + 3 * i, T + 3 * i, r, f); } else xi[0] = xi[1] = xi[2] = 0;
                }
                if (other) for (int e = 0; e < other; e++) {                                 /* its points in the other tubes */
                    int j = by[e];
                    double *o = state + 13 * j, *mo = M + 9 * j, d[3] = {p[0] - o[0], p[1] - o[1], p[2] - o[2]}, u[3], nl[3];
                    if (d[0] * d[0] + d[1] * d[1] + d[2] * d[2] > reach * reach) continue;
                    for (int a = 0; a < 3; a++) u[a] = mo[a] * d[0] + mo[3 + a] * d[1] + mo[6 + a] * d[2];
                    double g = tube(u, nl);
                    if (g >= 0) continue;
                    if (-g > *deepest) *deepest = -g;
                    for (int a = 0; a < 3; a++) nw[a] = mo[3 * a] * nl[0] + mo[3 * a + 1] * nl[1] + mo[3 * a + 2] * nl[2];
                    double vr[3] = {v[0] - o[7] - o[11] * d[2] + o[12] * d[1], v[1] - o[8] - o[12] * d[0] + o[10] * d[2], v[2] - o[9] - o[10] * d[1] + o[11] * d[0]};
                    double fn = contact(-g, nw, vr, MU_TUBE, 0, dt, f), back[3] = {-f[0], -f[1], -f[2]};
                    push(F + 3 * i, T + 3 * i, r, f);
                    if (awake[j]) push(F + 3 * j, T + 3 * j, d, back);
                    else if (fn > 6) { awake[j] = 1; still[j] = age[j] = 0; nn[j] = 0; }
                }
            }
        }
        if (nh > 1 && st < (nh - 1) * every) {
            int h = st / every; double u = (double)(st % every) / every, sec = every * dt, *s = state + 13 * (n - 1), q[4], f[3], t[3], l = 0;
            const double *a = hand + 7 * h, *b = a + 7;
            for (int k = 0; k < 3; k++) f[k] = HOLD_K * (a[k] + (b[k] - a[k]) * u - s[k]) + HOLD_C * ((b[k] - a[k]) / sec - s[7 + k]);
            f[2] += G;
            l = sqrt(f[0] * f[0] + f[1] * f[1] + f[2] * f[2]);
            if (l > HOLD_MAX) for (int k = 0; k < 3; k++) f[k] *= HOLD_MAX / l;
            for (int k = 0; k < 4; k++) q[k] = a[3 + k] + (b[3 + k] - a[3 + k]) * u;
            l = sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3]);
            /* turn still to make: q times the inverse of the body's own; its rate from the two rows */
            double c[4] = {s[3], -s[4], -s[5], -s[6]}, e[3], e0, g[4] = {a[3], -a[4], -a[5], -a[6]}, d[3], d0;
            for (int k = 0; k < 4; k++) q[k] /= l;
            e0 = q[0] * c[0] - q[1] * c[1] - q[2] * c[2] - q[3] * c[3];
            e[0] = q[0] * c[1] + q[1] * c[0] + q[2] * c[3] - q[3] * c[2]; e[1] = q[0] * c[2] - q[1] * c[3] + q[2] * c[0] + q[3] * c[1]; e[2] = q[0] * c[3] + q[1] * c[2] - q[2] * c[1] + q[3] * c[0];
            d0 = b[3] * g[0] - b[4] * g[1] - b[5] * g[2] - b[6] * g[3];
            d[0] = b[3] * g[1] + b[4] * g[0] + b[5] * g[3] - b[6] * g[2]; d[1] = b[3] * g[2] - b[4] * g[3] + b[5] * g[0] + b[6] * g[1]; d[2] = b[3] * g[3] + b[4] * g[2] - b[5] * g[1] + b[6] * g[0];
            for (int k = 0; k < 3; k++) t[k] = I2 * (HOLD_K * 2 * (e0 < 0 ? -e[k] : e[k]) + HOLD_C * (2 * (d0 < 0 ? -d[k] : d[k]) / sec - s[10 + k]));
            l = sqrt(t[0] * t[0] + t[1] * t[1] + t[2] * t[2]);
            if (l > HOLD_MAX * .10) for (int k = 0; k < 3; k++) t[k] *= HOLD_MAX * .10 / l;
            for (int k = 0; k < 3; k++) { F[3 * (n - 1) + k] += f[k]; T[3 * (n - 1) + k] += t[k]; }
            still[n - 1] = 0;
        }
        for (i = 0; i < n; i++) {
            if (!awake[i]) continue;
            double *s = state + 13 * i, *m = M + 9 * i, t[3], w[3];
            for (int a = 0; a < 3; a++) { t[a] = m[a] * T[3 * i] + m[3 + a] * T[3 * i + 1] + m[6 + a] * T[3 * i + 2]; w[a] = m[a] * s[10] + m[3 + a] * s[11] + m[6 + a] * s[12]; }
            double g1 = (I2 - I2) * w[1] * w[2], g2 = (I2 - I1) * w[2] * w[0], g3 = (I1 - I2) * w[0] * w[1];
            w[0] += dt * (t[0] + g1) / I1; w[1] += dt * (t[1] + g2) / I2; w[2] += dt * (t[2] + g3) / I2;
            double air = 1 - .8 * dt;                                                      /* a little loss as it swings */
            for (int a = 0; a < 3; a++) s[10 + a] = (m[3 * a] * w[0] + m[3 * a + 1] * w[1] + m[3 * a + 2] * w[2]) * air;
            for (int a = 0; a < 3; a++) { s[7 + a] = (s[7 + a] + dt * F[3 * i + a]) * (1 - .05 * dt); s[a] += dt * s[7 + a]; }
            double fast = sqrt(s[7] * s[7] + s[8] * s[8] + s[9] * s[9]);
            if (fast > FASTEST) for (int k = 7; k < 10; k++) s[k] *= FASTEST / fast;
            double *q = s + 3, a = q[0], b = q[1], c = q[2], d = q[3], x = s[10] * dt / 2, y = s[11] * dt / 2, z = s[12] * dt / 2;
            q[0] = a - x * b - y * c - z * d; q[1] = b + x * a + y * d - z * c; q[2] = c + y * a + z * b - x * d; q[3] = d + z * a + x * c - y * b;
            double l = sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3]);
            for (int k = 0; k < 4; k++) q[k] /= l;
            double sp = sqrt(s[7] * s[7] + s[8] * s[8] + s[9] * s[9]), sw = sqrt(s[10] * s[10] + s[11] * s[11] + s[12] * s[12]);
            age[i] += dt;
            still[i] = sp + .15 * sw < .012 + .03 * fmax(0, age[i] - 1.) ? still[i] + dt : 0;                   /* a heap that only trembles comes to rest too */
            if (still[i] > .25) { awake[i] = 0; for (int k = 7; k < 13; k++) s[k] = 0; }
        }
    }
    free(still); free(age); free(xa); free(xb); free(near); free(nn); free(F); free(T); free(M);
    return rows;
}

/* the deepest a tube standing here cuts into the pipes or the trough */
double overlap(const double *at) {
    double M[9], n[3], deep = 0;
    mat(at + 3, M);
    for (int k = 0; k < npipe; k++) {
        const double *b = pipe_ + 4 * k; double d[3] = {b[0] - at[0], b[1] - at[1], b[2] - at[2]}, u[3];
        if (d[0] * d[0] + d[1] * d[1] + d[2] * d[2] > .23 * .23) continue;
        for (int a = 0; a < 3; a++) u[a] = M[a] * d[0] + M[3 + a] * d[1] + M[6 + a] * d[2];
        double g = b[3] - tube(u, n);
        if (g > deep) deep = g;
    }
    if (at[2] < 1.) for (int k = 0; k < NP; k++) {
        double p[3];
        for (int a = 0; a < 3; a++) p[a] = at[a] + M[3 * a] * pts[k][0] + M[3 * a + 1] * pts[k][1] + M[3 * a + 2] * pts[k][2];
        double g = -trough(p, n);
        if (g > deep) deep = g;
    }
    return deep;
}
