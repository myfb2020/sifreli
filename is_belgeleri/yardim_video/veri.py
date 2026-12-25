"""Yardım videoları için uydurma deneme verisi (gerçek müşteri / çalışan adı yok).
manage.py shell --settings ayar_yardim < veri.py   (boş, yeni migrate edilmiş veritabanında)"""
from datetime import timedelta
from decimal import Decimal as D
from django.contrib.auth import get_user_model
from django.utils import timezone
from uretim import servisler, toplu_views
from uretim.hesaplar import HesapFormu
from uretim.models import *
U = get_user_model(); bugun = timezone.localdate(); SIFRE = "Deneme.1234"
yon = U.objects.create_superuser("yonetici", password=SIFRE)
ali = Personel.objects.create(ad_soyad="Ali Usta"); ayse = Personel.objects.create(ad_soyad="Ayşe Usta")
lazer, zig, kap = (Asama.objects.get(ad=a) for a in ("Lazer kesim 1", "Zig-zag", "Kaplama"))
def hesap(ad, tur, **ek):
    f = HesapFormu({"kullanici_adi": ad, "tur": tur, "sifre": SIFRE, "sifre_tekrar": SIFRE, "aktif": "on", **ek})
    assert f.is_valid(), f.errors
    return f.kaydet(yon)
hesap("ofis", "ofis"); hesap("lazer", "tablet", istasyon=lazer.pk, personel=ali.pk, duzeltme_yetkisi="on")
hesap("zigzag", "tablet", istasyon=zig.pk, personel=ayse.pk); hesap("bayi", "bayi", yeni_bayi="Örnek Halı")
bayi = Musteri.objects.get(ad="Örnek Halı"); bayi.telefon = "0555 000 00 00"; bayi.save()
m = {a: Musteri.objects.create(ad=a) for a in ("Deniz Dekorasyon", "Çınar Mobilya", "Yıldız Halı")}
t = Tedarikci.objects.create(ad="Örnek Tedarik")
for tur, renk, en, boy in (("Rono", "Açık bej", 140, 30), ("Rono", "Siyah", 140, 30), ("Suni deri", "Krem & altın", 140, 30), ("Keçe", "Gri", 150, 40)):
    d = DeriTuru.objects.filter(ad__iexact=tur).first() or DeriTuru.objects.get(ad__icontains=tur)
    m2 = D(en) / 100 * boy
    servisler.stok_girisi(HamDeriGirisi(tedarikci=t, deri_turu=d, renk=renk, kalite="A", en_cm=en, giris_birimi="m2", giris_miktari=m2, m2=m2, kg=0, tarih=bugun), yon)
servisler.stok_girisi(HamDeriGirisi(tedarikci=t, deri_turu=DeriTuru.objects.get(ad="Dana / inek"), renk="Siyah beyaz", kalite="A", giris_birimi="m2",
                                    giris_miktari=D(40), m2=D(40), kg=0, adet=10, tarih=bugun), yon)
def siparis(mus, kod, tur, urun, en, boy, adet=1, durum="acik", gun=12, **ek):
    model = KatalogModeli.objects.get(kod=kod)
    s = Siparis.objects.create(musteri=mus, katalog_modeli=model, hali_turu=HaliTuru.objects.get(ad=tur), urun=urun, durum=durum,
                               tarih=bugun, teslim_tarihi=bugun + timedelta(days=gun), adet=adet, **ek)
    SiparisKalemi.objects.create(siparis=s, sira=1, en_cm=en, boy_cm=boy, adet=adet); s.kalemleri_yansit()
    if durum == "acik": servisler.siparis_islerini_ac(s)
    return s
def ilerlet(s, *asamalar):
    for lot in s.lotlar.all():
        for a in asamalar:
            servisler.islem_bitir(islem=servisler.islem_baslat(lot=lot, asama=a, personel=ali), personel=ali)
