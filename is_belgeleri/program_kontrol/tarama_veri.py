import datetime, io
from decimal import Decimal as D
from django.contrib.auth.models import User, Group
from django.core.files.base import ContentFile
from uretim.models import *
from uretim import servisler, toplu_views
def kul(ad, **k):
    u,_=User.objects.get_or_create(username=ad); 
    for a,b in k.items(): setattr(u,a,b)
    u.set_password('x'); u.save(); return u
of=kul('t_ofis',is_staff=True); g=Group.objects.filter(name='Ofis').first(); print('grup',g); g and of.groups.add(g)
kisi=Personel.objects.filter(aktif=True).first() or Personel(ad_soyad='Usta Ali')
if not kisi.pk: kisi.pin_ayarla('1234'); kisi.save()
for ad,ist,p,duz in (('t_lazer','Lazer kesim 1',kisi,True),('t_zigzag','Zig-zag',kisi,False),('t_ortak','Kesim ve dikim',None,False),('t_kenar','Kenar dikişi',kisi,False)):
    HesapAyari.objects.update_or_create(kullanici=kul(ad),defaults=dict(istasyon=Asama.objects.get(ad=ist),personel=p,duzeltme_yetkisi=duz))
m=Musteri.objects.get(ad='Deneme Bayi'); m.telefon='0532 111 22 33'; m.save()
bugun=datetime.date.today(); turler=list(HaliTuru.objects.all())
def tek(durum,tur='Suni deri halı',**k):
    s=Siparis.objects.create(musteri=m,urun='Tarama '+durum,durum=durum if durum!='uretimde' else 'acik',teslim_tarihi=bugun+datetime.timedelta(days=5),hali_turu=HaliTuru.objects.get(ad=tur),**k)
    SiparisKalemi.objects.create(siparis=s,sira=1,en_cm=D(160),boy_cm=D(230),adet=2,birim_fiyat=D(55)); s.kalemleri_yansit(); s.tutar=D('404.80'); s.save()
    if durum in('acik','uretimde','tamamlandi','sevk','tamirde'):
        d=s.durum; s.durum='acik'; s.save(); servisler.siparis_islerini_ac(s); 
        for l in s.lotlar.all():
            if durum=='uretimde':
                i=servisler.islem_baslat(lot=l,asama=l.siradaki_asamalar[0],personel=kisi)
            elif durum in('tamamlandi','sevk'):
                for _ in range(8):
                    l.refresh_from_db(); n=l.siradaki_asamalar
                    if l.durum=='tamamlandi' or not n: break
                    servisler.islem_bitir(islem=servisler.islem_baslat(lot=l,asama=n[0],personel=kisi),personel=kisi)
        s.refresh_from_db()
        if durum=='sevk': s.durum='sevk'; s.sevk_tarihi=bugun; s.save()
    return s
for d in('onay','odeme','acik','uretimde','tamamlandi','sevk','iptal'): print(d,tek(d).get_durum_display())
tek('acik','Deri halı'); tek('acik','Peluş halı'); tek('acik','Lazerli halı')
y=User.objects.get(username='yonetici')
def top(durum,iş=None):
    ur={x.ad:x for x in UrunFiyati.objects.all()}
    s=[dict(urun=ur[a],model=None,renk=r,en=e and D(e),boy=b and D(b),adet=n) for a,r,e,b,n in (('Rono','Beyaz',160,230,1),('Bienca','Gold',160,230,1),('Toskana','',160,230,1),('Dana post','Gri',None,None,2))]
    t=toplu_views.toplu_olustur(musteri=m,satirlar=s,teslim=bugun+datetime.timedelta(days=9),olusturan=y,bayiden=durum=='onay')
    if durum=='odeme': t.durum='odeme'; t.save(); t.siparisler.update(durum='odeme')
    if durum in('acik','iptal','sevk'): toplu_views.uretime_al(t,y)
    if durum=='iptal': servisler.toplu_iptal(toplu=t,kullanici=y,neden='x')
    return t
for d in('onay','odeme','acik','iptal'): print('toplu',top(d))
SiparisMesaji.objects.create(siparis=Siparis.objects.filter(musteri=m,durum='acik').first(),bayiden=True,metin='Merhaba')
AtolyeMesaji.objects.create(gonderen=y,metin='deneme',hedef='herkes')
s=Siparis.objects.filter(durum='sevk',musteri=m).last(); servisler.tamir_ac(siparis=s,istasyonlar=[Asama.objects.get(ad='Zig-zag')],neden='iade',kullanici=y)
