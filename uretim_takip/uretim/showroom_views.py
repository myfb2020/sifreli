"""Showroom (Tasarla modülü, 2026-12-01): bayinin müşteriyle yan yana açtığı vizon sunum ekranı.

Vitrin · Stüdyo · Odamda gör · Kartela · Seçimim. Fiyat yok, sipariş numarası yok, başka müşteri yok. Müşteri sipariş
gönderemez: beğendiği tasarım / model Seçimim'e girer (sunucuda, 30 gün), bayi kilitten çıkıp 'Siparişe çevir' der.
Kilit PIN sormaz (kullanıcı kararı), yalnız onay ister.
Ayrıca: bayi katalogundaki ♡ favori (aynı liste), son bakılanlar (oturumda) ve girişsiz kalıcı vitrin sayfası (/v/…).
"""

import json
import secrets
from datetime import timedelta
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import parcali
from .models import KatalogModeli, KatalogSerisi, Renk, ShowroomSecimi

OLCULER = [(160, 230), (200, 290), (250, 350), (300, 400)]
YUVARLAK_OLCULER = [100, 150, 200, 250]
YUVARLAK_ILK = 150
SON_BAKILAN = 12
TASARIM_ALANLARI_EN_COK = 4000  # seçimde saklanan tasarım değerlerinin en uzun hâli (karakter)
SIPARIS_ALANLARI = {"adet", "istenen_tarih", "notlar", "csrfmiddlewaretoken", "ek_en", "ek_boy", "ek_adet"}


def _bayi_ya_da_yonetici(request):
    """Showroom bayi içindir; yönetici yalnız bakabilir (kaydedemez)."""
    bayi = getattr(request, "bayi", None)
    if bayi is None and not request.user.is_superuser:
        raise PermissionDenied("Showroom bayi hesapları içindir.")
    return bayi


def secim_sayisi(bayi):
    return ShowroomSecimi.objects.filter(musteri=bayi).count() if bayi else 0


def panel_modu(request):
    """?panel=1: Kartela / Odamda gör bayi panelinin içinde açılır (bayi menüsüyle, Showroom'a geçmeden; 2026-12-17)."""
    return request.GET.get("panel") == "1" and getattr(request, "bayi", None) is not None


def baglam(request, **ek):
    bayi = getattr(request, "bayi", None)
    panel = panel_modu(request)
    return {"showroom": not panel, "panel": panel, "vizon": panel, "secim_sayisi": secim_sayisi(bayi),
            "studyo_acik": _studyo_acik(bayi), **ek}


def _studyo_acik(bayi):
    return bayi is None or bayi.studyo_acik


# --- son bakılanlar (oturumda; cihaz başına) ----------------------------------------------------------------------
def son_bakilan_ekle(request, kod):
    if not kod:
        return
    liste = [k for k in request.session.get("son_bakilanlar", []) if k != kod]
    request.session["son_bakilanlar"] = ([kod] + liste)[:SON_BAKILAN]


def son_bakilanlar(request, haric=()):
    kodlar = [k for k in request.session.get("son_bakilanlar", []) if k not in haric]
    modeller = {m.kod: m for m in KatalogModeli.objects.filter(kod__in=kodlar, aktif=True, bayiye_acik=True)
                .select_related("seri").exclude(resim="")}
    return [modeller[k] for k in kodlar if k in modeller]


# --- modeller ------------------------------------------------------------------------------------------------------
def tasarlanir_kodlar():
    return [k for k in parcali.BAYI_VITRINI if k in parcali.SECILI_MODELLER]


def model_gruplari():
    """Fotoğraftaki gibi sipariş verilen modeller seri seri (bayiye açık, fotoğraflı)."""
    from .bayi_views import _kucuk, seri_turu

    tasarlanir = set(tasarlanir_kodlar())
    gruplar = []
    for seri in sorted(KatalogSerisi.objects.all(), key=lambda x: (seri_turu(x) == "deri", _kucuk(x.ad) not in ("rono", "bienca"),
                                                                      x.sira, x.ad)):
        modeller = [m for m in seri.modeller.filter(aktif=True, bayiye_acik=True).exclude(resim="").order_by("kod")
                    if m.kod not in tasarlanir]
        if modeller:
            gruplar.append({"seri": seri, "modeller": modeller, "tur": seri_turu(seri)})
    return gruplar


