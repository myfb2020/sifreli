"""Sipariş fotoğrafları: yüklenirken küçültülür (sunucuda yer kaplamasın), sipariş ve katalog modeline bağlanır."""

import io

from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image, ImageOps, UnidentifiedImageError

from .models import KatalogModeli, KatalogSerisi, SiparisFotografi

UZUN_KENAR = 1600  # px; telefonda büyütünce yeterince net, dosya ~200 KB
ARSIV_KENAR = 600  # px; sevk edileli ARSIV_GUN gün olmuş siparişin fotoğrafı bu boya indirilir (~40 KB)
ARSIV_GUN = 182
MUSTERI_SERISI = "Müşteri modelleri"
MUSTERI_ONEKI = "MM"


class FotografHatasi(ValueError):
    pass


def kucult(dosya):
    """Yüklenen resmi döndürme bilgisine göre düzeltir, küçültür, JPEG yapar."""
    try:
        resim = Image.open(dosya)
        resim = ImageOps.exif_transpose(resim).convert("RGB")
    except (UnidentifiedImageError, OSError):
        raise FotografHatasi(f"“{getattr(dosya, 'name', 'dosya')}” bir resim değil.")
    resim.thumbnail((UZUN_KENAR, UZUN_KENAR), Image.LANCZOS)
    tampon = io.BytesIO()
    resim.save(tampon, "JPEG", quality=80, optimize=True)
    return tampon.getvalue()


def ekle(siparis, dosyalar):
    """Siparişe fotoğrafları ekler (en çok EN_COK). Eklenen sayıyı döndürür."""
    yer = SiparisFotografi.EN_COK - siparis.fotograflar.count()
    if len(dosyalar) > yer:
        raise FotografHatasi(f"Bir siparişe en çok {SiparisFotografi.EN_COK} fotoğraf eklenebilir"
                             f" (şu an {yer} yer var).")
    icerikler = [kucult(d) for d in dosyalar]  # önce hepsi denetlenir; biri bozuksa hiçbiri eklenmez
    for icerik in icerikler:
        kaydet(siparis, icerik)
    return len(icerikler)


def kaydet(siparis, icerik):
    foto = SiparisFotografi(siparis=siparis)
    foto.resim.save(f"{siparis.siparis_no}.jpg", ContentFile(icerik), save=True)
    return foto


# --- Form hatayla geri gelince seçilmiş fotoğraflar kaybolmasın (2026-12-30) -------------------------------------
TASLAK = "foto_taslak"  # medya alt klasörü + oturum anahtarı + formdaki gizli alan
TASLAK_GUN = 2


def taslak(request):
    """Kaydedilemeyen formun fotoğrafları saklanır: şablona {"anahtar", "adet"}; yoksa None. Yeni fotoğraf seçildiyse o."""
    import secrets
    import time
    from pathlib import Path

    from django.conf import settings

    if request.method != "POST":
        return None
    kayitlar = request.session.get(TASLAK, {})
    icerikler = []
    for dosya in request.FILES.getlist("fotograflar")[:SiparisFotografi.EN_COK]:
        try:
            dosya.seek(0)
            icerikler.append(kucult(dosya))
        except (FotografHatasi, ValueError):
            pass
    anahtar = request.POST.get(TASLAK, "")
    if not icerikler:
        return {"anahtar": anahtar, "adet": kayitlar[anahtar]} if anahtar in kayitlar else None
    klasor = Path(settings.MEDIA_ROOT) / TASLAK
    klasor.mkdir(parents=True, exist_ok=True)
    for eski in klasor.glob("*.jpg"):
        try:
            if eski.stat().st_mtime < time.time() - TASLAK_GUN * 86400:
                eski.unlink()
        except OSError:
            pass
    anahtar = secrets.token_hex(8)
    for n, icerik in enumerate(icerikler, 1):
        (klasor / f"{anahtar}_{n}.jpg").write_bytes(icerik)
    for eski in list(kayitlar)[:-4]:
        kayitlar.pop(eski, None)
    kayitlar[anahtar] = len(icerikler)
    request.session[TASLAK] = kayitlar
    return {"anahtar": anahtar, "adet": len(icerikler)}


