import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import fotograf, servisler, tekrar
from .arama import icerir
from .forms import FotografForm, KayitsizHaliForm, SiparisForm, TamirForm, olcu_formseti
from .katalog_views import secim_verisi
from .models import Asama, IsNotu, Siparis, SiparisFotografi, SiparisKalemi, SiparisOdemesi, UretimLotu, UrunFiyati, sayi_metni
from .toplu_views import ODEME_ALANLARI, ONAY_ISLEMLERI, OnayHatasi, _odeme_ekrani, alinan_tutar, odeme_plani

SEKMELER = [
    ("onay", "Onay bekleyen"),
    ("odeme", "💰 Ödeme bekleyen"),
    ("aktif", "Devam eden"),
    ("tamamlandi", "Tamamlanan"),
    ("sevk", "Sevk edilen"),
    ("iptal", "İptal"),
    ("hepsi", "Hepsi"),
    ("mesaj", "💬 Bayi mesajı"),
]


def _lotlu(qs):
    return qs.select_related("musteri", "deri_turu", "hali_turu", "katalog_modeli__seri", "lazer_deseni", "tasarim", "toplu").prefetch_related(
        Prefetch("lotlar", queryset=UretimLotu.objects.select_related("son_asama", "kalem").prefetch_related("olculer__kalem")), "fotograflar", "kalemler", "odemeler"
    )



def suzulmus_siparisler(request):
    """Siparişler listesinin sekme / arama / gün / teslim / hat süzgeci: (siparişler, ekran bilgisi). Toplu sipariş
    satırları da içindedir; liste onları göstermez, yalnız kaç toplu sipariş olduğunu yazar (2026-12-23)."""
    sekme = request.GET.get("durum", "aktif")
    siparisler = Siparis.objects.all()
    if sekme == "aktif":
        siparisler = siparisler.filter(durum__in=["acik", "uretimde", "tamirde"]).order_by("-acil", "teslim_tarihi")
    elif sekme == "mesaj":  # bayinin okunmamış mesajı olan siparişler (menüdeki 💬)
        siparisler = siparisler.filter(mesajlar__bayiden=True, mesajlar__okundu=False).distinct().order_by("-tarih")
    elif sekme in dict(Siparis.DURUM):
        siparisler = siparisler.filter(durum=sekme).order_by("-teslim_tarihi")
    else:
        siparisler = siparisler.order_by("-tarih", "-siparis_no")
    ara = request.GET.get("ara", "").strip()
    if ara:
        siparisler = siparisler.filter(icerir(ara, "siparis_no", "musteri__ad", "urun"))
    # 2026-12-10 (kullanıcı): "girildiği gün" süzgeci: programa o gün kaydedilen siparişler, son girilen üstte
    bugun = timezone.localdate()
    girildi = None
    try:
        girildi = datetime.date.fromisoformat(request.GET.get("girildi", "").strip())
    except ValueError:
        pass
    if girildi:
        siparisler = siparisler.filter(olusturma__date=girildi).order_by("-olusturma")
    # 2026-12-16: panodaki "Teslimi geçen" / "7 gün içinde teslim" kutuları (açık ve üretimdeki siparişler)
    teslim = request.GET.get("teslim", "")
    if teslim == "gecen":
        siparisler = siparisler.filter(durum__in=["acik", "uretimde"], teslim_tarihi__lt=bugun)
    elif teslim == "7":
        siparisler = siparisler.filter(durum__in=["acik", "uretimde"], teslim_tarihi__gte=bugun,
                                       teslim_tarihi__lte=bugun + datetime.timedelta(days=7))
    else:
        teslim = ""
    if teslim:
        siparisler = siparisler.order_by("teslim_tarihi", "-acil")
    hat = request.GET.get("hat", "")
    if hat in dict(Asama.HATLAR):
        from .models import hat_siparis_q

        siparisler = siparisler.filter(hat_siparis_q(hat))
    else:
        hat = ""
    yazi = " · ".join(p for p in (
        dict(SEKMELER).get(sekme, "Hepsi"), {"gecen": "teslimi geçen", "7": "7 gün içinde teslim"}.get(teslim, ""),
        f"{girildi:%d.%m.%Y} günü girilen" if girildi else "", f"“{ara}”" if ara else "",
        dict(Asama.HATLAR).get(hat, "")) if p)
    return siparisler, {"sekme": sekme, "ara": ara, "girildi": girildi, "bugun": bugun, "teslim": teslim, "hat": hat,
                        "yazi": yazi}