biye = Asama.objects.get(ad="Biye")
siparis(m["Deniz Dekorasyon"], "RNO-015", "Lazerli halı", "RNO-015 · gri zemin, koyu bordür", 160, 230, gun=9)
siparis(m["Çınar Mobilya"], "BNA-018", "Lazerli halı", "BNA-018 · krem, kahve bordür", 200, 290, gun=14)
siparis(m["Yıldız Halı"], "IPS-442", "Peluş halı", "IPS-442 · siyah peluş, altın bordür", 160, 230, gun=15)
ilerlet(siparis(m["Yıldız Halı"], "RNO-004", "Lazerli halı", "RNO-004 · beyaz zemin, altın bordür", 160, 230, gun=6), lazer)
ilerlet(siparis(m["Deniz Dekorasyon"], "BNA-019", "Lazerli halı", "BNA-019 · yıldız desen", 120, 180, gun=7), lazer)
bitti = siparis(m["Çınar Mobilya"], "RNO-011", "Lazerli halı", "RNO-011", 160, 230, gun=3, kenar="biye", tutar=D("202.40"))
ilerlet(bitti, lazer, zig, biye)
SiparisOdemesi.objects.create(siparis=bitti, tutar=D("202.40"), yontem="havale", tarih=bugun, giren=yon)
def toplu(mus, satirlar, gun=10, bayiden=False, uret=True):
    u = lambda ad: UrunFiyati.objects.get(ad=ad)
    v = [{"urun": u(ad), "model": KatalogModeli.objects.get(kod=kod) if kod else None, "renk": renk, "en": D(en), "boy": D(boy), "adet": n, "foto": None}
         for ad, kod, renk, en, boy, n in satirlar]
    k = toplu_views.toplu_olustur(musteri=mus, satirlar=v, teslim=bugun + timedelta(days=gun), olusturan=yon, bayiden=bayiden)
    k = k[0] if isinstance(k, tuple) else k
    if uret:
        for s in k.siparisler.all():
            if s.hali_turu_id is None: s.hali_turu = HaliTuru.objects.get(ad="Lazerli halı"); s.save()
        toplu_views.uretime_al(k, yon)
    return k
x = toplu(m["Çınar Mobilya"], [("Rono", "RNO-010", "Siyah", 160, 230, 1), ("Rono", "RNO-011", "Bej", 160, 230, 1), ("Bienca", "BNA-018", "Altın", 80, 150, 1), ("Bienca", "BNA-019", "Gümüş", 160, 230, 1)])
for s in x.siparisler.all(): ilerlet(s, lazer)
# Bayinin (Örnek Halı) siparişleri: farklı aşamalarda + biri onay bekliyor
ilerlet(siparis(bayi, "RNO-012", "Lazerli halı", "RNO-012 · Fotoğraftaki renklerle", 160, 230, gun=8, kenar="biye"), lazer, zig)
siparis(bayi, "IPS-476", "Peluş halı", "IPS-476 · siyah ve altın", 200, 290, gun=16)
siparis(bayi, "BNA-018", "Lazerli halı", "BNA-018 · Fotoğraftaki renklerle", 160, 230, durum="onay", gun=21)
SiparisMesaji.objects.create(musteri=bayi, bayiden=False, metin="Merhaba, kargonuz cuma günü yola çıkıyor.", okundu=False) if hasattr(SiparisMesaji, "metin") else None
AtolyeMesaji.objects.create(gonderen=U.objects.get(username="zigzag"), gonderen_istasyon=zig, hedef="ofis", tur="malzeme", metin="Siyah iplik bitti, 2 makara lazım", talep="acik")
sa = SistemAyari.objects.first() or SistemAyari(); sa.temsilci_telefon = "0555 000 00 00"; sa.banka_bilgisi = "Örnek Banka TR00 0000 0000"; sa.save()
print("hazır", Siparis.objects.count(), UretimLotu.objects.count())
