"""💰 Ödeme akışı (2026-12-17, kullanıcı).

Bayi siparişi → ofis tutarı (ve isterse ön ödemeyi) yazar → bayiye sipariş formu + mesaj gider, sipariş 'Ödeme bekleniyor'
→ ofis '💰 Ödeme alındı' girer; istenen ödeme tamamlanınca sipariş kendiliğinden üretime geçer ve bayiye teşekkür
mesajı gider (termin tarihi + müşteri temsilcisinin telefonu). Güvenilir bayide 'Ödemesiz onayla'.
Termin tarihinden iki gün önce ofise hatırlatma; sevkte bayiye 'yola çıktı', ödemesi eksik siparişte uyarı.
Kartla internetten ödeme (AHL Pay; taksit + vade farkı) ve Paraşüt bağlantısı SONRAKİ bölüm.
"""
import datetime

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Siparis, SiparisOdemesi, SistemAyari, para_metni

HATIRLATMA_GUN = 2  # termin tarihinden kaç gün önce ofise hatırlatılır


class OdemeForm(forms.ModelForm):
    class Meta:
        model = SiparisOdemesi
        fields = ["tutar", "yontem", "tarih", "aciklama"]
        widgets = {"tarih": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "tutar": forms.NumberInput(attrs={"step": "0.01", "min": "0.01", "inputmode": "decimal"}),
                   "aciklama": forms.TextInput(attrs={"placeholder": "Ör. dekont no, kimden geldi"})}

    def clean_tutar(self):
        tutar = self.cleaned_data["tutar"]
        if tutar is None or tutar <= 0:
            raise forms.ValidationError("Tutar sıfırdan büyük olmalı.")
        return tutar


class TutarForm(forms.ModelForm):
    class Meta:
        model = Siparis
        fields = ["tutar", "para_birimi", "on_odeme"]
        widgets = {"tutar": forms.NumberInput(attrs={"step": "0.01", "min": "0", "inputmode": "decimal"}),
                   "on_odeme": forms.NumberInput(attrs={"step": "0.01", "min": "0", "inputmode": "decimal",
                                                        "placeholder": "Boşsa tamamı"})}

    def clean(self):
        veri = super().clean()
        tutar, on = veri.get("tutar"), veri.get("on_odeme")
        if on and not tutar:
            self.add_error("tutar", "Ön ödeme için önce tutarı yazın.")
        elif on and tutar and on > tutar:
            self.add_error("on_odeme", "Ön ödeme tutardan büyük olamaz.")
        return veri


class OdemeAyarForm(forms.ModelForm):
    class Meta:
        model = SistemAyari
        fields = ["temsilci_telefon", "banka_bilgisi"]
        widgets = {"banka_bilgisi": forms.Textarea(attrs={"rows": 4, "placeholder": "Banka adı\nHesap adı\nIBAN: TR.."}),
                   "temsilci_telefon": forms.TextInput(attrs={"inputmode": "tel", "placeholder": "0530 …"})}


# --- bayiye giden yazılar ---


def tesekkur_metni(siparis, odeme=None):
    """Sipariş üretime geçince bayiye giden teşekkür yazısı (kullanıcının metni)."""
    tel = SistemAyari.yukle().temsilci_telefon.strip()
    satirlar = ["✅ Siparişiniz onaylandı ve üretime alındı."]
    if odeme is not None:
        satirlar.append(f"Ödemeniz alındı: {siparis.para(odeme)}.")
    satirlar.append(f"Bizi tercih ettiğiniz için teşekkür ederiz. Termin tarihiniz: {siparis.teslim_tarihi:%d.%m.%Y}. "
                    "Termin tarihinden iki gün önce olası durumlar için müşteri temsilcimizi arayabilirsiniz"
                    + (f": {tel}" if tel else "") + ".")
    satirlar.append("Teşekkürler.")
    return "\n".join(satirlar)


