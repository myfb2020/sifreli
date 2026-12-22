"""💰 Ödeme akışı (2026-12-17, kullanıcı).

Bayi siparişi → ofis tutarı (ve isterse ön ödemeyi) yazar → bayiye sipariş formu + mesaj gider, sipariş 'Ödeme bekleniyor'
→ ofis '💰 Ödeme alındı' girer; istenen ödeme tamamlanınca sipariş kendiliğinden üretime geçer ve bayiye teşekkür
mesajı gider (termin tarihi + müşteri temsilcisinin telefonu). Güvenilir bayide 'Ödemesiz onayla'.
Termin tarihinden iki gün önce ofise hatırlatma; sevkte bayiye 'yola çıktı', ödemesi eksik siparişte uyarı.
Kartla internetten ödeme (AHL Pay; taksit + vade farkı) ve Paraşüt bağlantısı SONRAKİ bölüm.
"""
import datetime
import zlib
from decimal import Decimal, InvalidOperation

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Siparis, SiparisKalemi, SiparisOdemesi, SistemAyari, para_metni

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
        fields = ["tutar", "para_birimi", "on_odeme", "form_aciklamasi"]
        labels = {"form_aciklamasi": "Sipariş formunda açıklama (isteğe bağlı)"}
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


# --- 📄 satır satır m² fiyatı (2026-12-21): ofis her ölçü satırına m² fiyatı yazar, tutar = satırların toplamı ---


def kalemleri_hazirla(siparis):
    """Fiyat yazılabilsin diye ölçüsü siparişte ya da tasarımda yazılı (satırı olmayan) siparişe ölçü satırı açar."""
    if siparis.kalemler.exists():
        return
    en, boy = siparis.en_cm, siparis.boy_cm
    tasarim = getattr(siparis, "tasarim", None)
    if not (en and boy) and tasarim is not None:
        veri = tasarim.veri or {}
        yuvarlak = veri.get("duzen") == "yuvarlak"
        en, boy = (veri.get("cap"), veri.get("cap")) if yuvarlak else (veri.get("en"), veri.get("boy"))
    if en and boy:
        SiparisKalemi.objects.create(siparis=siparis, en_cm=Decimal(str(en)), boy_cm=Decimal(str(boy)),
                                     adet=siparis.adet or 1)


def _ondalik(yazi):
    yazi = (yazi or "").strip().replace(" ", "")
    if not yazi:
        return None
    if "," in yazi:  # Türkçe: 1.250,50
        yazi = yazi.replace(".", "").replace(",", ".")
    deger = Decimal(yazi)
    if not deger.is_finite() or deger <= 0 or deger >= Decimal("100000000"):
        raise InvalidOperation
    return deger.quantize(Decimal("0.01"))


class Fiyatlar:
    """Formdaki '<önek>-fiyat_<satır>' kutuları. hata: kullanıcıya gösterilecek yazı; toplam: satırların tutarı."""

    def __init__(self, siparis, post, onek):
        self.kalemler = list(siparis.kalemler.all())
        self.fiyatlar, self.hata, self.toplam, self.var = {}, "", None, False
        for k in self.kalemler:
            ad = f"{onek}-fiyat_{k.pk}"
            if ad not in post:
                continue
            self.var = True
            try:
                self.fiyatlar[k.pk] = _ondalik(post.get(ad))
            except (InvalidOperation, ValueError):
                self.hata = f"{k.olcu_metni()} satırındaki m² fiyatı anlaşılmadı."
                return
        dolu = [f for f in self.fiyatlar.values() if f is not None]
        if dolu and len(dolu) < len(self.kalemler):
            self.hata = "Bütün ölçü satırlarına m² fiyatı yazın (ya da hepsini boş bırakıp toplam tutarı yazın)."
        elif dolu:
            self.toplam = sum(((k.m2 * self.fiyatlar[k.pk]).quantize(Decimal("0.01")) for k in self.kalemler),
                              Decimal(0))

    def veri(self, post, alan):
        """Fiyat yazıldıysa toplam, formun tutar kutusuna yazılır (kutuya elle yazılan dikkate alınmaz)."""
        if self.toplam is None:
            return post
        post = post.copy()
        post[alan] = str(self.toplam)
        return post

    def kaydet(self):
        if not self.var:
            return
        for k in self.kalemler:
            fiyat = self.fiyatlar.get(k.pk)
            if k.birim_fiyat != fiyat:
                k.birim_fiyat = fiyat
                k.save(update_fields=["birim_fiyat"])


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
    if siparis.toplu_id:  # 📦 toplu siparişin ödemesi toplu sipariş sayfasında
        return redirect("toplu_detay", pk=siparis.toplu_id)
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
    if siparis.toplu_id:  # 📦 toplu siparişin ödemesi toplu sipariş sayfasında
        return redirect("toplu_detay", pk=siparis.toplu_id)
    if siparis.durum in ("onay", "iptal"):
        messages.error(request, "Bu siparişin tutarı burada değiştirilemez.")
        return redirect("siparis_detay", pk=pk)
    fiyat = Fiyatlar(siparis, request.POST, "tutar")
    if fiyat.hata:
        messages.error(request, "Tutar kaydedilmedi: " + fiyat.hata)
        return redirect(reverse("siparis_detay", args=[pk]) + "#odeme")
    form = TutarForm(fiyat.veri(request.POST, "tutar-tutar"), instance=siparis, prefix="tutar")
    if not form.is_valid():
        messages.error(request, "Tutar kaydedilmedi: " + " ".join(e for l in form.errors.values() for e in l))
        return redirect(reverse("siparis_detay", args=[pk]) + "#odeme")
    siparis = form.save()
    fiyat.kaydet()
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
    if siparis.toplu_id:  # 📦 toplu siparişin ödemesi toplu sipariş sayfasında
        return redirect("toplu_detay", pk=siparis.toplu_id)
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