@login_required
@permission_required("uretim.view_siparis", raise_exception=True)
def siparis_listesi(request):
    siparisler, bilgi = suzulmus_siparisler(request)
    toplu_sayisi = 0
    if bilgi["sekme"] != "mesaj":  # okunmamış mesajlı sipariş toplu siparişin satırı da olsa açılabilsin
        toplu_sayisi = siparisler.order_by().exclude(toplu=None).values("toplu_id").distinct().count()
        siparisler = siparisler.filter(toplu=None)
    satirlar = [(s, s.ilerleme()) for s in _lotlu(siparisler)[:200]]
    odeme_formu = None
    if request.user.has_perm("uretim.change_siparis"):  # 💰 Ödeme al penceresi (2026-12-23)
        from .odeme_views import OdemeForm
        odeme_formu = OdemeForm(prefix="odeme", initial={"tarih": timezone.localdate()})
    return render(request, "uretim/siparis_listesi.html", {
        "odeme_formu": odeme_formu,
        **bilgi, "satirlar": satirlar, "sekmeler": SEKMELER, "hat_secenekleri": Asama.HATLAR,
        "toplu_sayisi": toplu_sayisi,
        "deri_hatti_var": Asama.objects.filter(aktif=True, hat="deri").exists(), "dun": bilgi["bugun"] - datetime.timedelta(days=1),
        "geciken": sum(1 for s, _ in satirlar if s.gecikti_mi),
        "onay_sayisi": Siparis.objects.filter(durum="onay", toplu=None).count(),
    })


@login_required
@permission_required("uretim.view_siparis", raise_exception=True)
def siparis_detay(request, pk):
    if request.user.has_perm("uretim.change_siparis"):  # 📄 m² fiyatı yazılabilsin diye ölçü satırı
        from .odeme_views import kalemleri_hazirla

        ham = get_object_or_404(Siparis.objects.select_related("tasarim"), pk=pk)
        if ham.durum not in ("iptal", "sevk"):
            kalemleri_hazirla(ham)
    siparis = get_object_or_404(_lotlu(Siparis.objects.all()), pk=pk)
    lotlar = siparis.lotlar.select_related("son_asama", "kalem").prefetch_related("kaynaklar__ham_deri__deri_turu", "olculer__kalem").order_by("lot_no")
    from .bayi_views import uygulamada_mi
    from .post_views import detay_baglami
    from .tasarim_views import onay_formu

    wa = request.session.get("wa_haber")
    if wa and wa.get("pk") == siparis.pk:
        del request.session["wa_haber"]
    else:
        wa = None
    return render(request, "uretim/siparis_detay.html", {
        "wa_haber": wa["adres"] if wa else None, "wa_gitti": bool(wa and wa.get("gitti")),
        "siparis": siparis, "ilerleme": siparis.ilerleme(), "lotlar": lotlar,
        **detay_baglami(siparis, request.user.has_perm("uretim.change_siparis")),
        "onay_formu": onay_formu(siparis) if siparis.durum == "onay" and not siparis.toplu_id and not siparis.post_urunu_id
        and request.user.has_perm("uretim.change_siparis")
        else None,
        "foto_formu": FotografForm() if request.user.has_perm("uretim.change_siparis") else None,
        "foto_yer": SiparisFotografi.EN_COK - len(siparis.fotograflar.all()),
        "notlar": IsNotu.objects.filter(lot__siparis=siparis).select_related("lot", "asama", "personel", "kullanici"),
        "duzenlenir": siparis.durum not in ("sevk", "iptal"),
        "mesajlar": _mesajlar_okundu(siparis, request.user.is_staff),
        "istasyonlar": Asama.objects.filter(aktif=True).order_by("sira") if request.user.is_staff else [],
        "bayili": uygulamada_mi(siparis.musteri),
        **_odeme_baglami(request, siparis),
    })


