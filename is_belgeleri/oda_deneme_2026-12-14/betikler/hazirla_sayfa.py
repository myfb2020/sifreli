"""Deneme sayfasının dosyaları: boş oda (gündüz/akşam), taşınacak eşyalar (kesik PNG + boyanacak parça maskesi),
bölge maskeleri (duvar, zemin, kanepe, yastık, perde), zemin homografisi, ışık haritaları.
Kullanım: hazirla_sayfa.py CANVA_KLASORU IS_KLASORU SAYFA_KLASORU"""
import sys, json, numpy as np, cv2
C, S, O = sys.argv[1:4]
b2 = cv2.imread(f'{S}/b2.png'); b4 = cv2.imread(f'{S}/b4.png'); H, W = b2.shape[:2]
OL = 1200 / W; OW, OH = 1200, round(H * OL)
kucult = lambda im, i=cv2.INTER_AREA: cv2.resize(im, (OW, OH), interpolation=i)
sift = cv2.SIFT_create(8000)
k1, d1 = sift.detectAndCompute(cv2.cvtColor(b2, cv2.COLOR_BGR2GRAY), None)
def oturt(yol):
    im = cv2.imread(yol); k2, d2 = sift.detectAndCompute(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), None)
    es = [x for x, y in cv2.BFMatcher().knnMatch(d2, d1, k=2) if x.distance < 0.72 * y.distance]
    p2 = np.float32([k2[x.queryIdx].pt for x in es]); p1 = np.float32([k1[x.trainIdx].pt for x in es])
    Hm, ic = cv2.findHomography(p2, p1, cv2.RANSAC, 2.5)
    i = ic.ravel() > 0; h = np.linalg.norm(cv2.perspectiveTransform(p2[i][None], Hm)[0] - p1[i], axis=1)
    print(yol.rsplit('/', 1)[1], 'iç', int(i.sum()), 'hata %.2f' % np.median(h))
    return cv2.warpPerspective(im, Hm, (W, H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
M = {a: cv2.imread(f'{S}/m_{a}.png', 0) for a in ('kanepe', 'yastik', 'koltuk_kumas', 'perde', 'saksi', 'abajur', 'zemin')}
def alti_doldur(m):
    ys, xs = np.where(m > 0); x0, x1 = xs.min(), xs.max()
    dip = np.array([ys[xs == x].max() if (xs == x).any() else 0 for x in range(x0, x1 + 1)])
    hedef = int(np.percentile(dip[dip > 0], 80))
    for i, x in enumerate(range(x0 + 20, x1 - 20)):
        sutun = np.where(m[:, x] > 0)[0]
        if len(sutun) and sutun.max() < hedef: m[sutun.max():hedef + 1, x] = 255
    return m
M['kanepe'] = alti_doldur(M['kanepe'])
duvar = cv2.imread(f'{S}/duvar.png', 0)
lab = lambda im: cv2.cvtColor(cv2.GaussianBlur(im, (0, 0), 1.2), cv2.COLOR_BGR2LAB).astype(np.float32)
L2 = lab(b2)
b10 = oturt(f'{C}/b10.png'); cv2.imwrite(f'{S}/b10.png', b10)
def renk_maske(im, hmin, hmax, smin=110):
    hsv = cv2.cvtColor(cv2.GaussianBlur(im, (0, 0), 1.2), cv2.COLOR_BGR2HSV); h = hsv[..., 0].astype(int)
    tut = (h >= hmin) & (h <= hmax) if hmin <= hmax else ((h >= hmin) | (h <= hmax))
    fark = np.linalg.norm(lab(im)[..., 1:] - L2[..., 1:], axis=2)
    m = (tut & (hsv[..., 1] > smin) & (fark > 22)).astype(np.uint8) * 255
    return cv2.morphologyEx(cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3))), cv2.MORPH_CLOSE, np.ones((5, 5)))
