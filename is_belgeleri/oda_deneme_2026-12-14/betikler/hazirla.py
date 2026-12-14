"""Oda resimlerini hizalar, yeşil yer tutucu halıdan zemin dörtgeni + önde kalan eşya maskesi + gölge haritası çıkarır.
Kullanım: hazirla.py CANVA_KLASORU IS_KLASORU   (b1 yeşil gündüz, b2 halısız gündüz, b3 yeşil akşam, b4 halısız akşam)"""
import sys, json, numpy as np, cv2
C, S = sys.argv[1], sys.argv[2]
oku = lambda a: cv2.imread(f'{C}/{a}.png', cv2.IMREAD_COLOR)
ref = oku('b1'); H, W = ref.shape[:2]
sift = cv2.SIFT_create(6000)
def hizala(im, ad):
    g1 = cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY); g2 = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    # yeşil halı ve onun yerindeki zemin farklı: eşleşmeyi halının dışından al
    m = np.full((H, W), 255, np.uint8)
    hsv = cv2.cvtColor(ref, cv2.COLOR_BGR2HSV); m[cv2.dilate(((hsv[..., 0] > 35) & (hsv[..., 0] < 90) & (hsv[..., 1] > 90)).astype(np.uint8), np.ones((41, 41)))>0] = 0
    k1, d1 = sift.detectAndCompute(g1, m); k2, d2 = sift.detectAndCompute(g2, None)
    es = cv2.BFMatcher().knnMatch(d2, d1, k=2)
    iyi = [a for a, b in es if a.distance < 0.7 * b.distance]
    p2 = np.float32([k2[a.queryIdx].pt for a in iyi]); p1 = np.float32([k1[a.trainIdx].pt for a in iyi])
    Hm, ic = cv2.findHomography(p2, p1, cv2.RANSAC, 2.0)
    hata = np.linalg.norm(cv2.perspectiveTransform(p2[ic.ravel() > 0][None], Hm)[0] - p1[ic.ravel() > 0], axis=1)
    print(ad, 'eşleşme', len(iyi), 'iç', int(ic.sum()), 'hata orta %.2f px' % np.median(hata), 'kayma köşe', np.round(cv2.perspectiveTransform(np.float32([[[0, 0], [W, H]]]), Hm)[0] - [[0, 0], [W, H]], 1).tolist())
    return cv2.warpPerspective(im, Hm, (W, H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
out = {'b1': ref}
for a in ('b2', 'b3', 'b4'):
    out[a] = hizala(oku(a), a)
for a, im in out.items(): cv2.imwrite(f'{S}/{a}.png', im)
def yesil(im):
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    m = ((hsv[..., 0] > 35) & (hsv[..., 0] < 90) & (hsv[..., 1] > 70)).astype(np.uint8) * 255
    return m
for ad, im in (('gun', out['b1']), ('aksam', out['b3'])):
    m = yesil(im)
    n, et, st, _ = cv2.connectedComponentsWithStats(m)
    en = 1 + np.argmax(st[1:, cv2.CC_STAT_AREA]); hali = (et == en).astype(np.uint8) * 255
    hali = cv2.morphologyEx(hali, cv2.MORPH_OPEN, np.ones((5, 5)))
    kont, _ = cv2.findContours(hali, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    hull = cv2.convexHull(max(kont, key=cv2.contourArea))
    for eps in np.linspace(0.005, 0.05, 40):
        ap = cv2.approxPolyDP(hull, eps * cv2.arcLength(hull, True), True)
        if len(ap) == 4: break
    q = ap.reshape(4, 2).astype(float)
    # sıra: uzak-sol, uzak-sağ, yakın-sağ, yakın-sol
    q = q[np.argsort(q[:, 1])]; ust = q[:2][np.argsort(q[:2, 0])]; alt = q[2:][np.argsort(q[2:, 0])[::-1]]
    kose = np.vstack([ust, alt])
    poly = np.zeros((H, W), np.uint8); cv2.fillPoly(poly, [kose.astype(np.int32)], 255)
    onde = cv2.bitwise_and(poly, cv2.bitwise_not(cv2.dilate(hali, np.ones((3, 3)))))
    onde = cv2.morphologyEx(onde, cv2.MORPH_OPEN, np.ones((3, 3)))
    # gölge haritası: yeşilin parlaklığı (eşya altını doldur)
    L = im[..., 1].astype(np.float32)
    dol = cv2.inpaint(im[..., 1], cv2.bitwise_and(poly, cv2.bitwise_not(hali)) | cv2.erode(cv2.bitwise_not(poly), np.ones((1, 1))) * 0, 9, cv2.INPAINT_TELEA).astype(np.float32)
    cv2.imwrite(f'{S}/onde_{ad}.png', onde); cv2.imwrite(f'{S}/hali_{ad}.png', hali)
    np.save(f'{S}/isik_{ad}.npy', dol)
    json.dump(kose.tolist(), open(f'{S}/kose_{ad}.json', 'w'))
    print(ad, 'köşeler', np.round(kose).astype(int).tolist(), 'önde kalan px', int((onde > 0).sum()))
    d = im.copy(); cv2.polylines(d, [kose.astype(np.int32)], True, (0, 0, 255), 3); d[onde > 0] = (255, 0, 255)
    cv2.imwrite(f'{S}/kontrol_{ad}.jpg', cv2.resize(d, (W // 3, H // 3)))
