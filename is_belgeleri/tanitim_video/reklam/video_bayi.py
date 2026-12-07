# Deneme veritabanında video için örnek bayi 'Kaya Halı' + farklı aşamalarda siparişler (yalnız yerel geliştirme DB)
from datetime import timedelta
from decimal import Decimal
from django.contrib.auth.models import User
from django.utils import timezone
from uretim.models import *
from uretim import servisler
m, _ = Musteri.objects.get_or_create(ad='Kaya Halı', defaults={'telefon': ''})
u, yeni = User.objects.get_or_create(username='videobayi'); u.set_password('Deneme.1234'); u.is_active = True; u.save()
HesapAyari.objects.update_or_create(kullanici=u, defaults={'musteri': m})
for s in Siparis.objects.filter(musteri=m):
    for l in s.lotlar.all(): l.islemler.all().delete(); l.delete()
    s.delete()
if not Siparis.objects.filter(musteri=m).exists():
    per = Personel.objects.filter(aktif=True).first() if hasattr(Personel, 'aktif') else Personel.objects.first()
    bugun = timezone.localdate()
    def sip(kod, en, boy, durum, gun):
        km = KatalogModeli.objects.select_related('seri').get(kod=kod)
        s = Siparis.objects.create(musteri=m, durum=durum, katalog_modeli=km, hali_turu=km.seri.hali_turu or HaliTuru.objects.first(),
                                   urun=f'{kod} · Fotoğraftaki renklerle', renk_notu='Fotoğraftaki renklerle',
                                   tarih=bugun - timedelta(days=gun), teslim_tarihi=bugun + timedelta(days=14 - gun))
        SiparisKalemi.objects.create(siparis=s, sira=1, en_cm=Decimal(en), boy_cm=Decimal(boy), adet=1); s.kalemleri_yansit()
        return s
    def ilerlet(s, kac, son_acik=False):
        servisler.siparis_islerini_ac(s)
        lot = s.lotlar.first()
        for i in range(kac):
            lot.refresh_from_db()
            if lot.durum == 'tamamlandi': break
            asama = lot.siradaki_asama if lot.son_asama_id else lot.rota()[0][1]
            isl = servisler.islem_baslat(lot=lot, asama=asama, personel=per)
            if son_acik and i == kac - 1: break
            servisler.islem_bitir(islem=isl, personel=per)
        s.refresh_from_db(); return s
    sip('IPS-442', 160, 230, 'onay', 1)
    ilerlet(sip('TOS-035', 200, 300, 'acik', 3), 1, son_acik=True)
    ilerlet(sip('DPT-539', 200, 300, 'acik', 5), 2, son_acik=True)
    s = sip('BNA-019', 200, 290, 'acik', 9); ilerlet(s, 9)
    s = sip('HMK-162', 160, 230, 'sevk', 20); s.sevk_tarihi = bugun - timedelta(days=4); s.save()
for s in Siparis.objects.filter(musteri=m).order_by('-pk'): print(s, s.durum, s.bayi_durumu())
