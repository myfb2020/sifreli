"""📄 Teklif / sipariş formu resmi (2026-12-21, kullanıcının örnek formu gibi).

A4 sayfa (200 dpi) Pillow ile çizilir; aynı resim ekranda gösterilir, PDF olarak indirilir ve yazdırılır.
Üstte logo + firma bilgileri, 'TEKLİF / SİPARİŞ FORMU', firma adı / adres / tarih / teklif no, satır satır tablo
(adet · açıklama · ölçü · m² · m² fiyatı · tutar), toplam kutusu, halı resmi + termin / havale bilgisi, imza yerleri,
altta siyah-altın şerit.
"""
import io
import math
import random
from decimal import Decimal
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from .models import sayi_metni, sekilli_olcu

KLASOR = Path(__file__).resolve().parent
YAZI = KLASOR / "tasarim_varlik" / "yazi"
LOGO = KLASOR / "static" / "uretim" / "marka" / "logo.png"

# Kullanıcının örnek formundaki firma bilgileri
ADRES_SATIRLARI = ["Merkez: 15 Temmuz Mahallesi 1506. Sokak", "No: 7/31 Yılteks Topluluğu BIENNA FUR", "İSTANBUL – BAĞCILAR"]
TELEFONLAR = "0530 716 91 95   |   0530 876 91 95"
WEB = "www.biennafur.com"
EPOSTA = "info@biennafur.com"
TAKIP_NOTU = "Siparişinizi Bienna Fur uygulamasından takip edebilirsiniz."

DPI = 200
G, Y = 1654, 2339  # A4, 200 dpi
SOL, SAG = 58, 1602
KOYU = (30, 27, 24)
ALTIN = (184, 146, 74)
ALTIN_ACIK = (214, 182, 112)
SOLUK = (110, 100, 90)
CIZGI = (70, 64, 58)
BIRIM_KISA = {"USD": "USD", "EUR": "EUR", "TL": "TL"}
BIRIM_ISARET = {"USD": "$", "EUR": "€", "TL": "TL"}
# tablo sütunları (x sınırları): adet, açıklama, ölçü, m², birim fiyat, tutar
SUTUN = [SOL, 192, 722, 956, 1093, 1352, SAG]
EN_AZ_SATIR = 6

_yazi_onbellek = {}
_zemin_onbellek = {}


def _y(ad, boy):
    anahtar = (ad, boy)
    if anahtar not in _yazi_onbellek:
        _yazi_onbellek[anahtar] = ImageFont.truetype(str(YAZI / f"{ad}.ttf"), boy)
    return _yazi_onbellek[anahtar]


def sayi(deger, ondalik=2, kirp=False):
    """Türkçe yazım: 1234.5 → '1.234,50' (kirp: ',00' atılır)."""
    if deger is None:
        return ""
    yazi = f"{Decimal(deger):,.{ondalik}f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    if kirp and ondalik and yazi.endswith("," + "0" * ondalik):
        yazi = yazi[: -(ondalik + 1)]
    return yazi


def para(deger, birim, kirp=False):
    if deger is None:
        return ""
    return f"{sayi(deger, 2, kirp)} {BIRIM_ISARET.get(birim, birim)}"


# --- zemin: krem, hafif mermer damarlı ---

