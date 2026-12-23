// The three hot kernels in plain C (experiment 106). Layouts and constants come from Python; see code/native.py.
#include <math.h>
#include <stdlib.h>
#include <string.h>
#define L 4                                   // rows solved side by side
typedef double V[L];
#define F for (int l = 0; l < L; l++)

// 1. shots_fastfit._solve_batch ---------------------------------------------------------------------------------------
// tri: lower triangle of a symmetric 6x6, index i*(i+1)/2+j
#define T2(i, j) ((i) * ((i) + 1) / 2 + (j))
static void chol6(V *restrict M, V *restrict b) {
    for (int j = 0; j < 6; j++) {
        for (int k = 0; k < j; k++) F M[T2(j, j)][l] -= M[T2(j, k)][l] * M[T2(j, k)][l];
        V inv;
        F { M[T2(j, j)][l] = sqrt(M[T2(j, j)][l]); inv[l] = 1.0 / M[T2(j, j)][l]; }
        for (int i = j + 1; i < 6; i++) {
            for (int k = 0; k < j; k++) F M[T2(i, j)][l] -= M[T2(i, k)][l] * M[T2(j, k)][l];
            F M[T2(i, j)][l] *= inv[l];
        }
    }
    for (int i = 0; i < 6; i++) {
        for (int k = 0; k < i; k++) F b[i][l] -= M[T2(i, k)][l] * b[k][l];
        F b[i][l] /= M[T2(i, i)][l];
    }
    for (int i = 5; i >= 0; i--) {
        for (int k = i + 1; k < 6; k++) F b[i][l] -= M[T2(k, i)][l] * b[k][l];
        F b[i][l] /= M[T2(i, i)][l];
    }
}