def _odeme_baglami(request, siparis):
    """💰 Ödeme kartı (2026-12-17): tutar, ödemeler, 'Ödeme alındı' formu."""
    from .models import SistemAyari
    from .odeme_views import OdemeForm, TutarForm

    if siparis.toplu_id:
        return {"odeme_karti": False}
    # 2026-12-23: ödeme onaydan önce de alınabilir; kart iptal dışında her durumda
    if siparis.durum == "iptal" or not request.user.has_perm("uretim.change_siparis"):
        return {"odeme_karti": siparis.durum not in ("onay", "iptal") and bool(siparis.tutar)}
    kalan = siparis.kalan
    istenen = siparis.istenen_odeme
    varsayilan = (istenen - siparis.odenen) if siparis.durum == "odeme" and istenen else kalan
    ayar = SistemAyari.yukle()
    return {"odeme_karti": not (siparis.post_urunu_id and siparis.durum == "onay"),  # dana postta onay kartının içinde
            "odeme_formu": OdemeForm(prefix="odeme", initial={"tarih": timezone.localdate()}),
            "odeme_varsayilan": varsayilan if varsayilan and varsayilan > 0 else None,
            "tutar_formu": TutarForm(instance=siparis, prefix="tutar"),
            "odeme_ayari_eksik": not (ayar.temsilci_telefon.strip() and ayar.banka_bilgisi.strip())}


def _mesajlar_okundu(siparis, ofis):
    """Ofis sipariş sayfasını açınca bayinin mesajları okunmuş sayılır (menüdeki 💬 söner)."""
    mesajlar = list(siparis.mesajlar.select_related("yazan"))
    if ofis:
        siparis.mesajlar.filter(bayiden=True, okundu=False).update(okundu=True)
    return mesajlar


def _toplu_satirina_yansit(siparis, form):
    """📦 Toplu siparişin satırı düzenlendi (2026-12-23): ölçü, adet ve renk toplu siparişe (tutar, form) de geçer."""
    satir = getattr(siparis, "toplu_satir", None) if siparis is not None and siparis.toplu_id else None
    if satir is None:
        return
    if not satir.adetle:
        kalemler = list(siparis.kalemler.order_by("sira", "pk"))
        if len(kalemler) != 1:
            raise ValidationError("Toplu siparişte her satır tek ölçüdür; başka ölçü için yeni sipariş açın.")
        k = kalemler[0]
        satir.en_cm, satir.boy_cm, satir.adet = k.en_cm, k.boy_cm, k.adet
        if k.birim_fiyat != satir.birim_fiyat:
            k.birim_fiyat = satir.birim_fiyat
            k.save(update_fields=["birim_fiyat"])
    if {"renk", "renk_notu"} & set(form.changed_data):
        satir.renk_notu = (f"{siparis.renk.kod} {siparis.renk.ad}" if siparis.renk_id else siparis.renk_notu)[:100]
    satir.save()


def _tutari_yenile(request, siparis):
    """Ölçü / adet değişince m² fiyatıyla yazılmış tutar da değişir (2026-12-30: onaydan sonra eski tutar kalıyordu). Yeni
    ölçü satırı, öteki satırların m² fiyatı aynıysa o fiyatı alır; değilse ofisten fiyatı yazması istenir."""
    if siparis.toplu_id or siparis.durum in ("iptal", "sevk") or not siparis.tutar:
        return
    kalemler = list(SiparisKalemi.objects.filter(siparis=siparis))
    fiyatlar = {k.birim_fiyat for k in kalemler if k.birim_fiyat}
    if not fiyatlar:
        return  # tutar elle yazılmış
    fiyatsiz = [k for k in kalemler if not k.birim_fiyat]
    if fiyatsiz and len(fiyatlar) == 1:
        for k in fiyatsiz:
            k.birim_fiyat = next(iter(fiyatlar))
            k.save(update_fields=["birim_fiyat"])
    elif fiyatsiz:
        messages.warning(request, f"⚠ {siparis.siparis_no}: yeni ölçünün m² fiyatı yazılmamış, tutar eski kaldı "
                                  f"({siparis.para_tutar}). Fiyatı yazıp tutarı yenileyin.")
        return
    once, siparis.tutar = siparis.tutar, sum(k.tutar for k in kalemler)
    if once == siparis.tutar:
        return
    if siparis.on_odeme and siparis.on_odeme > siparis.tutar:
        siparis.on_odeme = None
    siparis.save(update_fields=["tutar", "on_odeme"])
    messages.info(request, f"{siparis.siparis_no} tutarı değişti: {siparis.para(once)} → {siparis.para_tutar}.")
    if siparis.fazla_odenen:
        messages.warning(request, f"⚠ {siparis.para(siparis.fazla_odenen)} fazla ödeme alınmış oldu; iadesini unutmayın.")


def _olcu_yazisi(siparis):
    kalemler = list(siparis.kalemler.all())
    return siparis.olcu_metni or (f"{sayi_metni(kalemler[0].en_cm)} × {sayi_metni(kalemler[0].boy_cm)} cm" if kalemler else "")


