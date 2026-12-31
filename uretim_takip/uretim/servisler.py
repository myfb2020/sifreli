"""Üretim iş kuralları. Görünümler veritabanını doğrudan değiştirmez, buradan geçer."""

import math
import re
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .arama import ayni_ad
from .models import (
    DuzeltmeKaydi, TamirKaydi, DeriDuzeltme, DeriSatisi, FasonIsi, HamDeriGirisi, IslemKaydi, IsNotu, LotKaynagi, LotOlcusu, MalzemeHareketi, SistemAyari, SiparisKalemi,
    StokGelisi, UretimLotu, rota_adimlari, sayi_metni, stok_anahtari,
)


# --- Sipariş ölçü satırları ve otomatik işler -------------------------------------


@transaction.atomic
def kalemleri_kaydet(siparis, satirlar):
    """Siparişin ölçü satırlarını verilen listeye eşitler: [(kalem ya da None, en, boy, adet), ...].

    Başlamış işteki satır silinemez, ölçüsü / adedi değiştirilemez (ValidationError; yeni satır eklenir); henüz
    başlamamış işin ölçüleri ve m²'si güncellenir.
    """
    eldekiler = {k.pk: k for k in siparis.kalemler.all()}
    tutulan = {k.pk for k, *_ in satirlar if k is not None}
    for pk, kalem in eldekiler.items():
        if pk in tutulan:
            continue
        if _kalem_basladi(kalem):
            raise ValidationError(f"{kalem.olcu_metni()} satırının işi başlamış; bu satır silinemez.")
        kalem.lotlar.all().delete()
        isler = list(kalem.lot_olculeri.values_list("lot_id", flat=True))
        kalem.delete()  # yeni işlerdeki ölçü kaydı da silinir
        UretimLotu.objects.filter(pk__in=isler, olculer__isnull=True, islemler__isnull=True).delete()  # boş kalan iş
        for lot in UretimLotu.objects.filter(pk__in=isler, islemler__isnull=True).distinct():
            _is_ozetle(lot)
    for sira, (kalem, en, boy, adet) in enumerate(satirlar, 1):
        if kalem is None:
            kalem = SiparisKalemi(siparis=siparis)
        degisti = (kalem.en_cm, kalem.boy_cm, kalem.adet) != (en, boy, adet)
        if degisti and kalem.pk and kalem.lot_olculeri.filter(lot__islemler__isnull=False).exists():
            raise ValidationError(f"{kalem.olcu_metni()} satırının işi başlamış; ölçüsü / adedi değiştirilemez. "
                                  "Ek halı için yeni ölçü satırı ekleyin.")
        kalem.sira, kalem.en_cm, kalem.boy_cm, kalem.adet = sira, en, boy, adet
        kalem.save()
        if degisti:  # eski düzende (her ölçü satırına bir iş) başlamamış işin m²'si
            kalem.lotlar.filter(islemler__isnull=True).update(baslangic_m2=kalem.m2, mevcut_m2=kalem.m2)
    siparis.kalemleri_yansit()
    siparis_islerini_ac(siparis)


def _kalem_basladi(kalem):
    return (kalem.lotlar.filter(islemler__isnull=False).exists()
            or kalem.lot_olculeri.filter(lot__islemler__isnull=False).exists())


def _bekleyen_is(siparis):
    """Siparişin henüz başlamamış, ölçü taşıyan (yeni düzen) üretim işi."""
    return (siparis.lotlar.filter(tur="uretim", islemler__isnull=True, olculer__isnull=False)
            .exclude(durum="iptal").distinct().order_by("pk").first())


def _is_ozetle(lot):
    """İşin adedi ve m²'si ölçülerinden (başlamamış işte)."""
    lot.adet = sum(o.adet for o in lot.olculer.all()) or 1
    lot.baslangic_m2 = lot.mevcut_m2 = lot.net_m2 or Decimal(0)
    lot.save(update_fields=["adet", "baslangic_m2", "mevcut_m2"])


def siparis_islerini_ac(siparis):
    """Açık / üretimdeki siparişin işe girmemiş halıları için iş açar: aynı modelin bütün ölçüleri TEK işte
    (iş emrinde) gider (ilk istasyona 'gelen iş' düşer). Başlamamış iş varsa ölçüleri ona eklenir / güncellenir."""
    if siparis.durum not in ("acik", "uretimde"):
        return []
    if not siparis.kalemler.exists() and siparis.en_cm and siparis.boy_cm and not siparis.lotlar.exists():
        # Tasarım stüdyosundan gelen, ölçüsü siparişte yazılı sipariş: tek satıra çevrilir.
        SiparisKalemi.objects.create(siparis=siparis, en_cm=siparis.en_cm, boy_cm=siparis.boy_cm, adet=siparis.adet or 1)
    bekleyen = _bekleyen_is(siparis)
    acilan = []
    for kalem in SiparisKalemi.objects.filter(siparis=siparis).order_by("sira", "pk"):  # önbellekteki silinmişler değil
        if kalem.lotlar.exists():  # eski düzen: bu satırın kendi işi var
            continue
        olculer = list(kalem.lot_olculeri.select_related("lot"))
        fark = kalem.adet - sum(o.adet for o in olculer)
        if fark < 0 and bekleyen is not None:  # adet azaldı: başlamamış işten düşülür
            o = next((o for o in olculer if o.lot_id == bekleyen.pk), None)
            if o is not None:
                o.adet = max(0, o.adet + fark)
                o.save(update_fields=["adet"]) if o.adet else o.delete()
        elif fark > 0:
            if bekleyen is None:
                bekleyen = UretimLotu.objects.create(siparis=siparis, baslangic_kg=Decimal(0), baslangic_m2=Decimal(0),
                                                     adet=fark)
                acilan.append(bekleyen)
            o, yeni = LotOlcusu.objects.get_or_create(lot=bekleyen, kalem=kalem, defaults={"adet": fark})
            if not yeni:
                o.adet += fark
                o.save(update_fields=["adet"])
    if bekleyen is not None:
        if bekleyen.olculer.exists():
            _is_ozetle(bekleyen)  # ölçüsü değişen satır da m²'yi değiştirir
        elif bekleyen not in acilan:
            bekleyen.delete()
    return acilan


def not_ekle(*, lot, metin, asama=None, personel=None, kullanici=None):
    metin = (metin or "").strip()
    if not metin:
        raise ValidationError("Notu yazın.")
    return IsNotu.objects.create(lot=lot, metin=metin[:1000], asama=asama, personel=personel, kullanici=kullanici)


@transaction.atomic
def islem_baslat(*, lot, asama, personel, aciklama="", makine=None, giris_olcu=None):
    """giris_olcu: (en, boy) cm — lazerde isteğe bağlı giren parça ölçüsü; girilirse işlemin giriş m²'si olur."""
    lot = UretimLotu.objects.select_for_update().get(pk=lot.pk)
    if lot.durum in ("tamamlandi", "iptal"):
        raise ValidationError(f"{lot} işi {lot.get_durum_display().lower()}, işlem başlatılamaz.")
    if lot.islemler.filter(bitis__isnull=True).exists():
        raise ValidationError(f"{lot} işinde zaten açık bir işlem var. Önce onu bitirin.")
    if makine is not None and makine.asama_id != asama.pk:
        raise ValidationError(f"{makine} makinesi “{asama.ad}” istasyonunda değil.")

    islem = IslemKaydi.objects.create(
        lot=lot,
        asama=asama,
        makine=makine,
        personel=personel,
        giris_kg=lot.mevcut_kg,
        giris_m2=((giris_olcu[0] * giris_olcu[1] / 10000 * lot.adet).quantize(Decimal("0.01"))  # ölçü bir halının
                  if giris_olcu else lot.mevcut_m2),
        giris_en_cm=giris_olcu[0] if giris_olcu else None,
        giris_boy_cm=giris_olcu[1] if giris_olcu else None,
        aciklama=aciklama,
    )
    lot.durum = "islemde"
    lot.son_asama = asama
    lot.save(update_fields=["durum", "son_asama"])
    if aciklama and aciklama.strip():
        not_ekle(lot=lot, metin=aciklama, asama=asama, personel=personel)
    if lot.tur != "tamir" and kenar_belirle(lot.siparis, asama):  # tamir, yeni halının kenarını belirlemez (2026-12-30)
        islem.stok_dusumu = [KENAR_IZI]  # başlatma geri alınırsa siparişin kenarı da boşalır
        islem.save(update_fields=["stok_dusumu"])

    if lot.siparis and lot.siparis.durum == "acik":
        lot.siparis.durum = "uretimde"
        lot.siparis.save(update_fields=["durum"])
    return islem


KENAR_IZI = ["kenar"]  # IslemKaydi.stok_dusumu içinde: siparişin kenarını bu işlem belirledi


def kenar_belirle(siparis, asama):
    """Biye / Lanfel / Kenar dikişi (2026-12-23): siparişte kenar yazılı değilse işe ilk başlayan kenar istasyonu
    siparişi kendine bağlar → aynı siparişin öteki işleri (bölünmüş IS-…/2 dahil) yalnız oraya düşer, ötekilerin
    ekranından kalkar. Kenar zaten belliyse dokunmaz."""
    from .uyarilar import kenar_anahtari

    anahtar = kenar_anahtari(asama)
    if siparis is None or not anahtar or siparis.kenar_turu():
        return False
    siparis.kenar = anahtar
    siparis.save(update_fields=["kenar"])
    return True


def kenar_secenekleri(lot, asama):
    """Bu istasyon bitince sıradaki adım birden çok kenar istasyonu (Biye / Lanfel / Kenar dikişi) ve sipariş hangisi
    olduğunu söylemiyorsa o istasyonlar; değilse []. Bitirince 'Sonra nereye?' sorulur."""
    from .models import sonraki_asamalar
    from .uyarilar import kenar_anahtari, kenara_gore

    siparis = lot.siparis
    if siparis is None or siparis.kenar_turu():
        return []
    secenekler = kenara_gore(sonraki_asamalar(lot.rota(), asama), siparis)
    if len(secenekler) < 2 or not all(kenar_anahtari(a) for a in secenekler):
        return []
    return secenekler


def sonra_nereye_ya_da(yanit, lot, asama):
    """Bitirdikten sonra: sıradaki kenar istasyonu belli değilse önce 'Sonra nereye?' sayfası, sonra asıl sayfa."""
    from urllib.parse import urlencode

    from django.shortcuts import redirect
    from django.urls import reverse

    if kenar_secenekleri(lot, asama):
        return redirect(reverse("sonra_nereye", args=[lot.pk]) + "?" + urlencode({"geri": yanit.url, "asama": asama.pk}))
    return yanit


def malzeme_girildi(lot):
    """İşin (bölünmüşse bütün parçalarının) ana malzemesi girildi mi: malzeme iş başına bir kez girilir."""
    kok = lot.ana_lot or lot
    return LotKaynagi.objects.filter(uretim_lotu__in=[kok.pk, *kok.bolunenler.values_list("pk", flat=True)]).exists()


def ilk_adim_mi(islem):
    """İşin ilk istasyonu mu (ör. lazer)? Ana malzemenin kullanımı burada girilir."""
    return not islem.lot.islemler.exclude(pk=islem.pk).filter(baslangic__lte=islem.baslangic).exists()


def cesit_anahtari(stok):
    return f"{stok.deri_turu_id}|{stok.renk}|{stok.model}"


def stoktaki_cesitler(deri=False):
    """Kalanı olan malzeme çeşitleri: [(anahtar, 'Suni deri · Beyaz · Rono – 42 m²'), ...] (FIFO seçimi için).

    deri=True (deri hattı): yalnız tek tek tutulan deriler (toplu stok türleri değil), adetliyse 'yaklaşık N deri'."""
    toplam, ad, adet = {}, {}, {}
    stoklar = HamDeriGirisi.objects.select_related("deri_turu").order_by("deri_turu__ad", "renk", "model")
    if deri:
        stoklar = stoklar.filter(deri_turu__toplu=False)
    for stok in stoklar:
        kalan = stok.kalan_m2
        if kalan <= 0:
            continue
        k = cesit_anahtari(stok)
        toplam[k] = toplam.get(k, Decimal(0)) + kalan
        ad[k] = stok.cesit_metni
        if stok.kalan_adet is not None:
            adet[k] = adet.get(k, 0) + stok.kalan_adet
    return [(k, f"{ad[k]} – stokta {sayi_metni(toplam[k].quantize(Decimal('0.01')))} m²"
                + (f" (≈ {adet[k]} deri)" if deri and adet.get(k) else "")) for k in ad]