void solve_batch(long T, long n, long R, const double *d, const double *fr, const double *C, double f, double fps, double G,
                 double sig_px, double sig_hub, const double *fl, const double *xy, const double *pri, const double *hub,
                 const double *th_h, double *out_th, double *res, double *rms) {
    static const int PI[6] = {0, 0, 0, 1, 1, 2}, PJ[6] = {0, 1, 2, 1, 2, 2};
    double *s = malloc(n * 8 * sizeof(double)), *sD = s + n, *dC = s + 7 * n;
    V *tau = malloc(3 * n * sizeof(V)), *hz = tau + n, *w = tau + 2 * n;
    for (long t = 0; t < T; t++, d += 3 * n, fr += n) {
        for (long i = 0; i < n; i++) {
            const double *q = d + 3 * i;
            s[i] = 2.0 - (q[0] * q[0] + q[1] * q[1] + q[2] * q[2]);
            for (int p = 0; p < 6; p++) sD[6 * i + p] = s[i] * q[PI[p]] * q[PJ[p]];
            dC[i] = q[0] * C[0] + q[1] * C[1] + q[2] * C[2];
        }
        for (long r0 = 0; r0 < R; r0 += L) {
            V x, y, sx, z0, sz, Fl, Th = {0}, H[3], w0, Mp[21] = {{0}}, bp[6] = {{0}};
            long at[L];
            F {
                long r = r0 + l < R ? r0 + l : R - 1;
                at[l] = r = t * R + r;
                x[l] = xy[2 * r]; y[l] = xy[2 * r + 1]; Fl[l] = fl[r];
                sx[l] = 1.0 / pri[3 * r]; z0[l] = pri[3 * r + 1]; sz[l] = 1.0 / pri[3 * r + 2];
                if (hub) {
                    Th[l] = th_h[r];
                    H[0][l] = hub[3 * r] - x[l]; H[1][l] = hub[3 * r + 1] - y[l];
                    H[2][l] = hub[3 * r + 2] - 0.5 * G * Th[l] * Th[l];
                }
            }
            F {
                Mp[T2(0, 0)][l] = Mp[T2(1, 1)][l] = sx[l] * sx[l];
                Mp[T2(2, 2)][l] = sz[l] * sz[l];
                bp[2][l] = z0[l] * sz[l] * sz[l];
                double a = x[l] - C[0], b = y[l] - C[1], c = 1.5 - C[2];
                w0[l] = f / sqrt(a * a + b * b + c * c) / sig_px;
            }
            if (hub) {
                double k = 1.0 / (sig_hub * sig_hub);
                for (int j = 0; j < 3; j++) F {
                    Mp[T2(j, j)][l] += k;
                    Mp[T2(3 + j, j)][l] = k * Th[l];
                    Mp[T2(3 + j, 3 + j)][l] = k * Th[l] * Th[l];
                    bp[j][l] += k * H[j][l];
                    bp[3 + j][l] = k * Th[l] * H[j][l];
                }
            }
            for (int j = 0; j < 6; j++) F Mp[T2(j, j)][l] += 1e-9;
            for (long i = 0; i < n; i++) F {
                tau[i][l] = (fr[i] - Fl[l]) / fps;
                hz[i][l] = 0.5 * G * tau[i][l] * tau[i][l];
                w[i][l] = w0[l];
            }
            V th[6], Ax, Ay, Az, chi, rr;
            for (int it = 0; it < 2; it++) {
                V S[3] = {{0}}, P[3][6] = {{{0}}}, hs[2] = {{0}}, q[2][3] = {{{0}}};
                // three passes, as in the Blood version: each keeps its sums in registers
                for (long i = 0; i < n; i++) {
                    const double *di = d + 3 * i;
                    V W, Wt, e;
                    F { W[l] = w[i][l] * w[i][l]; Wt[l] = W[l] * tau[i][l]; S[0][l] += W[l]; S[1][l] += Wt[l]; }
                    F { hs[0][l] += W[l] * hz[i][l]; hs[1][l] += Wt[l] * hz[i][l]; }
                    F e[l] = s[i] * (dC[i] - x[l] * di[0] - y[l] * di[1] - hz[i][l] * di[2]);
                    for (int a = 0; a < 3; a++) F { q[0][a][l] += W[l] * e[l] * di[a]; q[1][a][l] += Wt[l] * e[l] * di[a]; }
                }
                for (long i = 0; i < n; i++) {
                    const double *Di = sD + 6 * i;
                    V W, Wt;
                    F { W[l] = w[i][l] * w[i][l]; Wt[l] = W[l] * tau[i][l]; }
                    for (int p = 0; p < 6; p++) F { P[0][p][l] += W[l] * Di[p]; P[1][p][l] += Wt[l] * Di[p]; }
                }
                for (long i = 0; i < n; i++) {
                    const double *Di = sD + 6 * i;
                    V Wtt;
                    F { Wtt[l] = w[i][l] * w[i][l] * tau[i][l] * tau[i][l]; S[2][l] += Wtt[l]; }
                    for (int p = 0; p < 6; p++) F P[2][p][l] += Wtt[l] * Di[p];
                }
                V M[21];
                memcpy(M, Mp, sizeof M);
                memcpy(th, bp, sizeof th);
                for (int p = 0; p < 6; p++) {
                    int a = PI[p], b = PJ[p];
                    F { M[T2(b, a)][l] -= P[0][p][l]; M[T2(3 + b, 3 + a)][l] -= P[2][p][l]; M[T2(3 + a, b)][l] -= P[1][p][l]; }
                    if (a != b) F M[T2(3 + b, a)][l] -= P[1][p][l];
                }
                for (int a = 0; a < 3; a++) F {
                    double c = a == 0 ? C[0] - x[l] : a == 1 ? C[1] - y[l] : C[2];
                    M[T2(a, a)][l] += S[0][l]; M[T2(3 + a, a)][l] += S[1][l]; M[T2(3 + a, 3 + a)][l] += S[2][l];
                    th[a][l] += S[0][l] * c - (a == 2 ? hs[0][l] : 0.0) - q[0][a][l];
                    th[3 + a][l] += S[1][l] * c - (a == 2 ? hs[1][l] : 0.0) - q[1][a][l];
                }
                chol6(M, th);
                F { Ax[l] = x[l] + th[0][l] - C[0]; Ay[l] = y[l] + th[1][l] - C[1]; Az[l] = th[2][l] - C[2]; chi[l] = rr[l] = 0; }
                for (long i = 0; i < n; i++) {
                    const double *di = d + 3 * i;
                    F {
                        double a = Ax[l] + th[3][l] * tau[i][l], b = Ay[l] + th[4][l] * tau[i][l];
                        double c = Az[l] + th[5][l] * tau[i][l] + hz[i][l], v2 = a * a + b * b + c * c;
                        double dv = a * di[0] + b * di[1] + c * di[2], q2 = v2 - s[i] * dv * dv;
                        double dep = sqrt(v2);
                        chi[l] += w[i][l] * w[i][l] * q2;
                        if (it == 0) w[i][l] = f / (dep > 1.0 ? dep : 1.0) / sig_px;
                    }
                }
            }
            F {
                rr[l] = sqrt(chi[l] * (sig_px * sig_px) / (double)n);
                double a = th[0][l] * sx[l], b = th[1][l] * sx[l], c = (th[2][l] - z0[l]) * sz[l];
                chi[l] += a * a + b * b + c * c;
            }
            if (hub) for (int j = 0; j < 3; j++) F {
                double e = (th[j][l] + th[3 + j][l] * Th[l] - H[j][l]) / sig_hub;
                chi[l] += e * e;
            }
            for (int l = 0; l < L && r0 + l < R; l++) {
                for (int j = 0; j < 6; j++) out_th[6 * at[l] + j] = th[j][l];
                res[at[l]] = chi[l]; rms[at[l]] = rr[l];
            }
        }
    }
    free(s); free(tau);
}

