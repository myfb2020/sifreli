"""🧊 3B görünüm (2026-11-27): halının yüzey resmi + kabartma haritası (tarayıcıda Three.js ile kalın halı).

Yüzey resmi önizlemeyle aynı çizimden (fotoğraf esaslı ya da parça parça çizim) gelir, yalnız halının kendisi kırpılır
(arka zemin ve gölge yok). Kabartma haritası gri resimdir (128 = düz): biye yuvarlak ve kabarık, parça birleşimleri
(zig-zag dikişi) hafif çukur, lazer delikleri ve doku ayrıntısı resmin kendi ışığından (yüksek frekans) gelir; böylece
fotoğraf esaslı resimde de delikler tam yerinde çukur görünür.
"""

import io
import math

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from . import parcali as pc
from . import parcali_gorsel as pg

UZUN_KENAR = 1100  # telefonda yeterince keskin, sunucuda ~1 sn
KALINLIK_CM = 1.4  # suni deri halı (lamine + taban) yaklaşık kalınlığı
KOSE_CM = 3


def _resim(v, uzun_kenar):
    return pg.hali_cizimi(v, uzun_kenar)  # diskte hazırsa yeniden çizilmez (2026-12-18)


def _olcek(v, uzun_kenar):
    px = uzun_kenar / max(v["en"], v["boy"])
    return px, int(round(v["en"] * px)), int(round(v["boy"] * px))


def sekil(v):
    return "oval" if v.get("duzen") == "yuvarlak" or v.get("sekil") == "oval" else "dikdortgen"


def _dis(v, px, W, H):
    if sekil(v) == "oval":
        return pg._poli_maske((W, H), [(x * px, y * px) for x, y in pc.dis_hat(v)])
    dis = Image.new("L", (W, H), 0)
    ImageDraw.Draw(dis).rounded_rectangle((0, 0, W - 1, H - 1), radius=max(3, int(px * KOSE_CM)), fill=255)
    return dis


def yuzey(v, uzun_kenar=UZUN_KENAR):
    """Halının yalnız kendisi (RGB, en × boy oranında); kenar dışı (oval / yuvarlak köşe) komşu renkle doldurulur."""
    px, W, H = _olcek(v, uzun_kenar)
    tuval = _resim(v, uzun_kenar)
    pay = (tuval.width - W) // 2
    resim = tuval.crop((pay, pay, pay + W, pay + H)).convert("RGB")
    # kenar dışındaki açık arka zemin dokuya karışmasın (mip-map / süzme kenarda beyaz çizgi yapıyordu)
    dis = _dis(v, px, W, H)
    dolgu = resim.filter(ImageFilter.BoxBlur(max(2, int(px * 1.5))))
    return Image.composite(resim, dolgu, pg.genislet(dis, 3) if dis.getbbox() else dis)


