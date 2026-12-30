"""🐄 Tekli siparişte dana post (2026-12-24, kullanıcı: 'tekli siparişlerimizde de dana postu girelim, bizim dana
stoğundan düşsün').

'+ Yeni sipariş → 🐄 Dana post': stoktaki kalite / renge dokunulur, adet ve adet fiyatı yazılır; üç onay düğmesi toplu
siparişle aynıdır (ödendi / şu kadarı ödendi / ödenmeden). Onayda istasyona iş düşmez, sipariş sevke hazır olur ve post
'Dana / inek' stoğundan satış fişiyle (SF-…) düşer; iptalde stoğa döner. Bayi postu 📷 Kolay Sipariş'ten ister, aynı onay
kartı sipariş sayfasında açılır.
"""
from decimal import Decimal

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import servisler, tekrar
from .arama import ayni_ad
from .models import Musteri, Siparis, SiparisOdemesi, UrunFiyati
from .toplu_views import (ODEME_ALANLARI, ONAY_ISLEMLERI, OnayHatasi, _odeme_ekrani, _para_oku, _para_yazisi,
                          alinan_tutar, odeme_plani, post_karti, stoktan_dus)


class PostForm(forms.Form):
    musteri = forms.ModelChoiceField(queryset=Musteri.objects.all(), label="Müşteri", required=False,
                                     empty_label="— Müşteri seçin —")
    yeni_musteri = forms.CharField(label="veya yeni müşteri adı", required=False, max_length=120)
    cesit = forms.IntegerField(required=False, widget=forms.HiddenInput)
    kalite = forms.ChoiceField(label="Kalite", required=False, choices=[("", "Fark etmez")] + Siparis.KALITELER)
    renk = forms.CharField(label="Renk", required=False, max_length=60,
                           widget=forms.TextInput(attrs={"placeholder": "Ör. siyah beyaz (boşsa fark etmez)"}))
    adet = forms.IntegerField(label="Adet", min_value=1, max_value=9999, initial=1,
                              widget=forms.NumberInput(attrs={"inputmode": "numeric"}),
                              error_messages={"required": "Kaç adet post istendiğini yazın."})
    birim_fiyat = forms.CharField(label="Bir postun fiyatı", max_length=20,
                                  widget=forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off"}),
                                  error_messages={"required": "Bir postun fiyatını yazın."})
    teslim_tarihi = forms.DateField(label="Teslim tarihi", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    notlar = forms.CharField(label="Not (isteğe bağlı)", required=False, max_length=1000, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, siparis=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.siparis = siparis
        if siparis is not None:  # düzenleme / onay kartı: müşteri değişmez
            del self.fields["musteri"], self.fields["yeni_musteri"]

    def clean_birim_fiyat(self):
        fiyat = _para_oku(self.cleaned_data["birim_fiyat"])
        if not fiyat or fiyat >= 100000000:
            raise forms.ValidationError("Bir postun fiyatını rakamla yazın (ör. 130).")
        return fiyat

    def clean_teslim_tarihi(self):
        teslim = self.cleaned_data["teslim_tarihi"]
        eski = self.siparis.teslim_tarihi if self.siparis is not None else None
        if teslim < timezone.localdate() and teslim != eski:
            raise forms.ValidationError("Teslim tarihi geçmiş bir gün olamaz.")
        return teslim

    def clean(self):
        v = super().clean()
        s = self.siparis
        if s is None:
            if not (v.get("yeni_musteri") or "").strip() and not v.get("musteri"):
                self.add_error("musteri", "Bir müşteri seçin ya da yeni müşteri adı yazın.")
            return v
        fisler = s.stok_fisleri
        if fisler:  # stoktan verilmiş post
            dusulen = sum(f.toplam_adet for f in fisler)
            no = ", ".join(f.fis_no for f in fisler)
            if (v.get("adet") or dusulen) < dusulen:
                self.add_error("adet", f"{dusulen} adet stoktan düşüldü ({no}); daha azı için önce o satış fişini iptal edin.")
            if (v.get("kalite", ""), (v.get("renk") or "").strip()) != (s.kalite, s.renk_notu):
                self.add_error(None, f"Post stoktan düşüldü ({no}); kalite ve rengi değiştirmek için önce o satış fişini iptal edin.")
        return v

    def hata_yazisi(self):
        return " ".join(e for liste in self.errors.values() for e in liste)

    def musteri_bul(self):
        yeni = (self.cleaned_data.get("yeni_musteri") or "").strip()
        if yeni:
            return ayni_ad(Musteri.objects.all(), yeni) or Musteri.objects.create(ad=yeni)
        return self.cleaned_data["musteri"]

    def yaz(self, siparis):
        """Formu siparişe işler ve kaydeder; tutar = adet × fiyat."""
        v = self.cleaned_data
        siparis.kalite, siparis.renk_notu = v["kalite"], v["renk"].strip()
        siparis.adet, siparis.birim_fiyat, siparis.teslim_tarihi = v["adet"], v["birim_fiyat"], v["teslim_tarihi"]
        siparis.tutar = (siparis.birim_fiyat * siparis.adet).quantize(Decimal("0.01"))
        if siparis.on_odeme and siparis.on_odeme > siparis.tutar:
            siparis.on_odeme = None
        if "notlar" in self.data:
            siparis.notlar = v["notlar"].strip()
        siparis.urun = siparis.post_adi[:200]
        siparis.save()
        return siparis


def baslangic(siparis):
    return {"kalite": siparis.kalite, "renk": siparis.renk_notu, "adet": siparis.adet,
            "birim_fiyat": _para_yazisi(siparis.birim_fiyat or siparis.post_urunu.fiyat).lstrip("$"),
            "teslim_tarihi": siparis.teslim_tarihi, "notlar": siparis.notlar}


def _cesitler(urun):
    return servisler.adetli_stoklar(urun)[0]


def _secilen_cesit(form, urun):
    """Ofisin dokunduğu stok çeşidi; sonradan kalite ya da rengi elle değiştirdiyse sayılmaz."""
    from .stok_birlestir import kucuk

    v = form.cleaned_data
    for c in _cesitler(urun):
        if v.get("cesit") == c["kod"] and c["kalite"] == v["kalite"] and kucuk(c["renk"]) == kucuk(v["renk"].strip()):
            return c
    return None


def _odemeyi_yaz(request, siparis, islem):
    """Üç onay düğmesi: alınan ödeme kaydedilir (yanlışsa OnayHatasi). Ödenmeden onayda seçilen ödeme şekli nota yazılır."""
    plan = odeme_plani(request.POST)
    alinan = alinan_tutar(islem, request.POST, plan, siparis.tutar, siparis.kalan)
    if alinan:
        SiparisOdemesi.objects.create(siparis=siparis, tutar=alinan, yontem=plan["odeme_sekli"], cek_no=plan["cek_no"],
                                      cek_vade=plan["cek_vade"], giren=request.user)
    elif plan["odeme_sekli"]:
        yazi = "💰 Ödeme şekli: " + dict(SiparisOdemesi.YONTEMLER)[plan["odeme_sekli"]]
        if plan["cek_vade"]:
            yazi += f" · vade {plan['cek_vade']:%d.%m.%Y}"
        siparis.notlar = "\n".join(p for p in (siparis.notlar, yazi) if p)
        siparis.save(update_fields=["notlar"])
    return alinan


def _onayla(request, siparis, alinan, cesit, not_=""):
    from .odeme_views import uretime_gecir

    siparis = Siparis.objects.get(pk=siparis.pk)
    yazi = f"✓ {siparis.siparis_no} onaylandı, sevke hazır. "
    if alinan:
        yazi += f"{siparis.para(alinan)} ödeme kaydedildi" + (f", kalan {siparis.para_kalan}." if siparis.kalan else ", borç kalmadı.")
    elif siparis.odenen:
        yazi += f"Alınan {siparis.para_odenen}" + (f", kalan {siparis.para_kalan}." if siparis.kalan else ", borç kalmadı.")
    elif siparis.kalan:
        yazi += f"Ödeme alınmadı, kalan {siparis.para_kalan}."
    messages.success(request, yazi)
    uretime_gecir(request, siparis, alinan, not_, cesit)


# --- ofis: yeni + düzenle ---


@login_required
@permission_required("uretim.add_siparis", raise_exception=True)
def post_yeni(request):
    urun = UrunFiyati.dana_post()
    if urun is None:
        messages.error(request, "Fiyat listesinde stoktan satılan dana post yok.")
        return redirect("siparis_yeni")
    onaylar = request.user.has_perm("uretim.change_siparis")
    form = PostForm(request.POST or None, initial={"birim_fiyat": _para_yazisi(urun.fiyat).lstrip("$"), "teslim_tarihi": timezone.localdate()})
    hata, uyari = "", None
    if request.method == "POST" and form.is_valid():
        islem = request.POST.get("islem")
        onay = onaylar and islem in ONAY_ISLEMLERI
        try:
            with transaction.atomic():
                siparis = form.yaz(Siparis(musteri=form.musteri_bul(), durum="onay", post_urunu=urun))
                tekrar.siparis_denetle(request, siparis)
                alinan = _odemeyi_yaz(request, siparis, islem) if onay else None
        except OnayHatasi as e:
            hata = str(e)
        except tekrar.Tekrar as e:
            uyari = tekrar.uyari(e)
        else:
            if onay:
                _onayla(request, siparis, alinan, _secilen_cesit(form, urun))
            else:
                messages.success(request, f"{siparis.siparis_no} kaydedildi; onay bekliyor.")
            return redirect("siparis_detay", pk=siparis.pk)
    return render(request, "uretim/post_yeni.html", {
        "form": form, "urun": urun, "cesitler": _cesitler(urun), "hata": hata, "tekrar": uyari,
        **_odeme_ekrani({a: request.POST.get(a, "") for a in ODEME_ALANLARI}, onaylar)})


def post_duzenle(request, siparis):
    """siparis_duzenle dana postta buraya gelir (yetki ve durum orada denetlendi)."""
    form = PostForm(request.POST or None, initial=baslangic(siparis), siparis=siparis)
    if request.method == "POST" and form.is_valid():
        form.yaz(siparis)
        messages.success(request, f"{siparis.siparis_no} güncellendi.")
        if siparis.odenen > siparis.tutar:
            messages.warning(request, f"⚠ {siparis.para(siparis.odenen - siparis.tutar)} fazla ödeme alınmış oldu; iadesini unutmayın.")
        return redirect("siparis_detay", pk=siparis.pk)
    return render(request, "uretim/post_yeni.html", {"form": form, "siparis": siparis, "urun": siparis.post_urunu,
                                                     "cesitler": _cesitler(siparis.post_urunu)})


# --- sipariş sayfası: onay kartı + stoktan düşme kutusu ---


def detay_baglami(siparis, degistirir):
    """Sipariş sayfasındaki dana post kartları."""
    if not siparis.post_urunu_id or not degistirir:
        return {}
    if siparis.durum == "onay":
        if not siparis.tutar:  # bayi istedi, fiyat henüz onaylanmadı: kartta liste fiyatıyla görünür (kaydedilmez)
            siparis.tutar = (siparis.birim_fiyat or siparis.post_urunu.fiyat) * siparis.adet
        return {"post_onay": PostForm(initial=baslangic(siparis), siparis=siparis),
                "cesitler": _cesitler(siparis.post_urunu), **_odeme_ekrani({}, True)}
    if siparis.durum in ("odeme", "iptal") or not siparis.stok_eksik:
        return {}
    return {"post": post_karti([(siparis, siparis.post_adi, reverse("post_dus", args=[siparis.pk]))],
                               reverse("siparis_detay", args=[siparis.pk]))}


@require_POST
@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def post_onay(request, pk):
    siparis = get_object_or_404(Siparis, pk=pk, durum="onay", post_urunu__isnull=False)
    geri = redirect(reverse("siparis_detay", args=[pk]) + "#onay")
    form = PostForm(request.POST, siparis=siparis)
    if not form.is_valid():
        messages.error(request, form.hata_yazisi())
        return geri
    islem, not_ = request.POST.get("islem"), (request.POST.get("onay-ofis_notu") or "").strip()[:1000]
    try:
        with transaction.atomic():
            form.yaz(siparis)
            alinan = _odemeyi_yaz(request, siparis, islem) if islem in ONAY_ISLEMLERI else None
    except OnayHatasi as e:
        messages.error(request, str(e))
        return geri
    if islem in ONAY_ISLEMLERI or islem == "odeme" and siparis.odeme_tamam:
        _onayla(request, siparis, alinan, _secilen_cesit(form, siparis.post_urunu), not_)
    elif islem == "odeme":  # 💰 sipariş formu gider, ödeme gelince kendiliğinden onaylanır
        from .bayi_views import bayiye_haber
        from .odeme_views import form_metni, haber_sonu

        siparis.durum = "odeme"
        siparis.save(update_fields=["durum"])
        gitti = bayiye_haber(request, siparis, f"💰 {siparis.siparis_no}: sipariş formu",
                     form_metni(request, siparis) + (f"\nAtölyenin notu: {not_}" if not_ else ""))
        messages.success(request, f"{siparis.siparis_no}: ödeme bekleniyor; "
                                  + haber_sonu(gitti, "sipariş formu bayiye gönderildi"))
    else:
        return geri
    return redirect("siparis_detay", pk=pk)


@require_POST
@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def post_dus(request, pk):
    siparis = get_object_or_404(Siparis, pk=pk, post_urunu__isnull=False)
    if siparis.durum not in ("onay", "odeme", "iptal") and siparis.stok_eksik:
        stoktan_dus(request, siparis)
    return redirect(reverse("siparis_detay", args=[pk]) + "#post")