// 2. view_launches.fit --------------------------------------------------------------------------------------------------
enum { cG, cBALL, cFPS, cHX0, cHY0, cHX1, cHY1, cHUBZ, cOWN0, cOWN1, cTHUB, cRISE, cRISESD, cPTO, cPS, cPMAX, cPSD0, cPSD1, cPSD2,
       cNEAR, cNOT, cREACH, cSP0, cSP1, cSSD, cSMAX, cLEN, cROB0, cROB1 };
// cam: kind (0 view, 1 field), f, C[3], R[9], then view: k1, k2; field: t[3], k[4]
typedef struct {
    const double *c, *xy, *loose, *fixed, *sd, *like;     // like: NULL or k, V[3], spread[3]
    long frames; double f0; int homeward;
} Src;
#define MAXH 400
static inline long row(const Src *s, double f) {
    long k = (long)(rint(f) - s->f0);
    return k < 0 ? 0 : k >= s->frames ? s->frames - 1 : k;
}
static int by_double(const void *a, const void *b) { double x = *(double *)a, y = *(double *)b; return (x > y) - (x < y); }
static double median(double *x, long n) {
    if (n < 40) for (long i = 1; i < n; i++) { double v = x[i]; long j = i; for (; j && x[j - 1] > v; j--) x[j] = x[j - 1]; x[j] = v; }
    else qsort(x, n, sizeof *x, by_double);
    return n % 2 ? x[n / 2] : (x[n / 2 - 1] + x[n / 2]) / 2;
}
static double clip(double x, double a, double b) { return x < a ? a : x > b ? b : x; }

