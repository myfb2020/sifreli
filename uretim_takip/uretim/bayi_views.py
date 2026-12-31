"""Bayi tarafı (Siparişlerim, basit sipariş, davet) ve ofisin Bayiler sayfası; ofise yeni sipariş bildirimi."""

import json
import os
import re
import secrets
import unicodedata
from datetime import timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.forms import SetPasswordForm
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import bildirim, foto_model, foto_temel, fotograf, servisler, tekrar
from .arama import ayni_ad
from .forms import CokluResimAlani, olcu_formseti
from .models import (
    BayiDavet, BildirimAboneligi, HesapAyari, KatalogModeli, KatalogSerisi, Musteri, Renk, Siparis, SiparisMesaji,
    TopluSiparis, UretimLotu, UrunFiyati,
)
from .views import sadece_ofis
from .duyuru_views import bayi_bandi as duyuru_bandi

DAVET_GUN = 7


def bayi_adina_notu(request):
    """Ofis 👁 Bayi gözüyle sipariş verdiyse siparişin notuna kimin girdiği yazılır."""
    if getattr(request, "bayi_gozu", False):
        return f"\n(Ofis bayi adına girdi: {request.user.get_full_name() or request.user.username})"
    return ""


def _bayi(request):
    if getattr(request, "bayi", None) is None:
        raise PermissionDenied("Bu sayfa bayi hesapları içindir.")
    return request.bayi


# --- Bayi: Siparişlerim ------------------------------------------------------------


@login_required
def bayi_ana(request):
    bayi = _bayi(request)
    siparisler = (
        Siparis.objects.filter(musteri=bayi, bayide_gizli=False)
        .select_related("katalog_modeli", "renk", "tasarim", "toplu")
        .prefetch_related(Prefetch("lotlar", queryset=UretimLotu.objects.select_related("son_asama", "kalem").prefetch_related("olculer__kalem")),
                          "kalemler", "tamirler", "fotograflar", "mesajlar", "odemeler")
        .order_by("-tarih", "-pk")
    )
    satirlar = []
    from .models import hat_turleri

    deri_turleri = set(hat_turleri("deri"))
    from .toplu_views import bayi_topluleri, reddedilen_topluler, son_retler

    topluler = bayi_topluleri(bayi)  # toplu siparişin halıları tek tek değil, toplu kartın içinde (2026-12-23)
    retler = son_retler()
    topluler = topluler + reddedilen_topluler(bayi, retler)
    for s in siparisler.filter(toplu=None)[:150]:
        tasarim = getattr(s, "tasarim", None)
        ret = s.durum == "iptal" and (("sp", s.pk) in retler or bool(tasarim and tasarim.durum == "reddedildi"))
        if s.durum == "iptal" and not ret:
            continue
        d = s.bayi_durumu()
        satirlar.append({"s": s, "t": tasarim, "d": d, "adimlar": _asama_cizgisi(d, deri=s.hali_turu_id in deri_turleri, post=bool(s.post_urunu_id)),
                         "reddedildi": ret, "neden": "" if tasarim and tasarim.ofis_notu else retler.get(("sp", s.pk), "")})
    acik = [r for r in satirlar if not r["reddedildi"]]
    teslimler = [r["s"].teslim_tarihi for r in acik if r["d"]["kod"] in ("acik", "uretimde") and r["s"].teslim_tarihi]
    teslimler += [t.teslim_tarihi for t in topluler if t.durum == "acik" and not t.hazir_mi]
    ozet = {"onay": sum(1 for r in acik if r["d"]["kod"] in ("onay", "odeme"))
            + sum(1 for t in topluler if t.durum in ("onay", "odeme")),
            "uretimde": sum(1 for r in acik if r["d"]["kod"] in ("acik", "uretimde"))
            + sum(1 for t in topluler if t.durum == "acik" and not t.hazir_mi),
            "hazir": sum(1 for r in acik if r["d"]["kod"] == "tamamlandi")
            + sum(1 for t in topluler if t.durum == "acik" and t.hazir_mi),
            "teslim": min(teslimler) if teslimler else None}
    from .showroom_views import _secim_satiri, son_bakilanlar
    from .models import ShowroomSecimi
    yeni = set(SiparisMesaji.objects.filter(siparis__musteri=bayi, bayiden=False, okundu=False).values_list("pk", flat=True))
    genel_yeni = SiparisMesaji.objects.filter(musteri=bayi, siparis__isnull=True, bayiden=False, okundu=False).count()
    from .models import MusteriIstegi
    istek_sayisi = MusteriIstegi.objects.filter(musteri=bayi).count()
    istek_yeni = MusteriIstegi.objects.filter(musteri=bayi, okundu=False).count()
    if yeni and not request.bayi_gozu:  # bayi sayfayı açınca atölyenin mesajları okunmuş sayılır (🔔 söner); yeniler bu sefer vurgulu
        SiparisMesaji.objects.filter(pk__in=yeni).update(okundu=True)
    en_yakin = min((r for r in acik if r["d"]["kod"] in ("acik", "uretimde") and r["s"].teslim_tarihi),
                   key=lambda r: r["s"].teslim_tarihi, default=None)
    return render(request, "uretim/bayi_ana.html", {
        "satirlar": satirlar, "ozet": ozet, "ornek": _tur_ornekleri(), "yeni_mesajlar": yeni, "genel_yeni": genel_yeni, "istek_sayisi": istek_sayisi, "istek_yeni": istek_yeni, "en_yakin": en_yakin,
        "secimler": [_secim_satiri(x, panel=True) for x in ShowroomSecimi.objects.filter(musteri=bayi)[:6]],
        "secim_toplam": ShowroomSecimi.objects.filter(musteri=bayi).count(),
        "son": son_bakilanlar(request)[:8],
        "kahraman": KatalogModeli.objects.filter(kod__in=["IPS-476", "BNA-019"]).exclude(resim="").order_by("-kod").first(),
        "duyuru": duyuru_bandi(bayi),
        "topluler": topluler})


@login_required
def bayi_secimim(request):
    """Bayi: Seçimim / favoriler, 'Siparişe çevir' ile (Showroom'daki liste aynısı, sipariş düğmeli)."""
    from .showroom_views import _secim_satiri
    from .models import ShowroomSecimi
    bayi = _bayi(request)
    return render(request, "uretim/bayi_secimim.html", {
        "satirlar": [_secim_satiri(x, panel=True) for x in ShowroomSecimi.objects.filter(musteri=bayi)],
        "saklama": ShowroomSecimi.SAKLAMA_GUN})


MESAJ_FOTO_EN_COK = 1


def _mesaj_kaydet(request, musteri, siparis, bayiden):
    """Bayi ↔ ofis mesajı (yazı ve/veya bir fotoğraf). Kaydedilen mesaj ya da None (boş / bozuk fotoğraf)."""
    metin = (request.POST.get("metin") or "").strip()[:1000]
    dosya = request.FILES.get("foto")
    icerik = None
    if dosya:
        try:
            icerik = fotograf.kucult(dosya)
        except fotograf.FotografHatasi as hata:
            messages.error(request, str(hata))
            return None
    if not metin and not icerik:
        return None
    m = SiparisMesaji(siparis=siparis, musteri=musteri, yazan=request.user, bayiden=bayiden, metin=metin)
    if icerik:
        from django.core.files.base import ContentFile
        m.foto.save("mesaj.jpg", ContentFile(icerik), save=False)
    m.save()
    return m


def metin_kisalt(metin, sinir=1000):
    """Uzun mesaj kısalırken sondaki bağlantı satırları (sipariş formu, broşür, düğme) korunur (2026-12-30)."""
    if len(metin) <= sinir:
        return metin
    satirlar = metin.split("\n")
    son = []
    while satirlar and "http" in satirlar[-1]:
        son.insert(0, satirlar.pop())
    kuyruk = "\n".join(son)
    return ("\n".join(satirlar)[:max(0, sinir - len(kuyruk) - 2)].rstrip() + "…\n" + kuyruk).rstrip()[:sinir]


def bayiye_bildir(musteri, baslik, metin, adres=None):
    """Bayinin hesaplarının telefonlarına bildirim (ofis cevap yazınca, müşteri isteği gelince)."""
    try:
        idler = HesapAyari.objects.filter(musteri=musteri, kullanici__is_active=True).values_list("kullanici_id", flat=True)
        bildirim.kullanicilara_bildir(list(idler), baslik, metin, adres or reverse("bayi_mesajlarim"))
    except Exception:
        pass


def uygulamada_mi(musteri):
    """Müşterinin açık bir bayi hesabı var mı (mesaj, bildirim ve form bağlantısı ona ulaşır mı)?"""
    return musteri.bayi_hesaplari.filter(kullanici__is_active=True).exists()


