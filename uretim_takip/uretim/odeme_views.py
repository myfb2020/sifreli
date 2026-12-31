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

from .models import Siparis, SiparisKalemi, SiparisOdemesi, SistemAyari, para_metni, para_oku

HATIRLATMA_GUN = 2  # termin tarihinden kaç gün önce ofise hatırlatılır


ODEME_ALANLARI = ["tutar", "yontem", "tarih", "cek_no", "cek_vade", "aciklama"]
ODEME_WIDGETLARI = {
    "tarih": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    "cek_vade": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    "tutar": forms.NumberInput(attrs={"step": "0.01", "min": "0.01", "inputmode": "decimal"}),
    "yontem": forms.RadioSelect(attrs={"class": "yontem-sec"}),
    "cek_no": forms.TextInput(attrs={"placeholder": "Çek / senet numarası"}),
    "aciklama": forms.TextInput(attrs={"placeholder": "Ör. dekont no, kimden geldi"}),
}


class OdemeForm(forms.ModelForm):
    """💰 Ödeme al (2026-12-17; 2026-12-23: büyük ödeme şekli düğmeleri, çekte vade + no). Toplu sipariş aynısını kullanır."""

    class Meta:
        model = SiparisOdemesi
        fields = ODEME_ALANLARI
        widgets = ODEME_WIDGETLARI

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["yontem"].choices = SiparisOdemesi.YONTEMLER  # boş seçenek yok
        self.fields["yontem"].initial = None  # ödeme şekli bilerek seçilsin
        self.fields["yontem"].error_messages["required"] = "Ödeme şeklini seçin."

    def clean_tutar(self):
        tutar = self.cleaned_data["tutar"]
        if tutar is None or tutar <= 0:
            raise forms.ValidationError("Tutar sıfırdan büyük olmalı.")
        return tutar

    def clean_tarih(self):
        tarih = self.cleaned_data["tarih"]
        if tarih and tarih > timezone.localdate():
            raise forms.ValidationError("Ödeme tarihi bugünden ileri olamaz (çekin vadesini vade kutusuna yazın).")
        return tarih

    def clean(self):
        veri = super().clean()
        if veri.get("yontem") == "cek":
            if not veri.get("cek_vade"):
                self.add_error("cek_vade", "Çekte vade tarihini yazın.")
        else:
            veri["cek_no"], veri["cek_vade"] = "", None
        return veri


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
    if not (yazi or "").strip():
        return None
    deger = para_oku(yazi)
    if deger is None or deger <= 0 or deger >= Decimal("100000000"):
        raise InvalidOperation
    return deger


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
    # 📷 Kâğıt fişten sipariş (2026-12-23): Gemini anahtarı. Ekranda gösterilmez; boş bırakılırsa eskisi kalır.
    gemini_anahtari = forms.CharField(
        label="🤖 Gemini anahtarı (kâğıt fişten sipariş)", required=False, max_length=200,
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "off", "placeholder": "Değiştirmek için yapıştırın"}),
        help_text="aistudio.google.com → Get API key (uygulama@ hesabı). Boş bırakırsanız kayıtlı anahtar kalır.")
    gemini_sil = forms.BooleanField(label="Kayıtlı Gemini anahtarını sil", required=False)

    class Meta:
        model = SistemAyari
        fields = ["temsilci_telefon", "banka_bilgisi"]
        widgets = {"banka_bilgisi": forms.Textarea(attrs={"rows": 4, "placeholder": "Banka adı\nHesap adı\nIBAN: TR.."}),
                   "temsilci_telefon": forms.TextInput(attrs={"inputmode": "tel", "placeholder": "0530 …"})}

    def save(self, commit=True):
        ayar = super().save(commit=False)
        yeni = (self.cleaned_data.get("gemini_anahtari") or "").strip()
        if self.cleaned_data.get("gemini_sil"):
            ayar.gemini_anahtari = ""
        elif yeni:
            ayar.gemini_anahtari = yeni
        if commit:
            ayar.save()
        return ayar


# --- bayiye giden yazılar ---


