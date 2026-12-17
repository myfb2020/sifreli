"""💬 Atölye mesajları (2026-12-03, kullanıcı).

İstasyon tabletleri, ofis, yönetici ve personel birbirine yazar; bayi bu bölümü hiç görmez (bayi yalnız ofisle
yazışır: `SiparisMesaji`). Hazır düğmeler: malzeme lazım, iş bitti, sorun var, makine arızası, serbest mesaj.
Malzeme talebi ofiste açık durur, ofis / yönetici "Getirildi" deyince kapanır ve isteyene haber gider.
Okunmamış sayısı hesaba göre (`MesajOkuma.son_pk`); kişiye / istasyona / ofise giden mesajda ilk okuyan yazılır.
"""

from datetime import timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.files.base import ContentFile
from django.db.models import Max, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import bildirim, fotograf
from .models import (
    Asama, AtolyeMesaji, HesapAyari, MesajOkuma, UretimLotu, hesap_bayisi, hesap_istasyonu, hesap_personeli,
)

SON_ISTASYON = "son_istasyon"  # istasyon ekranı açılınca oturuma yazılır: tablet o istasyonun mesajlarını görür
GOSTERILEN = 150


def calisan_mi(request):
    k = request.user
    return k.is_authenticated and getattr(request, "bayi", None) is None and hesap_bayisi(k) is None


def _calisan(request):
    if not calisan_mi(request):
        raise PermissionDenied("Bu bölüm atölye çalışanları içindir.")


def kisi_adi(kullanici):
    if kullanici is None:
        return "—"
    p = hesap_personeli(kullanici)
    return str(p) if p else (kullanici.get_full_name() or kullanici.username)


def istasyonlarim(request):
    """Hesabın baktığı istasyonlar: bağlı olduğu + en son açtığı istasyon ekranı."""
    kumesi = set()
    bagli = hesap_istasyonu(request.user)
    if bagli:
        kumesi.add(bagli.pk)
    son = request.session.get(SON_ISTASYON)
    if isinstance(son, int):
        kumesi.add(son)
    return kumesi


def gorunen(request):
    """Hesabın görebileceği mesajlar: herkese, kendisine, istasyonuna, (ofisse) ofise ve istasyonlara giden; kendi yazdıkları.
    Kişiden kişiye mesajı yalnız ikisi görür."""
    k = request.user
    q = Q(hedef="herkes") | Q(hedef_kisi=k) | Q(gonderen=k) | Q(hedef="istasyon", hedef_istasyon__in=istasyonlarim(request))
    if k.is_staff:
        q |= Q(hedef__in=("ofis", "istasyon"))
    if k.is_superuser:  # yönetici hazır mesajları kim kime yazarsa yazsın görür (kullanıcı 2026-12-03)
        q |= Q(tur__in=AtolyeMesaji.HAZIR)
    return AtolyeMesaji.objects.filter(q)


LISTE_GUN = 7  # listede son 7 gün; eskiler "Eski mesajlar"da, açık talepler kapanana kadar her zaman


def okunmamis(request):
    son = MesajOkuma.objects.filter(kullanici=request.user).values_list("son_pk", flat=True).first() or 0
    return gorunen(request).filter(pk__gt=son).exclude(gonderen=request.user).exclude(kaldiranlar=request.user)


def _bana_gelen(request):
    """Okundu bilgisi yazılacak mesajlar: bu hesaba, istasyonuna ya da (ofisse) ofise gelen."""
    k = request.user
    q = Q(hedef_kisi=k) | Q(hedef="istasyon", hedef_istasyon__in=istasyonlarim(request))
    if k.is_staff:
        q |= Q(hedef="ofis")
    return AtolyeMesaji.objects.filter(q).exclude(gonderen=k)


def _okundu_yap(request, en_son):
    simdi = timezone.now()
    _bana_gelen(request).filter(okuyan__isnull=True, pk__lte=en_son).update(okuyan=request.user, okunma=simdi)
    MesajOkuma.objects.update_or_create(kullanici=request.user, defaults={"son_pk": en_son})


def alici_secenekleri(request):
    """[(değer, ad)]: ofis, herkes, istasyonlar (i<pk>), kişiler (k<pk>); bayi hesapları ve kendisi yok."""
    secenekler = [("ofis", "🏢 Ofis"), ("herkes", "📢 Herkes")]
    secenekler += [(f"i{a.pk}", f"🏭 {a.ad}") for a in Asama.objects.filter(aktif=True).order_by("sira")]
    bayi_idleri = set(HesapAyari.objects.filter(musteri__isnull=False).values_list("kullanici_id", flat=True))
    kisiler = []
    for k in get_user_model().objects.filter(is_active=True).exclude(pk=request.user.pk).order_by("username"):
        if k.pk in bayi_idleri and not k.is_staff:
            continue
        if k.username.startswith("silinen-"):
            continue
        kisiler.append((f"k{k.pk}", f"👤 {kisi_adi(k)}"))
    return secenekler + sorted(kisiler, key=lambda x: x[1].lower())


