"""Personel ve aşama raporları için sorgular."""

from datetime import datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db.models.functions import Coalesce
from django.db.models import Count, DurationField, ExpressionWrapper, F, OuterRef, Subquery, Sum
from django.utils import timezone

from .models import IslemKaydi, UretimLotu, hat_turleri


def _aralik(baslangic, bitis):
    tz = timezone.get_current_timezone()
    bas = timezone.make_aware(datetime.combine(baslangic, time.min), tz)
    son = timezone.make_aware(datetime.combine(bitis + timedelta(days=1), time.min), tz)
    return bas, son


def tamamlanan_islemler(baslangic, bitis):
    bas, son = _aralik(baslangic, bitis)
    return IslemKaydi.objects.filter(bitis__gte=bas, bitis__lt=son)


def _ozet(qs, *gruplar):
    sure = ExpressionWrapper(F("bitis") - F("baslangic"), output_field=DurationField())
    satirlar = (
        qs.values(*gruplar)
        .annotate(
            islem_sayisi=Count("id"),
            hali_sayisi=Sum(Coalesce("hali_adedi", "lot__adet")),  # bir işte birden çok halı olabilir (2026-12-31)
            giris_kg=Sum("giris_kg"),
            cikis_kg=Sum("cikis_kg"),
            giris_m2=Sum("giris_m2"),
            cikis_m2=Sum("cikis_m2"),
            toplam_sure=Sum(sure),
        )
        .order_by(*gruplar)
    )
    sonuc = []
    for s in satirlar:
        # SQLite ondalık toplamı 14 haneyle verir ('7,58000000000000') → 2 hane (2026-12-23)
        for alan in ("giris_kg", "cikis_kg", "giris_m2", "cikis_m2"):
            s[alan] = iki_hane(s[alan])
        s["fire_kg"] = s["giris_kg"] - s["cikis_kg"]
        s["fire_m2"] = s["giris_m2"] - s["cikis_m2"]
        s["saat"] = saat_sayisi(s["toplam_sure"])
        s["fire_yuzde_m2"] = (s["fire_m2"] / s["giris_m2"] * 100).quantize(Decimal("0.1")) if s["giris_m2"] else None
        sonuc.append(s)
    return sonuc


IKI_HANE = Decimal("0.01")


def iki_hane(deger):
    """Ondalık sayıyı virgülden sonra 2 haneye yuvarlar (boşsa 0,00)."""
    return Decimal(deger or 0).quantize(IKI_HANE, rounding=ROUND_HALF_UP)


def saat_sayisi(sure):
    """Süre → toplanabilir saat sayısı (3 sa 7 dk → 3,12); Excel için."""
    if not sure:
        return Decimal("0.00")
    return (Decimal(sure.total_seconds()) / 3600).quantize(IKI_HANE, rounding=ROUND_HALF_UP)


def personel_ozeti(baslangic, bitis):
    """Her çalışanın bitirdiği işlemler: iş, panodaki gibi BİTİREN kişinin hanesine yazılır (2026-12-30; önce başlatandı)."""
    return _kisi_ozeti(baslangic, bitis)


def _kisi_ozeti(baslangic, bitis, *gruplar):
    qs = tamamlanan_islemler(baslangic, bitis).annotate(kisi=Coalesce("bitiren__ad_soyad", "personel__ad_soyad"))
    satirlar = _ozet(qs, "kisi", *gruplar)
    for s in satirlar:
        s["personel__ad_soyad"] = s["kisi"]
    return satirlar


def _biten_islemler(baslangic, bitis):
    """Aralıkta halıyı bitiren işlemler: tamamlanan işin en son bitirilen işlemi (iş başına bir tane)."""
    son = IslemKaydi.objects.filter(lot=OuterRef("lot"), bitis__isnull=False).order_by("-bitis", "-pk").values("pk")[:1]
    return (tamamlanan_islemler(baslangic, bitis).filter(lot__durum="tamamlandi", pk=Subquery(son))
            .select_related("lot__siparis").prefetch_related("lot__olculer__kalem"))


def _hali_m2(lot, m2=None):
    """İşteki halıların m²'si: ölçü satırlarından; ölçüsü yoksa verilen (ya da işin mevcut) m²."""
    return lot.net_m2 if lot.olculer.all() else (m2 if m2 is not None else lot.mevcut_m2) or Decimal(0)