def tesekkur_metni(siparis, odeme=None):
    """Sipariş üretime geçince bayiye giden teşekkür yazısı (kullanıcının metni)."""
    tel = SistemAyari.yukle().temsilci_telefon.strip()
    post = getattr(siparis, "post_urunu_id", None)  # 🐄 dana post stoktan verilir, üretimi yok
    satirlar = ["✅ Siparişiniz onaylandı ve hazırlanıyor." if post else "✅ Siparişiniz onaylandı ve üretime alındı."]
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
    satirlar.append(("Ödemeniz gelince siparişiniz gönderime hazırlanır. " if siparis.post_urunu_id
                     else "Ödemeniz gelince siparişiniz üretime alınır. ") +
                    f"Planlanan teslim tarihi: {siparis.teslim_tarihi:%d.%m.%Y}.")
    banka = SistemAyari.yukle().banka_bilgisi.strip()
    if banka:
        satirlar.append("Havale bilgisi:\n" + banka)
    from .bayi_views import uygulamada_mi

    if uygulamada_mi(siparis.musteri):  # form sayfası giriş ister; hesabı olmayana PDF paylaşılır
        satirlar.append("Sipariş formu: " + request.build_absolute_uri(reverse("siparis_formu", args=[siparis.pk])))
    return "\n".join(satirlar)


def _haber(request, siparis, baslik, metin):
    from .bayi_views import bayiye_haber

    return bayiye_haber(request, siparis, baslik, metin)


HESAPSIZ = "müşterinin uygulama hesabı yok, mesaj gitmedi"


def haber_sonu(gitti, yazi="bayiye teşekkür mesajı gitti"):
    """Ekrandaki 'mesaj gitti' sözü yalnız gerçekten gittiyse (2026-12-30: hesabı olmayan müşteride de 'gönderildi' diyordu)."""
    return f"{yazi if gitti else HESAPSIZ}."


def uretime_gecir(request, siparis, odeme=None, not_="", cesit=None):
    """Ödeme bekleyen siparişi üretime alır (işler açılır; dana post stoktan düşer) ve bayiye teşekkür yazısı gider."""
    from .tasarim_views import uretime_al

    for yazi in uretime_al(siparis, request.user, cesit):
        messages.info(request, yazi)
    metin = tesekkur_metni(siparis, odeme) + (f"\nAtölyenin notu: {not_.strip()}" if (not_ or "").strip() else "")
    return _haber(request, siparis, f"✅ {siparis.siparis_no} {'onaylandı' if siparis.post_urunu_id else 'üretime alındı'}", metin)


def _gecis(siparis):
    """Onaydan / ödemeden sonra ekrana yazılan: halı üretime girer, dana post sevke hazır olur."""
    return "sipariş onaylandı, sevke hazır" if siparis.post_urunu_id else "sipariş üretime alındı"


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
    geri = geri_adresi(request, reverse("siparis_detay", args=[pk]) + "#odeme")
    if siparis.durum == "iptal":  # 2026-12-23: onaydan önce de ödeme alınabilir (ör. fuarda standda)
        messages.error(request, "İptal edilmiş siparişe ödeme girilemez.")
        return redirect(geri)
    form = OdemeForm(request.POST, prefix="odeme")
    if not form.is_valid():
        messages.error(request, "Ödeme kaydedilmedi: " + " ".join(e for l in form.errors.values() for e in l))
        return redirect(geri)
    fazla = fazla_odeme(siparis, form.cleaned_data["tutar"])
    if fazla:
        messages.error(request, fazla)
        return redirect(geri)
    odeme = form.save(commit=False)
    odeme.siparis, odeme.giren = siparis, request.user
    odeme.save()
    siparis = Siparis.objects.get(pk=pk)
    if siparis.durum == "odeme" and siparis.odeme_tamam:
        gitti = uretime_gecir(request, siparis, odeme.tutar)
        messages.success(request, f"{siparis.siparis_no}: {siparis.para(odeme.tutar)} ödeme kaydedildi; "
                                  f"{_gecis(siparis)}, {haber_sonu(gitti)}")
    else:
        if siparis.durum == "odeme" and siparis.istenen_odeme:
            kalan = siparis.istenen_odeme - siparis.odenen
            _haber(request, siparis, f"💰 {siparis.siparis_no} ödemeniz alındı",
                   f"💰 {siparis.para(odeme.tutar)} ödemeniz alındı. Üretime geçmek için kalan: {siparis.para(kalan)}.")
        ek = " Onaydan sonra istenen ödeme tamamsa sipariş doğrudan üretime geçer." if siparis.durum == "onay" else ""
        messages.success(request, f"{siparis.siparis_no}: {siparis.para(odeme.tutar)} "
                                  f"{odeme.get_yontem_display().lower()} ödeme kaydedildi.{ek}")
    return redirect(geri)


def fazla_odeme(kayit, tutar):
    """Kalandan büyük ödeme kaydedilmez (2026-12-23); tutarı henüz yazılmamış siparişte sınır yok. Hata yazısı ya da ''."""
    if not kayit.tutar or tutar <= (kayit.kalan or 0):
        return ""
    if not kayit.kalan:
        return f"Ödeme kaydedilmedi: {kayit.siparis_no} siparişinin borcu kalmamış."
    return (f"Ödeme kaydedilmedi: kalan {kayit.para(kayit.kalan)}, yazdığınız {kayit.para(tutar)}. "
            "Tutarı kontrol edin; siparişin tutarı yanlışsa önce onu düzeltin.")


