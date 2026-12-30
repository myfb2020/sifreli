"""📣 Bayilere duyuru (2026-12-22, fuar güncellemesi 3. adım).

Ofis bir duyuru yazar (başlık, yazı, düğme, isteğe bağlı PDF ve resim) → bütün bayilere: atölyeden mesaj (Mesajlarım),
telefon bildirimi, ana sayfada bant (son güne kadar). Ofise bayi bayi WhatsApp bağlantıları + PDF'i paylaş düğmesi.
PDF girişsiz bağlantıyla da açılır (WhatsApp'ta uygulaması olmayan bayi için).
"""
import datetime

from django import forms
from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from .models import Duyuru, Musteri, SiparisMesaji
from .views import sadece_ofis

GUN = 20


class DuyuruForm(forms.ModelForm):
    class Meta:
        model = Duyuru
        fields = ["baslik", "metin", "baglanti", "dosya", "resim", "bitis"]
        widgets = {"metin": forms.Textarea(attrs={"rows": 6}),
                   "bitis": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def clean_bitis(self):
        bitis = self.cleaned_data.get("bitis")
        if bitis and bitis < timezone.localdate():
            raise forms.ValidationError("Son gün geçmiş bir tarih olamaz; bant hiç görünmez.")
        return bitis


def dugme_adresi(duyuru):
    return {"paketler": reverse("bayi_paketler"), "toplu": reverse("bayi_toplu_yeni"),
            "siparis": reverse("bayi_siparis")}.get(duyuru.baglanti, "")


def bayiler():
    return Musteri.objects.filter(bayi_hesaplari__kullanici__is_active=True).distinct().order_by("ad")


def tam_metin(request, duyuru):
    """Mesajda ve WhatsApp'ta giden yazı."""
    satirlar = [f"📣 {duyuru.baslik}", duyuru.metin.strip()]
    adres = dugme_adresi(duyuru)
    if adres:
        satirlar.append(f"{duyuru.get_baglanti_display()}: {request.build_absolute_uri(adres)}")
    if duyuru.dosya:
        satirlar.append("📄 Broşür (PDF): " + request.build_absolute_uri(reverse("duyuru_dosyasi", args=[duyuru.anahtar])))
    return "\n".join(s for s in satirlar if s)


@sadece_ofis
def duyurular(request):
    from .bayi_views import bayiye_bildir, metin_kisalt

    form = DuyuruForm(request.POST or None, request.FILES or None,
                      initial={"bitis": timezone.localdate() + datetime.timedelta(days=GUN)})
    if request.method == "POST" and form.is_valid():
        duyuru = form.save(commit=False)
        duyuru.olusturan = request.user
        duyuru.save()
        metin = tam_metin(request, duyuru)
        liste = list(bayiler())
        for musteri in liste:
            SiparisMesaji.objects.create(musteri=musteri, siparis=None, yazan=request.user, bayiden=False,
                                         metin=metin_kisalt(metin))
            bayiye_bildir(musteri, f"📣 {duyuru.baslik}", duyuru.metin.strip()[:120], reverse("bayi_ana"))
        duyuru.gonderilen = len(liste)
        duyuru.save(update_fields=["gonderilen"])
        messages.success(request, f"Duyuru {len(liste)} bayiye gönderildi (mesaj + bildirim + ana sayfada bant). "
                                  "WhatsApp'tan da göndermek için aşağıdaki listeyi kullanın.")
        return redirect("duyuru_detay", pk=duyuru.pk)
    return render(request, "uretim/duyurular.html", {"form": form, "duyurular": Duyuru.objects.all()[:30],
                                                     "bayi_sayisi": bayiler().count()})


@sadece_ofis
def duyuru_detay(request, pk):
    from .bayi_views import _whatsapp

    duyuru = get_object_or_404(Duyuru, pk=pk)
    metin = tam_metin(request, duyuru)
    satirlar = [{"musteri": m, "wa": _whatsapp(m.telefon, metin), "telefon": m.telefon} for m in bayiler()]
    return render(request, "uretim/duyuru_detay.html", {
        "duyuru": duyuru, "metin": metin, "satirlar": satirlar, "genel_wa": _whatsapp("", metin),
        "pdf_adres": request.build_absolute_uri(reverse("duyuru_dosyasi", args=[duyuru.anahtar])) if duyuru.dosya else ""})


def duyuru_dosyasi(request, anahtar):
    """Girişsiz: duyurunun PDF'i (WhatsApp'ta tıklanınca açılır)."""
    duyuru = get_object_or_404(Duyuru, anahtar=anahtar)
    if not duyuru.dosya:
        raise Http404
    try:
        dosya = duyuru.dosya.open("rb")
    except FileNotFoundError:
        raise Http404
    yanit = FileResponse(dosya, content_type="application/pdf")
    yanit["Content-Disposition"] = f'inline; filename="Bienna_Fur_{duyuru.pk}.pdf"'
    yanit["Cache-Control"] = "public, max-age=3600"
    return yanit


def bayi_bandi(musteri):
    """Bayi ana sayfasındaki bant: son geçerli duyuru."""
    if musteri is None:
        return None
    d = Duyuru.objects.filter(bitis__gte=timezone.localdate()).first()
    if d is None:
        return None
    return {"d": d, "adres": dugme_adresi(d)}