def _vitrin_modelleri():
    modeller = {m.kod: m for m in KatalogModeli.objects.filter(kod__in=tasarlanir_kodlar(), aktif=True).select_related("seri")}
    return [modeller[k] for k in tasarlanir_kodlar() if k in modeller]


@login_required
def vitrin(request):
    bayi = _bayi_ya_da_yonetici(request)
    vitrindekiler = _vitrin_modelleri()
    return render(request, "uretim/showroom_vitrin.html", baglam(
        request, vitrindekiler=vitrindekiler, gruplar=model_gruplari(),
        kahraman=next((m for m in vitrindekiler if m.kod == "IPS-476"), vitrindekiler[0] if vitrindekiler else None),
        son=son_bakilanlar(request), bayi=bayi))


@login_required
def studyo(request):
    """Alt menüdeki Stüdyo: son açılan modelin tasarımı (yoksa vitrinin ilki)."""
    bayi = _bayi_ya_da_yonetici(request)
    if not _studyo_acik(bayi):
        messages.info(request, "Tasarım stüdyosu hesabınızda kapalı; modelleri fotoğraftaki gibi seçebilirsiniz.")
        return redirect("showroom_vitrin")
    kod = request.session.get("showroom_kod")
    if kod not in tasarlanir_kodlar():
        kod = (tasarlanir_kodlar() or ["IPS-442"])[0]
    return redirect(f"{reverse('parcali_studyo')}?hazir={kod}&showroom=1")


def _model(kod):
    m = KatalogModeli.objects.filter(kod=kod.upper(), aktif=True).select_related("seri").first()
    if m is None or not m.resim:
        raise Http404
    return m


@login_required
def model(request, kod):
    """Fotoğraftaki gibi sipariş verilen model: ölçü, kartela rengi, 3B, Odamda gör, Seçimime ekle."""
    from .bayi_views import olcuye_gore_mu, seri_turu, uc3_var

    bayi = _bayi_ya_da_yonetici(request)
    m = _model(kod)
    if not m.bayiye_acik and bayi is not None:
        raise Http404
    son_bakilan_ekle(request, m.kod)
    tasarlanir = m.kod in tasarlanir_kodlar() and _studyo_acik(bayi)
    renkler = list(Renk.objects.filter(grup=m.seri.kartela, aktif=True)) if m.seri.kartela else []
    hd = parcali.hazir_degerler(m.kod) if olcuye_gore_mu(m.kod) else {}
    kendi = (int(float(hd["en"])), int(float(hd["boy"]))) if hd else None
    olculer = list(dict.fromkeys(([kendi] if kendi else []) + OLCULER))
    from . import ucboyut
    yuvarlak = ucboyut.yuvarlak_mi(m.kod)
    if yuvarlak:  # yuvarlak halı: yalnız çap (2026-12-17; 160×230 seçilince Salonda gör / 3B oval çıkıyordu)
        olculer = [(c, c) for c in YUVARLAK_OLCULER]
    return render(request, "uretim/showroom_model.html", baglam(
        request, m=m, renkler=renkler, olculer=olculer, olculu=olcuye_gore_mu(m.kod), tasarlanir=tasarlanir,
        yuvarlak=yuvarlak, ilk_olcu=YUVARLAK_ILK,
        uc3=uc3_var(m.kod),
        deri=seri_turu(m.seri) == "deri", benzerler=[x for x in m.seri.modeller.filter(aktif=True, bayiye_acik=True)
                                                    .exclude(resim="").exclude(pk=m.pk).order_by("kod")[:8]]))


