"""İstasyon ekranları: her istasyonun tabletinde açık durur, yeni iş gelince uyarır."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from django.core.exceptions import ValidationError

from . import fotograf, oturum, servisler, uyarilar
from .forms import IstasyonTamirForm, KayitsizHaliForm, PinliForm
from .models import Asama, KatalogModeli, Siparis, UretimLotu, hesap_personeli


@login_required
def istasyon_secimi(request):
    gelen = uyarilar.gelenler()
    calisilan = uyarilar.calisilanlar()
    satirlar = []
    for asama in Asama.objects.filter(aktif=True):
        g = [k for k in gelen if k.asama.pk == asama.pk]
        c = [k for k in calisilan if k.asama.pk == asama.pk]
        satirlar.append({"asama": asama, "gelen": len(g), "calisilan": len(c),
                         "geciken": sum(1 for k in g + c if k.gecikti)})
    hatlar = {}  # 2026-12-16: suni deri hattı / deri hattı ayrı başlık altında
    adlar = dict(Asama.HATLAR)
    for s in satirlar:
        hatlar.setdefault(adlar.get(s["asama"].hat, ""), []).append(s)
    return render(request, "uretim/istasyon_secimi.html", {"satirlar": satirlar, "hatlar": list(hatlar.items())})


def _baglam(asama, sekme=None, kullanici=None):
    gelen = uyarilar.gelenler(asama)
    calisilan = uyarilar.calisilanlar(asama)
    # ⚡ Öncelikli: öne alınan ya da acil siparişlerin bu istasyondaki işleri (bekleyen + devam eden), sırasıyla
    oncelikli = sorted([k for k in calisilan + gelen if uyarilar.oncelikli_mi(k.siparis)], key=uyarilar.oncelik)
    ekran = reverse("istasyon_ekrani", args=[asama.pk])
    if sekme not in ("calisilan", "gelen", "oncelikli"):  # ilk açılış: devam eden iş varsa o liste, yoksa bekleyenler
        sekme = "calisilan" if calisilan else "gelen"
    hizli = lambda k: k.tur == "gelen" and servisler.hizli_bitirilir_mi(k.lot, asama)  # noqa: E731
    return {"gelen_bloklar": uyarilar.bloklar(gelen, hizli), "calisilan_bloklar": uyarilar.bloklar(calisilan),
            "oncelikli_bloklar": uyarilar.bloklar(oncelikli, hizli),
            "asama": asama, "gelen": gelen, "calisilan": calisilan, "oncelikli": oncelikli,
            "oncelikli_geciken": sum(1 for k in oncelikli if k.gecikti),
            "oncelik_yetkisi": kullanici is not None and servisler.oncelik_yetkisi(kullanici),
            "tamir_istasyonu": servisler.tamir_istasyonu_mu(asama),
            "geciken": sum(1 for k in gelen + calisilan if k.gecikti),
            "gelen_geciken": sum(1 for k in gelen if k.gecikti),
            "calisilan_geciken": sum(1 for k in calisilan if k.gecikti),
            "sekme": sekme, "ekran_adresi": ekran,
            # işi başlatınca ekrana "Devam eden" listesiyle dönülür
            "ekran_devam_adresi": f"{ekran}?sekme=calisilan"}


@login_required
def istasyon_ekrani(request, pk):
    asama = get_object_or_404(Asama, pk=pk, aktif=True)
    oturum.kaydet(request, "istasyon", asama=asama)
    from .mesaj_views import SON_ISTASYON
    request.session[SON_ISTASYON] = asama.pk  # bu tablet bu istasyonun mesajlarını görür, mesajı bu istasyondan gider
    return render(request, "uretim/istasyon_ekrani.html", _baglam(asama, request.GET.get("sekme"), request.user))


CSRF_YERI = "__CSRF_ANAHTARI__"


@login_required
def istasyon_parca(request, pk):
    """Ekranın kendini yenilemesi için yalnızca liste kısmı (20 sn'de bir).

    Hız (2026-11-24): anahtar = istasyon + hesabın düğme yetkileri + değişiklik sayacı + dakika. Tablet son aldığı
    anahtarı gönderir: aynıysa hiçbir şey hesaplanmaz (204). Değiştiyse liste bir kez hazırlanır ve aynı istasyona
    bakan öteki tabletler de onu kullanır (önbellek); liste gerçekten aynıysa yine 204 (sürüm). Süreler dakikada bir
    güncellenir.
    """
    import hashlib
    import re

    from django.core.cache import cache
    from django.middleware.csrf import get_token
    from django.template.loader import render_to_string
    from django.utils import timezone

    from . import degisiklik

    asama = get_object_or_404(Asama, pk=pk, aktif=True)
    kullanici = request.user
    yetki = servisler.oncelik_yetkisi(kullanici)
    anahtar = (f"ist{asama.pk}-{int(kullanici.is_staff)}{int(kullanici.is_superuser)}{int(yetki)}-"
               f"{degisiklik.numara()}-{timezone.now():%Y%m%d%H%M}")
    if request.headers.get("X-Son-Anahtar") == anahtar:
        yanit = HttpResponse(status=204)
        yanit["X-Anahtar"] = anahtar
        return yanit
    kayit = cache.get(anahtar)
    if kayit is None:
        html = render_to_string("uretim/_istasyon_parca.html", _baglam(asama, kullanici=kullanici), request=request)
        # formlardaki güvenlik anahtarı her tablette başka: önbellekte yer tutucu, gönderirken tabletin kendi anahtarı
        icerik = re.sub(r'(name="csrfmiddlewaretoken" value=")[^"]*"', r'\1' + CSRF_YERI + '"', html)
        kayit = (icerik, hashlib.sha1(icerik.encode()).hexdigest()[:16])
        cache.set(anahtar, kayit, 120)
    icerik, surum = kayit
    if request.headers.get("X-Son-Surum") == surum:
        yanit = HttpResponse(status=204)
    else:
        yanit = HttpResponse(icerik.replace(CSRF_YERI, get_token(request)))
    yanit["X-Surum"] = surum
    yanit["X-Anahtar"] = anahtar
    return yanit


@login_required
@require_POST
def oncelik_degistir(request, pk):
    """⚡ Öne al / ↑ / ↓ / ✕: ofis, yönetici ve lazer ustası."""
    if not servisler.oncelik_yetkisi(request.user):
        raise PermissionDenied
    siparis = get_object_or_404(Siparis, pk=pk)
    islem = request.POST.get("islem")
    if islem in ("ekle", "cikar", "yukari", "asagi"):
        servisler.oncelik_degistir(siparis=siparis, islem=islem)
        if islem == "ekle":
            messages.success(request, f"{siparis.siparis_no} öncelikli işlere eklendi.")
    geri = request.POST.get("geri", "")
    if not url_has_allowed_host_and_scheme(geri, allowed_hosts={request.get_host()}):
        geri = reverse("siparis_detay", args=[siparis.pk])
    return redirect(geri)


def _tamir_onerisi(asama, no="", model=""):
    """Sipariş numarası ya da model koduna göre işaretli gelecek istasyonlar: ([pk, …], yol biliniyor mu)."""
    siparis = (Siparis.objects.filter(siparis_no=no.strip().upper()).select_related("katalog_modeli__seri", "tasarim").first()
               if no.strip() else None)
    katalog = (KatalogModeli.objects.filter(kod=model.strip().upper()).select_related("seri").first()
               if model.strip() else None)
    oneri, bilinen = servisler.tamir_onerisi(asama, siparis=siparis, model=katalog)
    return [a.pk for a in oneri], bilinen


@login_required
def istasyon_tamir_yolu(request, pk):
    """Tamir formunda sipariş no / model yazılınca işaretlenecek istasyonlar (JSON)."""
    asama = get_object_or_404(Asama, pk=pk, aktif=True)
    oneri, bilinen = _tamir_onerisi(asama, request.GET.get("no", ""), request.GET.get("model", ""))
    return JsonResponse({"istasyonlar": oneri, "bilinen": bilinen})


@login_required
def istasyon_tamir(request, pk):
    """🔧 Tamir (her istasyonda): müşteriden dönen ya da üretimde fark edilen halı. İstasyon tamirin geçeceği yerleri
    işaretler (kendi istasyonu + programın bildiği sonrakiler işaretli gelir); iş ilk istasyonun Bekleyen listesine düşer."""
    asama = get_object_or_404(Asama, pk=pk, aktif=True)
    if not servisler.tamir_istasyonu_mu(asama):
        raise PermissionDenied
    kayitsiz = request.GET.get("kayitsiz") == "1" or request.POST.get("kayitsiz") == "1"
    veri = request.POST if request.method == "POST" else request.GET
    yazilan = (veri.get("h-model") if kayitsiz else veri.get("siparis_no" if request.method == "POST" else "siparis")) or ""
    yol_icin = yazilan.strip().upper()  # işaretler hangi sipariş / model için gösterildi
    oneri, bilinen = _tamir_onerisi(asama, **({"model": yol_icin} if kayitsiz else {"no": yol_icin}))
    form = IstasyonTamirForm(request.POST or None, request.FILES or None, kayitsiz=kayitsiz,
                             initial={"siparis_no": yol_icin, "istasyonlar": oneri})
    hali = KayitsizHaliForm(request.POST or None, prefix="h") if kayitsiz else None
    gosterilen = request.POST.get("yol_icin", "") if request.method == "POST" else yol_icin
    if request.method == "POST" and form.is_valid() and (hali is None or hali.is_valid()):
        v = form.cleaned_data
        # Numara yazılınca işaretler yenilenemediyse (bağlantı yavaş) usta sonraki istasyonları hiç görmemiştir:
        # tamir erken kapanmasın diye önce doğru işaretlerle bir kez gösterilir.
        if gosterilen != yol_icin and {a.pk for a in v["istasyonlar"]} != set(oneri):
            form.data = form.data.copy()
            form.data.setlist("istasyonlar", [str(x) for x in oneri])
            gosterilen = yol_icin
            form.add_error("istasyonlar", "İstasyonları kontrol edin, sonra “Tamiri aç”a bir daha basın.")
        else:
            try:
                foto = fotograf.kucult(v["foto"]) if v.get("foto") else None
                with transaction.atomic():
                    if hali is not None:  # sisteme girilmemiş halı: kayıt da açılır (bayide görünmez)
                        h = hali.cleaned_data
                        siparis = servisler.kayitsiz_siparis(
                            musteri=h.get("musteri"), yeni_musteri=h.get("yeni_musteri", ""),
                            katalog_modeli=h["katalog_modeli"], urun=h.get("urun", ""), en=h.get("en"), boy=h.get("boy"),
                            kullanici=request.user)
                    else:
                        siparis = form.siparis
                    kayit = servisler.istasyon_tamiri(siparis=siparis, asama=asama, istasyonlar=v["istasyonlar"],
                                                      neden=v["neden"], aciklama=v["aciklama"], foto=foto,
                                                      kullanici=request.user)
            except (fotograf.FotografHatasi, ValidationError) as e:
                form.add_error(None, str(e) if isinstance(e, fotograf.FotografHatasi) else " ".join(e.messages))
            else:
                adimlar = {}
                for adim, a in kayit.lot.rota():
                    adimlar.setdefault(adim, []).append(a.ad)
                yol = [" / ".join(adlar) for _, adlar in sorted(adimlar.items())]
                messages.success(request, f"{kayit.no} açıldı ({siparis.siparis_no}): {' → '.join(yol)}. "
                                          f"İş {yol[0]} istasyonunun Bekleyen listesinde.")
                return redirect(f"{reverse('istasyon_ekrani', args=[asama.pk])}?sekme=gelen")
    adaylar = (Siparis.objects.filter(durum__in=("uretimde", "tamamlandi", "sevk", "tamirde"), post_urunu=None)
               .select_related("musteri").order_by("-pk")[:200])
    modeller = KatalogModeli.objects.filter(aktif=True).order_by("kod") if kayitsiz else []
    return render(request, "uretim/istasyon_tamir.html", {
        "form": form, "asama": asama, "adaylar": adaylar, "hali": hali, "kayitsiz": kayitsiz, "modeller": modeller,
        "yol_icin": gosterilen, "bilinen": bilinen})


@login_required
@require_POST
def hizli_bitir(request, pk):
    """✓ Bitti (bilgi istemeyen istasyonlar: Zig-zag, Biye, Lanfel, Kenar dikişi…): bekleyen işi tek dokunuşla başlatıp
    bitirir, iş sıradaki istasyona geçer. Kişisel hesapta hemen; ortak tablette ad + PIN sorulur."""
    if request.user.is_staff and not request.user.is_superuser:
        raise PermissionDenied  # ofis kalan istasyonları iş sayfasından topluca işaretler
    asama = get_object_or_404(Asama, pk=pk, aktif=True)
    lot = get_object_or_404(UretimLotu.objects.select_related("siparis", "son_asama"), pk=request.POST.get("lot") or 0)
    ekran = reverse("istasyon_ekrani", args=[asama.pk])
    if not servisler.hizli_bitirilir_mi(lot, asama):
        messages.error(request, f"{lot.lot_no} şu an {asama.ad} istasyonunu beklemiyor (başka ekranda başlatılmış "
                                "ya da bitmiş olabilir).")
        return redirect(f"{ekran}?sekme=gelen")
    personel = hesap_personeli(request.user)
    form = PinliForm(request.POST if "pin" in request.POST else None, personel=personel)
    if personel is not None or form.is_valid():
        kisi = personel or form.cleaned_data["personel"]
        try:
            islem = servisler.hizli_bitir(lot=lot, asama=asama, personel=kisi)
        except ValidationError as hata:
            messages.error(request, " ".join(hata.messages))
        else:
            islem.lot.refresh_from_db()
            sonraki = ", ".join(a.ad for a in islem.lot.siradaki_asamalar)
            messages.success(request, f"✓ {lot.lot_no} {asama.ad} bitti ({kisi})"
                                      + (f" → {sonraki}." if sonraki else " · iş tamamlandı."))
            return servisler.sonra_nereye_ya_da(redirect(f"{ekran}?sekme=gelen"), islem.lot, asama)
        return redirect(f"{ekran}?sekme=gelen")
    return render(request, "uretim/hizli_bitir.html", {"form": form, "lot": lot, "asama": asama, "ekran": ekran})


@login_required
@require_POST
def toplu_bitir(request, pk):
    """✓ Hepsi bitti: toplu siparişin bir tipindeki (ör. Rono) bekleyen bütün işler tek dokunuşla bu istasyonda biter."""
    if request.user.is_staff and not request.user.is_superuser:
        raise PermissionDenied
    asama = get_object_or_404(Asama, pk=pk, aktif=True)
    ekran = reverse("istasyon_ekrani", args=[asama.pk])
    nolar = [int(x) for x in request.POST.getlist("lot") if x.isdigit()]
    lotlar = [lot for lot in UretimLotu.objects.filter(pk__in=nolar).select_related("siparis__musteri", "son_asama")
              if servisler.hizli_bitirilir_mi(lot, asama)]  # bu arada başka tablette başlatılmış olanlar atlanır
    if not lotlar:
        messages.error(request, f"Bu işler şu an {asama.ad} istasyonunu beklemiyor (başka ekranda başlatılmış ya da bitmiş olabilir).")
        return redirect(f"{ekran}?sekme=gelen")
    personel = hesap_personeli(request.user)
    form = PinliForm(request.POST if "pin" in request.POST else None, personel=personel)
    if personel is None and not form.is_valid():
        return render(request, "uretim/hizli_bitir.html", {"form": form, "lotlar": lotlar, "asama": asama, "ekran": ekran,
                                                           "hali": sum(x.adet or 1 for x in lotlar)})
    kisi, bitenler = personel or form.cleaned_data["personel"], []
    for lot in lotlar:
        try:
            servisler.hizli_bitir(lot=lot, asama=asama, personel=kisi)
            bitenler.append(UretimLotu.objects.select_related("siparis").get(pk=lot.pk))
        except ValidationError as hata:
            messages.error(request, f"{lot.lot_no}: " + " ".join(hata.messages))
    if bitenler:
        sonraki = ", ".join(dict.fromkeys(a.ad for x in bitenler for a in x.siradaki_asamalar))
        messages.success(request, f"✓ {sum(x.adet or 1 for x in bitenler)} halı {asama.ad} bitti ({kisi})"
                                  + (f" → {sonraki}." if sonraki else " · işler tamamlandı."))
    sorulacak = [x for x in bitenler if servisler.kenar_secenekleri(x, asama)]
    yanit = redirect(f"{ekran}?sekme=gelen")
    if not sorulacak:
        return yanit
    ilk = servisler.sonra_nereye_ya_da(yanit, sorulacak[0], asama)
    return redirect(ilk.url + "".join(f"&hepsi={x.pk}" for x in sorulacak[1:]))


@login_required
def sonra_nereye(request, pk):
    """🧵 Sonra nereye? (2026-12-23): bitirilen işin sıradaki adımı Biye / Lanfel / Kenar dikişi ve sipariş hangisi
    olduğunu söylemiyorsa bitiren kişi seçer → sipariş o istasyona bağlanır, iş yalnız onun ekranına düşer.
    'Bilmiyorum' derse iş eskisi gibi hepsinde görünür; hangisi başlarsa sipariş ona bağlanır."""
    from django.utils.http import url_has_allowed_host_and_scheme

    from .uyarilar import kenar_anahtari

    lot = get_object_or_404(UretimLotu.objects.select_related("siparis"), pk=pk)
    geri = request.GET.get("geri") or request.POST.get("geri") or reverse("pano")
    if not url_has_allowed_host_and_scheme(geri, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        geri = reverse("pano")
    asama = Asama.objects.filter(pk=request.GET.get("asama") or request.POST.get("asama") or 0).first()
    secenekler = servisler.kenar_secenekleri(lot, asama) if asama else []
    if not secenekler:
        return redirect(geri)
    # '✓ Hepsi bitti'den gelindi: aynı cevap, kenarı belli olmayan bütün işlere yazılır
    digerleri = [x for x in UretimLotu.objects.select_related("siparis").filter(
        pk__in=[int(n) for n in (request.GET.getlist("hepsi") or request.POST.getlist("hepsi")) if n.isdigit()])
        if {a.pk for a in servisler.kenar_secenekleri(x, asama)} == {a.pk for a in secenekler}]
    if request.method == "POST":
        secim = request.POST.get("kenar", "")
        hedef = next((a for a in secenekler if kenar_anahtari(a) == secim), None)
        if hedef is not None:
            for x in [lot, *digerleri]:
                x.siparis.kenar = secim
                x.siparis.save(update_fields=["kenar"])
            isler = f"{lot.lot_no} + {len(digerleri)} iş" if digerleri else lot.lot_no
            messages.success(request, f"{isler} → {hedef.ad}: iş yalnız {hedef.ad} ekranında görünecek.")
        else:
            messages.info(request, f"{lot.lot_no}: sıradaki istasyon belli değil; iş "
                                   f"{' / '.join(a.ad for a in secenekler)} ekranlarında görünür, ilk başlayan alır.")
        return redirect(geri)
    return render(request, "uretim/sonra_nereye.html", {
        "lot": lot, "asama": asama, "geri": geri, "digerleri": digerleri,
        "secenekler": [(kenar_anahtari(a), a) for a in secenekler]})