def malzeme_dus(*, lot, m2, rulo=None, cesit=None):
    """Kullanılan ana malzemeyi stoktan düşer: rulo okutulduysa ondan, yoksa çeşidin en eski lotlarından (FIFO).

    Düşülen miktarlar işin kaynaklarına (LotKaynagi) eklenir.
    """
    if m2 is None or m2 <= 0:
        raise ValidationError("Kullanılan ölçüyü girin.")
    if rulo is not None:
        adaylar = [HamDeriGirisi.objects.select_for_update().get(pk=rulo.pk)]
    elif cesit:
        tur_id, renk, model = cesit.split("|", 2)
        adaylar = list(HamDeriGirisi.objects.select_for_update()
                       .filter(deri_turu_id=tur_id, renk=renk, model=model).order_by("tarih", "lot_no"))
    else:
        raise ValidationError("Kullanılan malzemeyi seçin ya da rulonun etiketini okutun.")
    kalan_toplam = sum((s.kalan_m2 for s in adaylar), Decimal(0))
    if m2 > kalan_toplam:
        ad = adaylar[0].cesit_metni if adaylar else "Bu malzeme"
        raise ValidationError(f"{ad}: stokta yalnızca {sayi_metni(kalan_toplam)} m² var, {sayi_metni(m2)} m² düşülemez.")
    gerekli = m2
    dusulen = []
    for stok in adaylar:
        if gerekli <= 0:
            break
        al = min(gerekli, stok.kalan_m2)
        if al <= 0:
            continue
        kaynak, yeni = LotKaynagi.objects.get_or_create(uretim_lotu=lot, ham_deri=stok,
                                                        defaults={"kg": Decimal(0), "m2": al})
        if not yeni:
            kaynak.m2 += al
            kaynak.save(update_fields=["m2"])
        dusulen.append([stok.pk, str(al)])
        gerekli -= al
    return dusulen


@transaction.atomic
def _bol(islem, adet):
    """Açık işlemdeki işin 'adet' halısını yeni bir işe ayırır (IS-…/2): yeni iş aynı istasyonda, aynı anda başlamış
    sayılır ve hemen bitirilecek işlem onun olur; kalan halılar eski işte, işlem açık kalarak devam eder."""
    lot = UretimLotu.objects.select_for_update().get(pk=islem.lot_id)
    olculer = {o.kalem_id: o for o in lot.olculer.select_related("kalem")}
    giden = {}
    if olculer:  # ölçü ölçü: {ölçü satırı: biten adet}; m² payı ölçülere göre
        giden = {k: n for k, n in adet.items() if n} if isinstance(adet, dict) else {next(iter(olculer)): adet}
        adet = sum(giden.values())
        toplam = lot.net_m2
        oran = (sum((olculer[k].kalem.tek_m2 * n for k, n in giden.items()), Decimal(0)) / toplam if toplam
                else Decimal(adet) / Decimal(lot.adet))
    else:
        oran = Decimal(adet) / Decimal(lot.adet)
    kalan = Decimal(1) - oran
    kok = lot.ana_lot or lot
    sira = kok.bolunenler.count() + 2
    yuvarla = lambda d: (d * oran).quantize(Decimal("0.01")) if d is not None else None  # noqa: E731
    yeni = UretimLotu.objects.create(
        lot_no=f"{kok.lot_no}/{sira}", siparis_id=lot.siparis_id, kalem_id=lot.kalem_id, tur=lot.tur, adet=adet,
        ana_lot=kok, baslangic_kg=yuvarla(lot.baslangic_kg), baslangic_m2=yuvarla(lot.baslangic_m2),
        mevcut_kg=yuvarla(lot.mevcut_kg), mevcut_m2=yuvarla(lot.mevcut_m2), son_asama=lot.son_asama,
        durum=lot.durum, eski_stok_turu=lot.eski_stok_turu, notlar=lot.notlar, ozel_rota=lot.ozel_rota)
    for alan in ("baslangic_kg", "baslangic_m2", "mevcut_kg", "mevcut_m2"):
        deger = getattr(lot, alan)
        if deger is not None:
            setattr(lot, alan, (deger * kalan).quantize(Decimal("0.01")))
    for k, n in giden.items():
        LotOlcusu.objects.create(lot=yeni, kalem_id=k, adet=n)
        o = olculer[k]
        o.adet -= n
        o.save(update_fields=["adet"]) if o.adet else o.delete()
    lot.adet -= adet
    lot.save(update_fields=["adet", "baslangic_kg", "baslangic_m2", "mevcut_kg", "mevcut_m2"])
    kopya = IslemKaydi.objects.create(
        lot=yeni, asama=islem.asama, makine=islem.makine, personel=islem.personel, baslangic=islem.baslangic,
        aciklama=islem.aciklama, giris_kg=yuvarla(islem.giris_kg), giris_m2=yuvarla(islem.giris_m2),
        giris_en_cm=islem.giris_en_cm, giris_boy_cm=islem.giris_boy_cm,
        stok_dusumu=[k for k in islem.stok_dusumu or [] if k == KENAR_IZI])
    for alan in ("giris_kg", "giris_m2"):
        deger = getattr(islem, alan)
        if deger is not None:
            setattr(islem, alan, (deger * kalan).quantize(Decimal("0.01")))
    islem.save(update_fields=["giris_kg", "giris_m2"])
    return kopya


@transaction.atomic
def islem_bitir(*, islem, personel, cikis_kg=None, cikis_m2=None, aciklama="", malzemeler=(), kesim=None, cikis_olcu=None,
                fire_m2=None, biten_adet=None):
    """Aşamayı bitirir. malzemeler: [(malzeme, miktar), ...] bu aşamada kullanılan sarf malzemeleri.

    kesim: ilk istasyonda kullanılan ana malzemeler [{"m2", "rulo" ya da "cesit"}, ...] (tek sözlük de olur); her biri
    stoktan düşülür (biri yetmezse hiçbiri düşülmez), işin başlangıç m²'si kullanılanların toplamı, çıkışı işin net
    m²'si olur (aradaki fark fire). Çıkış verilmezse giriş aynen geçer. Bölünmüş işin kalan halıları bitirilirken
    girilen malzeme (ek malzeme) yalnız o işe yazılır.
    """
    islem = IslemKaydi.objects.select_for_update().select_related("lot", "asama", "lot__siparis").get(pk=islem.pk)
    if islem.bitis is not None:
        raise ValidationError("Bu işlem zaten bitirilmiş.")
    if isinstance(biten_adet, dict):  # birden çok ölçülü iş: {ölçü satırı: biten adet}
        eldeki = {o.kalem_id: o.adet for o in islem.lot.olculer.all()}
        for k, n in biten_adet.items():
            if k not in eldeki or n < 0 or n > eldeki[k]:
                raise ValidationError("Biten halı sayısı o ölçüdeki halı sayısını aşamaz.")
        toplam = sum(biten_adet.values())
        if toplam < 1:
            raise ValidationError("En az bir halının bittiğini yazın.")
        if toplam < islem.lot.adet:  # yalnız bitenler sıradaki istasyona geçer, kalanlar burada sürer
            islem = IslemKaydi.objects.select_related("lot", "asama", "lot__siparis").get(pk=_bol(islem, biten_adet).pk)
    elif biten_adet is not None:
        if biten_adet < 1 or biten_adet > islem.lot.adet:
            raise ValidationError(f"Biten halı sayısı 1 ile {islem.lot.adet} arasında olmalı.")
        if biten_adet < islem.lot.adet:  # yalnız bitenler sıradaki istasyona geçer, kalanlar burada sürer
            islem = IslemKaydi.objects.select_related("lot", "asama", "lot__siparis").get(pk=_bol(islem, biten_adet).pk)
    if (kesim is None and ilk_adim_mi(islem) and SistemAyari.yukle().stok_zorunlu
            and not malzeme_girildi(islem.lot)):
        raise ValidationError("Kullanılan malzemeyi ve ölçüsünü girin (stok okutma zorunlu).")
    if isinstance(kesim, dict):
        kesim = [kesim]
    if not kesim and cikis_m2 is None and (islem.lot.ana_lot_id or islem.lot.bolunenler.exists()) \
            and ilk_adim_mi(islem) and malzeme_girildi(islem.lot):
        net = is_net_m2(islem.lot)  # malzemesi öteki parçada girilmiş bölünmüş iş: çıkış halının kendi m²'si
        cikis_m2 = min(net, islem.giris_m2) if net else None
    if kesim:
        ilk_malzeme = not malzeme_girildi(islem.lot)
        dusulen = []
        for k in kesim:
            try:
                dusulen += malzeme_dus(lot=islem.lot, m2=k["m2"], rulo=k.get("rulo"), cesit=k.get("cesit"))
            except ValidationError as hata:
                if len(kesim) > 1 and k.get("satir"):
                    raise ValidationError(f"{k['satir']}. malzeme: {' '.join(hata.messages)}")
                raise
        islem.stok_dusumu = [*(k for k in islem.stok_dusumu or [] if k == KENAR_IZI), *dusulen, ["baslangic", str(islem.lot.baslangic_m2)], ["giris", str(islem.giris_m2)]]
        lot = islem.lot
        net = is_net_m2(lot)
        if ilk_malzeme:
            # malzeme işe bir kez girilir: bu istasyonda daha bitmemiş öteki halılara (bölünen iş) m² oranında pay ayrılır,
            # yoksa bütün fire ilk biten halıya yazılıyordu (2026-12-30)
            kullanilan = sum((k.m2 for k in lot.kaynaklar.all()), Decimal(0))
            kalanlar = [(k, is_net_m2(k)) for k in _malzemeyi_paylasan(lot)]
            payda = (net or Decimal(0)) + sum((n or Decimal(0) for _, n in kalanlar), Decimal(0))
            # girilen malzeme bütün halılara yetmiyorsa yalnız bitenler için yazılmıştır: paylaşılmaz
            if net and kalanlar and payda and kullanilan >= payda * Decimal("0.9"):
                toplam = kullanilan
                for k, n in kalanlar:
                    pay = (toplam * (n or Decimal(0)) / payda).quantize(Decimal("0.01"))
                    acik = k.islemler.filter(bitis__isnull=True).first()
                    islem.stok_dusumu.append(["pay", k.pk, str(k.baslangic_m2), str(k.mevcut_m2),
                                              str(acik.giris_m2) if acik else None])
                    k.baslangic_m2 = k.mevcut_m2 = pay
                    k.save(update_fields=["baslangic_m2", "mevcut_m2"])
                    if acik is not None:
                        acik.giris_m2 = pay
                        acik.save(update_fields=["giris_m2"])
                    kullanilan -= pay
        else:  # kalan halılara ek malzeme: ilk malzemeden pay ayrıldıysa onun üstüne eklenir
            kok = lot.ana_lot or lot
            paylar = IslemKaydi.objects.filter(lot__in=[kok, *kok.bolunenler.all()]).values_list("stok_dusumu", flat=True)
            payli = any(k[0] == "pay" and k[1] == lot.pk for kayit in paylar for k in kayit or [])
            kullanilan = (islem.giris_m2 if payli else Decimal(0)) + sum((Decimal(m) for _, m in dusulen), Decimal(0))
        lot.baslangic_m2 = kullanilan
        lot.save(update_fields=["baslangic_m2"])
        islem.giris_m2 = kullanilan
        if cikis_m2 is None:
            cikis_m2 = min(net, kullanilan) if net else kullanilan
    if cikis_olcu:  # lazerde çıkan ölçü (isteğe bağlı)
        islem.cikis_en_cm, islem.cikis_boy_cm = cikis_olcu
        cikis_m2 = (cikis_olcu[0] * cikis_olcu[1] / 10000 * islem.lot.adet).quantize(Decimal("0.01"))  # ölçü bir halının
    if fire_m2 is not None:  # lazerde elle yazılan fire (isteğe bağlı)
        if cikis_olcu:
            islem.giris_m2 = cikis_m2 + fire_m2
        else:
            cikis_m2 = max(islem.giris_m2 - fire_m2, Decimal(0))
    cikis_kg = islem.giris_kg if cikis_kg is None else cikis_kg
    cikis_m2 = islem.giris_m2 if cikis_m2 is None else cikis_m2
    if cikis_kg < 0 or cikis_m2 < 0:
        raise ValidationError("Çıkış değerleri negatif olamaz.")

    islem.bitis = timezone.now()
    islem.bitiren = personel
    islem.cikis_kg = cikis_kg
    islem.cikis_m2 = cikis_m2
    islem.hali_adedi = islem.lot.adet
    if aciklama:
        islem.aciklama = f"{islem.aciklama}\n{aciklama}".strip()
    islem.save()
    if aciklama and aciklama.strip():
        not_ekle(lot=islem.lot, metin=aciklama, asama=islem.asama, personel=personel)

    for malzeme, miktar in malzemeler:
        if miktar and miktar > 0:
            MalzemeHareketi.objects.create(malzeme=malzeme, tur="kullanim", miktar=-miktar, islem=islem,
                                           personel=personel)

    lot = islem.lot
    lot.mevcut_kg = cikis_kg
    lot.mevcut_m2 = cikis_m2
    lot.durum = "bekliyor" if lot.asama_sonrasi(islem.asama) else "tamamlandi"
    lot.save(update_fields=["mevcut_kg", "mevcut_m2", "durum"])

    siparis = lot.siparis
    if lot.tur == "tamir":
        if lot.durum == "tamamlandi":
            tamir_bitti(lot)
        return islem
    if siparis and lot.durum == "tamamlandi":
        siparisi_tamamla(siparis)
    return islem