@login_required
def kartela(request):
    _bayi_ya_da_yonetici(request)
    vitrin_kod = {"RNO": "RNO-011", "BNA": "BNA-018", "IPS": "IPS-442"}
    gruplar = []
    panel = panel_modu(request)
    for grup, ad, on in (("rono", "Rono", "RNO"), ("bienca", "Bienca varak", "BNA")):
        renkler = list(Renk.objects.filter(grup=grup, aktif=True))
        kartlar = []
        for r in renkler:
            mal = parcali.kartela_malzemesi(r.kod)  # koda göre (sıraya göre değil)
            kartlar.append({"ad": f"{r.kod} · {r.ad}", "resim": r.resim_adresi, "dene": _dene(vitrin_kod[on], "zemin", mal, panel)})
        gruplar.append({"ad": ad, "not": "Süet görünümlü, mat; zeminde ve bordürde" if on == "RNO" else
                        "Desenli varak baskı; ışıkta parlar", "kartlar": kartlar})
    pelus = [{"ad": parcali.MALZEME_AD[k], "resim": reverse("parcali_malzeme", args=[k]), "dene": _dene("IPS-442", "zemin", k, panel)}
             for k in parcali.PELUS]
    gruplar.append({"ad": "İpek peluş", "not": "Yumuşak, tüylü; zeminde", "kartlar": pelus})
    metal = [{"ad": parcali.MALZEME_AD.get(k, parcali.KENAR_AD.get(k, k)), "resim": reverse("parcali_malzeme", args=[k]),
              "dene": _dene("BNA-018", "kenar_renk", k, panel)} for k in parcali.METALIK if k in parcali.MALZEME_AD]
    gruplar.append({"ad": "Altın ve gümüş", "not": "Biye ve ince çerçevelerde", "kartlar": metal})
    return render(request, "uretim/showroom_kartela.html", baglam(request, gruplar=gruplar))


def _dene(kod, alan, deger, panel=False):
    if not deger or kod not in tasarlanir_kodlar():
        return ""
    q = {"hazir": kod, alan: deger} if panel else {"hazir": kod, "showroom": 1, alan: deger}  # panelden: bayinin Tasarla'sı
    return f"{reverse('parcali_studyo')}?{urlencode(q)}"


# --- Seçimim -------------------------------------------------------------------------------------------------------
def _secim_satiri(s, panel=False):
    """Listede gösterilecek: resim, başlık, ölçü, bağlantılar. panel=True: bayi panelinden açılır (Showroom'a geçmez)."""
    v = s.veri or {}
    model = KatalogModeli.objects.filter(kod=s.kod).select_related("seri").first() if s.kod else None
    if s.tur == "tasarim":
        q = urlencode({k: d for k, d in v.items() if k not in SIPARIS_ALANLARI})
        resim = f"{reverse('parcali_onizleme_resmi')}?s=16&b=360&sz=1&{q}"
        baslik = f"Size özel · {s.kod}" if s.kod else "Size özel tasarım"
        en, boy = v.get("en"), v.get("boy")
        gor = {"tur": "tasarim", "sorgu": q}
        ac = f"{reverse('parcali_studyo')}?{urlencode({'hazir': s.kod, 'secim': s.pk} if panel else {'hazir': s.kod, 'showroom': 1, 'secim': s.pk})}"
    else:
        en, boy = v.get("en"), v.get("boy")
        resim = (f"{reverse('model_olcu_resmi', args=[s.kod])}?{urlencode({'en': en, 'boy': boy, 'sz': 1})}"
                 if en and boy else (model.kesik_kucuk if model else ""))
        baslik = model.gorunen_ad if model else s.kod
        gor = {"tur": "model", "kod": s.kod, "en": en or "", "boy": boy or ""}
        if panel:
            ac = reverse("bayi_siparis") + "?" + urlencode({"model": s.kod, **({"en": en, "boy": boy} if en and boy else {})})
        else:
            ac = reverse("showroom_model", args=[s.kod]) + (f"?{urlencode({'en': en, 'boy': boy})}" if en and boy else "")
    olcu = f"{float(en):g} × {float(boy):g} cm" if en and boy else ""
    renk = v.get("renk_ad") or ""
    return {"s": s, "resim": resim, "baslik": baslik, "olcu": olcu, "renk": renk, "gor": gor, "gor_json": json.dumps(gor), "ac": ac,
            "kalan_gun": max(0, ShowroomSecimi.SAKLAMA_GUN - (timezone.now() - s.guncelleme).days)}