def _urundeki_olcu(siparis, eski):
    """Bayinin tasarımında ürün adının içinde ölçü yazar ('Suni deri halı BNA-018 160×230 cm'); ölçü değişince o da değişir."""
    yeni = siparis.olcu_metni
    if getattr(siparis, "tasarim", None) is None or not eski or not yeni or eski == yeni:
        return
    for yazi in (eski, eski.replace(" × ", "×")):
        if yazi in siparis.urun:
            siparis.urun = siparis.urun.replace(yazi, yeni)[:200]
            siparis.save(update_fields=["urun"])
            return


def _fiyat_ve_odeme(request, siparis, olculer):
    """💰 + Yeni sipariş'te yazılan m² fiyatları, ödeme şekli ve alınan para (2026-12-31; toplu siparişteki kartın aynısı).
    Alınan tutarı döndürür; yanlışsa OnayHatasi (hiçbir şey kaydedilmez)."""
    fiyatlar = olculer.fiyatlar() if olculer.gonderildi else []
    if fiyatlar:
        kalemler = list(SiparisKalemi.objects.filter(siparis=siparis).order_by("sira", "pk"))
        for k, fiyat in zip(kalemler, fiyatlar, strict=True):
            k.birim_fiyat = fiyat
            k.save(update_fields=["birim_fiyat"])
        siparis.tutar, siparis.para_birimi = sum(k.tutar for k in kalemler), "USD"
    plan = odeme_plani(request.POST)
    siparis.odeme_sekli, siparis.cek_no, siparis.cek_vade = plan["odeme_sekli"], plan["cek_no"], plan["cek_vade"]
    siparis.save(update_fields=["tutar", "para_birimi", "odeme_sekli", "cek_no", "cek_vade"])
    islem = request.POST.get("islem")
    if islem not in ONAY_ISLEMLERI:
        return None
    if islem != "odemesiz" and not siparis.tutar:
        raise OnayHatasi("Ödeme almak için ölçüyü ve m² fiyatını yazın (ya da 'Ödenmeden onayla').")
    alinan = alinan_tutar(islem, request.POST, plan, siparis.tutar, siparis.kalan)
    if alinan:
        SiparisOdemesi.objects.create(siparis=siparis, tutar=alinan, yontem=plan["odeme_sekli"], cek_no=plan["cek_no"],
                                      cek_vade=plan["cek_vade"], giren=request.user)
    return alinan


def _kayit_yazisi(siparis, n, alinan):
    yazi = f"{siparis.siparis_no} numaralı sipariş kaydedildi" + (f" ({n} fotoğraf)." if n else ".")
    if siparis.durum == "onay":
        return yazi + " Onay bekliyor, istasyonlara gitmedi."
    if siparis.lotlar.exists():
        yazi += " Halı istasyonlara düştü."
    if alinan:
        yazi += f" {siparis.para(alinan)} ödeme kaydedildi" + (f", kalan {siparis.para_kalan}." if siparis.kalan else ", borç kalmadı.")
    elif siparis.kalan:
        yazi += f" Ödeme alınmadı, kalan {siparis.para_kalan}."
    return yazi


def _siparis_kaydet(request, form, olculer, siparis=None):
    """Formu, ölçü satırlarını ve fotoğrafları birlikte kaydeder; hata olursa form hatası olarak döner."""
    alinan = None
    yeni = siparis is None
    eski_olcu = "" if yeni else _olcu_yazisi(Siparis.objects.get(pk=siparis.pk))
    try:
        icerikler = [fotograf.kucult(d) for d in form.cleaned_data["fotograflar"]]
        if yeni and not icerikler:
            icerikler = tekrar.onceki_fotolar(request)
    except fotograf.FotografHatasi as e:
        form.add_error("fotograflar", str(e))
        return None
    try:
        with transaction.atomic():
            if yeni and request.POST.get("islem") == "onaysiz":  # 2026-12-30: önce fiyat verilecek, iş açılmaz
                form.instance.durum, form.instance.ofis_girdi = "onay", True
            siparis = form.save()
            if olculer.gonderildi:
                servisler.kalemleri_kaydet(siparis, olculer.satirlar(siparis))
                siparis = Siparis.objects.get(pk=siparis.pk)
                _urundeki_olcu(siparis, eski_olcu)
                _tutari_yenile(request, siparis)
            _toplu_satirina_yansit(siparis, form)
            if not yeni and "hali_turu" in form.changed_data:  # tür değişti: iş yeni türün sırasıyla sürer
                siparis.lotlar.update(ozel_rota=None)
            if yeni:
                tekrar.siparis_denetle(request, siparis, icerikler)
                if request.user.has_perm("uretim.change_siparis"):
                    siparis = Siparis.objects.get(pk=siparis.pk)
                    alinan = _fiyat_ve_odeme(request, siparis, olculer)
            if siparis is not None:
                silinecek = siparis.fotograflar.filter(pk__in=request.POST.getlist("foto_sil"))
                for f in silinecek:
                    f.resim.delete(save=False)
                silinecek.delete()
    except ValidationError as e:
        form.add_error(None, " ".join(e.messages))
        return None
    except OnayHatasi as e:
        form.add_error(None, str(e))
        return None
    for icerik in icerikler:
        fotograf.kaydet(siparis, icerik)
    return siparis, len(icerikler), alinan