def kabartma(v, resim, uzun_kenar=UZUN_KENAR):
    """Gri kabartma haritası (128 düz, açık = kabarık)."""
    px, W, H = _olcek(v, uzun_kenar)
    L = resim.convert("L")
    # 1) doku + lazer delikleri: resmin yerel ışık farkı (delikteki koyu alt zemin çukur, peluş tüyü pürüz)
    yerel = L.filter(ImageFilter.GaussianBlur(max(2, px * 0.9)))
    fark = ImageChops.subtract(L, yerel, scale=1, offset=128)  # 128 ± ayrıntı
    harita = fark.point(lambda q: max(0, min(255, int(128 + (q - 128) * 0.55))))
    # 2) parça birleşimleri (zig-zag dikişi): ince çukur
    dikis = Image.new("L", (W, H), 0)
    cizgi = ImageDraw.Draw(dikis)
    kalin = max(1, int(px * 0.35))
    for p in pc.parcalar(v):
        poli = [(x * px, y * px) for x, y in p["poli"]]
        if len(poli) > 2:
            cizgi.line(poli + [poli[0]], fill=255, width=kalin)
    dikis = dikis.filter(ImageFilter.GaussianBlur(max(1, px * 0.3)))
    harita = ImageChops.subtract(harita, dikis.point(lambda q: int(q * 0.22)))
    # 3) biye: dış kenarı saran yuvarlak boru (dıştan içe yükselir, sırtı kabarık, içe doğru iner)
    dis = _dis(v, px, W, H)
    if v.get("kenar") in ("biye", "lanfel"):
        b = max(3, int(px * (2.2 if v.get("kenar") == "biye" else 1.0)))
        yukseklik = 70 if v.get("kenar") == "biye" else 28
        profil = Image.new("L", (W, H), 0)
        onceki = ImageOps.expand(dis, 2, 0)
        for k in range(b):
            sonraki = pg.asindir(onceki, 3)
            halka = ImageChops.subtract(onceki, sonraki).crop((2, 2, 2 + W, 2 + H))
            t = (k + 0.5) / b
            profil.paste(int(yukseklik * math.sin(math.pi * min(1.0, t)) ** 0.7), (0, 0), halka)
            onceki = sonraki
        profil = profil.filter(ImageFilter.GaussianBlur(max(0.8, px * 0.25)))
        harita = ImageChops.add(harita, profil)
    harita = harita.filter(ImageFilter.GaussianBlur(0.6))
    return Image.composite(harita, Image.new("L", (W, H), 96), dis)  # kenar dışı (görünmez) biraz alçak


def dosyalar(v, uzun_kenar=UZUN_KENAR):
    """(yüzey JPEG, kabartma PNG) baytları. Tasarla bu halıyı az önce çizdiyse (700 / 1200) o çizim kullanılır
    (2026-12-18, 9. iş: 3B açılınca halı ikinci kez çiziliyordu, sunucuda ort. 2,7 sn)."""
    uzun_kenar = pg.hazir_cizim_boyu(v) or uzun_kenar
    resim = yuzey(v, uzun_kenar)
    t1, t2 = io.BytesIO(), io.BytesIO()
    resim.save(t1, "JPEG", quality=86)
    kabartma(v, resim, uzun_kenar).save(t2, "PNG", optimize=True)
    return t1.getvalue(), t2.getvalue()


def bilgi(v):
    """Tarayıcıdaki 3B sahne için ölçü + şekil (cm)."""
    return {"en": v["en"], "boy": v["boy"], "sekil": sekil(v), "kose": KOSE_CM, "kalinlik": KALINLIK_CM,
            "kenar": v.get("kenar") or ""}


def onbellekli(v, tur, uzun_kenar=UZUN_KENAR, uret=None):
    """'yuzey' (JPEG) ya da 'kabartma' (PNG) baytları; ikisi birlikte üretilir ve medya/onizleme/3b'de saklanır.
    uret: (yüzey, kabartma) baytlarını veren işlev (verilmezse v parçalı tasarım değerleridir)."""
    import hashlib
    import json
    from pathlib import Path

    from django.conf import settings

    from . import filigran
    from .tasarim_views import ONIZLEME_SURUM

    anahtar = hashlib.sha1(json.dumps([ONIZLEME_SURUM, "3b", uzun_kenar, v, filigran.SURUM], sort_keys=True,
                                      default=str).encode()).hexdigest()
    klasor = Path(settings.MEDIA_ROOT) / "onizleme" / "3b"
    yollar = {"yuzey": klasor / f"{anahtar}.jpg", "kabartma": klasor / f"{anahtar}.png"}
    try:
        if yollar[tur].exists():
            return yollar[tur].read_bytes()
    except OSError:
        pass
    yuzey_b, kabartma_b = uret() if uret else dosyalar(v, uzun_kenar)
    # 3B, Salonda gör ve Odamda gör halının yüzeyinde ortada yarı saydam logo (2026-12-21); kabartma temiz kalır
    yuzey_b = filigran.jpeg(yuzey_b, kalite=86, ara=False)
    try:
        klasor.mkdir(parents=True, exist_ok=True)
        yollar["yuzey"].write_bytes(yuzey_b)
        yollar["kabartma"].write_bytes(kabartma_b)
        eskiler = sorted(klasor.glob("*.jpg"), key=lambda d: d.stat().st_mtime)[:-300]
        for eski in eskiler:
            eski.unlink(missing_ok=True)
            eski.with_suffix(".png").unlink(missing_ok=True)
    except OSError:
        pass
    return yuzey_b if tur == "yuzey" else kabartma_b