def siparisi_tamamla(siparis):
    """Üretimdeki siparişin bütün işleri (açık tamiri dahil) bittiyse 'Tamamlandı' yapar. İş bitince, tamir bitince ve
    iş iptal edilince bakılır (2026-12-30: tamir sonra biterse sipariş 'Üretimde' kalıyordu)."""
    if siparis.durum not in ("acik", "uretimde"):
        return False
    durumlar = list(siparis.lotlar.values_list("tur", "durum"))
    if ("uretim", "tamamlandi") not in durumlar or any(s not in ("tamamlandi", "iptal") for _, s in durumlar):
        return False
    siparis.durum = "tamamlandi"
    siparis.save(update_fields=["durum"])
    return True


def is_net_m2(lot):
    """İşteki halıların ölçüden çıkan toplam m²'si (ölçüsü yazılmamış siparişte None)."""
    if lot.olculer.exists():
        return lot.net_m2
    if lot.kalem_id:
        # adet alanından önceki işlerde adet 1 ama satırın bütün halıları; bölünmüş/adetli işte halı sayısı kadar
        return lot.kalem.tek_m2 * lot.adet if (lot.adet > 1 or lot.ana_lot_id) else lot.kalem.m2
    net = lot.siparis.tek_m2 if lot.siparis_id else None
    if net and (lot.adet > 1 or lot.ana_lot_id):
        net = net * lot.adet
    elif net and lot.siparis.lotlar.count() == 1:
        net = net * (lot.siparis.adet or 1)
    return net


def _malzemeyi_paylasan(lot):
    """Bölünmüş işin, ilk istasyonunu daha bitirmemiş öteki parçaları: girilen malzeme onların da malzemesidir."""
    kok = lot.ana_lot or lot
    return [k for k in [kok, *kok.bolunenler.all()] if k.pk != lot.pk and k.durum in ("bekliyor", "islemde")
            and not k.islemler.filter(bitis__isnull=False).exists()]


# --- Hızlı bitirme (2026-11-26): bilgi istemeyen istasyonlarda (Zig-zag, Biye, Lanfel, Kenar dikişi…) tek dokunuş ---

def hizli_bitirilir_mi(lot, asama):
    """Bu iş bu istasyonda tek dokunuşla (başlat + bitir) bitirilebilir mi? Lazer ve işin ilk istasyonu hariç:
    oralarda malzeme / ölçü girilir."""
    if lot is None or asama is None or asama.lazer_mi or lot.son_asama_id is None or lot.durum != "bekliyor":
        return False
    return any(h.pk == asama.pk for h in lot.asama_sonrasi(lot.son_asama))


@transaction.atomic
def hizli_bitir(*, lot, asama, personel, aciklama=""):
    """İşi bu istasyonda başlatıp hemen bitirir (bütün halılar); iş sıradaki istasyona geçer."""
    lot = UretimLotu.objects.select_for_update().get(pk=lot.pk)
    if not hizli_bitirilir_mi(lot, asama):
        raise ValidationError(f"{lot} işi şu an “{asama.ad}” istasyonunu beklemiyor.")
    islem = islem_baslat(lot=lot, asama=asama, personel=personel)
    return islem_bitir(islem=islem, personel=personel, aciklama=aciklama)


SONRADAN_YAZISI = "Sonradan girildi"


def kalan_istasyonlar(lot):
    """İşin bitmesi için kalan istasyon adımları: [[seçenek, ...], ...] (aynı sıradaki alternatifler bir adımda;
    siparişin kenar türüne uyan istasyon önce). Açık işlem varsa onun istasyonu ilk adımdır."""
    from .uyarilar import kenara_gore

    if lot.durum in ("tamamlandi", "iptal"):
        return []
    adimlar, son = [], lot.son_asama
    acik = lot.islemler.filter(bitis__isnull=True).select_related("asama").first()
    if acik is not None:
        adimlar.append([acik.asama])
        son = acik.asama
    for _ in range(30):  # rota sonsuz olamaz; güvenlik sınırı
        sonrakiler = lot.asama_sonrasi(son)
        if not sonrakiler:
            break
        uyan = kenara_gore(sonrakiler, lot.siparis) if lot.tur != "tamir" else sonrakiler
        adimlar.append(uyan + [a for a in sonrakiler if a not in uyan])
        son = uyan[0]
    return adimlar


@transaction.atomic
def kalanlari_tamamla(*, lot, personel, secimler=None, kullanici=None):
    """Ofis / yönetici: istasyonlarda girilmemiş kalan adımları 'yapıldı' sayar (her biri başlat + bitir, not
    'Sonradan girildi'); iş tamamlanır, siparişin bütün işleri bittiyse sipariş de. secimler: adım sırasına göre
    seçilen istasyonlar (alternatifli adımda); verilmezse ilk seçenek. Lazer / ilk istasyon malzeme ister: orada
    açık işlem ya da hiç başlamamış iş varsa yapılmaz."""
    lot = UretimLotu.objects.select_for_update().get(pk=lot.pk)
    adimlar = kalan_istasyonlar(lot)
    if not adimlar:
        raise ValidationError(f"{lot} işinde kalan istasyon yok.")
    if lot.son_asama_id is None:
        raise ValidationError(f"{lot} işi hiç başlamamış; ilk istasyonda malzemesiyle başlatılmalı.")
    yazi = SONRADAN_YAZISI + (f" ({kullanici.get_username()})" if kullanici is not None else "")
    secimler = list(secimler or [])
    yapilan = []
    for i, secenekler in enumerate(adimlar):
        acik = lot.islemler.filter(bitis__isnull=True).first()
        if acik is not None:
            if ilk_adim_mi(acik):
                raise ValidationError(f"{lot} işi ilk istasyonda ({acik.asama.ad}) açık; önce orada bitirilmeli.")
            islem = acik
        else:
            secilen = secimler[i] if i < len(secimler) and secimler[i] is not None else secenekler[0]
            hedefler = lot.asama_sonrasi(lot.son_asama)
            if not any(h.pk == secilen.pk for h in hedefler):
                raise ValidationError(f"{secilen.ad} bu iş için sıradaki istasyon değil.")
            islem = islem_baslat(lot=lot, asama=secilen, personel=personel)
        islem = islem_bitir(islem=islem, personel=personel)
        IslemKaydi.objects.filter(pk=islem.pk).update(aciklama=f"{islem.aciklama}\n{yazi}".strip())
        yapilan.append(islem.asama.ad)
        lot.refresh_from_db()
        if lot.durum == "tamamlandi":
            break
    return yapilan


@transaction.atomic
def yeni_is_baslat(*, personel, siparis, kaynaklar, asama, aciklama="", makine=None, eski_stok=None):
    """Stoktan malzeme alarak yeni bir iş açar ve ilk aşamasını başlatır.

    kaynaklar: [(stok_lotu, kg, m2), ...]. Aynı stok lotu birden çok kez okutulduysa miktarlar toplanır.
    eski_stok: (malzeme_turu, kg, m2) — yalnızca geçiş döneminde, etiketsiz eski stoktan; stoktan düşülmez.
    """
    toplam = {}
    for stok, kg, m2 in kaynaklar:
        onceki = toplam.get(stok.pk, (stok, Decimal(0), Decimal(0)))
        toplam[stok.pk] = (stok, onceki[1] + (kg or 0), onceki[2] + (m2 or 0))
    eski_tur, eski_kg, eski_m2 = eski_stok or (None, Decimal(0), Decimal(0))
    eski_kg, eski_m2 = eski_kg or Decimal(0), eski_m2 or Decimal(0)
    if eski_tur is not None:
        if not SistemAyari.yukle().gecis_modu:
            raise ValidationError("Geçiş dönemi kapalı: iş yalnızca etiketli stok lotlarından başlatılabilir.")
        if eski_kg <= 0 and eski_m2 <= 0:
            raise ValidationError("Eski stoktan aldığınız m² (ya da kg) miktarını girin.")
    if not toplam and eski_tur is None and SistemAyari.yukle().stok_zorunlu:
        raise ValidationError("En az bir stok lotundan malzeme girin (stok okutma zorunlu).")
    if siparis is not None and siparis.durum in ("sevk", "iptal"):
        raise ValidationError(f"{siparis} {siparis.get_durum_display().lower()}, bu siparişe iş açılamaz.")

    kilitli = {h.pk: h for h in HamDeriGirisi.objects.select_for_update().filter(pk__in=toplam)}
    hatalar = []
    for pk, (_, kg, m2) in toplam.items():
        stok = kilitli[pk]
        if kg <= 0 and m2 <= 0:
            hatalar.append(f"{stok.lot_no}: alınan kg veya m² girin.")
        if kg > stok.kalan_kg or m2 > stok.kalan_m2:
            hatalar.append(f"{stok.lot_no}: stokta {sayi_metni(stok.kalan_kg)} kg / {sayi_metni(stok.kalan_m2)} m² kaldı.")
    if hatalar:
        raise ValidationError(hatalar)

    bekleyen = (siparis.lotlar.filter(durum="bekliyor", islemler__isnull=True).order_by("kalem__sira", "pk").first()
                if siparis is not None else None)
    if bekleyen is not None:
        # Siparişin ölçü satırı için iş zaten açılmış (henüz başlamamış): yeni iş açılmaz, o iş başlatılır.
        if toplam or eski_tur is not None:
            bekleyen.baslangic_kg = sum((kg for _, kg, _ in toplam.values()), Decimal(0)) + eski_kg
            bekleyen.baslangic_m2 = sum((m2 for _, _, m2 in toplam.values()), Decimal(0)) + eski_m2
            bekleyen.mevcut_kg, bekleyen.mevcut_m2 = bekleyen.baslangic_kg, bekleyen.baslangic_m2
            bekleyen.eski_stok_turu = eski_tur
            bekleyen.save()
            LotKaynagi.objects.bulk_create(
                LotKaynagi(uretim_lotu=bekleyen, ham_deri=kilitli[pk], kg=kg, m2=m2) for pk, (_, kg, m2) in toplam.items()
            )
        return islem_baslat(lot=bekleyen, asama=asama, personel=personel, aciklama=aciklama, makine=makine)

    baslangic_m2 = sum((m2 for _, _, m2 in toplam.values()), Decimal(0)) + eski_m2
    if not toplam and eski_tur is None and siparis is not None:
        # Stok okutulmadan açılan iş: siparişin net m²'si (siparişin ilk işiyse); kullanılan malzeme ilk istasyon
        # bitince girilir. Aynı siparişe ikinci iş açılırsa toplam yeniden yazılmaz (pano iki kez saymasın).
        baslangic_m2 = Decimal(0) if siparis.lotlar.exists() else (siparis.toplam_m2 or Decimal(0))
    lot = UretimLotu.objects.create(
        siparis=siparis,
        baslangic_kg=sum((kg for _, kg, _ in toplam.values()), Decimal(0)) + eski_kg,
        baslangic_m2=baslangic_m2,
        eski_stok_turu=eski_tur,
    )
    LotKaynagi.objects.bulk_create(
        LotKaynagi(uretim_lotu=lot, ham_deri=kilitli[pk], kg=kg, m2=m2) for pk, (_, kg, m2) in toplam.items()
    )
    return islem_baslat(lot=lot, asama=asama, personel=personel, aciklama=aciklama, makine=makine)


