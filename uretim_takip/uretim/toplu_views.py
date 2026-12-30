"""📦 Toplu sipariş + fiyat listesi (2026-12-22, fuar güncellemesi).

Bir müşteri tek seferde birçok ürün ister (Rono + Bienca + Deniz aslanı + Dana post…). Her satır kendi siparişi (SP-…)
olur ve kendi rotasından geçer (deri halılar deri hattında, SPC Dizilim → Pres → Kesim ve dikim); fiyatlar fiyat
listesinden kendiliğinden hesaplanır. Onay, sipariş formu, ödeme ve sevk toplu siparişte (TS-…) birliktedir.
Dana post istasyondan geçmez (stoktan doğrudan satış): onayda 'Tamamlandı' olur.
"""
import datetime
import json
import re
import zlib
from decimal import Decimal, InvalidOperation

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .arama import ayni_ad, icerir
from .models import (HaliTuru, HamDeriGirisi, KatalogModeli, Musteri, Renk, Siparis, SiparisKalemi, SiparisOdemesi, SistemAyari,
                     TopluOdeme, TopluSatir, TopluSiparis, UrunFiyati, para_oku, stok_bul)
from .odeme_views import OdemeForm, fazla_odeme, haber_sonu

SABIT_OLCULER = [(80, 150), (100, 200), (120, 180), (160, 230), (200, 300)]
EN_COK_SATIR = 60
TESLIM_GUN = 21


# --- sayfa verisi ---


def sayfa_verisi(bayi=None):
    """Toplu sipariş ekranının JS verisi: ürünler (fiyat), seri seri modeller (resim), kartela renkleri."""
    urunler = list(UrunFiyati.objects.filter(aktif=True).select_related("seri"))
    seriler = {u.seri_id for u in urunler if u.seri_id}
    qs = KatalogModeli.objects.filter(seri_id__in=seriler, aktif=True).order_by("kod")
    if bayi is not None:
        qs = qs.filter(bayiye_acik=True)
    modeller = {}
    for m in qs:
        modeller.setdefault(m.seri_id, []).append({"kod": m.kod, "resim": m.ortali_kucuk if m.resim else ""})
    renkler = {}
    for r in Renk.objects.filter(aktif=True):
        renkler.setdefault(r.grup, []).append(f"{r.kod} {r.ad}")
    return {
        "urunler": [{"id": u.pk, "ad": u.ad, "birim": u.birim, "fiyat": str(u.fiyat), "seri": u.seri_id,
                     "kartela": u.seri.kartela if u.seri_id else ""} for u in urunler],
        "modeller": {str(k): v for k, v in modeller.items()},
        "renkler": renkler,
        "olculer": SABIT_OLCULER,
        "paketler": [_paket_verisi(p) for p in _paketler()],
        "stoktakiler": _stoktakiler(urunler) if bayi is None else {},
    }


def _stoktakiler(urunler):
    """Ofise: adetle satılan üründe (dana post) stoktaki kalite + renkler ve adetleri; dokununca satıra yazılır."""
    from . import servisler

    return {str(u.pk): [{"ad": c["ad"], "renk": c["renk"], "kalite": c["kalite"], "kalan": c["kalan"]}
                        for c in servisler.adetli_stoklar(u)[0]] for u in urunler if u.adetle and u.stok_turu_id}


def _paket_verisi(p):
    """Toplu sipariş ekranındaki 🎁 paket: her halı ayrı satır (yuva), rengi paketin verdiği renklerden."""
    from .models import para_metni

    return {
        "id": p.pk, "ad": p.ad, "aciklama": p.aciklama, "hali": p.hali_sayisi, "tutar": str(p.tutar),
        "indirim": f"{p.indirim.normalize():f}", "para_liste": p.para_liste, "para_tutar": p.para_tutar,
        "kalemler": [{"id": k.pk, "urun": k.urun.ad, "olcu": k.olcu_metni, "adet": k.adet, "adetle": k.adetle,
                      "resim": k.resim_adresi, "renkler": k.renk_listesi, "yuvalar": k.yuvalar(),
                      "para": para_metni(k.tutar if k.adetle else k.tutar / k.adet, "USD")} for k in p.kalemler.all()]}


def _ondalik(yazi):
    try:
        deger = Decimal((yazi or "").strip().replace(",", "."))
    except InvalidOperation:
        return None
    return deger if deger.is_finite() else None


def satirlari_oku(post, bayi=None, dosyalar=None, zorunlu=True):
    """POST'taki s-N-… satırları → ([{urun, model, renk, en, boy, adet, foto}], [hata]). Boş satırlar atlanır.
    s-N-foto: satırın fotoğrafı (isteğe bağlı; küçültülmüş JPEG baytları olarak döner).
    zorunlu=False: satır olmayabilir (paket seçildi, ek ürün yok)."""
    from . import fotograf

    sirala = sorted({int(m.group(1)) for k in post.keys() if (m := re.match(r"^s-(\d+)-urun$", k))})
    urunler = {u.pk: u for u in UrunFiyati.objects.filter(aktif=True).select_related("seri")}
    satirlar, hatalar = [], []
    for i in sirala[:EN_COK_SATIR + 1]:
        g = lambda alan: (post.get(f"s-{i}-{alan}") or "").strip()  # noqa: E731
        if not g("urun"):
            continue
        no = len(satirlar) + 1
        urun = urunler.get(int(g("urun"))) if g("urun").isdigit() else None
        if urun is None:
            hatalar.append(f"{no}. satır: ürün seçin.")
            continue
        model = None
        if g("model"):
            qs = KatalogModeli.objects.filter(kod=g("model"), aktif=True)
            if bayi is not None:
                qs = qs.filter(bayiye_acik=True)
            model = qs.first()
            if model is None or (urun.seri_id and model.seri_id != urun.seri_id):
                hatalar.append(f"{no}. satır: {g('model')} modeli {urun.ad} serisinde yok.")
                continue
        adet = int(g("adet")) if g("adet").isdigit() else 0
        if not 1 <= adet <= 999:
            hatalar.append(f"{no}. satır: adet 1 ile 999 arasında olmalı.")
            continue
        en = boy = None
        if not urun.adetle:
            en, boy = _ondalik(g("en")), _ondalik(g("boy"))
            if not en or not boy or not (20 <= en <= 1500) or not (20 <= boy <= 1500):
                hatalar.append(f"{no}. satır ({urun.ad}): ölçüyü seçin ya da en ve boyu cm olarak yazın (20–1500).")
                continue
        fiyat = None
        if bayi is None and g("fiyat"):  # ofis satır fiyatını yazabilir (kâğıt fişteki fiyat); bayi göremez/değiştiremez
            fiyat = _para_oku(g("fiyat"))
            if fiyat is None or not (0 < fiyat < 100000):
                hatalar.append(f"{no}. satır: fiyatı sayı olarak yazın.")
                continue
        foto = None
        dosya = (dosyalar or {}).get(f"s-{i}-foto")
        if dosya:
            try:
                foto = fotograf.kucult(dosya)
            except fotograf.FotografHatasi as e:
                hatalar.append(f"{no}. satır fotoğrafı: {e}")
                continue
        v = {"urun": urun, "model": model, "renk": g("renk")[:100], "en": en, "boy": boy, "adet": adet, "foto": foto,
             "not": g("not")[:150], "kalite": g("kalite") if urun.adetle and g("kalite") in ("A", "B", "C") else ""}
        if fiyat is not None:
            v["fiyat"] = fiyat.quantize(Decimal("0.01"))
        satirlar.append(v)
    if len(satirlar) > EN_COK_SATIR:
        hatalar.append(f"Bir toplu siparişte en çok {EN_COK_SATIR} satır olur.")
    if zorunlu and not satirlar and not hatalar:
        hatalar.append("En az bir ürün satırı ekleyin.")
    return satirlar, hatalar


def _renk(urun, yazi):
    """Kartelalı seride 'RN04 …' yazısı kartela rengine bağlanır."""
    if not yazi or not (urun.seri_id and urun.seri.kartela):
        return None
    return Renk.objects.filter(kod__iexact=yazi.split()[0], grup=urun.seri.kartela).first()