def _tamir_m2(lot):
    """Tamirdeki bir halının m²'si. Tamir çok halılı bir işten açıldıysa işin m²'si halı sayısına bölünür."""
    kaynak = getattr(getattr(lot, "tamir_kaydi", None), "kaynak_lot", None)
    return (_hali_m2(kaynak) / kaynak.adet if kaynak is not None else lot.baslangic_m2 or Decimal(0)) * lot.adet


HALI_TOPLAMLARI = [("biten", "Biten halı"), ("tamir_biten", "Tamiri biten"), ("uretimde", "Şu an üretimde"),
                   ("tamirde", "Şu an tamirde")]


def hali_toplamlari(baslangic, bitis):
    """Hat hat halı sayısı ve m² (2026-12-30, kullanıcı): aralıkta biten ve tamiri biten halılar + şu an üretimde ve
    tamirde olanlar. Tamirler biten / üretimdeki halıya katılmaz; hat halının türünden (türü boş olan suni deri).
    Sonuç: {"biten": {"suni": {"hali", "m2"}, "deri": …, "toplam": …}, …}"""
    deri = set(hat_turleri("deri"))
    sonuc = {k: {h: {"hali": 0, "m2": Decimal(0)} for h in ("suni", "deri", "toplam")} for k, _ in HALI_TOPLAMLARI}

    def ekle(kod, lot, m2):
        hat = "deri" if lot.siparis_id and lot.siparis.hali_turu_id in deri else "suni"
        for h in (hat, "toplam"):
            sonuc[kod][h]["hali"] += lot.adet
            sonuc[kod][h]["m2"] += m2

    tamir_ayrinti = ("lot__tamir_kaydi__kaynak_lot",)
    for i in _biten_islemler(baslangic, bitis).select_related("lot__siparis", *tamir_ayrinti):
        if i.lot.tur == "tamir":
            ekle("tamir_biten", i.lot, _tamir_m2(i.lot))
        else:
            ekle("biten", i.lot, _hali_m2(i.lot, i.cikis_m2))
    acik = (UretimLotu.objects.filter(durum__in=["bekliyor", "islemde"]).exclude(siparis__durum="iptal")
            .exclude(siparis__durum="sevk", tur="uretim").select_related("siparis", "tamir_kaydi__kaynak_lot")
            .prefetch_related("olculer__kalem"))
    for lot in acik:
        if lot.tur == "tamir":
            ekle("tamirde", lot, _tamir_m2(lot))
        else:
            ekle("uretimde", lot, _hali_m2(lot))
    for satir in sonuc.values():
        for d in satir.values():
            d["m2"] = iki_hane(d["m2"])
    return sonuc


def bugun_kim_ne_yapti(gun, asama=None):
    """Pano özeti: kişi = işlemi BİTİREN; iş sayısı; biten halı m²'si yalnız işin son istasyonunda sayılır
    (aynı halı her istasyonda yeniden sayılmaz; tamir işi biten halı değildir); fire yalnız ilk istasyonda (lazer) giriş − çıkış."""
    qs = tamamlanan_islemler(gun, gun).select_related("bitiren", "personel", "lot")
    islemler = list(qs.filter(asama=asama) if asama is not None else qs)
    lot_ids = {i.lot_id for i in islemler}
    bitirenler = {i.pk: i.lot for i in _biten_islemler(gun, gun).filter(lot__tur="uretim")}
    ilk_islem = {}
    for lot_id, pk, bas in IslemKaydi.objects.filter(lot_id__in=lot_ids).values_list("lot_id", "pk", "baslangic"):
        if lot_id not in ilk_islem or bas < ilk_islem[lot_id][0]:
            ilk_islem[lot_id] = (bas, pk)
    satirlar = {}
    for i in islemler:
        kisi = i.bitiren or i.personel
        s = satirlar.setdefault(kisi.pk, {"personel__ad_soyad": kisi.ad_soyad, "islem_sayisi": 0, "biten_m2": 0,
                                          "biten_hali": 0, "fire_m2": 0})
        s["islem_sayisi"] += 1
        if i.pk in bitirenler:
            s["biten_hali"] += bitirenler[i.pk].adet
            s["biten_m2"] += _hali_m2(bitirenler[i.pk], i.cikis_m2)
        if ilk_islem.get(i.lot_id, (None, None))[1] == i.pk and i.cikis_m2 is not None:
            s["fire_m2"] += max(i.giris_m2 - i.cikis_m2, 0)
    return sorted(satirlar.values(), key=lambda s: s["personel__ad_soyad"])


