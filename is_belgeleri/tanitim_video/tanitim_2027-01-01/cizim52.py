"""python cizim52.py            → v52_sessiz.mp4 ; python cizim52.py --kare SN,SN… CIKTI.jpg ; python cizim52.py --bolum T0 T1 CIKTI.mp4"""
import sys,os,subprocess
sys.path[:0]=['/tmp/claude-0/s/390887117506/scratchpad/tanitim46','/tmp/claude-0/s/390887117506/scratchpad/t52']
import cizim as Z
from cizim import *
from kurgu52 import SAHNE,YAZI
FPS=Z.FPS=24
KUYRUK={'K4':(3.92,4.58,.25),'K15':(7.95,8.85,.35)}   # ad: (tutma başı, sonu, hız)
_kk=Z.kare
@lru_cache(6)
def _k0i(ad,i): return _kk(ad,i/30.).copy()
_rb=np.load('rono_baslik.npy')
def _k0(ad,t):
    if ad.startswith('st_'): return _k0i(ad,int(round(t*30)))
    if ad in KUYRUK and KUYRUK[ad][0]<t<KUYRUK[ad][1]:   # cümle bitti: kapalı ağız yavaşlatılarak tutulur (sonraki cümleye açılan ağız görünmesin)
        b,_,h=KUYRUK[ad]; u=(b+(t-b)*h)*24; i=int(u); q=u-i; k=_kk(ad,i/24).copy(); return k if q<.02 else cv2.addWeighted(k,1-q,_kk(ad,(i+1)/24),q,0)
    k=_kk(ad,t)
    if ad=='cRONO' and t>8.2: k=k.copy(); k[80:160,300:780]=np.clip(_rb,0,255).astype(np.uint8)   # 'RONO SERİSİ' → 'RONO'
    return k
def kare(ad,t):
    """yavaşlatılmış showroom zemini: komşu iki kare karışır (kare kare atlama görünmesin)"""
    if not ad.startswith('st_'): return _k0(ad,t)
    f=30.; u=t*f; i=int(u); q=u-i; a=_k0(ad,i/f)
    return a if q<.02 else cv2.addWeighted(a,1-q,_k0(ad,(i+1)/f),q,0)
Z.kare=kare
_b0=Z.bas
def bas(k,y,gir,cikis,t,sat): return _b0(k,y,gir,1e6 if cikis==99 else cikis,t,sat)
Z.bas=bas
ALT2=(np.clip((np.arange(H)-1400)/460,0,1)**1.1*.66)[:,None,None].astype(F)
SHN=KOK+'is_belgeleri/el_katalogu_2027/sahne/'
@lru_cache(4)
def foto(ad): return cv2.imread(SHN+ad+'.jpg')
def fotokare(s,t):
    k=foto(s['foto']); h,w=k.shape[:2]; u=(t-s['t0'])/(s['t1']-s['t0']); u=u*.72+.28*yum(u); x,y,v=[a+(b-a)*u for a,b in zip(s['v0'],s['v1'])]
    vh=v*h; vw=vh*W/H; x0=min(max(0,x*w-vw/2),w-vw); y0=min(max(0,y*h-vh/2),h-vh); o=H/vh
    return cv2.warpAffine(k,np.float32([[o,0,-x0*o],[0,o,-y0*o]]),(W,H),flags=cv2.INTER_AREA if o<.9 else cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE)
def kosesiz(w,h,r=20):
    a=np.zeros((h*2,w*2),np.uint8); cv2.rectangle(a,(r,0),(w*2-r,h*2),255,-1); cv2.rectangle(a,(0,r),(w*2,h*2-r),255,-1)
    for x in(r,w*2-r-1):
        for y in(r,h*2-r-1): cv2.circle(a,(x,y),r,255,-1)
    return cv2.resize(a,(w,h),interpolation=cv2.INTER_AREA).astype(F)/255
