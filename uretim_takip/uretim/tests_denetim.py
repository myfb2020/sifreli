"""2026-12-30 program denetimi (47. iş) düzeltmelerinin testleri: her bulgu için 'eskiden yanlıştı' durumu."""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import servisler
from .models import (Asama, DeriTuru, DuzeltmeKaydi, HaliTuru, HamDeriGirisi, KatalogModeli, LotKaynagi, Musteri, Siparis, SiparisKalemi,
                     SiparisMesaji, SiparisOdemesi, TamirKaydi, Tasarim, Tedarikci, TopluSiparis, UrunFiyati, UretimLotu,
                     para_oku)
from .tests import ILERI, TemelVeri


class DenetimTemeli(TemelVeri):
    def setUp(self):
        from .hesaplar import HesapFormu

        self.yonetici = get_user_model().objects.create_superuser("yon", password="x")
        form = HesapFormu({"kullanici_adi": "bayi-ankara", "tur": "bayi", "sifre": "gizli123", "sifre_tekrar": "gizli123",
                           "yeni_bayi": "Ankara Bayi", "aktif": "on"})
        self.assertTrue(form.is_valid(), form.errors)
        self.bayi_hesap = form.kaydet(self.yonetici)
        self.bayi = Musteri.objects.get(ad="Ankara Bayi")
        self.suni = HaliTuru.objects.get(ad="Suni deri halı")
        self.client.force_login(self.yonetici)

    def siparis_ac(self, *olculer, musteri=None, durum="acik", **kw):
        s = Siparis.objects.create(musteri=musteri or self.bayi, urun="Deneme halı", teslim_tarihi=timezone.localdate() + timedelta(days=9),
                                   hali_turu=self.suni, durum=durum, **kw)
        servisler.kalemleri_kaydet(s, [(None, Decimal(en), Decimal(boy), n) for en, boy, n in (olculer or [(160, 230, 1)])])
        s.refresh_from_db()
        return s

    def yurut(self, lot):
        """İşi sonuna kadar yürütür."""
        while True:
            lot.refresh_from_db()
            sonra = lot.siradaki_asamalar
            if lot.durum == "tamamlandi" or not sonra:
                return lot
            islem = servisler.islem_baslat(lot=lot, asama=sonra[0], personel=self.ahmet)
            servisler.islem_bitir(islem=islem, personel=self.ahmet)

    def stok(self, m2, adet=None, kg=0, tur="Dana / inek", **kw):
        return HamDeriGirisi.objects.create(tedarikci=Tedarikci.objects.first(), deri_turu=DeriTuru.objects.get(ad=tur),
                                            kg=Decimal(kg), m2=Decimal(str(m2)), adet=adet, **kw)

    def yazilar(self, yanit):
        return " | ".join(str(m) for m in get_messages(yanit.wsgi_request))