@login_required
@permission_required("uretim.add_siparis", raise_exception=True)
def siparis_yeni(request):
    onceki = 0 if request.FILES.getlist("fotograflar") else len(tekrar.onceki_fotolar(request))
    form = SiparisForm(request.POST or None, request.FILES or None, initial={"model_kodu": request.GET.get("model", "")},
                       foto_sayisi=onceki)
    olculer = olcu_formseti(request.POST or None)
    uyari = None
    if request.method == "POST" and form.is_valid() and olculer.is_valid():
        try:
            sonuc = _siparis_kaydet(request, form, olculer)
        except tekrar.Tekrar as e:
            sonuc, uyari = None, tekrar.uyari(e)
        if sonuc:
            siparis, n, alinan = sonuc
            messages.success(request, _kayit_yazisi(Siparis.objects.get(pk=siparis.pk), n, alinan))
            return redirect("siparis_detay", pk=siparis.pk)
    onaylar = request.user.has_perm("uretim.change_siparis")
    secim = secim_verisi()
    return render(request, "uretim/siparis_yeni.html", {
        "form": form, "olculer": olculer, "tekrar": uyari, "foto_taslak": fotograf.taslak(request),
        "post_var": UrunFiyati.dana_post() is not None, **secim,
        "fiyat_verisi": _fiyat_verisi(secim["katalog_modelleri"]) if onaylar else None,
        **_odeme_ekrani({a: request.POST.get(a, "") for a in ODEME_ALANLARI}, onaylar)})


def _fiyat_verisi(modeller):
    """Model yazılınca m² fiyatı fiyat listesinden gelsin: {"modeller": {kod: seri}, "seriler": {seri: [[ürün, fiyat], ...]}};
    serinin ilk ürünü (ör. Rono) kutuya yazılır, ötekiler (Rono nakışlı…) yalnız gösterilir."""
    seriler = {}
    for u in UrunFiyati.objects.filter(aktif=True, birim="m2", seri__isnull=False):
        seriler.setdefault(str(u.seri_id), []).append([u.ad, float(u.fiyat)])
    return {"seriler": seriler, "modeller": {m.kod: str(m.seri_id) for m in modeller if str(m.seri_id) in seriler}}


def _toplu_tutar_yazisi(request, siparis, once):
    """Toplu siparişin satırı değişince / iptal olunca yeni tutar söylenir; fazla ödeme kaldıysa uyarılır."""
    from .models import TopluSiparis

    if once is None:
        return
    toplu = TopluSiparis.objects.get(pk=siparis.toplu_id)
    if toplu.tutar != once:
        messages.info(request, f"{toplu.no} toplu siparişinin tutarı: {toplu.para(once)} → {toplu.para_tutar}.")
    if toplu.fazla_odenen and toplu.durum != "iptal":
        messages.warning(request, f"⚠ {toplu.no}: {toplu.para_fazla} fazla ödeme alınmış oldu; iadesini unutmayın.")