typedef struct { double S[3][6], b[6], c; } Sums;         // S: upper triangles (xx xy xz yy yz zz) of the 3x3 blocks
static void sums(long n, const double *t, const double *Q, const double *Qr, const double *rQr, const double *noise, double f,
                 const double *depth, Sums *o) {
    static const int U[6] = {0, 1, 2, 4, 5, 8};
    memset(o, 0, sizeof *o);
    for (long i = 0; i < n; i++) {
        double w = f / depth[i] / noise[i];
        w *= w;
        double w1 = w * t[i], w2 = w1 * t[i];
        for (int p = 0; p < 6; p++) { double q = Q[9 * i + U[p]]; o->S[0][p] += w * q; o->S[1][p] += w1 * q; o->S[2][p] += w2 * q; }
        for (int a = 0; a < 3; a++) { o->b[a] += w * Qr[3 * i + a]; o->b[3 + a] += w1 * Qr[3 * i + a]; }
        o->c += w * rQr[i];
    }
}
static double solve1(const Sums *s, const Src *src, int z, double f0, double lead, double *th) {
    const double *c = src->c;
    double P[3], sd[3], m[3] = {0, 0, 0}, v[3] = {30, 30, 30}, cost = 0;
    for (int a = 0; a < 3; a++) sd[a] = src->sd[3 * z + a];
    if (z < 6) {
        long k = row(src, f0);
        P[0] = src->xy[12 * k + 2 * z]; P[1] = src->xy[12 * k + 2 * z + 1]; P[2] = c[cROB1];
        sd[0] = sd[1] = src->loose[6 * k + z];
        cost = 4 * log(sd[0] / c[cROB0]);
    } else for (int a = 0; a < 3; a++) P[a] = src->fixed[3 * (z - 6) + a];
    for (int a = 0; a < 3; a++) if (!isfinite(P[a])) P[a] = 1e3;
    if (src->like) {
        if (z == (int)src->like[0]) for (int a = 0; a < 3; a++) { m[a] = src->like[1 + a]; v[a] = src->like[4 + a]; }
    } else if (z < 6) {
        int red = z < 3;
        if (red ? P[0] >= c[cOWN0] : P[0] <= c[cOWN1]) {
            double dx = c[red ? cHX0 : cHX1] - P[0], dy = c[red ? cHY0 : cHY1] - P[1];
            m[0] = dx / c[cTHUB]; m[1] = dy / c[cTHUB]; m[2] = c[cRISE];
            v[0] = v[1] = 0.45 + 0.22 * hypot(dx, dy); v[2] = c[cRISESD];
        } else if (src->homeward && P[0] < 100) {
            double far = red ? c[cLEN] - P[0] : P[0];
            m[0] = (red ? 1 : -1) * clip((far - c[cPTO]) / c[cPS], 0, c[cPMAX]); m[2] = c[cRISE];
            for (int a = 0; a < 3; a++) v[a] = c[cPSD0 + a];
        }
    }
    double N[21], r[6], chi = s->c + cost, G = c[cG];
    static const int A3[3][3] = {{0, 1, 2}, {1, 3, 4}, {2, 4, 5}};
    for (int a = 0; a < 3; a++) for (int b = 0; b <= a; b++) { N[T2(a, b)] = s->S[0][A3[a][b]]; N[T2(3 + a, 3 + b)] = s->S[2][A3[a][b]]; }
    for (int a = 0; a < 3; a++) for (int b = 0; b < 3; b++) N[T2(3 + a, b)] = s->S[1][A3[a][b]];
    for (int a = 0; a < 3; a++) {
        double W = 1 / (sd[a] * sd[a]), Wv = 1 / (v[a] * v[a]), y = P[a], yv = m[a];
        if (a == 2) { y -= 0.5 * G * lead * lead; yv -= G * lead; }
        N[T2(a, a)] += W + 1e-6; N[T2(3 + a, a)] += lead * W; N[T2(3 + a, 3 + a)] += lead * lead * W + Wv + 1e-6;
        r[a] = s->b[a] + W * y; r[3 + a] = s->b[3 + a] + lead * W * y + Wv * yv;
        chi += W * y * y + Wv * yv * yv;
    }
    memcpy(th, r, sizeof r);
    for (int j = 0; j < 6; j++) {
        for (int k = 0; k < j; k++) N[T2(j, j)] -= N[T2(j, k)] * N[T2(j, k)];
        double inv = 1 / (N[T2(j, j)] = sqrt(N[T2(j, j)]));
        for (int i = j + 1; i < 6; i++) { for (int k = 0; k < j; k++) N[T2(i, j)] -= N[T2(i, k)] * N[T2(j, k)]; N[T2(i, j)] *= inv; }
    }
    for (int i = 0; i < 6; i++) { for (int k = 0; k < i; k++) th[i] -= N[T2(i, k)] * th[k]; th[i] /= N[T2(i, i)]; }
    for (int i = 5; i >= 0; i--) { for (int k = i + 1; k < 6; k++) th[i] -= N[T2(k, i)] * th[k]; th[i] /= N[T2(i, i)]; }
    for (int j = 0; j < 6; j++) chi -= r[j] * th[j];
    return chi;
}
static double weigh(const double *c, double chi, const double *th, int z, double lead) {
    double vz = th[5] + c[cG] * lead, sp = sqrt(th[3] * th[3] + th[4] * th[4] + vz * vz);
    return sp < c[cSP0] || sp > c[cSP1] || (z < 8 ? vz < 1.2 : vz > 2.5) ? chi + 1e4 : chi;
}
static int into_hub(const double *c, const double *A, const double *Vv, const double *hub) {
    double root = Vv[2] * Vv[2] + 2 * c[cG] * (c[cHUBZ] - A[2]);
    if (root < 0) return 0;
    double t = (Vv[2] + sqrt(root)) / -c[cG];
    return hypot(A[0] + Vv[0] * t - hub[0], A[1] + Vv[1] * t - hub[1]) < c[cNEAR];
}
static double radius(const double *c, const double *cam, const double *X) {
    const double *C = cam + 2, *Rm = cam + 5, *e = cam + 14;
    double p[3], f = cam[1];
    if (cam[0] == 0) {
        double v[3] = {X[0] - C[0], X[1] - C[1], X[2] - C[2]};
        for (int a = 0; a < 3; a++) p[a] = Rm[3 * a] * v[0] + Rm[3 * a + 1] * v[1] + Rm[3 * a + 2] * v[2];
        if (p[2] < 0.3) return NAN;
        double a = p[0] / p[2], b = p[1] / p[2], r2 = a * a + b * b, w = 1 + r2;
        if (r2 > 1.1) return NAN;
        double q = c[cBALL] * f / fmax(sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2]), 0.3);
        return q * fmin((1 + 3 * e[0] * r2 + 5 * e[1] * r2 * r2) * w, (1 + e[0] * r2 + e[1] * r2 * r2) * sqrt(w));
    }
    for (int a = 0; a < 3; a++) p[a] = Rm[3 * a] * X[0] + Rm[3 * a + 1] * X[1] + Rm[3 * a + 2] * X[2] + e[a];
    const double *k = e + 3;
    double th = atan2(hypot(p[0], p[1]), p[2]), t2 = th * th;
    if (p[2] < 0.3 || th > 1.2) return NAN;
    double td = th * (1 + t2 * (k[0] + t2 * (k[1] + t2 * k[2]))), along = 1 + t2 * (3 * k[0] + t2 * (5 * k[1] + t2 * 7 * k[2]));
    return c[cBALL] * f / fmax(sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2]), 0.3) * fmin(along, td / fmax(sin(th), 1e-9));
}
static double size_cost(const double *c, const double *cam, const double *arc, long n, const double *A, const double *Vv, double f0, double *buf) {
    long ok = 0;
    for (long i = 0; i < n; i++) {
        double s = (arc[4 * i] - f0) / c[cFPS], X[3] = {A[0] + s * Vv[0], A[1] + s * Vv[1], A[2] + s * Vv[2] + 0.5 * c[cG] * s * s};
        double q = radius(c, cam, X);
        if (isfinite(q) && q > 1.5) buf[ok++] = arc[4 * i + 3] / (q * clip(0.93 - 0.009 * (q - 8), 0.72, 0.95));
    }
    if (ok < 3) return 0;
    double z = log(median(buf, ok)) / c[cSSD];
    return fmin(z * z * fmin(1.0, ok / 8.0), c[cSMAX]);
}

