"""Drive 'Kartela' (Gemini, 2026-12-15, kullanıcı kararı): Rono RN01–07 yeni simli dokuma, Bienca BN01–04 yeni varak.
BN05 (siyah & gümüş) ve metalikler (altın, gümüş) programdaki gibi kalır. RN kodları aynı, renge göre eşleşir.
Kullanım: python3 -I kartela_uygula.py KARTELA_KLASORU PROGRAM_URETIM_KLASORU"""
import sys, json, numpy as np
from PIL import Image
HAM, U = sys.argv[1], sys.argv[2]
DOKU = f'{U}/tasarim_varlik/doku'; KART = f'{U}/static/uretim/kartela'
RONO_CM = 26.0   # dokuma sıklığından: Gemini resminde ~12,7 px iplik aralığı, programdaki dokuda 0,165 cm → ~77 px/cm, 2048 px ≈ 26 cm
VARAK_CM = 48.0  # leke ölçüsü programdaki BN02/BN03 dokularına göre
PXCM = 64        # programdaki Rono dokularıyla aynı çözünürlük
RONO = {'RN01': ('Dokuma_01_Tas_Grisi_Simli', 'acik_gri_keten'), 'RN02': ('Dokuma_06_Antrasit_Simli', 'gri_keten'),
        'RN03': ('Dokuma_05_Acik_Bej_Simli', 'krem_keten'), 'RN04': ('Dokuma_02_Siyah_Simli', 'antrasit_keten'),
        'RN05': ('Dokuma_04_Bronz_Simli', 'vizon_keten'), 'RN06': ('Dokuma_07_Koyu_Kahve_Simli', 'kahve_keten'),
        'RN07': ('Dokuma_03_Ekru_Simli', 'beyaz_keten')}
BIENCA = {'BN01': ('Varak_01_Krem_Altin_Varak', 'bienca_bn01'), 'BN02': ('Varak_02_Fume_Gumus_Varak', 'bienca_bn02'),
          'BN03': ('Varak_03_Acik_Gri_Altin_Varak', 'bienca_bn03'), 'BN04': ('Varak_04_Koyu_Kahve_Krem_Varak', 'bienca_bn04')}

def lin(a): a = a / 255.0; return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
def srgb(a): a = np.clip(a, 0, 1); return np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055) * 255
def duzle(rgb):
    """yalnız büyük ölçekli ışık eğimini (ikinci derece yüzey) siler; lekeler ve simli noktalar kalır"""
    a = lin(rgb.astype(np.float32)); L = a @ np.array([0.2126, 0.7152, 0.0722], np.float32); h, w = L.shape
    k = 32; kk = L[:h // k * k, :w // k * k].reshape(h // k, k, w // k, k).mean((1, 3))
    yy, xx = np.mgrid[0:kk.shape[0], 0:kk.shape[1]]; yy = yy / kk.shape[0] - .5; xx = xx / kk.shape[1] - .5
    A = np.stack([np.ones_like(xx), xx, yy, xx * xx, yy * yy, xx * yy], -1).reshape(-1, 6)
    c, *_ = np.linalg.lstsq(A, np.log(np.maximum(kk, 1e-4)).ravel(), rcond=None)
    Y, X = np.mgrid[0:h, 0:w].astype(np.float32); Y = Y / h - .5; X = X / w - .5
    yuzey = np.exp(c[1] * X + c[2] * Y + c[3] * X * X + c[4] * Y * Y + c[5] * X * Y)
    return srgb(a / yuzey[..., None]).astype(np.float32)
def oku(ad): return np.asarray(Image.open(f'{HAM}/{ad}.jpg').convert('RGB'))
def kaydet(a, yol, boy=None, q=90):
    im = Image.fromarray(np.clip(a, 0, 255).astype('uint8'))
    if boy: im = im.resize(boy, Image.LANCZOS)
    im.save(yol, quality=q, optimize=True); return im
def hexi(a): m = a.reshape(-1, 3).mean(0); return '#%02x%02x%02x' % tuple(int(round(v)) for v in m)

olcek = json.load(open(f'{DOKU}/olcek.json', encoding='utf-8')); renkler = {}
for kod, (ad, doku) in {**RONO, **BIENCA}.items():
    a = duzle(oku(ad)); h, w, _ = a.shape
    cm = RONO_CM if kod.startswith('RN') else VARAK_CM; pxcm = w / cm
    boy = (round(cm * PXCM), round(h / pxcm * PXCM)) if kod.startswith('RN') else (1200, round(1200 * h / w))
    kaydet(a, f'{DOKU}/{doku}.jpg', boy, q=88); olcek[doku] = cm
    # kartela kartı 480×233: Rono 6 cm, Bienca 20 cm kesit (programdaki kartlarla aynı)
    kw = round((6 if kod.startswith('RN') else 20) * pxcm); kh = round(kw * 233 / 480)
    y0 = (h - kh) // 2; x0 = (w - kw) // 2
    kaydet(a[y0:y0 + kh, x0:x0 + kw], f'{KART}/{kod}.jpg', (480, 233), q=88)
    renkler[kod] = hexi(a); print(kod, doku, cm, 'cm', renkler[kod])
json.dump(olcek, open(f'{DOKU}/olcek.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
json.dump(renkler, open('kartela_renkleri.json', 'w'), indent=1)