@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def siparis_duzenle(request, pk):
    siparis = get_object_or_404(Siparis.objects.prefetch_related("fotograflar", "kalemler"), pk=pk)
    if siparis.durum in ("sevk", "iptal"):
        messages.error(request, f"{siparis.siparis_no} {siparis.get_durum_display().lower()}; düzenlenemez.")
        return redirect("siparis_detay", pk=pk)
    if siparis.post_urunu_id:  # 🐄 dana post: kalite / renk / adet / fiyat
        from .post_views import post_duzenle

        return post_duzenle(request, siparis)
    silinecek = set(request.POST.getlist("foto_sil"))
    kalan = sum(1 for f in siparis.fotograflar.all() if str(f.pk) not in silinecek)
    form = SiparisForm(request.POST or None, request.FILES or None, instance=siparis, foto_sayisi=kalan)
    olculer = olcu_formseti(request.POST or None, siparis)
    toplu_once = siparis.toplu.tutar if siparis.toplu_id else None
    if request.method == "POST" and form.is_valid() and olculer.is_valid():
        if _siparis_kaydet(request, form, olculer, siparis):
            messages.success(request, f"{siparis.siparis_no} güncellendi.")
            taze = Siparis.objects.get(pk=pk)
            if taze.durum == "odeme" and not taze.toplu_id and taze.odeme_tamam:  # tutar düştü, istenen ödeme alınmış oldu
                from .odeme_views import uretime_gecir

                uretime_gecir(request, taze)
                messages.success(request, f"{taze.siparis_no}: istenen ödeme tamam; sipariş üretime alındı.")
            _toplu_tutar_yazisi(request, siparis, toplu_once)
            return redirect("siparis_detay", pk=siparis.pk)
    return render(request, "uretim/siparis_yeni.html", {"form": form, "olculer": olculer, "siparis": siparis,
                                                         **secim_verisi()})


@require_POST
@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def siparis_durum(request, pk):
    siparis = get_object_or_404(Siparis, pk=pk)
    yeni = request.POST.get("durum")
    izinli = {"sevk": ("tamamlandi", "uretimde", "acik"), "iptal": ("acik", "uretimde", "odeme", "tamamlandi") + (("sevk",) if request.user.is_superuser else ()), "uretimde": ("sevk",)}
    if yeni not in izinli or siparis.durum not in izinli[yeni]:
        messages.error(request, "Bu durum değişikliği yapılamaz.")
        return redirect("siparis_detay", pk=siparis.pk)
    if yeni == "sevk":
        # 2026-12-23: işi bitmemiş halı gönderilmez; bilerek gönderiliyorsa kutu işaretlenir, işi istasyonlardan kalkar
        calisilan = siparis.calisilan_isler
        if calisilan:
            messages.error(request, f"{siparis.siparis_no}: {calisilan[0].konum_metni} Önce o işi bitirin, sonra sevk edin.")
            return redirect(reverse("siparis_detay", args=[siparis.pk]) + "#sevk")
        if siparis.bitmemis_isler and not request.POST.get("bitmedi_tamam"):
            messages.error(request, f"{siparis.siparis_no}: işi bitmemiş ({siparis.bitmemis_isler[0].konum_metni}). Halı gerçekten "
                                    "gittiyse 'İşi bitmemiş, yine de sevk et' kutusunu işaretleyin.")
            return redirect(reverse("siparis_detay", args=[siparis.pk]) + "#sevk")
        if siparis.acik_tamirler and not request.POST.get("tamir_tamam"):
            messages.error(request, f"{siparis.siparis_no}: tamiri bitmemiş ({siparis.acik_tamirler[0].konum_metni}). Halı gerçekten "
                                    "gittiyse 'Tamiri bitmemiş, yine de sevk et' kutusunu işaretleyin.")
            return redirect(reverse("siparis_detay", args=[siparis.pk]) + "#sevk")
        # 💰 2026-12-17: ödemesi eksik siparişte uyarı (kutu işaretlenmeden sevk edilmez); kargo / plaka bayiye gider
        kalan = siparis.sevk_borcu
        if kalan and not request.POST.get("eksik_tamam"):
            kim = f"{siparis.toplu.no} toplu siparişinin" if siparis.toplu_id else f"{siparis.siparis_no}:"
            messages.error(request, f"{kim} ödemesi eksik (kalan {kalan}). Yine de sevk "
                                    "etmek için 'Ödeme eksik, yine de sevk et' kutusunu işaretleyin.")
            return redirect(reverse("siparis_detay", args=[siparis.pk]) + "#sevk")
        siparis.sevk_bilgisi = (request.POST.get("sevk_bilgisi") or "").strip()[:200]
    if yeni == "iptal":  # 2026-12-23: işleri de iptal olur (önce istasyonlarda kalıyordu), malzemesi stoğa döner
        from . import servisler

        odenen, toplu_once = siparis.odenen, siparis.toplu.tutar if siparis.toplu_id else None
        servisler.siparis_iptal(siparis=siparis, kullanici=request.user, yetkili=True,
                                neden=request.POST.get("neden") or "Sipariş sayfasından iptal edildi")
        messages.success(request, f"{siparis.siparis_no} iptal edildi; " + (
            "post stoğa döndü." if siparis.stoktan_satis else "işleri istasyonlardan kalktı, malzemesi stoğa döndü."))
        if odenen:
            messages.warning(request, f"Bu siparişe {siparis.para(odenen)} ödeme alınmıştı; iadesini unutmayın.")
        _toplu_tutar_yazisi(request, siparis, toplu_once)
        return redirect("siparis_detay", pk=siparis.pk)
    # sevk geri alınınca: post ve işi bitmiş halı yeniden sevke hazır ('Tamamlandı'), değilse üretimde
    siparis.durum = "tamamlandi" if yeni == "uretimde" and (siparis.stoktan_satis or siparis.isleri_bitti_mi) else yeni
    siparis.sevk_tarihi = timezone.localdate() if yeni == "sevk" else None
    siparis.save(update_fields=["durum", "sevk_tarihi", "sevk_bilgisi"])
    if siparis.toplu_id:
        siparis.toplu.durumu_yenile()  # halılar tek tek gönderilince toplu sipariş de 'Sevk edildi' olur
    if yeni == "sevk":
        from .bayi_views import bayiye_haber

        metin = "🚚 Siparişiniz yola çıktı." + (f"\nKargo / araç: {siparis.sevk_bilgisi}" if siparis.sevk_bilgisi else "")
        if siparis.kalan:
            metin += f"\nKalan ödeme: {siparis.para(siparis.kalan)}."
        bayiye_haber(request, siparis, f"🚚 {siparis.siparis_no} yola çıktı", metin + "\nTeşekkürler.")
    messages.success(request, f"{siparis.siparis_no}: durum “{siparis.get_durum_display()}” olarak güncellendi.")
    return redirect("siparis_detay", pk=siparis.pk)