R = {'sehpa': renk_maske(b10, 45, 80), 'koltuk_ahsap': renk_maske(b10, 100, 125), 'lamba_ayak': renk_maske(b10, 170, 8), 'yaprak': renk_maske(b10, 140, 168)}
for k, v in R.items(): print(k, int((v > 0).sum()))
def temizle(m, en_az=0.03):
    n, et, st, _ = cv2.connectedComponentsWithStats(m)
    if n > 1:
        en = st[1:, cv2.CC_STAT_AREA].max()
        for i in range(1, n):
            if st[i, cv2.CC_STAT_AREA] < en * en_az: m[et == i] = 0
    return m
NESNE = {  # ad: (nesne maskesi, boyanacak parça)
    'sehpa': (temizle(R['sehpa'].copy()), None),
    'koltuk': (temizle(R['koltuk_ahsap'] | M['koltuk_kumas'], 0.01), 'koltuk_kumas'),
    'bitki': (temizle(R['yaprak'] | M['saksi'], 0.005), 'saksi'),
    'lamba': (temizle(R['lamba_ayak'] | M['abajur'], 0.01), 'abajur'),
}
YAMA = {'r_sehpa2': ['sehpa'], 'r_sag': ['koltuk', 'lamba'], 'r_bitki': ['bitki']}  # temiz arka plan resmi: içinden kaldırılan nesneler
# eşyanın TAM görüntüsü: öbür eşyanın kaldırıldığı resimden (koltuk lambadersiz, lambader koltuksuz) + boş hâliyle farkı
TAM = {'koltuk': ('r_lamba', 'r_sag'), 'lamba': ('r_koltuk', 'r_sag'), 'bitki': (None, 'r_bitki'), 'sehpa': (None, 'r_sehpa2')}
_oturmus = {}
def oturmus(ad):
    if ad not in _oturmus: _oturmus[ad] = b2 if ad is None else oturt(f'{C}/{ad}.png')
    return _oturmus[ad]
kaynaklar = {}
for ad, (kay, bos) in TAM.items():
    k, bo = oturmus(kay), oturmus(bos); Lk, Lb = lab(k), lab(bo)
    dE = np.linalg.norm(Lk - Lb, axis=2); dab = np.linalg.norm(Lk[..., 1:] - Lb[..., 1:], axis=2)
    golge = (Lk[..., 0] < Lb[..., 0]) & ((Lb[..., 0] - Lk[..., 0]) < 0.45 * Lb[..., 0]) & (dab < 7)
    m0 = NESNE[ad][0]
    yakin = cv2.dilate(m0, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (61, 61)))
    fm = (((dE > 14) & ~golge & (yakin > 0)).astype(np.uint8) * 255) | m0
    fm = cv2.morphologyEx(fm, cv2.MORPH_OPEN, np.ones((3, 3))); fm = cv2.morphologyEx(fm, cv2.MORPH_CLOSE, np.ones((5, 5)))
    # küçük delikleri kapat (bacak arası gibi büyük boşluklar kalır)
    ters = cv2.bitwise_not(fm); n, et, st, _ = cv2.connectedComponentsWithStats(ters)
    for i in range(1, n):
        if st[i, cv2.CC_STAT_AREA] < (0 if ad == 'bitki' else 1800): fm[et == i] = 255  # yaprak arası boş kalsın
    # renk maskesine değmeyen parçaları at (yer, gölge kırıntısı)
    fm = cv2.morphologyEx(fm, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))) | m0
    n, et, st, _ = cv2.connectedComponentsWithStats(fm)
    for i in range(1, n):
        p = et == i
        if (m0[p] > 0).mean() < 0.3: fm[p] = 0
    print(ad, 'tam maske px', int((fm > 0).sum()), 'renk maskesi px', int((m0 > 0).sum()))
    NESNE[ad] = (fm, NESNE[ad][1]); kaynaklar[ad] = k
nesneler = {}
for ad, (m, ek) in NESNE.items():
    ys, xs = np.where(m > 0); dip = ys.max(); alt = xs[ys > dip - (dip - ys.min()) * 0.04]
    nesneler[ad] = {'maske': m, 'kutu': (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1), 'capa': (float(np.median(alt)), float(dip)), 'ek': ek}
    print(ad, 'px', len(xs), 'kutu', nesneler[ad]['kutu'])
