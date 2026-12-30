"""📨 Müşteri → bayi isteği (2026-12-03, kullanıcı). Sohbet yok.

Müşteri bayinin girişsiz vitrininden (/v/…) ya da "Odamda gör" sayfasından (/gor/…) "Bayime gönder" der:
beğendiği halıyı (model / tasarım) ya da kendi halı fotoğrafını (≤3) not ve ölçüyle gönderir. Ad ve telefon isteğe
bağlı (KVKK notu). İstek bayinin "Müşteri istekleri" listesine düşer, bayinin telefonuna bildirim gider. Bayi
"Siparişe çevir" (model sayfası ya da fotoğrafla sipariş dolu açılır), "WhatsApp'tan yaz" ya da "Sil" der.
Günlük sınır (bayi başına ve gönderen başına), 30 gün sonra kendiliğinden silinir (`kvkk.imha`).
"""

import hashlib
import re
from datetime import timedelta
from urllib.parse import urlencode

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import fotograf
from .forms import CokluResimAlani
from .models import KatalogModeli, MusteriIstegi, MusteriIstekFotografi, hesap_bayisi

TELEFON = re.compile(r"^[\d\s+()\-.]{7,20}$")


class MusteriIstekForm(forms.Form):
    SECIMLER = [("hali", "Bu halıyı istiyorum"), ("foto", "Kendi halı fotoğrafımı göndereceğim")]
    secim = forms.ChoiceField(choices=SECIMLER, widget=forms.RadioSelect, initial="hali")
    fotograflar = CokluResimAlani(label="📷 Halı fotoğrafı (en çok 3)", required=False)
    en = forms.IntegerField(label="En (cm)", required=False, min_value=30, max_value=1500)
    boy = forms.IntegerField(label="Boy (cm)", required=False, min_value=30, max_value=1500)
    notlar = forms.CharField(label="Notunuz (isteğe bağlı)", required=False, max_length=300,
                             widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Ör. salon için, krem tonlarında olsun"}))
    ad = forms.CharField(label="Adınız (isteğe bağlı)", required=False, max_length=60)
    telefon = forms.CharField(label="Telefonunuz (isteğe bağlı)", required=False, max_length=20,
                              widget=forms.TextInput(attrs={"inputmode": "tel", "autocomplete": "tel"}))
    web = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))  # tuzak

    def __init__(self, *args, hali_var=True, **kwargs):
        super().__init__(*args, **kwargs)
        if not hali_var:
            self.fields["secim"].choices = self.SECIMLER[1:]
            self.fields["secim"].initial = "foto"

    def clean_telefon(self):
        t = (self.cleaned_data.get("telefon") or "").strip()
        if t and not TELEFON.match(t):
            raise ValidationError("Telefonu rakamlarla yazın (ör. 0532 123 45 67).")
        return t

    def clean(self):
        v = super().clean()
        if v.get("web"):
            raise ValidationError("Gönderilemedi.")
        dosyalar = v.get("fotograflar") or []
        if v.get("secim") == "foto" and not dosyalar:
            self.add_error("fotograflar", "Halının fotoğrafını ekleyin.")
        elif len(dosyalar) > MusteriIstekFotografi.EN_COK:
            self.add_error("fotograflar", f"En çok {MusteriIstekFotografi.EN_COK} fotoğraf ekleyebilirsiniz.")
        else:
            try:
                v["foto_icerik"] = [fotograf.kucult(d) for d in dosyalar]
            except fotograf.FotografHatasi as hata:
                self.add_error("fotograflar", str(hata))
        return v


def _kaynak_ozeti(request, bayi):
    ip = (request.META.get("HTTP_X_FORWARDED_FOR") or request.META.get("REMOTE_ADDR") or "").split(",")[0].strip()
    ham = f"{ip}|{timezone.localdate()}|{bayi.pk}|{settings.SECRET_KEY}"
    return hashlib.sha256(ham.encode()).hexdigest()[:16]  # IP saklanmaz; yalnız bugünkü sınır için özet


def _istek_sayfasi(request, bayi, hali, geri):
    """hali: {'tur': 'model'|'tasarim', 'kod', 'baslik', 'en', 'boy', 'resim' (adres), 'icerik' (tasarımın resmi)} ya da None."""
    form = MusteriIstekForm(request.POST or None, request.FILES or None, hali_var=hali is not None,
                            initial={"en": hali.get("en") if hali else None, "boy": hali.get("boy") if hali else None})
    if request.method == "POST" and form.is_valid():
        gun = timezone.now() - timedelta(days=1)
        ozet = _kaynak_ozeti(request, bayi)
        if (MusteriIstegi.objects.filter(musteri=bayi, zaman__gte=gun).count() >= MusteriIstegi.GUNLUK_BAYI
                or MusteriIstegi.objects.filter(kaynak_ozet=ozet, zaman__gte=gun).count() >= MusteriIstegi.GUNLUK_KAYNAK):
            form.add_error(None, "Bugün çok istek gönderildi. Lütfen bayinize doğrudan yazın.")
        else:
            v = form.cleaned_data
            secilen = hali if v["secim"] == "hali" and hali else None
            istek = MusteriIstegi.objects.create(
                musteri=bayi, tur=secilen["tur"] if secilen else "foto",
                model_kod=(secilen or {}).get("kod", "") if secilen and secilen["tur"] == "model" else "",
                baslik=((secilen or {}).get("baslik") or "")[:120], en=v.get("en"), boy=v.get("boy"),
                notlar=(v.get("notlar") or "").strip(), ad=(v.get("ad") or "").strip(), telefon=v.get("telefon") or "",
                kaynak_ozet=ozet)
            icerikler = list(v.get("foto_icerik") or [])
            if secilen and secilen.get("icerik"):
                try:
                    icerikler.insert(0, secilen["icerik"]())
                except Exception:  # tasarım resmi çizilemezse istek yine gider
                    pass
            for icerik in icerikler[:MusteriIstekFotografi.EN_COK + 1]:
                f = MusteriIstekFotografi(istek=istek)
                f.resim.save("istek.jpg", ContentFile(icerik), save=True)
            from .bayi_views import bayiye_bildir
            ne = istek.baslik or istek.model_kod or "kendi fotoğrafı"
            bayiye_bildir(bayi, "📨 Müşteri isteği", f"{istek.ad or 'Bir müşteri'}: {ne}" + (f" · {istek.notlar[:60]}" if istek.notlar else ""),
                          reverse("musteri_istekleri"))
            return render(request, "uretim/musteri_istek.html", {"bayi": bayi, "tamam": True, "geri": geri})
    return render(request, "uretim/musteri_istek.html", {"bayi": bayi, "form": form, "hali": hali, "geri": geri,
                                                         "saklama": MusteriIstegi.SAKLAMA_GUN})


