import sys, numpy as np, cv2
from PIL import Image
EKRAN, CIKIS = sys.argv[1], sys.argv[2]
im = np.asarray(Image.open(EKRAN).convert('RGB'))[195:625, 80:385]
K = 4; im = cv2.resize(im, None, fx=K, fy=K, interpolation=cv2.INTER_CUBIC); h, w = im.shape[:2]
zemin = np.median(np.concatenate([im[:6].reshape(-1, 3), im[-6:].reshape(-1, 3)]), 0)
hali = (np.abs(im.astype(np.float32) - zemin).sum(2) > 28).astype(np.uint8)
n, lb, st, _ = cv2.connectedComponentsWithStats(hali); hali = (lb == 1 + np.argmax(st[1:, 4])).astype(np.uint8)
hali = cv2.morphologyEx(hali, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
cs, _ = cv2.findContours(hali, 0, 1); hali = np.zeros_like(hali); cv2.drawContours(hali, [max(cs, key=cv2.contourArea)], -1, 1, -1)
np.save(f'{CIKIS}/hali.npy', hali)
# kürk: elle süperelips (ekrandan ölçüldü)
cx, cy, ax, by, nn = 630, 870, 352, 602, 2.6
yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
om = ((np.abs((xx - cx) / ax) ** nn + np.abs((yy - cy) / by) ** nn) <= 1).astype(np.uint8)
np.save(f'{CIKIS}/oval.npy', om)
o = im.copy(); cs, _ = cv2.findContours(om, 0, 1); cv2.drawContours(o, cs, -1, (255, 0, 0), 3)
# t haritası
d_o = cv2.distanceTransform((1 - om).astype(np.uint8), cv2.DIST_L2, 5)
d_e = cv2.distanceTransform(hali, cv2.DIST_L2, 5)
t = d_o / np.maximum(d_o + d_e, 1e-3)
for v in (.15, .2, .25, .3, .5, .55, .6):
    cs, _ = cv2.findContours(((t > v) & (hali > 0)).astype(np.uint8), 1, 1)
    cv2.drawContours(o, cs, -1, (0, 255, 0) if v in (.25, .55) else (255, 255, 0), 2)
Image.fromarray(o).resize((w // 2, h // 2)).save(f'{CIKIS}/olc.jpg')