plaka = b2.astype(np.float32).copy(); bos_maske = np.zeros((H, W), np.uint8); alanlar = {}
for dos, adlar in YAMA.items():
    r = oturt(f'{C}/{dos}.png'); Lr = lab(r)
    m = np.zeros((H, W), np.uint8)
    for ad in adlar: m |= nesneler[ad]['maske']
    hull = np.zeros((H, W), np.uint8)
    for ad in adlar:
        h = cv2.convexHull(np.column_stack(np.where(nesneler[ad]['maske'] > 0)[::-1]).astype(np.int32)); cv2.fillPoly(hull, [h], 255)
    yakin = cv2.dilate(hull, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (161, 161)))
    dE = np.linalg.norm(L2 - Lr, axis=2)
    alan = cv2.dilate(m, np.ones((21, 21))) | (((dE > 5) & (yakin > 0)).astype(np.uint8) * 255)
    alan = cv2.morphologyEx(alan, cv2.MORPH_CLOSE, np.ones((31, 31))); alan = cv2.dilate(alan, np.ones((11, 11)))
    halka = (cv2.dilate(alan, np.ones((41, 41))) > 0) & (alan == 0)
    oran = b2[halka].astype(np.float32).mean(0) / np.maximum(r[halka].astype(np.float32).mean(0), 1)
    a = cv2.GaussianBlur(alan.astype(np.float32) / 255, (0, 0), 5)[..., None]
    plaka = plaka * (1 - a) + np.clip(r.astype(np.float32) * oran, 0, 255) * a; bos_maske |= alan; alanlar[dos] = alan
    print(dos, 'renk oranı', np.round(oran, 3), 'alan px', int((alan > 0).sum()))
plaka = np.clip(plaka, 0, 255).astype(np.uint8)
cv2.imwrite(f'{S}/plaka_gun.png', plaka)
# akşam: b4, nesne yerleri gündüz yamasının ışık oranıyla
def bulanik_oran(a, b, gecerli, s=30):
    g = gecerli.astype(np.float32); gb = np.maximum(cv2.GaussianBlur(g, (0, 0), s), 1e-3)[..., None]
    na = cv2.GaussianBlur(a.astype(np.float32) * g[..., None], (0, 0), s) / gb; nb = cv2.GaussianBlur(b.astype(np.float32) * g[..., None], (0, 0), s) / gb
    return na / np.maximum(nb, 1)
def oran_haritasi(a, b, gecerli):
    k = 8; aw, ah = W // k, H // k
    ak = cv2.resize(a, (aw, ah), interpolation=cv2.INTER_AREA).astype(np.float32); bk = cv2.resize(b, (aw, ah), interpolation=cv2.INTER_AREA).astype(np.float32)
    g = cv2.resize(gecerli.astype(np.float32), (aw, ah), interpolation=cv2.INTER_AREA); g = (g > 0.99).astype(np.float32)
    o = ak / np.maximum(bk, 1)
    for s in (3, 8, 20, 50):
        gb = cv2.GaussianBlur(g, (0, 0), s); ob = cv2.GaussianBlur(o * g[..., None], (0, 0), s) / np.maximum(gb, 1e-6)[..., None]
        o = np.where(g[..., None] > 0, o, ob); g = np.maximum(g, (gb > 0.02).astype(np.float32))
    o = cv2.GaussianBlur(o, (0, 0), 2)
    return np.clip(cv2.resize(o, (W, H), interpolation=cv2.INTER_CUBIC), 0.05, 2)
