"""🏠 Odamda gör (2026-11-30): bağlantı oluştur (giriş yapmış hesap) → girişsiz sayfa + halı dosyası (1 gün)."""

import secrets
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, JsonResponse, QueryDict
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import ar, ucboyut
from .models import GorBaglantisi, KatalogModeli

SORGU_EN_COK = 6000
DOSYA_SAKLAMA = timedelta(days=2)


def _klasor():
    return Path(settings.MEDIA_ROOT) / "onizleme" / "ar"


def _temizlik():
    """Süresi geçmiş bağlantılar ve halı dosyaları silinir (yeni bağlantı açılırken)."""
    sinir = timezone.now() - DOSYA_SAKLAMA
    GorBaglantisi.objects.filter(son_gecerlilik__lt=sinir).delete()
    try:
        for dosya in _klasor().glob("*.glb"):
            if dosya.stat().st_mtime < sinir.timestamp():
                dosya.unlink(missing_ok=True)
    except OSError:
        pass


# --- kaynak: halının yüzey resmi + ölçüsü --------------------------------------------------------------------------
def _tasarim_degerleri(sorgu):
    from .parcali_views import _temizle
    v = _temizle(QueryDict(sorgu))
    if v.get("duzen") != "halkali":
        raise Http404
    return v


def _model(kod):
    return KatalogModeli.objects.select_related("seri").filter(kod=kod, aktif=True).first()


def kaynak(b, resimli=True):
    """{'yuzey', 'kabartma', 'en', 'boy', 'sekil', 'kalinlik', 'baslik', 'not'} — 3B görünümle aynı resimler.
    resimli=False: yalnız ölçü / başlık (sayfa hemen açılsın; resim hali.jpg / hali.glb istenince çizilir, 2026-12-02 hız)."""
    from .bayi_views import olcu_degerleri, olcuye_gore_mu, seri_turu

    if b.tur == "tasarim":
        v = _tasarim_degerleri(b.sorgu)
        baslik = f"{v['katalog']} · size özel renklerle" if v.get("katalog") else "Size özel tasarım"
        return _tasarim_kaynagi(v, baslik, resimli)
    model = _model(b.kod)
    if model is None:
        raise Http404
    if olcuye_gore_mu(b.kod):
        from . import parcali
        hd = parcali.hazir_degerler(b.kod)
        v = olcu_degerleri(b.kod, b.en or int(float(hd["en"])), b.boy or int(float(hd["boy"])))[0]
        if v is not None:
            return _tasarim_kaynagi(v, b.kod, resimli)
    if not ucboyut.foto_mu(b.kod):
        raise Http404
    en, boy, sekil = ucboyut.foto_olcusu(b.kod, b.en, b.boy)
    veri = {"foto3b": b.kod, "en": en, "boy": boy, "sekil": sekil}
    uret = lambda: ucboyut.foto_dosyalari(b.kod, en, boy, sekil)  # noqa: E731
    kurk = seri_turu(model.seri) == "deri"
    resimler = {"yuzey": ucboyut.onbellekli(veri, "yuzey", uret=uret), "kabartma": ucboyut.onbellekli(veri, "kabartma", uret=uret)} \
        if resimli else {}
    return {**resimler,
            "en": en, "boy": boy, "sekil": sekil, "baslik": b.kod,
            "kalinlik": ucboyut.KURK_KALINLIK_CM if kurk else ucboyut.KALINLIK_CM,
            "not": "Katalog fotoğrafından · tüyler kamerada düz görünür" if kurk else ucboyut.FOTO_NOTU}


def _tasarim_kaynagi(v, baslik, resimli=True):
    resimler = {"yuzey": ucboyut.onbellekli(v, "yuzey"), "kabartma": ucboyut.onbellekli(v, "kabartma")} if resimli else {}
    return {**resimler,
            "en": v["en"], "boy": v["boy"], "sekil": ucboyut.sekil(v), "kalinlik": ucboyut.KALINLIK_CM,
            "baslik": baslik, "not": ""}


# --- bağlantı oluştur ----------------------------------------------------------------------------------------------
def _sayi(deger, en_az, en_cok):
    from .bayi_views import _olcu_sayisi
    return _olcu_sayisi(deger, en_az, en_cok)


def _red(request, ileti, durum=403):
    """Odamda gör bağlantısı açılamadı: düğme nedenini yazabilsin (2026-12-16; önce yalnız 'açılamadı' çıkıyordu)."""
    if request.POST.get("git"):
        return HttpResponse(ileti, status=durum, content_type="text/plain; charset=utf-8")
    return JsonResponse({"hata": ileti}, status=durum)