def bayiye_haber(request, siparis, baslik, metin):
    """Ofisten bayiye siparişle ilgili haber (onay, sipariş formu, ödeme, sevk): siparişin mesajlarına atölyeden yazı
    (bayide 🔔 + sipariş kartında 'yeni'), telefonuna bildirim; ofise bir kez 'WhatsApp'tan da haber ver' bağlantısı.
    Dönen: mesaj gitti mi. Uygulama hesabı olmayan müşteriye gitmez; ofise WhatsApp'la gönderme bağlantısı kalır."""
    musteri = siparis.musteri
    whatsapp = {"pk": siparis.pk, "gitti": uygulamada_mi(musteri), "adres": _whatsapp(
        musteri.telefon, f"Merhaba, {siparis.siparis_no} ({siparis.urun}):\n{metin}\nBienna Fur")}
    request.session["wa_haber"] = whatsapp
    if not whatsapp["gitti"]:
        return False
    SiparisMesaji.objects.create(siparis=siparis, musteri=musteri, yazan=request.user, bayiden=False, metin=metin_kisalt(metin))
    bayiye_bildir(musteri, baslik, metin.split("\n", 1)[0][2:].strip()[:120], reverse("bayi_ana") + "#siparislerim")
    return True


def onay_haberi(request, siparis, *, onaylandi, not_=""):
    """Ofis bayi siparişini onaylayınca / onaylamayınca (2026-12-14). Onayda 2026-12-17'den teşekkür yazısı."""
    not_ = (not_ or "").strip()
    if onaylandi:
        from .odeme_views import tesekkur_metni

        baslik = f"✅ {siparis.siparis_no} onaylandı"
        metin = tesekkur_metni(siparis) + (f"\nAtölyenin notu: {not_}" if not_ else "")
    else:
        baslik = f"❌ {siparis.siparis_no} onaylanmadı"
        metin = ("❌ Siparişiniz onaylanmadı." + (f"\nAtölyenin notu: {not_}" if not_ else "")
                 + "\nSorunuz varsa bu siparişin altından atölyeye yazabilirsiniz.")
    return bayiye_haber(request, siparis, baslik, metin)


def _ofis_cevabi(request, musteri, siparis):
    m = _mesaj_kaydet(request, musteri, siparis, bayiden=False)
    if m:
        SiparisMesaji.objects.filter(musteri=musteri, siparis=siparis, bayiden=True, okundu=False).update(okundu=True)
        bayiye_bildir(musteri, "💬 Bienna atölyeden cevap", (f"{siparis.siparis_no}: " if siparis else "") + (m.metin or "📷 Fotoğraf")[:90])
    return m


@require_POST
@login_required
def bayi_mesaj(request, pk=None):
    """Bayi atölyeye yazar (siparişe bağlı ya da genel; fotoğraf eklenebilir); ofise telefon bildirimi gider."""
    bayi = _bayi(request)
    siparis = get_object_or_404(Siparis, pk=pk, musteri=bayi, bayide_gizli=False) if pk else None
    geri = f"{reverse('bayi_ana')}#sp-{siparis.pk}" if siparis else reverse("bayi_mesajlarim")
    if request.bayi_gozu:  # ofis bayi gözüyle yazdıysa: atölyenin cevabı
        if _ofis_cevabi(request, bayi, siparis):
            messages.success(request, "Cevabınız bayiye iletildi.")
        return redirect(geri)
    m = _mesaj_kaydet(request, bayi, siparis, bayiden=True)
    if m:
        bildirim.ofise_bildir("💬 Bayi mesajı", f"{bayi}" + (f" · {siparis.siparis_no}" if siparis else "") + f": {(m.metin or '📷 Fotoğraf')[:80]}",
                              reverse("siparis_detay", args=[siparis.pk]) + "#mesajlar" if siparis
                              else reverse("ofis_bayi_mesajlari", args=[bayi.pk]))
        messages.success(request, "Mesajınız atölyeye iletildi.")
    return redirect(geri)


@login_required
def bayi_mesajlarim(request):
    """Bayi: atölye ile bütün yazışma (genel + siparişler); genel mesaj buradan yazılır. Açınca cevaplar okunur."""
    bayi = _bayi(request)
    mesajlar = list(SiparisMesaji.objects.filter(musteri=bayi).filter(Q(siparis__isnull=True) | Q(siparis__bayide_gizli=False))
                    .select_related("siparis").order_by("-zaman", "-pk")[:200])
    yeni = {m.pk for m in mesajlar if not m.bayiden and not m.okundu}
    if yeni and not request.bayi_gozu:
        SiparisMesaji.objects.filter(pk__in=yeni).update(okundu=True)
    return render(request, "uretim/bayi_mesajlarim.html", {"mesajlar": mesajlar, "yeni": yeni})


@require_POST
@login_required
@permission_required("uretim.view_siparis", raise_exception=True)  # siparişi gören (ofis grubu) cevap da yazar
def ofis_mesaj(request, pk):
    """Ofis siparişin sayfasından bayiye cevap yazar (fotoğraf eklenebilir); bayinin telefonuna bildirim gider."""
    siparis = get_object_or_404(Siparis, pk=pk)
    if _ofis_cevabi(request, siparis.musteri, siparis):
        messages.success(request, "Cevabınız bayiye iletildi.")
    siparis.mesajlar.filter(bayiden=True, okundu=False).update(okundu=True)
    return redirect(f"{reverse('siparis_detay', args=[siparis.pk])}#mesajlar")


@login_required
@permission_required("uretim.view_siparis", raise_exception=True)
def ofis_bayi_mesajlari(request, pk=None):
    """Ofis: bayi mesajları. pk yoksa bayi bayi özet; pk varsa o bayiyle bütün yazışma + genel cevap formu."""
    from .models import Asama
    if pk is None:
        bayiler = []
        for musteri in Musteri.objects.filter(bayi_mesajlari__isnull=False).distinct():
            son = musteri.bayi_mesajlari.order_by("-zaman", "-pk").first()
            bayiler.append({"m": musteri, "son": son,
                            "yeni": musteri.bayi_mesajlari.filter(bayiden=True, okundu=False).count()})
        bayiler.sort(key=lambda x: (-x["yeni"], -(x["son"].zaman.timestamp() if x["son"] else 0)))
        return render(request, "uretim/ofis_bayi_mesajlari.html", {"bayiler": bayiler})
    musteri = get_object_or_404(Musteri, pk=pk)
    if request.method == "POST":
        if _ofis_cevabi(request, musteri, None):
            messages.success(request, "Cevabınız bayiye iletildi.")
        return redirect("ofis_bayi_mesajlari", pk=musteri.pk)
    mesajlar = list(musteri.bayi_mesajlari.select_related("siparis", "yazan").order_by("zaman", "pk"))
    musteri.bayi_mesajlari.filter(bayiden=True, okundu=False).update(okundu=True)
    return render(request, "uretim/ofis_bayi_mesajlari.html", {
        "musteri": musteri, "mesajlar": mesajlar, "istasyonlar": Asama.objects.filter(aktif=True).order_by("sira")})


@require_POST
@login_required
@permission_required("uretim.view_siparis", raise_exception=True)
def bayi_mesaj_ilet(request, pk):
    """Ofis bayinin mesajını bir istasyona iletir (atölye mesajı 🤝 Bayiden). İstasyon bayiyle doğrudan konuşmaz."""
    from django.core.files.base import ContentFile

    from .models import Asama
    from .mesaj_views import mesaj_gonder
    m = get_object_or_404(SiparisMesaji.objects.select_related("siparis", "musteri"), pk=pk, bayiden=True)
    istasyon = get_object_or_404(Asama, pk=request.POST.get("istasyon") or 0, aktif=True)
    lot = m.siparis.lotlar.exclude(durum="iptal").order_by("-pk").first() if m.siparis else None
    ek = (request.POST.get("not") or "").strip()[:200]
    metin = f"{m.musteri}" + (f" · {m.siparis.siparis_no}" if m.siparis else "") + f": {m.metin}" + (f"\nOfis: {ek}" if ek else "")
    icerik = None
    if m.foto:
        with m.foto.open("rb") as f:
            icerik = f.read()
    mesaj_gonder(request.user, "bayi", f"i{istasyon.pk}", metin, lot=lot, siparis=m.siparis, foto_icerik=icerik)
    m.okundu = True
    m.save(update_fields=["okundu"])
    messages.success(request, f"Mesaj {istasyon.ad} istasyonuna iletildi.")
    geri = request.POST.get("geri") or ""
    return redirect(geri if geri.startswith("/") and not geri.startswith("//") else "ofis_bayi_mesajlari_ozet")