def taslak_oku(request):
    """Formdaki taslak fotoğraflar [bayt] (yalnız bu oturumun sakladıkları)."""
    from pathlib import Path

    from django.conf import settings

    anahtar = request.POST.get(TASLAK, "")
    adet = request.session.get(TASLAK, {}).get(anahtar, 0)
    klasor = Path(settings.MEDIA_ROOT) / TASLAK
    yollar = [klasor / f"{anahtar}_{n}.jpg" for n in range(1, adet + 1)]
    return [y.read_bytes() for y in yollar if y.exists()]


@transaction.atomic
def modele_ekle(foto):
    """Fotoğraftan 'Müşteri modelleri' serisinde yeni katalog modeli (MM-001…); sipariş modelsizse ona bağlanır."""
    seri, _ = KatalogSerisi.objects.get_or_create(ad=MUSTERI_SERISI, defaults={"sira": 999})
    siparis = foto.siparis
    sira = max([int(k.rsplit("-", 1)[1]) for k in KatalogModeli.objects.filter(kod__startswith=f"{MUSTERI_ONEKI}-")
                .values_list("kod", flat=True) if k.rsplit("-", 1)[1].isdigit()] or [0]) + 1
    model = KatalogModeli(kod=f"{MUSTERI_ONEKI}-{sira:03d}", seri=seri,
                          notlar=f"{siparis.siparis_no} – {siparis.musteri}: {siparis.urun}")
    with foto.resim.open("rb") as f:
        model.resim.save(f"{model.kod}.jpg", ContentFile(f.read()), save=False)
    model.save()
    if siparis.katalog_modeli_id is None:
        siparis.katalog_modeli = model
        siparis.save(update_fields=["katalog_modeli"])
    return model


def arsiv_kucult(bugun=None):
    """Sevk edileli ~6 ay olmuş siparişlerin fotoğraflarını küçültür (silmez). (adet, kazanılan bayt) döner."""
    from datetime import timedelta

    from django.utils import timezone

    bugun = bugun or timezone.localdate()
    adet = kazanc = 0
    for foto in SiparisFotografi.objects.filter(kucultuldu=False, siparis__durum="sevk",
                                                siparis__sevk_tarihi__lte=bugun - timedelta(days=ARSIV_GUN)):
        try:
            eski = foto.resim.size
            with foto.resim.open("rb") as f:
                resim = Image.open(f)
                resim.load()
            resim = resim.convert("RGB")
            resim.thumbnail((ARSIV_KENAR, ARSIV_KENAR), Image.LANCZOS)
            tampon = io.BytesIO()
            resim.save(tampon, "JPEG", quality=70, optimize=True)
            ad = foto.resim.name
            foto.resim.delete(save=False)
            foto.resim.save(ad.rsplit("/", 1)[-1], ContentFile(tampon.getvalue()), save=False)
        except (OSError, UnidentifiedImageError, ValueError):
            foto.kucultuldu = True  # dosya yok/bozuk: bir daha denenmez
            foto.save(update_fields=["kucultuldu"])
            continue
        foto.kucultuldu = True
        foto.save(update_fields=["resim", "kucultuldu"])
        adet += 1
        kazanc += max(eski - foto.resim.size, 0)
    return adet, kazanc


def gunluk_arsiv_kucult():
    """Günde en çok bir kez çalışır (pano açılınca). Bugün çalıştıysa None, yoksa (adet, bayt)."""
    from django.utils import timezone

    from .models import SistemAyari

    bugun = timezone.localdate()
    ayar = SistemAyari.yukle()
    if ayar.son_foto_kucultme == bugun:
        return None
    SistemAyari.objects.filter(pk=ayar.pk).update(son_foto_kucultme=bugun)
    return arsiv_kucult(bugun)
