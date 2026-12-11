"""Ahşap zemindeki yeni Bienca fotoğrafını programdaki kutu kesitine oturtur.
Çıktı: cikis/KOD_ahsap.jpg (delikler ahşap), cikis/KOD_dolu.jpg (delikler programdaki gibi alt katman rengi),
       cikis/KOD_maske.png, olcum satırı (kayma cm)."""
import cv2, numpy as np, sys, json, pathlib
S = pathlib.Path(sys.argv[1])          # bienca_yeni klasörü (giris/, yeni/)
kodlar = sys.argv[2].split(',')
DELIK = {'BNA-002': True}   # ahşap görünen delikleri doldurulacak modeller
(S / 'cikis').mkdir(exist_ok=True)


def zemin_maskesi(n):
    """Halı (dolu, delikler dahil) ve ahşap görünen delikler."""
    lab = cv2.cvtColor(cv2.GaussianBlur(n, (0, 0), 1.5), cv2.COLOR_BGR2LAB).astype(np.float32)
    h, w = n.shape[:2]; k = 30
    serit = np.concatenate([lab[:k].reshape(-1, 3), lab[-k:].reshape(-1, 3), lab[:, :k].reshape(-1, 3), lab[:, -k:].reshape(-1, 3)])
    ort = serit.mean(0); cov = np.cov(serit.T) + np.eye(3) * 4
    ic = np.linalg.inv(cov); d = lab.reshape(-1, 3) - ort
    mah = np.sqrt(np.einsum('ij,jk,ik->i', d, ic, d)).reshape(h, w)
    ahsap = (mah < 4.5).astype(np.uint8)
    hali = 1 - ahsap
    hali = cv2.morphologyEx(hali, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n_, l, st, _ = cv2.connectedComponentsWithStats(hali)
    i = 1 + np.argmax(st[1:, cv2.CC_STAT_AREA]); hali = (l == i).astype(np.uint8)
    # dış hat: dışbükey zarf yerine kapalı hal + içi doldur
    kap = cv2.morphologyEx(hali, cv2.MORPH_CLOSE, np.ones((41, 41), np.uint8))
    cs, _ = cv2.findContours(kap, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=cv2.contourArea)
    dolu = np.zeros_like(hali); cv2.drawContours(dolu, [c], -1, 1, -1)
    dolu = cv2.erode(dolu, np.ones((3, 3), np.uint8))
    delik = (ahsap & dolu)
    delik = cv2.morphologyEx(delik, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    return dolu, delik, mah


def sift_H(o, g, maske=None):
    sift = cv2.SIFT_create(10000)
    k1, d1 = sift.detectAndCompute(cv2.cvtColor(o, cv2.COLOR_BGR2GRAY), None)
    k2, d2 = sift.detectAndCompute(cv2.cvtColor(g, cv2.COLOR_BGR2GRAY), maske)
    m = cv2.BFMatcher().knnMatch(d2, d1, k=2); iyi = [a for a, b in m if a.distance < 0.75 * b.distance]
    p2 = np.float32([k2[a.queryIdx].pt for a in iyi]); p1 = np.float32([k1[a.trainIdx].pt for a in iyi])
    H, ic = cv2.findHomography(p2, p1, cv2.RANSAC, 5.0)
    return H, int(ic.sum()), len(iyi)


def artik(a, b):
    k = 0.5
    a = cv2.cvtColor(cv2.resize(a, None, fx=k, fy=k), cv2.COLOR_BGR2GRAY); b = cv2.cvtColor(cv2.resize(b, None, fx=k, fy=k), cv2.COLOR_BGR2GRAY)
    f = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 4, 25, 4, 7, 1.5, 0); return np.linalg.norm(f, axis=2) / k


for kod in kodlar:
    o = cv2.imread(str(S / 'giris' / f'{kod}.jpg')); n = cv2.imread(str(S / 'yeni' / f'{kod}.jpg'))
    H_, W_ = o.shape[:2]
    dolu, delik, mah = zemin_maskesi(n)
    H, ic, top = sift_H(o, n, None)
    w = cv2.warpPerspective(n, H, (W_, H_), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))
    wk = cv2.warpPerspective(delik.astype(np.float32), H, (W_, H_), flags=cv2.INTER_LINEAR)
    if not DELIK.get(kod): wk[:] = 0
    # halının dış hattı programdaki fotoğraftan (köşeler beyaz zemin)
    hsv = cv2.cvtColor(o, cv2.COLOR_BGR2HSV)
    h0 = ((o.min(axis=2) < 232) | (hsv[:, :, 1] > 30)).astype(np.uint8)
    h0 = cv2.morphologyEx(h0, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    cs, _ = cv2.findContours(h0, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    wd = np.zeros(h0.shape, np.float32); cv2.drawContours(wd, [max(cs, key=cv2.contourArea)], -1, 1.0, -1)
    wd = cv2.erode(wd, np.ones((3, 3), np.uint8))
    # yeni fotoğrafta halının kenarı (ahşap -> halı geçişi) her yanda; dış hat ona göre içe alınır
    lab = cv2.cvtColor(cv2.GaussianBlur(w, (0, 0), 1), cv2.COLOR_BGR2LAB).astype(np.float32)
    band = int(W_ * 0.03); ic_ = {}
    for yan in ('sol', 'sag', 'ust', 'alt'):
        if yan in ('sol', 'sag'):
            sut = lab[int(H_ * .2):int(H_ * .8)].mean(0)            # sütun ortalamaları (W,3)
            pr = sut[:band] if yan == 'sol' else sut[::-1][:band]
        else:
            sat = lab[:, int(W_ * .2):int(W_ * .8)].mean(1)
            pr = sat[:band] if yan == 'ust' else sat[::-1][:band]
        g = np.linalg.norm(pr[2:] - pr[:-2], axis=1)
        ic_[yan] = int(np.argmax(g)) + 1 if g.max() > 12 else 0
    x0, x1, y0, y1 = ic_['sol'], W_ - ic_['sag'], ic_['ust'], H_ - ic_['alt']
    r = int(round(W_ * 0.03))
    kare = np.zeros_like(wd); cv2.rectangle(kare, (x0 + r, y0), (x1 - r, y1), 1, -1); cv2.rectangle(kare, (x0, y0 + r), (x1, y1 - r), 1, -1)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)): cv2.circle(kare, (cx, cy), r, 1, -1, cv2.LINE_AA)
    wd = np.minimum(wd, kare)
    wk *= wd
    mag = artik(o, w); cm = 160 / W_
    # dış: programdaki beyaz zemin (köşelerde) — yumuşak geçiş
    a_dis = cv2.GaussianBlur(wd, (0, 0), 1.0)[..., None]
    ahsap = (w * a_dis + o * (1 - a_dis)).astype(np.uint8)
    # delikler: programdaki alt katman rengi (eski fotoğrafta deliklerin ortanca rengi) + kenarda gölge
    lo = cv2.cvtColor(o, cv2.COLOR_BGR2LAB)
    gri = cv2.cvtColor(o, cv2.COLOR_BGR2GRAY)
    # eski fotoğrafta delik: yeni delik maskesinin aşınmış hali (hizalama payı)
    em = cv2.erode((wk > 0.5).astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)
    renk = np.median(o[em], axis=0) if em.sum() > 500 else np.array([200, 200, 200])
    # ışık: eski deliklerin büyük ölçekte parlaklık değişimi
    taban = np.full_like(o, renk.astype(np.uint8))
    golge = cv2.GaussianBlur(1 - np.clip(wk, 0, 1), (0, 0), W_ / 400)  # şeride yakın = koyu
    taban = (taban.astype(np.float32) * (1 - 0.3 * golge[..., None])).clip(0, 255)
    gurultu = cv2.GaussianBlur(np.random.default_rng(1).normal(0, 3, (H_, W_)).astype(np.float32), (0, 0), 1.2)[..., None]
    taban = (taban + gurultu).clip(0, 255)
    a_d = cv2.GaussianBlur(cv2.dilate(np.clip(wk, 0, 1), np.ones((3, 3), np.uint8)), (0, 0), 0.8)[..., None]
    dolu_r = (ahsap * (1 - a_d) + taban * a_d).astype(np.uint8)
    cv2.imwrite(str(S / 'cikis' / f'{kod}_ahsap.jpg'), ahsap, [cv2.IMWRITE_JPEG_QUALITY, 94])
    cv2.imwrite(str(S / 'cikis' / f'{kod}_dolu.jpg'), dolu_r, [cv2.IMWRITE_JPEG_QUALITY, 94])
    cv2.imwrite(str(S / 'cikis' / f'{kod}_maske.png'), (np.dstack([wd, wk, np.zeros_like(wd)]) * 255).astype(np.uint8))
    print(json.dumps(dict(kod=kod, kenar=ic_, eslesme=top, icerik=ic, delik_orani=round(float(wk.mean()), 3), delik_renk=[int(x) for x in renk],
                          kayma_ort_cm=round(float(np.median(mag)) * cm, 2), kayma_95_cm=round(float(np.percentile(mag, 95)) * cm, 2))))