@login_required
@require_POST
def son_bakilan(request):
    """Katalogda model seçilince 'son baktıklarınız' listesine (oturumda)."""
    from .showroom_views import son_bakilan_ekle
    _bayi(request)
    kod = (request.POST.get("kod") or "").upper()[:20]
    if KatalogModeli.objects.filter(kod=kod, aktif=True, bayiye_acik=True).exists():
        son_bakilan_ekle(request, kod)
    return JsonResponse({"tamam": True})


ADIMLAR = ["Onay", "Lazer", "Dikiş", "Kenar", "Sevk"]
DERI_ADIMLARI = ["Onay", "Kesim · dikim", "Kaplama · çakım", "Kenar", "Sevk"]  # deri hattı (2026-12-16)
POST_ADIMLARI = ["Onay", "Sevk"]  # dana post stoktan verilir (2026-12-24)


def _tur_ornekleri():
    """Ana sayfadaki iki sipariş kartının örnek fotoğrafları (ikişer model)."""
    def bul(kodlar):
        return [m for m in (KatalogModeli.objects.filter(kod=k).exclude(resim="").first() for k in kodlar) if m]
    return {"suni": bul(("BNA-009", "IPS-457")), "deri": bul(("TOS-035", "HMK-165"))}


def _asama_cizgisi(d, deri=False, post=False):
    """Bayiye sade aşama çizgisi: [(ad, 'dolu' | 'simdi' | '')]. Üretimdeyken en gerideki halının istasyonu esas.
    Deri hattında: Onay → Kesim · dikim → Kaplama · çakım → Kenar → Sevk."""
    kod = d["kod"]
    adimlar = POST_ADIMLARI if post else DERI_ADIMLARI if deri else ADIMLAR
    if kod in ("onay", "odeme"):
        simdi = 0
    elif kod == "acik":
        simdi = 1
    elif kod == "uretimde":
        def sira(ad):
            ad = ad.lower()
            if deri:
                return 3 if "kenar" in ad else 2 if "kaplama" in ad else 1
            return 2 if "zig" in ad else 3 if any(k in ad for k in ("biye", "lanfel", "kenar")) else 1
        simdi = min((sira(a) for a in d["istasyonlar"]), default=1)
    elif kod == "tamamlandi":
        simdi = len(adimlar) - 1
    elif kod == "sevk":
        simdi = len(adimlar)
    else:
        return []
    return [(ad, "dolu" if i < simdi else "simdi" if i == simdi else "") for i, ad in enumerate(adimlar)]


# --- Bayi: katalogdan basit sipariş -------------------------------------------------


BAYI_FOTO = 3
FOTO_RENK_YAZISI = "Fotoğraftaki renklerle"


class BayiSiparisForm(forms.Form):
    model = forms.CharField(widget=forms.HiddenInput)
    renk = forms.CharField(required=False, widget=forms.HiddenInput)
    bolgeler = forms.CharField(required=False, widget=forms.HiddenInput)  # fotoğraflı model: bölge → renk (JSON)
    foto_renk = forms.BooleanField(required=False, widget=forms.HiddenInput)  # "📷 Fotoğraftaki renklerle" (2026-11-26)
    renk_notu = forms.CharField(label="Renk", required=False, max_length=100,
                                widget=forms.TextInput(attrs={"placeholder": "Ör. krem zemin, altın biye"}))
    notlar = forms.CharField(label="Notunuz (isteğe bağlı)", required=False, max_length=1000,
                             widget=forms.Textarea(attrs={"rows": 2}))
    fotograflar = CokluResimAlani(label="📷 Fotoğraf ekle (isteğe bağlı, en çok 3)", required=False)

    def clean(self):
        veri = super().clean()
        model = (KatalogModeli.objects.filter(kod=veri.get("model", ""), aktif=True, bayiye_acik=True)
                 .select_related("seri__hali_turu").first())
        if model is None:
            raise ValidationError("Katalogdan bir model seçin.")
        veri["model"] = model
        if len(veri.get("fotograflar") or []) > BAYI_FOTO:
            self.add_error("fotograflar", f"En çok {BAYI_FOTO} fotoğraf ekleyebilirsiniz.")
        else:
            try:  # bozuk dosya sipariş açılmadan yakalansın
                veri["foto_icerik"] = [fotograf.kucult(d) for d in veri.get("fotograflar") or []]
            except fotograf.FotografHatasi as hata:
                self.add_error("fotograflar", str(hata))
        renk = None
        veri["foto_secim"] = None
        # fotoğraf boyama ekranı kapalı: bölge renkleri yalnız gönderilmişse (eski bağlantılar) kullanılır,
        # yoksa kartela rengi seçilir
        if model.kod in foto_model.MODELLER and (veri.get("bolgeler") or "").strip() not in ("", "{}"):
            try:
                gelen = json.loads(veri.get("bolgeler") or "{}")
            except ValueError:
                gelen = {}
            veri["foto_secim"] = foto_model.secim_temizle(model.kod, gelen if isinstance(gelen, dict) else {})
            veri["renk_notu"] = foto_model.metin(model.kod, veri["foto_secim"])[:100]
        elif veri.get("foto_renk") and not (veri.get("renk") or "").strip():
            # olduğu gibi: fotoğraftaki renkler; bayi isterse değişikliği not olarak yazar
            veri["renk_notu"] = ((veri.get("renk_notu") or "").strip() or FOTO_RENK_YAZISI)[:100]
        elif model.seri.kartela:
            renk = Renk.objects.filter(kod=veri.get("renk", ""), grup=model.seri.kartela, aktif=True).first()
            if renk is None:
                raise ValidationError("Kartelanın renklerinden birini seçin.")
        elif not (veri.get("renk_notu") or "").strip():
            self.add_error("renk_notu", "Rengi yazın.")
        veri["renk"] = renk
        return veri


# Bayi Sipariş ver'de iki bölüm: suni deri (Rono, Bienca, peluş – fotoğraf üzerinde renk seçerek tasarlar) ve deri/kürk.
SUNI_SERILER = {"rono", "bienca", "ipek peluş", "peluche", "etali"}
HER_IKISI = {"müşteri modelleri"}


def _kucuk(ad):
    return ad.replace("İ", "i").replace("I", "ı").lower()


def seri_turu(seri):
    ad = _kucuk(seri.ad)
    if ad in HER_IKISI:
        return "ikisi"
    return "suni" if ad in SUNI_SERILER else "deri"