def form_metni(request, siparis):
    """Ödeme beklenirken bayiye giden yazı: tutar, istenen ödeme, havale bilgisi, sipariş formu bağlantısı."""
    satirlar = [f"💰 Siparişiniz uygun. Tutar: {siparis.para(siparis.tutar)}."]
    if siparis.on_odeme and siparis.on_odeme < siparis.tutar:
        satirlar.append(f"Ön ödeme: {siparis.para(siparis.on_odeme)} (kalanı sevkte).")
    satirlar.append("Ödemeniz gelince siparişiniz üretime alınır. "
                    f"Planlanan teslim tarihi: {siparis.teslim_tarihi:%d.%m.%Y}.")
    banka = SistemAyari.yukle().banka_bilgisi.strip()
    if banka:
        satirlar.append("Havale bilgisi:\n" + banka)
    satirlar.append("Sipariş formu: " + request.build_absolute_uri(reverse("siparis_formu", args=[siparis.pk])))
    return "\n".join(satirlar)


def _haber(request, siparis, baslik, metin):
    from .bayi_views import bayiye_haber

    bayiye_haber(request, siparis, baslik, metin)


def uretime_gecir(request, siparis, odeme=None, not_=""):
    """Ödeme bekleyen siparişi üretime alır (işler açılır) ve bayiye teşekkür yazısı gider."""
    from .tasarim_views import uretime_al

    uretime_al(siparis)
    metin = tesekkur_metni(siparis, odeme) + (f"\nAtölyenin notu: {not_.strip()}" if (not_ or "").strip() else "")
    _haber(request, siparis, f"✅ {siparis.siparis_no} üretime alındı", metin)


# --- ofis ---


def _degistirebilir(request):
    if not request.user.has_perm("uretim.change_siparis"):
        raise PermissionDenied


@require_POST
@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def odeme_ekle(request, pk):
    siparis = get_object_or_404(Siparis, pk=pk)
    if siparis.durum in ("onay", "iptal"):
        messages.error(request, "Bu siparişe ödeme girilemez.")
        return redirect("siparis_detay", pk=pk)
    form = OdemeForm(request.POST, prefix="odeme")
    if not form.is_valid():
        messages.error(request, "Ödeme kaydedilmedi: " + " ".join(e for l in form.errors.values() for e in l))
        return redirect(reverse("siparis_detay", args=[pk]) + "#odeme")
    odeme = form.save(commit=False)
    odeme.siparis, odeme.giren = siparis, request.user
    odeme.save()
    siparis = Siparis.objects.get(pk=pk)
    if siparis.durum == "odeme" and siparis.odeme_tamam:
        uretime_gecir(request, siparis, odeme.tutar)
        messages.success(request, f"{siparis.siparis_no}: {siparis.para(odeme.tutar)} ödeme kaydedildi; sipariş "
                                  "üretime alındı, bayiye teşekkür mesajı gitti.")
    else:
        if siparis.durum == "odeme":
            kalan = siparis.istenen_odeme - siparis.odenen
            _haber(request, siparis, f"💰 {siparis.siparis_no} ödemeniz alındı",
                   f"💰 {siparis.para(odeme.tutar)} ödemeniz alındı. Üretime geçmek için kalan: {siparis.para(kalan)}.")
        messages.success(request, f"{siparis.siparis_no}: {siparis.para(odeme.tutar)} ödeme kaydedildi.")
    return redirect(reverse("siparis_detay", args=[pk]) + "#odeme")


@require_POST
@login_required
def odeme_sil(request, pk):
    """Yanlış girilen ödemeyi yalnız yönetici siler (sipariş üretimdeyse durum değişmez)."""
    if not request.user.is_superuser:
        raise PermissionDenied
    odeme = get_object_or_404(SiparisOdemesi, pk=pk)
    siparis = odeme.siparis
    odeme.delete()
    messages.info(request, f"{siparis.siparis_no}: {siparis.para(odeme.tutar)} ödeme kaydı silindi.")
    return redirect(reverse("siparis_detay", args=[siparis.pk]) + "#odeme")


@require_POST
@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def tutar_kaydet(request, pk):
    siparis = get_object_or_404(Siparis, pk=pk)
    if siparis.durum in ("onay", "iptal"):
        messages.error(request, "Bu siparişin tutarı burada değiştirilemez.")
        return redirect("siparis_detay", pk=pk)
    form = TutarForm(request.POST, instance=siparis, prefix="tutar")
    if not form.is_valid():
        messages.error(request, "Tutar kaydedilmedi: " + " ".join(e for l in form.errors.values() for e in l))
        return redirect(reverse("siparis_detay", args=[pk]) + "#odeme")
    siparis = form.save()
    if siparis.durum == "odeme" and siparis.odeme_tamam:
        uretime_gecir(request, siparis)
        messages.success(request, f"{siparis.siparis_no}: istenen ödeme tamam; sipariş üretime alındı.")
    else:
        messages.success(request, f"{siparis.siparis_no}: tutar kaydedildi.")
    return redirect(reverse("siparis_detay", args=[pk]) + "#odeme")


