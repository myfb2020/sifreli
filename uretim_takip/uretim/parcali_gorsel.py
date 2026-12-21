"""Parçalı suni deri halının görseli: her parça kendi malzemesiyle, desen delikleri, nakış ve dikiş izleriyle."""

import hashlib
import io
import math
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

from . import hali_gorsel as hg
from . import parcali as pc
from . import tasarim_cizim as cizim

NAKIS_KLASORU = Path(__file__).resolve().parent / "tasarim_varlik" / "nakis"
KENAR_HEX = {"altin": "#d6b26a", "gumus": "#c2c5c9", "siyah": "#1c1b1a", "beyaz": "#f1ede4", "bej": "#cdbd9f"}



def _ikili_mi(maske):
    h = maske.histogram()
    return sum(h[1:255]) == 0


def _uclu(maske, en_cok):
    """3×3 penceredeki en büyük (en_cok) / en küçük değer: kaydırılmış kopyaların açığı / koyusu (gri maskede de
    MaxFilter(3) / MinFilter(3) ile aynı; pay olarak eklenen satır pencerede zaten olan değeri değiştirmez)."""
    w, h = maske.size
    sec = ImageChops.lighter if en_cok else ImageChops.darker
    dolgu = 0 if en_cok else 255
    e = ImageOps.expand(maske, 1, dolgu)
    yatay = sec(sec(e.crop((0, 1, w, h + 1)), e.crop((1, 1, w + 1, h + 1))), e.crop((2, 1, w + 2, h + 1)))
    e = ImageOps.expand(yatay, 1, dolgu)
    return sec(sec(e.crop((1, 0, w + 1, h)), e.crop((1, 1, w + 1, h + 1))), e.crop((1, 2, w + 1, h + 2)))


def asindir(maske, k):
    """MinFilter(k) ile aynı sonuç (kare pencere), çok daha hızlı (2026-11-24: rank süzgeçleri önizleme süresinin
    çoğunu alıyordu). Siyah-beyaz maskede yatay + dikey kutu ortalaması, gri maskede 3×3 için kaydırma."""
    if k <= 1:
        return maske
    if _ikili_mi(maske):
        r = k // 2
        esik = lambda q: 255 if q >= 253 else 0  # noqa: E731  pencerede tek siyah piksel ortalamayı ≥ 2,5 düşürür (k ≤ 101)
        yatay = maske.filter(ImageFilter.BoxBlur((r, 0))).point(esik)
        return yatay.filter(ImageFilter.BoxBlur((0, r))).point(esik)
    if k == 3:
        return _uclu(maske, False)
    return maske.filter(ImageFilter.MinFilter(k))


def genislet(maske, k):
    """MaxFilter(k) ile aynı sonuç, hızlı."""
    if k <= 1:
        return maske
    if _ikili_mi(maske):
        return ImageOps.invert(asindir(ImageOps.invert(maske), k))
    if k == 3:
        return _uclu(maske, True)
    return maske.filter(ImageFilter.MaxFilter(k))

def _hex(h):
    return hg._hex(h)