@transaction.atomic
def toplu_olustur(*, musteri, satirlar, teslim, olusturan, bayiden, alici="", adres="", notlar="", paket="",
                  indirim=Decimal(0), ek_not="", odeme=None):
    """Toplu sipariş + satırları + her satır için 'Onay bekliyor' sipariş (SP-…) açar."""
    toplu = TopluSiparis.objects.create(
        musteri=musteri, teslim_tarihi=teslim, olusturan=olusturan, bayiden=bayiden, alici=alici[:120],
        adres=adres[:300], notlar=notlar, paket=paket[:60], indirim=indirim, **(odeme or {}))
    for sira, v in enumerate(satirlar, 1):
        urun, model = v["urun"], v["model"]
        satir = TopluSatir(toplu=toplu, sira=sira, urun=urun, katalog_modeli=model, renk_notu=v["renk"],
                           aciklama_notu=v.get("not", ""), en_cm=v["en"], boy_cm=v["boy"], adet=v["adet"],
                           birim_fiyat=v.get("fiyat") or urun.fiyat, ek=bool(v.get("ek")), kalite=v.get("kalite", ""))
        renk = _renk(urun, v["renk"])
        not_satiri = f"📦 Toplu sipariş {toplu.no}" + (f" · müşteri: {alici}" if alici else "")
        siparis = Siparis.objects.create(
            musteri=musteri, toplu=toplu, durum="onay", teslim_tarihi=teslim,
            hali_turu=urun.hali_turu or (urun.seri.hali_turu if urun.seri_id else None),
            katalog_modeli=model, urun=satir.aciklama[:200] or urun.ad, renk=renk,
            renk_notu="" if renk else v["renk"], adet=v["adet"],
            notlar="\n".join(p for p in (not_satiri, notlar.strip(), ek_not.strip()) if p))
        if not urun.adetle:
            SiparisKalemi.objects.create(siparis=siparis, sira=1, en_cm=v["en"], boy_cm=v["boy"], adet=v["adet"],
                                         birim_fiyat=satir.birim_fiyat)
            siparis.kalemleri_yansit()
        if v.get("foto"):
            from . import fotograf
            fotograf.kaydet(siparis, v["foto"])
        satir.siparis = siparis
        satir.save()
    return toplu


# --- 💰 sipariş girerken ödeme + onay (2026-12-23, kullanıcı: 'ödendi onayla / ödenmeden onayla / şu kadarı ödendi') ---

ONAY_ISLEMLERI = ("odendi", "kismi", "odemesiz")
ODEME_ALANLARI = ("odeme_sekli", "cek_no", "cek_vade", "alinan")


class OnayHatasi(Exception):
    """Ödeme / onay bilgisinde kullanıcıya gösterilecek hata."""


_para_oku = para_oku  # bütün para kutuları aynı okunur (2026-12-30): '1.500' = 1500


def odeme_plani(post):
    """Ekrandaki 'Nasıl ödeyecek' → toplu siparişin ödeme alanları. Vade yalnız çekte."""
    sekil = post.get("odeme_sekli") or ""
    if sekil not in dict(SiparisOdemesi.YONTEMLER):
        sekil = ""
    vade = None
    if sekil == "cek" and post.get("cek_vade"):
        try:
            vade = datetime.date.fromisoformat(post["cek_vade"])
        except ValueError:
            raise OnayHatasi("Çekin vade tarihini kontrol edin.")
    return {"odeme_sekli": sekil, "cek_vade": vade,
            "cek_no": (post.get("cek_no") or "").strip()[:40] if sekil == "cek" else ""}


def alinan_tutar(islem, post, plan, tutar, kalan):
    """Onay düğmesine göre şimdi kaydedilecek ödeme (yoksa None)."""
    if islem == "odemesiz":
        return None
    if not tutar:
        raise OnayHatasi("Tutar sıfır; fiyatları kontrol edin ya da 'Ödenmeden onayla' düğmesini kullanın.")
    if islem == "odendi":
        alinan = kalan or None  # ödeme önceden alınmış olabilir
    else:
        alinan = _para_oku(post.get("alinan"))
        if not alinan:
            raise OnayHatasi("Alınan tutarı yazın.")
        if alinan > (kalan or 0):
            raise OnayHatasi(f"Alınan tutar kalan tutardan ({_para_yazisi(kalan or Decimal(0)) or '$0'}) büyük olamaz.")
    if alinan and not plan["odeme_sekli"]:
        raise OnayHatasi("Ödeme şeklini seçin (nakit, kart, havale, çek).")
    if alinan and plan["odeme_sekli"] == "cek" and not plan["cek_vade"]:
        raise OnayHatasi("Çekte vade tarihini yazın.")
    return alinan


def _satirlarin_tutari(satirlar, paket):
    """Kaydetmeden önce toplu siparişin tutarı (ödeme denetimi için; TopluSiparis.tutar ile aynı hesap)."""
    toplam = {False: Decimal(0), True: Decimal(0)}
    for v in satirlar:
        toplam[bool(v.get("ek"))] += TopluSatir(urun=v["urun"], en_cm=v["en"], boy_cm=v["boy"], adet=v["adet"],
                                                birim_fiyat=v.get("fiyat") or v["urun"].fiyat).tutar
    if paket is not None:
        toplam[False] -= (toplam[False] * paket.indirim / 100).quantize(Decimal("0.01"))
    return toplam[False] + toplam[True]


def eksik_rotalar(toplu):
    return [s.sira for s in toplu.satirlar.select_related("urun", "siparis")
            if not s.adetle and s.siparis and not s.siparis.hali_turu_id]


def _odeme_yaz(toplu, plan, alinan, kullanici):
    if alinan:
        TopluOdeme.objects.create(toplu=toplu, tutar=alinan, yontem=plan["odeme_sekli"], cek_no=plan["cek_no"],
                                  cek_vade=plan["cek_vade"], giren=kullanici)


def _onayla(request, toplu, alinan, not_=""):
    """Ödemesi yazılmış toplu siparişi üretime alır, bayiye haber verir, ekrana sonucu yazar."""
    toplu = TopluSiparis.objects.get(pk=toplu.pk)
    _uretime_gecir(request, toplu, alinan, not_)
    yazi = f"✓ {toplu.no} onaylandı, halılar istasyonlara düştü. "
    if alinan:
        yazi += f"{toplu.para(alinan)} ödeme kaydedildi" + (f", kalan {toplu.para_kalan}." if toplu.kalan else ", borç kalmadı.")
    elif toplu.odenen:  # ödeme onaydan önce alınmış
        yazi += f"Alınan {toplu.para_odenen}" + (f", kalan {toplu.para_kalan}." if toplu.kalan else ", borç kalmadı.")
    elif toplu.kalan:
        yazi += f"Ödeme alınmadı, kalan {toplu.para_kalan}."
    messages.success(request, yazi)


def _odeme_ekrani(deger, onaylar):
    """'_toplu_odeme.html' parçasının verisi. onaylar: üç onay düğmesi görünür (yalnız ofis / yönetici)."""
    return {"odeme_sekilleri": SiparisOdemesi.YONTEMLER, "odeme_deger": deger, "odeme_onaylar": onaylar}


# --- yeni toplu sipariş (ofis ve bayi) ---


def _paketli_satirlar(request, bayi):
    """Ekrandaki paket (varsa; her halı ayrı satır) + eklenen ürünler → (paket, satırlar, hatalar). Paket varken eklenen
    ürün 'ek' sayılır: paket indirimi uygulanmaz."""
    paket, satirlar, hatalar = None, [], []
    pk = request.POST.get("paket") or ""
    if pk.isdigit():
        paket = _paketler().filter(pk=pk).first()
        if paket is None:
            hatalar.append("Seçilen paket artık açık değil; paketi yeniden seçin.")
        else:
            satirlar, hatalar = paket_satirlari(paket, request.POST)
    ekler, ek_hatalar = satirlari_oku(request.POST, bayi, request.FILES, zorunlu=paket is None and not hatalar)
    if paket is not None:
        for v in ekler:
            v["ek"] = True
        ek_hatalar = [f"Ek ürünler, {h}" if h[:1].isdigit() else h for h in ek_hatalar]
    return paket, satirlar + ekler, hatalar + ek_hatalar


def _yazilanlar(post, alanlar):
    """Hatada ekrana geri gelecek bilgiler: üst alanlar, paket ve seçilen renkleri, ürün satırları."""
    return {**{k: post.get(k, "") for k in alanlar}, "satirlar": _eski_satirlar(post), "paket": post.get("paket", ""),
            "paket_renk": {k: v for k, v in post.items() if re.match(r"^k\d+-\d+$", k)}}