@login_required
@require_POST
def gor_baglantisi(request):
    """POST tur=tasarim&sorgu=… ya da tur=model&kod=&en=&boy= → JSON {adres, bitis}; git=1 ise sayfaya gider."""
    from . import parcali

    bayi = getattr(request, "bayi", None)
    tur = request.POST.get("tur")
    alanlar = {"tur": tur}
    if tur == "tasarim":
        sorgu = request.POST.get("sorgu", "")[:SORGU_EN_COK]
        v = _tasarim_degerleri(sorgu)
        # bayi yalnız vitrin modellerinden tasarlar; ofis/yönetici bayi gözüyle her tasarımı açabilir (2026-12-16)
        if bayi is not None and not getattr(request, "bayi_gozu", False) and v.get("katalog") not in parcali.BAYI_VITRINI:
            return _red(request, "Bu tasarım için Odamda gör açılamıyor: önce Tasarla'da bir model seçin.")
        alanlar["sorgu"] = sorgu
        alanlar["kod"] = (v.get("katalog") or "")[:20]
    elif tur == "model":
        kod = (request.POST.get("kod") or "").upper()[:20]
        model = _model(kod)
        if model is None or (not model.bayiye_acik and not request.user.is_staff):
            return _red(request, "Bu model için Odamda gör açılamıyor.", 404)
        from .bayi_views import uc3_var
        if not uc3_var(kod):
            return _red(request, "Bu modelin 3 boyutlu görünümü yok.", 404)
        en, boy = _sayi(request.POST.get("en"), 40, 600), _sayi(request.POST.get("boy"), 40, 1000)
        alanlar.update(kod=kod, en=en if en and boy else None, boy=boy if en and boy else None)
    else:
        return _red(request, "Önce bir model seçin.", 400)
    _temizlik()
    olusturan = request.user
    if getattr(request, "bayi_gozu", False):  # ofis bayi gözüyle açtıysa müşteri 'Bayime yaz' ile bayiye yazar
        hesap = request.bayi.bayi_hesaplari.select_related("kullanici").first()
        olusturan = hesap.kullanici if hesap else request.user
    b = GorBaglantisi.objects.create(anahtar=secrets.token_urlsafe(18), olusturan=olusturan,
                                     son_gecerlilik=timezone.now() + timedelta(hours=GorBaglantisi.SURE_SAAT), **alanlar)
    yol = reverse("gor_sayfa", args=[b.anahtar])
    if request.POST.get("git") == "1":
        return redirect(yol)
    adres = (settings.SITE_ADRESI.rstrip("/") + yol) if settings.SITE_ADRESI else request.build_absolute_uri(yol)
    return JsonResponse({"adres": adres, "bitis": timezone.localtime(b.son_gecerlilik).strftime("%d.%m.%Y %H:%M")})


# --- girişsiz sayfa + dosyalar -------------------------------------------------------------------------------------
def _baglanti(anahtar):
    b = GorBaglantisi.objects.filter(anahtar=anahtar).first()
    if b is None:
        raise Http404
    return b


def gor_sayfa(request, anahtar):
    # silinmiş eski bağlantı ve bu arada kaldırılmış model de aynı sade 'süresi doldu' sayfasını görür (2026-12-30)
    b = GorBaglantisi.objects.filter(anahtar=anahtar).first()
    try:
        k = kaynak(b, resimli=False) if b is not None and b.gecerli else None
    except Http404:
        k = None
    if k is None:
        return render(request, "uretim/gor.html", {"bitti": True}, status=410)
    resim = reverse("gor_resim", args=[b.anahtar])
    from .models import hesap_bayisi
    from .showroom_views import _whatsapp
    bayi = hesap_bayisi(b.olusturan) if b.olusturan else None  # bağlantıyı açan bayi: müşteri ona yazar
    yaz = _whatsapp(bayi.telefon, f"Merhaba, {k['baslik']} ({k['en']:g}×{k['boy']:g} cm) halısını odamda gördüm, "
                    "bilgi almak istiyorum.") if bayi and bayi.telefon else ""
    return render(request, "uretim/gor.html", {
        "bayime_yaz": yaz, "bayi_adi": bayi.ad if yaz else "", "istek_var": bayi is not None,
        "b": b, "k": k, "olcu": f"{k['en']:g} × {k['boy']:g} cm" if k["sekil"] != "oval" or k["en"] != k["boy"]
        else f"Ø{k['en']:g} cm",
        "glb": reverse("gor_glb", args=[b.anahtar]), "resim": resim, "resim_tam": request.build_absolute_uri(resim),
        "kabartma": reverse("gor_kabartma", args=[b.anahtar]),
        "salon_bilgi": {"en": k["en"], "boy": k["boy"], "sekil": k["sekil"], "kalinlik": k["kalinlik"]},
        "bitis": timezone.localtime(b.son_gecerlilik)})


def gor_resim(request, anahtar):
    b = _baglanti(anahtar)
    if not b.gecerli:
        raise Http404
    r = HttpResponse(kaynak(b)["yuzey"], content_type="image/jpeg")
    r["Cache-Control"] = "max-age=3600"
    return r


def gor_kabartma(request, anahtar):
    """🛋 Salonda gör (müşteri bağlantısı): halının gri kabartma resmi (yüzey dokusu için)."""
    b = _baglanti(anahtar)
    if not b.gecerli:
        raise Http404
    veri = kaynak(b)["kabartma"]
    r = HttpResponse(veri, content_type="image/png" if veri[:4] == b"\x89PNG" else "image/jpeg")
    r["Cache-Control"] = "max-age=3600"
    return r


def gor_glb(request, anahtar):
    b = _baglanti(anahtar)
    if not b.gecerli:
        raise Http404
    from . import filigran
    yol = _klasor() / f"{b.anahtar}-f{filigran.SURUM}.glb"  # logo sürümü: eski (logosuz) model yeniden yapılır
    try:
        veri = yol.read_bytes() if yol.exists() else None
    except OSError:
        veri = None
    if veri is None:
        k = kaynak(b)
        veri = ar.glb(k["yuzey"], k["en"], k["boy"], k["sekil"], k["kalinlik"], k["kabartma"], ad=k["baslik"])
        try:
            yol.parent.mkdir(parents=True, exist_ok=True)
            yol.write_bytes(veri)
        except OSError:
            pass
    r = HttpResponse(veri, content_type="model/gltf-binary")
    r["Cache-Control"] = "max-age=3600"
    r["Access-Control-Allow-Origin"] = "*"  # Android Scene Viewer dosyayı kendisi indirir
    return r