SALON_BOYU = 700  # 2026-12-18 (11. iş): Salonda gör halısı; Tasarla önizlemesiyle aynı boy → çizim ortak, 1200'e göre ~3,5× hızlı
BOYLAR = (SALON_BOYU, UZUN_KENAR)


def boy_sec(deger):
    """İstekteki ?b= yalnız izinli boylardan biri olabilir (yoksa olağan 3B boyu)."""
    try:
        b = int(deger)
    except (TypeError, ValueError):
        return UZUN_KENAR
    return b if b in BOYLAR else UZUN_KENAR


def yanit(v, tur, uzun_kenar=UZUN_KENAR):
    import json

    from django.http import Http404, HttpResponse

    if tur not in ("yuzey", "kabartma") or v.get("duzen") != "halkali":
        raise Http404
    r = HttpResponse(onbellekli(v, tur, uzun_kenar), content_type="image/jpeg" if tur == "yuzey" else "image/png")
    r["X-Bilgi"] = json.dumps(bilgi(v))
    r["Cache-Control"] = "private, max-age=86400"
    return r


# --- Katalog fotoğrafından 3B (2026-11-27): deri / kürk ve çizimi olmayan modeller ---------------------------
KURK_KALINLIK_CM = 3.0
FOTO_NOTU = "Katalog fotoğrafından · görünüm temsilîdir"


def foto_mu(kod):
    from . import foto_temel
    return kod in foto_temel.KUTU and ((foto_temel.FOTO_KLASORU / f"{kod}.jpg").exists()
                                       or (foto_temel.DUZ_KLASORU / f"{kod}.jpg").exists())


def yuvarlak_mi(kod):
    """Fotoğraf kutusu yuvarlak işaretli model (TOS-064, SPC-734… gibi): ölçü tek çap, boy = en (2026-12-17)."""
    from . import foto_temel
    k = foto_temel.KUTU.get((kod or "").upper())
    return bool(k) and k[4] == "yuvarlak"


def foto_olcusu(kod, en=None, boy=None):
    """(en, boy, şekil): yazılan ölçü; yoksa fotoğrafın oranında, kısa kenar 160 cm (yuvarlakta çap 150)."""
    from . import foto_temel
    x0, y0, x1, y1, sekil_adi = foto_temel.KUTU[kod]
    sekil_ = "dikdortgen" if sekil_adi == "dikdortgen" else "oval"
    if sekil_adi == "yuvarlak":  # yuvarlak halı hep daire: yazılan ölçünün eni çaptır (2026-12-17; 160×230 oval çıkıyordu)
        cap = float(en or boy or 150.0)
        return cap, cap, sekil_
    if en and boy:
        return float(en), float(boy), sekil_
    w, h = max(1, x1 - x0), max(1, y1 - y0)
    kisa = 160.0
    if w <= h:
        return kisa, float(round(kisa * h / w / 10) * 10), sekil_
    return float(round(kisa * w / h / 10) * 10), kisa, sekil_


