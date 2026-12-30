"""Hesapları (giriş yapan cihaz/kişi) karmaşık yetki listesi olmadan yönetmek: yalnızca hesap türü seçilir.

- İstasyon tableti: üretim ekranları (personel durumu yok, yetki yok)
- Ofis: siparişler, stok girişi, raporlar ("Ofis" grubu üzerinden yetkiler)
- Yönetici: her şey (süper kullanıcı)
- Bayi: yalnızca tasarım stüdyosu ve kendi siparişleri (bağlı müşteri üzerinden)
"""

from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.views import LoginView
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.contrib.auth.models import Group, Permission
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .arama import ayni_ad
from .models import Asama, HesapAyari, Musteri, Personel, hesap_bayisi, hesap_duzeltme_yetkili, hesap_istasyonu, hesap_personeli
from .yedek import sadece_yonetici

OFIS_GRUBU = "Ofis"
# Ofis hesabının yapabildikleri: (model, işlemler)
OFIS_YETKILERI = {
    "siparis": "add change view",
    "musteri": "add change view",
    "hamderigirisi": "add change view",
    "tedarikci": "add change view",
    "deriduzeltme": "add view",
    "derisatisi": "add view",  # stoktan deri satışı
    "fasonisi": "add change view",
    "malzeme": "add change view",
    "malzemehareketi": "add view",
    "uretimlotu": "view",
    "islemkaydi": "view",
    "derituru": "view",
    "halituru": "view",
    "katalogmodeli": "add view",  # müşteri fotoğrafını katalog modeline ekleme
}
TURLER = [("tablet", "İstasyon tableti"), ("ofis", "Ofis"), ("yonetici", "Yönetici"), ("bayi", "Bayi")]
TUR_ACIKLAMA = {
    "tablet": "İstasyon ekranı, QR okutma, işlem başlatma/bitirme. Sipariş ve rapor göremez.",
    "ofis": "Sipariş girme, stok/malzeme girişi, raporlar. Hesap ve yedek işlerine giremez.",
    "yonetici": "Her şey: hesaplar, yedek, deneme kayıtlarını silme, ayarlar.",
    "bayi": "Yalnızca tasarım stüdyosu: halısını tasarlayıp gönderir, kendi siparişlerinin aşamalarını görür.",
}


def ofis_grubu():
    """'Ofis' grubunu oluşturur ve yetkilerini günceller (her çağrıda eksik yetki tamamlanır)."""
    grup, _ = Group.objects.get_or_create(name=OFIS_GRUBU)
    kodlar = [f"{islem}_{model}" for model, islemler in OFIS_YETKILERI.items() for islem in islemler.split()]
    grup.permissions.set(Permission.objects.filter(content_type__app_label="uretim", codename__in=kodlar))
    return grup


def hesap_turu(kullanici):
    if kullanici.is_superuser:
        return "yonetici"
    if kullanici.is_staff:
        return "ofis"
    return "bayi" if hesap_bayisi(kullanici) else "tablet"


