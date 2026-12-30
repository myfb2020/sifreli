"""Stok lotları ve stoktan yeni iş başlatma."""
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import servisler, uyarilar
from .arama import icerir
from .views import geri_don
from .forms import KaynakFormSet, StokGirisForm, YeniIsForm
from .models import DeriTuru, HamDeriGirisi, Malzeme, SistemAyari, UretimLotu, UrunFiyati, hesap_personeli, kalan_deri, sayi_metni, stok_anahtari, stok_bul


@login_required
def islem_merkezi(request):
    bekleyen = (
        UretimLotu.objects.filter(durum="bekliyor", son_asama__isnull=False)
        .select_related("siparis__musteri", "son_asama")
        .order_by("siparis__teslim_tarihi", "olusturma")
    )
    return render(request, "uretim/islem_merkezi.html", {"bekleyen": bekleyen})


@login_required
def yeni_is(request):
    baslangic_satirlar = []
    if request.GET.get("stok"):
        baslangic_satirlar = [{"stok_no": request.GET["stok"].strip().upper()}]
    ayar = SistemAyari.yukle()
    gecis_modu = ayar.gecis_modu
    form = YeniIsForm(request.POST or None, initial={"siparis": request.GET.get("siparis"), "asama": request.GET.get("asama")}, gecis_modu=gecis_modu,
                      personel=hesap_personeli(request.user))
    satirlar = KaynakFormSet(request.POST or None, initial=baslangic_satirlar, prefix="kaynak")

    if request.method == "POST" and form.is_valid() and satirlar.is_valid():
        kaynaklar = [
            (s.cleaned_data["stok"], s.cleaned_data.get("kg"), s.cleaned_data.get("m2"))
            for s in satirlar if s.cleaned_data.get("stok")
        ]
        v = form.cleaned_data
        try:
            islem = servisler.yeni_is_baslat(
                personel=v["personel"], siparis=v["siparis"], kaynaklar=kaynaklar, asama=v["asama"],
                aciklama=v["aciklama"], makine=v.get("makine"), eski_stok=form.eski_stok(),
            )
        except ValidationError as hata:
            form.add_error(None, hata)
        else:
            kaynak = f" ({islem.lot.kaynak_listesi})" if islem.lot.kaynak_listesi else ""
            messages.success(request, f"{islem.personel} – {islem.lot} işi açıldı{kaynak}, “{islem.asama.ad}” başladı.")
            return geri_don(request, "pano")
    return render(request, "uretim/yeni_is.html", {"form": form, "satirlar": satirlar, "gecis_modu": gecis_modu,
                                                   "stok_zorunlu": ayar.stok_zorunlu})


def cesit_onerileri():
    """Stok formlarında renk / model kutularına öneri listesi."""
    def liste(alan):
        return (HamDeriGirisi.objects.exclude(**{alan: ""}).order_by(alan).values_list(alan, flat=True).distinct()[:200])
    return {"renk_onerileri": liste("renk"), "model_onerileri": liste("model")}


@login_required
def stok_bilgi(request, lot_no):
    """Yeni iş ekranında okutulan stok lotunun özeti."""
    stok = stok_bul(lot_no)
    if stok is None:
        malzeme = Malzeme.objects.filter(kod=lot_no.upper()).first()
        return JsonResponse({"bulundu": False, "malzeme": malzeme.ad if malzeme else None}, status=404)
    return JsonResponse({
        "bulundu": True, "lot_no": stok.lot_no, "deri_turu": stok.cesit_metni, "kalite": stok.get_kalite_display(),
        "tedarikci": str(stok.tedarikci), "kalan_kg": str(stok.kalan_kg), "kalan_m2": str(stok.kalan_m2), "kalan_adet": stok.kalan_adet,
    })