@require_POST
@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def odemesiz_onay(request, pk):
    """Güvenilir bayi: ödeme beklemeden üretime alır; bayiye aynı teşekkür yazısı gider."""
    siparis = get_object_or_404(Siparis, pk=pk, durum="odeme")
    uretime_gecir(request, siparis, not_=request.POST.get("not", ""))
    messages.success(request, f"{siparis.siparis_no} ödeme beklenmeden üretime alındı; bayiye teşekkür mesajı gitti.")
    return redirect("siparis_detay", pk=pk)


@login_required
def odeme_ayarlari(request):
    if not request.user.is_superuser:
        raise PermissionDenied("Ödeme ayarlarını yönetici değiştirir.")
    ayar = SistemAyari.yukle()
    form = OdemeAyarForm(request.POST or None, instance=ayar)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Ödeme ayarları kaydedildi.")
        return redirect(request.POST.get("geri") or "odeme_ayarlari")
    return render(request, "uretim/odeme_ayarlari.html", {"form": form, "ornek": tesekkur_ornegi()})


def tesekkur_ornegi():
    class Ornek:
        teslim_tarihi = timezone.localdate() + datetime.timedelta(days=21)

        def para(self, d):
            return para_metni(d)
    return tesekkur_metni(Ornek())


# --- sipariş formu (bayi ve ofis) ---


@login_required
def siparis_formu(request, pk):
    bayi = getattr(request, "bayi", None)
    qs = Siparis.objects.select_related("musteri", "katalog_modeli", "renk", "tasarim").prefetch_related(
        "kalemler", "fotograflar", "odemeler")
    if bayi is not None:
        siparis = get_object_or_404(qs, pk=pk, musteri=bayi, bayide_gizli=False)
    elif request.user.has_perm("uretim.view_siparis"):
        siparis = get_object_or_404(qs, pk=pk)
    else:
        raise PermissionDenied
    if not siparis.tutar:
        if bayi is not None:
            messages.info(request, "Bu siparişin sipariş formu henüz hazır değil.")
            return redirect(reverse("bayi_ana") + f"#sp-{siparis.pk}")
    return render(request, "uretim/siparis_formu.html", {
        "siparis": siparis, "ayar": SistemAyari.yukle(), "bayi_ekrani": bayi is not None,
        "tasarim": getattr(siparis, "tasarim", None)})


# --- termin hatırlatması (günde bir; pano ve ofis ekranının dakikalık yoklaması çağırır) ---


def termin_hatirlat():
    """Teslimine en çok iki gün kalan açık / üretimdeki siparişler için ofise bir kez hatırlatma mesajı."""
    bugun = timezone.localdate()
    ayar = SistemAyari.yukle()
    if not SistemAyari.objects.filter(pk=ayar.pk).exclude(son_termin_hatirlatma=bugun).update(son_termin_hatirlatma=bugun):
        return 0
    from .mesaj_views import mesaj_gonder

    sayi = 0
    qs = Siparis.objects.filter(durum__in=["acik", "uretimde"], teslim_tarihi__gte=bugun,
                                teslim_tarihi__lte=bugun + datetime.timedelta(days=HATIRLATMA_GUN),
                                termin_hatirlatma__isnull=True).select_related("musteri")
    for s in qs:
        gun = (s.teslim_tarihi - bugun).days
        ne_zaman = "bugün" if gun == 0 else f"{gun} gün sonra"
        try:
            mesaj_gonder(None, "mesaj", "ofis", f"⏰ Termin hatırlatması: {s.siparis_no} · {s.musteri} · {s.urun} — "
                                                f"teslim {ne_zaman} ({s.teslim_tarihi:%d.%m.%Y}).", siparis=s)
        except Exception:
            continue
        Siparis.objects.filter(pk=s.pk).update(termin_hatirlatma=bugun)
        sayi += 1
    return sayi
