"""Dev helper: write a zoomed crop of an image with a labelled full-frame pixel grid (for picking landmarks)."""
import sys
import cv2


def grid_crop(src, dst, x0, y0, x1, y1, scale=3, step=10, label_every=50):
    img = cv2.imread(str(src))
    c = img[y0:y1, x0:x1]
    c = cv2.resize(c, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    for x in range((x0 // step + 1) * step, x1, step):
        X = int((x - x0 + 0.5) * scale)
        major = x % label_every == 0
        cv2.line(c, (X, 0), (X, c.shape[0]), (0, 255, 255) if major else (0, 140, 140), 1)
        if major:
            cv2.putText(c, str(x), (X + 2, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)
    for y in range((y0 // step + 1) * step, y1, step):
        Y = int((y - y0 + 0.5) * scale)
        major = y % label_every == 0
        cv2.line(c, (0, Y), (c.shape[1], Y), (255, 0, 255) if major else (140, 0, 140), 1)
        if major:
            cv2.putText(c, str(y), (2, Y - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 0, 255), 1)
    cv2.imwrite(str(dst), c)


if __name__ == "__main__":
    a = sys.argv
    grid_crop(a[1], a[2], *map(int, a[3:7]), *(map(int, a[7:]) if len(a) > 7 else []))
