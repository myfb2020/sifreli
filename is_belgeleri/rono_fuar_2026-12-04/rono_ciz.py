"""etiket + renk haritasını Rono dokusuyla çizer, örnekle yan yana koyar."""
import sys, json, numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
EKRAN, KUTU, KL, AD, DOKU = sys.argv[1], [int(v) for v in sys.argv[2].split(',')], sys.argv[3], sys.argv[4], sys.argv[5]
RONO = [('RN01', 'acik_gri_keten', 'Gri / vizon'), ('RN02', 'gri_keten', 'Koyu gri / gümüş'),
        ('RN03', 'krem_keten', 'Krem / bej'), ('RN04', 'antrasit_keten', 'Antrasit / siyah'),
        ('RN05', 'vizon_keten', 'Vizon / sütlü kahve'), ('RN06', 'kahve_keten', 'Koyu kahve'),
        ('RN07', 'beyaz_keten', 'Ekru / beyaz')]
ADLAR = {k: a for k, _, a in RONO}
dok = {k: np.asarray(Image.open(f'{DOKU}/{d}.jpg').convert('RGB')).astype(np.float32) for k, d, _ in RONO}
x0, y0, x1, y1 = KUTU; K = 4
im = cv2.resize(np.asarray(Image.open(EKRAN).convert('RGB'))[y0:y1, x0:x1], None, fx=K, fy=K, interpolation=cv2.INTER_CUBIC)
e = np.load(f'{KL}/{AD.lower()}_etiket.npy'); renk_no = {int(k): v for k, v in json.load(open(f'{KL}/{AD.lower()}_renk.json')).items()}
P = 120
e = np.pad(e, P, constant_values=-1)
im = np.pad(im, ((P, P), (P, P), (0, 0)), mode='edge')
hali0 = (e >= 0).astype(np.uint8); h, w = e.shape
hali = (cv2.GaussianBlur(hali0.astype(np.float32), (0, 0), 12) > .5).astype(np.uint8)
hali = cv2.morphologyEx(hali, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (61, 61)))
if (e[hali > 0] < 0).any():  # dışa taşan yeri en yakın parçayla doldur
    dist, idx = cv2.distanceTransformWithLabels((e < 0).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    ys, xs = np.nonzero(e >= 0); harita = np.zeros(idx.max() + 1, np.int64)
    harita[idx[ys, xs]] = e[ys, xs]
    e = np.where(e >= 0, e, harita[idx])
e = np.where(hali > 0, e, -1)
kd = cv2.distanceTransform(hali, cv2.DIST_L2, 5)
biye = (kd > 0) & (kd < 2.6 * K)
e = e.copy(); e[biye] = 999; renk_no[999] = 'RN04'
rng = np.random.default_rng(5)
PXCM = h / 230.0
renk = np.zeros((h, w, 3), np.float32)
for no, k in renk_no.items():
    m = e == no
    if not m.any(): continue
    s = max(8, int(round(14 * PXCM)))
    d = cv2.resize(dok[k], (s, s), interpolation=cv2.INTER_AREA)
    d = d - cv2.GaussianBlur(d, (0, 0), s / 8) + d.reshape(-1, 3).mean(0)  # büyük lekeleri sil, yalnız dokuma kalsın
    d = np.concatenate([np.concatenate([d, d[:, ::-1]], 1), np.concatenate([d[::-1], d[::-1, ::-1]], 1)], 0)
    tt = np.tile(d, (h // (2 * s) + 2, w // (2 * s) + 2, 1)); oy, ox = rng.integers(0, s, 2)
    renk[m] = tt[oy:oy + h, ox:ox + w][m] * rng.uniform(.97, 1.03)
sinir = np.zeros((h, w), bool)
sinir[:, 1:] |= e[:, 1:] != e[:, :-1]; sinir[1:, :] |= e[1:, :] != e[:-1, :]
ds = cv2.distanceTransform((~sinir).astype(np.uint8), cv2.DIST_L2, 3)
renk *= np.clip(0.6 + 0.4 * ds / (1.1 * K), 0.6, 1)[..., None]
yy, xx = np.mgrid[0:h, 0:w]
hucre = ((xx // (2 * K)) + (yy // (2 * K))) % 2 == 0
ef = e.astype(np.float32)
ust = cv2.dilate(ef, np.ones((9, 9), np.uint8)); alt = cv2.erode(ef, np.ones((9, 9), np.uint8))
igne = (ds > 1.5 * K) & (ds < 1.9 * K) & (ef == ust) & (alt < ef) & (alt >= 0) & hucre & (e != 999)
igne |= (kd > 3.3 * K) & (kd < 3.7 * K) & hucre
ort = cv2.GaussianBlur(renk, (0, 0), 4)
renk[igne] = ort[igne] * 0.62 + np.array([200, 190, 176], np.float32) * 0.38
# biye yuvarlak ışık
bp = np.clip(kd / (2.6 * K), 0, 1); renk[biye] *= (0.75 + 0.45 * np.sin(np.pi * bp[biye]))[:, None]
isik = 1.05 - 0.12 * (((xx - w / 2) / w) ** 2 + ((yy - h * .4) / h) ** 2) * 2
renk *= isik[..., None]
arka = np.array([236, 232, 226], np.float32)
out = np.ones((h, w, 3), np.float32) * arka
g = cv2.GaussianBlur(hali.astype(np.float32), (0, 0), 14)
gk = np.zeros_like(g); gk[12:, 8:] = g[:-12, :-8]
out *= (1 - 0.28 * gk)[..., None]
a = cv2.GaussianBlur(hali.astype(np.float32), (0, 0), 1.0)[..., None]
out = out * (1 - a) + renk * a
sonuc = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)); sonuc.save(f'{KL}/{AD}_rono.jpg', quality=92)
kul = {}
for no, k in renk_no.items(): kul[k] = kul.get(k, 0) + int((e == no).sum())
kul = sorted([(k, v) for k, v in kul.items() if v], key=lambda t: -t[1]); top = sum(v for _, v in kul)
W2 = w * 2 + 60; s = Image.new('RGB', (W2, h + 270), (246, 243, 238)); dr = ImageDraw.Draw(s)
f = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 34); f2 = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 26)
s.paste(Image.fromarray(im), (20, 70)); s.paste(sonuc, (w + 40, 70))
dr.text((20, 18), f'{AD} · örnek', fill=(30, 27, 24), font=f); dr.text((w + 40, 18), f'{AD} · Rono', fill=(30, 27, 24), font=f)
x, y = 20, h + 95
for k, v in kul:
    s.paste(Image.fromarray(cv2.resize(dok[k][:300, :300], (70, 70)).astype(np.uint8)), (x, y))
    dr.text((x + 80, y + 4), k, fill=(30, 27, 24), font=f2); dr.text((x + 80, y + 38), f'{ADLAR[k]} · %{round(100 * v / top)}', fill=(90, 84, 78), font=f2)
    x += 410
    if x + 400 > W2: x, y = 20, y + 85
s.save(f'{KL}/{AD}_once_sonra.jpg', quality=90)