def asama_ozeti(baslangic, bitis):
    return _ozet(tamamlanan_islemler(baslangic, bitis), "asama__sira", "asama__ad")


def sure_metni(sure):
    if sure is None:
        return "-"
    dakika = int(sure.total_seconds() // 60)
    return f"{dakika // 60} sa {dakika % 60} dk"


def makine_ozeti(baslangic, bitis):
    """Makine seçilerek yapılan işlemler: makine başına iş sayısı ve çalışma süresi."""
    qs = tamamlanan_islemler(baslangic, bitis).filter(makine__isnull=False)
    return _ozet(qs, "makine__asama__sira", "makine__ad")


def personel_istasyon_ozeti(baslangic, bitis):
    """Hangi çalışan hangi istasyonda kaç iş yaptı, ne kadar çalıştı."""
    return _kisi_ozeti(baslangic, bitis, "asama__sira", "asama__ad")


def bekleme_suresi_ekle(islemler):
    """İşin bir önceki istasyonu bitirmesinden bu istasyonda başlamasına kadar geçen süreyi her işleme ekler.

    islemler aynı işe ait, başlangıca göre sıralı olmalı. İlk istasyon için bekleme yoktur (None).
    """
    onceki_bitis = None
    for islem in islemler:
        islem.bekleme = islem.baslangic - onceki_bitis if onceki_bitis else None
        onceki_bitis = islem.bitis
    return islemler


def bekleme_ozeti(baslangic, bitis):
    """İstasyonlar arası bekleme: bir istasyondan çıkan iş bir sonrakinde ne kadar sürede başlandı.

    Aralıkta başlayan işlemler esas alınır. Satırlar geçiş bazındadır (ör. Lazer kesim → Zig-zag).
    """
    bas, son = _aralik(baslangic, bitis)
    lot_idleri = IslemKaydi.objects.filter(baslangic__gte=bas, baslangic__lt=son).values("lot_id")
    islemler = (
        IslemKaydi.objects.filter(lot_id__in=lot_idleri).select_related("asama").order_by("lot_id", "baslangic")
    )
    gecisler = {}
    onceki = None
    for islem in islemler:
        if onceki and onceki.lot_id == islem.lot_id and onceki.bitis and bas <= islem.baslangic < son:
            bekleme = max(islem.baslangic - onceki.bitis, timedelta(0))
            anahtar = (onceki.asama.sira, islem.asama.sira, f"{onceki.asama.ad} → {islem.asama.ad}")
            gecisler.setdefault(anahtar, []).append(bekleme)
        onceki = islem
    sonuc = []
    for (_, _, ad), sureler in sorted(gecisler.items()):
        sonuc.append({
            "gecis": ad, "sayi": len(sureler),
            "ortalama": sum(sureler, timedelta(0)) / len(sureler), "en_uzun": max(sureler),
        })
    return sonuc


def tamir_ozeti(baslangic, bitis):
    """Tarih aralığında açılan tamir / iade kayıtları: neden, istasyon ve personele göre sayılar."""
    from collections import Counter

    from .models import TamirKaydi

    bas, son = _aralik(baslangic, bitis)
    kayitlar = list(TamirKaydi.objects.filter(tarih__gte=bas, tarih__lt=son).select_related("hata_asama", "hata_personel"))
    nedenler = dict(TamirKaydi.NEDENLER)
    return {
        "toplam": len(kayitlar),
        "neden": Counter(nedenler.get(k.neden, k.neden) for k in kayitlar).most_common(),
        "istasyon": Counter(k.hata_asama.ad if k.hata_asama else "Bilinmiyor" for k in kayitlar).most_common(),
        "personel": Counter(str(k.hata_personel) if k.hata_personel else "Bilinmiyor" for k in kayitlar).most_common(),
    }
