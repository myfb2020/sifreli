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
    c,son,k=_ac.get(ad,(None,-9,None))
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
def ciz(ad,t):
    K=KURGU[ad]; S=K['sahneler']; i=max(j for j,s in enumerate(S) if t>=s['t0']-1e-6); s=S[i]; y=sahne(s,t)
    g=s.get('gec',.0)                                   # önceki sahneden yumuşak geçiş
    if g and i and t<s['t0']+g:
        q=yum((t-s['t0']+1/FPS)/g); p=S[i-1]; o=sahne(p,t) if t-p['t0']<99 else y
        y=cv2.addWeighted(o,1-q,y,q,0)
    f=s.get('flas'); 
    if f and t-s['t0']<.2: y=cv2.convertScaleAbs(y,alpha=1+.35*(1-(t-s['t0'])/.2))
    if 'kart' in s: y=kapanis(y,t,s)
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