@transaction.atomic
def tamir_ac(*, siparis, istasyonlar, neden, kaynak_lot=None, aciklama="", foto=None, hata_asama=None, hata_personel=None,
             kullanici=None):
    """Biten / sevk edilen siparişe tamir işi açar: seçilen istasyonlardan geçer, bitince sipariş eski durumuna döner.
    Bayi görmez; stoğa giriş yapılmaz."""
    if siparis.durum in ("onay", "odeme", "iptal"):  # 2026-11-23: üretimdeki siparişte de (üretimde fark edilen hata) açılır
        raise ValidationError("Onay bekleyen ya da iptal edilen siparişe tamir açılmaz.")
    istasyonlar = list(istasyonlar)
    if not istasyonlar:
        raise ValidationError("Tamirin geçeceği en az bir istasyon seçin.")
    m2 = (kaynak_lot.mevcut_m2 if kaynak_lot else None) or (siparis.tek_m2 or Decimal(0))
    lot = UretimLotu.objects.create(siparis=siparis, kalem=kaynak_lot.kalem if kaynak_lot else None, tur="tamir",
                                    baslangic_kg=Decimal(0), baslangic_m2=m2)
    onceki_durum = siparis.durum
    if onceki_durum == "tamirde":  # ikinci tamir: hâlâ AÇIK olan tamirin önceki durumu (eski bitmiş tamirin değil)
        acik = siparis.tamirler.filter(bitis__isnull=True).order_by("tarih", "pk").first()
        onceki_durum = acik.onceki_durum if acik and acik.onceki_durum in ("tamamlandi", "sevk") else (
            "sevk" if siparis.sevk_tarihi else "tamamlandi")
    kayit = TamirKaydi(siparis=siparis, kaynak_lot=kaynak_lot, lot=lot, neden=neden, aciklama=aciklama,
                       hata_asama=hata_asama, hata_personel=hata_personel, kullanici=kullanici, onceki_durum=onceki_durum)
    if foto is not None:
        from django.core.files.base import ContentFile
        kayit.foto.save(f"{siparis.siparis_no}-tamir.jpg", ContentFile(foto), save=False)
    kayit.save()
    kayit.istasyonlar.set(istasyonlar)
    if aciklama:
        not_ekle(lot=lot, metin=f"🔧 {kayit.get_neden_display()}: {aciklama}", kullanici=kullanici)
    if siparis.durum in ("tamamlandi", "sevk"):  # üretimdeki siparişin durumu değişmez
        siparis.durum = "tamirde"
        siparis.save(update_fields=["durum"])
    return kayit


def tamir_istasyonu_mu(asama):
    """🔧 Tamir düğmesi her istasyonda (2026-12-22, kullanıcı: halı çok kötüyse lazerde baştan kesilir)."""
    return bool(asama and asama.aktif)


def _tamir_grubu(asama):
    """Birbirinin yerine geçen istasyonlar: Lazer kesim 1 / 2 ve Biye / Lanfel / Kenar dikişi; ötekiler tek başına."""
    from .uyarilar import kenar_anahtari

    return "lazer" if asama.lazer_mi else "kenar" if kenar_anahtari(asama) else asama.pk


def _tamir_yeri(asama, rota):
    """İstasyonun tamirdeki yeri: halının rotasındaysa oradaki sırası (benzeri rotadaysa onun sırası), değilse genel
    sırada kendinden sonra gelen ilk rota adımının önü."""
    for s, a in rota:
        if a.pk == asama.pk:
            return s
    grup = _tamir_grubu(asama)
    benzer = [s for s, a in rota if _tamir_grubu(a) == grup]
    if benzer:
        return benzer[0]
    sonra = [s for s, a in rota if a.sira > asama.sira]
    return min(sonra) - 0.5 if sonra else max((s for s, _ in rota), default=0) + 0.5


def tamir_onerisi(asama, siparis=None, model=None):
    """İstasyonda tamir açılırken işaretli gelecek istasyonlar: ([kendi istasyonu, sonrakiler…], yol biliniyor mu).
    Halının türü bilinmiyorsa ya da tür başka hattınsa yalnız kendi istasyonu gelir; sonrakileri istasyon işaretler."""
    from .uyarilar import kenara_gore

    if siparis is not None and model is None:
        model = siparis.katalog_modeli
    tur = (siparis.hali_turu_id if siparis is not None else None) or (model.seri.hali_turu_id if model is not None else None)
    rota = rota_adimlari(tur)
    if not rota or (asama.hat != rota[0][1].hat and all(a.pk != asama.pk for _, a in rota)):
        return [asama], False
    yer, sonuc = _tamir_yeri(asama, rota), [asama]
    for s in sorted({s for s, _ in rota if s > yer}):
        sonuc += kenara_gore([a for t, a in rota if t == s], siparis)
    return sonuc, True


def tamir_sirasi(siparis, asama, istasyonlar):
    """İşaretlenen istasyonlar geçiş sırasıyla [(adım, istasyon)]. Birbirinin yerine geçenler (Lazer kesim 1 / 2; kenarı
    belli olmayan siparişte Biye / Lanfel / Kenar dikişi) aynı adımdadır, biri yapar. Tamiri açan istasyon hep kendi
    başına bir adımdır: yanında benzeri işaretlenirse iş ikisinden de geçer (2026-12-29)."""
    rota = rota_adimlari(siparis.hali_turu_id)
    yerler = {a.pk: _tamir_yeri(a, rota) for a in istasyonlar}
    if not rota:  # tür bilinmiyor: genel istasyon sırası, benzerler ilkinin yerinde
        ilk = {}
        for a in sorted(istasyonlar, key=lambda a: a.sira):
            yerler[a.pk] = ilk.setdefault(_tamir_grubu(a), a.sira)
    sirali = sorted(istasyonlar, key=lambda a: (yerler[a.pk], a.pk != asama.pk, a.sira))
    kenar_belli = bool(siparis.kenar_turu())
    adimlar, adim, onceki = [], 0, None
    for a in sirali:
        grup = _tamir_grubu(a)
        if a.pk == asama.pk or (grup == "kenar" and kenar_belli):
            grup = f"tek-{a.pk}"
        if grup != onceki:
            adim += 1
        adimlar.append((adim, a))
        onceki = grup
    return adimlar


@transaction.atomic
def istasyon_tamiri(*, siparis, asama, istasyonlar, neden, aciklama="", foto=None, kullanici=None):
    """İstasyonda açılan tamir: işaretlenen bütün istasyonlardan sırayla geçer, sonuncusu bitirince kapanır.
    Kendiliğinden başlamaz; ilk istasyonun Bekleyen listesine düşer (2026-12-29, kullanıcı)."""
    adimlar = tamir_sirasi(siparis, asama, list(istasyonlar))
    kayit = tamir_ac(siparis=siparis, istasyonlar=[a for _, a in adimlar], neden=neden, aciklama=aciklama, foto=foto,
                     kullanici=kullanici)
    kayit.adimlar = [[s, a.pk] for s, a in adimlar]
    kayit.save(update_fields=["adimlar"])
    return kayit


KAYITSIZ_NOTU = "Sisteme sonradan girildi: üretimde kayda geçmemiş, tamir için geldi."


@transaction.atomic
def kayitsiz_siparis(*, musteri=None, yeni_musteri="", katalog_modeli=None, urun="", en=None, boy=None, kullanici=None):
    """Sipariş numarası olmayan (sisteme girilmeden üretilip gönderilmiş) halı için kayıt: durumu 'Sevk edildi',
    bayinin Siparişlerim'inde görünmez; ardından tamir açılır (2026-11-27, kullanıcı)."""
    from .models import Musteri, Siparis

    if musteri is None:
        ad = " ".join((yeni_musteri or "").split())
        if not ad:
            raise ValidationError("Müşteriyi seçin ya da adını yazın.")
        musteri = ayni_ad(Musteri.objects.all(), ad) or Musteri.objects.create(ad=ad[:120])
    urun = (urun or "").strip()
    if katalog_modeli is not None:
        urun = f"{katalog_modeli.kod} · {urun}" if urun else katalog_modeli.kod
    if not urun:
        raise ValidationError("Model kodunu ya da halıyı kısaca yazın.")
    kim = (kullanici.get_full_name() or kullanici.username) if kullanici is not None else ""
    siparis = Siparis.objects.create(
        musteri=musteri, durum="sevk", bayide_gizli=True, katalog_modeli=katalog_modeli,
        hali_turu=katalog_modeli.seri.hali_turu if katalog_modeli is not None else None, urun=urun[:200],
        teslim_tarihi=timezone.localdate(),
        notlar=f"{KAYITSIZ_NOTU} ({timezone.localdate():%d.%m.%Y}{', ' + kim if kim else ''})")
    if en and boy:
        kalemleri_kaydet(siparis, [(None, en, boy, 1)])  # sevk edilmiş siparişte üretim işi açılmaz
    return siparis


def tamir_bitti(lot):
    kayit = TamirKaydi.objects.filter(lot=lot).select_related("siparis").first()
    if kayit is None:
        return
    kayit.bitis = timezone.now()
    kayit.save(update_fields=["bitis"])
    siparis = kayit.siparis
    acik = siparis.lotlar.filter(tur="tamir").exclude(durum__in=["tamamlandi", "iptal"]).exists()
    if not acik and siparis.durum == "tamirde":
        siparis.durum = kayit.onceki_durum or "sevk"
        siparis.save(update_fields=["durum"])
    if not acik:  # üretimdeyken açılan tamir en son bittiyse sipariş de biter
        siparisi_tamamla(siparis)


# --- Yönetici düzeltmesi: yanlışlıkla başlatılan / bitirilen işlem ---------------------------------


def geri_alinabilir(islem):
    """İşin en son işlemi mi (yalnız o geri alınır)? Sevk / iptal edilmiş siparişte geri alma yok."""
    lot = islem.lot
    if lot.siparis_id and lot.siparis.durum in ("sevk", "iptal") and lot.tur != "tamir":
        return False
    return not lot.islemler.filter(baslangic__gt=islem.baslangic).exclude(pk=islem.pk).exists() and \
        not lot.islemler.filter(baslangic=islem.baslangic, pk__gt=islem.pk).exists()