@login_required
def bayi_siparis(request):
    bayi = _bayi(request)
    tur = request.POST.get("tur") or request.GET.get("tur")
    secilen = request.POST.get("model") or request.GET.get("model")
    ara = (request.GET.get("ara") or "").strip()[:60]
    if tur not in ("suni", "deri") and secilen:
        m = KatalogModeli.objects.filter(kod=secilen).select_related("seri").first()
        tur = seri_turu(m.seri) if m else None
        tur = "suni" if tur == "ikisi" else tur
    if tur not in ("suni", "deri") and ara and request.method == "GET":
        tur = "hepsi"  # ana sayfadaki arama: bütün seriler
    if tur not in ("suni", "deri", "hepsi"):
        ornek = {t: KatalogModeli.objects.filter(kod=k).first() for t, k in (("suni", "RNO-010"), ("deri", "TOS-034"))}
        if ornek["deri"] is None:
            ornek["deri"] = KatalogModeli.objects.filter(seri__ad="Toskana").exclude(resim="").first()
        return render(request, "uretim/bayi_siparis_tur.html", {"ornek": ornek, "vizon": True})
    from . import parcali
    tasarlanir = set(parcali.SECILI_MODELLER) & set(parcali.BAYI_VITRINI)
    if not secilen:  # katalog: seriler alt alta, Showroom kartları (2026-12-03, kullanıcı)
        return _katalog(request, bayi, tur, ara, tasarlanir)
    secili_model = KatalogModeli.objects.filter(kod=secilen, aktif=True, bayiye_acik=True).select_related("seri").first()
    if secili_model is None or not secili_model.resim:
        messages.info(request, "Bu model şu an sipariş verilemiyor; katalogdan başka bir model seçin.")
        return redirect(f"{reverse('bayi_siparis')}?tur={tur if tur in ('suni', 'deri') else 'suni'}")
    ilk = {"model": secili_model.kod}
    if request.GET.get("renk"):  # Seçimim → Siparişe çevir: renk ve not dolu gelir
        ilk["renk"] = request.GET["renk"][:10]
    elif request.GET.get("model") and request.GET.get("en"):
        ilk["foto_renk"] = True
    if request.GET.get("not"):
        ilk["notlar"] = f"Showroom notu: {request.GET['not'][:120]}"
    from .istek_views import bayinin_istegi, cevrildi, istek_notu
    istek = bayinin_istegi(request, bayi)
    if istek:  # 📨 Müşteri isteği → Siparişe çevir
        ilk["notlar"] = istek_notu(istek)[:1000]
        ilk["foto_renk"] = True
    form = BayiSiparisForm(request.POST or None, request.FILES or None, initial=ilk)
    olculer = olcu_formseti(request.POST or None)
    en_, boy_ = _olcu_sayisi(request.GET.get("en"), 40, 600), _olcu_sayisi(request.GET.get("boy"), 40, 1000)
    if request.method == "GET" and en_ and boy_:
        from .forms import OlcuFormSet
        olculer = OlcuFormSet(None, prefix="olcu", initial=[{"en_cm": en_, "boy_cm": boy_, "adet": 1}])
        olculer.gonderildi = True
    uyari = None
    if request.method == "POST" and form.is_valid() and olculer.is_valid():
        satirlar = olculer.satirlar()
        if secili_model is not None and _yuvarlak(secili_model.kod):  # yuvarlak halı: çap = en = boy
            satirlar = [(k, e, e, a) for k, e, b, a in satirlar]
        if not satirlar:
            form.add_error(None, "En az bir ölçü (en × boy) yazın.")
        else:
            v = form.cleaned_data
            model, renk = v["model"], v["renk"]
            icerikler = v.get("foto_icerik") or tekrar.onceki_fotolar(request, bayi)

            def kaydet():
                siparis = Siparis.objects.create(
                    musteri=bayi, durum="onay", katalog_modeli=model, hali_turu=model.seri.hali_turu,
                    renk=renk, renk_notu="" if renk else v["renk_notu"].strip(),
                    urun=(model.kod if v["foto_secim"] else f"{model.kod} · {renk or v['renk_notu'].strip()}")[:200],
                    teslim_tarihi=timezone.localdate() + timedelta(days=21),  # geçici: teslim tarihini ofis onayda yazar
                    notlar=v["notlar"]
                    + (f"\nRenkler: {foto_model.metin(model.kod, v['foto_secim'])}" if v["foto_secim"] else "")
                    + bayi_adina_notu(request),
                )
                servisler.kalemleri_kaydet(siparis, satirlar)
                tekrar.siparis_denetle(request, siparis, icerikler)
                # resim yalnız 'Fotoğraftaki renklerle': kartela rengi seçildiyse çizim başka renkte olurdu
                _olcu_resmi_ekle(siparis, model.kod, satirlar, resim=bool(v.get("foto_renk")) and not renk and not v["foto_secim"])
                if v["foto_secim"]:  # bayinin gördüğü boyanmış fotoğraf siparişin resmi olur (ofis + istasyon görür)
                    fotograf.kaydet(siparis, foto_model.jpeg(model.kod, v["foto_secim"]))
                for icerik in icerikler:  # bayinin eklediği fotoğraflar
                    fotograf.kaydet(siparis, icerik)
                cevrildi(istek, siparis)
                return siparis

            try:
                with transaction.atomic():
                    siparis = kaydet()
            except tekrar.Tekrar as e:
                uyari = tekrar.uyari(e, bayi)
            else:
                bildirim.yeni_bayi_siparisi(siparis)
                messages.success(request, f"Siparişiniz gönderildi ({siparis.siparis_no}). Onaylanınca üretime alınacak.")
                return redirect("bayi_ana")
    kartelalar = {g: list(Renk.objects.filter(grup=g, aktif=True)) for g, _ in Renk.GRUPLAR}
    return render(request, "uretim/bayi_siparis.html", {
        "form": form, "olculer": olculer, "tekrar": uyari, "foto_taslak": fotograf.taslak(request), "kartelalar": kartelalar, "tur": tur, "vizon": True,
        "m": secili_model, "seri": secili_model.seri,
        # fotoğraf boyama kapalı (kullanıcı 2026-11-06); seçili modeller parçalı stüdyoda
        "foto_modeller": {}, "duzenlenir": set(),
        "olculu": {secili_model.kod} if olcuye_gore_mu(secili_model.kod) else set(),
        "uc3yok": set() if uc3_var(secili_model.kod) else {secili_model.kod},
        "tasarlanir": tasarlanir & {secili_model.kod}, "favoriler": _favoriler(bayi),
        "yuvarlak": _yuvarlak(secili_model.kod)})


# --- Bayi: 📷 Kolay Sipariş (2026-12-03 'kendi fotoğrafımla'; 2026-12-24, kullanıcı: yalnız ana ekranda) --------------
# Model seçmeden, tasarlamadan: fotoğraf ya da yazı + ölçü + adet + kenar. Halı türünü / rotayı ofis onaylarken seçer.
# Dana post da buradan istenir (kalite, renk, adet); onayda ofisin stoğundan düşer, bayi stoğu görmez.

KOLAY_SIPARIS_URUN = "Kolay sipariş"