pencere = (b4[..., 0].astype(int) > b4[..., 2].astype(int) + 12)  # akşam camı (mavi)
gecerli = (cv2.dilate(bos_maske, np.ones((31, 31))) == 0) & ~cv2.dilate(pencere.astype(np.uint8), np.ones((15, 15))).astype(bool)
oran_ak = oran_haritasi(b4, b2, gecerli)
# akşam: aynı nesneler akşam resminden kaldırılmış hâllerle (akşam resmine oturtulur)
clahe = cv2.createCLAHE(3.0, (8, 8)); g4 = clahe.apply(cv2.cvtColor(b4, cv2.COLOR_BGR2GRAY)); k4, d4 = sift.detectAndCompute(g4, None)
plaka_ak = b4.astype(np.float32).copy()
for dos, gdos in (('ra_sehpa', 'r_sehpa2'), ('ra_sag', 'r_sag'), ('ra_bitki', 'r_bitki')):
    im = cv2.imread(f'{C}/{dos}.png'); k2, d2 = sift.detectAndCompute(clahe.apply(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)), None)
    es = [x for x, y in cv2.BFMatcher().knnMatch(d2, d4, k=2) if x.distance < 0.72 * y.distance]
    p2 = np.float32([k2[x.queryIdx].pt for x in es]); p1 = np.float32([k4[x.trainIdx].pt for x in es])
    Hm, ic = cv2.findHomography(p2, p1, cv2.RANSAC, 2.5); print(dos, 'iç', int(ic.sum()))
    r = cv2.warpPerspective(im, Hm, (W, H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
    alan = cv2.dilate(alanlar[gdos], cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (41, 41)))
    halka = (cv2.dilate(alan, np.ones((41, 41))) > 0) & (alan == 0)
    oran = b4[halka].astype(np.float32).mean(0) / np.maximum(r[halka].astype(np.float32).mean(0), 1)
    a = cv2.GaussianBlur(alan.astype(np.float32) / 255, (0, 0), 6)[..., None]
    plaka_ak = plaka_ak * (1 - a) + np.clip(r * oran, 0, 255) * a
plaka_ak = np.clip(plaka_ak, 0, 255).astype(np.uint8)
cv2.imwrite(f'{S}/plaka_aksam.png', plaka_ak)
cv2.imwrite(f'{O}/oda_gun.jpg', kucult(plaka), [cv2.IMWRITE_JPEG_QUALITY, 88])
cv2.imwrite(f'{O}/oda_aksam.jpg', kucult(plaka_ak), [cv2.IMWRITE_JPEG_QUALITY, 88])
# bölge maskeleri (boş odada): duvarın nesne arkasında kalan yerleri de
Lp = lab(plaka); med = np.median(Lp[duvar > 200], axis=0)
duvar2 = duvar.copy(); arka = (cv2.dilate(bos_maske, np.ones((15, 15))) > 0) & (np.linalg.norm((Lp - med)[..., 1:], axis=2) < 9) & (np.abs(Lp[..., 0] - med[0]) < 40) & (M['zemin'] == 0)
duvar2[arka & (np.arange(H)[:, None] < 1330)] = 255
duvar2 = cv2.morphologyEx(duvar2, cv2.MORPH_CLOSE, np.ones((9, 9)))
duvar2[cv2.dilate(M['kanepe'] | M['yastik'] | M['perde'], np.ones((7, 7))) > 0] = 0  # duvar kanepeye/perdeye taşmasın
zemin2 = M['zemin'].copy(); zemin2[(bos_maske > 0) & (np.arange(H)[:, None] > 1250) & (duvar2 == 0)] = 255
zemin2 = cv2.morphologyEx(zemin2, cv2.MORPH_CLOSE, np.ones((9, 9)))
bolge = {'duvar': duvar2, 'zemin': zemin2, 'kanepe': M['kanepe'], 'yastik': M['yastik'], 'perde': M['perde']}
for b, m in bolge.items(): cv2.imwrite(f'{O}/m_{b}.png', kucult(cv2.GaussianBlur(m, (0, 0), 1.0)))
# zemin homografisi: yeşil yer tutucu halı = 300 × 200 cm
kose = np.float32(json.load(open(f'{S}/kose_gun.json'))) * OL
Hf = cv2.getPerspectiveTransform(np.float32([[0, 0], [300, 0], [300, 200], [0, 200]]), kose)
# taşınabilir alan: zemin (nesne yerleri dahil), kanepe/perde değil
serbest = ((zemin2 > 0) & (M['kanepe'] == 0) & (M['perde'] == 0)).astype(np.uint8) * 255
serbest = cv2.erode(serbest, np.ones((9, 9)))
cv2.imwrite(f'{O}/serbest.png', cv2.resize(serbest, (300, round(300 * H / W)), interpolation=cv2.INTER_AREA))
# ışık haritası (halı için): boş odanın bulanık rengi / gündüz zeminin ortancası
zg = (zemin2 > 0) & (bos_maske == 0)
ref_renk = np.median(plaka[zg].astype(np.float32), axis=0)
for z, p in (('gun', plaka), ('aksam', plaka_ak)):
    isik = cv2.GaussianBlur(p.astype(np.float32), (0, 0), 14 if z == 'gun' else 40) / ref_renk
    if z == 'aksam':
        lum = isik.mean(2, keepdims=True); ton = (isik / np.maximum(lum, 1e-3)) ** 0.55; isik = np.minimum(lum, 0.8) * ton
    isik = np.minimum(isik * 0.95, 1.0)
    isik = cv2.resize(np.clip(isik * 255, 0, 255).astype(np.uint8), (OW // 2, OH // 2), interpolation=cv2.INTER_AREA)
    cv2.imwrite(f'{O}/isik_{z}.jpg', isik, [cv2.IMWRITE_JPEG_QUALITY, 90])
# nesneler: kesik PNG gündüz + akşam (akşamı gündüz × akşam ışık oranı, yerinde)
oran_ak_n = oran_haritasi(b4, b2, ~pencere)
bilgi = {'W': OW, 'H': OH, 'Hf': Hf.tolist(), 'nesneler': []}
ADLAR = {'sehpa': 'Sehpa', 'koltuk': 'Koltuk', 'bitki': 'Bitki', 'lamba': 'Lambader'}
PARCA = {'koltuk_kumas': 'Koltuk kumaşı', 'saksi': 'Saksı', 'abajur': 'Abajur'}
for ad, n in nesneler.items():
    x0, y0, x1, y1 = n['kutu']; x0 -= 4; y0 -= 4; x1 += 4; y1 += 4
    alfa = cv2.GaussianBlur(cv2.erode(n['maske'], np.ones((3, 3))), (0, 0), 0.9)[y0:y1, x0:x1]  # kenarda eski arka plan kalmasın
    kk = kaynaklar[ad].astype(np.float32)
    for z, kaynak in (('gun', kk), ('aksam', np.clip(kk * oran_ak_n, 0, 255))):
        rgba = np.dstack([kaynak[y0:y1, x0:x1].astype(np.uint8), alfa])
        k = cv2.resize(rgba, (round((x1 - x0) * OL), round((y1 - y0) * OL)), interpolation=cv2.INTER_AREA)
        cv2.imwrite(f'{O}/n_{ad}_{z}.png', k)
    parca = {}
    if n['ek']:
        pm = cv2.resize(M[n['ek']][y0:y1, x0:x1], (round((x1 - x0) * OL), round((y1 - y0) * OL)), interpolation=cv2.INTER_AREA)
        cv2.imwrite(f'{O}/n_{ad}_parca.png', pm); parca = {'ad': PARCA[n['ek']], 'dosya': f'n_{ad}_parca.png'}
    bilgi['nesneler'].append({'id': ad, 'ad': ADLAR[ad], 'x': x0 * OL, 'y': y0 * OL, 'w': round((x1 - x0) * OL), 'h': round((y1 - y0) * OL),
                              'capa': [n['capa'][0] * OL, n['capa'][1] * OL], 'parca': parca, 'sabit': ad == 'koltuk'})
json.dump(bilgi, open(f'{O}/oda.json', 'w'), ensure_ascii=False, indent=1)
d = plaka.copy(); 
for ad, n in nesneler.items(): d[n['maske'] > 0] = (d[n['maske'] > 0] * 0.4 + np.array([255, 0, 255]) * 0.6).astype(np.uint8)
cv2.imwrite(f'{S}/kontrol_nesne.jpg', np.hstack([cv2.resize(d, (W // 3, H // 3)), cv2.resize(plaka, (W // 3, H // 3)), cv2.resize(plaka_ak, (W // 3, H // 3))]))
print('tamam', OW, OH)
