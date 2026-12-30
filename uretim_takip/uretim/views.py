from datetime import timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import F, OuterRef, Q, Subquery
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from openpyxl import Workbook
from openpyxl.styles import Font

from . import mesaj_views, raporlar, servisler, uyarilar
from .arama import icerir
from .forms import IslemBaslatForm, IslemBitirForm, IsNotuForm, MalzemeKullanimFormSet, TarihAraligiForm
from .models import Asama, IslemKaydi, Malzeme, OturumKaydi, Personel, Siparis, SistemAyari, UretimLotu, hesap_personeli


def geri_don(request, varsayilan):
    """İşlem istasyon ekranından açıldıysa (?geri=/istasyon/3/) oraya döner."""
    geri = request.GET.get("geri", "")
    if geri and url_has_allowed_host_and_scheme(geri, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(geri)
    return redirect(varsayilan)


def sadece_ofis(gorunum):
    """Raporlar gibi ofis ekranları: personel durumlu hesaplar ve yönetici. Tablet hesabı göremez."""
    @login_required
    def sarmal(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return gorunum(request, *args, **kwargs)
    return sarmal


def toplusu_bir_kez(siparisler):
    """Toplu siparişin halıları tek tek değil, bir kez (ilk satırı) sayılır; ekranda toplu sipariş olarak yazılır."""
    gorulen, sonuc = set(), []
    for s in siparisler:
        if s.toplu_id:
            if s.toplu_id in gorulen:
                continue
            gorulen.add(s.toplu_id)
        sonuc.append(s)
    return sonuc


def _kalemin_hatti(k, deri_turleri):
    """Bekleyen / çalışılan işin hattı halının türünden: ortak istasyonda (Kenar dikişi) işler böyle ayrılır."""
    return "deri" if k.siparis is not None and k.siparis.hali_turu_id in deri_turleri else "suni"


def _hat_kutulari(asamalar, gelen, calisilan, hat, tek=False):
    """Panodaki istasyon kutuları: [(hat adı, [kutu])]. Kenar dikişi tek istasyondur ama iki hatta da çalışır; 'Hepsi'de
    iki başlıkta da görünür, her birinde yalnız o hattın işleri sayılır (2026-12-25, kullanıcı). Ortak istasyon öteki
    hattın en sonundadır. tek: istasyon hesabı, yalnız kendi kutusu."""
    from .models import hat_istasyonlari, hat_turleri

    adlar, deri_turleri = dict(Asama.HATLAR), set(hat_turleri("deri"))

    def kutu(asama, hangi=None):
        g, c = ([k for k in liste if k.asama.pk == asama.pk and (hangi is None or _kalemin_hatti(k, deri_turleri) == hangi)]
                for liste in (gelen, calisilan))
        return {"asama": asama, "bekleyen": len(g), "islemde": len(c), "geciken": sum(1 for k in g + c if k.gecikti)}

    if tek:
        return [(adlar.get(a.hat, ""), [kutu(a)]) for a in asamalar]
    ortak = hat_istasyonlari("deri") & {a.pk for a in asamalar if a.hat == "suni"}
    sonuc = []
    for kod in ([hat] if hat else list(adlar)):
        kendi = [a for a in asamalar if a.hat == kod]
        kutular = [kutu(a, kod if a.pk in ortak else None) for a in kendi]
        if kod == "deri":
            kutular += [kutu(a, kod) for a in asamalar if a.pk in ortak]
        if kutular:
            sonuc.append((adlar[kod], kutular))
    return sonuc



@login_required
def pano(request):
    bugun = timezone.localdate()
    if request.user.has_perm("uretim.change_siparis"):
        # Eski sevkiyatların fotoğrafları günde bir kez küçültülür (sunucuda yer açılır).
        from . import fotograf

        from . import kvkk

        kvkk.gunluk_imha()  # saklama süresi dolan veriler (KVKK), günde bir kez
        from .odeme_views import termin_hatirlat

        termin_hatirlat()  # teslimi yaklaşan siparişler için ofise hatırlatma, günde bir kez
        sonuc = fotograf.gunluk_arsiv_kucult()
        if sonuc and sonuc[0]:
            messages.info(request, f"🗜 Sevk edileli 6 ay olmuş siparişlerin {sonuc[0]} fotoğrafı küçültüldü "
                                   f"({sonuc[1] / 1048576:.1f} MB yer açıldı).")
    # İstasyon ekranlarıyla aynı hesap: bekleyen = o istasyona gelen işler + yeni siparişler.
    # İstasyon hesabı (tablet / kişisel telefon) yalnız kendi istasyonunu görür; ofis ve yönetici hepsini.
    istasyon = servisler.kendi_istasyonu(request.user)
    gelen, calisilan = uyarilar.gelenler(istasyon), uyarilar.calisilanlar(istasyon)
    acik = IslemKaydi.objects.filter(bitis__isnull=True).select_related("lot", "asama", "personel")
    asama_qs = Asama.objects.filter(aktif=True).order_by("sira")
    # Üretim hattı (2026-12-16): ofis / yönetici panoda Hepsi · Suni deri · Deri seçer (bu cihazın oturumunda kalır);
    # tablet yalnız kendi istasyonunu görür.
    hat = ""
    if istasyon is not None:
        acik, asama_qs = acik.filter(asama=istasyon), asama_qs.filter(pk=istasyon.pk)
    else:
        if "hat" in request.GET:
            request.session["pano_hat"] = request.GET["hat"] if request.GET["hat"] in dict(Asama.HATLAR) else ""
        hat = request.session.get("pano_hat", "")
        if hat:
            # Kenar dikişi iki hatta da çalışır (2026-12-23): işler halının hattına göre ayrılır
            from .models import hat_istasyonlari, hat_siparis_q, hat_turleri

            acik, asama_qs = acik.filter(hat_siparis_q(hat, "lot__siparis__")), asama_qs.filter(pk__in=hat_istasyonlari(hat))
            deri_turleri = set(hat_turleri("deri"))
            gelen, calisilan = ([k for k in liste if _kalemin_hatti(k, deri_turleri) == hat] for liste in (gelen, calisilan))
    hatlar = _hat_kutulari(list(asama_qs), gelen, calisilan, hat, tek=istasyon is not None)
    kim = raporlar.bugun_kim_ne_yapti(bugun)
    siparis_q = Q()
    if hat:
        siparis_q = hat_siparis_q(hat)
    baglam = {
        "bugun": bugun,
        "calisan_kisi": len({i.personel_id for i in acik}),
        "toplam": raporlar.hali_toplamlari(bugun, bugun),
        "biten_islem": sum(k.get("islem_sayisi") or 0 for k in kim),
        "asamalar": [k for _, kutular in hatlar for k in kutular],
        "hatlar": hatlar,
        "hat": hat,
        "hat_secenekleri": Asama.HATLAR,
        "deri_hatti_var": Asama.objects.filter(aktif=True, hat="deri").exists(),
        "acik_islemler": acik,
        "istasyon": istasyon,
        "bugun_personel": kim,  # herkes bütün atölyeyi görür (bayi panoya giremez)
        "geciken_siparisler": toplusu_bir_kez(Siparis.objects.filter(siparis_q,
            durum__in=["acik", "uretimde"], teslim_tarihi__lt=bugun
        ).select_related("musteri", "toplu")),
        "yaklasan_siparisler": toplusu_bir_kez(Siparis.objects.filter(siparis_q,
            durum__in=["acik", "uretimde"], teslim_tarihi__gte=bugun, teslim_tarihi__lte=bugun + timedelta(days=7)
        ).select_related("musteri", "toplu")),
        "gecikmeler": [k for k in gelen + calisilan if k.gecikti] if (istasyon or hat) else uyarilar.gecikmeler(),
        "gecis_modu": SistemAyari.yukle().gecis_modu,
        "stok_zorunlu": SistemAyari.yukle().stok_zorunlu,
        "azalan_stoklar": uyarilar.azalan_stoklar() if request.user.is_staff else [],
    }
    return render(request, "uretim/pano.html", baglam)


@login_required
def islem_baslat(request):
    baslangic = {}
    if "lot" in request.GET:
        lot = UretimLotu.objects.filter(pk=request.GET["lot"]).first()
        if lot:
            sonrakiler = lot.siradaki_asamalar
            # Alternatif istasyonlar varsa (Biye / Lanfel) çalışan kendisi seçer; istasyon hesabında kendi istasyonu.
            # Başlat'a hangi istasyonun ekranında basıldıysa o seçili gelir (2026-12-30: Lazer 2'de basınca Lazer 1 geliyordu).
            ekran = next((a for a in sonrakiler if str(a.pk) == request.GET.get("asama")), None)
            kendi = servisler.kendi_istasyonu(request.user)
            secili = ekran or (kendi if kendi in sonrakiler else (sonrakiler[0] if len(sonrakiler) == 1 else None))
            baslangic = {"lot": lot, "asama": secili}

    form = IslemBaslatForm(request.POST or None, initial=baslangic, personel=hesap_personeli(request.user))
    if request.method == "POST" and form.is_valid():
        v = form.cleaned_data
        try:
            islem = servisler.islem_baslat(
                lot=v["lot"], asama=v["asama"], personel=v["personel"], aciklama=v["aciklama"],
                makine=v.get("makine"), giris_olcu=v.get("giris_olcu"),
            )
        except ValidationError as hata:
            form.add_error(None, hata)
        else:
            messages.success(request, f"{islem.personel} – {islem.lot} işinde “{islem.asama.ad}” başladı.")
            return geri_don(request, "pano")
    return render(request, "uretim/islem_baslat.html", {
        "form": form, "lazerler": [a.pk for a in Asama.objects.filter(aktif=True) if a.lazer_mi]})


@login_required
def is_notu(request, pk):
    """İstasyonda işe not: kişisel hesapta doğrudan, ortak tablette ad + PIN ile; ofis hesabında hesabın adıyla."""
    lot = get_object_or_404(UretimLotu.objects.select_related("siparis", "kalem"), pk=pk)
    asama = Asama.objects.filter(pk=request.GET.get("asama") or 0).first() or lot.son_asama
    ofis = request.user.is_staff
    form = IsNotuForm(request.POST or None, personel=hesap_personeli(request.user), ofis=ofis)
    if request.method == "POST" and form.is_valid():
        servisler.not_ekle(lot=lot, metin=form.cleaned_data["metin"], asama=asama,
                           personel=form.cleaned_data.get("personel"), kullanici=request.user)
        messages.success(request, f"{lot.lot_no} işine not eklendi.")
        return geri_don(request, "pano")
    return render(request, "uretim/is_notu.html", {"form": form, "lot": lot, "asama": asama,
                                                   "notlar": lot.is_notlari.select_related("asama", "personel", "kullanici")})


@login_required
def islem_bitir(request, pk):
    islem = get_object_or_404(IslemKaydi.objects.select_related("lot", "asama", "personel"), pk=pk)
    if islem.tamamlandi:
        messages.info(request, "Bu işlem zaten bitirilmiş.")
        return redirect("lot_detay", pk=islem.lot_id)

    # ana malzeme ilk istasyonda girilir; bölünen işin kalan halıları bitirilirken isteğe bağlı "ek malzeme" sorulur
    ilk_adim = servisler.ilk_adim_mi(islem)
    ek = ilk_adim and servisler.malzeme_girildi(islem.lot)
    form = IslemBitirForm(
        request.POST if request.method == "POST" else None, initial={"personel": islem.personel}, personel=hesap_personeli(request.user),
        ilk_adim=ilk_adim, ek=ek, stok_zorunlu=SistemAyari.yukle().stok_zorunlu,
        cesitler=servisler.stoktaki_cesitler(deri=islem.asama.hat == "deri") if ilk_adim else (), lazer=islem.asama.lazer_mi,
        adet=islem.lot.adet, deri=islem.asama.hat == "deri",
        olculer=islem.lot.olcu_satirlari(),
        hali_m2={k.pk: k.tek_m2 for k, _ in islem.lot.olcu_satirlari()} or {
            None: islem.lot.siparis.tek_m2 if islem.lot.siparis_id else None},
    )
    # Malzeme bölümü gönderilmediyse (eski açık sayfa) malzeme kullanılmadı sayılır.
    malzeme_verisi = request.POST if "malzeme-TOTAL_FORMS" in request.POST else None
    malzemeler = MalzemeKullanimFormSet(malzeme_verisi, prefix="malzeme")
    if request.method == "POST" and form.is_valid() and (malzeme_verisi is None or malzemeler.is_valid()):
        v = form.cleaned_data
        kullanilan = [(m.cleaned_data["malzeme"], m.cleaned_data["miktar"])
                      for m in malzemeler if malzeme_verisi is not None and m.cleaned_data.get("malzeme")]
        try:
            servisler.islem_bitir(
                islem=islem, personel=v["personel"], aciklama=v["aciklama"], malzemeler=kullanilan, kesim=v.get("kesim"),
                cikis_olcu=v.get("cikis_olcu"), fire_m2=v.get("fire_m2"), biten_adet=v.get("biten_adet"),
            )
        except ValidationError as hata:
            form.add_error(None, hata)
        else:
            biten = v.get("biten_adet")
            if isinstance(biten, dict):
                biten = sum(biten.values())
            if biten and biten < islem.lot.adet:
                messages.success(request, f"{islem.lot} – {biten} halı “{islem.asama.ad}” istasyonunda bitti ve sıradaki "
                                          f"istasyona geçti; {islem.lot.adet - biten} halı burada devam ediyor.")
            else:
                messages.success(request, f"{islem.lot} – “{islem.asama.ad}” bitti.")
            eksi = [m.ad for m, _ in kullanilan if m.stok < 0]
            if eksi:
                messages.warning(request, f"{', '.join(eksi)}: programdaki stok eksiye düştü. Gelen malzeme girilmemiş olabilir, ofise söyleyin.")
            return servisler.sonra_nereye_ya_da(geri_don(request, "pano"), islem.lot, islem.asama)
    malzeme_kodlari = dict(Malzeme.objects.filter(aktif=True).values_list("kod", "pk"))
    return render(request, "uretim/islem_bitir.html",
                  {"form": form, "islem": islem, "malzemeler": malzemeler, "malzeme_kodlari": malzeme_kodlari,
                   "ilk_adim": ilk_adim, "ek": ek})


@login_required
def lot_listesi(request):
    durum = request.GET.get("durum", "aktif")
    lotlar = UretimLotu.objects.select_related("siparis__musteri", "siparis__katalog_modeli", "siparis__lazer_deseni",
                                               "siparis__tasarim", "son_asama", "kalem").prefetch_related(
        "kaynaklar__ham_deri__deri_turu", "olculer__kalem", "siparis__fotograflar")
    if durum == "aktif":
        lotlar = (lotlar.exclude(durum__in=["tamamlandi", "iptal"]).exclude(siparis__durum="iptal")
                  .exclude(siparis__durum="sevk", tur="uretim"))
    elif durum in dict(UretimLotu.DURUM):
        lotlar = lotlar.filter(durum=durum)
    istasyon = servisler.kendi_istasyonu(request.user)
    kapsam = ""
    if istasyon is not None:
        # İstasyon hesabı: varsayılan yalnız şu an bu istasyonda olanlar (bekleyen + devam eden); "Buradan geçenler"
        # burada işlem görmüş işler (şimdi nerede oldukları Durum sütununda).
        kapsam = "gecenler" if request.GET.get("kapsam") == "gecenler" else "burada"
        if kapsam == "burada":
            burada = {k.lot.pk for k in uyarilar.gelenler(istasyon) + uyarilar.calisilanlar(istasyon) if k.lot}
            lotlar = lotlar.filter(pk__in=burada)
        else:
            lotlar = lotlar.filter(pk__in=IslemKaydi.objects.filter(asama=istasyon).values("lot"))
    ara = request.GET.get("ara", "").strip()
    if ara:
        lotlar = lotlar.filter(icerir(ara, "lot_no", "kaynaklar__ham_deri__lot_no", "siparis__siparis_no", "siparis__musteri__ad"))
    hat = request.GET.get("hat", "") if istasyon is None else ""
    if hat in dict(Asama.HATLAR):
        from .models import hat_siparis_q

        lotlar = lotlar.filter(hat_siparis_q(hat, "siparis__"))
    else:
        hat = ""
    # son bitirilen işlemin saati: tamamlanan işler bitiş tarihine göre (en yeni üstte)
    lotlar = lotlar.annotate(son_bitis=Subquery(IslemKaydi.objects.filter(lot=OuterRef("pk"), bitis__isnull=False)
                                                .order_by("-bitis").values("bitis")[:1]))
    if durum == "tamamlandi" or kapsam == "gecenler":
        lotlar = lotlar.order_by(F("son_bitis").desc(nulls_last=True), "-pk")
    return render(
        request, "uretim/lot_listesi.html",
        {"lotlar": lotlar.distinct()[:300], "durum": durum, "ara": ara, "durumlar": UretimLotu.DURUM, "istasyon": istasyon,
         "kapsam": kapsam, "hat": hat, "hat_secenekleri": Asama.HATLAR,
         "deri_hatti_var": istasyon is None and Asama.objects.filter(aktif=True, hat="deri").exists()},
    )


@login_required
def lot_detay(request, pk):
    lot = get_object_or_404(
        UretimLotu.objects.select_related("siparis__musteri"), pk=pk
    )
    islemler = raporlar.bekleme_suresi_ekle(
        list(lot.islemler.select_related("asama", "makine", "personel", "bitiren").order_by("baslangic"))
    )
    for islem in islemler:
        islem.bekleme_metni = uyarilar.sure_metni(islem.bekleme) if islem.bekleme is not None else ""
    duzeltir = servisler.duzeltebilir(request.user, lot)
    if duzeltir and islemler and servisler.geri_alinabilir(islemler[-1]):
        islemler[-1].geri_alinir = True
    return render(request, "uretim/lot_detay.html", {
        "is_mesajlari": mesaj_views.is_mesajlari(request, lot) if mesaj_views.calisan_mi(request) else [],
        "lot": lot, "islemler": islemler, "is_iptal_edilir": duzeltir and lot.durum != "iptal",
        "siparis_iptal_edilir": lot.siparis_id and not request.user.is_staff
        and servisler.siparis_iptal_edilebilir(request.user, lot.siparis)})


@login_required
def lot_kalanlari_tamamla(request, pk):
    """Ofis / yönetici: istasyonda girilmemiş kalan adımları 'yapıldı' sayar (her adım 'Sonradan girildi' notuyla);
    alternatifli adımda (Biye / Lanfel / Kenar dikişi) hangi istasyon olduğu seçilir."""
    if not request.user.is_staff:
        raise PermissionDenied
    lot = get_object_or_404(UretimLotu.objects.select_related("siparis__musteri", "son_asama"), pk=pk)
    adimlar = servisler.kalan_istasyonlar(lot)
    personeller = list(Personel.objects.filter(aktif=True))
    hata = ""
    if lot.son_asama_id is None:
        hata = "Bu iş hiç başlamamış; ilk istasyonda malzemesiyle başlatılmalı."
    elif not adimlar:
        hata = "Bu işte kalan istasyon yok."
    kendi = hesap_personeli(request.user)
    if request.method == "POST" and not hata:
        kisi = next((p for p in personeller if str(p.pk) == request.POST.get("personel")), None)
        secimler = []
        for i, secenekler in enumerate(adimlar):
            secimler.append(next((a for a in secenekler if str(a.pk) == request.POST.get(f"adim_{i}")), None))
        if kisi is None:
            hata = "Kim yaptığını seçin."
        else:
            try:
                yapilan = servisler.kalanlari_tamamla(lot=lot, personel=kisi, secimler=secimler, kullanici=request.user)
            except ValidationError as e:
                hata = " ".join(e.messages)
            else:
                lot.refresh_from_db()
                messages.success(request, f"{lot.lot_no}: {', '.join(yapilan)} yapıldı olarak girildi"
                                          + (" · iş tamamlandı." if lot.durum == "tamamlandi" else "."))
                return redirect("lot_detay", lot.pk)
    return render(request, "uretim/lot_tamamla.html", {
        "lot": lot, "adimlar": adimlar, "personeller": personeller, "hata": hata,
        "secili_personel": request.POST.get("personel") or (str(kendi.pk) if kendi else "")})

@require_POST
@login_required
def islem_geri_al(request, pk):
    """Yönetici ya da düzeltme yetkili tablet: istasyonda yanlışlıkla başlatılan / bitirilen son işlemi geri alır."""
    islem = get_object_or_404(IslemKaydi, pk=pk)
    if not servisler.duzeltebilir(request.user, islem.lot):
        raise PermissionDenied("Bu işlemi geri alma yetkiniz yok.")
    try:
        messages.success(request, servisler.islem_geri_al(islem=islem, kullanici=request.user))
    except ValidationError as hata:
        messages.error(request, " ".join(hata.messages))
    return redirect("lot_detay", islem.lot_id)


@require_POST
@login_required
def is_iptal(request, pk):
    lot = get_object_or_404(UretimLotu, pk=pk)
    if not servisler.duzeltebilir(request.user, lot):
        raise PermissionDenied("Bu işi iptal etme yetkiniz yok.")
    try:
        servisler.is_iptal(lot=lot, kullanici=request.user, neden=request.POST.get("neden", ""))
        messages.success(request, f"{lot} iptal edildi; alınan malzeme stoğa döndü.")
        if lot.tur == "uretim" and lot.siparis_id:  # halı hiçbir istasyonda görünmez olur: söylenir, sipariş sayfasından açılır
            n = Siparis.objects.get(pk=lot.siparis_id).issiz_hali
            if n:
                messages.warning(request, f"⚠ {lot.siparis.siparis_no} siparişinde {n} halının artık işi yok. Halı yine yapılacaksa "
                                          "ofis sipariş sayfasından 'İşi baştan aç' desin.")
    except ValidationError as hata:
        messages.error(request, " ".join(hata.messages))
    return redirect("lot_detay", lot.pk)


@require_POST
@login_required
def siparis_iptal(request, pk):
    lot = get_object_or_404(UretimLotu.objects.select_related("siparis"), pk=pk)
    if not servisler.siparis_iptal_edilebilir(request.user, lot.siparis):
        raise PermissionDenied("Bu siparişi iptal etme yetkiniz yok.")
    try:
        k = servisler.siparis_iptal(siparis=lot.siparis, kullanici=request.user, neden=request.POST.get("neden", ""))
        messages.success(request, k.metin + ".")
    except ValidationError as hata:
        messages.error(request, " ".join(hata.messages))
    return redirect("lot_detay", lot.pk)


@login_required
def duzeltmeler(request):
    """Yönetici: son düzeltmeler (kim, ne zaman, neden) ve iptali geri açma."""
    if not request.user.is_superuser:
        raise PermissionDenied
    from .models import DuzeltmeKaydi
    if request.method == "POST":
        kayit = get_object_or_404(DuzeltmeKaydi, pk=request.POST.get("kayit"))
        try:
            servisler.iptali_geri_ac(kayit=kayit, kullanici=request.user)
            messages.success(request, f"Geri açıldı: {kayit.metin}")
        except ValidationError as hata:
            messages.error(request, " ".join(hata.messages))
        return redirect("duzeltmeler")
    kayitlar = DuzeltmeKaydi.objects.select_related("lot", "siparis", "kullanici")[:200]
    return render(request, "uretim/duzeltmeler.html", {"kayitlar": kayitlar})


def _tarih_araligi(request):
    bugun = timezone.localdate()
    form = TarihAraligiForm(request.GET or {"baslangic": bugun.replace(day=1), "bitis": bugun})
    if form.is_valid():
        return form, form.cleaned_data["baslangic"], form.cleaned_data["bitis"]
    return form, bugun.replace(day=1), bugun


@sadece_ofis
def rapor(request):
    form, bas, son = _tarih_araligi(request)
    personel = raporlar.personel_ozeti(bas, son)
    asama = raporlar.asama_ozeti(bas, son)
    makine = raporlar.makine_ozeti(bas, son)
    personel_istasyon = raporlar.personel_istasyon_ozeti(bas, son)
    for satir in personel + asama + makine + personel_istasyon:
        satir["sure_metni"] = raporlar.sure_metni(satir["toplam_sure"])
    toplam = raporlar.hali_toplamlari(bas, son)
    bekleme = raporlar.bekleme_ozeti(bas, son)
    for satir in bekleme:
        satir["ortalama_metni"] = uyarilar.sure_metni(satir["ortalama"])
        satir["en_uzun_metni"] = uyarilar.sure_metni(satir["en_uzun"])
    return render(
        request, "uretim/rapor.html",
        {"form": form, "personel": personel, "asama": asama, "makine": makine, "bas": bas, "son": son,
         "personel_istasyon": personel_istasyon, "bekleme": bekleme, "tamir": raporlar.tamir_ozeti(bas, son),
         "hali_toplamlari": [(ad, toplam[kod]) for kod, ad in raporlar.HALI_TOPLAMLARI]},
    )


@sadece_ofis
def rapor_excel(request):
    _, bas, son = _tarih_araligi(request)
    kitap = Workbook()
    kalin = Font(bold=True)

    def sayfa_yaz(sayfa, basliklar, satirlar):
        sayfa.append(basliklar)
        for hucre in sayfa[1]:
            hucre.font = kalin
        for satir in satirlar:
            sayfa.append(satir)
            for hucre in sayfa[sayfa.max_row]:
                if isinstance(hucre.value, Decimal):
                    hucre.number_format = "0.00"
        for sutun in sayfa.columns:
            sayfa.column_dimensions[sutun[0].column_letter].width = max(12, len(str(sutun[0].value)) + 4)

    # kg sütunları kalktı (2026-12-23: kg girilmiyor, hep 0); m² 2 hane, süre yazı + toplanabilir saat
    ozet_baslik = ["İşlem", "Giriş m²", "Çıkış m²", "Fire m²", "Fire % (m²)", "Süre", "Saat"]

    def ozet_satiri(s):
        return [
            s["islem_sayisi"], s["giris_m2"], s["cikis_m2"], s["fire_m2"], s["fire_yuzde_m2"],
            raporlar.sure_metni(s["toplam_sure"]), s["saat"],
        ]

    sayfa = kitap.active
    sayfa.title = "Personel"
    sayfa_yaz(sayfa, ["Personel"] + ozet_baslik,
              [[s["personel__ad_soyad"]] + ozet_satiri(s) for s in raporlar.personel_ozeti(bas, son)])

    sayfa_yaz(kitap.create_sheet("Aşamalar"), ["Aşama"] + ozet_baslik,
              [[s["asama__ad"]] + ozet_satiri(s) for s in raporlar.asama_ozeti(bas, son)])

    sayfa_yaz(kitap.create_sheet("Makineler"), ["Makine"] + ozet_baslik,
              [[s["makine__ad"]] + ozet_satiri(s) for s in raporlar.makine_ozeti(bas, son)])
    sayfa_yaz(kitap.create_sheet("Personel-İstasyon"), ["Personel", "İstasyon"] + ozet_baslik,
              [[s["personel__ad_soyad"], s["asama__ad"]] + ozet_satiri(s)
               for s in raporlar.personel_istasyon_ozeti(bas, son)])
    sayfa_yaz(kitap.create_sheet("İstasyonlar arası bekleme"), ["Geçiş", "İş sayısı", "Ortalama bekleme", "En uzun"],
              [[s["gecis"], s["sayi"], uyarilar.sure_metni(s["ortalama"]), uyarilar.sure_metni(s["en_uzun"])]
               for s in raporlar.bekleme_ozeti(bas, son)])

    toplam = raporlar.hali_toplamlari(bas, son)
    sayfa_yaz(kitap.create_sheet("Halı toplamı", 0),
              ["Halı", "Suni deri halı", "Suni deri m²", "Deri halı", "Deri m²", "Toplam halı", "Toplam m²"],
              [[ad] + [toplam[kod][h][x] for h in ("suni", "deri", "toplam") for x in ("hali", "m2")]
               for kod, ad in raporlar.HALI_TOPLAMLARI])
    kitap.active = 0

    detay = raporlar.tamamlanan_islemler(bas, son).select_related("lot", "asama", "makine", "personel", "bitiren")
    yerel = timezone.localtime
    sayfa_yaz(
        kitap.create_sheet("İşlem detayı"),
        ["İş", "Aşama", "Makine", "Personel", "Bitiren", "Başlangıç", "Bitiş", "Saat", "Giriş m²", "Çıkış m²", "Not"],
        [
            [i.lot.lot_no, i.asama.ad, i.makine.ad if i.makine else "", i.personel.ad_soyad, i.bitiren.ad_soyad if i.bitiren else "",
             yerel(i.baslangic).replace(tzinfo=None), yerel(i.bitis).replace(tzinfo=None),
             raporlar.saat_sayisi(i.bitis - i.baslangic), i.giris_m2, i.cikis_m2, i.aciklama]
            for i in detay.order_by("bitis")
        ],
    )

    yanit = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    yanit["Content-Disposition"] = f'attachment; filename="uretim_raporu_{bas}_{son}.xlsx"'
    kitap.save(yanit)
    return yanit


@sadece_ofis
def tablet_girisleri(request):
    """Hangi hesap ne zaman giriş yaptı / hangi istasyon ekranını açtı."""
    bugun = timezone.localdate()
    form = TarihAraligiForm(request.GET or {"baslangic": bugun, "bitis": bugun})
    bas, son = (form.cleaned_data["baslangic"], form.cleaned_data["bitis"]) if form.is_valid() else (bugun, bugun)
    alt, ust = raporlar._aralik(bas, son)
    kayitlar = OturumKaydi.objects.filter(zaman__gte=alt, zaman__lt=ust).select_related("asama")
    hesap = request.GET.get("hesap", "")
    if hesap:
        kayitlar = kayitlar.filter(kullanici_adi=hesap)
    hesaplar = OturumKaydi.objects.order_by("kullanici_adi").values_list("kullanici_adi", flat=True).distinct()

    ozet = {}
    for k in kayitlar.order_by("zaman"):
        o = ozet.setdefault(k.kullanici_adi, {"hesap": k.kullanici_adi, "ilk": k.zaman, "son": k.zaman,
                                               "istasyonlar": [], "cihaz": k.cihaz})
        o["son"] = k.zaman
        if k.asama and k.asama.ad not in o["istasyonlar"]:
            o["istasyonlar"].append(k.asama.ad)
    return render(request, "uretim/tablet_girisleri.html", {
        "form": form, "kayitlar": kayitlar[:500], "ozet": list(ozet.values()), "hesap": hesap, "hesaplar": hesaplar,
    })