def vitrin_istek(request, anahtar):
    """Girişsiz vitrinden: ?kod=MODEL ile o halı, kodsuz yalnız kendi fotoğrafı."""
    from .showroom_views import _vitrin_bayisi
    bayi = _vitrin_bayisi(anahtar)
    kod = (request.GET.get("kod") or request.POST.get("kod") or "").upper()[:20]
    hali = None
    m = KatalogModeli.objects.filter(kod=kod, aktif=True, bayiye_acik=True).first() if kod else None
    if m:
        hali = {"tur": "model", "kod": m.kod, "baslik": f"{m.gorunen_ad} ({m.kod})",
                "resim": reverse("acik_vitrin_resim", args=[anahtar, m.kod])}
    return _istek_sayfasi(request, bayi, hali, reverse("acik_vitrin", args=[anahtar]))


def gor_istek(request, anahtar):
    """'Odamda gör' sayfasından: bağlantıdaki halı (katalog modeli ya da bayinin tasarımı)."""
    from .ar_views import _baglanti, kaynak
    b = _baglanti(anahtar)
    bayi = hesap_bayisi(b.olusturan) if b.olusturan else None
    if bayi is None or not b.gecerli:
        raise Http404
    k = kaynak(b, resimli=False)
    hali = {"tur": "tasarim" if b.tur == "tasarim" else "model", "kod": b.kod, "baslik": k["baslik"],
            "en": int(k["en"]), "boy": int(k["boy"]), "resim": reverse("gor_resim", args=[b.anahtar])}
    if b.tur == "tasarim":
        hali["icerik"] = lambda: kaynak(b)["yuzey"]
    return _istek_sayfasi(request, bayi, hali, reverse("gor_sayfa", args=[b.anahtar]))


# --- Bayi tarafı -----------------------------------------------------------------------------------------------


@login_required
def musteri_istekleri(request):
    from .bayi_views import _bayi
    from .showroom_views import _whatsapp
    bayi = _bayi(request)
    istekler = list(MusteriIstegi.objects.filter(musteri=bayi).select_related("siparis").prefetch_related("fotograflar"))
    modeller = {m.kod: m for m in KatalogModeli.objects.filter(kod__in=[i.model_kod for i in istekler if i.model_kod])}
    for i in istekler:
        i.model = modeller.get(i.model_kod)
        i.wa = _whatsapp(i.telefon, f"Merhaba{(' ' + i.ad) if i.ad else ''}, {bayi.ad} olarak halı isteğiniz için yazıyorum.") if i.telefon else ""
        if i.model and i.model.bayiye_acik and i.model.aktif:
            q = {"model": i.model.kod, "istek": i.pk}
            if i.en and i.boy:
                q.update(en=i.en, boy=i.boy)
            i.siparis_adresi = f"{reverse('bayi_siparis')}?{urlencode(q)}"
        else:
            i.siparis_adresi = f"{reverse('bayi_foto_siparis')}?istek={i.pk}"
    if not request.bayi_gozu:
        MusteriIstegi.objects.filter(musteri=bayi, okundu=False).update(okundu=True)
    return render(request, "uretim/musteri_istekleri.html", {"istekler": istekler, "saklama": MusteriIstegi.SAKLAMA_GUN})


@require_POST
@login_required
def musteri_istek_sil(request, pk):
    from .bayi_views import _bayi
    istek = get_object_or_404(MusteriIstegi, pk=pk, musteri=_bayi(request))
    for f in istek.fotograflar.all():
        f.resim.delete(save=False)
    istek.delete()
    messages.success(request, "İstek silindi.")
    return redirect("musteri_istekleri")


def bayinin_istegi(request, bayi):
    """?istek=pk bu bayinin isteğiyse onu döndürür (sipariş formunu doldurmak için)."""
    pk = request.GET.get("istek") or request.POST.get("istek")
    if not (pk or "").isdigit():
        return None
    return MusteriIstegi.objects.filter(pk=pk, musteri=bayi).prefetch_related("fotograflar").first()


def cevrildi(istek, siparis):
    """İstek siparişe çevrildi: listede '✓ SP-… verildi' yazar, ikinci kez çevrilmez (2026-12-30)."""
    if istek is not None:
        istek.siparis = siparis
        istek.save(update_fields=["siparis"])


def istek_notu(istek):
    kim = " · ".join(x for x in (istek.ad, istek.telefon) if x)
    return f"Müşteri isteği{f' ({kim})' if kim else ''}: {istek.notlar or istek.baslik or istek.model_kod or 'fotoğraftaki gibi'}"