@login_required
def stok_listesi(request):
    durum = request.GET.get("durum", "stokta")
    stoklar = HamDeriGirisi.objects.select_related("tedarikci", "deri_turu").prefetch_related("cikislar", "duzeltmeler")
    ara = request.GET.get("ara", "").strip()
    if ara:
        stoklar = stoklar.filter(icerir(ara, "lot_no", "tedarikci__ad", "deri_turu__ad", "renk", "model"))
    satirlar = []
    for s in stoklar[:500]:
        kullanilan_kg = sum((c.kg for c in s.cikislar.all()), 0) - sum((d.kg for d in s.duzeltmeler.all()), 0)
        kullanilan_m2 = sum((c.m2 for c in s.cikislar.all()), 0) - sum((d.m2 for d in s.duzeltmeler.all()), 0)
        kalan_kg, kalan_m2 = s.kg - kullanilan_kg, s.m2 - kullanilan_m2
        bitti = kalan_kg <= 0 and kalan_m2 <= 0
        if (durum == "stokta" and bitti) or (durum == "bitti" and not bitti):
            continue
        yuzde = round(kullanilan_m2 / s.m2 * 100) if s.m2 else 0
        # 2026-12-22: adetle girilen deride (dana post…) kalan adet de görünür (kalan m² / bir derinin m²'si)
        satilan = [x for x in s.duzeltmeler.all() if x.neden in ("satis", "satisiptal")] if s.adetli_mi else ()
        kalan_adet = kalan_deri(s.adet, s.m2, kalan_m2, -sum(x.adet for x in satilan),
                                -sum(x.m2 for x in satilan)) if s.adetli_mi else None
        satirlar.append({"stok": s, "kalan_kg": kalan_kg, "kalan_m2": kalan_m2, "kalan_adet": kalan_adet,
                         "yuzde": min(100, yuzde)})
    ozet = sorted(uyarilar.deri_ozeti().values(), key=lambda o: o["tur"].ad)
    for o in ozet:
        o["azaldi"] = any(en_az is not None and o[kalan] < en_az
                          for kalan, en_az in (("kalan_kg", o["tur"].min_kg), ("kalan_m2", o["tur"].min_m2)))
    gorunum = "tek" if request.GET.get("gorunum") == "tek" else "cesit"
    return render(request, "uretim/stok_listesi.html", {
        "satirlar": satirlar, "durum": durum, "ara": ara, "ozet": ozet, "gorunum": gorunum,
        "cesitler": cesit_cesit(satirlar)})


def cesit_cesit(satirlar):
    """Stok satırlarını çeşide toplar: tür + renk + model (derilerde kalite de ayrı); altında firma firma kayıtlar."""
    from .stok_birlestir import kucuk
    gruplar = {}
    for r in satirlar:
        s = r["stok"]
        a = (s.deri_turu_id, kucuk(s.renk), kucuk(s.model), "" if s.deri_turu.toplu else s.kalite)
        g = gruplar.setdefault(a, {"ad": s.cesit_metni + ("" if s.deri_turu.toplu or s.kalite == "K"
                                                         else f" · {s.get_kalite_display()} kalite"),
                                   "tur": s.deri_turu.ad, "kalan_m2": 0, "kalan_kg": 0, "kalan_adet": 0, "adetli": True,
                                   "sadece_adet": True,
                                   "satirlar": [], "firmalar": []})
        if s.giris_birimi != "adet":
            g["sadece_adet"] = False
        if r.get("kalan_adet") is None:
            g["adetli"] = False
        else:
            g["kalan_adet"] += r["kalan_adet"]
        g["kalan_m2"] += r["kalan_m2"]
        g["kalan_kg"] += r["kalan_kg"]
        g["satirlar"].append(r)
        if str(s.tedarikci) not in g["firmalar"]:
            g["firmalar"].append(str(s.tedarikci))
    for g in gruplar.values():
        g["firmalar"].sort()
    return sorted(gruplar.values(), key=lambda g: (g["tur"], g["ad"]))


@login_required
def stok_detay(request, pk):
    stok = get_object_or_404(HamDeriGirisi.objects.select_related("tedarikci", "deri_turu"), pk=pk)
    cikislar = stok.cikislar.select_related("uretim_lotu__siparis__musteri", "uretim_lotu__son_asama")
    duzeltmeler = stok.duzeltmeler.select_related("kullanici")
    aktif = list(stok.aktif_isler())
    for lot in aktif:
        lot.acik = lot.acik_islem
    gelisler = list(stok.gelisler.select_related("tedarikci", "fason"))
    return render(request, "uretim/stok_detay.html",
                  {"stok": stok, "aktif": aktif, "cikislar": cikislar, "duzeltmeler": duzeltmeler, "gelisler": gelisler,
                   "geri_alinir": request.user.is_superuser and not servisler.geri_alinabilir_giris(stok)[1]})