@transaction.atomic
def islem_geri_al(*, islem, kullanici):
    """Açık işlem → başlatma silinir (iş o istasyonda yeniden bekler).
    Bitmiş işlem → bitirme geri alınır (iş o istasyonda yeniden 'çalışılıyor'); düşülen malzeme stoğa döner."""
    islem = IslemKaydi.objects.select_for_update().select_related("lot", "asama", "lot__siparis").get(pk=islem.pk)
    if not duzeltebilir(kullanici, islem.lot):
        raise ValidationError("Bu işlemi geri alma yetkiniz yok.")
    if not geri_alinabilir(islem):
        raise ValidationError("Yalnız işin en son işlemi geri alınabilir.")
    lot = UretimLotu.objects.select_for_update().get(pk=islem.lot_id)
    siparis = lot.siparis
    kim = kullanici.get_full_name() or kullanici.username
    if islem.bitis is None:
        asama, kenar_izi = islem.asama, KENAR_IZI in (islem.stok_dusumu or [])
        islem.delete()
        onceki = lot.islemler.order_by("-baslangic", "-pk").first()
        lot.durum = "bekliyor"
        lot.son_asama = onceki.asama if onceki else None
        lot.save(update_fields=["durum", "son_asama"])
        if kenar_izi and siparis:
            _kenari_geri_al(siparis, asama)
        iade = "" if onceki else _baslangic_malzemesini_iade_et(lot)
        if siparis and siparis.durum == "uretimde" and not IslemKaydi.objects.filter(lot__siparis=siparis).exists():
            siparis.durum = "acik"
            siparis.save(update_fields=["durum"])
        metin = f"↩ Yönetici geri aldı: {asama.ad} başlatması silindi{iade} ({kim})."
    else:
        tamamlanmisti = lot.durum == "tamamlandi"
        for kayit in islem.stok_dusumu or []:
            if kayit[0] == "baslangic":
                lot.baslangic_m2 = Decimal(kayit[1])
                continue
            if kayit == KENAR_IZI:
                continue
            if kayit[0] == "giris":
                islem.giris_m2 = Decimal(kayit[1])
                continue
            if kayit[0] == "pay":  # öteki halılara ayrılan malzeme payı da geri alınır
                _, pk, bas, mev, giris = kayit
                paydas = UretimLotu.objects.filter(pk=pk).first()
                if paydas is not None and not paydas.islemler.filter(bitis__isnull=False).exists():
                    paydas.baslangic_m2, paydas.mevcut_m2 = Decimal(bas), Decimal(mev)
                    paydas.save(update_fields=["baslangic_m2", "mevcut_m2"])
                    if giris is not None:
                        paydas.islemler.filter(bitis__isnull=True).update(giris_m2=Decimal(giris))
                continue
            kaynak = LotKaynagi.objects.filter(uretim_lotu=lot, ham_deri_id=kayit[0]).first()
            if kaynak is not None:
                kaynak.m2 -= Decimal(kayit[1])
                if kaynak.m2 <= 0 and not kaynak.kg:
                    kaynak.delete()
                else:
                    kaynak.save(update_fields=["m2"])
        MalzemeHareketi.objects.filter(islem=islem).delete()
        islem.bitis = None
        islem.bitiren = None
        islem.cikis_kg = islem.cikis_m2 = None
        islem.cikis_en_cm = islem.cikis_boy_cm = None
        islem.stok_dusumu = [k for k in islem.stok_dusumu or [] if k == KENAR_IZI]
        islem.save()
        lot.durum = "islemde"
        lot.son_asama = islem.asama
        lot.mevcut_kg, lot.mevcut_m2 = islem.giris_kg, islem.giris_m2
        lot.save(update_fields=["durum", "son_asama", "mevcut_kg", "mevcut_m2", "baslangic_m2"])
        if tamamlanmisti and siparis:
            if lot.tur == "tamir":
                TamirKaydi.objects.filter(lot=lot).update(bitis=None)
                if siparis.durum != "tamirde":
                    siparis.durum = "tamirde"
                    siparis.save(update_fields=["durum"])
            elif siparis.durum == "tamamlandi":
                siparis.durum = "uretimde"
                siparis.save(update_fields=["durum"])
        metin = f"↩ Yönetici geri aldı: {islem.asama.ad} bitirmesi geri alındı, iş yeniden bu istasyonda ({kim})."
    IsNotu.objects.create(lot=lot, metin=metin, asama=islem.asama, kullanici=kullanici)
    DuzeltmeKaydi.objects.create(tur="geri_al", lot=lot, siparis=siparis, kullanici=kullanici, metin=metin[:300])
    return metin


def _kenari_geri_al(siparis, asama):
    """Yanlış istasyonda başlatılan iş geri alınınca siparişin kenarı yine 'belli değil' olur (o istasyonda başka işi
    yoksa); yoksa halı asıl yapacak istasyonun ekranından kayboluyordu (2026-12-30)."""
    from .uyarilar import kenar_anahtari

    if siparis.kenar == kenar_anahtari(asama) and not IslemKaydi.objects.filter(
            lot__siparis=siparis, lot__tur="uretim", asama=asama).exclude(lot__durum="iptal").exists():
        siparis.kenar = ""
        siparis.save(update_fields=["kenar"])


def _baslangic_malzemesini_iade_et(lot):
    """Stok etiketiyle açılan işin ilk başlatması geri alınınca verilen malzeme stoğa döner (2026-12-30: dönmüyordu, aynı
    etiketle yeniden başlatınca program hata veriyordu)."""
    if lot.ana_lot_id or lot.bolunenler.exists() or not (lot.kaynaklar.exists() or lot.eski_stok_turu_id):
        return ""
    malzeme = sum((k.m2 for k in lot.kaynaklar.all()), Decimal(0))
    lot.kaynaklar.all().delete()
    net = is_net_m2(lot) or Decimal(0)
    lot.eski_stok_turu = None
    lot.baslangic_kg = lot.mevcut_kg = Decimal(0)
    lot.baslangic_m2 = lot.mevcut_m2 = net
    lot.save(update_fields=["eski_stok_turu", "baslangic_kg", "mevcut_kg", "baslangic_m2", "mevcut_m2"])
    return f", {sayi_metni(malzeme)} m² malzeme stoğa döndü" if malzeme else ""


# --- Düzeltme yetkisi: lazer tableti Lazer / Nakış / Kaplama'daki işleri düzeltir ---------------------------


def duzeltme_istasyonu_mu(asama):
    return asama is not None and (asama.lazer_mi or asama.ad.lower() in ("nakış", "kaplama"))


def duzeltebilir(kullanici, lot):
    """Yönetici her işi; düzeltme yetkili tablet yalnız Lazer / Nakış / Kaplama'nın ötesine geçmemiş işi düzeltir."""
    from .models import hesap_duzeltme_yetkili

    if getattr(kullanici, "is_superuser", False):
        return True
    if not hesap_duzeltme_yetkili(kullanici):
        return False
    return all(duzeltme_istasyonu_mu(i.asama) for i in lot.islemler.select_related("asama"))


def _kim(kullanici):
    return kullanici.get_full_name() or kullanici.username


def _lotu_iptal_et(lot, kullanici, neden):
    """İşi iptal eder: açık işlem kapanır, stoktan alınan malzeme stoğa döner. Geri açmak için durumunu döndürür."""
    acik = lot.islemler.filter(bitis__isnull=True).first()
    veri = {"lot": lot.pk, "durum": lot.durum, "son_asama": lot.son_asama_id, "acik_islem": acik.pk if acik else None,
            "kaynaklar": [[k.ham_deri_id, str(k.kg), str(k.m2)] for k in lot.kaynaklar.all()]}
    if acik is not None:
        acik.bitis = timezone.now()
        acik.cikis_kg, acik.cikis_m2 = acik.giris_kg, acik.giris_m2
        acik.aciklama = f"{acik.aciklama}\n(İş iptal edildi)".strip()
        acik.save()
    lot.kaynaklar.all().delete()
    bitmisti = lot.durum == "tamamlandi"
    lot.durum = "iptal"
    lot.save(update_fields=["durum"])
    if lot.tur == "tamir" and not bitmisti:  # tamir işi iptal: tamir kaydı kapanır, sipariş 'Tamirde' kalmaz
        veri["tamir"] = True
        tamir_bitti(lot)
    IsNotu.objects.create(lot=lot, metin=f"🗑 İş iptal edildi: {neden} ({_kim(kullanici)}).", asama=lot.son_asama,
                          kullanici=kullanici)
    return veri


def _neden(neden):
    neden = (neden or "").strip()
    if not neden:
        raise ValidationError("İptal nedenini yazın.")
    return neden[:200]


@transaction.atomic
def is_iptal(*, lot, kullanici, neden):
    lot = UretimLotu.objects.select_for_update().get(pk=lot.pk)
    neden = _neden(neden)
    if lot.durum == "iptal":
        raise ValidationError("Bu iş zaten iptal.")
    if not duzeltebilir(kullanici, lot):
        raise ValidationError("Bu işi iptal etme yetkiniz yok (iş Lazer / Nakış / Kaplama'yı geçmiş).")
    veri = _lotu_iptal_et(lot, kullanici, neden)
    if lot.siparis_id:
        lot.siparis.refresh_from_db()
        siparisi_tamamla(lot.siparis)  # öteki halılar bitmişse sipariş açıkta kalmaz
    return DuzeltmeKaydi.objects.create(tur="is_iptal", lot=lot, siparis=lot.siparis, kullanici=kullanici, neden=neden,
                                        metin=f"{lot} iptal edildi", veri={"lotlar": [veri]})


@transaction.atomic
def issiz_halilara_is_ac(*, siparis, kullanici):
    """İşi iptal edilmiş halılara baştan yeni iş açar (ilk istasyonda bekler). Eski iptal kaydı artık geri açılamaz ki aynı
    halının iki işi olmasın."""
    from .models import Siparis

    siparis = Siparis.objects.select_for_update().get(pk=siparis.pk)
    eskiler = siparis.issiz_isler
    if not eskiler:
        raise ValidationError(f"{siparis.siparis_no}: işi iptal edilmiş halı yok.")
    yeniler = []
    for eski in eskiler:
        m2 = is_net_m2(eski) or Decimal(0)
        yeni = UretimLotu.objects.create(siparis=siparis, kalem=eski.kalem, adet=eski.adet, baslangic_kg=Decimal(0),
                                         baslangic_m2=m2)
        eski.olculer.update(lot=yeni)
        eski.kalem = None
        eski.save(update_fields=["kalem"])
        for k in DuzeltmeKaydi.objects.filter(tur="is_iptal", lot=eski):
            k.veri = {}
            k.save(update_fields=["veri"])
        IsNotu.objects.create(lot=yeni, metin=f"İptal edilen {eski.lot_no} yerine baştan açıldı ({_kim(kullanici)}).",
                              kullanici=kullanici)
        yeniler.append(yeni)
    if siparis.durum == "tamamlandi":
        siparis.durum = "uretimde"
        siparis.save(update_fields=["durum"])
    return yeniler


def siparis_iptal_edilebilir(kullanici, siparis):
    if siparis is None or siparis.durum in ("iptal", "sevk"):
        return False
    return all(duzeltebilir(kullanici, l) for l in siparis.lotlar.all())


def _siparisi_iptal_et(siparis, kullanici, neden):
    """Siparişi bütün işleriyle iptal eder (iş istasyondan kalkar, ana malzemesi stoğa döner). Geri açmak için eski hâli döner."""
    lotlar = [_lotu_iptal_et(l, kullanici, neden) for l in siparis.lotlar.exclude(durum="iptal")]
    veri = {"siparis": siparis.pk, "siparis_durum": siparis.durum, "lotlar": lotlar, "post": 0}
    satir = siparis if siparis.post_urunu_id else getattr(siparis, "toplu_satir", None)
    for fis in satir.stok_fisleri if satir is not None else ():  # düşülen dana post da stoğa döner
        veri["post"] += fis.toplam_adet
        deri_satis_iptal(satis=fis, kullanici=kullanici, neden=f"{siparis.siparis_no} iptal edildi")
    siparis.durum = "iptal"
    siparis.sevk_tarihi = None
    siparis.save(update_fields=["durum", "sevk_tarihi"])
    return veri


@transaction.atomic
def siparis_iptal(*, siparis, kullanici, neden, yetkili=False, ret=False):
    """Siparişi bütün işleriyle iptal eder. ret: onay bekleyen sipariş 'Onaylanmadı' (bayi nedeni görür, geri açılabilir). yetkili: ofis sipariş sayfasından iptal ediyor (tablet düzeltme yetkisi aranmaz)."""
    from .models import Siparis

    siparis = Siparis.objects.select_for_update().get(pk=siparis.pk)
    neden = _neden(neden)
    # sevk edilmiş sipariş (deneme / yanlış kayıt) yalnız yönetici tarafından iptal edilir
    if siparis.durum == "iptal" or siparis.durum == "sevk" and not getattr(kullanici, "is_superuser", False) or not (yetkili or siparis_iptal_edilebilir(kullanici, siparis)):
        raise ValidationError("Bu siparişi iptal etme yetkiniz yok (bir işi Lazer / Nakış / Kaplama'yı geçmiş).")
    veri = _siparisi_iptal_et(siparis, kullanici, neden)
    if siparis.toplu_id:
        veri["toplu_durum"] = siparis.toplu.durum
        siparis.toplu.durumu_yenile()
    if ret:
        veri["ret"] = True
    return DuzeltmeKaydi.objects.create(
        tur="siparis_iptal", siparis=siparis, kullanici=kullanici, neden=neden, veri=veri,
        metin=f"{siparis.siparis_no} onaylanmadı" if ret else f"{siparis.siparis_no} iptal edildi ({len(veri['lotlar'])} iş)")