class BirinciPaketTesti(DenetimTemeli):
    def test_medya_adresi_denetimi_atlatilamaz(self):
        baska = self.siparis_ac(musteri=Musteri.objects.create(ad="Başka"))
        import io

        from PIL import Image

        from . import fotograf
        t = io.BytesIO()
        Image.new("RGB", (40, 40), "red").save(t, "JPEG")
        fotograf.kaydet(baska, t.getvalue())
        yol = baska.fotograflar.get().resim.name
        self.assertEqual(self.client.get(f"/medya/{yol}").status_code, 200)
        self.client.force_login(self.bayi_hesap)
        for adres in (f"/medya/{yol}", f"/medya//{yol}", f"/medya/./{yol}", f"/medya/x/../{yol}", "/medya/tamir/2026/12/a.jpg",
                      "/medya/../db.sqlite3"):
            self.assertEqual(self.client.get(adres).status_code, 404, adres)

    def test_onaydan_sonra_olcu_degisince_tutar_da_degisir(self):
        s = self.siparis_ac((160, 230, 2), musteri=Musteri.objects.create(ad="Tutarcı"), tutar=Decimal("368"), para_birimi="USD")
        k = s.kalemler.get()
        k.birim_fiyat = Decimal("50")
        k.save()
        SiparisOdemesi.objects.create(siparis=s, tutar=Decimal("100"), yontem="nakit", giren=self.yonetici)
        veri = {"musteri": s.musteri_id, "urun": s.urun, "teslim_tarihi": ILERI, "hali_turu": self.suni.pk, "olcu-TOTAL_FORMS": "2",
                "olcu-INITIAL_FORMS": "0", "olcu-0-kalem": k.pk, "olcu-0-en_cm": "200", "olcu-0-boy_cm": "300", "olcu-0-adet": "3",
                "olcu-1-en_cm": "80", "olcu-1-boy_cm": "150", "olcu-1-adet": "1"}
        yanit = self.client.post(reverse("siparis_duzenle", args=[s.pk]), veri)
        s.refresh_from_db()
        self.assertEqual((s.tutar, s.kalan), (Decimal("960.00"), Decimal("860.00")))  # yeni satır da 50 $/m²
        self.assertIn("$368 → $960", self.yazilar(yanit))

    def test_noktali_para_her_kutuda_ayni_okunur(self):
        for yazi, deger in (("1.000", "1000"), ("1.250,50", "1250.50"), ("45", "45"), ("45,5", "45.50"), ("1250.5", "1250.50"),
                            ("$1.500", "1500")):
            self.assertEqual(para_oku(yazi), Decimal(deger), yazi)
        for yazi in ("", "nan", "Infinity", "-5", "abc", "1.2.3"):
            self.assertIsNone(para_oku(yazi), yazi)
        urun = UrunFiyati.objects.get(ad="Deniz aslanı")
        self.client.post(reverse("fiyat_listesi"), {f"fiyat_{u.pk}": "1.000" if u == urun else str(u.fiyat) for u in UrunFiyati.objects.all()}
                         | {f"aktif_{u.pk}": "on" for u in UrunFiyati.objects.all()})
        urun.refresh_from_db()
        self.assertEqual(urun.fiyat, Decimal("1000"))
        self.client.post(reverse("toplu_yeni"), {"musteri": self.bayi.pk, "teslim_tarihi": ILERI, "islem": "onaysiz", "s-0-urun": urun.pk,
                                                 "s-0-en": "160", "s-0-boy": "230", "s-0-adet": "1", "s-0-fiyat": "2.500"})
        toplu = TopluSiparis.objects.get()
        self.assertEqual(toplu.tutar, Decimal("9200.00"))
        satir = toplu.satirlar.get()
        veri = {"islem": "odeme", "teslim_tarihi": ILERI, "indirim": "0", f"fiyat_{satir.pk}": "2.500",
                f"tur_{satir.pk}": satir.siparis.hali_turu_id}
        for bozuk in ("99.999", "bin"):  # tutardan büyük / okunmayan ön ödeme sessizce silinmez
            yanit = self.client.post(reverse("toplu_onay", args=[toplu.pk]), {**veri, "on_odeme": bozuk})
            self.assertIn("ön ödeme", self.yazilar(yanit))
            toplu.refresh_from_db()
            self.assertEqual(toplu.durum, "onay")
        self.client.post(reverse("toplu_onay", args=[toplu.pk]), {**veri, "on_odeme": "1.000"})
        toplu.refresh_from_db()
        self.assertEqual((toplu.durum, toplu.on_odeme), ("odeme", Decimal("1000")))

    def test_uygulama_hesabi_olmayana_gonderildi_denmez(self):
        for musteri, gitti in ((self.bayi, True), (Musteri.objects.create(ad="Hesapsız"), False)):
            s = self.siparis_ac(musteri=musteri, durum="onay", ofis_girdi=True)
            k = s.kalemler.get()
            sayfa = self.client.get(reverse("siparis_detay", args=[s.pk]))
            self.assertEqual("Sipariş formunu gönder, ödeme bekle" in sayfa.content.decode(), gitti)
            yanit = self.client.post(reverse("siparis_onay", args=[s.pk]), {
                "islem": "odeme", "onay-teslim_tarihi": ILERI, "onay-para_birimi": "USD", "onay-hali_turu": self.suni.pk,
                f"onay-fiyat_{k.pk}": "50"})
            yazi = self.yazilar(yanit)
            self.assertEqual(("bayiye gönderildi" in yazi, "uygulama hesabı yok" in yazi), (gitti, not gitti))
            self.assertEqual(SiparisMesaji.objects.filter(siparis=s).exists(), gitti)
            sayfa = self.client.get(reverse("siparis_detay", args=[s.pk]))
            self.assertContains(sayfa, "https://wa.me/")
            self.assertEqual("haber gitmedi" in sayfa.content.decode(), not gitti)

    def test_odeme_beklerken_tutar_bosaltilamaz(self):
        s = self.siparis_ac(durum="odeme", tutar=Decimal("184"), para_birimi="USD")
        self.client.post(reverse("tutar_kaydet", args=[s.pk]), {"tutar-tutar": "", "tutar-para_birimi": "USD"})
        s.refresh_from_db()
        self.assertEqual(s.tutar, Decimal("184"))
        Siparis.objects.filter(pk=s.pk).update(tutar=None)  # eskiden boşaltılmış kayıt: ödeme sayfası çökmesin
        yanit = self.client.post(reverse("odeme_ekle", args=[s.pk]), {"odeme-tutar": "10", "odeme-yontem": "nakit",
                                                                      "odeme-tarih": timezone.localdate().isoformat()})
        self.assertEqual((yanit.status_code, s.odemeler.count()), (302, 1))

    def test_siparis_formu_dugmesi_ustte_fiyat_yoksa_fiyata_goturur(self):
        s = self.siparis_ac()
        sayfa = self.client.get(reverse("siparis_detay", args=[s.pk])).content.decode()
        self.assertIn("data-fiyat-yaz>📄 Sipariş formu", sayfa)
        self.assertIn('id="fiyat-yaz"', sayfa)
        Siparis.objects.filter(pk=s.pk).update(tutar=Decimal("100"))
        sayfa = self.client.get(reverse("siparis_detay", args=[s.pk])).content.decode()
        self.assertEqual(sayfa.count("📄 Sipariş formu</a>"), 1)
        self.assertLess(sayfa.index(reverse("siparis_formu", args=[s.pk])), sayfa.index('id="odeme"'))

    def test_adetli_stokta_adet_kaymaz(self):
        for m2, adet in ((40, 15), (120, 44), ("12.5", 7)):
            stok = self.stok(m2, adet, kg=10)
            for kalan in range(adet - 1, -1, -1):
                servisler.deri_sat(musteri=self.bayi, satirlar=[(stok, 1, None)])
                self.assertEqual(stok.kalan_adet, kalan)
            self.assertEqual((stok.kalan_m2, stok.kalan_kg), (0, 0))  # son deride artık kalmaz
        stok = self.stok(27, 10)  # üretime m² ile verilen kısım deriye çevrilir, başlanmış deri sayılmaz
        lot = UretimLotu.objects.create(baslangic_kg=0, baslangic_m2=4)
        LotKaynagi.objects.create(uretim_lotu=lot, ham_deri=stok, kg=0, m2=4)
        self.assertEqual(stok.kalan_adet, 8)
        self.assertContains(self.client.get(reverse("stok_listesi") + "?gorunum=tek"), "<b>8 adet</b>")

    def test_sayimda_bos_kutu_degismez(self):
        stok = self.stok(50, kg=80, tur="Kuzu")
        servisler.deri_duzelt(ham_deri=stok, neden="sayim", kg=None, m2=Decimal("45"))
        self.assertEqual((stok.kalan_kg, stok.kalan_m2), (80, 45))
        with self.assertRaises(ValidationError):
            servisler.deri_duzelt(ham_deri=stok, neden="sayim", kg=None, m2=None)
        self.client.post(reverse("deri_duzelt", args=[stok.pk]), {"neden": "sayim", "kg": "", "m2": "", "aciklama": ""})
        self.assertEqual(stok.kalan_m2, 45)
        servisler.deri_duzelt(ham_deri=stok, neden="sayim", kg=Decimal(0), m2=Decimal(0))
        self.assertEqual((stok.kalan_kg, stok.kalan_m2), (0, 0))

    def test_iptal_geri_acilirken_malzeme_yoksa_acilmaz(self):
        s = self.siparis_ac()
        lot, stok = s.lotlar.get(), self.stok(5, tur="Kuzu")
        LotKaynagi.objects.create(uretim_lotu=lot, ham_deri=stok, kg=0, m2=4)
        kayit = servisler.is_iptal(lot=lot, kullanici=self.yonetici, neden="deneme")
        servisler.deri_sat(musteri=self.bayi, satirlar=[(stok, None, Decimal(3))])
        with self.assertRaises(ValidationError):
            servisler.iptali_geri_ac(kayit=kayit, kullanici=self.yonetici)
        lot.refresh_from_db()
        self.assertEqual((lot.durum, stok.kalan_m2), ("iptal", 2))

    def test_uretimdeyken_acilan_tamir_sonra_bitince_siparis_tamamlanir(self):
        s = self.siparis_ac()
        zig = Asama.objects.get(ad__iexact="zig-zag")
        tamir = servisler.tamir_ac(siparis=s, istasyonlar=[zig], neden="uretim", kullanici=self.yonetici)
        self.yurut(s.lotlar.get(tur="uretim"))
        s.refresh_from_db()
        self.assertEqual(s.durum, "uretimde")
        self.yurut(tamir.lot)
        s.refresh_from_db()
        self.assertEqual(s.durum, "tamamlandi")

    def test_tamir_isi_iptal_edilince_siparis_tamirde_kalmaz(self):
        s = self.siparis_ac()
        self.yurut(s.lotlar.get())
        Siparis.objects.filter(pk=s.pk).update(durum="sevk")
        s.refresh_from_db()
        tamir = servisler.tamir_ac(siparis=s, istasyonlar=[Asama.objects.get(ad__iexact="zig-zag")], neden="iade", kullanici=self.yonetici)
        kayit = servisler.is_iptal(lot=tamir.lot, kullanici=self.yonetici, neden="yanlış")
        s.refresh_from_db()
        tamir.refresh_from_db()
        self.assertEqual((s.durum, tamir.bitis is not None), ("sevk", True))
        servisler.iptali_geri_ac(kayit=kayit, kullanici=self.yonetici)
        s.refresh_from_db()
        self.assertEqual((s.durum, TamirKaydi.objects.get(pk=tamir.pk).bitis), ("tamirde", None))

    def test_is_iptal_edilince_hali_kaybolmaz(self):
        s = self.siparis_ac((160, 230, 2))
        lot = s.lotlar.get()
        yanit = self.client.post(reverse("is_iptal", args=[lot.pk]), {"neden": "kesim bozuldu"})
        self.assertIn("2 halının artık işi yok", self.yazilar(yanit))
        self.assertContains(self.client.get(reverse("siparis_detay", args=[s.pk])), "İşi baştan aç")
        self.client.post(reverse("is_yeniden_ac", args=[s.pk]))
        yeni = s.lotlar.exclude(pk=lot.pk).get()
        self.assertEqual((yeni.durum, yeni.adet, yeni.net_m2), ("bekliyor", 2, Decimal("7.36")))
        self.assertEqual(Siparis.objects.get(pk=s.pk).issiz_isler, [])
        self.assertEqual(DuzeltmeKaydi.objects.get(tur="is_iptal").veri, {})  # aynı halının iki işi olmasın
        # biri bitmiş, öteki iptal: sipariş 'Üretimde' hayalet kalmaz
        islem = servisler.islem_baslat(lot=yeni, asama=yeni.siradaki_asamalar[0], personel=self.ahmet)
        servisler.islem_bitir(islem=islem, personel=self.ahmet, biten_adet=1)
        biten = s.lotlar.get(ana_lot=yeni)
        self.yurut(biten)
        servisler.is_iptal(lot=yeni, kullanici=self.yonetici, neden="vazgeçildi")
        s.refresh_from_db()
        self.assertEqual((s.durum, s.issiz_hali), ("tamamlandi", 1))

    def test_bolunen_iste_fire_paylasilir(self):
        from .models import IslemKaydi

        s = self.siparis_ac((160, 230, 3))
        lot, stok = s.lotlar.get(), self.stok(50, tur="Rono", renk="Beyaz")
        lazer = Asama.objects.get(ad__iexact="lazer kesim 1")
        islem = servisler.islem_baslat(lot=lot, asama=lazer, personel=self.ahmet)
        ilk = servisler.islem_bitir(islem=islem, personel=self.ahmet, biten_adet=1, kesim=[{"m2": Decimal("12.60"), "rulo": stok}])
        self.assertEqual((ilk.giris_m2, ilk.cikis_m2), (Decimal("4.20"), Decimal("3.68")))
        servisler.islem_geri_al(islem=ilk, kullanici=self.yonetici)  # geri alınca hem stok hem m² eski hâline döner
        ilk.refresh_from_db()
        islem.refresh_from_db()
        self.assertEqual((ilk.giris_m2, islem.giris_m2, stok.kalan_m2), (Decimal("3.68"), Decimal("7.36"), 50))
        servisler.islem_bitir(islem=ilk, personel=self.ahmet, kesim=[{"m2": Decimal("12.60"), "rulo": stok}])
        servisler.islem_bitir(islem=islem, personel=self.ahmet)
        islemler = IslemKaydi.objects.filter(lot__siparis=s)
        self.assertEqual(sum(i.giris_m2 for i in islemler), Decimal("12.60"))
        self.assertEqual(sum(i.giris_m2 - i.cikis_m2 for i in islemler), Decimal("1.56"))
        # çıkan en × boy bir halının ölçüsü: halı sayısıyla çarpılır
        s = self.siparis_ac((160, 230, 2))
        islem = servisler.islem_baslat(lot=s.lotlar.get(), asama=lazer, personel=self.ahmet)
        islem = servisler.islem_bitir(islem=islem, personel=self.ahmet, biten_adet=2, kesim=[{"m2": Decimal("8.40"), "rulo": stok}],
                                      cikis_olcu=(Decimal(160), Decimal(230)))
        self.assertEqual(islem.giris_m2 - islem.cikis_m2, Decimal("1.04"))

    def test_baslatta_basilan_ekranin_istasyonu_secili(self):
        s = self.siparis_ac()
        lot = s.lotlar.get()
        iki = Asama.objects.get(ad__iexact="lazer kesim 2")
        ekran = self.client.get(reverse("istasyon_ekrani", args=[iki.pk])).content.decode()
        self.assertIn(f"lot={lot.pk}&amp;asama={iki.pk}", ekran)
        form = self.client.get(reverse("islem_baslat"), {"lot": lot.pk, "asama": iki.pk}).context["form"]
        self.assertEqual(form.initial["asama"], iki)

    def test_kesim_listesi_siparisin_butun_olculerini_yazar(self):
        from . import parcali
        from .tasarim_views import tasarim_gonder, tasarim_temizle

        veri = tasarim_temizle({**parcali.hazir_degerler("BNA-018"), "tip": "parcali", "en": 160, "boy": 230})
        t = tasarim_gonder(bayi=self.bayi, kullanici=self.bayi_hesap, veri=veri, adet=2, ek=[(Decimal(200), Decimal(300), 1)])
        sayfa = self.client.get(reverse("parcali_kesim", args=[t.pk]))
        olculer = sayfa.context["olculer"]
        self.assertEqual([(o["veri"]["en"], o["veri"]["boy"], o["adet"], o["uymadi"]) for o in olculer],
                         [(160, 230, 2, False), (200, 300, 1, False)])
        dxf = [self.client.get(reverse("tasarim_lazer", args=[t.pk, "dxf"]), {"olcu": o["kalem"]}) for o in olculer]
        self.assertNotEqual(dxf[0].content, dxf[1].content)
        self.assertIn("200x300", dxf[1]["Content-Disposition"])
        # sipariş düzenlenip ölçü değişince kesim listesi ve ürün adı da yeni ölçüyü yazar
        t2 = tasarim_gonder(bayi=self.bayi, kullanici=self.bayi_hesap, veri=veri, adet=1)
        s = t2.siparis
        self.client.get(reverse("siparis_detay", args=[s.pk]))  # ölçü satırı açılır
        k = s.kalemler.get()
        self.client.post(reverse("siparis_duzenle", args=[s.pk]), {
            "musteri": s.musteri_id, "urun": s.urun, "teslim_tarihi": ILERI, "hali_turu": self.suni.pk, "olcu-TOTAL_FORMS": "1",
            "olcu-INITIAL_FORMS": "0", "olcu-0-kalem": k.pk, "olcu-0-en_cm": "170", "olcu-0-boy_cm": "240", "olcu-0-adet": "1"})
        s.refresh_from_db()
        self.assertIn("170 × 240 cm", s.urun)
        self.assertEqual(self.client.get(reverse("parcali_kesim", args=[t2.pk])).context["olculer"][0]["veri"]["boy"], 240)

    def test_tasarlada_bozuk_olcu_baska_olcuye_cevrilmez(self):
        self.client.force_login(self.bayi_hesap)
        adres = reverse("parcali_studyo")
        sayfa = self.client.get(adres + "?hazir=BNA-018").content.decode()
        self.assertIn('name="en" type="number" min="60" max="400" step="any" required', sayfa)
        temel = {"katalog": "BNA-018", "adet": "1", "sekil": "dikdortgen", "aynen": "1"}
        for en, boy in (("", "230"), ("1600", "2300"), ("-160", "230"), ("nan", "230")):
            yanit = self.client.post(adres, {**temel, "en": en, "boy": boy})
            self.assertEqual((yanit.status_code, Tasarim.objects.count()), (200, 0), (en, boy))
        self.assertEqual(self.client.post(adres, {**temel, "en": "163", "boy": "231"}).status_code, 302)
        self.assertEqual(SiparisKalemi.objects.count() + Tasarim.objects.count(), 1)

    def test_bayi_bildirim_aboneligi_kaydolur(self):
        from .models import BildirimAboneligi

        self.client.force_login(self.bayi_hesap)
        self.client.post(reverse("bildirim_abone"), data={"endpoint": "https://fcm.googleapis.com/x", "keys": {"p256dh": "a", "auth": "b"}},
                         content_type="application/json")
        self.assertTrue(BildirimAboneligi.objects.filter(kullanici=self.bayi_hesap).exists())