@login_required
def secimim(request):
    bayi = _bayi_ya_da_yonetici(request)
    satirlar = [_secim_satiri(s) for s in ShowroomSecimi.objects.filter(musteri=bayi)] if bayi else []
    return render(request, "uretim/showroom_secimim.html", baglam(request, satirlar=satirlar,
                                                                  saklama=ShowroomSecimi.SAKLAMA_GUN))


@login_required
def odamda(request):
    bayi = _bayi_ya_da_yonetici(request)
    panel = panel_modu(request)
    satirlar = [_secim_satiri(s, panel) for s in ShowroomSecimi.objects.filter(musteri=bayi)[:12]] if bayi else []
    return render(request, "uretim/showroom_odamda.html", baglam(request, satirlar=satirlar, son=son_bakilanlar(request)[:6]))


def _bayi_zorunlu(request):
    bayi = getattr(request, "bayi", None)
    if bayi is None:
        raise PermissionDenied("Seçim yalnız bayi hesabında kaydedilir.")
    return bayi


def _temiz_veri(tur, kod, veri):
    """Seçimde saklanan değerler: tasarımda formun değerleri (sipariş alanları hariç), modelde ölçü + renk."""
    if not isinstance(veri, dict):
        veri = {}
    if tur == "tasarim":
        from .parcali_views import _temizle
        v = {str(k)[:40]: str(d)[:200] for k, d in veri.items() if k not in SIPARIS_ALANLARI}
        if len(json.dumps(v)) > TASARIM_ALANLARI_EN_COK:
            raise PermissionDenied
        temiz = _temizle(v)
        if temiz.get("duzen") != "halkali":
            raise Http404
        return v, (temiz.get("katalog") or "")[:20]
    from .bayi_views import _olcu_sayisi
    en, boy = _olcu_sayisi(veri.get("en"), 40, 600), _olcu_sayisi(veri.get("boy"), 40, 1000)
    sonuc = {"en": en, "boy": boy} if en and boy else {}
    renk = Renk.objects.filter(kod=str(veri.get("renk", ""))[:10], aktif=True).first()
    if renk:
        sonuc.update(renk=renk.kod, renk_ad=f"{renk.kod} {renk.ad}")
    elif veri.get("foto_renk"):
        sonuc.update(foto_renk=1, renk_ad="Fotoğraftaki renklerle")
    return sonuc, kod


@login_required
@require_POST
def secim_ekle(request):
    """POST JSON {tur, kod, veri, not?, secim?} → {pk, sayi}. 'secim' verilirse o seçim güncellenir."""
    bayi = _bayi_zorunlu(request)
    try:
        g = json.loads(request.body or b"{}")
    except ValueError:
        return JsonResponse({"hata": "bozuk istek"}, status=400)
    tur = g.get("tur")
    if tur not in ("tasarim", "model"):
        return JsonResponse({"hata": "tür"}, status=400)
    kod = str(g.get("kod") or "").upper()[:20]
    if tur == "model":
        m = KatalogModeli.objects.filter(kod=kod, aktif=True, bayiye_acik=True).first()
        if m is None:
            raise Http404
    veri, kod = _temiz_veri(tur, kod, g.get("veri"))
    if tur == "tasarim" and kod and kod not in parcali.BAYI_VITRINI:
        raise PermissionDenied
    simdi = timezone.now()
    secim = ShowroomSecimi.objects.filter(pk=g.get("secim") or 0, musteri=bayi).first()
    if secim is None and tur == "model":  # aynı model + aynı ölçü + aynı renk ikinci kez eklenmez, öne gelir
        secim = next((s for s in ShowroomSecimi.objects.filter(musteri=bayi, tur="model", kod=kod) if s.veri == veri), None)
    if secim is None:
        secim = ShowroomSecimi(musteri=bayi, kullanici=request.user, tur=tur, kod=kod, olusturma=simdi)
    secim.tur, secim.kod, secim.veri, secim.guncelleme = tur, kod, veri, simdi
    if "not" in g:
        secim.kisa_not = str(g.get("not") or "").strip()[:120]
    secim.save()
    return JsonResponse({"pk": secim.pk, "sayi": secim_sayisi(bayi)})


