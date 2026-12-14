# Deri koltuk dokusu: deri (R) ve ahşap kabuk (G) maskesi (renk kartelası yalnız o bölgeyi boyasın)
import cv2, numpy as np, sys
im = cv2.imread(sys.argv[1]); hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV).astype(np.float32)
lab = cv2.cvtColor(im, cv2.COLOR_BGR2LAB).astype(np.float32)
v, s = hsv[..., 2], hsv[..., 1]
renkli = s > 60
odun = (s > 138) & (v > 45)
deri = renkli & (s <= 138) & (v > 20)
k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
def temiz(m):
    m = cv2.morphologyEx(m.astype(np.uint8) * 255, cv2.MORPH_OPEN, k)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, k)
    return cv2.medianBlur(m, 7)
d, o = temiz(deri), temiz(odun)
o = cv2.morphologyEx(o, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))); d = cv2.morphologyEx(d, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))); o[d > 0] = 0
out = np.zeros_like(im); out[..., 2] = d; out[..., 1] = o
cv2.imwrite(sys.argv[2], out)
on = im.copy(); on[d > 0] = (on[d > 0] * .3 + np.array([0, 0, 255]) * .7); on[o > 0] = (on[o > 0] * .3 + np.array([0, 255, 0]) * .7)
cv2.imwrite(sys.argv[3], cv2.resize(on, (700, 700)))