def _zemin(boy_y):
    if boy_y in _zemin_onbellek:
        return _zemin_onbellek[boy_y].copy()
    rnd = random.Random(7)
    zemin = Image.new("RGB", (G, boy_y), (248, 245, 239))
    kucuk = Image.new("L", (G // 16, boy_y // 16))
    kucuk.putdata([rnd.randint(0, 255) for _ in range(kucuk.width * kucuk.height)])
    bulut = kucuk.resize((G, boy_y), Image.BICUBIC).filter(ImageFilter.GaussianBlur(40))
    zemin = Image.composite(Image.new("RGB", zemin.size, (238, 233, 225)), zemin, bulut.point(lambda v: int(v * 0.35)))
    damar = Image.new("L", zemin.size, 0)
    d = ImageDraw.Draw(damar)
    for _ in range(9):
        x, yy = rnd.uniform(-200, G), rnd.uniform(0, boy_y)
        aci = rnd.uniform(-0.6, 0.6) + (math.pi / 5 if rnd.random() < 0.5 else -math.pi / 7)
        noktalar = []
        for i in range(160):
            aci += rnd.uniform(-0.08, 0.08)
            x += 14 * math.cos(aci)
            yy += 14 * math.sin(aci)
            noktalar.append((x, yy))
        d.line(noktalar, fill=rnd.randint(60, 120), width=rnd.choice([1, 2, 2, 3]))
    damar = damar.filter(ImageFilter.GaussianBlur(1.6))
    zemin = Image.composite(Image.new("RGB", zemin.size, (205, 198, 188)), zemin, damar.point(lambda v: int(v * 0.5)))
    _zemin_onbellek[boy_y] = zemin
    return zemin.copy()


# --- küçük simgeler (altın) ---

def _simge(d, tur, x, y, r=13):
    if tur == "konum":
        d.ellipse((x - r, y - r - 4, x + r, y + r - 4), fill=ALTIN)
        d.polygon([(x - r + 2, y + 2), (x + r - 2, y + 2), (x, y + r + 8)], fill=ALTIN)
        d.ellipse((x - 5, y - 9, x + 5, y + 1), fill=(248, 245, 239))
    elif tur == "telefon":
        d.rounded_rectangle((x - r + 3, y - r - 2, x + r - 3, y + r + 2), 5, outline=ALTIN, width=3)
        d.line((x - 4, y + r - 4, x + 4, y + r - 4), fill=ALTIN, width=3)
    elif tur == "web":
        d.ellipse((x - r, y - r, x + r, y + r), outline=ALTIN, width=3)
        d.ellipse((x - r // 2, y - r, x + r // 2, y + r), outline=ALTIN, width=2)
        d.line((x - r, y, x + r, y), fill=ALTIN, width=2)
    elif tur == "eposta":
        d.rectangle((x - r - 2, y - r + 3, x + r + 2, y + r - 3), outline=ALTIN, width=3)
        d.line((x - r - 2, y - r + 3, x, y + 2, x + r + 2, y - r + 3), fill=ALTIN, width=3)


def _sar(d, metin, yazi, genislik, en_cok=3):
    """Metni genişliğe göre satırlara böler (en çok n satır, sığmayan '…')."""
    satirlar, simdi = [], ""
    for soz in (metin or "").split():
        aday = f"{simdi} {soz}".strip()
        if d.textlength(aday, font=yazi) <= genislik or not simdi:
            simdi = aday
        else:
            satirlar.append(simdi)
            simdi = soz
    if simdi:
        satirlar.append(simdi)
    if len(satirlar) > en_cok:
        satirlar = satirlar[:en_cok]
        son = satirlar[-1]
        while son and d.textlength(son + "…", font=yazi) > genislik:
            son = son[:-1]
        satirlar[-1] = son.rstrip() + "…"
    return satirlar


def _logo(boy):
    """Logo: yuvarlak dışı tamamen saydam (köşelerdeki soluk beyazlık görünmesin)."""
    logo = Image.open(LOGO).convert("RGBA").resize((boy, boy), Image.LANCZOS)
    daire = Image.new("L", (boy * 4, boy * 4), 0)
    ImageDraw.Draw(daire).ellipse((6, 6, boy * 4 - 7, boy * 4 - 7), fill=255)
    daire = daire.resize((boy, boy), Image.LANCZOS)
    a = logo.getchannel("A")
    logo.putalpha(ImageChops.darker(a, daire))
    return logo


def _yazi_imi(genislik):
    """Logodaki 'BIENNA FUR / LEATHER CARPET' yazısı, zemini saydam (altın, parlaklıktan)."""
    kesit = Image.open(LOGO).convert("RGB").crop((50, 138, 310, 234))
    kesit = kesit.resize((genislik, round(kesit.height * genislik / kesit.width)), Image.LANCZOS)
    parlak = kesit.convert("L").point(lambda v: max(0, min(255, int((v - 25) * 2.4))))
    imi = Image.new("RGBA", kesit.size, ALTIN_ACIK + (0,))
    imi.paste(kesit, (0, 0))
    imi.putalpha(parlak)
    return imi


def _buyuk(yazi):
    """Türkçe büyük harf: 'Bayi' → 'BAYİ'."""
    return str(yazi or "").replace("i", "İ").upper()


def _ortala(d, kutu, metin, yazi, renk=KOYU):
    x0, y0, x1, y1 = kutu
    d.text(((x0 + x1) / 2, (y0 + y1) / 2), metin, font=yazi, fill=renk, anchor="mm")


# --- veri ---

def _toplu_satirlari(siparis, satirlar):
    return [(s.adet, s.aciklama, s.olcu_metni or "–", s.m2,
             f"{para(s.birim_fiyat, siparis.para_birimi, kirp=True)}/ad." if s.adetle else s.birim_fiyat, s.tutar)
            for s in satirlar]


def tablo_satirlari(siparis):
    """[(adet, açıklama, ölçü, m², m² fiyatı, tutar)] — ölçü satırlarından; yoksa siparişin kendisinden tek satır.
    📦 Toplu siparişte (2026-12-22) her ürün bir satır; adetle satılanda (dana post) fiyat 'adet' yazılı."""
    if hasattr(siparis, "form_satirlari"):
        ekler = siparis.ek_urunler
        if siparis.paket and ekler:  # paketin halıları, altında ek ürünler (ara başlık = düz yazı satırı)
            paket = siparis.paket_satirlari
            return [f"{siparis.paket.upper()} PAKETİ · {sum(s.adet for s in paket)} HALI", *_toplu_satirlari(siparis, paket),
                    "EK ÜRÜNLER", *_toplu_satirlari(siparis, ekler)]
        return _toplu_satirlari(siparis, siparis.form_satirlari)
    aciklama = siparis.form_aciklama
    if siparis.post_urunu_id:  # 🐄 dana post: adetle
        fiyat = f"{para(siparis.birim_fiyat, siparis.para_birimi, kirp=True)}/ad." if siparis.birim_fiyat else None
        return [(siparis.adet, aciklama, "–", None, fiyat, siparis.tutar)]
    kalemler = list(siparis.kalemler.all())
    satirlar = []
    if kalemler:
        tek = len(kalemler) == 1
        for i, k in enumerate(kalemler):
            satirlar.append((k.adet, aciklama if i == 0 else '"', sekilli_olcu(siparis.sekil, k.en_cm, k.boy_cm), k.m2,
                             k.birim_fiyat, k.tutar if not (tek and k.tutar is None) else siparis.tutar))
    else:
        olcu = siparis.olcu_metni.replace(" cm", "")
        satirlar.append((siparis.adet or 1, aciklama, olcu, siparis.toplam_m2, None, siparis.tutar))
    return satirlar


def toplam_satirlari(siparis):
    birim = BIRIM_KISA.get(siparis.para_birimi, siparis.para_birimi)
    satirlar = []
    if getattr(siparis, "indirim", None):
        satirlar.append(("ARA TOPLAM", para(siparis.ara_toplam, siparis.para_birimi), False))
        ad = "PAKET İND." if getattr(siparis, "ek_urunler", None) else "İNDİRİM"
        satirlar.append((f"{ad} %{Decimal(str(siparis.indirim)).normalize():f}", "−" + para(siparis.indirim_tutari, siparis.para_birimi),
                         False))
    satirlar.append((f"TOPLAM ({birim})", para(siparis.tutar, siparis.para_birimi), True))
    if siparis.tutar and siparis.on_odeme and siparis.on_odeme < siparis.tutar:
        satirlar.append(("ÖN ÖDEME", para(siparis.on_odeme, siparis.para_birimi), False))
    if siparis.tutar and siparis.odenen:
        satirlar.append(("ALINAN", para(siparis.odenen, siparis.para_birimi), False))
        satirlar.append(("KALAN", para(siparis.kalan, siparis.para_birimi) if siparis.kalan else "Ödendi", True))
    return satirlar


def siparis_resmi(siparis):
    """Formdaki halı resmi: müşteri fotoğrafı, bayi tasarımı ya da katalog fotoğrafı (yoksa None).
    Toplu siparişte satırların model resimleri yan yana (en çok 6)."""
    if hasattr(siparis, "form_satirlari"):
        kaynaklar = []
        for s in siparis.form_satirlari:
            foto = s.siparis.fotograflar.first() if s.siparis_id else None
            if foto is not None:
                kaynaklar.append((f"f{foto.pk}", foto.resim.path))
            elif s.katalog_modeli_id and s.katalog_modeli.resim:
                kaynaklar.append((s.katalog_modeli.kod, s.katalog_modeli.resim.path))
        return _kolaj(kaynaklar)
    try:
        foto = siparis.fotograflar.first()
        if foto is not None:
            return Image.open(foto.resim.path).convert("RGB")
        tasarim = getattr(siparis, "tasarim", None)
        if tasarim is not None:
            from .tasarim_views import (KatalogModeli, _hazir_onizleme, hali_gorsel, parcali_gorsel, parcali_mi,
                                        tasarim_temizle)

            veri = tasarim_temizle(tasarim.veri)
            model = KatalogModeli.objects.filter(kod=veri.get("katalog") or "").first() if veri.get("aynen") else None
            if model and model.resim:
                return Image.open(model.resim.path).convert("RGB")
            ciz = (lambda: parcali_gorsel.jpeg(veri, 700)) if parcali_mi(veri) else (lambda: hali_gorsel.jpeg(veri, 700))
            return Image.open(io.BytesIO(_hazir_onizleme(veri, 700, ciz))).convert("RGB")
        if siparis.katalog_modeli_id and siparis.katalog_modeli.resim:
            return Image.open(siparis.katalog_modeli.resim.path).convert("RGB")
    except Exception:  # resim yoksa form resimsiz çizilir
        return None
    return None


def _kolaj(kaynaklar):
    """[(anahtar, dosya yolu)] → en çok 6 resim yan yana (aynı model bir kez)."""
    resimler = []
    for anahtar, yol in kaynaklar:
        if anahtar in {r[0] for r in resimler}:
            continue
        try:
            resimler.append((anahtar, Image.open(yol).convert("RGB")))
        except Exception:
            continue
        if len(resimler) == 6:
            break
    if not resimler:
        return None
    sutun = 1 if len(resimler) == 1 else 2
    satir = (len(resimler) + sutun - 1) // sutun
    hucre_g, hucre_y = 290 // sutun, min(330 // satir, 290 // sutun * 4 // 3)
    im = Image.new("RGB", (hucre_g * sutun, hucre_y * satir), (255, 255, 255))
    for i, (_, r) in enumerate(resimler):
        r.thumbnail((hucre_g - 8, hucre_y - 8), Image.LANCZOS)
        x = (i % sutun) * hucre_g + (hucre_g - r.width) // 2
        y = (i // sutun) * hucre_y + (hucre_y - r.height) // 2
        im.paste(r, (x, y))
    return im


# --- çizim ---

TABLO_UST = 822  # ilk sayfada tablonun başı
DEVAM_UST = 190  # devam sayfalarında
SATIR = 56  # uzun listede satır boyu
TEK_SAYFA = 11  # buna kadar tek sayfa
ILK_SAYFA, ARA_SAYFA, SON_SAYFA = 20, 31, 20  # sayfaya sığan satır (ilk: altında toplam yok, son: altında toplam + imza)


def sayfalara_bol(satirlar):
    """Uzun liste A4 sayfalara bölünür: son sayfada toplam ve imza yerleri için yer kalır, en az 3 satır düşer."""
    if len(satirlar) <= TEK_SAYFA:
        return [satirlar]
    sayfalar, kalan, sinir = [], list(satirlar), ILK_SAYFA
    while not sayfalar or len(kalan) > SON_SAYFA:
        n = min(sinir, len(kalan) - 3)
        if isinstance(kalan[n - 1], str):  # ara başlık sayfa sonunda yalnız kalmasın
            n -= 1
        sayfalar.append(kalan[:n])
        kalan, sinir = kalan[n:], ARA_SAYFA
    return sayfalar + [kalan]


def sayfa_sayisi(siparis):
    return len(sayfalara_bol(tablo_satirlari(siparis)))


def ciz(siparis, ayar=None, resimli=True, sayfa=1):
    """Formun istenen sayfası (1'den başlar)."""
    bolumler = sayfalara_bol(tablo_satirlari(siparis))
    toplam = len(bolumler)
    sayfa = min(max(1, sayfa), toplam)
    satirlar, son = bolumler[sayfa - 1], sayfa == toplam
    if toplam == 1:
        n = max(EN_AZ_SATIR, len(satirlar))
        satir_boy = 88 if n <= EN_AZ_SATIR else max(SATIR, int(88 * EN_AZ_SATIR / n))
    else:
        n, satir_boy = len(satirlar), SATIR
    tablo_ust = TABLO_UST if sayfa == 1 else DEVAM_UST
    tablo_alt = tablo_ust + 99 + n * satir_boy
    fazla = max(0, tablo_alt - 1449) if son else 0
    im = _zemin(Y + fazla)
    d = ImageDraw.Draw(im)
    if sayfa == 1:
        _ust_bolum(im, d, siparis)
    else:
        baslik = _y("cormorant-700", 50)
        d.text((SOL, 110), "SİPARİŞ FORMU", font=baslik, fill=ALTIN, anchor="ls")
        d.text((SOL + d.textlength("SİPARİŞ FORMU", font=baslik) + 16, 110), "(devam)", font=_y("jakarta-400", 28), fill=SOLUK,
               anchor="ls")
        d.text((SAG, 74), _buyuk(siparis.musteri), font=_y("jakarta-700", 28), fill=KOYU, anchor="rm")
        d.text((SAG, 114), f"Teklif No: {siparis.siparis_no}", font=_y("jakarta-400", 26), fill=KOYU, anchor="rm")
    _tablo(d, siparis, satirlar, tablo_ust, n, satir_boy)
    if son:
        im = _alt_bolum(im, d, siparis, ayar, resimli, tablo_alt, fazla)
    else:
        d.text((SAG, tablo_alt + 26), "Devamı sonraki sayfada", font=_y("jakarta-400", 24), fill=SOLUK, anchor="rm")
        _serit(im)
    if toplam > 1:
        ImageDraw.Draw(im).text((G - 40, im.height - 30), f"Sayfa {sayfa} / {toplam}", font=_y("jakarta-600", 24),
                                fill=ALTIN_ACIK, anchor="rm")
    return im


def _ust_bolum(im, d, siparis):
    """Logo, firma bilgileri, başlık, müşteri / adres / tarih / teklif no."""
    # üst: logo, ayraç, firma bilgileri
    logo = _logo(400)
    golge = Image.new("L", (440, 440), 0)
    ImageDraw.Draw(golge).ellipse((24, 30, 420, 426), fill=90)
    im.paste(Image.new("RGB", golge.size, (120, 110, 100)), (118, 10), golge.filter(ImageFilter.GaussianBlur(12)))
    im.paste(logo, (138, 25), logo)
    d.line((621, 91, 621, 373), fill=(150, 140, 128), width=2)
    bilgi = _y("jakarta-400", 29)
    yx = 944
    _simge(d, "konum", yx, 128)
    for i, satir in enumerate(ADRES_SATIRLARI):
        d.text((993, 113 + i * 36), satir, font=bilgi, fill=KOYU, anchor="lm")
    _simge(d, "telefon", yx, 247)
    d.text((993, 247), TELEFONLAR, font=_y("jakarta-600", 30), fill=KOYU, anchor="lm")
    _simge(d, "web", yx, 297)
    d.text((993, 297), WEB, font=bilgi, fill=KOYU, anchor="lm")
    _simge(d, "eposta", yx, 347)
    d.text((993, 347), EPOSTA, font=bilgi, fill=KOYU, anchor="lm")

    # başlık
    baslik = _y("cormorant-700", 74)
    d.text((SOL + 18, 518), "TEKLİF / ", font=baslik, fill=KOYU, anchor="ls")
    x = SOL + 18 + d.textlength("TEKLİF / ", font=baslik)
    d.text((x, 518), "SİPARİŞ FORMU", font=baslik, fill=ALTIN, anchor="ls")
    for i in range(640):
        a = max(0.0, 1 - i / 640)
        renk = tuple(int(ALTIN[j] * a + 248 * (1 - a)) for j in range(3))
        d.line((SOL + 18 + i, 552, SOL + 18 + i, 554), fill=renk)

    # firma / adres / tarih / teklif no
    etiket = _y("jakarta-400", 30)
    d.text((SOL + 22, 648), "FİRMA ADI", font=etiket, fill=KOYU, anchor="lm")
    d.text((312, 648), ":", font=etiket, fill=KOYU, anchor="lm")
    ad_yazi = _y("jakarta-700", 42)
    musteri = _buyuk(siparis.musteri)
    while d.textlength(musteri, font=ad_yazi) > 830 and ad_yazi.size > 26:
        ad_yazi = _y("jakarta-700", ad_yazi.size - 2)
    d.text((366, 648), musteri, font=ad_yazi, fill=KOYU, anchor="lm")
    d.text((SOL + 22, 720), "ADRES", font=etiket, fill=KOYU, anchor="lm")
    d.text((312, 720), ":", font=etiket, fill=KOYU, anchor="lm")
    adres = (getattr(siparis, "adres", "") or getattr(siparis.musteri, "adres", "") or "").strip()
    if adres:
        adres_yazi = _y("jakarta-400", 28)
        sat = _sar(d, adres, adres_yazi, 830, 2)
        for i, s in enumerate(sat):
            d.text((366, 720 + i * 34 - (17 if len(sat) > 1 else 0)), s, font=adres_yazi, fill=KOYU, anchor="lm")
    else:
        d.text((366, 724), "." * 92, font=_y("jakarta-400", 22), fill=SOLUK, anchor="lm")
    sag = _y("jakarta-400", 30)
    tarih = (siparis.tarih or siparis.olusturma).strftime("%d.%m.%Y") if (siparis.tarih or siparis.olusturma) else ""
    for yy, ad, deger in ((655, "Tarih", tarih), (712, "Teklif No", siparis.siparis_no)):
        d.text((1234, yy), ad, font=sag, fill=KOYU, anchor="lm")
        d.text((1370, yy), ":", font=sag, fill=KOYU, anchor="lm")
        yazi = _y("jakarta-600", 30)
        while d.textlength(deger, font=yazi) > SAG - 1400 and yazi.size > 20:  # TS-2026-0006 tablo hizasını aşmasın
            yazi = _y("jakarta-600", yazi.size - 1)
        d.text((1400, yy), deger, font=yazi, fill=KOYU, anchor="lm")


def _tablo(d, siparis, satirlar, tablo_ust, n, satir_boy):
    birim = siparis.para_birimi
    kisa = BIRIM_KISA.get(birim, birim)
    d.rectangle((SOL, tablo_ust, SAG, tablo_ust + 99), fill=(24, 22, 20))
    d.line((SOL, tablo_ust + 99, SAG, tablo_ust + 99), fill=ALTIN, width=3)
    bas = _y("jakarta-700", 28)
    bas_kucuk = _y("jakarta-600", 21)
    basliklar = ["ADET", "AÇIKLAMA", "ÖLÇÜ (cm)", "m²", "BİRİM FİYAT", f"TUTAR ({kisa})"]
    for i, b in enumerate(basliklar):
        kutu = (SUTUN[i], tablo_ust, SUTUN[i + 1], tablo_ust + 99)
        if i == 4:
            d.text(((kutu[0] + kutu[2]) / 2, tablo_ust + 40), b, font=bas, fill=(250, 246, 238), anchor="mm")
            d.text(((kutu[0] + kutu[2]) / 2, tablo_ust + 72), f"({kisa}/m²)", font=bas_kucuk, fill=ALTIN_ACIK, anchor="mm")
        else:
            _ortala(d, kutu, b, bas, (250, 246, 238))
    for i in range(1, len(SUTUN) - 1):
        d.line((SUTUN[i], tablo_ust, SUTUN[i], tablo_ust + 99), fill=(90, 82, 72), width=2)
    hucre = _y("jakarta-400", 31 if satir_boy >= 80 else 26)
    hucre_k = _y("jakarta-600", 31 if satir_boy >= 80 else 26)
    ac_yazi = _y("jakarta-400", 29 if satir_boy >= 80 else 24)
    y0 = tablo_ust + 99
    for r in range(n):
        y1 = y0 + satir_boy
        if r < len(satirlar) and isinstance(satirlar[r], str):  # ara başlık: '🎁 … PAKETİ' / 'EK ÜRÜNLER'
            d.rectangle((SOL, y0, SAG, y1), fill=(241, 228, 204), outline=CIZGI, width=2)
            d.text((SOL + 24, (y0 + y1) / 2), satirlar[r], font=_y("jakarta-700", 27), fill=KOYU, anchor="lm")
            y0 = y1
            continue
        d.rectangle((SOL, y0, SAG, y1), outline=CIZGI, width=2)
        for i in range(1, len(SUTUN) - 1):
            d.line((SUTUN[i], y0, SUTUN[i], y1), fill=CIZGI, width=2)
        if r < len(satirlar):
            adet, aciklama, olcu, m2, fiyat, tutar = satirlar[r]
            _ortala(d, (SUTUN[0], y0, SUTUN[1], y1), str(adet), hucre)
            if aciklama == '"':
                _ortala(d, (SUTUN[1], y0, SUTUN[2], y1), '"', hucre)
            else:
                en_cok = 2 if satir_boy >= 80 else 1
                sat = _sar(d, aciklama, ac_yazi, SUTUN[2] - SUTUN[1] - 36, en_cok)
                adim = ac_yazi.size + 6
                bas_y = (y0 + y1) / 2 - adim * (len(sat) - 1) / 2
                for j, s in enumerate(sat):
                    d.text((SUTUN[1] + 18, bas_y + j * adim), s, font=ac_yazi, fill=KOYU, anchor="lm")
            _ortala(d, (SUTUN[2], y0, SUTUN[3], y1), olcu, hucre)
            _ortala(d, (SUTUN[3], y0, SUTUN[4], y1), sayi(m2) if m2 else "", hucre)
            _ortala(d, (SUTUN[4], y0, SUTUN[5], y1), (fiyat if isinstance(fiyat, str) else para(fiyat, birim, kirp=True)) if fiyat is not None else "", hucre)
            _ortala(d, (SUTUN[5], y0, SUTUN[6], y1), para(tutar, birim) if tutar is not None else "", hucre_k)
        y0 = y1


def _alt_bolum(im, d, siparis, ayar, resimli, tablo_alt, fazla):
    """Toplam kutusu, halı resmi, termin / havale, imza yerleri, alt şerit. Gerekirse sayfayı uzatır, resmi döndürür."""
    # toplam kutusu (sağda)
    ust = max(tablo_alt, 1449) + 32
    toplamlar = toplam_satirlari(siparis)
    ty = ust
    for etiket_yazi, deger, kalin in toplamlar:
        d.rectangle((956, ty, SAG, ty + 84), fill=(241, 228, 204), outline=(170, 150, 120), width=2)
        d.line((1236, ty, 1236, ty + 84), fill=(170, 150, 120), width=2)
        d.text((990, ty + 42), etiket_yazi, font=_y("jakarta-600" if kalin else "jakarta-400", 31), fill=KOYU, anchor="lm")
        d.text((SAG - 24, ty + 42), deger, font=_y("jakarta-700" if kalin else "jakarta-600", 38 if kalin else 32),
               fill=KOYU, anchor="rm")
        ty += 84

    # solda halı resmi, ortada termin / havale bilgisi
    x_metin = SOL
    resim = siparis_resmi(siparis) if resimli else None
    if resim is not None:
        resim.thumbnail((290, 330), Image.LANCZOS)
        kx, ky = SOL, ust
        d.rounded_rectangle((kx - 4, ky - 4, kx + resim.width + 4, ky + resim.height + 4), 8, fill=(255, 255, 255),
                            outline=(200, 190, 176), width=2)
        im.paste(resim, (kx, ky))
        x_metin = SOL + resim.width + 36
    genislik = 930 - x_metin
    my = ust + 6
    not_yazi = _y("jakarta-400", 26)
    if getattr(siparis, "paket", ""):  # 🎁 fuar paketi: adı ve şartları (KDV hariç, taksit)
        from .models import Paket
        aciklama = Paket.objects.filter(ad=siparis.paket).values_list("aciklama", flat=True).first() or ""
        d.text((x_metin, my), f"{siparis.paket.upper()} PAKETİ", font=_y("jakarta-700", 29), fill=ALTIN)
        my += 40
        for s in _sar(d, aciklama, not_yazi, genislik, 2):
            d.text((x_metin, my), s, font=not_yazi, fill=KOYU)
            my += 33
        my += 8
    if siparis.teslim_tarihi:
        d.text((x_metin, my), f"Termin: {siparis.teslim_tarihi:%d.%m.%Y}", font=_y("jakarta-700", 29), fill=KOYU)
        my += 40
        if siparis.durum == "odeme":
            for s in _sar(d, "Ödemeniz ulaşınca siparişiniz üretime alınır.", not_yazi, genislik, 2):
                d.text((x_metin, my), s, font=not_yazi, fill=SOLUK)
                my += 33
        my += 12
    odeme = getattr(siparis, "odeme_metni", "")
    if odeme:  # sipariş girilirken seçilen ödeme şekli
        for s in _sar(d, f"Ödeme: {odeme}", not_yazi, genislik, 2):
            d.text((x_metin, my), s, font=not_yazi, fill=KOYU)
            my += 33
        my += 8
    banka = (getattr(ayar, "banka_bilgisi", "") or "").strip() if ayar else ""
    if banka and siparis.tutar:
        d.text((x_metin, my), "HAVALE / EFT", font=_y("jakarta-700", 22), fill=ALTIN)
        my += 32
        for satir in banka.splitlines():
            for s in _sar(d, satir, not_yazi, genislik, 2):
                d.text((x_metin, my), s, font=not_yazi, fill=KOYU)
                my += 33
        for s in _sar(d, f"Açıklamaya sipariş numarasını ({siparis.siparis_no}) yazınız.", _y("jakarta-400", 22),
                      genislik, 2):
            d.text((x_metin, my + 2), s, font=_y("jakarta-400", 22), fill=SOLUK)
            my += 29
        my += 10
    temsilci = (getattr(ayar, "temsilci_telefon", "") or "").strip() if ayar else ""
    if temsilci:
        d.text((x_metin, my), f"Müşteri temsilcisi: {temsilci}", font=not_yazi, fill=KOYU)
        my += 36

    alt = max(my, ty, ust + (resim.height if resim is not None else 0)) + 30
    alt = max(alt, 1858 + fazla)
    d.text((SOL + 18, alt), TAKIP_NOTU, font=_y("cormorant-500i", 36), fill=KOYU, anchor="lm")
    d.line((SOL, alt + 44, SAG, alt + 44), fill=ALTIN, width=3)
    imza_y = alt + 135
    imza = _y("jakarta-400", 28)
    for xx, ad in ((SOL, "TESLİM EDEN :"), (598, "TESLİM ALAN :"), (1130, "TESLİM TARİHİ :")):
        d.text((xx, imza_y), ad, font=imza, fill=KOYU, anchor="lm")
        bas_x = xx + d.textlength(ad, font=imza) + 10
        d.text((bas_x, imza_y + 4), "." * 28, font=_y("jakarta-400", 22), fill=SOLUK, anchor="lm")

    boy_y = max(im.height, imza_y + 260)
    if boy_y > im.height:
        yeni = _zemin(boy_y)
        yeni.paste(im.crop((0, 0, G, im.height)), (0, 0))
        im = yeni
    _serit(im)
    return im


def _serit(im):
    """Alt şerit: altın kavis + siyah, ortada logo yazısı."""
    boy_y = im.height
    serit = boy_y - 200
    maske = Image.new("L", (G, boy_y), 0)
    md = ImageDraw.Draw(maske)
    md.ellipse((-G * 0.6, serit, G * 1.6, serit + 900), fill=255)
    im.paste((20, 18, 16), (0, 0), maske)
    for kalinlik, kaydir in ((5, -16),):
        ImageDraw.Draw(im).arc((-G * 0.6, serit + kaydir, G * 1.6, serit + 900 + kaydir), 180, 360, fill=ALTIN,
                               width=kalinlik)
    yazi = _yazi_imi(400)
    im.paste(yazi, ((G - yazi.width) // 2, boy_y - 92 - yazi.height // 2), yazi)


def pdf(siparis, ayar=None):
    sayfalar = [ciz(siparis, ayar, sayfa=n) for n in range(1, sayfa_sayisi(siparis) + 1)]
    tampon = io.BytesIO()
    sayfalar[0].save(tampon, "PDF", resolution=DPI, save_all=True, append_images=sayfalar[1:],
                     title=f"{siparis.siparis_no} sipariş formu", author="Bienna Fur")
    return tampon.getvalue()


def jpeg(siparis, ayar=None, genislik=1240, sayfa=1):
    im = ciz(siparis, ayar, sayfa=int(sayfa) if str(sayfa or "").isdigit() else 1)
    if genislik and genislik < im.width:
        im = im.resize((genislik, round(im.height * genislik / im.width)), Image.LANCZOS)
    tampon = io.BytesIO()
    im.save(tampon, "JPEG", quality=88, optimize=True)
    return tampon.getvalue()