@login_required
@require_POST
def secim_sil(request, pk):
    bayi = _bayi_zorunlu(request)
    get_object_or_404(ShowroomSecimi, pk=pk, musteri=bayi).delete()
    if request.headers.get("Accept", "").startswith("application/json"):
        return JsonResponse({"sayi": secim_sayisi(bayi)})
    return redirect(request.POST.get("geri") or "showroom_secimim")


@login_required
@require_POST
def secim_not(request, pk):
    bayi = _bayi_zorunlu(request)
    s = get_object_or_404(ShowroomSecimi, pk=pk, musteri=bayi)
    s.kisa_not = (request.POST.get("not") or "").strip()[:120]
    s.save(update_fields=["kisa_not"])
    return JsonResponse({"tamam": True, "not": s.kisa_not})


@login_required
def siparise_cevir(request, pk):
    """Bayi: seçimden sipariş — tasarım stüdyoda 5. adımda, model 'Sipariş ver'de ölçü + renk dolu açılır."""
    bayi = _bayi_zorunlu(request)
    s = get_object_or_404(ShowroomSecimi, pk=pk, musteri=bayi)
    v = s.veri or {}
    if s.tur == "tasarim":
        return redirect(f"{reverse('parcali_studyo')}?{urlencode({'hazir': s.kod, 'secim': s.pk})}")
    q = {"model": s.kod}
    if v.get("en") and v.get("boy"):
        q.update(en=v["en"], boy=v["boy"])
    if v.get("renk"):
        q["renk"] = v["renk"]
    if s.kisa_not:
        q["not"] = s.kisa_not
    return redirect(f"{reverse('bayi_siparis')}?{urlencode(q)}")


@login_required
@require_POST
def favori(request):
    """Bayi katalogundaki ♡: modeli Seçimim'e ekler ya da çıkarır (ölçüsüz model seçimi)."""
    bayi = _bayi_zorunlu(request)
    kod = (request.POST.get("kod") or "").upper()[:20]
    m = KatalogModeli.objects.filter(kod=kod, aktif=True, bayiye_acik=True).first()
    if m is None:
        raise Http404
    var = ShowroomSecimi.objects.filter(musteri=bayi, tur="model", kod=kod, veri={}).first()
    if var:
        var.delete()
        durum = False
    else:
        ShowroomSecimi.objects.create(musteri=bayi, kullanici=request.user, tur="model", kod=kod, veri={})
        durum = True
    return JsonResponse({"favori": durum, "sayi": secim_sayisi(bayi)})


def favori_kodlari(bayi):
    if bayi is None:
        return set()
    return set(ShowroomSecimi.objects.filter(musteri=bayi, tur="model", veri={}).values_list("kod", flat=True))


# --- girişsiz kalıcı vitrin (QR) ---------------------------------------------------------------------------------
VITRIN_GUNLUK_AR = 300  # bir vitrinden günde en çok bu kadar 'Odamda gör' bağlantısı açılır


@login_required
@require_POST
def vitrin_baglantisi(request):
    """Bayi: kalıcı vitrin bağlantısını açar ya da yeniler (eski QR çalışmaz olur); 'kapat' ile kapatır."""
    bayi = _bayi_zorunlu(request)
    if request.POST.get("kapat"):
        bayi.vitrin_anahtari = ""
        messages.success(request, "Vitrin bağlantınız kapatıldı; eski QR artık açılmaz.")
    else:
        bayi.vitrin_anahtari = secrets.token_urlsafe(9)
        messages.success(request, "Vitrin bağlantınız hazır. QR'ı yazdırıp mağazanıza koyabilirsiniz.")
    bayi.save(update_fields=["vitrin_anahtari"])
    if getattr(request, "bayi_gozu", False):  # Hesabım bakan kişinin kendi hesabıdır: bayi gözünden çıkarır
        return redirect("bayi_ana")
    return redirect(f"{reverse('hesabim')}#vitrin")