def _formun_siparisi(request, pk):
    bayi = getattr(request, "bayi", None)
    qs = Siparis.objects.select_related("musteri", "katalog_modeli", "renk", "tasarim").prefetch_related(
        "kalemler", "fotograflar", "odemeler")
    if bayi is not None:
        siparis = get_object_or_404(qs, pk=pk, musteri=bayi, bayide_gizli=False)
    elif request.user.has_perm("uretim.view_siparis"):
        siparis = get_object_or_404(qs, pk=pk)
    else:
        raise PermissionDenied
    if not siparis.tutar and bayi is not None:
        messages.info(request, "Bu siparişin sipariş formu henüz hazır değil.")
        return None, redirect(reverse("bayi_ana") + f"#sp-{siparis.pk}")
    return siparis, None


@login_required
def siparis_formu(request, pk):
    """📄 Teklif / sipariş formu (2026-12-21): A4 resmi ekranda; PDF indir, yazdır, paylaş."""
    siparis, yonlen = _formun_siparisi(request, pk)
    if yonlen:
        return yonlen
    surum = f"{siparis.tutar}-{siparis.odenen}-{len(siparis.kalemler.all())}-{siparis.durum}"
    return render(request, "uretim/siparis_formu.html", {
        "siparis": siparis, "bayi_ekrani": getattr(request, "bayi", None) is not None,
        "surum": zlib.crc32(surum.encode()),
        "pdf_adres": reverse("siparis_formu_dosya", args=[siparis.pk, "pdf"]),
        "jpg_adres": reverse("siparis_formu_dosya", args=[siparis.pk, "jpg"]),
        "geri_adres": (reverse("bayi_ana") + f"#sp-{siparis.pk}") if getattr(request, "bayi", None) is not None
        else reverse("siparis_detay", args=[siparis.pk])})


@login_required
def siparis_formu_dosya(request, pk, tur):
    """Formun kendisi: 'pdf' indirilir, 'jpg' ekranda görünür."""
    from . import siparis_formu_cizim

    if tur not in ("pdf", "jpg"):
        raise Http404
    siparis, yonlen = _formun_siparisi(request, pk)
    if yonlen:
        return yonlen
    ayar = SistemAyari.yukle()
    if tur == "pdf":
        yanit = HttpResponse(siparis_formu_cizim.pdf(siparis, ayar), content_type="application/pdf")
        yer = "inline" if request.GET.get("ac") else "attachment"  # ?ac=1: tarayıcıda / uygulamada açılır
        yanit["Content-Disposition"] = f'{yer}; filename="{siparis.siparis_no}_siparis_formu.pdf"'
    else:
        yanit = HttpResponse(siparis_formu_cizim.jpeg(siparis, ayar), content_type="image/jpeg")
    yanit["Cache-Control"] = "private, no-cache"
    return yanit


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
