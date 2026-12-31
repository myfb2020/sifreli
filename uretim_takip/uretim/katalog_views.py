"""Katalog: halı modelleri ve lazer desenleri (resimli), sipariş açarken seçilir."""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import Http404
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.static import serve

from django.shortcuts import get_object_or_404, redirect, render

from .arama import icerir
from .models import KatalogModeli, KatalogSerisi, LazerDeseni


@login_required
def medya(request, yol):
    """Yüklenen resimler yalnızca giriş yapanlara gösterilir; müşteri fotoğrafları bayilere gösterilmez."""
    import posixpath

    # '//siparis/…', './siparis/…' gibi yazımlar aşağıdaki denetimleri atlamasın (2026-12-30)
    yol = posixpath.normpath(yol.replace("\\", "/")).lstrip("/")
    if yol.split("/")[0] in ("", ".", ".."):
        raise Http404
    bayi = getattr(request, "bayi", None)
    if yol.startswith("foto_taslak/"):
        raise Http404  # kaydedilmemiş formun fotoğrafları kimseye gösterilmez
    if yol.startswith("tamir/") and bayi is not None:
        raise Http404  # tamir / iade fotoğrafı: bayi tamiri görmez
    if yol.startswith("siparis/") and bayi is not None:
        from .models import SiparisFotografi  # bayi yalnız kendi siparişinin fotoğraflarını görür
        if not SiparisFotografi.objects.filter(resim=yol, siparis__musteri=bayi, siparis__bayide_gizli=False).exists():
            raise Http404
    if yol.startswith("mesaj/") and (bayi is not None or not request.user.is_authenticated):
        raise Http404  # atölye mesajı fotoğrafı: bayi görmez
    if yol.startswith("bmesaj/") and bayi is not None:
        from .models import SiparisMesaji  # bayi ↔ ofis mesaj fotoğrafı: bayi yalnız kendi yazışmasını
        if not SiparisMesaji.objects.filter(foto=yol, musteri=bayi).exists():
            raise Http404
    if yol.startswith("istek/"):
        from .models import MusteriIstekFotografi  # müşteri isteği: yalnız o bayi ve ofis
        if bayi is not None and not MusteriIstekFotografi.objects.filter(resim=yol, istek__musteri=bayi).exists():
            raise Http404
        if bayi is None and not request.user.is_staff:
            raise Http404
    if yol.startswith(("fis/", "fis_taslak/")) and (bayi is not None or not request.user.is_staff):
        raise Http404  # kâğıt sipariş fişi (fiyatlar, firma): yalnız ofis
    yanit = serve(request, yol, document_root=settings.MEDIA_ROOT)
    yanit["Cache-Control"] = "private, max-age=604800"
    return yanit


@login_required
def katalog(request):
    # pasif model (2026-11-23: fotoğrafı kötü): bayide ve stüdyoda görünmez; ofis 'Pasif modeller'de görür, siparişte seçebilir
    pasif = request.GET.get("pasif") == "1" and request.user.is_staff
    seriler = KatalogSerisi.objects.annotate(sayi=Count("modeller", filter=Q(modeller__aktif=not pasif))).filter(sayi__gt=0)
    modeller = KatalogModeli.objects.filter(aktif=not pasif).select_related("seri")
    seri = request.GET.get("seri", "")
    if seri.isdigit():
        modeller = modeller.filter(seri_id=seri)
    ara = request.GET.get("ara", "").strip()
    if ara:
        modeller = modeller.filter(icerir(ara.replace(".", ""), "kod") | icerir(ara, "seri__ad"))
    return render(request, "uretim/katalog.html", {
        "seriler": seriler, "modeller": modeller, "seri": seri, "ara": ara, "katalog_sekme": "model", "pasif": pasif,
        "pasif_sayi": KatalogModeli.objects.filter(aktif=False).count() if request.user.is_staff else 0,
    })


@login_required
@require_POST
def katalog_model_durum(request, pk):
    """Ofis/yönetici: modeli pasif ↔ aktif yapar ya da bayide göster/gizle (iyi fotoğraf gelince açmak için)."""
    if not request.user.is_staff:
        raise Http404
    m = get_object_or_404(KatalogModeli, pk=pk)
    alan = request.POST.get("alan")
    if alan == "aktif":
        m.aktif = not m.aktif
        if not m.aktif:
            m.bayiye_acik = False
        messages.success(request, f"{m.kod} {'aktif yapıldı (stüdyoda görünür)' if m.aktif else 'pasif yapıldı'}.")
    elif alan == "bayi" and m.aktif:
        m.bayiye_acik = not m.bayiye_acik
        messages.success(request, f"{m.kod} bayide {'görünür' if m.bayiye_acik else 'gizli'}.")
    m.save(update_fields=["aktif", "bayiye_acik"])
    geri = request.POST.get("geri", "")
    if not url_has_allowed_host_and_scheme(geri, allowed_hosts={request.get_host()}):
        geri = reverse("katalog")
    return redirect(geri)


@login_required
def desenler(request):
    return render(request, "uretim/desenler.html",
                  {"desenler": LazerDeseni.objects.filter(aktif=True), "katalog_sekme": "desen"})


def secim_verisi():
    """Sipariş formu için: model kodları ve resim adresleri (önizleme)."""
    return {
        # pasif modeller de seçilebilir (yalnız bayide ve stüdyoda gizli)
        "katalog_modelleri": KatalogModeli.objects.select_related("seri").order_by("-aktif", "seri__sira", "kod"),
        "lazer_desenleri": LazerDeseni.objects.filter(aktif=True),
    }