@transaction.atomic
def toplu_iptal(*, toplu, kullanici, neden, ret=False):
    """🗑 Toplu siparişi iptal eder: gönderilmemiş bütün halılar + işleri iptal, malzeme ve düşülen postlar stoğa döner.
    Sevk edilmiş halılar kalır (o zaman toplu sipariş 'Sevk edildi' olur); 'Sevk edildi' olanı yönetici hepsiyle iptal eder."""
    neden = _neden(neden)
    hepsi = toplu.durum == "sevk" and getattr(kullanici, "is_superuser", False)
    if toplu.durum == "iptal" or toplu.durum == "sevk" and not hepsi:
        raise ValidationError(f"{toplu.no} {toplu.get_durum_display().lower()}; iptal edilemez.")
    veri = {"toplu": toplu.pk, "toplu_durum": toplu.durum, "siparisler": []}
    postlar = 0
    for satir in toplu.satirlar.select_related("siparis", "urun"):
        s = satir.siparis
        if s is None or s.durum == "iptal" or s.durum == "sevk" and not hepsi:
            continue
        veri["siparisler"].append(_siparisi_iptal_et(s, kullanici, neden))
        postlar += veri["siparisler"][-1]["post"]
    if not veri["siparisler"]:
        raise ValidationError(f"{toplu.no}: iptal edilecek halı yok, hepsi sevk edilmiş.")
    toplu.durumu_yenile()
    if ret:
        veri["ret"] = True
    return DuzeltmeKaydi.objects.create(
        tur="toplu_iptal", kullanici=kullanici, neden=neden, veri=veri,
        metin=f"{toplu.no} ({toplu.musteri}) {'onaylanmadı' if ret else 'iptal edildi'}: {len(veri['siparisler'])} satır"
              + (f", {postlar} post stoğa döndü" if postlar else ""))


def _silinecek_dosyalar(siparisler):
    dosyalar = [f.resim for s in siparisler for f in s.fotograflar.all()]
    return dosyalar + [m.foto for s in siparisler for m in s.mesajlar.all() if m.foto]


def _tamamen_sil(siparisler, dosyalar, metin, kullanici):
    pkler = [s.pk for s in siparisler]
    dosyalar = [(d.storage, d.name) for d in dosyalar + _silinecek_dosyalar(siparisler) if d]
    UretimLotu.objects.filter(siparis_id__in=pkler).delete()
    for s in siparisler:
        DuzeltmeKaydi.objects.filter(siparis=s).update(veri={})  # silinen sipariş geri açılamaz
        s.delete()
    DuzeltmeKaydi.objects.create(tur="silindi", kullanici=kullanici, metin=metin[:300])
    transaction.on_commit(lambda: [depo.delete(ad) for depo, ad in dosyalar])


def _silme_denetimi(kullanici, kayit, no):
    if not getattr(kullanici, "is_superuser", False):
        raise ValidationError("Siparişi yalnız yönetici tamamen silebilir.")
    if kayit.durum != "iptal":
        raise ValidationError(f"{no}: önce iptal edin, sonra silin (malzeme stoğa dönsün).")


def _odeme_yazisi(kayit):
    return f"; {kayit.para(kayit.odenen)} ödeme kaydı da silindi" if kayit.odenen else ""


@transaction.atomic
def siparis_sil(*, siparis, kullanici):
    """Yönetici: iptal edilmiş (deneme) siparişi ödemeleri, işleri ve fotoğraflarıyla tamamen siler (kullanıcı 2026-12-23)."""
    _silme_denetimi(kullanici, siparis, siparis.siparis_no)
    if siparis.toplu_id:
        raise ValidationError(f"Bu halı {siparis.toplu.no} toplu siparişinin satırı; toplu sipariş birlikte silinir.")
    metin = f"{siparis.siparis_no} ({siparis.musteri}) silindi{_odeme_yazisi(siparis)}"
    _tamamen_sil([siparis], [], metin, kullanici)
    return metin


@transaction.atomic
def toplu_sil(*, toplu, kullanici):
    """Yönetici: iptal edilmiş (deneme) toplu siparişi bütün halıları, ödemeleri ve fişiyle tamamen siler."""
    _silme_denetimi(kullanici, toplu, toplu.no)
    siparisler = list(toplu.siparisler.all())
    metin = f"{toplu.no} ({toplu.musteri}, {len(siparisler)} satır) silindi{_odeme_yazisi(toplu)}"
    dosyalar = [f.resim for f in toplu.fisler.all()]
    for k in DuzeltmeKaydi.objects.filter(tur="toplu_iptal"):
        if k.veri.get("toplu") == toplu.pk:
            k.veri = {}
            k.save(update_fields=["veri"])
    _tamamen_sil(siparisler, dosyalar, metin, kullanici)
    toplu.delete()
    return metin


def _stok_yeter_mi(lotlar):
    """İptali geri açılacak işlerin malzemesi stokta duruyor mu? Yetmezse açılmaz (stok eksiye düşüyordu)."""
    gereken = {}
    for v in lotlar:
        if not UretimLotu.objects.filter(pk=v["lot"], durum="iptal").exists():
            continue
        for ham, kg, m2 in v["kaynaklar"]:
            onceki = gereken.get(ham, (Decimal(0), Decimal(0)))
            gereken[ham] = (onceki[0] + Decimal(kg), onceki[1] + Decimal(m2))
    eksik = []
    for ham, (kg, m2) in gereken.items():
        stok = HamDeriGirisi.objects.select_for_update().filter(pk=ham).first()
        if stok is None:
            eksik.append("işin malzemesinin stok kaydı silinmiş")
        elif m2 > stok.kalan_m2 or kg > max(stok.kalan_kg, Decimal(0)):
            eksik.append(f"{stok.lot_no} ({stok.cesit_metni}): {sayi_metni(m2)} m² gerekiyor, "
                         f"{sayi_metni(stok.kalan_m2)} m² var")
    if eksik:
        raise ValidationError("Geri açılamadı, malzeme bu arada kullanılmış: " + "; ".join(eksik) + ".")


def _isleri_geri_ac(lotlar, kullanici):
    for v in lotlar:
        lot = UretimLotu.objects.select_for_update().filter(pk=v["lot"]).first()
        if lot is None or lot.durum != "iptal":
            continue
        for ham, kg, m2 in v["kaynaklar"]:
            LotKaynagi.objects.create(uretim_lotu=lot, ham_deri_id=ham, kg=Decimal(kg), m2=Decimal(m2))
        durum = v["durum"]
        if v.get("acik_islem") and not lot.islemler.filter(bitis__isnull=True).exists():
            IslemKaydi.objects.filter(pk=v["acik_islem"]).update(bitis=None, cikis_kg=None, cikis_m2=None)
        elif durum == "islemde":
            durum = "bekliyor"
        lot.durum = durum
        lot.son_asama_id = v["son_asama"]
        lot.save(update_fields=["durum", "son_asama"])
        siparis = lot.siparis
        if v.get("tamir"):
            TamirKaydi.objects.filter(lot=lot).update(bitis=None)
            if siparis.durum in ("tamamlandi", "sevk"):
                siparis.durum = "tamirde"
                siparis.save(update_fields=["durum"])
        elif siparis is not None and siparis.durum == "tamamlandi" and durum != "tamamlandi":
            siparis.durum = "uretimde"
            siparis.save(update_fields=["durum"])
        IsNotu.objects.create(lot=lot, metin=f"↩ Yönetici iptali geri açtı ({_kim(kullanici)}).", kullanici=kullanici)


@transaction.atomic
def iptali_geri_ac(*, kayit, kullanici):
    """Yönetici: iptal edilen işi / siparişi / toplu siparişi eski hâline döndürür (alınan malzeme yeniden stoktan düşer;
    toplu siparişte dana post yeniden düşülmeyi bekler)."""
    from .models import Siparis, TopluSiparis

    kayit = DuzeltmeKaydi.objects.select_for_update().get(pk=kayit.pk)
    if not getattr(kullanici, "is_superuser", False):
        raise ValidationError("İptali yalnız yönetici geri açabilir.")
    if kayit.tur not in ("is_iptal", "siparis_iptal", "toplu_iptal") or kayit.geri_acildi or not kayit.veri:
        raise ValidationError("Bu kayıt geri açılamaz.")
    toplu = None
    _stok_yeter_mi([l for v in kayit.veri.get("siparisler", []) for l in v["lotlar"]] + kayit.veri.get("lotlar", []))
    if kayit.tur == "toplu_iptal":
        toplu = TopluSiparis.objects.filter(pk=kayit.veri.get("toplu")).first()
        for v in kayit.veri.get("siparisler", []):
            _isleri_geri_ac(v["lotlar"], kullanici)
            Siparis.objects.filter(pk=v["siparis"], durum="iptal").update(durum=v["siparis_durum"])
    else:
        _isleri_geri_ac(kayit.veri.get("lotlar", []), kullanici)
        if kayit.tur == "siparis_iptal" and kayit.siparis_id:
            kayit.siparis.durum = kayit.veri.get("siparis_durum") or "acik"
            kayit.siparis.save(update_fields=["durum"])
            toplu = kayit.siparis.toplu
    if toplu is not None and kayit.veri.get("toplu_durum"):
        toplu.durum = kayit.veri["toplu_durum"]
        toplu.save(update_fields=["durum"])
    if kayit.veri.get("ret") and kayit.siparis_id:  # onaylanmayan tasarım yeniden 'Onay bekliyor'
        from .models import Tasarim

        Tasarim.objects.filter(siparis_id=kayit.siparis_id, durum="reddedildi").update(durum="gonderildi")
    kayit.geri_acildi = True
    kayit.save(update_fields=["geri_acildi"])
    DuzeltmeKaydi.objects.create(tur="geri_ac", lot=kayit.lot, siparis=kayit.siparis, kullanici=kullanici,
                                 metin=f"Geri açıldı: {kayit.metin}"[:300])


def kendi_istasyonu(kullanici):
    """İstasyon hesabının (tablet / kişisel telefon) bağlı istasyonu; ofis ve yönetici için None (her şeyi görür)."""
    from .models import hesap_istasyonu

    if getattr(kullanici, "is_staff", False):
        return None
    return hesap_istasyonu(kullanici)


# --- Öncelik (2026-11-23): ofis ve lazer ustası işleri öne alır, sıralar; bütün istasyonlarda geçerli ----------

ONCELIK_DURUMLARI = ("acik", "uretimde", "tamirde")


def oncelik_yetkisi(kullanici):
    """Öncelik sırasını ofis / yönetici ve lazer istasyonuna bağlı hesap (lazer ustası) değiştirir."""
    if getattr(kullanici, "is_staff", False):
        return True
    istasyon = kendi_istasyonu(kullanici)
    return istasyon is not None and istasyon.lazer_mi


def oncelikli_siparisler():
    """⚡ Öncelikli listesi sırasıyla: elle sıralananlar (oncelik_sira), sonra sırası verilmemiş acil siparişler."""
    from django.db.models import F, Q

    from .models import Siparis

    return list(Siparis.objects.filter(Q(oncelik_sira__isnull=False) | Q(acil=True), durum__in=ONCELIK_DURUMLARI)
                .order_by(F("oncelik_sira").asc(nulls_last=True), "teslim_tarihi", "pk"))


@transaction.atomic
def oncelik_degistir(*, siparis, islem):
    """islem: 'ekle' (listenin sonuna), 'cikar' (acil işareti de kalkar, 2026-12-23: tek ⚡ Öne al), 'yukari', 'asagi'."""
    from django.db.models import Max

    from .models import Siparis

    if islem == "ekle":
        if siparis.oncelik_sira is None:
            son = Siparis.objects.filter(oncelik_sira__isnull=False).aggregate(m=Max("oncelik_sira"))["m"] or 0
            siparis.oncelik_sira = son + 1
            siparis.save(update_fields=["oncelik_sira"])
        return
    if islem == "cikar":
        siparis.oncelik_sira, siparis.acil = None, False
        siparis.save(update_fields=["oncelik_sira", "acil"])
        return
    liste = oncelikli_siparisler()
    for i, sp in enumerate(liste, 1):  # sıra numaraları 1, 2, 3… (acil olanlar da sıraya girer)
        if sp.oncelik_sira != i:
            Siparis.objects.filter(pk=sp.pk).update(oncelik_sira=i)
            sp.oncelik_sira = i
    yer = next((i for i, sp in enumerate(liste) if sp.pk == siparis.pk), None)
    if yer is None:
        return
    komsu = yer - 1 if islem == "yukari" else yer + 1
    if 0 <= komsu < len(liste):
        a, b = liste[yer], liste[komsu]
        Siparis.objects.filter(pk=a.pk).update(oncelik_sira=b.oncelik_sira)
        Siparis.objects.filter(pk=b.pk).update(oncelik_sira=a.oncelik_sira)