@require_POST
@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def is_yeniden_ac(request, pk):
    """İşi iptal edilmiş halı için baştan yeni iş açar (2026-12-30)."""
    siparis = get_object_or_404(Siparis, pk=pk)
    try:
        isler = servisler.issiz_halilara_is_ac(siparis=siparis, kullanici=request.user)
        messages.success(request, f"{', '.join(l.lot_no for l in isler)} açıldı; halı ilk istasyonda bekliyor.")
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
    return redirect("siparis_detay", pk=pk)


@require_POST
@login_required
def siparis_sil(request, pk):
    """Yönetici: iptal edilmiş (deneme) siparişi ödemeleriyle birlikte tamamen siler."""
    from django.core.exceptions import ValidationError

    from . import servisler

    siparis = get_object_or_404(Siparis, pk=pk)
    try:
        messages.success(request, servisler.siparis_sil(siparis=siparis, kullanici=request.user) + ".")
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
        return redirect("siparis_detay", pk=pk)
    return redirect("siparis_listesi")


@require_POST
@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def siparis_foto_ekle(request, pk):
    siparis = get_object_or_404(Siparis, pk=pk)
    form = FotografForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, "Fotoğraf seçin.")
    else:
        try:
            n = fotograf.ekle(siparis, form.cleaned_data["fotograflar"])
            messages.success(request, f"{n} fotoğraf eklendi.")
        except fotograf.FotografHatasi as e:
            messages.error(request, str(e))
    return redirect("siparis_detay", pk=siparis.pk)


@require_POST
@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def siparis_foto_sil(request, pk):
    foto = get_object_or_404(SiparisFotografi, pk=pk)
    siparis = foto.siparis
    foto.resim.delete(save=False)
    foto.delete()
    messages.success(request, "Fotoğraf silindi.")
    return redirect("siparis_detay", pk=siparis.pk)


@require_POST
@login_required
@permission_required("uretim.add_katalogmodeli", raise_exception=True)
def siparis_foto_model(request, pk):
    foto = get_object_or_404(SiparisFotografi.objects.select_related("siparis__musteri"), pk=pk)
    model = fotograf.modele_ekle(foto)
    messages.success(request, f"Fotoğraf katalog modeli {model.kod} olarak eklendi (seri: {model.seri}). "
                              "Artık yeni siparişte bu kod seçilebilir; bayiler de Suni deri sayfasında görür.")
    return redirect("siparis_detay", pk=foto.siparis_id)


