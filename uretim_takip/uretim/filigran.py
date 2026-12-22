"""🔒 Halı resimlerine Bienna Fur logosu (2026-12-21, kullanıcı: 'A'yı B gibi ortada, küçük ama görünecek, yarı saydam').

2026-12-22 (kullanıcı, ofis kapısındaki kumlama logo fotoğrafı: 'kapıdaki gibi, desene dokunmasın'): siyah daire ve altın
renk yok; yalnız iki ince halka + BIENNA FUR + LEATHER CARPET çizgileri BUZLU CAM gibi: çizginin altındaki halı hafif
bulanık ve mat açık, sağ-altında ince yumuşak gölge (kazınmış gibi; desenli açık zeminde de okunur), halkanın içi boş.

Katalog ve tasarım resimlerinin ortasına logo konur (WhatsApp'ta dolaşan resim
Bienna Fur'u gösterir). 3B, Salonda gör, Odamda gör, desen kutuları ve atölyenin iş resimleri temiz kalır:
filigran yalnız gösterilen / paylaşılan düz resimlere, önbelleğe yazılmadan önce eklenir.
"""
import io
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

SURUM = 3  # logo / ölçü / görünüş değişince artır: önbellek adlarına girer (3: buzlu cam, 2026-12-22)
ORAN = 0.24  # logonun çapı = resmin kısa kenarının bu kadarı
BUZ = 0.55  # çizgilerin altındaki halı bu kadar mat açık renge çekilir
BUZ_RENGI = (248, 247, 243)
GOLGE = 0.55  # çizginin sağ-altındaki ince gölgenin koyuluğu
EN_KUCUK = 28  # bundan küçük resme (küçük kart) logo konmaz
LOGO = Path(__file__).resolve().parent / "static" / "uretim" / "marka" / "logo.png"


@lru_cache(maxsize=16)
def _maskeler(cap):
    """(çizgi maskesi, gölge maskesi) cap×cap 'L': logodaki altın halkalar ve yazılar; siyah daire alınmaz."""
    logo = Image.open(LOGO).convert("RGBA").resize((cap * 2, cap * 2), Image.LANCZOS)
    kirmizi, _, _, alfa = logo.split()
    cizgi = ImageChops.multiply(kirmizi.point(lambda v: max(0, min(255, (v - 70) * 255 // 110))), alfa)
    cizgi = cizgi.resize((cap, cap), Image.LANCZOS)
    kay = max(1, cap // 160)
    golge = Image.new("L", (cap, cap), 0)
    golge.paste(cizgi, (kay, kay))
    golge = golge.filter(ImageFilter.GaussianBlur(max(0.8, cap / 260)))
    golge = ImageChops.subtract(golge, cizgi).point(lambda v: int(v * GOLGE))
    return cizgi, golge


def _buzla(parca, cap):
    """parca: logonun altındaki cap×cap RGB halı parçası → buzlu cam logolu hâli."""
    cizgi, golge = _maskeler(cap)
    parca = parca.copy()
    parca.paste((25, 22, 18), (0, 0), golge)
    bulanik = parca.filter(ImageFilter.GaussianBlur(max(1.5, cap / 90)))
    buz = Image.blend(bulanik, Image.new("RGB", parca.size, BUZ_RENGI), BUZ)
    parca.paste(buz, (0, 0), cizgi.point(lambda v: int(v * 0.62)))
    return parca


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
    """Halının ortasına buzlu cam logo (RGB ya da RGBA döner; RGBA'nın saydamlığı korunur).
    ara=False: resim zaten yalnız halı (3B yüzeyi), kutu aranmaz."""
    x0, y0, x1, y1 = halinin_kutusu(resim) if ara else (0, 0, *resim.size)
    cap = round(min(x1 - x0, y1 - y0) * ORAN)
    if cap < EN_KUCUK:
        return resim
    yer = ((x0 + x1 - cap) // 2, (y0 + y1 - cap) // 2)
    kutu = (*yer, yer[0] + cap, yer[1] + cap)
    if resim.mode == "RGBA":
        alfa = resim.getchannel("A")
        sonuc = resim.convert("RGB")
        sonuc.paste(_buzla(sonuc.crop(kutu), cap), yer)
        sonuc = sonuc.convert("RGBA")
        sonuc.putalpha(alfa)  # halının dışı saydam kalsın
        return sonuc
    resim = resim.convert("RGB")
    resim.paste(_buzla(resim.crop(kutu), cap), yer)
    return resim


def jpeg(icerik, kalite=88, ara=True):
    """JPEG baytları → logolu JPEG baytları (boş bayt olduğu gibi döner)."""
    if not icerik:
        return icerik
    resim = ekle(Image.open(io.BytesIO(icerik)), ara)
    tampon = io.BytesIO()
    resim.convert("RGB").save(tampon, "JPEG", quality=kalite, optimize=True)
    return tampon.getvalue()