def _paket_bilgisi(paket, notlar):
    """toplu_olustur'a paket adı, indirimi ve sipariş notuna paket satırı."""
    notlar = (notlar or "").strip()[:1000]
    if paket is None:
        return {"notlar": notlar}
    ilk = f"🎁 {paket.ad} paketi" + (f" · {paket.aciklama}" if paket.aciklama else "")
    return {"paket": paket.ad, "indirim": paket.indirim, "notlar": "\n".join(p for p in (ilk, notlar) if p)}


def _yeni_ekran(request, bayi, hatalar=(), eski=None, fis=None, tekrar=None):
    eski = eski or {}
    if not eski.get("paket") and (request.GET.get("paket") or "").isdigit():  # Paketler sayfasından gelindi
        eski = {**eski, "paket": request.GET["paket"]}
    paket_eski = {"paket": eski.get("paket") or "", "renk": eski.get("paket_renk") or {}}
    return render(request, "uretim/toplu_yeni.html", {
        "veri": sayfa_verisi(bayi), "bayi_ekrani": bayi is not None, "hatalar": hatalar, "fis": fis, "tekrar": tekrar,
        "musteriler": Musteri.objects.order_by("ad") if bayi is None else [],
        **_odeme_ekrani(eski, bayi is None and request.user.has_perm("uretim.change_siparis")),
        "eski": eski, "paket_eski": paket_eski, "eski_satirlar": json.dumps(eski.get("satirlar", []), ensure_ascii=False).replace("<", "\\u003c"),
        "teslim_degeri": eski.get("teslim_tarihi") or (timezone.localdate() + datetime.timedelta(days=TESLIM_GUN)).isoformat()})


def _tekrar_uyarisi(request, musteri, satirlar, paket):
    """⚠ Aynı toplu sipariş son 24 saatte girilmişse uyarı (2026-12-25)."""
    from . import tekrar

    uyari = tekrar.toplu_denetle(request, musteri, satirlar, (request.POST.get("alici") or "").strip()[:120],
                                 paket.ad[:60] if paket else "")
    if uyari:
        uyari["foto_sec"] = bool(request.FILES)
    return uyari


def _eski_satirlar(post):
    """Hatada kullanıcının yazdıkları geri gelsin."""
    satirlar = []
    for i in sorted({int(m.group(1)) for k in post.keys() if (m := re.match(r"^s-(\d+)-urun$", k))}):
        satirlar.append({a: post.get(f"s-{i}-{a}", "") for a in ("urun", "model", "renk", "en", "boy", "adet", "fiyat",
                                                                   "not", "uyari", "kalite")})
    return satirlar


def _icerik_yazisi(toplu):
    """'Eko paketi (21 halı) + 2 ek ürün' ya da '3 ürün, 5 halı'."""
    if not toplu.paket:
        return f"{len(toplu.gecerli_satirlar)} ürün, {toplu.hali_sayisi} halı"
    ek = sum(s.adet for s in toplu.ek_urunler)
    return f"{toplu.paket} paketi ({toplu.hali_sayisi - ek} halı)" + (f" + {ek} ek ürün" if ek else "")


@login_required
@permission_required("uretim.add_siparis", raise_exception=True)
def toplu_yeni(request):
    if getattr(request, "bayi", None) is not None:
        return redirect("bayi_toplu_yeni")
    fis = _fis_taslagi(request, request.POST.get("fis") or request.GET.get("fis") or "")
    if request.method != "POST":
        return _yeni_ekran(request, None, eski=fis["eski"] if fis else None, fis=fis)
    paket, satirlar, hatalar = _paketli_satirlar(request, None)
    musteri = None
    pk, yeni_ad = request.POST.get("musteri") or "", (request.POST.get("yeni_musteri") or "").strip()[:120]
    if pk.isdigit():
        musteri = Musteri.objects.filter(pk=pk).first()
    if musteri is None and not yeni_ad:
        hatalar.append("Müşteriyi seçin ya da yeni müşteri adını yazın.")
    try:
        teslim = datetime.date.fromisoformat(request.POST.get("teslim_tarihi") or "")
    except ValueError:
        teslim = None
        hatalar.append("Teslim tarihini girin.")
    if teslim and teslim < timezone.localdate():
        hatalar.append("Teslim tarihi geçmiş bir gün olamaz.")
    islem = request.POST.get("islem") or ""
    if islem not in ONAY_ISLEMLERI or not request.user.has_perm("uretim.change_siparis"):
        islem = ""
    plan = alinan = None
    try:
        plan = odeme_plani(request.POST)
        if islem and not hatalar:
            tutar = _satirlarin_tutari(satirlar, paket)
            alinan = alinan_tutar(islem, request.POST, plan, tutar, tutar)
    except OnayHatasi as e:
        hatalar.append(str(e))
    if musteri is None and yeni_ad:
        musteri = ayni_ad(Musteri.objects.all(), yeni_ad)
    uyari = None if hatalar else _tekrar_uyarisi(request, musteri, satirlar, paket)
    if hatalar or uyari:
        eski = _yazilanlar(request.POST, ("musteri", "yeni_musteri", "teslim_tarihi", "adres", "notlar", "alici")
                           + ODEME_ALANLARI)
        return _yeni_ekran(request, None, hatalar, eski, fis=fis, tekrar=uyari)
    if musteri is None:
        musteri = Musteri.objects.create(ad=yeni_ad)
    adres = (request.POST.get("adres") or "").strip()
    if adres and not (musteri.adres or "").strip():
        musteri.adres = adres[:300]
        musteri.save(update_fields=["adres"])
    toplu = toplu_olustur(musteri=musteri, satirlar=satirlar, teslim=teslim, olusturan=request.user, bayiden=False,
                          alici=(request.POST.get("alici") or "").strip(), adres=adres, odeme=plan,
                          **_paket_bilgisi(paket, request.POST.get("notlar")))
    if fis:
        _fisi_bagla(request, fis, toplu)
    if islem:
        _odeme_yaz(toplu, plan, alinan, request.user)
        eksik = eksik_rotalar(toplu)
        if eksik:  # ürünün rotası tanımlı değil: onay toplu sayfada rota seçilince
            messages.error(request, f"{toplu.no} kaydedildi ama onaylanmadı: {', '.join(map(str, eksik))}. satır(lar) için "
                                    "halı türünü (rota) seçip onaylayın." + (" Ödeme kaydedildi." if alinan else ""))
        else:
            _onayla(request, toplu, alinan)
        return redirect("toplu_detay", pk=toplu.pk)
    messages.success(request, f"{toplu.no} kaydedildi: {_icerik_yazisi(toplu)}, toplam "
                              f"{toplu.para_tutar}. Onaylayıp sipariş formunu gönderebilirsiniz.")
    return redirect("toplu_detay", pk=toplu.pk)


@login_required
def bayi_toplu_yeni(request):
    from . import bildirim
    from .bayi_views import _bayi, bayi_adina_notu

    bayi = _bayi(request)
    if request.method != "POST":
        return _yeni_ekran(request, bayi)
    paket, satirlar, hatalar = _paketli_satirlar(request, bayi)
    try:
        plan = odeme_plani(request.POST)  # bayi yalnız nasıl ödeyeceğini seçer; onay ofiste
    except OnayHatasi as e:
        hatalar.append(str(e))
    uyari = None if hatalar else _tekrar_uyarisi(request, bayi, satirlar, paket)
    if hatalar or uyari:
        return _yeni_ekran(request, bayi, hatalar, _yazilanlar(request.POST, ("adres", "notlar", "alici") + ODEME_ALANLARI),
                           tekrar=uyari)
    toplu = toplu_olustur(musteri=bayi, satirlar=satirlar,
                          teslim=timezone.localdate() + datetime.timedelta(days=TESLIM_GUN),
                          olusturan=request.user, bayiden=True, alici=(request.POST.get("alici") or "").strip(),
                          adres=(request.POST.get("adres") or "").strip(),
                          ek_not=bayi_adina_notu(request), odeme=plan, **_paket_bilgisi(paket, request.POST.get("notlar")))
    try:
        bildirim.ofise_bildir(f"🎁 Yeni {paket.ad} paketi" if paket else "🆕 Yeni toplu sipariş",
                              f"{bayi} – {_icerik_yazisi(toplu)}",
                              reverse("toplu_detay", args=[toplu.pk]))
    except Exception:
        pass
    messages.success(request, f"Toplu siparişiniz ({toplu.no}) atölyeye gönderildi: {_icerik_yazisi(toplu)}, "
                              f"toplam {toplu.para_tutar}. Onaylanınca sipariş formu size gelir.")
    return redirect(reverse("bayi_ana") + f"#ts-{toplu.pk}")


