"""Renk kodlu Canva resminden (b8) ve mor zeminli resimden (b9) her bölgenin maskesi.
Kullanım: maskeler.py CANVA_KLASORU IS_KLASORU"""
import sys, numpy as np, cv2
C, S = sys.argv[1:3]
ref = cv2.imread(f'{S}/b2.png'); H, W = ref.shape[:2]
sift = cv2.SIFT_create(8000)
k1, d1 = sift.detectAndCompute(cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY), None)
def oturt(a):
    im = cv2.imread(f'{C}/{a}.png'); k2, d2 = sift.detectAndCompute(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), None)
    es = [x for x, y in cv2.BFMatcher().knnMatch(d2, d1, k=2) if x.distance < 0.72 * y.distance]
    p2 = np.float32([k2[x.queryIdx].pt for x in es]); p1 = np.float32([k1[x.trainIdx].pt for x in es])
    Hm, ic = cv2.findHomography(p2, p1, cv2.RANSAC, 2.5)
    i = ic.ravel() > 0; h = np.linalg.norm(cv2.perspectiveTransform(p2[i][None], Hm)[0] - p1[i], axis=1)
    print(a, 'iç', int(i.sum()), 'hata %.2f' % np.median(h))
    o = cv2.warpPerspective(im, Hm, (W, H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE); cv2.imwrite(f'{S}/{a}.png', o); return o
b8, b9 = oturt('b8'), oturt('b9')
lab0 = cv2.cvtColor(cv2.GaussianBlur(ref, (0, 0), 1.5), cv2.COLOR_BGR2LAB).astype(np.float32)
def maske(im, hmin, hmax, smin=110, ad=''):
    hsv = cv2.cvtColor(cv2.GaussianBlur(im, (0, 0), 1.5), cv2.COLOR_BGR2HSV)
    h = hsv[..., 0].astype(int)
    tut = (h >= hmin) & (h <= hmax) if hmin <= hmax else ((h >= hmin) | (h <= hmax))
    lab = cv2.cvtColor(cv2.GaussianBlur(im, (0, 0), 1.5), cv2.COLOR_BGR2LAB).astype(np.float32)
    fark = np.linalg.norm(lab[..., 1:] - lab0[..., 1:], axis=2)
    m = (tut & (hsv[..., 1] > smin) & (fark > 25)).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5))); m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9)))
    n, et, st, _ = cv2.connectedComponentsWithStats(m)
    if n > 1:
        buyuk = st[1:, cv2.CC_STAT_AREA].max()
        for i in range(1, n):
            if st[i, cv2.CC_STAT_AREA] < max(1500, buyuk * 0.04): m[et == i] = 0
    # delikleri doldur
    k, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); d = np.zeros_like(m); cv2.drawContours(d, k, -1, 255, -1)
    print(ad, 'px', int((d > 0).sum()))
    return d
B = {
    'kanepe': maske(b8, 170, 8, ad='kanepe'),      # kırmızı
    'yastik': maske(b8, 105, 125, ad='yastik'),    # mavi
    'koltuk_kumas': maske(b8, 22, 34, ad='koltuk_kumas'),  # sarı
    'perde': maske(b8, 140, 168, ad='perde'),      # pembe
    'saksi': maske(b8, 85, 100, ad='saksi'),       # camgöbeği
    'abajur': maske(b8, 9, 20, ad='abajur'),       # turuncu
    'zemin': maske(b9, 125, 150, smin=60, ad='zemin'),  # mor
}
B['kanepe'] = cv2.bitwise_and(B['kanepe'], cv2.bitwise_not(B['yastik']))
for a, m in B.items(): cv2.imwrite(f'{S}/m_{a}.png', m)
renk = {'kanepe': (0, 0, 255), 'yastik': (255, 0, 0), 'koltuk_kumas': (0, 220, 255), 'perde': (255, 0, 255), 'saksi': (255, 255, 0), 'abajur': (0, 128, 255), 'zemin': (200, 60, 140)}
d = ref.copy().astype(np.float32)
for a, m in B.items(): d[m > 0] = d[m > 0] * 0.45 + np.float32(renk[a]) * 0.55
cv2.imwrite(f'{S}/kontrol_maske.jpg', cv2.resize(d.astype(np.uint8), (W // 3, H // 3)))