def birim_degismez(siparis):
    """Alınan ödemede para birimi yazmaz; siparişinki değişirse '100 $' '100 TL' olurdu (2026-12-30)."""
    return (f"Para birimi değiştirilmedi: bu siparişe {siparis.para(siparis.odenen)} ödeme alınmış. Ödeme yanlış girildiyse "
            "önce yönetici o ödemeyi silsin.")


def geri_adresi(request, varsayilan):
    """'💰 Ödeme al' penceresi listeden açıldıysa kayıttan sonra o listeye dönülür (yalnız bu sitenin adresi)."""
    from django.utils.http import url_has_allowed_host_and_scheme

    geri = request.POST.get("geri", "")
    if geri and url_has_allowed_host_and_scheme(geri, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return geri
    return varsayilan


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
    if "para_birimi" in form.changed_data and siparis.odenen:
        siparis.refresh_from_db()
        messages.error(request, birim_degismez(siparis))
        return redirect(reverse("siparis_detay", args=[pk]) + "#odeme")
    if siparis.durum == "odeme" and not form.cleaned_data.get("tutar"):
        messages.error(request, "Tutar kaydedilmedi: ödeme beklenen siparişte tutar boş olamaz.")
        return redirect(reverse("siparis_detay", args=[pk]) + "#odeme")
    siparis = form.save()
    fiyat.kaydet()
    if siparis.post_urunu_id:  # tutar elle değişti: adet fiyatı ona uyar (tam bölünmüyorsa formda yalnız tutar yazar)
        birim = (siparis.tutar / siparis.adet).quantize(Decimal("0.01")) if siparis.tutar else None
        siparis.birim_fiyat = birim if birim and birim * siparis.adet == siparis.tutar else None
        siparis.save(update_fields=["birim_fiyat"])
    if siparis.durum == "odeme" and siparis.odeme_tamam:
        uretime_gecir(request, siparis)
        messages.success(request, f"{siparis.siparis_no}: istenen ödeme tamam; {_gecis(siparis)}.")
    else:
        messages.success(request, f"{siparis.siparis_no}: tutar kaydedildi.")
    if siparis.fazla_odenen:
        messages.warning(request, f"⚠ {siparis.para(siparis.fazla_odenen)} fazla ödeme alınmış oldu; iadesini unutmayın.")
    if request.POST.get("forma_git") and siparis.tutar:  # üstteki '📄 Sipariş formu' düğmesi (2026-12-31)
        return redirect("siparis_formu", pk=pk)
    return redirect(reverse("siparis_detay", args=[pk]) + "#odeme")


@require_POST
@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def odemesiz_onay(request, pk):
    """Güvenilir bayi: ödeme beklemeden üretime alır; bayiye aynı teşekkür yazısı gider."""
    siparis = get_object_or_404(Siparis, pk=pk, durum="odeme")
    if siparis.toplu_id:  # 📦 toplu siparişin ödemesi toplu sipariş sayfasında
        return redirect("toplu_detay", pk=siparis.toplu_id)
    gitti = uretime_gecir(request, siparis, not_=request.POST.get("not", ""))
    messages.success(request, f"{siparis.siparis_no} ödeme beklenmeden onaylandı"
                              + ("" if siparis.post_urunu_id else ", üretime alındı") + "; " + haber_sonu(gitti))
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
    kayitli = ayar.gemini_anahtari
    return render(request, "uretim/odeme_ayarlari.html", {
        "form": form, "ornek": tesekkur_ornegi(),
        "gemini_durum": f"kayıtlı (…{kayitli[-4:]})" if kayitli else "girilmemiş"})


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
    from . import siparis_formu_cizim

    surum = f"{siparis.tutar}-{siparis.odenen}-{len(siparis.kalemler.all())}-{siparis.durum}"
    return render(request, "uretim/siparis_formu.html", {
        "siparis": siparis, "bayi_ekrani": getattr(request, "bayi", None) is not None,
        "surum": zlib.crc32(surum.encode()),
        "sayfalar": range(1, siparis_formu_cizim.sayfa_sayisi(siparis) + 1),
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
        yanit = HttpResponse(siparis_formu_cizim.jpeg(siparis, ayar, sayfa=request.GET.get("sayfa")), content_type="image/jpeg")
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


# --- 💰 Alınan ödemeler raporu (2026-12-23) ---


@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def odemeler_raporu(request):
    """Gün gün alınan ödemeler: ödeme şekline göre toplamlar (nakit, kart, havale, çek, diğer; para birimi ayrı),
    tek siparişler + toplu/paket siparişler birlikte; vadesi gelmemiş çekler. ?excel=1 ile Excel."""
    from collections import OrderedDict

    from .forms import TarihAraligiForm
    from .models import TopluOdeme

    bugun = timezone.localdate()
    form = TarihAraligiForm(request.GET if request.GET.get("baslangic")
                            else {"baslangic": bugun.isoformat(), "bitis": bugun.isoformat()})
    bas, son = (form.cleaned_data["baslangic"], form.cleaned_data["bitis"]) if form.is_valid() else (bugun, bugun)
    yontem_adi = dict(SiparisOdemesi.YONTEMLER)

    def satir(o, no, musteri, birim, adres):
        return {"tarih": o.tarih, "no": no, "musteri": musteri, "tutar": o.tutar, "birim": birim,
                "metin": para_metni(o.tutar, birim), "yontem": o.yontem, "yontem_adi": yontem_adi.get(o.yontem, o.yontem),
                "cek_no": o.cek_no, "cek_vade": o.cek_vade, "aciklama": o.aciklama,
                "giren": (o.giren.get_full_name() or o.giren.username) if o.giren else "", "adres": adres,
                "olusturma": o.olusturma}

    def topla(tekler, topluler):
        return sorted(
            [satir(o, o.siparis.siparis_no, o.siparis.musteri, o.siparis.para_birimi,
                   reverse("siparis_detay", args=[o.siparis_id])) for o in tekler]
            + [satir(o, o.toplu.no, o.toplu.musteri, o.toplu.para_birimi,
                     reverse("toplu_detay", args=[o.toplu_id])) for o in topluler],
            key=lambda s: (s["tarih"], s["olusturma"]))

    satirlar = topla(
        SiparisOdemesi.objects.filter(tarih__range=(bas, son)).select_related("siparis__musteri", "giren"),
        TopluOdeme.objects.filter(tarih__range=(bas, son)).select_related("toplu__musteri", "giren"))
    # ödeme şekline göre toplam (para birimleri karışmaz)
    toplamlar = OrderedDict()
    for kod, ad in SiparisOdemesi.YONTEMLER:
        kalem = {}
        for s in satirlar:
            if s["yontem"] == kod:
                kalem[s["birim"]] = kalem.get(s["birim"], Decimal("0")) + s["tutar"]
        if kalem:
            toplamlar[ad] = [para_metni(v, b) for b, v in sorted(kalem.items())]
    genel = {}
    for s in satirlar:
        genel[s["birim"]] = genel.get(s["birim"], Decimal("0")) + s["tutar"]
    cekler = topla(
        SiparisOdemesi.objects.filter(yontem="cek", cek_vade__gte=bugun).select_related("siparis__musteri", "giren"),
        TopluOdeme.objects.filter(yontem="cek", cek_vade__gte=bugun).select_related("toplu__musteri", "giren"))
    cekler.sort(key=lambda s: s["cek_vade"])

    if request.GET.get("excel"):
        from openpyxl import Workbook
        from openpyxl.styles import Font

        kitap = Workbook()
        sayfa = kitap.active
        sayfa.title = "Alınan ödemeler"
        sayfa.append(["Tarih", "Sipariş", "Müşteri", "Tutar", "Para birimi", "Ödeme şekli", "Vade", "Çek / senet no",
                      "Not", "Giren"])
        for s in satirlar:
            sayfa.append([s["tarih"], s["no"], str(s["musteri"]), s["tutar"], s["birim"], s["yontem_adi"], s["cek_vade"],
                          s["cek_no"], s["aciklama"], s["giren"]])
            sayfa.cell(sayfa.max_row, 4).number_format = "0.00"
        sayfa.append([])
        for ad, tutarlar in toplamlar.items():
            sayfa.append(["", "", f"Toplam {ad}", " + ".join(tutarlar)])
        for hucre in sayfa[1]:
            hucre.font = Font(bold=True)
        for harf, gen in zip("ABCDEFGHIJ", (12, 14, 26, 12, 10, 16, 12, 16, 30, 16)):
            sayfa.column_dimensions[harf].width = gen
        yanit = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        yanit["Content-Disposition"] = f'attachment; filename="odemeler_{bas}_{son}.xlsx"'
        kitap.save(yanit)
        return yanit

    return render(request, "uretim/odemeler_raporu.html", {
        "form": form, "bas": bas, "son": son, "bugun": bugun, "dun": bugun - datetime.timedelta(days=1),
        "satirlar": satirlar, "toplamlar": toplamlar,
        "genel": [para_metni(v, b) for b, v in sorted(genel.items())], "cekler": cekler,
    })