class IkinciPaketTesti(DenetimTemeli):
    def duzenle_verisi(self, s, *olculer):
        veri = {"musteri": s.musteri_id, "urun": s.urun, "teslim_tarihi": ILERI, "hali_turu": self.suni.pk,
                "olcu-TOTAL_FORMS": str(len(olculer)), "olcu-INITIAL_FORMS": "0"}
        for i, (en, boy, adet) in enumerate(olculer):
            veri |= {f"olcu-{i}-en_cm": en, f"olcu-{i}-boy_cm": boy, f"olcu-{i}-adet": adet}
        return veri

    def test_turkce_harfli_arama_ve_ayni_musteri(self):
        from .arama import ayni_ad

        cinar = Musteri.objects.create(ad="Çınar Mobilya")
        s = self.siparis_ac(musteri=cinar)
        for ara in ("çınar", "ÇINAR", "cinar", "mobilya"):
            self.assertContains(self.client.get(reverse("siparis_listesi"), {"durum": "hepsi", "ara": ara}), s.siparis_no)
        self.assertNotContains(self.client.get(reverse("siparis_listesi"), {"durum": "hepsi", "ara": "deniz"}), s.siparis_no)
        self.assertEqual(ayni_ad(Musteri.objects.all(), "ÇINAR  mobilya"), cinar)
        self.client.post(reverse("siparis_yeni"), {**self.duzenle_verisi(s, ("160", "230", "1")), "musteri": "",
                                                   "yeni_musteri": "ÇINAR  MOBİLYA", "urun": "Başka halı"})
        self.assertEqual((Musteri.objects.filter(ad__icontains="mob").count(), cinar.siparis_set.count()), (1, 2))
        yanit = self.client.post(reverse("bayi_listesi"), {"ad": "ANKARA BAYİ"})
        self.assertContains(yanit, "zaten bayi hesabı var")

    def test_yuvarlak_ve_oval_yaziyla_gecer(self):
        from . import parcali, siparis_formu_cizim
        from .tasarim_views import tasarim_gonder, tasarim_temizle

        for sekil, en, boy, beklenen in (("oval", 185, 185, "yuvarlak Ø185 cm"), ("oval", 160, 230, "oval 160 × 230 cm"),
                                         ("dikdortgen", 160, 230, "160 × 230 cm")):
            veri = tasarim_temizle({**parcali.hazir_degerler("BNA-019"), "tip": "parcali", "sekil": sekil, "en": en, "boy": boy})
            s = tasarim_gonder(bayi=self.bayi, kullanici=self.bayi_hesap, veri=veri, adet=1).siparis
            self.client.get(reverse("siparis_detay", args=[s.pk]))  # ölçü satırı açılır
            servisler.kalemleri_kaydet(s, [(s.kalemler.get(), Decimal(en), Decimal(boy), 1)])
            s.hali_turu, s.durum = self.suni, "acik"
            s.save()
            servisler.siparis_islerini_ac(s)
            s = Siparis.objects.get(pk=s.pk)
            self.assertEqual((s.olcu_metni, s.lotlar.get().olcu_metni), (beklenen, beklenen))
            self.assertEqual(siparis_formu_cizim.tablo_satirlari(s)[0][2] + " cm", beklenen)
            self.assertIn(beklenen.replace(" × ", "×"), s.urun)
        kolay = Siparis(urun="Kolay sipariş · yuvarlak · suni deri", en_cm=Decimal(200), boy_cm=Decimal(200))
        self.assertEqual(kolay.olcu_metni, "yuvarlak Ø200 cm")

    def test_olcu_sinirlari(self):
        s = self.siparis_ac()
        for en, boy, adet, yazi in (("1.60", "2.30", "1", "santimetre"), ("99999", "230", "1", "1500 cm"), ("160", "230", "100000", "999")):
            yanit = self.client.post(reverse("siparis_duzenle", args=[s.pk]), self.duzenle_verisi(s, (en, boy, adet)))
            self.assertContains(yanit, yazi)
        self.client.force_login(self.bayi_hesap)
        yanit = self.client.post(reverse("bayi_foto_siparis"), {"hali": "suni", "sekil": "dikdortgen", "aciklama": "krem",
                                                                "olcu-TOTAL_FORMS": "1", "olcu-INITIAL_FORMS": "0",
                                                                "olcu-0-en_cm": "1,6", "olcu-0-boy_cm": "2,3", "olcu-0-adet": "0"})
        self.assertContains(yanit, "santimetre")
        self.assertContains(yanit, "Adet en az 1")

    def test_lazerde_metre_yazilinca_sorulur(self):
        self.stok(50, tur="Suni deri")
        islem = servisler.islem_baslat(lot=self.siparis_ac().lotlar.get(), asama=Asama.objects.get(ad__iexact="lazer kesim 1"),
                                       personel=self.ahmet)
        cesit = servisler.stoktaki_cesitler()[0][0]
        for c, ad in servisler.stoktaki_cesitler():
            if ad.startswith("Suni deri"):
                cesit = c
        veri = {"personel": self.ahmet.pk, "pin": "1234", "cesit": cesit, "kesim_en": "160", "kesim_boy": "2,6"}
        adres = reverse("islem_bitir", args=[islem.pk])
        yanit = self.client.post(adres, veri)
        self.assertContains(yanit, "santimetre")
        self.assertContains(yanit, "az_tamam")
        self.client.post(adres, {**veri, "kesim_boy": "260"})
        islem.refresh_from_db()
        self.assertEqual((islem.giris_m2, islem.cikis_m2), (Decimal("4.16"), Decimal("3.68")))
        islem2 = servisler.islem_baslat(lot=self.siparis_ac().lotlar.get(), asama=islem.asama, personel=self.ahmet)
        self.client.post(reverse("islem_bitir", args=[islem2.pk]), {**veri, "kesim_boy": "100", "az_tamam": "1"})
        islem2.refresh_from_db()
        self.assertIsNotNone(islem2.bitis)

    def test_sevk_geri_alininca_dogru_duruma_doner(self):
        s = self.siparis_ac()
        self.yurut(s.lotlar.get())
        self.client.post(reverse("siparis_durum", args=[s.pk]), {"durum": "sevk"})
        self.client.post(reverse("siparis_durum", args=[s.pk]), {"durum": "uretimde"})
        s.refresh_from_db()
        self.assertEqual(s.durum, "tamamlandi")
        urun = UrunFiyati.objects.get(ad="Rono")
        self.client.post(reverse("toplu_yeni"), {
            "musteri": self.bayi.pk, "teslim_tarihi": ILERI, "islem": "odemesiz", "s-0-urun": urun.pk, "s-0-en": "160", "s-0-boy": "230",
            "s-0-adet": "1", "s-1-urun": urun.pk, "s-1-en": "80", "s-1-boy": "150", "s-1-adet": "1"})
        toplu = TopluSiparis.objects.get()
        halilar = list(toplu.siparisler.all())
        for h in halilar:
            for lot in h.lotlar.all():
                self.yurut(lot)
        self.client.post(reverse("toplu_sevk", args=[toplu.pk]), {"eksik_tamam": "1"})
        toplu.refresh_from_db()
        self.assertEqual(toplu.durum, "sevk")
        self.client.post(reverse("siparis_durum", args=[halilar[0].pk]), {"durum": "uretimde"})
        toplu.refresh_from_db()
        self.assertEqual((toplu.durum, Siparis.objects.get(pk=halilar[0].pk).durum), ("acik", "tamamlandi"))

    def test_odeme_varken_para_birimi_degismez_fazla_odeme_soylenir(self):
        s = self.siparis_ac(tutar=Decimal("184"), para_birimi="USD")
        SiparisOdemesi.objects.create(siparis=s, tutar=Decimal("100"), yontem="nakit", giren=self.yonetici)
        yanit = self.client.post(reverse("tutar_kaydet", args=[s.pk]), {"tutar-tutar": "9000", "tutar-para_birimi": "TL"})
        s.refresh_from_db()
        self.assertEqual((s.tutar, s.para_birimi), (Decimal("184"), "USD"))
        self.assertIn("Para birimi değiştirilmedi", self.yazilar(yanit))
        yanit = self.client.post(reverse("tutar_kaydet", args=[s.pk]), {"tutar-tutar": "60", "tutar-para_birimi": "USD"})
        self.assertIn("$40 fazla ödeme", self.yazilar(yanit))

    def test_uzun_duyuruda_baglantilar_kalir_gecmis_gun_olmaz(self):
        yanit = self.client.post(reverse("duyurular"), {"baslik": "Uzun", "metin": "a" * 1400, "baglanti": "paketler", "bitis": "2020-01-01"})
        self.assertContains(yanit, "geçmiş bir tarih")
        self.client.post(reverse("duyurular"), {"baslik": "Uzun", "metin": "a" * 1400, "baglanti": "paketler", "bitis": "2099-01-01"})
        metin = SiparisMesaji.objects.get(musteri=self.bayi).metin
        self.assertLessEqual(len(metin), 1000)
        self.assertTrue(metin.endswith(reverse("bayi_paketler")))

    def test_onaylanmayan_siparis_bayide_gorunur_ve_geri_acilir(self):
        s = self.siparis_ac(durum="onay")
        self.client.post(reverse("siparis_onay", args=[s.pk]), {"islem": "reddet", "onay-ofis_notu": "Bu ölçüyü kesemiyoruz"})
        urun = UrunFiyati.objects.get(ad="Rono")
        self.client.post(reverse("toplu_yeni"), {"musteri": self.bayi.pk, "teslim_tarihi": ILERI, "islem": "onaysiz", "s-0-urun": urun.pk,
                                                 "s-0-en": "160", "s-0-boy": "230", "s-0-adet": "1"})
        toplu = TopluSiparis.objects.get()
        self.client.post(reverse("toplu_onay", args=[toplu.pk]), {"islem": "reddet", "ofis_notu": "Renk kalmadı"})
        self.assertIn(toplu.no, SiparisMesaji.objects.order_by("-pk").first().metin)
        self.client.force_login(self.bayi_hesap)
        sayfa = self.client.get(reverse("bayi_ana"))
        for yazi in (s.siparis_no, "Bu ölçüyü kesemiyoruz", toplu.no, "Renk kalmadı", "Onaylanmadı"):
            self.assertContains(sayfa, yazi)
        self.client.force_login(self.yonetici)
        for kayit in DuzeltmeKaydi.objects.filter(tur__in=["siparis_iptal", "toplu_iptal"]):
            servisler.iptali_geri_ac(kayit=kayit, kullanici=self.yonetici)
        s.refresh_from_db()
        toplu.refresh_from_db()
        self.assertEqual((s.durum, toplu.durum, toplu.siparisler.get().durum), ("onay", "onay", "onay"))
        self.client.force_login(self.bayi_hesap)
        self.assertNotContains(self.client.get(reverse("bayi_ana")), "Onaylanmadı</span>")

    def test_onaylanmayan_tasarim_geri_acilinca_onay_bekler(self):
        from . import parcali
        from .tasarim_views import tasarim_gonder, tasarim_temizle

        t = tasarim_gonder(bayi=self.bayi, kullanici=self.bayi_hesap, adet=1,
                           veri=tasarim_temizle({**parcali.hazir_degerler("BNA-018"), "tip": "parcali"}))
        self.client.post(reverse("siparis_onay", args=[t.siparis_id]), {"islem": "reddet"})
        servisler.iptali_geri_ac(kayit=DuzeltmeKaydi.objects.get(tur="siparis_iptal"), kullanici=self.yonetici)
        t.refresh_from_db()
        self.assertEqual((t.durum, t.siparis.durum), ("gonderildi", "onay"))

    def test_silinen_bayinin_vitrini_kapanir_yeniden_acilinca_adi_duzelir(self):
        from .kvkk import hesap_sil

        self.bayi.vitrin_anahtari = "anahtar123"
        self.bayi.save()
        self.assertEqual(self.client.get(reverse("acik_vitrin", args=["anahtar123"])).status_code, 200)
        hesap_sil(self.bayi_hesap)
        self.assertEqual(self.client.get(reverse("acik_vitrin", args=["anahtar123"])).status_code, 404)
        self.client.post(reverse("bayi_hesap", args=[self.bayi.pk]))
        self.client.post(reverse("bayi_davet", args=[self.bayi.pk]))
        self.bayi_hesap.refresh_from_db()
        self.assertEqual(self.bayi_hesap.username, "ankara-bayi")

    def test_kenar_geri_alinca_bosalir_tamir_kenari_degistirmez(self):
        s = self.siparis_ac()
        lot = s.lotlar.get()
        lazer = lot.siradaki_asamalar[0]
        servisler.islem_bitir(islem=servisler.islem_baslat(lot=lot, asama=lazer, personel=self.ahmet), personel=self.ahmet)
        while True:
            lot.refresh_from_db()
            sonra = lot.siradaki_asamalar
            if len(sonra) > 1:
                break
            servisler.islem_bitir(islem=servisler.islem_baslat(lot=lot, asama=sonra[0], personel=self.ahmet), personel=self.ahmet)
        islem = servisler.islem_baslat(lot=lot, asama=sonra[0], personel=self.ahmet)
        s.refresh_from_db()
        self.assertTrue(s.kenar)
        servisler.islem_geri_al(islem=islem, kullanici=self.yonetici)
        s.refresh_from_db()
        lot = UretimLotu.objects.get(pk=lot.pk)
        self.assertEqual((s.kenar, len(lot.siradaki_asamalar)), ("", len(sonra)))
        tamir = servisler.tamir_ac(siparis=s, istasyonlar=[sonra[0]], neden="uretim")
        servisler.islem_baslat(lot=tamir.lot, asama=sonra[0], personel=self.ahmet)
        s.refresh_from_db()
        self.assertEqual(s.kenar, "")

    def test_ikinci_tamir_eski_bitmis_tamirin_durumunu_almaz(self):
        s = self.siparis_ac()
        kenar = Asama.objects.get(ad__iexact="zig-zag")
        ilk = servisler.tamir_ac(siparis=s, istasyonlar=[kenar], neden="uretim")
        self.yurut(ilk.lot)
        self.yurut(s.lotlar.get(tur="uretim"))
        s.refresh_from_db()
        self.assertEqual(s.durum, "tamamlandi")
        iki = []
        for _ in range(2):
            iki.append(servisler.tamir_ac(siparis=s, istasyonlar=[kenar], neden="iade"))
            s.refresh_from_db()
        for t in iki:
            self.yurut(t.lot)
        s.refresh_from_db()
        self.assertEqual(s.durum, "tamamlandi")

    def test_etiketle_baslatma_geri_alinca_malzeme_doner(self):
        stok = self.stok(20, tur="Suni deri")
        s = self.siparis_ac()
        lazer = s.lotlar.get().siradaki_asamalar[0]
        for _ in range(2):  # ikinci başlatma eskiden hata sayfası veriyordu
            islem = servisler.yeni_is_baslat(personel=self.ahmet, siparis=s, kaynaklar=[(stok, 0, Decimal(5))], asama=lazer)
            self.assertEqual(stok.kalan_m2, Decimal("15"))
            servisler.islem_geri_al(islem=islem, kullanici=self.yonetici)
            self.assertEqual(stok.kalan_m2, Decimal("20"))
        lot = s.lotlar.get()
        self.assertEqual((lot.durum, lot.baslangic_m2), ("bekliyor", Decimal("3.68")))

    def test_toplu_malda_adet_yazilsa_da_satis_m2_ile(self):
        rono = self.stok("45.68", adet=2, tur="Rono")
        self.assertIsNone(rono.kalan_adet)
        servisler.deri_sat(musteri=self.bayi, satirlar=[(rono, 0, Decimal("3"))])
        self.assertEqual(rono.kalan_m2, Decimal("42.68"))
        self.client.post(reverse("satis_yeni"), {"yeni_musteri": "Kalmayacak", "stok_no": rono.lot_no, "adet": "", "m2": "1.250"})
        self.assertFalse(Musteri.objects.filter(ad="Kalmayacak").exists())

    def test_asiri_buyuk_ve_sifir_girisler_reddedilir(self):
        temel = {"tedarikci": Tedarikci.objects.first().pk, "tarih": timezone.localdate().isoformat(), "kalite": "K",
                 "deri_turu": DeriTuru.objects.get(ad="Suni deri").pk, "giris_birimi": "mtul"}
        sayi = HamDeriGirisi.objects.count()
        for en, boy, yazi in (("99999", "999999", "kontrol edin"), ("140", "0", "0 m²"), ("nan", "30", "")):
            yanit = self.client.post(reverse("stok_yeni"), {**temel, "en_cm": en, "giris_miktari": boy})
            self.assertEqual((yanit.status_code, HamDeriGirisi.objects.count()), (200, sayi))
            self.assertContains(yanit, yazi)
        from .models import Malzeme

        m = Malzeme.objects.create(ad="İplik", kategori="iplik", birim="adet")
        self.assertEqual(self.client.post(reverse("malzeme_giris"), {"malzeme": m.pk, "miktar": "0"}).status_code, 200)

    def test_exceldan_stok_olculeri_cevrilir_ve_cogalmaz(self):
        import io

        from openpyxl import Workbook

        from .excel_aktar import ice_aktar

        def dosya(*satirlar):
            kitap = Workbook()
            sayfa = kitap.active
            sayfa.title = "Stok Lotları"
            sayfa.append(["Lot No", "Tedarikçi", "Deri Türü", "Renk", "Tarih", "Giriş Birimi", "Giriş Miktarı", "En (cm)", "Adet", "m²", "Kg"])
            for s in satirlar:
                sayfa.append(s)
            t = io.BytesIO()
            kitap.save(t)
            t.seek(0)
            return t
        satirlar = [[None, "Yeni Firma", "Rono", "Krem", "01.12.2026", "Rulo", 30, 140, None, None, None],
                    [None, "Yeni Firma", "Rono", "krem", "02.12.2026", "Rulo", 10, 140, None, None, None],
                    [None, "Yeni Firma", "Suni deri", "Gri", "01.12.2026", "Plaka", 120, 60, 5, None, None],
                    [None, "Yeni Firma", "Dana / inek", "Siyah", "01.12.2026", "Adet", 15, None, None, None, None]]
        rapor = ice_aktar(dosya(*satirlar), kaydet=True)
        self.assertEqual(rapor.hatalar, [])
        stoklar = HamDeriGirisi.objects.filter(tedarikci__ad="Yeni Firma")
        beklenen = {("Rono", Decimal("56.00"), None), ("Suni deri", Decimal("3.60"), 5), ("Dana / inek", Decimal("15.00"), 15)}
        self.assertEqual({(s.deri_turu.ad, s.m2, s.adet) for s in stoklar}, beklenen)
        ice_aktar(dosya(*satirlar), kaydet=True)  # aynı dosya ikinci kez: çoğalmaz
        self.assertEqual({(s.deri_turu.ad, s.m2, s.adet) for s in stoklar.all()}, beklenen)
        post = stoklar.get(deri_turu__ad="Dana / inek")
        ice_aktar(dosya([post.lot_no, "Yeni Firma", "Dana / inek", "Kahve", None, None, None, None, None, None, None]), kaydet=True)
        post.refresh_from_db()
        self.assertEqual((post.renk, post.adet, post.m2), ("Kahve", 15, Decimal("15.00")))  # boş hücre silmez

    def test_kolay_sipariste_olcu_unutulunca_fotograf_kaybolmaz(self):
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        t = io.BytesIO()
        Image.new("RGB", (60, 40), "red").save(t, "JPEG")
        self.client.force_login(self.bayi_hesap)
        veri = {"hali": "suni", "sekil": "dikdortgen", "aciklama": "", "olcu-TOTAL_FORMS": "1", "olcu-INITIAL_FORMS": "0"}
        yanit = self.client.post(reverse("bayi_foto_siparis"), {**veri, "fotograflar": SimpleUploadedFile("a.jpg", t.getvalue())})
        self.assertContains(yanit, "1 fotoğraf duruyor")
        anahtar = yanit.context["foto_taslak"]["anahtar"]
        self.assertEqual(self.client.get(f"/medya/foto_taslak/{anahtar}_1.jpg").status_code, 404)
        self.client.post(reverse("bayi_foto_siparis"), {**veri, "foto_taslak": anahtar, "olcu-0-en_cm": "160", "olcu-0-boy_cm": "230"})
        self.assertEqual(Siparis.objects.get(musteri=self.bayi).fotograflar.count(), 1)

    def test_eski_odamda_gor_baglantisi_sade_sayfa(self):
        yanit = self.client.get(reverse("gor_sayfa", args=["silinmis-anahtar"]))
        self.assertEqual(yanit.status_code, 410)
        self.assertContains(yanit, "süresi", status_code=410)