@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def tamir_ac(request, pk):
    """İade / tamir / düzeltme kaydı ve tamir işi (yalnız ofis; bayi görmez; stoğa giriş yok)."""
    siparis = get_object_or_404(Siparis, pk=pk)
    if siparis.durum in ("onay", "odeme", "iptal") or siparis.stoktan_satis:
        messages.error(request, "Dana posta tamir açılmaz." if siparis.stoktan_satis else "Onay bekleyen ya da iptal edilen siparişe tamir açılmaz.")
        return redirect("siparis_detay", pk=pk)
    form = TamirForm(request.POST or None, request.FILES or None, siparis=siparis)
    if request.method == "POST" and form.is_valid():
        v = form.cleaned_data
        try:
            foto = fotograf.kucult(v["foto"]) if v.get("foto") else None
            kayit = servisler.tamir_ac(siparis=siparis, istasyonlar=v["istasyonlar"], neden=v["neden"],
                                       kaynak_lot=v.get("kaynak_lot"), aciklama=v.get("aciklama", ""), foto=foto,
                                       hata_asama=v.get("hata_asama"), hata_personel=v.get("hata_personel"),
                                       kullanici=request.user)
        except (fotograf.FotografHatasi, ValidationError) as e:
            form.add_error(None, str(e) if isinstance(e, fotograf.FotografHatasi) else " ".join(e.messages))
        else:
            messages.success(request, f"{kayit.no} açıldı; tamir işi {kayit.istasyonlar.order_by('sira').first().ad} "
                                      "ekranına düştü. Bayi bunu görmez.")
            return redirect("siparis_detay", pk=pk)
    return render(request, "uretim/tamir_ac.html", {"form": form, "siparis": siparis})


@login_required
@permission_required("uretim.view_siparis", raise_exception=True)
def tamir_kayitsiz(request):
    """Sipariş numarası olmayan (sisteme girilmeden üretilip gönderilmiş) halının tamiri: kayıt + tamir birlikte açılır;
    kayıt bayide görünmez."""
    from .models import KatalogModeli

    hali = KayitsizHaliForm(request.POST or None, prefix="h")
    form = TamirForm(request.POST or None, request.FILES or None)
    del form.fields["kaynak_lot"]
    if request.method == "POST" and hali.is_valid() and form.is_valid():
        h, v = hali.cleaned_data, form.cleaned_data
        try:
            foto = fotograf.kucult(v["foto"]) if v.get("foto") else None
            with transaction.atomic():
                siparis = servisler.kayitsiz_siparis(
                    musteri=h.get("musteri"), yeni_musteri=h.get("yeni_musteri", ""), katalog_modeli=h["katalog_modeli"],
                    urun=h.get("urun", ""), en=h.get("en"), boy=h.get("boy"), kullanici=request.user)
                kayit = servisler.tamir_ac(siparis=siparis, istasyonlar=v["istasyonlar"], neden=v["neden"],
                                           aciklama=v.get("aciklama", ""), foto=foto, hata_asama=v.get("hata_asama"),
                                           hata_personel=v.get("hata_personel"), kullanici=request.user)
        except (fotograf.FotografHatasi, ValidationError) as e:
            form.add_error(None, str(e) if isinstance(e, fotograf.FotografHatasi) else " ".join(e.messages))
        else:
            messages.success(request, f"{siparis.siparis_no} kaydı ve {kayit.no} açıldı; tamir işi "
                                      f"{kayit.istasyonlar.order_by('sira').first().ad} ekranına düştü. Bayi bunu görmez.")
            return redirect("siparis_detay", pk=siparis.pk)
    return render(request, "uretim/tamir_kayitsiz.html", {
        "hali": hali, "form": form, "modeller": KatalogModeli.objects.filter(aktif=True).order_by("kod")})

@login_required
@permission_required("uretim.view_siparis", raise_exception=True)
def tamirler(request):
    """🔧 Tamirler: ofisin ve istasyonların açtığı bütün tamir / iade kayıtları; + Yeni tamir (sipariş no ile)."""
    from .models import TamirKaydi

    no = request.GET.get("siparis_no", "").strip().upper()
    if no:
        siparis = Siparis.numaradan(no)
        if siparis is None:
            messages.error(request, f"“{no}” numaralı sipariş bulunamadı.")
        else:
            return redirect("tamir_ac", pk=siparis.pk)
    durum = request.GET.get("durum", "acik")
    kayitlar = (TamirKaydi.objects.select_related("siparis__musteri", "lot", "hata_asama", "kullanici")
                .prefetch_related("istasyonlar"))
    if durum == "acik":
        kayitlar = kayitlar.filter(bitis__isnull=True)
    return render(request, "uretim/tamirler.html", {"kayitlar": kayitlar[:300], "durum": durum,
                                                    "acik_sayi": TamirKaydi.objects.filter(bitis__isnull=True).count()})
