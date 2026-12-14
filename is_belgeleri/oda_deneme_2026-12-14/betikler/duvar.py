"""Duvar maskesi: Canva'nın 'duvarları adaçayı yeşiline boya' resmi (b5) ile aslı (b1) arasındaki renk farkından.
Kullanım: duvar.py CANVA_KLASORU IS_KLASORU"""
import sys, numpy as np, cv2
C, S = sys.argv[1], sys.argv[2]
ref = cv2.imread(f'{S}/b1.png'); H, W = ref.shape[:2]; im = cv2.imread(f'{C}/b5.png')
sift = cv2.SIFT_create(6000)
k1, d1 = sift.detectAndCompute(cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY), None)
k2, d2 = sift.detectAndCompute(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), None)
es = [a for a, c in cv2.BFMatcher().knnMatch(d2, d1, k=2) if a.distance < 0.7 * c.distance]
p2 = np.float32([k2[a.queryIdx].pt for a in es]); p1 = np.float32([k1[a.trainIdx].pt for a in es])
Hm, ic = cv2.findHomography(p2, p1, cv2.RANSAC, 2.0); print('eşleşme', len(es), 'iç', int(ic.sum()))
b5 = cv2.warpPerspective(im, Hm, (W, H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE); cv2.imwrite(f'{S}/b5.png', b5)
la = cv2.cvtColor(cv2.GaussianBlur(ref, (0, 0), 2), cv2.COLOR_BGR2LAB).astype(np.float32)
lb = cv2.cvtColor(cv2.GaussianBlur(b5, (0, 0), 2), cv2.COLOR_BGR2LAB).astype(np.float32)
fark = np.linalg.norm(la[..., 1:] - lb[..., 1:], axis=2)
guvenli = (fark > 7).astype(np.uint8) * 255
guvenli[int(H * 0.56):] = 0
ham = cv2.cvtColor(ref, cv2.COLOR_BGR2LAB).astype(np.float32)
med = np.median(ham[guvenli > 0], axis=0); print('duvar rengi Lab', med)
renkce = np.linalg.norm(ham[..., 1:] - med[1:], axis=2) < 10  # renk tonu duvar gibi (yaprak, saksı değil)
kapali = cv2.morphologyEx(guvenli, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (45, 45)))
m = ((kapali > 0) & (fark > 2.5) & renkce).astype(np.uint8) * 255
m[int(H * 0.56):] = 0
m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5))); m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7)))
n, et, st, _ = cv2.connectedComponentsWithStats(m)
for i in range(1, n):
    if st[i, cv2.CC_STAT_AREA] < 4000: m[et == i] = 0
# kenarı aslın kenarına yapıştır (yönlendirmeli süzgeç yerine: renk yakınlığıyla 1 kat aşındır/büyüt)
cv2.imwrite(f'{S}/duvar.png', cv2.GaussianBlur(m, (0, 0), 1.3))
d = ref.copy(); d[m > 0] = (d[m > 0] * 0.4 + np.array([200, 0, 200]) * 0.6).astype(np.uint8)
cv2.imwrite(f'{S}/kontrol_duvar.jpg', cv2.resize(d, (W // 3, H // 3)))
