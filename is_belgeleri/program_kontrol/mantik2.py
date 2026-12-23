import logging,datetime
logging.disable(logging.CRITICAL)
from decimal import Decimal as D
from django.db import transaction
from django.test import Client
from django.contrib.auth.models import User
from uretim.models import *
from uretim import servisler,uyarilar,raporlar
c=Client(); y=User.objects.get(username='yonetici'); c.force_login(y)
m=Musteri.objects.get(ad='Deneme Bayi'); bugun=datetime.date.today()
with transaction.atomic():
    t=TopluSiparis.objects.filter(durum='acik',musteri=m).last()
    print('toplu tutar',t.tutar); c.post(f'/siparisler/toplu/{t.pk}/odeme/',{'odeme-tutar':'99999','odeme-yontem':'nakit','odeme-tarih':str(bugun)}); t=TopluSiparis.objects.get(pk=t.pk); print('fazla ödeme kaydoldu mu',t.odenen,'kalan',t.kalan)
    c.post(f'/siparisler/toplu/{t.pk}/odeme/',{'odeme-tutar':'10','odeme-yontem':'nakit','odeme-tarih':'2030-01-01'}); print('ileri tarihli ödeme',t.odemeler.filter(tarih='2030-01-01').exists())
    c.post(f'/siparisler/toplu/{t.pk}/iptal/',{'neden':'x'}); r=c.get('/odemeler/'); print('iptal siparişin ödemesi günlük raporda',('99.999' in r.content.decode()), 'iptal yazıyor mu','ptal' in r.content.decode())
    s=Siparis.objects.filter(urun='Tarama tamamlandi').first(); r=c.get(f'/siparisler/{s.pk}/'); print('tamamlanmış tekli iptal edilebiliyor mu', 'value="iptal"' in r.content.decode())
    s=Siparis.objects.filter(urun='Tarama onay').first(); r=c.get(f'/siparisler/{s.pk}/duzenle/'); print('onaydaki düzenle',r.status_code)
    # geçmiş teslim tarihi
    r=c.post('/siparisler/toplu/yeni/',{'yeni_musteri':'Q','teslim_tarihi':'2020-01-01','s-0-urun':UrunFiyati.objects.get(ad='Rono').pk,'s-0-en':'160','s-0-boy':'230','s-0-adet':'1'}); print('geçmiş teslim tarihi kabul',TopluSiparis.objects.filter(teslim_tarihi='2020-01-01').exists())
    r=c.post('/siparisler/toplu/yeni/',{'yeni_musteri':'Q','teslim_tarihi':'2027-01-01','s-0-urun':UrunFiyati.objects.get(ad='Rono').pk,'s-0-en':'16','s-0-boy':'230','s-0-adet':'1'}); print('en 16 cm',r.status_code)
    # sipariş türü boş tekli
    a=Siparis.objects.create(musteri=m,urun='Türsüz',durum='acik',teslim_tarihi=bugun); SiparisKalemi.objects.create(siparis=a,sira=1,en_cm=D(100),boy_cm=D(100),adet=1); servisler.siparis_islerini_ac(a); print('türsüz sipariş istasyonu',[k.asama.ad for k in uyarilar.gelenler() if k.siparis==a])
    a2=Siparis.objects.create(musteri=m,urun='Ölçüsüz',durum='acik',hali_turu=HaliTuru.objects.get(ad='Suni deri halı'),teslim_tarihi=bugun); servisler.siparis_islerini_ac(a2); print('ölçüsüz sipariş istasyonu',[(k.tur,k.asama.ad) for k in uyarilar.gelenler() if k.siparis==a2])
    # zigzag tableti başka istasyonda bitirebilir mi / çift bitir
    l=UretimLotu.objects.filter(siparis__urun='Tarama uretimde').first(); i=l.acik_islem
    p=i.personel
    servisler.islem_bitir(islem=i,personel=p)
    try: servisler.islem_bitir(islem=i,personel=p); print('ÇİFT BİTİR OLDU')
    except Exception as e: print('çift bitir engelli',str(e)[:60])
    # siparişi sevk, sonra tamir vs
    s=Siparis.objects.filter(urun='Tarama uretimde').first(); print('sevk edilen siparişe acil',c.post(f'/siparisler/{s.pk}/acil/').status_code, Siparis.objects.get(pk=s.pk).acil)
    # rapor: iptal
    print('stok kalanı eksi olan', [h.lot_no for h in HamDeriGirisi.objects.all() if h.kalan_m2<0])
    # toplu iptal bayi kartı
    b=Client(); b.force_login(User.objects.get(username='bayitest')); h=b.get('/bayi/').content.decode(); print('bayi iptal toplu görünür',t.no in h)
    transaction.set_rollback(True)
