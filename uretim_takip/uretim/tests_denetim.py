"""2026-12-30 program denetimi (47. iş) düzeltmelerinin testleri: her bulgu için 'eskiden yanlıştı' durumu."""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from . import servisler
from .models import (Asama, DeriTuru, DuzeltmeKaydi, HaliTuru, HamDeriGirisi, LotKaynagi, Musteri, Siparis, SiparisKalemi,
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