# --- 📷 kâğıt fişten sipariş (2026-12-23; ofis ve yönetici) ---

FIS_TASLAK = "fis_taslak"  # medya alt klasörü: okunup henüz kaydedilmemiş fiş fotoğrafları
FIS_TASLAK_GUN = 2


def _fis_yetkisi(request):
    if getattr(request, "bayi", None) is not None or not request.user.is_staff:
        raise PermissionDenied("Kâğıt fişten siparişi ofis ve yönetici girer.")


def _taslaklari_temizle():
    """İki günden eski, kaydedilmemiş fiş fotoğraflarını siler."""
    import time
    from pathlib import Path

    from django.conf import settings

    klasor = Path(settings.MEDIA_ROOT) / FIS_TASLAK
    if not klasor.is_dir():
        return
    sinir = time.time() - FIS_TASLAK_GUN * 86400
    for dosya in klasor.glob("*.jpg"):
        try:
            if dosya.stat().st_mtime < sinir:
                dosya.unlink()
        except OSError:
            pass


@login_required
@permission_required("uretim.add_siparis", raise_exception=True)
def fis_yukle(request):
    """Fişin fotoğrafı (1–3) → Gemini okur → dolu toplu sipariş ekranı (taslak oturumda, fotoğraf fis_taslak/)."""
    import secrets

    from django.core.files.base import ContentFile
    from django.core.files.storage import default_storage

    from . import fis_okuma, fotograf

    _fis_yetkisi(request)
    anahtar_var = bool(fis_okuma.anahtar())
    hata = ""
    if request.method == "POST":
        dosyalar = request.FILES.getlist("fis")[:3]
        if not dosyalar:
            hata = "Fişin fotoğrafını çekin ya da seçin."
        else:
            try:
                resimler = [fotograf.kucult(d) for d in dosyalar]
                urunler = list(UrunFiyati.objects.filter(aktif=True).select_related("seri"))
                okunan = fis_okuma.gemini_cagir(resimler, [u.ad for u in urunler], [p.ad for p in _paketler()])
                sonuc = fis_okuma.forma_cevir(okunan, urunler, list(Musteri.objects.order_by("ad")),
                                               list(_paketler()))
            except (fotograf.FotografHatasi, fis_okuma.FisHatasi) as e:
                hata = str(e)
            else:
                _taslaklari_temizle()
                anahtar = secrets.token_hex(8)
                yollar = [default_storage.save(f"{FIS_TASLAK}/{anahtar}_{n}.jpg", ContentFile(r))
                          for n, r in enumerate(resimler, 1)]
                taslaklar = request.session.get("fis_taslak", {})
                for eski_anahtar in list(taslaklar)[:-4]:  # oturumda en çok 5 okunmuş fiş durur
                    taslaklar.pop(eski_anahtar, None)
                taslaklar[anahtar] = {
                    "eski": sonuc["eski"], "uyarilar": sonuc["uyarilar"], "yollar": yollar,
                    "firma": sonuc["firma"], "fis_toplam": str(sonuc["fis_toplam"] or ""),
                    "hesap_toplam": str(sonuc["hesap_toplam"])}
                request.session["fis_taslak"] = taslaklar
                return redirect(reverse("toplu_yeni") + f"?fis={anahtar}")
    return render(request, "uretim/fis_yukle.html", {"anahtar_var": anahtar_var, "hata": hata})


def _fis_taslagi(request, anahtar):
    """Oturumdaki okunmuş fiş (toplu sipariş ekranı bunu doldurur) ya da None."""
    if not anahtar or getattr(request, "bayi", None) is not None:
        return None
    taslak = (request.session.get("fis_taslak") or {}).get(anahtar)
    if not taslak:
        return None
    from django.conf import settings

    return {**taslak, "anahtar": anahtar,
            "resimler": [settings.MEDIA_URL + y for y in taslak.get("yollar", [])],
            "fis_toplam_yazi": _para_yazisi(taslak.get("fis_toplam")),
            "hesap_toplam_yazi": _para_yazisi(taslak.get("hesap_toplam"))}


def _para_yazisi(deger):
    from .models import para_metni

    try:
        return para_metni(Decimal(deger), "USD") if deger else ""
    except (InvalidOperation, TypeError):
        return ""


def _fisi_bagla(request, fis, toplu):
    """Kaydedilen toplu siparişe fiş fotoğraflarını ekler, taslağı siler."""
    from django.core.files.base import ContentFile
    from django.core.files.storage import default_storage

    from .models import TopluFisi

    for yol in fis.get("yollar", [])[:TopluFisi.EN_COK]:
        try:
            with default_storage.open(yol, "rb") as f:
                icerik = f.read()
        except OSError:
            continue
        kayit = TopluFisi(toplu=toplu)
        kayit.resim.save(f"{toplu.no}.jpg", ContentFile(icerik), save=True)
        try:
            default_storage.delete(yol)
        except OSError:
            pass
    taslaklar = request.session.get("fis_taslak", {})
    taslaklar.pop(fis["anahtar"], None)
    request.session["fis_taslak"] = taslaklar
    toplu.notlar = "\n".join(p for p in (toplu.notlar, "📷 Kâğıt fişten girildi (Gemini okudu, ofis kontrol etti).") if p)
    toplu.save(update_fields=["notlar"])


# --- ofis: liste ve toplu sipariş sayfası ---


def _toplu_qs():
    return TopluSiparis.objects.select_related("musteri").prefetch_related(
        "satirlar__urun", "satirlar__katalog_modeli", "satirlar__siparis__fotograflar", "satirlar__siparis__lotlar__son_asama", "satirlar__stok_satislari",
        "odemeler", "siparisler", "fisler")


def bayi_topluleri(bayi):
    """Bayi ana sayfasındaki toplu kartlar: açılınca halı halı durum, atölye ile yazışma (ilk satırın siparişinde)."""
    from django.db.models import Prefetch

    from .models import UretimLotu

    lotlar = UretimLotu.objects.select_related("son_asama", "kalem").prefetch_related("olculer__kalem")
    topluler = list(TopluSiparis.objects.filter(musteri=bayi).exclude(durum="iptal").prefetch_related(
        "satirlar__urun", "satirlar__katalog_modeli", "odemeler", "siparisler__mesajlar__yazan",
        Prefetch("siparisler__lotlar", queryset=lotlar))[:30])
    for t in topluler:
        siparisler = {s.pk: s for s in t.siparisler.all()}
        t.hali_durumlari = [(s, siparisler[s.siparis_id].bayi_durumu()) for s in t.satirlar.all() if s.siparis_id in siparisler]
        t.yazismalar = sorted((m for s in siparisler.values() for m in s.mesajlar.all()), key=lambda m: m.zaman)
        t.mesaj_siparisi = min(siparisler, default=None)
    return topluler


RET_GUN = 14  # onaylanmayan sipariş bayinin ekranında bu kadar gün nedeniyle görünür


def son_retler():
    """Son günlerde onaylanmayan siparişler: {("sp", sipariş pk) ya da ("ts", toplu pk): neden}."""
    from .models import DuzeltmeKaydi

    retler = {}
    for k in DuzeltmeKaydi.objects.filter(tur__in=["siparis_iptal", "toplu_iptal"], geri_acildi=False,
                                          zaman__gte=timezone.now() - datetime.timedelta(days=RET_GUN)):
        if k.veri.get("ret"):
            anahtar = ("ts", k.veri["toplu"]) if k.tur == "toplu_iptal" else ("sp", k.siparis_id)
            retler.setdefault(anahtar, "" if k.neden == "Onaylanmadı" else k.neden)
    return retler


def reddedilen_topluler(bayi, retler):
    """Bayi ana sayfasında 'Onaylanmadı' kartı (halıları ve ödemesi gösterilmez)."""
    topluler = list(TopluSiparis.objects.filter(musteri=bayi, durum="iptal", pk__in=[p for t, p in retler if t == "ts"])
                    .prefetch_related("satirlar__urun", "satirlar__katalog_modeli"))
    for t in topluler:
        t.ret, t.ret_nedeni = True, retler[("ts", t.pk)]
        t.mesaj_siparisi = t.siparisler.order_by("pk").values_list("pk", flat=True).first()
    return topluler


