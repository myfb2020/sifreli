"""🔒 Halı resimlerine Bienna Fur logosu (2026-12-21, kullanıcı: 'A'yı B gibi ortada, küçük ama görünecek, yarı saydam').

Katalog ve tasarım resimlerinin ortasına siyah-altın daire logo yarı saydam konur (WhatsApp'ta dolaşan resim
Bienna Fur'u gösterir). 3B, Salonda gör, Odamda gör, desen kutuları ve atölyenin iş resimleri temiz kalır:
filigran yalnız gösterilen / paylaşılan düz resimlere, önbelleğe yazılmadan önce eklenir.
"""
import io
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

SURUM = 2  # logo / ölçü / saydamlık değişince artır: önbellek adlarına girer
ORAN = 0.24  # logonun çapı = resmin kısa kenarının bu kadarı
SAYDAMLIK = 0.42  # siyah daire (1 = tam görünür)
YAZI_SAYDAMLIK = 0.9  # altın yazı ve halkalar
EN_KUCUK = 28  # bundan küçük resme (küçük kart) logo konmaz… çok küçük resimde de en az bu kadar
LOGO = Path(__file__).resolve().parent / "static" / "uretim" / "marka" / "logo.png"


@lru_cache(maxsize=16)
def _logo(cap):
    logo = Image.open(LOGO).convert("RGBA").resize((cap, cap), Image.LANCZOS)
    daire = Image.new("L", (cap * 4, cap * 4), 0)
    ImageDraw.Draw(daire).ellipse((6, 6, cap * 4 - 7, cap * 4 - 7), fill=255)
    daire = daire.resize((cap, cap), Image.LANCZOS)  # yuvarlak dışı tamamen saydam
    # siyah daire daha saydam, altın yazı ve halkalar daha belirgin: küçük resimde de 'BIENNA FUR' okunur
    parlak = logo.convert("L").point(lambda v: int(255 * (SAYDAMLIK + (YAZI_SAYDAMLIK - SAYDAMLIK) * min(1, v / 150))))
    alfa = ImageChops.multiply(ImageChops.darker(logo.getchannel("A"), daire), parlak)
    logo.putalpha(alfa)
    return logo


def halinin_kutusu(resim):
    """Resimde halının kendisi (x0, y0, x1, y1): saydam resimde görünen bölge, düz resimde köşe renginden
    (beyaz / açık zemin) ayrılan bölge. Bulunamazsa bütün resim (2026-12-21: logo halının ortasına gelsin)."""
    w, h = resim.size
    tum = (0, 0, w, h)
    olcek = max(1.0, max(w, h) / 240)
    kucuk = resim.resize((max(1, round(w / olcek)), max(1, round(h / olcek))), Image.BILINEAR)
    if kucuk.mode == "RGBA":
        maske = kucuk.getchannel("A").point(lambda q: 255 if q > 128 else 0)
    else:
        kucuk = kucuk.convert("RGB")
        kw, kh = kucuk.size
        koseler = [kucuk.getpixel(k) for k in ((0, 0), (kw - 1, 0), (0, kh - 1), (kw - 1, kh - 1))]
        zemin = tuple(sorted(k[i] for k in koseler)[1] for i in range(3))
        fark = ImageChops.difference(kucuk, Image.new("RGB", kucuk.size, zemin)).convert("L")
        maske = fark.point(lambda q: 255 if q > 26 else 0)
    kutu = maske.filter(ImageFilter.MedianFilter(5)).getbbox()
    if not kutu:
        return tum
    x0, y0, x1, y1 = (round(d * olcek) for d in kutu)
    if (x1 - x0) < w * 0.4 or (y1 - y0) < h * 0.4:  # leke / gölge: güvenme
        return tum
    return (max(0, x0), max(0, y0), min(w, x1), min(h, y1))


def ekle(resim, ara=True):
    """Halının ortasına yarı saydam logo (RGB ya da RGBA döner; RGBA'nın saydamlığı korunur).
    ara=False: resim zaten yalnız halı (3B yüzeyi), kutu aranmaz."""
    x0, y0, x1, y1 = halinin_kutusu(resim) if ara else (0, 0, *resim.size)
    cap = round(min(x1 - x0, y1 - y0) * ORAN)
    if cap < EN_KUCUK:
        return resim
    logo = _logo(cap)
    yer = ((x0 + x1 - cap) // 2, (y0 + y1 - cap) // 2)
    if resim.mode == "RGBA":
        katman = Image.new("RGBA", resim.size, (0, 0, 0, 0))
        katman.paste(logo, yer, logo)
        alfa = resim.getchannel("A")
        sonuc = Image.alpha_composite(resim, katman)
        sonuc.putalpha(alfa)  # halının dışı saydam kalsın
        return sonuc
    resim = resim.convert("RGB")
    resim.paste(logo, yer, logo)
    return resim


def jpeg(icerik, kalite=88, ara=True):
    """JPEG baytları → logolu JPEG baytları (boş bayt olduğu gibi döner)."""
    if not icerik:
        return icerik
    resim = ekle(Image.open(io.BytesIO(icerik)), ara)
    tampon = io.BytesIO()
    resim.convert("RGB").save(tampon, "JPEG", quality=kalite, optimize=True)
    return tampon.getvalue()
