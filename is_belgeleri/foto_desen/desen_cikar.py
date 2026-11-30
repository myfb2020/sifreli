"""Katalog fotoğrafındaki desenli bordürden lazer deseni maskesi (2026-11-30, kullanıcı: 'B — fotoğraftan çıkar').
Fotoğraf çizim ölçüsüne yerleştirilir (foto_temel.fotograf_yerlesimi), bordürün üst ve (çevrilmiş) alt parçası
alınır, tekrar boyu özilişkiden bulunur, bütün tekrarların ortalaması alınır (gürültü gider), malzeme / delik
ikiye ayrılır (malzeme = bordür malzemesinin rengine yakın küme). Çıktı tasarim_varlik/desen/KOD.png (L, 255 = delik,
40 px/cm), desen_onizleme/KOD.jpg, desenler.json (kaynak 'foto:MODEL', lazer dosyası yok).
Kullanım: cd uretim_takip && ../.venv/bin/python ../is_belgeleri/foto_desen/desen_cikar.py [--yaz] [KLASOR]"""
import json, os, sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "uretim_takip"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "fabrika.settings")
import django  # noqa: E402
django.setup()
from django.http import QueryDict  # noqa: E402
from PIL import Image, ImageFilter, ImageDraw  # noqa: E402
from uretim import parcali as pc, parcali_views as pv, foto_temel as ft, parcali_gorsel as pg, hali_gorsel as hg  # noqa: E402

VARLIK = Path(pc.__file__).resolve().parent / "tasarim_varlik"
PXCM = 40
# yeni kod: (model, bordür no, ad)
DESENLER = {"FD01": ("BNA-019", 2, "Yıldız kafes"), "FD02": ("IPS-442", 1, "Baklava kafes"),
            "FD03": ("IPS-457", 1, "Klasik Grek"), "FD04": ("IPS-476", 1, "Klasik Grek ince")}


def v_al(kod, ek=None):
    q = QueryDict(mutable=True); d = dict(pc.hazir_degerler(kod)); d.update(katalog=kod, hazir=kod, duzen="halkali", aynen="")
    d.update(ek or {})
    for k, x in d.items():
        q[k] = "" if x is None else str(x)
    return pv._temizle(q)


def seritler(kod, no, px):
    """Bordürün üst ve alt parçasındaki fotoğraf şeridi (RGB dizisi, yükseklik = bordür eni, orta %60)."""
    v = v_al(kod); foto, _ = ft.fotograf_yerlesimi(kod, v, px)
    parca = [p for p in pc.parcalar(v) if p.get("halka") == no]
    kutular = []
    for p in parca:
        xs = [x * px for x, _ in p["poli"]]; ys = [y * px for _, y in p["poli"]]
        kutular.append((min(xs), min(ys), max(xs), max(ys)))
    yatay = sorted([k for k in kutular if k[2] - k[0] > k[3] - k[1]], key=lambda k: k[1])
    sonuc = []
    for j, (x0, y0, x1, y1) in enumerate((yatay[0], yatay[-1])):
        w = x1 - x0; k = foto.crop((int(x0 + .2 * w), int(round(y0)), int(x1 - .2 * w), int(round(y1))))
        if j == 1:
            k = k.transpose(Image.FLIP_TOP_BOTTOM)  # alt parça çizimde çevrik döşenir
        sonuc.append(np.asarray(k.convert("RGB"), np.float32))
    return sonuc, v