@login_required
@permission_required("uretim.view_siparis", raise_exception=True)
def toplu_listesi(request):
    """Toplu siparişlerin tek yeri (2026-12-23): halıları Siparişler listesinde tek tek görünmez. ?suz=1: Siparişler'deki
    süzgeç (sekme, teslim, arama, gün) toplu siparişlere uygulanır."""
    from .siparis_views import suzulmus_siparisler

    topluler, sekme, suzgec = _toplu_qs(), request.GET.get("durum", ""), ""
    ara = request.GET.get("ara", "").strip()
    if request.GET.get("suz"):
        siparisler, bilgi = suzulmus_siparisler(request)
        topluler = topluler.filter(pk__in=siparisler.order_by().values("toplu_id"))
        sekme, suzgec = "", bilgi["yazi"]
    else:
        if sekme in dict(TopluSiparis.DURUM):
            topluler = topluler.filter(durum=sekme)
        else:
            sekme = ""
        if ara:
            topluler = topluler.filter(
                icerir(ara, "no", "musteri__ad", "alici", "paket", "siparisler__siparis_no")).distinct()
    return render(request, "uretim/toplu_listesi.html", {
        "topluler": topluler[:200], "sekme": sekme, "ara": ara, "suzgec": suzgec,
        "sekmeler": [("", "Hepsi")] + TopluSiparis.DURUM,
        "onay_sayisi": TopluSiparis.objects.filter(durum="onay").count(),
        "odeme_formu": TopluOdemeForm(prefix="odeme", initial={"tarih": timezone.localdate()})
        if request.user.has_perm("uretim.change_siparis") else None})


class TopluOdemeForm(OdemeForm):
    class Meta(OdemeForm.Meta):
        model = TopluOdeme


@login_required
@permission_required("uretim.view_siparis", raise_exception=True)
def toplu_detay(request, pk):
    toplu = get_object_or_404(_toplu_qs(), pk=pk)
    degistirir = request.user.has_perm("uretim.change_siparis")
    from . import uyarilar
    rotalar = uyarilar.rota_haritasi()
    for satir in toplu.satirlar.all():  # her halının şu an nerede olduğu (2026-12-23)
        satir.konumlar = []
        if satir.siparis_id and satir.siparis.durum not in ("onay", "odeme", "iptal", "sevk"):
            for lot in satir.siparis.lotlar.all():
                if lot.durum != "iptal":
                    uyarilar.rotayi_tak(lot, rotalar)
                    satir.konumlar.append(lot.konum_metni)
    from .bayi_views import uygulamada_mi
    kalan = toplu.kalan
    istenen = toplu.istenen_odeme
    varsayilan = (istenen - toplu.odenen) if toplu.durum == "odeme" and istenen else kalan
    hazir = [s for s in toplu.acik_siparisler() if s.durum == "tamamlandi"]
    wa = request.session.get("wa_haber")
    if wa and wa.get("toplu") == toplu.pk:
        del request.session["wa_haber"]
    else:
        wa = None
    return render(request, "uretim/toplu_detay.html", {
        **_odeme_ekrani({"odeme_sekli": toplu.odeme_sekli, "cek_no": toplu.cek_no,
                         "cek_vade": toplu.cek_vade.isoformat() if toplu.cek_vade else "", "alinan": ""}, True),
        "toplu": toplu, "degistirir": degistirir, "wa_haber": wa["adres"] if wa else None,
        "wa_gitti": bool(wa and wa.get("gitti")), "bayili": uygulamada_mi(toplu.musteri),
        "turler": HaliTuru.objects.filter(aktif=True),
        "odeme_formu": TopluOdemeForm(prefix="odeme", initial={"tarih": timezone.localdate()}) if degistirir else None,
        "odeme_varsayilan": varsayilan if varsayilan and varsayilan > 0 else None,
        "hazir": hazir, "bekleyen": [s for s in toplu.acik_siparisler() if s.durum not in ("tamamlandi", "sevk")],
        "post": _post_karti(toplu, degistirir),
        "ayar_eksik": not (SistemAyari.yukle().banka_bilgisi.strip()),
    })


# --- bayiye haber ---


def form_adresi(request, toplu):
    return request.build_absolute_uri(reverse("toplu_formu", args=[toplu.pk]))


def _haber(request, toplu, baslik, metin):
    from .bayi_views import bayiye_haber

    ilk = toplu.siparisler.order_by("pk").first()
    gitti = False
    if ilk is not None:
        gitti = bayiye_haber(request, ilk, baslik, metin)
        wa = request.session.get("wa_haber")
        if wa:
            wa["toplu"] = toplu.pk
            request.session["wa_haber"] = wa
    return gitti


def form_metni(request, toplu):
    satirlar = [f"💰 Toplu siparişiniz ({toplu.no}) uygun. Tutar: {toplu.para_tutar}"
                + (f" (%{Decimal(str(toplu.indirim)).normalize():f} indirimli)" if toplu.indirim else "") + "."]
    if toplu.on_odeme and toplu.on_odeme < toplu.tutar:
        satirlar.append(f"Ön ödeme: {toplu.para_on_odeme} (kalanı sevkte).")
    satirlar.append("Ödemeniz gelince siparişiniz üretime alınır. "
                    f"Planlanan teslim tarihi: {toplu.teslim_tarihi:%d.%m.%Y}.")
    banka = SistemAyari.yukle().banka_bilgisi.strip()
    if banka:
        satirlar.append("Havale bilgisi:\n" + banka)
    from .bayi_views import uygulamada_mi

    if uygulamada_mi(toplu.musteri):
        satirlar.append("Sipariş formu: " + form_adresi(request, toplu))
    return "\n".join(satirlar)


def tesekkur_metni(toplu, odeme=None):
    tel = SistemAyari.yukle().temsilci_telefon.strip()
    satirlar = [f"✅ Toplu siparişiniz ({toplu.no}) onaylandı ve üretime alındı."]
    if odeme is not None:
        satirlar.append(f"Ödemeniz alındı: {toplu.para(odeme)}."
                        + (f" Kalan: {toplu.para_kalan}." if toplu.kalan else ""))
    elif toplu.odenen:
        satirlar.append(f"Alınan ödemeniz: {toplu.para_odenen}." + (f" Kalan: {toplu.para_kalan}." if toplu.kalan else ""))
    satirlar.append(f"Bizi tercih ettiğiniz için teşekkür ederiz. Termin tarihiniz: {toplu.teslim_tarihi:%d.%m.%Y}. "
                    "Termin tarihinden iki gün önce olası durumlar için müşteri temsilcimizi arayabilirsiniz"
                    + (f": {tel}" if tel else "") + ".")
    satirlar.append("Teşekkürler.")
    return "\n".join(satirlar)


# --- onay / ödeme / sevk ---


@transaction.atomic
def uretime_al(toplu, kullanici=None):
    """Bütün satırların siparişleri üretime: halılar istasyonlara düşer, dana post (rotasız) 'Tamamlandı' olur ve
    siparişteki kalite ve renge uyan tek çeşit varsa stoktan düşülür; yoksa ofis seçer. Uyarı yazılarını döndürür."""
    from . import servisler
    from .tasarim_views import uretime_al as siparis_uretime_al

    uyarilar, bekleyen = [], 0
    toplu.durum = "acik"
    toplu.save(update_fields=["durum"])
    for satir in toplu.satirlar.select_related("urun__stok_turu", "siparis", "toplu__musteri"):
        s = satir.siparis
        if s is None or s.durum not in ("onay", "odeme"):
            continue
        if satir.adetle or s.hali_turu_id is None and satir.urun.hali_turu_id is None:
            s.durum = "tamamlandi"
            s.save(update_fields=["durum"])
            fis = servisler.adetli_stoktan_kendiliginden(satir, kullanici) if satir.stok_eksik else None
            if fis is not None:
                uyarilar.append("✓ " + _dusum_yazisi(satir, fis))
            bekleyen += satir.stok_eksik
        else:
            siparis_uretime_al(s)
    if bekleyen:
        uyarilar.append(f"🐄 {bekleyen} dana post stoktan düşülmeyi bekliyor: bu sayfadaki 'Dana post' kutusunda hangi "
                        "kalite ve renkten verildiğini yazın.")
    return uyarilar


def _uretime_gecir(request, toplu, odeme=None, not_=""):
    for uyari in uretime_al(toplu, request.user):
        messages.warning(request, uyari)
    return _haber(request, toplu, f"✅ {toplu.no} üretime alındı",
           tesekkur_metni(toplu, odeme) + (f"\nAtölyenin notu: {not_.strip()}" if (not_ or "").strip() else ""))


