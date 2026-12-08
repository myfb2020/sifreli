"""Canva klibindeki yapay zekâ halısının yerine gerçek katalog fotoğrafımızı koyar.
Kullanım: python canva_hali_koy.py KARE_KLASORU FOTO.jpg t1.json t2.json CIKTI_KLASORU
t1/t2: hali_takip.py çıktıları (köşe sırası: foto sol üst, sağ üst, sağ alt, sol alt)."""
import sys, json, glob, os
import numpy as np, cv2
kl, foto, j1, j2, cik = sys.argv[1:6]
os.makedirs(cik, exist_ok=True)
F = cv2.imread(foto)
G = cv2.cvtColor(F, cv2.COLOR_BGR2GRAY).astype(float)
u, a_, l, r = 0, G.shape[0], 0, G.shape[1]   # fotoğraf kenarındaki açık gölge şeridini kes
while G[u, l:r].mean() > 110: u += 1
while G[a_ - 1, l:r].mean() > 110: a_ -= 1
while G[u:a_, l].mean() > 110: l += 1
while G[u:a_, r - 1].mean() > 110: r -= 1
F = F[u + 1:a_ - 1, l + 1:r - 1].copy()
fz = cv2.cvtColor(F, cv2.COLOR_BGR2HSV)  # yuvarlak köşedeki açık zemin: halının kenar rengi (yapay zekâ halısı köşede görünmesin)
F[(fz[..., 1] < 25) & (fz[..., 2] > 200)] = (28, 32, 40)
if os.environ.get('DONDUR') == '1': F = cv2.rotate(F, cv2.ROTATE_90_CLOCKWISE)  # halı yatay (uzun kenar kanepeye paralel)
h, w = F.shape[:2]
KAYNAK = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
kose = {}
for j in (j1, j2):
    d = json.load(open(j))
    for i, q in enumerate(d['koseler']): kose[d['bas'] + i] = np.float32(q)
kareler = sorted(glob.glob(kl + '/*.png'))
MASA = {}  # isteğe bağlı: masa_takip.py çıktıları (MASA=a.json,b.json)
for mj in filter(None, os.environ.get('MASA', '').split(',')):
    MASA.update({int(k): v for k, v in json.load(open(mj)).items()})
KESME = json.load(open(j2))['bas']  # 2. çekim (üstten) başlangıcı
def engel(im, mk, q, ustten):
    """halının önündeki şeyler: ceviz masa/koltuk ayağı, krem kumaş, vazo"""
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    hh, s, v = hsv[..., 0].astype(int), hsv[..., 1].astype(int), hsv[..., 2].astype(int)
    ceviz = (s > 122) & (hh < 25) & (v > 85)
    krem = (s < 60) & (v > 205)
    m = ((ceviz | krem) & (mk > 0)).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    n, et, ist, _ = cv2.connectedComponentsWithStats(m)
    t = np.zeros_like(m)
    sinir = q[:, 1].min() + 0.35 * (q[:, 1].max() - q[:, 1].min())
    for k in range(1, n):
        if os.environ.get('KENAR') == '1':  # yalnız halının kenarından taşan şeyler (koltuk); halı içindeki renk lekeleri değil
            if ist[k, cv2.CC_STAT_AREA] > 600 and ((et == k) & (mk == 0)).sum() > 300: t[et == k] = 255
            continue
        if ist[k, cv2.CC_STAT_AREA] > 600 and ist[k, cv2.CC_STAT_TOP] < sinir:  # masa/koltuk halının arka yarısında
            if ustten and os.environ.get('ZARF', '1') == '1' and ist[k, cv2.CC_STAT_AREA] > 15000:  # üstten çekimde masa: dışbükey zarf (üstündeki gölgeler dahil)
                ys, xs = np.nonzero(et == k)
                cv2.fillConvexPoly(t, cv2.convexHull(np.stack([xs, ys], 1).astype(np.int32)), 255)
            else: t[et == k] = 255
    # içi dolu (masa üstündeki kitap/vazo)
    kont, _ = cv2.findContours(t, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(t, kont, -1, 255, -1)
    for c in MASA.get(NO, []):
        c = np.float32(c); gen, yuk = np.ptp(c[:, 0]), np.ptp(c[:, 1])
        p = np.zeros_like(t); cv2.fillPoly(p, [np.round(c).astype(np.int32)], 255, cv2.LINE_AA)
        if yuk > 3 * gen:  # masa ayağı: izleme kayabilir, çokgen içinde yalnız koyu ahşap pikseller
            p = cv2.dilate(cv2.dilate(p, np.ones((9, 9), np.uint8)) & (((v < 125) & (s > 70)) * 255).astype(np.uint8), np.ones((3, 3), np.uint8))
        t = np.maximum(t, p)
    return cv2.GaussianBlur(t, (5, 5), 1.2).astype(np.float32) / 255
onceki = None
for n, yol in enumerate(kareler, 1):
    NO = n
    im = cv2.imread(yol)
    if n not in kose:  # kesmedeki karışık kare: bir önceki
        cv2.imwrite(f'{cik}/{n:03d}.png', onceki); continue
    q = kose[n]; q = q.mean(0) + (q - q.mean(0)) * 1.02   # yapay zekâ halısının kenarı görünmesin
    kose[n] = q
    Hm = cv2.getPerspectiveTransform(KAYNAK, q)
    H_, W_ = im.shape[:2]
    yeni = cv2.warpPerspective(F, Hm, (W_, H_), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    mk = np.zeros((H_, W_), np.uint8); cv2.fillConvexPoly(mk, np.round(kose[n]).astype(np.int32), 255, cv2.LINE_AA)
    a = cv2.GaussianBlur(mk, (3, 3), 0.8).astype(np.float32) / 255
    e = engel(im, mk, q, n >= KESME)
    # ışık: yapay zekâ halısının iri ölçekli aydınlığı (masa gölgesi, güneş) — desen etkisi büyük bulanıklıkla silinir
    L = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32)
    ic = (mk > 0) & (e < 0.1)
    if ic.sum() > 500:
        Ls = cv2.GaussianBlur(np.where(ic, L, 0), (0, 0), 45); Ws = cv2.GaussianBlur(ic.astype(np.float32), (0, 0), 45)
        golge = Ls / np.maximum(Ws, 1e-3); golge /= np.median(golge[ic])
        golge = np.clip(golge, 0.6, 1.2) ** 0.5
        # renk sıcaklığı: oda ışığına yarı yarıya uydur
        oy = im[ic].mean(0); fy = yeni[ic].mean(0)
        kazanc = 1 + 0.0 * (oy / oy.mean() / (fy / fy.mean()) - 1)
        yeni = np.clip(yeni.astype(np.float32) * kazanc * golge[..., None], 0, 255)
    a = a * (1 - e)
    son = (im * (1 - a[..., None]) + yeni * a[..., None]).astype(np.uint8)
    cv2.imwrite(f'{cik}/{n:03d}.png', son); onceki = son
print('tamam', len(kareler))