@login_required
@require_POST
def stok_girisi_geri_al(request, pk):
    """Yönetici: yanlış girilen stoğu (toplu malda son gelişi) geri alır."""
    stok = get_object_or_404(HamDeriGirisi, pk=pk)
    try:
        metin, kalan = servisler.stok_girisi_geri_al(stok=stok, kullanici=request.user)
    except ValidationError as hata:
        messages.error(request, " ".join(hata.messages))
        return redirect("stok_detay", pk=pk)
    messages.success(request, metin + ".")
    return redirect("stok_detay", pk=pk) if kalan else redirect("stok_listesi")


@login_required
@permission_required("uretim.add_hamderigirisi", raise_exception=True)
def stok_yeni(request):
    # 🐄 2026-12-23: dana post girişi (?tur=post): tür hazır ('Dana / inek'); kalite, renk, adet ve m² / ayak sorulur
    post_turu = None
    if request.GET.get("tur") == "post":
        post = UrunFiyati.objects.filter(ad="Dana post", stok_turu__isnull=False).select_related("stok_turu").first()
        post_turu = post.stok_turu if post else None
    ilk = {}
    if post_turu:
        ilk = {"deri_turu": post_turu.pk, "giris_birimi": "adet" if post_turu.adetle else "m2"}
        if (request.GET.get("firma") or "").isdigit():
            ilk["tedarikci"] = int(request.GET["firma"])
    form = StokGirisForm(request.POST or None, initial=ilk)
    if post_turu and not post_turu.adetle:  # aynı deriden halı da kesilir: m² de gerekir, satışta adet düşer
        form.fields["giris_birimi"].choices = [("m2", "m²"), ("ayak", "ayak (ft²)")]
        form.fields["adet"].required, form.fields["adet"].label = True, "Kaç adet geldi?"
    if request.method == "POST" and form.is_valid():
        stok, eklendi, onceki = servisler.stok_girisi(form.save(commit=False), kullanici=request.user)
        if eklendi:
            gelen = stok.gelisler.last().m2
            messages.success(request, f"{stok.cesit_metni} ({stok.tedarikci}): stokta {sayi_metni(onceki)} m² vardı, "
                                      f"{sayi_metni(gelen)} m² eklendi → {sayi_metni(stok.kalan_m2)} m². Yeni rulolara "
                                      f"aynı etiketi ({stok.lot_no}) basın.")
        else:
            ek = ""
            if stok.adet and (stok.deri_turu.adetle or post_turu):
                ek = f" ({stok.cesit_metni}" + (f" · {stok.get_kalite_display()} kalite" if stok.kalite != "K" else "") + f", {stok.adet} adet)"
            messages.success(request, f"{stok.lot_no} stok lotu kaydedildi{ek}. Etiketini basıp malın üzerine yapıştırın.")
        if post_turu and "devam" in request.POST:
            return redirect(f"{request.path}?tur=post&firma={stok.tedarikci_id}")
        return redirect("stok_detay", pk=stok.pk)
    return render(request, "uretim/stok_yeni.html", {"form": form, "post_turu": post_turu, "toplu": toplu_bilgisi(), **cesit_onerileri(),
                                                     "adetli_turler": list(DeriTuru.objects.filter(adetle=True)
                                                                           .values_list("pk", flat=True))})


def toplu_bilgisi():
    """Giriş ekranı için: üstüne eklenen türler ve var olan kayıtlar ({'turler': [id], 'kayitlar': {anahtar: …}})."""
    turler = list(DeriTuru.objects.filter(toplu=True).values_list("pk", flat=True))
    kayitlar = {}
    for h in HamDeriGirisi.objects.filter(deri_turu_id__in=turler).select_related("deri_turu").order_by("-tarih"):
        a = "|".join(str(p) for p in stok_anahtari(h.deri_turu_id, h.renk, h.model, h.tedarikci_id))
        kayitlar.setdefault(a, {"no": h.lot_no, "kalan": sayi_metni(h.kalan_m2)})
    return {"turler": turler, "kayitlar": kayitlar}