class BayiFotoSiparisForm(forms.Form):
    TURLER = [("suni", "Suni deri"), ("deri", "Deri / kürk"), ("bilmiyorum", "Bilmiyorum"), ("post", "🐄 Dana post")]
    KENARLAR = [("", "Siz karar verin"), ("biye", "Biye"), ("lanfel", "Lanfel"), ("kenar_dikisi", "Kenar dikişi")]
    SEKILLER = [("dikdortgen", "Dikdörtgen"), ("oval", "Oval"), ("yuvarlak", "Yuvarlak")]
    fotograflar = CokluResimAlani(label="📷 Fotoğraf (en çok 3)", required=False)
    hali = forms.ChoiceField(label="Ne istiyorsunuz?", choices=TURLER, widget=forms.RadioSelect, initial="bilmiyorum")
    sekil = forms.ChoiceField(label="Şekil", choices=SEKILLER, widget=forms.RadioSelect, initial="dikdortgen")
    kenar = forms.ChoiceField(label="Kenar", choices=KENARLAR, widget=forms.RadioSelect, required=False, initial="")
    kalite = forms.ChoiceField(label="Kalite", choices=[("", "Fark etmez")] + Siparis.KALITELER, widget=forms.RadioSelect,
                               required=False, initial="")
    post_renk = forms.CharField(label="Renk", max_length=60, required=False,
                                widget=forms.TextInput(attrs={"placeholder": "Ör. siyah beyaz (boşsa fark etmez)"}))
    post_adet = forms.IntegerField(label="Kaç adet?", min_value=1, max_value=9999, required=False,
                                   widget=forms.NumberInput(attrs={"inputmode": "numeric"}))
    aciklama = forms.CharField(label="Renk ve açıklama", max_length=600, required=False,
                               widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Ör. zemin krem, bordür altın; fotoğraftaki gibi"}))

    def __init__(self, *args, hazir_foto=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.hazir_foto = hazir_foto  # müşteri isteğinden gelen fotoğraflar
        self.post_urunu = UrunFiyati.dana_post()
        if self.post_urunu is None:
            self.fields["hali"].choices = [t for t in self.TURLER if t[0] != "post"]

    def clean(self):
        veri = super().clean()
        dosyalar = veri.get("fotograflar") or []
        veri["foto_icerik"] = []
        if veri.get("hali") == "post":
            if not veri.get("post_adet") and "post_adet" not in self.errors:
                self.add_error("post_adet", "Kaç adet post istediğinizi yazın.")
        elif not (dosyalar or self.hazir_foto or (veri.get("aciklama") or "").strip()):
            self.add_error("aciklama", "Fotoğraf ekleyin ya da nasıl bir halı istediğinizi buraya yazın.")
        if not dosyalar:
            pass
        elif len(dosyalar) > BAYI_FOTO:
            self.add_error("fotograflar", f"En çok {BAYI_FOTO} fotoğraf ekleyebilirsiniz.")
        else:
            try:
                veri["foto_icerik"] = [fotograf.kucult(d) for d in dosyalar]
            except fotograf.FotografHatasi as hata:
                self.add_error("fotograflar", str(hata))
        return veri


def _kolay_post(request, bayi, urun, v):
    """Kolay Sipariş'ten dana post: fiyat ve teslim tarihi ofisin onayında yazılır."""
    siparis = Siparis(musteri=bayi, durum="onay", post_urunu=urun, kalite=v["kalite"], renk_notu=v["post_renk"].strip(),
                      adet=v["post_adet"], teslim_tarihi=timezone.localdate() + timedelta(days=3),
                      notlar="\n".join(p for p in ("📷 Kolay Sipariş", v["aciklama"].strip()) if p)
                      + bayi_adina_notu(request))
    siparis.urun = siparis.post_adi[:200]
    siparis.save()
    return siparis


@login_required
def bayi_foto_siparis(request):
    from django.core.files.base import ContentFile

    from .forms import OlcuFormSet
    from .istek_views import bayinin_istegi, cevrildi, istek_notu
    bayi = _bayi(request)
    istek = bayinin_istegi(request, bayi)  # 📨 müşteri isteğinden: fotoğrafları siparişe eklenir
    istek_fotolari = list(istek.fotograflar.all()) if istek else []
    ilk = {"aciklama": istek_notu(istek)[:600]} if istek else {}
    form = BayiFotoSiparisForm(request.POST or None, request.FILES or None, initial=ilk,
                              hazir_foto=bool(istek_fotolari or tekrar.onceki_fotolar(request, bayi)))
    olculer = olcu_formseti(request.POST or None)
    if request.method == "GET" and istek and istek.en and istek.boy:
        olculer = OlcuFormSet(None, prefix="olcu", initial=[{"en_cm": istek.en, "boy_cm": istek.boy, "adet": 1}])
        olculer.gonderildi = True
    uyari = None
    post = request.method == "POST" and request.POST.get("hali") == "post"
    if request.method == "POST" and form.is_valid() and (post or olculer.is_valid()):
        satirlar = [] if post else olculer.satirlar()
        if not satirlar and not post:
            form.add_error(None, "En az bir ölçü (en × boy) yazın.")
        else:
            v = form.cleaned_data
            hali, sekil = dict(form.TURLER)[v["hali"]], dict(form.SEKILLER)[v["sekil"]]
            aciklama = v["aciklama"].strip()
            icerikler = v["foto_icerik"] or tekrar.onceki_fotolar(request, bayi)

            def kaydet():
                siparis = _kolay_post(request, bayi, form.post_urunu, v) if post else Siparis.objects.create(
                    musteri=bayi, durum="onay", kenar=v["kenar"],
                    urun=f"{KOLAY_SIPARIS_URUN} · {sekil.lower()}" + ("" if v["hali"] == "bilmiyorum" else f" · {hali.lower()}"),
                    renk_notu=aciklama[:100],
                    teslim_tarihi=timezone.localdate() + timedelta(days=21),  # geçici: teslim tarihini ofis onayda yazar
                    notlar=(f"📷 Kolay Sipariş (model seçilmedi, fotoğrafa / açıklamaya bakın).\nHalı türü: {hali} · Şekil: {sekil}"
                            + (f"\nRenk ve açıklama: {aciklama}" if aciklama else "")
                            + bayi_adina_notu(request)),
                )
                if satirlar:
                    servisler.kalemleri_kaydet(siparis, satirlar)
                tekrar.siparis_denetle(request, siparis, icerikler)
                eklenen = 0
                for icerik in icerikler:
                    fotograf.kaydet(siparis, icerik)
                    eklenen += 1
                for f in istek_fotolari[:max(0, BAYI_FOTO + 1 - eklenen)]:
                    with f.resim.open("rb") as d:
                        fotograf.kaydet(siparis, d.read())
                cevrildi(istek, siparis)
                return siparis

            try:
                with transaction.atomic():
                    siparis = kaydet()
            except tekrar.Tekrar as e:
                uyari = tekrar.uyari(e, bayi)
            else:
                bildirim.yeni_bayi_siparisi(siparis)
                messages.success(request, f"Siparişiniz gönderildi ({siparis.siparis_no}). Bakıp onaylayacağız, haber vereceğiz.")
                return redirect("bayi_ana")
    return render(request, "uretim/bayi_foto_siparis.html", {"form": form, "olculer": olculer, "vizon": True,
                                                            "istek": istek, "tekrar": uyari,
                                                            "foto_taslak": fotograf.taslak(request),
                                                            "istek_fotolari": istek_fotolari})


def _katalog(request, bayi, tur, ara, tasarlanir):
    """Sipariş ver → katalog: tasarlanabilir modeller başta, sonra seri seri (her model bir kez)."""
    from . import parcali
    seriler = []
    for seri in sorted(KatalogSerisi.objects.all(), key=lambda x: (seri_turu(x) == "deri", _kucuk(x.ad) not in ("rono", "bienca"),
                                                                      x.sira, x.ad)):
        if tur != "hepsi" and seri_turu(seri) not in (tur, "ikisi"):
            continue
        modeller = [m for m in seri.modeller.filter(aktif=True, bayiye_acik=True).order_by("kod")
                    if m.resim and m.kod not in tasarlanir]
        if modeller:
            seriler.append({"seri": seri, "modeller": modeller})
    tasarla = []
    if tur in ("suni", "hepsi"):
        bulunan = {m.kod: m for m in KatalogModeli.objects.filter(kod__in=tasarlanir, aktif=True, bayiye_acik=True)
                   .select_related("seri") if m.resim}
        tasarla = [bulunan[k] for k in parcali.BAYI_VITRINI if k in bulunan]
    return render(request, "uretim/bayi_katalog.html", {"tur": tur, "ara": ara, "seriler": seriler, "tasarlanabilir": tasarla,
                                                       "favoriler": _favoriler(bayi), "vizon": True})


def _favoriler(bayi):
    from .showroom_views import favori_kodlari
    return favori_kodlari(bayi)


GENISLIKLER = {"k": 260, "o": 520, "b": None}

# --- Ölçüye göre model resmi (2026-11-26) --------------------------------------------------
# Bayi "olduğu gibi" siparişte ölçüyü yazınca model o ölçüde gösterilir: bordürler gerçek genişliğinde kalır,
# orta uzar / kısalır (katalog fotoğrafı parça parça esnetilir, `foto_temel.bilesik`).
OVAL_EN_AZ = 120  # bundan dar ovalde fotoğraf bozuluyor: katalog fotoğrafı gösterilir


def _yuvarlak(kod):
    from . import ucboyut

    return ucboyut.yuvarlak_mi(kod)


def uc3_var(kod):
    """3B / Salonda gör / Odamda gör bu modelde açılabilir mi (ölçüye göre çizilir ya da fotoğrafın kutusu ölçülmüş;
    asimetrik serbest biçimli ETL-002 gibi modellerde yok, 2026-12-15)."""
    from . import ucboyut

    return olcuye_gore_mu(kod) or ucboyut.foto_mu(kod)


def olcuye_gore_mu(kod):
    return foto_temel.uygun_mu(kod)


def olcu_degerleri(kod, en, boy):
    """Modelin bu ölçüdeki değerleri ve bayiye gösterilecek uyarılar; çizilemiyorsa (None, [])."""
    from . import parcali
    from .tasarim_views import _desen_kodlari

    if not olcuye_gore_mu(kod):
        return None, []
    hd = parcali.hazir_degerler(kod)
    if hd.get("sekil") == "oval" and min(en, boy) < OVAL_EN_AZ:
        return None, []
    v = parcali.temizle({**hd, "en": en, "boy": boy}, _desen_kodlari())
    uyarilar = [_bayi_uyarisi(u["metin"]) for u in parcali.halkali_uyari_listesi(v) if u.get("engel")]
    return v, uyarilar


def _bayi_uyarisi(metin):
    """Stüdyonun 'şunu değiştirin' uyarısı olduğu gibi siparişte bayiye sade söylenir (değiştiremez, atölye uyarlar)."""
    if "madalyon" in metin.lower():
        return "Bu ölçüde ortadaki madalyon sığmıyor."
    return metin


def olcu_jpeg(kod, en, boy, boyut):
    """Ölçüye göre resim (JPEG) ya da None; aynı istek ikinci kez çizilmez (medya/onizleme)."""
    import io

    from .tasarim_views import _hazir_onizleme

    v, _ = olcu_degerleri(kod, en, boy)
    if v is None:
        return None

    def ciz():
        # ortak çizim deposundan (3B / Salonda gör / Odamda gör aynı çizimi yeniden çizmeden kullanır, 2026-12-18)
        from . import parcali_gorsel
        from . import filigran
        resim = parcali_gorsel.hali_cizimi(v, boyut, foto_sart=True)
        if resim is None:
            return b""
        tampon = io.BytesIO()
        filigran.ekle(resim.convert("RGB")).save(tampon, "JPEG", quality=85)  # ortada yarı saydam logo (2026-12-21)
        return tampon.getvalue()
    from . import filigran
    return _hazir_onizleme({"olcu_modeli": kod, "_f": filigran.SURUM, **v}, boyut, ciz) or None


def _olcu_sayisi(deger, en_az, en_cok):
    try:
        return min(max(int(float(str(deger).replace(",", "."))), en_az), en_cok)
    except (TypeError, ValueError):
        return None


def _olcu_resmi_ekle(siparis, kod, satirlar, resim=True):
    """Bayinin gördüğü ölçüye göre resim siparişin resmi olur (ilk ölçü); sığmayan parça uyarısı nota yazılır."""
    if not olcuye_gore_mu(kod):
        return
    notlar = []
    for _, en, boy, _ in satirlar:
        _, uyarilar = olcu_degerleri(kod, int(en), int(boy))
        notlar += [f"⚠ {en:g}×{boy:g} cm: {u}" for u in uyarilar[:1]]
    _, en, boy, _ = satirlar[0]
    icerik = olcu_jpeg(kod, int(en), int(boy), 1200) if resim else None
    if icerik:
        fotograf.kaydet(siparis, icerik)
    if notlar:
        siparis.notlar = (siparis.notlar + "\n" + "\n".join(notlar) + "\n(Bayiye gösterildi; atölye ölçüye uyarlayacak.)").strip()
        siparis.save(update_fields=["notlar"])


@login_required
def model_olcu_3b(request, kod, tur):
    """Olduğu gibi siparişte 🧊 3B görünüm için yüzey / kabartma. Ölçüye göre çizilen modelde çizimden (ölçü yoksa
    modelin katalog ölçüsü), öteki modellerde (deri / kürk) katalog fotoğrafından, yazılan ölçünün oranında."""
    from . import parcali, ucboyut

    kod = kod.upper()
    model = get_object_or_404(KatalogModeli.objects.select_related("seri"), kod=kod, aktif=True)
    en, boy = _olcu_sayisi(request.GET.get("en"), 40, 600), _olcu_sayisi(request.GET.get("boy"), 40, 1000)
    if not (en and boy):
        en = boy = None
    if olcuye_gore_mu(kod):
        hd = parcali.hazir_degerler(kod)
        v = olcu_degerleri(kod, en or int(float(hd["en"])), boy or int(float(hd["boy"])))[0]
        if v is not None:
            return ucboyut.yanit(v, tur, ucboyut.boy_sec(request.GET.get("b")))
    kalin = ucboyut.KURK_KALINLIK_CM if seri_turu(model.seri) == "deri" else ucboyut.KALINLIK_CM
    return ucboyut.foto_yanit(kod, en, boy, tur, kalin)

@login_required
def model_olcu_resmi(request, kod):
    """?en=200&boy=300&b=700 → modelin o ölçüdeki resmi; çizilemiyorsa katalog fotoğrafı (X-Olcu: yok).
    X-Uyari: bu ölçüde sığmayan parça (ör. madalyon) — URL kodlu."""
    from urllib.parse import quote

    model = KatalogModeli.objects.filter(kod=kod, aktif=True).first()
    if model is None or not (model.bayiye_acik or request.user.is_staff):
        raise Http404
    en, boy = _olcu_sayisi(request.GET.get("en"), 40, 600), _olcu_sayisi(request.GET.get("boy"), 40, 1000)
    boyut = 1200 if request.GET.get("b") == "1200" else 700
    icerik = olcu_jpeg(kod, en, boy, boyut) if en and boy else None
    saydam_mi = request.GET.get("sz") == "1"  # Showroom: zemini saydam
    if icerik is None:
        if not model.resim:
            raise Http404
        if saydam_mi:
            from . import saydam
            from .tasarim_views import _hazir_onizleme
            yanit = HttpResponse(_hazir_onizleme({"kesik": kod, "resim": model.resim.name,
                                                  "_f": f"{saydam.filigran.SURUM}{saydam.sekil_surumu(kod)}"},
                                                 boyut, lambda: saydam.katalog_kesik(model, boyut)), content_type="image/webp")
        else:
            from . import filigran
            from .tasarim_views import _hazir_onizleme
            yanit = HttpResponse(_hazir_onizleme({"model_foto": kod, "resim": model.resim.name, "_f": filigran.SURUM}, 0,
                                                 lambda: filigran.jpeg(model.resim.open("rb").read())),
                                 content_type="image/jpeg")
        yanit["X-Olcu"] = "yok"
    else:
        if saydam_mi:
            from . import saydam
            from .tasarim_views import _hazir_onizleme
            yanit = HttpResponse(_hazir_onizleme({"olcu_saydam": kod, "en": en, "boy": boy, "_f": saydam.filigran.SURUM}, boyut,
                                                 lambda: saydam.jpeg_saydam(icerik)), content_type="image/webp")
        else:
            yanit = HttpResponse(icerik, content_type="image/jpeg")
        _, uyarilar = olcu_degerleri(kod, en, boy)
        if uyarilar:
            yanit["X-Uyari"] = quote(uyarilar[0])
    yanit["Cache-Control"] = "private, max-age=86400"
    return yanit


@login_required
def foto_model_resmi(request, kod):
    """Fotoğraflı modelin seçilen renklerle boyanmış resmi: ?zemin=RN03&bant=BN02&w=o"""
    if kod not in foto_model.MODELLER:
        raise Http404
    secim = foto_model.secim_temizle(kod, request.GET)
    yanit = HttpResponse(foto_model.jpeg(kod, secim, GENISLIKLER.get(request.GET.get("w"), 520)), content_type="image/jpeg")
    yanit["Cache-Control"] = "private, max-age=86400"
    return yanit


# --- Davet bağlantısı -------------------------------------------------------------------


def davet_ac(request, anahtar):
    davet = BayiDavet.objects.filter(anahtar=anahtar).select_related("kullanici").first()
    if davet is None or not davet.gecerli or not davet.kullanici.is_active:
        return render(request, "uretim/davet.html", {"gecersiz": True}, status=410)
    form = SetPasswordForm(davet.kullanici, request.POST or None)
    form.fields["new_password1"].label = "Şifreniz"
    form.fields["new_password2"].label = "Şifreniz (tekrar)"
    if request.method == "POST" and form.is_valid():
        kullanici = form.save()
        davet.kullanildi = timezone.now()
        davet.save(update_fields=["kullanildi"])
        login(request, kullanici, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(request, "Hoş geldiniz! Şifreniz kaydedildi; bu telefon sizi hatırlayacak.")
        return redirect("bayi_ana")
    return render(request, "uretim/davet.html", {"form": form, "davet": davet})


def _kullanici_adi(ad):
    taban = unicodedata.normalize("NFKD", ad.lower().replace("ı", "i")).encode("ascii", "ignore").decode()
    taban = re.sub(r"[^a-z0-9]+", "-", taban).strip("-")[:30] or "bayi"
    aday, i = taban, 1
    while get_user_model().objects.filter(username=aday).exists():
        i += 1
        aday = f"{taban}-{i}"
    return aday


def _yeni_kod():
    """Geçerli davetler arasında tekrarlanmayan 6 haneli kod."""
    simdi = timezone.now()
    for _ in range(50):
        kod = f"{secrets.randbelow(10 ** 6):06d}"
        if not BayiDavet.objects.filter(kod=kod, kullanildi__isnull=True, son_gecerlilik__gt=simdi).exists():
            return kod
    raise RuntimeError("Davet kodu üretilemedi")


def davet_olustur(kullanici, olusturan):
    BayiDavet.objects.filter(kullanici=kullanici, kullanildi__isnull=True).delete()  # eski kod / bağlantı geçersiz olur
    return BayiDavet.objects.create(kullanici=kullanici, anahtar=secrets.token_urlsafe(24), kod=_yeni_kod(),
                                    olusturan=olusturan, son_gecerlilik=timezone.now() + timedelta(days=DAVET_GUN))


# --- Davet kodu (2026-12-11): mağaza bağlantıları + 6 haneli kod; bayi kendi kullanıcı adını ve şifresini koyar ----

KOD_DENEME_SINIRI = 10  # bir adresten saatte en çok bu kadar yanlış kod


def _wa_telefon(telefon):
    t = re.sub(r"\D", "", telefon or "")
    if t.startswith("0"):
        t = "9" + t
    elif len(t) == 10:
        t = "90" + t
    return t


def _whatsapp(telefon, mesaj):
    from urllib.parse import quote
    t = _wa_telefon(telefon)
    return f"https://wa.me/{t}?text={quote(mesaj)}" if t else f"https://wa.me/?text={quote(mesaj)}"


def _magaza_satirlari():
    from django.conf import settings
    return f"📱 iPhone: {settings.IOS_MAGAZA}\n🤖 Android: {settings.ANDROID_MAGAZA}\n"


def davet_mesaji(davet):
    return ("Merhaba, Bienna Fur sipariş uygulamanız hazır.\n" + _magaza_satirlari()
            + "Uygulamayı açın, giriş ekranında “Davet kodum var”a dokunun.\n"
            f"Davet kodunuz: {davet.kod_yazisi} ({DAVET_GUN} gün geçerli)")


def baglanti_mesaji(kullanici):
    return ("Merhaba, Bienna Fur sipariş uygulaması mağazalarda:\n" + _magaza_satirlari()
            + f"Kullanıcı adınız: {kullanici.username} (şifreniz aynı).\n"
            "Şifrenizi unutursanız giriş ekranında “Atölyeye yazın”a dokunun.")


def atolye_whatsapp(metin="Merhaba, Bienna Fur uygulamasında şifremi unuttum."):
    from urllib.parse import quote

    from django.conf import settings
    return f"https://wa.me/{settings.ATOLYE_WHATSAPP}?text={quote(metin)}"


def _istemci(request):
    return (request.META.get("HTTP_X_FORWARDED_FOR") or request.META.get("REMOTE_ADDR") or "").split(",")[0].strip()


def davet_kodu(request):
    """1. adım: bayi WhatsApp'tan gelen 6 haneli kodu yazar."""
    from django.core.cache import cache

    sayac = "davet-kodu:" + _istemci(request)
    hata = ""
    if request.method == "POST":
        kod = re.sub(r"\D", "", request.POST.get("kod", ""))
        if (cache.get(sayac) or 0) >= KOD_DENEME_SINIRI:
            hata = "Çok fazla deneme yapıldı. Bir saat sonra yeniden deneyin ya da atölyeye yazın."
        else:
            davet = (BayiDavet.objects.filter(kod=kod, kullanildi__isnull=True, son_gecerlilik__gt=timezone.now(),
                                              kullanici__is_active=True).first() if len(kod) == 6 else None)
            if davet is not None:
                request.session["davet_kodu_pk"] = davet.pk
                return redirect("davet_hesap")
            cache.set(sayac, (cache.get(sayac) or 0) + 1, 3600)
            hata = "Bu kod geçersiz ya da süresi dolmuş. Kodu kontrol edin; olmazsa atölyeden yeni kod isteyin."
    return render(request, "uretim/davet_kodu.html", {"hata": hata, "atolye": atolye_whatsapp(
        "Merhaba, Bienna Fur uygulaması için davet kodu istiyorum."), "kod": request.POST.get("kod", "")})


TR_HARF = str.maketrans({"ç": "c", "Ç": "c", "ğ": "g", "Ğ": "g", "ı": "i", "I": "i", "İ": "i", "ö": "o", "Ö": "o",
                         "ş": "s", "Ş": "s", "ü": "u", "Ü": "u"})


def kullanici_adi_duzelt(ad):
    """Bayinin yazdığı kullanıcı adı: Türkçe harfsiz, küçük harf (girişte de aynısı denenir)."""
    return (ad or "").strip().translate(TR_HARF).lower()


class DavetHesapForm(forms.Form):
    kullanici_adi = forms.CharField(label="Kullanıcı adınız", min_length=3, max_length=40,
                                    help_text="Giriş yaparken yazacağınız ad.",
                                    widget=forms.TextInput(attrs={"autocapitalize": "none", "autocorrect": "off",
                                                                  "spellcheck": "false", "autocomplete": "username"}))
    sifre1 = forms.CharField(label="Şifreniz", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    sifre2 = forms.CharField(label="Şifreniz (tekrar)", strip=False,
                             widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    def __init__(self, kullanici, *args, **kwargs):
        self.kullanici = kullanici
        super().__init__(*args, **kwargs)

    def clean_kullanici_adi(self):
        ad = kullanici_adi_duzelt(self.cleaned_data["kullanici_adi"])
        if not re.fullmatch(r"[a-z0-9._-]+", ad):
            raise ValidationError("Yalnız harf, rakam, nokta, tire ve alt çizgi kullanın (boşluk olmasın).")
        if get_user_model().objects.filter(username__iexact=ad).exclude(pk=self.kullanici.pk).exists():
            raise ValidationError("Bu kullanıcı adı alınmış; başka bir ad yazın.")
        return ad

    def clean(self):
        from django.contrib.auth import password_validation
        veri = super().clean()
        s1, s2 = veri.get("sifre1"), veri.get("sifre2")
        if s1 and s2 and s1 != s2:
            self.add_error("sifre2", "İki şifre aynı değil.")
        elif s1:
            try:
                password_validation.validate_password(s1, self.kullanici)
            except ValidationError as e:
                self.add_error("sifre1", e)
        return veri


def davet_hesap(request):
    """2. adım: kullanıcı adı (dolu gelir, değiştirilebilir) + şifre → hesap hazır, içeri girer."""
    davet = BayiDavet.objects.filter(pk=request.session.get("davet_kodu_pk"), kullanildi__isnull=True,
                                     son_gecerlilik__gt=timezone.now()).select_related("kullanici").first()
    if davet is None or not davet.kullanici.is_active:
        request.session.pop("davet_kodu_pk", None)
        return redirect("davet_kodu")
    kullanici = davet.kullanici
    form = DavetHesapForm(kullanici, request.POST or None, initial={"kullanici_adi": kullanici.username})
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            kullanici.username = form.cleaned_data["kullanici_adi"]
            kullanici.set_password(form.cleaned_data["sifre1"])
            kullanici.save()
            davet.kullanildi = timezone.now()
            davet.save(update_fields=["kullanildi"])
        request.session.pop("davet_kodu_pk", None)
        login(request, kullanici, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(request, f"Hoş geldiniz! Kullanıcı adınız: {kullanici.username}. Bu telefon sizi hatırlayacak.")
        return redirect("bayi_ana")
    return render(request, "uretim/davet_hesap.html", {
        "form": form, "musteri": getattr(getattr(kullanici, "hesap_ayari", None), "musteri", None),
        "yenileme": kullanici.has_usable_password()})


# --- Ofis: Bayiler ------------------------------------------------------------------------


class YeniBayiForm(forms.Form):
    musteri = forms.ModelChoiceField(queryset=Musteri.objects.filter(bayi_hesaplari__isnull=True), required=False,
                                     label="Var olan müşteri", empty_label="— Listeden seçin —")
    ad = forms.CharField(label="veya yeni bayi adı", required=False, max_length=120)
    telefon = forms.CharField(label="Telefon (WhatsApp)", required=False, max_length=30,
                              widget=forms.TextInput(attrs={"inputmode": "tel", "placeholder": "05xx xxx xx xx"}))
    adres = forms.CharField(label="Adres (isteğe bağlı, sipariş formunda görünür)", required=False, max_length=300,
                            widget=forms.Textarea(attrs={"rows": 2}))

    def clean(self):
        veri = super().clean()
        ad = (veri.get("ad") or "").strip()
        if not veri.get("musteri") and not ad:
            raise ValidationError("Müşteri seçin ya da yeni bayi adı yazın.")
        if ad and not veri.get("musteri"):
            var = ayni_ad(Musteri.objects.all(), ad)
            if var is not None and var.bayi_hesaplari.exists():
                raise ValidationError(f"“{var}” için zaten bayi hesabı var.")
            veri["musteri"] = var
        return veri


def _bayi_hesabi(musteri):
    ayar = HesapAyari.objects.filter(musteri=musteri).select_related("kullanici").first()
    return ayar.kullanici if ayar else None


@sadece_ofis
def bayi_listesi(request):
    form = YeniBayiForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        v = form.cleaned_data
        with transaction.atomic():
            musteri = v["musteri"] or Musteri.objects.create(ad=v["ad"].strip())
            if v.get("telefon"):
                musteri.telefon = v["telefon"].strip()
            if (v.get("adres") or "").strip():
                musteri.adres = " ".join(v["adres"].split())
            musteri.save()
            kullanici = get_user_model().objects.create_user(_kullanici_adi(musteri.ad))
            kullanici.set_unusable_password()
            kullanici.save()
            HesapAyari.objects.create(kullanici=kullanici, musteri=musteri)
            davet = davet_olustur(kullanici, request.user)
        messages.success(request, f"{musteri} için bayi hesabı açıldı. Davet mesajını WhatsApp'tan gönderin.")
        return redirect(f"{reverse('bayi_listesi')}?davet={davet.pk}")
    musteriler = (Musteri.objects.filter(bayi_hesaplari__isnull=False).distinct()
                  .annotate(bekleyen=Count("siparis", filter=Q(siparis__durum="onay", siparis__toplu=None), distinct=True)
                            + Count("toplu_siparisler", filter=Q(toplu_siparisler__durum="onay"), distinct=True),
                            aktif=Count("siparis", filter=Q(siparis__durum__in=["acik", "uretimde"], siparis__toplu=None),
                                        distinct=True)
                            + Count("toplu_siparisler", filter=Q(toplu_siparisler__durum="acik"), distinct=True)))
    satirlar = []
    for m in musteriler:
        k = _bayi_hesabi(m)
        satirlar.append({"m": m, "k": k, "davet": BayiDavet.objects.filter(kullanici=k).order_by("-olusturma").first()})
    baglam = {"form": form, "satirlar": satirlar}
    davet = None
    if request.GET.get("davet", "").isdigit():
        davet = BayiDavet.objects.filter(pk=request.GET["davet"]).select_related("kullanici").first()
    if davet is not None and davet.gecerli and davet.kod:
        musteri = davet.kullanici.hesap_ayari.musteri
        mesaj = davet_mesaji(davet)
        baglam["davet"] = {"baslik": f"📲 {musteri} – davet mesajı", "musteri": musteri, "kod": davet.kod_yazisi,
                           "aciklama": f"Kod {DAVET_GUN} gün geçerli ve tek kullanımlık. Bayi uygulamayı indirip "
                                       "“Davet kodum var” ile kendi kullanıcı adını ve şifresini koyar.",
                           "mesaj": mesaj, "whatsapp": _whatsapp(musteri.telefon, mesaj)}
    elif request.GET.get("baglanti", "").isdigit():
        m = Musteri.objects.filter(pk=request.GET["baglanti"], bayi_hesaplari__isnull=False).first()
        k = _bayi_hesabi(m) if m else None
        if k is not None:
            mesaj = baglanti_mesaji(k)
            baglam["davet"] = {"baslik": f"📲 {m} – uygulama bağlantıları", "musteri": m, "kod": "",
                               "aciklama": "Mağaza bağlantıları ve kullanıcı adı gider; şifre değişmez.",
                               "mesaj": mesaj, "whatsapp": _whatsapp(m.telefon, mesaj)}
    return render(request, "uretim/bayi_listesi.html", baglam)


@require_POST
@sadece_ofis
def bayi_davet(request, pk):
    musteri = get_object_or_404(Musteri, pk=pk)
    kullanici = _bayi_hesabi(musteri)
    if kullanici is None:
        raise Http404
    if not kullanici.is_active:
        messages.error(request, "Hesap kapalı; önce yönetici açmalı.")
        return redirect("bayi_listesi")
    if kullanici.username.startswith("silinen-"):  # hesabını silmiş bayi yeniden çalışıyor: firmadan yeni kullanıcı adı
        kullanici.username = _kullanici_adi(musteri.ad)
        kullanici.save(update_fields=["username"])
    davet = davet_olustur(kullanici, request.user)
    return redirect(f"{reverse('bayi_listesi')}?davet={davet.pk}")


@require_POST
@sadece_ofis
def bayi_studyo(request, pk):
    musteri = get_object_or_404(Musteri, pk=pk)
    musteri.studyo_acik = not musteri.studyo_acik
    musteri.save(update_fields=["studyo_acik"])
    messages.success(request, f"{musteri}: tasarım stüdyosu {'açıldı' if musteri.studyo_acik else 'kapatıldı'}.")
    return redirect("bayi_listesi")


@require_POST
@sadece_ofis
def bayi_bilgi(request, pk):
    """Bayinin telefonu ve adresi (adres isteğe bağlı; sipariş formunda görünür)."""
    musteri = get_object_or_404(Musteri, pk=pk, bayi_hesaplari__isnull=False)
    musteri.telefon = request.POST.get("telefon", "").strip()[:30]
    musteri.adres = " ".join(request.POST.get("adres", "").split())[:300]
    musteri.save(update_fields=["telefon", "adres"])
    messages.success(request, f"{musteri} bilgileri kaydedildi.")
    return redirect(reverse("bayi_listesi") + "#liste")


@require_POST
@sadece_ofis
def bayi_hesap(request, pk):
    if not request.user.is_superuser:
        raise PermissionDenied("Hesabı yalnız yönetici kapatıp açabilir.")
    kullanici = _bayi_hesabi(get_object_or_404(Musteri, pk=pk))
    if kullanici is None:
        raise Http404
    kullanici.is_active = not kullanici.is_active
    kullanici.save(update_fields=["is_active"])
    messages.success(request, f"{kullanici.username} hesabı {'açıldı' if kullanici.is_active else 'kapatıldı'}.")
    return redirect("bayi_listesi")


@require_POST
@sadece_ofis
def demo_hesap(request):
    """Google / Apple incelemesi için 'demo' bayi hesabı (yönetici; 2026-12-03). Şifreyi yönetici yazar, kimseye gitmez."""
    from django.core.management import call_command
    from django.core.management.base import CommandError
    if not request.user.is_superuser:
        raise PermissionDenied("Demo hesabı yalnız yönetici açıp kapatabilir.")
    if request.POST.get("kapat"):
        call_command("demo_bayi", kapat=True, stdout=open(os.devnull, "w"))
        messages.success(request, "Demo hesabı kapatıldı.")
        return redirect("bayi_listesi")
    sifre, tekrar = request.POST.get("sifre") or "", request.POST.get("tekrar") or ""
    if sifre != tekrar:
        messages.error(request, "İki şifre aynı değil.")
    else:
        try:
            call_command("demo_bayi", sifre=sifre, stdout=open(os.devnull, "w"))
            messages.success(request, "Demo hesabı hazır: kullanıcı adı 'demo'. Aynı şifreyi Google Play'deki 'Uygulama erişimi' bölümüne yazın.")
        except CommandError as e:
            messages.error(request, str(e).replace("--sifre", "Şifre"))
    return redirect("bayi_listesi")


# --- Ofis bildirimleri --------------------------------------------------------------------


@sadece_ofis
def bildirim_durum(request):
    """Ofis ekranı her dakika sorar: onay bekleyen bayi siparişi sayısı ve en yenisi."""
    if request.user.is_staff:
        from .odeme_views import termin_hatirlat

        termin_hatirlat()  # günde bir kez: teslimi yaklaşan siparişler için ofise hatırlatma
    bekleyen = Siparis.objects.filter(durum="onay", ofis_girdi=False).select_related("musteri", "toplu").order_by("-pk")
    son = bekleyen.first()
    sayi = (bekleyen.filter(toplu=None).count()  # toplu sipariş bir kez sayılır
            + TopluSiparis.objects.filter(durum="onay").count())
    metin = adres = ""
    if son and son.toplu_id:
        metin, adres = f"{son.musteri} – 📦 {son.toplu.no}", reverse("toplu_detay", args=[son.toplu_id])
    elif son:
        metin, adres = f"{son.musteri} – {son.urun}", reverse("siparis_detay", args=[son.pk])
    return JsonResponse({"sayi": sayi, "son": son.pk if son else 0, "metin": metin, "adres": adres})


@require_POST
@login_required
def bildirim_abone(request):  # 2026-12-03: tablet, personel ve bayi de açabilir (atölye mesajı, bayiye cevap)
    try:
        veri = json.loads(request.body or b"{}")
        endpoint, anahtar = veri["endpoint"], veri["keys"]
        p256dh, auth = anahtar["p256dh"], anahtar["auth"]
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"tamam": False}, status=400)
    if not str(endpoint).startswith("https://"):
        return JsonResponse({"tamam": False}, status=400)
    BildirimAboneligi.objects.update_or_create(endpoint=endpoint, defaults={
        "kullanici": request.user, "p256dh": p256dh, "auth": auth})
    return JsonResponse({"tamam": True})


# --- 👁 Bayi gözüyle (2026-12-02): yönetici + ofis bayinin ekranını onun gibi görür, onun adına sipariş verebilir ---


@require_POST
@sadece_ofis
def bayi_gozu_ac(request, pk):
    from .bayi_siniri import GOZ_ANAHTARI
    bayi = get_object_or_404(Musteri.objects.filter(bayi_hesaplari__isnull=False).distinct(), pk=pk)
    request.session[GOZ_ANAHTARI] = bayi.pk
    messages.info(request, f"👁 {bayi} bayisinin gözüyle bakıyorsunuz. Verdiğiniz siparişler bu bayi adına girer.")
    return redirect("bayi_ana")


@require_POST
@login_required
def bayi_gozu_kapat(request):
    from .bayi_siniri import GOZ_ANAHTARI
    request.session.pop(GOZ_ANAHTARI, None)
    return redirect("bayi_listesi" if request.user.is_staff else "pano")


@require_POST
@sadece_ofis
def musteri_ornegi(request, pk):
    """Bayinin müşterisine giden 'Odamda gör' sayfasının örneği (1 günlük bağlantı, bayi adına)."""
    from . import parcali
    from .models import GorBaglantisi
    bayi = get_object_or_404(Musteri.objects.filter(bayi_hesaplari__isnull=False).distinct(), pk=pk)
    hesap = bayi.bayi_hesaplari.select_related("kullanici").first()
    kod = request.POST.get("kod") or parcali.BAYI_VITRINI[0]
    model = get_object_or_404(KatalogModeli, kod=kod.upper()[:20], aktif=True)
    b = GorBaglantisi.objects.create(anahtar=secrets.token_urlsafe(18), olusturan=hesap.kullanici if hesap else request.user,
                                     tur="model", kod=model.kod,
                                     son_gecerlilik=timezone.now() + timedelta(hours=GorBaglantisi.SURE_SAAT))
    return redirect("gor_sayfa", b.anahtar)
