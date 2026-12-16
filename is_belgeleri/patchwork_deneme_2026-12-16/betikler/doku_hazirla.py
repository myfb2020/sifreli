"""Patchwork deneme sayfası için gerçek deri dokuları (program dışı).
Kullanıcının deri fotoğraflarından (2026-12-16, IMG_4028…4045) temiz bölge kesilir;
katalogdaki DPT-546 (siyah) ve DPT-536 (beyaz) karoları tek tek ayrılır.
Kullanım: python3 doku_hazirla.py FOTO_KLASORU KATALOG_KOK CIKTI"""
import json, sys
from pathlib import Path
from PIL import Image, ImageFilter, ImageStat

FOTO, KOK, CIK = (Path(a) for a in sys.argv[1:4])
CIK.mkdir(parents=True, exist_ok=True)

# ad, gösterilen ad, foto, kutu (x0,y0,x1,y1), yaklaşık piksel/cm (fotoğrafta)
DERILER = [
    ("koyu_kahve", "Koyu kahve", "4045", (500, 450, 1220, 1400), 9.0),
    ("gri", "Gri", "4039", (460, 860, 1060, 1300), 6.0),
    ("kaplan_koyu", "Koyu kaplan", "4044", (520, 600, 1080, 1220), 5.5),
    ("kaplan", "Kaplan", "4033", (200, 720, 1350, 1530), 6.5),
    ("kaplan_acik", "Açık kaplan", "4032", (250, 750, 1320, 1540), 6.5),
    ("kizil_kaplan", "Kızıl kaplan", "4030", (240, 630, 1390, 1490), 6.5),
    ("taba", "Taba kahve", "4031", (160, 820, 1390, 1490), 6.5),
    ("kahve_alaca", "Kahve alaca", "4038", (420, 910, 1240, 1480), 5.0),
    ("alaca", "Siyah kahve alaca", "4042", (440, 720, 1120, 1400), 5.0),
    ("benekli", "Beyaz benekli", "4040", (340, 820, 1200, 1280), 4.5),
    ("hardal", "Hardal benekli", "4028", (270, 730, 1290, 1320), 6.5),
]

bilgi = []
for ad, gor, foto, kutu, pxcm in DERILER:
    im = Image.open(FOTO / f"{foto}.jpg").convert("RGB").crop(kutu)
    # ölçek: 6 px/cm'e getir (sayfada parça 10 cm = 60 px kaynak)
    k = 6.0 / pxcm
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS) if abs(k - 1) > .05 else im
    im.save(CIK / f"{ad}.jpg", quality=84, optimize=True)
    r, g, b = ImageStat.Stat(im).mean
    bilgi.append({"ad": ad, "isim": gor, "dosya": f"doku/{ad}.jpg", "tur": "foto", "pxcm": 6.0,
                  "renk": "#%02x%02x%02x" % (round(r), round(g), round(b)), "en": im.width, "boy": im.height})
    print(ad, im.size)


def karolar(kod, bolge, ad, gor, sinir):
    """Katalog fotoğrafında eksenlere paralel karo ızgarasını bulur, karoları tek tek keser (dikiş payı içeride kalır)."""
    import numpy as np
    k = json.load(open(KOK / "tasarim_varlik/foto_kutu.json"))[kod]
    im = Image.open(KOK / f"katalog_tohum/model/{kod}.jpg").convert("RGB").crop(k[:4])
    w, h = im.size
    x0, y0, x1, y1 = (round(bolge[0] * w), round(bolge[1] * h), round(bolge[2] * w), round(bolge[3] * h))
    alan = im.crop((x0, y0, x1, y1))
    a = np.asarray(alan.convert("L"), dtype=float)

    def periyot(profil):
        p = profil - profil.mean()
        ak = np.correlate(p, p, "full")[len(p) - 1:]
        en_iyi = max(range(30, 160), key=lambda t: ak[t])
        faz = max(range(en_iyi), key=lambda f: p[f::en_iyi].sum())
        return en_iyi, faz

    gx = np.abs(np.diff(a, axis=1)).sum(axis=0)
    gy = np.abs(np.diff(a, axis=0)).sum(axis=1)
    px, fx = periyot(gx)
    py, fy = periyot(gy)
    print(kod, "periyot", px, py, "faz", fx, fy)
    def dikisler(profil, P, f):
        """Dikiş yerleri tek tek: bir sonrakini beklenen yerin çevresinde en güçlü kenarda arar (ızgara kayması)."""
        yer = [f]
        while yer[-1] + 1.25 * P < len(profil):
            a0, a1 = int(yer[-1] + .8 * P), int(min(len(profil) - 1, yer[-1] + 1.2 * P))
            yer.append(a0 + int(np.argmax(profil[a0:a1 + 1])))
        return yer

    xs, ys = dikisler(gx, px, fx), dikisler(gy, py, fy)
    hucre = []
    pay = 0.2
    for ya, yb in zip(ys, ys[1:]):
        for xa, xb in zip(xs, xs[1:]):
            dx, dy = xb - xa, yb - ya
            c = alan.crop((round(xa + dx * pay), round(ya + dy * pay), round(xb - dx * pay), round(yb - dy * pay)))
            L = ImageStat.Stat(c.convert("L")).mean[0]
            if sinir(L):
                hucre.append(c.resize((72, 72), Image.LANCZOS))
    hucre = hucre[:36]
    sut = 6
    sat = (len(hucre) + sut - 1) // sut
    atlas = Image.new("RGB", (sut * 72, sat * 72))
    for i, c in enumerate(hucre):
        atlas.paste(c, ((i % sut) * 72, (i // sut) * 72))
    atlas.save(CIK / f"{ad}.jpg", quality=86, optimize=True)
    r, g, b = ImageStat.Stat(atlas).mean
    bilgi.insert(0 if ad == "siyah" else 1, {"ad": ad, "isim": gor, "dosya": f"doku/{ad}.jpg", "tur": "karo",
                  "adet": len(hucre), "sutun": sut, "boyut": 72, "renk": "#%02x%02x%02x" % (round(r), round(g), round(b))})
    print(ad, len(hucre), "karo")


karolar("DPT-546", (0.22, 0.30, 0.78, 0.72), "siyah", "Siyah", lambda L: L < 60)
karolar("DPT-536", (0.16, 0.18, 0.84, 0.82), "beyaz", "Beyaz krem", lambda L: L > 196)
json.dump(bilgi, open(CIK / "deriler.json", "w"), ensure_ascii=False, indent=1)
