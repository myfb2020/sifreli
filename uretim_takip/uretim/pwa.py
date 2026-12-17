"""Telefona 'uygulama' olarak kurulabilmek için manifest ve service worker."""

import json

from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt

from .models import Siparis, SiparisFotografi

# Önbellek sürümü: statik dosyalar değişince artırın, telefonlar yenisini indirir.
SURUM = "v7"


def manifest(request):
    return JsonResponse(
        {
            "id": "/",
            "name": "Bienna Fur",
            "short_name": "Bienna Fur",
            "description": "Halını tasarla, odanda gör · bayi siparişi ve atölye üretim takibi",
            "lang": "tr",
            "start_url": reverse("pano"),
            "scope": "/",
            "display": "standalone",
            "orientation": "any",
            "background_color": "#fcfbf9",
            "theme_color": "#fcfbf9",
            "icons": [
                {"src": static("uretim/ikon/ikon-192.png"), "sizes": "192x192", "type": "image/png"},
                {"src": static("uretim/ikon/ikon-512.png"), "sizes": "512x512", "type": "image/png"},
                {"src": static("uretim/ikon/ikon-maskable-512.png"), "sizes": "512x512", "type": "image/png",
                 "purpose": "maskable"},
            ],
            # Android: WhatsApp vb.'de fotoğrafı "Paylaş" ile doğrudan siparişe gönderme
            "share_target": {
                "action": reverse("paylas"), "method": "POST", "enctype": "multipart/form-data",
                "params": {"files": [{"name": "fotograflar", "accept": ["image/*"]}]},
            },
            "shortcuts": [
                {"name": "QR Okut", "url": reverse("qr_tara")},
                {"name": "İşlem Başlat", "url": reverse("islem_baslat")},
            ],
        },
        content_type="application/manifest+json",
        json_dumps_params={"ensure_ascii": False},
    )


@never_cache
def service_worker(request):
    onbellek = [
        reverse("cevrimdisi"),
        static("uretim/vendor/jsQR.js"),
        static("uretim/tarayici.js"),
        static("uretim/ikon/ikon-192.png"),
    ]
    js = render(request, "uretim/sw.js", {"surum": SURUM, "onbellek": json.dumps(onbellek),
                                          "paylas": reverse("paylas")}).content
    yanit = HttpResponse(js, content_type="application/javascript")
    yanit["Service-Worker-Allowed"] = "/"
    return yanit


def cevrimdisi(request):
    return render(request, "uretim/cevrimdisi.html")


@csrf_exempt  # paylaşım POST'u dışarıdan gelir; burada hiçbir şey kaydedilmez
@login_required
@permission_required("uretim.add_siparis", raise_exception=True)
def paylas(request):
    """Paylaşılan fotoğraflar: yeni sipariş mi, var olan siparişe mi? (Fotoğrafları service worker saklar.)

    Service worker yoksa (uygulama kurulmamış) POST doğrudan buraya gelir; o zaman kullanıcı yeniden denemeye yönlendirilir.
    """
    siparisler = (Siparis.objects.filter(durum__in=["onay", "odeme", "acik", "uretimde"]).select_related("musteri")
                  .order_by("-tarih", "-siparis_no")[:60])
    return render(request, "uretim/paylas.html", {"siparisler": siparisler, "en_cok": SiparisFotografi.EN_COK,
                                                  "dogrudan": request.method == "POST"})


def assetlinks(request):
    """Android mağaza uygulaması (TWA) bu siteyi adres çubuğu olmadan açabilsin: Digital Asset Links.
    Paket adı ve imza parmak izi ayardan (.env ANDROID_PAKET, ANDROID_SHA256 — virgülle birden çok)."""
    from django.conf import settings

    paket = getattr(settings, "ANDROID_PAKET", "")
    izler = [i.strip().upper() for i in getattr(settings, "ANDROID_SHA256", "").split(",") if i.strip()]
    veri = [{"relation": ["delegate_permission/common.handle_all_urls"],
             "target": {"namespace": "android_app", "package_name": paket, "sha256_cert_fingerprints": izler}}] \
        if paket and izler else []
    yanit = JsonResponse(veri, safe=False)
    yanit["Cache-Control"] = "max-age=3600"
    return yanit
