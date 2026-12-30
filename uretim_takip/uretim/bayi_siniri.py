"""Bayi hesapları üretim ekranlarını göremez: yalnızca tasarım stüdyosu ve kendi siparişleri."""

from django.conf import settings
from django.shortcuts import redirect

from .models import hesap_bayisi

IZINLI = ("/bayi/", "/tasarim/", "/medya/", "/cikis/", "/giris/", "/static/", "/manifest.webmanifest", "/sw.js",
          "/cevrimdisi/", "/saglik/", "/davet/", "/davet-kodu/", "/gor/", "/duyuru-dosyasi/", "/gizlilik/", "/hesap-silme/", "/hesabim/", "/v/", "/.well-known/",
          "/bildirim/abone/")
GOZ_ANAHTARI = "bayi_gozu"
GOZ_YOLLARI = ("/bayi/", "/tasarim/parcali/")
STUDYO = ("/tasarim/", "/tasarim/parcali/")  # tasarım stüdyoları yalnız yönetici (2026-11-05: bayiden kalktı)


def _secili_model_tasarimi(request):
    """Bayi parçalı stüdyoyu yalnız gerçekçi çizimi hazır modellerle açar (Sipariş ver → 🎨 Tasarla)."""
    from .parcali import BAYI_VITRINI, SECILI_MODELLER

    if request.path != "/tasarim/parcali/":
        return False
    kod = request.POST.get("katalog") if request.method == "POST" else request.GET.get("hazir")
    kod = (kod or "").upper()
    return kod in SECILI_MODELLER and kod in BAYI_VITRINI


def _eski_duzen():
    """Eski düzen (stüdyo bayiye açık) yalnız stüdyo testleri için ayardan açılır."""
    return getattr(settings, "STUDYO_BAYIYE_ACIK", False)


class BayiSiniri:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        kullanici = getattr(request, "user", None)
        request.bayi_gozu = False
        if kullanici is not None and kullanici.is_authenticated and not kullanici.is_staff:
            bayi = hesap_bayisi(kullanici)
            request.bayi = bayi
            if bayi is not None and not request.path.startswith(IZINLI):
                return redirect("bayi_ana")
            if bayi is not None and request.path in STUDYO and (not _eski_duzen() or not bayi.studyo_acik) \
                    and not _secili_model_tasarimi(request):
                return redirect("bayi_siparis")
        else:
            request.bayi = None
            # 👁 Bayi gözüyle (2026-12-02, kullanıcı): yönetici ve ofis seçtiği bayinin ekranlarını onun gibi görür ve
            # onun adına sipariş verebilir; yalnız bayi ekranlarında (/bayi/, /tasarim/parcali/), öteki sayfalar ofis gibi.
            if kullanici is not None and kullanici.is_authenticated and kullanici.is_staff \
                    and request.session.get(GOZ_ANAHTARI) and request.path.startswith(GOZ_YOLLARI):
                from .models import Musteri
                bayi = Musteri.objects.filter(pk=request.session[GOZ_ANAHTARI], bayi_hesaplari__isnull=False).first()
                if bayi is not None:
                    request.bayi, request.bayi_gozu = bayi, True
                else:
                    request.session.pop(GOZ_ANAHTARI, None)
        if request.path in STUDYO and not _eski_duzen() and kullanici is not None and kullanici.is_authenticated \
                and not kullanici.is_superuser and not (request.bayi is not None and _secili_model_tasarimi(request)):
            return redirect("bayi_siparis" if request.bayi is not None else "pano")
        return self.get_response(request)