@transaction.atomic
def _onay_kaydet(toplu, request, islem, teslim, indirim, on_odeme, yeni):
    """Onay kartındaki teslim, indirim, fiyat, rota ve ödeme şeklini kaydeder; ödeme bilgisi yanlışsa hiçbirini kaydetmez.
    Dönen: (ödeme planı, şimdi alınan tutar, rotası eksik satırlar)."""
    toplu.teslim_tarihi, toplu.indirim, toplu.on_odeme = teslim, indirim, on_odeme
    for satir in toplu.satirlar.select_related("urun", "siparis"):
        fiyat, tur = yeni[satir.pk]
        satir.birim_fiyat = fiyat
        satir.save(update_fields=["birim_fiyat"])
        s = satir.siparis
        if s is not None:
            s.teslim_tarihi = teslim
            if not satir.adetle:
                s.hali_turu = tur or s.hali_turu
            s.save(update_fields=["teslim_tarihi", "hali_turu"])
            SiparisKalemi.objects.filter(siparis=s).update(birim_fiyat=fiyat)
    if on_odeme is not None and on_odeme > toplu.tutar:
        raise OnayHatasi(f"İstenen ön ödeme ({toplu.para(on_odeme)}) tutardan ({toplu.para_tutar}) büyük olamaz.")
    if "odeme_sekli" in request.POST or "cek_no" in request.POST:
        plan = odeme_plani(request.POST)
        for alan, deger in plan.items():
            setattr(toplu, alan, deger)
    plan = {"odeme_sekli": toplu.odeme_sekli, "cek_no": toplu.cek_no, "cek_vade": toplu.cek_vade}
    alinan = None
    if islem in ONAY_ISLEMLERI:
        alinan = alinan_tutar(islem, request.POST, plan, toplu.tutar, toplu.kalan)
    toplu.save(update_fields=["teslim_tarihi", "indirim", "on_odeme", "odeme_sekli", "cek_no", "cek_vade"])
    return plan, alinan, eksik_rotalar(toplu)


@require_POST
@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def toplu_onay(request, pk):
    toplu = get_object_or_404(TopluSiparis, pk=pk, durum="onay")
    islem = request.POST.get("islem") or ""
    if islem == "onayla":
        islem = "odemesiz"
    not_ = (request.POST.get("ofis_notu") or "").strip()[:1000]
    if islem == "reddet":
        from . import servisler
        servisler.toplu_iptal(toplu=toplu, kullanici=request.user, neden=not_ or "Onaylanmadı", ret=True)
        gitti = _haber(request, toplu, f"❌ {toplu.no} onaylanmadı", f"❌ Toplu siparişiniz ({toplu.no}) onaylanmadı."
               + (f"\nAtölyenin notu: {not_}" if not_ else "") + "\nSorunuz varsa atölyeye yazabilirsiniz.")
        messages.info(request, f"{toplu.no} onaylanmadı; {haber_sonu(gitti, 'bayiye bildirildi')}")
        if toplu.odenen:
            messages.warning(request, f"Bu siparişe {toplu.para(toplu.odenen)} ödeme alınmıştı; iadesini unutmayın.")
        return redirect("toplu_detay", pk=pk)
    hatalar = []
    try:
        teslim = datetime.date.fromisoformat(request.POST.get("teslim_tarihi") or "")
    except ValueError:
        teslim = None
        hatalar.append("Teslim tarihini girin.")
    if teslim and teslim < timezone.localdate():
        hatalar.append("Teslim tarihi geçmiş bir gün olamaz.")
    indirim = _ondalik(request.POST.get("indirim") or "0")
    if indirim is None or not (0 <= indirim <= 100):
        hatalar.append("İndirim 0 ile 100 arasında olmalı.")
    on_odeme = None
    if (request.POST.get("on_odeme") or "").strip():
        on_odeme = _para_oku(request.POST["on_odeme"])
        if on_odeme is None:
            hatalar.append("İstenen ön ödeme anlaşılmadı; yalnız sayı yazın.")
        on_odeme = on_odeme or None
    turler = {t.pk: t for t in HaliTuru.objects.filter(aktif=True)}
    yeni = {}
    for satir in toplu.satirlar.select_related("urun", "siparis"):
        fiyat = _para_oku(request.POST.get(f"fiyat_{satir.pk}") or str(satir.birim_fiyat))
        if fiyat is None or fiyat < 0:
            hatalar.append(f"{satir.sira}. satır: fiyatı kontrol edin.")
            continue
        tur = request.POST.get(f"tur_{satir.pk}") or ""
        yeni[satir.pk] = (fiyat, turler.get(int(tur)) if tur.isdigit() else None)
    if islem not in ONAY_ISLEMLERI + ("odeme",):
        hatalar.append("Onay düğmelerinden birini seçin.")
    if hatalar:
        messages.error(request, " ".join(hatalar))
        return redirect("toplu_detay", pk=pk)
    try:
        plan, alinan, eksik_tur = _onay_kaydet(toplu, request, islem, teslim, indirim, on_odeme, yeni)
    except OnayHatasi as e:
        messages.error(request, str(e))
        return redirect(reverse("toplu_detay", args=[pk]) + "#onay")
    if eksik_tur:
        messages.error(request, f"{', '.join(map(str, eksik_tur))}. satır(lar) için halı türünü (rota) seçin.")
        return redirect("toplu_detay", pk=pk)
    if islem == "odeme":
        if not toplu.tutar:
            messages.error(request, "Tutar sıfır; sipariş formu gönderilemez (ya da 'Ödemesiz onayla').")
            return redirect("toplu_detay", pk=pk)
        if toplu.odeme_tamam:  # ödeme onaydan önce alınmış (2026-12-23) → beklemeden üretime
            _uretime_gecir(request, toplu, not_=not_)
            messages.success(request, f"{toplu.no}: istenen ödeme zaten alınmış; halılar üretime alındı.")
            return redirect("toplu_detay", pk=pk)
        toplu.durum = "odeme"
        toplu.save(update_fields=["durum"])
        toplu.siparisler.filter(durum="onay").update(durum="odeme")
        gitti = _haber(request, toplu, f"💰 {toplu.no}: sipariş formu",
               form_metni(request, toplu) + (f"\nAtölyenin notu: {not_}" if not_ else ""))
        messages.success(request, f"{toplu.no}: " + (
            "sipariş formu bayiye gönderildi; ödeme bekleniyor." if gitti else
            "ödeme bekleniyor. Müşterinin uygulama hesabı yok, form gitmedi: 📄 Sipariş formu'nu açıp siz gönderin."))
        return redirect("toplu_detay", pk=pk)
    _odeme_yaz(toplu, plan, alinan, request.user)
    _onayla(request, toplu, alinan, not_)
    return redirect("toplu_detay", pk=pk)


@require_POST
@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def toplu_odeme_ekle(request, pk):
    toplu = get_object_or_404(TopluSiparis, pk=pk)
    from .odeme_views import geri_adresi
    geri = geri_adresi(request, reverse("toplu_detay", args=[pk]) + ("#onay" if toplu.durum == "onay" else "#odeme"))
    if toplu.durum == "iptal":  # 2026-12-23: onaydan önce de ödeme alınabilir
        messages.error(request, "İptal edilmiş toplu siparişe ödeme girilemez.")
        return redirect(geri)
    form = TopluOdemeForm(request.POST, prefix="odeme")
    if not form.is_valid():
        messages.error(request, "Ödeme kaydedilmedi: " + " ".join(e for l in form.errors.values() for e in l))
        return redirect(geri)
    fazla = fazla_odeme(toplu, form.cleaned_data["tutar"])
    if fazla:
        messages.error(request, fazla)
        return redirect(geri)
    odeme = form.save(commit=False)
    odeme.toplu, odeme.giren = toplu, request.user
    odeme.save()
    toplu = TopluSiparis.objects.get(pk=pk)
    if toplu.durum == "odeme" and toplu.odeme_tamam:
        gitti = _uretime_gecir(request, toplu, odeme.tutar)
        messages.success(request, f"{toplu.no}: {toplu.para(odeme.tutar)} ödeme kaydedildi; halılar üretime alındı, "
                                  + haber_sonu(gitti))
    else:
        if toplu.durum == "odeme" and toplu.istenen_odeme:
            _haber(request, toplu, f"💰 {toplu.no} ödemeniz alındı",
                   f"💰 {toplu.para(odeme.tutar)} ödemeniz alındı. Üretime geçmek için kalan: "
                   f"{toplu.para(toplu.istenen_odeme - toplu.odenen)}.")
        ek = " Onaydan sonra istenen ödeme tamamsa halılar doğrudan üretime geçer." if toplu.durum == "onay" else ""
        messages.success(request, f"{toplu.no}: {toplu.para(odeme.tutar)} {odeme.get_yontem_display().lower()} "
                                  f"ödeme kaydedildi.{ek}")
    return redirect(geri)