@lru_cache(20)
def hali52(kod,hy,enx=800):
    """kesik halı: hy boyunda (eni enx'i geçmez) → BGR float, alfa"""
    if kod in('Y1','Y2'):
        k=cv2.imread(f'src/{kod}.png'); s=255-k.min(2); m=(s>14).astype(np.uint8)
        ys,xs=np.where(cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((5,5)))>0); x0,x1,y0,y1=xs.min(),xs.max()+1,ys.min(),ys.max()+1; k=k[y0:y1,x0:x1]; h,w=k.shape[:2]
        if kod=='Y1':   # dantel kenar: zeminin beyazı (yalnız dış bantta) saydam
            g=k.astype(F).min(2); al=np.clip((247-g)/12,0,1); ic=np.zeros((h,w),F); b=.105; ic[int(h*b*.78):int(h*(1-b*.78)),int(w*b):int(w*(1-b))]=1; al=np.maximum(al,ic)
            dis=np.zeros((h,w),np.uint8); al=cv2.GaussianBlur(al,(0,0),.7)
        else: al=None
        sek='d'
    else:
        k=cv2.imread(KOK+f'uretim_takip/uretim/katalog_tohum/model/{kod}.jpg'); b=KUTU[kod]; x0,y0,x1,y1=[int(round(v)) for v in b[:4]]; sek=b[4][0]; p=3 if sek=='d' else 0; k=k[y0+p:y1-p,x0+p:x1-p]; al=None
    h,w=k.shape[:2]; o=min(hy/h,enx/w); W1,H1=int(round(w*o)),int(round(h*o)); k=cv2.resize(k,(W1,H1),interpolation=cv2.INTER_AREA if o<1 else cv2.INTER_CUBIC).astype(F)
    if al is not None: a=cv2.resize(al,(W1,H1),interpolation=cv2.INTER_AREA)
    elif sek=='y':
        a=np.zeros((H1*2,W1*2),np.uint8); cv2.ellipse(a,(W1,H1),(W1-5,H1-5),0,0,360,255,-1); a=cv2.resize(a,(W1,H1),interpolation=cv2.INTER_AREA).astype(F)/255
    else: a=kosesiz(W1,H1,18)
    return k,a