class HesapFormu(forms.Form):
    kullanici_adi = forms.RegexField(
        label="Kullanıcı adı", max_length=150, regex=r"^[\w.@+-]+$",
        error_messages={"invalid": "Yalnızca harf, rakam ve - _ . kullanın (boşluk olmaz)."},
        widget=forms.TextInput(attrs={"autocapitalize": "none", "autocomplete": "off"}),
        help_text="Örn: lazer1-tablet, ofis-ayse",
    )
    tur = forms.ChoiceField(label="Hesap türü", choices=TURLER, widget=forms.RadioSelect, initial="tablet")
    sifre = forms.CharField(label="Şifre", required=False, min_length=6,
                            widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    sifre_tekrar = forms.CharField(label="Şifre (tekrar)", required=False,
                                   widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    istasyon = forms.ModelChoiceField(
        queryset=Asama.objects.filter(aktif=True), label="Bu tablet hangi istasyonda?", required=False,
        empty_label="— Seçilmedi (tablet istediği istasyonu açar) —",
        help_text="Seçilirse tablet açılınca doğrudan bu istasyonun ekranı gelir.",
    )
    personel = forms.ModelChoiceField(
        queryset=Personel.objects.filter(aktif=True), label="Bu hesap kimin? (kişisel telefon)", required=False,
        empty_label="— Ortak tablet (ad ve PIN sorulur) —",
        help_text="Ustanın kendi telefonundaki hesap: işler bu kişiye yazılır, başlatırken / bitirirken ad ve PIN sorulmaz.",
    )
    bayi = forms.ModelChoiceField(
        queryset=Musteri.objects.all(), label="Hangi bayi?", required=False, empty_label="— Müşteri seçin —",
        help_text="Bayinin siparişleri bu müşteri adına açılır.",
    )
    yeni_bayi = forms.CharField(label="veya yeni bayi adı", required=False, max_length=120)
    duzeltme_yetkisi = forms.BooleanField(
        label="Düzeltme yetkisi (lazer tableti)", required=False,
        help_text="Lazer / Nakış / Kaplama'da yanlış Başla-Bitti'yi geri alır, çift işi ve çift siparişi iptal eder.")
    aktif = forms.BooleanField(label="Hesap açık (kapatılırsa giriş yapamaz)", required=False, initial=True)

    def __init__(self, *args, kullanici=None, **kwargs):
        self.kullanici = kullanici
        super().__init__(*args, **kwargs)
        if kullanici is None:
            self.fields["sifre"].required = True
            self.fields["sifre_tekrar"].required = True
        else:
            self.fields["sifre"].help_text = "Değiştirmek istemiyorsanız boş bırakın."

    def clean_kullanici_adi(self):
        ad = self.cleaned_data["kullanici_adi"]
        varolan = get_user_model().objects.filter(username__iexact=ad)
        if self.kullanici is not None:
            varolan = varolan.exclude(pk=self.kullanici.pk)
        if varolan.exists():
            raise forms.ValidationError("Bu kullanıcı adı zaten var.")
        return ad

    def clean(self):
        veri = super().clean()
        if veri.get("sifre") != veri.get("sifre_tekrar"):
            self.add_error("sifre_tekrar", "İki şifre aynı değil.")
        if veri.get("tur") == "bayi" and not veri.get("bayi") and not (veri.get("yeni_bayi") or "").strip():
            self.add_error("bayi", "Bayi hesabı için müşteriyi seçin ya da yeni bayi adı yazın.")
        return veri

    def kaydet(self, istekte_bulunan):
        v = self.cleaned_data
        kullanici = self.kullanici or get_user_model()(username=v["kullanici_adi"])
        kullanici.username = v["kullanici_adi"]
        kendisi = kullanici.pk == istekte_bulunan.pk
        # Yönetici kendi hesabını kapatamaz ya da yetkisini düşüremez (kilitlenmesin).
        tur = "yonetici" if kendisi else v["tur"]
        kullanici.is_active = True if kendisi else v["aktif"]
        kullanici.is_superuser = tur == "yonetici"
        kullanici.is_staff = tur in ("ofis", "yonetici")
        if v.get("sifre"):
            kullanici.set_password(v["sifre"])
        kullanici.save()
        kullanici.user_permissions.clear()
        kullanici.groups.set([ofis_grubu()] if tur == "ofis" else [])
        bayi = None
        if tur == "bayi":
            yeni = (v.get("yeni_bayi") or "").strip()
            bayi = (ayni_ad(Musteri.objects.all(), yeni) or Musteri.objects.create(ad=yeni)) if yeni else v["bayi"]
        HesapAyari.objects.update_or_create(
            kullanici=kullanici, defaults={"istasyon": v.get("istasyon") if tur == "tablet" else None, "musteri": bayi,
                                           "personel": v.get("personel") if tur == "tablet" else None,
                                           "duzeltme_yetkisi": bool(v.get("duzeltme_yetkisi")) and tur == "tablet"}
        )
        return kullanici


@sadece_yonetici
def hesap_listesi(request):
    hesaplar = get_user_model().objects.order_by("-is_superuser", "-is_staff", "username")
    satirlar = [{"k": k, "tur": dict(TURLER)[hesap_turu(k)], "istasyon": hesap_istasyonu(k), "bayi": hesap_bayisi(k),
                 "personel": hesap_personeli(k)}
                 for k in hesaplar]
    return render(request, "uretim/hesap_listesi.html", {"satirlar": satirlar})


@sadece_yonetici
def hesap_formu(request, pk=None):
    kullanici = get_object_or_404(get_user_model(), pk=pk) if pk else None
    baslangic = {"tur": "tablet", "aktif": True}
    if kullanici:
        baslangic = {"kullanici_adi": kullanici.username, "tur": hesap_turu(kullanici), "aktif": kullanici.is_active,
                     "istasyon": hesap_istasyonu(kullanici), "bayi": hesap_bayisi(kullanici),
                     "personel": hesap_personeli(kullanici),
                     "duzeltme_yetkisi": hesap_duzeltme_yetkili(kullanici) and not kullanici.is_superuser}
    form = HesapFormu(request.POST or None, kullanici=kullanici, initial=baslangic)
    if request.method == "POST" and form.is_valid():
        k = form.kaydet(request.user)
        messages.success(request, f"“{k.username}” hesabı kaydedildi ({dict(TURLER)[hesap_turu(k)]}).")
        return redirect("hesap_listesi")
    return render(request, "uretim/hesap_formu.html", {
        "form": form, "kullanici": kullanici, "aciklamalar": TUR_ACIKLAMA,
    })


class GirisFormu(AuthenticationForm):
    """Kullanıcı adı olduğu gibi tutmazsa Türkçe harfsiz küçük hâli de denenir (bayi 'İzmir.Hali' yazsa da girer)."""

    def clean(self):
        try:
            return super().clean()
        except ValidationError:
            from .bayi_views import kullanici_adi_duzelt
            ad = self.cleaned_data.get("username") or ""
            duz = kullanici_adi_duzelt(ad)
            if not duz or duz == ad or not self.cleaned_data.get("password"):
                raise
            self.cleaned_data["username"] = duz
            return super().clean()


class GirisView(LoginView):
    """İstasyonu belirlenmiş tablet giriş yapınca doğrudan o istasyonun ekranına gider."""

    # Girişten sonra herkes kendi ana sayfasını görür (2026-12-02, kullanıcı); yalnız okutulan QR / davet / müşteri
    # bağlantısıyla gelindiyse o sayfa açılır.
    NEXT_IZINLI = ("/q/", "/davet/", "/gor/", "/v/")
    extra_context = {"giris_sayfasi": True}
    form_class = GirisFormu

    def get_context_data(self, **kwargs):
        from .bayi_views import atolye_whatsapp
        return {**super().get_context_data(**kwargs), "atolye_whatsapp": atolye_whatsapp()}

    def get_redirect_url(self):
        adres = super().get_redirect_url()
        return adres if adres and adres.startswith(self.NEXT_IZINLI) else ""

    def get_default_redirect_url(self):
        if hesap_bayisi(self.request.user) is not None:
            return reverse("bayi_ana")
        istasyon = hesap_istasyonu(self.request.user)
        if istasyon is not None:
            return reverse("istasyon_ekrani", args=[istasyon.pk])
        return super().get_default_redirect_url()
