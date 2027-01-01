"""Bienna Fur 20 sn tanıtım videosu çizici: python cizim.py v1|v2|v3 [--kare SN,SN CIKTI.jpg]
Kurgu kurgu.py'de; çekimler st_*.mp4 (sabitlenmiş, renk çevrilmiş), sunucu K*.mp4 (yeşil perde)."""
import sys,subprocess,os
from functools import lru_cache
from multiprocessing import Pool
import cv2,numpy as np
from PIL import Image,ImageDraw,ImageFont
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from ortak46 import anahtar
from kurgu import KURGU
cv2.setNumThreads(1)
W,H,FPS=1080,1920,30; F=np.float32
KOK='/home/user/sifreli/'; YZ=KOK+'uretim_takip/uretim/tasarim_varlik/yazi/'
ALTIN=(226,186,112); KREM=(250,245,236)
kol=lambda x:float(np.clip(x,0,1)); yum=lambda x:(lambda u:u*u*(3-2*u))(kol(x)); cik=lambda x:1-(1-kol(x))**3
_ac={}
def kare(ad,t):
    c,son,k=_ac.get(ad,(None,-99,None))
    if c is None: c=cv2.VideoCapture(ad+'.mp4')
    fps=c.get(5); n=int(c.get(7)); i=min(max(0,int(round(t*fps))),n-2)
    if i==son: return k
    if not(0<i-son<12): c.set(1,i)
    else:
        for _ in range(i-son-1): c.grab()
    k=c.read()[1]; _ac[ad]=(c,i,k); return k
def ara(ad,t):   # yavaş çekimde komşu iki kare arası yumuşak geçiş
    return kare(ad,t)
