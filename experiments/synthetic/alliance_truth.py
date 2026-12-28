"""Export per-robot labels from both native fisheye ID cameras after strict finish.

Pass --view-ids to realism_pull and use view_ids and view_percentage=100 at render.
The field mask comes from truth_check. IDs refer to the same six slots across all
three cameras. No visible box is inferred from a projected centre.

For the district "ends" format, use district_alliance_truth.py directly
or the original invocation with --bar-marks. District timing files declare
the two ID pass names explicitly.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

import cv2
import numpy as np

import broadcast
import ride_sim
import synth_camera as camera


def project(view, xyz):
    """Invert the actual Cycles polynomial to the middle of the pixels in the cropped view."""
    lens = view["lens"]
    w, h = lens["render_size"]
    ax, ay = lens["pixel_aspect"]
    x, y, cw, ch = lens["crop"]
    assert [cw, ch] == view["size"] and w*ax >= h*ay
    fit = view["fitted"]
    relative = xyz @ camera.rodrigues(fit["rvec"]).T + fit["tvec"]
    radial = np.hypot(*relative[:, :2].T)
    theta = np.arctan2(radial, relative[:, 2])
    scale = w/lens["sensor_width_mm"]
    polynomial = -np.array(lens["fisheye_polynomial"])
    lo = np.zeros(len(theta))
    hi = np.full_like(theta, np.hypot(w, h*ay/ax)/2/scale+0.01)
    def angle(r):
        return np.polynomial.polynomial.polyval(r, polynomial)
    valid = theta <= np.minimum(angle(hi), lens["fisheye_fov_rad"]*.5)
    for _ in range(30):
        mid = (lo+hi)*.5
        test = angle(mid) < theta
        lo = np.where(test, mid, lo)
        hi = np.where(test, hi, mid)
    r = (lo+hi)*.5
    assert np.allclose(angle(r)[valid], theta[valid], atol=1e-7)
    uv = (relative[:, :2] * (scale*r/np.maximum(radial, 1e-12))[:, None] *
          [1, ax/ay] + [(w-1)/2-x, (h-1)/2-y])
    return [p.tolist() if ok else None for p, ok in zip(uv, valid)]


def make_labels(job_dir, render, final, championship_marks=None):
    rd = job_dir/render
    fd = rd/final
    cv2.setNumThreads(1)
    job = json.loads((job_dir/"job.json").read_bytes())
    if championship_marks is not None:
        import broadcast_marks
        if job.get("layout") not in ("cmp2026", "cmp2026_einstein"):
            raise ValueError("Championship marks require a Houston layout")
        _, job["bar_marks"] = broadcast_marks.load(championship_marks,job)
        job["compact_bars"] = True
    legend = json.loads((fd/"masks/index.json").read_bytes())
    truth = json.loads((fd/"truth.json").read_bytes())
    timing = truth["render"]["timing"]
    mask_timing = json.loads((rd/"timing.json").read_bytes())
    guarded = mask_timing.get("object_view_ids", False)
    if guarded:
        assert mask_timing["view_scale"] == 1 and mask_timing["views"] == timing["views"]
        assert [(q["index"], q["blender_frame"]) for q in mask_timing["frames"]] == [
            (q["index"], q["blender_frame"]) for q in timing["frames"]]
    views = job["views"]
    assert [v["name"] for v in views] == timing["views"] and len(views) == 2
    assert timing["view_scale"] == 1 and timing["engine"] == "CYCLES"
    assert len(timing["frames"]) == len(truth["frames"]) == len(legend["frames"]) > 0
    assert truth["match"] == legend["match"] == job["match"]
    assert truth["render"]["full_frame"]["views"] == views
    codes = {}
    for bot in job["robots"]:
        slot = bot["slot"]
        identity = legend["ids"][str(bot["id"])]
        assert identity["slot"] == slot and str(identity["team"]) == str(bot["team"]) == str(truth["teams"][slot])
        color = job["id_colors"][bot["name"]]
        assert all(x in (0, 1) for x in color)
        codes[slot] = (bot["id"], tuple(int(x*255) for x in reversed(color)))
    assert len(codes) == len(set(bgr for _, bgr in codes.values())) == 6
    folder = fd/"alliance"
    folder.mkdir(exist_ok=False)
    out = dict(match=job["match"], simulated=True, ids=legend["ids"], background=0, cameras=views,
               layout=job.get("layout", "ontario"), field_y0=job["camera"].get("screen", {}).get("window_y0",0),
               note="One 8-bit PNG for each camera and job index. Same codes as masks/index.json. "
                    "At shutter centre, through clear field sheets, including held fuel, excluding opaque TV graphics. "
                    "View-local pixels, integer pixel centres, right and bottom exclusive. Add camera place for broadcast. "
                    "bumper_uv projects the point 0.10 m above the chassis origin in the actual polynomial lens. "
                    "It may lie outside the image and is null beyond lens coverage. Empty mask means zero visible pixels. "
                    "Look up x,y,z,yaw and pitch,roll by job index and slot in truth.json.",
               frames=[])
    if any(v.get("aim_ranges") for v in views):
        out["note"] += " For timed ends use the camera in aim_ranges at source_frame for bumper_uv and the visible mask."
    counts = Counter()
    last, occlusion = None, None
    for j, (row, frame, check) in enumerate(zip(truth["frames"], legend["frames"], timing["frames"])):
        i = frame["job_index"]
        src = frame["source_frame"]
        assert i == check["index"] == row["job_index"] and src == job["source_frames"][i] == row["source_frame"]
        assert frame["blender_frame"] == check["blender_frame"] == row["blender_frame"] == job["blender_frames"][i]
        entry = {k: frame[k] for k in ("job_index", "video_frame", "blender_frame", "source_frame")}
        assert frame["video_frame"] == row.get("video_frame")
        if truth.get("video"):
            assert j == frame["video_frame"]
        s = broadcast.state(job, src)
        if s != last:
            occlusion = cv2.compare(np.asarray(broadcast.bars(job, s))[:, :, 3],255,cv2.CMP_EQ)
            last = s
        rs = row["robots"]
        assert {r["slot"]:str(r["team"]) for r in rs} == truth["teams"]
        xyz = np.array([[r["x"],r["y"],r["z"]] + .10*ride_sim.rotation(r["yaw"],r["pitch"],r["roll"])[:,2]
                        for r in rs])
        for v in views:
            name = v["name"]
            assert check["id_"+name+"_s"] > 0
            x0, y0 = v["place"]
            w, h = v["size"]
            x, y, cw, ch = v["lens"]["crop"]
            raw = cv2.imread(str(rd/f"id_{name}_{i:05d}.png"),cv2.IMREAD_UNCHANGED)
            assert raw.dtype == np.uint8 and list(raw.shape[::-1]) == [3]+v["lens"]["render_size"]
            if guarded:
                # Background, tags, fuel and six nonzero team colours exhaust the raster.
                # An unlit or missing shader cannot be confused with the background.
                legal = sum(cv2.countNonZero(cv2.inRange(raw, col, col)) for col in
                            [(64,)*3, (128,)*3, (255,)*3] + [c for _,c in codes.values()])
                if legal != raw.shape[0]*raw.shape[1]:
                    raise ValueError((i, name, "Unexpected pixels in guarded ID pass",
                                      raw.shape[0]*raw.shape[1]-legal))
                counts["validated_raw_pixels"] += legal
            color = raw[y:y+ch, x:x+cw]
            assert (cw,ch)==(w,h) and color.shape == (h,w,3)
            mask = np.zeros((h,w),np.uint8)
            hidden = occlusion[y0:y0+h,x0:x0+w]
            tags = {}
            pixels = 0
            eye = np.array(v["matrix_world"])[:3,3]
            fitted = v["fitted"]
            centres = project(v,xyz)
            if v.get("aim_ranges"):
                import timed_end
                fitted = timed_end.timed_field.select(None, v["aim_ranges"], src)
                color = timed_end.aim(color,v,src,ids=True)
                centres = [pt.tolist() if np.isfinite(pt).all() and ok is not None else None
                           for pt,ok in zip(camera.project(fitted,xyz),centres)]
            for bot, center, uv in zip(rs, xyz, centres):
                slot = bot["slot"]
                code, bgr = codes[slot]
                active = cv2.inRange(color, bgr, bgr)
                before = cv2.countNonZero(active)
                cv2.subtract(active, hidden, dst=active)
                n = cv2.countNonZero(active)
                bounds = None
                if n:
                    a,b,dw,dh = cv2.boundingRect(active)
                    bounds = [a,b,a+dw,b+dh]
                    cv2.add(mask, code, dst=mask, mask=active)
                    counts[name+"_"+slot] += 1
                    # Independent plausibility check using the fitted camera, including cropped robots.
                    # All robot surfaces must lie within ~4 ft of this point. Check all four pixel extrema.
                    ref = camera.project(fitted, [center])[0]
                    limit = 1.6*max(fitted["fx"],fitted["fy"])/np.linalg.norm(center-eye)+5
                    if np.max(abs(np.array(bounds)-np.tile(ref,2))) > limit:
                        raise ValueError((i,name,slot,"ID too far from keyed robot",ref,bounds,limit))
                pixels += n
                tags[slot] = dict(team=bot["team"],id=code,bumper_uv=uv,visible_px=n,box_visible=bounds)
                counts["records"] += 1
                counts["covered_pixels"] += before-n
            filename = f"{name}_{i:05d}.png"
            path = folder/filename
            assert cv2.imwrite(str(path),mask,[cv2.IMWRITE_PNG_COMPRESSION,2])
            saved = cv2.imread(str(path),cv2.IMREAD_UNCHANGED)
            assert np.array_equal(mask, saved) and cv2.countNonZero(saved) == pixels
            assert cv2.countNonZero(cv2.bitwise_and(hidden,saved)) == 0
            entry[name] = dict(file=filename,robots=tags)
            counts["images"] += 1
            counts["visible_px"] += pixels
        out["frames"].append(entry)
        if (j+1)%500 == 0:
            print("Verified both end cameras for", j+1, flush=True)
    assert counts["visible_px"] > 0 and counts["records"] == len(out["frames"])*12
    out["checks"] = dict(counts)
    (folder/"index.json").write_text(json.dumps(out,allow_nan=False,separators=(",",":")))
    print(counts)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--job", type=Path, required=True)
    ap.add_argument("--render", required=True)
    ap.add_argument("--final", default="final")
    ap.add_argument("--bar-marks", type=Path, help="Use district end labels and the local score marks")
    ap.add_argument("--championship-marks",type=Path,help="Use Houston broadcast marks and export registered alliance labels")
    args = ap.parse_args()
    timing = json.loads((args.job / args.render / "timing.json").read_bytes())
    if args.championship_marks:
        make_labels(args.job, args.render, args.final, args.championship_marks)
    elif args.bar_marks or timing.get("view_ids") == ["id_view_red", "id_view_blue"]:
        from district_alliance_truth import export
        export(args.job, args.render, args.final, args.bar_marks)
    else:
        make_labels(args.job, args.render, args.final)