@require_POST
@login_required
def toplu_odeme_sil(request, pk):
    if not request.user.is_superuser:
        raise PermissionDenied
    odeme = get_object_or_404(TopluOdeme, pk=pk)
    toplu = odeme.toplu
    odeme.delete()
    messages.info(request, f"{toplu.no}: {toplu.para(odeme.tutar)} ödeme kaydı silindi.")
    return redirect(reverse("toplu_detay", args=[toplu.pk]) + ("#onay" if toplu.durum == "onay" else "#odeme"))


@require_POST
@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def toplu_odemesiz(request, pk):
    toplu = get_object_or_404(TopluSiparis, pk=pk, durum="odeme")
    gitti = _uretime_gecir(request, toplu, not_=request.POST.get("not", ""))
    messages.success(request, f"{toplu.no} ödeme beklenmeden üretime alındı; {haber_sonu(gitti)}")
    return redirect("toplu_detay", pk=pk)


@require_POST
@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def toplu_iptal(request, pk):
    """🗑 Onaylanmış toplu siparişi iptal et (kullanıcı 2026-12-23: 'silemiyorum')."""
    from . import servisler

    toplu = get_object_or_404(TopluSiparis, pk=pk)
    neden = (request.POST.get("neden") or "").strip()
    try:
        kayit = servisler.toplu_iptal(toplu=toplu, kullanici=request.user, neden=neden)
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
        return redirect(reverse("toplu_detay", args=[pk]) + "#iptal")
    messages.success(request, f"{kayit.metin}. İşleri istasyonlardan kalktı, malzemesi stoğa döndü.")
    if toplu.odenen:
        messages.warning(request, f"Bu siparişe {toplu.para(toplu.odenen)} ödeme alınmıştı; iadesini unutmayın.")
    if request.POST.get("haber"):
        _haber(request, toplu, f"❌ {toplu.no} iptal edildi", f"❌ Toplu siparişiniz ({toplu.no}) iptal edildi."
               + "\nSorunuz varsa atölyeye yazabilirsiniz.")
    return redirect("toplu_detay", pk=pk)


@require_POST
@login_required
def toplu_sil(request, pk):
    """Yönetici: iptal edilmiş (deneme) toplu siparişi ödemeleriyle birlikte tamamen siler."""
    from . import servisler

    toplu = get_object_or_404(TopluSiparis, pk=pk)
    try:
        messages.success(request, servisler.toplu_sil(toplu=toplu, kullanici=request.user) + ".")
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
        return redirect("toplu_detay", pk=pk)
    return redirect("toplu_listesi")


@require_POST
@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def toplu_sevk(request, pk):
    """Hazır (tamamlanmış) halıların hepsi birlikte sevk edilir; bayiye tek haber."""
    toplu = get_object_or_404(TopluSiparis, pk=pk, durum="acik")
    hazir = [s for s in toplu.acik_siparisler() if s.durum == "tamamlandi"]
    if not hazir:
        messages.error(request, "Sevke hazır halı yok.")
        return redirect("toplu_detay", pk=pk)
    kalan = toplu.kalan
    if kalan and not request.POST.get("eksik_tamam"):
        messages.error(request, f"{toplu.no}: ödemesi eksik (kalan {toplu.para(kalan)}). Yine de sevk etmek için "
                                "'Ödeme eksik, yine de sevk et' kutusunu işaretleyin.")
        return redirect(reverse("toplu_detay", args=[pk]) + "#sevk")
    bilgi = (request.POST.get("sevk_bilgisi") or "").strip()[:200]
    bugun = timezone.localdate()
    with transaction.atomic():
        for s in hazir:
            s.durum, s.sevk_tarihi, s.sevk_bilgisi = "sevk", bugun, bilgi
            s.save(update_fields=["durum", "sevk_tarihi", "sevk_bilgisi"])
        toplu.sevk_bilgisi, toplu.sevk_tarihi = bilgi, bugun
        if all(s.durum == "sevk" for s in toplu.acik_siparisler()):
            toplu.durum = "sevk"
        toplu.save(update_fields=["durum", "sevk_bilgisi", "sevk_tarihi"])
    hali = sum(s.adet or 1 for s in hazir)
    metin = (f"🚚 Toplu siparişinizden ({toplu.no}) {hali} ürün yola çıktı."
             + (f"\nKargo / araç: {bilgi}" if bilgi else "")
             + (f"\nKalan ödeme: {toplu.para(toplu.kalan)}." if toplu.kalan else ""))
    _haber(request, toplu, f"🚚 {toplu.no} yola çıktı", metin + "\nTeşekkürler.")
    messages.success(request, f"{toplu.no}: {len(hazir)} sipariş ({hali} ürün) sevk edildi.")
    return redirect("toplu_detay", pk=pk)


@require_POST
@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def toplu_stok_dus(request, pk):
    """🐄 Toplu siparişin dana post satırı stoktan düşülür."""
    satir = get_object_or_404(TopluSatir.objects.select_related("urun__stok_turu", "toplu__musteri", "siparis"), pk=pk)
    geri = redirect(reverse("toplu_detay", args=[satir.toplu_id]) + "#post")
    if satir.toplu.durum in ("onay", "odeme", "iptal") or not satir.stok_eksik:
        return redirect("toplu_detay", pk=satir.toplu_id)
    stoktan_dus(request, satir)
    return geri


def stoktan_dus(request, satir):
    """🐄 Dana post: ofis hangi kalite / renkten kaç adet verildiğini yazar (adet_<çeşit>), stoktan satış fişiyle düşer.
    Listede olmayan stok numarasıyla da düşülür (stok_no + stok_adet). satir: TopluSatir ya da tekli Siparis."""
    from . import servisler

    cesitler, _ = servisler.adetli_stoklar(satir.post_urunu)
    kayit = {stok.pk: c for c in cesitler for stok, _ in c["stoklar"]}  # sayfa açıkken eski kayıt bitmiş olabilir
    secimler = []
    try:
        for alan, deger in request.POST.items():
            m = re.match(r"^adet_(\d+)$", alan)
            if not m or not deger.strip() or deger.strip() == "0":
                continue
            if not deger.strip().isdigit():
                raise ValidationError("Adedi tam sayı olarak yazın.")
            if int(m.group(1)) not in kayit:
                raise ValidationError("Stok bu arada değişti; sayfadaki yeni sayılara bakıp yeniden yazın.")
            secimler.append((kayit[int(m.group(1))], int(deger)))
        no, adet = (request.POST.get("stok_no") or "").strip(), (request.POST.get("stok_adet") or "").strip()
        if no or adet:
            stok = stok_bul(no) if no else None
            if stok is None or not adet.isdigit() or not int(adet):
                raise ValidationError("Stok numarasını (BNN-…) ve adedini yazın.")
            if stok.kalan_adet is None:
                raise ValidationError(f"{stok.lot_no}: bu stokta adet yazılı değil.")
            secimler.append(({"ad": stok.lot_no, "kalan": stok.kalan_adet, "stoklar": [(stok, stok.kalan_adet)]}, int(adet)))
        fis = servisler.adetli_stoktan_dus(satir, secimler, request.user)
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
        return
    messages.success(request, _dusum_yazisi(satir, fis) + (f" Kalan {satir.stok_eksik} adet bekliyor." if satir.stok_eksik else ""))


@require_POST
@login_required
@permission_required("uretim.change_siparis", raise_exception=True)
def post_stok_adedi(request, stok_pk):
    """m² ile girilmiş post stoğunun şu anki adedi yazılır; sonra adetle düşülür."""
    from . import servisler

    stok = get_object_or_404(HamDeriGirisi, pk=stok_pk)
    adet = (request.POST.get("adet") or "").strip()
    try:
        if not adet.isdigit():
            raise ValidationError("Kaç adet olduğunu tam sayı olarak yazın.")
        servisler.stok_adedini_yaz(stok, int(adet))
        messages.success(request, f"{stok.lot_no} · {stok.cesit_metni}: {stok.kalan_adet} adet olarak kaydedildi.")
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
    from .odeme_views import geri_adresi

    return redirect(geri_adresi(request, reverse("satis_listesi")) + "#post")