class MesajFormu(forms.Form):
    TURLER = [t for t in AtolyeMesaji.TURLER if t[0] in ("mesaj", "malzeme", "bitti", "sorun", "ariza")]
    OFISE = ("malzeme", "ariza")  # malzeme talebini ve arızayı ofis / yönetici karşılar
    tur = forms.ChoiceField(choices=TURLER, initial="mesaj", widget=forms.RadioSelect)
    alici = forms.ChoiceField(label="Kime", choices=[])
    metin = forms.CharField(label="Mesaj", required=False, max_length=500, widget=forms.Textarea(attrs={"rows": 3}))
    foto = forms.ImageField(label="📷 Fotoğraf (isteğe bağlı)", required=False)
    lot_no = forms.CharField(label="İş no (isteğe bağlı)", required=False, max_length=20,
                             widget=forms.TextInput(attrs={"placeholder": "IS-2026-…", "list": "isler", "autocomplete": "off"}))

    def __init__(self, *args, request=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["alici"].choices = alici_secenekleri(request)

    def clean(self):
        v = super().clean()
        tur = v.get("tur")
        if tur in self.OFISE:
            v["alici"] = "ofis"
        if tur in ("mesaj", "malzeme", "sorun") and not (v.get("metin") or "").strip() and not v.get("foto"):
            self.add_error("metin", "Ne lazım olduğunu yazın (ör. Rono RN03, 2 rulo)." if tur == "malzeme"
                           else "Ne yazmak istediğinizi yazın.")
        no = (v.get("lot_no") or "").strip().upper()
        v["lot"] = None
        if no:
            v["lot"] = UretimLotu.objects.filter(lot_no=no).select_related("siparis").first()
            if v["lot"] is None:
                self.add_error("lot_no", "Bu numarada iş yok.")
        if v.get("foto"):
            try:
                v["foto_icerik"] = fotograf.kucult(v["foto"])
            except fotograf.FotografHatasi as hata:
                self.add_error("foto", str(hata))
        return v


def mesaj_gonder(gonderen, tur, alici, metin="", gonderen_istasyon=None, lot=None, siparis=None, foto_icerik=None):
    """Mesajı kaydeder ve alıcılara telefon bildirimi gönderir. alici: 'ofis' | 'herkes' | 'i<pk>' | 'k<pk>'."""
    m = AtolyeMesaji(gonderen=gonderen, gonderen_istasyon=gonderen_istasyon, tur=tur, metin=(metin or "").strip()[:500],
                     lot=lot, siparis=siparis or (lot.siparis if lot else None))
    if alici.startswith("i"):
        m.hedef, m.hedef_istasyon = "istasyon", Asama.objects.get(pk=int(alici[1:]))
    elif alici.startswith("k"):
        m.hedef, m.hedef_kisi = "kisi", get_user_model().objects.get(pk=int(alici[1:]))
    else:
        m.hedef = alici
    if tur == "malzeme":
        m.talep = "acik"
    if foto_icerik:
        m.foto.save("mesaj.jpg", ContentFile(foto_icerik), save=False)
    m.save()
    _bildir(m)
    return m


def _bildir(m):
    baslik = f"{dict(AtolyeMesaji.TURLER)[m.tur]} · {kisi_adi(m.gonderen)}"
    if m.gonderen_istasyon:
        baslik += f" ({m.gonderen_istasyon.ad})"
    metin = (m.metin or "📷 Fotoğraf")[:100] + (f" · {m.lot.lot_no}" if m.lot else "")
    adres = reverse("mesajlar")
    try:
        if m.hedef == "ofis":
            bildirim.ofise_bildir(baslik, metin, adres + ("?gor=talep" if m.talep else ""))
        elif m.hedef == "kisi":
            bildirim.kullanicilara_bildir([m.hedef_kisi_id], baslik, metin, adres)
        elif m.hedef == "istasyon":
            idler = HesapAyari.objects.filter(istasyon=m.hedef_istasyon).values_list("kullanici_id", flat=True)
            bildirim.kullanicilara_bildir(list(idler), baslik, metin, adres)
    except Exception:  # bildirim mesajı hiçbir zaman bozmasın
        pass


def gonderen_istasyonu(request):
    if request.user.is_staff:
        return None
    son = request.session.get(SON_ISTASYON)
    a = Asama.objects.filter(pk=son, aktif=True).first() if isinstance(son, int) else None
    return a or hesap_istasyonu(request.user)


@login_required
def mesajlar(request):
    _calisan(request)
    gor = request.GET.get("gor", "")
    eski = request.GET.get("eski") == "1"
    tur = request.GET.get("tur", "") if request.user.is_superuser else ""
    qs = gorunen(request).exclude(kaldiranlar=request.user).select_related(
        "gonderen", "gonderen_istasyon", "hedef_istasyon", "hedef_kisi", "okuyan", "kapatan", "lot", "siparis")
    sinir = timezone.now() - timedelta(days=LISTE_GUN)
    eski_sayi = qs.filter(zaman__lt=sinir).exclude(talep="acik").count()
    qs = qs.filter(zaman__lt=sinir).exclude(talep="acik") if eski else qs.filter(Q(zaman__gte=sinir) | Q(talep="acik"))
    if tur in AtolyeMesaji.HAZIR:
        qs = qs.filter(tur=tur)
    if gor == "talep":
        qs = qs.filter(talep="acik")
    elif gor == "gelen":
        qs = qs.exclude(gonderen=request.user)
    elif gor == "giden":
        qs = qs.filter(gonderen=request.user)
    satirlar = list(qs[:GOSTERILEN])
    son = MesajOkuma.objects.filter(kullanici=request.user).values_list("son_pk", flat=True).first() or 0
    en_son = gorunen(request).aggregate(e=Max("pk"))["e"] or 0
    for m in satirlar:
        m.yeni = m.pk > son and m.gonderen_id != request.user.pk
        m.kimden = ("⏰ Program" if m.gonderen_id is None else kisi_adi(m.gonderen)) + (f" · {m.gonderen_istasyon.ad}" if m.gonderen_istasyon else "")
        m.kime = (m.hedef_istasyon.ad if m.hedef == "istasyon" and m.hedef_istasyon else
                  kisi_adi(m.hedef_kisi) if m.hedef == "kisi" else m.get_hedef_display())
        m.okuyan_adi = kisi_adi(m.okuyan) if m.okuyan_id else ""
        m.cevap = (f"k{m.gonderen_id}" if m.gonderen_id and m.gonderen_id != request.user.pk else "")
        m.silinir = m.gonderen_id == request.user.pk and m.tur in AtolyeMesaji.SILINEBILIR
        m.kaldirilir = m.talep != "acik"
    _okundu_yap(request, en_son)
    acik_talep = gorunen(request).filter(talep="acik").count()
    return render(request, "uretim/mesajlar.html", {
        "satirlar": satirlar, "gor": gor, "acik_talep": acik_talep, "turler": MesajFormu.TURLER,
        "talep_kapatir": request.user.is_staff, "eski": eski, "eski_sayi": eski_sayi, "liste_gun": LISTE_GUN, "tur": tur,
        "tur_suzgeci": [(t, ad) for t, ad in AtolyeMesaji.TURLER if t in AtolyeMesaji.HAZIR] if request.user.is_superuser else []})


def _geri(request):
    geri = request.POST.get("geri") or ""
    return redirect(geri if geri.startswith("/") and not geri.startswith("//") else "mesajlar")


@require_POST
@login_required
def mesaj_kaldir(request, pk=None):
    """✕ Kaldır: mesaj yalnız bu hesabın listesinden kalkar. pk yoksa okunmuş bütün mesajlar (açık talepler hariç)."""
    _calisan(request)
    qs = gorunen(request).exclude(talep="acik").exclude(kaldiranlar=request.user)
    if pk is None:
        son = MesajOkuma.objects.filter(kullanici=request.user).values_list("son_pk", flat=True).first() or 0
        secilen = list(qs.filter(Q(pk__lte=son) | Q(gonderen=request.user)))
        messages.success(request, f"{len(secilen)} mesaj listenizden kaldırıldı." if secilen else "Kaldırılacak mesaj yok.")
    else:
        secilen = list(qs.filter(pk=pk))
    for m in secilen:
        m.kaldiranlar.add(request.user)
    return _geri(request)


@require_POST
@login_required
def mesaj_sil(request, pk):
    """Yazan kendi mesajını herkesten siler (yanlış yazdıysa). Malzeme talebi, arıza ve sorun silinemez: kayıt kalır."""
    _calisan(request)
    m = get_object_or_404(AtolyeMesaji, pk=pk, gonderen=request.user)
    if m.tur not in AtolyeMesaji.SILINEBILIR:
        raise PermissionDenied("Malzeme talebi, arıza ve sorun bildirimi silinemez; listenizden kaldırabilirsiniz.")
    if m.foto:
        m.foto.delete(save=False)
    m.delete()
    messages.success(request, "Mesaj silindi.")
    return _geri(request)


@login_required
def mesaj_yeni(request):
    _calisan(request)
    ilk = {"tur": request.GET.get("tur") if request.GET.get("tur") in dict(MesajFormu.TURLER) else "mesaj",
           "alici": request.GET.get("alici") or ("herkes" if request.user.is_staff else "ofis")}
    lot = UretimLotu.objects.filter(pk=request.GET.get("lot")).first() if (request.GET.get("lot") or "").isdigit() else None
    if lot:
        ilk["lot_no"] = lot.lot_no
    form = MesajFormu(request.POST or None, request.FILES or None, request=request, initial=ilk)
    if request.method == "POST" and form.is_valid():
        v = form.cleaned_data
        m = mesaj_gonder(request.user, v["tur"], v["alici"], v.get("metin"), gonderen_istasyonu(request), v["lot"],
                         foto_icerik=v.get("foto_icerik"))
        messages.success(request, "📦 Malzeme talebiniz ofise iletildi." if m.talep else "Mesajınız gönderildi.")
        geri = request.POST.get("geri") or ""
        return redirect(geri if geri.startswith("/") and not geri.startswith("//") else "mesajlar")
    istasyon = gonderen_istasyonu(request)
    isler = UretimLotu.objects.filter(durum__in=("bekliyor", "islemde")).order_by("-pk")
    if istasyon:
        isler = isler.filter(Q(son_asama=istasyon) | Q(islemler__asama=istasyon)).distinct()
    return render(request, "uretim/mesaj_yeni.html", {
        "form": form, "isler": list(isler.values_list("lot_no", flat=True)[:60]), "ofise": MesajFormu.OFISE,
        "geri": request.GET.get("geri", "")})


@require_POST
@login_required
def talep_kapat(request, pk):
    """Ofis / yönetici: malzeme getirildi → talep kapanır, isteyen istasyona ya da kişiye haber gider."""
    if not request.user.is_staff:
        raise PermissionDenied
    m = get_object_or_404(AtolyeMesaji, pk=pk, talep="acik")
    m.talep, m.kapatan, m.kapanma = "getirildi", request.user, timezone.now()
    m.save(update_fields=["talep", "kapatan", "kapanma"])
    alici = f"i{m.gonderen_istasyon_id}" if m.gonderen_istasyon_id else (f"k{m.gonderen_id}" if m.gonderen_id else "")
    if alici:
        not_ = (request.POST.get("not") or "").strip()[:200]
        mesaj_gonder(request.user, "getirildi", alici, f"Getirildi: {m.metin}" + (f" — {not_}" if not_ else ""), lot=m.lot)
    messages.success(request, "Talep kapandı; isteyene haber gitti.")
    return redirect(f"{reverse('mesajlar')}?gor={request.POST.get('gor', '')}")


@login_required
def mesaj_durum(request):
    """Her sayfa 30 sn'de bir sorar: okunmamış mesaj sayısı ve en yenisi (üst bant + ses için)."""
    if not calisan_mi(request):
        return JsonResponse({"sayi": 0, "son": 0})
    yeni = okunmamis(request).select_related("gonderen", "gonderen_istasyon")
    son = yeni.first()
    veri = {"sayi": yeni.count(), "son": son.pk if son else 0}
    if son:
        veri["metin"] = (f"{dict(AtolyeMesaji.TURLER)[son.tur]} · {kisi_adi(son.gonderen)}"
                         + (f" ({son.gonderen_istasyon.ad})" if son.gonderen_istasyon else "") + ": " + (son.metin or "📷")[:90])
    if request.user.is_staff:
        veri["talep"] = AtolyeMesaji.objects.filter(talep="acik").count()
    return JsonResponse(veri)


def mesaj_sayilari(request):
    """Menü rozetleri (bağlam): okunmamış mesaj ve (ofiste) açık malzeme talebi."""
    if not calisan_mi(request):
        return {}
    try:
        veri = {"atolye_mesaj": okunmamis(request).count()}
        if request.user.is_staff:
            veri["acik_talep"] = AtolyeMesaji.objects.filter(talep="acik").count()
        return veri
    except Exception:  # tablo henüz yoksa (göç sırasında) sayfa yine açılsın
        return {}


def is_mesajlari(request, lot):
    """İşin sayfasında: bu işe bağlı mesajlar (hesabın görebildikleri)."""
    satirlar = list(gorunen(request).filter(lot=lot).select_related("gonderen", "gonderen_istasyon")[:30])
    for m in satirlar:
        m.kimden = kisi_adi(m.gonderen) + (f" · {m.gonderen_istasyon.ad}" if m.gonderen_istasyon else "")
    return satirlar
