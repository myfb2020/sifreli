import re,datetime,logging
logging.disable(logging.CRITICAL)
from html import unescape
from decimal import Decimal as D
from django.db import transaction
from django.test import Client
from django.contrib.auth.models import User
from django.utils import timezone
from uretim.models import *
from uretim import servisler, uyarilar, raporlar
c=Client(); c.force_login(User.objects.get(username='yonetici'))
def dugmeler(h):
    m=re.search(r'<main.*?</main>',h,re.S).group(0); m=re.sub(r'<(script|style|template|dialog).*?</\1>','',m,flags=re.S)
    return [' '.join(unescape(re.sub(r'<[^>]+>',' ',x)).split())[:50] for x in re.findall(r'<(?:button|a class="btn|summary)[^>]*>(.*?)</(?:button|a|summary)>',m,re.S)]
def ms(r): return [str(x) for x in r.context['messages']] if r.context and 'messages' in r.context else ''
m=Musteri.objects.get(ad='Deneme Bayi')
with transaction.atomic():
    for d in ('onay','odeme','acik','uretimde','tamamlandi','sevk','iptal'):
        s=Siparis.objects.filter(urun='Tarama '+d).first(); print('SİPARİŞ',d,dugmeler(c.get(f'/siparisler/{s.pk}/').content.decode()))
    for d in ('onay','odeme','acik','iptal'):
        t=TopluSiparis.objects.filter(durum=d,musteri=m).last(); print('TOPLU',d,dugmeler(c.get(f'/siparisler/toplu/{t.pk}/').content.decode()))
    l=UretimLotu.objects.filter(siparis__urun='Tarama uretimde').first(); print('İŞ',dugmeler(c.get(f'/isler/{l.pk}/').content.decode()))
    print('SİP LİSTE',dugmeler(c.get('/siparisler/').content.decode())[:14]); print('PANO',dugmeler(c.get('/').content.decode())[:20]); print('BAYİLER',dugmeler(c.get('/bayiler/').content.decode())[:22])
    print('--- L1 toplu satır iptal → tutar')
    t=TopluSiparis.objects.filter(durum='acik',musteri=m).last(); once=t.tutar; s=t.siparisler.filter(durum='acik').first(); c.post(f'/siparisler/{s.pk}/durum/',{'durum':'iptal'}); t=TopluSiparis.objects.get(pk=t.pk); print(once,t.tutar,t.hali_sayisi,t.ozet_metni)
    print('--- L4 satır siparişi düzenle'); s=t.siparisler.filter(durum='acik').first(); print('düzenle açılıyor mu',c.get(f'/siparisler/{s.pk}/duzenle/').status_code, s.toplu_satir.olcu_metni)
    k=s.kalemler.first(); servisler.kalemleri_kaydet(s,[(k,D(200),D(300),2)]); s.refresh_from_db(); x=TopluSatir.objects.get(siparis=s); print('sipariş',s.olcu_metni,s.adet,'toplu satır',x.olcu_metni,x.adet,x.tutar)
    print('--- L3 satırlar tek tek sevk'); 
    for s in t.siparisler.exclude(durum='iptal'): c.post(f'/siparisler/{s.pk}/durum/',{'durum':'sevk'})
    t=TopluSiparis.objects.get(pk=t.pk); print(t.durum,set(t.siparisler.values_list('durum',flat=True)))
    print('--- L8 fazla ödeme / eksi'); s=Siparis.objects.filter(urun='Tarama acik').first()
    for tut in ('9999','-5','0'): r=c.post(f'/siparisler/{s.pk}/odeme/',{'odeme-tutar':tut,'odeme-yontem':'nakit','odeme-tarih':'2026-12-23'},follow=True); print(tut,ms(r)); s=Siparis.objects.get(pk=s.pk); print('ödenen',s.odenen,'kalan',s.kalan)
    print('--- L9 sevk edilen işi bitmemiş sipariş istasyonda'); s=Siparis.objects.filter(urun='Tarama acik').first(); c.post(f'/siparisler/{s.pk}/durum/',{'durum':'sevk','eksik_tamam':'1'}); s.refresh_from_db(); print(s.durum,'istasyonda',[k.asama.ad for k in uyarilar.gelenler() if k.siparis==s])
    print('--- L10 tarih: teslim geçmiş tarih kabul?')
    print('--- L11 iptal ödeme raporu'); 
    transaction.set_rollback(True)