def periyot(g, en_az):
    s = g.mean(0) - g.mean(); s = s - s.mean()
    n = len(s); F = np.fft.rfft(s, 2 * n); ac = np.fft.irfft(F * np.conj(F))[:n]; ac /= ac[0] + 1e-9
    for i in range(int(en_az), n // 2):  # ilk belirgin tepe
        if ac[i] > ac[i - 1] and ac[i] >= ac[i + 1] and ac[i] > 0.25:
            # aynı bölgedeki en yüksek tepe
            j = i + int(np.argmax(ac[i:i + max(2, i // 4)]))
            return j
    return int(np.argmax(ac[int(en_az):n // 2]) + en_az)


def karo(seritler_, buyut=4):
    """Bütün tekrarların hizalanmış ortalaması (yükseklik bant, genişlik bir tekrar)."""
    h = min(s.shape[0] for s in seritler_)
    parcalar = []
    for s in seritler_:
        im = Image.fromarray(s[:h].astype(np.uint8)); im = im.resize((im.width * buyut, h * buyut), Image.BICUBIC)
        parcalar.append(np.asarray(im, np.float32))
    g0 = parcalar[0].mean(2)
    P = periyot(g0, en_az=g0.shape[0] * 0.25)
    toplam, say = np.zeros((g0.shape[0], P, 3), np.float32), 0
    ref = None
    for a in parcalar:
        g = a.mean(2)
        for x in range(0, a.shape[1] - P - 1, P):
            # alt piksel değil, ±P/8 kaydırarak ilk karoya en iyi oturan yer
            if ref is None:
                ref = g[:, x:x + P]; toplam += a[:, x:x + P]; say += 1; continue
            en_iyi, kx = None, x
            for d in range(-P // 8, P // 8 + 1):
                xx = x + d
                if xx < 0 or xx + P > g.shape[1]:
                    continue
                e = np.mean((g[:, xx:xx + P] - ref) ** 2)
                if en_iyi is None or e < en_iyi:
                    en_iyi, kx = e, xx
            toplam += a[:, kx:kx + P]; say += 1
    return toplam / say, P / buyut, say


def maske_yap(t, malzeme):
    """Karo → delik maskesi (255 = delik): iki küme, malzeme rengine yakın olan malzeme."""
    g = Image.fromarray(t.mean(2).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))
    a = np.asarray(g, np.float32)
    # Otsu
    hist = np.bincount(a.astype(np.uint8).ravel(), minlength=256).astype(float); w = hist / hist.sum()
    om = np.cumsum(w); mu = np.cumsum(w * np.arange(256)); mt = mu[-1]
    sb = (mt * om - mu) ** 2 / (om * (1 - om) + 1e-9); esik = int(np.argmax(sb))
    acik = a > esik
    hedef = np.array(hg.malzeme(malzeme, (32, 32), 3).resize((1, 1)).getpixel((0, 0)) if malzeme in ("altin", "gumus")
                     else pg.malzeme_dokusu(malzeme, (32, 32), 3).resize((1, 1)).getpixel((0, 0)), np.float32)
    m_acik = t[acik].mean(0) if acik.any() else np.zeros(3); m_koyu = t[~acik].mean(0) if (~acik).any() else np.zeros(3)
    malzeme_acik = np.sum((m_acik - hedef) ** 2) <= np.sum((m_koyu - hedef) ** 2)
    delik = ~acik if malzeme_acik else acik
    m = Image.fromarray((delik * 255).astype(np.uint8))
    m = m.filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.GaussianBlur(1.5)).point(lambda q: 255 if q > 127 else 0)
    return m, malzeme_acik, esik


def onizleme(m, cik):
    yuk = 120
    tek = m.resize((max(2, round(m.width * yuk / m.height)), yuk), Image.LANCZOS)
    adet = max(1, min(4, round(520 / tek.width))) if tek.width < 520 else 1
    serit = Image.new("L", (tek.width * adet, yuk), 0)
    for i in range(adet):
        serit.paste(tek, (i * tek.width, 0))
    bej = Image.new("RGB", serit.size, (214, 203, 180)); koyu = Image.new("RGB", serit.size, (40, 34, 28))
    Image.composite(koyu, bej, serit).save(cik, quality=90)


def main():
    yaz = "--yaz" in sys.argv; arg = [a for a in sys.argv[1:] if not a.startswith("--")]
    kl = Path(arg[0]) if arg else Path(__file__).resolve().parent / "cikti"; kl.mkdir(parents=True, exist_ok=True)
    bilgi_yol = VARLIK / "desen" / "desenler.json"; bilgi = json.loads(bilgi_yol.read_text(encoding="utf-8"))
    for kod, (model, no, ad) in DESENLER.items():
        px = 6.0
        ser, v = seritler(model, no, px)
        t, P_px, say = karo(ser)
        gen = v[f"h{no}_gen"]; P_cm = P_px / px
        m, malzeme_acik, esik = maske_yap(t, v[f"h{no}_malzeme"])
        son = m.resize((max(2, round(P_cm * PXCM)), round(gen * PXCM)), Image.LANCZOS).point(lambda q: 255 if q > 127 else 0)
        Image.fromarray(t.astype(np.uint8)).save(kl / f"{kod}_karo.jpg", quality=92)
        son.save(kl / f"{kod}.png")
        print(kod, model, f"h{no}", f"bant {gen} cm, tekrar {P_cm:.1f} cm, {say} tekrarın ortalaması, malzeme {'açık' if malzeme_acik else 'koyu'}", son.size)
        if yaz:
            son.save(VARLIK / "desen" / f"{kod}.png", optimize=True)
            onizleme(son, VARLIK / "desen_onizleme" / f"{kod}.jpg")
            bilgi[kod] = {"tur": "lz", "ad": ad, "en_cm": gen, "boy_cm": round(P_cm, 1), "alan": False,
                          "bant": son.height, "periyot": son.width, "kaynak": f"foto:{model}", "lazer_dosyasi": False}
    if yaz:
        bilgi_yol.write_text(json.dumps(bilgi, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
