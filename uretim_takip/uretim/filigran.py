"""🔒 Halı resimlerine Bienna Fur logosu (2026-12-21, kullanıcı: 'A'yı B gibi ortada, küçük ama görünecek, yarı saydam').

Katalog ve tasarım resimlerinin ortasına siyah-altın daire logo yarı saydam konur (WhatsApp'ta dolaşan resim
Bienna Fur'u gösterir). 3B, Salonda gör, Odamda gör, desen kutuları ve atölyenin iş resimleri temiz kalır:
filigran yalnız gösterilen / paylaşılan düz resimlere, önbelleğe yazılmadan önce eklenir.
"""
import io
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

SURUM = 1  # logo / ölçü / saydamlık değişince artır: önbellek adlarına girer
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


def ekle(resim):
    """Resmin ortasına yarı saydam logo (RGB ya da RGBA döner; RGBA'nın saydamlığı korunur)."""
    cap = round(min(resim.size) * ORAN)
    if cap < EN_KUCUK:
        return resim
    logo = _logo(cap)
    yer = ((resim.width - cap) // 2, (resim.height - cap) // 2)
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


def jpeg(icerik, kalite=88):
    """JPEG baytları → logolu JPEG baytları (boş bayt olduğu gibi döner)."""
    if not icerik:
        return icerik
    resim = ekle(Image.open(io.BytesIO(icerik)))
    tampon = io.BytesIO()
    resim.convert("RGB").save(tampon, "JPEG", quality=kalite, optimize=True)
    return tampon.getvalue()
