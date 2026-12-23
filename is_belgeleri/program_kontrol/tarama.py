import re,sys,json,collections,logging
from html.parser import HTMLParser
from django.db import transaction
from django.test import Client
from django.urls import resolve, Resolver404
from django.contrib.auth.models import User
from urllib.parse import urljoin,urlparse
logging.disable(logging.CRITICAL)
from uretim import hesaplar
from django.contrib.auth.models import Group
class P(HTMLParser):
    def __init__(s): super().__init__(convert_charrefs=True); s.link=[];s.form=[];s.f=None;s.yazi=None;s.gec=[]
    def handle_starttag(s,t,a):
        a=dict(a)
        if t=='a' and a.get('href'): s.yazi=['a',a['href'],'']
        if t=='form': s.f={'action':a.get('action',''),'method':(a.get('method')or'get').lower(),'alan':[],'dugme':[]}; s.form.append(s.f)
        if t in('input','select','textarea') and s.f is not None and a.get('name'):
            ty=a.get('type','text')
            if t=='input' and ty in('radio','checkbox') and 'checked' not in a: pass
            else: s.f['alan'].append((a['name'],a.get('value','') if t=='input' else ''))
            if t=='select': s.sec=len(s.f['alan'])-1
        if t=='option' and s.f and s.f['alan'] and 'selected' in a and getattr(s,'sec',None) is not None: s.f['alan'][s.sec]=(s.f['alan'][s.sec][0],a.get('value',''))
        if t=='button': s.yazi=['b',(a.get('name'),a.get('value','')),'',a.get('formaction')]
    def handle_data(s,d):
        if s.yazi: s.yazi[2]+=d
    def handle_endtag(s,t):
        if t=='a' and s.yazi and s.yazi[0]=='a': s.link.append((s.yazi[1],' '.join(s.yazi[2].split()))); s.yazi=None
        if t=='button' and s.yazi and s.yazi[0]=='b':
            y=s.yazi; s.yazi=None
            if s.f is not None: s.f['dugme'].append((y[1],' '.join(y[2].split()),y[3]))
        if t=='form': s.f=None
        if t=='select': s.sec=None
import traceback
from django.core.signals import got_request_exception
SON=[]
def _yaz(sender,**k): SON.append(traceback.format_exc()[-700:])
got_request_exception.connect(_yaz)
ATLA=('cikis','bildirim_abone','fis_yukle','yedek','secim_ekle')
def ad(u):
    try: r=resolve(urlparse(u).path); return r.view_name
    except Resolver404: return None
def tara(kul,bas,ustsinir=4):
    c=Client(raise_request_exception=False); c.force_login(User.objects.get(username=kul))
    kuyruk=[(b,'BAŞLANGIÇ','') for b in bas]; gor=set(); say=collections.Counter(); sorun=[]; ciftler=collections.defaultdict(set); formlar={}; sayfa=0
    while kuyruk:
        u,ref,yazi=kuyruk.pop(0); u=u.split('#')[0]; pr=urlparse(u)
        if pr.netloc and pr.netloc!='testserver' or pr.scheme in('mailto','tel','javascript'): continue
        if u in gor or not u: continue
        n=ad(u) or '404:'+pr.path
        if pr.path.startswith(('/static','/medya','/yonetim','/admin')): continue
        if any(a in n for a in ATLA): continue
        if say[n]>=(12 if n in('siparis_detay','toplu_detay','lot_detay','istasyon_ekrani') else ustsinir): continue
        gor.add(u); say[n]+=1
        sid=transaction.savepoint(); r=c.get(u); transaction.savepoint_rollback(sid)
        if r.status_code>=400: sorun.append((r.status_code,n,u,'<-',ref,yazi,SON[-1] if r.status_code>=500 and SON else '')); continue
        if r.status_code in(301,302): kuyruk.append((urljoin(u,r.url),u,'yönlendirme')); continue
        if 'text/html' not in r.get('Content-Type',''): continue
        sayfa+=1; h=r.content.decode(errors='replace'); p=P(); p.feed(re.sub(r'<(script|template|style).*?</\1>','',h,flags=re.S))
        for m in re.findall(r'(\{\{.*?\}\}|\{% .*?%\}|>\s*None\s*<)',re.sub(r'<script.*?</script>','',h,flags=re.S)): sorun.append(('ŞABLON',n,u,m[:60]))
        g=re.search(r'<main.*?</main>',h,re.S); q=P(); q.feed(re.sub(r'<(script|template|style).*?</\1>','',g.group(0) if g else h,flags=re.S))
        cnt=collections.Counter((urljoin(u,l).split('&geri')[0],y) for l,y in q.link if y)
        for (l,y),k in cnt.items():
            if k>1: ciftler[(n,y,ad(l))].add(k)
        ayni=collections.defaultdict(set)
        for l,y in q.link: ayni[urljoin(u,l)].add(y)
        for l,ys in ayni.items():
            ys={y for y in ys if y}
            if len(ys)>1: ciftler[(n,' / '.join(sorted(ys))[:110],'aynı yere: %s'%ad(l))].add(1)
        for l,y in p.link: kuyruk.append((urljoin('http://testserver'+u if u.startswith('/') else u,l).replace('http://testserver',''),u,y))
        for f in p.form:
            if f['method']!='post': continue
            hedef=urljoin(u,f['action']) if f['action'] else u
            for b,y,fa in (f['dugme'] or [((None,''),'(düğmesiz)',None)]):
                hd=urljoin(u,fa) if fa else hedef
                formlar.setdefault((n,ad(hd),y,b[1] if b[0] else ''),(u,hd,dict(f['alan'],**({b[0]:b[1]} if b[0] else {}))))
    for (n,h,y,v),(u,hd,alan) in formlar.items():
        if h is None: sorun.append(('FORM ADRESSİZ',n,u,hd,y)); continue
        if any(a in h for a in ATLA+('login','logout','hesap_sil')): continue
        alan.pop('csrfmiddlewaretoken',None)
        sid=transaction.savepoint()
        try:
            r=c.post(hd,{k:v or '' for k,v in alan.items()})
            if r.status_code>=400: sorun.append(('POST %s'%r.status_code,n,u,h,y,v,SON[-1] if r.status_code>=500 and SON else ''))
        except Exception as e: sorun.append(('POST HATA',n,u,h,y,repr(e)[:200]))
        transaction.savepoint_rollback(sid)
    return dict(kul=kul,sayfa=sayfa,tur=len(say),form=len(formlar),sorun=sorun,cift=[(k,sorted(v)) for k,v in ciftler.items()],dugme=sorted({(n,y) for (n,h,y,v) in formlar}))
import os
kul=os.environ['KUL']; bas=json.loads(os.environ['BAS'])
with transaction.atomic():
    s=tara(kul,bas); transaction.set_rollback(True)
json.dump(s,open(os.environ['CIK'],'w'),ensure_ascii=False,indent=0)
print(s['kul'],'sayfa',s['sayfa'],'ekran türü',s['tur'],'form',s['form'],'sorun',len(s['sorun']))
