"""Nehir: oval orta + 3 bant, bantlar örnekteki renk değişimine göre dilim; her dilim en yakın Rono."""
import sys, numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
EKRAN, KL, DOKU = sys.argv[1], sys.argv[2], sys.argv[3]
RONO = [('RN01', 'acik_gri_keten', 'Gri / vizon'), ('RN02', 'gri_keten', 'Koyu gri / gümüş'),
        ('RN03', 'krem_keten', 'Krem / bej'), ('RN04', 'antrasit_keten', 'Antrasit / siyah'),
        ('RN05', 'vizon_keten', 'Vizon / sütlü kahve'), ('RN06', 'kahve_keten', 'Koyu kahve'),
        ('RN07', 'beyaz_keten', 'Ekru / beyaz')]
KOD = [k for k, *_ in RONO]; ADLAR = {k: a for k, _, a in RONO}
dok = {k: np.asarray(Image.open(f'{DOKU}/{d}.jpg').convert('RGB')).astype(np.float32) for k, d, _ in RONO}
def lab(c): return cv2.cvtColor(np.uint8([[np.clip(c, 0, 255)]]), cv2.COLOR_RGB2LAB)[0, 0].astype(np.float32)
rlab = {k: lab(v.reshape(-1, 3).mean(0)) for k, v in dok.items()}
def en_yakin(c):
    L = lab(c); return min(KOD, key=lambda k: float((((L - rlab[k]) * [1, 1.5, 1.5]) ** 2).sum()))

im = np.asarray(Image.open(EKRAN).convert('RGB'))[195:625, 80:385]
K = 4; im = cv2.resize(im, None, fx=K, fy=K, interpolation=cv2.INTER_CUBIC).astype(np.float32); h, w = im.shape[:2]
hali = np.load(f'{KL}/hali.npy'); oval = np.load(f'{KL}/oval.npy')
hali = (cv2.GaussianBlur(hali.astype(np.float32), (0, 0), 4) > .5).astype(np.uint8)
d_o = cv2.distanceTransform((1 - oval).astype(np.uint8), cv2.DIST_L2, 5)
d_e = cv2.distanceTransform(hali, cv2.DIST_L2, 5)
t = d_o / np.maximum(d_o + d_e, 1e-3)
yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
CX, CY = 630, 870
aci = (np.degrees(np.arctan2((yy - CY) * 352 / 602, xx - CX)) + 360) % 360
# bantlar: hafif dalgalı sınırlar
s1 = 0.32 + 0.025 * np.sin(np.radians(aci) * 3 + .7)
s2 = 0.63 + 0.03 * np.sin(np.radians(aci) * 2 + 2.1)
bant = np.where(oval > 0, 0, np.where(t < s1, 1, np.where(t < s2, 2, 3)))
bant[hali == 0] = -1
yum = cv2.GaussianBlur(im, (0, 0), 3)
etiket = np.full((h, w), -1, np.int32); renkler = {}; no = 0
etiket[bant == 0] = no; renkler[no] = 'RN07'; no += 1
dilimler = {}
for b in (1, 2, 3):
    m = bant == b
    medyan = []
    for a in range(0, 360, 2):
        s = m & (aci >= a) & (aci < a + 2)
        medyan.append(lab(np.median(yum[s], 0)) if s.sum() > 30 else None)
    # boşları doldur
    for i in range(len(medyan)):
        if medyan[i] is None: medyan[i] = medyan[i - 1]
    M = np.array(medyan)
    Ms = np.stack([np.convolve(np.r_[M[-3:, j], M[:, j], M[:3, j]], np.ones(5) / 5, 'same')[3:-3] for j in range(3)], 1)
    fark = np.sqrt((((Ms - np.roll(Ms, 2, 0)) * [1, 1.5, 1.5]) ** 2).sum(1))
    kes = []
    for i in range(len(fark)):
        if fark[i] > 18 and fark[i] == max(fark[max(0, i - 4):i + 5]):
            kes.append((i - 1) * 2 % 360)
    kes = sorted(set(kes))
    # çok kısa dilimleri birleştir
    temiz = []
    for k in kes:
        if not temiz or (k - temiz[-1]) % 360 >= 12: temiz.append(k)
    if len(temiz) > 1 and (temiz[0] - temiz[-1]) % 360 < 12: temiz.pop()
    if len(temiz) < 2: temiz = [0, 180]
    # uzun dilimleri böl (en çok 55°)
    bol = []
    for i, a0 in enumerate(temiz):
        a1 = temiz[(i + 1) % len(temiz)]; uz = (a1 - a0) % 360 or 360
        n = int(np.ceil(uz / 55)); bol += [(a0 + uz * j / n) % 360 for j in range(n)]
    temiz = sorted(bol)
    dilimler[b] = [round(v) for v in temiz]
    for i, a0 in enumerate(temiz):
        a1 = temiz[(i + 1) % len(temiz)]
        ac2 = (aci - 9 * (t - 0.5) * (1 if b != 2 else -1)) % 360
        sec = ((ac2 - a0) % 360) < ((a1 - a0) % 360)
        bolge = m & sec
        if not bolge.any(): continue
        etiket[bolge] = no; renkler[no] = en_yakin(np.median(im[bolge], 0)); no += 1
print({b: v for b, v in dilimler.items()})
print(renkler)
np.save(f'{KL}/nehir_etiket.npy', etiket)
import json; json.dump({str(k): v for k, v in renkler.items()}, open(f'{KL}/nehir_renk.json', 'w'))