class OvalSekliTesti(TestCase):
    """Madde 18 (kullanıcı 2026-12-31): oval = yanları düz, uçları yarım daire; en = boy ise daire. Görüntü kesimle aynı."""

    def _alan(self, noktalar):
        return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(noktalar, noktalar[1:] + noktalar[:1]))) / 2

    def test_odamda_gor_cevresi_kesim_listesiyle_ayni(self):
        import math
        from . import ar, parcali
        for en, boy in ((160, 230), (80, 300), (300, 200), (150, 150)):
            kisa, uzun = min(en, boy), max(en, boy)
            beklenen = math.pi * (kisa / 2) ** 2 + kisa * (uzun - kisa)
            self.assertAlmostEqual(self._alan(ar.cevre(en, boy, "oval")) / beklenen, 1, delta=0.003)
            self.assertAlmostEqual(self._alan(parcali.stadyum(en, boy)) / beklenen, 1, delta=0.003)

    def test_fotografli_oval_ve_kart_maskesi(self):
        import io
        from PIL import Image
        from . import saydam, ucboyut
        kart = saydam.sekilli(Image.new("RGB", (160, 230)), "oval").getchannel("A")
        self.assertGreater(kart.getpixel((3, 80)), 200)   # düz yan kenar (yumurtada burası boştu)
        self.assertLess(kart.getpixel((3, 5)), 20)
        daire = saydam.sekilli(Image.new("RGB", (100, 100)), "yuvarlak").getchannel("A")
        self.assertLess(daire.getpixel((5, 20)), 20)
        for en, boy in ((80, 200), (230, 160)):
            y, _ = ucboyut.foto_dosyalari("PCH-010", en, boy, "oval", 400)   # koyu halı: içinde beyaz zemin kalmaz
            r = Image.open(io.BytesIO(y)).convert("L")
            self.assertEqual(r.size, (round(en * 400 / max(en, boy)), round(boy * 400 / max(en, boy))))
            m = saydam.oval_maske(*r.size)
            p = int(min(r.size) * 0.08)   # yalnız kenar şeridi: içteki gümüş bordür zaten beyaza yakın
            ic = Image.new("L", r.size, 0)
            ic.paste(saydam.oval_maske(r.width - 2 * p, r.height - 2 * p), (p, p))
            kenar = [a for a, q, i in zip(r.getdata(), m.getdata(), ic.getdata()) if q > 250 and i < 5]
            self.assertLess(sum(a > 235 for a in kenar) / len(kenar), 0.01)
        self.assertEqual(saydam.sekil_surumu("PCH-010"), "o2")
        self.assertEqual(saydam.sekil_surumu("TOS-035"), "")