def _dusum_yazisi(satir, fis):
    """'Dana post: 10 adet A kalite, 5 adet B kalite stoktan düşüldü (SF-…).'"""
    from . import servisler

    adetler = {}
    for d in fis.satirlar():
        kalite = servisler.stok_kalitesi(d.ham_deri)
        ad = " · ".join(p for p in (d.ham_deri.renk or d.ham_deri.model, f"{kalite} kalite" if kalite else "") if p)
        adetler[ad or str(d.ham_deri.deri_turu)] = adetler.get(ad or str(d.ham_deri.deri_turu), 0) - d.adet
    return f"{satir.post_urunu.ad}: " + ", ".join(f"{n} adet {ad}" for ad, n in adetler.items()) + f" stoktan düşüldü ({fis.fis_no})."


def _post_karti(toplu, degistirir):
    """Toplu sayfadaki '🐄 stoktan düş' kartı."""
    if not degistirir or toplu.durum in ("onay", "odeme", "iptal"):
        return None
    return post_karti([(s, f"{s.sira}. satır: {s.aciklama}", reverse("toplu_stok_dus", args=[s.pk]))
                       for s in toplu.satirlar.all() if s.stok_eksik], reverse("toplu_detay", args=[toplu.pk]))


def post_karti(bekleyen, geri):
    """'_post_dus.html' verisi: düşülmeyi bekleyen satırlar [(satır ya da tekli sipariş, yazı, adres)] + stoktaki çeşitler
    (istenen kalite / renk önde). Bekleyen yoksa None. geri: kayıttan sonra dönülecek sayfa."""
    from . import servisler
    from .stok_birlestir import kucuk

    if not bekleyen:
        return None
    cesitler, adetsiz = servisler.adetli_stoklar(bekleyen[0][0].post_urunu)
    satirlar = []
    for s, ad, adres in bekleyen:
        uyar = lambda c, s=s: (bool(s.kalite) and c["kalite"] == s.kalite) + (kucuk(s.renk_notu) in c["adlar"])  # noqa: E731
        satirlar.append({"satir": s, "ad": ad, "adres": adres, "eksik": s.stok_eksik, "cesitler": sorted(cesitler, key=lambda c: -uyar(c))})
    return {"satirlar": satirlar, "cesitler": cesitler, "adetsiz": adetsiz, "geri": geri, "eksik": sum(x["eksik"] for x in satirlar),
            "stokta": sum(c["kalan"] for c in cesitler)}


# --- sipariş formu (bayi ve ofis) ---


def _formun_toplusu(request, pk):
    bayi = getattr(request, "bayi", None)
    qs = _toplu_qs()
    if bayi is not None:
        return get_object_or_404(qs, pk=pk, musteri=bayi)
    if request.user.has_perm("uretim.view_siparis"):
        return get_object_or_404(qs, pk=pk)
    raise PermissionDenied


@login_required
def toplu_formu(request, pk):
    toplu = _formun_toplusu(request, pk)
    bayi_ekrani = getattr(request, "bayi", None) is not None
    surum = f"{toplu.tutar}-{toplu.odenen}-{len(toplu.gecerli_satirlar)}-{toplu.durum}-{toplu.indirim}"
    from . import siparis_formu_cizim

    return render(request, "uretim/siparis_formu.html", {
        "sayfalar": range(1, siparis_formu_cizim.sayfa_sayisi(toplu) + 1),
        "siparis": toplu, "bayi_ekrani": bayi_ekrani, "surum": zlib.crc32(surum.encode()),
        "pdf_adres": reverse("toplu_formu_dosya", args=[pk, "pdf"]),
        "jpg_adres": reverse("toplu_formu_dosya", args=[pk, "jpg"]),
        "geri_adres": reverse("bayi_ana") + f"#ts-{pk}" if bayi_ekrani else reverse("toplu_detay", args=[pk])})


@login_required
def toplu_formu_dosya(request, pk, tur):
    from . import siparis_formu_cizim

    if tur not in ("pdf", "jpg"):
        raise Http404
    toplu = _formun_toplusu(request, pk)
    ayar = SistemAyari.yukle()
    if tur == "pdf":
        yanit = HttpResponse(siparis_formu_cizim.pdf(toplu, ayar), content_type="application/pdf")
        yer = "inline" if request.GET.get("ac") else "attachment"
        yanit["Content-Disposition"] = f'{yer}; filename="{toplu.no}_siparis_formu.pdf"'
    else:
        yanit = HttpResponse(siparis_formu_cizim.jpeg(toplu, ayar, sayfa=request.GET.get("sayfa")), content_type="image/jpeg")
    yanit["Cache-Control"] = "private, no-cache"
    return yanit


# --- fiyat listesi ---


@login_required
@permission_required("uretim.view_siparis", raise_exception=True)
def fiyat_listesi(request):
    """Ofis görür; fiyatı yalnız yönetici değiştirir."""
    urunler = list(UrunFiyati.objects.select_related("seri", "hali_turu"))
    if request.method == "POST":
        if not request.user.is_superuser:
            raise PermissionDenied("Fiyatları yönetici değiştirir.")
        hatalar, degisen = [], 0
        for u in urunler:
            fiyat = _para_oku(request.POST.get(f"fiyat_{u.pk}"))
            aktif = bool(request.POST.get(f"aktif_{u.pk}"))
            if fiyat is None or fiyat < 0:
                hatalar.append(u.ad)
                continue
            if fiyat != u.fiyat or aktif != u.aktif:
                u.fiyat, u.aktif = fiyat, aktif
                u.save(update_fields=["fiyat", "aktif"])
                degisen += 1
        if hatalar:
            messages.error(request, "Fiyatı okunamadı: " + ", ".join(hatalar))
        else:
            messages.success(request, f"Fiyat listesi kaydedildi ({degisen} değişiklik). Yeni siparişlerde geçerli.")
        return redirect("fiyat_listesi")
    return render(request, "uretim/fiyat_listesi.html", {"urunler": urunler})


# --- 🎁 Fuar paketleri (2026-12-22) ---


def _paketler():
    from .models import Paket

    return Paket.objects.filter(aktif=True).prefetch_related("kalemler__urun", "kalemler__katalog_modeli")


@login_required
def paket_listesi(request):
    """Paketler: ofis ve bayi görür (bayi fiyatı görür); yönetici düzenleme bağlantısını görür."""
    bayi = getattr(request, "bayi", None)
    if bayi is None and not request.user.has_perm("uretim.view_siparis"):
        raise PermissionDenied
    return render(request, "uretim/paket_listesi.html", {"paketler": _paketler(), "bayi_ekrani": bayi is not None})


def paket_satirlari(paket, post):
    """Paket kalemleri + seçilen renkler → toplu sipariş satırları. Renk yalnız kalemin verdiği renklerden seçilir;
    her halı kendi satırıdır (kullanıcı 2026-12-23), adetle satılan (dana post) tek satır."""
    satirlar, hatalar = [], []
    for k in paket.kalemler.all():
        izinli = k.renk_listesi
        temel = {"urun": k.urun, "model": k.katalog_modeli, "en": k.en_cm, "boy": k.boy_cm, "adet": 1, "foto": None}
        if k.adetle:
            satirlar.append({**temel, "renk": izinli[0] if izinli else "karışık", "en": None, "boy": None, "adet": k.adet})
            continue
        for no, varsayilan in k.yuvalar():
            renk = (post.get(f"k{k.pk}-{no}") or varsayilan).strip()
            if renk and izinli and renk not in izinli:
                hatalar.append(f"{k.urun.ad}: '{renk}' bu pakette yok.")
                renk = varsayilan
            satirlar.append({**temel, "renk": renk})
    return satirlar, hatalar


@login_required
def paket_siparis(request, pk):
    """Paketler sayfasındaki 'Bu paketi sipariş ver' → paket seçili toplu sipariş ekranı (ek ürün de eklenir)."""
    get_object_or_404(_paketler(), pk=pk)
    ekran = "bayi_toplu_yeni" if getattr(request, "bayi", None) is not None else "toplu_yeni"
    return redirect(reverse(ekran) + f"?paket={pk}")