def _keten(boyut, renk, seed):
    """Keten görünümlü suni deri: renk + ince çapraz dokuma + yumuşak lekeler."""
    w, h = boyut
    taban = Image.new("RGB", boyut, _hex(renk))
    yatay = Image.effect_noise((max(1, w // 6), h), 40).resize(boyut)
    dikey = Image.effect_noise((w, max(1, h // 6)), 40).resize(boyut)
    dokuma = ImageChops.add(yatay, dikey, scale=2)
    leke = Image.effect_noise((max(2, w // 40), max(2, h // 40)), 60).resize(boyut, Image.BICUBIC)
    acik = Image.new("RGB", boyut, tuple(min(255, c + 22) for c in _hex(renk)))
    koyu = Image.new("RGB", boyut, tuple(max(0, c - 22) for c in _hex(renk)))
    taban = Image.composite(acik, taban, leke.point(lambda p: max(0, p - 140)))
    return Image.composite(koyu, taban, dokuma.point(lambda p: max(0, 150 - p) // 2))


@lru_cache(maxsize=12)
def _kadife(boyut, renk, px=4.0):
    """Kadife: geniş, yumuşak ışık dalgası (tüy yönü) + ince gren. 2026-11-18: eskiden rastgele açık lekeler
    (+45) siyah kadifede gri leke gibi görünüyordu ve her çizimde değişiyordu."""
    taban = Image.new("RGB", boyut, _hex(renk))
    koyu = sum(_hex(renk)) / 3 < 70
    parlak = Image.new("RGB", boyut, tuple(min(255, c + (16 if koyu else 22)) for c in _hex(renk)))
    w, h = boyut
    adim = max(8, int(px * 30))  # ~30 cm'lik ışık dalgası
    dalga = Image.effect_noise((max(3, w // adim + 2), max(3, h // adim + 2)), 40)
    dalga = dalga.filter(ImageFilter.GaussianBlur(0.8)).resize(boyut, Image.BICUBIC)
    dalga = dalga.point(lambda q: max(0, min(255, (q - 128) * 2 + 110)))
    gren = Image.effect_noise(boyut, 18).filter(ImageFilter.GaussianBlur(0.6)).point(lambda q: max(0, q - 110))
    return Image.composite(parlak, taban, ImageChops.add(dalga.point(lambda q: q // 2), gren.point(lambda q: q // 4)))


def ImageStat_ort(resim):
    return resim.resize((1, 1), Image.BOX).getpixel((0, 0))


@lru_cache(maxsize=24)
def _yumusak_yama_maskesi(w, h, r):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rectangle([r, r, w - r, h - r], fill=255)
    return m.filter(ImageFilter.GaussianBlur(r / 1.6))


def _yamali_doldur(kaynak, boyut, anahtar, kontrast=1.3):
    """Gerçek ölçüdeki malzeme fotoğrafını alana büyük, yumuşak kenarlı, bol örtüşen yamalarla döşer (rastgele yer,
    ayna ve ters; satırlar kaydırmalı): ne dev leke (bütün halıya gerilmiş numune) ne kare kare tekrar görünür.
    Örtüşmenin düşürdüğü açık-koyu farkı kontrast ile geri gelir."""
    import random
    kw, kh = kaynak.size
    if kw >= boyut[0] and kh >= boyut[1]:
        return kaynak.crop((0, 0) + tuple(boyut))
    pw, ph = max(8, int(kw * 0.9)), max(8, int(kh * 0.9))
    ax, ay = max(4, pw // 2), max(4, ph // 2)
    rast = random.Random(anahtar)  # aynı malzeme her çizimde aynı görünür
    ort = kaynak.resize((1, 1), Image.BOX).getpixel((0, 0))
    tuval = Image.new("RGB", tuple(boyut), ort)
    maske = _yumusak_yama_maskesi(pw, ph, max(2, min(pw, ph) // 3))
    for sira, y in enumerate(range(-ph // 3, boyut[1], ay)):
        for x in range(-pw // 3 - (ax // 2 if sira % 2 else 0), boyut[0], ax):
            sx, sy = rast.randint(0, kw - pw), rast.randint(0, kh - ph)
            yama = kaynak.crop((sx, sy, sx + pw, sy + ph))
            if rast.random() < 0.5:
                yama = ImageOps.mirror(yama)
            if rast.random() < 0.5:
                yama = ImageOps.flip(yama)
            tuval.paste(yama, (x + rast.randint(-ax // 3, ax // 3), y + rast.randint(-ay // 3, ay // 3)), maske)
    ort = tuval.resize((1, 1), Image.BOX).getpixel((0, 0))
    return Image.merge("RGB", [b.point(lambda q, o=o: max(0, min(255, round(o + (q - o) * kontrast))))
                               for b, o in zip(tuval.split(), ort)])


# 2026-12-02 yeni çekim (Süheyla): gümüş/altın varağın parıltısı küçük ölçekte de görünsün
BIENCA_DETAY = {"bienca_bn02": 1.5, "bienca_bn03": 1.5, "bienca_bn04": 1.5, "bienca_bn05": 1.4}
BIENCA_ZEMIN_KAT = 1.6  # zeminde Bienca baskısı numunenin ~1,6 katı ölçekte (katalog fotoğraflarındaki gibi)


@lru_cache(maxsize=16)
def _bienca_kaynak(ad, px, kat):
    """Bienca numunesi (gerçek ölçünün 'kat' katı), fotoğraftaki geniş ışık-gölge farkı silinmiş."""
    kaynak = hg._doku(ad)
    w = max(16, round(hg.DOKU_CM_OZEL.get(ad, 30) * kat * px))
    b = kaynak.resize((w, max(16, round(kaynak.height * w / kaynak.width))), Image.LANCZOS)
    gri = b.convert("L")
    ort = max(1, gri.resize((1, 1), Image.BOX).getpixel((0, 0)))
    genis = gri.filter(ImageFilter.GaussianBlur(max(4, b.width / 6)))
    duz = genis.point(lambda q: max(0, min(255, round(128 * ort / max(q, 1)))))
    sonuc = ImageChops.multiply(b, Image.merge("RGB", (duz,) * 3)).point(lambda q: min(255, q * 2))
    detay = BIENCA_DETAY.get(ad)
    if detay:  # dağınık ışıkta çekilmiş numune: küçülünce varak parıltısı kaybolmasın (yerel ayrıntı güçlenir)
        sonuc = Image.blend(sonuc.filter(ImageFilter.GaussianBlur(max(1.5, b.width / 90))), sonuc, detay)
    return sonuc


@lru_cache(maxsize=24)
def _kartela_dokusu(ad, boyut, px, kat=BIENCA_ZEMIN_KAT):
    """Rono / Bienca: atölye numune fotoğrafı (ışığı düzeltilmiş) gerçek ölçüsünde, ayna döşeme yerine
    büyük yumuşak geçişli yamalarla. Bienca (2026-11-18): numune bütün halıya gerilince desen 5–7 kat büyüyüp dev
    leke oluyordu → numune ~gerçek ölçüde yamalarla döşenir."""
    if ad.startswith("bienca"):
        return _yamali_doldur(_bienca_kaynak(ad, round(px, 3), kat), tuple(boyut), ad)
    kaynak = hg._doku(ad)
    # Rono: numunenin genel rengi ve hafif eskitme tonları bütün parçayı tek kaplar (kare kare tekrar görünmez);
    # ince dokuma gerçek ölçüsünde üstüne işlenir
    gri = kaynak.convert("L")
    bulanik = kaynak.filter(ImageFilter.GaussianBlur(max(2, kaynak.width / 40)))
    k = max(boyut[0] / kaynak.width, boyut[1] / kaynak.height)
    taban = bulanik.resize((max(1, round(kaynak.width * k)), max(1, round(kaynak.height * k))), Image.LANCZOS)
    taban = taban.crop(((taban.width - boyut[0]) // 2, (taban.height - boyut[1]) // 2,
                        (taban.width - boyut[0]) // 2 + boyut[0], (taban.height - boyut[1]) // 2 + boyut[1]))
    ort = ImageStat_ort(taban)
    taban = Image.blend(taban, Image.new("RGB", boyut, ort), 0.55)  # eskitme lekeleri yumuşak kalsın
    cm = hg.DOKU_CM_OZEL.get(ad, 15)
    w = max(12, round(cm * px))
    ince = kaynak.resize((w, max(12, round(kaynak.height * w / kaynak.width))), Image.LANCZOS).convert("L")
    ince = ImageChops.subtract(ince, ince.filter(ImageFilter.GaussianBlur(3)), 1, 128)  # yalnız dokuma ayrıntısı
    kes = min(8, ince.width // 4, ince.height // 4)  # bulanıklaştırmanın kenarda bıraktığı parlak şerit kesilir
    ince = ince.crop((kes, kes, ince.width - kes, ince.height - kes))
    # satır / sütun ortalaması 128'e çekilir: karonun üst-alt ve sağ-sol kenarı aynı tonda kalır (tekrar yerinde
    # yatay / dikey çizgi görünmesin)
    for boy in ((1, ince.height), (ince.width, 1)):
        ortalama = ince.resize(boy, Image.BOX).resize(ince.size, Image.NEAREST)
        ince = ImageChops.add(ImageChops.subtract(ince, ortalama, 1, 128), Image.new("L", ince.size, 0), 1, 0)
    ince = ince.point(lambda q: round(128 + (q - 128) * 0.7))
    doku = Image.new("L", boyut, 128)
    for sira, y in enumerate(range(0, boyut[1], ince.height)):
        kay = (sira * ince.width // 3) % ince.width  # tuğla gibi kaydırılır: tekrar sırası görünmesin
        for x in range(-kay, boyut[0], ince.width):
            doku.paste(ince, (x, y))
    return ImageChops.multiply(taban, Image.merge("RGB", (doku,) * 3)).point(lambda q: min(255, q * 2))


@lru_cache(maxsize=12)
def _bienca_ince(ad, boyut, px, bolum=3):
    """Dar bant için Bienca: baskı numunenin gerçek ölçüsünde (zeminden daha ince eskitme)."""
    return _kartela_dokusu(ad, boyut, px, kat=1.0)


def _metal_parilti(boyut, guc=0.45):
    """Altın / gümüş biye: çapraz yumuşak ışık bantları (fotoğraftaki metal parıltısı), 128 = değişmez."""
    W, H = boyut
    kucuk = Image.new("L", (64, 64))
    import math
    kucuk.putdata([round(128 + 127 * guc * math.sin((x + y) / 64 * math.pi * 3) ** 3)
                   for y in range(64) for x in range(64)])
    return kucuk.resize(boyut, Image.BICUBIC)


def _parlaklik(resim, maske):
    from PIL import ImageStat
    return ImageStat.Stat(resim.convert("L"), maske).mean[0] if maske.getbbox() else 128


@lru_cache(maxsize=24)
def _pelus(ad, boyut, px):
    """Peluş: tüy görünümü. Büyük yumuşak ton dalgaları (elle taranmış tüy), tüy yönünde ince çizgiler ve ince
    gren; fotoğraf karosu gibi tekrar etmez. 128 tabanlı katmanlar renge çarpılır."""
    w, h = boyut
    renk = _hex(pc.MALZEME_HEX[ad])
    koyu = sum(renk) / 3 < 70

    def gurultu(bw, bh, sigma, bulanik):
        g = Image.effect_noise((max(4, bw), max(4, bh)), sigma).filter(ImageFilter.GaussianBlur(bulanik))
        return g.resize(boyut, Image.BICUBIC)

    dalga = gurultu(w // max(8, int(px * 9)), h // max(8, int(px * 9)), 60, 1.2)       # ~9 cm'lik ton dalgaları
    tarak = gurultu(w // max(3, int(px * 1.2)), h // max(10, int(px * 7)), 45, 0.8)     # tüy yönünde çizgiler
    gren = Image.effect_noise(boyut, 26).filter(ImageFilter.GaussianBlur(0.5))
    guc = (0.34, 0.22, 0.30) if koyu else (0.16, 0.10, 0.14)
    ton = Image.new("L", boyut, 128)
    for katman, g in zip((dalga, tarak, gren), guc):
        ton = ImageChops.add(ton, katman.point(lambda q, g=g: int((q - 128) * g) + 128), 1, -128)
    taban = Image.new("RGB", boyut, tuple(min(255, c + (5 if koyu else 0)) for c in renk))
    sonuc = ImageChops.multiply(taban, Image.merge("RGB", (ton,) * 3)).point(lambda q: min(255, q * 2))
    if ad == "pelus_beyaz":  # beyaz peluş kare kare (~8 cm) parçalı; ekler hafif sıcak gölge (kullanıcı fotoğrafı 2026-12-01)
        from PIL import ImageDraw
        adim, cizgi = max(6, px * 8), Image.new("L", boyut, 0)
        c = ImageDraw.Draw(cizgi)
        kalin = max(1, round(px * 0.35))
        x = adim / 2
        while x < w:
            c.line([(x, 0), (x, h)], fill=255, width=kalin); x += adim
        y = adim / 2
        while y < h:
            c.line([(0, y), (w, y)], fill=255, width=kalin); y += adim
        cizgi = cizgi.filter(ImageFilter.GaussianBlur(max(0.6, px * 0.25))).point(lambda q: int(q * 0.55))
        ek = Image.new("RGB", boyut, (196, 188, 176))
        sonuc = Image.composite(ImageChops.multiply(sonuc, ek).point(lambda q: min(255, int(q * 1.08))), sonuc, cizgi)
    return sonuc


VARAKLAR = {"varak_altin", "varak_gumus", "varak_sampanya", "bakir_varak"}


@lru_cache(maxsize=8)
def _varak(ad, boyut, px):
    """Varak (altın/gümüş/şampanya/bakır yaprak): eskiden küçük yamalar ızgara gibi dizildiği için kare kare tekrar
    görünüyordu (2026-11-18) → numunenin 1,5 katı ölçekte büyük, örtüşen yamalar."""
    kaynak = hg._doku(ad)
    w = max(16, round(hg.DOKU_CM_OZEL.get(ad, 35) * 1.5 * px))
    kaynak = kaynak.resize((w, max(16, round(kaynak.height * w / kaynak.width))), Image.LANCZOS)
    return _yamali_doldur(kaynak, boyut, ad, kontrast=1.2)


def malzeme_dokusu(ad, boyut, px):
    if ad.startswith("pelus_"):
        return _pelus(ad, boyut, round(px, 3))
    if (ad.startswith("bienca_bn") or ad.endswith("_keten")) and hg._var_mi(ad):
        return _kartela_dokusu(ad, tuple(boyut), round(px, 3)).copy()
    if ad in VARAKLAR and hg._var_mi(ad):
        return _varak(ad, tuple(boyut), round(px, 3)).copy()
    if hg._var_mi(ad):
        return hg.doku_doldur(ad, boyut, px)
    if ad in cizim.BANT_HEX:
        return hg.malzeme(ad, boyut, px)
    if ad.endswith("_kadife"):
        return _kadife(tuple(boyut), pc.MALZEME_HEX[ad], round(px, 3)).copy()
    return _keten(boyut, pc.MALZEME_HEX[ad], ad)


@lru_cache(maxsize=8)
def motif_maskesi(boy):
    """Grek kare nakış motifi (atölyedeki nakış şeridindeki gibi): dört çeyrek, köşe parantezi + iç spiral."""
    n = max(8, boy)
    m = Image.new("L", (n * 4, n * 4), 0)
    d = ImageDraw.Draw(m)
    s = n * 4
    k = max(2, int(s * 0.055))

    def cizgi(pts):
        d.line([(x * s, y * s) for x, y in pts], fill=255, width=k, joint="curve")

    for fx in (False, True):
        for fy in (False, True):
            t = lambda pts: [((1 - x) if fx else x, (1 - y) if fy else y) for x, y in pts]  # noqa: E731
            cizgi(t([(0.46, 0.06), (0.06, 0.06), (0.06, 0.46)]))
            cizgi(t([(0.42, 0.2), (0.2, 0.2), (0.2, 0.42), (0.34, 0.42), (0.34, 0.31)]))
    return m.resize((boy, boy), Image.LANCZOS)


def _desen_serit(kod, uzunluk, bant):
    """Düz bir bant boyunca desen delikleri (yatay)."""
    if not kod or bant < 6:
        return Image.new("L", (max(1, uzunluk), max(1, bant)), 0)
    if hg.desen_bilgisi().get(kod, {}).get("tur") == "lz":
        return hg._lz_serit(kod, uzunluk, bant)
    tam = hg._kenar_desen_maskesi(kod, (uzunluk + 4 * bant, 6 * bant), bant)
    return tam.crop((2 * bant, 0, 2 * bant + uzunluk, bant))


def _halka_deseni(kod, boyut, merkez, r1, r2):
    """Halka boyunca desen: düz bant deseni küçük dilimler hâlinde çevrilerek halkaya dizilir."""
    b = max(6, int(r2 - r1))
    rm = (r1 + r2) / 2
    cevre = int(2 * math.pi * rm)
    serit = _desen_serit(kod, cevre, b)
    maske = Image.new("L", boyut, 0)
    dilim = max(4, b // 3)
    for x in range(0, cevre, dilim):
        parca = serit.crop((x, 0, x + dilim + 1, b))
        aci = x / rm + dilim / (2 * rm)
        dondu = parca.rotate(-math.degrees(aci) - 90, expand=True, resample=Image.BICUBIC)
        cx = merkez[0] + rm * math.cos(aci)
        cy = merkez[1] + rm * math.sin(aci)
        kat = Image.new("L", boyut, 0)
        kat.paste(dondu, (int(cx - dondu.width / 2), int(cy - dondu.height / 2)))
        maske = ImageChops.lighter(maske, kat)
    return maske


def _yol_deseni(kod, boyut, yol, bant):
    """Kapalı bir yol (px) boyunca desen: düz bant deseni küçük dilimler hâlinde yolun yönüne çevrilip dizilir."""
    b = max(6, int(bant))
    uzunluklar = [math.dist(yol[i - 1], yol[i]) for i in range(len(yol))]
    cevre = int(sum(uzunluklar))
    serit = _desen_serit(kod, cevre, b)
    maske = Image.new("L", boyut, 0)
    dilim = max(4, b // 3)
    i, gecilen = 0, 0.0
    for x in range(0, cevre, dilim):
        t = x + dilim / 2
        while i < len(yol) - 1 and gecilen + uzunluklar[(i + 1) % len(yol)] < t:
            gecilen += uzunluklar[(i + 1) % len(yol)]
            i += 1
        (x1, y1), (x2, y2) = yol[i], yol[(i + 1) % len(yol)]
        oran = (t - gecilen) / (uzunluklar[(i + 1) % len(yol)] or 1)
        cx, cy = x1 + (x2 - x1) * oran, y1 + (y2 - y1) * oran
        aci = math.degrees(math.atan2(y2 - y1, x2 - x1))
        parca = serit.crop((x, 0, x + dilim + 1, b))
        dondu = parca.rotate(-aci, expand=True, resample=Image.BICUBIC)
        maske.paste(dondu, (int(cx - dondu.width / 2), int(cy - dondu.height / 2)), dondu)
    return maske


def _halkali_desen(v, anahtar, boyut, px):
    """Halkalı tasarımda bir halkanın (ya da orta şeridin) desen delikleri."""
    W, H = boyut
    tur, no = anahtar
    if tur == "h":
        h = next(h for h in pc.halkalar(v) if h["no"] == no)
        if v["sekil"] == "oval":
            orta = h["d"] + h["gen"] / 2
            yol = [(x * px, y * px) for x, y in pc.stadyum_ofset(v["en"], v["boy"], orta)]
            return _yol_deseni(h["desen"], boyut, yol, h["gen"] * px)
        x0 = int(round(h["d"] * px))
        m = Image.new("L", boyut, 0)
        m.paste(hg._kenar_desen_maskesi(h["desen"], (W - 2 * x0, H - 2 * x0), h["gen"] * px), (x0, x0))
        return m
    p = next(p for p in pc.parcalar(v) if p.get("desen_anahtar") == anahtar)
    x0, y0, x1, y1 = pc.kutu(p["poli"])
    m = Image.new("L", boyut, 0)
    if p["yon"] == "dikey":
        serit = _desen_serit(p["desen"], int((y1 - y0) * px), int((x1 - x0) * px)).rotate(90, expand=True)
    else:
        serit = _desen_serit(p["desen"], int((x1 - x0) * px), int((y1 - y0) * px))
    m.paste(serit, (int(x0 * px), int(y0 * px)))
    return m


def _poli_maske(boyut, poli):
    m = Image.new("L", boyut, 0)
    ImageDraw.Draw(m).polygon(poli, fill=255)
    return m


def _poli_kutusu(poli, boyut, pay=2):
    """Çokgenin resimdeki kutusu (x0, y0, x1, y1), birkaç piksel paylı; resmin dışındaysa None."""
    xs, ys = [x for x, _ in poli], [y for _, y in poli]
    x0, y0 = max(0, math.floor(min(xs)) - pay), max(0, math.floor(min(ys)) - pay)
    x1, y1 = min(boyut[0], math.ceil(max(xs)) + pay + 1), min(boyut[1], math.ceil(max(ys)) + pay + 1)
    return (x0, y0, x1, y1) if x1 > x0 and y1 > y0 else None


def ciz(v, uzun_kenar=900, arka=(252, 251, 249), kose_cm=3):
    px = uzun_kenar / max(v["en"], v["boy"])
    W, H = int(round(v["en"] * px)), int(round(v["boy"] * px))
    boyut = (W, H)
    olc = lambda poli: [(x * px, y * px) for x, y in poli]  # noqa: E731
    parcalar = pc.parcalar(v)
    resim = Image.new("RGB", boyut, (0, 0, 0))
    dokular = {}
    bos_alt = v["desen_alti"] == "yok"  # delikler boş: altından halının altı (zemin) görünür
    alt = None if bos_alt else (malzeme_dokusu(v["desen_alti"], boyut, px) if v["desen_alti"].startswith("pelus_")
                                else hg.alt_katman(v["desen_alti"], boyut, px))
    delikler = Image.new("L", boyut, 0)

    # desen maskeleri (tüm halka/çerçeve için bir kez)
    desen_maskeleri = {}
    if v["duzen"] == "cerceve" or v["duzen"] in pc.IZGARALI:
        d = 0.0
        for gen, desen in ((v["dis_bant"], v["dis_desen"]), (v["ara"], ""), (v["ic_bant"], v["ic_desen"])):
            if gen and desen:
                x0 = int(round(d * px))
                m = Image.new("L", boyut, 0)
                m.paste(hg._kenar_desen_maskesi(desen, (W - 2 * x0, H - 2 * x0), gen * px), (x0, x0))
                desen_maskeleri[desen, gen, d] = m
            d += gen
    elif v["duzen"] == "yuvarlak" and v["desen"] and v["desen_halka"]:
        r2 = (v["cap"] / 2 - v["dis_halka"]) * px
        desen_maskeleri["halka"] = _halka_deseni(v["desen"], boyut, (W / 2, H / 2), r2 - v["desen_halka"] * px, r2)

    if v["duzen"] == "halkali":
        for p in parcalar:
            if p.get("desen_anahtar") and p["desen_anahtar"] not in desen_maskeleri:
                desen_maskeleri[p["desen_anahtar"]] = _halkali_desen(v, p["desen_anahtar"], boyut, px)

    golge_kaynak = Image.new("L", boyut, 0)
    ton = Image.new("L", boyut, 128)  # parçaların tüy / dokuma yönü: yatay ve dikey parça ışığı farklı yansıtır
    for sira, p in enumerate(parcalar):
        poli = olc(p["poli"])
        maske = _poli_maske(boyut, poli)
        # 2026-12-21 hız: parça yalnız kendi kutusunda işlenir (bütün resim boyunda yapıştırma / karıştırma yerine);
        # kutunun dışında maske zaten boş, sonuç piksel piksel aynı
        kt = _poli_kutusu(poli, boyut)
        if kt is None:
            continue
        m_k = maske.crop(kt)
        if p.get("tur") != "zemin" and not p.get("ara"):
            # 2026-11-18: fark eskiden ±6 idi; koyu kadife/antrasit zeminde parçalar kutu kutu görünüyordu.
            # Ara bant zeminle aynı malzeme: zeminle aynı ton (ayrı kutu gibi görünmesin)
            ton.paste(131 if p.get("yon") == "yatay" else 125 if p.get("yon") == "dikey" else 128 + (sira % 3 - 1) * 2,
                      kt, m_k)
        ince = p["malzeme"].startswith("bienca") and p.get("tur") != "zemin"
        if (p["malzeme"], ince) not in dokular:
            dokular[p["malzeme"], ince] = (_bienca_ince(p["malzeme"], boyut, round(px, 3)) if ince
                                           else malzeme_dokusu(p["malzeme"], boyut, px))
        katman = dokular[p["malzeme"], ince].crop(kt)
        if p["desen"]:
            if v["duzen"] == "halkali":
                delik = desen_maskeleri.get(p.get("desen_anahtar"))
            elif v["duzen"] == "yuvarlak":
                delik = desen_maskeleri.get("halka")
            else:
                delik = next((m for (kod, gen, d), m in desen_maskeleri.items() if kod == p["desen"]
                              and abs(min(p["en"], p["boy"]) - gen) < 0.6), None)
            if delik is not None:
                delik = ImageChops.multiply(delik.crop(kt), m_k)
                kenar = ImageChops.subtract(genislet(delik, 3), delik)
                if bos_alt:
                    delikler.paste(ImageChops.lighter(delikler.crop(kt), delik), kt)
                else:
                    katman = Image.composite(alt.crop(kt), katman, delik)
                # desen kenarı: açık bantta koyu çizgi, koyu bantta açık çizgi (delik koyu zeminde de okunsun)
                koyu = _parlaklik(katman, m_k) < 95
                cizgi_renk = (175, 165, 150) if koyu else (25, 20, 15)
                katman = Image.composite(Image.new("RGB", katman.size, cizgi_renk), katman,
                                         kenar.point(lambda q: int(q * 0.8) if koyu else q // 2))
            golge_kaynak.paste(ImageChops.lighter(golge_kaynak.crop(kt), m_k), kt)
        resim.paste(katman, kt, m_k)

    resim = ImageChops.multiply(resim, Image.merge("RGB", (ton,) * 3)).point(lambda q: min(255, q * 2))

    # nakış motifleri
    if v["duzen"] == "oval_serit" and v["nakis"] != "yok":
        _motifler(resim, "61.01", "gumus" if v["nakis"] == "grek_kare_gumus" else "altin",
                  [(x, y, v["motif"], v["motif"], 0) for x, y in pc.nakis_konumlari(v)], px)
    for p in parcalar:
        if p.get("motifler"):
            _motifler(resim, p["nakis"], v.get("iplik", "altin"), p["motifler"], px)

    # bantların gölgesi ve dikiş (zig-zag) izleri
    if golge_kaynak.getbbox():
        golge = _hafizada(_BULANIK_HAFIZA, ("bant", _maske_anahtari(golge_kaynak), px), lambda: ImageChops.subtract(
            golge_kaynak.filter(ImageFilter.GaussianBlur(max(2, px * 0.8))), golge_kaynak).point(lambda q: int(q * 0.2)))
        resim = Image.composite(Image.new("RGB", boyut, (0, 0, 0)), resim, golge)
    # kabartma: her parça dikiş yerinde hafifçe içe çöker (gölge), ortası ışık alır. Yalnız parçaların yerine
    # bağlı (renge değil) → işçi hafızasında (2026-12-21)
    def dikis_katmanlari():
        dikis = Image.new("L", boyut, 0)
        cizgi = ImageDraw.Draw(dikis)
        kalin = max(1, int(px * 0.3))
        egri = v.get("duzen") == "yuvarlak" or v.get("sekil") == "oval"
        gruplar = {}
        for p in parcalar:
            if p.get("tur") == "zemin":  # zemin parçaları arası ek yeri (rulo, madalyon için sol/sağ) görüntüde gösterilmez
                continue  # 140 cm'lik rulo ek yeri: üretim bilgisi, görüntüde gösterilmez
            if egri and p.get("halka"):  # ovalde bir bordürün yay parçaları: aralarındaki ek yeri çizilmez
                gruplar.setdefault(p["halka"], []).append(p)
                continue
            bolum = re.match(r"(.*) \d+/\d+$", p.get("ad", ""))
            if bolum:  # lazer tablasına (300 cm) sığmadığı için bölünen kenar: ek yeri üretim bilgisi, görüntüde çizilmez
                gruplar.setdefault(("bol", bolum.group(1)), []).append(p)
                continue
            poli = olc(p["poli"])
            cizgi.line(poli + [poli[0]], fill=255, width=kalin)
        for grup in gruplar.values():  # bordürün yalnız iç ve dış kenarı (2026-11-18: yay ekleri çizgi çizgi görünüyordu)
            birlesik = Image.new("L", boyut, 0)
            for p in grup:
                birlesik.paste(255, (0, 0), _poli_maske(boyut, olc(p["poli"])))
            birlesik = asindir(genislet(birlesik, 3), 3)  # yay arası boşluk kapanır
            dikis = ImageChops.lighter(dikis, ImageChops.subtract(birlesik, asindir(birlesik, kalin * 2 + 1)))
        yumusak = dikis.filter(ImageFilter.GaussianBlur(max(1.5, px * 1.2)))
        isik_kenar = ImageChops.offset(yumusak, -max(1, int(px * 0.6)), -max(1, int(px * 0.6)))
        isik_kenar = ImageChops.subtract(isik_kenar, yumusak).point(lambda q: int(q * 0.35))
        return yumusak.point(lambda q: int(q * 0.55)), isik_kenar, dikis.point(lambda q: int(q * 0.7))
    geometri = repr([(p.get("tur"), p.get("halka"), p.get("ad"), p["poli"]) for p in parcalar])
    dikis_golge, isik_kenar, dikis_iz = _hafizada(_BULANIK_HAFIZA, ("dikis", boyut, px, v.get("duzen"), v.get("sekil"),
                                                                     hashlib.blake2b(geometri.encode(), digest_size=16).digest()),
                                                  dikis_katmanlari)
    resim = Image.composite(Image.new("RGB", boyut, (20, 16, 12)), resim, dikis_golge)
    resim = Image.composite(Image.new("RGB", boyut, (255, 250, 240)), resim, isik_kenar)
    resim = Image.composite(Image.new("RGB", boyut, (48, 42, 36)), resim, dikis_iz)

    # kenar (biye / lanfel); dikdörtgen halının köşeleri katalogdaki gibi hafif yuvarlak
    if v.get("duzen") == "yuvarlak" or (v.get("sekil") == "oval"):
        dis = _poli_maske(boyut, olc(pc.dis_hat(v)))
    else:
        dis = Image.new("L", boyut, 0)
        ImageDraw.Draw(dis).rounded_rectangle((0, 0, W - 1, H - 1), radius=max(3, int(px * kose_cm)), fill=255)
    b = max(3, int(px * 2.2))
    dis_anahtar = _maske_anahtari(dis)
    serit, ic, biye_golge = _kenar_geometrisi(dis_anahtar, dis, b, px)
    delikler = ImageChops.subtract(delikler, serit)  # biye dış bordürün desen deliklerini kapatır (köşede siyah iz kalıyordu)
    kenar_renk = KENAR_HEX.get(v["kenar_renk"]) or pc.MALZEME_HEX.get(v["kenar_renk"], "#888888")
    kenar = (hg.malzeme(v["kenar_renk"], boyut, px) if v["kenar_renk"] in ("altin", "gumus")
             else malzeme_dokusu(v["kenar_renk"], boyut, px) if v["kenar_renk"] in pc.MALZEME_HEX
             else Image.new("RGB", boyut, _hex(kenar_renk)))
    metal = v["kenar_renk"] in ("altin", "gumus")
    if metal:
        parilti = _metal_parilti(boyut)
        if v["kenar_renk"] == "altin":  # fotoğraf dokusu soluk: katalogdaki altın biye daha doygun sarı
            from PIL import ImageEnhance
            kenar = ImageEnhance.Color(kenar).enhance(1.7)
        kenar = ImageChops.multiply(kenar, Image.merge("RGB", (parilti,) * 3)).point(lambda q: min(255, q * 2))
    if v["kenar"] == "biye":
        # biye halının kenarını saran yuvarlak boru: dış ve iç kenarı gölgede, üçte birinde parlak sırt
        profil = _biye_profili(dis_anahtar, dis, b, W, H, metal)
        kenar = ImageChops.multiply(kenar, Image.merge("RGB", (profil,) * 3)).point(lambda q: min(255, q * 2))
    resim.paste(kenar, (0, 0), serit)
    # biyenin içteki halıya düşen ince gölgesi (biye kabarık durur)
    resim = Image.composite(Image.new("RGB", boyut, (15, 12, 10)), resim, biye_golge)
    if v["kenar"] == "lanfel":
        # Lanfel (overlok): kenar şeridinin iç sınırında kesik kesik iplik izi.
        dikis = ImageChops.subtract(ic, asindir(ic, 3))
        kesik = Image.effect_noise(boyut, 120).point(lambda q: 255 if q > 128 else 0)
        noktalar = ImageChops.multiply(dikis, kesik)
        resim = Image.composite(Image.new("RGB", boyut, (70, 60, 45)), resim, noktalar)

    isik, egim = _isik_katmanlari(boyut)
    resim = ImageChops.multiply(resim, isik)
    # sol üstten yumuşak pencere ışığı (fotoğraftaki gibi): parlak alan biraz açılır
    resim = Image.composite(Image.new("RGB", boyut, (255, 252, 244)), resim, egim)
    # metal / varak parıltısı: ışığın vurduğu çapraz bantta parlak yerler (varak, metal) biraz daha parlar
    resim = _varak_parlat(resim, boyut)

    pay = int(uzun_kenar * 0.05)
    acik = sum(arka) / 3 > 128
    tuval = Image.new("RGB", (W + 2 * pay, H + 2 * pay), arka) if acik else _deri_zemin((W + 2 * pay, H + 2 * pay), arka)
    def hali_golgesi():
        g = Image.new("L", tuval.size, 0)
        g.paste(dis, (pay + int(px * 1.2), pay + int(px * 2.2)))
        return g.filter(ImageFilter.GaussianBlur(pay / 2.5)).point(lambda q: int(q * (0.42 if acik else 0.7)))
    golge = _hafizada(_BULANIK_HAFIZA, ("hali", dis_anahtar, tuval.size, pay, px, acik), hali_golgesi)
    tuval = Image.composite(Image.new("RGB", tuval.size, (40, 34, 28) if acik else (0, 0, 0)), tuval, golge)
    gorunur = ImageChops.subtract(dis, delikler)
    # lazer deliklerinden halının altı (koyu zemin) görünür; halının kalınlığı deliğin içine (sağ alta) gölge düşürür
    if delikler.getbbox():
        if acik and DELIK_GORUNUSU == "golge":
            # delikten görünen: malzemenin kendi koyu gölgesi (katalog fotoğraflarındaki gibi; simsiyah değil)
            golge_ton = resim.filter(ImageFilter.GaussianBlur(max(2, px * 1.5))).point(lambda q: int(q * 0.56))
            tuval.paste(golge_ton, (pay, pay), dis)
        elif acik:
            tuval.paste((58, 52, 47), (pay, pay), dis)
        d = max(2, int(px * 0.5))
        def derinlik():
            dr = Image.new("L", tuval.size, 0)
            dr.paste(gorunur, (pay + d, pay + d))
            return dr.filter(ImageFilter.GaussianBlur(max(1, px * 0.35))).point(lambda q: int(q * 0.75))
        derin = _hafizada(_BULANIK_HAFIZA, ("derin", _maske_anahtari(gorunur), tuval.size, pay, d, px), derinlik)
        tuval = Image.composite(Image.new("RGB", tuval.size, (0, 0, 0)), tuval, derin)
    tuval.paste(resim, (pay, pay), gorunur)
    return tuval


DELIK_GORUNUSU = "golge"  # "koyu": eski düz koyu kahve-gri


def _hafizada(sozluk, anahtar, hesapla, en_cok=16):
    """Küçük işçi hafızası (Image anahtar olamadığı için lru_cache yerine): en eski kayıt atılır."""
    if anahtar in sozluk:
        sozluk[anahtar] = sozluk.pop(anahtar)
        return sozluk[anahtar]
    deger = sozluk[anahtar] = hesapla()
    while len(sozluk) > en_cok:
        sozluk.pop(next(iter(sozluk)))
    return deger


_KENAR_HAFIZA, _BIYE_HAFIZA, _BULANIK_HAFIZA = {}, {}, {}


@lru_cache(maxsize=8)
def _isik_katmanlari(boyut):
    """Halıya düşen ışık: ortası açık yuvarlak geçiş (RGB çarpan) + sol üstten pencere ışığı (maske). Yalnız
    boya bağlı → hafızada (2026-12-21). Yalnız okunur."""
    isik = Image.radial_gradient("L").resize(boyut).point(lambda q: 255 - q // 7)
    egim = Image.new("L", (2, 2)); egim.putdata([34, 12, 12, 0])  # sol üst en açık, sağ alt hiç
    egim = egim.resize((4, 4), Image.NEAREST).resize(boyut, Image.BICUBIC).filter(ImageFilter.GaussianBlur(boyut[0] / 6))
    return Image.merge("RGB", (isik, isik, isik)), egim


def _maske_anahtari(maske):
    """Maskenin içeriğine göre kısa anahtar (aynı şekil + ölçü → aynı anahtar)."""
    return (maske.size, hashlib.blake2b(maske.tobytes(), digest_size=16).digest())


def _kenar_geometrisi(anahtar, dis, b, px):
    return _hafizada(_KENAR_HAFIZA, (anahtar, b, px), lambda: _kenar_geometrisi_hesapla(dis, b, px))


def _kenar_geometrisi_hesapla(dis, b, px):
    """Kenar şeridi (biye / lanfel), içteki halı ve biyenin içe düşen gölgesi: yalnız halının şekli ve ölçüsüne bağlı,
    renge değil → işçi hafızasında tutulur (2026-12-21). Dönen maskeler değiştirilmez (yalnız okunur)."""
    W, H = dis.size
    # resim kenarına dayanan hat süzgeçte aşınmaz (kenar piksel uzatılır): önce siyah pay eklenir
    genis = asindir(ImageOps.expand(dis, b + 2, 0), b * 2 + 1)
    ic = genis.crop((b + 2, b + 2, b + 2 + W, b + 2 + H))
    serit = ImageChops.subtract(dis, ic)
    biye_golge = ImageChops.subtract(ic, asindir(ic, max(3, int(px * 0.8)) | 1))
    biye_golge = biye_golge.filter(ImageFilter.GaussianBlur(max(1, px * 0.4))).point(lambda q: int(q * 0.45))
    return serit, ic, biye_golge


def _biye_profili(anahtar, dis, b, W, H, metal):
    return _hafizada(_BIYE_HAFIZA, (anahtar, b, W, H, metal), lambda: _biye_profili_hesapla(dis, b, W, H, metal))


def _biye_profili_hesapla(dis, b, W, H, metal):
    """Biye şeridinde dıştan içe ışık profili (128 = değişmez): kenarlar koyu, dıştan üçte birde parlak sırt.
    Yalnız şekil + ölçü + metal mi'ye bağlı: hafızada tutulur (anahtar = maskenin özeti; dis anahtara girmez)."""
    profil = Image.new("L", (W, H), 128)
    onceki = ImageOps.expand(dis, 2, 0)
    for k in range(b):
        sonraki = asindir(onceki, 3)
        halka = ImageChops.subtract(onceki, sonraki).crop((2, 2, 2 + W, 2 + H))
        t = (k + 0.5) / b
        deger = 0.62 + 0.55 * math.sin(math.pi * min(1, t * 1.25)) ** 1.5 + (0.18 if metal and 0.25 < t < 0.45 else 0)
        profil.paste(max(0, min(255, round(128 * deger))), (0, 0), halka)
        onceki = sonraki
    return profil.filter(ImageFilter.GaussianBlur(0.8))


@lru_cache(maxsize=4)
def _deri_zemin(boyut, arka):
    """Katalog fotoğraflarındaki gibi halının altında koyu, kabarcıklı deri zemin."""
    w, h = boyut
    k = Image.effect_noise((max(8, w // 4), max(8, h // 4)), 90).filter(ImageFilter.GaussianBlur(1.0))
    k = ImageOps.autocontrast(k).resize(boyut, Image.BICUBIC)
    kabarik = k.point(lambda q: 255 if q > 150 else int(q * 0.5)).filter(ImageFilter.GaussianBlur(1.5))
    isik = ImageChops.subtract(kabarik, ImageChops.offset(kabarik, 2, 2))
    zemin = Image.new("RGB", boyut, arka)
    zemin = Image.composite(Image.new("RGB", boyut, tuple(min(255, c + 26) for c in arka)), zemin,
                            isik.point(lambda q: min(255, q * 2)))
    golge = ImageChops.subtract(ImageChops.offset(kabarik, 2, 2), kabarik)
    return Image.composite(Image.new("RGB", boyut, (8, 7, 6)), zemin, golge.point(lambda q: min(255, q * 2)))


def _varak_parlat(resim, boyut):
    """Parlak (varak / metal) noktalar çapraz ışık bandında açılır; mat malzemelere neredeyse dokunmaz."""
    gri = resim.convert("L")
    parlak = gri.point(lambda q: max(0, q - 170) * 3)  # yalnız zaten parlak yerler
    bant = Image.new("L", (64, 64))
    bant.putdata([round(255 * max(0, math.cos((x + y - 52) / 64 * math.pi * 1.6)) ** 4) for y in range(64) for x in range(64)])
    bant = bant.resize(boyut, Image.BICUBIC)
    maske = ImageChops.multiply(parlak, bant).point(lambda q: int(q * 0.45))
    return Image.composite(Image.new("RGB", boyut, (255, 252, 240)), resim, maske)


@lru_cache(maxsize=64)
def nakis_maskesi(kod):
    """Atölyenin nakış kataloğundaki motifin şekli (L, 255 = iplik)."""
    yol = NAKIS_KLASORU / f"{kod.replace('.', '_')}.png"
    if not yol.exists():
        return motif_maskesi(200)
    return Image.open(yol).convert("L")


def _iplik_dokusu(iplik, boyut, px):
    renk = _hex(pc.IPLIK_HEX[iplik])
    if iplik in ("altin", "gumus"):
        return Image.blend(Image.new("RGB", boyut, renk), hg.malzeme(iplik, boyut, px), 0.5)
    taban = Image.new("RGB", boyut, renk)
    isik = Image.new("RGB", boyut, tuple(min(255, c + 35) for c in renk))
    return Image.composite(isik, taban, Image.effect_noise(boyut, 60).point(lambda q: max(0, q - 150)))


def _motifler(resim, kod, iplik, konumlar, px):
    """Nakış motiflerini (cx, cy, w, h, açı) yerlerine işler; motifin uzun kenarı w/h'nin uzun olanına gelir."""
    kaynak = nakis_maskesi(kod)
    for cx, cy, w, h, aci in konumlar:
        W, H = max(4, int(w * px)), max(4, int(h * px))
        m = kaynak
        if (m.width > m.height) != (W > H) and abs(W - H) > 2:
            m = m.rotate(90, expand=True)
        m = m.resize((W, H), Image.LANCZOS)
        if aci:
            m = m.rotate(-aci, expand=True, resample=Image.BICUBIC)
        doku = _iplik_dokusu(iplik, m.size, px)
        golge = m.filter(ImageFilter.GaussianBlur(max(1, px * 0.3))).point(lambda q: q // 3)
        x, y = int(cx * px - m.width / 2), int(cy * px - m.height / 2)
        resim.paste((40, 32, 20), (x + 1, y + 2), golge)
        resim.paste(doku, (x, y), m)


def nakis_ornegi(kod, iplik="altin", boy=160):
    """Motif seçim düğmesi için: açık zemin üstünde motif."""
    en, yuk = pc.MOTIF[kod]["en"], pc.MOTIF[kod]["boy"]
    olcek = (boy - 16) / max(en, yuk)
    im = Image.new("RGB", (boy, boy), (236, 231, 222))
    _motifler(im, kod, iplik, [(boy / 2 / olcek, boy / 2 / olcek, en, yuk, 0)], olcek)
    t = io.BytesIO()
    im.save(t, "PNG")
    return t.getvalue()


def parca_plani(v, uzun_kenar=700):
    """Ofis/atölye için: parçaların numaralı planı (açık zemin, çizgiler, P1, P2…)."""
    px = uzun_kenar / max(v["en"], v["boy"])
    pay = 20
    W, H = int(v["en"] * px) + 2 * pay, int(v["boy"] * px) + 2 * pay
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    renkler = {}
    yazi = ImageFont.load_default(size=max(12, int(uzun_kenar / 40)))
    palet = [(236, 226, 206), (210, 222, 236), (226, 236, 212), (240, 214, 214), (226, 216, 240), (244, 236, 200)]
    for p in pc.parcalar(v):
        renk = renkler.setdefault(p["malzeme"], palet[len(renkler) % len(palet)])
        poli = [(x * px + pay, y * px + pay) for x, y in p["poli"]]
        d.polygon(poli, fill=renk, outline=(60, 55, 50))
        cx = sum(x for x, _ in poli) / len(poli)
        cy = sum(y for _, y in poli) / len(poli)
        d.text((cx, cy), p["no"], fill=(30, 30, 30), anchor="mm", font=yazi)
    return im


@lru_cache(maxsize=32)
def ornek(ad, boy=240):
    """Malzeme seçim kutusu: kartela numunesi gibi; her malzeme kendi dokusunun okunacağı ölçekte (Rono dokuması
    yakından ~12 cm, Bienca varağı ~30 cm, peluş tüyü ~20 cm), hafif kumaş ışığı ve kenar gölgesiyle."""
    if ad.endswith("_keten"):
        px = boy / 12
    elif ad.startswith("bienca"):
        px = boy / 30
    elif ad in ("altin", "gumus"):
        px = boy / 15
    else:
        px = boy / 20
    if ad in ("altin", "gumus"):
        resim = hg.malzeme(ad, (boy, boy), px)
    else:
        resim = malzeme_dokusu(ad, (boy, boy), px)
    # numune ışığı: sol üstten yumuşak ışık, kenarlara doğru hafif gölge (düz renk kutusu gibi görünmesin)
    isik = Image.radial_gradient("L").resize((boy, boy)).point(lambda q: 255 - q // 5)
    egim = Image.linear_gradient("L").rotate(45, expand=False).resize((boy, boy)).point(lambda q: 235 + q // 12)
    resim = ImageChops.multiply(resim, Image.merge("RGB", (isik,) * 3))
    resim = ImageChops.multiply(resim, Image.merge("RGB", (egim,) * 3)).point(lambda q: min(255, int(q * 1.08)))
    t = io.BytesIO()
    resim.save(t, "JPEG", quality=88)
    return t.getvalue()


CIZIM_SINIR = 600      # medya/onizleme/cizim'de en çok bu kadar halı çizimi tutulur
CIZIM_BOYLARI = (1200, 700)  # 3B bu boylarda hazır çizim varsa onu kullanır (Tasarla 700, büyük görünüm 1200)


def _cizim_yolu(v, uzun_kenar):
    import hashlib
    import json
    from pathlib import Path

    from django.conf import settings

    from .tasarim_views import ONIZLEME_SURUM
    anahtar = hashlib.sha1(json.dumps([ONIZLEME_SURUM, "cizim", uzun_kenar, v], sort_keys=True, default=str).encode()).hexdigest()
    return Path(settings.MEDIA_ROOT) / "onizleme" / "cizim" / f"{anahtar}.jpg"


def hazir_cizim_boyu(v):
    """Bu tasarımın diskte hazır duran en büyük çiziminin boyu (yoksa None)."""
    for boy in CIZIM_BOYLARI:
        try:
            if _cizim_yolu(v, boy).exists():
                return boy
        except (OSError, TypeError, ValueError):
            return None
    return None


def hali_cizimi(v, uzun_kenar=900, _kaydet=True, foto_sart=False):
    """Halının çizimi (fotoğraf esaslı ya da parça parça). 2026-12-18 (hız, 9. iş): diskte saklanır; 3B görünüm
    Tasarla'nın az önce çizdiği resmi yeniden çizmeden kullanır."""
    from . import foto_temel  # katalog modelinde değişmeyen parçalar katalog fotoğrafından (2026-11-16)
    import os
    try:
        yol = _cizim_yolu(v, uzun_kenar)
    except (TypeError, ValueError):
        yol = None
    if yol is not None:
        try:
            if yol.exists():
                os.utime(yol)
                return Image.open(yol).convert("RGB")
        except OSError:
            pass
    resim = foto_temel.bilesik(v, uzun_kenar)
    if resim is None:
        if foto_sart:  # yalnız katalog fotoğrafından çizilebilen (ölçüye göre resim) istendi
            return None
        resim = ciz(v, uzun_kenar)
    if yol is not None and _kaydet:
        try:
            yol.parent.mkdir(parents=True, exist_ok=True)
            resim.convert("RGB").save(yol, "JPEG", quality=92)
            for eski in sorted(yol.parent.glob("*.jpg"), key=lambda d: d.stat().st_mtime)[:-CIZIM_SINIR]:
                eski.unlink(missing_ok=True)
        except OSError:
            pass
    return resim


def jpeg(v, uzun_kenar=900):
    t = io.BytesIO()
    hali_cizimi(v, uzun_kenar).convert("RGB").save(t, "JPEG", quality=85)
    return t.getvalue()


def plan_png(v, uzun_kenar=700):
    t = io.BytesIO()
    parca_plani(v, uzun_kenar).save(t, "PNG")
    return t.getvalue()


DESEN_KUTU = (264, 184)  # desen seçim kutusu (yatay: bordür boyunca desenin tekrarı görünsün)


def desen_ornegi(kod, malzeme, zemin, kenar_renk="altin", boy=None):
    """Desen seçim kutusu: bordürün DÜZ bir parçası yakından — üstte biye, ortada seçili malzemeden kesilmiş desen,
    altta biraz zemin (2026-12-18, kullanıcı: köşe görünüşünde desen küçük kalıyordu, zemin kutuyu kaplıyordu)."""
    from . import parcali as pc
    b = hg.desen_bilgisi().get(kod, {})
    gen = max(8.0, min(24.0, float(b.get("en_cm") or 14)))
    G, Y = DESEN_KUTU
    zemin_cm = 1.8
    yuk = gen + zemin_cm                      # biye bandın içinde (dış 2,2 cm) + bant + biraz zemin
    gen_cm = yuk * G / Y                      # kutunun cm genişliği
    # kutu, köşelere değmeyen üst bandın ortasından kesilir: köşeler (gen) + kutu + pay sığacak kadar halı
    # kısa, yatay halı: yalnız üst bant + biraz zemin çizilir (alan küçük → hızlı)
    yan, kisa = round(gen_cm + 2 * gen + 8), round(2 * gen + 24)
    v = pc.temizle({"duzen": "halkali", "sekil": "dikdortgen", "en": yan, "boy": kisa, "halka_sayisi": 1,
                    "h1_tur": "desenli", "h1_gen": gen, "h1_malzeme": malzeme, "h1_desen": kod, "zemin": zemin,
                    "orta": "duz", "madalyon": "yok", "kenar": "biye", "kenar_renk": kenar_renk, "desen_alti": "yok"}, {kod})
    px = min(Y / yuk, 12.0)                   # dar bantta çok büyük çizilmesin (biye çizimi pahalı), sonra büyütülür
    tam = ciz(v, int(yan * px)).convert("RGB")
    W = int(yan * px)
    pay = (tam.width - W) // 2
    x0 = int(tam.width / 2 - gen_cm * px / 2)
    y0 = pay                                  # halının üst kenarından (biye en üstte)
    kesit = tam.crop((x0, y0, x0 + int(gen_cm * px), y0 + int(yuk * px))).resize((G, Y), Image.LANCZOS)
    t = io.BytesIO()
    kesit.save(t, "JPEG", quality=86)
    return t.getvalue()
