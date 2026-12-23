"""Tüm sayfalarda kullanılan marka bilgisi."""

from functools import lru_cache

from django.contrib.staticfiles import finders
from django.templatetags.static import static

LOGO_ADAYLARI = ["uretim/marka/logo.svg", "uretim/marka/logo.png", "uretim/marka/logo.jpg", "uretim/marka/logo.webp"]


@lru_cache(maxsize=1)
def _logo_yolu():
    return next((yol for yol in LOGO_ADAYLARI if finders.find(yol)), None)


def marka(request):
    """Firma logosu `uretim/static/uretim/marka/logo.*` olarak konursa sol üst köşede gösterilir."""
    yol = _logo_yolu()
    from django.conf import settings
    return {"marka_logo": static(yol) if yol else None, "marka_adi": "BIENNA FUR",
            "ios_magaza": settings.IOS_MAGAZA, "android_magaza": settings.ANDROID_MAGAZA}  # telefon tarayıcısındaki mağaza bandı


def hesap(request):
    """İstasyon tabletinin bağlı olduğu istasyon (menü ve pano kısayolu için)."""
    from .models import hesap_istasyonu

    bayi = getattr(request, "bayi", None)
    ek = {}
    if bayi is not None:  # bayi üst çubuğunda 🔔: atölyeden gelen okunmamış mesaj
        from .models import SiparisMesaji
        ek["bayi_yeni_mesaj"] = SiparisMesaji.objects.filter(musteri=bayi, bayiden=False, okundu=False).count()
    return {"hesap_istasyonu": hesap_istasyonu(getattr(request, "user", None)), "bayi": bayi, **ek}


def tasarim(request):
    """Ofis menüsünde onay bekleyen (bayi tasarımı) sipariş sayısı."""
    kullanici = getattr(request, "user", None)
    if not getattr(kullanici, "is_staff", False):
        return {}
    from . import bildirim
    from .models import Siparis

    try:
        anahtar = bildirim.acik_anahtar()
    except Exception:  # bildirim anahtarı üretilemezse sayfa yine açılır
        anahtar = ""
    from .models import SiparisMesaji, TopluSiparis
    tekli = Siparis.objects.filter(durum="onay", toplu=None).count()  # toplu siparişin halıları tek tek sayılmaz
    toplu = TopluSiparis.objects.filter(durum="onay").count()
    return {"onay_bekleyen": tekli, "toplu_onay_bekleyen": toplu, "onay_toplam": tekli + toplu, "bildirim_anahtari": anahtar,
            "okunmamis_mesaj": SiparisMesaji.objects.filter(bayiden=True, okundu=False).count()}


def mesaj(request):
    """Menüde 💬 Mesajlar ve (ofiste) 📦 açık malzeme talebi rozetleri; bildirim anahtarı herkese (bayi dahil)."""
    if not getattr(getattr(request, "user", None), "is_authenticated", False):
        return {}
    from . import bildirim
    from .mesaj_views import calisan_mi, mesaj_sayilari

    try:
        anahtar = bildirim.acik_anahtar()
    except Exception:
        anahtar = ""
    return {"calisan": calisan_mi(request), "bildirim_anahtari": anahtar, **mesaj_sayilari(request)}