def zoom(k,z,cx,cy,blur=0):
    M=np.float32([[z,0,W/2-z*cx*W],[0,z,H/2-z*cy*H]]); M[0,2]=min(0,max(W-z*W,M[0,2])); M[1,2]=min(0,max(H-z*H,M[1,2]))
    y=cv2.warpAffine(k,M,(W,H),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE)
    if blur: s=cv2.resize(y,(W//3,H//3),interpolation=cv2.INTER_AREA); y=cv2.resize(cv2.GaussianBlur(s,(0,0),blur/3),(W,H),interpolation=cv2.INTER_CUBIC)
    return y
def sahne(s,t):
    """s: dict(k=çekim, a=başlangıç sn, h=hız, z=(z0,z1), c=(x,y)[,c2], kisi=(video,sn,ölçek,xorta,üst))"""
    u=(t-s['t0'])/(s['t1']-s['t0']); e=u
    z=s['z'][0]+(s['z'][1]-s['z'][0])*e; c0=s.get('c',(.5,.5)); c1=s.get('c2',c0); cx,cy=[c0[i]+(c1[i]-c0[i])*e for i in(0,1)]
    y=zoom(kare(s['k'],s['a']+(t-s['t0'])*s.get('h',1)),z,cx,cy,s.get('bul',0))
    if 'kisi' in s:
        v,ta,ol,xo,ust=s['kisi']; ol=ol*(1+.03*u); o,a=anahtar(kare(v,ta+(t-s['t0']))); a=a.astype(F)
        e=cv2.GaussianBlur(1-cv2.erode((a>.98).astype(F),np.ones((7,7))),(0,0),1.2); a0=cv2.erode(a,np.ones((3,3))); r0=o*(a0/np.maximum(a,1e-3))[...,None]   # kenarı 1 px içeri al, yumuşat
        a=a*(1-e)+cv2.GaussianBlur(a0,(0,0),1.15)*e; o=o*(1-e[...,None])+cv2.GaussianBlur(r0,(0,0),1.15)*e[...,None]
        M=np.float32([[ol,0,W*xo-384*ol],[0,ol,ust]]); y=y.astype(F)
        gol=cv2.GaussianBlur(cv2.warpAffine(cv2.resize(a.astype(F),(192,336)),np.float32([[ol*4/4,0,(W*xo-384*ol)/4+6],[0,ol,ust/4+5]]),(W//4,H//4)),(0,0),9); y*=1-.38*cv2.resize(gol,(W,H))[...,None]
        o=cv2.warpAffine(o,M,(W,H),flags=cv2.INTER_CUBIC); a=cv2.warpAffine(a.astype(F),M,(W,H))
        y=np.clip(o+y*(1-a[...,None]),0,255).astype(np.uint8)
    return y
@lru_cache(64)
def font(ad,b): return ImageFont.truetype(YZ+ad,b)
def genis(m,f,ara): return sum(f.getlength(h) for h in m)+ara*(len(m)-1)
@lru_cache(64)
def yazi(satirlar,hiza='orta'):
    """satirlar: ((metin, font, boy, renk, harf arası, üst boşluk), …) → RGBA float (yükseklik, W)"""
    y=0; yer=[]
    for m,fn,b,r,ar,bos in satirlar: y+=bos; yer.append(y); y+=int(b*1.22) if m!='—' else 4
    im=Image.new('RGBA',(W,y+60),(0,0,0,0)); d=ImageDraw.Draw(im)
    for (m,fn,b,r,ar,bos),yy in zip(satirlar,yer):
        if m=='—': d.rectangle([(W-b)/2,yy,(W+b)/2,yy+2],fill=r+(255,)); continue
        f=font(fn,b); g=genis(m,f,ar)
        while g>W-120: b-=2; f=font(fn,b); g=genis(m,f,ar)
        x=(W-g)/2 if hiza=='orta' else 84
        for h in m: d.text((x,yy),h,font=f,fill=r+(255,)); x+=f.getlength(h)+ar
    a=np.asarray(im).astype(F); return a[...,2::-1].copy(),a[...,3]/255
@lru_cache(4)
def golge(ad):
    a=cv2.GaussianBlur(yazi(*ad)[1],(0,0),34)*.9+cv2.GaussianBlur(yazi(*ad)[1],(0,0),12)*.7+cv2.GaussianBlur(yazi(*ad)[1],(0,0),4)*.5; return np.clip(a,0,.82)
def bas(k,y,gir,cikis,t,satirlar):
    """yazı: aşağıdan yumuşak belirir, sonunda söner"""
    g=cik((t-gir)/.55)*(1-yum((t-cikis+.3)/.3))
    if g<=0: return k
    r,a=yazi(satirlar); s=golge((satirlar,)); d=int((1-cik((t-gir)/.55))*46)
    h=a.shape[0]; y0=y+d; y1=min(H,y0+h); n=y1-y0; b=k[y0:y1].astype(F)
    b*=1-(s[:n]*g)[...,None]; A=(a[:n]*g)[...,None]; b=b*(1-A)+r[:n]*A; k[y0:y1]=b.astype(np.uint8); return k
_alt=(np.clip((np.arange(H)-1120)/560,0,1)**1.15*.74)[:,None,None].astype(F)
_ust=(np.clip((420-np.arange(H))/420,0,1)**1.4*.32)[:,None,None].astype(F)
@lru_cache(2)
def logo(D):
    k=cv2.imread(KOK+'mobil/magaza/ikon/ios_1024.png').astype(F); m=np.clip((k[...,2]-40)/150,0,1); m=cv2.resize(m,(D,D),interpolation=cv2.INTER_AREA); return m
def kapanis(k,t,s):
    """son kart: bulanık showroom üstüne koyu cam, altın logo, bilgiler"""
    u=t-s['t0']; k=k.astype(F)*(1-.80*yum(u/.45))+np.array([10,13,17],F)*.80*yum(u/.45)
    D=520; g=cik(u/.8); z=.92+.08*g; m=logo(D); m=cv2.warpAffine(m,np.float32([[z,0,D/2*(1-z)],[0,z,D/2*(1-z)]]),(D,D),flags=cv2.INTER_AREA)
    yy,xx=np.mgrid[:D,:D].astype(F)/D; par=np.exp(-(((xx+yy*.5)-(-.3+u*.75))/.12)**2)
    r=np.stack([112*np.ones_like(m),186+0*m,226+0*m],-1)*(.86+.14*(1-yy))[...,None]+par[...,None]*np.array([90,50,25],F)
    y0,x0=s.get('ly',330),(W-D)//2; b=k[y0:y0+D,x0:x0+D]; A=(m*g)[...,None]; k[y0:y0+D,x0:x0+D]=np.clip(b*(1-A)+r*A,0,255); k=np.clip(k,0,255).astype(np.uint8)
    for i,(y,sat) in enumerate(s['kart']): k=bas(k,y,s['t0']+.35+.22*i,99,t,sat)
    return k
KUTU=__import__('json').load(open(KOK+'uretim_takip/uretim/tasarim_varlik/foto_kutu.json'))
@lru_cache(32)
def hali(kod,hy):
    """katalog halısı: kutusundan kesilmiş, köşesi yuvarlak, hy boyunda (BGR float, alfa)"""
    k=cv2.imread(KOK+f'uretim_takip/uretim/katalog_tohum/model/{kod}.jpg'); b=KUTU[kod]; b=b.get('kutu',b) if isinstance(b,dict) else b; x0,y0,x1,y1=[int(round(v)) for v in b[:4]]; p=3
    k=k[y0+p:y1-p,x0+p:x1-p]; w=int(round(hy*k.shape[1]/k.shape[0])); k=cv2.resize(k,(w,hy),interpolation=cv2.INTER_AREA).astype(F)
    a=np.zeros((hy*2,w*2),np.uint8); r=20; cv2.rectangle(a,(r,0),(w*2-r,hy*2),255,-1); cv2.rectangle(a,(0,r),(w*2,hy*2-r),255,-1)
    for x in(r,w*2-r-1):
        for y in(r,hy*2-r-1): cv2.circle(a,(x,y),r,255,-1)
    return k,cv2.resize(a,(w,hy),interpolation=cv2.INTER_AREA).astype(F)/255
def serit(y,t,s):
    """halı örnekleri: her vuruşta (s['adim'] sn) bir halı ortaya gelir"""
    L=s['halilar']; u=(t-s['t0'])/s['adim']; i=int(u); q=u-i; p=i-1+cik(q/.62); p=min(p,len(L)-1) if i<len(L) else len(L)-1; gir=1.
    y=y.astype(F)*.62+np.array([20,26,34],F)*.38; ARA=770
    for j,kod in enumerate(L):
        d=j-p
        if abs(d)>1.6: continue
        h=int(1130*(1-.16*min(1,abs(d)))); k,a=hali(kod,1130); z=h/1130; w=k.shape[1]; cx=W/2+d*ARA; cy=770
        M=np.float32([[z,0,cx-w*z/2],[0,z,cy-h/2]]); kk=cv2.warpAffine(k*a[...,None],M,(W,H),flags=cv2.INTER_LINEAR); aa=cv2.warpAffine(a,M,(W,H))
        g=cv2.GaussianBlur(cv2.resize(aa,(W//6,H//6),interpolation=cv2.INTER_AREA),(0,0),6); g=np.roll(g,5,0); y*=(1-.5*cv2.resize(g,(W,H)))[...,None]
        so=1-.35*min(1,abs(d)); y=y*(1-aa[...,None])+kk*so
    return np.clip(y,0,255).astype(np.uint8)
@lru_cache(8)
def ekran(ad,w):
    k=cv2.imread(KOK+f'mobil/magaza/ekran/iphone_69/{ad}.png'); return cv2.resize(k,(w,int(round(w*k.shape[0]/k.shape[1]))),interpolation=cv2.INTER_AREA).astype(F)
def yuvarlak(w,h,r,s=3):
    a=np.zeros((h*s,w*s),np.uint8); r*=s; cv2.rectangle(a,(r,0),(w*s-r,h*s),255,-1); cv2.rectangle(a,(0,r),(w*s,h*s-r),255,-1)
    for x in(r,w*s-r-1):
        for y in(r,h*s-r-1): cv2.circle(a,(x,y),r,255,-1)
    return cv2.resize(a,(w,h),interpolation=cv2.INTER_AREA).astype(F)/255
@lru_cache(2)
def govde(w,h): return yuvarlak(w,h,62)
def uygulama(k,t,s):
    """son bölüm: gerçek uygulama ekranları telefonda + mağazalar"""
    u=t-s['t0']; k=k.astype(F)*.20+np.array([10,13,17],F)*.80; E=s['ekranlar']; w=500; hh=ekran(E[0],w).shape[0]; pw,ph=w+28,hh+28
    n=len(E)-1; ad=s['adim']; i=min(int(u/ad),n); q=yum((u-i*ad)/.42) if i else 1.
    im=ekran(E[i],w)
    if i and q<1: o=ekran(E[i-1],w); x=int(round(w*q)); im=np.hstack([o[:,x:],im[:,:x]])
    v=ekran_ic(w,hh); g=cik(u/.6); x0=(W-pw)//2; y0=int(330+(1-g)*160)
    a=govde(pw,ph); kap=np.empty((ph,pw,3),F); kap[:]=(38,42,46); ic=kap[14:14+hh,14:14+w]; ic[:]=ic*(1-v[...,None])+im*v[...,None]
    ken=a-cv2.erode(cv2.copyMakeBorder(a,4,4,4,4,cv2.BORDER_CONSTANT,value=0),np.ones((5,5)))[4:-4,4:-4]; kap=kap*(1-ken[...,None])+np.array(ALTIN[::-1],F)*ken[...,None]
    b=k[y0:y0+ph,x0:x0+pw]; A=(a*min(1,u/.3))[...,None]; k[y0:y0+ph,x0:x0+pw]=b*(1-A)+kap*A
    k=np.clip(k,0,255).astype(np.uint8)
    for yy,gec,sat in s['yazi']: k=bas(k,yy,s['t0']+gec,99,t,sat)
    for j,(ad_,xx) in enumerate(s['dugme']): dugme(k,ad_,xx,s['dy'],cik((u-.7-.15*j)/.5))
    return k
@lru_cache(2)
def ekran_ic(w,h): return yuvarlak(w,h,50)
@lru_cache(4)
def dug(ad_):
    f=font('jakarta-700.ttf',38); w,h=400,96; im=Image.new('RGBA',(w*2,h*2),(0,0,0,0)); d=ImageDraw.Draw(im); d.rounded_rectangle([3,3,w*2-4,h*2-4],h,fill=(250,245,236,255)); im=im.resize((w,h),Image.LANCZOS); d=ImageDraw.Draw(im); g=f.getlength(ad_); d.text(((w-g)/2,h/2),ad_,font=f,fill=(28,24,20,255),anchor='lm'); a=np.asarray(im).astype(F); return a[...,2::-1].copy(),a[...,3]/255
def dugme(k,ad_,xx,y,g):
    if g<=0: return
    r,a=dug(ad_); h,w=a.shape; x=int(xx-w/2); A=(a*g)[...,None]; b=k[y:y+h,x:x+w]; b[:]=(b*(1-A)+r*A).astype(np.uint8)
def ciz(ad,t):
    K=KURGU[ad]; S=K['sahneler']; i=max(j for j,s in enumerate(S) if t>=s['t0']-1e-6); s=S[i]; y=sahne(s,t)
    g=s.get('gec',.0)                                   # önceki sahneden yumuşak geçiş
    if g and i and t<s['t0']+g:
        q=yum((t-s['t0']+1/FPS)/g); p=S[i-1]; o=sahne(p,t) if t-p['t0']<99 else y
        y=cv2.addWeighted(o,1-q,y,q,0)
    f=s.get('flas'); 
    if f and t-s['t0']<.2: y=cv2.convertScaleAbs(y,alpha=1+.35*(1-(t-s['t0'])/.2))
    if 'halilar' in s: y=serit(y,t,s)
    if 'kart' in s: y=kapanis(y,t,s)
    elif 'ekranlar' in s: y=uygulama(y,t,s)
    else:
        gz=1. if any(a<=t<b for _,a,b,_ in K['yazilar']) else .45
        y=(y*(1-_alt*gz)*(1-_ust)).astype(np.uint8)
    for yy,a,b,sat in K['yazilar']:
        if a<=t<b: y=bas(y,yy,a,b,t,sat)
    if t<.25: y=cv2.convertScaleAbs(y,alpha=kol((t+.034)/.25))
    return y
def parca(a):
    ad,i0,i1=a; f=f'_{ad}_{i0:04d}.mp4'
    p=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-c:v','libx264','-preset','medium','-crf','14','-pix_fmt','yuv420p','-vf','scale=out_color_matrix=bt709','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-g','30','-threads','1',f],stdin=subprocess.PIPE)
    for i in range(i0,i1): p.stdin.write(ciz(ad,i/FPS).tobytes())
    p.stdin.close(); p.wait(); return f
if __name__=='__main__':
    ad=sys.argv[1]
    if len(sys.argv)>2:
        L=[float(x) for x in sys.argv[3].split(',')]
        with Pool(4) as h: r=h.starmap(ciz,[(ad,t) for t in L])
        r=[cv2.resize(x,(360,640),interpolation=cv2.INTER_AREA) for x in r]; n=5; r+=[r[0]*0]*(-len(r)%n)
        cv2.imwrite(sys.argv[4],np.vstack([np.hstack(r[i:i+n]) for i in range(0,len(r),n)]),[1,88]); sys.exit()
    N=int(KURGU[ad]['sure']*FPS); q=50
    with Pool(4) as h: L=h.map(parca,[(ad,i,min(N,i+q)) for i in range(0,N,q)],chunksize=1)
    open(f'_{ad}.txt','w').write(''.join(f"file '{f}'\n" for f in L)); subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-f','concat','-i',f'_{ad}.txt','-c','copy',f'{ad}_sessiz.mp4'],check=True)
    for f in L: os.remove(f)
    print(ad,N)
