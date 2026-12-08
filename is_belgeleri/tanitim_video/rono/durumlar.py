"""Rono videosu: katalog modelinden başlayıp önce ZEMİN sonra BORDÜR değişen halı resimleri (gerçek fotoğraf esaslı çizim).
manage.py shell < durumlar.py ; çıktı: CIKTI/NN.png (saydam) + durumlar.json"""
import io, json, os
from PIL import Image
from uretim import parcali, parcali_gorsel, saydam
O = os.environ.get('CIKTI', '/tmp/claude-0/-home-user-sifreli/1ccdae7b-7b64-5555-9dfa-df34bce82c51/scratchpad/rono2/')
AD = parcali.MALZEME_AD
ZEMIN_ALAN = {'zemin', 'ara_malzeme', 'panel_malzeme'}
def beyaz_seridi_kirp(im):
    """çizimin sağ / alt kenarındaki açık gri gölge şeridini (halıya ait değil) kırp: düz, dokusuz, açık sütun/satırlar"""
    import numpy as np
    a = np.asarray(im.convert('RGB'), np.float32); h, w = a.shape[:2]
    def seritmi(dilim):  # dilim: (n, 3) piksel
        orta = dilim[len(dilim) // 10: -len(dilim) // 10]
        return orta.mean() > 175 and orta.std(0).max() < 7 and np.ptp(orta.mean(0)) < 12
    sag = w
    while sag > w * 0.9 and seritmi(a[:, sag - 1]): sag -= 1
    alt = h
    while alt > h * 0.9 and seritmi(a[alt - 1, :]): alt -= 1
    sol = 0
    while sol < w * 0.1 and seritmi(a[:, sol]): sol += 1
    ust = 0
    while ust < h * 0.1 and seritmi(a[ust, :]): ust += 1
    return im.crop((sol, ust, sag, alt))
def ciz(v):
    im = Image.open(io.BytesIO(parcali_gorsel.jpeg(v, 1600)))
    return saydam.sekilli(beyaz_seridi_kirp(saydam.zemin_kes(im, esik=40))).resize((880, 1265), Image.LANCZOS)
def kisa(k):
    a = AD.get(k, k)
    return a.replace('Rono ', '').replace('Bienca ', 'Bienca ')
durum = []
def ekle(v, kod, tip, sure):
    n = len(durum); ciz(v).save(f'{O}{n:02d}.png')
    et = {'katalog': 'Katalog modeli', 'zemin': 'ZEMİN · ' + kisa(v['zemin']), 'bordur': 'BORDÜR · ' + kisa(v['h1_malzeme']),
          'ikisi': 'ZEMİN + BORDÜR'}[tip]
    durum.append({'n': n, 'kod': kod, 'tip': tip, 'sure': sure, 'etiket': et}); print(n, kod, tip, et, flush=True)
PLAN = [('RNO-012', [1, 8, 0], 0.5, 'ayri'), ('RNO-004', [5, 4, 7], 0.5, 'birlikte'),
        ('RNO-011', [10, 8, 3], 0.5, 'birlikte'), ('RNO-010', [3, 8, 9], 0.5, 'birlikte')]  # 2026-12-08: sade iki kombinasyon çıkarıldı, hepsi hızlı
for kod, secim, sure, yol in PLAN:
    v = dict(parcali.hazir_degerler(kod)); ekle(v, kod, 'katalog', sure)
    fik = parcali.SECILI_FIKIRLER.get(kod, [])
    for i in secim:
        f = fik[i % len(fik)]
        if yol == 'ayri':
            v = dict(v); v.update({k: x for k, x in f.items() if k in ZEMIN_ALAN}); ekle(v, kod, 'zemin', sure)
            v = dict(v); v.update(f); ekle(v, kod, 'bordur', sure)
        else:
            v = dict(v); v.update(f); ekle(v, kod, 'ikisi', sure)
json.dump(durum, open(O + 'durumlar.json', 'w'), ensure_ascii=False, indent=1)