# --- Stok hareketleri ---------------------------------------------------------


def malzeme_giris(*, malzeme, miktar, kullanici=None, tedarikci=None, aciklama=""):
    if miktar is None or miktar <= 0:
        raise ValidationError("Giriş miktarı sıfırdan büyük olmalı.")
    return MalzemeHareketi.objects.create(malzeme=malzeme, tur="giris", miktar=miktar, kullanici=kullanici,
                                          tedarikci=tedarikci, aciklama=aciklama)


@transaction.atomic
def malzeme_duzelt(*, malzeme, neden, miktar, kullanici=None, aciklama=""):
    """Sayımda miktar = sayılan gerçek stok (fark kaydedilir); diğer nedenlerde miktar = stoktan düşülecek."""
    if miktar is None or miktar < 0:
        raise ValidationError("Miktar negatif olamaz.")
    if neden == "sayim":
        fark = miktar - malzeme.stok
        if fark == 0:
            raise ValidationError("Sayılan miktar sistemdekiyle aynı, düzeltme gerekmiyor.")
    else:
        if miktar == 0:
            raise ValidationError("Düşülecek miktarı girin.")
        if miktar > malzeme.stok:
            raise ValidationError(f"Stokta {sayi_metni(malzeme.stok)} {malzeme.get_birim_display()} var, daha fazlası düşülemez. "
                                  "Gerçek stok farklıysa 'Sayım farkı' seçip saydığınız miktarı yazın.")
        fark = -miktar
    return MalzemeHareketi.objects.create(malzeme=malzeme, tur=neden, miktar=fark, kullanici=kullanici,
                                          aciklama=aciklama)


@transaction.atomic
def deri_duzelt(*, ham_deri, neden, kg, m2, kullanici=None, aciklama=""):
    """Sayımda kg/m² = sayılan gerçek kalan; diğer nedenlerde kg/m² = stoktan düşülecek miktar. Boş (None) = değişmesin."""
    ham_deri = HamDeriGirisi.objects.select_for_update().get(pk=ham_deri.pk)
    if neden == "sayim":
        if kg is None and m2 is None:
            raise ValidationError("Sayılan m²'yi (ya da kg'yi) yazın. Stok gerçekten bittiyse 0 yazın.")
        kg = ham_deri.kalan_kg if kg is None else kg
        m2 = ham_deri.kalan_m2 if m2 is None else m2
    kg, m2 = kg or Decimal(0), m2 or Decimal(0)
    if kg < 0 or m2 < 0:
        raise ValidationError("Miktar negatif olamaz.")
    if neden == "sayim":
        fark_kg, fark_m2 = kg - ham_deri.kalan_kg, m2 - ham_deri.kalan_m2
        if not fark_kg and not fark_m2:
            raise ValidationError("Sayılan miktar sistemdekiyle aynı, düzeltme gerekmiyor.")
    else:
        if not kg and not m2:
            raise ValidationError("Düşülecek kg veya m² girin.")
        if kg > ham_deri.kalan_kg or m2 > ham_deri.kalan_m2:
            raise ValidationError(f"Stokta {sayi_metni(ham_deri.kalan_kg)} kg / {sayi_metni(ham_deri.kalan_m2)} m² var, daha fazlası düşülemez.")
        fark_kg, fark_m2 = -kg, -m2
    return DeriDuzeltme.objects.create(ham_deri=ham_deri, neden=neden, kg=fark_kg, m2=fark_m2,
                                       kullanici=kullanici, aciklama=aciklama)


# --- Deri satışı ---------------------------------------------------------------


@transaction.atomic
def deri_sat(*, musteri, satirlar, tarih=None, belge_no="", aciklama="", kullanici=None, toplu_satir=None, siparis=None):
    """Stoktan satış fişi: satirlar = [(stok lotu, adet, m2)]. Adeti olan stokta adet (m² ve kg bir derinin ortalamasıyla),
    adetsiz stokta (rulo) m² düşülür. Aynı stok iki satırda geçerse toplanır."""
    toplam = {}
    for stok, adet, m2 in satirlar:
        onceki = toplam.get(stok.pk, (0, Decimal(0)))
        toplam[stok.pk] = (onceki[0] + (adet or 0), onceki[1] + (m2 or Decimal(0)))
    if not toplam:
        raise ValidationError("En az bir stok satırı girin.")
    kilitli = {h.pk: h for h in HamDeriGirisi.objects.select_for_update().filter(pk__in=toplam)}
    hatalar, dusumler = [], []
    for pk, (adet, m2) in toplam.items():
        stok = kilitli[pk]
        if stok.adetli_mi:
            if adet < 1:
                hatalar.append(f"{stok.lot_no}: satılan adedi yazın.")
                continue
            if adet > stok.kalan_adet:
                hatalar.append(f"{stok.lot_no}: stokta {stok.kalan_adet} adet var, {adet} adet satılamaz.")
                continue
            dus_m2 = min((stok.m2 * adet / stok.adet).quantize(Decimal("0.01")), stok.kalan_m2)
            dus_kg = min((stok.kg * adet / stok.adet).quantize(Decimal("0.01")), max(stok.kalan_kg, Decimal(0)))
            if adet == stok.kalan_adet and stok.kalan_m2 - dus_m2 < stok.birim_m2 / 5:  # son deri: yuvarlama artığı kalmasın
                dus_m2, dus_kg = stok.kalan_m2, max(stok.kalan_kg, Decimal(0))
        else:
            if m2 <= 0:
                hatalar.append(f"{stok.lot_no}: bu mal m² ile satılır, satılan m²'yi yazın.")
                continue
            if m2 > stok.kalan_m2:
                hatalar.append(f"{stok.lot_no}: stokta {sayi_metni(stok.kalan_m2)} m² var.")
                continue
            dus_m2 = m2
            dus_kg = (stok.kg * m2 / stok.m2).quantize(Decimal("0.01")) if stok.m2 else Decimal(0)
            dus_kg = min(dus_kg, max(stok.kalan_kg, Decimal(0)))
        dusumler.append((stok, adet if stok.adetli_mi else 0, dus_m2, dus_kg))
    if hatalar:
        raise ValidationError(hatalar)
    satis = DeriSatisi.objects.create(musteri=musteri, tarih=tarih or timezone.localdate(), belge_no=belge_no,
                                      aciklama=aciklama, kullanici=kullanici, toplu_satir=toplu_satir, siparis=siparis)
    for stok, adet, m2, kg in dusumler:
        DeriDuzeltme.objects.create(ham_deri=stok, neden="satis", satis=satis, adet=-adet, m2=-m2, kg=-kg,
                                    kullanici=kullanici, aciklama=f"{satis.fis_no} · {musteri}"[:200])
    return satis


@transaction.atomic
def deri_satis_iptal(*, satis, kullanici, neden=""):
    """Yönetici: satış fişini iptal eder; düşülen mal ters kayıtla stoğa döner (geçmiş kalır)."""
    satis = DeriSatisi.objects.select_for_update().get(pk=satis.pk)
    if satis.iptal:
        raise ValidationError("Bu satış zaten iptal edilmiş.")
    for d in satis.satirlar():
        DeriDuzeltme.objects.create(ham_deri=d.ham_deri, neden="satisiptal", satis=satis, adet=-d.adet, m2=-d.m2,
                                    kg=-d.kg, kullanici=kullanici, aciklama=f"{satis.fis_no} iptal: {neden}"[:200])
    satis.iptal, satis.iptal_eden, satis.iptal_zamani, satis.iptal_nedeni = True, kullanici, timezone.now(), neden[:200]
    satis.save(update_fields=["iptal", "iptal_eden", "iptal_zamani", "iptal_nedeni"])
    return satis


# --- Fason (pres / lamine) ----------------------------------------------------

UST_KATMANLAR = ("rono", "rona", "suni deri")  # Birleşik malzemenin rengi ve modeli bu katmandan gelir.


def _toplam_kaynak(kaynaklar):
    toplam = {}
    for stok, kg, m2 in kaynaklar:
        onceki = toplam.get(stok.pk, (stok, Decimal(0), Decimal(0)))
        toplam[stok.pk] = (stok, onceki[1] + (kg or 0), onceki[2] + (m2 or 0))
    return toplam


@transaction.atomic
def fasona_gonder(*, fasoncu, hedef_tur, kaynaklar, kullanici=None, notlar=""):
    """Stok lotlarından fasoncuya malzeme gönderir; gönderilen miktarlar stoktan düşer.

    kaynaklar: [(stok_lotu, kg, m2), ...]
    """
    toplam = _toplam_kaynak(kaynaklar)
    if not toplam:
        raise ValidationError("Gönderilen en az bir stok lotu girin.")
    if not hedef_tur.bilesik:
        raise ValidationError(f"“{hedef_tur}” birleşik bir malzeme değil.")
    kilitli = {h.pk: h for h in HamDeriGirisi.objects.select_for_update().filter(pk__in=toplam)}
    hatalar = []
    for pk, (_, kg, m2) in toplam.items():
        stok = kilitli[pk]
        if kg <= 0 and m2 <= 0:
            hatalar.append(f"{stok.lot_no}: gönderilen m² (ya da kg) girin.")
        if kg > stok.kalan_kg or m2 > stok.kalan_m2:
            hatalar.append(f"{stok.lot_no}: stokta {sayi_metni(stok.kalan_kg)} kg / {sayi_metni(stok.kalan_m2)} m² kaldı.")
    if hatalar:
        raise ValidationError(hatalar)

    fason = FasonIsi.objects.create(fasoncu=fasoncu, hedef_tur=hedef_tur, kullanici=kullanici, notlar=notlar)
    DeriDuzeltme.objects.bulk_create(
        DeriDuzeltme(ham_deri=kilitli[pk], neden="fason", fason=fason, kg=-kg, m2=-m2, kullanici=kullanici,
                     aciklama=f"{fason.no} – {fasoncu}")
        for pk, (_, kg, m2) in toplam.items()
    )
    return fason


# --- Toplu stok: rulo malzemede gelen mal eskisine eklenir ----------------------------


def toplu_esi(tur, renk, model, tedarikci):
    """Toplu türde aynı tür + renk + model + firmadan stok kaydı (yoksa None)."""
    if not tur.toplu:
        return None
    aranan = stok_anahtari(tur.pk, renk, model, tedarikci.pk)
    for h in (HamDeriGirisi.objects.select_for_update().filter(deri_turu=tur, tedarikci=tedarikci)
              .order_by("tarih", "lot_no", "pk")):
        if stok_anahtari(h.deri_turu_id, h.renk, h.model, h.tedarikci_id) == aranan:
            return h
    return None


@transaction.atomic
def stok_girisi(yeni, kullanici=None, kaynak="giris", fason=None):
    """Kaydedilmemiş stok kaydını (HamDeriGirisi) stoğa alır. Toplu türde eşi varsa miktar onun üstüne eklenir,
    geliş geçmişe yazılır. (stok kaydı, eklendi mi, önceki toplam m²) döner."""
    es = toplu_esi(yeni.deri_turu, yeni.renk, yeni.model, yeni.tedarikci)
    if es is None:
        yeni.save()
        if yeni.deri_turu.toplu:
            StokGelisi.objects.create(
                ham_deri=yeni, tarih=yeni.tarih, tedarikci=yeni.tedarikci, kg=yeni.kg or 0, m2=yeni.m2,
                adet=yeni.adet, giris_birimi=yeni.giris_birimi, giris_miktari=yeni.giris_miktari, en_cm=yeni.en_cm,
                kaynak=kaynak, fason=fason, notlar=yeni.notlar, kullanici=kullanici)
        return yeni, False, None
    onceki = es.kalan_m2
    StokGelisi.objects.create(
        ham_deri=es, tarih=yeni.tarih, tedarikci=yeni.tedarikci, kg=yeni.kg or 0, m2=yeni.m2, adet=yeni.adet,
        giris_birimi=yeni.giris_birimi, giris_miktari=yeni.giris_miktari, en_cm=yeni.en_cm, kaynak=kaynak,
        fason=fason, notlar=yeni.notlar, kullanici=kullanici)
    es.m2 += yeni.m2
    es.kg += yeni.kg or 0
    if yeni.adet:
        es.adet = (es.adet or 0) + yeni.adet
    es.save(update_fields=["m2", "kg", "adet"])
    return es, True, onceki