class UcuncuPaketTesti(DenetimTemeli):
    def test_toplu_onayda_toplam_sevkte_borc_ve_acik_tamir(self):
        urun = UrunFiyati.objects.get(ad="Rono")
        self.client.post(reverse("toplu_yeni"), {"musteri": self.bayi.pk, "teslim_tarihi": ILERI, "islem": "onaysiz", "s-0-urun": urun.pk,
                                                 "s-0-en": "160", "s-0-boy": "230", "s-0-adet": "1", "s-0-fiyat": "50"})
        toplu = TopluSiparis.objects.get()
        self.assertContains(self.client.get(reverse("toplu_detay", args=[toplu.pk])), "<small>Toplam</small><b data-degisir>$184</b>", html=False)
        satir = toplu.satirlar.get()
        self.client.post(reverse("toplu_onay", args=[toplu.pk]), {"islem": "odemesiz", "teslim_tarihi": ILERI, "indirim": "0",
                                                                  f"fiyat_{satir.pk}": "50", f"tur_{satir.pk}": satir.siparis.hali_turu_id})
        s = toplu.siparisler.get()
        self.yurut(s.lotlar.get())
        yanit = self.client.post(reverse("siparis_durum", args=[s.pk]), {"durum": "sevk"})
        self.assertIn(f"{toplu.no} toplu siparişinin ödemesi eksik (kalan $184)", self.yazilar(yanit))
        self.assertContains(self.client.get(reverse("siparis_detay", args=[s.pk])), "Toplu siparişin ödemesi eksik")
        self.client.post(reverse("siparis_durum", args=[s.pk]), {"durum": "sevk", "eksik_tamam": "1"})
        s.refresh_from_db()
        self.assertEqual(s.durum, "sevk")
        # üretimdeyken açılmış, daha bitmemiş tamir
        s = self.siparis_ac()
        servisler.tamir_ac(siparis=s, istasyonlar=[Asama.objects.get(ad__iexact="zig-zag")], neden="uretim")
        self.yurut(s.lotlar.get(tur="uretim"))
        self.assertIn("tamiri bitmemiş", self.yazilar(self.client.post(reverse("siparis_durum", args=[s.pk]), {"durum": "sevk"})))
        self.client.post(reverse("siparis_durum", args=[s.pk]), {"durum": "sevk", "tamir_tamam": "1"})
        s.refresh_from_db()
        self.assertEqual(s.durum, "sevk")

    def test_sirasi_gelmeyen_istasyon_bir_kez_sorulur(self):
        lot = self.siparis_ac().lotlar.get()
        zigzag = Asama.objects.get(ad__iexact="zig-zag")
        veri = {"personel": self.ahmet.pk, "pin": "1234", "lot": lot.pk, "asama": zigzag.pk,
                "makine": zigzag.makineler.filter(aktif=True).first().pk}
        yanit = self.client.post(reverse("islem_baslat"), veri)
        self.assertContains(yanit, "orası daha yapılmadı")
        self.assertContains(yanit, 'name="sira_tamam"')
        self.assertFalse(lot.islemler.exists())
        self.client.post(reverse("islem_baslat"), {**veri, "sira_tamam": "1"})
        self.assertTrue(lot.islemler.exists())

    def test_raporda_isi_bitiren_yazar(self):
        from . import raporlar

        lot = self.siparis_ac().lotlar.get()
        islem = servisler.islem_baslat(lot=lot, asama=lot.siradaki_asamalar[0], personel=self.ahmet)
        servisler.islem_bitir(islem=islem, personel=self.ayse)
        gun = timezone.localdate()
        self.assertEqual([s["personel__ad_soyad"] for s in raporlar.personel_ozeti(gun, gun)], ["Ayşe"])
        self.assertEqual([s["personel__ad_soyad"] for s in raporlar.personel_istasyon_ozeti(gun, gun)], ["Ayşe"])
        self.assertContains(self.client.get(reverse("rapor")), "bitiren personelin")

    def test_pano_gecis_donemi_yalniz_gerekince(self):
        self.assertNotContains(self.client.get(reverse("pano")), "Geçiş dönemi:")
        self.client.post(reverse("stok_zorunlu_degistir"))
        self.assertContains(self.client.get(reverse("pano")), "Geçiş dönemi:")

    def test_bayi_gozunde_hesabim_yok(self):
        self.client.post(reverse("bayi_gozu_ac", args=[self.bayi.pk]))
        sayfa = self.client.get(reverse("bayi_ana")).content.decode()
        self.assertNotIn('<i class="ikon">◯</i>Hesabım', sayfa)
        self.assertRedirects(self.client.post(reverse("vitrin_baglantisi")), reverse("bayi_ana"))
        self.client.force_login(self.bayi_hesap)
        sayfa = self.client.get(reverse("bayi_ana"))
        for yazi in ('<i class="ikon">◯</i>Hesabım', "Katalogdan seç", "Toplu sipariş"):
            self.assertContains(sayfa, yazi)
        self.assertNotContains(sayfa, "+ Yeni sipariş")

    def test_siparise_cevrilen_istek_isaretlenir(self):
        from .models import MusteriIstegi

        istek = MusteriIstegi.objects.create(musteri=self.bayi, tur="foto", notlar="krem olsun")
        self.client.force_login(self.bayi_hesap)
        self.assertContains(self.client.get(reverse("musteri_istekleri")), "Siparişe çevir")
        self.client.post(f"{reverse('bayi_foto_siparis')}?istek={istek.pk}", {
            "hali": "suni", "sekil": "dikdortgen", "aciklama": "krem", "olcu-TOTAL_FORMS": "1", "olcu-INITIAL_FORMS": "0",
            "olcu-0-en_cm": "160", "olcu-0-boy_cm": "230"})
        istek.refresh_from_db()
        self.assertIsNotNone(istek.siparis)
        sayfa = self.client.get(reverse("musteri_istekleri"))
        self.assertContains(sayfa, istek.siparis.siparis_no)
        self.assertNotContains(sayfa, "Siparişe çevir</a>")

    def test_kisa_siparis_numarasi(self):
        s = self.siparis_ac()
        yil, sira = s.siparis_no.split("-")[1:]
        for yazi in (str(int(sira)), sira, f"sp{int(sira)}", f"{yil}-{sira}", s.siparis_no.lower()):
            self.assertEqual(Siparis.numaradan(yazi), s, yazi)
        for yazi in ("", "abc", "9999", f"1999-{sira}"):
            self.assertIsNone(Siparis.numaradan(yazi), yazi)
        self.assertRedirects(self.client.get(reverse("tamirler"), {"siparis_no": str(int(sira))}), reverse("tamir_ac", args=[s.pk]))

    def test_bordur_adi_ekrandaki_gibi(self):
        from . import parcali

        self.assertEqual([parcali.bordur_adi(i, 2) for i in (1, 2)], ["Dış bordür", "İç bordür"])
        self.assertEqual([parcali.bordur_adi(i, 4) for i in (1, 2, 4)], ["1. (dış) bordür", "2. bordür", "4. (iç) bordür"])
        v = parcali.temizle({**parcali.hazir_degerler("BNA-019"), "en": 160, "boy": 230})
        self.assertIn("Dış bordür", parcali.ozet_metni(v) if hasattr(parcali, "ozet_metni") else parcali._halkali_ozet(v))

    def test_fason_fazla_teslim_sorulur_ve_giris_geri_alinir(self):
        gidecek = self.stok(40, tur="Rono", renk="Gri")
        fason = servisler.fasona_gonder(fasoncu=Tedarikci.objects.first(), hedef_tur=DeriTuru.objects.filter(bilesik=True).first(),
                                        kaynaklar=[(gidecek, 0, Decimal(40))], kullanici=self.yonetici)
        adres = reverse("fason_detay", args=[fason.pk])
        self.assertContains(self.client.post(adres, {"m2": "999"}), "fazla_tamam")
        fason.refresh_from_db()
        self.assertEqual(fason.durum, "fasonda")
        self.client.post(adres, {"m2": "38"})
        fason.refresh_from_db()
        self.assertEqual(fason.durum, "teslim")
        self.client.post(reverse("stok_girisi_geri_al", args=[fason.gelen_lot_id]))
        fason.refresh_from_db()
        self.assertEqual((fason.durum, fason.gelen_lot, fason.gelen_m2), ("fasonda", None, None))
        # toplu malda yalnız son geliş; kullanılmış mal geri alınmaz
        def giris(m2):
            return servisler.stok_girisi(HamDeriGirisi(tedarikci=Tedarikci.objects.first(), deri_turu=DeriTuru.objects.get(ad="Keçe"),
                                                       kg=0, m2=Decimal(m2), renk="Bej"))[0]
        kece = giris("42")
        giris("42")
        self.assertContains(self.client.get(reverse("stok_detay", args=[kece.pk])), "Son girişi geri al")
        self.client.post(reverse("stok_girisi_geri_al", args=[kece.pk]))
        kece.refresh_from_db()
        self.assertEqual((kece.m2, kece.gelisler.count()), (Decimal("42.00"), 1))
        servisler.deri_duzelt(ham_deri=kece, neden="fire", kg=None, m2=Decimal("2"), kullanici=self.yonetici)
        self.assertIn("geri alınamadı", self.yazilar(self.client.post(reverse("stok_girisi_geri_al", args=[kece.pk]))))
        kece.refresh_from_db()
        self.assertEqual(kece.kalan_m2, Decimal("40.00"))

    def test_yardimci_malzeme_stoktan_fazla_dusulmez(self):
        from .models import Malzeme, MalzemeHareketi

        m = Malzeme.objects.create(ad="İplik", kategori="iplik", birim="adet")
        MalzemeHareketi.objects.create(malzeme=m, tur="giris", miktar=Decimal(10))
        with self.assertRaises(ValidationError):
            servisler.malzeme_duzelt(malzeme=m, neden="fire", miktar=Decimal(50))
        servisler.malzeme_duzelt(malzeme=m, neden="fire", miktar=Decimal(4))
        self.assertEqual(m.stok, Decimal(6))

    def test_eski_kurk_studyosu_kapali_ve_vitrinde_seri_dugmeleri(self):
        self.assertRedirects(self.client.get(reverse("tasarim_studyo")), reverse("parcali_studyo"))
        KatalogModeli.objects.update(resim="katalog/model/deneme.jpg")
        self.bayi.vitrin_anahtari = "vitrin-deneme-123"
        self.bayi.save()
        sayfa = self.client.get(reverse("acik_vitrin", args=["vitrin-deneme-123"])).content.decode()
        self.assertGreater(sayfa.count("data-seri="), 5)
        self.assertEqual(sayfa.count('aria-pressed="true">'), 1)

    def test_yeni_sipariste_hazir_olcu_ve_kapali_ayrintilar(self):
        sayfa = self.client.get(reverse("siparis_yeni")).content.decode()
        for yazi in ('id="hazir-olculer"', '<details class="diger-ayrinti">', 'name="lazer_deseni"', 'name="kenar"', 'name="acil"'):
            self.assertEqual(sayfa.count(yazi), 1, yazi)
        self.assertNotIn("ayrı iş açılır", sayfa)
        s = self.siparis_ac()
        self.assertContains(self.client.get(reverse("siparis_duzenle", args=[s.pk])), '<details class="diger-ayrinti" open>')