def _vitrin_bayisi(anahtar):
    from .models import Musteri
    if not anahtar or len(anahtar) < 8:
        raise Http404
    bayi = Musteri.objects.filter(vitrin_anahtari=anahtar).first()
    if bayi is None:
        raise Http404
    return bayi


def _whatsapp(telefon, metin):
    import re
    from urllib.parse import quote
    t = re.sub(r"\D", "", telefon or "")
    if t.startswith("0"):
        t = "9" + t
    elif len(t) == 10:
        t = "90" + t
    return f"https://wa.me/{t}?text={quote(metin)}" if t else ""


def acik_vitrin(request, anahtar):
    """Girişsiz vitrin: bayinin mağazasındaki QR'dan açılır. Fiyat yok; 'Bayime yaz' ve 'Odamda gör'."""
    bayi = _vitrin_bayisi(anahtar)
    modeller = [m for m in KatalogModeli.objects.filter(aktif=True, bayiye_acik=True).exclude(resim="")
                .select_related("seri").order_by("seri__sira", "kod")]
    vitrin_k = tasarlanir_kodlar()
    modeller.sort(key=lambda m: (m.kod not in vitrin_k, vitrin_k.index(m.kod) if m.kod in vitrin_k else 0))
    gruplar = {}
    for m in modeller:
        gruplar.setdefault(m.seri.ad, []).append(
            {"m": m, "yaz": _whatsapp(bayi.telefon, f"Merhaba, vitrininizde {m.kod} ({m.gorunen_ad}) halısını gördüm, bilgi almak istiyorum.")})
    return render(request, "uretim/acik_vitrin.html", {
        "bayi": bayi, "gruplar": list(gruplar.items()), "anahtar": anahtar,
        "genel_yaz": _whatsapp(bayi.telefon, "Merhaba, Bienna Fur vitrininizi gördüm, bilgi almak istiyorum.")})


def acik_vitrin_resim(request, anahtar, kod):
    """Girişsiz vitrinde halı resmi (saydam zemin)."""
    from .katalog_views import kesik_yanit
    _vitrin_bayisi(anahtar)
    m = KatalogModeli.objects.filter(kod=kod.upper(), aktif=True, bayiye_acik=True).first()
    if m is None:
        raise Http404
    yanit = kesik_yanit(m, request.GET.get("b", 360))
    yanit["Cache-Control"] = "public, max-age=86400"
    return yanit


@require_POST
def acik_vitrin_odamda(request, anahtar):
    """Girişsiz vitrinden 'Odamda gör': 1 günlük bağlantı açılır ve oraya gidilir (günde sınırlı)."""
    from .models import GorBaglantisi
    from .ar_views import _temizlik
    bayi = _vitrin_bayisi(anahtar)
    kod = (request.POST.get("kod") or "").upper()[:20]
    m = KatalogModeli.objects.filter(kod=kod, aktif=True, bayiye_acik=True).first()
    if m is None:
        raise Http404
    kullanici = bayi.bayi_hesaplari.select_related("kullanici").first()
    sahip = kullanici.kullanici if kullanici else None
    gun = timezone.now() - timedelta(days=1)
    if sahip and GorBaglantisi.objects.filter(olusturan=sahip, olusturma__gte=gun).count() >= VITRIN_GUNLUK_AR:
        raise PermissionDenied("Bugünlük sınır doldu.")
    _temizlik()
    b = GorBaglantisi.objects.create(anahtar=secrets.token_urlsafe(18), olusturan=sahip, tur="model", kod=kod,
                                     son_gecerlilik=timezone.now() + timedelta(hours=GorBaglantisi.SURE_SAAT))
    return redirect("gor_sayfa", b.anahtar)