def _giris_engeli(stok, m2, adet):
    """Bu stok girişi neden geri alınamaz ('' = alınabilir)."""
    if m2 > stok.kalan_m2 or (adet and stok.adetli_mi and adet > stok.kalan_adet):
        return "gelen malın bir kısmı kullanılmış ya da satılmış"
    return ""


def geri_alinabilir_giris(stok):
    """Yönetici: yanlış girilen stok. Toplu malda SON geliş, ötekilerde hiç kullanılmamış kayıt. (geliş ya da None, engel)"""
    if stok.deri_turu.toplu:
        gelis = stok.gelisler.order_by("-olusturma", "-pk").first()
        if gelis is None or gelis.kaynak == "birlesme":
            return None, "bu kayıt eski kayıtlardan birleşti"
        return gelis, _giris_engeli(stok, gelis.m2, gelis.adet)
    if stok.cikislar.exists() or stok.duzeltmeler.exists():
        return None, "bu stoktan mal kullanılmış, satılmış ya da düzeltilmiş"
    return None, ""


@transaction.atomic
def stok_girisi_geri_al(*, stok, kullanici):
    """Yanlış ya da iki kez girilen stoğu geri alır; fason teslimiyse iş yeniden 'Fasonda' olur (2026-12-30)."""
    if not kullanici.is_superuser:
        raise ValidationError("Stok girişini yalnız yönetici geri alabilir.")
    stok = HamDeriGirisi.objects.select_for_update().select_related("deri_turu", "tedarikci").get(pk=stok.pk)
    gelis, engel = geri_alinabilir_giris(stok)
    if engel:
        raise ValidationError(f"{stok.lot_no} geri alınamadı: {engel}. Sayım düzeltmesi yapın.")
    fasonlar = FasonIsi.objects.filter(pk=gelis.fason_id) if gelis is not None else FasonIsi.objects.filter(gelen_lot=stok)
    fasonlar.filter(durum="teslim").update(durum="fasonda", teslim=None, gelen_lot=None, gelen_m2=None)
    m2 = gelis.m2 if gelis is not None else stok.m2
    metin = f"Stok girişi geri alındı: {stok.lot_no} {stok.cesit_metni} ({stok.tedarikci}), {sayi_metni(m2)} m²"
    kalan = gelis is not None and stok.gelisler.exclude(pk=gelis.pk).exists()
    if kalan:
        stok.m2 -= gelis.m2
        stok.kg -= gelis.kg or 0
        if gelis.adet and stok.adet:
            stok.adet = max(stok.adet - gelis.adet, 0) or None
        stok.save(update_fields=["m2", "kg", "adet"])
        gelis.delete()
    elif stok.cikislar.exists() or stok.duzeltmeler.exists():
        raise ValidationError(f"{stok.lot_no} geri alınamadı: bu stoktan mal kullanılmış ya da düzeltilmiş. Sayım düzeltmesi yapın.")
    else:
        stok.delete()
    DuzeltmeKaydi.objects.create(tur="silindi", kullanici=kullanici, metin=metin[:300])
    return metin, kalan


def ust_katman(fason):
    """Gönderilenler arasında rengi/modeli belirleyen üst katman lotu (rono ya da suni deri); yoksa renkli ilk lot."""
    lotlar = [lot for lot, _, _ in fason.gidenler()]
    for lot in lotlar:
        if lot.deri_turu.ad.lower() in UST_KATMANLAR:
            return lot
    return next((lot for lot in lotlar if lot.renk or lot.model), None)


@transaction.atomic
def fason_teslim_al(*, fason, m2, kg=None, adet=None, renk=None, model=None, kullanici=None, notlar=""):
    """Fasondan gelen malzemeyi yeni bir stok lotu olarak açar. Renk/model verilmezse üst katmandan gelir."""
    fason = FasonIsi.objects.select_for_update().get(pk=fason.pk)
    if fason.durum != "fasonda":
        raise ValidationError(f"{fason.no} {fason.get_durum_display().lower()}, yeniden teslim alınamaz.")
    if m2 is None or m2 <= 0:
        raise ValidationError("Gelen m² miktarını girin.")
    ust = ust_katman(fason)
    lot, _, _ = stok_girisi(HamDeriGirisi(
        tedarikci=fason.fasoncu, deri_turu=fason.hedef_tur, m2=m2, kg=kg or 0, adet=adet,
        giris_birimi="m2", giris_miktari=m2,
        renk=renk if renk is not None else (ust.renk if ust else ""),
        model=model if model is not None else (ust.model if ust else ""),
        notlar=(f"{fason.no} fasondan geldi. {notlar}").strip(),
    ), kullanici=kullanici, kaynak="fason", fason=fason)
    fason.durum = "teslim"
    fason.teslim = timezone.now()
    fason.gelen_lot = lot
    fason.gelen_m2 = m2
    fason.save(update_fields=["durum", "teslim", "gelen_lot", "gelen_m2"])
    return lot


@transaction.atomic
def fason_iptal(*, fason):
    """Fasona hiç gitmediyse: gönderim düzeltmeleri silinir, miktarlar stoğa geri döner."""
    fason = FasonIsi.objects.select_for_update().get(pk=fason.pk)
    if fason.durum != "fasonda":
        raise ValidationError(f"{fason.no} {fason.get_durum_display().lower()}, iptal edilemez.")
    fason.gonderimler.all().delete()
    fason.durum = "iptal"
    fason.save(update_fields=["durum"])
    return fason


def stok_kalitesi(stok):
    """Stok kaydının kalitesi (A/B/C, bilinmiyorsa ''): kalite kutusu ya da adındaki 'A kalite' yazısı."""
    from .stok_birlestir import kucuk
    if stok.kalite in ("A", "B", "C"):
        return stok.kalite
    m = re.search(r"\b([abc])\s*[-.]?\s*kal[iı]te", kucuk(stok.cesit_metni))
    return m.group(1).upper() if m else ""


def adetli_stoklar(urun):
    """🐄 2026-12-23 (kullanıcı: 'A kalite post, B kalite diye'): adetle satılan ürünün (dana post) stok çeşitleri.
    Ürünün stok türü (post = 'Dana / inek', kullanıcı 2026-12-23) + adında 'post' geçen stoklar. Dönen: (çeşitler, adedi yazılmamışlar);
    çeşit = tür + renk + model + kalite, içindeki kayıtlar eskiden yeniye."""
    from .stok_birlestir import kucuk
    if not urun.stok_turu_id:
        return [], []
    q = Q(deri_turu_id=urun.stok_turu_id)
    if "post" in urun.ad.lower():
        q |= Q(deri_turu__ad__icontains="post") | Q(renk__icontains="post") | Q(model__icontains="post")
    cesitler, adetsiz = {}, []
    for stok in HamDeriGirisi.objects.filter(q).select_related("deri_turu", "tedarikci").order_by("tarih", "pk"):
        if stok.kalan_m2 <= 0:
            continue
        var = stok.kalan_adet
        if var is None:
            adetsiz.append(stok)
            continue
        if not var:
            continue
        kalite = stok_kalitesi(stok)
        c = cesitler.setdefault((stok.deri_turu_id, kucuk(stok.renk), kucuk(stok.model), kalite), {
            "kod": stok.pk, "kalite": kalite, "renk": stok.renk or stok.model, "tur_id": stok.deri_turu_id,
            "ad": stok.cesit_metni + (f" · {kalite} kalite" if kalite and "kalite" not in kucuk(stok.cesit_metni) else ""),
            "adlar": {kucuk(stok.renk), kucuk(stok.model)} - {""}, "kalan": 0, "stoklar": []})
        c["kalan"] += var
        c["stoklar"].append((stok, var))
    return sorted(cesitler.values(), key=lambda c: (c["kalite"] or "Z", c["ad"])), adetsiz


@transaction.atomic
def adetli_stoktan_dus(satir, secimler, kullanici=None):
    """Dana post satırını (toplu sipariş satırı ya da tekli sipariş) seçilen çeşitlerden düşer. secimler = [(çeşit, adet)]; çeşidin eski kayıtları önce biter."""
    satirlar = []
    for cesit, adet in secimler:
        if adet > cesit["kalan"]:
            raise ValidationError(f"{cesit['ad']}: stokta {cesit['kalan']} adet var, {adet} adet düşülemez.")
        for stok, var in cesit["stoklar"]:
            al = min(var, adet)
            if al > 0:
                satirlar.append((stok, al, None))
                adet -= al
    toplam = sum(a for _, a, _ in satirlar)
    if not toplam:
        raise ValidationError("Hangi çeşitten kaç adet verildiğini yazın.")
    if toplam > satir.stok_eksik:
        raise ValidationError(f"Bu siparişte düşülecek {satir.stok_eksik} adet kaldı, {toplam} adet yazdınız.")
    return deri_sat(satirlar=satirlar, kullanici=kullanici, **satir.satis_bilgisi)


def adetli_stoktan_kendiliginden(satir, kullanici=None):
    """Onayda: siparişte yazan kalite ve renge uyan TEK çeşit varsa ondan düşer (yetmezse olan kadar). Birden çok çeşit
    uyuyorsa tahmin etmez, ofis seçer → None."""
    from .stok_birlestir import kucuk
    cesitler, _ = adetli_stoklar(satir.post_urunu)
    renk = kucuk(satir.renk_notu)
    if renk in ("karışık", "karisik") and not any(  # stokta adı 'Karışık' olan çeşit varsa istenen odur, yoksa 'fark etmez'
            renk in c["adlar"] and (not satir.kalite or c["kalite"] == satir.kalite) for c in cesitler):
        renk = ""
    uyan = [c for c in cesitler if (not satir.kalite or c["kalite"] == satir.kalite) and (not renk or renk in c["adlar"])]
    if len(uyan) != 1 or not satir.stok_eksik:
        return None
    if not (satir.kalite or renk) and uyan[0]["tur_id"] != satir.post_urunu.stok_turu_id:
        return None  # adı benzeyen başka bir stok (ör. kuzu postu) sorulmadan düşülmez
    return adetli_stoktan_dus(satir, [(uyan[0], min(uyan[0]["kalan"], satir.stok_eksik))], kullanici)


def postu_ver(siparis, kullanici=None, cesit=None):
    """🐄 Tekli dana post siparişi onaylandı: ofisin seçtiği çeşitten (yoksa siparişteki kalite + renge uyan tek çeşitten)
    düşer. Ofise söylenecek yazıları döndürür."""
    yazilar = []
    if cesit is not None and siparis.stok_eksik:
        fis = adetli_stoktan_dus(siparis, [(cesit, min(cesit["kalan"], siparis.stok_eksik))], kullanici)
    else:
        fis = adetli_stoktan_kendiliginden(siparis, kullanici)
    if fis is not None:
        yazilar.append(f"✓ {fis.toplam_adet} adet {siparis.post_urunu.ad.lower()} stoktan düşüldü ({fis.fis_no}).")
    if siparis.stok_eksik:
        yazilar.append(f"🐄 {siparis.stok_eksik} adet {siparis.post_urunu.ad.lower()} stoktan düşülmeyi bekliyor: sipariş "
                       "sayfasındaki 🐄 kutusunda hangi kalite ve renkten verildiğini yazın.")
    return yazilar


def stok_adedini_yaz(stok, var):
    """m² ile girilmiş, adedi yazılmamış stokta 'şu an kaç adet var' yazılır; bundan sonra adetle düşülür."""
    kalan = stok.kalan_m2
    if stok.adet or kalan <= 0 or var < 1:
        raise ValidationError("Bu stok kaydına adet yazılamaz.")
    stok.adet = math.ceil(var * stok.m2 / kalan)
    stok.save(update_fields=["adet"])
