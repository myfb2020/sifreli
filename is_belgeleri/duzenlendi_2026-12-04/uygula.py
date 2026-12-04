"""Düzenlendi klasöründen (2026-12-04, kullanıcı seçimi) program dokuları + kartela kartları.
Kullanım: python3 -I uygula.py HAM_KLASOR PROGRAM_URETIM_KLASORU [onizleme_klasoru]
Rono: yeni fotoğrafın dokusu (ışık eğimi düzlenmiş), renk şimdiki kartela dokusunun kanal ortalaması/sapması (RN05 fotoğraf aynen).
Altın, gümüş, peluş siyah: fotoğraf aynen. BN04: Deneme_1 dokusu + şimdiki BN04 rengi. Kürk: kullanıcının daire içine aldığı bölge."""
import sys, os, json, numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
HAM, U = sys.argv[1], sys.argv[2]
DOKU = f'{U}/tasarim_varlik/doku'; KART = f'{U}/static/uretim/kartela'
PXCM = 256  # tam boy çekim (yarım boyda 128 px/cm, 2026-11-27 ölçümü)

def lin(a): a = a / 255.0; return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
def srgb(a): a = np.clip(a, 0, 1); return np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055) * 255
def duzle(rgb):
    """ışık eğimini (ikinci derece yüzey) siler, ortalama parlaklık korunur"""
    a = lin(rgb.astype(np.float32)); L = a @ np.array([0.2126, 0.7152, 0.0722], np.float32); h, w = L.shape
    k = 32; kk = L[:h // k * k, :w // k * k].reshape(h // k, k, w // k, k).mean((1, 3))
    yy, xx = np.mgrid[0:kk.shape[0], 0:kk.shape[1]]; yy = yy / kk.shape[0] - .5; xx = xx / kk.shape[1] - .5
    A = np.stack([np.ones_like(xx), xx, yy, xx * xx, yy * yy, xx * yy], -1).reshape(-1, 6)
    c, *_ = np.linalg.lstsq(A, np.log(np.maximum(kk, 1e-4)).ravel(), rcond=None)
    Y, X = np.mgrid[0:h, 0:w].astype(np.float32); Y = Y / h - .5; X = X / w - .5
    yuzey = np.exp(c[1] * X + c[2] * Y + c[3] * X * X + c[4] * Y * Y + c[5] * X * Y)
    return srgb(a / yuzey[..., None]).astype(np.float32)
def oku(ad): return np.asarray(Image.open(f'{HAM}/{ad}.png').convert('RGB'))
def orta_kare(a, kenar):
    h, w, _ = a.shape; k = min(kenar, h, w); y, x = (h - k) // 2, (w - k) // 2; return a[y:y + k, x:x + k]
def istat(im): a = np.asarray(im.convert('RGB'), np.float32).reshape(-1, 3); return a.mean(0), a.std(0)
def aktar(a, kaynak, hedef):
    (m, s), (M, S) = kaynak, hedef; return np.clip((a - m) / (s + 1e-6) * S + M, 0, 255)
def kaydet(a, yol, boy=None, q=90):
    im = Image.fromarray(np.clip(a, 0, 255).astype('uint8'))
    if boy: im = im.resize(boy, Image.LANCZOS)
    im.save(yol, quality=q, optimize=True); return im

olcek = json.load(open(f'{DOKU}/olcek.json', encoding='utf-8'))
RONO = {'RN01': ('DSCF1461', 'acik_gri_keten', True), 'RN02': ('DSCF1493', 'gri_keten', True), 'RN03': ('DSCF1472', 'krem_keten', True),
        'RN04': ('DSCF1478', 'antrasit_keten', True), 'RN05': ('DSCF1466', 'vizon_keten', False), 'RN06': ('DSCF1487', 'kahve_keten', True),
        'RN07': ('DSCF1483', 'beyaz_keten', True)}
for kod, (foto, doku, renk_aktar) in RONO.items():
    a = duzle(orta_kare(oku(foto), 14 * PXCM)); kenar = a.shape[0]
    eski_doku = Image.open(f'{DOKU}/{doku}.jpg'); eski_kart = Image.open(f'{KART}/{kod}.jpg')
    kucuk = np.asarray(Image.fromarray(a.astype('uint8')).resize((896, 896), Image.LANCZOS), np.float32)
    kay = (kucuk.reshape(-1, 3).mean(0), kucuk.reshape(-1, 3).std(0)); hed = istat(eski_doku)
    d = aktar(kucuk, kay, hed) if renk_aktar else kucuk
    kaydet(d, f'{DOKU}/{doku}.jpg', q=90); olcek[doku] = round(kenar / PXCM, 1)
    # kartela kartı: 6 cm × 2,9 cm kesit, aynı renk dönüşümü
    h = round(6 * PXCM * 233 / 480); y0 = (kenar - h) // 2; x0 = (kenar - 6 * PXCM) // 2
    kes = np.asarray(Image.fromarray(a[y0:y0 + h, x0:x0 + 6 * PXCM].astype('uint8')).resize((480, 233), Image.LANCZOS), np.float32)
    kaydet(aktar(kes, kay, hed) if renk_aktar else kes, f'{KART}/{kod}.jpg', q=88)
    print(kod, doku, 'doku', kenar / PXCM, 'cm', 'renk aktarıldı' if renk_aktar else 'aynen')

# Altın, gümüş, peluş siyah: fotoğraf aynen (ışık eğimi düzlenir), en çok 1200 px
for foto, doku in [('DSCF1537', 'altin'), ('DSCF1545', 'gumus'), ('DSCF1529', 'pelus_siyah')]:
    a = duzle(oku(foto)); h, w, _ = a.shape; o = min(1, 1200 / max(w, h))
    if doku == 'altin':  # fotoğraf yeşile kaçıyor (R≈G): buruşukluk/parlaklık aynen, yalnız ortalama ton eski sıcak altına
        a = np.clip(a - a.reshape(-1, 3).mean(0) + istat(Image.open(f'{DOKU}/altin.jpg'))[0], 0, 255)
    kaydet(a, f'{DOKU}/{doku}.jpg', (round(w * o), round(h * o)), q=88); olcek[doku] = round(w / PXCM, 1)
    print(doku, round(w / PXCM, 1), 'cm')

# BN04: Deneme_1 dokusu, şimdiki BN04 rengi; kartela kartı 20 cm kesit
eski = Image.open(f'{DOKU}/bienca_bn04.jpg'); a = duzle(oku('Deneme_1')); h, w, _ = a.shape
kay = (a.reshape(-1, 3).mean(0), a.reshape(-1, 3).std(0)); hed = istat(eski)
d = aktar(a, kay, hed); kaydet(d, f'{DOKU}/bienca_bn04.jpg', q=90)
BN04_CM = float(sys.argv[3]) if len(sys.argv) > 3 else 45.0; olcek['bienca_bn04'] = BN04_CM
kh = round(20 * w / BN04_CM * 233 / 480); kw = round(20 * w / BN04_CM); y0 = (h - kh) // 2; x0 = (w - kw) // 2
kaydet(d[y0:y0 + kh, x0:x0 + kw], f'{KART}/BN04.jpg', (480, 233), q=88); print('bienca_bn04', BN04_CM, 'cm')

# Kürk (Toskana): kullanıcının daire içine aldığı bölge (tam boy piksel, x0, y0, x1, y1), cm = gerçek genişlik tahmini.
# 2183 = TOS-035'in kahve (mor-kahve) kürkü → kahve_kurk; 2247 / 2291 katalogdaki koyu tilki / vizona benzemiyor → YENİ renkler
KURK = {'kahve_kurk': ('DSCF2183', (2560, 590, 5040, 3560), 42), 'taba_kurk': ('DSCF2247', (1250, 1500, 3740, 4800), 40),
        'bej_kurk': ('DSCF2291', (1180, 1820, 2860, 4830), 30)}
for doku, (foto, kutu, cm) in KURK.items():
    a = oku(foto)[kutu[1]:kutu[3], kutu[0]:kutu[2]].astype(np.float32); a = duzle(a); h, w, _ = a.shape; o = min(1, 700 / w)
    kaydet(a, f'{DOKU}/{doku}.jpg', (round(w * o), round(h * o)), q=88); olcek[doku] = cm; print(doku, cm, 'cm')
json.dump(olcek, open(f'{DOKU}/olcek.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