// ends: bit 0 = red, bit 1 = blue. leads NULL: search `every`. out: chi, f0, rms (10 each), A, V (10 x 3). 0 = fine
int fit_arc(long n, const double *arc, const double *Q, const double *cons, const double *cam, int ends, const double *xy, long frames,
            double src_f0, const double *loose, const double *fixed, const double *sd, int homeward, const double *like,
            const double *every, long n_every, const double *leads, long n_leads, int only, double *chi_o, double *f0_o, double *rms_o,
            double *A_o, double *V_o) {
    Src src = {cons, xy, loose, fixed, sd, like, frames, src_f0, homeward};
    const double *c = cons, *C = cam + 2, start = arc[0], G = c[cG], f = cam[1];
    double *t = malloc(n * 9 * sizeof(double)), *noise = t + n, *Qr = t + 2 * n, *rQr = t + 5 * n, *depth = t + 6 * n, *buf = t + 7 * n;
    for (long i = 0; i < n; i++) {
        double r = arc[4 * i + 3], h[3] = {C[0], C[1], C[2]};
        const double *q = Q + 9 * i;
        t[i] = (arc[4 * i] - start) / c[cFPS];
        noise[i] = 1.2 + 0.06 * r + 0.12 * fmax(r - 13, 0);
        h[2] -= 0.5 * G * t[i] * t[i];
        rQr[i] = 0;
        for (int a = 0; a < 3; a++) { Qr[3 * i + a] = q[3 * a] * h[0] + q[3 * a + 1] * h[1] + q[3 * a + 2] * h[2]; rQr[i] += h[a] * Qr[3 * i + a]; }
        buf[i] = r;
    }
    int which[MAXH], cand[10], nc = 0, H = 0;
    double back[MAXH], chi[MAXH], th[MAXH][6];
    if (only < 0) {
        if (ends == 3) for (nc = 0; nc < 10; nc++) cand[nc] = nc;
        else {
            int end = ends == 2;
            long k = row(&src, start);
            for (int z = 0; z < 6; z++) { double x = xy[12 * k + 2 * z]; if ((end ? x : c[cLEN] - x) < c[cREACH]) cand[nc++] = z; }
            if (!nc) for (; nc < 3; nc++) cand[nc] = nc + 3 * end;
            cand[nc++] = 6 + end; cand[nc++] = 8 + end;
        }
    } else cand[nc++] = only;
    long step = leads ? 1 : 3, nl = leads ? n_leads : (n_every + 2) / 3;
    const double *grid = leads ? leads : every;
    if (nc * nl > MAXH) { free(t); return 1; }
    for (int z = 0; z < nc; z++) for (long q = 0; q < nl; q++) { which[H] = cand[z]; back[H++] = grid[q * step]; }
    Sums S;
    double d0 = clip(f * c[cBALL] / median(buf, n), 1.0, 16.0);
    for (long i = 0; i < n; i++) depth[i] = d0;
    sums(n, t, Q, Qr, rQr, noise, f, depth, &S);
    int b = 0;
    for (int h = 0; h < H; h++) { chi[h] = solve1(&S, &src, which[h], start - back[h], -back[h] / c[cFPS], th[h]); if (chi[h] < chi[b]) b = h; }
    for (long i = 0; i < n; i++) {
        double x = th[b][0] + t[i] * th[b][3] - C[0], y = th[b][1] + t[i] * th[b][4] - C[1], z = th[b][2] + t[i] * th[b][5] + 0.5 * G * t[i] * t[i] - C[2];
        depth[i] = fmax(sqrt(x * x + y * y + z * z), 0.8);
    }
    sums(n, t, Q, Qr, rQr, noise, f, depth, &S);
    if (only < 0 && !leads) {
        double low[10], best = INFINITY;
        long k[10];
        for (int z = 0; z < nc; z++) {
            low[z] = INFINITY; k[z] = 0;
            for (long q = 0; q < nl; q++) {
                long h = z * nl + q;
                double x = weigh(c, chi[h], th[h], which[h], -back[h] / c[cFPS]);
                if (x < low[z]) { low[z] = x; k[z] = q; }
            }
            best = fmin(best, low[z]);
        }
        H = 0;
        for (int z = 0; z < nc; z++) if (low[z] < best + 90)
            for (int o = -2; o < 3; o++) { which[H] = cand[z]; back[H++] = clip(every[3 * k[z]] + o, every[0], every[n_every - 1]); }
    }
    double best = INFINITY;
    int at[10];
    for (int z = 0; z < 10; z++) { at[z] = -1; chi_o[z] = 1e6; f0_o[z] = start; rms_o[z] = 99; for (int a = 0; a < 3; a++) A_o[3 * z + a] = V_o[3 * z + a] = 0; }
    for (int h = 0; h < H; h++) {
        double lead = -back[h] / c[cFPS];
        chi[h] = weigh(c, solve1(&S, &src, which[h], start - back[h], lead, th[h]), th[h], which[h], lead);
        int z = which[h];
        if (at[z] < 0 || chi[h] < chi[at[z]]) at[z] = h;
        best = fmin(best, chi[h]);
    }
    static const int A3[3][3] = {{0, 1, 2}, {1, 3, 4}, {2, 4, 5}};
    for (int z = 0; z < 10; z++) if (at[z] >= 0) {
        int h = at[z];
        double *q = th[h], l0 = -back[h] / c[cFPS], *A = A_o + 3 * z, *Vv = V_o + 3 * z, e = S.c;
        f0_o[z] = start - back[h];
        for (int a = 0; a < 3; a++) { A[a] = q[a] + q[3 + a] * l0; Vv[a] = q[3 + a]; }
        A[2] += 0.5 * G * l0 * l0; Vv[2] += G * l0;
        for (int a = 0; a < 6; a++) {
            double Nq = 0;
            for (int g = 0; g < 6; g++) Nq += S.S[a / 3 + g / 3][A3[a % 3][g % 3]] * q[g];
            e += q[a] * (Nq - 2 * S.b[a]);
        }
        rms_o[z] = sqrt(fmax(e, 0) / n);
        chi_o[z] = chi[h];
        if (only < 0 && z < 6) {
            int al = z / 3;
            if ((ends >> (1 - al) & 1) && into_hub(c, A, Vv, c + cHX0 + 2 * (1 - al))) chi_o[z] += c[cNOT];
            else if (ends == 3 && into_hub(c, A, Vv, c + cHX0 + 2 * al)) {
                double x = xy[12 * row(&src, f0_o[z]) + 2 * z];
                if (!(z < 3 ? x >= c[cOWN0] : x <= c[cOWN1])) chi_o[z] += c[cNOT];
            }
        }
        if (only < 0 && chi[h] < best + 35) chi_o[z] += size_cost(c, cam, arc, n, A, Vv, f0_o[z], buf);
    }
    free(t);
    return 0;
}