def yerlestir(y,k,a,cx,cy,z,isik=1.,golge=.55):
    """y (float) üstüne halı: gölge + halı"""
    h,w=a.shape; M=np.float32([[z,0,cx-w*z/2],[0,z,cy-h*z/2]]); x0,x1,y0,y1=int(max(0,cx-w*z/2-90)),int(min(W,cx+w*z/2+90)),int(max(0,cy-h*z/2-90)),int(min(H,cy+h*z/2+110))
    if x1-x0<4 or y1-y0<4: return
    M[0,2]-=x0; M[1,2]-=y0; sz=(x1-x0,y1-y0); fl=cv2.INTER_AREA if z<.75 else cv2.INTER_LINEAR; aa=cv2.warpAffine(a,M,sz,flags=fl); kk=cv2.warpAffine(k*a[...,None],M,sz,flags=fl)
    g=cv2.resize(aa,(max(2,sz[0]//6),max(2,sz[1]//6)),interpolation=cv2.INTER_AREA); sg=5*min(1.,z+.15); g=cv2.warpAffine(cv2.GaussianBlur(g,(0,0),sg,borderType=cv2.BORDER_REPLICATE),np.float32([[1,0,1],[0,1,4*z]]),(g.shape[1],g.shape[0]),borderMode=cv2.BORDER_REPLICATE); b=y[y0:y1,x0:x1]; b*=(1-golge*cv2.resize(g,sz))[...,None]; b[:]=b*(1-aa[...,None])+kk*isik
def serit52(y,t,s):
    L=s['serit']; u=(t-s['t0'])/s['adim']; i=int(u); q=u-i; p=i-1+cik(q/min(.9,.62 if s['adim']<1 else .5)); p=min(max(p,-1),len(L)-1)
    y=y.astype(F)*.55+np.array([22,27,34],F)*.42
    for d_,j in sorted(((abs(j-p),j) for j in range(len(L))),reverse=True):
        if d_>1.6: continue
        k,a=hali52(L[j],1150); d=j-p; yerlestir(y,k,a,W/2+d*790,775,1-.14*min(1,d_)+.018*(q if d_<.5 else 0),1-.35*min(1,d_))
    return np.clip(y,0,255).astype(np.uint8)
DW,DH=2400,4300
@lru_cache(1)
def duvarzemin():
    """sıcak koyu duvar + ray lamba ışıkları"""
    yy,xx=np.mgrid[:DH//4,:DW//4].astype(F)*4; z=np.full((DH//4,DW//4),.36,F)
    for cx in(440,1200,1960):
        for j in range(5): r=((xx-cx)/400)**2+((yy-460-j*840)/460)**2; z+=.5*np.exp(-r*1.1)
    z=cv2.resize(cv2.GaussianBlur(z,(0,0),12),(DW,DH)); n=cv2.GaussianBlur(np.random.default_rng(3).standard_normal((DH,DW)).astype(F),(0,0),1.3)*2.2
    return np.stack([z*104,z*124,z*142],-1)+n[...,None]
def duvar(t,s):
    """halılar bir duvarda, kamera ortadaki halıdan geriye açılır"""
    L=s['duvar']; u=(t-s['t0'])/(s['t1']-s['t0']); e=.35*u+.65*cik(u); D=duvarzemin(); o=1.12*(.5/1.12)**e; X=1200; Y=2140-200*(1-e)
    vx,vy=W/o,H/o; x0=min(max(0,X-vx/2),DW-vx); y0=min(max(0,Y-vy/2),DH-vy); y=cv2.warpAffine(D,np.float32([[o,0,-x0*o],[0,o,-y0*o]]),(W,H),flags=cv2.INTER_AREA if o<.7 else cv2.INTER_LINEAR)
    for j,kod in enumerate(L):
        k,a=hali52(kod,740,560); yerlestir(y,k,a,(440+760*(j%3)-x0)*o,(460+840*(j//3)-y0)*o,o,golge=.5)
    return np.clip(y,0,255).astype(np.uint8)
def ham(s,t):
    if 'foto' in s: return fotokare(s,t)
    if 'duvar' in s: return duvar(t,s)
    y=Z.sahne(s,t)
    return serit52(y,t,s) if 'serit' in s else y
def ciz(t):
    i=max(j for j,s in enumerate(SAHNE) if t>=s['t0']-1e-6); s=SAHNE[i]; y=ham(s,t); g=s.get('gec',0)
    if g and i and t<s['t0']+g: q=yum((t-s['t0']+1/FPS)/g); y=cv2.addWeighted(ham(SAHNE[i-1],t),1-q,y,q,0)
    if 'kart' in s: y=kapanis(y,t,s)
    elif 'ekranlar' in s: y=uygulama(y,t,s)
    elif s.get('k')!='cRONO':
        gz=max([0.3]+[min(1,(t-a)/.4,(b-t)/.3) for _,a,b,_ in YAZI if a<=t<b]); y=(y*(1-(ALT2 if 'foto' in s or s['t0']<1 else Z._alt)*gz)*(1-Z._ust*.6)).astype(np.uint8)
    for yy,a,b,sat in YAZI:
        if a<=t<b: y=bas(y,yy,a,b,t,sat)
    if t<.5: y=cv2.convertScaleAbs(y,alpha=kol((t+.034)/.5))
    if t>119.3: y=cv2.convertScaleAbs(y,alpha=kol((120-t)/.7))
    return y
def parca(a):
    i0,i1=a; f=f'_p_{i0:05d}.mp4'
    if os.path.exists(f): return f
    son,f=f,'_y'+f
    p=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-c:v','libx264','-preset','medium','-crf','14','-pix_fmt','yuv420p','-vf','scale=out_color_matrix=bt709','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-g','30','-threads','1',f],stdin=subprocess.PIPE)
    for i in range(i0,i1): p.stdin.write(ciz(i/FPS).tobytes())
    p.stdin.close(); p.wait(); os.replace(f,son); return son
if __name__=='__main__':
    if sys.argv[1:2]==['--kare']:
        with Pool(4) as h: r=h.map(ciz,[float(x) for x in sys.argv[2].split(',')],chunksize=2)
        r=[cv2.resize(x,(270,480),interpolation=cv2.INTER_AREA) for x in r]; n=8; r+=[r[0]*0]*(-len(r)%n); cv2.imwrite(sys.argv[3],np.vstack([np.hstack(r[i:i+n]) for i in range(0,len(r),n)]),[1,88]); sys.exit()
    a,b,c=(int(float(sys.argv[2])*FPS),int(float(sys.argv[3])*FPS),sys.argv[4]) if sys.argv[1:2]==['--bolum'] else (0,120*FPS,'v52_sessiz.mp4')
    with Pool(4,maxtasksperchild=2) as h: L=h.map(parca,[(i,min(b,i+60)) for i in range(a,b,60)],chunksize=1)
    ls=c+'.txt'; open(ls,'w').write(''.join(f"file '{f}'\n" for f in L)); subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-f','concat','-i',ls,'-c','copy',c],check=True)
    print(c,b-a)