ORTALI_BOYLAR = (320, 1000)
GERCEK_BOY = {320: 640, 360: 720, 1000: 2400}  # gerçek fotoğraf: kartta 2 kat, büyük görünümde asıl boyu


def _filigran_surumu():
    from . import filigran
    return filigran.SURUM


def ortali_jpeg(model, boy):
    """Katalog fotoğrafındaki halı kesilir (açık zeminden ayrılan bölge), her yanına eşit beyaz pay konur."""
    import io

    from PIL import Image, ImageChops, ImageFilter

    from pathlib import Path

    from . import filigran, foto_temel
    gercek = model.gercek_foto
    if gercek:  # gerçek görünüm fotoğrafı olduğu gibi (kesilmez, pay konmaz), daha büyük: dokununca yakından bakılır
        resim = Image.open(gercek).convert("RGB")
        resim.thumbnail((GERCEK_BOY[boy], GERCEK_BOY[boy]), Image.LANCZOS)
        tampon = io.BytesIO()
        filigran.ekle(resim).save(tampon, "JPEG", quality=90, progressive=True)
        return tampon.getvalue()
    yol = Path(model.resim.path)
    if not yol.exists():  # medyada yoksa programın içindeki katalog fotoğrafı
        yol = foto_temel.FOTO_KLASORU / f"{model.kod}.jpg"
    if not yol.exists():
        raise Http404
    resim = Image.open(yol).convert("RGB")
    beyaz = Image.new("RGB", resim.size, (255, 255, 255))
    fark = ImageChops.difference(resim, beyaz).convert("L").point(lambda q: 255 if q > 26 else 0)
    kutu = fark.filter(ImageFilter.MedianFilter(5)).getbbox()  # tek tük lekeler / JPEG kırıntısı sayılmaz
    if kutu and (kutu[2] - kutu[0]) > resim.width * 0.4 and (kutu[3] - kutu[1]) > resim.height * 0.4:
        resim = resim.crop(kutu)
    pay = round(max(resim.size) * 0.045)
    tuval = Image.new("RGB", (resim.width + 2 * pay, resim.height + 2 * pay), (255, 255, 255))
    tuval.paste(resim, (pay, pay))
    if max(tuval.size) > boy:
        tuval.thumbnail((boy, boy), Image.LANCZOS)
    tampon = io.BytesIO()
    filigran.ekle(tuval).save(tampon, "JPEG", quality=86)  # ortada yarı saydam logo (2026-12-21)
    return tampon.getvalue()


@login_required
def model_ortali_resim(request, kod):
    """Kartlarda ve büyük görünümde: halı ortalanmış, kenar payları eşit (2026-11-27)."""
    from pathlib import Path

    from django.http import HttpResponse

    model = get_object_or_404(KatalogModeli, kod=kod.upper())
    if not model.resim:
        raise Http404
    try:
        boy = min(ORTALI_BOYLAR, key=lambda b: abs(b - int(request.GET.get("b", 320))))
    except ValueError:
        boy = ORTALI_BOYLAR[0]
    surum = model.resim_surumu()
    yol = Path(settings.MEDIA_ROOT) / "onizleme" / "ortali" / f"{model.kod}-{surum}-{boy}-f{_filigran_surumu()}.jpg"
    try:
        icerik = yol.read_bytes()
    except OSError:
        icerik = ortali_jpeg(model, boy)
        try:
            yol.parent.mkdir(parents=True, exist_ok=True)
            yol.write_bytes(icerik)
        except OSError:
            pass
    yanit = HttpResponse(icerik, content_type="image/jpeg")
    yanit["Cache-Control"] = "private, max-age=604800"
    return yanit


KESIK_BOYLAR = (360, 1000)


@login_required
def model_kesik_resim(request, kod):
    """Halının kendisi, zemini saydam (WebP): Showroom ve bayi kartlarında vizon / krem zemin üstünde (2026-12-01)."""
    model = get_object_or_404(KatalogModeli, kod=kod.upper())
    return kesik_yanit(model, request.GET.get("b", 360))


GIRIS_HALILARI = ["BNA-018", "IPS-476", "RNO-010"]  # giriş sayfasının üstündeki üç halı (girişsiz açılır)


def giris_halisi(request, sira):
    """Giriş sayfası süsü: yalnız bu üç vitrin halısının saydam resmi (katalogun geri kalanı girişsiz açılmaz)."""
    if not 0 <= sira < len(GIRIS_HALILARI):
        raise Http404
    model = get_object_or_404(KatalogModeli, kod=GIRIS_HALILARI[sira])
    yanit = kesik_yanit(model, 1000 if sira == 1 else 360)
    yanit["Cache-Control"] = "public, max-age=604800"
    return yanit


def kesik_yanit(model, b):
    from pathlib import Path

    from django.http import HttpResponse

    from . import saydam

    if not model.resim:
        raise Http404
    try:
        boy = min(KESIK_BOYLAR, key=lambda x: abs(x - int(b)))
    except (TypeError, ValueError):
        boy = KESIK_BOYLAR[0]
    surum = model.resim_surumu()
    yol = Path(settings.MEDIA_ROOT) / "onizleme" / "kesik" / f"{model.kod}-{surum}-{boy}-f{_filigran_surumu()}{saydam.sekil_surumu(model.kod)}.webp"
    try:
        icerik = yol.read_bytes()
    except OSError:
        icerik = saydam.katalog_kesik(model, boy)
        try:
            yol.parent.mkdir(parents=True, exist_ok=True)
            yol.write_bytes(icerik)
        except OSError:
            pass
    yanit = HttpResponse(icerik, content_type="image/webp")
    yanit["Cache-Control"] = "private, max-age=604800"
    return yanit