def _bos_kenari_kirp(resim, en_cok=0.08):
    """Fotoğraf kutusu halıdan biraz geniş kalmışsa kenardaki beyaz zemin şeritleri kırpılır (her kenarda en çok %8).
    Satır / sütunun %60'ından çoğu açık ve renksizse boş sayılır."""
    k = resim.convert("RGB").resize((max(1, resim.width // 2), max(1, resim.height // 2)))
    w, h = k.size
    veri = k.load()

    def bos(cizgi):
        acik = sum(1 for r, g, b in cizgi if min(r, g, b) > 225 and max(r, g, b) - min(r, g, b) < 18)
        return acik > len(cizgi) * 0.6

    # her kenarda, kenar şeridi içindeki EN İÇTEKİ boş çizgiye kadar kırpılır (dışta ince gri çerçeve çizgisi olabilir)
    sinir_x, sinir_y = int(w * en_cok), int(h * en_cok)
    sol = max([x + 1 for x in range(sinir_x) if bos([veri[x, y] for y in range(h)])], default=0)
    sag = min([x for x in range(w - sinir_x, w) if bos([veri[x, y] for y in range(h)])], default=w)
    ust = max([y + 1 for y in range(sinir_y) if bos([veri[x, y] for x in range(w)])], default=0)
    alt = min([y for y in range(h - sinir_y, h) if bos([veri[x, y] for x in range(w)])], default=h)
    pay = 1  # kenarda kalan yarım beyaz çizgi de gitsin
    kutu = (min(w, sol + (pay if sol else 0)) * 2, min(h, ust + (pay if ust else 0)) * 2,
            max(0, sag - (pay if sag < w else 0)) * 2, max(0, alt - (pay if alt < h else 0)) * 2)
    if kutu[2] - kutu[0] < resim.width * 0.6 or kutu[3] - kutu[1] < resim.height * 0.6:
        return resim
    return resim.crop(kutu)


def _oval_olcule(resim, W, H):
    """Oval katalog fotoğrafı W × H'ye getirilir: iki uçtaki yarım daireler bozulmaz, yalnız düz orta kısım uzar /
    kısalır (bütün resim çekilince uçlar basık kalıyor, düz kenarlı ovalin köşelerinde beyazlık çıkıyordu)."""
    yatik = W > H
    if yatik != (resim.width > resim.height):  # fotoğraf dik, halı enine (ya da tersi)
        resim = resim.transpose(Image.Transpose.ROTATE_90)
    if yatik:
        return _oval_olcule(resim.transpose(Image.Transpose.ROTATE_90), H, W).transpose(Image.Transpose.ROTATE_270)
    olcekli = resim.resize((W, max(W, int(round(resim.height * W / resim.width)))), Image.LANCZOS)
    uc = W // 2
    sonuc = Image.new("RGB", (W, H))
    orta = H - 2 * uc
    if orta > 0:
        kaynak = olcekli.crop((0, uc, W, max(uc + 1, olcekli.height - uc)))
        sonuc.paste(kaynak.resize((W, orta), Image.LANCZOS), (0, uc))
    sonuc.paste(olcekli.crop((0, 0, W, uc)), (0, 0))
    sonuc.paste(olcekli.crop((0, olcekli.height - (H - uc - max(0, orta)), W, olcekli.height)), (0, uc + max(0, orta)))
    # fotoğraftaki halının ucu tam yarım daire değilse köşede kalan beyaz zemin: halının biraz içerisiyle örtülür
    b = max(2, int(W * 0.05))
    ic = sonuc.resize((W + 2 * b, H + 2 * b), Image.LANCZOS).crop((b, b, b + W, b + H))
    k = sonuc.split()
    acik = ImageChops.darker(ImageChops.darker(k[0], k[1]), k[2])
    zemin = acik.point(lambda q: 255 if q > 236 else 0)
    for kose in ((0, 0), (W - 1, 0), (0, H - 1), (W - 1, H - 1)):
        if zemin.getpixel(kose) == 255:
            ImageDraw.floodfill(zemin, kose, 128)
    zemin = pg.genislet(zemin.point(lambda q: 255 if q == 128 else 0), 9)
    # beyaz halıda zemin halının içine taşmasın: yalnız kenardaki dar şerit örtülür
    from .saydam import oval_maske
    kenar = Image.new("L", (W, H), 255)
    kenar.paste(ImageChops.invert(oval_maske(W - 2 * b, H - 2 * b)), (b, b))
    return Image.composite(ic, sonuc, ImageChops.multiply(zemin, kenar).filter(ImageFilter.GaussianBlur(1)))


def foto_dosyalari(kod, en, boy, sekil_, uzun_kenar=UZUN_KENAR):
    """Katalog fotoğrafındaki halı yazılan ölçünün oranına getirilir (yüzey JPEG, kabartma PNG)."""
    from . import foto_temel
    resim, _ = foto_temel._foto(kod)
    if sekil_ != "oval":
        resim = _bos_kenari_kirp(resim)
    px = uzun_kenar / max(en, boy)
    W, H = int(round(en * px)), int(round(boy * px))
    from .saydam import _iceri, oval_maske
    resim = (_oval_olcule(_iceri(resim), W, H) if sekil_ == "oval" and not yuvarlak_mi(kod)
             else resim.resize((W, H), Image.LANCZOS))
    dis = Image.new("L", (W, H), 0)
    if sekil_ == "oval":
        dis = oval_maske(W, H)
    else:
        ImageDraw.Draw(dis).rounded_rectangle((0, 0, W - 1, H - 1), radius=max(3, int(px * KOSE_CM)), fill=255)
    # kenar dışındaki beyaz fotoğraf zemini dokuya karışmasın: halının kendi kenar rengiyle doldurulur
    ic = pg.asindir(dis, max(3, int(px * 1.5)) | 1)
    yuzey_ = Image.composite(resim, resim.filter(ImageFilter.BoxBlur(max(2, int(px * 2)))), ic)
    # kabartma: fotoğrafın yerel ışık farkı (kürk tüyü, deri dikişi, desen); kenara doğru hafif yuvarlanır
    L = yuzey_.convert("L")
    yerel = L.filter(ImageFilter.GaussianBlur(max(2, px * 1.2)))
    fark = ImageChops.subtract(L, yerel, scale=1, offset=128)
    harita = fark.point(lambda q: max(0, min(255, int(128 + (q - 128) * 0.7))))
    kenar = ImageChops.subtract(dis, pg.asindir(dis, max(3, int(px * 2)) | 1)).filter(ImageFilter.GaussianBlur(max(1, px)))
    harita = ImageChops.subtract(harita, kenar.point(lambda q: int(q * 0.25))).filter(ImageFilter.GaussianBlur(0.6))
    harita = Image.composite(harita, Image.new("L", (W, H), 96), dis)
    t1, t2 = io.BytesIO(), io.BytesIO()
    yuzey_.save(t1, "JPEG", quality=86)
    harita.save(t2, "PNG", optimize=True)
    return t1.getvalue(), t2.getvalue()


def foto_verisi(kod, en, boy, sekil_):
    """Fotoğraftan 3B'nin hazır resim adına giren bilgiler (3B, Salonda gör ve Odamda gör aynı resmi kullanır)."""
    from .saydam import sekil_surumu
    veri = {"foto3b": kod, "en": en, "boy": boy, "sekil": sekil_}
    if sekil_surumu(kod):
        veri["bicim"] = sekil_surumu(kod)
    return veri


def foto_yanit(kod, en, boy, tur, kalinlik=KALINLIK_CM):
    import json

    from django.http import Http404, HttpResponse

    if tur not in ("yuzey", "kabartma") or not foto_mu(kod):
        raise Http404
    en, boy, sekil_ = foto_olcusu(kod, en, boy)
    veri = foto_verisi(kod, en, boy, sekil_)
    icerik = onbellekli(veri, tur, uret=lambda: foto_dosyalari(kod, en, boy, sekil_))
    r = HttpResponse(icerik, content_type="image/jpeg" if tur == "yuzey" else "image/png")
    r["X-Bilgi"] = json.dumps({"en": en, "boy": boy, "sekil": sekil_, "kose": KOSE_CM, "kalinlik": kalinlik,
                               "kenar": "", "not": FOTO_NOTU})
    r["Cache-Control"] = "private, max-age=86400"
    return r
