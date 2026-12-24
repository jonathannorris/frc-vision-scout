"""ref_tags.py <fit folder> ...: field tags decoded in reference_field.png with several enlargements, contrasts and gammas (the fitter only tries the plain frames). Centres, corners' spread, number of reads."""
import sys, cv2, numpy as np
from collections import defaultdict
p = cv2.aruco.DetectorParameters(); p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX; p.minMarkerPerimeterRate = .005; p.adaptiveThreshWinSizeMax = 63; p.errorCorrectionRate = .6
det = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11), p)
for D in sys.argv[1:]:
    A = defaultdict(list)
    for f in ("reference_field.png", "reference_prematch.png"):
        im = cv2.imread(D + "/" + f)
        if im is None: continue
        g0 = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        for s in (3, 4, 5, 6):
            for it in (cv2.INTER_CUBIC, cv2.INTER_LANCZOS4):
                g = cv2.resize(g0, None, fx=s, fy=s, interpolation=it)
                for k, h in (("plain", g), ("clahe", cv2.createCLAHE(3, (16, 16)).apply(g)), ("dark", (255 * (g / 255.) ** 2.2).astype(np.uint8)), ("light", (255 * (g / 255.) ** .5).astype(np.uint8)), ("sharp", cv2.addWeighted(g, 2.2, cv2.GaussianBlur(g, (0, 0), s * .8), -1.2, 0))):
                    c, ids, _ = det.detectMarkers(h)
                    for i, q in zip([] if ids is None else ids.ravel(), c): A[int(i)].append((q[0] + .5) / s - .5)
    print(D.split("/")[-1], {i: (np.round(np.median(v, 0).mean(0), 1).tolist(), round(float(np.std(v, 0).max()), 2), len(v)) for i, v in sorted(A.items())})
