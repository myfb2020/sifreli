import json
from datetime import timedelta
from pathlib import Path
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import raporlar, servisler, tasarim_cizim, uyarilar
from .models import (
    Asama, DeriTuru, HaliTuru, HamDeriGirisi, IslemKaydi, LotKaynagi, Makine, Musteri, Personel, Siparis, Tedarikci, UretimLotu,
    hesap_bayisi,
)

# teslim tarihi geçmiş olamaz (2026-12-23): testlerdeki tarih hep bugünden ileri
ILERI = (timezone.localdate() + timedelta(days=30)).isoformat()
ILERI_TR = f"{timezone.localdate() + timedelta(days=30):%d.%m.%Y}"


class TemelVeri(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ahmet = Personel(ad_soyad="Ahmet")
        cls.ahmet.pin_ayarla("1234")
        cls.ahmet.save()
        cls.ayse = Personel(ad_soyad="Ayşe")
        cls.ayse.pin_ayarla("5678")
        cls.ayse.save()
        cls.ham = HamDeriGirisi.objects.create(
            tedarikci=Tedarikci.objects.create(ad="T"), deri_turu=DeriTuru.objects.get(ad="Kuzu"),
            kg=Decimal("100"), m2=Decimal("20"),
        )
        cls.siparis = Siparis.objects.create(
            musteri=Musteri.objects.create(ad="M"), urun="Halı", teslim_tarihi=timezone.localdate() + timedelta(days=3)
        )
        cls.asamalar = list(Asama.objects.filter(aktif=True))

    @staticmethod
    def makine(asama):
        m = asama.makineler.first()
        return m.pk if m else ""

    def yeni_lot(self, ham_deri=None, **kw):
        """Doğrudan iş kaydı (testlerin çoğu için yeterli); malzeme tek stok lotundan alınmış sayılır."""
        kw.setdefault("baslangic_kg", Decimal("50"))
        kw.setdefault("baslangic_m2", Decimal("10"))
        lot = UretimLotu.objects.create(**kw)
        LotKaynagi.objects.create(uretim_lotu=lot, ham_deri=ham_deri or self.ham, kg=lot.baslangic_kg, m2=lot.baslangic_m2)
        return lot


class NumaralamaTesti(TemelVeri):
    def test_numaralar_sirali_uretilir(self):
        yil = timezone.localdate().year
        self.assertEqual(self.ham.lot_no, f"BNN-{yil}-0001")
        a, b = self.yeni_lot(), self.yeni_lot()
        self.assertEqual(a.lot_no, f"IS-{yil}-0001")
        self.assertEqual(b.lot_no, f"IS-{yil}-0002")
        self.assertEqual(self.siparis.siparis_no, f"SP-{yil}-0001")

    def test_ham_deri_kalan_miktar(self):
        self.yeni_lot(baslangic_kg=Decimal("30"), baslangic_m2=Decimal("6"))
        self.assertEqual(self.ham.kalan_kg, Decimal("70"))
        self.assertEqual(self.ham.kalan_m2, Decimal("14"))


class PinTesti(TemelVeri):
    def test_pin_sifrelenir_ve_dogrulanir(self):
        self.assertNotEqual(self.ahmet.pin, "1234")
        self.assertTrue(self.ahmet.pin_dogru_mu("1234"))
        self.assertFalse(self.ahmet.pin_dogru_mu("0000"))

    def test_duz_pin_kaydedilirken_sifrelenir(self):
        p = Personel.objects.create(ad_soyad="Ali", pin="4321")
        self.assertTrue(p.pin.startswith("pbkdf2_"))
        self.assertTrue(p.pin_dogru_mu("4321"))


class IslemAkisiTesti(TemelVeri):
    def test_baslat_ve_bitir_lotu_gunceller(self):
        lot = self.yeni_lot(siparis=self.siparis)
        islem = servisler.islem_baslat(lot=lot, asama=self.asamalar[0], personel=self.ahmet)
        lot.refresh_from_db()
        self.assertEqual(lot.durum, "islemde")
        self.assertEqual(lot.son_asama, self.asamalar[0])
        self.siparis.refresh_from_db()
        self.assertEqual(self.siparis.durum, "uretimde")

        servisler.islem_bitir(islem=islem, personel=self.ahmet, cikis_kg=Decimal("47"), cikis_m2=Decimal("9.5"))
        lot.refresh_from_db()
        islem.refresh_from_db()
        self.assertEqual(lot.durum, "bekliyor")
        self.assertEqual((lot.mevcut_kg, lot.mevcut_m2), (Decimal("47"), Decimal("9.5")))
        self.assertEqual(islem.fire_m2, Decimal("0.5"))
        self.assertEqual(islem.fire_yuzde_m2, Decimal("5.0"))
        self.assertEqual(lot.siradaki_asama, self.asamalar[1])

    def test_sonraki_islem_onceki_ciktiyla_baslar(self):
        lot = self.yeni_lot()
        i1 = servisler.islem_baslat(lot=lot, asama=self.asamalar[0], personel=self.ahmet)
        servisler.islem_bitir(islem=i1, personel=self.ahmet, cikis_kg=Decimal("45"), cikis_m2=Decimal("9"))
        i2 = servisler.islem_baslat(lot=lot, asama=self.asamalar[1], personel=self.ayse)
        self.assertEqual((i2.giris_kg, i2.giris_m2), (Decimal("45"), Decimal("9")))

    def test_ayni_lotta_iki_acik_islem_olamaz(self):
        lot = self.yeni_lot()
        servisler.islem_baslat(lot=lot, asama=self.asamalar[0], personel=self.ahmet)
        with self.assertRaises(ValidationError):
            servisler.islem_baslat(lot=lot, asama=self.asamalar[1], personel=self.ayse)

    def test_bitmis_islem_tekrar_bitirilemez(self):
        lot = self.yeni_lot()
        islem = servisler.islem_baslat(lot=lot, asama=self.asamalar[0], personel=self.ahmet)
        servisler.islem_bitir(islem=islem, personel=self.ahmet, cikis_kg=Decimal("1"), cikis_m2=Decimal("1"))
        with self.assertRaises(ValidationError):
            servisler.islem_bitir(islem=islem, personel=self.ahmet, cikis_kg=Decimal("1"), cikis_m2=Decimal("1"))

    def test_son_asama_lotu_ve_siparisi_tamamlar(self):
        lot = self.yeni_lot(siparis=self.siparis)
        islem = servisler.islem_baslat(lot=lot, asama=self.asamalar[-1], personel=self.ahmet)
        servisler.islem_bitir(islem=islem, personel=self.ahmet, cikis_kg=Decimal("40"), cikis_m2=Decimal("9"))
        lot.refresh_from_db()
        self.siparis.refresh_from_db()
        self.assertEqual(lot.durum, "tamamlandi")
        self.assertEqual(self.siparis.durum, "tamamlandi")
        with self.assertRaises(ValidationError):
            servisler.islem_baslat(lot=lot, asama=self.asamalar[0], personel=self.ahmet)

    def test_siparis_tum_lotlar_bitmeden_tamamlanmaz(self):
        lot = self.yeni_lot(siparis=self.siparis)
        self.yeni_lot(siparis=self.siparis)
        islem = servisler.islem_baslat(lot=lot, asama=self.asamalar[-1], personel=self.ahmet)
        servisler.islem_bitir(islem=islem, personel=self.ahmet, cikis_kg=Decimal("40"), cikis_m2=Decimal("9"))
        self.siparis.refresh_from_db()
        self.assertEqual(self.siparis.durum, "uretimde")


class RaporTesti(TemelVeri):
    def test_personel_ozeti(self):
        for personel, cikis in [(self.ahmet, "9"), (self.ahmet, "8"), (self.ayse, "10")]:
            lot = self.yeni_lot()
            islem = servisler.islem_baslat(lot=lot, asama=self.asamalar[0], personel=personel)
            servisler.islem_bitir(islem=islem, personel=personel, cikis_kg=Decimal("50"), cikis_m2=Decimal(cikis))
        bugun = timezone.localdate()
        ozet = {s["personel__ad_soyad"]: s for s in raporlar.personel_ozeti(bugun, bugun)}
        self.assertEqual(ozet["Ahmet"]["islem_sayisi"], 2)
        self.assertEqual(ozet["Ahmet"]["fire_m2"], Decimal("3"))
        self.assertEqual(ozet["Ayşe"]["fire_m2"], Decimal("0"))

    def test_acik_islemler_rapora_girmez(self):
        servisler.islem_baslat(lot=self.yeni_lot(), asama=self.asamalar[0], personel=self.ahmet)
        bugun = timezone.localdate()
        self.assertEqual(raporlar.personel_ozeti(bugun, bugun), [])


class EkranTesti(TemelVeri):
    def setUp(self):
        self.user = get_user_model().objects.create_user("tablet", password="x")
        self.client.force_login(self.user)

    def test_giris_yapmadan_yonlendirir(self):
        self.client.logout()
        yanit = self.client.get(reverse("pano"))
        self.assertEqual(yanit.status_code, 302)

    def test_sayfalar_acilir(self):
        lot = self.yeni_lot()
        islem = servisler.islem_baslat(lot=lot, asama=self.asamalar[0], personel=self.ahmet)
        for url in [reverse("pano"), reverse("islem_merkezi"), reverse("yeni_is"), reverse("islem_baslat"),
                    reverse("lot_listesi"), reverse("lot_detay", args=[lot.pk]), reverse("islem_bitir", args=[islem.pk]),
                    reverse("stok_listesi"), reverse("stok_detay", args=[self.ham.pk]), reverse("qr_tara")]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)
        # Tablet hesabı ofis ekranlarına giremez
        for url in [reverse("rapor"), reverse("rapor_excel"), reverse("siparis_listesi"), reverse("stok_yeni")]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_yanlis_pin_ile_islem_baslamaz(self):
        lot = self.yeni_lot()
        yanit = self.client.post(reverse("islem_baslat"), {
            "personel": self.ahmet.pk, "pin": "0000", "lot": lot.pk, "asama": self.asamalar[0].pk,
            "makine": self.makine(self.asamalar[0]),
        })
        self.assertContains(yanit, "PIN hatalı")
        self.assertFalse(IslemKaydi.objects.exists())

    def test_ekrandan_baslat_ve_bitir(self):
        lot = self.yeni_lot()
        yanit = self.client.post(reverse("islem_baslat"), {
            "personel": self.ahmet.pk, "pin": "1234", "lot": lot.pk, "asama": self.asamalar[0].pk,
            "makine": self.makine(self.asamalar[0]),
        })
        self.assertRedirects(yanit, reverse("pano"))
        islem = IslemKaydi.objects.get()
        yanit = self.client.post(reverse("islem_bitir", args=[islem.pk]), {
            "personel": self.ayse.pk, "pin": "5678", "cikis_kg": "48", "cikis_m2": "9.8",
        })
        self.assertRedirects(yanit, reverse("pano"))
        islem.refresh_from_db()
        self.assertEqual(islem.personel, self.ahmet)
        self.assertEqual(islem.bitiren, self.ayse)

    def test_excel_indirilir(self):
        lot = self.yeni_lot()
        islem = servisler.islem_baslat(lot=lot, asama=self.asamalar[0], personel=self.ahmet)
        servisler.islem_bitir(islem=islem, personel=self.ahmet, cikis_kg=Decimal("49"), cikis_m2=Decimal("9.9"))
        self.client.force_login(get_user_model().objects.create_user("ofis", password="x", is_staff=True))
        yanit = self.client.get(reverse("rapor_excel"))
        self.assertEqual(yanit.status_code, 200)
        self.assertIn("spreadsheetml", yanit["Content-Type"])
        self.assertTrue(yanit.content.startswith(b"PK"))


class QrVePwaTesti(TemelVeri):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_user("tablet", password="x"))

    def test_bekleyen_lot_qr_ile_baslat_ekranina_gider(self):
        lot = self.yeni_lot()
        yanit = self.client.get(reverse("qr_yonlendir", args=[lot.lot_no]))
        self.assertRedirects(yanit, f"{reverse('islem_baslat')}?lot={lot.pk}")

    def test_acik_islemli_lot_qr_ile_bitir_ekranina_gider(self):
        lot = self.yeni_lot()
        islem = servisler.islem_baslat(lot=lot, asama=self.asamalar[0], personel=self.ahmet)
        yanit = self.client.get(reverse("qr_yonlendir", args=[lot.lot_no.lower()]))
        self.assertRedirects(yanit, reverse("islem_bitir", args=[islem.pk]))

    def test_tamamlanan_lot_qr_ile_gecmise_gider(self):
        lot = self.yeni_lot()
        islem = servisler.islem_baslat(lot=lot, asama=self.asamalar[-1], personel=self.ahmet)
        servisler.islem_bitir(islem=islem, personel=self.ahmet, cikis_kg=Decimal("1"), cikis_m2=Decimal("1"))
        yanit = self.client.get(reverse("qr_yonlendir", args=[lot.lot_no]))
        self.assertRedirects(yanit, reverse("lot_detay", args=[lot.pk]))

    def test_bilinmeyen_lot_404(self):
        self.assertEqual(self.client.get(reverse("qr_yonlendir", args=["UL-1999-9999"])).status_code, 404)

    def test_elle_lot_no_girisi(self):
        lot = self.yeni_lot()
        yanit = self.client.get(reverse("qr_tara"), {"lot_no": lot.lot_no.lower()})
        self.assertRedirects(yanit, reverse("qr_yonlendir", args=[lot.lot_no]), fetch_redirect_response=False)
        self.assertContains(self.client.get(reverse("qr_tara"), {"lot_no": "UL-1999-9999"}), "bulunamadı")

    def test_etiketler_stok_lotlarina_basilir(self):
        yanit = self.client.get(reverse("etiketler"), {"stok": self.ham.pk})
        self.assertContains(yanit, self.ham.lot_no)
        self.assertContains(yanit, "<svg")
        self.assertContains(yanit, "Etiket yazıcısı (5 × 3 cm, yan yana 2 etiket)")
        # etikette tedarikçi / tarih / miktar yok, kalite var (deri tek tek satılıyor)
        self.assertNotContains(yanit, f">{self.ham.tedarikci}<")
        self.assertNotContains(yanit, "Giriş:")
        self.ham.kalite = "A"
        self.ham.save()
        self.assertContains(self.client.get(reverse("etiketler"), {"stok": self.ham.pk}), "A kalite")
        # QR viewBox'lı (küçültülünce kırpılmaz; eskiden etikette yalnız bir köşesi basılıyordu)
        self.assertContains(yanit, 'viewBox="0 0')
        self.assertContains(yanit, 'data-moduller="')
        self.assertNotContains(yanit, '<svg width=')
        self.assertContains(yanit, "@page { size: ${ayar.boy}mm ${genislik}mm; margin: 0; }")  # çevrilmiş baskı
        self.assertContains(yanit, 'let yon = oku("etiket-yon", "0");')  # varsayılan: çevirme (Chrome ayarıyla düz çıkıyor)
        # Parametresiz: stokta malı kalan lotlar; tamamen kullanılan lot listelenmez
        self.yeni_lot(baslangic_kg=Decimal("100"), baslangic_m2=Decimal("20"))
        self.assertNotContains(self.client.get(reverse("etiketler")), self.ham.lot_no)

    def test_eski_hd_etiketi_bnn_stoguna_gider(self):
        no = self.ham.lot_no
        self.assertTrue(no.startswith("BNN-"))
        eski = "HD-" + no[4:]
        self.assertRedirects(self.client.get(reverse("qr_yonlendir", args=[eski])), reverse("stok_detay", args=[self.ham.pk]))
        self.assertRedirects(self.client.get(reverse("qr_tara"), {"lot_no": eski.lower()}),
                             reverse("qr_yonlendir", args=[eski]), fetch_redirect_response=False)

    def test_stok_etiketi_okutulunca_stok_sayfasi_acilir(self):
        yanit = self.client.get(reverse("qr_yonlendir", args=[self.ham.lot_no.lower()]))
        self.assertRedirects(yanit, reverse("stok_detay", args=[self.ham.pk]))
        yanit = self.client.get(reverse("qr_tara"), {"lot_no": self.ham.lot_no})
        self.assertRedirects(yanit, reverse("qr_yonlendir", args=[self.ham.lot_no]), fetch_redirect_response=False)

    def test_manifest_ve_service_worker(self):
        self.client.logout()
        manifest = self.client.get(reverse("manifest")).json()
        self.assertEqual(manifest["display"], "standalone")
        self.assertTrue(any(i["sizes"] == "512x512" for i in manifest["icons"]))
        sw = self.client.get(reverse("service_worker"))
        self.assertEqual(sw["Content-Type"], "application/javascript")
        self.assertIn(reverse("cevrimdisi").encode(), sw.content)
        self.assertNotIn(b"&quot;", sw.content)


class YedekTesti(TestCase):
    def test_yedek_sadece_yoneticiye_acik(self):
        User = get_user_model()
        self.client.force_login(User.objects.create_user("tablet", password="x"))
        self.assertEqual(self.client.get(reverse("yedek_indir")).status_code, 302)

    def test_yedek_komutu_eski_yedekleri_temizler(self):
        import sqlite3
        import tempfile
        from contextlib import closing
        from io import StringIO
        from pathlib import Path
        from unittest import mock

        from django.core.management import call_command

        with tempfile.TemporaryDirectory() as klasor:
            kaynak = Path(klasor) / "kaynak.sqlite3"
            baglanti = sqlite3.connect(kaynak)
            baglanti.execute("create table t (x)")
            baglanti.execute("insert into t values (42)")
            baglanti.commit()
            baglanti.close()
            hedef = Path(klasor) / "yedekler"
            hedef.mkdir()
            for i in range(3):
                (hedef / f"uretim_yedek_2020-01-0{i + 1}_0000.sqlite3").write_bytes(b"")
            with mock.patch("uretim.yedek.veritabani_yolu", return_value=kaynak):
                call_command("yedekle", klasor=str(hedef), tut=2, stdout=StringIO())
            yedekler = sorted(hedef.glob("uretim_yedek_*.sqlite3"))
            self.assertEqual(len(yedekler), 2)
            with closing(sqlite3.connect(yedekler[-1])) as yedek:  # açık kalırsa Windows klasörü sildirmez
                self.assertEqual(yedek.execute("select x from t").fetchone(), (42,))


class ExcelAktarimTesti(TestCase):
    def doldur(self, sayfalar):
        """Şablonu oluşturur, verilen sayfalara satır ekler ve dosya nesnesi döner."""
        import io

        from .excel_aktar import sablon_olustur

        kitap = sablon_olustur()
        for ad, satirlar in sayfalar.items():
            for satir in satirlar:
                kitap[ad].append(satir)
        tampon = io.BytesIO()
        kitap.save(tampon)
        tampon.seek(0)
        return tampon

    def tam_dosya(self):
        return self.doldur({
            "Personel": [["Ahmet Yılmaz", "1234", "Kesim", "Evet"], ["Ayşe Demir", "0789", "", ""]],
            "Tedarikçiler": [["Anadolu Deri", "0532 111", ""]],
            "Stok Lotları": [["HD-ESKI-1", "01.10.2026", "Anadolu Deri", "Kuzu", "A", 200, "640", "110,5", ""],
                         ["", "2026-10-02", "Yeni Tedarikçi", "Merinos", "Karışık", "", "1.250,75", 90, ""]],
            "Siparişler": [["SP-ESKI-7", "Örnek Mobilya", "05.10.2026", "200x300 halı", "Kuzu", 4, 24,
                            "30.10.2026", "Üretimde", ""]],
            "Devam Eden İşler": [["L-15", "hd-eski-1", "SP-ESKI-7", 320, 55, 284, "50,5", "Tabaklama", "", ""],
                               ["", "HD-ESKI-1", "", 100, 20, "", "", "", "", ""]],
        })

    def test_onizleme_hicbir_sey_kaydetmez(self):
        from .excel_aktar import ice_aktar

        rapor = ice_aktar(self.tam_dosya(), kaydet=False)
        self.assertEqual(rapor.hatalar, [])
        self.assertEqual(rapor.toplam, 8)
        self.assertFalse(rapor.kaydedildi)
        self.assertFalse(Personel.objects.exists())
        self.assertFalse(UretimLotu.objects.exists())
        self.assertIn("Tedarikçi: Yeni Tedarikçi", rapor.yeni_tanimlar)
        self.assertIn("Deri türü: Merinos", rapor.yeni_tanimlar)

    def test_kaydet_ve_tekrar_yukleme_cogaltmaz(self):
        from .excel_aktar import ice_aktar

        rapor = ice_aktar(self.tam_dosya(), kaydet=True)
        self.assertTrue(rapor.kaydedildi, rapor.hatalar)
        self.assertTrue(Personel.objects.get(ad_soyad="Ayşe Demir").pin_dogru_mu("0789"))
        hd = HamDeriGirisi.objects.get(lot_no="BNN-ESKI-1")  # eski HD-… numarası BNN-…
        self.assertEqual((hd.kg, hd.m2), (Decimal("640.00"), Decimal("110.50")))
        otomatik = HamDeriGirisi.objects.exclude(lot_no="BNN-ESKI-1").get()
        self.assertEqual(otomatik.kg, Decimal("1250.75"))
        self.assertTrue(otomatik.lot_no.startswith("BNN-"))
        lot = UretimLotu.objects.get(lot_no="L-15")
        self.assertEqual(lot.son_asama.ad, "Tabaklama")
        self.assertEqual(lot.durum, "bekliyor")
        self.assertEqual(lot.mevcut_m2, Decimal("50.50"))
        self.assertEqual(lot.siparis.siparis_no, "SP-ESKI-7")
        self.assertEqual(Siparis.objects.get().durum, "uretimde")
        # Mevcut kayıtlar güncellenir; numarasız satırlar (otomatik numara) yeniden eklenir.
        ikinci = ice_aktar(self.tam_dosya(), kaydet=True)
        self.assertTrue(ikinci.kaydedildi, ikinci.hatalar)
        self.assertEqual(Personel.objects.count(), 2)
        self.assertEqual(ikinci.guncellenen["Personel"], 2)
        self.assertEqual(UretimLotu.objects.filter(lot_no="L-15").count(), 1)

    def test_hatali_satir_varsa_hicbiri_kaydedilmez(self):
        from .excel_aktar import ice_aktar

        dosya = self.doldur({
            "Personel": [["Ali", "12", "", ""], ["Veli", "5678", "", ""], ["Can", "", "", ""]],
            "Stok Lotları": [["", "", "T", "Kuzu", "", "", "abc", "5", ""],
                         ["", "32.13.2026", "T", "Kuzu", "", "", "5", "5", ""],
                         ["", "", "T", "Kuzu", "Z", "", "5", "5", ""],
                         ["", "", "T", "Kuzu", "", "", "5", "-5", ""]],
            "Devam Eden İşler": [["", "YOK-1", "", 1, 1, "", "", "Uçurma", "", ""]],
        })
        rapor = ice_aktar(dosya, kaydet=True)
        self.assertFalse(rapor.kaydedildi)
        self.assertFalse(Personel.objects.filter(ad_soyad="Veli").exists())
        mesajlar = " | ".join(h[2] for h in rapor.hatalar)
        self.assertIn("PIN 4-6 haneli", mesajlar)
        self.assertIn("Yeni personel için PIN zorunlu", mesajlar)
        self.assertIn("“Kg” sayı olmalı", mesajlar)
        self.assertIn("“Tarih” tarih olmalı", mesajlar)
        self.assertIn("“Kalite” şunlardan biri olmalı", mesajlar)
        self.assertIn("“m²” negatif olamaz", mesajlar)
        self.assertIn("YOK-1", mesajlar)
        satirlar = {(h[0], h[1]) for h in rapor.hatalar}
        self.assertIn(("Personel", 2), satirlar)
        self.assertIn(("Personel", 4), satirlar)

    def test_pin_bastaki_sifir_ipucu(self):
        from .excel_aktar import ice_aktar

        rapor = ice_aktar(self.doldur({"Personel": [["Ali", 123, "", ""]]}))
        self.assertIn("baştaki sıfırı", rapor.hatalar[0][2])

    def test_farkli_baslik_yazimi_ve_sayfa_adi(self):
        import io

        from openpyxl import Workbook

        from .excel_aktar import ice_aktar

        kitap = Workbook()
        ws = kitap.active
        ws.title = "TEDARIKCI"
        ws.append(["Tedarikçi Listesi"])  # başlıktan önce açıklama satırı
        ws.append(["AD", "telefon", "Fazladan Sütun"])
        ws.append(["Deri A.Ş.", 5321112233, "x"])
        tampon = io.BytesIO()
        kitap.save(tampon)
        tampon.seek(0)
        rapor = ice_aktar(tampon, kaydet=True)
        self.assertTrue(rapor.kaydedildi, rapor.hatalar)
        self.assertEqual(Tedarikci.objects.get().telefon, "5321112233")
        self.assertTrue(any("Fazladan Sütun" in u for u in rapor.uyarilar))

    def test_bozuk_dosya(self):
        import io

        from .excel_aktar import ice_aktar

        rapor = ice_aktar(io.BytesIO(b"bu bir excel degil"))
        self.assertIn("okunamadı", rapor.hatalar[0][2])

    def test_ekran_onizle_ve_onayla(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        yonetici = get_user_model().objects.create_superuser("y", password="x")
        self.client.force_login(yonetici)
        self.assertEqual(self.client.get(reverse("sablon_indir")).status_code, 200)
        dosya = SimpleUploadedFile("veri.xlsx", self.tam_dosya().read())
        yanit = self.client.post(reverse("excel_aktar"), {"dosya": dosya})
        self.assertContains(yanit, "Önizleme")
        self.assertContains(yanit, "8 kaydı kaydet")
        self.assertFalse(Personel.objects.exists())
        yanit = self.client.post(reverse("excel_aktar"), {"onayla": "1"})
        self.assertContains(yanit, "Kaydedildi")
        self.assertEqual(Personel.objects.count(), 2)
        # Aynı onay ikinci kez gönderilirse dosya artık yoktur
        yanit = self.client.post(reverse("excel_aktar"), {"onayla": "1"}, follow=True)
        self.assertContains(yanit, "tekrar yükleyin")

    def test_xls_reddedilir_ve_tablet_erisemez(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.client.force_login(get_user_model().objects.create_user("tablet", password="x"))
        self.assertEqual(self.client.get(reverse("excel_aktar")).status_code, 302)
        self.client.force_login(get_user_model().objects.create_superuser("y", password="x"))
        yanit = self.client.post(reverse("excel_aktar"), {"dosya": SimpleUploadedFile("eski.xls", b"x")})
        self.assertContains(yanit, "Farklı Kaydet")


class SiparisEkraniTesti(TemelVeri):
    def setUp(self):
        self.yonetici = get_user_model().objects.create_superuser("y", password="x")
        self.tablet = get_user_model().objects.create_user("tablet", password="x")

    def bitir(self, lot, m2):
        islem = servisler.islem_baslat(lot=lot, asama=self.asamalar[-1], personel=self.ahmet)
        servisler.islem_bitir(islem=islem, personel=self.ahmet, cikis_kg=Decimal("10"), cikis_m2=Decimal(m2))

    def test_ilerleme_m2_ve_lot_sayisina_gore(self):
        self.siparis.toplam_m2 = Decimal("20")
        self.siparis.save()
        l1, l2 = self.yeni_lot(siparis=self.siparis), self.yeni_lot(siparis=self.siparis)
        self.yeni_lot(siparis=self.siparis, durum="iptal")
        servisler.islem_baslat(lot=l2, asama=self.asamalar[2], personel=self.ayse)
        self.bitir(l1, "9")
        i = self.siparis.ilerleme()
        self.assertEqual((i["yuzde"], i["lot_sayisi"], i["biten_lot"]), (45, 2, 1))
        self.assertIn(("Bitti", 1), i["dagilim"])
        self.assertIn((self.asamalar[2].ad + " – çalışılıyor", 1), i["dagilim"])
        self.siparis.toplam_m2 = None
        self.assertEqual(self.siparis.ilerleme()["yuzde"], 50)

    def test_siparis_ekranlari_tablete_kapali(self):
        self.yeni_lot(siparis=self.siparis)
        self.client.force_login(self.tablet)
        self.assertEqual(self.client.get(reverse("siparis_listesi")).status_code, 403)
        self.assertEqual(self.client.get(reverse("siparis_detay", args=[self.siparis.pk])).status_code, 403)
        pano = self.client.get(reverse("pano"))
        self.assertNotContains(pano, reverse("siparis_listesi"))
        self.assertContains(pano, "İşlem Başlat")
        self.client.force_login(self.yonetici)
        self.assertContains(self.client.get(reverse("siparis_detay", args=[self.siparis.pk])), "İşler (1)")
        self.client.force_login(self.tablet)
        self.assertEqual(self.client.get(reverse("siparis_yeni")).status_code, 403)
        self.assertEqual(self.client.post(reverse("siparis_durum", args=[self.siparis.pk]), {"durum": "sevk"}).status_code, 403)

    def test_geciken_siparis_uyarisi_ve_sekmeler(self):
        self.siparis.teslim_tarihi = timezone.localdate() - timedelta(days=3)
        self.siparis.save()
        self.client.force_login(self.yonetici)
        yanit = self.client.get(reverse("siparis_listesi"))
        self.assertContains(yanit, "3 gün gecikti")
        self.assertContains(yanit, "1 sipariş teslim tarihini geçti")
        self.assertNotContains(self.client.get(reverse("siparis_listesi"), {"durum": "sevk"}), self.siparis.siparis_no)
        self.assertContains(self.client.get(reverse("siparis_listesi"), {"ara": "M"}), self.siparis.siparis_no)

    def test_yeni_siparis_yeni_musteriyle(self):
        self.client.force_login(self.yonetici)
        veri = {"musteri": "", "yeni_musteri": "Yıldız Otel", "hali_turu": HaliTuru.objects.get(ad="Lazerli halı").pk,
                "urun": "Lobi halısı", "adet": 1,
                "toplam_m2": "12,5", "teslim_tarihi": ILERI}
        yanit = self.client.post(reverse("siparis_yeni"), veri)
        yeni = Siparis.objects.get(urun="Lobi halısı")
        self.assertRedirects(yanit, reverse("siparis_detay", args=[yeni.pk]))
        self.assertEqual(yeni.musteri.ad, "Yıldız Otel")
        # Aynı müşteri adı ikinci kez yazılırsa yeni müşteri açılmaz
        self.client.post(reverse("siparis_yeni"), {**veri, "yeni_musteri": "yıldız otel", "urun": "İkinci"})
        self.assertEqual(Musteri.objects.filter(ad__iexact="Yıldız Otel").count(), 1)

    def test_musterisiz_siparis_reddedilir_ve_kayit_olusmaz(self):
        self.client.force_login(self.yonetici)
        yanit = self.client.post(reverse("siparis_yeni"), {"urun": "X", "adet": 1, "teslim_tarihi": ""})
        self.assertContains(yanit, "Bir müşteri seçin")
        self.assertFalse(Siparis.objects.filter(urun="X").exists())
        # Diğer alanlar hatalıysa yazılan yeni müşteri de oluşturulmaz
        self.client.post(reverse("siparis_yeni"), {"yeni_musteri": "Hayalet", "urun": "", "adet": 1})
        self.assertFalse(Musteri.objects.filter(ad="Hayalet").exists())

    def test_sevk_ve_geri_alma(self):
        self.client.force_login(self.yonetici)
        url = reverse("siparis_durum", args=[self.siparis.pk])
        self.client.post(url, {"durum": "sevk"})
        self.siparis.refresh_from_db()
        self.assertEqual(self.siparis.durum, "sevk")
        ofis = get_user_model().objects.create_user("ofis_sv", password="x", is_staff=True)
        from .hesaplar import ofis_grubu
        ofis.groups.add(ofis_grubu())
        self.client.force_login(ofis)
        self.client.post(url, {"durum": "iptal"})  # sevk edilmiş siparişi ofis iptal edemez (yalnız yönetici: deneme siparişi)
        self.siparis.refresh_from_db()
        self.assertEqual(self.siparis.durum, "sevk")
        self.client.force_login(self.yonetici)
        self.client.post(url, {"durum": "uretimde"})
        self.siparis.refresh_from_db()
        self.assertEqual(self.siparis.durum, "uretimde")
        self.assertEqual(self.client.get(url).status_code, 405)


class OndalikGirisTesti(TemelVeri):
    def test_lazerde_cikis_olcusu_virgul_ve_nokta_kabul_edilir(self):
        from .forms import IslemBitirForm

        for en, beklenen in [("120,5", (Decimal("120.5"), Decimal("200"))), ("120.5", (Decimal("120.5"), Decimal("200")))]:
            f = IslemBitirForm({"personel": self.ahmet.pk, "pin": "1234", "cikis_en": en, "cikis_boy": "200"}, lazer=True)
            self.assertTrue(f.is_valid(), f.errors)
            self.assertEqual(f.cleaned_data["cikis_olcu"], beklenen)
        self.assertFalse(IslemBitirForm({"personel": self.ahmet.pk, "pin": "1234", "cikis_en": "-1", "cikis_boy": "1"},
                                        lazer=True).is_valid())
        self.assertFalse(IslemBitirForm({"personel": self.ahmet.pk, "pin": "1234", "cikis_en": "100"}, lazer=True).is_valid())

    def test_lazer_disinda_olcu_ve_kg_sorulmaz(self):
        zigzag = Asama.objects.get(ad="Zig-zag")
        self.client.force_login(get_user_model().objects.create_user("tablet", password="x"))
        lot = self.yeni_lot(baslangic_kg=Decimal("47.50"))
        islem = servisler.islem_baslat(lot=lot, asama=zigzag, personel=self.ahmet)
        sayfa = self.client.get(reverse("islem_bitir", args=[islem.pk]))
        self.assertNotContains(sayfa, 'name="cikis_kg"')
        self.assertNotContains(sayfa, 'name="fire_m2"')
        yanit = self.client.post(reverse("islem_bitir", args=[islem.pk]), {"personel": self.ahmet.pk, "pin": "1234"})
        self.assertRedirects(yanit, reverse("pano"))
        islem.refresh_from_db()
        self.assertEqual((islem.cikis_kg, islem.cikis_m2), (Decimal("47.50"), Decimal("10.00")))


class SiparisDurumuTesti(TemelVeri):
    def test_tamamlanan_siparise_yeni_lot_eklenince_uretime_doner(self):
        l1 = self.yeni_lot(siparis=self.siparis)
        islem = servisler.islem_baslat(lot=l1, asama=self.asamalar[-1], personel=self.ahmet)
        servisler.islem_bitir(islem=islem, personel=self.ahmet, cikis_kg=Decimal("1"), cikis_m2=Decimal("1"))
        self.siparis.refresh_from_db()
        self.assertEqual(self.siparis.durum, "tamamlandi")
        self.yeni_lot(siparis=self.siparis)
        self.siparis.refresh_from_db()
        self.assertEqual(self.siparis.durum, "uretimde")

    def test_sevk_edilmis_siparis_lot_eklenince_degismez(self):
        self.siparis.durum = "sevk"
        self.siparis.save()
        self.yeni_lot(siparis=self.siparis)
        self.siparis.refresh_from_db()
        self.assertEqual(self.siparis.durum, "sevk")


class OfisHesabiTesti(TestCase):
    def test_personel_durumlu_ofis_hesabi_yedek_ve_aktarima_giremez(self):
        from django.contrib.auth.models import Permission

        ofis = get_user_model().objects.create_user("ofis", password="x", is_staff=True)
        ofis.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="uretim", codename__in=["add_siparis", "change_siparis", "view_siparis"]))
        self.client.force_login(ofis)
        for ad in ("yedek_indir", "excel_aktar", "sablon_indir"):
            with self.subTest(ad=ad):
                self.assertEqual(self.client.get(reverse(ad)).status_code, 302)
        self.assertEqual(self.client.get(reverse("siparis_yeni")).status_code, 200)
        pano = self.client.get(reverse("pano"))
        self.assertContains(pano, "Yönetim")
        self.assertNotContains(pano, "💾 Yedek")

    def test_yonetici_yedek_indirir(self):
        self.client.force_login(get_user_model().objects.create_superuser("y", password="x"))
        yanit = self.client.get(reverse("sablon_indir"))
        self.assertEqual(yanit.status_code, 200)


class YeniIsAkisiTesti(TemelVeri):
    """Çalışan siparişi seçer, stok lotlarını okutur, iş kendiliğinden açılır."""

    def setUp(self):
        self.ham2 = HamDeriGirisi.objects.create(
            tedarikci=self.ham.tedarikci, deri_turu=self.ham.deri_turu, kg=Decimal("40"), m2=Decimal("8"),
        )

    def test_iki_stok_lotundan_is_acilir_ve_ilk_asama_baslar(self):
        islem = servisler.yeni_is_baslat(
            personel=self.ahmet, siparis=self.siparis, asama=self.asamalar[0],
            kaynaklar=[(self.ham, Decimal("30"), Decimal("6")), (self.ham2, Decimal("10"), Decimal("2.5"))],
        )
        lot = islem.lot
        self.assertEqual((lot.baslangic_kg, lot.baslangic_m2), (Decimal("40"), Decimal("8.5")))
        self.assertEqual(lot.durum, "islemde")
        self.assertEqual(lot.siparis, self.siparis)
        self.assertEqual(sorted(lot.kaynak_listesi.split(", ")), sorted([self.ham.lot_no, self.ham2.lot_no]))
        self.assertEqual((self.ham.kalan_kg, self.ham2.kalan_m2), (Decimal("70"), Decimal("5.5")))
        self.siparis.refresh_from_db()
        self.assertEqual(self.siparis.durum, "uretimde")
        self.assertEqual([i.lot_no for i in self.ham2.aktif_isler()], [lot.lot_no])

    def test_ayni_lot_iki_kez_okutulursa_toplanir(self):
        islem = servisler.yeni_is_baslat(
            personel=self.ahmet, siparis=self.siparis, asama=self.asamalar[0],
            kaynaklar=[(self.ham, Decimal("5"), Decimal("1")), (self.ham, Decimal("5"), Decimal("1"))],
        )
        kaynak = islem.lot.kaynaklar.get()
        self.assertEqual((kaynak.kg, kaynak.m2), (Decimal("10"), Decimal("2")))

    def test_stoktan_fazla_alinamaz_ve_hicbir_sey_kaydedilmez(self):
        with self.assertRaises(ValidationError) as hata:
            servisler.yeni_is_baslat(
                personel=self.ahmet, siparis=self.siparis, asama=self.asamalar[0],
                kaynaklar=[(self.ham, Decimal("5"), Decimal("1")), (self.ham2, Decimal("41"), Decimal("1"))],
            )
        self.assertIn("stokta 40 kg", " ".join(hata.exception.messages))
        self.assertFalse(UretimLotu.objects.exists())
        self.assertFalse(LotKaynagi.objects.exists())

    def test_sevk_edilmis_siparise_is_acilamaz(self):
        self.siparis.durum = "sevk"
        self.siparis.save()
        with self.assertRaises(ValidationError):
            servisler.yeni_is_baslat(personel=self.ahmet, siparis=self.siparis, asama=self.asamalar[0],
                                     kaynaklar=[(self.ham, Decimal("1"), Decimal("1"))])

    def veri(self, **kw):
        v = {"personel": self.ahmet.pk, "pin": "1234", "siparis": self.siparis.pk, "asama": self.asamalar[0].pk,
             "makine": self.makine(self.asamalar[0]),
             "kaynak-TOTAL_FORMS": "4", "kaynak-INITIAL_FORMS": "0", "kaynak-MIN_NUM_FORMS": "0",
             "kaynak-MAX_NUM_FORMS": "10"}
        v.update(kw)
        return v

    def test_ekrandan_yeni_is(self):
        self.client.force_login(get_user_model().objects.create_user("tablet", password="x"))
        sayfa = self.client.get(reverse("yeni_is"), {"stok": self.ham.lot_no.lower()})
        self.assertContains(sayfa, f'value="{self.ham.lot_no}"')
        yanit = self.client.post(reverse("yeni_is"), self.veri(**{
            "kaynak-0-stok_no": self.ham.lot_no, "kaynak-0-kg": "20,5", "kaynak-0-m2": "4",
            "kaynak-1-stok_no": self.ham2.lot_no.lower(), "kaynak-1-m2": "2",
        }))
        self.assertRedirects(yanit, reverse("pano"))
        lot = UretimLotu.objects.get()
        self.assertEqual(lot.kaynaklar.count(), 2)
        self.assertEqual(lot.baslangic_m2, Decimal("6"))
        self.assertEqual(lot.islemler.get().personel, self.ahmet)

    def test_ekranda_hatalar(self):
        self.client.force_login(get_user_model().objects.create_user("tablet", password="x"))
        from .models import SistemAyari
        SistemAyari.yukle()
        SistemAyari.objects.update(stok_zorunlu=True)
        bos = self.client.post(reverse("yeni_is"), self.veri())
        self.assertContains(bos, "En az bir stok lotundan malzeme girin")
        yok = self.client.post(reverse("yeni_is"), self.veri(**{"kaynak-0-stok_no": "HD-1999-0001", "kaynak-0-m2": "1"}))
        self.assertContains(yok, "stok lotu bulunamadı")
        miktarsiz = self.client.post(reverse("yeni_is"), self.veri(**{"kaynak-0-stok_no": self.ham.lot_no}))
        self.assertContains(miktarsiz, "Alınan miktarı girin")
        fazla = self.client.post(reverse("yeni_is"), self.veri(**{"kaynak-0-stok_no": self.ham.lot_no, "kaynak-0-m2": "999"}))
        self.assertContains(fazla, "stokta")
        pin = self.client.post(reverse("yeni_is"), self.veri(pin="0000", **{"kaynak-0-stok_no": self.ham.lot_no, "kaynak-0-m2": "1"}))
        self.assertContains(pin, "PIN hatalı")
        self.assertFalse(UretimLotu.objects.exists())

    def test_stok_bilgi_ve_stok_sayfasi(self):
        self.client.force_login(get_user_model().objects.create_user("tablet", password="x"))
        bilgi = self.client.get(reverse("stok_bilgi", args=[self.ham2.lot_no])).json()
        self.assertEqual((bilgi["kalan_kg"], bilgi["kalan_m2"]), ("40.00", "8.00"))
        self.assertEqual(self.client.get(reverse("stok_bilgi", args=["YOK"])).status_code, 404)
        islem = servisler.yeni_is_baslat(personel=self.ahmet, siparis=self.siparis, asama=self.asamalar[0],
                                         kaynaklar=[(self.ham2, Decimal("10"), Decimal("2"))])
        sayfa = self.client.get(reverse("stok_detay", args=[self.ham2.pk]))
        self.assertContains(sayfa, islem.lot.lot_no)
        self.assertContains(sayfa, reverse("islem_bitir", args=[islem.pk]))
        self.assertContains(sayfa, "Bu lottan yeni iş başlat")
        self.assertContains(self.client.get(reverse("stok_listesi")), self.ham2.lot_no)

    def test_stok_girisi_formu_yeni_tedarikciyle(self):
        self.client.force_login(get_user_model().objects.create_superuser("y", password="x"))
        yanit = self.client.post(reverse("stok_yeni"), {
            "yeni_tedarikci": "Ege Deri", "tarih": "2026-10-20", "deri_turu": self.ham.deri_turu.pk, "kalite": "A",
            "kg": "480,5", "giris_birimi": "m2", "giris_miktari": "82",
        })
        stok = HamDeriGirisi.objects.get(tedarikci__ad="Ege Deri")
        self.assertRedirects(yanit, reverse("stok_detay", args=[stok.pk]))
        self.assertEqual((stok.kg, stok.m2), (Decimal("480.50"), Decimal("82.00")))
        self.assertTrue(stok.lot_no.startswith("BNN-"))


class RolMenuTesti(TestCase):
    def test_ofis_ve_tablet_menuleri_ayrik(self):
        from django.contrib.auth.models import Permission

        User = get_user_model()
        tablet = User.objects.create_user("tablet", password="x")
        ofis = User.objects.create_user("ofis", password="x", is_staff=True)
        ofis.user_permissions.add(*Permission.objects.filter(content_type__app_label="uretim",
                                                              codename__in=["view_siparis", "add_siparis"]))
        self.client.force_login(tablet)
        pano = self.client.get(reverse("pano")).content.decode()
        self.assertIn(reverse("islem_merkezi"), pano)
        self.assertNotIn(reverse("siparis_listesi"), pano)
        self.assertNotIn(reverse("rapor"), pano)
        self.client.force_login(ofis)
        pano = self.client.get(reverse("pano")).content.decode()
        self.assertNotIn(reverse("islem_merkezi"), pano)
        self.assertNotIn(reverse("qr_tara"), pano)
        self.assertIn(reverse("siparis_listesi"), pano)
        self.assertIn(reverse("siparis_yeni"), pano)
        self.assertIn(reverse("rapor"), pano)


class EskiExcelSablonuTesti(TestCase):
    def test_eski_sayfa_ve_sutun_adlari_okunur(self):
        import io

        from openpyxl import Workbook

        from .excel_aktar import ice_aktar

        kitap = Workbook()
        ham = kitap.active
        ham.title = "Ham Deri"
        ham.append(["Lot No", "Tedarikçi", "Deri Türü", "Kg", "m²"])
        ham.append(["ESKI-1", "T", "Kuzu", 100, 20])
        lotlar = kitap.create_sheet("Üretim Lotları")
        lotlar.append(["Lot No", "Ham Deri Lot No", "Başlangıç kg", "Başlangıç m²"])
        lotlar.append(["UL-ESKI-9", "ESKI-1", 40, 8])
        tampon = io.BytesIO()
        kitap.save(tampon)
        tampon.seek(0)
        rapor = ice_aktar(tampon, kaydet=True)
        self.assertTrue(rapor.kaydedildi, rapor.hatalar)
        lot = UretimLotu.objects.get(lot_no="UL-ESKI-9")
        self.assertEqual(lot.kaynak_listesi, "ESKI-1")
        self.assertEqual(HamDeriGirisi.objects.get(lot_no="ESKI-1").kalan_m2, Decimal("12.00"))


class StokDuzeltmeVeMalzemeTesti(TemelVeri):
    def setUp(self):
        from .models import Malzeme

        self.krom = Malzeme.objects.create(ad="Krom tuzu", kategori="kimyasal", birim="kg", min_stok=Decimal("20"))

    def test_deri_fire_ve_sayim(self):
        servisler.deri_duzelt(ham_deri=self.ham, neden="fire", kg=Decimal("10"), m2=Decimal("2"))
        self.assertEqual((self.ham.kalan_kg, self.ham.kalan_m2), (Decimal("90"), Decimal("18")))
        servisler.deri_duzelt(ham_deri=self.ham, neden="sayim", kg=Decimal("85"), m2=Decimal("18"))
        self.assertEqual(self.ham.kalan_kg, Decimal("85"))
        with self.assertRaises(ValidationError):
            servisler.deri_duzelt(ham_deri=self.ham, neden="fire", kg=Decimal("86"), m2=Decimal("0"))
        with self.assertRaises(ValidationError):
            servisler.deri_duzelt(ham_deri=self.ham, neden="sayim", kg=Decimal("85"), m2=Decimal("18"))
        # Yeni iş, düzeltilmiş stoğu aşamaz
        with self.assertRaises(ValidationError):
            servisler.yeni_is_baslat(personel=self.ahmet, siparis=self.siparis, asama=self.asamalar[0],
                                     kaynaklar=[(self.ham, Decimal("86"), Decimal("1"))])

    def test_malzeme_giris_kullanim_duzeltme_ve_uyari(self):
        servisler.malzeme_giris(malzeme=self.krom, miktar=Decimal("50"))
        lot = self.yeni_lot()
        islem = servisler.islem_baslat(lot=lot, asama=self.asamalar[2], personel=self.ahmet)
        servisler.islem_bitir(islem=islem, personel=self.ahmet, cikis_kg=Decimal("50"), cikis_m2=Decimal("10"),
                              malzemeler=[(self.krom, Decimal("32.5"))])
        self.assertEqual(self.krom.stok, Decimal("17.5"))
        self.assertTrue(self.krom.azaldi_mi)
        kullanim = self.krom.hareketler.get(tur="kullanim")
        self.assertEqual((kullanim.islem, kullanim.personel), (islem, self.ahmet))
        servisler.malzeme_duzelt(malzeme=self.krom, neden="sayim", miktar=Decimal("15"))
        self.assertEqual(self.krom.stok, Decimal("15"))
        servisler.malzeme_duzelt(malzeme=self.krom, neden="fire", miktar=Decimal("5"))
        self.assertEqual(self.krom.stok, Decimal("10"))
        from . import uyarilar
        self.assertIn("Krom tuzu", [u.ad for u in uyarilar.azalan_stoklar()])

    def test_deri_turu_toplam_ozeti_ve_azalma(self):
        from . import uyarilar
        tur = self.ham.deri_turu
        tur.min_kg = Decimal("80")
        tur.save()
        self.assertNotIn("Kuzu", [u.ad for u in uyarilar.azalan_stoklar()])
        self.yeni_lot(baslangic_kg=Decimal("30"), baslangic_m2=Decimal("5"))
        ozet = uyarilar.deri_ozeti()[tur.pk]
        self.assertEqual((ozet["kalan_kg"], ozet["kalan_m2"]), (Decimal("70"), Decimal("15")))
        self.assertIn("Kuzu", [u.ad for u in uyarilar.azalan_stoklar()])

    def test_bitir_ekraninda_malzeme(self):
        servisler.malzeme_giris(malzeme=self.krom, miktar=Decimal("50"))
        self.client.force_login(get_user_model().objects.create_user("tablet", password="x"))
        lot = self.yeni_lot()
        islem = servisler.islem_baslat(lot=lot, asama=self.asamalar[0], personel=self.ahmet)
        veri = {"personel": self.ahmet.pk, "pin": "1234", "cikis_kg": "49", "cikis_m2": "9,5",
                "malzeme-TOTAL_FORMS": "3", "malzeme-INITIAL_FORMS": "0",
                "malzeme-0-malzeme": self.krom.pk, "malzeme-0-miktar": "2,5"}
        eksik = self.client.post(reverse("islem_bitir", args=[islem.pk]), {**veri, "malzeme-0-miktar": ""})
        self.assertContains(eksik, "Kullanılan miktarı girin")
        yanit = self.client.post(reverse("islem_bitir", args=[islem.pk]) + "?geri=/istasyon/1/", veri)
        self.assertRedirects(yanit, "/istasyon/1/", fetch_redirect_response=False)
        self.assertEqual(self.krom.stok, Decimal("47.5"))

    def test_disari_geri_adresi_yok_sayilir(self):
        self.client.force_login(get_user_model().objects.create_user("tablet", password="x"))
        lot = self.yeni_lot()
        islem = servisler.islem_baslat(lot=lot, asama=self.asamalar[0], personel=self.ahmet)
        yanit = self.client.post(reverse("islem_bitir", args=[islem.pk]) + "?geri=https://kotu.example/",
                                 {"personel": self.ahmet.pk, "pin": "1234", "cikis_kg": "1", "cikis_m2": "1"})
        self.assertRedirects(yanit, reverse("pano"))

    def test_malzeme_ekranlari(self):
        self.client.force_login(get_user_model().objects.create_superuser("y", password="x"))
        yanit = self.client.post(reverse("malzeme_yeni"), {"ad": "Naylon iplik", "kategori": "iplik", "birim": "makara",
                                                           "min_stok": "10"})
        from .models import Malzeme
        iplik = Malzeme.objects.get(ad="Naylon iplik")
        self.assertRedirects(yanit, f"{reverse('malzeme_giris')}?malzeme={iplik.pk}")
        self.client.post(reverse("malzeme_giris"), {"malzeme": iplik.pk, "miktar": "24"})
        self.assertEqual(iplik.stok, Decimal("24"))
        self.client.post(reverse("malzeme_duzelt", args=[iplik.pk]), {"neden": "sayim", "miktar": "20"})
        self.assertEqual(iplik.stok, Decimal("20"))
        self.assertContains(self.client.get(reverse("malzeme_listesi")), "Naylon iplik")
        self.assertContains(self.client.get(reverse("malzeme_detay", args=[iplik.pk])), "Sayım farkı")
        yanit = self.client.post(reverse("deri_duzelt", args=[self.ham.pk]), {"neden": "fire", "kg": "5", "m2": "1"})
        self.assertRedirects(yanit, reverse("stok_detay", args=[self.ham.pk]))
        self.assertContains(self.client.get(reverse("stok_detay", args=[self.ham.pk])), "Fire / bozulma")
        # Tablet stok düzeltemez
        self.client.force_login(get_user_model().objects.create_user("tablet", password="x"))
        self.assertEqual(self.client.get(reverse("deri_duzelt", args=[self.ham.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("malzeme_giris")).status_code, 403)


class IstasyonUyariTesti(TemelVeri):
    def test_yeni_siparis_ilk_istasyona_duser(self):
        from . import uyarilar
        ilk, ikinci = self.asamalar[0], self.asamalar[1]
        self.assertEqual([k.siparis for k in uyarilar.gelenler(ilk) if k.tur == "siparis"], [self.siparis])
        self.assertEqual(uyarilar.gelenler(ikinci), [])
        # İş açılınca sipariş ilk istasyonun listesinden kalkar
        servisler.yeni_is_baslat(personel=self.ahmet, siparis=self.siparis, asama=ilk,
                                 kaynaklar=[(self.ham, Decimal("5"), Decimal("1"))])
        self.assertEqual(uyarilar.gelenler(ilk), [])

    def test_asama_bitince_siradaki_istasyona_duser(self):
        from . import uyarilar
        lot = self.yeni_lot()
        islem = servisler.islem_baslat(lot=lot, asama=self.asamalar[0], personel=self.ahmet)
        self.assertEqual([k.lot for k in uyarilar.calisilanlar(self.asamalar[0])], [lot])
        servisler.islem_bitir(islem=islem, personel=self.ahmet, cikis_kg=Decimal("1"), cikis_m2=Decimal("1"))
        self.assertEqual([k.lot for k in uyarilar.gelenler(self.asamalar[1])], [lot])
        self.assertEqual(uyarilar.calisilanlar(self.asamalar[0]), [])

    def test_calisma_ve_bekleme_sure_asimi(self):
        from . import uyarilar
        ilk, ikinci = self.asamalar[0], self.asamalar[1]
        ilk.azami_sure_saat = Decimal("2")
        ilk.save()
        ikinci.azami_bekleme_saat = Decimal("4")
        ikinci.save()
        lot = self.yeni_lot()
        islem = servisler.islem_baslat(lot=lot, asama=ilk, personel=self.ahmet)
        IslemKaydi.objects.filter(pk=islem.pk).update(baslangic=timezone.now() - timedelta(hours=3))
        kalem = uyarilar.calisilanlar(ilk)[0]
        self.assertTrue(kalem.gecikti)
        self.assertEqual(kalem.asim_metni, "1 sa 0 dk")
        islem.refresh_from_db()
        servisler.islem_bitir(islem=islem, personel=self.ahmet, cikis_kg=Decimal("1"), cikis_m2=Decimal("1"))
        self.assertFalse(uyarilar.gelenler(ikinci)[0].gecikti)
        IslemKaydi.objects.filter(pk=islem.pk).update(bitis=timezone.now() - timedelta(hours=5))
        self.assertTrue(uyarilar.gelenler(ikinci)[0].gecikti)
        self.assertEqual(len(uyarilar.gecikmeler()), 1)

    def test_istasyon_ekranlari(self):
        self.client.force_login(get_user_model().objects.create_user("tablet", password="x"))
        ilk = self.asamalar[0]
        secim = self.client.get(reverse("istasyon_secimi"))
        self.assertContains(secim, ilk.ad)
        self.assertContains(secim, "1</b> iş bekliyor")
        ekran = self.client.get(reverse("istasyon_ekrani", args=[ilk.pk]))
        self.assertContains(ekran, "Yeni sipariş")
        self.assertContains(ekran, f"?siparis={self.siparis.pk}&amp;asama={ilk.pk}&amp;geri=/istasyon/{ilk.pk}/")
        parca = self.client.get(reverse("istasyon_parca", args=[ilk.pk]))
        self.assertContains(parca, f's{self.siparis.pk}')
        self.assertNotContains(parca, "<html")
        self.assertEqual(self.client.get(reverse("istasyon_ekrani", args=[9999])).status_code, 404)

    def test_panoda_gecikme_karti(self):
        ilk = self.asamalar[0]
        ilk.azami_bekleme_saat = Decimal("1")
        ilk.save()
        Siparis.objects.filter(pk=self.siparis.pk).update(olusturma=timezone.now() - timedelta(hours=2))
        self.client.force_login(get_user_model().objects.create_superuser("y", password="x"))
        pano = self.client.get(reverse("pano"))
        self.assertContains(pano, "Süre sınırını aşan işler (1)")
        self.assertContains(pano, "bekleme 1 sa 0 dk aştı")


class MalzemeEtiketiTesti(TemelVeri):
    def setUp(self):
        from .models import Malzeme

        self.krom = Malzeme.objects.create(ad="Krom tuzu", kategori="kimyasal", birim="kg")
        self.client.force_login(get_user_model().objects.create_user("tablet", password="x"))

    def test_malzemeye_otomatik_kod_ve_etiket(self):
        from .models import Malzeme

        self.assertEqual(self.krom.kod, "MZ-0001")
        self.assertEqual(Malzeme.objects.create(ad="İplik").kod, "MZ-0002")
        yanit = self.client.get(reverse("etiketler"), {"malzeme": self.krom.pk, "kopya": "3"})
        self.assertContains(yanit, "MZ-0001", count=6)  # her sırada 2 etiket (etiket yazıcısı: kart + yedek)
        self.assertContains(yanit, "Krom tuzu", count=6)
        from django.test import RequestFactory

        from .qr import lot_adresi
        self.assertEqual(lot_adresi(RequestFactory().get("/"), self.krom), "http://testserver/q/MZ-0001/")
        # Malzeme etiketi istenince deri lotları basılmaz
        self.assertNotContains(yanit, self.ham.lot_no)
        self.assertEqual(self.client.get(reverse("etiketler"), {"malzeme": self.krom.pk, "kopya": "999"})
                         .content.decode().count('class="etiket-no"'), 100)

    def test_malzeme_etiketi_okutulunca_malzeme_sayfasi(self):
        self.assertRedirects(self.client.get(reverse("qr_yonlendir", args=["mz-0001"])),
                             reverse("malzeme_detay", args=[self.krom.pk]))
        self.assertRedirects(self.client.get(reverse("qr_tara"), {"lot_no": "MZ-0001"}),
                             reverse("qr_yonlendir", args=["MZ-0001"]), fetch_redirect_response=False)

    def test_bitir_ekraninda_malzeme_kodlari(self):
        lot = self.yeni_lot()
        islem = servisler.islem_baslat(lot=lot, asama=self.asamalar[0], personel=self.ahmet)
        sayfa = self.client.get(reverse("islem_bitir", args=[islem.pk]))
        self.assertContains(sayfa, f'"MZ-0001": {self.krom.pk}')
        self.assertContains(sayfa, "malzeme-tara")


class HaliTuruRotaTesti(TemelVeri):
    """Halı türüne göre istasyon sırası, alternatif istasyonlar (Biye / Lanfel) ve makine seçimi."""

    def ist(self, ad):
        return Asama.objects.get(ad=ad)

    def siparis_ac(self, tur_adi):
        return Siparis.objects.create(
            musteri=self.siparis.musteri, urun="Halı", hali_turu=HaliTuru.objects.get(ad=tur_adi),
            teslim_tarihi=timezone.localdate() + timedelta(days=5),
        )

    def asamayi_yap(self, lot, asama):
        islem = servisler.islem_baslat(lot=lot, asama=asama, personel=self.ahmet,
                                       makine=asama.makineler.first())
        servisler.islem_bitir(islem=islem, personel=self.ahmet, cikis_kg=lot.mevcut_kg, cikis_m2=lot.mevcut_m2)
        lot.refresh_from_db()
        return islem

    def test_istasyonlar_ve_makineler_yuklendi(self):
        self.assertEqual([a.ad for a in Asama.objects.filter(aktif=True)],
                         ["Lazer kesim 1", "Lazer kesim 2", "Nakış", "Kaplama", "Zig-zag", "Biye", "Lanfel", "Kenar dikişi",
                          "Dizilim", "Pres", "Kesim ve dikim", "Kaplama ve çakım"])  # 2026-12-22: SPC için Dizilim + Pres
        self.assertEqual(self.ist("Zig-zag").makineler.count(), 2)
        self.assertEqual([m.ad for m in self.ist("Lazer kesim 1").makineler.all()], ["Lazer 1"])
        self.assertEqual([m.ad for m in self.ist("Lazer kesim 2").makineler.all()], ["Lazer 2"])
        self.assertEqual(HaliTuru.objects.get(ad="Nakışlı halı").rota_metni(),
                         "Nakış → Lazer kesim 1 / Lazer kesim 2 → Zig-zag → Biye / Lanfel")

    def test_lazerli_hali_biye_ya_da_lanfel_ile_biter(self):
        sp = self.siparis_ac("Lazerli halı")
        self.assertEqual(sp.ilk_asamalar(), [self.ist("Lazer kesim 1"), self.ist("Lazer kesim 2")])
        lot = self.yeni_lot(siparis=sp)
        self.asamayi_yap(lot, self.ist("Lazer kesim 1"))
        self.assertEqual(lot.siradaki_asamalar, [self.ist("Zig-zag")])
        self.asamayi_yap(lot, self.ist("Zig-zag"))
        self.assertEqual(lot.durum, "bekliyor")
        self.assertEqual(lot.siradaki_metni, "Biye / Lanfel")
        # İş iki istasyonun ekranına da düşer
        self.assertEqual([k.lot for k in uyarilar.gelenler(self.ist("Biye"))], [lot])
        self.assertEqual([k.lot for k in uyarilar.gelenler(self.ist("Lanfel"))], [lot])
        self.asamayi_yap(lot, self.ist("Lanfel"))
        self.assertEqual(lot.durum, "tamamlandi")
        self.assertEqual(uyarilar.gelenler(self.ist("Biye")), [])

    def test_nakisli_hali_nakistan_baslar(self):
        sp = self.siparis_ac("Nakışlı halı")
        self.assertIn(sp, [k.siparis for k in uyarilar.gelenler(self.ist("Nakış")) if k.tur == "siparis"])
        self.assertNotIn(sp, [k.siparis for k in uyarilar.gelenler(self.ist("Lazer kesim 1"))])
        lot = self.yeni_lot(siparis=sp)
        self.asamayi_yap(lot, self.ist("Nakış"))
        self.assertEqual(lot.siradaki_asamalar, [self.ist("Lazer kesim 1"), self.ist("Lazer kesim 2")])

    def test_pelus_hali_biye_ya_da_kenar_dikisiyle_biter(self):
        sp = self.siparis_ac("Peluş halı")
        # 2026-12-25 (kullanıcı): Lazer → Kaplama → Zig-zag → Biye / Kenar dikişi
        self.assertEqual(sp.ilk_asamalar(), [self.ist("Lazer kesim 1"), self.ist("Lazer kesim 2")])
        lot = self.yeni_lot(siparis=sp)
        self.asamayi_yap(lot, self.ist("Lazer kesim 1"))
        self.assertEqual(lot.siradaki_asamalar, [self.ist("Kaplama")])
        self.assertTrue(servisler.hizli_bitirilir_mi(lot, self.ist("Kaplama")))  # malzeme lazerde girildi
        self.asamayi_yap(lot, self.ist("Kaplama"))
        self.assertEqual(lot.siradaki_metni, "Zig-zag")
        self.asamayi_yap(lot, self.ist("Zig-zag"))
        self.assertEqual(lot.siradaki_metni, "Biye / Kenar dikişi")
        self.asamayi_yap(lot, self.ist("Kenar dikişi"))
        self.assertEqual(lot.durum, "tamamlandi")

    def test_pelus_rotasi_degisince_baslamis_isler(self):
        """Yeni sıraya geçişte: Kaplama'sı bitmiş iş lazeri atlamaz, ikisi bitmiş iş Kaplama'ya dönmez, başlamamış iş yeni
        sırayla gider."""
        import importlib

        from django.apps import apps
        from .models import RotaAdimi, UretimLotu
        pelus, kaplama, lazer = HaliTuru.objects.get(ad="Peluş halı"), self.ist("Kaplama"), self.ist("Lazer kesim 1")
        RotaAdimi.objects.filter(hali_turu=pelus, asama=kaplama).update(sira=1)
        RotaAdimi.objects.filter(hali_turu=pelus, asama__ad__startswith="Lazer").update(sira=2)
        bas, orta, yok = (self.yeni_lot(siparis=self.siparis_ac("Peluş halı")) for _ in range(3))
        self.asamayi_yap(bas, kaplama)
        self.asamayi_yap(orta, kaplama)
        self.asamayi_yap(orta, lazer)
        importlib.import_module("uretim.migrations.0085_pelus_rotasi").yukle(apps, None)
        bas, orta, yok = (UretimLotu.objects.get(pk=l.pk) for l in (bas, orta, yok))
        self.assertEqual(bas.siradaki_asamalar[0], lazer)
        self.assertEqual(orta.siradaki_metni, "Zig-zag")
        self.assertEqual((yok.siradaki_asamalar[0], yok.ozel_rota), (lazer, None))
        self.assertIn(bas, [k.lot for k in uyarilar.gelenler(lazer)])
        self.assertNotIn(orta, [k.lot for k in uyarilar.gelenler(kaplama)])
        self.asamayi_yap(yok, lazer)
        self.assertEqual(yok.siradaki_metni, "Kaplama")

    def test_suni_deri_hali_lazerden_baslar(self):
        sp = self.siparis_ac("Suni deri halı")
        self.assertEqual(sp.ilk_asamalar(), [self.ist("Lazer kesim 1"), self.ist("Lazer kesim 2")])
        lot = self.yeni_lot(siparis=sp)
        self.asamayi_yap(lot, self.ist("Lazer kesim 2"))
        self.assertEqual(lot.siradaki_metni, "Zig-zag")
        self.asamayi_yap(lot, self.ist("Zig-zag"))
        self.assertEqual(lot.siradaki_metni, "Biye / Kenar dikişi")
        self.asamayi_yap(lot, self.ist("Biye"))
        self.assertEqual(lot.durum, "tamamlandi")

    def test_makine_baska_istasyonun_olamaz(self):
        lot = self.yeni_lot(siparis=self.siparis_ac("Peluş halı"))
        lazer = self.ist("Lazer kesim 1")
        with self.assertRaises(ValidationError):
            servisler.islem_baslat(lot=lot, asama=lazer, personel=self.ahmet,
                                   makine=self.ist("Zig-zag").makineler.first())

    def test_ekranda_makine_zorunlu_ve_ilk_istasyon_otomatik(self):
        sp = self.siparis_ac("Lazerli halı")
        self.client.force_login(get_user_model().objects.create_user("tablet2", password="x"))
        v = {"personel": self.ahmet.pk, "pin": "1234", "siparis": sp.pk, "asama": "",
             "kaynak-TOTAL_FORMS": 1, "kaynak-INITIAL_FORMS": 0,
             "kaynak-0-stok_no": self.ham.lot_no, "kaynak-0-kg": "10", "kaynak-0-m2": "2"}
        self.assertContains(self.client.post(reverse("yeni_is"), v), "hangi makinede çalıştığınızı seçin")
        lazer2 = Makine.objects.get(ad="Lazer 2")
        self.assertRedirects(self.client.post(reverse("yeni_is"), {**v, "makine": lazer2.pk}), reverse("pano"))
        islem = IslemKaydi.objects.get(lot__siparis=sp)
        self.assertEqual((islem.asama.ad, islem.makine), ("Lazer kesim 2", lazer2))

    def test_makine_raporu(self):
        lot = self.yeni_lot(siparis=self.siparis_ac("Peluş halı"))
        self.asamayi_yap(lot, self.ist("Lazer kesim 1"))
        bugun = timezone.localdate()
        satirlar = raporlar.makine_ozeti(bugun, bugun)
        self.assertEqual([(s["makine__ad"], s["islem_sayisi"]) for s in satirlar], [("Lazer 1", 1)])


class StokBirimiVeBeklemeTesti(TemelVeri):
    def stok_gir(self, **alanlar):
        kullanici, _ = get_user_model().objects.get_or_create(username="ofis9", is_staff=True, is_superuser=True)
        self.client.force_login(kullanici)
        veri = {"tedarikci": Tedarikci.objects.first().pk, "tarih": "2026-10-26",
                "deri_turu": DeriTuru.objects.get(ad="Kuzu").pk, "kalite": "A", **alanlar}
        return self.client.post(reverse("stok_yeni"), veri)

    def test_ayak_girisi_m2ye_cevrilir(self):
        self.stok_gir(giris_birimi="ayak", giris_miktari="1000")
        h = HamDeriGirisi.objects.latest("pk")
        self.assertEqual((h.m2, h.kg, h.giris_metni), (Decimal("92.90"), Decimal("0"), "1000 ayak (ft²)"))

    def test_metretul_girisi_en_ile_m2ye_cevrilir(self):
        self.assertContains(self.stok_gir(giris_birimi="mtul", giris_miktari="50"), "Enini (cm) yazın")
        self.stok_gir(giris_birimi="mtul", giris_miktari="50", en_cm="140")
        h = HamDeriGirisi.objects.latest("pk")
        self.assertEqual((h.m2, h.giris_metni), (Decimal("70.00"), "140 cm × 50 m"))
        # Plaka: en × boy cm × adet
        self.stok_gir(giris_birimi="plaka", giris_miktari="150", en_cm="100", adet="3")
        h = HamDeriGirisi.objects.latest("pk")
        self.assertEqual(h.m2, Decimal("4.50"))

    def test_istasyonlar_arasi_bekleme_ve_personel_istasyon(self):
        lazer, zigzag = Asama.objects.get(ad="Lazer kesim 1"), Asama.objects.get(ad="Zig-zag")
        lot = self.yeni_lot()
        i1 = servisler.islem_baslat(lot=lot, asama=lazer, personel=self.ahmet, makine=lazer.makineler.first())
        servisler.islem_bitir(islem=i1, personel=self.ahmet, cikis_kg=lot.baslangic_kg, cikis_m2=lot.baslangic_m2)
        i2 = servisler.islem_baslat(lot=lot, asama=zigzag, personel=self.ayse, makine=zigzag.makineler.first())
        # Lazer 1 saat önce bitmiş, Zig-zag şimdi başlamış gibi
        IslemKaydi.objects.filter(pk=i1.pk).update(bitis=i2.baslangic - timedelta(hours=1, minutes=30))
        bugun = timezone.localdate()
        satir = raporlar.bekleme_ozeti(bugun, bugun)[0]
        self.assertEqual((satir["gecis"], satir["sayi"]), ("Lazer kesim 1 → Zig-zag", 1))
        self.assertEqual(round(satir["ortalama"].total_seconds() / 60), 90)
        self.assertEqual([(s["personel__ad_soyad"], s["asama__ad"]) for s in raporlar.personel_istasyon_ozeti(bugun, bugun)],
                         [("Ahmet", "Lazer kesim 1")])
        self.client.force_login(get_user_model().objects.create_superuser("ofis8", password="x"))
        self.assertContains(self.client.get(reverse("lot_detay", args=[lot.pk])), "1 sa 30 dk")
        self.assertContains(self.client.get(reverse("rapor")), "Lazer kesim 1 → Zig-zag")

    def test_excelden_ayak_girisi(self):
        from io import BytesIO

        from .excel_aktar import ice_aktar, sablon_olustur

        kitap = sablon_olustur()
        ws = kitap["Stok Lotları"]
        basliklar = [h.value for h in ws[1]]
        satir = {"Tedarikçi": "T", "Deri Türü": "Kuzu", "Giriş Birimi": "Ayak", "Giriş Miktarı": 500}
        ws.append([satir.get(b) for b in basliklar])
        dosya = BytesIO()
        kitap.save(dosya)
        dosya.seek(0)
        rapor = ice_aktar(dosya, kaydet=True)
        self.assertEqual(rapor.hatalar, [])
        h = HamDeriGirisi.objects.latest("pk")
        self.assertEqual((h.giris_birimi, h.m2), ("ayak", Decimal("46.45")))


class TabletGirisTesti(TestCase):
    def test_giris_istasyon_ve_cikis_kaydedilir(self):
        from .models import OturumKaydi

        User = get_user_model()
        User.objects.create_user("lazer-tablet", password="gizli12345")
        ofis = User.objects.create_superuser("patron", password="x")
        android = {"HTTP_USER_AGENT": "Mozilla/5.0 (Linux; Android 13) Chrome/120 Mobile"}
        self.client.post(reverse("login"), {"username": "lazer-tablet", "password": "gizli12345"}, **android)
        lazer = Asama.objects.get(ad="Lazer kesim 1")
        self.client.get(reverse("istasyon_ekrani", args=[lazer.pk]), **android)
        self.client.get(reverse("istasyon_ekrani", args=[lazer.pk]), **android)  # yenileme: tekrar yazılmaz
        self.client.get(reverse("istasyon_parca", args=[lazer.pk]), **android)
        self.client.post(reverse("logout"), **android)
        self.assertEqual(list(OturumKaydi.objects.order_by("zaman", "pk").values_list("tur", "asama__ad", "cihaz")),
                         [("giris", None, "Android · Chrome"), ("istasyon", "Lazer kesim 1", "Android · Chrome"),
                          ("cikis", None, "Android · Chrome")])
        self.client.force_login(ofis)
        sayfa = self.client.get(reverse("tablet_girisleri"))
        self.assertContains(sayfa, "lazer-tablet")
        self.assertContains(sayfa, "İstasyon ekranını açtı")
        # Tablet hesabı bu sayfayı göremez
        self.client.force_login(User.objects.get(username="lazer-tablet"))
        self.assertEqual(self.client.get(reverse("tablet_girisleri")).status_code, 403)


class DenemeKayitlariTemizlikTesti(TemelVeri):
    def test_kayitlar_silinir_tanimlar_kalir(self):
        import shutil
        import tempfile
        from unittest import mock

        lot = self.yeni_lot(siparis=self.siparis)
        servisler.islem_baslat(lot=lot, asama=self.asamalar[0], personel=self.ahmet)
        klasor = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, klasor)
        yonetici = get_user_model().objects.create_superuser("yon", password="x")
        self.client.force_login(yonetici)
        self.assertContains(self.client.get(reverse("test_verilerini_sil")), "Kalıcı olarak sil")
        with mock.patch("uretim.temizlik.yedek_al") as yedek, mock.patch("uretim.temizlik._yedek_yolu",
                                                                       return_value=klasor / "y.sqlite3"):
            yedek.return_value = klasor / "y.sqlite3"
            # Onay yazılmazsa hiçbir şey silinmez
            self.client.post(reverse("test_verilerini_sil"), {"onay": "evet"})
            self.assertTrue(UretimLotu.objects.exists())
            self.client.post(reverse("test_verilerini_sil"), {"onay": "sil", "musteri": "on"})
            yedek.assert_called_once()
        self.assertFalse(UretimLotu.objects.exists() or IslemKaydi.objects.exists() or Siparis.objects.exists()
                         or HamDeriGirisi.objects.exists() or Musteri.objects.exists())
        self.assertTrue(Personel.objects.exists() and Tedarikci.objects.exists() and Asama.objects.exists())
        # Tablet hesabı sayfaya giremez
        self.client.force_login(get_user_model().objects.create_user("tab", password="x"))
        self.assertNotEqual(self.client.get(reverse("test_verilerini_sil")).status_code, 200)


class MarkaVeIstasyonSayfasiTesti(TestCase):
    def test_istasyon_listesi_lazerle_baslar_ve_logo_alani(self):
        self.client.force_login(get_user_model().objects.create_user("t", password="x"))
        sayfa = self.client.get(reverse("istasyon_secimi"))
        self.assertEqual(Asama.objects.filter(aktif=True).first().ad, "Lazer kesim 1")
        self.assertNotContains(sayfa, "location.replace")
        self.assertContains(sayfa, "BIENNA FUR")


class CsrfHatasiTesti(TestCase):
    def test_eski_giris_formu_yeniden_sorulur(self):
        from django.test import Client

        istemci = Client(enforce_csrf_checks=True)
        get_user_model().objects.create_user("lazer-tablet", password="gizli12345")
        yanit = istemci.post(reverse("login"), {"username": "lazer-tablet", "password": "gizli12345"}, follow=True)
        self.assertContains(yanit, "tekrar girin")
        # Yenilenen formla giriş çalışır
        yanit = istemci.post(reverse("login"), {"username": "lazer-tablet", "password": "gizli12345",
                                                "csrfmiddlewaretoken": yanit.context["csrf_token"]})
        self.assertEqual(yanit.status_code, 302)

    def test_diger_sayfalarda_anlasilir_mesaj(self):
        from django.test import Client

        istemci = Client(enforce_csrf_checks=True)
        istemci.force_login(get_user_model().objects.create_user("t", password="x"))
        yanit = istemci.post(reverse("islem_baslat"), {})
        self.assertEqual(yanit.status_code, 403)
        self.assertContains(yanit, "Sayfa eskimiş", status_code=403)


class HesapYonetimiTesti(TestCase):
    def test_hesap_turu_secilerek_acilir(self):
        User = get_user_model()
        yonetici = User.objects.create_superuser("patron2", password="x")
        self.client.force_login(yonetici)
        self.client.post(reverse("hesap_yeni"), {"kullanici_adi": "lazer1-tablet", "tur": "tablet",
                                                 "sifre": "gizli123", "sifre_tekrar": "gizli123", "aktif": "on"})
        self.client.post(reverse("hesap_yeni"), {"kullanici_adi": "ofis-ayse", "tur": "ofis",
                                                 "sifre": "gizli123", "sifre_tekrar": "gizli123", "aktif": "on"})
        tablet, ofis = User.objects.get(username="lazer1-tablet"), User.objects.get(username="ofis-ayse")
        self.assertFalse(tablet.is_staff or tablet.is_superuser)
        self.assertTrue(ofis.is_staff and not ofis.is_superuser)
        self.assertTrue(ofis.has_perm("uretim.add_siparis") and ofis.has_perm("uretim.add_hamderigirisi"))
        self.assertFalse(tablet.has_perm("uretim.add_siparis"))
        self.assertContains(self.client.get(reverse("hesap_listesi")), "ofis-ayse")
        # Şifre boş bırakılarak tür değiştirilebilir; şifre değişmez
        self.client.post(reverse("hesap_duzenle", args=[ofis.pk]), {"kullanici_adi": "ofis-ayse", "tur": "tablet",
                                                                    "aktif": "on"})
        ofis = User.objects.get(pk=ofis.pk)  # yetki önbelleği tazelensin
        self.assertFalse(ofis.is_staff or ofis.has_perm("uretim.add_siparis"))
        self.assertTrue(ofis.check_password("gizli123"))
        # Yönetici kendini kilitleyemez
        self.client.post(reverse("hesap_duzenle", args=[yonetici.pk]), {"kullanici_adi": "patron2", "tur": "tablet"})
        yonetici.refresh_from_db()
        self.assertTrue(yonetici.is_superuser and yonetici.is_active)
        # Ofis hesabı bu sayfaya giremez
        self.client.force_login(User.objects.create_user("o2", password="x", is_staff=True))
        self.assertNotEqual(self.client.get(reverse("hesap_listesi")).status_code, 200)


class HesapIstasyonuTesti(TestCase):
    def test_tablet_hesabi_istasyonuna_gider(self):
        User = get_user_model()
        self.client.force_login(User.objects.create_superuser("patron3", password="x"))
        lazer2 = Asama.objects.get(ad="Lazer kesim 2")
        self.client.post(reverse("hesap_yeni"), {"kullanici_adi": "lazer2-tablet", "tur": "tablet",
                                                 "istasyon": lazer2.pk, "sifre": "gizli123",
                                                 "sifre_tekrar": "gizli123", "aktif": "on"})
        self.assertContains(self.client.get(reverse("hesap_listesi")), "Lazer kesim 2")
        self.client.logout()
        yanit = self.client.post(reverse("login"), {"username": "lazer2-tablet", "password": "gizli123"})
        self.assertRedirects(yanit, reverse("istasyon_ekrani", args=[lazer2.pk]))
        pano = self.client.get(reverse("pano"))
        self.assertContains(pano, "Lazer kesim 2 ekranı")
        # İstasyon listesi açık kalır (bir kişi birden çok istasyonda çalışabilir), üstte kendi istasyonunun kısayolu
        self.assertContains(self.client.get(reverse("istasyon_secimi")), "Lazer kesim 2 ekranını aç")
        lazer1 = Asama.objects.get(ad="Lazer kesim 1")
        self.assertEqual(self.client.get(reverse("istasyon_ekrani", args=[lazer1.pk])).status_code, 200)


class MalzemeEtiketiYanlisYerdeTesti(TemelVeri):
    def test_malzeme_etiketi_stok_lotu_yerine_okutulursa_aciklama(self):
        from .models import Malzeme

        m = Malzeme.objects.create(ad="Halı taban", birim="m2")
        self.client.force_login(get_user_model().objects.create_user("tb", password="x"))
        yanit = self.client.get(reverse("stok_bilgi", args=[m.kod]))
        self.assertEqual(yanit.json()["malzeme"], "Halı taban")
        v = {"personel": self.ahmet.pk, "pin": "1234", "siparis": self.siparis.pk, "asama": self.asamalar[0].pk,
             "makine": self.makine(self.asamalar[0]), "kaynak-TOTAL_FORMS": 1, "kaynak-INITIAL_FORMS": 0,
             "kaynak-0-stok_no": m.kod, "kaynak-0-m2": "5"}
        self.assertContains(self.client.post(reverse("yeni_is"), v), "bir malzeme etiketi (Halı taban)")


class PanoIstasyonSayilariTesti(TemelVeri):
    def test_panoda_istasyona_gelen_isler_gorunur(self):
        lazerli = HaliTuru.objects.get(ad="Lazerli halı")
        Siparis.objects.create(musteri=self.siparis.musteri, urun="X", hali_turu=lazerli,
                               teslim_tarihi=timezone.localdate() + timedelta(days=3))
        self.client.force_login(get_user_model().objects.create_user("pt", password="x"))
        sayfa = self.client.get(reverse("pano"))
        satir = next(a for a in sayfa.context["asamalar"] if a["asama"].ad == "Lazer kesim 1")
        # Temel verideki türsüz sipariş de genel sırada ilk istasyona (Lazer kesim 1) düşer
        self.assertEqual(satir["bekleyen"], 2)
        self.assertContains(sayfa, "2 bekliyor")


class GecisDonemiTesti(TemelVeri):
    def test_eski_stoktan_is_yalnizca_gecis_doneminde(self):
        from .models import SistemAyari

        kece = DeriTuru.objects.get_or_create(ad="Keçe")[0]
        yonetici = get_user_model().objects.create_superuser("gy", password="x")
        self.client.force_login(yonetici)
        lazer = Asama.objects.get(ad="Lazer kesim 1")
        v = {"personel": self.ahmet.pk, "pin": "1234", "siparis": self.siparis.pk, "asama": lazer.pk,
             "makine": self.makine(lazer), "eski_tur": kece.pk, "eski_m2": "12,5",
             "kaynak-TOTAL_FORMS": 1, "kaynak-INITIAL_FORMS": 0}
        # Kapalıyken eski stok alanı yok, iş açılmaz
        self.assertNotContains(self.client.get(reverse("yeni_is")), "Eski stoktan")
        SistemAyari.objects.update(stok_zorunlu=True)
        self.assertContains(self.client.post(reverse("yeni_is"), v), "En az bir stok lotundan")
        # Aç
        self.client.post(reverse("gecis_modu_degistir"))
        self.assertTrue(SistemAyari.yukle().gecis_modu)
        self.assertContains(self.client.get(reverse("pano")), "AÇIK")
        self.assertRedirects(self.client.post(reverse("yeni_is"), v), reverse("pano"))
        lot = UretimLotu.objects.latest("pk")
        self.assertEqual((lot.baslangic_m2, lot.kaynak_listesi), (Decimal("12.50"), "Eski stok (Keçe)"))
        self.assertEqual(self.ham.kalan_m2, Decimal("20"))  # etiketli stoktan düşülmedi
        # Kapat: servis de reddeder
        self.client.post(reverse("gecis_modu_degistir"))
        with self.assertRaises(ValidationError):
            servisler.yeni_is_baslat(personel=self.ahmet, siparis=self.siparis, kaynaklar=[], asama=lazer,
                                     eski_stok=(kece, None, Decimal("5")))


class FasonTesti(TemelVeri):
    def test_fasona_gonder_teslim_al_fire_ve_iz(self):
        from .hesaplar import ofis_grubu
        from .models import FasonIsi

        tur = {ad: DeriTuru.objects.get(ad=ad) for ad in ("Keçe", "Süet", "Rono")}
        lamine = DeriTuru.objects.get(ad="3'lü lamine (Keçe+Süet+Rono)")
        fasoncu = Tedarikci.objects.create(ad="Presçi")
        lotlar = {ad: HamDeriGirisi.objects.create(tedarikci=self.ham.tedarikci, deri_turu=t, kg=0, m2=Decimal("50"),
                                                   renk="Bej" if ad == "Rono" else "Gri",
                                                   model="Mermer" if ad == "Rono" else "")
                  for ad, t in tur.items()}
        ofis = get_user_model().objects.create_user("ofis", password="x", is_staff=True)
        ofis.groups.add(ofis_grubu())
        self.client.force_login(ofis)

        v = {"fasoncu": fasoncu.pk, "hedef_tur": lamine.pk, "kaynak-TOTAL_FORMS": 3, "kaynak-INITIAL_FORMS": 0}
        for i, ad in enumerate(("Keçe", "Süet", "Rono")):
            v[f"kaynak-{i}-stok_no"] = lotlar[ad].lot_no
            v[f"kaynak-{i}-m2"] = "10" if ad != "Rono" else "12"
        # Stokta olandan fazlası gönderilemez
        fazla = dict(v, **{"kaynak-0-m2": "60"})
        self.assertContains(self.client.post(reverse("fason_gonder"), fazla), "stokta")
        yanit = self.client.post(reverse("fason_gonder"), v)
        fason = FasonIsi.objects.get()
        self.assertRedirects(yanit, reverse("fason_detay", args=[fason.pk]))
        lotlar["Keçe"].refresh_from_db()
        self.assertEqual(lotlar["Keçe"].kalan_m2, Decimal("40"))
        self.assertEqual(fason.katman_m2, Decimal("10.67"))
        self.assertContains(self.client.get(reverse("fason_listesi")), fason.no)

        # Teslim al: renk/model rono katmanından gelir
        sayfa = self.client.get(reverse("fason_detay", args=[fason.pk]))
        self.assertContains(sayfa, 'value="Bej"')
        yanit = self.client.post(reverse("fason_detay", args=[fason.pk]), {"m2": "10", "renk": "Bej", "model": "Mermer"})
        fason.refresh_from_db()
        yeni = fason.gelen_lot
        self.assertRedirects(yanit, reverse("stok_detay", args=[yeni.pk]))
        self.assertEqual((yeni.deri_turu, yeni.tedarikci, yeni.m2, yeni.renk, yeni.model, fason.durum),
                         (lamine, fasoncu, Decimal("10"), "Bej", "Mermer", "teslim"))
        self.assertEqual(fason.fire_m2, Decimal("0.67"))
        detay = self.client.get(reverse("stok_detay", args=[yeni.pk]))
        self.assertContains(detay, fason.no)
        self.assertContains(detay, lotlar["Rono"].lot_no)
        # İkinci kez teslim alınamaz
        with self.assertRaises(ValidationError):
            servisler.fason_teslim_al(fason=fason, m2=Decimal("1"))

    def test_iptal_stogu_geri_verir(self):
        lamine = DeriTuru.objects.get(ad="Halı tabanı (Keçe+Süet)")
        fason = servisler.fasona_gonder(fasoncu=self.ham.tedarikci, hedef_tur=lamine,
                                        kaynaklar=[(self.ham, None, Decimal("5"))])
        self.assertEqual(self.ham.kalan_m2, Decimal("15"))
        servisler.fason_iptal(fason=fason)
        self.assertEqual(self.ham.kalan_m2, Decimal("20"))
        with self.assertRaises(ValidationError):
            servisler.fasona_gonder(fasoncu=self.ham.tedarikci, hedef_tur=self.ham.deri_turu,
                                    kaynaklar=[(self.ham, None, Decimal("5"))])


class KatalogTesti(TemelVeri):
    def test_katalog_ve_modelli_siparis(self):
        from .hesaplar import ofis_grubu
        from .models import KatalogModeli, LazerDeseni

        self.assertEqual(KatalogModeli.objects.count(), 248)  # 192 katalog + 10 fotoğraflı model + 20 (2026-12-15) + 26 (2026-12-29)
        self.assertEqual(LazerDeseni.objects.count(), 34)  # DB001–015 + LZ01–15 + FD01–04
        model = KatalogModeli.objects.get(kod="LTS-003")
        # Resimler yalnızca giriş yapanlara
        self.assertEqual(self.client.get(model.resim.url).status_code, 302)
        ofis = get_user_model().objects.create_user("ofis", password="x", is_staff=True)
        ofis.groups.add(ofis_grubu())
        self.client.force_login(ofis)
        self.assertEqual(self.client.get(model.resim.url).status_code, 200)
        self.assertContains(self.client.get(reverse("katalog"), {"ara": "lts-003"}), "LTS-003")
        self.assertContains(self.client.get(reverse("desenler")), "DB014")
        self.assertEqual(self.client.get(reverse("tasarim_desen_onizleme", args=["DB014"])).status_code, 200)
        self.assertEqual(self.client.get(reverse("tasarim_desen_onizleme", args=["YOK"])).status_code, 404)

        # Model kodu küçük harf / noktalı yazılabilir; halı türü seriden, ürün koddan gelir
        desen = LazerDeseni.objects.get(kod="DB003")
        yanit = self.client.post(reverse("siparis_yeni"), {
            "yeni_musteri": "Bayi", "model_kodu": "lts.-003", "lazer_deseni": desen.pk, "adet": 1,
            "teslim_tarihi": (timezone.localdate() + timedelta(days=5)).isoformat(),
        })
        sp = Siparis.objects.latest("pk")
        self.assertRedirects(yanit, reverse("siparis_detay", args=[sp.pk]))
        self.assertEqual((sp.katalog_modeli, sp.lazer_deseni, sp.hali_turu.ad, sp.urun),
                         (model, desen, "Lazerli halı", "LTS-003 Lazerli Toskana"))
        self.assertContains(self.client.get(reverse("siparis_detay", args=[sp.pk])), model.resim.url)
        lazer = Asama.objects.get(ad="Lazer kesim 1")
        self.assertContains(self.client.get(reverse("istasyon_ekrani", args=[lazer.pk])), model.resim.url)
        # Olmayan kod
        yanit = self.client.post(reverse("siparis_yeni"), {"yeni_musteri": "Bayi", "model_kodu": "XX-1", "adet": 1,
                                                          "teslim_tarihi": timezone.localdate().isoformat()})
        self.assertContains(yanit, "katalog modeli yok")


@override_settings(STUDYO_BAYIYE_ACIK=True)  # stüdyo artık yalnız yöneticide; bu testler eski bayi akışıyla çalışır
class TasarimStudyosuTesti(TemelVeri):
    def setUp(self):
        from .hesaplar import HesapFormu, ofis_grubu

        self.yonetici = get_user_model().objects.create_superuser("yon", password="x")
        form = HesapFormu({"kullanici_adi": "bayi-ankara", "tur": "bayi", "sifre": "gizli123", "sifre_tekrar": "gizli123",
                           "yeni_bayi": "Ankara Bayi", "aktif": "on"})
        self.assertTrue(form.is_valid(), form.errors)
        self.bayi_hesap = form.kaydet(self.yonetici)
        self.ofis = get_user_model().objects.create_user("ofis", password="x", is_staff=True)
        self.ofis.groups.add(ofis_grubu())

    def test_bayi_tasarlar_ofis_siparisten_onaylar_bayi_takip_eder(self):
        from .models import Tasarim

        self.client.force_login(self.bayi_hesap)
        # Bayi üretim ekranlarına giremez
        self.assertRedirects(self.client.get(reverse("pano")), reverse("bayi_ana"))
        self.assertRedirects(self.client.get(reverse("stok_listesi")), reverse("bayi_ana"))
        sayfa = self.client.get(reverse("tasarim_studyo"), {"katalog": "TOS-036"})
        self.assertContains(sayfa, "Halınızı tasarlayın")
        self.assertContains(sayfa, "LTS-006")  # katalog kombinasyonları
        veri = self.client.get(reverse("tasarim_onizleme"), {"en": "200", "boy": "300", "dis_bant": "999",
                                                              "dis_desen": "DB002", "sekil": "dikdortgen"}).json()
        self.assertEqual((veri["v"]["dis_bant"], veri["v"]["dis_desen"]), (40.0, "DB002"))  # 40 cm ile sınırlı
        resim = self.client.get(reverse("tasarim_onizleme_resmi"), {"dis_desen": "DB007", "b": "300"})
        self.assertEqual((resim.status_code, resim["Content-Type"]), (200, "image/jpeg"))
        self.assertEqual(self.client.get(reverse("tasarim_doku", args=["vizon_kurk"])).status_code, 200)

        yanit = self.client.post(reverse("tasarim_studyo"), {
            "katalog": "TOS-034", "sekil": "dikdortgen", "en": "200", "boy": "300", "dis_bant": "16",
            "dis_malzeme": "altin", "dis_desen": "DB005", "halka": "20", "halka_zemin": "siyah_kurk", "ic_bant": "7",
            "ic_malzeme": "gumus", "ic_desen": "", "zemin": "vizon_kurk", "desen_alti": "siyah", "madalyon": "40",
            "madalyon_malzeme": "beyaz_deri", "adet": "2", "notlar": "Acil",
        })
        self.assertRedirects(yanit, reverse("bayi_ana"))
        t = Tasarim.objects.get()
        sp = t.siparis
        self.assertEqual((sp.durum, sp.musteri.ad, sp.adet, sp.lazer_deseni.kod, sp.katalog_modeli.kod),
                         ("onay", "Ankara Bayi", 2, "DB005", "TOS-034"))
        self.assertEqual(sp.toplam_m2, Decimal("12.00"))
        self.assertContains(self.client.get(reverse("bayi_ana")), "Onay bekliyor")
        self.assertEqual(self.client.get(reverse("tasarim_lazer", args=[t.pk, "dxf"])).status_code, 403)
        # Onaylanmadan istasyonlara düşmez
        self.assertNotIn(sp, [k.siparis for k in uyarilar.gelenler()])

        # Ofis: siparişlerde onay bekleyen sekmesi, sipariş sayfasında tasarım + lazer dosyası + onay
        self.client.force_login(self.ofis)
        self.assertContains(self.client.get(reverse("siparis_listesi"), {"durum": "onay"}), sp.siparis_no)
        detay = self.client.get(reverse("siparis_detay", args=[sp.pk]))
        self.assertContains(detay, "Ödemesiz onayla, üretime al")
        self.assertContains(detay, "Sipariş formunu gönder")
        self.assertContains(detay, reverse("tasarim_resim", args=[t.pk]))
        dxf = self.client.get(reverse("tasarim_lazer", args=[t.pk, "dxf"]))
        self.assertIn(b"POLYLINE", dxf.content)
        self.assertIn(b"DB005", dxf.content)
        self.assertIn(b'width="2000mm"', self.client.get(reverse("tasarim_lazer", args=[t.pk, "svg"])).content)
        lazerli = HaliTuru.objects.get(ad="Lazerli halı")
        yanit = self.client.post(reverse("siparis_onay", args=[sp.pk]), {
            "islem": "onayla", "onay-hali_turu": lazerli.pk,
            "onay-teslim_tarihi": (timezone.localdate() + timedelta(days=10)).isoformat(), "onay-ofis_notu": "Teşekkürler",
        })
        self.assertRedirects(yanit, reverse("siparis_detay", args=[sp.pk]))
        sp.refresh_from_db()
        t.refresh_from_db()
        self.assertEqual((sp.durum, sp.hali_turu, t.durum), ("acik", lazerli, "onaylandi"))
        # İstasyon ekranında tasarım resmi
        lazer = Asama.objects.get(ad="Lazer kesim 1")
        self.client.force_login(get_user_model().objects.create_user("tablet", password="x"))
        self.assertContains(self.client.get(reverse("istasyon_ekrani", args=[lazer.pk])),
                            reverse("tasarim_resim", args=[t.pk]))

        # Bayi siparişin durumunu görür; başka bayinin tasarımını göremez
        self.client.force_login(self.bayi_hesap)
        sayfa = self.client.get(reverse("bayi_ana"))
        self.assertContains(sayfa, sp.siparis_no)
        self.assertContains(sayfa, "Teşekkürler")
        baska = Tasarim.objects.create(musteri=Musteri.objects.create(ad="Başka"), veri={})
        self.assertEqual(self.client.get(reverse("tasarim_resim", args=[baska.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("tasarim_resim", args=[t.pk])).status_code, 200)

    def test_ret(self):
        from .tasarim_views import tasarim_gonder

        t = tasarim_gonder(bayi=hesap_bayisi(self.bayi_hesap), kullanici=self.bayi_hesap, adet=1,
                           veri=tasarim_cizim.temizle(tasarim_cizim.hazir_degerler("LTS-005"), {"DB001"}))
        self.client.force_login(self.ofis)
        self.client.post(reverse("siparis_onay", args=[t.siparis.pk]), {"islem": "reddet", "onay-ofis_notu": "Ölçü yok"})
        t.refresh_from_db()
        self.assertEqual((t.siparis.durum, t.durum, t.ofis_notu), ("iptal", "reddedildi", "Ölçü yok"))


class SuniDeriTasarimTesti(TasarimStudyosuTesti):
    def test_suni_deri_tasarim_ve_onayda_hali_turu(self):
        from .tasarim_views import onay_formu, tasarim_gonder

        self.client.force_login(self.bayi_hesap)
        sayfa = self.client.get(reverse("tasarim_studyo"), {"katalog": "SD-2"})
        self.assertContains(sayfa, "Suni deri halı")
        self.assertContains(sayfa, reverse("tasarim_hazir_resmi", args=["SD-1"]))
        self.assertEqual(self.client.get(reverse("tasarim_hazir_resmi", args=["SD-1"])).status_code, 200)
        self.assertEqual(self.client.get(reverse("tasarim_doku", args=["varak_altin"])).status_code, 200)
        v = self.client.get(reverse("tasarim_onizleme"), {"model": "suni", "zemin": "siyah_kurk", "biye": "altin",
                                                           "desen_alti": "altin_sim"}).json()["v"]
        self.assertEqual((v["zemin"], v["biye"], v["desen_alti"]), ("varak_altin", "altin", "altin_sim"))  # kürk seçilemez
        self.assertEqual(self.client.get(reverse("tasarim_onizleme_resmi"), {"model": "suni", "biye": "gumus",
                                                                           "b": "300"}).status_code, 200)
        t = tasarim_gonder(bayi=hesap_bayisi(self.bayi_hesap), kullanici=self.bayi_hesap, adet=1,
                           veri=tasarim_cizim.temizle(tasarim_cizim.hazir_degerler("SD-1"), {"DB010"}))
        self.assertIn("Suni deri", t.ozet)
        self.assertEqual(onay_formu(t.siparis).initial["hali_turu"], HaliTuru.objects.get(ad="Suni deri halı").pk)

    test_bayi_tasarlar_ofis_siparisten_onaylar_bayi_takip_eder = None
    test_ret = None


class HaliGorselTesti(TestCase):
    def test_tum_katalog_kombinasyonlari_ve_desenler_cizilir(self):
        from . import hali_gorsel

        desenler = set(hali_gorsel.desen_bilgisi())
        self.assertEqual(len(desenler), 34)  # DB001–015 + atölye DXF LZ01–15 + fotoğraftan FD01–04
        for kod, _, _ in tasarim_cizim.HAZIRLAR:
            resim = hali_gorsel.ciz(tasarim_cizim.temizle(tasarim_cizim.hazir_degerler(kod), desenler), 300)
            self.assertGreater(resim.width, 100)
        for desen in sorted(desenler):
            v = tasarim_cizim.temizle({"dis_desen": desen, "ic_desen": desen, "sekil": "dikdortgen"}, desenler)
            hali_gorsel.ciz(v, 250)
        hali_gorsel.ciz(tasarim_cizim.temizle({"sekil": "oval", "dis_desen": "DB001"}, desenler), 250)


class SaglikVeYedekTesti(TestCase):
    def test_saglik_sayfasi_girissiz_tamam_der(self):
        yanit = self.client.get(reverse("saglik"))
        self.assertEqual((yanit.status_code, yanit.content), (200, b"TAMAM"))

    def test_saglik_sayfasi_veritabani_sorununda_503(self):
        from unittest import mock

        with mock.patch("uretim.saglik.connection.cursor", side_effect=RuntimeError("bozuk")):
            yanit = self.client.get(reverse("saglik"))
        self.assertEqual(yanit.status_code, 503)
        self.assertIn(b"veritabani", yanit.content)

    def test_yedekle_komutu_onekle_ve_eskileri_siler(self):
        import tempfile
        from io import StringIO

        from django.core.management import call_command

        with tempfile.TemporaryDirectory() as klasor:
            for i in range(3):
                Path(klasor, f"gunluk_2020-01-0{i + 1}_000000.sqlite3").write_bytes(b"")
            call_command("yedekle", klasor=klasor, onek="gunluk", tut=2, stdout=StringIO())
            kalan = sorted(p.name for p in Path(klasor).iterdir())
            self.assertEqual(len(kalan), 2)
            self.assertNotIn("gunluk_2020-01-01_000000.sqlite3", kalan)
            call_command("yedekle", klasor=klasor, stdout=StringIO())  # eski kullanım: uretim_yedek_…
            self.assertTrue(any(p.name.startswith("uretim_yedek_") for p in Path(klasor).iterdir()))


class ParcaliTasarimTesti(TasarimStudyosuTesti):
    test_bayi_tasarlar_ofis_siparisten_onaylar_bayi_takip_eder = None
    test_ret = None

    def test_parca_kurallari(self):
        from . import parcali

        k = {"DB003"}
        # 250×350 çerçeve: tüm parçalar 140×300 tablaya sığar (dikiş payıyla)
        v = parcali.temizle({"duzen": "cerceve", "en": 250, "boy": 350, "dis_bant": 10, "ara": 0, "ic_bant": 0, "pay": 2}, k)
        for p in parcali.parcalar(v):
            self.assertTrue(parcali.sigar(p["en"], p["boy"], v["pay"]), p["ad"])
        self.assertTrue(any("1/2" in p["ad"] for p in parcali.parcalar(v)))
        # yuvarlak halka en az 4 yay parçası, hepsi tablaya sığar
        v = parcali.temizle({"duzen": "yuvarlak", "cap": 300, "dis_halka": 30, "desen_halka": 25, "desen": "DB003"}, k)
        yaylar = [p for p in parcali.parcalar(v) if p["tur"] == "yay"]
        self.assertGreaterEqual(len(yaylar), 8)
        self.assertTrue(all(parcali.sigar(p["en"], p["boy"], v["pay"]) for p in yaylar))
        self.assertTrue(all(p["desen"] == "DB003" for p in yaylar if p["ad"].startswith("Desenli")))
        # nakış: motif 40 cm ile sınırlı, 7 kafa önerisi
        v = parcali.temizle({"duzen": "oval_serit", "en": 130, "boy": 260, "serit": 50, "motif": 99, "aralik": 2}, k)
        self.assertEqual(v["motif"], 40)
        bilgi = parcali.nakis_bilgisi(v)
        self.assertEqual(bilgi["tur"], -(-bilgi["adet"] // 7))
        # rulo: her malzeme 140 cm enden metre verir
        rulo = parcali.rulo_yerlesimi(parcali.parcalar(v), v["pay"])
        self.assertTrue(all(b["metre"] > 0 for b in rulo.values()))

    def test_bayi_parcali_tasarim_gonderir_ofis_kesim_listesi(self):
        from .models import Tasarim

        self.client.force_login(self.bayi_hesap)
        sayfa = self.client.get(reverse("parcali_studyo"), {"hazir": "IPS-442"})
        self.assertContains(sayfa, "Suni deri halı tasarla")
        self.assertContains(sayfa, 'data-kod="IPS-457"')
        self.assertNotContains(sayfa, 'data-kod="PCH-010"')  # pasif model stüdyoda yok
        j = self.client.get(reverse("parcali_onizleme"), {"duzen": "oval_serit", "en": "130", "boy": "190",
                                                           "nakis": "grek_kare"}).json()
        self.assertEqual(len(j["parcalar"]), 3)
        self.assertEqual(j["nakis"]["adet"] % 1, 0)
        self.assertEqual(self.client.get(reverse("parcali_onizleme_resmi"), {"duzen": "yuvarlak", "b": "300"})["Content-Type"],
                         "image/jpeg")
        self.assertEqual(self.client.get(reverse("parcali_malzeme", args=["varak_gumus"])).status_code, 200)
        yanit = self.client.post(reverse("parcali_studyo"), {
            "duzen": "cerceve", "en": "100", "boy": "160", "dis_bant": "6", "dis_malzeme": "antrasit_keten", "ara": "12",
            "ara_malzeme": "beyaz_keten", "ic_bant": "11", "ic_malzeme": "antrasit_keten", "ic_desen": "DB003",
            "zemin": "beyaz_keten", "desen_alti": "krem", "kenar": "biye", "kenar_renk": "siyah", "pay": "1", "adet": "2",
        })
        self.assertRedirects(yanit, reverse("bayi_ana"))
        t = Tasarim.objects.get()
        self.assertEqual((t.veri["tip"], t.siparis.durum, t.siparis.lazer_deseni.kod), ("parcali", "onay", "DB003"))
        self.assertEqual(t.siparis.toplam_m2, Decimal("3.20"))
        self.assertIn("Suni deri", t.ozet)
        self.assertEqual(self.client.get(reverse("tasarim_resim", args=[t.pk]))["Content-Type"], "image/jpeg")
        self.assertEqual(self.client.get(reverse("parcali_kesim", args=[t.pk])).status_code, 403)
        self.assertRedirects(self.client.get(reverse("tasarim_studyo"), {"kaynak": t.pk}),
                             f"{reverse('parcali_studyo')}?kaynak={t.pk}", fetch_redirect_response=False)

        self.client.force_login(self.ofis)
        detay = self.client.get(reverse("siparis_detay", args=[t.siparis.pk]))
        self.assertContains(detay, reverse("parcali_kesim", args=[t.pk]))
        kesim = self.client.get(reverse("parcali_kesim", args=[t.pk]))
        self.assertContains(kesim, "Ara şerit (sol)")
        self.assertContains(kesim, "Montaj sırası")
        self.assertEqual(self.client.get(reverse("parcali_plan", args=[t.pk]))["Content-Type"], "image/png")
        dxf = self.client.get(reverse("tasarim_lazer", args=[t.pk, "dxf"]), {"malzeme": "beyaz_keten"})
        self.assertIn(b"KESIM", dxf.content)
        self.assertIn(b"Orta zemin", dxf.content)
        self.assertNotIn(b"Dis bant", dxf.content)  # antrasit parçalar bu dosyada yok
        self.assertNotIn("Dış bant".encode(), dxf.content)
        self.assertEqual(self.client.get(reverse("tasarim_lazer", args=[t.pk, "svg"])).status_code, 404)
        from .tasarim_views import onay_formu
        self.assertEqual(onay_formu(t.siparis).initial["hali_turu"], HaliTuru.objects.get(ad="Suni deri halı").pk)


class ParcaliGorselTumSecenekTesti(TestCase):
    """Her düzen × kenar × kenar rengi × farklı ölçü/boyutta çizim hata vermemeli (Lanfel hatası tekrar etmesin)."""

    def test_tum_kombinasyonlar_cizilir(self):
        from . import parcali, parcali_gorsel

        desenler = {"DB001", "DB003", "DB007"}
        olculer = [(60, 60), (90, 160), (123, 187), (130, 190), (250, 350)]
        for kod, _, _ in parcali.HAZIRLAR:
            for kenar, _ in parcali.KENARLAR:
                # her kenar rengi bir kez, her ölçü ve görsel boyutu (tek/çift piksel) bir kez
                durumlar = [(renk, olculer[1], 240) for renk, _ in parcali.KENAR_RENKLERI]
                durumlar += [("altin", o, u) for o in olculer for u in (161, 240, 333)]
                for renk, (en, boy), uzun in durumlar:
                    v = parcali.temizle({**parcali.hazir_degerler(kod), "kenar": kenar, "kenar_renk": renk,
                                         "en": en, "boy": boy, "cap": en}, desenler)
                    with self.subTest(kod=kod, kenar=kenar, renk=renk, olcu=(en, boy), uzun=uzun):
                        parcali_gorsel.ciz(v, uzun)


class ParcaliYeniDuzenTesti(TasarimStudyosuTesti):
    test_bayi_tasarlar_ofis_siparisten_onaylar_bayi_takip_eder = None
    test_ret = None

    def test_izgara_elmas_serit_yarim_ve_fikir(self):
        from . import parcali

        k = {"DB007"}
        # ızgara: hücre sayısı ve dış bant; tüm parçalar tablaya sığar
        v = parcali.temizle({"duzen": "izgara", "en": 160, "boy": 240, "hucre": 40, "dis_bant": 10,
                             "dis_desen": "DB007", "aile": "siyah_altin", "dizilim": "dama"}, k)
        ps = parcali.parcalar(v)
        self.assertEqual(len([p for p in ps if p["tur"] == "panel"]), 4 * 6)
        self.assertEqual(len([p for p in ps if p["desen"] == "DB007"]), 4)
        self.assertTrue(all(parcali.sigar(p["en"], p["boy"], v["pay"]) for p in ps))
        self.assertGreater(len({p["malzeme"] for p in ps if p["tur"] == "panel"}), 1)
        # elmas: parçaların toplam alanı iç alanı doldurur
        v = parcali.temizle({"duzen": "elmas", "en": 200, "boy": 290, "hucre": 36, "dis_bant": 0}, k)
        toplam = sum(parcali.alan(p["poli"]) for p in parcali.parcalar(v))
        self.assertAlmostEqual(toplam, 200 * 290, delta=5)
        # geçiş: merkez ile köşe farklı renk
        ps = parcali.parcalar(v)
        merkez = min(ps, key=lambda p: (sum(x for x, _ in p["poli"]) / len(p["poli"]) - 100) ** 2
                     + (sum(y for _, y in p["poli"]) / len(p["poli"]) - 145) ** 2)
        self.assertEqual(merkez["malzeme"], parcali.AILE[v["aile"]][0])
        # şerit: serbest genişlik, toplam en korunur
        v = parcali.temizle({"duzen": "seritler", "en": 150, "boy": 220, "serit_sayisi": 6, "serbest": "on", "dis_bant": 0,
                             "tohum": 5}, k)
        seritler = [p for p in parcali.parcalar(v) if p["ad"].startswith("Şerit")]
        self.assertEqual(len(seritler), 6)
        self.assertAlmostEqual(sum(p["en"] for p in seritler), 150, delta=1)
        self.assertGreater(len({p["en"] for p in seritler}), 1)
        # iki parçalı: iki bölge (tablaya sığmayan bölünür), toplam alan halı alanı
        v = parcali.temizle({"duzen": "yarim", "en": 160, "boy": 230, "bolme": "capraz"}, k)
        self.assertAlmostEqual(sum(parcali.alan(p["poli"]) for p in parcali.parcalar(v)), 160 * 230, delta=5)
        # fikirler: halkalı yapıda, birbirinden farklı
        fikirler = parcali.fikirler(7, 1, k)
        self.assertEqual({f["duzen"] for f in fikirler}, {"halkali"})
        self.assertEqual(len({parcali.ozet(f) for f in fikirler}), 7)

        self.client.force_login(self.bayi_hesap)
        liste = self.client.get(reverse("parcali_fikir"), {"en": "160", "boy": "230"}).json()
        self.assertEqual(len(liste), 6)
        for f in liste:
            self.assertEqual((f["v"]["en"], f["v"]["boy"]), (160.0, 230.0))
        sayfa = self.client.get(reverse("parcali_studyo"), {"hazir": "P-7"})
        self.assertContains(sayfa, "Bana fikir ver")
        self.assertContains(sayfa, 'id="parca-sekme"')  # 2026-12-10: adımlar yerine parça sekmeleri
        self.assertContains(sayfa, 'data-parca="halka"')
        self.assertNotContains(sayfa, "Elmas (45°)")


P1 = {"duzen": "halkali", "sekil": "dikdortgen", "en": 80, "boy": 150, "halka_sayisi": 2, "h1_tur": "duz", "h1_gen": 11, "h1_malzeme": "beyaz_keten", "h2_tur": "desenli", "h2_gen": 12, "h2_malzeme": "antrasit_keten", "h2_desen": "DB003", "zemin": "beyaz_keten", "orta": "duz", "kenar": "biye", "kenar_renk": "siyah"}


class ParcaliHalkaliTesti(TasarimStudyosuTesti):
    """Atölyenin asıl yapısı: iç içe halkalar + orta (düz / nakış paneli / şerit)."""

    test_bayi_tasarlar_ofis_siparisten_onaylar_bayi_takip_eder = None
    test_ret = None

    def test_halka_parcalari(self):
        from . import parcali

        k = {"DB003", "DB007"}
        # dikdörtgen: her halka 4 parça, uzun yanlar boydan boya, kısalar arada; alan tam dolu
        v = parcali.temizle({"duzen": "halkali", "sekil": "dikdortgen", "en": 80, "boy": 150, "halka_sayisi": 2,
                             "h1_tur": "duz", "h1_gen": 11, "h2_tur": "desenli", "h2_gen": 12, "h2_desen": "DB003"}, k)
        ps = parcali.parcalar(v)
        self.assertEqual(len([p for p in ps if p.get("halka") == 1]), 4)
        sol = next(p for p in ps if p["ad"] == "Dış bordür (sol)")
        ust = next(p for p in ps if p["ad"] == "Dış bordür (üst)")
        self.assertEqual((sol["en"], sol["boy"], ust["en"], ust["boy"]), (11, 150, 58, 11))
        self.assertTrue(all(p["desen"] == "DB003" for p in ps if p.get("halka") == 2))
        self.assertAlmostEqual(sum(parcali.alan(p["poli"]) for p in ps), 80 * 150, delta=1)
        self.assertEqual(parcali.ana_desen(v), "DB003")
        self.assertEqual(v["desen_alti"], "yok")
        # yatay halıda uzun yanlar üst/alt olur
        v2 = parcali.temizle({**v, "en": 150, "boy": 80}, k)
        self.assertEqual(next(p for p in parcali.parcalar(v2) if p["ad"] == "Dış bordür (üst)")["en"], 150)
        # en çok 4 halka; ortada en az 30 cm kalır
        v = parcali.temizle({"duzen": "halkali", "en": 100, "boy": 100, "halka_sayisi": 9,
                             **{f"h{i}_gen": 40 for i in range(1, 5)}}, k)
        self.assertEqual(v["halka_sayisi"], 4)
        self.assertLessEqual(parcali.halka_toplami(v), 35)
        # oval: yay parçaları tablaya sığar, toplam alan oval alanı
        v = parcali.temizle({"duzen": "halkali", "sekil": "oval", "en": 250, "boy": 380, "halka_sayisi": 2,
                             "h1_tur": "nakisli", "h1_gen": 24, "h2_tur": "duz", "h2_gen": 14, "pay": 2}, k)
        ps = parcali.parcalar(v)
        self.assertTrue(all(parcali.sigar(p["en"], p["boy"], v["pay"]) for p in ps))
        self.assertGreaterEqual(len([p for p in ps if p.get("yay") and p.get("halka") == 1]), 4)
        self.assertAlmostEqual(sum(parcali.alan(p["poli"]) for p in ps), parcali.alan(parcali.dis_hat(v)), delta=60)
        n = parcali.nakis_bilgisi(v)
        self.assertGreater(n["adet"], 10)
        # iki bordür arası ara bant: orta malzemesinden, 5–30 cm ve 5'in katı; eski kayıtta yoksa bitişik kalır
        y = parcali.temizle({"duzen": "halkali", "en": 200, "boy": 300, "halka_sayisi": 2, "zemin": "pelus_krem",
                             "h1_gen": 10, "h2_gen": 10, "a1_gen": "12"}, k)
        self.assertEqual(y["a1_gen"], 10)
        ara = [h for h in parcali.halkalar(y) if h.get("ara")]
        self.assertEqual([(h["malzeme"], h["gen"]) for h in ara], [("pelus_krem", 10)])
        self.assertTrue(any(p["ad"] == "1. ara bant (sol)" for p in parcali.parcalar(y)))
        self.assertEqual(parcali.temizle({"duzen": "halkali", "halka_sayisi": 2}, k)["a1_gen"], 0)
        h455 = parcali.hazir_degerler("IPS-455")  # katalogdaki orta renkli düz bant ara banda çevrilir
        self.assertEqual((h455["halka_sayisi"], h455["a1_gen"]), (2, 15))
        # atölye kuralı: lazer desenli çerçeveli halıda nakış olmaz (nakışlı halka düz olur, panel/nakışlı şerit kalkar)
        y = parcali.temizle({"duzen": "halkali", "en": 160, "boy": 230, "halka_sayisi": 2, "h1_tur": "desenli",
                             "h1_desen": "DB003", "h2_tur": "nakisli", "orta": "panel"}, k)
        self.assertEqual((y["h2_tur"], y["orta"]), ("duz", "duz"))
        y = parcali.temizle({"duzen": "halkali", "en": 160, "boy": 230, "halka_sayisi": 1, "h1_tur": "duz",
                             "orta": "serit", "serit_tur": "nakisli"}, k)
        self.assertEqual(y["serit_tur"], "nakisli")  # düz bantlı halıda nakışlı şerit kalır
        self.assertEqual(n["tur"], -(-n["adet"] // 7))
        self.assertTrue(all(m[2] <= 40 and m[3] <= 65 for p in ps for m in p.get("motifler", [])))

    def test_orta_panel_ve_serit(self):
        from . import parcali

        k = {"DB003"}
        # panel: motifin nakış dosyasındaki ölçüsü + 4 cm pay; 3 motif alt alta
        v = parcali.temizle({"duzen": "halkali", "en": 120, "boy": 180, "halka_sayisi": 1, "h1_gen": 12, "orta": "panel",
                             "nakis": "61.01", "motif_adet": 3}, k)
        ps = parcali.parcalar(v)
        panel = next(p for p in ps if p["ad"] == "Nakış paneli")
        self.assertEqual((panel["en"], panel["boy"], panel["tur"]), (19.5, 50.5, "nakis"))
        self.assertEqual(len(panel["motifler"]), 3)
        self.assertEqual(parcali.nakis_bilgisi(v)["satirlar"][0]["olcu"], "11.5×11.5")
        # eski motif adı yeni kataloğa çevrilir; büyük motif sığmazsa uyarı
        self.assertEqual(parcali.temizle({"duzen": "halkali", "nakis": "grek_kare_gumus"}, k)["iplik"], "gumus")
        v = parcali.temizle({"duzen": "halkali", "en": 60, "boy": 60, "halka_sayisi": 0, "orta": "panel", "nakis": "57.01"}, k)
        self.assertTrue(any("sığmıyor" in u for u in parcali.uyarilar(v)))
        self.assertAlmostEqual(sum(parcali.alan(p["poli"]) for p in ps), 120 * 180, delta=1)
        # iki enine desenli şerit: 3 zemin + 2 şerit
        v = parcali.temizle({"duzen": "halkali", "en": 160, "boy": 230, "halka_sayisi": 1, "h1_gen": 14, "orta": "serit",
                             "serit_tur": "desenli", "serit_yon": "enine", "serit_adet": 2, "serit": 16, "serit_desen": "DB003"}, k)
        ps = parcali.parcalar(v)
        seritler = [p for p in ps if p["ad"].startswith("Desenli şerit")]
        self.assertEqual([(p["en"], p["boy"]) for p in seritler], [(132, 16), (132, 16)])
        self.assertEqual(len([p for p in ps if p["ad"].startswith("Zemin")]), 3)
        self.assertIn("2 enine desenli şerit", parcali.ozet(v))
        # oval + boyuna nakışlı şerit: motifler ovalin içinde kalır
        v = parcali.temizle({"duzen": "halkali", "sekil": "oval", "en": 130, "boy": 190, "halka_sayisi": 0, "orta": "serit",
                             "serit_tur": "nakisli", "serit_yon": "boyuna", "serit": 16, "nakis": "61.01"}, k)
        serit = next(p for p in parcali.parcalar(v) if p["ad"].startswith("Nakışlı şerit"))
        orta = parcali.dis_hat(v)
        self.assertTrue(serit["motifler"])
        self.assertTrue(all(parcali.icinde(orta, m[:2]) for m in serit["motifler"]))

    def test_eski_tasarim_cevrilir_ve_bayi_gonderir(self):
        from . import parcali
        from .models import Tasarim

        k = {"DB003"}
        eski = parcali.temizle({"duzen": "cerceve", "en": 100, "boy": 160, "dis_bant": 6, "ara": 12, "ic_bant": 11,
                                "ic_desen": "DB003"}, k)
        yeni = parcali.temizle(parcali.eskiden_cevir(eski), k)
        self.assertEqual((yeni["duzen"], yeni["halka_sayisi"], yeni["h3_tur"], yeni["h3_desen"]),
                         ("halkali", 3, "desenli", "DB003"))
        yuv = parcali.temizle(parcali.eskiden_cevir(parcali.temizle({"duzen": "yuvarlak", "cap": 200, "dis_halka": 20,
                                                                      "desen_halka": 20, "desen": "DB003"}, k)), k)
        self.assertEqual((yuv["sekil"], yuv["en"], yuv["boy"], yuv["halka_sayisi"]), ("oval", 200, 200, 2))

        self.client.force_login(self.bayi_hesap)
        yanit = self.client.post(reverse("parcali_studyo"), {
            **{a: str(d) for a, d in P1.items()}, "orta": "serit",
            "serit_tur": "desenli", "serit_adet": "2", "serit_desen": "DB003", "adet": "1",
            "ek_en": ["200", ""], "ek_boy": ["300", ""], "ek_adet": ["2", "1"]})
        self.assertRedirects(yanit, reverse("bayi_ana"))
        t = Tasarim.objects.get()
        # aynı tasarım başka ölçüde: ölçü satırları, onaylanınca tek iş emri
        sp = t.siparis
        self.assertEqual((sp.kalemler.count(), sp.adet, t.adet), (2, 3, 3))
        self.assertIn("200 × 300 ×2", sp.olcu_metni)
        self.assertIn("200 × 300 ×2", sp.urun)
        sp.durum = "acik"
        sp.save(update_fields=["durum"])
        servisler.siparis_islerini_ac(sp)
        self.assertEqual((sp.lotlar.count(), sp.lotlar.get().adet), (1, 3))
        hatali = self.client.post(reverse("parcali_studyo"), {**{a: str(d) for a, d in P1.items()}, "adet": "1",
                                                              "ek_en": ["20"], "ek_boy": ["300"], "ek_adet": ["1"]})
        self.assertContains(hatali, "Ek ölçülerde en 60–400 cm")
        self.assertEqual((t.veri["duzen"], t.siparis.lazer_deseni.kod), ("halkali", "DB003"))
        self.assertEqual(self.client.get(reverse("parcali_studyo"), {"kaynak": t.pk}).status_code, 200)
        self.client.force_login(self.ofis)
        kesim = self.client.get(reverse("parcali_kesim", args=[t.pk]))
        self.assertContains(kesim, "Dış bordür (sol)")
        self.assertContains(kesim, "Desenli şerit 2")

    def test_bayi_uyarilari_yerinde_ve_teknik_olmadan(self):
        from . import parcali

        self.client.force_login(self.bayi_hesap)
        q = {**{a: str(d) for a, d in P1.items()}, "halka_sayisi": "3", "h3_tur": "nakisli"}
        j = self.client.get(reverse("parcali_onizleme"), q).json()
        self.assertEqual(j["kalan_yer"], 0)
        self.assertEqual([(u["adim"], u["halka"]) for u in j["uyarilar"]], [(2, 3)])
        self.assertNotIn("parcalar", j)  # parça tablosu bayiye gitmez
        v = parcali.temizle(q, {"DB003"})
        self.assertTrue(any("4 cm" in u for u in parcali.uyarilar(v)))  # teknik uyarı ofiste görünür
        sayfa = self.client.get(reverse("parcali_studyo"), {"hazir": "IPS-449"})
        self.assertContains(sayfa, "✓ Üretilebilir")
        # nakış kataloğu motifleri ve gerçek ürün fotoğrafları
        self.assertContains(sayfa, reverse("parcali_motif", args=["61.01"]))
        self.assertContains(sayfa, 'data-kod="RNO-005"')  # katalog serileri
        self.assertNotContains(sayfa, 'value="DB007"')  # gizlenen lazer deseni
        self.assertEqual(self.client.get(reverse("parcali_motif", args=["61.01"]))["Content-Type"], "image/png")
        self.assertEqual(self.client.get(reverse("parcali_motif", args=["64.01"])).status_code, 404)  # marka logosu yok
        self.assertEqual(self.client.get(reverse("parcali_motif", args=["59.02"])).status_code, 404)  # marka logosu (Medusa) yok
        # kürk / deri sayfasında suni deri hazırları görünmez
        self.assertNotContains(self.client.get(reverse("tasarim_studyo")), "SD-1")

    def test_katalog_modeli_aynen_ve_madalyon(self):
        from . import parcali
        from .models import Tasarim

        k = {"DB015", "DB006"}
        # madalyonlu orta: parçalar halıyı tam doldurur, madalyon çerçevesi + nakış
        v = parcali.temizle({**parcali.hazir_degerler("IPS-449"), "madalyon": "nakisli", "madalyon_motif": "61.01",
                             "madalyon_cerceve": "altin"}, k)
        ps = parcali.parcalar(v)
        self.assertAlmostEqual(sum(parcali.alan(p["poli"]) for p in ps), 160 * 230, delta=10)
        md = next(p for p in ps if p["ad"] == "Madalyon")
        self.assertEqual((md["tur"], len(md["motifler"])), ("nakis", 1))
        self.assertEqual(len([p for p in ps if p["ad"].startswith("Madalyon çerçevesi")]), 2)
        self.assertEqual((v["h2_desen"], v["a2_gen"]), ("DB015", 20))  # fotoğraftan: krem dış bant + Grek + ara bant (2026-11-16 ölçü)
        # her katalog hazırı geçerli ve çizilebilir yapıda
        for kod in parcali.HAZIR:
            v = parcali.temizle(parcali.hazir_degerler(kod), k)
            self.assertAlmostEqual(sum(parcali.alan(p["poli"]) for p in parcali.parcalar(v)),
                                   parcali.alan(parcali.dis_hat(v)), delta=15, msg=kod)
        # olduğu gibi sipariş: katalog kodu siparişe yazılır, resim katalog fotoğrafı
        self.client.force_login(self.bayi_hesap)
        yanit = self.client.post(reverse("parcali_studyo"), {**{a: str(d) for a, d in P1.items()}, "katalog": "BNA-022",
                                                              "aynen": "on", "en": "120", "boy": "180", "adet": "1"})
        self.assertRedirects(yanit, reverse("bayi_ana"))
        t = Tasarim.objects.get()
        self.assertEqual((t.veri["aynen"], t.siparis.katalog_modeli.kod), ("on", "BNA-022"))
        self.assertIn("BNA-022", t.siparis.urun)
        self.assertEqual(self.client.get(reverse("tasarim_resim", args=[t.pk])).status_code, 200)


class SiparisFotografiTesti(TasarimStudyosuTesti):
    """Ofis WhatsApp'tan gelen fotoğrafı siparişe ekler; istasyonda görünür, modele dönüştürülür, bayi görür."""

    test_bayi_tasarlar_ofis_siparisten_onaylar_bayi_takip_eder = None
    test_ret = None

    def setUp(self):
        import tempfile

        from django.test import override_settings

        super().setUp()
        self.medya = tempfile.TemporaryDirectory()
        self.ayar = override_settings(MEDIA_ROOT=self.medya.name)
        self.ayar.enable()

    def tearDown(self):
        self.ayar.disable()
        self.medya.cleanup()

    def _foto(self, ad="foto.jpg", boyut=(3000, 2000)):
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        t = io.BytesIO()
        Image.new("RGB", boyut, (200, 180, 150)).save(t, "JPEG")
        return SimpleUploadedFile(ad, t.getvalue(), content_type="image/jpeg")

    def test_fotograf_yukle_goster_modele_ekle(self):
        from PIL import Image

        from .models import KatalogModeli, Musteri, Siparis

        tur = HaliTuru.objects.filter(aktif=True).first()
        self.client.force_login(self.ofis)
        yanit = self.client.post(reverse("siparis_yeni"), {
            "yeni_musteri": "WhatsApp Müşteri", "hali_turu": tur.pk, "adet": "1",
            "teslim_tarihi": (timezone.localdate() + timedelta(days=10)).isoformat(),
            "fotograflar": [self._foto("a.jpg"), self._foto("b.jpg", (800, 1200))]})
        s = Siparis.objects.get(musteri=Musteri.objects.get(ad="WhatsApp Müşteri"))
        self.assertRedirects(yanit, reverse("siparis_detay", args=[s.pk]))
        self.assertEqual(s.urun, "Müşteri fotoğrafındaki ürün")
        fotolar = list(s.fotograflar.all())
        self.assertEqual(len(fotolar), 2)
        with fotolar[0].resim.open("rb") as f:
            self.assertEqual(max(Image.open(f).size), 1600)  # küçültüldü
        # liste ve detayda görünür; büyütme bağlantısı var
        self.assertContains(self.client.get(reverse("siparis_listesi")), fotolar[0].resim.url)
        detay = self.client.get(reverse("siparis_detay", args=[s.pk]))
        self.assertContains(detay, 'class="buyut"')
        self.assertContains(detay, "Fotoğraf ekle (2 yer)")
        # istasyon ekranlarında kullanılan parça fotoğrafı gösterir
        from django.template.loader import render_to_string
        self.assertIn(fotolar[1].resim.url, render_to_string("uretim/_siparis_resim.html", {"s": s}))
        # en çok 3: 2 fotoğraf daha eklenemez
        self.client.post(reverse("siparis_foto_ekle", args=[s.pk]), {"fotograflar": [self._foto(), self._foto(), self._foto()]})
        self.assertEqual(s.fotograflar.count(), 2)
        self.client.post(reverse("siparis_foto_ekle", args=[s.pk]), {"fotograflar": [self._foto()]})
        self.assertEqual(s.fotograflar.count(), 3)
        # resim olmayan dosya reddedilir
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.post(reverse("siparis_foto_sil", args=[s.fotograflar.last().pk]))
        self.client.post(reverse("siparis_foto_ekle", args=[s.pk]),
                         {"fotograflar": [SimpleUploadedFile("x.jpg", b"resim degil", content_type="image/jpeg")]})
        self.assertEqual(s.fotograflar.count(), 2)
        # modellere ekle: MM-001, sipariş modele bağlanır
        self.client.post(reverse("siparis_foto_model", args=[fotolar[0].pk]))
        model = KatalogModeli.objects.get(kod="MM-001")
        self.assertEqual(model.seri.ad, "Müşteri modelleri")
        s.refresh_from_db()
        self.assertEqual(s.katalog_modeli, model)
        self.client.post(reverse("siparis_foto_model", args=[fotolar[1].pk]))
        self.assertTrue(KatalogModeli.objects.filter(kod="MM-002").exists())
        # bayi: Suni deri sayfasında Müşteri modelleri sekmesi; olduğu gibi sipariş edebilir; sipariş fotoğrafını göremez
        self.client.force_login(self.bayi_hesap)
        sayfa = self.client.get(reverse("parcali_studyo"))
        self.assertContains(sayfa, "Müşteri modelleri")
        self.assertContains(sayfa, 'data-kod="MM-001"')
        self.assertEqual(self.client.get(fotolar[0].resim.url).status_code, 404)
        yanit = self.client.get(model.resim.url)
        self.assertEqual(yanit.status_code, 200)
        yanit.close()   # Windows açık dosyayı sildirmez
        self.client.post(reverse("parcali_studyo"), {"duzen": "halkali", "katalog": "MM-002", "aynen": "on",
                                                      "en": "120", "boy": "180", "adet": "1"})
        self.assertEqual(Siparis.objects.get(durum="onay").katalog_modeli.kod, "MM-002")

    def test_android_paylas(self):
        manifest = self.client.get(reverse("manifest")).json()
        self.assertEqual(manifest["share_target"]["action"], reverse("paylas"))
        self.assertEqual(manifest["share_target"]["params"]["files"][0]["name"], "fotograflar")
        sw = self.client.get(reverse("service_worker")).content.decode()
        self.assertIn('const PAYLAS_ADRESI = "/paylas/"', sw)
        self.client.force_login(self.ofis)
        self.assertContains(self.client.get(reverse("paylas")), "Yeni sipariş aç")
        # uygulama kurulu değilse POST doğrudan gelir: bir şey kaydedilmez, yol gösterilir
        self.assertContains(self.client.post(reverse("paylas"), {"fotograflar": [self._foto()]}), "Fotoğraf alınamadı")
        self.client.force_login(self.bayi_hesap)
        self.assertNotEqual(self.client.get(reverse("paylas")).status_code, 200)


class DenemeDuzeltmeleriTesti(TemelVeri):
    """Atölye denemesinden gelen düzeltmeler: en×boy, PIN'siz kişisel hesap, isteğe bağlı stok, lazerde malzeme, acil."""

    def setUp(self):
        from .models import HesapAyari
        self.lazer = Asama.objects.get(ad="Lazer kesim 1")
        self.zigzag = Asama.objects.get(ad="Zig-zag")
        self.telefon = get_user_model().objects.create_user("ahmet_tel", password="x")
        HesapAyari.objects.create(kullanici=self.telefon, personel=self.ahmet, istasyon=self.lazer)
        # Aynı çeşitten iki rulo: eski olan önce kullanılır
        self.rulo1 = HamDeriGirisi.objects.create(tedarikci=self.ham.tedarikci, deri_turu=self.ham.deri_turu,
                                                  tarih=timezone.localdate() - timedelta(days=5), kg=0, m2=Decimal("3"))
        self.rulo2 = HamDeriGirisi.objects.create(tedarikci=self.ham.tedarikci, deri_turu=self.ham.deri_turu,
                                                  kg=0, m2=Decimal("40"))

    def test_siparis_en_boy_m2(self):
        s = Siparis.objects.create(musteri=self.siparis.musteri, urun="Halı", en_cm=Decimal("160"), boy_cm=Decimal("230"),
                                   adet=2, teslim_tarihi=timezone.localdate())
        self.assertEqual((s.toplam_m2, s.olcu_metni, s.teslim_metni), (Decimal("7.36"), "160 × 230 cm", "bugün teslim"))
        ofis = get_user_model().objects.create_superuser("ofis_eb", password="x")
        self.client.force_login(ofis)
        self.client.post(reverse("siparis_yeni"), {
            "musteri": s.musteri.pk, "urun": "Peluş", "en_cm": "200", "adet": "1",
            "teslim_tarihi": ILERI})
        self.assertFalse(Siparis.objects.filter(urun="Peluş").exists())  # boy eksik

    def test_olcu_eski_siparis_metninden_okunur(self):
        import importlib
        g = importlib.import_module("uretim.migrations.0027_deneme_duzeltmeleri")
        self.assertEqual(g.OLCU.search("Toskana 160X230 krem").groups(), ("160", "230"))
        self.assertEqual(g.OLCU.search("120 x 180,5").groups(), ("120", "180,5"))

    def test_kisisel_hesap_pin_sormaz(self):
        self.client.force_login(self.telefon)
        v = {"siparis": self.siparis.pk, "asama": self.lazer.pk, "makine": self.makine(self.lazer),
             "kaynak-TOTAL_FORMS": "1", "kaynak-INITIAL_FORMS": "0"}
        sayfa = self.client.get(reverse("yeni_is"))
        self.assertNotContains(sayfa, 'name="pin"')
        self.assertContains(sayfa, "isteğe bağlı")
        # stok okutmadan iş açılır, Ahmet'e yazılır
        self.assertRedirects(self.client.post(reverse("yeni_is"), v), reverse("pano"))
        islem = IslemKaydi.objects.latest("pk")
        self.assertEqual(islem.personel, self.ahmet)
        # bitirirken PIN yok; lazerde malzeme bloğu var
        sayfa = self.client.get(reverse("islem_bitir", args=[islem.pk]))
        self.assertNotContains(sayfa, 'name="pin"')
        self.assertContains(sayfa, 'name="kesim_en"')
        self.assertRedirects(self.client.post(reverse("islem_bitir", args=[islem.pk]), {}), reverse("pano"))
        # ortak tablet hesabı hâlâ PIN sorar
        self.client.force_login(get_user_model().objects.create_user("ortak", password="x"))
        self.assertContains(self.client.get(reverse("yeni_is")), 'name="pin"')

    def test_lazerde_kullanilan_malzeme_fifo_dusulur_fire_hesaplanir(self):
        s = Siparis.objects.create(musteri=self.siparis.musteri, urun="Halı", en_cm=Decimal("100"), boy_cm=Decimal("200"),
                                   teslim_tarihi=timezone.localdate())
        islem = servisler.yeni_is_baslat(personel=self.ahmet, siparis=s, asama=self.lazer, kaynaklar=[])
        self.assertTrue(servisler.ilk_adim_mi(islem))
        self.client.force_login(self.telefon)
        cesit = servisler.cesit_anahtari(self.rulo1)
        yanit = self.client.post(reverse("islem_bitir", args=[islem.pk]),
                                 {"cesit": cesit, "kesim_en": "140", "kesim_boy": "160"})
        self.assertRedirects(yanit, reverse("pano"))
        lot = islem.lot
        lot.refresh_from_db()
        # 2,24 m²: önce eski ruloda kalan, sonra yenisi
        kaynaklar = {k.ham_deri_id: k.m2 for k in lot.kaynaklar.all()}
        self.assertEqual(sum(kaynaklar.values()), Decimal("2.24"))
        self.assertIn(self.rulo1.pk, kaynaklar)
        islem.refresh_from_db()
        self.assertEqual((islem.giris_m2, islem.cikis_m2), (Decimal("2.24"), Decimal("2.00")))
        # sonraki istasyonda malzeme sorulmaz
        i2 = servisler.islem_baslat(lot=lot, asama=self.zigzag, personel=self.ahmet)
        self.assertFalse(servisler.ilk_adim_mi(i2))
        self.assertNotContains(self.client.get(reverse("islem_bitir", args=[i2.pk])), 'name="kesim_en"')
        lot.refresh_from_db()
        self.assertIn("Zig-zag – çalışılıyor", lot.konum_metni)

    def test_rulo_okutulunca_ondan_dusulur_yetmezse_hata(self):
        islem = servisler.yeni_is_baslat(personel=self.ahmet, siparis=self.siparis, asama=self.lazer, kaynaklar=[])
        self.client.force_login(self.telefon)
        yanit = self.client.post(reverse("islem_bitir", args=[islem.pk]),
                                 {"rulo_no": self.rulo2.lot_no, "kesim_en": "100", "kesim_boy": "100"})
        self.assertRedirects(yanit, reverse("pano"))
        self.assertEqual(self.rulo2.kalan_m2, Decimal("39"))
        islem2 = servisler.yeni_is_baslat(personel=self.ahmet, siparis=self.siparis, asama=self.lazer, kaynaklar=[])
        yanit = self.client.post(reverse("islem_bitir", args=[islem2.pk]),
                                 {"rulo_no": self.rulo1.lot_no, "kesim_en": "200", "kesim_boy": "200"})
        self.assertEqual(yanit.status_code, 200)
        islem2.refresh_from_db()
        self.assertIsNone(islem2.bitis)

    def test_stok_zorunlu_dugmesi(self):
        from .models import SistemAyari
        yonetici = get_user_model().objects.create_superuser("y_sz", password="x")
        self.client.force_login(yonetici)
        self.client.post(reverse("stok_zorunlu_degistir"))
        self.assertTrue(SistemAyari.yukle().stok_zorunlu)
        islem = servisler.islem_baslat(lot=self.yeni_lot(), asama=self.lazer, personel=self.ahmet)
        with self.assertRaises(ValidationError):
            servisler.yeni_is_baslat(personel=self.ahmet, siparis=self.siparis, asama=self.lazer, kaynaklar=[])
        # stoktan okutulmuş iş bitirilebilir
        servisler.islem_bitir(islem=islem, personel=self.ahmet)
        self.client.post(reverse("stok_zorunlu_degistir"))
        self.assertFalse(SistemAyari.yukle().stok_zorunlu)

    def test_acil_ve_teslim_sirasi(self):
        bugun = timezone.localdate()
        gec = Siparis.objects.create(musteri=self.siparis.musteri, urun="Geç", teslim_tarihi=bugun + timedelta(days=10),
                                     notlar="Kenarı altın biye")
        yakin = Siparis.objects.create(musteri=self.siparis.musteri, urun="Yakın", teslim_tarihi=bugun + timedelta(days=1))
        for s in (gec, yakin):
            servisler.yeni_is_baslat(personel=self.ahmet, siparis=s, asama=self.lazer, kaynaklar=[])
        ofis = get_user_model().objects.create_superuser("ofis_ac", password="x")
        self.client.force_login(ofis)
        sira = lambda: [k.lot.siparis.urun for k in uyarilar.calisilanlar(self.lazer)]
        self.assertEqual(sira(), ["Yakın", "Geç"])
        self.client.post(reverse("oncelik_degistir", args=[gec.pk]), {"islem": "ekle"})
        self.assertEqual(sira(), ["Geç", "Yakın"])
        ekran = self.client.get(reverse("istasyon_parca", args=[self.lazer.pk]))
        self.assertContains(ekran, "Öncelik 1")
        # sipariş girerken 'Acil' işaretlenen de aynı düğmeyle geri alınır (2026-12-23: tek ⚡ Öne al)
        Siparis.objects.filter(pk=gec.pk).update(acil=True)
        self.client.post(reverse("oncelik_degistir", args=[gec.pk]), {"islem": "cikar"})
        gec.refresh_from_db()
        self.assertEqual((gec.acil, gec.oncelik_sira, sira()), (False, None, ["Yakın", "Geç"]))
        self.assertContains(ekran, "Kenarı altın biye")
        self.assertContains(ekran, "1 gün kaldı")


class BirinciGuncellemeTesti(TemelVeri):
    """Ölçü satırları + otomatik iş, sipariş düzenleme, istasyon notu, pano özeti, arşiv fotoğraf küçültme."""

    def setUp(self):
        import tempfile

        from django.test import override_settings

        from .models import HesapAyari
        self.medya = tempfile.TemporaryDirectory()
        self.ayar = override_settings(MEDIA_ROOT=self.medya.name)
        self.ayar.enable()
        self.lazer = Asama.objects.get(ad="Lazer kesim 1")
        self.ofis = get_user_model().objects.create_superuser("ofis_g1", password="x")
        self.telefon = get_user_model().objects.create_user("ayse_tel", password="x")
        HesapAyari.objects.create(kullanici=self.telefon, personel=self.ayse, istasyon=self.lazer)

    def tearDown(self):
        self.ayar.disable()
        self.medya.cleanup()

    def _foto(self):
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image
        t = io.BytesIO()
        Image.new("RGB", (2400, 1600), (200, 180, 150)).save(t, "JPEG")
        return SimpleUploadedFile("f.jpg", t.getvalue(), content_type="image/jpeg")

    def _olculer(self, *satirlar, **ek):
        v = {"olcu-TOTAL_FORMS": str(len(satirlar)), "olcu-INITIAL_FORMS": "0"}
        for i, (kalem, en, boy, adet) in enumerate(satirlar):
            v.update({f"olcu-{i}-kalem": kalem or "", f"olcu-{i}-en_cm": en, f"olcu-{i}-boy_cm": boy,
                      f"olcu-{i}-adet": adet})
        v.update(ek)
        return v

    def _yeni(self, *satirlar, **ek):
        self.client.force_login(self.ofis)
        veri = self._olculer(*satirlar, musteri=self.siparis.musteri.pk, urun="Peluş", teslim_tarihi=ILERI,
                             hali_turu=HaliTuru.objects.get(ad="Suni deri halı").pk, **ek)
        return self.client.post(reverse("siparis_yeni"), veri)

    def test_cok_olculu_siparis_tek_is_emri(self):
        yanit = self._yeni((None, "160", "230", "2"), (None, "200", "300", ""), (None, "", "", ""))
        sp = Siparis.objects.get(urun="Peluş")
        self.assertRedirects(yanit, reverse("siparis_detay", args=[sp.pk]))
        self.assertEqual([k.olcu_metni() for k in sp.kalemler.all()], ["160 × 230 cm ×2", "200 × 300 cm"])
        self.assertEqual((sp.adet, sp.toplam_m2), (3, Decimal("13.36")))
        self.assertEqual(sp.olcu_metni, "160 × 230 ×2 · 200 × 300 cm")
        # bütün ölçüler TEK işte (iş emri): ölçüler ve adetler yan yana
        lot = sp.lotlar.get()
        self.assertEqual((lot.adet, lot.baslangic_m2, lot.olcu_metni), (3, Decimal("13.36"), "160 × 230 ×2 · 200 × 300 cm"))
        gelen = [k for k in uyarilar.gelenler(self.lazer) if k.siparis == sp]
        self.assertEqual([k.tur for k in gelen], ["gelen"])
        self.client.force_login(self.telefon)
        ekran = self.client.get(reverse("istasyon_parca", args=[self.lazer.pk]))
        self.assertContains(ekran, "160 × 230 ×2 · 200 × 300 cm")
        self.client.force_login(self.ofis)
        self.assertContains(self.client.get(reverse("lot_listesi")), "160 × 230 ×2 · 200 × 300 cm")
        # "Yeni iş" ekranından aynı sipariş seçilirse yeni iş açılmaz, bekleyen iş başlar
        islem = servisler.yeni_is_baslat(personel=self.ayse, siparis=sp, asama=self.lazer, kaynaklar=[])
        self.assertEqual(islem.lot, lot)
        # bitirirken her ölçüden kaç halı bittiği sorulur; malzeme bütün iş için bir kez girilir
        sayfa = self.client.get(reverse("islem_bitir", args=[islem.pk]))
        self.assertContains(sayfa, "Hangi ölçüden kaç halı bitti?")
        self.assertContains(sayfa, "200 × 300 cm (1 halı)")
        k1, k2 = sp.kalemler.all()
        servisler.islem_bitir(islem=islem, personel=self.ayse, kesim={"m2": Decimal("15"), "rulo": self.ham},
                              biten_adet={k1.pk: 1, k2.pk: 1})
        lot.refresh_from_db()
        giden = lot.bolunenler.get()
        self.assertEqual((giden.olcu_metni, giden.durum), ("160 × 230 · 200 × 300 cm", "bekliyor"))
        self.assertEqual((lot.olcu_metni, lot.adet, lot.durum), ("160 × 230 cm", 1, "islemde"))
        self.assertEqual(giden.islemler.get().cikis_m2, Decimal("9.68"))  # bitenlerin net m²'si; fark fire
        kalan = lot.islemler.get(bitis__isnull=True)
        # kalan halılar bitirilirken malzeme yeniden zorunlu değil; isteğe bağlı "Ek malzeme" sorulur
        sayfa = self.client.get(reverse("islem_bitir", args=[kalan.pk]))
        self.assertContains(sayfa, "Ek malzeme")
        self.assertNotContains(sayfa, "Kullanılan malzeme <")
        servisler.islem_bitir(islem=kalan, personel=self.ayse)
        lot.refresh_from_db()
        self.assertEqual((lot.durum, lot.bolunenler.count()), ("bekliyor", 1))
        with self.assertRaises(ValidationError):
            servisler.islem_bitir(islem=servisler.islem_baslat(lot=giden, asama=giden.siradaki_asama, personel=self.ayse),
                                  personel=self.ayse, biten_adet={k1.pk: 2})
        # bayi iki halının hazır olmadığını sayıyla görür
        self.assertEqual(sp.bayi_durumu()["toplam"], 3)

    def test_yonetici_islem_geri_al(self):
        self._yeni((None, "100", "150", "1"))
        sp = Siparis.objects.get(urun="Peluş")
        lot = sp.lotlar.get()
        kalan = self.ham.kalan_m2
        # yanlışlıkla başlatıldı → yönetici başlatmayı siler
        islem = servisler.islem_baslat(lot=lot, asama=self.lazer, personel=self.ayse)
        normal = get_user_model().objects.create_user("normal_ofis", password="x", is_staff=True)
        self.client.force_login(normal)
        self.assertEqual(self.client.post(reverse("islem_geri_al", args=[islem.pk])).status_code, 403)
        self.client.force_login(self.ofis)
        self.assertContains(self.client.get(reverse("lot_detay", args=[lot.pk])), "Başlatmayı geri al")
        self.client.post(reverse("islem_geri_al", args=[islem.pk]))
        lot.refresh_from_db()
        sp.refresh_from_db()
        self.assertEqual((lot.islemler.count(), lot.durum, sp.durum), (0, "bekliyor", "acik"))
        # yanlışlıkla bitirildi (stoktan 2 m² düştü) → bitirme geri alınır, malzeme stoğa döner
        islem = servisler.islem_baslat(lot=lot, asama=self.lazer, personel=self.ayse)
        servisler.islem_bitir(islem=islem, personel=self.ayse, kesim={"m2": Decimal("2"), "rulo": self.ham})
        self.ham.refresh_from_db()
        self.assertEqual(self.ham.kalan_m2, kalan - 2)
        self.assertContains(self.client.get(reverse("lot_detay", args=[lot.pk])), "Bitirmeyi geri al")
        self.client.post(reverse("islem_geri_al", args=[islem.pk]))
        islem.refresh_from_db()
        lot.refresh_from_db()
        self.ham.refresh_from_db()
        self.assertEqual((islem.bitis, lot.durum, lot.son_asama), (None, "islemde", self.lazer))
        self.assertEqual(self.ham.kalan_m2, kalan)
        self.assertTrue(lot.is_notlari.filter(metin__startswith="↩ Yönetici geri aldı").exists())
        # yeniden bitirilebilir; yalnız son işlem geri alınır
        servisler.islem_bitir(islem=islem, personel=self.ayse)
        sonraki = servisler.islem_baslat(lot=lot, asama=lot.siradaki_asama, personel=self.ayse)
        self.assertFalse(servisler.geri_alinabilir(islem))
        self.assertTrue(servisler.geri_alinabilir(sonraki))

    def test_siparis_duzenle_olcu_ve_fotograf(self):
        self._yeni((None, "100", "150", "1"), (None, "80", "120", "2"), fotograflar=[self._foto(), self._foto()])
        sp = Siparis.objects.get(urun="Peluş")
        k1, k2 = sp.kalemler.all()
        f1 = sp.fotograflar.first()
        self.assertContains(self.client.get(reverse("siparis_detay", args=[sp.pk])), reverse("siparis_duzenle", args=[sp.pk]))
        sayfa = self.client.get(reverse("siparis_duzenle", args=[sp.pk]))
        self.assertContains(sayfa, 'value="100"')
        veri = self._olculer((k1.pk, "120", "180", "1"), (k2.pk, "", "", ""), (None, "50", "50", "4"),
                             musteri=sp.musteri.pk, urun="Peluş krem", teslim_tarihi=ILERI, foto_sil=[f1.pk],
                             hali_turu=sp.hali_turu_id,
                             fotograflar=[self._foto(), self._foto()])
        y = self.client.post(reverse("siparis_duzenle", args=[sp.pk]), veri)
        self.assertRedirects(y, reverse("siparis_detay", args=[sp.pk]))
        sp.refresh_from_db()
        self.assertEqual(sp.urun, "Peluş krem")
        self.assertEqual([k.olcu_metni() for k in sp.kalemler.all()], ["120 × 180 cm", "50 × 50 cm ×4"])
        lot = sp.lotlar.get()  # ölçüler değişince başlamamış iş güncellenir (tek iş)
        self.assertEqual((lot.baslangic_m2, lot.adet, lot.olcu_metni), (Decimal("3.16"), 5, "120 × 180 · 50 × 50 ×4 cm"))
        self.assertEqual(sp.fotograflar.count(), 3)
        self.assertFalse(sp.fotograflar.filter(pk=f1.pk).exists())
        # başlamış işin satırı silinemez
        k1 = sp.kalemler.first()
        servisler.islem_baslat(lot=lot, asama=self.lazer, personel=self.ahmet)
        k3 = sp.kalemler.last()
        veri = self._olculer((k1.pk, "", "", ""), (k3.pk, "50", "50", "4"), musteri=sp.musteri.pk, urun="X",
                             teslim_tarihi=ILERI, hali_turu=sp.hali_turu_id)
        self.assertContains(self.client.post(reverse("siparis_duzenle", args=[sp.pk]), veri), "silinemez")
        self.assertEqual(sp.kalemler.count(), 2)
        # adedi de değiştirilemez; yeni ölçü satırı yeni iş açar
        veri = self._olculer((k1.pk, "120", "180", "1"), (k3.pk, "50", "50", "6"), musteri=sp.musteri.pk, urun="X",
                             teslim_tarihi=ILERI, hali_turu=sp.hali_turu_id)
        self.assertContains(self.client.post(reverse("siparis_duzenle", args=[sp.pk]), veri), "değiştirilemez")
        veri = self._olculer((k1.pk, "120", "180", "1"), (k3.pk, "50", "50", "4"), (None, "60", "90", "2"),
                             musteri=sp.musteri.pk, urun="X", teslim_tarihi=ILERI, hali_turu=sp.hali_turu_id)
        self.client.post(reverse("siparis_duzenle", args=[sp.pk]), veri)
        self.assertEqual(sorted(l.olcu_metni for l in sp.lotlar.all()), ["120 × 180 · 50 × 50 ×4 cm", "60 × 90 cm ×2"])

    def test_istasyon_notu(self):
        lot = self.yeni_lot(siparis=self.siparis)
        islem = servisler.islem_baslat(lot=lot, asama=self.lazer, personel=self.ayse)
        self.client.force_login(self.telefon)
        ekran = self.client.get(reverse("istasyon_parca", args=[self.lazer.pk]))
        self.assertContains(ekran, reverse("is_notu", args=[lot.pk]))
        sayfa = self.client.get(reverse("is_notu", args=[lot.pk]))
        self.assertNotContains(sayfa, 'name="pin"')
        self.client.post(reverse("is_notu", args=[lot.pk]) + f"?asama={self.lazer.pk}", {"metin": "Kenarda leke vardı"})
        n = lot.is_notlari.get()
        self.assertEqual((n.personel, n.asama, n.metin), (self.ayse, self.lazer, "Kenarda leke vardı"))
        self.assertContains(self.client.get(reverse("istasyon_parca", args=[self.lazer.pk])), "Kenarda leke vardı")
        # bitirirken yazılan açıklama da not olur; ofis sipariş sayfasında görür
        servisler.islem_bitir(islem=islem, personel=self.ayse, aciklama="Biye rengi farklı")
        self.client.force_login(self.ofis)
        detay = self.client.get(reverse("siparis_detay", args=[self.siparis.pk]))
        self.assertContains(detay, "Kenarda leke vardı")
        self.assertContains(detay, "Biye rengi farklı")
        # ortak tablet PIN ister
        self.client.force_login(get_user_model().objects.create_user("ortak_t", password="x"))
        self.assertContains(self.client.post(reverse("is_notu", args=[lot.pk]), {"metin": "x", "personel": self.ahmet.pk,
                                                                                "pin": "0000"}), "PIN hatalı")

    def test_pano_kim_ne_yapti(self):
        zigzag = Asama.objects.get(ad="Zig-zag")
        sp = Siparis.objects.create(musteri=self.siparis.musteri, urun="Halı", teslim_tarihi=timezone.localdate(),
                                    hali_turu=HaliTuru.objects.get(ad__icontains="Suni"), en_cm=Decimal("200"),
                                    boy_cm=Decimal("200"))
        lot = UretimLotu.objects.create(siparis=sp, baslangic_kg=0, baslangic_m2=Decimal("4"))
        rota = [a for a in sp.ilk_asamalar()]
        i = servisler.islem_baslat(lot=lot, asama=rota[0], personel=self.ahmet)
        servisler.islem_bitir(islem=i, personel=self.ayse, kesim={"m2": Decimal("5"), "rulo": self.ham})
        lot.refresh_from_db()
        while lot.durum != "tamamlandi":
            sonraki = lot.siradaki_asama
            i = servisler.islem_baslat(lot=lot, asama=sonraki, personel=self.ahmet)
            servisler.islem_bitir(islem=i, personel=self.ahmet)
            lot.refresh_from_db()
        ozet = {s["personel__ad_soyad"]: s for s in raporlar.bugun_kim_ne_yapti(timezone.localdate())}
        self.assertEqual(ozet["Ayşe"]["islem_sayisi"], 1)  # başlatan Ahmet ama bitiren Ayşe
        self.assertEqual(ozet["Ayşe"]["fire_m2"], Decimal("1"))  # 5 kullanıldı, ölçü 4
        self.assertEqual((ozet["Ahmet"]["biten_hali"], ozet["Ahmet"]["biten_m2"]), (1, Decimal("4")))
        self.assertEqual(ozet["Ahmet"]["fire_m2"], 0)
        self.client.force_login(self.ofis)
        self.assertContains(self.client.get(reverse("pano")), "Biten halı m²")
        self.assertIsNotNone(zigzag)

    def test_eski_sevk_fotograflari_kucultulur(self):
        from datetime import date

        from . import fotograf
        from .models import SiparisFotografi
        self._yeni((None, "100", "100", "1"), fotograflar=[self._foto()])
        sp = Siparis.objects.get(urun="Peluş")
        foto = sp.fotograflar.get()
        eski = foto.resim.size
        Siparis.objects.filter(pk=sp.pk).update(durum="sevk", sevk_tarihi=timezone.localdate() - timedelta(days=100))
        self.assertEqual(fotograf.arsiv_kucult()[0], 0)  # henüz 6 ay olmadı
        Siparis.objects.filter(pk=sp.pk).update(sevk_tarihi=timezone.localdate() - timedelta(days=200))
        adet, kazanc = fotograf.arsiv_kucult()
        foto.refresh_from_db()
        self.assertEqual(adet, 1)
        self.assertTrue(foto.kucultuldu)
        self.assertLess(foto.resim.size, eski)
        from PIL import Image
        with foto.resim.open("rb") as f:
            self.assertEqual(max(Image.open(f).size), fotograf.ARSIV_KENAR)
        self.assertEqual(fotograf.arsiv_kucult()[0], 0)
        # pano günde bir kez çalıştırır
        self.assertIsNotNone(fotograf.gunluk_arsiv_kucult())
        self.assertIsNone(fotograf.gunluk_arsiv_kucult())
        self.assertTrue(SiparisFotografi.objects.filter(pk=foto.pk).exists())
        self.assertIsInstance(date.today(), date)

    def test_sevk_tarihi_yazilir(self):
        self.client.force_login(self.ofis)
        self.client.post(reverse("siparis_durum", args=[self.siparis.pk]), {"durum": "sevk"})
        self.siparis.refresh_from_db()
        self.assertEqual(self.siparis.sevk_tarihi, timezone.localdate())


class OlcuGocuTesti(TemelVeri):
    def test_eski_siparis_ve_isi_satira_baglanir(self):
        import importlib

        from django.apps import apps as gercek
        g = importlib.import_module("uretim.migrations.0028_olcu_satirlari_is_notu")
        eski = Siparis.objects.create(musteri=self.siparis.musteri, urun="Eski", teslim_tarihi=timezone.localdate(),
                                      en_cm=Decimal("200"), boy_cm=Decimal("300"), durum="uretimde")
        lot = self.yeni_lot(siparis=eski)
        acik = Siparis.objects.create(musteri=self.siparis.musteri, urun="Açık", teslim_tarihi=timezone.localdate(),
                                      en_cm=Decimal("100"), boy_cm=Decimal("100"), adet=2)
        g.olculeri_satira_cevir(gercek, None)
        lot.refresh_from_db()
        self.assertEqual(lot.kalem, eski.kalemler.get())
        self.assertEqual(acik.lotlar.get().baslangic_m2, Decimal("2.00"))
        # eski sipariş düzenlenince ikinci iş açılmaz
        servisler.siparis_islerini_ac(eski)
        self.assertEqual(eski.lotlar.count(), 1)



class IstasyonKendiIsiTesti(TemelVeri):
    """İstasyon hesabı yalnız kendi istasyonunu görür; lazerde giren/çıkan ölçü ve fire isteğe bağlı."""

    def setUp(self):
        from .models import HesapAyari
        self.lazer = Asama.objects.get(ad="Lazer kesim 1")
        self.zigzag = Asama.objects.get(ad="Zig-zag")
        self.tel = get_user_model().objects.create_user("ali_tel", password="x")
        HesapAyari.objects.create(kullanici=self.tel, personel=self.ahmet, istasyon=self.lazer)
        self.l1, self.l2 = self.yeni_lot(siparis=self.siparis), self.yeni_lot(siparis=self.siparis)
        servisler.islem_baslat(lot=self.l1, asama=self.lazer, personel=self.ahmet)
        servisler.islem_baslat(lot=self.l2, asama=self.zigzag, personel=self.ayse)

    def test_pano_ve_isler_yalniz_kendi_istasyonu(self):
        self.client.force_login(self.tel)
        pano = self.client.get(reverse("pano"))
        self.assertContains(pano, self.l1.lot_no)
        self.assertNotContains(pano, self.l2.lot_no)
        self.assertNotContains(pano, reverse("istasyon_ekrani", args=[self.zigzag.pk]))
        isler = self.client.get(reverse("lot_listesi"))
        self.assertContains(isler, self.l1.lot_no)
        self.assertNotContains(isler, self.l2.lot_no)
        # yönetici her şeyi görür
        self.client.force_login(get_user_model().objects.create_superuser("y_ki", password="x"))
        pano = self.client.get(reverse("pano"))
        self.assertContains(pano, self.l1.lot_no)
        self.assertContains(pano, self.l2.lot_no)
        self.assertContains(self.client.get(reverse("lot_listesi")), self.l2.lot_no)

    def test_lazerde_giren_cikan_olcu_ve_fire(self):
        lot = self.yeni_lot(siparis=self.siparis)
        self.client.force_login(self.tel)
        yanit = self.client.post(reverse("islem_baslat"), {"lot": lot.pk, "asama": self.lazer.pk,
                                                           "makine": self.makine(self.lazer),
                                                           "giris_en": "140", "giris_boy": "250"})
        self.assertRedirects(yanit, reverse("pano"))
        islem = IslemKaydi.objects.get(lot=lot)
        self.assertEqual((islem.giris_m2, islem.giris_en_cm), (Decimal("3.50"), Decimal("140")))
        sayfa = self.client.get(reverse("islem_bitir", args=[islem.pk]))
        self.assertContains(sayfa, 'name="fire_m2"')
        self.assertContains(sayfa, "140 × 250 cm")
        self.client.post(reverse("islem_bitir", args=[islem.pk]), {"cikis_en": "120", "cikis_boy": "250"})
        islem.refresh_from_db()
        self.assertEqual((islem.cikis_m2, islem.fire_m2), (Decimal("3.00"), Decimal("0.50")))
        # yalnız fire yazılırsa çıkış = giriş − fire
        lot2 = self.yeni_lot(siparis=self.siparis)
        i2 = servisler.islem_baslat(lot=lot2, asama=self.lazer, personel=self.ahmet)
        self.client.post(reverse("islem_bitir", args=[i2.pk]), {"fire_m2": "1,5"})
        i2.refresh_from_db()
        self.assertEqual((i2.giris_m2, i2.cikis_m2), (Decimal("10.00"), Decimal("8.50")))
        # hiçbir şey yazılmazsa giriş aynen geçer; lazer dışı istasyonda ölçü alanı yok
        self.assertNotContains(self.client.get(reverse("islem_baslat") + f"?lot={lot2.pk}"), "Lazer çıkışı")


class IkinciGuncellemeTesti(TasarimStudyosuTesti):
    """Kartela, basit sipariş, bayi görünümü, Bayiler + davet, bildirim, tamir, Nakışlı etiketi."""

    test_bayi_tasarlar_ofis_siparisten_onaylar_bayi_takip_eder = None
    test_ret = None

    def _olcu(self, *satirlar, **ek):
        v = {"olcu-TOTAL_FORMS": str(len(satirlar)), "olcu-INITIAL_FORMS": "0"}
        for i, (en, boy, adet) in enumerate(satirlar):
            v.update({f"olcu-{i}-en_cm": en, f"olcu-{i}-boy_cm": boy, f"olcu-{i}-adet": adet})
        v.update(ek)
        return v

    def test_kartela_ve_rono_adi(self):
        from .models import KatalogSerisi, Renk
        self.assertEqual(Renk.objects.filter(grup="rono").count(), 7)
        self.assertEqual(Renk.objects.filter(grup="bienca", aktif=True).count(), 5)
        self.assertEqual(KatalogSerisi.objects.get(ad="Rono").kartela, "rono")
        self.assertTrue(DeriTuru.objects.filter(ad="Rono").exists())
        self.assertFalse(DeriTuru.objects.filter(ad="Rona").exists())
        from . import parcali
        self.assertEqual(parcali.MALZEME_AD["kahve_keten"], "Rono RN06 Koyu kahve simli")  # 2026-12-15 yeni kartela
        self.assertEqual(parcali._sec("siyah_keten", parcali.MALZEMELER, "x"), "antrasit_keten")

    def test_fotografi_kotu_model_bayide_gorunmez(self):
        from .models import KatalogModeli
        from . import parcali
        # migration 0045 + 0047: kesik/eğik/kopya fotoğraflı modeller bayide gizli; suni deride bayiye yalnız vitrin
        gizli = set(KatalogModeli.objects.filter(bayiye_acik=False).values_list("kod", flat=True))
        self.assertTrue({"BNA-027", "IPS-482", "IPS-484", "PCH-016", "IPS-468", "TOS-040", "IPS-453"} <= gizli)
        suni = KatalogModeli.objects.filter(kod__regex=r"^(RNO|BNA|IPS|PCH)-", bayiye_acik=True)
        import importlib
        acilan = importlib.import_module("uretim.migrations.0051_olcuye_gore_bayiye_ac").ACILAN
        yeni = {k for m in ("0065_yeni_modeller", "0086_yeni_modeller_etali")
                for k in importlib.import_module(f"uretim.migrations.{m}").MODELLER if k[:3] in ("RNO", "BNA", "IPS")}
        self.assertEqual(set(suni.values_list("kod", flat=True)), set(parcali.BAYI_VITRINI) | set(acilan) | yeni)
        for kod in ("IPS-482", "IPS-484", "PCH-016"):
            self.assertNotIn(kod, parcali.SECILI_MODELLER)
        # gri zeminli Rono fotoğrafları beyaz zeminli dosyaya geçti
        self.assertEqual(KatalogModeli.objects.get(kod="RNO-008").resim.name, "katalog/model/b/RNO-008.jpg")
        self.client.force_login(self.bayi_hesap)
        sayfa = self.client.get(reverse("bayi_siparis") + "?tur=suni")
        self.assertContains(sayfa, 'data-kod="IPS-442"')
        self.assertContains(sayfa, 'data-kod="PCH-006"')  # 2026-11-26: ölçüye göre çizilen modeller açıldı
        self.assertNotContains(sayfa, 'data-kod="PCH-016"')
        self.assertNotContains(sayfa, 'data-kod="IPS-482"')
        self.assertNotContains(self.client.get(reverse("bayi_siparis") + "?tur=deri"), 'data-kod="TOS-040"')
        # adresle zorlansa da sipariş açılmaz
        yanit = self.client.post(reverse("bayi_siparis"), self._olcu(("100", "100", "1"), model="IPS-482", renk_notu="Krem"))
        self.assertEqual(yanit.status_code, 302)  # 2026-12-03: kataloğa döner, sipariş açılmaz
        self.assertFalse(Siparis.objects.filter(katalog_modeli__kod="IPS-482").exists())
        self.client.force_login(self.yonetici)
        self.assertContains(self.client.get(reverse("katalog") + "?ara=TOS-052"), "bayide gizli")

    def test_bayi_basit_siparis_ve_gorunum(self):
        from .models import Musteri, Renk
        bayi = Musteri.objects.get(ad="Ankara Bayi")
        bayi.studyo_acik = False
        bayi.save()
        self.client.force_login(self.bayi_hesap)
        self.assertRedirects(self.client.get(reverse("parcali_studyo")), reverse("bayi_siparis"))
        sayfa = self.client.get(reverse("bayi_siparis") + "?tur=suni")
        self.assertContains(sayfa, 'data-kod="RNO-004"')
        self.assertContains(self.client.get(reverse("bayi_siparis") + "?model=RNO-004"), "RN06")  # model sayfası
        self.assertNotContains(self.client.get(reverse("bayi_ana")), reverse("parcali_studyo"))
        # Rono: fotoğraflı model, renkler bölge bölge (kartela)
        yanit = self.client.post(reverse("bayi_siparis"), self._olcu(("160", "230", "2"), ("80", "150", ""),
                                                                     model="RNO-004", bolgeler='{"orta": "RN06"}',
                                                                     notlar="Acele"))
        self.assertRedirects(yanit, reverse("bayi_ana"))
        sp = Siparis.objects.get(musteri=bayi, katalog_modeli__kod="RNO-004")
        self.assertEqual((sp.durum, sp.renk, sp.kalemler.count(), sp.lotlar.count()), ("onay", None, 2, 0))
        self.assertIn("Orta: RN06", sp.renk_notu)
        self.assertContains(self.client.get(reverse("bayi_ana")), "Onay bekliyor")
        # Peluş: renk yazılır
        self.assertContains(self.client.post(reverse("bayi_siparis"), self._olcu(("100", "100", "1"), model="IPS-442")),
                            "Rengi yazın")
        self.client.post(reverse("bayi_siparis"), self._olcu(("100", "100", "1"), model="IPS-442", renk_notu="Krem"))
        self.assertTrue(Siparis.objects.filter(musteri=bayi, renk_notu="Krem").exists())
        # ofis onaylar → her ölçüye iş; bayi istasyonu "Üretimde" olarak görür, "bekliyor" görmez
        self.client.force_login(self.yonetici)
        self.client.post(reverse("siparis_onay", args=[sp.pk]), {"islem": "onayla", "onay-hali_turu": HaliTuru.objects.get(ad="Suni deri halı").pk,
                                                                 "onay-teslim_tarihi": ILERI})
        sp.refresh_from_db()
        self.assertEqual(sp.lotlar.count(), 1)  # iki ölçü tek iş emrinde
        lot = sp.lotlar.first()
        servisler.islem_baslat(lot=lot, asama=lot.siradaki_asama, personel=self.ahmet)
        # ofisin girdiği sipariş de bayide görünür
        Siparis.objects.create(musteri=bayi, urun="WhatsApp siparişi", teslim_tarihi=timezone.localdate())
        self.client.force_login(self.bayi_hesap)
        ana = self.client.get(reverse("bayi_ana")).content.decode()
        self.assertIn("Üretimde · Lazer kesim", ana)
        self.assertIn("WhatsApp siparişi", ana)
        self.assertNotIn("bekliyor</span>", ana.replace("Onay bekliyor</span>", ""))
        self.assertNotIn("çalışılıyor", ana)
        self.assertNotIn(str(self.ahmet), ana)

    def test_bayide_teslim_tarihi_yok_onay_ret_bildirimi(self):
        """2026-12-14: bayi teslim tarihi seçmez (ofis onayda yazar); katalog siparişinde de ofiste onay kutusu;
        onay / ret bayiye mesaj + bildirim olarak gider, ofise 'WhatsApp'tan da haber ver' bağlantısı."""
        from .models import HaliTuru, Musteri, SiparisMesaji
        bayi = Musteri.objects.get(ad="Ankara Bayi")
        bayi.telefon = "0532 111 22 33"
        bayi.save()
        self.client.force_login(self.bayi_hesap)
        sayfa = self.client.get(reverse("bayi_siparis") + "?model=RNO-004")
        self.assertNotContains(sayfa, 'name="teslim"')
        self.assertNotContains(self.client.get(reverse("bayi_foto_siparis")), 'name="teslim"')
        self.assertNotContains(self.client.get(reverse("parcali_studyo")), 'name="istenen_tarih"')
        self.client.post(reverse("bayi_siparis"), self._olcu(("160", "230", "1"), model="RNO-004", bolgeler='{"orta": "RN06"}',
                                                             teslim="2026-01-01", notlar="Kenarı altın olsun"))
        sp = Siparis.objects.get(musteri=bayi, katalog_modeli__kod="RNO-004")
        self.assertEqual(sp.durum, "onay")
        self.assertNotEqual(sp.teslim_tarihi.isoformat(), "2026-01-01")  # gönderilse de alınmaz
        self.assertNotIn("teslim tarihi istemedi", sp.notlar)
        self.assertContains(self.client.get(reverse("bayi_ana")), "teslim tarihi onayda yazılır")
        # ofis: katalog siparişinde de onay kutusu
        self.client.force_login(self.yonetici)
        detay = self.client.get(reverse("siparis_detay", args=[sp.pk]))
        self.assertContains(detay, "Bayi siparişi onay bekliyor")
        self.assertContains(detay, reverse("siparis_onay", args=[sp.pk]))
        self.client.post(reverse("siparis_onay", args=[sp.pk]), {
            "islem": "onayla", "onay-hali_turu": HaliTuru.objects.get(ad="Suni deri halı").pk,
            "onay-teslim_tarihi": ILERI, "onay-ofis_notu": "Altın biye olur"})
        sp.refresh_from_db()
        self.assertEqual(sp.durum, "acik")
        m = SiparisMesaji.objects.get(siparis=sp, bayiden=False)
        self.assertIn("onaylandı", m.metin)
        self.assertIn(ILERI_TR, m.metin)
        self.assertIn("Altın biye olur", m.metin)
        detay = self.client.get(reverse("siparis_detay", args=[sp.pk]))
        self.assertContains(detay, "WhatsApp'tan da haber ver")
        self.assertContains(detay, "wa.me/905321112233")
        self.assertNotContains(self.client.get(reverse("siparis_detay", args=[sp.pk])), "WhatsApp'tan da haber ver")  # bir kez
        # bayi: zil + siparişin mesajı
        self.client.force_login(self.bayi_hesap)
        self.assertContains(self.client.get(reverse("bayi_ana")), "onaylandı")
        # ret
        self.client.post(reverse("bayi_siparis"), self._olcu(("100", "100", "1"), model="IPS-442", renk_notu="Krem"))
        sp2 = Siparis.objects.get(musteri=bayi, renk_notu="Krem")
        self.client.force_login(self.yonetici)
        self.client.post(reverse("siparis_onay", args=[sp2.pk]), {"islem": "reddet", "onay-ofis_notu": "Bu ölçüde yapılamaz"})
        sp2.refresh_from_db()
        self.assertEqual(sp2.durum, "iptal")
        m = SiparisMesaji.objects.get(siparis=sp2, bayiden=False)
        self.assertIn("onaylanmadı", m.metin)
        self.assertIn("Bu ölçüde yapılamaz", m.metin)
        # bayisi olmayan (ofisin girdiği) müşteride mesaj açılmaz
        self.assertFalse(SiparisMesaji.objects.filter(siparis__musteri__bayi_hesaplari__isnull=True).exists())

    def test_siparis_formu_m2_fiyati_pdf_ve_adres(self):
        """2026-12-21: ofis her ölçü satırına m² fiyatı yazar → satır tutarı + toplam; eksik fiyat reddedilir;
        para birimi varsayılanı dolar; form A4 resim + PDF (ofis ve kendi siparişinde bayi indirir); bayi adresi."""
        from decimal import Decimal
        from .models import HaliTuru, Musteri
        bayi = Musteri.objects.get(ad="Ankara Bayi")
        self.client.force_login(self.bayi_hesap)
        self.client.post(reverse("bayi_siparis"), self._olcu(("160", "210", "1"), ("80", "660", "1"), model="RNO-004",
                                                             bolgeler='{"orta": "RN06"}'))
        sp = Siparis.objects.get(musteri=bayi, katalog_modeli__kod="RNO-004")
        k1, k2 = list(sp.kalemler.all())
        suni = HaliTuru.objects.get(ad="Suni deri halı").pk
        self.client.force_login(self.yonetici)
        detay = self.client.get(reverse("siparis_detay", args=[sp.pk]))
        self.assertContains(detay, f'name="onay-fiyat_{k1.pk}"')
        self.assertContains(detay, '<option value="USD" selected')
        temel = {"islem": "odeme", "onay-hali_turu": suni, "onay-teslim_tarihi": ILERI, "onay-para_birimi": "USD",
                 "onay-form_aciklamasi": "Beyaz Rono dıştan gold bienna lazer + 5 cm varak"}
        # bir satırda fiyat eksik → kaydedilmez
        self.client.post(reverse("siparis_onay", args=[sp.pk]), {**temel, f"onay-fiyat_{k1.pk}": "45", f"onay-fiyat_{k2.pk}": ""})
        sp.refresh_from_db()
        self.assertEqual(sp.durum, "onay")
        # ikisi de 45 $ → 3,36 m² × 45 + 5,28 m² × 45 = 388,80 $ (elle yazılan tutar dikkate alınmaz)
        self.client.post(reverse("siparis_onay", args=[sp.pk]), {**temel, f"onay-fiyat_{k1.pk}": "45",
                                                                  f"onay-fiyat_{k2.pk}": "45,00", "onay-tutar": "1"})
        sp.refresh_from_db()
        self.assertEqual(sp.durum, "odeme")
        self.assertEqual(sp.tutar, Decimal("388.80"))
        self.assertEqual(sp.para_birimi, "USD")
        self.assertEqual(sp.form_aciklama, "Beyaz Rono dıştan gold bienna lazer + 5 cm varak")
        k1.refresh_from_db()
        self.assertEqual((k1.birim_fiyat, k1.tutar), (Decimal("45.00"), Decimal("151.20")))
        # fiyat değişir: tutar kutusundan
        self.client.post(reverse("tutar_kaydet", args=[sp.pk]), {"tutar-para_birimi": "USD", f"tutar-fiyat_{k1.pk}": "50",
                                                                 f"tutar-fiyat_{k2.pk}": "45", "tutar-tutar": ""})
        sp.refresh_from_db()
        self.assertEqual(sp.tutar, Decimal("405.60"))
        # PDF ve resim
        pdf = self.client.get(reverse("siparis_formu_dosya", args=[sp.pk, "pdf"]))
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertIn("attachment", pdf["Content-Disposition"])
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertEqual(self.client.get(reverse("siparis_formu_dosya", args=[sp.pk, "exe"])).status_code, 404)
        self.assertContains(self.client.get(reverse("siparis_detay", args=[sp.pk])), "PDF indir")
        from . import siparis_formu_cizim
        satirlar = siparis_formu_cizim.tablo_satirlari(sp)
        self.assertEqual([s[2] for s in satirlar], ["160 × 210", "80 × 660"])
        self.assertEqual(satirlar[1][1], '"')
        self.assertEqual(siparis_formu_cizim.toplam_satirlari(sp)[0][:2], ("TOPLAM (USD)", "405,60 $"))
        self.assertEqual(siparis_formu_cizim.ciz(sp).size, (1654, 2339))
        # bayi adresi (isteğe bağlı)
        self.client.post(reverse("bayi_bilgi", args=[bayi.pk]), {"telefon": "0555 111 22 33", "adres": "Çankaya  Ankara"})
        bayi.refresh_from_db()
        self.assertEqual((bayi.telefon, bayi.adres), ("0555 111 22 33", "Çankaya Ankara"))
        self.assertContains(self.client.get(reverse("bayi_listesi")), "Çankaya Ankara")
        # bayi kendi formunu indirir, başkasınınkini indiremez
        self.client.force_login(self.bayi_hesap)
        self.assertContains(self.client.get(reverse("siparis_formu", args=[sp.pk])),
                            reverse("siparis_formu_dosya", args=[sp.pk, "pdf"]))
        self.assertEqual(self.client.get(reverse("siparis_formu_dosya", args=[sp.pk, "pdf"]))["Content-Type"],
                         "application/pdf")
        baska = Siparis.objects.create(musteri=Musteri.objects.create(ad="Başka"), urun="x", tutar=10,
                                       teslim_tarihi=sp.teslim_tarihi)
        self.assertEqual(self.client.get(reverse("siparis_formu_dosya", args=[baska.pk, "pdf"])).status_code, 404)
        self.assertEqual(self.client.post(reverse("bayi_bilgi", args=[bayi.pk]), {"adres": "x"}).status_code, 302)
        bayi.refresh_from_db()
        self.assertEqual(bayi.adres, "Çankaya Ankara")  # bayi değiştiremez

    def test_odeme_akisi_siparis_formu_sevk_ve_termin(self):
        """2026-12-17: ofis tutarı yazar → 'Ödeme bekleniyor' + bayiye sipariş formu; ödeme gelince kendiliğinden
        üretime + teşekkür mesajı (termin + temsilci telefonu); ödemesiz onay; sevkte eksik ödeme uyarısı ve
        'yola çıktı' mesajı; termin −2 gün ofise bir kez hatırlatma."""
        import datetime
        from django.utils import timezone
        from .models import AtolyeMesaji, HaliTuru, Musteri, SiparisMesaji, SistemAyari
        from .odeme_views import termin_hatirlat
        ayar = SistemAyari.yukle()
        ayar.temsilci_telefon, ayar.banka_bilgisi = "0530 716 91 95", "Örnek Bank\nIBAN: TR00 0000"
        ayar.save()
        bayi = Musteri.objects.get(ad="Ankara Bayi")
        self.client.force_login(self.bayi_hesap)
        self.client.post(reverse("bayi_siparis"), self._olcu(("160", "230", "1"), model="RNO-004", bolgeler='{"orta": "RN06"}'))
        sp = Siparis.objects.get(musteri=bayi, katalog_modeli__kod="RNO-004")
        suni = HaliTuru.objects.get(ad="Suni deri halı").pk
        self.client.force_login(self.yonetici)
        # tutarsız sipariş formu gönderilemez
        self.client.post(reverse("siparis_onay", args=[sp.pk]), {"islem": "odeme", "onay-hali_turu": suni,
                                                                  "onay-teslim_tarihi": ILERI, "onay-para_birimi": "TL"})
        sp.refresh_from_db()
        self.assertEqual(sp.durum, "onay")
        # ön ödeme tutardan büyük olamaz
        self.client.post(reverse("siparis_onay", args=[sp.pk]), {"islem": "odeme", "onay-hali_turu": suni,
                                                                  "onay-teslim_tarihi": ILERI, "onay-para_birimi": "TL",
                                                                  "onay-tutar": "1000", "onay-on_odeme": "2000"})
        sp.refresh_from_db()
        self.assertEqual(sp.durum, "onay")
        self.client.post(reverse("siparis_onay", args=[sp.pk]), {"islem": "odeme", "onay-hali_turu": suni,
                                                                  "onay-teslim_tarihi": ILERI, "onay-para_birimi": "TL",
                                                                  "onay-tutar": "12500", "onay-on_odeme": "5000"})
        sp.refresh_from_db()
        self.assertEqual(sp.durum, "odeme")
        self.assertFalse(sp.lotlar.exists())  # ödeme gelmeden iş açılmaz
        m = SiparisMesaji.objects.filter(siparis=sp, bayiden=False).latest("pk")
        self.assertIn("12.500 TL", m.metin)
        self.assertIn("5.000 TL", m.metin)
        self.assertIn("IBAN: TR00 0000", m.metin)
        self.assertIn(reverse("siparis_formu", args=[sp.pk]), m.metin)
        detay = self.client.get(reverse("siparis_detay", args=[sp.pk]))
        self.assertContains(detay, "Ödeme bekleniyor")
        self.assertContains(detay, reverse("odeme_ekle", args=[sp.pk]))
        self.assertContains(self.client.get(reverse("siparis_listesi") + "?durum=odeme"), sp.siparis_no)
        # bayi: kartta ödeme bekleniyor + sipariş formu
        self.client.force_login(self.bayi_hesap)
        ana = self.client.get(reverse("bayi_ana"))
        self.assertContains(ana, "Ödemeniz bekleniyor")
        form = self.client.get(reverse("siparis_formu", args=[sp.pk]))
        self.assertContains(form, "12.500 TL")  # formun resmi + PDF (2026-12-21)
        self.assertContains(form, reverse("siparis_formu_dosya", args=[sp.pk, "pdf"]))
        resim = self.client.get(reverse("siparis_formu_dosya", args=[sp.pk, "jpg"]))
        self.assertEqual(resim["Content-Type"], "image/jpeg")
        # başka bayinin formu görülemez
        baska = Siparis.objects.create(musteri=Musteri.objects.create(ad="Başka"), urun="x", teslim_tarihi=timezone.localdate(),
                                       tutar=10)
        self.assertEqual(self.client.get(reverse("siparis_formu", args=[baska.pk])).status_code, 404)
        self.client.post(reverse("odeme_ekle", args=[sp.pk]), {"odeme-tutar": "5000", "odeme-yontem": "havale",
                                                               "odeme-tarih": "2026-12-17"})
        self.assertFalse(sp.odemeler.exists())  # bayi ödeme giremez
        # kısmi ödeme: üretime geçmez
        self.client.force_login(self.yonetici)
        self.client.post(reverse("odeme_ekle", args=[sp.pk]), {"odeme-tutar": "2000", "odeme-yontem": "havale",
                                                               "odeme-tarih": "2026-12-17"})
        sp.refresh_from_db()
        self.assertEqual(sp.durum, "odeme")
        self.assertIn("kalan: 3.000 TL", SiparisMesaji.objects.filter(siparis=sp, bayiden=False).latest("pk").metin)
        # ön ödeme tamam → üretime + teşekkür
        self.client.post(reverse("odeme_ekle", args=[sp.pk]), {"odeme-tutar": "3000", "odeme-yontem": "nakit",
                                                               "odeme-tarih": "2026-12-17"})
        sp.refresh_from_db()
        self.assertEqual(sp.durum, "acik")
        self.assertTrue(sp.lotlar.exists())
        tesekkur = SiparisMesaji.objects.filter(siparis=sp, bayiden=False).latest("pk").metin
        self.assertIn("Bizi tercih ettiğiniz için teşekkür ederiz", tesekkur)
        self.assertIn(ILERI_TR, tesekkur)
        self.assertIn("0530 716 91 95", tesekkur)
        self.assertEqual(sp.kalan, 7500)
        # sevk: ödeme eksikse kutu işaretlenmeden olmaz
        self.client.post(reverse("siparis_durum", args=[sp.pk]), {"durum": "sevk", "sevk_bilgisi": "Yurtiçi 123"})
        sp.refresh_from_db()
        self.assertEqual(sp.durum, "acik")
        self.client.post(reverse("siparis_durum", args=[sp.pk]), {"durum": "sevk", "sevk_bilgisi": "Yurtiçi 123",
                                                                  "eksik_tamam": "1", "bitmedi_tamam": "1"})
        sp.refresh_from_db()
        self.assertEqual(sp.durum, "sevk")
        self.assertEqual(sp.sevk_bilgisi, "Yurtiçi 123")
        sevk = SiparisMesaji.objects.filter(siparis=sp, bayiden=False).latest("pk").metin
        self.assertIn("yola çıktı", sevk)
        self.assertIn("Yurtiçi 123", sevk)
        self.assertIn("7.500 TL", sevk)
        # ödemesiz onay
        self.client.force_login(self.bayi_hesap)
        self.client.post(reverse("bayi_siparis"), self._olcu(("100", "100", "1"), model="IPS-442", renk_notu="Krem"))
        sp2 = Siparis.objects.get(musteri=bayi, renk_notu="Krem")
        self.client.force_login(self.yonetici)
        self.client.post(reverse("siparis_onay", args=[sp2.pk]), {"islem": "odeme", "onay-hali_turu": suni,
                                                                   "onay-teslim_tarihi": ILERI, "onay-para_birimi": "USD",
                                                                   "onay-tutar": "400"})
        sp2.refresh_from_db()
        self.assertEqual(sp2.durum, "odeme")
        self.assertIn("$400", SiparisMesaji.objects.filter(siparis=sp2, bayiden=False).latest("pk").metin)
        self.client.post(reverse("odemesiz_onay", args=[sp2.pk]))
        sp2.refresh_from_db()
        self.assertEqual(sp2.durum, "acik")
        self.assertIn("teşekkür ederiz", SiparisMesaji.objects.filter(siparis=sp2, bayiden=False).latest("pk").metin)
        # termin hatırlatması: günde bir, sipariş başına bir kez
        bugun = timezone.localdate()
        Siparis.objects.filter(pk=sp2.pk).update(teslim_tarihi=bugun + datetime.timedelta(days=2))
        self.assertGreaterEqual(termin_hatirlat(), 1)
        hatirlatma = AtolyeMesaji.objects.get(siparis=sp2)
        self.assertEqual(hatirlatma.hedef, "ofis")
        self.assertIn("2 gün sonra", hatirlatma.metin)
        self.assertEqual(termin_hatirlat(), 0)  # aynı gün ikinci kez çalışmaz
        SistemAyari.objects.update(son_termin_hatirlatma=None)
        self.assertEqual(termin_hatirlat(), 0)  # aynı sipariş ikinci kez hatırlatılmaz
        self.assertContains(self.client.get(reverse("mesajlar")), "Termin hatırlatması")
        # ödeme ayarları yalnız yönetici
        self.assertEqual(self.client.get(reverse("odeme_ayarlari")).status_code, 200)
        self.client.force_login(self.ofis)
        self.assertEqual(self.client.get(reverse("odeme_ayarlari")).status_code, 403)

    def test_bayiler_sayfasi_ve_davet(self):
        """2026-12-11: davet mesajı = mağaza bağlantıları + 6 haneli kod; bayi kendi kullanıcı adını ve şifresini koyar."""
        from .models import BayiDavet, Musteri
        self.client.force_login(self.ofis)
        yanit = self.client.post(reverse("bayi_listesi"), {"ad": "İzmir Bayi", "telefon": "0532 111 22 33"})
        davet = BayiDavet.objects.latest("pk")
        self.assertRedirects(yanit, f"{reverse('bayi_listesi')}?davet={davet.pk}")
        self.assertRegex(davet.kod, r"^\d{6}$")
        sayfa = self.client.get(yanit.url)
        self.assertContains(sayfa, "wa.me/905321112233")
        self.assertContains(sayfa, davet.kod_yazisi)
        self.assertContains(sayfa, "apps.apple.com/app/bienna-fur/id6844920841")
        self.assertContains(sayfa, "play.google.com/store/apps/details?id=com.biennafur.uygulama")
        self.assertNotContains(sayfa, reverse("davet_ac", args=[davet.anahtar]))
        k = davet.kullanici
        self.assertEqual((k.username, k.has_usable_password()), ("izmir-bayi", False))
        # ofis hesabı kapatamaz
        m = Musteri.objects.get(ad="İzmir Bayi")
        self.assertEqual(self.client.post(reverse("bayi_hesap", args=[m.pk])).status_code, 403)
        # giriş ekranı: Davet kodum var + Atölyeye yazın
        self.client.logout()
        giris = self.client.get(reverse("login"))
        self.assertContains(giris, reverse("davet_kodu"))
        self.assertContains(giris, "wa.me/905307169195")
        # yanlış kod
        self.assertContains(self.client.post(reverse("davet_kodu"), {"kod": "000000" if davet.kod != "000000" else "111111"}),
                            "geçersiz")
        # doğru kod (boşluklu yazılsa da) → kullanıcı adı + şifre
        yanit = self.client.post(reverse("davet_kodu"), {"kod": davet.kod_yazisi})
        self.assertRedirects(yanit, reverse("davet_hesap"))
        self.assertContains(self.client.get(reverse("davet_hesap")), 'value="izmir-bayi"')
        alinmis = self.client.post(reverse("davet_hesap"), {"kullanici_adi": self.ofis.username.upper(),
                                                           "sifre1": "Hali-2026x", "sifre2": "Hali-2026x"})
        self.assertContains(alinmis, "alınmış")
        self.assertContains(self.client.post(reverse("davet_hesap"), {"kullanici_adi": "izmir hali",
                                                                      "sifre1": "Hali-2026x", "sifre2": "Hali-2026x"}), "boşluk")
        yanit = self.client.post(reverse("davet_hesap"), {"kullanici_adi": "İzmir.Hali", "sifre1": "Hali-2026x",
                                                          "sifre2": "Hali-2026x"})
        self.assertRedirects(yanit, reverse("bayi_ana"))
        k.refresh_from_db()
        self.assertEqual(k.username, "izmir.hali")
        self.assertTrue(k.check_password("Hali-2026x"))
        self.client.logout()
        self.assertContains(self.client.post(reverse("davet_kodu"), {"kod": davet.kod}), "geçersiz")  # tek kullanımlık
        # girişte büyük harf / Türkçe harfle yazsa da girer
        self.assertRedirects(self.client.post(reverse("login"), {"username": "İzmir.Hali", "password": "Hali-2026x"}),
                             reverse("bayi_ana"), fetch_redirect_response=False)
        # bayi şifresini değiştirir
        self.client.post(reverse("sifre_degistir"), {"old_password": "Hali-2026x", "new_password1": "Kilim-7731q",
                                                     "new_password2": "Kilim-7731q"})
        k.refresh_from_db()
        self.assertTrue(k.check_password("Kilim-7731q"))
        # ofis: kullanıcı adı görünür, uygulama bağlantıları (şifresiz), şifresini unutana yeni kod
        self.client.force_login(self.ofis)
        liste = self.client.get(reverse("bayi_listesi"))
        self.assertContains(liste, k.username)
        baglanti = self.client.get(reverse("bayi_listesi") + f"?baglanti={m.pk}").content.decode()
        self.assertIn(f"Kullanıcı adınız: {k.username}", baglanti)
        self.assertNotIn("Kilim-7731q", baglanti)
        self.client.post(reverse("bayi_davet", args=[m.pk]))
        yeni = BayiDavet.objects.latest("pk")
        self.client.logout()
        self.client.post(reverse("davet_kodu"), {"kod": yeni.kod})
        self.assertContains(self.client.get(reverse("davet_hesap")), f'value="{k.username}"')  # unutan adını görür
        self.client.post(reverse("davet_hesap"), {"kullanici_adi": k.username, "sifre1": "Yeni-Sifre-55",
                                                  "sifre2": "Yeni-Sifre-55"})
        k.refresh_from_db()
        self.assertTrue(k.check_password("Yeni-Sifre-55"))
        self.assertFalse(k.check_password("Kilim-7731q"))  # eski şifre çalışmaz
        # süresi dolan kod
        self.client.force_login(self.ofis)
        self.client.post(reverse("bayi_davet", args=[m.pk]))
        eski = BayiDavet.objects.latest("pk")
        BayiDavet.objects.filter(pk=eski.pk).update(son_gecerlilik=timezone.now() - timedelta(minutes=1))
        self.client.logout()
        self.assertContains(self.client.post(reverse("davet_kodu"), {"kod": eski.kod}), "geçersiz")
        # eski bağlantı (önceden gönderilmiş mesajlar) süresi dolunca 410
        self.assertEqual(self.client.get(reverse("davet_ac", args=[eski.anahtar])).status_code, 410)

    def test_bildirim_sifreleme_ve_gonderim(self):
        import base64
        from unittest import mock

        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF

        from . import bildirim
        from .models import BildirimAboneligi
        # tarayıcı tarafı anahtarları
        ua = ec.generate_private_key(ec.SECP256R1())
        ua_acik = ua.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        auth = b"0123456789abcdef"
        b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
        govde = bildirim.sifrele(b'{"x":1}', b64(ua_acik), b64(auth))
        tuz, idlen = govde[:16], govde[20]
        sunucu_acik = govde[21:21 + idlen]
        ortak = ua.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), sunucu_acik))
        h = lambda s, k, i, n: HKDF(algorithm=hashes.SHA256(), length=n, salt=s, info=i).derive(k)
        ikm = h(auth, ortak, b"WebPush: info\x00" + ua_acik + sunucu_acik, 32)
        acik = AESGCM(h(tuz, ikm, b"Content-Encoding: aes128gcm\x00", 16)).decrypt(
            h(tuz, ikm, b"Content-Encoding: nonce\x00", 12), govde[21 + idlen:], None)
        self.assertEqual(acik, b'{"x":1}\x02')
        # abonelik kaydı + yeni bayi siparişinde gönderim
        self.client.force_login(self.ofis)
        self.client.post(reverse("bildirim_abone"), data={"endpoint": "https://fcm.googleapis.com/fcm/send/abc",
                                                          "keys": {"p256dh": b64(ua_acik), "auth": b64(auth)}},
                         content_type="application/json")
        self.assertEqual(BildirimAboneligi.objects.count(), 1)
        self.assertContains(self.client.get(reverse("pano")), "bildirim_durum".replace("_", "/")[:0] + "/bildirim/durum/")
        with mock.patch("urllib.request.urlopen") as urlopen:
            urlopen.return_value.__enter__.return_value = None
            self.client.force_login(self.bayi_hesap)
            self.client.post(reverse("bayi_siparis"), self._olcu(("100", "100", "1"), model="RNO-010", renk="RN01"))
        istek = urlopen.call_args[0][0]
        self.assertEqual(istek.full_url, "https://fcm.googleapis.com/fcm/send/abc")
        self.assertTrue(istek.headers["Authorization"].startswith("vapid t="))
        self.client.force_login(self.ofis)
        durum = self.client.get(reverse("bildirim_durum")).json()
        self.assertEqual(durum["sayi"], Siparis.objects.filter(durum="onay").count())
        self.assertIn("RNO-010", durum["metin"])

    def test_tamir_iade(self):
        biye = Asama.objects.get(ad="Biye")
        lot = self.yeni_lot(siparis=self.siparis)
        UretimLotu.objects.filter(pk=lot.pk).update(durum="tamamlandi")
        Siparis.objects.filter(pk=self.siparis.pk).update(durum="sevk", musteri=self.bayi_hesap.hesap_ayari.musteri)
        self.client.force_login(self.ofis)
        self.assertContains(self.client.get(reverse("siparis_detay", args=[self.siparis.pk])), reverse("tamir_ac", args=[self.siparis.pk]))
        yanit = self.client.post(reverse("tamir_ac", args=[self.siparis.pk]), {
            "neden": "tamir", "kaynak_lot": lot.pk, "aciklama": "Biye söküldü", "istasyonlar": [biye.pk],
            "hata_asama": biye.pk, "hata_personel": self.ayse.pk})
        self.assertRedirects(yanit, reverse("siparis_detay", args=[self.siparis.pk]))
        self.siparis.refresh_from_db()
        self.assertEqual(self.siparis.durum, "tamirde")
        tamir = self.siparis.tamirler.get()
        # Biye ekranına TAMİR olarak düşer
        gelen = [k for k in uyarilar.gelenler(biye) if k.lot == tamir.lot]
        self.assertEqual(len(gelen), 1)
        self.client.force_login(self.yonetici)
        self.assertContains(self.client.get(reverse("istasyon_parca", args=[biye.pk])), "TAMİR")
        # bayi görmez: hâlâ "Sevk edildi"
        self.client.force_login(self.bayi_hesap)
        ana = self.client.get(reverse("bayi_ana"))
        self.assertContains(ana, "Sevk edildi")
        self.assertNotContains(ana, "Tamir")
        # tamir bitince sipariş eski durumuna döner; stok değişmez
        kalan = self.ham.kalan_m2
        i = servisler.islem_baslat(lot=tamir.lot, asama=biye, personel=self.ahmet)
        servisler.islem_bitir(islem=i, personel=self.ahmet)
        self.siparis.refresh_from_db()
        tamir.refresh_from_db()
        self.assertEqual((self.siparis.durum, tamir.bitis is not None, self.ham.kalan_m2), ("sevk", True, kalan))
        ozet = raporlar.tamir_ozeti(timezone.localdate(), timezone.localdate())
        self.assertEqual((ozet["toplam"], ozet["istasyon"], ozet["personel"]), (1, [("Biye", 1)], [("Ayşe", 1)]))

    def test_nakisli_etiketi(self):
        nakisli = HaliTuru.objects.get(ad="Nakışlı halı")
        sp = Siparis.objects.create(musteri=self.siparis.musteri, urun="N", hali_turu=nakisli, teslim_tarihi=timezone.localdate())
        lot = self.yeni_lot(siparis=sp)
        nakis = Asama.objects.get(ad="Nakış")
        i = servisler.islem_baslat(lot=lot, asama=nakis, personel=self.ahmet)
        servisler.islem_bitir(islem=i, personel=self.ahmet)
        lazer = Asama.objects.get(ad="Lazer kesim 1")
        k = [k for k in uyarilar.gelenler(lazer) if k.lot == lot][0]
        self.assertEqual(k.on_islem, "Nakışlı")
        self.client.force_login(self.yonetici)
        self.assertContains(self.client.get(reverse("istasyon_parca", args=[lazer.pk])), "(Nakışlı)")


class FotoModelTesti(TasarimStudyosuTesti):
    """Gerçek fotoğraflı modeller: bölge renkleri fotoğraf üzerinde boyanır, sipariş boyanmış fotoğrafla gider."""

    test_bayi_tasarlar_ofis_siparisten_onaylar_bayi_takip_eder = None
    test_ret = None

    def setUp(self):
        import tempfile

        from django.test import override_settings

        super().setUp()
        self.medya = tempfile.TemporaryDirectory()
        self.ayar = override_settings(MEDIA_ROOT=self.medya.name)
        self.ayar.enable()

    def tearDown(self):
        self.ayar.disable()
        self.medya.cleanup()

    def test_3b_gorunum_yuzey_ve_kabartma(self):
        """2026-11-27: 🧊 3B görünüm — tasarım ekranında ve olduğu gibi siparişte (ölçüye göre resim) yüzey + kabartma."""
        import io
        import json
        from urllib.parse import urlencode

        from PIL import Image

        from . import parcali
        from .bayi_views import olcuye_gore_mu
        kod = parcali.BAYI_VITRINI[0]
        with self.settings(STUDYO_BAYIYE_ACIK=False):
            self.client.force_login(self.bayi_hesap)
            self.assertContains(self.client.get(reverse("parcali_studyo") + f"?hazir={kod}"), 'id="ucb-ac"')
            self.assertContains(self.client.get(reverse("bayi_siparis") + f"?model={kod}"), 'id="ucb-ac"')
            q = urlencode({k: ("" if x is None else x) for k, x in parcali.hazir_degerler(kod).items()})
            yuzey = self.client.get(reverse("parcali_3b", args=["yuzey"]) + "?" + q)
            self.assertEqual((yuzey.status_code, yuzey["Content-Type"]), (200, "image/jpeg"))
            bilgi = json.loads(yuzey["X-Bilgi"])
            resim = Image.open(io.BytesIO(yuzey.content))
            self.assertAlmostEqual(resim.width / resim.height, bilgi["en"] / bilgi["boy"], places=2)  # arka zemin yok
            kabartma = self.client.get(reverse("parcali_3b", args=["kabartma"]) + "?" + q)
            harita = Image.open(io.BytesIO(kabartma.content))
            self.assertEqual((harita.mode, harita.size), ("L", resim.size))
            self.assertGreater(harita.getpixel((int(resim.width * 0.004) + 2, resim.height // 2)), 140)  # biye kabarık
            self.assertEqual(self.client.get(reverse("parcali_3b", args=["baska"]) + "?" + q).status_code, 404)
            olculu = next(k for k in parcali.FOTO_RENK if olcuye_gore_mu(k) and k not in parcali.BAYI_VITRINI)
            adres = reverse("model_olcu_3b", args=[olculu, "yuzey"])
            y = self.client.get(adres + "?en=200&boy=300")
            self.assertEqual(y.status_code, 200)
            self.assertEqual((json.loads(y["X-Bilgi"])["en"], json.loads(y["X-Bilgi"])["boy"]), (200, 300))
            # ölçü yazılmadan da: modelin katalog ölçüsünde
            self.assertEqual(self.client.get(adres).status_code, 200)
            # deri / kürk: katalog fotoğrafından, yazılan ölçünün oranında, kürk kalınlığında
            from .models import KatalogModeli
            from .bayi_views import seri_turu
            from . import foto_temel
            deri = next(m.kod for m in KatalogModeli.objects.filter(aktif=True).select_related("seri")
                        if seri_turu(m.seri) == "deri" and m.kod in foto_temel.KUTU
                        and foto_temel.KUTU[m.kod][4] == "dikdortgen")
            y = self.client.get(reverse("model_olcu_3b", args=[deri, "yuzey"]) + "?en=200&boy=300")
            b = json.loads(y["X-Bilgi"])
            self.assertEqual((y.status_code, b["en"], b["boy"], b["kalinlik"]), (200, 200, 300, 3.0))
            self.assertIn("temsilî", b["not"])
            resim = Image.open(io.BytesIO(y.content))
            self.assertAlmostEqual(resim.width / resim.height, 200 / 300, places=2)
            self.assertNotEqual(resim.convert("L").getpixel((1, resim.height // 2)), 255)  # kenarda beyaz şerit yok
            k = self.client.get(reverse("model_olcu_3b", args=[deri, "kabartma"]))  # ölçüsüz: fotoğraf oranında
            self.assertEqual((k.status_code, k["Content-Type"], json.loads(k["X-Bilgi"])["en"]), (200, "image/png", 160))
            self.assertEqual(self.client.get(reverse("model_olcu_3b", args=["YOK-999", "yuzey"])).status_code, 404)

    def test_katalog_resmi_ortali_esit_payli(self):
        """2026-11-27: katalog fotoğrafında halı ortada değil (IPS-446 sol 66, sağ 36 px) → kartta / büyük görünümde eşit pay."""
        import io

        from PIL import Image, ImageChops

        from .models import KatalogModeli
        model = KatalogModeli.objects.get(kod="IPS-446")
        self.client.force_login(self.bayi_hesap)
        from . import parcali
        vitrin = KatalogModeli.objects.get(kod=parcali.BAYI_VITRINI[0])
        self.assertContains(self.client.get(reverse("bayi_siparis") + "?tur=suni"), vitrin.kesik_kucuk.replace("&", "&amp;"))
        yanit = self.client.get(model.ortali_buyuk)
        self.assertEqual((yanit.status_code, yanit["Content-Type"]), (200, "image/jpeg"))
        resim = Image.open(io.BytesIO(yanit.content)).convert("RGB")
        kutu = ImageChops.difference(resim, Image.new("RGB", resim.size, (255, 255, 255))).convert("L").point(
            lambda q: 255 if q > 40 else 0).getbbox()
        sol, sag = kutu[0], resim.width - kutu[2]
        ust, alt = kutu[1], resim.height - kutu[3]
        self.assertLessEqual(abs(sol - sag), max(4, resim.width * 0.015))
        self.assertLessEqual(abs(ust - alt), max(4, resim.height * 0.015))
        self.assertEqual(self.client.get(reverse("model_ortali_resim", args=["YOK-1"])).status_code, 404)

    def test_bayi_secili_modeli_parcali_studyoda_tasarlar(self):
        from . import parcali
        with self.settings(STUDYO_BAYIYE_ACIK=False):
            self.client.force_login(self.bayi_hesap)
            sayfa = self.client.get(reverse("bayi_siparis") + "?tur=suni")
            self.assertContains(sayfa, 'data-tasarla="1"')
            self.assertNotContains(sayfa, "foto-model/RNO")
            # tasarlanabilenler en üstte kendi bölümünde (2026-12-03: seriler alt alta)
            self.assertContains(sayfa, 'id="seri-tasarla"')
            self.assertLess(sayfa.content.decode().index('id="seri-tasarla"'), sayfa.content.decode().index('Fotoğraftaki gibi'))
            kod = parcali.BAYI_VITRINI[0]
            studyo = self.client.get(reverse("parcali_studyo") + f"?hazir={kod}")
            self.assertEqual(studyo.status_code, 200)
            self.assertNotContains(studyo, 'data-kod="IPS-462"')  # yalnız seçili modeller
            self.assertRedirects(self.client.get(reverse("parcali_studyo") + "?hazir=IPS-462"), reverse("bayi_siparis"),
                                 fetch_redirect_response=False)
            v = parcali.temizle(parcali.hazir_degerler(kod))
            veri = {k: ("on" if x is True else x) for k, x in v.items() if x not in (None, False)}
            veri.update({"adet": "1"})
            self.assertRedirects(self.client.post(reverse("parcali_studyo"), veri), reverse("bayi_ana"))
            self.assertTrue(Siparis.objects.filter(durum="onay", tasarim__veri__katalog=kod).exists())
            self.client.force_login(self.ofis)
            self.assertContains(self.client.get(reverse("pano")), "Bugün kim ne yaptı")

    def test_yeni_bayi_duzeni_ve_stüdyo_yalniz_yonetici(self):
        with self.settings(STUDYO_BAYIYE_ACIK=False):
            self.client.force_login(self.bayi_hesap)
            for ad in ("parcali_studyo", "tasarim_studyo"):
                self.assertRedirects(self.client.get(reverse(ad)), reverse("bayi_siparis"), fetch_redirect_response=False)
            secim = self.client.get(reverse("bayi_siparis"))
            self.assertContains(secim, "Suni deri halı")
            self.assertContains(secim, "?tur=deri")
            self.assertNotContains(self.client.get(reverse("bayi_ana")), reverse("parcali_studyo"))
            suni = self.client.get(reverse("bayi_siparis") + "?tur=suni").content.decode()
            deri = self.client.get(reverse("bayi_siparis") + "?tur=deri").content.decode()
            self.assertIn('data-kod="RNO-010"', suni)
            self.assertNotIn('data-kod="TOS-036"', suni)
            self.assertIn('data-kod="TOS-036"', deri)
            self.assertNotIn('data-kod="RNO-010"', deri)
            self.client.force_login(self.ofis)
            self.assertRedirects(self.client.get(reverse("parcali_studyo")), reverse("pano"), fetch_redirect_response=False)
            self.client.force_login(self.yonetici)
            self.assertEqual(self.client.get(reverse("parcali_studyo")).status_code, 200)

    def test_boyama_ve_fikirler(self):
        from . import foto_model
        from .models import KatalogModeli
        self.assertEqual(set(KatalogModeli.objects.filter(kod__in=foto_model.MODELLER).values_list("kod", flat=True)),
                         set(foto_model.MODELLER))
        for kod in foto_model.MODELLER:
            asil = foto_model.secim_temizle(kod, {})
            fikirler = foto_model.fikirler(kod)
            self.assertGreaterEqual(len(fikirler), 6 if foto_model.MODELLER[kod].get("kaynak") != "katalog" else 2)
            self.assertNotIn(asil, fikirler)
            resim = foto_model.boya(kod, fikirler[0], 200)
            self.assertEqual(resim.width, 200)
        # geçersiz renk fotoğraftakine döner; metal yalnız desen bölgesinde, gümüş iplik yok
        secim = foto_model.secim_temizle("RNO-010", {"dis": "ALTIN", "bant": "BN04", "orta": "XX"})
        self.assertEqual(secim, {"dis": "RN06", "bant": "BN04", "orta": "RN06", "nakis_motif": "", "nakis_iplik": "bej"})
        self.assertIn("gumus", foto_model.secenekler(foto_model.IPLIK))
        self.assertTrue({"ALTIN", "GUMUS"} <= set(foto_model.secenekler(foto_model.DESEN)))
        self.assertEqual(foto_model.metin("RNO-006", foto_model.secim_temizle("RNO-006", {"iplik": "kahve"})),
                         "Zemin: RN03 · Nakış şeridi: RN07 · Nakış ipliği: Kahve")
        # renk değişince resim değişir; aynı seçim önbellekten gelir
        a = foto_model.jpeg("RNO-012", foto_model.secim_temizle("RNO-012", {}), 260)
        b = foto_model.jpeg("RNO-012", foto_model.secim_temizle("RNO-012", {"bant": "RN06"}), 260)
        self.assertNotEqual(a, b)
        self.assertEqual(b, foto_model.jpeg("RNO-012", foto_model.secim_temizle("RNO-012", {"bant": "RN06"}), 260))

    def test_katalog_fotograflari_desen_ve_motif(self):
        from . import foto_model
        katalog = [k for k, m in foto_model.MODELLER.items() if m.get("kaynak") == "katalog"]
        self.assertEqual(len(katalog), 31)
        for kod in ("BNA-004", "BNA-010", "RNO-002", "BNA-017"):
            self.assertEqual(foto_model.boya(kod, foto_model.fikirler(kod)[0], 120).width, 120)
        # lazer deseni ve nakış motifi değişir; geçersiz kod fotoğraftakine döner
        secim = foto_model.secim_temizle("BNA-003", {"desen_kodu": "DB015", "desen": "ALTIN"})
        self.assertEqual(secim["desen_kodu"], "DB015")
        self.assertEqual(foto_model.secim_temizle("BNA-003", {"desen_kodu": "DB002"})["desen_kodu"], "")  # gizli desen
        self.assertNotEqual(foto_model.jpeg("BNA-003", secim, 260),
                            foto_model.jpeg("BNA-003", foto_model.secim_temizle("BNA-003", {"desen": "ALTIN"}), 260))
        m = foto_model.secim_temizle("RNO-006", {"motif": "75.01", "iplik": "kahve"})
        self.assertIn("Nakış: 75.01", foto_model.metin("RNO-006", m))
        self.assertEqual(foto_model.secim_temizle("RNO-006", {"motif": "59.02"})["motif"], "")  # marka logosu yok
        self.assertEqual(foto_model.boya("RNO-006", m, 200).width, 200)

    def test_aile_kurallari_nakisli_bant_ve_yeni_modeller(self):
        from . import foto_model
        from .models import KatalogModeli, Renk
        self.assertTrue(Renk.objects.filter(kod="BN05", aktif=True).exists())  # Bienca 5 renk (2026-11-09 BN05 geri)
        self.assertTrue(KatalogModeli.objects.filter(kod__in=["BNA-027", "BNA-028", "RNO-013"]).count() == 3)
        # zemin kendi ailesinde: Rono zemine Bienca/metal olmaz, Rono halıdaki banda Bienca olur
        s = foto_model.secim_temizle("RNO-010", {"orta": "BN01", "bant": "BN04", "dis": "RN08"})
        self.assertEqual((s["orta"], s["bant"], s["dis"]), ("RN06", "BN04", "RN06"))
        self.assertEqual(foto_model.secim_temizle("BNA-005", {"orta": "RN03"})["orta"], "BN03")
        # nakışlı bant: bant Rono olur, lazer deseni kalkar, siparişe yazılır
        s = foto_model.secim_temizle("BNA-003", {"nakis_motif": "61.01", "nakis_iplik": "altin", "desen_kodu": "DB001",
                                                 "desen": "ALTIN"})
        self.assertTrue(s["desen"].startswith("RN"))
        self.assertEqual(s["desen_kodu"], "")
        self.assertIn("Nakışlı bant: 61.01", foto_model.metin("BNA-003", s))
        self.assertEqual(foto_model.boya("BNA-003", s, 200).width, 200)
        # nakışlı Rono yakın görünüm: motif ve iplik değişir
        s = foto_model.secim_temizle("RNO-013", {"motif": "75.01", "iplik": "altin", "zemin": "RN06"})
        self.assertNotEqual(foto_model.jpeg("RNO-013", s, 260), foto_model.jpeg("RNO-013", foto_model.secim_temizle("RNO-013", {}), 260))
        for kod in ("BNA-027", "BNA-028"):
            self.assertEqual(foto_model.boya(kod, foto_model.fikirler(kod)[0], 150).width, 150)

    def test_ayni_olcu_halilar_tek_tek_gecer(self):
        from .models import Musteri
        lazer = Asama.objects.get(ad="Lazer kesim 1")
        sp = Siparis.objects.create(musteri=Musteri.objects.create(ad="Beşli"), urun="x", teslim_tarihi=timezone.localdate())
        servisler.kalemleri_kaydet(sp, [(None, Decimal("100"), Decimal("150"), 5)])
        servisler.siparis_islerini_ac(sp)
        lot = sp.lotlar.get()
        self.assertEqual(lot.adet, 5)
        islem = servisler.islem_baslat(lot=lot, asama=lazer, personel=self.ahmet)
        # ekranda "Kaç halı bitti?" sorulur; 2 tanesi biter → ayrı iş olarak sıradaki istasyona geçer
        self.client.force_login(self.ofis_kullanici if hasattr(self, "ofis_kullanici") else
                                get_user_model().objects.create_superuser("bes-yonetici", password="x"))
        self.assertContains(self.client.get(reverse("islem_bitir", args=[islem.pk])), "Kaç halı bitti?")
        servisler.islem_bitir(islem=islem, personel=self.ahmet, biten_adet=2)
        lot.refresh_from_db()
        yeni = lot.bolunenler.get()
        self.assertEqual((lot.adet, yeni.adet), (3, 2))
        self.assertEqual(yeni.lot_no, f"{lot.lot_no}/2")
        self.assertEqual(yeni.durum, "bekliyor")
        self.assertEqual(yeni.son_asama, lazer)
        self.assertTrue(lot.islemler.filter(bitis__isnull=True).exists())  # kalan 3 halı lazerde sürüyor
        self.assertEqual(lot.mevcut_m2 + yeni.mevcut_m2, Decimal("7.50"))
        self.assertIn("×2", yeni.olcu_metni)
        # kalanların hepsi bitince bölünme olmaz; yeni iş numarası da bozulmaz
        servisler.islem_bitir(islem=lot.islemler.get(bitis__isnull=True), personel=self.ahmet, biten_adet=3)
        self.assertEqual(lot.bolunenler.count(), 1)
        self.assertTrue(UretimLotu.objects.create(baslangic_kg=0, baslangic_m2=1).lot_no.endswith("2"))
        with self.assertRaises(ValidationError):
            servisler.islem_bitir(islem=servisler.islem_baslat(lot=yeni, asama=Asama.objects.get(ad="Zig-zag"),
                                                               personel=self.ahmet), personel=self.ahmet, biten_adet=9)

    def test_raporda_hali_sayisi_bolunen_iste_de_dogru(self):
        """2026-12-31: 'İşlem' iş sayısıdır, 'Halı' o işlerdeki halı sayısı; iş sonradan bölünse de lazerdeki sayı değişmez."""
        from importlib import import_module
        from io import BytesIO

        from django.apps import apps
        from openpyxl import load_workbook

        lazer, zigzag = Asama.objects.get(ad="Lazer kesim 1"), Asama.objects.get(ad="Zig-zag")
        sp = Siparis.objects.create(musteri=self.siparis.musteri, urun="x", teslim_tarihi=timezone.localdate())
        servisler.kalemleri_kaydet(sp, [(None, Decimal("100"), Decimal("150"), 5)])
        servisler.siparis_islerini_ac(sp)
        lot = sp.lotlar.get()
        servisler.islem_bitir(islem=servisler.islem_baslat(lot=lot, asama=lazer, personel=self.ahmet), personel=self.ahmet)
        servisler.islem_baslat(lot=lot, asama=zigzag, personel=self.ayse)
        for adet in (2, 1, 2):  # zig-zagda parça parça biter: IS-…/2 (2 halı), IS-…/3 (1), kalan (2)
            servisler.islem_bitir(islem=lot.islemler.get(bitis__isnull=True), personel=self.ayse, biten_adet=adet)
        bugun = timezone.localdate()

        def oku():
            return {s["personel__ad_soyad"]: (s["islem_sayisi"], s["hali_sayisi"], s["cikis_m2"])
                    for s in raporlar.personel_ozeti(bugun, bugun)}

        beklenen = {"Ahmet": (1, 5, Decimal("7.50")), "Ayşe": (3, 5, Decimal("7.50"))}
        self.assertEqual(oku(), beklenen)
        # eski kayıtlar güncellemede bir kez doldurulur: aynı sonuç
        IslemKaydi.objects.update(hali_adedi=None)
        import_module("uretim.migrations.0090_islem_hali_adedi").doldur(apps)
        self.assertEqual(oku(), beklenen)

        self.client.force_login(get_user_model().objects.create_superuser("rapor-yonetici", password="x"))
        self.assertContains(self.client.get(reverse("rapor")), '<td class="sayi">3</td><td class="sayi">5</td>', count=3)  # personel, aşama, istasyon tabloları
        kitap = load_workbook(BytesIO(self.client.get(reverse("rapor_excel")).content))
        self.assertEqual([h.value for h in kitap["Personel"][1]][:3], ["Personel", "İşlem", "Halı"])
        self.assertEqual([h.value for h in kitap["Personel"][3]][:3], ["Ayşe", 3, 5])

    def test_duzeltme_yetkisi_lazer_tableti(self):
        from .models import DuzeltmeKaydi, HesapAyari, Musteri
        lazer = Asama.objects.get(ad="Lazer kesim 1")
        zigzag = Asama.objects.get(ad="Zig-zag")
        tablet = get_user_model().objects.create_user("lazer-tablet-1", password="x")
        HesapAyari.objects.create(kullanici=tablet, istasyon=lazer, duzeltme_yetkisi=True)
        baska = get_user_model().objects.create_user("biye-tablet", password="x")
        HesapAyari.objects.create(kullanici=baska)
        sp = Siparis.objects.create(musteri=Musteri.objects.create(ad="Çift"), urun="x", teslim_tarihi=timezone.localdate())
        servisler.kalemleri_kaydet(sp, [(None, Decimal("100"), Decimal("150"), 1)])
        servisler.siparis_islerini_ac(sp)
        lot = sp.lotlar.get()
        islem = servisler.islem_baslat(lot=lot, asama=lazer, personel=self.ahmet)
        # yetkisiz tablet: düğme yok, istek reddedilir
        self.client.force_login(baska)
        self.assertNotContains(self.client.get(reverse("lot_detay", args=[lot.pk])), "Bu işi iptal et")
        self.assertEqual(self.client.post(reverse("is_iptal", args=[lot.pk]), {"neden": "x"}).status_code, 403)
        # yetkili lazer tableti: başlatmayı geri alır, işi iptal eder
        self.client.force_login(tablet)
        sayfa = self.client.get(reverse("lot_detay", args=[lot.pk]))
        self.assertContains(sayfa, "Başlatmayı geri al")
        self.assertContains(sayfa, "siparişini iptal et")
        self.client.post(reverse("islem_geri_al", args=[islem.pk]))
        self.assertEqual(lot.islemler.count(), 0)
        self.client.post(reverse("is_iptal", args=[lot.pk]), {"neden": "iki kez girildi"})
        lot.refresh_from_db()
        self.assertEqual(lot.durum, "iptal")
        kayit = DuzeltmeKaydi.objects.get(tur="is_iptal")
        self.assertEqual((kayit.kullanici, kayit.neden), (tablet, "iki kez girildi"))
        # yönetici geri açar
        self.client.force_login(self.yonetici)
        self.assertContains(self.client.get(reverse("duzeltmeler")), "iki kez girildi")
        self.client.post(reverse("duzeltmeler"), {"kayit": kayit.pk})
        lot.refresh_from_db()
        self.assertEqual(lot.durum, "bekliyor")
        # zig-zag'a geçmiş iş tabletten düzeltilemez; sipariş de iptal edilemez
        i1 = servisler.islem_baslat(lot=lot, asama=lazer, personel=self.ahmet)
        servisler.islem_bitir(islem=i1, personel=self.ahmet)
        servisler.islem_baslat(lot=lot, asama=zigzag, personel=self.ahmet)
        self.assertFalse(servisler.duzeltebilir(tablet, lot))
        self.assertFalse(servisler.siparis_iptal_edilebilir(tablet, sp))
        self.assertTrue(servisler.duzeltebilir(self.yonetici, lot))
        # çift sipariş: yalnız lazer/nakış/kaplamadaki işleriyle iptal
        sp2 = Siparis.objects.create(musteri=sp.musteri, urun="çift", teslim_tarihi=timezone.localdate())
        servisler.kalemleri_kaydet(sp2, [(None, Decimal("100"), Decimal("150"), 1), (None, Decimal("80"), Decimal("120"), 1)])
        servisler.siparis_islerini_ac(sp2)
        self.client.force_login(tablet)
        self.client.post(reverse("siparis_iptal_tablet", args=[sp2.lotlar.first().pk]), {"neden": "çift sipariş"})
        sp2.refresh_from_db()
        self.assertEqual(sp2.durum, "iptal")
        self.assertFalse(sp2.lotlar.exclude(durum="iptal").exists())

    def test_bayi_fotograf_ekler_ve_yalniz_kendininkini_gorur(self):
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        from .models import Musteri

        def foto():
            t = io.BytesIO()
            Image.new("RGB", (800, 600), (120, 100, 90)).save(t, "JPEG")
            return SimpleUploadedFile("oda.jpg", t.getvalue(), content_type="image/jpeg")

        self.client.force_login(self.bayi_hesap)
        v = {"olcu-TOTAL_FORMS": "1", "olcu-INITIAL_FORMS": "0", "olcu-0-en_cm": "160", "olcu-0-boy_cm": "230",
             "olcu-0-adet": "1", "model": "RNO-010", "bolgeler": "{}", "renk": "RN06"}
        self.assertContains(self.client.post(reverse("bayi_siparis"), {**v, "fotograflar": [foto() for _ in range(4)]}),
                            "En çok 3")
        self.assertRedirects(self.client.post(reverse("bayi_siparis"), {**v, "fotograflar": [foto(), foto()]}),
                             reverse("bayi_ana"))
        sp = Siparis.objects.get(musteri=Musteri.objects.get(ad="Ankara Bayi"), katalog_modeli__kod="RNO-010")
        self.assertEqual(sp.fotograflar.count(), 2)  # bayinin 2 fotoğrafı (boyama kapalı)
        url = sp.fotograflar.last().resim.url
        self.assertContains(self.client.get(reverse("bayi_ana")), url)
        yanit = self.client.get(url)
        self.assertEqual(yanit.status_code, 200)
        self.assertTrue(b"".join(yanit.streaming_content))  # sonuna kadar okununca dosya kapanır (Windows)
        # başka müşterinin fotoğrafı bayiye kapalı
        baska = Siparis.objects.create(musteri=Musteri.objects.create(ad="Başka"), urun="x", teslim_tarihi=timezone.localdate())
        f = fotograf_kaydet = __import__("uretim.fotograf", fromlist=["kaydet"]).kaydet(baska, foto().read())
        self.assertEqual(self.client.get(f.resim.url).status_code, 404)

    def test_bayi_fotografli_siparis(self):
        from .models import Musteri
        self.client.force_login(self.bayi_hesap)
        sayfa = self.client.get(reverse("bayi_siparis") + "?tur=suni")
        self.assertContains(sayfa, 'data-kod="RNO-010"')
        self.assertContains(self.client.get(reverse("bayi_siparis") + "?model=RNO-010"), "foto-modeller")
        resim = self.client.get(reverse("foto_model_resmi", args=["RNO-010"]) + "?bant=BN01&w=k")
        self.assertEqual((resim.status_code, resim["Content-Type"]), (200, "image/jpeg"))
        self.assertEqual(self.client.get(reverse("foto_model_resmi", args=["XYZ"])).status_code, 404)
        v = {"olcu-TOTAL_FORMS": "1", "olcu-INITIAL_FORMS": "0", "olcu-0-en_cm": "160", "olcu-0-boy_cm": "230",
             "olcu-0-adet": "1", "model": "RNO-010", "bolgeler": '{"dis": "RN03", "bant": "BN01", "orta": "RN03"}'}
        self.assertRedirects(self.client.post(reverse("bayi_siparis"), v), reverse("bayi_ana"))
        sp = Siparis.objects.get(musteri=Musteri.objects.get(ad="Ankara Bayi"), katalog_modeli__kod="RNO-010")
        self.assertEqual(sp.renk_notu, "Dış bant: RN03 · Eskitme bant: BN01 · Orta: RN03")
        self.assertIn("Renkler:", sp.notlar)
        self.assertEqual(sp.fotograflar.count(), 1)
        # ofis siparişte boyanmış fotoğrafı görür
        self.client.force_login(self.yonetici)
        self.assertContains(self.client.get(reverse("siparis_detay", args=[sp.pk])), sp.fotograflar.first().resim.url)


class KartelaStudyoTesti(TasarimStudyosuTesti):
    """Rono / Bienca modelleri yalnız kendi kartelasıyla (+ ince çizgi metalik) değiştirilir; fikir ver modeli korur."""

    test_bayi_tasarlar_ofis_siparisten_onaylar_bayi_takip_eder = None
    test_ret = None

    def test_hazir_modeller_kartelada(self):
        from . import parcali
        for kod in parcali.HAZIR:
            on = parcali.seri_kartelasi(kod)
            if not on:
                continue
            v = parcali.hazir_degerler(kod)
            izinli = set(parcali.kartela_secenekleri(on)) | {m for l in parcali.KARTELA_MALZEMELERI.values() for m in l}
            for alan in parcali.MALZEME_ALANLARI:
                # zemin serinin kartelasında; yalnız katalog fotoğrafında ortası başka malzeme olan model kendi ortasını korur
                # (2026-12-10: kullanıcı peluş / öteki kartelayı seçebilir, hazır model yine kendi kartelasıyla açılır)
                kendi = [parcali.FOTO_RENK[kod]["zemin"]] if kod in parcali.FOTO_RENK else []
                bordur = izinli | (set(parcali.AILE_MALZEMELERI[on]["bordur"])
                                   if alan in parcali.kullanilan_malzeme_alanlari(v) else set())
                self.assertIn(v[alan], parcali.KARTELA_MALZEMELERI[on] + kendi if alan == "zemin" else bordur, f"{kod} {alan}")
            v2 = parcali.temizle({**v, "zemin": "pelus_krem", "katalog": kod})
            self.assertEqual(v2["zemin"], "pelus_krem", kod)
            self.assertIn(v["kenar_renk"], sorted(izinli) + parcali.METALIK, kod)
        # kartelalı modelde dışarıdan gelen yanlış malzeme düzeltilir; serbest tasarımda dokunulmaz
        v = parcali.temizle({"duzen": "halkali", "katalog": "BNA-005", "zemin": "pelus_taba", "halka_sayisi": 1,
                             "h1_malzeme": "gumus", "kenar_renk": "siyah"})
        self.assertEqual((v["zemin"], v["h1_malzeme"]), ("bienca_bn02", "gumus"))
        self.assertIn(v["kenar_renk"], parcali.KARTELA_MALZEMELERI["BNA"])
        v = parcali.temizle({"duzen": "halkali", "zemin": "pelus_taba", "kenar_renk": "siyah"})
        self.assertEqual((v["zemin"], v["kenar_renk"]), ("pelus_taba", "siyah"))

    def test_fikir_secili_modeli_korur(self):
        from . import parcali
        taban = parcali.hazir_degerler("RNO-004")
        self.client.force_login(self.bayi_hesap)
        liste = self.client.get(reverse("parcali_fikir"), {"en": "160", "boy": "230", "katalog": "RNO-004"}).json()
        self.assertEqual(len(liste), 6)
        renkler = set()
        for f in liste:
            v = f["v"]
            self.assertEqual((v["katalog"], v["halka_sayisi"], v["h1_tur"], v["h2_desen"]),
                             ("RNO-004", taban["halka_sayisi"], taban["h1_tur"], taban["h2_desen"]))
            self.assertIn(v["zemin"], parcali.KARTELA_MALZEMELERI["RNO"])
            self.assertIn(v["h1_malzeme"], parcali.kartela_secenekleri("RNO") + parcali.KARTELA_MALZEMELERI["BNA"])
            renkler.add(v["zemin"])
            self.assertTrue(f["baslik"].startswith("RNO-004"))
        self.assertGreater(len(renkler), 2)
        # model seçmeden Bienca sekmesindeyken: serbest ama Bienca kartelası
        liste = self.client.get(reverse("parcali_fikir"), {"seri": "BNA"}).json()
        self.assertTrue(all(f["v"]["zemin"] in parcali.KARTELA_MALZEMELERI["BNA"] for f in liste))
        # önizleme: Bienca dokusu ve kartela renginden kenar çizilir
        v = parcali.hazir_degerler("BNA-005")
        self.assertEqual(self.client.get(reverse("parcali_onizleme_resmi"), {**v, "b": 300}).status_code, 200)
        sayfa = self.client.get(reverse("parcali_studyo"), {"hazir": "RNO-004"})
        self.assertContains(sayfa, 'data-grup="RNO"')
        self.assertContains(sayfa, "Bienca BN01 Krem &amp; altın varak")
        self.assertNotContains(self.client.get(reverse("bayi_siparis") + "?tur=suni"), "Renklerini değiştir")


class FotoTemelTesti(TestCase):
    """Katalog modelinde değişmeyen parçalar katalog fotoğrafından, değişen parça çizimden (2026-11-16)."""

    def setUp(self):
        from . import foto_temel, parcali
        from .parcali_views import _desen_kodlari

        self.ft, self.pc = foto_temel, parcali
        self.temizle = lambda d: parcali.temizle(d, _desen_kodlari())

    def test_yalniz_degisen_bordur(self):
        b = self.pc.hazir_degerler("BNA-001")
        v = self.temizle({**b, "h1_malzeme": "bienca_bn04"})
        # dış bordür değişince biye de çizilir (eski bordür biyenin yanından görünmesin)
        self.assertEqual(self.ft.degisenler(v, self.ft.referans("BNA-001", v["en"], v["boy"])), {("h", 1), "kenar"})
        v2 = self.temizle({**b, "zemin": "bienca_bn03"})
        self.assertIn("zemin", self.ft.degisenler(v2, self.ft.referans("BNA-001", v2["en"], v2["boy"])))
        self.assertNotIn(("h", 1), self.ft.degisenler(v2, self.ft.referans("BNA-001", v2["en"], v2["boy"])))

    def test_orta_fotograftan_kalir(self):
        """Bordür rengi değişince halının ortası (zemin) değişmemiş hâliyle aynı kalır."""
        b = self.pc.hazir_degerler("IPS-452")
        ayni = self.ft.bilesik(self.temizle(b), 400)
        degisik = self.ft.bilesik(self.temizle({**b, "h1_malzeme": "altin"}), 400)
        self.assertIsNotNone(degisik)
        W, H = ayni.size
        nokta = (W // 2 - W // 6, H // 2 - H // 6)  # zeminde, madalyonun dışında
        self.assertEqual(ayni.getpixel(nokta), degisik.getpixel(nokta))
        kenar = (W // 2, int(H * 0.08))  # üst bordürün içi
        self.assertNotEqual(ayni.getpixel(kenar), degisik.getpixel(kenar))

    def test_yapi_degisince_de_fotograf(self):
        """Ara bant / bordür genişliği, bordür ekleme-çıkarma, madalyon çapı değişince de fotoğraf esas kalır;
        yalnız şekil (dikdörtgen ↔ oval) değişince ya da katalog modeli yoksa bütün halı çizilir."""
        b = self.pc.hazir_degerler("IPS-476")
        for d in ({"a1_gen": 5}, {"a1_gen": 25}, {"h1_gen": 12}, {"halka_sayisi": 1}, {"halka_sayisi": 3},
                  {"madalyon": "yok"}, {"madalyon_cap": 50}):
            self.assertIsNotNone(self.ft.bilesik(self.temizle({**b, **d}), 300), d)
        self.assertIsNone(self.ft.bilesik(self.temizle({**b, "sekil": "oval"}), 300))
        self.assertIsNone(self.ft.bilesik(self.temizle({**b, "katalog": ""}), 300))

    def test_ara_bant_degisince_ozet(self):
        b = self.pc.hazir_degerler("IPS-476")
        v = self.temizle({**b, "a1_gen": 25})
        d = self.ft.degisenler(v, self.ft.referans("IPS-476", v["en"], v["boy"]))
        self.assertNotIn("zemin", d)  # ara bant fotoğraftan esnetilir, zemin çizilmez
        self.assertNotIn(("h", 2), d)

    def test_sinirlar_ic_ice_gecmez(self):
        for kod in self.ft.HALKA:
            ref = self.ft.referans(kod)
            for kenar, cizgiler in self.ft._kenar_olculeri(kod, ref).items():
                for a, b in zip(cizgiler, cizgiler[1:]):
                    self.assertGreater(b[0], a[0], (kod, kenar))
                    self.assertGreater(b[1], a[1], (kod, kenar))

    def test_olcu_degisince_de_fotograf(self):
        b = self.pc.hazir_degerler("PCH-002")
        for en, boy in ((200, 300), (300, 200)):
            r = self.ft.bilesik(self.temizle({**b, "en": en, "boy": boy, "h2_malzeme": "gumus"}), 300)
            self.assertIsNotNone(r)
            self.assertEqual(r.width > r.height, en > boy)


class BayiSecimDenetimi(FotoModelTesti):
    """Bayiye açık her modelde sayfa tarayıcıdaki gibi okunur (virgüllü sayı geçersiz) ve her bordür / ara bant /
    zemin / madalyon / kenar tek tek değiştirilir: sunucu yalnız değiştirilen parçayı 'değişti' saymalı (2026-11-16,
    kullanıcı: RNO-001/003 şablona dönüyordu). Tarayıcıdaki deneme: is_belgeleri/foto_halka/bayi_denemesi.js."""

    test_bayi_secili_modeli_parcali_studyoda_tasarlar = None
    test_yeni_bayi_duzeni_ve_stüdyo_yalniz_yonetici = None

    @staticmethod
    def form_degerleri(html):
        from html.parser import HTMLParser

        class Okur(HTMLParser):
            def __init__(self):
                super().__init__()
                self.v, self.icinde = {}, False

            def handle_starttag(self, tag, a):
                a = dict(a)
                if tag == "form" and a.get("id") == "studyo":
                    self.icinde = True
                if not self.icinde or tag != "input" or not a.get("name"):
                    return
                tur, ad, deger = a.get("type", "text"), a["name"], a.get("value", "")
                if tur in ("radio", "checkbox"):
                    if "checked" in a:
                        self.v[ad] = deger
                elif tur == "number":  # tarayıcı virgüllü sayıyı kabul etmez: boş gönderir
                    try:
                        float(deger)
                        self.v[ad] = deger
                    except ValueError:
                        self.v[ad] = ""
                else:
                    self.v[ad] = deger

            def handle_endtag(self, tag):
                if tag == "form":
                    self.icinde = False

        o = Okur()
        o.feed(html)
        return o.v

    def test_her_modelde_yalniz_secilen_parca_degisir(self):
        from django.http import QueryDict
        from urllib.parse import urlencode

        from . import foto_temel as ft, parcali
        from .parcali_views import _temizle

        hatalar = []
        with self.settings(STUDYO_BAYIYE_ACIK=False):
            self.client.force_login(self.bayi_hesap)
            for kod in parcali.SECILI_MODELLER:
                if not ft.uygun_mu(kod) or kod not in parcali.BAYI_VITRINI:
                    continue
                form = self.form_degerleri(self.client.get(reverse("parcali_studyo") + f"?hazir={kod}").content.decode())
                ref = ft.referans(kod)

                def denetle(islem, degisiklik, beklenen):
                    v = _temizle(QueryDict(urlencode({**form, **degisiklik})))
                    d = ft.degisenler(v, ft.referans(kod, v["en"], v["boy"]))
                    if d != beklenen:
                        hatalar.append(f"{kod} {islem}: {sorted(map(str, d))} ≠ {sorted(map(str, beklenen))}")

                adaylar = [k for k, _, _ in parcali.MALZEMELER] + [k for k, _ in parcali.kenar_secenekleri()]

                def baska(alan):  # bu modelde seçilebilen, şimdikinden farklı bir değer (kartelalı seride kartela)
                    for x in ["pelus_pembe", "pelus_lacivert"] + adaylar:
                        if not parcali.izinli_mi(kod, alan, x, form):  # bayi yalnız modelin ailesinden seçer
                            continue
                        if _temizle(QueryDict(urlencode({**form, alan: x})))[alan] != ref[alan]:
                            return x
                    raise AssertionError(f"{kod} {alan}: başka seçenek yok")

                denetle("açılış", {}, set())
                ogeler = ft._ogeler(ref)
                ilk = ogeler[0][0] if ogeler else None
                for no, _ in ogeler:
                    if isinstance(no, str):
                        denetle(f"{no} genişlik", {f"{no}_gen": "25"}, set())
                        continue
                    denetle(f"{no}. bordür rengi", {f"h{no}_malzeme": baska(f"h{no}_malzeme")}, {("h", no)} | ({"kenar"} if no == ilk else set()))
                n = int(ref["halka_sayisi"])
                for i in range(1, n):  # bitişik bordürlerin arasına ara bant
                    if not ref.get(f"a{i}_gen"):
                        denetle(f"a{i} ekle", {f"a{i}_gen": "10"}, {("a", i)})
                denetle("zemin", {"zemin": baska("zemin")},
                        {"zemin"} | {("a", i) for i in range(1, parcali.EN_COK_HALKA)})
                if ref.get("madalyon") != "yok" and ref.get("orta") == "duz":
                    denetle("madalyon", {"madalyon_malzeme": baska("madalyon_malzeme")}, {"madalyon", "mcerceve"})
                denetle("kenar", {"kenar_renk": baska("kenar_renk")}, {"kenar"})
        self.assertEqual(hatalar, [], "\n".join(hatalar[:40]))


class DeriSatisiTesti(TemelVeri):
    """Stoktan deri satışı (2026-11-17, kullanıcı: deri de satıyoruz; adetle, bir fişte birden çok stok)."""

    def setUp(self):
        from .hesaplar import ofis_grubu
        from .models import HesapAyari
        self.ofis = get_user_model().objects.create_user("satis-ofis", password="x", is_staff=True)
        self.ofis.groups.add(ofis_grubu())
        self.yonetici = get_user_model().objects.create_superuser("satis-yonetici", password="x")
        self.tablet = get_user_model().objects.create_user("satis-tablet", password="x")
        HesapAyari.objects.create(kullanici=self.tablet)
        tur = DeriTuru.objects.get(ad="Kuzu")
        self.deri = HamDeriGirisi.objects.create(tedarikci=self.ham.tedarikci, deri_turu=tur, adet=10, kg=Decimal("50"),
                                                 m2=Decimal("25"))  # deri başına 2,5 m²
        self.rulo = HamDeriGirisi.objects.create(tedarikci=self.ham.tedarikci, deri_turu=tur, kg=Decimal("0"),
                                                 m2=Decimal("42"))

    def _post(self, **ek):
        veri = {"musteri": "", "yeni_musteri": "Deri Alıcı", "tarih": "2026-11-17", "belge_no": "IRS-12",
                "stok_no": [self.deri.lot_no, "hd-" + self.rulo.lot_no[4:]], "adet": ["3", ""], "m2": ["", "10"]}
        veri.update(ek)
        return self.client.post(reverse("satis_yeni"), veri)

    def test_satis_stoktan_duser_ve_iptal_geri_ekler(self):
        from .models import DeriSatisi
        self.client.force_login(self.ofis)
        self.assertContains(self.client.get(reverse("satis_yeni") + f"?stok={self.deri.pk}"), self.deri.lot_no)
        yanit = self._post()
        satis = DeriSatisi.objects.get()
        self.assertRedirects(yanit, reverse("satis_detay", args=[satis.pk]))
        self.assertEqual((str(satis.musteri), satis.belge_no, satis.fis_no[:3]), ("Deri Alıcı", "IRS-12", "SF-"))
        self.assertEqual((satis.toplam_adet, satis.toplam_m2), (3, Decimal("17.50")))
        self.deri.refresh_from_db()
        self.assertEqual((self.deri.kalan_adet, self.deri.kalan_m2, self.deri.kalan_kg, self.deri.satilan_adet),
                         (7, Decimal("17.50"), Decimal("35.00"), 3))
        self.assertEqual(self.rulo.kalan_m2, Decimal("32.00"))  # eski HD numarası da okundu
        sayfa = self.client.get(reverse("stok_detay", args=[self.deri.pk]))
        self.assertContains(sayfa, "7 kaldı")
        self.assertContains(sayfa, reverse("satis_detay", args=[satis.pk]))
        # liste, toplam ve Excel
        liste = self.client.get(reverse("satis_listesi"))
        self.assertContains(liste, satis.fis_no)
        self.assertEqual(self.client.get(reverse("satis_listesi"), {"excel": "1"})["Content-Type"],
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        # stokta olandan fazlası satılamaz
        hatali = self._post(**{"stok_no": [self.deri.lot_no], "adet": ["8"], "m2": [""]})
        self.assertContains(hatali, "stokta 7 adet var")
        self.assertEqual(DeriSatisi.objects.count(), 1)
        # ofis iptal edemez, yönetici iptal eder: mallar geri döner, fiş kalır
        self.assertEqual(self.client.post(reverse("satis_detay", args=[satis.pk]), {"neden": "x"}).status_code, 403)
        self.client.force_login(self.yonetici)
        self.client.post(reverse("satis_detay", args=[satis.pk]), {"neden": "yanlış okutma"})
        satis.refresh_from_db()
        self.assertTrue(satis.iptal)
        self.assertEqual((self.deri.kalan_adet, self.deri.kalan_m2, self.rulo.kalan_m2), (10, Decimal("25.00"), Decimal("42.00")))
        self.assertEqual(satis.toplam_adet, 3)  # fişte ne satıldığı görünmeye devam eder

    def test_tablet_satis_yapamaz(self):
        self.client.force_login(self.tablet)
        self.assertEqual(self.client.get(reverse("satis_yeni")).status_code, 403)
        self.assertEqual(self.client.get(reverse("satis_listesi")).status_code, 403)


class CokMalzemeTesti(TemelVeri):
    """Lazerde bir işe birden çok malzeme (satır satır); hepsi ya düşülür ya hiçbiri; kalan halılarda ek malzeme."""

    def setUp(self):
        from .models import HesapAyari
        self.lazer = Asama.objects.get(ad="Lazer kesim 1")
        self.zigzag = Asama.objects.get(ad="Zig-zag")
        self.telefon = get_user_model().objects.create_user("lazerci", password="x")
        HesapAyari.objects.create(kullanici=self.telefon, personel=self.ahmet, istasyon=self.lazer)
        t, tur = self.ham.tedarikci, self.ham.deri_turu
        self.krem = HamDeriGirisi.objects.create(tedarikci=t, deri_turu=tur, renk="Krem", kg=0, m2=Decimal("10"))
        self.altin = HamDeriGirisi.objects.create(tedarikci=t, deri_turu=tur, renk="Altın", kg=0, m2=Decimal("2"))
        self.siyah = HamDeriGirisi.objects.create(tedarikci=t, deri_turu=tur, renk="Siyah", kg=0, m2=Decimal("8"))
        self.sp = Siparis.objects.create(musteri=self.siparis.musteri, urun="Halı", en_cm=Decimal("100"),
                                         boy_cm=Decimal("200"), teslim_tarihi=timezone.localdate())
        self.client.force_login(self.telefon)

    def _is(self, sp=None):
        return servisler.yeni_is_baslat(personel=self.ahmet, siparis=sp or self.sp, asama=self.lazer, kaynaklar=[])

    def _bitir(self, islem, veri):
        return self.client.post(reverse("islem_bitir", args=[islem.pk]), veri)

    def test_ekranda_satirlar_ve_ekle_dugmesi(self):
        sayfa = self.client.get(reverse("islem_bitir", args=[self._is().pk]))
        self.assertContains(sayfa, 'name="kesim_en"')
        self.assertContains(sayfa, 'name="kesim_en_8"')
        self.assertContains(sayfa, 'name="rulo_no_2"')
        self.assertContains(sayfa, "+ Malzeme ekle")
        self.assertContains(sayfa, "Yardımcı malzemeler")
        self.assertContains(sayfa, 'class="kesim-satir kart" data-no="2"', html=False)
        # yalnız 1. satır açık, öteki satırlar gizli
        self.assertEqual(sayfa.content.decode().count('class="kesim-satir kart"'), 8)
        self.assertEqual(sayfa.content.decode().count("hidden>\n      <div style=\"display:flex"), 7)

    def test_iki_farkli_malzeme_ikisi_de_duser_fire_toplamdan(self):
        islem = self._is()
        yanit = self._bitir(islem, {
            "cesit": servisler.cesit_anahtari(self.krem), "kesim_en": "140", "kesim_boy": "160",  # 2,24 m²
            "rulo_no_2": self.altin.lot_no, "kesim_en_2": "50", "kesim_boy_2": "40",  # 0,20 m²
            "cesit_3": "", "kesim_en_3": "", "kesim_boy_3": ""})  # boş satır sayılmaz
        self.assertRedirects(yanit, reverse("pano"))
        islem.refresh_from_db()
        kaynak = {k.ham_deri_id: k.m2 for k in islem.lot.kaynaklar.all()}
        self.assertEqual(kaynak, {self.krem.pk: Decimal("2.24"), self.altin.pk: Decimal("0.20")})
        self.assertEqual((self.krem.kalan_m2, self.altin.kalan_m2), (Decimal("7.76"), Decimal("1.80")))
        # giriş = iki malzemenin toplamı, çıkış = siparişin net m²'si → fire 0,44
        self.assertEqual((islem.giris_m2, islem.cikis_m2), (Decimal("2.44"), Decimal("2.00")))
        islem.lot.refresh_from_db()
        self.assertEqual(islem.lot.baslangic_m2, Decimal("2.44"))
        self.assertEqual(len([k for k in islem.stok_dusumu if k[0] not in ("baslangic", "giris")]), 2)
        # iş sayfasında iki stok da görünür
        self.assertIn(self.krem.lot_no, islem.lot.kaynak_listesi)
        self.assertIn(self.altin.lot_no, islem.lot.kaynak_listesi)

    def test_ayni_rulo_iki_satirda_toplanir(self):
        islem = self._is()
        self._bitir(islem, {"rulo_no": self.siyah.lot_no, "kesim_en": "100", "kesim_boy": "100",
                            "rulo_no_2": self.siyah.lot_no.lower(), "kesim_en_2": "100", "kesim_boy_2": "50",
                            "az_tamam": "1"})  # halı 2 m²: az yazılınca bir kez sorulur (2026-12-30)
        self.assertEqual(islem.lot.kaynaklar.get().m2, Decimal("1.50"))
        self.assertEqual(self.siyah.kalan_m2, Decimal("6.50"))

    def test_bir_satir_yetmezse_hicbiri_dusulmez(self):
        islem = self._is()
        yanit = self._bitir(islem, {"rulo_no": self.krem.lot_no, "kesim_en": "100", "kesim_boy": "100",
                                    "rulo_no_2": self.altin.lot_no, "kesim_en_2": "200", "kesim_boy_2": "200"})  # 4 m² > 2
        self.assertEqual(yanit.status_code, 200)
        self.assertContains(yanit, "2. malzeme:")
        islem.refresh_from_db()
        self.assertIsNone(islem.bitis)
        self.assertFalse(islem.lot.kaynaklar.exists())
        self.assertEqual((self.krem.kalan_m2, self.altin.kalan_m2), (Decimal("10"), Decimal("2")))
        # girilenler kaybolmaz: 2. satır açık kalır
        self.assertContains(yanit, f'value="{self.altin.lot_no}"')

    def test_eksik_satir_hangi_satirsa_orada_hata(self):
        islem = self._is()
        yanit = self._bitir(islem, {"rulo_no": self.krem.lot_no, "kesim_en": "100", "kesim_boy": "100",
                                    "cesit_2": servisler.cesit_anahtari(self.siyah), "kesim_en_2": "90"})
        self.assertEqual(yanit.status_code, 200)
        form = yanit.context["form"]
        self.assertEqual(form.errors.get("kesim_boy_2"), ["Boyu yazın."])
        self.assertNotIn("kesim_boy", form.errors)
        yanit = self._bitir(islem, {"rulo_no_3": "BNN-1999-9999", "kesim_en_3": "10", "kesim_boy_3": "10"})
        self.assertIn("rulo_no_3", yanit.context["form"].errors)
        islem.refresh_from_db()
        self.assertIsNone(islem.bitis)
        self.assertFalse(islem.lot.kaynaklar.exists())

    def test_stok_zorunluyken_en_az_bir_malzeme(self):
        from .models import SistemAyari
        islem = self._is()
        ayar = SistemAyari.yukle()
        ayar.stok_zorunlu = True
        ayar.save()
        self.assertEqual(self._bitir(islem, {}).status_code, 200)
        self.assertEqual(self._bitir(islem, {"rulo_no_2": self.siyah.lot_no, "kesim_en_2": "50", "kesim_boy_2": "50",
                                             "az_tamam": "1"}).status_code, 302)

    def test_geri_al_butun_malzemeleri_stoga_dondurur(self):
        islem = self._is()
        self._bitir(islem, {"rulo_no": self.krem.lot_no, "kesim_en": "100", "kesim_boy": "100",
                            "rulo_no_2": self.altin.lot_no, "kesim_en_2": "50", "kesim_boy_2": "50", "az_tamam": "1"})
        islem.refresh_from_db()
        self.assertIsNotNone(islem.bitis)
        yonetici = get_user_model().objects.create_superuser("y_cm", password="x")
        servisler.islem_geri_al(islem=islem, kullanici=yonetici)
        islem.refresh_from_db()
        self.assertIsNone(islem.bitis)
        self.assertFalse(islem.lot.kaynaklar.exists())
        self.assertEqual((self.krem.kalan_m2, self.altin.kalan_m2), (Decimal("10"), Decimal("2")))

    def test_kalan_halilarda_ek_malzeme(self):
        from .models import SistemAyari
        ayar = SistemAyari.yukle()
        ayar.stok_zorunlu = True
        ayar.save()
        sp = Siparis.objects.create(musteri=self.siparis.musteri, urun="Üçlü", en_cm=Decimal("100"),
                                    boy_cm=Decimal("100"), adet=3, teslim_tarihi=timezone.localdate())
        lot = UretimLotu.objects.create(siparis=sp, adet=3, baslangic_kg=0, baslangic_m2=Decimal("3"))
        islem = servisler.islem_baslat(lot=lot, asama=self.lazer, personel=self.ahmet)
        # 1 halı bitti, malzemesi girildi (1,2 m²)
        yanit = self._bitir(islem, {"biten_adet": "1", "rulo_no": self.krem.lot_no, "kesim_en": "100",
                                    "kesim_boy": "120"})
        self.assertRedirects(yanit, reverse("pano"))
        giden = lot.bolunenler.get()
        self.assertEqual(giden.kaynaklar.get().m2, Decimal("1.20"))
        self.assertEqual(giden.islemler.get().cikis_m2, Decimal("1.00"))  # 1 halının net m²'si
        kalan = lot.islemler.get(bitis__isnull=True)
        sayfa = self.client.get(reverse("islem_bitir", args=[kalan.pk]))
        self.assertContains(sayfa, "Ek malzeme")
        self.assertFalse(sayfa.context["form"].stok_zorunlu)
        # kalan 2 halı: ek malzeme 2,5 m² (iki satır) → yalnız bu işe yazılır, fire = 2,5 − 2
        yanit = self._bitir(kalan, {"rulo_no": self.krem.lot_no, "kesim_en": "100", "kesim_boy": "150",
                                    "rulo_no_2": self.siyah.lot_no, "kesim_en_2": "100", "kesim_boy_2": "100"})
        self.assertRedirects(yanit, reverse("pano"))
        kalan.refresh_from_db()
        self.assertEqual({k.ham_deri_id: k.m2 for k in lot.kaynaklar.all()},
                         {self.krem.pk: Decimal("1.50"), self.siyah.pk: Decimal("1.00")})
        self.assertEqual((kalan.giris_m2, kalan.cikis_m2), (Decimal("2.50"), Decimal("2.00")))
        self.assertEqual(self.krem.kalan_m2, Decimal("7.30"))
        # ek malzemesiz de bitirilebilir (stok zorunlu olsa bile)
        lot2 = UretimLotu.objects.create(siparis=sp, adet=2, baslangic_kg=0, baslangic_m2=Decimal("2"))
        i2 = servisler.islem_baslat(lot=lot2, asama=self.lazer, personel=self.ahmet)
        self._bitir(i2, {"biten_adet": "1", "rulo_no": self.krem.lot_no, "kesim_en": "100", "kesim_boy": "100"})
        k2 = lot2.islemler.get(bitis__isnull=True)
        self.assertRedirects(self._bitir(k2, {}), reverse("pano"))

    def test_sonraki_istasyonda_malzeme_sorulmaz(self):
        islem = self._is()
        self._bitir(islem, {"rulo_no": self.krem.lot_no, "kesim_en": "100", "kesim_boy": "200"})
        i2 = servisler.islem_baslat(lot=islem.lot, asama=self.zigzag, personel=self.ahmet)
        sayfa = self.client.get(reverse("islem_bitir", args=[i2.pk]))
        self.assertNotContains(sayfa, 'name="kesim_en"')
        self.assertNotContains(sayfa, "Ek malzeme")


class IstasyonSekmeTesti(TemelVeri):
    """İstasyon ekranında 🔧 Devam eden / 📥 Bekleyen düğmeleri: sayılar, ilk seçim, başlatınca Devam eden'e dönüş."""

    def setUp(self):
        self.lazer = Asama.objects.get(ad="Lazer kesim 1")
        self.client.force_login(get_user_model().objects.create_user("tablet_sk", password="x"))

    def test_bekleyen_varken_devam_eden_yoksa_bekleyen_acilir(self):
        ekran = self.client.get(reverse("istasyon_ekrani", args=[self.lazer.pk]))
        self.assertEqual(ekran.context["sekme"], "gelen")
        self.assertContains(ekran, 'id="sekmeli" data-sekme="gelen"')
        self.assertContains(ekran, '<span class="sekme-sayi" id="sayi-gelen">1</span>', html=False)
        self.assertContains(ekran, '<span class="sekme-sayi" id="sayi-calisilan">0</span>', html=False)
        # işi başlat bağlantısı ekrana "Devam eden" ile döner
        self.assertContains(ekran, "geri=/istasyon/%d/%%3Fsekme%%3Dcalisilan" % self.lazer.pk)

    def test_devam_eden_is_varsa_ilk_acilista_o_liste(self):
        servisler.islem_baslat(lot=self.yeni_lot(siparis=self.siparis), asama=self.lazer, personel=self.ahmet)
        ekran = self.client.get(reverse("istasyon_ekrani", args=[self.lazer.pk]))
        self.assertEqual(ekran.context["sekme"], "calisilan")
        self.assertContains(ekran, '<span class="sekme-sayi" id="sayi-calisilan">1</span>', html=False)
        self.assertContains(ekran, "Devam eden işler (1)")
        # adresle istenen liste
        self.assertEqual(self.client.get(reverse("istasyon_ekrani", args=[self.lazer.pk]) + "?sekme=gelen")
                         .context["sekme"], "gelen")
        self.assertEqual(self.client.get(reverse("istasyon_ekrani", args=[self.lazer.pk]) + "?sekme=xyz")
                         .context["sekme"], "calisilan")

    def test_yenilenen_parca_sayilari_ve_gecikmeyi_tasir(self):
        self.lazer.azami_bekleme_saat = Decimal("1")
        self.lazer.save()
        Siparis.objects.filter(pk=self.siparis.pk).update(olusturma=timezone.now() - timedelta(hours=3))
        parca = self.client.get(reverse("istasyon_parca", args=[self.lazer.pk]))
        self.assertContains(parca, 'data-gelen="1" data-calisilan="0"')
        self.assertContains(parca, 'data-gelen-geciken="1" data-calisilan-geciken="0"')
        self.assertContains(parca, 'id="liste-gelen"')
        self.assertContains(parca, 'id="liste-calisilan"')


class TopluStokTesti(TemelVeri):
    """Rulo malzemelerde (Rono, keçe, süet, lamine…) aynı tür + renk + model + firmadan gelen mal eskisine eklenir;
    deriler ayrı kalır; eski kayıtlar birleşir, eski etiketler çalışır."""

    def setUp(self):
        self.ofis = get_user_model().objects.create_superuser("ofis_ts", password="x")
        self.client.force_login(self.ofis)
        self.rono = DeriTuru.objects.get(ad="Rono")
        self.firma_a = Tedarikci.objects.create(ad="Firma A")
        self.firma_b = Tedarikci.objects.create(ad="Firma B")

    def _gir(self, tur=None, firma=None, renk="RN03 Krem", miktar="20", **ek):
        veri = {"tedarikci": (firma or self.firma_a).pk, "tarih": "2026-11-19", "deri_turu": (tur or self.rono).pk,
                "renk": renk, "model": "", "kalite": "K", "giris_birimi": "mtul", "en_cm": "140",
                "giris_miktari": miktar, **ek}
        return self.client.post(reverse("stok_yeni"), veri, follow=True)

    def test_turler_isaretli(self):
        toplu = set(DeriTuru.objects.filter(toplu=True).values_list("ad", flat=True))
        self.assertTrue({"Rono", "Suni deri", "Keçe", "Süet", "Halı tabanı (Keçe+Süet)"} <= toplu)
        self.assertTrue(any(a.startswith("3'lü lamine") for a in toplu))
        for deri in ("Kuzu", "Koyun", "Dana / inek", "Tavşan"):
            self.assertNotIn(deri, toplu)

    def test_ayni_renk_ayni_firma_eskisine_eklenir(self):
        self._gir()  # 140 cm × 20 m = 28 m²
        ilk = HamDeriGirisi.objects.get(deri_turu=self.rono)
        self.assertEqual(ilk.gelisler.count(), 1)
        yanit = self._gir(renk=" rn03 krem ", miktar="10")  # büyük/küçük harf ve boşluk farkı aynı sayılır
        self.assertEqual(HamDeriGirisi.objects.filter(deri_turu=self.rono).count(), 1)
        ilk.refresh_from_db()
        self.assertEqual((ilk.m2, ilk.kalan_m2), (Decimal("42.00"), Decimal("42.00")))
        self.assertEqual(ilk.gelisler.count(), 2)
        self.assertContains(yanit, "28 m² vardı, 14 m² eklendi → 42 m²")
        self.assertContains(yanit, f"aynı etiketi ({ilk.lot_no})")
        self.assertContains(yanit, "Gelişler (2)")
        self.assertEqual(ilk.giris_metni, "2 gelişte")

    def test_baska_firma_baska_renk_ayri_kayit(self):
        self._gir()
        self._gir(firma=self.firma_b)
        self._gir(renk="RN06 Koyu kahve")
        self.assertEqual(HamDeriGirisi.objects.filter(deri_turu=self.rono).count(), 3)
        # çeşit çeşit görünümde aynı renk iki firma tek satır, toplam
        sayfa = self.client.get(reverse("stok_listesi"))
        cesitler = {c["ad"]: c for c in sayfa.context["cesitler"]}
        krem = cesitler["Rono · RN03 Krem"]
        self.assertEqual((len(krem["satirlar"]), krem["kalan_m2"], krem["firmalar"]),
                         (2, Decimal("56.00"), ["Firma A", "Firma B"]))
        self.assertContains(self.client.get(reverse("stok_listesi") + "?gorunum=tek"), "Stok lotu")

    def test_deri_her_zaman_ayri(self):
        kuzu = DeriTuru.objects.get(ad="Kuzu")
        once = HamDeriGirisi.objects.filter(deri_turu=kuzu).count()
        self._gir(tur=kuzu, renk="Krem", kalite="A")
        self._gir(tur=kuzu, renk="Krem", kalite="A")
        self.assertEqual(HamDeriGirisi.objects.filter(deri_turu=kuzu).count(), once + 2)
        self.assertFalse(HamDeriGirisi.objects.filter(deri_turu=kuzu).last().gelisler.exists())

    def test_giris_ekrani_ust_uste_eklenecegini_bilir(self):
        self._gir()
        sayfa = self.client.get(reverse("stok_yeni"))
        bilgi = sayfa.context["toplu"]
        self.assertIn(self.rono.pk, bilgi["turler"])
        anahtar = f"{self.rono.pk}|rn03 krem||{self.firma_a.pk}"
        self.assertEqual(bilgi["kayitlar"][anahtar]["kalan"], "28")
        self.assertContains(sayfa, 'id="toplu-bilgi"')

    def test_fasondan_gelen_eskisine_eklenir_fire_dogru(self):
        lamine = DeriTuru.objects.get(ad__startswith="3'lü lamine (Keçe+Süet+Rono")
        keceler = []
        for ad in ("Keçe", "Süet", "Rono"):
            keceler.append(HamDeriGirisi.objects.create(tedarikci=self.firma_a, deri_turu=DeriTuru.objects.get(ad=ad),
                                                        renk="Bej", kg=0, m2=Decimal("50")))
        fasoncu = Tedarikci.objects.create(ad="Presçi")
        sonuc = []
        for m2 in ("10", "9"):
            fason = servisler.fasona_gonder(fasoncu=fasoncu, hedef_tur=lamine,
                                            kaynaklar=[(h, Decimal(0), Decimal(m2)) for h in keceler])
            sonuc.append(servisler.fason_teslim_al(fason=fason, m2=Decimal(m2) - Decimal("0.5"), renk="Bej", model=""))
            fason.refresh_from_db()
            self.assertEqual(fason.fire_m2, Decimal("0.5"))  # fire bu fasonun miktarından, toplamdan değil
        self.assertEqual(sonuc[0].pk, sonuc[1].pk)
        lot = sonuc[0]
        lot.refresh_from_db()
        self.assertEqual(lot.m2, Decimal("18.0"))
        self.assertEqual([g.kaynak for g in lot.gelisler.all()], ["fason", "fason"])
        self.assertEqual(lot.fason_kaynaklari.count(), 2)
        self.assertContains(self.client.get(reverse("stok_detay", args=[lot.pk])), "Gelişler (2)")

    def test_eski_kayitlar_birlesir_eski_etiket_calisir(self):
        from . import stok_birlestir
        from .models import DeriDuzeltme, FasonIsi, IslemKaydi, LotKaynagi, StokGelisi, stok_bul
        a = HamDeriGirisi.objects.create(tedarikci=self.firma_a, deri_turu=self.rono, renk="RN03 Krem", kg=0,
                                         m2=Decimal("40"), tarih=timezone.localdate() - timedelta(days=10))
        b = HamDeriGirisi.objects.create(tedarikci=self.firma_a, deri_turu=self.rono, renk="rn03 krem", kg=0,
                                         m2=Decimal("20"))
        c = HamDeriGirisi.objects.create(tedarikci=self.firma_b, deri_turu=self.rono, renk="RN03 Krem", kg=0,
                                         m2=Decimal("30"))
        lot = self.yeni_lot()
        LotKaynagi.objects.create(uretim_lotu=lot, ham_deri=a, kg=0, m2=Decimal("3"))
        LotKaynagi.objects.create(uretim_lotu=lot, ham_deri=b, kg=0, m2=Decimal("2"))
        DeriDuzeltme.objects.create(ham_deri=b, neden="sayim", kg=0, m2=Decimal("-1"))
        islem = servisler.islem_baslat(lot=lot, asama=Asama.objects.get(ad="Lazer kesim 1"), personel=self.ahmet)
        IslemKaydi.objects.filter(pk=islem.pk).update(stok_dusumu=[[b.pk, "2"]])
        M = {"DeriTuru": DeriTuru, "HamDeriGirisi": HamDeriGirisi, "StokGelisi": StokGelisi,
             "LotKaynagi": LotKaynagi, "DeriDuzeltme": DeriDuzeltme, "FasonIsi": FasonIsi, "IslemKaydi": IslemKaydi}
        self.assertEqual(stok_birlestir.birlestir(M), 1)
        self.assertFalse(HamDeriGirisi.objects.filter(pk=b.pk).exists())
        a.refresh_from_db()
        self.assertEqual((a.m2, a.kalan_m2), (Decimal("60.00"), Decimal("54.00")))
        self.assertEqual(LotKaynagi.objects.get(uretim_lotu=lot, ham_deri=a).m2, Decimal("5.00"))
        self.assertEqual(stok_bul(b.lot_no), a)  # rulodaki eski etiket birleşmiş kayda gider
        self.assertEqual(IslemKaydi.objects.get(pk=islem.pk).stok_dusumu, [[a.pk, "2"]])
        c.refresh_from_db()
        self.assertEqual(c.m2, Decimal("30"))  # başka firma ayrı kalır
        self.assertRedirects(self.client.get(reverse("qr_yonlendir", args=[b.lot_no])), reverse("stok_detay", args=[a.pk]))
        self.assertEqual(stok_birlestir.birlestir(M), 0)  # ikinci kez çalışınca bir şey değişmez

    def test_yeni_tur_acarken_sorulur(self):
        sayfa = self.client.get(reverse("admin:uretim_derituru_add"))
        self.assertContains(sayfa, "Gelen mal eskisine eklensin mi?")
        yanit = self.client.post(reverse("admin:uretim_derituru_add"), {"ad": "Bienca", "toplu": ""})
        self.assertEqual(yanit.status_code, 200)  # seçmeden kaydedilmez
        self.assertFalse(DeriTuru.objects.filter(ad="Bienca").exists())
        self.client.post(reverse("admin:uretim_derituru_add"), {"ad": "Bienca", "toplu": "1"})
        self.assertTrue(DeriTuru.objects.get(ad="Bienca").toplu)


class UcuncuGuncellemeTesti(TasarimStudyosuTesti):
    """2026-11-23: madalyon sığma, bayi vitrini + pasif modeller, aile malzemeleri, ⚡ öncelik, istasyon tamiri, kenar."""

    test_bayi_tasarlar_ofis_siparisten_onaylar_bayi_takip_eder = None
    test_ret = None

    def test_madalyon_sigmazsa_engel(self):
        from . import parcali

        k = {"DB003"}
        temel = {"duzen": "halkali", "en": 160, "boy": 230, "halka_sayisi": 2, "h1_gen": 10, "h2_gen": 10, "a1_gen": 10,
                 "madalyon": "duz"}
        v = parcali.temizle(temel, k)
        en_cok = parcali.madalyon_en_cok(v)
        self.assertLessEqual(en_cok, 160 - 2 * parcali.halka_toplami(v) - 20)  # kenardan 10 cm pay (+ çerçeve)
        engel = lambda v: [u for u in parcali.halkali_uyari_listesi(v) if u.get("engel")]
        self.assertFalse(engel(parcali.temizle({**temel, "madalyon_cap": en_cok}, k)))
        self.assertTrue(engel(parcali.temizle({**temel, "madalyon_cap": en_cok + 10}, k)))
        # bordürler ortayı doldurunca madalyona hiç yer yok
        dar = parcali.temizle({**temel, "h1_gen": 25, "h2_gen": 25, "a1_gen": 10, "madalyon_cap": 20}, k)
        if parcali.madalyon_en_cok(dar) < parcali.MADALYON_EN_AZ:
            self.assertIn("yer yok", engel(dar)[0]["metin"])

    def test_android_parmak_izi_ve_demo_hesap(self):
        """2026-12-03: assetlinks yükleme anahtarını yayımlar; demo hesabı yalnız yönetici, şifreyi kendisi yazar."""
        from django.contrib.auth import get_user_model
        j = self.client.get("/.well-known/assetlinks.json").json()
        self.assertEqual(j[0]["target"]["package_name"], "com.biennafur.uygulama")
        self.assertTrue(j[0]["target"]["sha256_cert_fingerprints"][0].startswith("92:3E:AA"))
        self.client.force_login(self.ofis)
        self.assertEqual(self.client.post(reverse("demo_hesap"), {"sifre": "Uzun.Sifre.123", "tekrar": "Uzun.Sifre.123"}).status_code, 403)
        self.client.force_login(self.yonetici)
        self.assertContains(self.client.get(reverse("bayi_listesi")), "Mağaza inceleme hesabı")
        self.client.post(reverse("demo_hesap"), {"sifre": "kisa", "tekrar": "kisa"})
        self.assertFalse(get_user_model().objects.filter(username="demo").exists())
        self.client.post(reverse("demo_hesap"), {"sifre": "Uzun.Sifre.123", "tekrar": "Uzun.Sifre.123"})
        demo = get_user_model().objects.get(username="demo")
        self.assertTrue(demo.check_password("Uzun.Sifre.123") and demo.is_active and not demo.is_staff)
        self.client.post(reverse("demo_hesap"), {"kapat": "1"})
        demo.refresh_from_db()
        self.assertFalse(demo.is_active)

    def test_katalog_seri_seri_ve_model_sayfasi(self):
        """2026-12-03: katalog seriler alt alta (her model bir kez), karta dokununca modelin sipariş sayfası, vizon zemin."""
        import re
        from . import parcali
        self.client.force_login(self.bayi_hesap)
        with self.settings(STUDYO_BAYIYE_ACIK=False):
            sayfa = self.client.get(reverse("bayi_siparis") + "?tur=suni").content.decode()
            self.assertIn('class="bayili vizon"', sayfa)
            kodlar = re.findall(r'class="hali-kart" href="[^"]*\?model=([A-Z]+-\d+)"', sayfa)
            self.assertEqual(len(kodlar), len(set(kodlar)))  # tasarlanabilenler seri bölümünde yinelenmez
            self.assertEqual(kodlar[:len(parcali.BAYI_VITRINI)], list(parcali.BAYI_VITRINI))
            self.assertNotIn("seri-sekme", sayfa)
            model = self.client.get(reverse("bayi_siparis") + f"?model={parcali.BAYI_VITRINI[0]}").content.decode()
            self.assertIn("← Kataloğa dön", model)
            self.assertIn('data-tasarla="1"', model)
            self.assertIn("📤 Siparişi gönder", model)
            self.assertNotIn('class="hali-kart"', model)
        # bayide gizli model sayfası açılmaz, kataloğa döner
        self.assertRedirects(self.client.get(reverse("bayi_siparis") + "?model=TOS-034"), reverse("bayi_siparis") + "?tur=deri")
        # öteki bayi ekranları vizon değil
        self.assertNotIn("vizon", self.client.get(reverse("bayi_ana")).content.decode().split("<body", 1)[1][:80])

    def test_bayi_kolay_siparis(self):
        """2026-12-24 (önce 2026-12-03 'kendi fotoğrafımla'): bayi ana ekranından model seçmeden fotoğraf ya da yazıyla sipariş
        verir; düğme yalnız ana ekranda; ofis onayda halı türünü seçer."""
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        from .models import Siparis, hesap_bayisi

        def foto():
            t = io.BytesIO()
            Image.new("RGB", (1200, 900), (200, 180, 150)).save(t, "JPEG")
            return SimpleUploadedFile("hali.jpg", t.getvalue(), content_type="image/jpeg")

        self.client.force_login(self.bayi_hesap)
        adres = reverse("bayi_foto_siparis")
        self.assertContains(self.client.get(reverse("bayi_ana")), adres)
        for ek in ("", "?tur=deri", "?tur=suni"):
            self.assertNotContains(self.client.get(reverse("bayi_siparis") + ek), adres)
        self.assertContains(self.client.get(adres), "Kolay Sipariş")
        olcu = {"olcu-TOTAL_FORMS": "1", "olcu-INITIAL_FORMS": "0", "olcu-0-en_cm": "160", "olcu-0-boy_cm": "230", "olcu-0-adet": "2"}
        temel = {"hali": "suni", "sekil": "oval", "aciklama": "zemin krem, bordür altın", **olcu}
        once = Siparis.objects.count()
        # fotoğraf da yazı da yoksa gönderilmez
        self.assertContains(self.client.post(adres, {**temel, "aciklama": " "}), "Fotoğraf ekleyin ya da")
        # ölçüsüz gönderilmez
        self.assertContains(self.client.post(adres, {**temel, "olcu-0-en_cm": "", "olcu-0-boy_cm": "", "fotograflar": [foto()]}),
                            "En az bir ölçü")
        # 3'ten çok fotoğraf olmaz
        self.assertContains(self.client.post(adres, {**temel, "fotograflar": [foto() for _ in range(4)]}), "En çok 3")
        self.assertEqual(Siparis.objects.count(), once)
        yanit = self.client.post(adres, {**temel, "kenar": "lanfel", "fotograflar": [foto(), foto()]})
        self.assertRedirects(yanit, reverse("bayi_ana"))
        s = Siparis.objects.latest("pk")
        self.assertEqual((s.durum, s.musteri, s.hali_turu, s.katalog_modeli), ("onay", hesap_bayisi(self.bayi_hesap), None, None))
        self.assertEqual(s.fotograflar.count(), 2)
        self.assertEqual(s.kalemler.get().adet, 2)
        self.assertIn("Kolay sipariş", s.urun)
        self.assertEqual((s.kenar, s.kenar_turu()), ("lanfel", "lanfel"))
        self.assertIn("oval", s.urun)
        self.assertEqual(s.renk_notu, "zemin krem, bordür altın")
        self.assertIn("Kolay Sipariş", s.notlar)
        self.assertIn(s.siparis_no, self.client.get(reverse("bayi_ana")).content.decode())
        # yalnız yazıyla, kenar 'siz karar verin'
        self.assertRedirects(self.client.post(adres, {**temel, "kenar": "", "olcu-0-adet": "3"}), reverse("bayi_ana"))
        s = Siparis.objects.latest("pk")
        self.assertEqual((s.fotograflar.count(), s.kenar, s.kenar_turu()), (0, "", ""))

    def test_yeni_modeller_ve_kartela_2026_12_15(self):
        """Drive 'Yeni Eklenecek' 20 model, yeni çerçeveliler tasarlanır (fotoğraf esaslı), serbest biçimli ETL-002'de (eski SUE-001)
        3B / Odamda gör yok; yeni kartela adları."""
        from .bayi_views import seri_turu, uc3_var
        from .models import KatalogModeli, Renk
        from . import foto_temel, parcali

        self.assertEqual(KatalogModeli.objects.filter(kod__regex=r"^(RNO-0(1[4-9]|2[0-4])|BNA-029|BNA-030|FDA-63[6-9]|ETL-00[2-4])$").count(), 20)
        self.assertEqual(seri_turu(KatalogModeli.objects.get(kod="ETL-003").seri), "suni")
        self.assertEqual(seri_turu(KatalogModeli.objects.get(kod="FDA-636").seri), "deri")
        for kod in ("RNO-015", "RNO-016", "RNO-017", "RNO-019", "RNO-020", "RNO-021", "RNO-022", "RNO-024", "BNA-030"):
            self.assertIn(kod, parcali.BAYI_VITRINI)
            self.assertTrue(foto_temel.uygun_mu(kod), kod)
            self.assertIsNotNone(foto_temel.bilesik(foto_temel.referans(kod), 200), kod)
        self.assertFalse(uc3_var("ETL-002"))
        self.assertTrue(uc3_var("FDA-636") and uc3_var("RNO-014"))
        self.assertEqual(Renk.objects.get(kod="RN05").ad, "Bronz simli")
        self.assertEqual(Renk.objects.get(kod="BN02").ad, "Füme & gümüş varak")
        self.assertEqual(Renk.objects.get(kod="BN05").ad, "Siyah & gümüş varak")
        self.assertIsNone(KatalogModeli.objects.get(kod="BNA-002").gercek_foto)  # ahşap zemin yerine beyaz (bütünlük)
        self.client.force_login(self.bayi_hesap)
        sayfa = self.client.get(reverse("bayi_siparis") + "?model=ETL-002")
        self.assertContains(sayfa, 'data-uc3="0"')
        self.assertNotContains(self.client.get(reverse("bayi_siparis") + "?model=FDA-636"), 'data-uc3="0"')

    def test_yeni_modeller_ve_etali_2026_12_29(self):
        """26 yeni model + Süet serisi yerine Etali; hepsinin resmi, ölçülmüş kutusu ve logolu katalog resmi var."""
        import io

        from PIL import Image

        from . import foto_temel, ucboyut
        from .bayi_views import seri_turu, uc3_var
        from .models import KatalogModeli, KatalogSerisi
        import importlib

        m86 = importlib.import_module("uretim.migrations.0086_yeni_modeller_etali")
        self.assertEqual(len(m86.MODELLER), 26)
        self.assertFalse(KatalogSerisi.objects.filter(ad="Süet").exists())
        self.assertFalse(KatalogModeli.objects.filter(kod__startswith="SUE").exists())
        self.assertEqual(list(KatalogModeli.objects.filter(seri__ad="Etali").values_list("kod", flat=True)),
                         ["ETL-001", "ETL-002", "ETL-003", "ETL-004"])
        for kod, (seri, _aciklama) in m86.MODELLER.items():
            m = KatalogModeli.objects.get(kod=kod)
            self.assertEqual(m.seri.ad, seri)
            self.assertTrue(m.resim and m.aktif and m.bayiye_acik, kod)
            self.assertEqual(seri_turu(m.seri), "deri" if kod.startswith("FDA") else "suni")
            self.assertTrue(uc3_var(kod), kod)
            with Image.open(foto_temel.FOTO_KLASORU / f"{kod}.jpg") as r:
                x0, y0, x1, y1, _s = foto_temel.KUTU[kod]
                self.assertTrue(0 < x0 < x1 < r.width and 0 < y0 < y1 < r.height, kod)
        self.assertTrue(ucboyut.yuvarlak_mi("RNO-030") and ucboyut.yuvarlak_mi("RNO-032"))
        self.client.force_login(self.bayi_hesap)
        for kod in ("ETL-001", "ETL-003", "RNO-033", "FDA-640", "IPS-486"):
            sayfa = self.client.get(reverse("bayi_siparis") + f"?model={kod}")
            self.assertContains(sayfa, kod)
            y = self.client.get(reverse("model_ortali_resim", args=[kod]) + "?b=320")
            self.assertEqual(y.status_code, 200)
            r = Image.open(io.BytesIO(y.content))
            x0, y0, x1, y1, _s = foto_temel.KUTU[kod]
            # halının bütünü kesilmiş (açık renkli yollukta yalnız desen değil)
            self.assertAlmostEqual(r.width / r.height, (x1 - x0) / (y1 - y0), delta=0.06, msg=kod)

    def test_bayi_vitrini_dokuz_model_pasifler_gizli(self):
        from .models import KatalogModeli
        from . import parcali

        self.assertEqual(len(parcali.BAYI_VITRINI), 18)  # 9 + 2026-12-15 yeni çerçeveli 9 model
        self.assertEqual(KatalogModeli.objects.filter(aktif=False).count(), 45)
        self.client.force_login(self.bayi_hesap)
        self.ayar_studyo = self.settings(STUDYO_BAYIYE_ACIK=False)
        self.ayar_studyo.enable()
        self.addCleanup(self.ayar_studyo.disable)
        sayfa = self.client.get(reverse("bayi_siparis") + "?tur=suni").content.decode()
        import re
        kodlar = set(re.findall(r'data-kod="([A-Z]+-\d+)"', sayfa))
        import importlib
        acilan = importlib.import_module("uretim.migrations.0051_olcuye_gore_bayiye_ac").ACILAN
        m86 = importlib.import_module("uretim.migrations.0086_yeni_modeller_etali")
        yeni = {m86.TASINAN.get(k, k) for k in [*importlib.import_module("uretim.migrations.0065_yeni_modeller").MODELLER, *m86.MODELLER]
                if k[:3] != "FDA"}
        self.assertEqual(kodlar, set(parcali.BAYI_VITRINI) | set(acilan) | yeni)  # 2026-11-26: + yalnız sipariş, ölçüye göre; 2026-12-15 ve 12-29 yeni modeller (Etali de suni deride)
        self.assertNotIn("TOS-034", self.client.get(reverse("bayi_siparis") + "?tur=deri").content.decode())
        # vitrin dışı model stüdyoda açılmaz
        self.assertNotEqual(self.client.get(reverse("parcali_studyo") + "?hazir=IPS-455").status_code, 200)
        self.assertEqual(self.client.get(reverse("parcali_studyo") + "?hazir=IPS-442").status_code, 200)
        # yönetici stüdyosunda pasif model yok, katalogda "Pasif modeller" altında
        self.client.force_login(self.yonetici)
        self.assertNotIn('data-kod="IPS-453"', self.client.get(reverse("parcali_studyo")).content.decode())
        pasif = self.client.get(reverse("katalog") + "?pasif=1")
        self.assertContains(pasif, "IPS-453")
        self.assertNotContains(self.client.get(reverse("katalog")), "IPS-453")
        m = KatalogModeli.objects.get(kod="IPS-453")
        self.client.post(reverse("katalog_model_durum", args=[m.pk]), {"alan": "aktif", "geri": "https://kotu.example/"})
        m.refresh_from_db()
        self.assertTrue(m.aktif)
        self.client.post(reverse("katalog_model_durum", args=[m.pk]), {"alan": "aktif"})
        m.refresh_from_db()
        self.assertEqual((m.aktif, m.bayiye_acik), (False, False))

    def test_aile_malzemeleri(self):
        from . import parcali

        self.assertTrue(parcali.izinli_mi("RNO-004", "zemin", "kahve_keten"))
        # 2026-12-10: zemin, düz bordür, madalyon her modelde Rono / Bienca / peluş
        for kod in ("RNO-004", "IPS-442", "BNA-018"):
            for m in ("kahve_keten", "bienca_bn02", "pelus_krem"):
                self.assertTrue(parcali.izinli_mi(kod, "zemin", m), (kod, m))
                self.assertTrue(parcali.izinli_mi(kod, "madalyon_malzeme", m), (kod, m))
        self.assertTrue(parcali.izinli_mi("IPS-442", "h1_malzeme", "bienca_bn01"))
        # lazer desenli bordür yalnız Bienca, altın, gümüş (modelin kendi rengi hariç)
        v = {**parcali.hazir_degerler("RNO-004"), "h1_tur": "desenli"}
        self.assertFalse(parcali.izinli_mi("RNO-004", "h1_malzeme", "kahve_keten", v))
        self.assertFalse(parcali.izinli_mi("RNO-004", "h1_malzeme", "pelus_krem", v))
        self.assertTrue(parcali.izinli_mi("RNO-004", "h1_malzeme", "bienca_bn03", v))
        self.assertTrue(parcali.izinli_mi("RNO-004", "h1_malzeme", "altin", v))
        v["h1_tur"] = "duz"
        self.assertTrue(parcali.izinli_mi("RNO-004", "h1_malzeme", "pelus_krem", v))
        # sunucu da reddeder
        self.client.force_login(self.bayi_hesap)
        veri = {**parcali.hazir_degerler("RNO-004"), "katalog": "RNO-004", "h2_malzeme": "kahve_keten",
                "teslim_tarihi": "", "adet": 1}
        yanit = self.client.post(reverse("parcali_studyo"), {k: x for k, x in veri.items() if x is not None})
        self.assertContains(yanit, "lazer desenli bordür yalnız Bienca")
        # modelin kendi rengi her zaman seçilebilir
        kendi = parcali.hazir_degerler("BNA-018")["zemin"]
        self.assertTrue(parcali.izinli_mi("BNA-018", "zemin", kendi))

    def test_siparis_girildigi_gun_suzgeci(self):
        import datetime

        eski = Siparis.objects.create(musteri=self.siparis.musteri, urun="Eski kayıt", teslim_tarihi=timezone.localdate())
        Siparis.objects.filter(pk=eski.pk).update(olusturma=timezone.now() - datetime.timedelta(days=3))
        yeni = Siparis.objects.create(musteri=self.siparis.musteri, urun="Bugün girilen",
                                      tarih=timezone.localdate() - datetime.timedelta(days=10),
                                      teslim_tarihi=timezone.localdate())
        self.client.force_login(self.yonetici)
        yanit = self.client.get(reverse("siparis_listesi"), {"durum": "hepsi", "girildi": timezone.localdate().isoformat()})
        self.assertContains(yanit, yeni.siparis_no)
        self.assertNotContains(yanit, eski.siparis_no)
        self.assertContains(yanit, "programa girilen siparişler")
        # bozuk tarih süzgeçsiz
        yanit = self.client.get(reverse("siparis_listesi"), {"durum": "hepsi", "girildi": "x"})
        self.assertContains(yanit, eski.siparis_no)

    def test_oncelik_sirasi(self):
        from .models import HesapAyari

        a = self.siparis
        b = Siparis.objects.create(musteri=a.musteri, urun="B", teslim_tarihi=timezone.localdate())
        c = Siparis.objects.create(musteri=a.musteri, urun="C", teslim_tarihi=timezone.localdate(), acil=True)
        Siparis.objects.filter(pk__in=[a.pk, b.pk, c.pk]).update(durum="uretimde")
        for s in (a, b, c):
            s.refresh_from_db()
        self.client.force_login(self.ofis)
        for s in (a, b):
            self.client.post(reverse("oncelik_degistir", args=[s.pk]), {"islem": "ekle"})
        self.assertEqual([s.pk for s in servisler.oncelikli_siparisler()], [a.pk, b.pk, c.pk])  # acil sırasızlar sonda
        self.client.post(reverse("oncelik_degistir", args=[b.pk]), {"islem": "yukari"})
        self.assertEqual([s.pk for s in servisler.oncelikli_siparisler()][:2], [b.pk, a.pk])
        self.client.post(reverse("oncelik_degistir", args=[b.pk]), {"islem": "cikar"})
        self.assertEqual([s.pk for s in servisler.oncelikli_siparisler()], [a.pk, c.pk])
        # tablet (lazer dışı) değiştiremez, lazer ustası değiştirir
        zig = get_user_model().objects.create_user("zig_tab", password="x")
        HesapAyari.objects.create(kullanici=zig, istasyon=Asama.objects.get(ad="Zig-zag"))
        self.client.force_login(zig)
        self.assertEqual(self.client.post(reverse("oncelik_degistir", args=[b.pk]), {"islem": "ekle"}).status_code, 403)
        lazerci = get_user_model().objects.create_user("lazer_tab", password="x")
        HesapAyari.objects.create(kullanici=lazerci, istasyon=Asama.objects.get(ad="Lazer kesim 1"))
        self.client.force_login(lazerci)
        self.client.post(reverse("oncelik_degistir", args=[b.pk]), {"islem": "ekle"})
        b.refresh_from_db()
        self.assertIsNotNone(b.oncelik_sira)
        # her istasyonda ⚡ Öncelikli listesi
        lazer = Asama.objects.get(ad="Lazer kesim 1")
        parca = self.client.get(reverse("istasyon_parca", args=[lazer.pk]))
        self.assertContains(parca, 'id="liste-oncelikli"')
        self.assertContains(self.client.get(reverse("istasyon_ekrani", args=[lazer.pk])), "⚡ Öncelikli")

    def test_istasyon_tamiri(self):
        biye = Asama.objects.get(ad="Biye")
        Siparis.objects.filter(pk=self.siparis.pk).update(durum="uretimde")
        self.client.force_login(self.yonetici)
        ekran = self.client.get(reverse("istasyon_ekrani", args=[biye.pk]))
        self.assertContains(ekran, reverse("istasyon_tamir", args=[biye.pk]))
        lazer = Asama.objects.get(ad="Lazer kesim 1")  # 2026-12-22: her istasyonda 🔧 Tamir
        self.assertContains(self.client.get(reverse("istasyon_ekrani", args=[lazer.pk])),
                            reverse("istasyon_tamir", args=[lazer.pk]))
        yanit = self.client.post(reverse("istasyon_tamir", args=[biye.pk]), {
            "siparis_no": self.siparis.siparis_no.lower(), "yol_icin": self.siparis.siparis_no, "neden": "uretim",
            "aciklama": "Biye kaydı", "istasyonlar": [biye.pk]})
        self.assertRedirects(yanit, reverse("istasyon_ekrani", args=[biye.pk]) + "?sekme=gelen", fetch_redirect_response=False)
        self.siparis.refresh_from_db()
        tamir = self.siparis.tamirler.get()
        # 2026-12-29: kendiliğinden başlamaz, Bekleyen listesine düşer
        self.assertEqual((self.siparis.durum, tamir.neden, tamir.lot.durum), ("uretimde", "uretim", "bekliyor"))
        self.assertIn(tamir.lot, [k.lot for k in uyarilar.gelenler(biye)])
        self.assertEqual([a.ad for _, a in tamir.lot.rota()], ["Biye"])
        # ofis Tamirler sayfasında görür
        self.client.force_login(self.ofis)
        self.assertContains(self.client.get(reverse("tamirler")), tamir.no)
        # onay bekleyen siparişe açılmaz
        Siparis.objects.filter(pk=self.siparis.pk).update(durum="onay")
        self.client.force_login(self.yonetici)
        yanit = self.client.post(reverse("istasyon_tamir", args=[biye.pk]), {
            "siparis_no": self.siparis.siparis_no, "neden": "iade", "aciklama": "x", "istasyonlar": [biye.pk]})
        self.assertContains(yanit, "tamir açılmaz")

    def _yol(self, asama, siparis=None, secilen=None):
        """Tamirin geçeceği adımlar: ['Lazer kesim 1', 'Zig-zag', 'Biye / Lanfel'] (aynı adımdakiler ' / ')."""
        siparis = siparis or self.siparis
        if secilen is None:
            secilen = servisler.tamir_onerisi(asama, siparis=siparis)[0]
        adimlar = {}
        for s, a in servisler.tamir_sirasi(siparis, asama, secilen):
            adimlar.setdefault(s, []).append(a.ad)
        return [" / ".join(adimlar[s]) for s in sorted(adimlar)]

    def test_tamirin_gececegi_istasyonlar(self):
        """2026-12-29: istasyon tamirin geçeceği yerleri işaretler; programın bildiği sonraki istasyonlar işaretli gelir.
        Aynı adımdaki seçenekler (Biye / Lanfel) siparişin kenarı belli değilse birbirinin yerine geçer."""
        from .models import HaliTuru
        ist = {a.ad: a for a in Asama.objects.all()}
        lazer, zig, kaplama = ist["Lazer kesim 1"], ist["Zig-zag"], ist["Kaplama"]
        Siparis.objects.filter(pk=self.siparis.pk).update(durum="uretimde",
                                                          hali_turu=HaliTuru.objects.get(ad="Lazerli halı"), kenar="")
        self.siparis.refresh_from_db()
        self.assertEqual(self._yol(lazer), ["Lazer kesim 1", "Zig-zag", "Biye / Lanfel"])
        self.assertEqual(self._yol(zig), ["Zig-zag", "Biye / Lanfel"])
        self.assertEqual(self._yol(ist["Biye"]), ["Biye"])
        # halının normal yolunda olmayan istasyon: sıradaki yerine girer, sonrakiler yine gelir
        self.assertEqual(self._yol(kaplama), ["Kaplama", "Zig-zag", "Biye / Lanfel"])
        # kendi istasyonu işaretli değil: iş doğrudan işaretlenen istasyona gider
        self.assertEqual(self._yol(zig, secilen=[ist["Biye"], lazer]), ["Lazer kesim 1", "Biye"])
        # kendi istasyonu ile aynı adımdaki istasyon işaretlenirse ikisinden de geçer (iş erken bitmez)
        self.assertEqual(self._yol(ist["Biye"], secilen=[ist["Biye"], ist["Lanfel"]]), ["Biye", "Lanfel"])
        # kenarı belli siparişte yalnız o istasyon önerilir
        Siparis.objects.filter(pk=self.siparis.pk).update(kenar="lanfel")
        self.siparis.refresh_from_db()
        self.assertEqual(self._yol(lazer), ["Lazer kesim 1", "Zig-zag", "Lanfel"])
        # deri halıda deri hattının sırası; suni deri istasyonunda öneri yok
        Siparis.objects.filter(pk=self.siparis.pk).update(hali_turu=HaliTuru.objects.get(ad="Deri halı"), kenar="")
        self.siparis.refresh_from_db()
        self.assertEqual(self._yol(ist["Kesim ve dikim"]), ["Kesim ve dikim", "Kaplama ve çakım", "Kenar dikişi"])
        oneri, bilinen = servisler.tamir_onerisi(zig, siparis=self.siparis)
        self.assertEqual(([a.ad for a in oneri], bilinen), (["Zig-zag"], False))
        # türü bilinmeyen halı: yalnız kendi istasyonu önerilir ama işaretlenenlerin hepsinden geçer
        Siparis.objects.filter(pk=self.siparis.pk).update(hali_turu=None)
        self.siparis.refresh_from_db()
        oneri, bilinen = servisler.tamir_onerisi(lazer, siparis=self.siparis)
        self.assertEqual(([a.ad for a in oneri], bilinen), (["Lazer kesim 1"], False))
        self.assertEqual(self._yol(lazer, secilen=[ist["Biye"], ist["Lanfel"], zig, lazer]),
                         ["Lazer kesim 1", "Zig-zag", "Biye / Lanfel"])

    def test_benden_bitmiyor_diyen_istasyonda_tamir_kapanmaz(self):
        """2026-12-29 (kullanıcı): istasyon 'benden bitmiyor' dediği hâlde tamir o istasyonda başlayıp bitiyordu."""
        from .models import TamirKaydi
        ist = {a.ad: a for a in Asama.objects.all()}
        kaplama, zig, biye, lanfel = ist["Kaplama"], ist["Zig-zag"], ist["Biye"], ist["Lanfel"]
        self.client.force_login(self.yonetici)
        adres = reverse("istasyon_tamir", args=[kaplama.pk])
        sayfa = self.client.get(adres + "?kayitsiz=1")
        self.assertContains(sayfa, "Tamir nerelerden geçecek?")
        self.assertContains(sayfa, "sonraki istasyonları siz işaretleyin")
        self.assertNotContains(sayfa, 'name="personel"')
        self.client.post(adres, {"kayitsiz": "1", "yol_icin": "", "h-yeni_musteri": "Yeni Halıcı", "h-urun": "Peluş gri",
                                 "neden": "iade", "aciklama": "Köşe kalkmış",
                                 "istasyonlar": [kaplama.pk, zig.pk, lanfel.pk]})
        kayit = TamirKaydi.objects.get()
        lot = kayit.lot
        self.assertEqual((lot.durum, kayit.siparis.durum), ("bekliyor", "tamirde"))
        for asama, sonra in ((kaplama, "bekliyor"), (zig, "bekliyor"), (lanfel, "tamamlandi")):
            self.assertEqual([k.asama for k in uyarilar.gelenler() if k.lot == lot], [asama])
            islem = servisler.islem_baslat(lot=lot, asama=asama, personel=self.ayse)
            servisler.islem_bitir(islem=islem, personel=self.ayse)
            lot.refresh_from_db()
            kayit.refresh_from_db()
            self.assertEqual((lot.durum, kayit.bitis is not None), (sonra, asama == lanfel), asama.ad)
        kayit.siparis.refresh_from_db()
        self.assertEqual(kayit.siparis.durum, "sevk")
        # kendi istasyonunu işaretlemedi: iş bu istasyona hiç düşmez
        yanit = self.client.post(adres, {"kayitsiz": "1", "yol_icin": "", "h-yeni_musteri": "Yeni Halıcı", "h-urun": "Rono",
                                         "neden": "iade", "aciklama": "Biye söküldü", "istasyonlar": [biye.pk]}, follow=True)
        self.assertContains(yanit, "Biye")
        ikinci = TamirKaydi.objects.exclude(pk=kayit.pk).get()
        self.assertEqual([k.asama for k in uyarilar.gelenler() if k.lot == ikinci.lot], [biye])
        # hiçbir istasyon işaretli değilse açılmaz
        self.client.post(adres, {"kayitsiz": "1", "yol_icin": "", "h-yeni_musteri": "Yeni Halıcı", "h-urun": "Rono",
                                 "neden": "iade", "aciklama": "x"})
        self.assertEqual(TamirKaydi.objects.count(), 2)

    def test_tamir_yolu_siparis_yazilinca_isaretlenir(self):
        """Sipariş no / model yazılınca istasyonlar kendiliğinden işaretlenir; işaretler o siparişe göre gelmediyse
        (sayfa yetişemediyse) tamir açılmadan önce bir kez gösterilir."""
        from .models import HaliTuru, KatalogModeli
        ist = {a.ad: a for a in Asama.objects.all()}
        zig, biye, lanfel = ist["Zig-zag"], ist["Biye"], ist["Lanfel"]
        Siparis.objects.filter(pk=self.siparis.pk).update(durum="sevk", hali_turu=HaliTuru.objects.get(ad="Lazerli halı"),
                                                          kenar="")
        self.client.force_login(self.yonetici)
        yol = reverse("istasyon_tamir_yolu", args=[zig.pk])
        veri = self.client.get(yol, {"no": self.siparis.siparis_no.lower()}).json()
        self.assertEqual((set(veri["istasyonlar"]), veri["bilinen"]), ({zig.pk, biye.pk, lanfel.pk}, True))
        self.assertEqual(self.client.get(yol, {"no": "SP-1900-1"}).json(), {"istasyonlar": [zig.pk], "bilinen": False})
        model = KatalogModeli.objects.filter(seri__hali_turu__ad="Deri halı").first()
        veri = self.client.get(reverse("istasyon_tamir_yolu", args=[ist["Kesim ve dikim"].pk]), {"model": model.kod}).json()
        self.assertEqual(len(veri["istasyonlar"]), 3)
        self.client.force_login(self.bayi_hesap)
        self.assertNotEqual(self.client.get(yol).status_code, 200)
        self.client.force_login(self.yonetici)
        adres = reverse("istasyon_tamir", args=[zig.pk])
        self.assertEqual(set(self.client.get(adres + "?siparis=" + self.siparis.siparis_no).context["form"]["istasyonlar"]
                             .value()), {zig.pk, biye.pk, lanfel.pk})
        veri = {"siparis_no": self.siparis.siparis_no, "yol_icin": "", "neden": "iade", "aciklama": "Dikiş atmış",
                "istasyonlar": [zig.pk]}
        yanit = self.client.post(adres, veri)
        self.assertContains(yanit, "İstasyonları kontrol edin")
        self.assertEqual({int(x) for x in yanit.context["form"]["istasyonlar"].value()}, {zig.pk, biye.pk, lanfel.pk})
        self.assertEqual(yanit.context["yol_icin"], self.siparis.siparis_no)
        # başka bir alan eksikse sayfa işaretleri kontrol edilmiş saymaz
        yanit = self.client.post(adres, {**veri, "neden": ""})
        self.assertEqual(yanit.context["yol_icin"], "")
        self.assertFalse(self.siparis.tamirler.exists())
        self.client.post(adres, {**veri, "yol_icin": self.siparis.siparis_no})  # kontrol etti: yalnız Zig-zag
        self.assertEqual([a.ad for _, a in self.siparis.tamirler.get().lot.rota()], ["Zig-zag"])

    def test_siparis_numarasi_olmayan_halinin_tamiri(self):
        """2026-11-27: sisteme girilmeden gönderilmiş halı tamire gelince kayıt + tamir birlikte; kayıt bayide görünmez."""
        from .models import Musteri, TamirKaydi
        bayi = Musteri.objects.get(ad="Ankara Bayi")
        biye, zig = Asama.objects.get(ad="Biye"), Asama.objects.get(ad="Zig-zag")
        # ofis: Tamirler → + Sipariş numarası yok
        self.client.force_login(self.ofis)
        self.assertContains(self.client.get(reverse("tamirler")), reverse("tamir_kayitsiz"))
        adres = reverse("tamir_kayitsiz")
        self.assertContains(self.client.get(adres), "sistemde kaydı yok")
        eksik = self.client.post(adres, {"neden": "iade", "istasyonlar": [biye.pk]})
        self.assertContains(eksik, "Müşteriyi seçin ya da adını yazın")
        self.assertFalse(TamirKaydi.objects.exists())
        yanit = self.client.post(adres, {"h-musteri": bayi.pk, "h-model": "", "h-urun": "Rono krem altın biyeli",
                                         "h-en": "160", "h-boy": "230", "neden": "iade", "aciklama": "Biye söküldü",
                                         "istasyonlar": [zig.pk, biye.pk]})
        kayit = TamirKaydi.objects.get()
        sp = kayit.siparis
        self.assertRedirects(yanit, reverse("siparis_detay", args=[sp.pk]), fetch_redirect_response=False)
        self.assertEqual((sp.musteri, sp.durum, sp.bayide_gizli, sp.urun), (bayi, "tamirde", True, "Rono krem altın biyeli"))
        self.assertIn("Sisteme sonradan girildi", sp.notlar)
        self.assertEqual(sp.kalemler.get().olcu_metni(), "160 × 230 cm")
        self.assertFalse(sp.lotlar.filter(tur="uretim").exists())  # üretim işi açılmaz, yalnız tamir işi
        self.assertEqual([a.ad for _, a in kayit.lot.rota()], ["Zig-zag", "Biye"])
        self.assertIn(kayit.lot, [k.lot for k in uyarilar.gelenler(zig)])
        # bayi bu kaydı görmez; normal siparişini görür
        Siparis.objects.filter(pk=self.siparis.pk).update(musteri=bayi)
        self.client.force_login(self.bayi_hesap)
        ana = self.client.get(reverse("bayi_ana"))
        self.assertContains(ana, f"<b>{self.siparis.siparis_no}</b>")
        self.assertNotContains(ana, f"<b>{sp.siparis_no}</b>")
        # istasyon: 🔧 Tamir → Sipariş numarası yok, yeni müşteri adıyla; iş Bekleyen'e düşer
        self.client.force_login(self.yonetici)
        ekran = reverse("istasyon_tamir", args=[biye.pk])
        self.assertContains(self.client.get(ekran), "?kayitsiz=1")
        sayfa = self.client.get(ekran + "?kayitsiz=1")
        self.assertNotContains(sayfa, 'name="siparis_no"')
        self.assertContains(sayfa, 'name="h-yeni_musteri"')
        yanit = self.client.post(ekran, {"kayitsiz": "1", "h-yeni_musteri": "  Yeni   Halıcı ", "h-model": "yok-999",
                                         "neden": "iade", "aciklama": "Köşe kalkmış", "istasyonlar": [biye.pk]})
        self.assertContains(yanit, "kodlu model yok")
        yanit = self.client.post(ekran, {"kayitsiz": "1", "h-yeni_musteri": "  Yeni   Halıcı ", "h-urun": "Peluş gri",
                                         "neden": "iade", "aciklama": "Köşe kalkmış", "istasyonlar": [biye.pk]})
        self.assertRedirects(yanit, reverse("istasyon_ekrani", args=[biye.pk]) + "?sekme=gelen",
                             fetch_redirect_response=False)
        ikinci = TamirKaydi.objects.exclude(pk=kayit.pk).get()
        self.assertEqual((ikinci.siparis.musteri.ad, ikinci.siparis.bayide_gizli, ikinci.lot.durum),
                         ("Yeni Halıcı", True, "bekliyor"))
        self.assertEqual(Musteri.objects.filter(ad__iexact="yeni halıcı").count(), 1)

    def test_kenar_istasyonu_yazidan(self):
        lazerli = HaliTuru.objects.get(ad="Lazerli halı")
        zig = Asama.objects.get(ad="Zig-zag")
        biye, lanfel = Asama.objects.get(ad="Biye"), Asama.objects.get(ad="Lanfel")

        def hazir(**kw):
            sp = Siparis.objects.create(musteri=self.siparis.musteri, urun="H", hali_turu=lazerli,
                                        teslim_tarihi=timezone.localdate(), durum="uretimde", **kw)
            lot = self.yeni_lot(siparis=sp)
            i = servisler.islem_baslat(lot=lot, asama=zig, personel=self.ahmet)
            servisler.islem_bitir(islem=i, personel=self.ahmet)
            return lot

        lanfelli = hazir(notlar="Kenarı LANFEL olsun")
        serbest = hazir()
        secili = hazir(kenar="biye", notlar="lanfel")  # ofisin seçimi yazıdan önce gelir
        gelen = lambda a: {k.lot.pk for k in uyarilar.gelenler(a) if k.lot}
        self.assertIn(lanfelli.pk, gelen(lanfel))
        self.assertNotIn(lanfelli.pk, gelen(biye))
        self.assertTrue({serbest.pk} <= gelen(biye) & gelen(lanfel))
        self.assertIn(secili.pk, gelen(biye))
        self.assertNotIn(secili.pk, gelen(lanfel))

    def test_fikir_hep_secili_modelden_ve_yuvarlak(self):
        """2026-11-24: Fikir ver seçili modelin yapısını korur (peluş dahil), yalnız ailenin izinli renkleri; öneride
        şerit / nakış paneli yok; modelsizken vitrin modellerinden. ◯ Yuvarlak = eni boyuna eşit oval."""
        from . import parcali

        yapi = lambda x: (x["halka_sayisi"], x["orta"], x["madalyon"], [x.get(f"h{i}_tur") for i in range(1, 5)],
                          [x.get(f"h{i}_desen") for i in range(1, 5)], [x.get(f"a{i}_gen") for i in range(1, 4)])
        for kod in parcali.BAYI_VITRINI + [""]:
            for tohum in range(3):
                for f in parcali.fikirler(6, tohum, olcu=(160, 230), katalog=kod):
                    k = f["katalog"]
                    self.assertIn(k, parcali.BAYI_VITRINI)
                    if kod:
                        self.assertEqual(k, kod)
                    self.assertEqual(yapi(f), yapi(parcali.temizle({**parcali.hazir_degerler(k), "en": 160, "boy": 230})))
                    self.assertEqual(f["orta"], "duz")
                    alanlar = ["zemin", "kenar_renk"] + [f"h{i}_malzeme" for i in range(1, f["halka_sayisi"] + 1)]
                    alanlar += ["madalyon_malzeme"] if f["madalyon"] != "yok" else []
                    for a in alanlar:
                        self.assertTrue(parcali.izinli_mi(k, a, f[a], f), (k, a, f[a]))
        # bayi kendisi ortaya şerit koyabilir (öneride yok, seçim serbest)
        v = parcali.temizle({**parcali.hazir_degerler("RNO-011"), "orta": "serit"})
        self.assertEqual(v["orta"], "serit")
        # yuvarlak
        v = parcali.temizle({**parcali.hazir_degerler("IPS-457"), "sekil": "yuvarlak", "en": 200, "boy": 290})
        self.assertEqual((v["sekil"], v["en"], v["boy"]), ("oval", 200, 200))
        self.client.force_login(self.bayi_hesap)
        liste = self.client.get(reverse("parcali_fikir"), {"en": "200", "boy": "200", "sekil": "yuvarlak",
                                                           "katalog": "IPS-457"}).json()
        self.assertTrue(all((f["v"]["sekil"], f["v"]["boy"]) == ("oval", 200.0) for f in liste))
        self.assertTrue(all(f["baslik"].startswith("IPS-457 · zemin") for f in liste))

    def test_secili_fikirler_ve_kaldirilan_pelus(self):
        """2026-11-24: Fikir ver yalnız kullanıcının seçtiği renk takımları; pembe / taba / lacivert peluş yok;
        biye her zaman çizimden; IPS-457'nin logolu madalyonu sade daire çizilir."""
        from . import foto_temel, parcali

        self.assertEqual(set(parcali.SECILI_FIKIRLER), set(parcali.BAYI_VITRINI[:9]))  # yeni modellerde fikir aile renklerinden
        for kod in parcali.BAYI_VITRINI:
            # 2026-12-10: kurala uymayan takım (Rono'dan lazer desenli bordür) gösterilmez, eksik aileden tamamlanır
            uyanlar = [r for r in parcali.SECILI_FIKIRLER.get(kod, []) if parcali.kurala_uyar(parcali.temizle(
                {**parcali.hazir_degerler(kod), "en": 160, "boy": 230, **r, "katalog": kod}))]
            takimlar = [{a: r[a] for a in ("zemin", "kenar_renk")} for r in uyanlar]
            for f in parcali.fikirler(6, None, olcu=(160, 230), katalog=kod):
                self.assertTrue(parcali.kurala_uyar(f), kod)
                if len(uyanlar) >= 6:
                    self.assertIn({"zemin": f["zemin"], "kenar_renk": f["kenar_renk"]}, takimlar)
                for a in parcali.MALZEME_ALANLARI:
                    self.assertNotIn(f.get(a), parcali.KALDIRILAN_MALZEMELER)
        self.assertEqual(len(parcali.fikirler(6, 1, olcu=(160, 230), katalog="BNA-018")), 6)
        self.assertFalse(parcali.izinli_mi("IPS-442", "zemin", "pelus_pembe"))
        self.assertTrue(parcali.izinli_mi("IPS-442", "zemin", "pelus_siyah"))
        self.assertNotIn("pelus_taba", parcali.AILE_MALZEMELERI["IPS"]["bordur"])
        self.client.force_login(self.yonetici)
        sayfa = self.client.get(reverse("parcali_studyo"))
        self.assertContains(sayfa, 'id="kaldirilan-malzemeler"')
        # IPS-457 madalyonu (logo) ve biye çizimden: bilesik yine fotoğraf esaslı çalışır
        v = parcali.temizle({**parcali.hazir_degerler("IPS-457"), **parcali.SECILI_FIKIRLER["IPS-457"][0]})
        self.assertIsNotNone(foto_temel.bilesik(v, 300))

    def test_hizli_cizim_ve_istasyon_yenilemesi(self):
        """2026-11-24 hız: hızlı aşındırma rank süzgeciyle aynı; istasyon listesi değişmediyse 204; rota tek sorguda;
        Fikir ver resimleri önceden hazırlanır."""
        import io
        import tempfile
        from pathlib import Path

        from django.core.management import call_command
        from PIL import Image, ImageChops, ImageDraw, ImageFilter

        from . import parcali_gorsel as pg

        m = Image.new("L", (300, 200), 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, 299, 199), radius=12, fill=255)
        ImageDraw.Draw(m).ellipse((60, 40, 140, 120), fill=0)
        gri = Image.effect_noise((120, 90), 60).convert("L")
        for k in (3, 5, 11, 23):
            self.assertIsNone(ImageChops.difference(pg.asindir(m, k), m.filter(ImageFilter.MinFilter(k))).getbbox())
            self.assertIsNone(ImageChops.difference(pg.genislet(m, k), m.filter(ImageFilter.MaxFilter(k))).getbbox())
        for f, r in ((pg.asindir, ImageFilter.MinFilter), (pg.genislet, ImageFilter.MaxFilter)):
            self.assertIsNone(ImageChops.difference(f(gri, 3), gri.filter(r(3))).getbbox())

        lazer = Asama.objects.get(ad="Lazer kesim 1")
        for _ in range(3):
            self.yeni_lot(siparis=Siparis.objects.create(musteri=self.siparis.musteri, urun="H",
                                                         hali_turu=HaliTuru.objects.get(ad="Lazerli halı"),
                                                         teslim_tarihi=timezone.localdate()))
        self.client.force_login(self.yonetici)
        adres = reverse("istasyon_parca", args=[lazer.pk])
        ilk = self.client.get(adres)
        self.assertEqual(ilk.status_code, 200)
        surum = ilk["X-Surum"]
        self.assertEqual(self.client.get(adres, HTTP_X_SON_SURUM=surum).status_code, 204)
        Siparis.objects.create(musteri=self.siparis.musteri, urun="Yeni", durum="acik", teslim_tarihi=timezone.localdate(),
                               hali_turu=HaliTuru.objects.get(ad="Lazerli halı"))
        self.assertEqual(self.client.get(adres, HTTP_X_SON_SURUM=surum).status_code, 200)  # yeni iş geldi
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as q:
            uyarilar.gelenler(lazer)
        self.assertLess(sum("uretim_rotaadimi" in x["sql"] for x in q.captured_queries), 2)

        with tempfile.TemporaryDirectory() as klasor, self.settings(MEDIA_ROOT=Path(klasor)):
            call_command("onizleme_hazirla", stdout=io.StringIO())
            self.assertGreater(len(list((Path(klasor) / "onizleme").glob("*.jpg"))), 50)

    def test_degisiklik_sayaci_ve_istasyon_onbellegi(self):
        """2026-11-24 hız: veri değişince sayaç artar; aynı anahtarda liste hiç hesaplanmaz (204, az sorgu); ortak
        önbellekte her tablet kendi güvenlik anahtarını alır."""
        from django.core.cache import cache
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from . import degisiklik
        from .models import Asama, SistemAyari

        once = degisiklik.numara()
        Siparis.objects.create(musteri=self.siparis.musteri, urun="Sayaç", durum="acik", teslim_tarihi=timezone.localdate(),
                               hali_turu=HaliTuru.objects.get(ad="Lazerli halı"))
        self.assertGreater(degisiklik.numara(), once)
        ara = degisiklik.numara()
        SistemAyari.yukle().save()  # ayarın kendisi sayılmaz
        self.assertEqual(degisiklik.numara(), ara)

        lazer = Asama.objects.get(ad="Lazer kesim 1")
        adres = reverse("istasyon_parca", args=[lazer.pk])
        locmem = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "deneme"}}
        with self.settings(CACHES=locmem):
            cache.clear()
            self.client.force_login(self.yonetici)
            ilk = self.client.get(adres)
            self.assertEqual(ilk.status_code, 200)
            self.assertIn("Sayaç", ilk.content.decode())
            self.assertNotIn(b"__CSRF_ANAHTARI__", ilk.content)
            with CaptureQueriesContext(connection) as q:
                bos = self.client.get(adres, HTTP_X_SON_ANAHTAR=ilk["X-Anahtar"])
            self.assertEqual(bos.status_code, 204)
            self.assertLess(len(q.captured_queries), 8)  # oturum + hesap + istasyon + sayaç; liste hesaplanmadı
            # ikinci tablet: aynı liste önbellekten, kendi güvenlik anahtarıyla
            from django.test import Client

            obur = Client()
            obur.force_login(self.yonetici)
            with CaptureQueriesContext(connection) as q:
                ikinci = obur.get(adres)
            self.assertEqual(ikinci["X-Surum"], ilk["X-Surum"])
            self.assertLess(len(q.captured_queries), 8)
            if b"csrfmiddlewaretoken" in ikinci.content:
                self.assertNotIn(b"__CSRF_ANAHTARI__", ikinci.content)
            # yeni iş gelince anahtar değişir, yeni liste gelir
            Siparis.objects.create(musteri=self.siparis.musteri, urun="Yeni gelen", durum="acik",
                                   teslim_tarihi=timezone.localdate(), hali_turu=HaliTuru.objects.get(ad="Lazerli halı"))
            yeni = self.client.get(adres, HTTP_X_SON_ANAHTAR=ilk["X-Anahtar"], HTTP_X_SON_SURUM=ilk["X-Surum"])
            self.assertEqual(yeni.status_code, 200)
            self.assertIn("Yeni gelen", yeni.content.decode())
            self.assertNotEqual(yeni["X-Anahtar"], ilk["X-Anahtar"])
            cache.clear()

    def test_cizimler_desen_nakis_ve_olcuye_gore_siparis(self):
        """2026-11-26: DXF desenleri (4 değişen + LZ09–15), DSZ nakışları, İşler resmi, istasyon süzgeci, bayiye açılan
        40 model + ölçüye göre resim + 'Fotoğraftaki renklerle'."""
        from . import bayi_views, hali_gorsel, parcali, parcali_gorsel
        from .models import LazerDeseni

        def olcu(*satirlar, **ek):
            v = {"olcu-TOTAL_FORMS": str(len(satirlar)), "olcu-INITIAL_FORMS": "0"}
            for i, (en, boy, adet) in enumerate(satirlar):
                v.update({f"olcu-{i}-en_cm": en, f"olcu-{i}-boy_cm": boy, f"olcu-{i}-adet": adet})
            return {**v, **ek}

        bilgi = hali_gorsel.desen_bilgisi()
        for kod in ("DB003", "DB007", "DB013", "DB015", "LZ09", "LZ10", "LZ11", "LZ12", "LZ13", "LZ14", "LZ15"):
            self.assertEqual(bilgi[kod]["tur"], "lz", kod)
            self.assertTrue((hali_gorsel.VARLIK / "desen" / f"{kod}.png").exists())
            self.assertTrue(LazerDeseni.objects.filter(kod=kod).exclude(resim="").exists(), kod)
        self.assertIn("DB003", parcali.GIZLI_DESENLER)  # LZ03 ile aynı dosya
        self.assertEqual(parcali.MOTIF["79.01"]["boy"], 18.0)
        # 300 cm'den uzun bordür bölünse de çizim olur
        v = parcali.temizle({**parcali.hazir_degerler("BNA-009"), "en": 200, "boy": 320}, set(bilgi))
        self.assertTrue(any(p["ad"].endswith("1/2") for p in parcali.parcalar(v)))
        self.assertTrue(parcali_gorsel.jpeg(v, 200))

        # bayi: ölçüye göre resim
        self.client.force_login(self.bayi_hesap)
        adres = reverse("model_olcu_resmi", args=["IPS-440"])
        yanit = self.client.get(adres, {"en": 200, "boy": 300})
        self.assertEqual((yanit.status_code, yanit["Content-Type"]), (200, "image/jpeg"))
        self.assertNotIn("X-Olcu", yanit)
        self.assertIn("X-Uyari", self.client.get(adres, {"en": 80, "boy": 150}))  # madalyon sığmaz: uyarı
        self.assertEqual(self.client.get(reverse("model_olcu_resmi", args=["BNA-015"]), {"en": 80, "boy": 150})["X-Olcu"], "yok")
        self.assertEqual(self.client.get(reverse("model_olcu_resmi", args=["IPS-453"]), {"en": 160, "boy": 230}).status_code, 404)
        sayfa = self.client.get(reverse("bayi_siparis") + "?tur=suni")
        self.assertContains(sayfa, 'data-kod="RNO-001"')
        self.assertContains(self.client.get(reverse("bayi_siparis") + "?model=RNO-001"), "Fotoğraftaki renklerle")
        # Rono kartelalı model: kartela rengi seçmeden 'Fotoğraftaki renklerle' gider, ölçüdeki resim eklenir
        yanit = self.client.post(reverse("bayi_siparis"), olcu(("80", "150", "1"), ("200", "300", "2"), model="IPS-440", foto_renk="1"))
        self.assertEqual(yanit.status_code, 302)
        s = Siparis.objects.filter(katalog_modeli__kod="IPS-440").latest("pk")
        self.assertEqual((s.renk, s.renk_notu, s.durum), (None, bayi_views.FOTO_RENK_YAZISI, "onay"))
        self.assertEqual(s.fotograflar.count(), 1)
        self.assertIn("madalyon sığmıyor", s.notlar)
        yanit = self.client.post(reverse("bayi_siparis"), olcu(("160", "230", "1"), model="RNO-001", foto_renk="1"))
        self.assertEqual(yanit.status_code, 302)
        self.assertEqual(Siparis.objects.filter(katalog_modeli__kod="RNO-001").latest("pk").renk_notu, bayi_views.FOTO_RENK_YAZISI)

        # İşler listesinde küçük resim, istasyon satırında süzgeç bilgisi
        self.client.force_login(self.yonetici)
        lot = self.yeni_lot(siparis=s)
        self.assertContains(self.client.get(reverse("lot_listesi")), "kucuk-resim")
        self.assertTrue(lot.pk)
        ekran = self.client.get(reverse("istasyon_ekrani", args=[Asama.objects.get(ad="Lazer kesim 1").pk]))
        self.assertContains(ekran, 'id="sz-musteri"')

    def test_pelusa_lazer_ve_nakis_yok(self):
        """2026-11-24: peluşa lazer deseni ve nakış yapılamaz: desenli / nakışlı bordür, nakışlı madalyon, nakış paneli,
        desenli şerit peluş olamaz (uyarı engel, sipariş gönderilemez); düz parçada peluş serbest."""
        from . import parcali

        v = parcali.temizle({**parcali.hazir_degerler("IPS-442")})
        self.assertEqual(parcali.pelus_yasaklari(v), [])
        desenli = next(i for i in range(1, v["halka_sayisi"] + 1) if v[f"h{i}_tur"] == "desenli")
        kotu = parcali.temizle({**v, f"h{desenli}_malzeme": "pelus_krem"})
        self.assertEqual([a[0] for a in parcali.pelus_yasaklari(kotu)], [f"h{desenli}_malzeme"])
        self.assertTrue(any(u["engel"] and "peluş olamaz" in u["metin"] for u in parcali.halkali_uyari_listesi(kotu)))
        duz = parcali.temizle({**v, f"h{desenli}_tur": "duz", f"h{desenli}_malzeme": "pelus_krem"})
        self.assertEqual(parcali.pelus_yasaklari(duz), [])
        mad = parcali.temizle({**v, "orta": "duz", "madalyon": "nakisli", "madalyon_malzeme": "pelus_beyaz"})
        self.assertIn("madalyon_malzeme", [a[0] for a in parcali.pelus_yasaklari(mad)])
        # bayi gönderemez
        with self.settings(STUDYO_BAYIYE_ACIK=False):
            self.client.force_login(self.bayi_hesap)
            veri = {k: ("on" if x is True else x) for k, x in kotu.items() if x not in (None, False)}
            veri.update({"adet": "1", "katalog": "IPS-442"})
            yanit = self.client.post(reverse("parcali_studyo"), veri)
            self.assertEqual(yanit.status_code, 200)
            self.assertContains(yanit, "peluşa lazer ve nakış yapılamaz")
            self.assertContains(self.client.get(reverse("parcali_studyo") + "?hazir=IPS-442"), "pelusYasakliAlanlar")

    def test_bordur_boyanmaz_fotograf_desenleri(self):
        """2026-11-30: desenli bordürün malzemesi değişince fotoğraftaki bordür boyanmaz, baştan çizilir (boyama kesik
        kenarında eski rengi bırakıyordu); vitrin modellerinin deseni fotoğraftan çizilen FD01–04, kesim notu teknik."""
        from . import foto_temel, hali_gorsel, parcali

        self.assertEqual(parcali.hazir_degerler("BNA-019")["h2_desen"], "FD01")
        self.assertEqual(parcali.hazir_degerler("IPS-442")["h1_desen"], "FD02")
        self.assertEqual(parcali.hazir_degerler("IPS-457")["h1_desen"], "FD03")
        self.assertEqual(parcali.hazir_degerler("IPS-476")["h1_desen"], "FD04")
        for kod in ("FD01", "FD02", "FD03", "FD04"):
            self.assertIs(hali_gorsel.desen_bilgisi()[kod]["lazer_dosyasi"], False)
        b = parcali.temizle({**parcali.hazir_degerler("BNA-018"), "katalog": "BNA-018"}, set(hali_gorsel.desen_bilgisi()))
        v = parcali.temizle({**b, "h1_malzeme": "bienca_bn01"}, set(hali_gorsel.desen_bilgisi()))
        self.assertEqual(foto_temel.renklenecekler(v, b), {})
        self.assertIn(("h", 1), foto_temel.degisenler(v, b))
        # eni değişen bordür de fotoğraftan esnetilmez, çizilir (düz ya da desenli)
        genis = parcali.temizle({**b, "h1_gen": b["h1_gen"] + 6}, set(hali_gorsel.desen_bilgisi()))
        self.assertIn(("h", 1), foto_temel.degisenler(genis, b))
        r = parcali.temizle({**parcali.hazir_degerler("RNO-010"), "katalog": "RNO-010"}, set(hali_gorsel.desen_bilgisi()))
        self.assertIn(("h", 1), foto_temel.degisenler(parcali.temizle({**r, "h1_gen": r["h1_gen"] + 4},
                                                                      set(hali_gorsel.desen_bilgisi())), r))
        self.assertNotIn(("h", 2), foto_temel.degisenler(parcali.temizle({**r, "h1_gen": r["h1_gen"] + 4},
                                                                         set(hali_gorsel.desen_bilgisi())), r))
        # desen kutusu seçili bordür malzemesi + zemin + biye ile çizilir; bilinmeyen malzemede eski sabit resim
        self.client.force_login(self.bayi_hesap)
        adres = reverse("tasarim_desen_onizleme", args=["FD03"])
        y = self.client.get(adres + "?m=bienca_bn01&z=pelus_siyah&k=gumus")
        self.assertEqual(y.status_code, 200)
        self.assertEqual(y["Content-Type"], "image/jpeg")
        self.assertEqual(self.client.get(adres + "?m=yok&z=pelus_siyah").status_code, 200)
        self.assertEqual(self.client.get(reverse("parcali_malzeme", args=["kahve_keten"])).status_code, 200)
        v = parcali.temizle({**parcali.hazir_degerler("IPS-457"), "katalog": "IPS-457"}, set(hali_gorsel.desen_bilgisi()))
        self.assertTrue(any(u["teknik"] and "FD03" in u["metin"] and "lazer dosyası atölyede" in u["metin"]
                            for u in parcali.halkali_uyari_listesi(v)))


    def test_odamda_gor_baglantisi(self):
        """2026-11-30: 🏠 Odamda gör — giriş yapmış hesap bağlantı açar, sayfa ve halı dosyası girişsiz, 1 gün sonra kapanır;
        bayi yalnız vitrin modeli tasarımını gösterebilir; GLB gerçek ölçüde (metre)."""
        from datetime import timedelta
        from urllib.parse import urlencode

        from django.test import Client
        from django.utils import timezone

        from . import ar, parcali
        from .models import GorBaglantisi

        adres = reverse("gor_baglantisi")
        self.assertEqual(self.client.post(adres, {"tur": "model", "kod": "TOS-035"}).status_code, 302)  # giriş yok
        self.client.force_login(self.bayi_hesap)
        r = self.client.post(adres, {"tur": "model", "kod": "TOS-035", "en": "200", "boy": "300"})
        self.assertEqual(r.status_code, 200)
        yol = r.json()["adres"].split("testserver")[-1]
        b = GorBaglantisi.objects.get(anahtar=yol.strip("/").split("/")[-1])
        self.assertAlmostEqual((b.son_gecerlilik - timezone.now()).total_seconds() / 3600, 24, delta=0.1)
        musteri = Client()  # girişsiz
        sayfa = musteri.get(yol)
        self.assertContains(sayfa, "200 × 300 cm")
        self.assertContains(sayfa, "model-viewer")
        js, _ = ar.glb_oku(musteri.get(yol + "hali.glb").content)
        ust = js["accessors"][js["meshes"][0]["primitives"][0]["attributes"]["POSITION"]]
        self.assertEqual([round(x, 3) for x in ust["max"]], [1.0, 0.03, 1.5])  # deri / kürk 3 cm kalın
        self.assertEqual(musteri.get(yol + "hali.jpg")["Content-Type"], "image/jpeg")
        # tasarım: vitrin modeli olur, öteki model olmaz
        hd = parcali.hazir_degerler("IPS-442")
        sorgu = urlencode({k: v for k, v in hd.items() if v is not None}, doseq=True)
        r = self.client.post(adres, {"tur": "tasarim", "sorgu": sorgu, "git": "1"})
        self.assertEqual(r.status_code, 302)
        js, _ = ar.glb_oku(musteri.get(r["Location"] + "hali.glb").content)
        ust = js["accessors"][js["meshes"][0]["primitives"][0]["attributes"]["POSITION"]]
        self.assertAlmostEqual(ust["max"][0], float(hd["en"]) / 200, places=3)
        yasak = sorgu.replace("katalog=IPS-442", "katalog=IPS-455")
        red = self.client.post(adres, {"tur": "tasarim", "sorgu": yasak})
        self.assertEqual(red.status_code, 403)
        self.assertIn("önce Tasarla'da bir model seçin", red.json()["hata"])  # düğme nedenini yazar (2026-12-16)
        # yönetici bayi gözüyle her tasarımı açabilir (2026-12-16: 'açılamadı' hatası)
        from .bayi_siniri import GOZ_ANAHTARI
        from django.contrib.auth.models import User
        yonetici = User.objects.create_superuser("gozcu", password="x")
        goz = Client()
        goz.force_login(yonetici)
        oturum = goz.session
        from .models import hesap_bayisi
        oturum[GOZ_ANAHTARI] = hesap_bayisi(self.bayi_hesap).pk
        oturum.save()
        self.assertEqual(goz.post(adres, {"tur": "tasarim", "sorgu": yasak}).status_code, 200)
        # süresi dolan bağlantı kapanır
        b.son_gecerlilik = timezone.now() - timedelta(minutes=1)
        b.save()
        self.assertEqual(musteri.get(yol).status_code, 410)
        self.assertEqual(musteri.get(yol + "hali.glb").status_code, 404)
        self.assertEqual(musteri.get("/gor/yok-boyle-bir-sey/").status_code, 410)  # 2026-12-30: silinmiş bağlantı da sade sayfa
        # oval halı: yanları düz çevre, dosya okunur
        js, _ = ar.glb_oku(ar.glb(musteri.get(r["Location"] + "hali.jpg").content, 120, 180, "oval"))
        self.assertEqual(len(js["meshes"][0]["primitives"]), 2)
        # düğmeler iki ekranda da
        self.assertContains(self.client.get(reverse("bayi_siparis") + "?model=TOS-035"), "data-odamda-gor")
        self.assertContains(self.client.get(reverse("parcali_studyo") + "?hazir=IPS-442"), "data-musteriye-gonder")

    def test_salonda_gor(self):
        """🛋 Salonda gör (2026-12-14): Tasarla, model sayfası, Showroom ve müşteri bağlantısında düğme;
        müşteri bağlantısında kabartma resmi girişsiz; eşya modelleri ve dokular programın içinde."""
        from django.contrib.staticfiles import finders
        from django.test import Client

        from .models import GorBaglantisi
        for yol in ["uretim/salon.js", "uretim/salon/model/mid_century_lounge_chair.glb", "uretim/salon/doku/balik.jpg",
                    "uretim/salon/koltuk_maske.png", "uretim/vendor/three/jsm/loaders/GLTFLoader.js"]:
            self.assertTrue(finders.find(yol), yol)
        self.client.force_login(self.bayi_hesap)
        for adres in [reverse("parcali_studyo") + "?hazir=IPS-442", reverse("bayi_siparis") + "?model=TOS-035",
                      reverse("showroom_model", args=["TOS-035"])]:
            self.assertContains(self.client.get(adres), 'id="salon-ac"', msg_prefix=adres)
        r = self.client.post(reverse("gor_baglantisi"), {"tur": "model", "kod": "TOS-035", "en": "200", "boy": "300"})
        yol = r.json()["adres"].split("testserver")[-1]
        musteri = Client()
        sayfa = musteri.get(yol)
        self.assertContains(sayfa, 'id="salon-ac"')
        self.assertContains(sayfa, '"kalinlik"')
        k = musteri.get(yol + "kabartma")
        self.assertEqual(k.status_code, 200)
        self.assertIn(k["Content-Type"], ("image/png", "image/jpeg"))
        b = GorBaglantisi.objects.get(anahtar=yol.strip("/").split("/")[-1])
        b.son_gecerlilik = timezone.now() - timedelta(minutes=1)
        b.save()
        self.assertEqual(musteri.get(yol + "kabartma").status_code, 404)


class YavasIstekTesti(TestCase):
    def test_yavas_istek_gunluge_yazilir(self):
        import contextlib
        import io

        hata = io.StringIO()
        with self.settings(YAVAS_ISTEK_ESIGI=0), contextlib.redirect_stderr(hata):
            yanit = self.client.get("/saglik/")
        self.assertEqual(yanit.status_code, 200)
        self.assertIn("YAVAŞ GET /saglik/ 200 toplam", hata.getvalue())
        self.assertIn("sorgu", hata.getvalue())
        hata = io.StringIO()
        with contextlib.redirect_stderr(hata):  # eşiğin altı: satır yok
            self.client.get("/giris/")
        self.assertNotIn("YAVAŞ", hata.getvalue())


class HizliBitirmeTesti(TemelVeri):
    """✓ Bitti (bilgi istemeyen istasyonda tek dokunuş), ofisin kalan istasyonları 'yapıldı' girmesi, İşler sıralaması."""

    def setUp(self):
        from .models import HaliTuru, HesapAyari
        self.ist = lambda ad: Asama.objects.get(ad=ad)
        self.sp = Siparis.objects.create(musteri=self.siparis.musteri, urun="Halı",
                                         hali_turu=HaliTuru.objects.get(ad="Suni deri halı"),
                                         teslim_tarihi=timezone.localdate() + timedelta(days=5))
        self.lot = self.yeni_lot(siparis=self.sp)
        i = servisler.islem_baslat(lot=self.lot, asama=self.ist("Lazer kesim 2"), personel=self.ahmet)
        servisler.islem_bitir(islem=i, personel=self.ahmet)
        self.lot.refresh_from_db()
        self.tel = get_user_model().objects.create_user("zz_tel", password="x")
        HesapAyari.objects.create(kullanici=self.tel, personel=self.ayse, istasyon=self.ist("Zig-zag"))

    def test_bitti_dugmesi_tek_dokunusla_siradakine_gecirir(self):
        zz = self.ist("Zig-zag")
        self.client.force_login(self.tel)
        ekran = self.client.get(reverse("istasyon_parca", args=[zz.pk]))
        self.assertContains(ekran, reverse("istasyon_hizli_bitir", args=[zz.pk]))
        self.assertContains(ekran, "✓ Bitti")
        yanit = self.client.post(reverse("istasyon_hizli_bitir", args=[zz.pk]), {"lot": self.lot.pk})
        # sıradaki Biye / Kenar dikişi ve siparişte kenar yok → önce 'Sonra nereye?' (2026-12-23)
        self.assertTrue(yanit["Location"].startswith(reverse("sonra_nereye", args=[self.lot.pk])))
        self.lot.refresh_from_db()
        islem = self.lot.islemler.get(asama=zz)
        self.assertEqual((islem.personel, islem.bitiren), (self.ayse, self.ayse))
        self.assertEqual(self.lot.durum, "bekliyor")
        self.assertEqual(self.lot.siradaki_metni, "Biye / Kenar dikişi")
        self.assertEqual(uyarilar.gelenler(zz), [])
        # ikinci basış (eski ekran) bir şey yapmaz
        self.client.post(reverse("istasyon_hizli_bitir", args=[zz.pk]), {"lot": self.lot.pk})
        self.assertEqual(self.lot.islemler.filter(asama=zz).count(), 1)
        # lazerde ✓ Bitti yok, olsa da sunucu kabul etmez (malzeme / ölçü girilir)
        lazer = self.ist("Lazer kesim 1")
        yeni = self.yeni_lot(siparis=self.sp)
        self.assertFalse(servisler.hizli_bitirilir_mi(yeni, lazer))
        self.assertNotContains(self.client.get(reverse("istasyon_parca", args=[lazer.pk])), "✓ Bitti")

    def test_sonra_nereye_ve_ilk_baslayan_kenari_baglar(self):
        """2026-12-23: kenar yazılmamış siparişte iş Biye ve Kenar dikişinde görünür; Zig-zag bitirince 'Sonra nereye?'
        sorulur, seçilen istasyon siparişi alır; 'Bilmiyorum' derse hepsinde kalır, ilk başlayan siparişi kendine bağlar
        ve aynı siparişin öteki işi de yalnız oraya düşer."""
        zz, biye, kenar = self.ist("Zig-zag"), self.ist("Biye"), self.ist("Kenar dikişi")
        ikinci = self.yeni_lot(siparis=self.sp)  # aynı siparişin öteki işi (ör. bölünmüş IS-…/2)
        i = servisler.islem_baslat(lot=ikinci, asama=self.ist("Lazer kesim 2"), personel=self.ahmet)
        servisler.islem_bitir(islem=i, personel=self.ahmet)
        self.client.force_login(self.tel)
        yanit = self.client.post(reverse("istasyon_hizli_bitir", args=[zz.pk]), {"lot": self.lot.pk})
        adres = yanit["Location"]
        sayfa = self.client.get(adres)
        self.assertContains(sayfa, "Sonra nereye?")
        self.assertContains(sayfa, 'value="biye"')
        self.assertContains(sayfa, 'value="kenar_dikisi"')
        self.assertContains(sayfa, "Bilmiyorum")
        # Bilmiyorum → hepsinde görünür, satırda 'kenar belli değil'
        self.client.post(adres.split("?")[0], {"kenar": "", "asama": zz.pk, "geri": "/"})
        self.sp.refresh_from_db()
        self.assertEqual(self.sp.kenar, "")
        self.assertIn(self.lot, [k.lot for k in uyarilar.gelenler(biye)])
        self.assertIn(self.lot, [k.lot for k in uyarilar.gelenler(kenar)])
        self.assertContains(self.client.get(reverse("istasyon_parca", args=[biye.pk])), "kenar belli değil")
        # ilk başlayan (Kenar dikişi) siparişi bağlar → öteki iş Zig-zag'dan sonra yalnız Kenar dikişine
        servisler.islem_baslat(lot=self.lot, asama=kenar, personel=self.ayse)
        self.sp.refresh_from_db()
        self.assertEqual(self.sp.kenar, "kenar_dikisi")
        servisler.hizli_bitir(lot=ikinci, asama=zz, personel=self.ayse)
        ikinci.refresh_from_db()
        self.assertEqual([a.ad for a in ikinci.siradaki_asamalar], ["Kenar dikişi"])
        self.assertNotIn(ikinci, [k.lot for k in uyarilar.gelenler(biye)])
        self.assertEqual(servisler.kenar_secenekleri(ikinci, zz), [])  # artık sorulmaz
        # seçimle: yeni siparişte Zig-zag 'Sonra nereye? → Biye' der
        sp2 = Siparis.objects.create(musteri=self.sp.musteri, urun="Halı", hali_turu=self.sp.hali_turu,
                                     teslim_tarihi=self.sp.teslim_tarihi)
        lot2 = self.yeni_lot(siparis=sp2)
        servisler.islem_bitir(islem=servisler.islem_baslat(lot=lot2, asama=self.ist("Lazer kesim 2"), personel=self.ahmet),
                              personel=self.ahmet)
        adres = self.client.post(reverse("istasyon_hizli_bitir", args=[zz.pk]), {"lot": lot2.pk})["Location"]
        geri = self.client.post(adres.split("?")[0], {"kenar": "biye", "asama": zz.pk, "geri": "/istasyon/"})
        self.assertEqual(geri["Location"], "/istasyon/")
        sp2.refresh_from_db()
        self.assertEqual(sp2.kenar, "biye")
        self.assertEqual([k.lot for k in uyarilar.gelenler(kenar) if k.lot == lot2], [])
        self.assertIn(lot2, [k.lot for k in uyarilar.gelenler(biye)])
        # dışarıya geri adresi kabul edilmez
        self.assertEqual(self.client.get(reverse("sonra_nereye", args=[lot2.pk]) + "?geri=https://kotu.example/")["Location"],
                         reverse("pano"))

    def test_ortak_tablette_pin_sorulur_ofis_kullanamaz(self):
        zz = self.ist("Zig-zag")
        ortak = get_user_model().objects.create_user("ortak", password="x")
        self.client.force_login(ortak)
        sayfa = self.client.post(reverse("istasyon_hizli_bitir", args=[zz.pk]), {"lot": self.lot.pk})
        self.assertContains(sayfa, 'name="pin"')
        self.assertFalse(self.lot.islemler.filter(asama=zz).exists())
        self.client.post(reverse("istasyon_hizli_bitir", args=[zz.pk]),
                         {"lot": self.lot.pk, "personel": self.ahmet.pk, "pin": "1234"})
        self.assertEqual(self.lot.islemler.get(asama=zz).bitiren, self.ahmet)
        ofis = get_user_model().objects.create_user("ofis_k", password="x", is_staff=True)
        self.client.force_login(ofis)
        self.assertEqual(self.client.post(reverse("istasyon_hizli_bitir", args=[zz.pk]), {"lot": self.lot.pk}).status_code, 403)

    def test_ofis_kalan_istasyonlari_yapildi_girer(self):
        ofis = get_user_model().objects.create_user("ofis_k", password="x", is_staff=True)
        self.client.force_login(ofis)
        adres = reverse("lot_kalanlari_tamamla", args=[self.lot.pk])
        self.assertContains(self.client.get(reverse("lot_detay", args=[self.lot.pk])), adres)
        sayfa = self.client.get(adres)
        self.assertContains(sayfa, "Zig-zag")
        self.assertContains(sayfa, 'name="adim_1"')  # Biye / Kenar dikişi seçimi
        kenar = self.ist("Kenar dikişi")
        self.assertContains(self.client.post(adres, {"adim_1": kenar.pk}), "Kim yaptığını seçin")
        yanit = self.client.post(adres, {"personel": self.ayse.pk, "adim_0": self.ist("Zig-zag").pk, "adim_1": kenar.pk})
        self.assertRedirects(yanit, reverse("lot_detay", args=[self.lot.pk]))
        self.lot.refresh_from_db()
        self.sp.refresh_from_db()
        self.assertEqual((self.lot.durum, self.sp.durum), ("tamamlandi", "tamamlandi"))
        adlar = [i.asama.ad for i in self.lot.islemler.order_by("baslangic", "pk")]
        self.assertEqual(adlar, ["Lazer kesim 2", "Zig-zag", "Kenar dikişi"])
        self.assertIn("Sonradan girildi", self.lot.islemler.get(asama=kenar).aciklama)
        from .models import IsNotu
        self.assertFalse(IsNotu.objects.filter(lot=self.lot).exists())  # notlar listesine düşmez
        # istasyon hesabı bu sayfayı açamaz
        self.client.force_login(self.tel)
        self.assertEqual(self.client.get(adres).status_code, 403)

    def test_acik_islem_bitirilir_ilk_istasyonda_acik_olmaz(self):
        zz = self.ist("Zig-zag")
        servisler.islem_baslat(lot=self.lot, asama=zz, personel=self.ahmet)
        yapilan = servisler.kalanlari_tamamla(lot=self.lot, personel=self.ayse)
        self.assertEqual(yapilan, ["Zig-zag", "Biye"])
        self.assertEqual(self.lot.islemler.get(asama=zz).personel, self.ahmet)
        yeni = self.yeni_lot(siparis=self.sp)
        servisler.islem_baslat(lot=yeni, asama=self.ist("Lazer kesim 1"), personel=self.ahmet)
        with self.assertRaises(ValidationError):
            servisler.kalanlari_tamamla(lot=yeni, personel=self.ayse)

    def test_isler_tamamlananlar_bitis_tarihine_gore_ve_istasyon_kapsami(self):
        eski = self.lot
        servisler.kalanlari_tamamla(lot=eski, personel=self.ayse)
        yeni = self.yeni_lot(siparis=self.sp)
        i = servisler.islem_baslat(lot=yeni, asama=self.ist("Lazer kesim 1"), personel=self.ahmet)
        servisler.islem_bitir(islem=i, personel=self.ahmet)
        servisler.kalanlari_tamamla(lot=yeni, personel=self.ayse)
        IslemKaydi.objects.filter(lot=eski).update(bitis=timezone.now() - timedelta(days=3))
        ofis = get_user_model().objects.create_user("ofis_k", password="x", is_staff=True)
        self.client.force_login(ofis)
        sayfa = self.client.get(reverse("lot_listesi") + "?durum=tamamlandi").content.decode()
        self.assertLess(sayfa.index(yeni.lot_no), sayfa.index(eski.lot_no))
        self.assertIn("Bitiş", sayfa)
        # istasyon hesabı: varsayılan şu an burada olanlar, 'Buradan geçenler' bitmişleri de gösterir
        bekleyen = self.yeni_lot(siparis=self.sp)
        i = servisler.islem_baslat(lot=bekleyen, asama=self.ist("Lazer kesim 1"), personel=self.ahmet)
        servisler.islem_bitir(islem=i, personel=self.ahmet)
        self.client.force_login(self.tel)
        burada = self.client.get(reverse("lot_listesi")).content.decode()
        self.assertIn(bekleyen.lot_no, burada)
        self.assertNotIn(eski.lot_no, burada)
        gecenler = self.client.get(reverse("lot_listesi") + "?kapsam=gecenler&durum=hepsi").content.decode()
        self.assertIn(eski.lot_no, gecenler)
        self.assertNotIn(bekleyen.lot_no, gecenler)


class KvkkTesti(TemelVeri):
    """2026-12: gizlilik sayfası, Hesabım, hesap silme, iletişim onayı, saklama süresi dolan verilerin silinmesi."""

    def setUp(self):
        from django.contrib.auth.models import User

        from .models import HesapAyari

        self.musteri = Musteri.objects.create(ad="Bayi KVKK", telefon="05001112233")
        self.bayi = User.objects.create_user("bayikvkk", password="Deneme.1234")
        HesapAyari.objects.create(kullanici=self.bayi, musteri=self.musteri)

    def test_gizlilik_ve_hesap_silme_sayfalari_girissiz(self):
        yanit = self.client.get(reverse("gizlilik"))
        self.assertEqual(yanit.status_code, 200)
        self.assertContains(yanit, "taşınmaktadır")
        self.assertContains(yanit, "1700622295")
        with override_settings(BARINDIRMA_TURKIYE=True):
            self.assertContains(self.client.get(reverse("gizlilik")), "Kişisel veriler yurt dışına aktarılmaz")
        self.assertEqual(self.client.get(reverse("hesap_silme_bilgi")).status_code, 200)
        # bayi de açabilir (bayi sınırı)
        self.client.login(username="bayikvkk", password="Deneme.1234")
        self.assertEqual(self.client.get(reverse("gizlilik")).status_code, 200)
        self.assertContains(self.client.get(reverse("hesabim")), "Hesabımı sil")

    def test_iletisim_onayi_ve_hesap_silme(self):
        from .models import BildirimAboneligi, IletisimOnayi

        self.client.login(username="bayikvkk", password="Deneme.1234")
        self.client.post(reverse("hesabim"), {"onay": "on"})
        self.assertTrue(IletisimOnayi.son(self.bayi))
        self.client.post(reverse("hesabim"), {})
        self.assertFalse(IletisimOnayi.son(self.bayi))
        self.assertEqual(IletisimOnayi.objects.filter(kullanici=self.bayi).count(), 2)
        self.client.post(reverse("hesabim"), {"onay": "on"})
        BildirimAboneligi.objects.create(kullanici=self.bayi, endpoint="https://ornek/1", p256dh="a", auth="b")
        # yanlış şifre: silinmez
        self.client.post(reverse("hesabimi_sil"), {"sifre": "yanlis", "eminim": "on"})
        self.bayi.refresh_from_db()
        self.assertTrue(self.bayi.is_active)
        yanit = self.client.post(reverse("hesabimi_sil"), {"sifre": "Deneme.1234", "eminim": "on"})
        self.assertContains(yanit, "Hesabınız silindi")
        self.bayi.refresh_from_db()
        self.assertFalse(self.bayi.is_active)
        self.assertTrue(self.bayi.username.startswith("silinen-"))
        self.assertFalse(self.bayi.has_usable_password())
        self.assertFalse(BildirimAboneligi.objects.filter(kullanici=self.bayi).exists())
        self.assertFalse(IletisimOnayi.son(self.bayi))
        self.musteri.refresh_from_db()
        self.assertEqual(self.musteri.telefon, "")
        self.assertIn("kendi isteğiyle silindi", self.musteri.notlar)
        self.assertFalse(self.client.login(username="bayikvkk", password="Deneme.1234"))

    def test_calisan_hesabi_kendini_silemez(self):
        from django.contrib.auth.models import User

        User.objects.create_user("ofiskvkk", password="Deneme.1234", is_staff=True)
        self.client.login(username="ofiskvkk", password="Deneme.1234")
        self.client.post(reverse("hesabimi_sil"), {"sifre": "Deneme.1234", "eminim": "on"})
        self.assertTrue(User.objects.get(username="ofiskvkk").is_active)

    def test_saklama_suresi_dolanlar_silinir(self):
        from django.core.files.base import ContentFile

        from . import kvkk
        from .models import IletisimOnayi, OturumKaydi, SiparisFotografi

        bugun = timezone.localdate()
        eski = Siparis.objects.create(musteri=self.musteri, urun="Eski", durum="sevk", teslim_tarihi=bugun,
                                      sevk_tarihi=bugun - timedelta(days=800))
        yeni = Siparis.objects.create(musteri=self.musteri, urun="Yeni", durum="sevk", teslim_tarihi=bugun,
                                      sevk_tarihi=bugun - timedelta(days=100))
        f_eski = SiparisFotografi(siparis=eski)
        f_eski.resim.save("e.jpg", ContentFile(b"x"), save=True)
        f_yeni = SiparisFotografi(siparis=yeni)
        f_yeni.resim.save("y.jpg", ContentFile(b"x"), save=True)
        eski_yol = f_eski.resim.path
        OturumKaydi.objects.create(kullanici_adi="a", tur="giris", zaman=timezone.now() - timedelta(days=800))
        OturumKaydi.objects.create(kullanici_adi="b", tur="giris")
        # ayrılan personel: PIN hemen silinir, 5 yıl sonra ad anonim
        self.ayse.aktif = False
        self.ayse.save()
        self.ayse.refresh_from_db()
        self.assertTrue(self.ayse.pin.startswith("!"))
        self.assertEqual(self.ayse.ayrilis, bugun)
        Personel.objects.filter(pk=self.ayse.pk).update(ayrilis=bugun - timedelta(days=6 * 365))
        # onay: eski verilip eski geri alınan → silinir; eski ama hâlâ geçerli onay → kalır
        o1 = IletisimOnayi.objects.create(kullanici=self.bayi, onay=True, zaman=timezone.now() - timedelta(days=1500))
        o2 = IletisimOnayi.objects.create(kullanici=self.bayi, onay=False, zaman=timezone.now() - timedelta(days=1200))
        from django.contrib.auth.models import User
        baska = User.objects.create_user("onayli")
        o3 = IletisimOnayi.objects.create(kullanici=baska, onay=True, zaman=timezone.now() - timedelta(days=1500))

        sonuc = kvkk.imha()
        self.assertEqual(sonuc["sipariş fotoğrafı"], 1)
        self.assertFalse(SiparisFotografi.objects.filter(pk=f_eski.pk).exists())
        self.assertFalse(Path(eski_yol).exists())
        self.assertTrue(SiparisFotografi.objects.filter(pk=f_yeni.pk).exists())
        self.assertEqual(list(OturumKaydi.objects.values_list("kullanici_adi", flat=True)), ["b"])
        self.ayse.refresh_from_db()
        self.assertTrue(self.ayse.ad_soyad.startswith("Ayrılan personel"))
        self.assertFalse(IletisimOnayi.objects.filter(pk__in=[o1.pk, o2.pk]).exists())
        self.assertTrue(IletisimOnayi.objects.filter(pk=o3.pk).exists())
        # tekrar çalışınca bir şey değişmez; günlük tetik günde bir kez
        self.assertEqual(kvkk.imha()["personel anonim"], 0)
        self.assertIsNotNone(kvkk.gunluk_imha())
        self.assertIsNone(kvkk.gunluk_imha())
        f_yeni.resim.delete(save=False)


class ShowroomTesti(TemelVeri):
    """2026-12: Showroom (Tasarla modülü), Seçimim, favori, son bakılanlar, sipariş mesajı, kalıcı vitrin, mağaza."""

    def setUp(self):
        from django.contrib.auth.models import User

        from .models import HesapAyari

        self.musteri = Musteri.objects.create(ad="Bayi Showroom", telefon="05321112233")
        self.bayi = User.objects.create_user("bayisr", password="Deneme.1234")
        HesapAyari.objects.create(kullanici=self.bayi, musteri=self.musteri)
        self.client.force_login(self.bayi)

    def _ekle(self, **g):
        import json
        return self.client.post(reverse("secim_ekle"), json.dumps(g), content_type="application/json")

    def test_showroom_sayfalari_ve_secimim(self):
        from .models import ShowroomSecimi
        for ad in ("showroom_vitrin", "showroom_kartela", "showroom_secimim", "showroom_odamda", "bayi_secimim", "bayi_ana"):
            self.assertEqual(self.client.get(reverse(ad)).status_code, 200, ad)
        sayfa = self.client.get(reverse("showroom_model", args=["IPS-476"]))
        self.assertContains(sayfa, "Seçimime ekle")
        self.assertNotContains(sayfa, "₺")  # fiyat yok
        stud = self.client.get(reverse("parcali_studyo") + "?hazir=IPS-457&showroom=1")
        self.assertContains(stud, 'id="sade"')
        self.assertContains(stud, "Bordür zemini")
        # seçime ekle (ölçü + renk) → listede, not, siparişe çevir
        yanit = self._ekle(tur="model", kod="IPS-476", veri={"en": 200, "boy": 290, "foto_renk": 1})
        self.assertEqual(yanit.status_code, 200)
        s = ShowroomSecimi.objects.get(musteri=self.musteri)
        self.assertEqual((s.veri.get("en"), s.veri.get("boy")), (200, 290))
        self.assertIn(self._ekle(tur="model", kod="YOK-999", veri={}).status_code, (400, 404))
        self.client.post(reverse("secim_not", args=[s.pk]), {"not": "salon için " * 30})
        s.refresh_from_db()
        self.assertLessEqual(len(s.kisa_not), 120)
        cevir = self.client.post(reverse("siparise_cevir", args=[s.pk]))
        self.assertEqual(cevir.status_code, 302)
        self.assertIn("model=IPS-476", cevir["Location"])
        self.assertIn("en=200", cevir["Location"])
        self.assertEqual(self.client.get(cevir["Location"]).status_code, 200)
        # başka bayinin seçimi silinemez
        from django.contrib.auth.models import User

        from .models import HesapAyari
        baska = Musteri.objects.create(ad="Öteki bayi")
        u = User.objects.create_user("oteki", password="x")
        HesapAyari.objects.create(kullanici=u, musteri=baska)
        self.client.force_login(u)
        self.assertEqual(self.client.post(reverse("secim_sil", args=[s.pk])).status_code, 404)
        self.assertTrue(ShowroomSecimi.objects.filter(pk=s.pk).exists())

    def test_secim_30_gun_sonra_silinir(self):
        from . import kvkk
        from .models import ShowroomSecimi
        self._ekle(tur="model", kod="IPS-476", veri={"en": 160, "boy": 230})
        s = ShowroomSecimi.objects.get(musteri=self.musteri)
        ShowroomSecimi.objects.filter(pk=s.pk).update(guncelleme=timezone.now() - timedelta(days=31))
        kvkk.imha()
        self.assertFalse(ShowroomSecimi.objects.filter(pk=s.pk).exists())

    def test_favori_ve_son_bakilan_ve_arama(self):
        from .models import ShowroomSecimi
        y = self.client.post(reverse("favori"), {"kod": "IPS-476"})
        self.assertTrue(y.json()["favori"])
        self.assertTrue(ShowroomSecimi.objects.filter(musteri=self.musteri, kod="IPS-476", veri={}).exists())
        self.assertFalse(self.client.post(reverse("favori"), {"kod": "IPS-476"}).json()["favori"])
        self.client.post(reverse("son_bakilan"), {"kod": "BNA-018"})
        self.assertIn("BNA-018", self.client.session.get("son_bakilanlar", []))
        self.assertEqual(self.client.get(reverse("bayi_siparis") + "?ara=grek").status_code, 200)

    def test_siparis_mesaji_bayi_ofis(self):
        from django.contrib.auth.models import User

        from .models import SiparisMesaji
        sp = Siparis.objects.create(musteri=self.musteri, urun="Halı", teslim_tarihi=timezone.localdate())
        self.client.post(reverse("bayi_mesaj", args=[sp.pk]), {"metin": "Teslimi öne alabilir miyiz?"})
        m = SiparisMesaji.objects.get(siparis=sp)
        self.assertTrue(m.bayiden and not m.okundu)
        # başka bayinin siparişine yazamaz
        self.assertEqual(self.client.post(reverse("bayi_mesaj", args=[self.siparis.pk]), {"metin": "x"}).status_code, 404)
        from .hesaplar import ofis_grubu
        ofis = User.objects.create_user("ofissr", password="x")
        ofis.groups.add(ofis_grubu())
        self.client.force_login(ofis)
        self.assertContains(self.client.get(reverse("siparis_detay", args=[sp.pk])), "Teslimi öne alabilir miyiz?")
        self.client.post(reverse("ofis_mesaj", args=[sp.pk]), {"metin": "Olur, cuma."})
        m.refresh_from_db()
        self.assertTrue(m.okundu)
        self.client.force_login(self.bayi)
        self.assertContains(self.client.get(reverse("bayi_ana")), "Olur, cuma.")

    def test_kalici_vitrin_girissiz(self):
        from .models import GorBaglantisi
        self.client.post(reverse("vitrin_baglantisi"))
        self.musteri.refresh_from_db()
        anahtar = self.musteri.vitrin_anahtari
        self.assertGreaterEqual(len(anahtar), 8)
        self.assertContains(self.client.get(reverse("hesabim")), anahtar)
        self.client.logout()
        sayfa = self.client.get(reverse("acik_vitrin", args=[anahtar]))
        self.assertContains(sayfa, "wa.me/905321112233")
        self.assertNotContains(sayfa, "₺")
        y = self.client.post(reverse("acik_vitrin_odamda", args=[anahtar]), {"kod": "IPS-476"})
        self.assertEqual(y.status_code, 302)
        self.assertTrue(GorBaglantisi.objects.filter(kod="IPS-476", olusturan=self.bayi).exists())
        self.assertEqual(self.client.get(reverse("acik_vitrin", args=["yanlisanahtar1"])).status_code, 404)
        # kapatınca eski QR açılmaz
        self.client.force_login(self.bayi)
        self.client.post(reverse("vitrin_baglantisi"), {"kapat": "1"})
        self.client.logout()
        self.assertEqual(self.client.get(reverse("acik_vitrin", args=[anahtar])).status_code, 404)

    def test_magaza_assetlinks_cevrimdisi_demo(self):
        from django.contrib.auth.models import User
        from django.core.management import call_command
        self.client.logout()
        with self.settings(ANDROID_SHA256=""):  # parmak izi yoksa boş liste
            self.assertEqual(self.client.get("/.well-known/assetlinks.json").json(), [])
        with self.settings(ANDROID_PAKET="com.biennafur.uygulama", ANDROID_SHA256="aa:bb"):
            v = self.client.get("/.well-known/assetlinks.json").json()
            self.assertEqual(v[0]["target"]["package_name"], "com.biennafur.uygulama")
            self.assertEqual(v[0]["target"]["sha256_cert_fingerprints"], ["AA:BB"])
        call_command("demo_bayi", "--sifre", "Demo.Sifre.2026")
        demo = User.objects.get(username="demo")
        self.assertTrue(demo.is_active and not demo.is_staff)
        self.assertEqual(Siparis.objects.filter(musteri__ad__startswith="Demo bayi").count(), 2)
        self.client.force_login(demo)
        self.assertEqual(self.client.get(reverse("bayi_ana")).status_code, 200)
        call_command("demo_bayi", "--kapat")
        demo.refresh_from_db()
        self.assertFalse(demo.is_active)

    def test_pelus_bordur_zemini(self):
        from . import hali_gorsel, parcali
        v = parcali.temizle({**parcali.hazir_degerler("IPS-457"), "katalog": "IPS-457", "desen_alti": "pelus_beyaz"},
                            set(hali_gorsel.desen_bilgisi()))
        self.assertEqual(v["desen_alti"], "pelus_beyaz")
        self.assertIn("zemini beyaz peluş", parcali.ozet(v))
        self.assertTrue(any("Bordür zemini" in a for a in parcali.montaj_sirasi(v)))
        # peluş olmayan modelde peluş desen altı kabul edilmez
        r = parcali.temizle({**parcali.hazir_degerler("RNO-004"), "katalog": "RNO-004", "desen_alti": "pelus_beyaz"},
                            set(hali_gorsel.desen_bilgisi()))
        self.assertNotEqual(r["desen_alti"], "pelus_beyaz")


class GirisVeBayiGozuTesti(TemelVeri):
    """2026-12-02: yeni giriş sayfası, girişten sonra ana sayfa, hızlı şifre, 👁 Bayi gözüyle (ofis bayi adına sipariş)."""

    def setUp(self):
        from django.contrib.auth.models import User

        from .hesaplar import ofis_grubu
        from .models import HesapAyari
        self.musteri = Musteri.objects.create(ad="Göz Bayi", telefon="05321112233")
        self.bayi = User.objects.create_user("gozbayi", password="Deneme.1234")
        HesapAyari.objects.create(kullanici=self.bayi, musteri=self.musteri)
        self.ofis = User.objects.create_user("gozofis", password="Deneme.1234", is_staff=True)
        self.ofis.groups.add(ofis_grubu())

    def test_giris_sayfasi_ve_ana_sayfaya_yonlendirme(self):
        sayfa = self.client.get(reverse("login") + "?next=/isler/")
        self.assertContains(sayfa, "Hoş geldiniz")
        self.assertContains(sayfa, reverse("giris_halisi", args=[1]))
        self.assertEqual(self.client.get(reverse("giris_halisi", args=[1]))["Content-Type"], "image/webp")
        self.assertEqual(self.client.get(reverse("giris_halisi", args=[7])).status_code, 404)
        y = self.client.post(reverse("login") + "?next=/tasarim/parcali/",
                             {"username": "gozbayi", "password": "Deneme.1234", "next": "/tasarim/parcali/"})
        self.assertEqual(y["Location"], reverse("bayi_ana"))
        self.client.logout()
        y = self.client.post(reverse("login"), {"username": "gozofis", "password": "Deneme.1234", "next": "/stok/"})
        self.assertEqual(y["Location"], reverse("pano"))
        self.client.logout()
        y = self.client.post(reverse("login"), {"username": "gozofis", "password": "Deneme.1234", "next": "/q/BNN-0001/"})
        self.assertEqual(y["Location"], "/q/BNN-0001/")  # okutulan QR etiketi girişten sonra açılır

    def test_sifre_300000_tur(self):
        from django.contrib.auth.hashers import PBKDF2PasswordHasher, check_password, make_password
        self.assertIn("$300000$", make_password("x"))
        eski = PBKDF2PasswordHasher().encode("x", PBKDF2PasswordHasher().salt())  # 1.000.000 tur
        yeni = []
        self.assertTrue(check_password("x", eski, setter=yeni.append))
        self.assertEqual(yeni, ["x"])  # girişte hızlı biçime geçer

    def test_bayi_gozuyle_ve_bayi_adina_siparis(self):
        from .models import SiparisMesaji
        # bayi kendisi açamaz
        self.client.force_login(self.bayi)
        self.client.post(reverse("bayi_gozu_ac", args=[self.musteri.pk]))
        self.assertNotIn("bayi_gozu", self.client.session)
        self.client.force_login(self.ofis)
        self.assertEqual(self.client.get(reverse("bayi_ana")).status_code, 403)
        self.assertContains(self.client.get(reverse("bayi_listesi")), "Bayi gözüyle")
        y = self.client.post(reverse("bayi_gozu_ac", args=[self.musteri.pk]))
        self.assertEqual(y["Location"], reverse("bayi_ana"))
        ana = self.client.get(reverse("bayi_ana"))
        self.assertContains(ana, "bayisinin gözüyle bakıyorsunuz")
        self.assertEqual(self.client.get(reverse("showroom_vitrin")).status_code, 200)
        # bayi adına sipariş (olduğu gibi)
        from .models import KatalogModeli
        model = KatalogModeli.objects.filter(aktif=True, bayiye_acik=True).exclude(resim="").first()
        y = self.client.post(reverse("bayi_siparis"), {
            "model": model.kod, "renk_notu": "Fotoğraftaki renklerle", "foto_renk": "on",
            "olcu-TOTAL_FORMS": "1", "olcu-INITIAL_FORMS": "0", "olcu-MIN_NUM_FORMS": "0", "olcu-MAX_NUM_FORMS": "20",
            "olcu-0-en_cm": "160", "olcu-0-boy_cm": "230", "olcu-0-adet": "1"})
        sp = Siparis.objects.filter(musteri=self.musteri).order_by("-pk").first()
        self.assertIsNotNone(sp, getattr(y, "context", None) and y.context.get("form") and y.context["form"].errors)
        self.assertIn("Ofis bayi adına girdi: gozofis", sp.notlar)
        # mesaj ofisin cevabı sayılır
        self.client.post(reverse("bayi_mesaj", args=[sp.pk]), {"metin": "Bilginize"})
        self.assertFalse(SiparisMesaji.objects.get(siparis=sp).bayiden)
        # müşteri sayfası örneği: bağlantı bayinin hesabıyla (Bayime yaz)
        y = self.client.post(reverse("musteri_ornegi", args=[self.musteri.pk]))
        self.assertEqual(y.status_code, 302)
        self.assertContains(self.client.get(y["Location"]), "wa.me/905321112233")
        # çık
        self.client.post(reverse("bayi_gozu_kapat"))
        self.assertEqual(self.client.get(reverse("bayi_ana")).status_code, 403)


class MesajlasmaTesti(TemelVeri):
    """2026-12-03: atölye mesajları + malzeme talebi, bayi ↔ ofis (genel, fotoğraf, istasyona ilet), müşteri → bayi isteği."""

    def setUp(self):
        from django.contrib.auth.models import User

        from .hesaplar import ofis_grubu
        from .models import HesapAyari
        self.lazer, self.zigzag = self.asamalar[0], self.asamalar[1]
        self.tablet = User.objects.create_user("lazertablet", password="Deneme.1234")
        HesapAyari.objects.create(kullanici=self.tablet, istasyon=self.lazer, personel=self.ahmet)
        self.tablet2 = User.objects.create_user("zigzagtablet", password="Deneme.1234")
        HesapAyari.objects.create(kullanici=self.tablet2, istasyon=self.zigzag)
        self.ofis = User.objects.create_user("mesajofis", password="Deneme.1234", is_staff=True)
        self.ofis.groups.add(ofis_grubu())
        self.musteri = Musteri.objects.create(ad="Mesaj Bayi", telefon="05320001122", vitrin_anahtari="vitrinanahtari123")
        self.bayi = User.objects.create_user("mesajbayi", password="Deneme.1234")
        HesapAyari.objects.create(kullanici=self.bayi, musteri=self.musteri)

    @staticmethod
    def foto(ad="a.jpg"):
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image
        t = io.BytesIO()
        Image.new("RGB", (900, 700), (160, 130, 100)).save(t, "JPEG")
        return SimpleUploadedFile(ad, t.getvalue(), content_type="image/jpeg")

    def test_atolye_mesaji_ve_malzeme_talebi(self):
        from .models import AtolyeMesaji
        c = self.client
        c.force_login(self.tablet)
        c.get(reverse("istasyon_ekrani", args=[self.lazer.pk]))
        sayfa = c.get(reverse("istasyon_ekrani", args=[self.lazer.pk])).content.decode()
        self.assertIn(reverse("mesajlar"), sayfa)
        self.assertIn("📦 Malzeme lazım", sayfa)
        # malzeme talebi: alıcı ne seçilirse seçilsin ofise gider, metin zorunlu
        y = c.post(reverse("mesaj_yeni"), {"tur": "malzeme", "alici": "herkes", "metin": ""})
        self.assertContains(y, "Ne lazım olduğunu yazın")
        y = c.post(reverse("mesaj_yeni"), {"tur": "malzeme", "alici": "herkes", "metin": "Rono RN03, 2 rulo", "foto": self.foto()})
        self.assertRedirects(y, reverse("mesajlar"))
        t = AtolyeMesaji.objects.get()
        self.assertEqual((t.hedef, t.talep, t.gonderen_istasyon, t.gonderen), ("ofis", "acik", self.lazer, self.tablet))
        self.assertTrue(t.foto.name.startswith("mesaj/"))
        # ofis görür, rozet; tablet2 (başka istasyon) görmez
        c.force_login(self.ofis)
        self.assertEqual(c.get(reverse("mesaj_durum")).json()["sayi"], 1)
        self.assertEqual(c.get(reverse("mesaj_durum")).json()["talep"], 1)
        sayfa = c.get(reverse("mesajlar") + "?gor=talep").content.decode()
        self.assertIn("Rono RN03, 2 rulo", sayfa)
        self.assertIn("Ahmet · " + self.lazer.ad, sayfa)
        t.refresh_from_db()
        self.assertEqual(t.okuyan, self.ofis)  # ofis okudu
        self.assertEqual(c.get(reverse("mesaj_durum")).json()["sayi"], 0)
        c.force_login(self.tablet2)
        self.assertEqual(c.get(reverse("mesaj_durum")).json()["sayi"], 0)
        self.assertNotIn("Rono RN03", c.get(reverse("mesajlar")).content.decode())
        # tablet talep kapatamaz; ofis kapatır → lazer istasyonuna haber
        self.assertEqual(c.post(reverse("talep_kapat", args=[t.pk])).status_code, 403)
        c.force_login(self.ofis)
        c.post(reverse("talep_kapat", args=[t.pk]), {"not": "depoda"})
        t.refresh_from_db()
        self.assertEqual((t.talep, t.kapatan), ("getirildi", self.ofis))
        haber = AtolyeMesaji.objects.get(tur="getirildi")
        self.assertEqual((haber.hedef, haber.hedef_istasyon), ("istasyon", self.lazer))
        self.assertIn("depoda", haber.metin)
        c.force_login(self.tablet)
        c.get(reverse("istasyon_ekrani", args=[self.lazer.pk]))
        self.assertEqual(c.get(reverse("mesaj_durum")).json()["sayi"], 1)
        # kişiye mesaj: yalnız o kişi (ve gönderen) görür, ofis görmez
        c.post(reverse("mesaj_yeni"), {"tur": "mesaj", "alici": f"k{self.tablet2.pk}", "metin": "Kenarı sen mi yapıyorsun?"})
        c.force_login(self.tablet2)
        self.assertEqual(c.get(reverse("mesaj_durum")).json()["sayi"], 1)
        c.force_login(self.ofis)
        self.assertNotIn("Kenarı sen mi", c.get(reverse("mesajlar")).content.decode())
        # bayi atölye mesajlarını göremez, kişi listesinde de yok
        c.force_login(self.bayi)
        self.assertNotEqual(c.get(reverse("mesajlar")).status_code, 200)
        self.assertNotEqual(c.get(reverse("mesaj_durum")).status_code, 200)  # bayi sınırı: atölye adresleri kapalı
        self.assertNotIn('id="mesaj-bandi"', c.get(reverse("bayi_ana")).content.decode())
        c.force_login(self.tablet)
        self.assertNotIn(f'value="k{self.bayi.pk}"', c.get(reverse("mesaj_yeni")).content.decode())
        self.assertEqual(c.get("/medya/" + t.foto.name).status_code, 200)
        c.force_login(self.bayi)
        self.assertEqual(c.get("/medya/" + t.foto.name).status_code, 404)

    def test_mesaj_ise_bagli_ve_is_sayfasinda(self):
        lot = self.yeni_lot(siparis=self.siparis)
        self.client.force_login(self.tablet)
        y = self.client.post(reverse("mesaj_yeni"), {"tur": "bitti", "alici": f"i{self.zigzag.pk}", "lot_no": lot.lot_no.lower(), "metin": "Hazır"})
        self.assertEqual(y.status_code, 302)
        self.assertContains(self.client.get(reverse("lot_detay", args=[lot.pk])), "Bu işle ilgili mesajlar")
        self.client.force_login(self.tablet2)
        self.client.get(reverse("istasyon_ekrani", args=[self.zigzag.pk]))
        self.assertContains(self.client.get(reverse("lot_detay", args=[lot.pk])), "Hazır")
        y = self.client.post(reverse("mesaj_yeni"), {"tur": "mesaj", "alici": "ofis", "lot_no": "IS-YOK", "metin": "x"})
        self.assertContains(y, "Bu numarada iş yok")

    def test_bayi_ofis_genel_mesaj_foto_ve_istasyona_ilet(self):
        from .models import AtolyeMesaji, SiparisMesaji
        c = self.client
        c.force_login(self.bayi)
        self.assertEqual(c.get(reverse("bayi_mesajlarim")).status_code, 200)
        c.post(reverse("bayi_genel_mesaj"), {"metin": "Yeni kartela geldi mi?", "foto": self.foto()})
        m = SiparisMesaji.objects.get()
        self.assertEqual((m.musteri, m.siparis, m.bayiden), (self.musteri, None, True))
        self.assertTrue(m.foto.name.startswith("bmesaj/"))
        self.assertEqual(c.get("/medya/" + m.foto.name).status_code, 200)  # bayi kendi fotoğrafını görür
        c.force_login(self.ofis)
        self.assertIn(reverse("ofis_bayi_mesajlari", args=[self.musteri.pk]), c.get(reverse("ofis_bayi_mesajlari_ozet")).content.decode())
        sayfa = c.get(reverse("ofis_bayi_mesajlari", args=[self.musteri.pk])).content.decode()
        self.assertIn("Yeni kartela geldi mi?", sayfa)
        self.assertIn("➜ İstasyona ilet", sayfa)
        m.refresh_from_db()
        self.assertTrue(m.okundu)
        c.post(reverse("bayi_mesaj_ilet", args=[m.pk]), {"istasyon": self.lazer.pk, "not": "bakar mısın"})
        a = AtolyeMesaji.objects.get()
        self.assertEqual((a.tur, a.hedef_istasyon), ("bayi", self.lazer))
        self.assertIn("Mesaj Bayi", a.metin)
        self.assertTrue(a.foto)
        c.post(reverse("ofis_bayi_mesajlari", args=[self.musteri.pk]), {"metin": "Geldi, yarın gönderiyoruz"})
        cevap = SiparisMesaji.objects.get(bayiden=False)
        self.assertIsNone(cevap.siparis)
        c.force_login(self.bayi)
        self.assertContains(c.get(reverse("bayi_ana")), "1 yeni")
        self.assertContains(c.get(reverse("bayi_mesajlarim")), "Geldi, yarın gönderiyoruz")
        cevap.refresh_from_db()
        self.assertTrue(cevap.okundu)
        # başka bayinin mesaj fotoğrafı görünmez
        from django.contrib.auth.models import User

        from .models import HesapAyari
        baska = User.objects.create_user("baskabayi", password="x")
        HesapAyari.objects.create(kullanici=baska, musteri=Musteri.objects.create(ad="Başka"))
        c.force_login(baska)
        self.assertEqual(c.get("/medya/" + m.foto.name).status_code, 404)

    def test_musteri_istegi_vitrinden_ve_siparise_cevirme(self):
        from .models import KatalogModeli, MusteriIstegi, Siparis
        kod = KatalogModeli.objects.filter(aktif=True, bayiye_acik=True).exclude(resim="").values_list("kod", flat=True).first()
        c = self.client
        adres = reverse("vitrin_istek", args=[self.musteri.vitrin_anahtari])
        self.assertIn(adres, c.get(reverse("acik_vitrin", args=[self.musteri.vitrin_anahtari])).content.decode())
        self.assertContains(c.get(adres + f"?kod={kod}"), "Bu halıyı istiyorum")
        # telefon isteğe bağlı ama yazılırsa geçerli olmalı; tuzak alan doluysa gönderilmez
        self.assertContains(c.post(adres, {"kod": kod, "secim": "hali", "telefon": "abc"}), "rakamlarla")
        c.post(adres, {"kod": kod, "secim": "hali", "web": "bot"})
        self.assertEqual(MusteriIstegi.objects.count(), 0)
        self.assertContains(c.post(adres, {"kod": kod, "secim": "hali", "en": "160", "boy": "230", "notlar": "salon"}), "Teşekkürler")
        self.assertContains(c.post(adres, {"secim": "foto"}), "Halının fotoğrafını ekleyin")
        self.assertContains(c.post(adres, {"secim": "foto", "fotograflar": [self.foto()], "ad": "Ayşe", "telefon": "0532 111 22 33"}), "Teşekkürler")
        model_istegi, foto_istegi = MusteriIstegi.objects.get(tur="model"), MusteriIstegi.objects.get(tur="foto")
        self.assertEqual((model_istegi.model_kod, model_istegi.en, model_istegi.ad), (kod, 160, ""))
        self.assertEqual(foto_istegi.fotograflar.count(), 1)
        self.assertEqual(len(foto_istegi.kaynak_ozet), 16)
        # bayi görür, WhatsApp yalnız telefon yazılmışsa
        c.force_login(self.bayi)
        self.assertContains(c.get(reverse("bayi_ana")), "Müşteri istekleri")
        sayfa = c.get(reverse("musteri_istekleri")).content.decode()
        self.assertEqual(sayfa.count("wa.me/905321112233"), 1)
        self.assertIn(f"istek={foto_istegi.pk}", sayfa)
        self.assertEqual(c.get("/medya/" + foto_istegi.fotograflar.get().resim.name).status_code, 200)
        # fotoğraflı istek → fotoğrafla sipariş (yeni fotoğraf yüklemeden)
        once = Siparis.objects.count()
        y = c.post(reverse("bayi_foto_siparis") + f"?istek={foto_istegi.pk}", {
            "istek": foto_istegi.pk, "hali": "suni", "sekil": "dikdortgen", "aciklama": "fotoğraftaki gibi",
            "olcu-TOTAL_FORMS": "1", "olcu-INITIAL_FORMS": "0", "olcu-0-en_cm": "120", "olcu-0-boy_cm": "180", "olcu-0-adet": "1"})
        self.assertRedirects(y, reverse("bayi_ana"))
        self.assertEqual(Siparis.objects.count(), once + 1)
        self.assertEqual(Siparis.objects.latest("pk").fotograflar.count(), 1)
        self.assertContains(c.get(reverse("bayi_siparis") + f"?model={kod}&istek={model_istegi.pk}"), "Müşteri isteği")
        # başka bayi bu isteği silemez; sahibi siler
        c.post(reverse("musteri_istek_sil", args=[foto_istegi.pk]))
        self.assertFalse(MusteriIstegi.objects.filter(pk=foto_istegi.pk).exists())

    def test_musteri_istegi_gunluk_sinir_ve_30_gun(self):
        from . import kvkk
        from .models import MusteriIstegi
        adres = reverse("vitrin_istek", args=[self.musteri.vitrin_anahtari])
        for _ in range(MusteriIstegi.GUNLUK_KAYNAK):
            self.client.post(adres, {"secim": "foto", "fotograflar": [self.foto()]})
        self.assertContains(self.client.post(adres, {"secim": "foto", "fotograflar": [self.foto()]}), "Bugün çok istek")
        self.assertEqual(MusteriIstegi.objects.count(), MusteriIstegi.GUNLUK_KAYNAK)
        MusteriIstegi.objects.update(zaman=timezone.now() - timedelta(days=31))
        kvkk.imha()
        self.assertEqual(MusteriIstegi.objects.count(), 0)

    def test_kaldir_sil_eski_ve_yonetici_hazir_mesajlari(self):
        from django.contrib.auth.models import User

        from .models import AtolyeMesaji
        yonetici = User.objects.create_superuser("mesajyon", password="Deneme.1234")
        c = self.client
        c.force_login(self.tablet)
        c.get(reverse("istasyon_ekrani", args=[self.lazer.pk]))
        # kişiden kişiye hazır mesaj (sorun) + serbest mesaj
        c.post(reverse("mesaj_yeni"), {"tur": "sorun", "alici": f"k{self.tablet2.pk}", "metin": "Kenarda kıvrım var"})
        c.post(reverse("mesaj_yeni"), {"tur": "mesaj", "alici": f"k{self.tablet2.pk}", "metin": "Çay içelim mi"})
        sorun, serbest = AtolyeMesaji.objects.get(tur="sorun"), AtolyeMesaji.objects.get(tur="mesaj")
        # yönetici hazır mesajı görür, serbesti görmez; ofis ikisini de görmez
        c.force_login(yonetici)
        sayfa = c.get(reverse("mesajlar")).content.decode()
        self.assertIn("Kenarda kıvrım var", sayfa)
        self.assertNotIn("Çay içelim mi", sayfa)
        self.assertIn("Bütün türler", sayfa)  # türe göre süzgeç yalnız yöneticide
        c.force_login(self.ofis)
        sayfa = c.get(reverse("mesajlar")).content.decode()
        self.assertNotIn("Kenarda kıvrım var", sayfa)
        self.assertNotIn("Bütün türler", sayfa)
        # alıcı kaldırır → yalnız onun listesinden kalkar, yönetici görmeye devam eder
        c.force_login(self.tablet2)
        c.post(reverse("mesaj_kaldir", args=[sorun.pk]))
        self.assertNotIn("Kenarda kıvrım var", c.get(reverse("mesajlar")).content.decode())
        c.force_login(yonetici)
        self.assertIn("Kenarda kıvrım var", c.get(reverse("mesajlar")).content.decode())
        # yazan: serbest mesajı herkesten siler, sorun bildirimini silemez
        c.force_login(self.tablet)
        self.assertEqual(c.post(reverse("mesaj_sil", args=[sorun.pk])).status_code, 403)
        c.post(reverse("mesaj_sil", args=[serbest.pk]))
        self.assertFalse(AtolyeMesaji.objects.filter(pk=serbest.pk).exists())
        self.assertEqual(c.post(reverse("mesaj_sil", args=[sorun.pk + 999])).status_code, 404)
        # başkasının mesajını silemez
        c.post(reverse("mesaj_yeni"), {"tur": "bitti", "alici": "ofis", "metin": "Hazır"})
        bitti = AtolyeMesaji.objects.get(tur="bitti")
        c.force_login(self.ofis)
        self.assertEqual(c.post(reverse("mesaj_sil", args=[bitti.pk])).status_code, 404)
        # malzeme talebi açıkken kaldırılamaz; okunanları kaldır açık talebi bırakır
        c.force_login(self.tablet)
        c.post(reverse("mesaj_yeni"), {"tur": "malzeme", "alici": "ofis", "metin": "Keçe"})
        talep = AtolyeMesaji.objects.get(tur="malzeme")
        c.force_login(self.ofis)
        c.get(reverse("mesajlar"))
        c.post(reverse("mesajlari_kaldir"))
        sayfa = c.get(reverse("mesajlar")).content.decode()
        self.assertIn("Keçe", sayfa)
        self.assertNotIn(">Hazır<", sayfa)
        # 7 günden eski: listeden düşer, Eski mesajlar'da görünür; açık talep eski olsa da listede
        c.force_login(yonetici)
        AtolyeMesaji.objects.update(zaman=timezone.now() - timedelta(days=8))
        sayfa = c.get(reverse("mesajlar")).content.decode()
        self.assertNotIn("Kenarda kıvrım var", sayfa)
        self.assertIn("Keçe", sayfa)
        self.assertIn("?eski=1", sayfa)
        self.assertIn("Kenarda kıvrım var", c.get(reverse("mesajlar") + "?eski=1").content.decode())
        self.assertTrue(talep.talep == "acik")


class GelistirmePaketiTesti(TemelVeri):
    """2026-12-16 (dış inceleme sonrası): kartela koda göre, pano teslim kutuları, sabitle, rozet, bağlantı uyarısı."""

    def setUp(self):
        from django.contrib.auth.models import User

        from .models import HesapAyari

        self.yonetici = User.objects.create_superuser("yon16", password="Deneme.1234")
        self.musteri = Musteri.objects.create(ad="Bayi 16", telefon="05321110016")
        self.bayi = User.objects.create_user("bayi16", password="Deneme.1234")
        HesapAyari.objects.create(kullanici=self.bayi, musteri=self.musteri)

    def test_kartela_koda_gore(self):
        from . import parcali
        from .models import Renk

        self.assertEqual(parcali.kartela_malzemesi("BN05"), "bienca_bn05")
        self.assertEqual(parcali.kartela_malzemesi("rn03"), "krem_keten")
        self.assertEqual(parcali.kartela_malzemesi("BN09"), "")
        self.assertEqual(parcali.kartela_malzemesi("XX01"), "")
        # BN05 listede BN04'ün arkasında
        self.assertEqual([r.kod for r in Renk.objects.filter(grup="bienca", aktif=True)][-1], "BN05")
        self.client.force_login(self.bayi)
        sayfa = self.client.get(reverse("showroom_kartela"))
        sayi = 0
        for grup in sayfa.context["gruplar"][:2]:
            for k in grup["kartlar"]:
                kod = k["ad"].split(" ")[0]
                if k["dene"]:
                    sayi += 1
                    self.assertIn("zemin=" + parcali.kartela_malzemesi(kod), k["dene"], kod)
        self.assertGreater(sayi, 5)

    def test_pano_teslim_kutulari_ve_suzgec(self):
        bugun = timezone.localdate()
        gecen = Siparis.objects.create(musteri=Musteri.objects.create(ad="Geç"), urun="Halı", durum="acik",
                                       teslim_tarihi=bugun - timedelta(days=2))
        Siparis.objects.filter(pk=self.siparis.pk).update(durum="acik")
        self.client.force_login(self.yonetici)
        pano = self.client.get(reverse("pano")).content.decode()
        self.assertIn("Teslimi geçen sipariş", pano)
        self.assertIn("?teslim=gecen", pano)
        self.assertIn("7 gün içinde teslim", pano)
        self.assertIn("Azalan stok", pano)
        liste = self.client.get(reverse("siparis_listesi") + "?teslim=gecen")
        nolar = [s.siparis_no for s, _ in liste.context["satirlar"]]
        self.assertEqual(nolar, [gecen.siparis_no])
        nolar = [s.siparis_no for s, _ in self.client.get(reverse("siparis_listesi") + "?teslim=7").context["satirlar"]]
        self.assertIn(self.siparis.siparis_no, nolar)
        self.assertNotIn(gecen.siparis_no, nolar)

    def test_rapor_sifir_fire(self):
        from django.template import Context, Template

        t = Template('{{ a|default_if_none:"–" }}|{{ b|default_if_none:"–" }}')
        self.assertEqual(t.render(Context({"a": 0, "b": None})), "0|–")
        with open(Path(__file__).parent / "templates/uretim/rapor.html", encoding="utf-8") as f:
            self.assertNotIn('fire_yuzde_m2|default:', f.read())

    def test_sabitle_rozet_baglanti(self):
        self.client.force_login(self.yonetici)
        stud = self.client.get(reverse("parcali_studyo") + "?hazir=BNA-018").content.decode()
        for parca in ('id="sabitle"', 'id="sabit-resim"', 'id="kar-gec"', 'id="kar-kapat"'):
            self.assertIn(parca, stud)
        ist = self.client.get(reverse("istasyon_ekrani", args=[self.asamalar[0].pk])).content.decode()
        self.assertIn('id="baglanti-bandi"', ist)
        self.client.force_login(self.bayi)
        self.assertContains(self.client.get(reverse("bayi_siparis") + "?model=RNO-011"), 'id="kartela-rozet"')
        self.assertContains(self.client.get(reverse("parcali_studyo") + "?hazir=BNA-018&showroom=1"), 'id="sabitle"')


class DeriHattiTesti(TemelVeri):
    """2026-12-16: deri hattı (Kesim ve dikim → Kaplama ve çakım), Deri halı / Deniz aslanı halı, panoda hat süzgeci."""

    def setUp(self):
        from django.contrib.auth.models import User

        from .models import HaliTuru, HesapAyari

        self.kesim = Asama.objects.get(ad="Kesim ve dikim")
        self.kaplama = Asama.objects.get(ad="Kaplama ve çakım")
        self.deri_turu = HaliTuru.objects.get(ad="Deri halı")
        self.tablet = User.objects.create_user("kesimci", password="x")
        HesapAyari.objects.create(kullanici=self.tablet, personel=self.ahmet, istasyon=self.kesim)
        self.yonetici = User.objects.create_superuser("yon_deri", password="x")
        # 10 deri, toplam 20 m² → bir deri ortalama 2 m²
        self.deriler = HamDeriGirisi.objects.create(tedarikci=self.ham.tedarikci, deri_turu=self.ham.deri_turu, renk="Krem",
                                                    kg=0, m2=Decimal("20"), adet=10)

    def test_istasyonlar_turler_seriler(self):
        from .models import HaliTuru, KatalogSerisi

        self.assertEqual((self.kesim.hat, self.kaplama.hat), ("deri", "deri"))
        self.assertTrue(self.kesim.sira < self.kaplama.sira)
        for ad in ("Deri halı", "Deniz aslanı halı"):
            tur = HaliTuru.objects.get(ad=ad)
            self.assertEqual(tur.rota_metni(), "Kesim ve dikim → Kaplama ve çakım → Kenar dikişi")
            self.assertEqual(tur.hat, "deri")
        self.assertEqual(HaliTuru.objects.get(ad="Lazerli halı").hat, "suni")
        seriler = dict(KatalogSerisi.objects.values_list("ad", "hali_turu__ad"))
        for ad in ("Toskana", "Hamteks", "Dana Patchwork", "Tilki Kafa", "Tilki Karınaltı", "Rex Tavşan"):  # SPC kendi rotasında
            if ad in seriler:
                self.assertEqual(seriler[ad], "Deri halı", ad)
        if "Deniz Aslanı" in seriler:
            self.assertEqual(seriler["Deniz Aslanı"], "Deniz aslanı halı")
        self.assertTrue(servisler.tamir_istasyonu_mu(self.kaplama))
        self.assertTrue(servisler.tamir_istasyonu_mu(self.kesim))
        self.assertTrue(servisler.tamir_istasyonu_mu(Asama.objects.get(ad="Kaplama")))  # 2026-12-22: tamir her istasyonda

    def test_hat_hat_hali_toplami(self):
        """2026-12-30: biten, üretimde ve tamirde olan halılar hat hat; halı sayısı gerçek, tamir ayrı sayılır."""
        from io import BytesIO

        from openpyxl import load_workbook

        from .models import HaliTuru

        def siparis(tur, adet, en="100", boy="200"):
            s = Siparis.objects.create(musteri=self.siparis.musteri, urun="Halı", hali_turu=tur, durum="acik",
                                       teslim_tarihi=timezone.localdate())
            servisler.kalemleri_kaydet(s, [(None, Decimal(en), Decimal(boy), adet)])
            servisler.siparis_islerini_ac(s)
            return s

        def bitir(lot):
            while lot.durum != "tamamlandi":
                i = servisler.islem_baslat(lot=lot, asama=lot.siradaki_asama, personel=self.ahmet)
                servisler.islem_bitir(islem=i, personel=self.ahmet)
                lot.refresh_from_db()

        bugun = timezone.localdate()

        def oku(kod, gun=bugun):
            t = raporlar.hali_toplamlari(gun, gun)[kod]
            return [(t[h]["hali"], t[h]["m2"]) for h in ("suni", "deri", "toplam")]

        UretimLotu.objects.all().delete()
        suni, deri = siparis(HaliTuru.objects.get(ad="Lazerli halı"), 5), siparis(self.deri_turu, 2, "200", "300")
        turu_bos = siparis(None, 1)
        D = Decimal
        self.assertEqual(oku("uretimde"), [(6, D("12")), (2, D("12")), (8, D("24"))])  # türü boş olan suni deride
        self.assertEqual(oku("biten"), [(0, 0)] * 3)
        # hiç halı bitmemişken bir istasyon işi bitse de kutu halı yazar, iş sayısı yazmaz (2026-12-31)
        lot = suni.lotlar.get()
        ilk = servisler.islem_baslat(lot=lot, asama=lot.siradaki_asama, personel=self.ahmet)
        servisler.islem_bitir(islem=ilk, personel=self.ahmet)
        self.client.force_login(self.yonetici)
        self.assertContains(self.client.get(reverse("pano")), "<b>0 halı · 0 m²</b><span>Bugün biten</span>")
        for s in (suni, deri):
            bitir(s.lotlar.get())
        self.assertEqual(oku("biten"), [(5, D("10")), (2, D("12")), (7, D("22"))])
        self.assertEqual(oku("uretimde"), [(1, D("2")), (0, 0), (1, D("2"))])
        self.assertEqual(oku("biten", bugun - timedelta(days=1)), [(0, 0)] * 3)
        kim = raporlar.bugun_kim_ne_yapti(bugun)
        self.assertEqual((sum(k["biten_hali"] for k in kim), sum(k["biten_m2"] for k in kim)), (7, D("22")))

        # 5 halılık işten bir halının tamiri: 1 halı, bir halının m²'si; biten halıya katılmaz
        suni.refresh_from_db()
        kayit = servisler.tamir_ac(siparis=suni, istasyonlar=[Asama.objects.get(ad="Zig-zag")], neden="tamir",
                                   kaynak_lot=suni.lotlar.get())
        self.assertEqual(oku("tamirde"), [(1, D("2")), (0, 0), (1, D("2"))])
        self.client.force_login(self.yonetici)
        pano = self.client.get(reverse("pano"))
        self.assertContains(pano, "7 halı · 22 m²")
        self.assertContains(pano, "Suni deri: <strong>5 halı · 10 m²</strong>")
        self.assertContains(pano, "Deri: <strong>2 halı · 12 m²</strong>")
        self.assertContains(pano, "<span>Tamirde</span>")
        bitir(kayit.lot)
        self.assertEqual(oku("tamirde"), [(0, 0)] * 3)
        self.assertEqual(oku("tamir_biten"), [(1, D("2")), (0, 0), (1, D("2"))])
        self.assertEqual(oku("biten")[2], (7, D("22")))
        self.assertEqual(sum(k["biten_hali"] for k in raporlar.bugun_kim_ne_yapti(bugun)), 7)
        self.assertContains(self.client.get(reverse("pano")), "Bugün tamiri biten: <strong>1 halı · 2 m²</strong>")

        # iptal ve sevk edilen siparişin yarım işi üretimde sayılmaz
        for durum in ("iptal", "sevk"):
            Siparis.objects.filter(pk=turu_bos.pk).update(durum=durum)
            self.assertEqual(oku("uretimde")[2], (0, 0))
        self.assertContains(self.client.get(reverse("rapor")), "Halı toplamı")
        sayfa = load_workbook(BytesIO(self.client.get(reverse("rapor_excel")).content))["Halı toplamı"]
        self.assertEqual([h.value for h in sayfa[2]], ["Biten halı", 5, 10, 2, 12, 7, 22])
        # istasyon hesabı üretim ve tamir toplamını görmez
        self.client.force_login(self.tablet)
        self.assertNotContains(self.client.get(reverse("pano")), "<span>Üretimde</span>")

    def test_kesimde_deri_adetle_stoktan_duser_sonra_kaplama(self):
        s = Siparis.objects.create(musteri=self.siparis.musteri, urun="Toskana", hali_turu=self.deri_turu, durum="acik",
                                   en_cm=Decimal("100"), boy_cm=Decimal("200"), teslim_tarihi=timezone.localdate())
        self.assertEqual(s.hat, "deri")
        islem = servisler.yeni_is_baslat(personel=self.ahmet, siparis=s, asama=self.kesim, kaynaklar=[])
        self.client.force_login(self.tablet)
        sayfa = self.client.get(reverse("islem_bitir", args=[islem.pk]))
        self.assertContains(sayfa, 'name="deri_adet"')
        self.assertContains(sayfa, "Kullanılan deri")
        self.assertNotContains(sayfa, 'name="kesim_en"')
        self.assertContains(sayfa, "≈ 10 deri")
        yanit = self.client.post(reverse("islem_bitir", args=[islem.pk]),
                                 {"cesit": servisler.cesit_anahtari(self.deriler), "deri_adet": "2"})
        self.assertRedirects(yanit, reverse("pano"))
        lot = islem.lot
        lot.refresh_from_db()
        self.assertEqual(sum(k.m2 for k in lot.kaynaklar.all()), Decimal("4.00"))
        self.deriler.refresh_from_db()
        self.assertEqual(self.deriler.kalan_adet, 8)
        self.assertEqual([a.ad for a in lot.siradaki_asamalar], ["Kaplama ve çakım"])
        self.assertTrue(servisler.hizli_bitirilir_mi(lot, self.kaplama))
        servisler.hizli_bitir(lot=lot, asama=self.kaplama, personel=self.ayse)
        lot.refresh_from_db()
        # 2026-12-23: deri hattının sonu da Kenar dikişi (suni deriyle aynı istasyon, aynı ekran)
        kenar = Asama.objects.get(ad="Kenar dikişi")
        self.assertEqual([a.ad for a in lot.siradaki_asamalar], ["Kenar dikişi"])
        kalem = next(k for k in uyarilar.gelenler(kenar) if k.lot == lot)
        self.assertEqual(kalem.on_islem, "")  # 'Kaplama ve çakım' peluş kaplaması değildir
        self.client.force_login(self.yonetici)
        kutular = lambda hat: {a["asama"].ad: a["bekleyen"] for a in self.client.get(reverse("pano") + f"?hat={hat}").context["asamalar"]}  # noqa: E731
        self.assertEqual((kutular("deri")["Kenar dikişi"], kutular("suni")["Kenar dikişi"]), (1, 0))
        servisler.hizli_bitir(lot=lot, asama=kenar, personel=self.ayse)
        lot.refresh_from_db()
        self.assertEqual(lot.durum, "tamamlandi")

    def test_kesimde_m2_ve_adetsiz_deri(self):
        adetsiz = HamDeriGirisi.objects.create(tedarikci=self.ham.tedarikci, deri_turu=self.ham.deri_turu, renk="Siyah",
                                               kg=0, m2=Decimal("30"))
        s = Siparis.objects.create(musteri=self.siparis.musteri, urun="Dana", hali_turu=self.deri_turu, durum="acik",
                                   en_cm=Decimal("100"), boy_cm=Decimal("100"), teslim_tarihi=timezone.localdate())
        islem = servisler.yeni_is_baslat(personel=self.ahmet, siparis=s, asama=self.kesim, kaynaklar=[])
        self.client.force_login(self.tablet)
        adres = reverse("islem_bitir", args=[islem.pk])
        sayfa = self.client.post(adres, {"cesit": servisler.cesit_anahtari(adetsiz), "deri_adet": "3"})
        self.assertContains(sayfa, "adet kayıtlı değil")
        self.assertRedirects(self.client.post(adres, {"cesit": servisler.cesit_anahtari(adetsiz), "deri_m2": "1,5"}),
                             reverse("pano"))
        self.assertEqual(sum(k.m2 for k in islem.lot.kaynaklar.all()), Decimal("1.50"))

    def test_pano_hat_suzgeci_ve_listeler(self):
        deri = Siparis.objects.create(musteri=self.siparis.musteri, urun="Toskana", hali_turu=self.deri_turu, durum="acik",
                                      teslim_tarihi=timezone.localdate() - timedelta(days=1))
        Siparis.objects.filter(pk=self.siparis.pk).update(durum="acik", teslim_tarihi=timezone.localdate() - timedelta(days=1))
        self.client.force_login(self.yonetici)
        pano = self.client.get(reverse("pano"))
        self.assertContains(pano, "Deri hattı")
        self.assertContains(pano, "Suni deri hattı")
        self.assertEqual([h for h, _ in pano.context["hatlar"]], ["Suni deri hattı", "Deri hattı"])
        pano = self.client.get(reverse("pano") + "?hat=deri")
        self.assertEqual([a["asama"].ad for a in pano.context["asamalar"]], ["Dizilim", "Pres", "Kesim ve dikim", "Kaplama ve çakım", "Kenar dikişi"])
        self.assertEqual([h for h, _ in pano.context["hatlar"]], ["Deri hattı"])
        self.assertEqual([s.pk for s in pano.context["geciken_siparisler"]], [deri.pk])
        self.assertEqual(self.client.get(reverse("pano")).context["hat"], "deri")  # seçim oturumda kalır
        self.assertEqual(self.client.get(reverse("pano") + "?hat=").context["hat"], "")
        nolar = lambda hat: {s.pk for s, _ in self.client.get(reverse("siparis_listesi") + f"?hat={hat}").context["satirlar"]}
        self.assertIn(deri.pk, nolar("deri"))
        self.assertNotIn(self.siparis.pk, nolar("deri"))
        self.assertIn(self.siparis.pk, nolar("suni"))  # türü boş sipariş suni deri hattında
        self.assertNotIn(deri.pk, nolar("suni"))
        secim = self.client.get(reverse("istasyon_secimi"))
        self.assertEqual([h for h, _ in secim.context["hatlar"]], ["Suni deri hattı", "Deri hattı"])
        # tablet panoda yalnız kendi istasyonunu görür
        self.client.force_login(self.tablet)
        pano = self.client.get(reverse("pano") + "?hat=suni")
        self.assertEqual([a["asama"].ad for a in pano.context["asamalar"]], ["Kesim ve dikim"])

    def test_bayi_asama_cizgisi_deri(self):
        from .bayi_views import _asama_cizgisi

        cizgi = _asama_cizgisi({"kod": "uretimde", "istasyonlar": ["Kaplama ve çakım"]}, deri=True)
        self.assertEqual(cizgi, [("Onay", "dolu"), ("Kesim · dikim", "dolu"), ("Kaplama · çakım", "simdi"), ("Kenar", ""), ("Sevk", "")])
        self.assertEqual(_asama_cizgisi({"kod": "uretimde", "istasyonlar": ["Kenar dikişi"]}, deri=True)[3], ("Kenar", "simdi"))
        self.assertEqual(_asama_cizgisi({"kod": "tamamlandi", "istasyonlar": []}, deri=True)[-1], ("Sevk", "simdi"))
        self.assertEqual(len(_asama_cizgisi({"kod": "acik", "istasyonlar": []})), 5)


class BayiPanelTasarlaTesti(TemelVeri):
    """2026-12-17: Tasarla bayi panelinde kalır; Showroom yalnız sunumda; Showroom'dan 'Panele dön'."""

    def setUp(self):
        from django.contrib.auth.models import User

        from .models import HesapAyari, ShowroomSecimi

        self.musteri = Musteri.objects.create(ad="Bayi Panel", telefon="05321110017")
        self.bayi = User.objects.create_user("bayipanel", password="Deneme.1234")
        HesapAyari.objects.create(kullanici=self.bayi, musteri=self.musteri)
        ShowroomSecimi.objects.create(musteri=self.musteri, tur="model", kod="IPS-476", veri={"en": 200, "boy": 290})
        self.client.force_login(self.bayi)

    def test_tasarla_ve_kisayollar_panelde(self):
        ana = self.client.get(reverse("bayi_ana")).content.decode()
        self.assertIn(reverse("bayi_siparis") + "?tur=suni#seri-tasarla", ana)
        self.assertNotIn(f'href="{reverse("showroom_vitrin")}" class="tasarla-orta"', ana)
        self.assertIn(reverse("showroom_kartela") + "?panel=1", ana)
        self.assertIn(reverse("showroom_odamda") + "?panel=1", ana)
        secimim = self.client.get(reverse("bayi_secimim")).content.decode()
        self.assertIn(reverse("bayi_siparis") + "?model=IPS-476", secimim)  # seçimdeki model panelde açılır
        self.assertNotIn(reverse("showroom_model", args=["IPS-476"]), secimim)
        self.assertIn(reverse("showroom_vitrin"), ana)  # Showroom'u aç düğmesi duruyor

    def test_kartela_ve_odamda_panel_modu(self):
        sayfa = self.client.get(reverse("showroom_kartela") + "?panel=1")
        self.assertFalse(sayfa.context["showroom"])
        icerik = sayfa.content.decode()
        self.assertIn('class="by-ust"', icerik)
        self.assertNotIn('class="sr-ust"', icerik)
        self.assertNotIn("showroom=1", icerik)
        sayfa = self.client.get(reverse("showroom_kartela"))
        self.assertTrue(sayfa.context["showroom"])
        self.assertContains(sayfa, "showroom=1")
        self.assertContains(sayfa, "Panele dön")
        odamda = self.client.get(reverse("showroom_odamda") + "?panel=1").content.decode()
        self.assertIn('class="by-ust"', odamda)
        self.assertIn(reverse("bayi_secimim"), odamda)
        self.assertNotIn(reverse("showroom_model", args=["IPS-476"]), odamda)


class YuvarlakHaliTesti(TemelVeri):
    """2026-12-17: yuvarlak modellerde (TOS-064…) ölçü tek çap; Salonda gör / 3B / sipariş hep daire."""

    def setUp(self):
        from django.contrib.auth.models import User

        from .models import HesapAyari

        self.musteri = Musteri.objects.create(ad="Yuvarlak Bayi", telefon="05321110018")
        self.bayi = User.objects.create_user("yuvarlakbayi", password="Deneme.1234")
        HesapAyari.objects.create(kullanici=self.bayi, musteri=self.musteri)
        self.client.force_login(self.bayi)

    def test_yuvarlak_cap(self):
        import json

        from . import ucboyut

        self.assertTrue(ucboyut.yuvarlak_mi("TOS-064"))
        self.assertFalse(ucboyut.yuvarlak_mi("TOS-035"))
        self.assertEqual(ucboyut.foto_olcusu("TOS-064", 160, 230), (160.0, 160.0, "oval"))
        self.assertEqual(ucboyut.foto_olcusu("TOS-064"), (150.0, 150.0, "oval"))
        # 3B / Salonda gör: 160×230 istense de daire
        y = self.client.get(reverse("model_olcu_3b", args=["TOS-064", "yuzey"]) + "?en=160&boy=230")
        self.assertEqual(y.status_code, 200)
        b = json.loads(y["X-Bilgi"])
        self.assertEqual((b["en"], b["boy"], b["sekil"]), (160, 160, "oval"))
        # Showroom model sayfası: yalnız çap seçenekleri, Ø150 seçili
        s = self.client.get(reverse("showroom_model", args=["TOS-064"])).content.decode()
        self.assertIn("Ø150", s)
        self.assertNotIn("160 × 230", s)
        self.assertIn('data-en="150" data-boy="150" class="etkin"', s)
        self.assertIn("160 × 230", self.client.get(reverse("showroom_model", args=["TOS-035"])).content.decode())
        # bayi sipariş sayfası: çap sütunu; yanlış boy yazılsa da kalem daire olur
        sayfa = self.client.get(reverse("bayi_siparis") + "?model=TOS-064").content.decode()
        self.assertIn("Çap (Ø)", sayfa)
        self.assertIn('id="olcu-satirlari" class="yuvarlak"', sayfa)
        v = {"olcu-TOTAL_FORMS": "1", "olcu-INITIAL_FORMS": "0", "olcu-0-en_cm": "200", "olcu-0-boy_cm": "300",
             "olcu-0-adet": "1", "model": "TOS-064", "bolgeler": "{}", "renk_notu": "Krem"}
        self.assertRedirects(self.client.post(reverse("bayi_siparis"), v), reverse("bayi_ana"))
        k = Siparis.objects.get(musteri=self.musteri, katalog_modeli__kod="TOS-064").kalemler.get()
        self.assertEqual((float(k.en_cm), float(k.boy_cm)), (200.0, 200.0))


class DesenKutusuVe3BTesti(TemelVeri):
    """2026-12-18: desen kutusu bordürün düz parçası (yatay), halı çizimi diskte saklanır ve 3B onu kullanır,
    iPhone uygulamasında bildirim düğmesi doğru bilgiyi verir."""

    def setUp(self):
        import tempfile

        from django.contrib.auth.models import User
        from django.test import override_settings

        from .models import HesapAyari

        self.medya = tempfile.TemporaryDirectory()
        self.ayar = override_settings(MEDIA_ROOT=self.medya.name)
        self.ayar.enable()
        self.musteri = Musteri.objects.create(ad="Desen Bayi", telefon="05321110019")
        self.bayi = User.objects.create_user("desenbayi", password="Deneme.1234")
        HesapAyari.objects.create(kullanici=self.bayi, musteri=self.musteri)
        self.client.force_login(self.bayi)

    def tearDown(self):
        self.ayar.disable()
        self.medya.cleanup()

    def test_desen_kutusu_hali_cizimi_ve_3b(self):
        import io
        from pathlib import Path
        from urllib.parse import urlencode

        from django.conf import settings
        from PIL import Image

        from . import parcali, parcali_gorsel, ucboyut
        from .parcali_views import _desen_kodlari

        # desen kutusu: yatay, seçili malzemeyle; adreste c=3 olmasa da çizilir
        y = self.client.get(reverse("tasarim_desen_onizleme", args=["FD01"]) + "?c=3&m=bienca_bn02&z=bienca_bn01&k=altin")
        self.assertEqual(y.status_code, 200)
        self.assertEqual(Image.open(io.BytesIO(y.content)).size, parcali_gorsel.DESEN_KUTU)
        # Tasarla sayfası: kutular resmi kendisi yükler (yer tutucu + data-taban), eski köşe resmi doğrudan istenmez
        sayfa = self.client.get(reverse("parcali_studyo") + "?hazir=BNA-019").content.decode()
        self.assertIn('data-taban="/tasarim/desen/FD01.jpg"', sayfa)
        self.assertNotIn('<img src="/tasarim/desen/FD01.jpg"', sayfa)
        # halı çizimi: önizleme çizince diskte kalır, 3B aynı boydaki çizimi kullanır
        v = parcali.temizle(parcali.hazir_degerler("BNA-019"), _desen_kodlari())
        q = urlencode({k: ("" if d is None else d) for k, d in v.items()})
        self.assertEqual(self.client.get(reverse("parcali_onizleme_resmi") + "?b=700&sz=1&" + q).status_code, 200)
        self.assertEqual(parcali_gorsel.hazir_cizim_boyu(parcali.temizle(v, _desen_kodlari())), 700)
        self.assertTrue(list((Path(settings.MEDIA_ROOT) / "onizleme" / "cizim").glob("*.jpg")))
        r = self.client.get(reverse("parcali_3b", args=["yuzey"]) + "?" + q)
        self.assertEqual(r.status_code, 200)
        resim = Image.open(io.BytesIO(r.content))
        self.assertLessEqual(max(resim.size), 700)  # 1100'de yeniden çizilmedi, hazır 700'lük çizimden
        self.assertTrue(ucboyut.UZUN_KENAR > 700)
        # 2026-12-18 (11. iş): desen kutuları ayrı klasörde; Salonda gör halısı ?b=700 ile hazır çizim yoksa da 700'de
        self.assertTrue(list((Path(settings.MEDIA_ROOT) / "onizleme" / "desen").glob("*.jpg")))
        v2 = dict(v, zemin="bienca_bn04")
        q2 = urlencode({k: ("" if d is None else d) for k, d in v2.items()})
        self.assertIsNone(parcali_gorsel.hazir_cizim_boyu(parcali.temizle(v2, _desen_kodlari())))
        r2 = self.client.get(reverse("parcali_3b", args=["yuzey"]) + "?b=700&" + q2)
        self.assertEqual(r2.status_code, 200)
        self.assertLessEqual(max(Image.open(io.BytesIO(r2.content)).size), 700)
        self.assertEqual(parcali_gorsel.hazir_cizim_boyu(parcali.temizle(v2, _desen_kodlari())), 700)  # Tasarla da kullanır
        self.assertEqual(ucboyut.boy_sec("9999"), ucboyut.UZUN_KENAR)  # izinsiz boy olağan boya döner
        from .management.commands.onizleme_hazirla import desen_kutulari
        yeni, toplam = desen_kutulari(_desen_kodlari() - parcali.GIZLI_DESENLER)
        self.assertGreater(toplam, 20)
        # bildirim düğmesi: App Store uygulamasında Safari talimatı yok
        ana = self.client.get(reverse("bayi_ana")).content.decode()
        self.assertIn("iPhone uygulamasında bildirimler bir sonraki güncellemede açılacak", ana)
        self.assertNotIn("Safari → Paylaş → Ana Ekrana Ekle ile kurun", ana)


class FiligranTesti(TestCase):
    """2026-12-21: gösterilen katalog / tasarım resimlerinin ortasında yarı saydam Bienna Fur logosu; 3B temiz."""

    def test_logo_ortada_yari_saydam(self):
        from PIL import Image

        from . import filigran
        from PIL import ImageChops
        duz = Image.new("RGB", (400, 600), (120, 110, 100))
        sonuc = filigran.ekle(duz.copy())
        cap = round(400 * filigran.ORAN)
        kutu = ((400 - cap) // 2, (600 - cap) // 2, (400 + cap) // 2, (600 + cap) // 2)
        fark = ImageChops.difference(sonuc, duz).crop(kutu).convert("L")
        degisen = sum(1 for v in fark.getdata() if v > 12)
        self.assertGreater(degisen, cap * cap * 0.02)  # 2026-12-22 buzlu logo: halkalar + yazı görünür
        self.assertLess(degisen, cap * cap * 0.4)  # siyah daire yok: halının çoğu (desen) olduğu gibi
        self.assertEqual(sonuc.getpixel((200, 300 - cap // 4)), (120, 110, 100))  # halkanın içi, yazının üstü boş
        self.assertGreater(max(sonuc.crop(kutu).convert("L").getdata()), 150)  # buz: koyu halıda açık iz
        self.assertEqual(sonuc.getpixel((10, 10)), (120, 110, 100))  # kenarlara dokunmaz
        # saydam (Showroom) resimde halının dışı saydam kalır
        saydam = Image.new("RGBA", (400, 600), (240, 235, 225, 0))
        saydam.paste((240, 235, 225, 255), (40, 40, 360, 560))
        s2 = filigran.ekle(saydam)
        self.assertEqual(s2.getpixel((5, 5))[3], 0)
        self.assertEqual(s2.getpixel((200, 300))[3], 255)
        # çok küçük resme konmaz
        kucuk = Image.new("RGB", (60, 80), (240, 235, 225))
        self.assertEqual(filigran.ekle(kucuk).getpixel((30, 40)), (240, 235, 225))
        self.assertEqual(filigran.jpeg(b""), b"")

    def test_logo_halinin_ortasinda_ve_3b_yuzeyinde(self):
        """Halı resmin ortasında değilse logo halının ortasına gelir; 3B / Salonda gör / Odamda gör yüzeyinde de logo."""
        import io

        from PIL import Image, ImageChops

        from . import filigran, ucboyut
        resim = Image.new("RGB", (600, 600), (255, 255, 255))
        resim.paste((90, 70, 60), (40, 100, 340, 560))  # halı solda
        self.assertEqual(filigran.halinin_kutusu(resim), (40, 100, 340, 560))
        sonuc = filigran.ekle(resim)
        cap = round(300 * filigran.ORAN)
        orta = ImageChops.difference(sonuc, resim).crop((190 - cap // 2, 330 - cap // 2, 190 + cap // 2, 330 + cap // 2))
        self.assertIsNotNone(orta.getbbox())  # halının ortası: logo
        self.assertEqual(sonuc.getpixel((470, 330)), (255, 255, 255))  # resmin sağ boşluğu: logo yok
        duz = Image.new("RGB", (300, 400), (120, 110, 100))
        tampon = io.BytesIO()
        duz.save(tampon, "JPEG")
        yuzey = ucboyut.onbellekli({"deneme": "filigran"}, "yuzey", uret=lambda: (tampon.getvalue(), b"png"))
        yz = Image.open(io.BytesIO(yuzey)).convert("RGB").crop((110, 160, 190, 240))
        self.assertGreater(max(max(abs(a - b) for a, b in zip(p, (120, 110, 100))) for p in yz.getdata()), 15)
        self.assertEqual(ucboyut.onbellekli({"deneme": "filigran"}, "kabartma",
                                            uret=lambda: (tampon.getvalue(), b"png")), b"png")


class TopluSiparisTesti(TemelVeri):
    """📦 2026-12-22 (fuar güncellemesi): fiyat listesi, toplu sipariş (her satır kendi siparişi ve rotası), dana post
    (istasyonsuz), tek onay + sipariş formu + ödeme + sevk; SPC rotası; stokta adet."""

    def setUp(self):
        from .hesaplar import HesapFormu

        self.yonetici = get_user_model().objects.create_superuser("yon", password="x")
        form = HesapFormu({"kullanici_adi": "bayi-ankara", "tur": "bayi", "sifre": "gizli123", "sifre_tekrar": "gizli123",
                           "yeni_bayi": "Ankara Bayi", "aktif": "on"})
        self.assertTrue(form.is_valid(), form.errors)
        self.bayi_hesap = form.kaydet(self.yonetici)

    def _satirlar(self, *satirlar):
        from .models import UrunFiyati
        v = {}
        for i, (urun, model, renk, en, boy, adet) in enumerate(satirlar):
            v.update({f"s-{i}-urun": str(UrunFiyati.objects.get(ad=urun).pk), f"s-{i}-model": model, f"s-{i}-renk": renk,
                      f"s-{i}-en": en, f"s-{i}-boy": boy, f"s-{i}-adet": adet})
        return v

    def test_toplu_siparise_onaydan_once_odeme(self):
        """2026-12-23: toplu / paket siparişe onaydan önce ödeme alınır (fuarda standda); listede 💰 Ödeme al; onayda
        istenen ödeme tamamsa halılar beklemeden üretime geçer."""
        from decimal import Decimal
        from .models import TopluSiparis
        self.client.force_login(self.bayi_hesap)
        self.client.post(reverse("bayi_toplu_yeni"), self._satirlar(("Deniz aslanı", "", "Siyah", "160", "230", "1")))
        toplu = TopluSiparis.objects.get()
        self.assertEqual((toplu.durum, toplu.tutar), ("onay", Decimal("552.00")))
        self.client.force_login(self.yonetici)
        liste = self.client.get(reverse("toplu_listesi"))
        self.assertContains(liste, reverse("toplu_odeme_ekle", args=[toplu.pk]))
        self.assertContains(liste, 'data-kalan="552.00"')
        self.assertContains(liste, 'id="odeme-al"')
        detay = self.client.get(reverse("toplu_detay", args=[toplu.pk]))
        self.assertContains(detay, "💰 Ödeme al")
        yanit = self.client.post(reverse("toplu_odeme_ekle", args=[toplu.pk]), {
            "odeme-tutar": "552", "odeme-yontem": "kart", "odeme-tarih": "2026-12-23", "geri": reverse("toplu_listesi")})
        self.assertRedirects(yanit, reverse("toplu_listesi"), fetch_redirect_response=False)
        toplu.refresh_from_db()
        self.assertEqual((toplu.durum, toplu.odenen), ("onay", Decimal("552.00")))  # onay beklemeye devam
        veri = {"islem": "odeme", "teslim_tarihi": ILERI, "indirim": "0", "on_odeme": ""}
        for s in toplu.satirlar.all():
            veri[f"fiyat_{s.pk}"] = str(s.birim_fiyat)
            veri[f"tur_{s.pk}"] = str(s.siparis.hali_turu_id or "")
        self.client.post(reverse("toplu_onay", args=[toplu.pk]), veri)
        toplu.refresh_from_db()
        self.assertEqual(toplu.durum, "acik")  # ödeme önceden alınmıştı → doğrudan üretim
        self.assertTrue(toplu.siparisler.get().lotlar.exists())

    def test_yardim_dugmesi_ve_videolari(self):
        """2026-12-25 (kullanıcı): ❓ Yardım — bayi bayi videosunu, istasyon istasyon videosunu, ofis ofis videosunu görür."""
        from . import yardim_views
        for ad in yardim_views.VIDEOLAR:  # dosyalar yerinde, bölüm saniyeleri artan ve videonun içinde
            v, bilgi = yardim_views.video(ad), json.loads((yardim_views.KLASOR / f"{ad}.json").read_text(encoding="utf-8"))
            saniyeler = [b["sn"] for b in v["bolumler"]]
            self.assertEqual(saniyeler, sorted(saniyeler))
            self.assertLess(saniyeler[-1], bilgi["sure"])
            self.assertTrue((yardim_views.KLASOR / f"{ad}.jpg").exists())
        self.client.force_login(self.bayi_hesap)
        self.assertContains(self.client.get(reverse("bayi_ana")), reverse("bayi_yardim"))
        sayfa = self.client.get(reverse("bayi_yardim"))
        self.assertContains(sayfa, "yardim/bayi.mp4")
        self.assertNotContains(sayfa, "?video=")  # bayi yalnız kendi videosunu görür
        self.assertContains(self.client.get(reverse("bayi_yardim") + "?video=ofis"), "yardim/bayi.mp4")
        self.assertRedirects(self.client.get(reverse("yardim")), reverse("bayi_ana"), fetch_redirect_response=False)
        self.assertNotContains(self.client.get(reverse("showroom_vitrin")), reverse("bayi_yardim"))  # müşterinin yanında yok
        tablet = get_user_model().objects.create_user("lazer1", password="x")
        self.client.force_login(tablet)
        self.assertContains(self.client.get(reverse("pano")), reverse("yardim"))
        sayfa = self.client.get(reverse("yardim") + "?video=ofis")
        self.assertContains(sayfa, "yardim/istasyon.mp4")
        self.client.force_login(self.yonetici)
        self.assertContains(self.client.get(reverse("yardim")), "yardim/ofis.mp4")
        self.assertContains(self.client.get(reverse("yardim") + "?video=istasyon"), "yardim/istasyon.mp4")
        self.client.logout()
        self.assertEqual(self.client.get(reverse("yardim")).status_code, 302)

    def test_fiyat_listesi_spc_rotasi_ve_seriler(self):
        from decimal import Decimal
        from .models import HaliTuru, KatalogSerisi, UrunFiyati
        self.assertEqual(UrunFiyati.objects.get(ad="Rono").fiyat, Decimal("55"))
        self.assertEqual(UrunFiyati.objects.get(ad="Bienca simli").fiyat, Decimal("70"))
        self.assertEqual(UrunFiyati.objects.get(ad="Peluş").fiyat, Decimal("65"))
        post = UrunFiyati.objects.get(ad="Dana post")
        self.assertEqual((post.birim, post.fiyat, post.hali_turu), ("adet", Decimal("130"), None))
        spc = HaliTuru.objects.get(ad="SPC halı")
        self.assertEqual(spc.rota_metni(), "Dizilim → Pres → Kesim ve dikim → Kenar dikişi")
        self.assertEqual(spc.hat, "deri")
        self.assertEqual(KatalogSerisi.objects.get(ad="SPC").hali_turu, spc)
        self.assertTrue(KatalogSerisi.objects.filter(ad="Etali").exists())
        self.assertFalse(DeriTuru.objects.filter(ad="Dana post").exists())  # 2026-12-23: post stokta 'Dana / inek'
        self.assertEqual(post.stok_turu.ad, "Dana / inek")
        # yönetici fiyatı değiştirir, ofis yalnız görür
        self.client.force_login(self.yonetici)
        veri = {f"fiyat_{u.pk}": str(u.fiyat) for u in UrunFiyati.objects.all()}
        veri.update({f"aktif_{u.pk}": "1" for u in UrunFiyati.objects.all()})
        veri[f"fiyat_{post.pk}"] = "140"
        self.client.post(reverse("fiyat_listesi"), veri)
        post.refresh_from_db()
        self.assertEqual(post.fiyat, Decimal("140"))
        ofis = get_user_model().objects.create_user("ofis2", password="x", is_staff=True)
        from .hesaplar import ofis_grubu
        ofis.groups.add(ofis_grubu())
        self.client.force_login(ofis)
        self.assertContains(self.client.get(reverse("fiyat_listesi")), "Dana post")
        self.assertEqual(self.client.post(reverse("fiyat_listesi"), veri).status_code, 403)

    def test_bayi_toplu_siparis_onay_odeme_uretim_sevk(self):
        from decimal import Decimal
        from .models import HaliTuru, Musteri, TopluSiparis
        bayi = Musteri.objects.get(ad="Ankara Bayi")
        self.client.force_login(self.bayi_hesap)
        sayfa = self.client.get(reverse("bayi_toplu_yeni"))
        self.assertContains(sayfa, "Toplu sipariş")
        self.assertContains(sayfa, "Hamteks")
        self.assertContains(self.client.get(reverse("bayi_siparis")), reverse("bayi_toplu_yeni"))
        # eksik ölçü → kaydedilmez, yazılanlar geri gelir
        yanit = self.client.post(reverse("bayi_toplu_yeni"), self._satirlar(("Rono", "", "RN04", "", "", "1")))
        self.assertContains(yanit, "ölçüyü seçin")
        self.assertFalse(TopluSiparis.objects.exists())
        yanit = self.client.post(reverse("bayi_toplu_yeni"), {**self._satirlar(
            ("Rono", "RNO-004", "RN04 Siyah", "160", "230", "2"),      # 7,36 m² × 55 = 404,80
            ("Deniz aslanı", "", "Siyah", "160", "230", "1"),         # 3,68 × 150 = 552
            ("SPC", "", "Multi colour", "160", "230", "1"),           # 3,68 × 110 = 404,80
            ("Dana post", "", "karışık", "", "", "3")),               # 3 × 130 = 390
            "alici": "Ayşe Hanım", "notlar": "Fuar siparişi"})
        toplu = TopluSiparis.objects.get()
        self.assertRedirects(yanit, reverse("bayi_ana") + f"#ts-{toplu.pk}", fetch_redirect_response=False)
        self.assertEqual(toplu.tutar, Decimal("1751.60"))
        self.assertEqual((toplu.musteri, toplu.durum, toplu.bayiden, toplu.hali_sayisi), (bayi, "onay", True, 7))
        siparisler = {s.toplu_satir.urun.ad: s for s in toplu.siparisler.select_related("toplu_satir__urun", "hali_turu")}
        self.assertEqual(len(siparisler), 4)
        self.assertEqual(siparisler["Deniz aslanı"].hali_turu.ad, "Deniz aslanı halı")
        self.assertEqual(siparisler["SPC"].hali_turu.ad, "SPC halı")
        self.assertIsNone(siparisler["Dana post"].hali_turu)
        self.assertEqual(siparisler["Rono"].renk.kod, "RN04")
        self.assertEqual(siparisler["Rono"].kalemler.get().birim_fiyat, Decimal("55"))
        self.assertTrue(all(s.durum == "onay" for s in siparisler.values()))
        ana = self.client.get(reverse("bayi_ana"))
        self.assertContains(ana, toplu.no)
        self.assertContains(ana, reverse("toplu_formu", args=[toplu.pk]))
        # bayi formu görür (PDF), başka bayinin formunu göremez
        pdf = self.client.get(reverse("toplu_formu_dosya", args=[toplu.pk, "pdf"]))
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertEqual(self.client.get(reverse("toplu_formu", args=[toplu.pk])).status_code, 200)
        diger = TopluSiparis.objects.create(musteri=Musteri.objects.create(ad="Başka"), teslim_tarihi=timezone.localdate())
        self.assertEqual(self.client.get(reverse("toplu_formu", args=[diger.pk])).status_code, 404)

        # ofis: tek satır siparişte onay formu yok, toplu sayfaya yönlendirir
        self.client.force_login(self.yonetici)
        rono = siparisler["Rono"]
        detay = self.client.get(reverse("siparis_detay", args=[rono.pk]))
        self.assertContains(detay, toplu.no)
        self.assertNotContains(detay, 'name="onay-hali_turu"')
        self.assertRedirects(self.client.post(reverse("siparis_onay", args=[rono.pk]), {}),
                             reverse("toplu_detay", args=[toplu.pk]), fetch_redirect_response=False)
        sayfa = self.client.get(reverse("toplu_detay", args=[toplu.pk]))
        self.assertContains(sayfa, "Sipariş formunu gönder")
        self.assertContains(self.client.get(reverse("toplu_listesi")), toplu.no)
        # Rono'ya rota seçilir, %15 indirim, form gönderilir
        lazerli = HaliTuru.objects.get(ad="Lazerli halı")
        veri = {"islem": "odeme", "teslim_tarihi": ILERI, "indirim": "15", "on_odeme": ""}
        for s in toplu.satirlar.all():
            veri[f"fiyat_{s.pk}"] = str(s.birim_fiyat)
            veri[f"tur_{s.pk}"] = str(s.siparis.hali_turu_id or "")
        veri[f"tur_{rono.toplu_satir.pk}"] = str(lazerli.pk)
        self.client.post(reverse("toplu_onay", args=[toplu.pk]), veri)
        toplu.refresh_from_db()
        self.assertEqual(toplu.durum, "odeme")
        self.assertEqual(toplu.tutar, Decimal("1488.86"))  # 1751,60 − %15 (262,74)
        rono.refresh_from_db()
        self.assertEqual((rono.durum, rono.hali_turu, str(rono.teslim_tarihi)), ("odeme", lazerli, ILERI))
        from .models import SiparisMesaji
        self.assertTrue(SiparisMesaji.objects.filter(siparis__toplu=toplu, metin__contains="toplu-formu").exists())
        self.assertEqual(self.client.get(reverse("toplu_formu_dosya", args=[toplu.pk, "jpg"]))["Content-Type"], "image/jpeg")
        # kısmi ödeme → hâlâ ödeme bekler; kalan gelince üretime
        self.client.post(reverse("toplu_odeme_ekle", args=[toplu.pk]), {"odeme-tutar": "500", "odeme-yontem": "havale",
                                                                       "odeme-tarih": "2026-12-22"})
        toplu.refresh_from_db()
        self.assertEqual(toplu.durum, "odeme")
        self.client.post(reverse("toplu_odeme_ekle", args=[toplu.pk]), {"odeme-tutar": "988,86".replace(",", "."),
                                                                       "odeme-yontem": "havale", "odeme-tarih": "2026-12-22"})
        toplu.refresh_from_db()
        self.assertEqual(toplu.durum, "acik")
        for s in siparisler.values():
            s.refresh_from_db()
        self.assertEqual(siparisler["Dana post"].durum, "tamamlandi")
        self.assertFalse(siparisler["Dana post"].lotlar.exists())
        self.assertEqual(siparisler["SPC"].durum, "acik")
        self.assertEqual(siparisler["SPC"].lotlar.get().siradaki_asama.ad, "Dizilim")
        self.assertEqual(siparisler["Deniz aslanı"].lotlar.count(), 1)
        self.assertEqual(rono.lotlar.count(), 1)
        # sevk: hazır olan (dana post) gider, ötekiler sonra
        self.client.post(reverse("toplu_sevk", args=[toplu.pk]), {"sevk_bilgisi": "34 ABC 12"})
        toplu.refresh_from_db()
        siparisler["Dana post"].refresh_from_db()
        self.assertEqual((siparisler["Dana post"].durum, toplu.durum, toplu.sevk_bilgisi), ("sevk", "acik", "34 ABC 12"))

    def test_ofis_toplu_siparis_ve_ret(self):
        from decimal import Decimal
        from .models import Musteri, TopluSiparis
        self.client.force_login(self.yonetici)
        self.assertContains(self.client.get(reverse("siparis_listesi")), reverse("toplu_yeni"))
        self.assertContains(self.client.get(reverse("toplu_yeni")), "Onaylamadan kaydet")
        yanit = self.client.post(reverse("toplu_yeni"), {**self._satirlar(
            ("Bienca", "", "BN01", "80", "150", "3"), ("Hamteks", "", "", "200", "300", "1")),
            "yeni_musteri": "Fuar Müşterisi", "teslim_tarihi": ILERI, "adres": "İzmir"})
        toplu = TopluSiparis.objects.get()
        self.assertRedirects(yanit, reverse("toplu_detay", args=[toplu.pk]))
        self.assertEqual(toplu.musteri.ad, "Fuar Müşterisi")
        self.assertEqual(Musteri.objects.get(ad="Fuar Müşterisi").adres, "İzmir")
        self.assertEqual(toplu.tutar, Decimal("606"))  # 3,6 × 35 = 126 + 6 × 80 = 480
        self.client.post(reverse("toplu_onay", args=[toplu.pk]), {"islem": "reddet"})
        toplu.refresh_from_db()
        self.assertEqual(toplu.durum, "iptal")
        self.assertFalse(toplu.siparisler.exclude(durum="iptal").exists())

    def test_dana_post_stoktan_otomatik_duser_ve_fotograf(self):
        import io
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        from .models import TopluSiparis
        tur = DeriTuru.objects.get(ad="Dana / inek")
        DeriTuru.objects.filter(pk=tur.pk).update(adetle=True)  # yönetici türü 'adetle' yaparsa birim yalnız adet
        self.client.force_login(self.yonetici)
        # stok girişi: dana post m² ile girilemez, adetle girilir
        temel = {"yeni_tedarikci": "Postçu", "tarih": "2026-12-20", "deri_turu": tur.pk, "renk": "Karışık", "kalite": "K"}
        self.client.post(reverse("stok_yeni"), {**temel, "giris_birimi": "m2", "giris_miktari": "10"})
        self.assertFalse(HamDeriGirisi.objects.filter(deri_turu=tur).exists())
        self.client.post(reverse("stok_yeni"), {**temel, "giris_birimi": "adet", "giris_miktari": "2"})
        ilk = HamDeriGirisi.objects.get(deri_turu=tur)
        self.assertEqual((ilk.adet, ilk.kalan_adet), (2, 2))
        sayfa = self.client.get(reverse("stok_listesi"))
        self.assertContains(sayfa, "2 adet")
        # satırda fotoğraf
        tampon = io.BytesIO()
        Image.new("RGB", (60, 40), (120, 80, 40)).save(tampon, "JPEG")
        foto = SimpleUploadedFile("post.jpg", tampon.getvalue(), content_type="image/jpeg")
        self.client.post(reverse("toplu_yeni"), {**self._satirlar(("Dana post", "", "karışık", "", "", "3")),
                                                 "s-0-foto": foto, "yeni_musteri": "Fuar", "teslim_tarihi": ILERI})
        toplu = TopluSiparis.objects.get()
        satir = toplu.satirlar.get()
        self.assertEqual(satir.siparis.fotograflar.count(), 1)
        self.client.post(reverse("toplu_onay", args=[toplu.pk]), {"islem": "onayla", "teslim_tarihi": ILERI,
                                                                  "indirim": "0", f"fiyat_{satir.pk}": "130"})
        satir.refresh_from_db()
        ilk.refresh_from_db()
        self.assertEqual((satir.siparis.durum, satir.stok_eksik, ilk.kalan_adet), ("tamamlandi", 1, 0))
        self.assertEqual(len(satir.stok_fisleri), 1)
        # stoğa yeni post girer → eksik kalan düşülür
        self.client.post(reverse("stok_yeni"), {**temel, "tarih": "2026-12-21", "giris_birimi": "adet", "giris_miktari": "5"})
        yeni = HamDeriGirisi.objects.get(deri_turu=tur, tarih="2026-12-21")
        self.client.post(reverse("toplu_stok_dus", args=[satir.pk]), {f"adet_{yeni.pk}": "1"})
        satir = toplu.satirlar.get()
        self.assertEqual(satir.stok_eksik, 0)
        self.assertEqual(HamDeriGirisi.objects.get(deri_turu=tur, tarih="2026-12-21").kalan_adet, 4)
        self.assertEqual(self.client.get(reverse("toplu_formu_dosya", args=[toplu.pk, "jpg"]))["Content-Type"], "image/jpeg")

    def _stok(self, tur, renk, kalite, adet, m2=None, tarih="2026-12-01"):
        from .models import Tedarikci
        return HamDeriGirisi.objects.create(
            tedarikci=Tedarikci.objects.get_or_create(ad="Postçu")[0], deri_turu=DeriTuru.objects.get_or_create(ad=tur)[0],
            renk=renk, kalite=kalite, adet=adet, kg=0, m2=Decimal(m2 or adet), tarih=tarih, giris_birimi="adet" if m2 is None else "m2")

    def test_dana_post_kalite_ve_renkle_stoktan_duser(self):
        """2026-12-23 (kullanıcı): 'stokta var, A kalite post, B kalite diye'; hangi kalite / renkten verildiğini ofis yazar."""
        from .models import DeriSatisi, TopluSiparis
        a1 = self._stok("A kalite post", "", "K", 6)  # kullanıcının başka adla girdiği stok
        a2 = self._stok("A kalite post", "", "K", 10, tarih="2026-12-05")
        b = self._stok("Dana / inek", "Siyah beyaz", "B", 8, m2=28)
        adetsiz = self._stok("Dana derisi", "B kalite post", "K", None, m2=20)
        self._stok("Süet", "Bej", "A", 50)
        self.client.force_login(self.yonetici)
        self.assertContains(self.client.get(reverse("toplu_yeni")), "Siyah beyaz")  # ofis stoktakileri görür
        self.client.post(reverse("toplu_yeni"), {
            **self._satirlar(("Dana post", "", "karışık", "", "", "15"), ("Dana post", "", "Siyah beyaz", "", "", "2")),
            "s-1-kalite": "B", "yeni_musteri": "Orion", "teslim_tarihi": ILERI})
        toplu = TopluSiparis.objects.get()
        bir, iki = toplu.satirlar.all()
        self.assertEqual((bir.kalite, iki.kalite, iki.aciklama), ("", "B", "Dana post · Siyah beyaz · B kalite"))
        yanit = self.client.post(reverse("toplu_onay", args=[toplu.pk]), {
            "islem": "odemesiz", "teslim_tarihi": ILERI, "indirim": "0"}, follow=True)
        # kalitesi + rengi yazılı satır kendiliğinden düşer; 'karışık' olanda tahmin edilmez, sorulur
        self.assertEqual((bir.stok_eksik, iki.stok_eksik, b.kalan_adet), (15, 0, 6))
        self.assertContains(yanit, "15 dana post stoktan düşülecek")
        self.assertContains(yanit, "stokta 16 adet")
        self.assertNotContains(yanit, "Süet")
        dus = lambda **v: self.client.post(reverse("toplu_stok_dus", args=[bir.pk]), v, follow=True)  # noqa: E731
        self.assertContains(dus(), "kaç adet verildiğini yazın")
        self.assertContains(dus(**{f"adet_{a1.pk}": "17"}), "stokta 16 adet var")
        self.assertContains(dus(**{f"adet_{a1.pk}": "16"}), "düşülecek 15 adet kaldı")
        self.assertEqual(bir.stok_eksik, 15)
        # adedi yazılmamış m² stoku: adedi yazılır, sonra adetle düşülür
        self.client.post(reverse("post_stok_adedi", args=[adetsiz.pk]), {"adet": "7", "geri": reverse("toplu_detay", args=[toplu.pk])})
        adetsiz.refresh_from_db()
        self.assertEqual(adetsiz.kalan_adet, 7)
        yanit = dus(**{f"adet_{a1.pk}": "8", f"adet_{b.pk}": "2", "stok_no": adetsiz.lot_no, "stok_adet": "3"})
        self.assertContains(yanit, "Kalan 2 adet bekliyor")
        self.assertEqual([x.kalan_adet for x in (a1, a2, b, adetsiz)], [0, 8, 4, 4])  # eski kayıt önce biter
        # fiş iptal edilirse o adet yeniden beklemeye geçer
        fis = DeriSatisi.objects.get(toplu_satir=bir)
        from . import servisler
        servisler.deri_satis_iptal(satis=fis, kullanici=self.yonetici)
        self.assertEqual((toplu.satirlar.first().stok_eksik, a2.kalan_adet), (15, 10))
        # bayi stok adedini görmez
        self.client.force_login(self.bayi_hesap)
        self.assertNotContains(self.client.get(reverse("bayi_toplu_yeni")), "Siyah beyaz")

    def test_toplu_siparis_iptal_ve_silme(self):
        """2026-12-23 (kullanıcı): onaylı toplu sipariş silinemiyordu; deneme siparişi ödemesi olsa da silinsin."""
        from .models import DuzeltmeKaydi, LotKaynagi, TopluOdeme, TopluSiparis, UretimLotu
        post = self._stok("Dana / inek", "Gri", "A", 10, m2=35)
        self.client.force_login(self.yonetici)
        self.client.post(reverse("toplu_yeni"), {
            **self._satirlar(("Rono", "", "Beyaz", "160", "230", "1"), ("Toskana", "", "", "160", "230", "1"),
                             ("Dana post", "", "Gri", "", "", "4")),
            "yeni_musteri": "Mehmet Yüksel", "teslim_tarihi": ILERI, "odeme_sekli": "nakit", "alinan": "100", "islem": "kismi"})
        toplu = TopluSiparis.objects.get()
        self.assertEqual((toplu.durum, post.kalan_adet, toplu.odenen), ("acik", 6, 100))
        lot = UretimLotu.objects.get(siparis__toplu=toplu, siparis__urun__startswith="Toskana")
        LotKaynagi.objects.create(uretim_lotu=lot, ham_deri=post, kg=0, m2=Decimal("7"))
        detay = reverse("toplu_detay", args=[toplu.pk])
        sayfa = self.client.get(detay)
        self.assertContains(sayfa, "Siparişi iptal et")
        self.assertContains(sayfa, "Kesim ve dikim bekliyor")  # halının nerede olduğu yazar
        self.assertNotContains(sayfa, "Tamamen sil")
        yanit = self.client.post(reverse("toplu_sil", args=[toplu.pk]), follow=True)
        self.assertContains(yanit, "önce iptal edin")
        self.client.post(reverse("toplu_iptal", args=[toplu.pk]), {"neden": ""})
        toplu.refresh_from_db()
        self.assertEqual(toplu.durum, "acik")  # neden yazılmadan iptal olmaz
        yanit = self.client.post(reverse("toplu_iptal", args=[toplu.pk]), {"neden": "deneme"}, follow=True)
        self.assertContains(yanit, "iadesini unutmayın")
        toplu.refresh_from_db()
        self.assertEqual((toplu.durum, post.kalan_adet), ("iptal", 10))  # post + kesimde alınan deri stoğa döndü
        self.assertFalse(UretimLotu.objects.filter(siparis__toplu=toplu).exclude(durum="iptal").exists())
        self.assertFalse([k for k in uyarilar.gelenler() if k.siparis and k.siparis.toplu_id == toplu.pk])
        # yanlış iptal geri açılır
        kayit = DuzeltmeKaydi.objects.get(tur="toplu_iptal")
        self.client.post(reverse("duzeltmeler"), {"kayit": kayit.pk})
        toplu.refresh_from_db()
        self.assertEqual((toplu.durum, len([k for k in uyarilar.gelenler() if k.siparis.toplu_id == toplu.pk and k.asama.ad == "Kesim ve dikim"])), ("acik", 1))
        # halılar tek tek iptal edilince iş istasyondan kalkar, sonunda toplu da iptal olur
        for s in toplu.siparisler.filter(durum="acik"):
            self.client.post(reverse("siparis_durum", args=[s.pk]), {"durum": "iptal"})
        self.assertFalse([k for k in uyarilar.gelenler() if k.siparis.toplu_id == toplu.pk])
        self.client.post(reverse("toplu_iptal", args=[toplu.pk]), {"neden": "deneme"})
        self.assertContains(self.client.get(detay), "Tamamen sil")
        # ofis silemez, yönetici ödemesi olsa da siler
        ofis = get_user_model().objects.create_user("ofis_sil", password="x", is_staff=True)
        self.client.force_login(ofis)
        self.client.post(reverse("toplu_sil", args=[toplu.pk]))
        self.assertTrue(TopluSiparis.objects.exists())
        self.client.force_login(self.yonetici)
        pkler = list(toplu.siparisler.values_list("pk", flat=True))
        yanit = self.client.post(reverse("toplu_sil", args=[toplu.pk]), follow=True)
        self.assertContains(yanit, "$100 ödeme kaydı da silindi")
        self.assertFalse(TopluSiparis.objects.exists() or TopluOdeme.objects.exists() or Siparis.objects.filter(pk__in=pkler).exists())
        self.assertEqual(post.kalan_adet, 10)
        self.assertContains(self.client.get(reverse("duzeltmeler")), "Mehmet Yüksel")

    def test_halilar_tek_tek_sevk_edilince_toplu_da_sevk_olur(self):
        from .models import TopluSiparis
        self.client.force_login(self.yonetici)
        self.client.post(reverse("toplu_yeni"), {**self._satirlar(("Dana post", "", "", "", "", "1"), ("Dana post", "", "", "", "", "1")),
                                                 "yeni_musteri": "X", "teslim_tarihi": ILERI, "islem": "odemesiz"})
        toplu = TopluSiparis.objects.get()
        durumlar = []
        for s in toplu.siparisler.all():
            self.client.post(reverse("siparis_durum", args=[s.pk]), {"durum": "sevk", "eksik_tamam": "1"})
            durumlar.append(TopluSiparis.objects.get().durum)
        self.assertEqual(durumlar, ["acik", "sevk"])

    def test_toplu_satir_iptal_ve_duzenleme_tutari_degistirir(self):
        """2026-12-23 (program kontrolü): iptal edilen halı tutardan düşmüyor, ölçüsü değişen halı fiyata geçmiyordu."""
        from .models import TopluSiparis
        self.client.force_login(self.yonetici)
        self.client.post(reverse("toplu_yeni"), {
            **self._satirlar(("Rono", "", "Beyaz", "160", "230", "1"), ("Toskana", "", "", "100", "200", "1")),
            "yeni_musteri": "X", "teslim_tarihi": ILERI, "odeme_sekli": "nakit", "islem": "odendi"})
        toplu = TopluSiparis.objects.get()
        self.assertEqual(toplu.tutar, Decimal("362.40"))  # 3,68 × 55 = 202,40 + 2 × 80 = 160
        rono, toskana = [s.siparis for s in toplu.satirlar.all()]
        kalem = toskana.kalemler.get()
        sayfa = self.client.get(reverse("siparis_duzenle", args=[toskana.pk]))
        veri = {b.html_name: b.value() if b.value() is not None else "" for b in sayfa.context["form"] if b.name not in ("fotograflar", "acil")}
        for f in [sayfa.context["olculer"].management_form, *sayfa.context["olculer"].forms]:
            veri.update({b.html_name: b.value() if b.value() is not None else "" for b in f})
        onek = sayfa.context["olculer"].prefix
        veri[f"{onek}-0-boy_cm"] = "300"
        yanit = self.client.post(reverse("siparis_duzenle", args=[toskana.pk]), veri, follow=True)
        self.assertContains(yanit, "$362,40 → $442,40")  # 3 m² × 80 = 240
        kalem.refresh_from_db()
        self.assertEqual((kalem.boy_cm, kalem.birim_fiyat, toplu.satirlar.last().boy_cm), (300, 80, 300))
        yanit = self.client.post(reverse("siparis_durum", args=[rono.pk]), {"durum": "iptal"}, follow=True)
        self.assertContains(yanit, "$442,40 → $240")
        self.assertContains(yanit, "$122,40 fazla ödeme")
        toplu = TopluSiparis.objects.get()
        self.assertEqual((toplu.tutar, toplu.hali_sayisi, len(toplu.form_satirlari)), (Decimal("240.00"), 1, 1))
        self.assertContains(self.client.get(reverse("toplu_detay", args=[toplu.pk])), "sayılmaz")

    def test_fazla_odeme_tarih_ve_bitmemis_sevk(self):
        from .models import TopluSiparis
        self.client.force_login(self.yonetici)
        toplu_veri = {**self._satirlar(("Rono", "", "Beyaz", "160", "230", "1")), "yeni_musteri": "X"}
        dun, yarin = (timezone.localdate() + timedelta(days=g) for g in (-1, 1))
        self.assertContains(self.client.post(reverse("toplu_yeni"), {**toplu_veri, "teslim_tarihi": dun.isoformat()}), "geçmiş bir gün olamaz")
        self.client.post(reverse("toplu_yeni"), {**toplu_veri, "teslim_tarihi": yarin.isoformat(), "islem": "odemesiz"})
        toplu = TopluSiparis.objects.get()
        ode = lambda tutar, tarih: self.client.post(reverse("toplu_odeme_ekle", args=[toplu.pk]), {  # noqa: E731
            "odeme-tutar": tutar, "odeme-yontem": "nakit", "odeme-tarih": tarih.isoformat()}, follow=True)
        self.assertContains(ode("500", timezone.localdate()), "kalan $202,40, yazdığınız $500")
        self.assertContains(ode("50", yarin), "bugünden ileri olamaz")
        ode("202.40", timezone.localdate())
        self.assertEqual(TopluSiparis.objects.get().kalan, 0)
        self.assertContains(ode("1", timezone.localdate()), "borcu kalmamış")
        s = toplu.siparisler.get()
        yanit = self.client.post(reverse("siparis_durum", args=[s.pk]), {"durum": "sevk"}, follow=True)
        self.assertContains(yanit, "işi bitmemiş")
        self.assertTrue([k for k in uyarilar.gelenler() if k.siparis == s])
        self.client.post(reverse("siparis_durum", args=[s.pk]), {"durum": "sevk", "bitmedi_tamam": "1"})
        self.assertFalse([k for k in uyarilar.gelenler() if k.siparis == s])  # giden halının işi istasyonda kalmaz
        # sevk edilmiş deneme siparişini yönetici iptal edip silebilir
        toplu = TopluSiparis.objects.get()
        self.assertEqual(toplu.durum, "sevk")
        self.client.post(reverse("toplu_iptal", args=[toplu.pk]), {"neden": "deneme"})
        self.client.post(reverse("toplu_sil", args=[toplu.pk]))
        self.assertFalse(TopluSiparis.objects.exists())

    def test_tekli_siparis_iptal_ve_silme(self):
        from .models import SiparisOdemesi
        s = Siparis.objects.create(musteri=Musteri.objects.create(ad="Deneme"), urun="Rono", durum="acik", en_cm=Decimal(160), boy_cm=Decimal(230),
                                   hali_turu=HaliTuru.objects.get(ad="Suni deri halı"), teslim_tarihi=timezone.localdate())
        servisler.siparis_islerini_ac(s)
        SiparisOdemesi.objects.create(siparis=s, tutar=50, yontem="nakit")
        self.client.force_login(self.yonetici)
        self.assertTrue([k for k in uyarilar.gelenler() if k.siparis == s])
        self.client.post(reverse("siparis_durum", args=[s.pk]), {"durum": "iptal"})
        self.assertFalse([k for k in uyarilar.gelenler() if k.siparis == s])
        self.assertFalse(s.lotlar.exclude(durum="iptal").exists())
        self.assertContains(self.client.get(reverse("siparis_detay", args=[s.pk])), "Tamamen sil")
        self.client.post(reverse("siparis_sil", args=[s.pk]))
        self.assertFalse(Siparis.objects.filter(pk=s.pk).exists())

    def test_istasyonda_toplu_siparis_tek_kart(self):
        """2026-12-23 (kullanıcı): istasyonda da toplu sipariş tek kart, içinde tiplerine göre; '✓ Hepsi bitti'."""
        from .models import HesapAyari, Personel, TopluSiparis, UretimLotu
        self.client.force_login(self.yonetici)
        self.client.post(reverse("toplu_yeni"), {
            **self._satirlar(("Rono", "", "Beyaz", "160", "230", "1"), ("Bienca", "", "Gold", "160", "230", "2"),
                             ("Rono", "", "Siyah", "80", "150", "1")),
            "yeni_musteri": "Orion Halı", "notlar": "Acele etmeyin", "teslim_tarihi": ILERI})
        toplu = TopluSiparis.objects.get()
        suni = HaliTuru.objects.get(ad="Suni deri halı")
        for s in toplu.siparisler.all():
            s.hali_turu = suni
            s.save()
        self.client.post(reverse("toplu_onay", args=[toplu.pk]), {"islem": "odemesiz", "teslim_tarihi": ILERI, "indirim": "0"})
        lazer, zigzag = Asama.objects.get(ad="Lazer kesim 1"), Asama.objects.get(ad="Zig-zag")
        sayfa = self.client.get(reverse("istasyon_ekrani", args=[lazer.pk]))
        kart = [b for b in sayfa.context["gelen_bloklar"] if b.get("toplu")]
        self.assertEqual(len(kart), 1)
        self.assertEqual([(t["ad"], t["hali"]) for t in kart[0]["tipler"]], [("Rono", 2), ("Bienca", 2)])
        self.assertContains(sayfa, 'class="ist-toplu"', count=1)
        self.assertContains(sayfa, "Acele etmeyin", count=1)  # ortak not her satırda tekrarlanmaz
        self.assertNotContains(sayfa, "✓ Hepsi bitti (")  # lazerde malzeme halı halı girilir
        kisi = Personel.objects.filter(aktif=True).first() or Personel.objects.create(ad="Usta")
        for lot in UretimLotu.objects.filter(siparis__toplu=toplu):
            servisler.islem_bitir(islem=servisler.islem_baslat(lot=lot, asama=lazer, personel=kisi), personel=kisi)
        sayfa = self.client.get(reverse("istasyon_ekrani", args=[zigzag.pk]))
        self.assertContains(sayfa, "✓ Hepsi bitti (2)", count=2)
        rono = next(b for b in sayfa.context["gelen_bloklar"] if b.get("toplu"))["tipler"][0]
        lotlar = [k.lot.pk for k in rono["kalemler"]]
        adres = reverse("istasyon_toplu_bitir", args=[zigzag.pk])
        self.assertContains(self.client.post(adres, {"lot": lotlar}), "2 halı")  # ortak hesap: ad + PIN sorulur
        HesapAyari.objects.update_or_create(kullanici=self.yonetici, defaults={"personel": kisi})
        yanit = self.client.post(adres, {"lot": lotlar})
        self.assertIn("hepsi=", yanit.url)  # kenar belli değil: ikisi için bir kez sorulur
        self.assertContains(self.client.get(yanit.url), "ve 1 iş daha")
        kenar = Asama.objects.get(ad="Kenar dikişi")
        self.client.post(yanit.url, {"kenar": "kenar_dikisi", "hepsi": lotlar[1:], "asama": zigzag.pk})
        self.assertEqual({k.lot.pk for k in uyarilar.gelenler(kenar)}, set(lotlar))
        self.assertFalse({k.lot.pk for k in uyarilar.gelenler(Asama.objects.get(ad="Biye"))} & set(lotlar))
        self.assertEqual(len(uyarilar.gelenler(zigzag)), 1)

    def _post_stogu(self, **ek):
        t = Tedarikci.objects.first() or Tedarikci.objects.create(ad="Postçu")
        return HamDeriGirisi.objects.create(**{"tedarikci": t, "deri_turu": DeriTuru.objects.get(ad="Dana / inek"), "kalite": "A",
                                               "renk": "Siyah beyaz", "giris_birimi": "m2", "giris_miktari": Decimal("40"),
                                               "m2": Decimal("40"), "kg": Decimal("0"), "adet": 10, **ek})

    def test_tekli_siparis_onaylamadan_kaydet(self):
        """2026-12-30: önce fiyat + form, müşteri kabul edince onay; o zamana kadar istasyona iş düşmez."""
        from decimal import Decimal

        self.client.force_login(self.yonetici)
        adres = reverse("siparis_yeni")
        self.assertContains(self.client.get(adres), "Onaylamadan kaydet")
        veri = {"yeni_musteri": "Fiyat Soran", "urun": "Rono beyaz", "teslim_tarihi": ILERI,
                "hali_turu": HaliTuru.objects.get(ad="Suni deri halı").pk, "olcu-TOTAL_FORMS": "1", "olcu-INITIAL_FORMS": "0",
                "olcu-0-en_cm": "160", "olcu-0-boy_cm": "230", "olcu-0-adet": "1"}
        self.client.post(adres, {**veri, "islem": "onaysiz"})
        s = Siparis.objects.latest("pk")
        self.assertEqual((s.durum, s.ofis_girdi, s.lotlar.count()), ("onay", True, 0))
        self.assertEqual(self.client.get(reverse("bildirim_durum")).json()["sayi"], 0)  # ofisin kendi siparişi için ses çalmaz
        detay, form = reverse("siparis_detay", args=[s.pk]), reverse("siparis_formu", args=[s.pk])
        self.assertContains(self.client.get(detay), "Fiyatı kaydet, sipariş formunu aç")
        self.assertNotContains(self.client.get(detay), form)
        onay, k = reverse("siparis_onay", args=[s.pk]), s.kalemler.get()
        temel = {"onay-teslim_tarihi": ILERI, "onay-para_birimi": "USD"}
        self.client.post(onay, {**temel, "islem": "fiyat"})  # fiyat yok
        s.refresh_from_db()
        self.assertIsNone(s.tutar)
        temel["onay-hali_turu"] = veri["hali_turu"]
        fiyatli = {**temel, f"onay-fiyat_{k.pk}": "50"}
        self.assertRedirects(self.client.post(onay, {**fiyatli, "islem": "fiyat"}), form)
        s.refresh_from_db()
        self.assertEqual((s.durum, s.tutar, s.lotlar.count()), ("onay", Decimal("184.00"), 0))
        self.assertContains(self.client.get(detay), form)
        self.assertEqual(self.client.get(reverse("siparis_formu_dosya", args=[s.pk, "pdf"])).status_code, 200)
        # müşteri başka ölçü istedi: tutar da değişir, yine iş açılmaz
        duzen = {**veri, "musteri": s.musteri_id, "yeni_musteri": "", "olcu-0-kalem": k.pk, "olcu-0-adet": "2"}
        self.assertEqual(self.client.post(reverse("siparis_duzenle", args=[s.pk]), duzen).status_code, 302)
        s.refresh_from_db()
        self.assertEqual((s.durum, s.tutar, s.lotlar.count()), ("onay", Decimal("368.00"), 0))
        # kabul etti
        self.client.post(onay, {**fiyatli, "islem": "onayla"})
        s.refresh_from_db()
        self.assertEqual((s.durum, s.tutar, s.lotlar.count()), ("acik", Decimal("368.00"), 1))
        # normal Kaydet eskisi gibi hemen istasyona düşer
        self.client.post(adres, {**veri, "yeni_musteri": "Hemen"})
        s = Siparis.objects.latest("pk")
        self.assertEqual((s.durum, s.ofis_girdi, s.lotlar.count()), ("acik", False, 1))

    def test_tekli_sipariste_fiyat_odeme_ve_form(self):
        """2026-12-31 (kullanıcı): 'toplu siparişte sipariş formu çıkıyordu, tekli siparişte neden yok' → fiyat ve ödeme
        sipariş girilirken yazılır, form kayıttan sonra hazırdır."""
        from decimal import Decimal

        from .models import SiparisOdemesi, UrunFiyati

        self.client.force_login(self.yonetici)
        adres = reverse("siparis_yeni")
        sayfa = self.client.get(adres)
        rono = UrunFiyati.objects.filter(seri__ad__icontains="Rono", birim="m2").first()
        self.assertEqual(sayfa.context["fiyat_verisi"]["seriler"][str(rono.seri_id)][0], [rono.ad, float(rono.fiyat)])
        self.assertEqual(sayfa.context["fiyat_verisi"]["modeller"]["RNO-004"], str(rono.seri_id))
        for yazi in ("Ödenmeden onayla", "Onaylamadan kaydet", "+ Aynı modelden başka ölçü", 'name="olcu-0-fiyat"', reverse("toplu_yeni")):
            self.assertContains(sayfa, yazi)
        veri = {"yeni_musteri": "Formlu", "urun": "Rono beyaz", "teslim_tarihi": ILERI,
                "hali_turu": HaliTuru.objects.get(ad="Suni deri halı").pk, "olcu-TOTAL_FORMS": "2", "olcu-INITIAL_FORMS": "0",
                "olcu-0-en_cm": "160", "olcu-0-boy_cm": "230", "olcu-0-adet": "1", "olcu-0-fiyat": "55",
                "olcu-1-en_cm": "80", "olcu-1-boy_cm": "150", "olcu-1-adet": "2", "olcu-1-fiyat": "40,50"}
        once = Siparis.objects.count()
        for ek, hata in (({"islem": "odendi"}, "Ödeme şeklini seçin"),
                         ({"islem": "kismi", "odeme_sekli": "nakit", "alinan": "5000"}, "büyük olamaz"),
                         ({"islem": "odendi", "odeme_sekli": "nakit", "olcu-0-fiyat": "", "olcu-1-fiyat": ""}, "m² fiyatını yazın"),
                         ({"islem": "odemesiz", "olcu-1-fiyat": ""}, "Bütün ölçülerin m² fiyatını yazın"),
                         ({"islem": "odemesiz", "olcu-1-fiyat": "elli"}, "rakamla yazın")):
            self.assertContains(self.client.post(adres, {**veri, **ek}), hata)
        self.assertEqual((Siparis.objects.count(), SiparisOdemesi.objects.count()), (once, 0))
        yanit = self.client.post(adres, {**veri, "islem": "kismi", "odeme_sekli": "cek", "cek_vade": ILERI, "cek_no": "7",
                                         "alinan": "100"}, follow=True)
        s = Siparis.objects.latest("pk")  # 3,68 × 55 + 2,40 × 40,5
        self.assertEqual((s.durum, s.tutar, s.kalan, s.para_birimi, s.lotlar.count()),
                         ("acik", Decimal("299.60"), Decimal("199.60"), "USD", 1))
        self.assertEqual([k.birim_fiyat for k in s.kalemler.all()], [Decimal("55"), Decimal("40.5")])
        self.assertEqual((s.odemeler.get().yontem, s.odeme_sekli), ("cek", "cek"))
        self.assertContains(yanit, "kalan")
        self.assertContains(yanit, reverse("siparis_formu", args=[s.pk]))
        self.assertContains(yanit, reverse("siparis_formu_dosya", args=[s.pk, "pdf"]))
        self.assertEqual(self.client.get(reverse("siparis_formu_dosya", args=[s.pk, "pdf"])).status_code, 200)
        # ödenmeden: borç; ödeme şekli siparişte durur, istasyonda görünen nota yazılmaz
        self.client.post(adres, {**veri, "yeni_musteri": "Borçlu", "islem": "odemesiz", "odeme_sekli": "havale"})
        s = Siparis.objects.latest("pk")
        self.assertEqual((s.durum, s.kalan, s.odeme_metni, s.notlar), ("acik", Decimal("299.60"), "Havale / EFT", ""))
        # fiyatsız da istasyona gider
        self.client.post(adres, {**veri, "yeni_musteri": "Fiyatsız", "islem": "odemesiz", "olcu-0-fiyat": "", "olcu-1-fiyat": ""})
        s = Siparis.objects.latest("pk")
        self.assertEqual((s.durum, s.tutar, s.lotlar.count()), ("acik", None, 1))
        # sonradan fiyat: üstteki 'Sipariş formu' düğmesi kaydedip formu açar
        fiyat = {f"tutar-fiyat_{k.pk}": "50" for k in s.kalemler.all()}
        form = reverse("siparis_formu", args=[s.pk])
        self.assertRedirects(self.client.post(reverse("tutar_kaydet", args=[s.pk]), {
            **fiyat, "tutar-para_birimi": "USD", "forma_git": "1"}), form)
        # onaylamadan: fiyat da yazılır, iş açılmaz, form hazır
        yanit = self.client.post(adres, {**veri, "yeni_musteri": "Teklif", "islem": "onaysiz"}, follow=True)
        s = Siparis.objects.latest("pk")
        self.assertEqual((s.durum, s.ofis_girdi, s.tutar, s.lotlar.count()), ("onay", True, Decimal("299.60"), 0))
        self.assertContains(yanit, reverse("siparis_formu", args=[s.pk]))

    def test_ayni_siparis_ikinci_kez_girilince_uyari(self):
        """2026-12-25 (kullanıcı): 'yanlışlıkla bir sipariş 3 kere girilmiş' → kaydetmeden uyarı, aynı düğmeye bir daha
        basılınca kaydedilir."""
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        from .models import TopluSiparis

        def foto(renk):
            t = io.BytesIO()
            Image.new("RGB", (300, 200), renk).save(t, "JPEG")
            return SimpleUploadedFile("x.jpg", t.getvalue(), content_type="image/jpeg")

        self.client.force_login(self.yonetici)
        ilk = Siparis.objects.count()
        adres, say = reverse("siparis_yeni"), lambda: Siparis.objects.count() - ilk  # noqa: E731
        veri = {"yeni_musteri": "Erkuş Halı", "hali_turu": HaliTuru.objects.get(ad="Suni deri halı").pk, "urun": "Rono beyaz",
                "teslim_tarihi": ILERI, "olcu-TOTAL_FORMS": "1", "olcu-INITIAL_FORMS": "0", "olcu-0-en_cm": "160",
                "olcu-0-boy_cm": "230", "olcu-0-adet": "1"}
        self.assertEqual(self.client.post(adres, veri).status_code, 302)
        s = Siparis.objects.latest("pk")
        yanit = self.client.post(adres, {**veri, "urun": " rono  BEYAZ"})
        self.assertContains(yanit, "Bu siparişin aynısı zaten girilmiş")
        self.assertContains(yanit, s.siparis_no)
        self.assertEqual((say(), Musteri.objects.filter(ad="Erkuş Halı").count()), (1, 1))
        self.assertEqual(self.client.post(adres, {**veri, "olcu-0-adet": "2"}).status_code, 302)  # adet başka: ayrı sipariş
        self.assertEqual(self.client.post(adres, {**veri, "yeni_musteri": "Başka"}).status_code, 302)
        self.assertEqual(self.client.post(adres, {**veri, "tekrar_tamam": s.pk}).status_code, 302)  # ikinci kez basıldı
        self.assertEqual(say(), 4)
        # iptal edilen ve bir günden eski sipariş uyarı vermez
        Siparis.objects.filter(musteri__ad="Erkuş Halı").update(durum="iptal")
        self.assertEqual(self.client.post(adres, veri).status_code, 302)
        Siparis.objects.update(olusturma=timezone.now() - timedelta(hours=25))
        self.assertEqual(self.client.post(adres, veri).status_code, 302)
        # fotoğraflı: başka fotoğraf ayrı sipariştir; aynı fotoğrafta sorar ve onaylanınca fotoğraf yeniden istenmez
        fveri = {**veri, "urun": ""}
        for renk in ("red", "blue"):
            self.assertEqual(self.client.post(adres, {**fveri, "fotograflar": [foto(renk)]}).status_code, 302)
        once = say()
        yanit = self.client.post(adres, {**fveri, "fotograflar": [foto("blue")]})
        self.assertContains(yanit, "Fotoğrafı yeniden seçmeniz gerekmez")
        t = yanit.context["tekrar"]
        self.assertEqual(self.client.post(adres, {**fveri, "tekrar_tamam": t["pk"], "tekrar_foto": t["fotolar"]}).status_code, 302)
        self.assertEqual((say(), Siparis.objects.latest("pk").fotograflar.count()), (once + 1, 1))
        # toplu sipariş: satır sırası değişse de aynısı sayılır, onay düğmesi ve ödeme de bekler
        satirlar = [("Rono", "", "Beyaz", "160", "230", "1"), ("Dana post", "", "", "", "", "2")]
        tveri = {"yeni_musteri": "Orion", "teslim_tarihi": ILERI, "islem": "odemesiz"}
        self.client.post(reverse("toplu_yeni"), {**self._satirlar(*satirlar), **tveri})
        yanit = self.client.post(reverse("toplu_yeni"), {**self._satirlar(*satirlar[::-1]), **tveri})
        self.assertContains(yanit, "zaten girilmiş")
        toplu = TopluSiparis.objects.get()
        self.client.post(reverse("toplu_yeni"), {**self._satirlar(*satirlar), **tveri, "tekrar_tamam": toplu.pk})
        self.assertEqual(TopluSiparis.objects.count(), 2)
        # dana post
        post = {"yeni_musteri": "X", "adet": "3", "birim_fiyat": "130", "teslim_tarihi": ILERI, "islem": "odemesiz"}
        self.client.post(reverse("post_yeni"), post)
        self.assertContains(self.client.post(reverse("post_yeni"), post), "zaten girilmiş")
        self.assertEqual(self._postlar().count(), 1)
        # bayi: Kolay Sipariş
        self.client.force_login(self.bayi_hesap)
        kolay = {"hali": "suni", "sekil": "oval", "aciklama": "krem zemin", **{k: v for k, v in veri.items() if k.startswith("olcu")}}
        self.assertEqual(self.client.post(reverse("bayi_foto_siparis"), kolay).status_code, 302)
        yanit = self.client.post(reverse("bayi_foto_siparis"), kolay)
        self.assertContains(yanit, "zaten gönderilmiş")
        self.assertEqual(self.client.post(reverse("bayi_foto_siparis"), {**kolay, "tekrar_tamam": yanit.context["tekrar"]["pk"]}).status_code, 302)

    def test_panoda_kenar_dikisi_iki_hatta_da(self):
        """2026-12-25 (kullanıcı): derinin son istasyonu Kenar dikişi panoda deri hattında da görünsün, işler ayrı sayılsın."""
        self.client.force_login(self.yonetici)
        kenar = Asama.objects.get(ad="Kenar dikişi")
        from .models import UretimLotu
        for ad, onceki, n in (("Deri halı", "Kaplama ve çakım", 2), ("Suni deri halı", "Zig-zag", 1)):
            for _ in range(n):
                s = Siparis.objects.create(musteri=Musteri.objects.get_or_create(ad="M")[0], urun="H", durum="uretimde", kenar="kenar_dikisi",
                                           hali_turu=HaliTuru.objects.get(ad=ad), teslim_tarihi=timezone.localdate())
                UretimLotu.objects.create(siparis=s, durum="bekliyor", son_asama=Asama.objects.get(ad=onceki),
                                          **{a: Decimal(1) for a in ("baslangic_kg", "baslangic_m2", "mevcut_kg", "mevcut_m2")})
        hatlar = dict(self.client.get(reverse("pano") + "?hat=").context["hatlar"])
        suni, deri = hatlar["Suni deri hattı"], hatlar["Deri hattı"]
        self.assertEqual(deri[-1]["asama"], kenar)
        self.assertEqual((deri[-1]["bekleyen"], next(k for k in suni if k["asama"] == kenar)["bekleyen"]), (2, 1))
        deri = self.client.get(reverse("pano") + "?hat=deri").context["hatlar"]
        self.assertEqual([len(deri), deri[0][1][-1]["asama"], deri[0][1][-1]["bekleyen"]], [1, kenar, 2])

    def _postlar(self):
        return Siparis.objects.exclude(post_urunu=None)

    def test_tekli_dana_post_siparisi(self):
        """2026-12-24 (kullanıcı): 'tekli siparişte de dana postu girelim, bizim dana stoğundan düşsün'."""
        from .models import DuzeltmeKaydi, SiparisOdemesi
        a, b = self._post_stogu(), self._post_stogu(kalite="B", renk="Kahve", adet=4, m2=Decimal("16"))
        self.client.force_login(self.yonetici)
        self.assertContains(self.client.get(reverse("siparis_yeni")), reverse("post_yeni"))
        adres = reverse("post_yeni")
        sayfa = self.client.get(adres)
        self.assertContains(sayfa, "Siyah beyaz")
        self.assertContains(sayfa, "10 adet")
        self.assertContains(sayfa, 'value="130"')
        veri = {"yeni_musteri": "Post Müşterisi", "cesit": a.pk, "kalite": "A", "renk": "Siyah beyaz", "adet": "3",
                "birim_fiyat": "130", "teslim_tarihi": ILERI}
        # ödeme şekli seçilmeden 'ödendi' olmaz, hiçbir şey kaydedilmez
        self.assertContains(self.client.post(adres, {**veri, "islem": "odendi"}), "Ödeme şeklini seçin")
        self.assertFalse(self._postlar().exists() or Musteri.objects.filter(ad="Post Müşterisi").exists())
        yanit = self.client.post(adres, {**veri, "islem": "kismi", "alinan": "100", "odeme_sekli": "nakit"}, follow=True)
        s = self._postlar().get()
        self.assertEqual((s.durum, s.adet, s.tutar, s.kalan, s.urun, s.lotlar.count()),
                         ("tamamlandi", 3, Decimal("390.00"), Decimal("290.00"), "Dana post · Siyah beyaz · A kalite", 0))
        self.assertEqual((a.kalan_adet, b.kalan_adet, s.stok_eksik), (7, 4, 0))
        self.assertEqual(SiparisOdemesi.objects.get().yontem, "nakit")
        self.assertContains(yanit, "sevke hazır")
        self.assertContains(yanit, "3 adet stoktan düşüldü")
        self.assertNotContains(yanit, 'id="post"')
        self.assertNotContains(yanit, "Tamir / iade")
        self.assertContains(self.client.get(reverse("siparis_listesi") + "?durum=tamamlandi"), "Stoktan verilir")
        from .siparis_formu_cizim import tablo_satirlari
        satir = tablo_satirlari(s)[0]
        self.assertEqual((satir[0], satir[1], satir[5]), (3, "Dana post · Siyah beyaz · A kalite", Decimal("390.00")))
        self.assertIn("130 $/ad.", satir[4])
        self.assertEqual(self.client.get(reverse("siparis_formu_dosya", args=[s.pk, "pdf"])).status_code, 200)
        # düzenle: kalite düşülen postla uyuşmalı; adet artınca eksik kalan kutuda bekler
        duzenle = reverse("siparis_duzenle", args=[s.pk])
        self.assertContains(self.client.post(duzenle, {**veri, "kalite": "B"}), "satış fişini iptal edin")
        self.assertContains(self.client.post(duzenle, {**veri, "adet": "2"}), "daha azı için")
        yanit = self.client.post(duzenle, {**veri, "adet": "4"}, follow=True)
        self.assertContains(yanit, "1 dana post stoktan düşülecek")
        s = self._postlar().get()
        self.assertEqual((s.tutar, s.stok_eksik), (Decimal("520.00"), 1))
        self.client.post(reverse("post_dus", args=[s.pk]), {f"adet_{a.pk}": "1"})
        self.assertEqual((a.kalan_adet, self._postlar().get().stok_eksik), (6, 0))
        # sevk → geri al → iptal: post stoğa döner; geri açılınca yeniden düşülmeyi bekler
        self.client.post(reverse("siparis_durum", args=[s.pk]), {"durum": "sevk", "eksik_tamam": "1"})
        self.assertEqual(self._postlar().get().durum, "sevk")
        self.client.post(reverse("siparis_durum", args=[s.pk]), {"durum": "uretimde"})
        self.assertEqual(self._postlar().get().durum, "tamamlandi")
        self.assertContains(self.client.post(reverse("siparis_durum", args=[s.pk]), {"durum": "iptal"}, follow=True), "post stoğa döndü")
        self.assertEqual(a.kalan_adet, 10)
        servisler.iptali_geri_ac(kayit=DuzeltmeKaydi.objects.get(tur="siparis_iptal"), kullanici=self.yonetici)
        self.assertEqual(self._postlar().get().stok_eksik, 4)
        self.client.post(reverse("siparis_durum", args=[s.pk]), {"durum": "iptal"})
        self.client.post(reverse("siparis_sil", args=[s.pk]))
        self.assertFalse(self._postlar().exists())

    def test_tekli_dana_post_stok_yetmezse_ve_belirsizse(self):
        """Stokta az varsa olan kadarı düşer; kalite yazılmadıysa tahmin edilmez, kutu bekler."""
        a, b = self._post_stogu(adet=2, m2=Decimal("8")), self._post_stogu(kalite="B", renk="Kahve")
        self.client.force_login(self.yonetici)
        veri = {"yeni_musteri": "X", "adet": "3", "birim_fiyat": "120,50", "teslim_tarihi": ILERI, "islem": "odemesiz"}
        self.client.post(reverse("post_yeni"), {**veri, "cesit": a.pk, "kalite": "A", "renk": "Siyah beyaz"})
        s = self._postlar().latest("pk")
        self.assertEqual((s.tutar, a.kalan_adet, b.kalan_adet, s.stok_eksik), (Decimal("361.50"), 0, 10, 1))
        self.client.post(reverse("post_yeni"), {**veri, "odeme_sekli": "havale"})
        self._post_stogu()
        self.client.post(reverse("post_yeni"), {**veri, "yeni_musteri": "Y"})
        s = self._postlar().latest("pk")
        self.assertEqual(s.stok_eksik, 3)
        self.assertContains(self.client.get(reverse("siparis_detay", args=[s.pk])), "3 dana post stoktan düşülecek")
        self.assertIn("Havale", self._postlar().order_by("pk")[1].notlar)
        # onaylamadan kaydedilen onay kartından onaylanır
        self.client.post(reverse("post_yeni"), {**veri, "kalite": "B", "islem": "kaydet"})
        s = self._postlar().latest("pk")
        self.assertEqual((s.durum, s.stok_fisleri), ("onay", []))
        self.assertContains(self.client.get(reverse("siparis_detay", args=[s.pk])), "Şu kadarı ödendi")

    def test_bayi_kolay_siparisten_dana_post(self):
        """Bayi kalite, renk ve adet yazar; stoğu görmez; ofis onaylayınca stoktan düşer, bayiye haber gider."""
        from .models import HesapAyari, SiparisMesaji
        a = self._post_stogu()
        musteri = Musteri.objects.create(ad="Post Bayisi")
        hesap = get_user_model().objects.create_user("postbayi", password="x")
        HesapAyari.objects.create(kullanici=hesap, musteri=musteri)
        self.client.force_login(hesap)
        adres = reverse("bayi_foto_siparis")
        sayfa = self.client.get(adres)
        self.assertContains(sayfa, "Dana post")
        self.assertNotContains(sayfa, "Siyah beyaz ·")
        bos = {"olcu-TOTAL_FORMS": "1", "olcu-INITIAL_FORMS": "0", "hali": "post", "sekil": "dikdortgen"}
        self.assertContains(self.client.post(adres, bos), "Kaç adet post")
        self.assertRedirects(self.client.post(adres, {**bos, "kalite": "A", "post_renk": "siyah beyaz", "post_adet": "2"}), reverse("bayi_ana"))
        s = self._postlar().get()
        self.assertEqual((s.durum, s.kalite, s.adet, s.tutar, s.kalemler.count()), ("onay", "A", 2, None, 0))
        self.assertContains(self.client.get(reverse("bayi_ana")), "2 adet")
        self.assertNotEqual(self.client.get(reverse("post_yeni")).status_code, 200)  # ofis ekranı bayiye kapalı
        self.client.force_login(self.yonetici)
        sayfa = self.client.get(reverse("siparis_detay", args=[s.pk]))
        self.assertContains(sayfa, "Dana post siparişi onay bekliyor")
        self.assertContains(sayfa, "$260")
        onay = {"kalite": "A", "renk": "siyah beyaz", "adet": "2", "birim_fiyat": "130", "teslim_tarihi": ILERI}
        # önce form gönderilir, ödeme gelince kendiliğinden onaylanır ve stoktan düşer
        self.client.post(reverse("post_onay", args=[s.pk]), {**onay, "islem": "odeme"})
        s.refresh_from_db()
        self.assertEqual((s.durum, s.tutar, a.kalan_adet), ("odeme", Decimal("260.00"), 10))
        self.client.post(reverse("odeme_ekle", args=[s.pk]), {
            "odeme-tutar": "260", "odeme-yontem": "havale", "odeme-tarih": timezone.localdate().isoformat()})
        s.refresh_from_db()
        self.assertEqual((s.durum, a.kalan_adet, s.stok_eksik), ("tamamlandi", 8, 0))
        self.assertIn("hazırlanıyor", SiparisMesaji.objects.filter(siparis=s).latest("pk").metin)
        self.client.force_login(hesap)
        self.assertContains(self.client.get(reverse("bayi_ana")), "Hazır")

    def test_dana_post_giris_ekrani(self):
        self.client.force_login(self.yonetici)
        self.assertContains(self.client.get(reverse("stok_listesi")), "?tur=post")
        adres = reverse("stok_yeni") + "?tur=post"
        self.assertContains(self.client.get(adres), "Dana post girişi")
        yanit = self.client.post(adres, {
            "yeni_tedarikci": "Postçu", "tarih": "2026-12-23", "deri_turu": DeriTuru.objects.get(ad="Dana / inek").pk,
            "giris_birimi": "m2", "kalite": "A", "renk": "Krem gri", "giris_miktari": "42", "adet": "12", "devam": "1"}, follow=True)
        self.assertContains(yanit, "Krem gri · A kalite, 12 adet")
        stok = HamDeriGirisi.objects.get(renk="Krem gri")
        self.assertEqual((stok.kalite, stok.renk, stok.kalan_adet, stok.m2), ("A", "Krem gri", 12, Decimal("42")))
        self.assertEqual(yanit.context["form"]["tedarikci"].value(), stok.tedarikci_id)

    def test_onay_karti_alinmis_odemeyi_bilir(self):
        """2026-12-23 (kullanıcı): 11.650 $ onaydan önce alınmıştı, üstteki kart bunu bilmiyordu."""
        from .models import TopluOdeme, TopluSiparis
        self.client.force_login(self.yonetici)
        veri = {**self._satirlar(("Dana post", "", "karışık", "", "", "10")), "yeni_musteri": "Orion", "teslim_tarihi": ILERI}
        onay = {"teslim_tarihi": ILERI, "indirim": "0"}
        self.client.post(reverse("toplu_yeni"), veri)
        toplu = TopluSiparis.objects.get()
        sayfa = self.client.get(reverse("toplu_detay", args=[toplu.pk]))
        self.assertContains(sayfa, "Ödenmeden onayla")
        TopluOdeme.objects.create(toplu=toplu, tutar=1000, yontem="kart")
        sayfa = self.client.get(reverse("toplu_detay", args=[toplu.pk]))
        self.assertContains(sayfa, "✓ $1.000 alındı, onayla")
        self.assertContains(sayfa, "Kalan $300 da")
        self.assertNotContains(sayfa, "Ödenmeden onayla")
        self.assertNotContains(sayfa, 'id="odeme"')  # ayrı ödeme kartı onaydan önce yok
        yanit = self.client.post(reverse("toplu_onay", args=[toplu.pk]), {**onay, "islem": "odemesiz"}, follow=True)
        self.assertContains(yanit, "Alınan $1.000, kalan $300.")
        self.assertNotContains(yanit, "Ödeme alınmadı")
        self.assertEqual(toplu.odemeler.count(), 1)
        # tamamı önceden ödenmişse tek düğme
        self.client.post(reverse("toplu_yeni"), {**veri, "alici": "Ayşe"})
        iki = TopluSiparis.objects.exclude(pk=toplu.pk).get()
        TopluOdeme.objects.create(toplu=iki, tutar=1300, yontem="nakit")
        sayfa = self.client.get(reverse("toplu_detay", args=[iki.pk]))
        self.assertContains(sayfa, "Tamamı ödendi, onayla")
        self.assertNotContains(sayfa, 'value="odendi"')
        self.assertContains(self.client.post(reverse("toplu_onay", args=[iki.pk]), {**onay, "islem": "odemesiz"}, follow=True),
                            "borç kalmadı")

    def test_fuar_paketleri_fiyat_renk_ve_siparis(self):
        from decimal import Decimal
        from .models import Musteri, Paket, TopluSiparis
        eko, premium, exclusive = (Paket.objects.get(ad=a) for a in ("Eko", "Premium", "Exclusive"))
        self.assertEqual((eko.hali_sayisi, eko.liste_tutari, eko.tutar), (21, Decimal("3157.60"), Decimal("2683.96")))
        self.assertEqual((premium.hali_sayisi, premium.tutar), (32, Decimal("4925.58")))
        self.assertEqual((exclusive.hali_sayisi, exclusive.tutar), (48, Decimal("9137.84")))
        # bayi paketleri görür, fiyatıyla
        self.client.force_login(self.bayi_hesap)
        self.assertContains(self.client.get(reverse("bayi_siparis")), reverse("bayi_paketler"))
        sayfa = self.client.get(reverse("bayi_paketler"))
        self.assertContains(sayfa, "Exclusive")
        self.assertContains(sayfa, "$2.683,96")
        rono = eko.kalemler.get(urun__ad="Rono", en_cm=160)
        yanit = self.client.get(reverse("bayi_paket_siparis", args=[eko.pk]))  # paket seçili toplu sipariş ekranı
        self.assertRedirects(yanit, reverse("bayi_toplu_yeni") + f"?paket={eko.pk}")
        sayfa = self.client.get(yanit.url)
        self.assertEqual(sayfa.context["paket_eski"]["paket"], str(eko.pk))
        veri = next(p for p in sayfa.context["veri"]["paketler"] if p["ad"] == "Eko")
        self.assertEqual(sum(len(k["yuvalar"]) for k in veri["kalemler"]), 21)
        # pakette olmayan renk reddedilir
        yanit = self.client.post(reverse("bayi_toplu_yeni"), {"paket": eko.pk, f"k{rono.pk}-1": "Mor"})
        self.assertContains(yanit, "bu pakette yok")
        self.assertEqual(yanit.context["paket_eski"], {"paket": str(eko.pk), "renk": {f"k{rono.pk}-1": "Mor"}})
        self.assertFalse(TopluSiparis.objects.exists())
        # iki halı beyaz seçilir (Vizon yerine)
        self.client.post(reverse("bayi_toplu_yeni"), {"paket": eko.pk, f"k{rono.pk}-2": "Beyaz", "alici": "Fuar"})
        toplu = TopluSiparis.objects.get()
        self.assertEqual((toplu.paket, toplu.indirim, toplu.musteri), ("Eko", Decimal("15.00"), Musteri.objects.get(ad="Ankara Bayi")))
        self.assertEqual(toplu.tutar, Decimal("2683.96"))
        self.assertEqual(toplu.hali_sayisi, 21)
        self.assertEqual(toplu.satirlar.count(), 21)  # her halı kendi satırı
        self.assertEqual([x.adet for x in toplu.satirlar.filter(urun__ad="Rono", en_cm=160, renk_notu="Beyaz")], [1, 1])
        self.assertFalse(toplu.satirlar.filter(urun__ad="Rono", en_cm=160, renk_notu="Vizon").exists())
        self.assertEqual([x.renk_notu for x in toplu.satirlar.filter(urun__ad="Etali")], ["", "", ""])
        self.assertIn("3 taksit bizden", toplu.notlar)
        self.assertEqual(self.client.get(reverse("toplu_formu_dosya", args=[toplu.pk, "pdf"]))["Content-Type"], "application/pdf")
        # ofis müşteri adına Exclusive girer
        self.client.force_login(self.yonetici)
        self.assertContains(self.client.get(reverse("siparis_listesi")), reverse("paket_listesi"))
        self.client.post(reverse("toplu_yeni"), {"paket": exclusive.pk, "yeni_musteri": "Stand Müşterisi",
                                                 "teslim_tarihi": ILERI})
        ex = TopluSiparis.objects.get(paket="Exclusive")
        self.assertEqual((ex.tutar, ex.satirlar.get(urun__ad="Dana post").adet), (Decimal("9137.84"), 10))

    def test_siparis_girerken_odeme_ve_onay(self):
        """2026-12-23: halıların altında ödeme şekli + 'Ödendi / Şu kadarı ödendi / Ödenmeden onayla'."""
        from decimal import Decimal
        from .models import TopluOdeme, TopluSiparis
        self.client.force_login(self.yonetici)
        adres = reverse("toplu_yeni")
        self.assertContains(self.client.get(adres), 'value="odemesiz"')
        temel = {**self._satirlar(("Rono", "", "RN04", "160", "230", "1"), ("Deniz aslanı", "", "Siyah", "160", "230", "1")),
                 "yeni_musteri": "Stand", "teslim_tarihi": ILERI}  # 202,40 + 552 = 754,40

        def ver(**ek):
            return self.client.post(adres, {**temel, "alici": ek.get("islem", ""), **ek})  # her biri başka müşterinin

        # hatalarda hiçbir şey kaydedilmez, yazılanlar geri gelir
        self.assertContains(ver(islem="odendi"), "Ödeme şeklini seçin (nakit, kart, havale, çek).")
        self.assertContains(ver(islem="odendi", odeme_sekli="cek", cek_no="77"), "Çekte vade tarihini yazın.")
        self.assertContains(ver(islem="kismi", odeme_sekli="nakit"), "Alınan tutarı yazın.")
        yanit = ver(islem="kismi", odeme_sekli="nakit", alinan="1.500")  # binlik nokta: 1500, 1,5 değil
        self.assertContains(yanit, "büyük olamaz")
        self.assertEqual((yanit.context["odeme_deger"]["odeme_sekli"], yanit.context["odeme_deger"]["alinan"]), ("nakit", "1.500"))
        self.assertFalse(TopluSiparis.objects.exists())
        # tamamı ödendi (çek)
        yanit = ver(islem="odendi", odeme_sekli="cek", cek_no="77", cek_vade="2027-02-15")
        t = TopluSiparis.objects.get()
        self.assertRedirects(yanit, reverse("toplu_detay", args=[t.pk]))
        self.assertEqual((t.durum, t.odenen, t.kalan), ("acik", Decimal("754.40"), Decimal("0")))
        self.assertEqual(t.odeme_metni, "Çek / senet · vade 15.02.2027 · no 77")
        o = t.odemeler.get()
        self.assertEqual((o.yontem, o.cek_no, str(o.cek_vade), o.giren), ("cek", "77", "2027-02-15", self.yonetici))
        self.assertTrue(all(s.lotlar.exists() for s in t.siparisler.all()))
        # şu kadarı ödendi
        ver(islem="kismi", odeme_sekli="kart", alinan="250,50")
        t = TopluSiparis.objects.first()
        self.assertEqual((t.durum, t.odenen, t.kalan), ("acik", Decimal("250.50"), Decimal("503.90")))
        # ödenmeden; şekli yine kaydedilir
        ver(islem="odemesiz", odeme_sekli="havale")
        t = TopluSiparis.objects.first()
        self.assertEqual((t.durum, t.odenen, t.odeme_sekli), ("acik", Decimal("0"), "havale"))
        # onaylamadan kaydet
        ver(odeme_sekli="nakit")
        t = TopluSiparis.objects.first()
        self.assertEqual((t.durum, t.odeme_sekli), ("onay", "nakit"))
        self.assertEqual(TopluOdeme.objects.count(), 2)
        # bayi: şeklini seçer ama 'islem' gönderse de onaylayamaz
        self.client.force_login(self.bayi_hesap)
        self.assertNotContains(self.client.get(reverse("bayi_toplu_yeni")), 'value="odemesiz"')
        self.client.post(reverse("bayi_toplu_yeni"), {**temel, "islem": "odendi", "odeme_sekli": "havale"})
        b = TopluSiparis.objects.first()
        self.assertEqual((b.durum, b.odeme_sekli, b.odenen, b.bayiden), ("onay", "havale", Decimal("0"), True))
        # ofis bayinin siparişini kendi sayfasından onaylar; yanlış tutarda fiyat değişikliği de kaydedilmez
        self.client.force_login(self.yonetici)
        sayfa = self.client.get(reverse("toplu_detay", args=[b.pk]))
        self.assertContains(sayfa, "Onaya git")
        self.assertEqual(sayfa.context["odeme_deger"]["odeme_sekli"], "havale")
        rono = b.satirlar.get(urun__ad="Rono")
        onay = {"teslim_tarihi": ILERI, "indirim": "0", "odeme_sekli": "havale", f"fiyat_{rono.pk}": "50"}
        self.client.post(reverse("toplu_onay", args=[b.pk]), {**onay, "islem": "kismi", "alinan": "9999"})
        rono.refresh_from_db(); b.refresh_from_db()
        self.assertEqual((b.durum, rono.birim_fiyat), ("onay", Decimal("55.00")))
        self.client.post(reverse("toplu_onay", args=[b.pk]), {**onay, "islem": "odendi"})
        b = TopluSiparis.objects.get(pk=b.pk)
        self.assertEqual((b.durum, b.tutar, b.kalan), ("acik", Decimal("736.00"), Decimal("0")))

    def test_toplu_siparis_tekli_listede_tek_tek_gorunmez(self):
        """2026-12-23 (kullanıcı): toplu siparişin halıları yalnız toplu sipariş sayfasında açılır."""
        from .models import TopluSiparis
        self.client.force_login(self.bayi_hesap)
        self.client.post(reverse("bayi_toplu_yeni"), self._satirlar(("Rono", "", "RN04", "160", "230", "1"),
                                                                    ("Peluş", "", "Gri", "160", "230", "2")))
        t = TopluSiparis.objects.get()
        nolar = list(t.siparisler.values_list("siparis_no", flat=True))
        ana = self.client.get(reverse("bayi_ana"))
        self.assertEqual([r["s"].toplu_id for r in ana.context["satirlar"] if r["s"].toplu_id], [])
        self.assertEqual(ana.context["ozet"]["onay"], 1)
        self.assertContains(ana, "Halıları göster (3)")
        # bayi toplu karttan yazar, yazışma kartta görünür
        self.client.post(reverse("bayi_mesaj", args=[t.siparisler.order_by("pk").first().pk]), {"metin": "Acele olsun"})
        self.assertContains(self.client.get(reverse("bayi_ana")), "Acele olsun")
        self.client.force_login(self.yonetici)
        for sorgu in ("?durum=onay", "?durum=hepsi", "?durum=hepsi&ara=" + nolar[0]):
            liste = self.client.get(reverse("siparis_listesi") + sorgu)
            self.assertFalse([s for s, _ in liste.context["satirlar"] if s.toplu_id], sorgu)
            self.assertEqual(liste.context["toplu_sayisi"], 1, sorgu)
            self.assertContains(liste, "1 toplu sipariş")
        self.assertEqual(liste.context["onay_sayisi"], Siparis.objects.filter(durum="onay", toplu=None).count())
        self.assertEqual(liste.context["toplu_onay_bekleyen"], 1)
        # süzgeçle geçince ve kendi aramasında toplu sipariş bulunur
        for sorgu in ("?suz=1&durum=onay", "?durum=onay", "?ara=" + nolar[1], "?ara=" + t.no):
            self.assertEqual([x.pk for x in self.client.get(reverse("toplu_listesi") + sorgu).context["topluler"]], [t.pk], sorgu)
        self.assertFalse(self.client.get(reverse("toplu_listesi") + "?durum=sevk").context["topluler"])
        # sayfasında halılar durur; halı sayfası toplu siparişe döner
        self.assertContains(self.client.get(reverse("toplu_detay", args=[t.pk])), nolar[0])
        self.assertContains(self.client.get(reverse("siparis_detay", args=[t.siparisler.first().pk])), f"← {t.no}")
        # bildirim, bayiler ve pano toplu siparişi bir kez sayar
        durum = self.client.get(reverse("bildirim_durum")).json()
        self.assertEqual((durum["sayi"], durum["adres"]), (liste.context["onay_toplam"], reverse("toplu_detay", args=[t.pk])))
        self.client.post(reverse("toplu_onay", args=[t.pk]), {"islem": "odemesiz", "indirim": "0", "teslim_tarihi": ILERI})
        t.siparisler.update(teslim_tarihi=timezone.localdate() - timedelta(days=1))  # günü geçti
        pano = self.client.get(reverse("pano"))
        self.assertEqual([s.toplu_id for s in pano.context["geciken_siparisler"] if s.toplu_id], [t.pk])
        self.assertContains(pano, reverse("toplu_detay", args=[t.pk]))
        bayiler = {r["m"].ad: r["m"].aktif for r in self.client.get(reverse("bayi_listesi")).context["satirlar"]}
        self.assertEqual(bayiler["Ankara Bayi"], 1)

    def test_pakete_ek_urun_indirimsiz_ve_form_sayfalari(self):
        from decimal import Decimal
        from . import siparis_formu_cizim as form
        from .models import Paket, TopluSiparis, UrunFiyati
        eko, exclusive = Paket.objects.get(ad="Eko"), Paket.objects.get(ad="Exclusive")
        rono, aslan = UrunFiyati.objects.get(ad="Rono"), UrunFiyati.objects.get(ad="Deniz aslanı")
        self.client.force_login(self.bayi_hesap)
        ek = {"s-0-urun": rono.pk, "s-0-en": "200", "s-0-boy": "300", "s-0-adet": "2", "s-0-renk": "RN04",
              "s-1-urun": aslan.pk, "s-1-en": "100", "s-1-boy": "200", "s-1-adet": "1"}
        # ek üründe ölçü eksikse hangi bölüm olduğu yazar, yazılanlar geri gelir
        yanit = self.client.post(reverse("bayi_toplu_yeni"), {"paket": eko.pk, "s-0-urun": rono.pk, "s-0-adet": "1"})
        self.assertContains(yanit, "Ek ürünler, 1. satır")
        self.client.post(reverse("bayi_toplu_yeni"), {"paket": eko.pk, **ek})
        toplu = TopluSiparis.objects.get()
        # indirim yalnız pakete: 3.157,60 − %15 = 2.683,96; ekler 12 m² × 55 + 2 m² × 150 = 960
        self.assertEqual((toplu.ara_toplam, toplu.indirim_tutari, toplu.tutar),
                         (Decimal("4117.60"), Decimal("473.64"), Decimal("3643.96")))
        self.assertEqual([x.urun.ad for x in toplu.ek_urunler], ["Rono", "Deniz aslanı"])
        satirlar = form.tablo_satirlari(toplu)
        self.assertEqual((satirlar[0], satirlar[22], len(satirlar)), ("EKO PAKETİ · 21 HALI", "EK ÜRÜNLER", 25))
        self.assertEqual(form.toplam_satirlari(toplu)[1][:2], ("PAKET İND. %15", "−473,64 $"))
        self.assertEqual(form.sayfa_sayisi(toplu), 2)
        self.assertEqual({form.ciz(toplu, sayfa=n).size for n in (1, 2)}, {(1654, 2339)})  # iki A4 sayfa
        self.assertEqual(self.client.get(reverse("toplu_formu", args=[toplu.pk])).content.count(b"sayfa="), 2)
        self.assertEqual(self.client.get(reverse("toplu_formu_dosya", args=[toplu.pk, "pdf"])).content.count(b"/Type /Page\n"), 2)
        # ofis sayfasında paket ve ekler ayrı başlıkta; onayda indirim yine yalnız pakete
        self.client.force_login(self.yonetici)
        sayfa = self.client.get(reverse("toplu_detay", args=[toplu.pk]))
        self.assertContains(sayfa, "Ek ürünler")
        self.assertContains(sayfa, "Paket indirimi")
        self.client.post(reverse("toplu_onay", args=[toplu.pk]), {"islem": "onayla", "teslim_tarihi": ILERI,
                                                                  "indirim": "10"})
        toplu.refresh_from_db()
        self.assertEqual((toplu.durum, toplu.tutar), ("acik", Decimal("3801.84")))
        # paketsiz toplu siparişte indirim eskisi gibi hepsine
        self.client.post(reverse("toplu_yeni"), {"yeni_musteri": "Düz", "teslim_tarihi": ILERI, **ek})
        duz = TopluSiparis.objects.get(paket="")
        duz.indirim = Decimal("10")
        self.assertEqual((duz.ara_toplam, duz.tutar), (Decimal("960.00"), Decimal("864.00")))
        # bölme: hiçbir satır kaybolmaz, ara başlık sayfa sonunda kalmaz, son sayfada 3–20 satır
        for n in (1, 11, 12, 20, 21, 23, 24, 40, 41, 52, 53, 100):
            liste = ["P", *range(n // 2), "E", *range(n)]
            bolum = form.sayfalara_bol(liste)
            self.assertEqual([x for b in bolum for x in b], liste)
            if len(bolum) > 1:
                self.assertTrue(3 <= len(bolum[-1]) <= 20 and not any(isinstance(b[-1], str) for b in bolum), n)

    def test_bayilere_duyuru(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import Client
        from .models import Duyuru, Musteri, SiparisMesaji
        bayi = Musteri.objects.get(ad="Ankara Bayi")
        self.client.force_login(self.yonetici)
        self.assertContains(self.client.get(reverse("bayi_listesi")), reverse("duyurular"))
        pdf = SimpleUploadedFile("brosur.pdf", b"%PDF-1.4\n%deneme\n", content_type="application/pdf")
        yanit = self.client.post(reverse("duyurular"), {"baslik": "Fuar paketleri", "metin": "Eko, Premium, Exclusive.",
                                                       "baglanti": "paketler", "dosya": pdf, "bitis": "2099-01-01"})
        d = Duyuru.objects.get()
        self.assertRedirects(yanit, reverse("duyuru_detay", args=[d.pk]))
        self.assertEqual(d.gonderilen, 1)
        mesaj = SiparisMesaji.objects.get(musteri=bayi, siparis=None)
        self.assertIn("Fuar paketleri", mesaj.metin)
        self.assertIn(reverse("duyuru_dosyasi", args=[d.anahtar]), mesaj.metin)
        detay = self.client.get(reverse("duyuru_detay", args=[d.pk]))
        self.assertContains(detay, "wa.me")
        # PDF girişsiz açılır
        yanit = Client().get(reverse("duyuru_dosyasi", args=[d.anahtar]))
        self.assertEqual((yanit.status_code, yanit["Content-Type"]), (200, "application/pdf"))
        self.assertEqual(Client().get(reverse("duyuru_dosyasi", args=["yok"])).status_code, 404)
        # bayi ana sayfasında bant; bayi duyuru sayfasını açamaz
        self.client.force_login(self.bayi_hesap)
        ana = self.client.get(reverse("bayi_ana"))
        self.assertContains(ana, "duyuru-bant")
        self.assertContains(ana, reverse("bayi_paketler"))
        self.assertNotEqual(self.client.get(reverse("duyurular")).status_code, 200)

    def test_stokta_deri_adetle_gorunur(self):
        from decimal import Decimal
        tur = DeriTuru.objects.get(ad="Dana / inek")
        HamDeriGirisi.objects.create(deri_turu=tur, tedarikci=Tedarikci.objects.create(ad="Postçu"), adet=20,
                                     kg=Decimal("0"), m2=Decimal("50"), giris_birimi="m2")
        self.client.force_login(self.yonetici)
        sayfa = self.client.get(reverse("stok_listesi"))
        self.assertContains(sayfa, "20 adet")


class OdemeAlVeRaporTesti(TemelVeri):
    """2026-12-23: 💰 Ödeme al (listede + sayfada, onaydan önce, çekte vade + no), alınan ödemeler raporu, rapor sayıları
    virgülden sonra 2 hane (SQLite toplamı 14 hane veriyordu), kg sütunları yok."""

    def setUp(self):
        from .models import HaliTuru
        self.yonetici = get_user_model().objects.create_superuser("yon_oa", password="x")
        self.client.force_login(self.yonetici)
        self.tur = HaliTuru.objects.get(ad="Suni deri halı")
        self.sp = Siparis.objects.create(musteri=self.siparis.musteri, urun="Halı", durum="onay",
                                         teslim_tarihi=timezone.localdate() + timedelta(days=10))

    def test_onaydan_once_odeme_cek_ve_onayda_uretime(self):
        liste = self.client.get(reverse("siparis_listesi") + "?durum=onay")
        self.assertContains(liste, reverse("odeme_ekle", args=[self.sp.pk]))
        self.assertContains(liste, 'id="odeme-al"')
        self.assertContains(liste, "Kredi kartı")
        self.assertContains(liste, reverse("odemeler_raporu"))
        detay = self.client.get(reverse("siparis_detay", args=[self.sp.pk]))
        self.assertContains(detay, "💰 Ödeme al")
        self.assertContains(detay, "henüz onaylanmadı")
        adres = reverse("odeme_ekle", args=[self.sp.pk])
        # ödeme şekli seçilmezse ya da çekte vade yoksa kaydedilmez
        self.client.post(adres, {"odeme-tutar": "100", "odeme-tarih": "2026-12-23"})
        self.client.post(adres, {"odeme-tutar": "100", "odeme-yontem": "cek", "odeme-tarih": "2026-12-23"})
        self.assertFalse(self.sp.odemeler.exists())
        vade = timezone.localdate() + timedelta(days=60)
        yanit = self.client.post(adres, {"odeme-tutar": "300", "odeme-yontem": "cek", "odeme-tarih": str(timezone.localdate()),
                                         "odeme-cek_vade": str(vade), "odeme-cek_no": "AB-123",
                                         "geri": reverse("siparis_listesi") + "?durum=onay"})
        self.assertRedirects(yanit, reverse("siparis_listesi") + "?durum=onay", fetch_redirect_response=False)
        cek = self.sp.odemeler.get()
        self.assertEqual((cek.yontem, cek.cek_no, cek.cek_vade), ("cek", "AB-123", vade))
        # nakitte çek alanları boşaltılır; dış adrese dönülmez
        yanit = self.client.post(adres, {"odeme-tutar": "200", "odeme-yontem": "nakit", "odeme-tarih": str(timezone.localdate()),
                                         "odeme-cek_no": "x", "geri": "https://kotu.example/"})
        self.assertTrue(yanit["Location"].startswith(reverse("siparis_detay", args=[self.sp.pk])))
        nakit = self.sp.odemeler.get(yontem="nakit")
        self.assertEqual((nakit.cek_no, nakit.cek_vade), ("", None))
        self.sp.refresh_from_db()
        self.assertEqual(self.sp.durum, "onay")
        # onay: tutar 500, sipariş formu gönder → ödeme zaten tamam → doğrudan üretim
        self.client.post(reverse("siparis_onay", args=[self.sp.pk]), {
            "islem": "odeme", "onay-hali_turu": self.tur.pk, "onay-teslim_tarihi": str(self.sp.teslim_tarihi),
            "onay-para_birimi": "USD", "onay-tutar": "500"})
        self.sp.refresh_from_db()
        self.assertEqual(self.sp.durum, "acik")  # ödeme beklenmedi
        # iptal edilen siparişe ödeme girilmez
        iptal = Siparis.objects.create(musteri=self.siparis.musteri, urun="x", durum="iptal", teslim_tarihi=timezone.localdate())
        self.client.post(reverse("odeme_ekle", args=[iptal.pk]), {"odeme-tutar": "5", "odeme-yontem": "nakit",
                                                                  "odeme-tarih": "2026-12-23"})
        self.assertFalse(iptal.odemeler.exists())

    def test_alinan_odemeler_raporu(self):
        from .models import SiparisOdemesi
        bugun = timezone.localdate()
        Siparis.objects.filter(pk=self.sp.pk).update(para_birimi="TL")
        SiparisOdemesi.objects.create(siparis=self.sp, tutar=Decimal("150"), yontem="nakit", tarih=bugun)
        SiparisOdemesi.objects.create(siparis=self.sp, tutar=Decimal("250"), yontem="kart", tarih=bugun)
        SiparisOdemesi.objects.create(siparis=self.sp, tutar=Decimal("1000"), yontem="cek", tarih=bugun - timedelta(days=5),
                                      cek_no="Ç-9", cek_vade=bugun + timedelta(days=30))
        sayfa = self.client.get(reverse("odemeler_raporu"))  # varsayılan bugün
        self.assertContains(sayfa, "Nakit")
        self.assertContains(sayfa, "150 TL")
        self.assertContains(sayfa, "250 TL")
        self.assertContains(sayfa, "400 TL")  # bugünün toplamı (çek 5 gün önce)
        self.assertContains(sayfa, "Ç-9")  # vadesi gelecek çekler
        excel = self.client.get(reverse("odemeler_raporu") + f"?baslangic={bugun - timedelta(days=7)}&bitis={bugun}&excel=1")
        self.assertIn("spreadsheetml", excel["Content-Type"])
        ofis = get_user_model().objects.create_user("bakan", password="x", is_staff=True)
        self.client.force_login(ofis)
        self.assertEqual(self.client.get(reverse("odemeler_raporu")).status_code, 403)

    def test_rapor_iki_hane_kg_yok(self):
        lazer = Asama.objects.get(ad="Lazer kesim 1")
        lot = self.yeni_lot()
        simdi = timezone.now()
        for g, c in ((Decimal("3.68"), Decimal("3.10")), (Decimal("1.5"), Decimal("1.2"))):
            IslemKaydi.objects.create(lot=lot, asama=lazer, personel=self.ahmet, baslangic=simdi - timedelta(hours=2),
                                      bitis=simdi, giris_kg=Decimal("0"), cikis_kg=Decimal("0"), giris_m2=g, cikis_m2=c)
        bugun = timezone.localdate()
        ozet = raporlar.personel_ozeti(bugun, bugun)[0]
        self.assertEqual(str(ozet["giris_m2"]), "5.18")
        self.assertEqual(ozet["saat"], Decimal("4.00"))
        sayfa = self.client.get(reverse("rapor"))
        self.assertContains(sayfa, "5,18")
        self.assertNotContains(sayfa, "5,180")
        self.assertNotContains(sayfa, "Giriş kg")
        excel = self.client.get(reverse("rapor_excel"))
        from io import BytesIO

        from openpyxl import load_workbook
        sayfa1 = load_workbook(BytesIO(excel.content))["Personel"]
        basliklar = [h.value for h in sayfa1[1]]
        self.assertNotIn("Giriş kg", basliklar)
        self.assertIn("Saat", basliklar)
        self.assertEqual(sayfa1.cell(2, basliklar.index("Giriş m²") + 1).number_format, "0.00")



class FisOkumaTesti(TemelVeri):
    """📷 2026-12-23: kâğıt sipariş fişinin fotoğrafı → Gemini okur (burada taklit) → dolu toplu sipariş ekranı →
    ofis kontrol edip kaydeder; fiş fiyatı, açıklama, fiş fotoğrafı; hesabı tutmayan satır sarı; yalnız ofis/yönetici."""

    OKUNAN = {
        "firma": "POZİTİF HALI", "adres": "", "toplam": 621.46,
        "satirlar": [
            {"adet": 1, "aciklama": "Rono Serisi Lazer Kesim", "urun": "Rono", "renk": "", "en": 100, "boy": 200,
             "m2": 4, "fiyat": 33, "tutar": 132, "sekil": "dikdortgen", "emin_degil": ["en", "m2"]},
            {"adet": 1, "aciklama": "Bianco Serisi Lazer Kesim", "urun": "", "renk": "", "en": 120, "boy": 180,
             "m2": 2.16, "fiyat": 27, "tutar": 58.32, "sekil": "dikdortgen", "emin_degil": []},
            {"adet": 1, "aciklama": "Beyaz Rono (OVAL)", "urun": "Rono", "renk": "Beyaz", "en": 85, "boy": 250,
             "m2": 2.12, "fiyat": 33, "tutar": 70.12, "sekil": "oval", "emin_degil": []},
        ]}

    def setUp(self):
        import tempfile

        from .hesaplar import HesapFormu

        self.medya = tempfile.TemporaryDirectory()
        self.ayar = override_settings(MEDIA_ROOT=self.medya.name)
        self.ayar.enable()
        self.yonetici = get_user_model().objects.create_superuser("yon", password="x")
        form = HesapFormu({"kullanici_adi": "bayi-poz", "tur": "bayi", "sifre": "gizli123", "sifre_tekrar": "gizli123",
                           "yeni_bayi": "Pozitif Halı", "aktif": "on"})
        self.assertTrue(form.is_valid(), form.errors)
        self.bayi_hesap = form.kaydet(self.yonetici)

    def tearDown(self):
        self.ayar.disable()
        self.medya.cleanup()

    def _foto(self):
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        t = io.BytesIO()
        Image.new("RGB", (900, 1200), (240, 230, 235)).save(t, "JPEG")
        return SimpleUploadedFile("fis.jpg", t.getvalue(), content_type="image/jpeg")

    def test_esleme_ve_denetim(self):
        from .fis_okuma import forma_cevir, musteri_bul, paket_bul, urun_bul
        from .models import Musteri, Paket, UrunFiyati

        urunler = list(UrunFiyati.objects.filter(aktif=True))
        ad = lambda u: u.ad if u else None  # noqa: E731
        self.assertEqual(ad(urun_bul(urunler, "", "Bianco serisi lazer")), "Bienca")
        self.assertEqual(ad(urun_bul(urunler, "", "Beyaz Rono nakışlı")), "Rono nakışlı")
        self.assertEqual(ad(urun_bul(urunler, "", "Bienka cam kırığı gold")), "Bienca cam kırığı")
        self.assertEqual(ad(urun_bul(urunler, "Deniz aslanı", "")), "Deniz aslanı")
        self.assertIsNone(urun_bul(urunler, "", "Kilim"))
        musteriler = list(Musteri.objects.all())
        self.assertEqual(musteri_bul("POZİTİF HALI", musteriler).ad, "Pozitif Halı")
        self.assertIsNone(musteri_bul("Erkuş Halı", musteriler))
        sonuc = forma_cevir(self.OKUNAN, urunler, musteriler)
        # 🎁 fişte 'Eko paket' yazan satır paketi açar, ötekiler ek ürün olur
        paketler = list(Paket.objects.all())
        self.assertIsNone(paket_bul(paketler, "", "Dana patchwork premium"))
        paketli = forma_cevir({"firma": "Pozitif", "toplam": 2742.28, "satirlar": [
            {"adet": 1, "aciklama": "EKO PAKET", "paket": "Eko", "tutar": 2683.96}, self.OKUNAN["satirlar"][1]]},
            urunler, musteriler, paketler)
        self.assertEqual(paketli["eski"]["paket"], str(Paket.objects.get(ad="Eko").pk))
        self.assertEqual((len(paketli["eski"]["satirlar"]), paketli["uyarilar"]), (1, []))
        ikili = forma_cevir({"firma": "Pozitif", "satirlar": [{"adet": 2, "aciklama": "Premium paket", "tutar": 9000}]},
                            urunler, musteriler, paketler)
        self.assertIn("birden çok paket", ikili["uyarilar"][0])
        s1, s2, s3 = sonuc["eski"]["satirlar"]
        self.assertEqual(sonuc["eski"]["musteri"], str(Musteri.objects.get(ad="Pozitif Halı").pk))
        self.assertIn("Ölçü ile m² tutmuyor", s1["uyari"])  # 100×200 = 2 m², fişte 4 m²
        self.assertIn("emin değil: en, m²", s1["uyari"])
        self.assertEqual((s1["fiyat"], s2["fiyat"], s2["uyari"]), ("33", "27", ""))
        self.assertEqual(s2["urun"], str(UrunFiyati.objects.get(ad="Bienca").pk))
        self.assertEqual((s3["renk"], s3["not"]), ("Beyaz", "Beyaz Rono (OVAL)"))
        self.assertTrue(any("fişteki toplam" in u for u in sonuc["uyarilar"]))

    def test_fisten_toplu_siparis(self):
        from unittest import mock

        from .models import Musteri, TopluFisi, TopluSiparis, UrunFiyati

        self.client.force_login(self.yonetici)
        self.assertContains(self.client.get(reverse("siparis_listesi")), reverse("fis_yukle"))
        # anahtar yokken: sayfa uyarır, okuma hatası sade
        self.assertContains(self.client.get(reverse("fis_yukle")), "Gemini anahtarı girilmemiş")
        yanit = self.client.post(reverse("fis_yukle"), {"fis": self._foto()})
        self.assertContains(yanit, "Gemini anahtarı girilmemiş. Yönetici")
        # yönetici anahtarı ayar sayfasından girer; sayfada tamamı görünmez, boş bırakınca kalır
        self.client.post(reverse("odeme_ayarlari"), {"temsilci_telefon": "", "banka_bilgisi": "",
                                                     "gemini_anahtari": "AIzaGIZLI1234"})
        sayfa = self.client.get(reverse("odeme_ayarlari"))
        self.assertContains(sayfa, "kayıtlı (…1234)")
        self.assertNotContains(sayfa, "AIzaGIZLI1234")
        self.client.post(reverse("odeme_ayarlari"), {"temsilci_telefon": "0530", "banka_bilgisi": "", "gemini_anahtari": ""})
        from .models import SistemAyari
        self.assertEqual(SistemAyari.yukle().gemini_anahtari, "AIzaGIZLI1234")
        with mock.patch("uretim.fis_okuma.gemini_cagir", return_value=self.OKUNAN) as cagri:
            yanit = self.client.post(reverse("fis_yukle"), {"fis": self._foto()})
        self.assertEqual(cagri.call_count, 1)
        self.assertIn("Rono", cagri.call_args[0][1])  # ürün listesi istemde
        self.assertEqual(yanit.status_code, 302)
        anahtar = yanit["Location"].split("fis=")[1]
        sayfa = self.client.get(yanit["Location"])
        self.assertContains(sayfa, "Fiş okundu: POZİTİF HALI")
        self.assertContains(sayfa, "Ölçü ile m² tutmuyor")
        self.assertContains(sayfa, f'name="fis" value="{anahtar}"')
        rono, bienca = UrunFiyati.objects.get(ad="Rono"), UrunFiyati.objects.get(ad="Bienca")
        veri = {"fis": anahtar, "musteri": str(Musteri.objects.get(ad="Pozitif Halı").pk), "teslim_tarihi": ILERI,
                "s-0-urun": str(rono.pk), "s-0-en": "100", "s-0-boy": "400", "s-0-adet": "1", "s-0-fiyat": "33",
                "s-0-not": "Rono Serisi Lazer Kesim",
                "s-1-urun": str(bienca.pk), "s-1-en": "120", "s-1-boy": "180", "s-1-adet": "1", "s-1-fiyat": "27",
                "s-2-urun": str(rono.pk), "s-2-en": "85", "s-2-boy": "250", "s-2-adet": "1", "s-2-fiyat": "33",
                "s-2-renk": "Beyaz", "s-2-not": "Beyaz Rono (OVAL)"}
        yanit = self.client.post(reverse("toplu_yeni"), veri)
        toplu = TopluSiparis.objects.get()
        self.assertRedirects(yanit, reverse("toplu_detay", args=[toplu.pk]), fetch_redirect_response=False)
        satirlar = list(toplu.satirlar.all())
        self.assertEqual([s.birim_fiyat for s in satirlar], [Decimal("33"), Decimal("27"), Decimal("33")])
        self.assertEqual(toplu.tutar, Decimal("132") + Decimal("58.32") + Decimal("69.96"))
        self.assertIn("OVAL", satirlar[2].siparis.urun)  # istasyon açıklamayı görür
        fis = TopluFisi.objects.get(toplu=toplu)
        self.assertIn("Kâğıt fişten girildi", toplu.notlar)
        self.assertNotIn(anahtar, self.client.session.get("fis_taslak", {}))
        self.assertContains(self.client.get(reverse("toplu_detay", args=[toplu.pk])), fis.resim.url)
        self.assertEqual(self.client.get(fis.resim.url).status_code, 200)
        # bayi: fişten sipariş sayfasına giremez, fiş fotoğrafını göremez, kendi toplu siparişinde fiyat yazamaz
        self.client.force_login(self.bayi_hesap)
        self.assertNotEqual(self.client.get(reverse("fis_yukle")).status_code, 200)
        self.assertEqual(self.client.get(fis.resim.url).status_code, 404)
        self.client.post(reverse("bayi_toplu_yeni"), {"s-0-urun": str(rono.pk), "s-0-en": "100", "s-0-boy": "200",
                                                      "s-0-adet": "1", "s-0-fiyat": "1"})
        self.assertEqual(TopluSiparis.objects.exclude(pk=toplu.pk).get().satirlar.get().birim_fiyat, Decimal("55"))

    def test_gemini_hatalari_sade(self):
        import io
        import urllib.error
        from unittest import mock

        from . import fis_okuma
        from .models import SistemAyari

        ayar = SistemAyari.yukle()
        ayar.gemini_anahtari = "x"
        ayar.save()
        hata = urllib.error.HTTPError("u", 402, "Payment Required", {}, io.BytesIO(b"credits are depleted"))
        with mock.patch("urllib.request.urlopen", side_effect=hata):
            with self.assertRaisesMessage(fis_okuma.FisHatasi, "bakiyesi bitmiş"):
                fis_okuma.gemini_cagir([b"x"], ["Rono"])
        cevap = mock.MagicMock()
        cevap.__enter__.return_value = io.BytesIO(json_yazi := b'{"candidates":[{"content":{"parts":[{"text":"{\\"satirlar\\": []}"}]}}]}')
        with mock.patch("urllib.request.urlopen", return_value=cevap):
            self.assertEqual(fis_okuma.gemini_cagir([b"x"], ["Rono"]), {"satirlar": []})
        self.assertTrue(json_yazi)
        with self.assertRaisesMessage(fis_okuma.FisHatasi, "okunabilen satır"):
            fis_okuma.forma_cevir({"satirlar": []}, [], [])
