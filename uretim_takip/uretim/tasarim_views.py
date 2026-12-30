"""Tasarım stüdyosu: bayi halısını katalogdaki yapıya göre tasarlar ve gönderir.

Gönderilen tasarım "Onay bekliyor" durumunda bir sipariş olur; ofis siparişin sayfasından onaylar ya da reddeder.
"""

import re
from datetime import timedelta
from decimal import Decimal

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Prefetch
from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import hali_gorsel, parcali, parcali_gorsel, servisler
from . import tasarim_cizim as cizim
from .forms import HaliTuruAlani
from .models import HaliTuru, KatalogModeli, LazerDeseni, Siparis, SiparisKalemi, Tasarim, UretimLotu


def _desen_kodlari():
    return set(LazerDeseni.objects.filter(aktif=True).values_list("kod", flat=True)) & set(hali_gorsel.desen_bilgisi())


def _temizle(veri):
    return cizim.temizle(veri, _desen_kodlari())


def parcali_mi(veri):
    return (veri or {}).get("tip") == "parcali"


def tasarim_temizle(veri):
    """Kayıtlı tasarım değerleri: parçalı ya da klasik stüdyo."""
    return parcali.temizle(veri, _desen_kodlari()) if parcali_mi(veri) else _temizle(veri)


def tasarim_ozet(veri):
    v = tasarim_temizle(veri)
    return parcali.ozet(v) if parcali_mi(v) else cizim.ozet(v)


def _bayi_gerekli(request):
    """Stüdyo: bayi hesabı (eski düzen) ya da yönetici (önizleme; bayi yoksa gönderemez)."""
    if getattr(request, "bayi", None) is None:
        if request.user.is_superuser:
            return None
        raise PermissionDenied("Bu sayfa bayi hesapları içindir.")
    return request.bayi


def _tasarim_erisim(request, pk):
    """Bayi yalnızca kendi tasarımını, diğer hesaplar hepsini görür."""
    tasarim = get_object_or_404(Tasarim.objects.select_related("musteri", "siparis"), pk=pk)
    if getattr(request, "bayi", None) is not None and tasarim.musteri_id != request.bayi.pk:
        raise PermissionDenied
    return tasarim


ONIZLEME_SINIR = 4000  # diskte en çok bu kadar hazır önizleme tutulur (Fikir ver resimleri önceden hazırlanır)
ONIZLEME_SURUM = 16  # çizim değişince artır: eski hazır resimler kullanılmaz


DESEN_SINIR = 12000  # desen kutuları ayrı klasörde (2026-12-18, 11. iş: gece önceden hazırlanır, önizlemeleri itmesin)


def _hazir_onizleme(veri, boyut, ciz, alt="", sinir=None):
    """Aynı tasarım + boyut ikinci kez istenirse yeniden çizilmez (çizim pahalı): medya/onizleme[/alt]."""
    import hashlib
    import json
    import os
    anahtar = hashlib.sha1(json.dumps([ONIZLEME_SURUM, boyut, veri], sort_keys=True, default=str).encode()).hexdigest()
    from pathlib import Path

    klasor = Path(settings.MEDIA_ROOT) / "onizleme"
    if alt:
        klasor = klasor / alt
    yol = klasor / f"{anahtar}.jpg"
    try:
        if yol.exists():
            os.utime(yol)
            return yol.read_bytes()
        icerik = ciz()
        klasor.mkdir(parents=True, exist_ok=True)
        yol.write_bytes(icerik)
        # eskileri silmek bütün klasörü taramayı gerektirir: her yazışta değil, ortalama 25'te bir (gece binlerce
        # desen kutusu yazılıyor; 2026-12-18)
        import random
        if random.random() < 0.04:
            dosyalar = sorted(klasor.glob("*.jpg"), key=lambda d: d.stat().st_mtime)
            for eski in dosyalar[:-(sinir or ONIZLEME_SINIR)]:
                eski.unlink(missing_ok=True)
        return icerik
    except OSError:
        return ciz()


