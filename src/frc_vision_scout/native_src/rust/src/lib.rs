//! The hot kernels of frc_vision_scout/native.py (experiment 106). Every array comes as (pointer, length); an error inside
//! a kernel is caught here and reported as FAILED, never passed on as a result.
mod arcs;
mod fit;
mod solve;

use std::panic::{AssertUnwindSafe, catch_unwind};
use std::slice::{from_raw_parts, from_raw_parts_mut};

const FAILED: i64 = -99;

/// # Safety
/// p is null or points to n values that live through the call.
unsafe fn arr<'a, T>(p: *const T, n: usize) -> &'a [T] {
    if p.is_null() { &[] } else { unsafe { from_raw_parts(p, n) } }
}

/// # Safety
/// As arr, and nothing else uses the values during the call.
unsafe fn out<'a, T>(p: *mut T, n: usize) -> &'a mut [T] {
    if p.is_null() { &mut [] } else { unsafe { from_raw_parts_mut(p, n) } }
}

fn guard(f: impl FnOnce() -> i64) -> i64 {
    catch_unwind(AssertUnwindSafe(f)).unwrap_or(FAILED)
}

/// # Safety
/// See arr and out.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn solve_batch(
    t: i64, n: i64, r: i64, d: *const f64, dn: usize, fr: *const f64, frn: usize, c: *const f64, cn: usize, f: f64, fps: f64, g: f64,
    sig_px: f64, sig_hub: f64, fl: *const f64, fln: usize, xy: *const f64, xyn: usize, pri: *const f64, prin: usize, hub: *const f64,
    hubn: usize, th_h: *const f64, thn: usize, th: *mut f64, tn: usize, res: *mut f64, resn: usize, rms: *mut f64, rmsn: usize,
) -> i64 {
    guard(|| unsafe {
        let a = solve::Input {
            d: arr(d, dn), fr: arr(fr, frn), c: arr(c, cn), f, fps, g, sig_px, sig_hub, fl: arr(fl, fln), xy: arr(xy, xyn),
            pri: arr(pri, prin), hub: arr(hub, hubn), th_h: arr(th_h, thn),
        };
        solve::solve_batch(t as usize, n as usize, r as usize, &a, out(th, tn), out(res, resn), out(rms, rmsn));
        0
    })
}

/// # Safety
/// See arr and out.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn fit_arc(
    _n: i64, arc: *const f64, arcn: usize, q: *const f64, qn: usize, c: *const f64, cn: usize, cam: *const f64, camn: usize, ends: i32,
    xy: *const f64, xyn: usize, _frames: i64, f0: f64, loose: *const f64, loosen: usize, fixed: *const f64, fixedn: usize,
    sd: *const f64, sdn: usize, homeward: i32, like: *const f64, liken: usize, every: *const f64, everyn: usize, _every: i64,
    leads: *const f64, leadsn: usize, _leads: i64, only: i32, chi: *mut f64, chin: usize, at: *mut f64, atn: usize, rms: *mut f64,
    rmsn: usize, a: *mut f64, an: usize, v: *mut f64, vn: usize,
) -> i64 {
    guard(|| unsafe {
        let src = fit::Sources {
            c: arr(c, cn), xy: arr(xy, xyn).as_chunks().0, f0, loose: arr(loose, loosen).as_chunks().0, fixed: arr(fixed, fixedn).as_chunks().0,
            sd: arr(sd, sdn).as_chunks().0, homeward: homeward != 0, like: arr(like, liken),
        };
        let o = fit::Output { chi: out(chi, chin), f0: out(at, atn), rms: out(rms, rmsn), a: out(a, an), v: out(v, vn) };
        fit::fit_arc(arr(arc, arcn).as_chunks().0, arr(q, qn).as_chunks().0, &fit::Camera::new(arr(cam, camn), arr(c, cn)), ends, &src,
                     arr(every, everyn), arr(leads, leadsn), usize::try_from(only).ok(), o);
        0
    })
}

/// # Safety
/// See arr and out.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn follow_arcs(
    f: *const i64, fnn: usize, x: *const f64, xn: usize, r: *const f64, rn: usize, p: *const f64, pn: usize, err: *mut f64, errn: usize,
    start: *mut i64, startn: usize, det: *mut i64, detn: usize,
) -> i64 {
    guard(|| unsafe {
        let p = arcs::Params::new(arr(p, pn));
        arcs::follow_arcs(arr(f, fnn), arr(x, xn).as_chunks().0, arr(r, rn), &p, out(err, errn), out(start, startn), out(det, detn))
            .map_or(-1, |n| n as i64)
    })
}