// 3. view_launches._follow_arcs --------------------------------------------------------------------------------------------
enum { pBIG, pSBIG, pSEEDBIG, pVMIN, pVMAX, pSEEDA, pSEEDAV, pGRAV, pS0, pSR, pSV, pDRIFT, pGATE, pMISS, pRLO, pRHI, pNMIN };
typedef struct { double S[3][2], C[3][3], R, err; long l0, l1, tail; int M, size; } Chain;
typedef struct { long lab; double key; long i; } Ord;
static int by_lab(const void *a, const void *b) {
    const Ord *x = a, *y = b;
    if (x->lab != y->lab) return x->lab < y->lab ? -1 : 1;
    if (x->key != y->key) return x->key < y->key ? -1 : 1;
    return (x->i > y->i) - (x->i < y->i);
}
#define ROOM(p, n, cap) if ((n) >= (cap)) { cap = 2 * (cap) + 64; p = realloc(p, (cap) * sizeof *(p)); }
// f sorted. Returns the number of chains, their total length in *total; *err, *start (n + 1) and *det are malloc'ed (free_buf)
long follow_arcs(long n, const long *f, const double *X, const double *r, const double *p, long *total, double **err_o, long **start_o, long **det_o) {
    long f0 = f[0], f1 = f[n - 1], nf = f1 - f0 + 1;
    long *st = malloc((nf + 1) * sizeof *st);
    for (long t = 0, i = 0; t <= nf; t++) { while (i < n && f[i] < f0 + t) i++; st[t] = i; }
    double q0[3] = {1.0 / 6, 0.5, 1.0}, gate2 = p[pGATE] * p[pGATE];
    Chain *ch = NULL; long nch = 0, cch = 0;
    Ord *od = NULL; long cod = 0;
    long *node = NULL, *prev = NULL, nn = 0, cn = 0, cp = 0;                  // balls of the chains, linked backwards
    long nd = 0, cd = 0, cs = 0, nx = 0, cx = 0, *start = NULL, *det = NULL; double *err = NULL;
#define NODE(d_, p_) (nn >= cn ? (cn = cp = 2 * cn + 1024, node = realloc(node, cn * sizeof *node), prev = realloc(prev, cp * sizeof *prev), 0) : 0, node[nn] = d_, prev[nn] = p_, nn++)
#define DONE(c_) do { ROOM(err, nd, cd) ROOM(start, nd + 1, cs) err[nd] = (c_)->err; start[nd] = nx; \
        while (nx + (c_)->size > cx) { cx = 2 * cx + 1024; det = realloc(det, cx * sizeof *det); } \
        long k_ = (c_)->tail; for (int i_ = (c_)->size - 1; i_ >= 0; i_--) { det[nx + i_] = node[k_]; k_ = prev[k_]; } nx += (c_)->size; nd++; } while (0)
    for (long t = 2; t < nf; t++) {
        long a0 = st[t - 2], b0 = st[t - 1], c0 = st[t], c1 = st[t + 1];
        for (long k = 0; k < nch; k++) {
            Chain *h = ch + k;
            for (int j = 0; j < 2; j++) { h->S[0][j] += h->S[1][j] + 0.5 * h->S[2][j]; h->S[1][j] += h->S[2][j]; }
            double (*C)[3] = h->C;
            for (int j = 0; j < 3; j++) { C[0][j] += C[1][j] + 0.5 * C[2][j]; C[1][j] += C[2][j]; }
            for (int j = 0; j < 3; j++) { C[j][0] += C[j][1] + 0.5 * C[j][2]; C[j][1] += C[j][2]; }
            for (int i = 0; i < 3; i++) for (int j = 0; j < 3; j++) C[i][j] += p[pDRIFT] * p[pDRIFT] * q0[i] * q0[j];
            double sg = p[pS0] + p[pSR] * h->R + p[pSBIG] * fmax(h->R - p[pBIG], 0) + p[pSV] * sqrt(h->S[1][0] * h->S[1][0] + h->S[1][1] * h->S[1][1]);
            double var = C[0][0] + sg * sg, best = 1e9;
            long pick = -1;
            for (long c = c0; c < c1; c++) {
                double dx = X[2 * c] - h->S[0][0], dy = X[2 * c + 1] - h->S[0][1], q = (dx * dx + dy * dy) / var;
                if (!(q < gate2)) continue;
                double rr = r[c] / h->R;
                if (!(rr > p[pRLO] && rr < p[pRHI])) continue;
                double lg = log(clip(rr, 0.2, 5));
                q += 2 * lg * lg * 4;
                if (q < best) { best = q; pick = c; }
            }
            if (best < gate2) {
                double K[3] = {C[0][0] / var, C[1][0] / var, C[2][0] / var}, c0r[3] = {C[0][0], C[0][1], C[0][2]};
                double e[2] = {X[2 * pick] - h->S[0][0], X[2 * pick + 1] - h->S[0][1]};
                for (int i = 0; i < 3; i++) { for (int j = 0; j < 2; j++) h->S[i][j] += K[i] * e[j]; for (int j = 0; j < 3; j++) C[i][j] -= K[i] * c0r[j]; }
                h->R = 0.75 * h->R + 0.25 * r[pick];
                h->err += best; h->size++;
                h->tail = NODE(pick, h->tail);
                h->l0 = h->l1; h->l1 = pick; h->M = 0;
            } else h->M++;
        }
        if (nch) {
            if (nch > cod) { cod = 2 * nch; od = realloc(od, cod * sizeof *od); }
            for (long k = 0; k < nch; k++) od[k] = (Ord){ch[k].l0 * (n + 1) + ch[k].l1, -(ch[k].size - ch[k].err * 0.05), k};
            qsort(od, nch, sizeof *od, by_lab);
            for (long k = nch - 1; k > 0; k--) if (od[k].lab == od[k - 1].lab) ch[od[k].i].size = -1;    // a longer one ends the same
            long m = 0;
            for (long k = 0; k < nch; k++) {
                if (ch[k].size < 0) continue;
                if (ch[k].M <= p[pMISS]) { if (m != k) ch[m] = ch[k]; m++; }
                else if (ch[k].size >= p[pNMIN]) DONE(ch + k);
            }
            nch = m;
        }
        long old = nch;
        for (long a = a0; a < b0; a++) for (long b = b0; b < c0; b++) {
            double vx = X[2 * b] - X[2 * a], vy = X[2 * b + 1] - X[2 * a + 1], n1 = sqrt(vx * vx + vy * vy), q = r[a] / r[b];
            if (!(n1 > p[pVMIN] * 0.5 && n1 < p[pVMAX] && q > p[pRLO] && q < p[pRHI])) continue;
            double rm = 0.5 * (r[a] + r[b]), x = X[2 * b] + vx, y = X[2 * b + 1] + vy + p[pGRAV] * rm;
            double tol = p[pSEEDA] + p[pSEEDAV] * n1 + 0.06 * rm + p[pSEEDBIG] * fmax(rm - p[pBIG], 0);
            for (long c = c0; c < c1; c++) {
                double ex = X[2 * c] - x, ey = X[2 * c + 1] - y;
                if (!(ex * ex + ey * ey < tol * tol)) continue;
                q = r[c] / rm;
                if (!(q > p[pRLO] && q < p[pRHI])) continue;
                int in = 0;
                for (long k = 0; k < old && !in; k++) in = ch[k].l1 == c && ch[k].l0 == b;
                if (in) continue;
                ROOM(ch, nch, cch)
                Chain *h = ch + nch++;
                double g = p[pGRAV] * rm;
                memset(h, 0, sizeof *h);
                for (int j = 0; j < 2; j++) {
                    double xa = X[2 * a + j], xb = X[2 * b + j], xc = X[2 * c + j];
                    h->S[0][j] = xc; h->S[2][j] = 0.25 * (xc - 2 * xb + xa) + (j ? 0.75 * g : 0);
                    h->S[1][j] = xc - xb + 0.5 * h->S[2][j];
                }
                double sg = p[pS0] + p[pSR] * rm + p[pSBIG] * fmax(rm - p[pBIG], 0) + p[pSV] * sqrt(h->S[1][0] * h->S[1][0] + h->S[1][1] * h->S[1][1]);
                sg *= sg;
                h->C[0][0] = h->C[0][1] = h->C[1][0] = sg; h->C[1][1] = 1.6 * sg; h->C[2][2] = 0.5 + (0.05 * g) * (0.05 * g);
                h->R = rm; h->l0 = b; h->l1 = c; h->size = 3;
                long k = NODE(a, -1); k = NODE(b, k); h->tail = NODE(c, k);
            }
        }
    }
    for (long k = 0; k < nch; k++) if (ch[k].size >= p[pNMIN]) DONE(ch + k);
    ROOM(start, nd, cs)
    start[nd] = nx; *total = nx; *err_o = err; *start_o = start; *det_o = det;
    free(st); free(ch); free(od); free(node); free(prev);
    return nd;
}
void free_buf(void *p) { free(p); }