def _jpeg(veri, boyut):
    from . import filigran  # 2026-12-21: gösterilen tasarım resmine ortada yarı saydam logo

    ciz = (lambda: parcali_gorsel.jpeg(veri, boyut)) if parcali_mi(veri) else (lambda: hali_gorsel.jpeg(veri, boyut))
    icerik = _hazir_onizleme({**veri, "_f": filigran.SURUM}, boyut, lambda: filigran.jpeg(ciz()))
    yanit = HttpResponse(icerik, content_type="image/jpeg")
    yanit["Cache-Control"] = "private, max-age=86400"
    return yanit


def _boyut(request, varsayilan=900):
    try:
        return min(max(int(request.GET.get("b", varsayilan)) // 20 * 20, 120), 1200)  # 20'lik adım: hazır resim tutsun
    except ValueError:
        return varsayilan


class GonderForm(forms.Form):
    adet = forms.IntegerField(label="Adet", min_value=1, max_value=999, initial=1)
    notlar = forms.CharField(label="Not (isteğe bağlı)", required=False, max_length=1000,
                             widget=forms.Textarea(attrs={"rows": 2}))


def ek_olculer(post):
    """Bayinin 5. adımda eklediği başka ölçüler: [(en, boy, adet)] ya da hata metni (str)."""
    satirlar = []
    for en, boy, adet in zip(post.getlist("ek_en"), post.getlist("ek_boy"), post.getlist("ek_adet")):
        if not (en or boy):
            continue
        try:
            en, boy = Decimal(str(en).replace(",", ".")), Decimal(str(boy).replace(",", "."))
            adet = int(adet or 1)
        except (ValueError, ArithmeticError):
            return "Ek ölçüleri sayı olarak yazın."
        if not (en.is_finite() and boy.is_finite() and 60 <= en <= 400 and 60 <= boy <= 600):
            return "Ek ölçülerde en 60–400 cm, boy 60–600 cm arası olmalı."
        if not 1 <= adet <= 999:
            return "Ek ölçülerde adet 1–999 arası olmalı."
        satirlar.append((en.quantize(Decimal("0.1")), boy.quantize(Decimal("0.1")), adet))
    if len(satirlar) > 10:
        return "En çok 10 ek ölçü eklenebilir."
    return satirlar


@transaction.atomic
def tasarim_gonder(*, bayi, kullanici, veri, adet, istenen_tarih=None, notlar="", ek=()):
    """Bayinin tasarımı: 'Onay bekliyor' durumunda sipariş + tasarım kaydı. ek: aynı tasarımın başka ölçüleri
    [(en, boy, adet)] — sipariş ölçü satırları olur, onaylanınca hepsi tek iş emrinde üretime girer."""
    teslim = istenen_tarih or timezone.localdate() + timedelta(days=21)
    if parcali_mi(veri):
        desen_kodu = parcali.ana_desen(veri)
        olcu = f"Ø{veri['cap']:g} cm" if veri["duzen"] == "yuvarlak" else f"{veri['en']:g}×{veri['boy']:g} cm"
        if veri.get("sekil") == "oval":  # 2026-12-30: şekil yazıyla da geçer (kare / dikdörtgen kesilmesin)
            olcu = f"yuvarlak Ø{veri['en']:g} cm" if veri["en"] == veri["boy"] else f"oval {olcu}"
        katalog = veri.get("katalog", "")
        urun = (f"Suni deri halı {katalog} {olcu}" if veri.get("aynen") else
                f"Suni deri halı {olcu}" + (f" ({katalog} esinli)" if katalog else ""))
        m2 = parcali.alan_m2(veri)
    else:
        desen_kodu = veri["dis_desen"] or veri["ic_desen"]
        urun = f"Bayi tasarımı {veri['en']:g}×{veri['boy']:g} cm" + (f" ({veri['katalog']} esinli)" if veri["katalog"] else "")
        m2, katalog = cizim.alan_m2(veri), veri["katalog"]
    siparis = Siparis.objects.create(
        musteri=bayi, durum="onay", urun=urun, adet=adet,
        toplam_m2=Decimal(str(m2)) * adet, teslim_tarihi=teslim,
        lazer_deseni=LazerDeseni.objects.filter(kod=desen_kodu).first() if desen_kodu else None, notlar=notlar,
        katalog_modeli=KatalogModeli.objects.filter(kod=katalog).first() if katalog else None,
    )
    if ek:
        ana_en = veri["cap"] if veri.get("duzen") == "yuvarlak" else veri["en"]
        ana_boy = veri["cap"] if veri.get("duzen") == "yuvarlak" else veri["boy"]
        satirlar = [(Decimal(str(ana_en)), Decimal(str(ana_boy)), adet), *ek]
        oran = Decimal(str(m2)) / (Decimal(str(ana_en)) * Decimal(str(ana_boy)) / 10000)  # oval / yuvarlak alan payı
        for sira, (en, boy, n) in enumerate(satirlar, 1):
            SiparisKalemi.objects.create(siparis=siparis, sira=sira, en_cm=en, boy_cm=boy, adet=n)
        adet = sum(n for _, _, n in satirlar)
        siparis.adet = adet
        siparis.toplam_m2 = (sum((en * boy * n / 10000 for en, boy, n in satirlar), Decimal(0)) * oran).quantize(
            Decimal("0.01"))
        siparis.urun = siparis.urun.replace(olcu, siparis.olcu_metni) if parcali_mi(veri) else siparis.urun
        siparis.save(update_fields=["adet", "toplam_m2", "urun"])
    tasarim = Tasarim.objects.create(musteri=bayi, kullanici=kullanici, veri=veri, adet=adet, istenen_tarih=istenen_tarih,
                                     notlar=notlar, siparis=siparis)
    from . import bildirim
    bildirim.yeni_bayi_siparisi(siparis)
    return tasarim


def _ilk_aktif_hazir():
    pasifler = set(KatalogModeli.objects.filter(aktif=False).values_list("kod", flat=True))
    return next((k for k, _, _ in cizim.HAZIRLAR if k not in pasifler and not k.startswith("SD-")), cizim.HAZIRLAR[0][0])


@login_required
def studyo(request):
    from django.conf import settings

    if not getattr(settings, "STUDYO_BAYIYE_ACIK", False):  # 2026-12-30: eski kürk stüdyosu kapalı (menüde yoktu, sipariş de gönderemiyordu);
        return redirect("parcali_studyo")  # eski kayıtların resmi ve lazer dosyası çalışır
    bayi = _bayi_gerekli(request)
    form = GonderForm(request.POST or None)
    if request.method == "POST" and bayi is None:
        messages.error(request, "Yönetici önizlemesi: tasarım buradan gönderilemez.")
        return redirect(request.path)
    if request.method == "POST":
        veri = _temizle(request.POST)
        if form.is_valid():
            tasarim = tasarim_gonder(bayi=bayi, kullanici=request.user, veri=veri, **form.cleaned_data)
            messages.success(request, f"Tasarımınız gönderildi ({tasarim.siparis.siparis_no}). "
                                      "Onaylanınca üretime alınacak; durumunu bu sayfadan izleyebilirsiniz.")
            return redirect("bayi_ana")
    else:
        kaynak = Tasarim.objects.filter(pk=request.GET.get("kaynak") or 0, musteri=bayi).first()
        if kaynak and parcali_mi(kaynak.veri):
            return redirect(f"{reverse('parcali_studyo')}?kaynak={kaynak.pk}")
        if kaynak:
            veri = _temizle(kaynak.veri)
        else:
            veri = _temizle(cizim.hazir_degerler(request.GET.get("katalog") or _ilk_aktif_hazir()))
    modeller = {m.kod: m for m in KatalogModeli.objects.filter(kod__in=cizim.HAZIR)}
    hazirlar = []
    suni = veri["model"] == "suni"  # suni deri artık Parçalı tasarımda; eski suni tasarımlar açılabilsin diye kalır
    for kod, ad, _ in cizim.HAZIRLAR:
        if kod.startswith("SD-") and not suni:
            continue
        if kod in modeller and not modeller[kod].aktif:  # pasif (fotoğrafı kötü) model stüdyoda da görünmez
            continue
        deger = cizim.temizle(cizim.hazir_degerler(kod), _desen_kodlari())
        model = modeller.get(kod)
        if model and model.resim and not (hali_gorsel.VARLIK / "hazir" / f"{kod}.jpg").exists():
            resim = model.resim.url
        else:  # atölye fotoğrafı ya da (fotoğraf yoksa) programın çizdiği önizleme
            resim = reverse("tasarim_hazir_resmi", args=[kod])
        hazirlar.append({"kod": kod, "ad": ad, "resim": resim, "deger": deger})
    desenler = LazerDeseni.objects.filter(kod__in=_desen_kodlari())
    return render(request, "uretim/tasarim_studyo.html", {
        "form": form, "v": veri, "ozet": cizim.ozet(veri), "alan": cizim.alan_m2(veri), "hazirlar": hazirlar,
        "sekiller": cizim.SEKILLER, "bantlar": cizim.BANTLAR, "zeminler": cizim.ZEMINLER, "altlar": cizim.ALTLAR,
        "modeller": cizim.MODELLER if suni else cizim.MODELLER[:1], "suni_zeminler": cizim.SUNI_ZEMINLER, "biyeler": cizim.BIYELER,
        "desenler": desenler, "hazir_json": {h["kod"]: h["deger"] for h in hazirlar},
    })


@login_required
def onizleme(request):
    """Stüdyoda her değişiklikte: temizlenmiş değerler, özet ve alan (görsel ayrıca onizleme.jpg'den)."""
    veri = _temizle(request.GET)
    return JsonResponse({"ozet": cizim.ozet(veri), "alan": cizim.alan_m2(veri), "v": veri})


@login_required
def onizleme_resmi(request):
    return _jpeg(_temizle(request.GET), _boyut(request))


@login_required
def doku(request, ad):
    if ad not in dict(cizim.ZEMINLER + cizim.SUNI_ZEMINLER):
        raise Http404
    yanit = FileResponse(open(hali_gorsel.VARLIK / "doku" / f"{ad}.jpg", "rb"), content_type="image/jpeg")
    yanit["Cache-Control"] = "private, max-age=604800"
    return yanit


@login_required
def hazir_resmi(request, kod):
    yol = hali_gorsel.VARLIK / "hazir" / f"{kod}.jpg"
    if kod not in cizim.HAZIR:
        raise Http404
    if not yol.exists():
        return _jpeg(_temizle(cizim.hazir_degerler(kod)), 300)
    yanit = FileResponse(open(yol, "rb"), content_type="image/jpeg")
    yanit["Cache-Control"] = "private, max-age=604800"
    return yanit


@login_required
def desen_onizleme(request, kod):
    """Desenin halı köşesinde nasıl göründüğü (seçim düğmeleri için)."""
    yol = hali_gorsel.VARLIK / "desen_onizleme" / f"{kod}.jpg"
    if not re.fullmatch(r"[A-Z0-9-]{1,20}", kod) or not yol.exists():
        raise Http404
    from . import parcali, parcali_gorsel
    # seçili bordür malzemesi (m), zemin (z) ve biye (k) ile halı köşesinde (2026-11-30, kullanıcı: desenler siyah
    # üstüne oturmuş gibi görünüyordu)
    m, z, k = request.GET.get("m", ""), request.GET.get("z", ""), request.GET.get("k", "altin")
    if k not in parcali.KENAR_AD:
        k = "altin"
    if m in parcali.MALZEME_AD and z in parcali.MALZEME_AD:
        veri = _hazir_onizleme({"desen_ornek": kod, "m": m, "z": z, "k": k, "c": 3}, 240,
                               lambda: parcali_gorsel.desen_ornegi(kod, m, z, k), alt="desen", sinir=DESEN_SINIR)
        yanit = HttpResponse(veri, content_type="image/jpeg")
        yanit["Cache-Control"] = "private, max-age=604800"
        return yanit
    yanit = FileResponse(open(yol, "rb"), content_type="image/jpeg")
    yanit["Cache-Control"] = "private, max-age=604800"
    return yanit


@login_required
def resim(request, pk):
    tasarim = _tasarim_erisim(request, pk)
    veri = tasarim_temizle(tasarim.veri)
    model = KatalogModeli.objects.filter(kod=veri.get("katalog") or "").first() if veri.get("aynen") else None
    if model and model.resim:  # katalog modeli olduğu gibi: katalog fotoğrafı
        return FileResponse(model.resim.open("rb"), content_type="image/jpeg")
    return _jpeg(veri, _boyut(request))


def tasarim_olculeri(tasarim, veri):
    """Kesim listesi ve lazer dosyası için siparişin ölçüleri: [{kalem, ad, adet, veri, uymadi}] (2026-12-30). Tasarım bir
    ölçüyle çizilir; siparişe sonradan yazılan / eklenen ölçülerin her biri kendi en × boy'uyla hesaplanır."""
    kalemler = list(tasarim.siparis.kalemler.order_by("sira", "pk")) if tasarim.siparis_id else []
    sonuc = []
    for k in kalemler:
        if veri.get("duzen") == "yuvarlak":
            v = tasarim_temizle({**veri, "cap": float(k.en_cm)})
            uymadi = v["cap"] != float(k.en_cm) or k.en_cm != k.boy_cm
        else:
            v = tasarim_temizle({**veri, "en": float(k.en_cm), "boy": float(k.boy_cm)})
            uymadi = (v["en"], v["boy"]) != (float(k.en_cm), float(k.boy_cm))
        sonuc.append({"kalem": k.pk, "ad": f"{k.en_cm.normalize():f}x{k.boy_cm.normalize():f}", "adet": k.adet, "veri": v,
                      "uymadi": uymadi})
    return sonuc or [{"kalem": None, "ad": "", "adet": tasarim.adet, "veri": veri, "uymadi": False}]


def secili_olcu(tasarim, veri, request):
    """?olcu=<ölçü satırı>; yazılmamışsa siparişin ilk ölçüsü."""
    olculer = tasarim_olculeri(tasarim, veri)
    return next((o for o in olculer if str(o["kalem"]) == request.GET.get("olcu")), olculer[0])


@login_required
def lazer_dosyasi(request, pk, tur):
    if not request.user.is_staff:
        raise PermissionDenied
    if tur not in ("dxf", "svg"):
        raise Http404
    tasarim = _tasarim_erisim(request, pk)
    veri = tasarim_temizle(tasarim.veri)
    if parcali_mi(veri):
        satir = secili_olcu(tasarim, veri, request)
        veri = satir["veri"]
        mal = request.GET.get("malzeme") or None
        if tur != "dxf" or (mal and mal not in parcali.MALZEME_AD):
            raise Http404
        no = tasarim.siparis.siparis_no if tasarim.siparis else tasarim.no
        yanit = HttpResponse(parcali.dxf(veri, mal, no), content_type="application/dxf")
        ad = no + (f"_{satir['ad'].replace(' ', '')}" if satir["kalem"] else "") + (f"_{mal}" if mal else "")
        yanit["Content-Disposition"] = f'attachment; filename="{ad}.dxf"'
        return yanit
    if tur == "dxf":
        icerik, mime = cizim.dxf(veri, f"{tasarim.no} {tasarim.musteri}"), "application/dxf"
    else:
        icerik, mime = cizim.svg_lazer(veri), "image/svg+xml"
    yanit = HttpResponse(icerik, content_type=mime)
    yanit["Content-Disposition"] = f'attachment; filename="{tasarim.siparis.siparis_no if tasarim.siparis else tasarim.no}.{tur}"'
    return yanit


# --- Ofis: sipariş sayfasından onay / ret ---------------------------------------


class OnayForm(forms.Form):
    hali_turu = HaliTuruAlani(queryset=HaliTuru.objects.filter(aktif=True), label="Halı türü",
                              empty_label="— Halı türü seçin —", help_text="İş bu türün istasyonlarından geçer.")
    teslim_tarihi = forms.DateField(label="Teslim tarihi", widget=forms.DateInput(attrs={"type": "date"},
                                                                                 format="%Y-%m-%d"))
    # 💰 2026-12-17: tutar yazılırsa bayiye sipariş formu gider ve ödeme beklenir; 'Ödemesiz onayla' da olur
    tutar = forms.DecimalField(label="Tutar", required=False, min_value=0, max_digits=12, decimal_places=2,
                               widget=forms.NumberInput(attrs={"step": "0.01", "inputmode": "decimal"}),
                               help_text="Aşağıda m² fiyatı yazılırsa kendiliğinden hesaplanır.")
    para_birimi = forms.ChoiceField(label="Para birimi", choices=Siparis.PARA_BIRIMLERI, initial="USD", required=False)
    on_odeme = forms.DecimalField(label="İstenen ön ödeme (isteğe bağlı)", required=False, min_value=0, max_digits=12,
                                  decimal_places=2, help_text="Boşsa tutarın tamamı istenir; kalanı sevkte.",
                                  widget=forms.NumberInput(attrs={"step": "0.01", "inputmode": "decimal",
                                                                  "placeholder": "Boşsa tamamı"}))
    form_aciklamasi = forms.CharField(label="Sipariş formunda açıklama (isteğe bağlı)", required=False, max_length=200)
    ofis_notu = forms.CharField(label="Bayiye not (isteğe bağlı)", required=False, max_length=1000,
                                widget=forms.Textarea(attrs={"rows": 2}))

    def clean_teslim_tarihi(self):
        teslim = self.cleaned_data["teslim_tarihi"]
        if teslim and teslim < timezone.localdate():
            raise forms.ValidationError("Teslim tarihi geçmiş bir gün olamaz.")
        return teslim

    def clean(self):
        veri = super().clean()
        tutar, on = veri.get("tutar"), veri.get("on_odeme")
        if on and not tutar:
            self.add_error("tutar", "Ön ödeme için önce tutarı yazın.")
        elif on and tutar and on > tutar:
            self.add_error("on_odeme", "Ön ödeme tutardan büyük olamaz.")
        return veri

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["hali_turu"].required = HaliTuru.objects.filter(aktif=True).exists()


def onay_formu(siparis, data=None):
    hali_turu = siparis.hali_turu
    tasarim = getattr(siparis, "tasarim", None)
    if hali_turu is None and tasarim and (tasarim.veri.get("model") == "suni" or parcali_mi(tasarim.veri)):
        hali_turu = HaliTuru.objects.filter(ad="Suni deri halı", aktif=True).first()
    form = OnayForm(data, initial={"teslim_tarihi": siparis.teslim_tarihi, "hali_turu": hali_turu.pk if hali_turu else None,
                                   "tutar": siparis.tutar, "para_birimi": siparis.para_birimi if siparis.tutar else "USD",
                                   "on_odeme": siparis.on_odeme, "form_aciklamasi": siparis.form_aciklamasi},
                    prefix="onay")
    form.fields["form_aciklamasi"].widget.attrs["placeholder"] = Siparis(
        urun=siparis.urun, katalog_modeli=siparis.katalog_modeli, renk=siparis.renk,
        renk_notu=siparis.renk_notu).form_aciklama[:200]
    return form


@require_POST
@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def siparis_onay(request, pk):
    siparis = get_object_or_404(Siparis.objects.select_related("tasarim"), pk=pk, durum="onay")
    if siparis.toplu_id:  # 📦 toplu siparişin satırı: onay toplu sipariş sayfasında
        return redirect("toplu_detay", pk=siparis.toplu_id)
    tasarim = getattr(siparis, "tasarim", None)
    if siparis.post_urunu_id and request.POST.get("islem") != "reddet":  # 🐄 kendi onay kartı var
        return redirect("siparis_detay", pk=siparis.pk)
    if request.POST.get("islem") == "reddet":
        from . import servisler
        servisler.siparis_iptal(siparis=siparis, kullanici=request.user, yetkili=True, ret=True,
                                neden=(request.POST.get("onay-ofis_notu") or "").strip() or "Onaylanmadı")
        siparis.refresh_from_db()
        if tasarim:
            tasarim.durum = "reddedildi"
            tasarim.ofis_notu = request.POST.get("onay-ofis_notu", "")[:1000]
            tasarim.save(update_fields=["durum", "ofis_notu"])
        from .bayi_views import onay_haberi
        from .odeme_views import haber_sonu
        gitti = onay_haberi(request, siparis, onaylandi=False, not_=request.POST.get("onay-ofis_notu", ""))
        messages.info(request, f"{siparis.siparis_no} onaylanmadı; {haber_sonu(gitti, 'bayiye bildirildi')}")
        if siparis.odenen:
            messages.warning(request, f"Bu siparişe {siparis.para(siparis.odenen)} ödeme alınmıştı; iadesini unutmayın.")
        return redirect("siparis_detay", pk=siparis.pk)
    from . import odeme_views

    fiyat = odeme_views.Fiyatlar(siparis, request.POST, "onay")
    if fiyat.hata:
        messages.error(request, fiyat.hata)
        return redirect("siparis_detay", pk=siparis.pk)
    if siparis.odenen and (request.POST.get("onay-para_birimi") or siparis.para_birimi) != siparis.para_birimi:
        messages.error(request, odeme_views.birim_degismez(siparis))
        return redirect("siparis_detay", pk=siparis.pk)
    form = onay_formu(siparis, fiyat.veri(request.POST, "onay-tutar"))
    yalniz_fiyat = request.POST.get("islem") == "fiyat" and siparis.ofis_girdi  # 2026-12-30: form önce, onay sonra
    if yalniz_fiyat:
        form.fields["hali_turu"].required = False
    if not form.is_valid():
        hatalar = " ".join(e for k, l in form.errors.items() if k in ("tutar", "on_odeme", "__all__") for e in l)
        messages.error(request, hatalar or "Onay için halı türünü ve teslim tarihini girin.")
        return redirect("siparis_detay", pk=siparis.pk)
    v = form.cleaned_data
    siparis.hali_turu, siparis.teslim_tarihi = v["hali_turu"], v["teslim_tarihi"]
    siparis.tutar, siparis.para_birimi, siparis.on_odeme = v["tutar"] or None, v["para_birimi"] or "USD", v["on_odeme"] or None
    siparis.form_aciklamasi = v["form_aciklamasi"].strip()
    if yalniz_fiyat and not siparis.tutar:
        messages.error(request, "Sipariş formu için fiyatı yazın.")
        return redirect("siparis_detay", pk=siparis.pk)
    fiyat.kaydet()

    if yalniz_fiyat:
        siparis.save(update_fields=["hali_turu", "teslim_tarihi", "tutar", "para_birimi", "on_odeme", "form_aciklamasi"])
        messages.success(request, f"{siparis.siparis_no}: fiyat kaydedildi, form hazır. Müşteri kabul edince siparişi onaylayın.")
        return redirect("siparis_formu", pk=siparis.pk)
    if request.POST.get("islem") == "odeme":  # 💰 sipariş formu gider, ödeme beklenir
        if not siparis.tutar:
            messages.error(request, "Sipariş formunu göndermek için tutarı yazın (ya da 'Ödemesiz onayla').")
            return redirect("siparis_detay", pk=siparis.pk)
        if siparis.odeme_tamam:  # ödeme onaydan önce alınmış (2026-12-23) → beklemeden üretime
            siparis.save(update_fields=["hali_turu", "teslim_tarihi", "tutar", "para_birimi", "on_odeme",
                                        "form_aciklamasi"])
            if tasarim:
                tasarim.ofis_notu = v["ofis_notu"]
                tasarim.save(update_fields=["ofis_notu"])
            odeme_views.uretime_gecir(request, siparis, not_=v["ofis_notu"])
            messages.success(request, f"{siparis.siparis_no}: istenen ödeme zaten alınmış; sipariş üretime alındı.")
            return redirect("siparis_detay", pk=siparis.pk)
        siparis.durum = "odeme"
        siparis.save(update_fields=["durum", "hali_turu", "teslim_tarihi", "tutar", "para_birimi", "on_odeme",
                                    "form_aciklamasi"])
        if tasarim:
            tasarim.ofis_notu = v["ofis_notu"]
            tasarim.save(update_fields=["ofis_notu"])
        metin = odeme_views.form_metni(request, siparis) + (f"\nAtölyenin notu: {v['ofis_notu']}" if v["ofis_notu"] else "")
        from .bayi_views import bayiye_haber
        gitti = bayiye_haber(request, siparis, f"💰 {siparis.siparis_no}: sipariş formu", metin)
        messages.success(request, f"{siparis.siparis_no}: " + (
            "sipariş formu bayiye gönderildi; ödeme bekleniyor." if gitti else
            "ödeme bekleniyor. Müşterinin uygulama hesabı yok, form gitmedi: 📄 Sipariş formu'nu açıp siz gönderin."))
        return redirect("siparis_detay", pk=siparis.pk)
    siparis.save(update_fields=["hali_turu", "teslim_tarihi", "tutar", "para_birimi", "on_odeme", "form_aciklamasi"])
    if tasarim:
        tasarim.ofis_notu = v["ofis_notu"]
        tasarim.save(update_fields=["ofis_notu"])
    gitti = odeme_views.uretime_gecir(request, siparis, not_=v["ofis_notu"])
    messages.success(request, f"{siparis.siparis_no} onaylandı; iş istasyon ekranlarına düştü, "
                              + odeme_views.haber_sonu(gitti, "bayiye bildirildi"))
    return redirect("siparis_detay", pk=siparis.pk)


def uretime_al(siparis, kullanici=None, cesit=None):
    """Onaylanan (ya da ödemesi gelen) bayi siparişini üretime alır: durum açık, tasarım onaylandı, işler açılır.
    🐄 Dana postta iş açılmaz: sevke hazır olur, stoktan düşer. Ofise söylenecek yazıları döndürür."""
    if siparis.post_urunu_id:
        siparis.durum = "tamamlandi"
        siparis.save(update_fields=["durum"])
        return servisler.postu_ver(siparis, kullanici, cesit)
    siparis.durum = "acik"
    siparis.save(update_fields=["durum"])
    tasarim = getattr(siparis, "tasarim", None)
    if tasarim:
        tasarim.durum = "onaylandi"
        tasarim.save(update_fields=["durum"])
        if not siparis.kalemler.exists():
            veri = tasarim.veri or {}
            en = veri.get("cap") if veri.get("duzen") == "yuvarlak" else veri.get("en")
            boy = veri.get("cap") if veri.get("duzen") == "yuvarlak" else veri.get("boy")
            if en and boy:
                SiparisKalemi.objects.create(siparis=siparis, en_cm=Decimal(str(en)), boy_cm=Decimal(str(boy)),
                                             adet=siparis.adet or 1)
    servisler.siparis_islerini_ac(siparis)
    return []
