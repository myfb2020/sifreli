"""Halı resimlerinin zeminini saydam yapmak (Showroom ve bayi kartları vizon / krem zeminde, 2026-12-01).

Katalog fotoğraflarında halı beyaz bir kutunun içinde; çizilen önizlemelerde köşelerde (ovalde dört yanda) açık renk
zemin var. Vizon sayfada bunlar kutu gibi görünüyordu: köşelerden başlayıp zemine benzeyen bölge saydam yapılır.
Sonuç WebP (saydamlığı destekler, PNG'den çok küçük).
"""

import io
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from . import filigran

KAYDET = {"format": "WEBP", "quality": 86, "method": 4}


def zemin_kes(resim, esik=24):
    """Köşelerden başlayan, köşe rengine yakın bölge saydam: RGBA resim."""
    resim = resim.convert("RGB")
    w, h = resim.size
    koseler = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
    renkler = [resim.getpixel(k) for k in koseler]
    zemin = tuple(sorted(r[i] for r in renkler)[2] for i in range(3))  # dört köşenin orta değeri
    fark = ImageChops.difference(resim, Image.new("RGB", resim.size, zemin)).convert("L")
    maske = fark.point(lambda q: 255 if q <= esik else 0)
    for k in koseler:
        if maske.getpixel(k) == 255:
            ImageDraw.floodfill(maske, k, 128)
    saydam = maske.point(lambda q: 0 if q == 128 else 255)
    # kenarda tek piksellik açık hâle kalmasın, geçiş yumuşak olsun
    saydam = saydam.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.7))
    sonuc = resim.convert("RGBA")
    sonuc.putalpha(saydam)
    kutu = saydam.point(lambda q: 255 if q > 40 else 0).getbbox()
    return sonuc.crop(kutu) if kutu else sonuc


def oval_maske(w, h, olcek=3):
    """Atölyenin kestiği oval: yanları düz, uçları yarım daire (2026-12-31, kullanıcı); en = boy ise daire."""
    m = Image.new("L", (w * olcek, h * olcek), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * olcek - 1, h * olcek - 1), radius=min(w, h) * olcek / 2, fill=255)
    return m.resize((w, h), Image.LANCZOS)


def sekil_surumu(kod):
    """Oval katalog modelinin hazır (kesilmiş / 3B) resimlerinin adına girer: şekil değişince yeniden yapılsın."""
    from .foto_temel import KUTU
    k = KUTU.get((kod or "").upper())
    return "o2" if k and k[4] == "oval" else ""


def sekilli(resim, sekil="dikdortgen", kose_orani=0.012):
    """Halının kendisi (kesilmiş) verilir: dikdörtgende yuvarlak köşe, ovalde yanları düz oval, yuvarlakta daire maske."""
    resim = resim.convert("RGBA")
    w, h = resim.size
    olcek = 3  # kenar düzgün olsun diye maske büyük çizilip küçültülür
    if sekil == "oval":
        resim.putalpha(oval_maske(w, h, olcek))
        return resim
    m = Image.new("L", (w * olcek, h * olcek), 0)
    d = ImageDraw.Draw(m)
    if sekil == "yuvarlak":
        d.ellipse((0, 0, w * olcek - 1, h * olcek - 1), fill=255)
    else:
        r = max(3, int(min(w, h) * kose_orani)) * olcek
        d.rounded_rectangle((0, 0, w * olcek - 1, h * olcek - 1), radius=r, fill=255)
    resim.putalpha(m.resize((w, h), Image.LANCZOS))
    return resim


def webp(resim, uzun_kenar=None):
    if uzun_kenar and max(resim.size) > uzun_kenar:
        resim = resim.copy()
        resim.thumbnail((uzun_kenar, uzun_kenar), Image.LANCZOS)
    tampon = io.BytesIO()
    resim.save(tampon, **KAYDET)
    return tampon.getvalue()


_webp = webp  # katalog_kesik içindeki logolu webp bunu kullanır


def jpeg_saydam(icerik):
    """Çizilmiş önizleme (JPEG baytları) → zemini saydam WebP baytları."""
    return webp(zemin_kes(Image.open(io.BytesIO(icerik))))


@lru_cache(maxsize=1)
def destekli():
    from PIL import features
    return bool(features.check("webp"))


def katalog_kesik(model, uzun_kenar):
    """Katalog fotoğrafından yalnız halı: ölçülmüş kutusu varsa ondan (köşe / oval maske), yoksa zemin kesilir.
    Ortada yarı saydam logo (2026-12-21)."""
    def webp(resim, kenar):
        return _webp(filigran.ekle(resim.convert("RGBA") if resim.mode != "RGB" else resim), kenar)

    return _katalog_kesik(model, uzun_kenar, webp)


def _katalog_kesik(model, uzun_kenar, webp):
    from pathlib import Path

    from . import foto_temel

    kod = model.kod
    gercek = model.gercek_foto
    if gercek:  # gerçek görünüm fotoğrafı: zemin kesilmez, olduğu gibi (2026-12-11)
        from .katalog_views import GERCEK_BOY
        return webp(Image.open(gercek).convert("RGB"), GERCEK_BOY.get(uzun_kenar, uzun_kenar * 2))
    duz = foto_temel.DUZ_KLASORU / f"{kod}.jpg"
    if duz.exists():  # düzleştirilmiş fotoğraf: bütün resim halı
        return webp(sekilli(_iceri(Image.open(duz)), "dikdortgen"), uzun_kenar)
    yol = Path(model.resim.path) if model.resim else None
    tohum = foto_temel.FOTO_KLASORU / f"{kod}.jpg"
    kutu = foto_temel.KUTU.get(kod)
    elle = yol is not None and yol.name != f"{kod}.jpg"  # fotoğraf sonradan değiştirilmiş: ölçülmüş kutu ona uymaz
    if kutu and tohum.exists() and not elle:
        x0, y0, x1, y1, sekil = kutu
        hali = Image.open(tohum).crop((x0, y0, x1, y1))
        return webp(sekilli(_iceri(hali), sekil), uzun_kenar)
    if yol is None or not yol.exists():
        yol = tohum
    return webp(zemin_kes(Image.open(yol)), uzun_kenar)


def _iceri(resim, oran=0.014):
    """Ölçülmüş kutunun kenarında kalan ince beyaz / gri şerit kırpılır."""
    w, h = resim.size
    p = max(2, int(min(w, h) * oran))
    return resim.convert("RGB").crop((p, p, w - p, h - p))
