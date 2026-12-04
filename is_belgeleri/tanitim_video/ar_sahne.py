# Odamda gör canlandırması: gerçek halı resmi oda fotoğrafının zeminine perspektifle yerleşir (ışık + gölge oda fotoğrafından).
import numpy as np
from PIL import Image, ImageFilter, ImageDraw

def katsayi(hedef, kaynak):
    """PIL PERSPECTIVE katsayıları: çıktı (hedef) noktası -> girdi (kaynak) noktası."""
    A = []; B = []
    for (x, y), (u, v) in zip(hedef, kaynak):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); B.append(u)
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y]); B.append(v)
    return np.linalg.solve(np.array(A, float), np.array(B, float)).tolist()

def yerlestir(oda, hali, kose, golge=True):
    """oda RGB, hali RGBA, kose = [sol-uzak, sağ-uzak, sağ-yakın, sol-yakın] oda koordinatında."""
    W, H = oda.size
    a0 = hali.split()[3].point(lambda v: 255 if v > 200 else 0).filter(ImageFilter.MinFilter(9))
    hali = hali.copy(); hali.putalpha(a0.filter(ImageFilter.GaussianBlur(1.2)))
    w, h = hali.size
    k = katsayi(kose, [(0, 0), (w, 0), (w, h), (0, h)])
    duz = hali.transform((W, H), Image.PERSPECTIVE, k, Image.BICUBIC)
    a = duz.split()[3]
    sonuc = oda.convert('RGB').copy()
    if golge:  # halının altına yumuşak temas gölgesi
        g = a.filter(ImageFilter.GaussianBlur(W * 0.012)).point(lambda v: int(v * 0.45))
        koyu = Image.new('RGB', (W, H), (40, 30, 22))
        sonuc = Image.composite(koyu, sonuc, g)
    # odanın ışığı (güneş lekeleri) halıya geçsin: zeminin yerel parlaklığı / ortalama
    L = np.asarray(oda.convert('L').filter(ImageFilter.GaussianBlur(W * 0.02)), float)
    m = np.asarray(a, float) > 128
    ort = L[m].mean() if m.any() else L.mean()
    oran = np.clip((L / max(ort, 1)) ** 0.8, 0.75, 1.35)
    d = np.asarray(duz.convert('RGB'), float) * oran[..., None] * 0.96
    duz2 = Image.fromarray(np.clip(d, 0, 255).astype('uint8'))
    sonuc.paste(duz2, (0, 0), a)
    return sonuc

def kenar_temizle(hali, altin_cerceve=False):
    """Halının çevresindeki beyaz şerit / gölgeyi kırpar."""
    a = np.asarray(hali.convert('RGBA')).astype(float)
    rgb = a[..., :3]; mx = rgb.max(2); mn = rgb.min(2); doy = (mx - mn) / np.maximum(mx, 1)
    if altin_cerceve:  # altın biye dışı gölge: doygun piksellerin kutusu
        m = (doy > 0.28) & (a[..., 3] > 200)
        ys, xs = np.where(m)
        return hali.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    acik = (mx > 150) & (doy < 0.12)
    x0, y0, x1, y1 = 0, 0, hali.width, hali.height
    while x0 < x1 // 4 and acik[y0:y1, x0:x0 + 3].mean() > 0.5: x0 += 2
    while x1 > hali.width * 3 // 4 and acik[y0:y1, x1 - 3:x1].mean() > 0.5: x1 -= 2
    while y0 < y1 // 4 and acik[y0:y0 + 3, x0:x1].mean() > 0.5: y0 += 2
    while y1 > hali.height * 3 // 4 and acik[y1 - 3:y1, x0:x1].mean() > 0.5: y1 -= 2
    return hali.crop((x0, y0, x1, y1))

def kose_hesap(olcek=3.0, kay=(0, 0)):
    """Önizleme (512 genişlik) koordinatında seçilmiş köşeler, tam boya ölçeklenmiş."""
    k = [(135, 430), (445, 452), (515, 880), (60, 850)]
    return [((x + kay[0]) * olcek, (y + kay[1]) * olcek) for x, y in k]

if __name__ == '__main__':
    import sys
    S = sys.argv[1]
    oda = Image.open(f'{S}/ref/oda_tasarim.png').convert('RGB')
    for ad, dosya in [('tos', f'{S}/kesik/TOS-035.webp'), ('bna', f'{S}/ref/tasarim_1400.webp')]:
        hali = Image.open(dosya).convert('RGBA')
        hali = kenar_temizle(hali, ad == 'bna')
        s = yerlestir(oda, hali, kose_hesap())
        s.resize((512, 910)).save(f'{S}/ar_deneme_{ad}.jpg', quality=88)
