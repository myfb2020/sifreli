import cv2,numpy as np,sys,subprocess
from ortak import *
v=sys.argv[1]; sys.argv=[sys.argv[0],v,'0']+sys.argv[2:]
T19=v=='bayi_tanitim'
N=916 if T19 else 917
_I={}
import glob
for _p in glob.glob(f'ince_{v}_*.npz'):
    _z=np.load(_p)
    for _k in _z.files: _I[int(_k)]=_z[_k]
_E=lambda r:cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(r,r))
def _tek(n):
    m=np.zeros((1920,1080),np.uint8); x0,y0,x1,y1=(330,500,1080,1920) if T19 and n<50 else ((540,840,1080,1920) if T19 else (360,700,1080,1920))
    m[y0:y1,x0:x1]=(cv2.resize(_I[n],(x1-x0,y1-y0),interpolation=cv2.INTER_LINEAR)>50); return m
_uz=np.zeros((1920,1080),np.uint8)
for _n in range(60,430 if T19 else 900,20): _uz|=_tek(_n)
_uz=cv2.dilate(_uz,_E(25))
def maske(n):
    m=np.zeros((1920,1080),np.uint8)
    for q in ((n,) if T19 and 25<=n<=55 else (n-2,n-1,n,n+1,n+2)):
        if q in _I and (q<50)==(n<50): m|=_tek(q)
    if n>=60 or not T19: m&=_uz
    return cv2.dilate(m,_E(71 if T19 and 32<=n<50 else 19))
ARA=[4,5,3 if T19 else 4]           # iki parça arasına eklenen geçiş karesi
KIR=[(1,4),(1,2),(1,1)]             # geçişte önceki parçanın sonundan / sonrakinin başından atlanan kare
def cizelge():
    L=[]
    for i,(k,n) in enumerate(SIRA):
        L+=[(k,j) for j in range(KIR[i-1][1] if i else 0,n-(KIR[i][0] if i<3 else 0))]
        if i<3:
            z=ARA[i]+sum(KIR[i]); L+=[('g',i,(q+1)/(z+1)) for q in range(z)]
    return L
C=cizelge(); assert len(C)==N,len(C)
_c={}
def kare(k,j):
    c,p=_c.get(k,(None,-9))
    if c is None: c=cv2.VideoCapture(k+'.mp4'); p=0
    if p!=j: c.set(cv2.CAP_PROP_POS_FRAMES,j)
    ok,im=c.read(); assert ok,(k,j); _c[k]=(c,j+1)
    return im
def rgba(k,j):
    on,a=anahtar(kare(k,j)); a=cv2.GaussianBlur(a,(0,0),.8); a2=np.clip((a-.30)/.66,0,1)
    return hiza(k,np.dstack([on*(a2/np.maximum(a,1e-3)).clip(0,1)[...,None],a2*255]).astype(np.float32)).clip(0,255)
_g={}
def gecis(i,u):
    if i not in _g:
        P=rgba(SIRA[i][0],SIRA[i][1]-1-KIR[i][0]); Q=rgba(SIRA[i+1][0],KIR[i][1])
        gr=lambda X:cv2.resize(cv2.cvtColor((X[...,:3]+(255-X[...,3:])*.5).astype(np.uint8),cv2.COLOR_BGR2GRAY),None,fx=.25,fy=.25)
        d=cv2.DISOpticalFlow_create(2); d.setFinestScale(0); d.setGradientDescentIterations(60); d.setPatchSize(12); d.setPatchStride(3); d.setVariationalRefinementIterations(20); a,b=gr(P),gr(Q)
        up=lambda f:cv2.resize(f,(768,1344))*4
        _g[i]=(P,Q,up(d.calc(a,b,None)),up(d.calc(b,a,None)))
    u=u*u*(3-2*u); w1=min(max((u-(.4 if i==0 else .3))/(.2 if i==0 else .4),0),1); P,Q,pq,qp=_g[i]; y,x=np.mgrid[0:1344,0:768].astype(np.float32)
    w=lambda I,f,s:cv2.remap(I,x-f[...,0]*s,y-f[...,1]*s,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    return w(P,pq,u)*(1-w1)+w(Q,qp,1-u)*w1
def kisi(n):
    e=C[n]; return gecis(e[1],e[2]) if e[0]=='g' else rgba(*e)
def yer(t):
    if not T19: return 1.03,776.,742.
    x=min(max((t-1.31)/.56,0),1); u=x*x*(3-2*x)
    s=1.28+(1.0-1.28)*u; return s,768+(782-768)*u,574+(868-574)*u
BAS_Y,BAS_X=116,378
OLC=__import__('json').load(open('olcu.json'))   # parça: [baş üstü, orta, ölçek]
def hiza(k,im):
    b,x,s=OLC[k]; return cv2.warpAffine(im,np.float32([[s,0,BAS_X-s*x],[0,s,BAS_Y-s*b]]),(768,1344),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_CONSTANT)
def yay(im,bil,S=6):
    """bilinmeyeni komşudan yumuşakça doldur"""
    h,w=bil.shape; k=cv2.resize(bil.astype(np.float32),(w//S,h//S),interpolation=cv2.INTER_AREA); k=(k>.99).astype(np.float32)
    f=cv2.resize(im,(w//S,h//S),interpolation=cv2.INTER_AREA)*k[...,None]
    o=np.zeros_like(f); d=np.zeros_like(k)
    for sg in (1.2,2.5,5,10,20,40,80):
        kk=cv2.GaussianBlur(k,(0,0),sg); ff=cv2.GaussianBlur(f,(0,0),sg)/np.maximum(kk,1e-6)[...,None]
        y=(d==0)&(kk>.02); o[y]=ff[y]; d[y]=1
    o=o*(1-k[...,None])+f; oo=o.copy()
    for _ in range(40):
        oo=cv2.GaussianBlur(oo,(0,0),2); oo=oo*(1-k[...,None])+f
    return cv2.resize(oo,(w,h),interpolation=cv2.INTER_CUBIC)
Pl=np.load(f'plaka_{v}.npy'); gor=Pl[...,3]>0; plk=Pl[...,:3].copy()
if T19: B=(slice(505,1516),slice(0,574)); KY=(slice(1180,1500),slice(552,574),1170)
else: B=(slice(12,1240),slice(0,790)); KY=(slice(740,1010),slice(790,872),730)
bolge=np.zeros((1920,1080),bool); bolge[B]=True
# durağan zemin: panelin dışı
bil=~gor&~bolge
if T19: bil[480:1130]&=~(cv2.dilate(gor.astype(np.uint8),np.ones((9,9)))>0)[480:1130]
st=yay(plk,bil); zemin=np.where((gor|bolge)[...,None],st,plk)
if not T19: # panelin sağ kenarı düz iner
    zemin[KY[0],KY[1]]=np.where(gor[KY[0],KY[1]][...,None],plk[KY[2],KY[1]][None],zemin[KY[0],KY[1]])
if T19:                          # ekran belirirken/kaybolurken zeminde ekranın kenar çizgisi görünmesin
    _b2=bil.copy(); _b2[:]=~gor; _b2[480:1540,:612]=False; zeminB=np.where(_b2[...,None],zemin,yay(plk,_b2))
def tam(n,ham,isaret=False):
    t=n/25; m=maske(n)>0;
    if not T19 and n<30: m[1238:,407:]=True            # başta eski kişinin kolları açık: alt zemin bütünüyle temiz
    bg=ham.astype(np.float32); z=bolge.copy()
    salon=T19 and ham[700:900:8,600:640:4].std()>6 and t>3
    if salon: z[:]=False; z[505:1096,:1068]=True
    ek=np.clip((206-ham[640:720,534:574].mean())/183,0,1) if T19 else 1
    if T19 and ek<.3 and not (443<=n<649): z[:]=False
    ic=m&~z
    zemin=ZEM
    if T19:
        al=np.clip((206-ham[640:720,534:574].mean())/183,0,1)
        if al<.98 and not (443<=n<649): zemin=ZEM*al+zeminB*(1-al)
    fark=yay(bg-zemin,~m&~z,8)*1.0; dz=zemin+np.clip(fark,-60,60); 
    g=cv2.GaussianBlur(cv2.dilate(m.astype(np.uint8),_E(39)).astype(np.float32),(0,0),8); g=np.clip(g*1.03,0,1); g[z]=0; g[ic]=1
    bg=bg*(1-g[...,None])+dz*g[...,None]
    pm=m&z
    if pm.any():
        ys=np.where(z.any(1))[0]; xs=np.where(z.any(0))[0]; s=np.s_[ys[0]:ys[-1]+1,xs[0]:xs[-1]+1]
        q=pm[s]; b=bg[s]; d=yay(b,(~m&z)[s],4); kn=(~m&z)[s]; w=q.shape[1]; ix=np.arange(w)
        sol=np.maximum.accumulate(np.where(kn,ix,-1),1); sag=np.minimum.accumulate(np.where(kn,ix,9999)[:,::-1],1)[:,::-1]
        r=np.arange(q.shape[0])[:,None]; us=ix-sol; ug=sag-ix; yan=np.where((sol>=0)&((us<=ug)|(sag>=w)),np.maximum(sol-5,0),np.where(sag<w,np.minimum(sag+5,w-1),-1))
        y=cv2.medianBlur(b.clip(0,255).astype(np.uint8),31)[r,yan.clip(0)].astype(np.float32); var=(yan>=0)&(np.minimum(us,np.where(sag<w,ug,9999))<170)
        d=np.where(var[...,None],y,d); b[q]=d[q]
    if isaret: bg[m]=(255,0,255)
    ge=cv2.GaussianBlur(m.astype(np.float32),(0,0),4)      # yumuşak birleşme
    R=kisi(n); s,cx,top=yer(t)
    M=np.float32([[s,0,cx-BAS_X*s],[0,s,top-BAS_Y*s]])
    W=cv2.warpAffine(R,M,(1080,1920),flags=cv2.INTER_CUBIC if s<1 else cv2.INTER_LANCZOS4).clip(0,255)
    a=W[...,3:]/255
    g=cv2.GaussianBlur(cv2.resize(a[...,0],(270,480)),(0,0),7); g=cv2.warpAffine(g,np.float32([[1,0,-2],[0,1,4]]),(270,480),borderMode=cv2.BORDER_REPLICATE)
    g=cv2.resize(g,(1080,1920)); bg*=(1-(.22 if T19 else .15)*g)[...,None]
    on=W[...,:3]*(np.float32([1.05,1.06,1.07]) if T19 else np.float32([.93,.96,.99]))
    return (bg*(1-a)+np.minimum(on,255*a)).clip(0,255).astype(np.uint8)
ZEM=zemin
def kareler(a,b):
    p=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-i',f'../ham/{v}.mp4','-vf',f"select='between(n,{a},{b-1})',scale=in_color_matrix=bt709",'-fps_mode','passthrough','-frames:v',str(b-a),'-f','rawvideo','-pix_fmt','bgr24','-'],stdout=subprocess.PIPE)
    for _ in range(a,b):
        x=p.stdout.read(1080*1920*3); assert len(x)==1080*1920*3; yield np.frombuffer(x,np.uint8).reshape(1920,1080,3).copy()
    p.stdout.close(); p.wait()
if sys.argv[3]=='--gecis':
    o=[]
    for i in range(3):
        r=[]
        for n in [q for q,e in enumerate(C) if e[0]=='g' and e[1]==i]:
            R=kisi(n); r.append(cv2.resize((R[...,:3]+(255-R[...,3:])*.4)[60:1290],None,fx=.33,fy=.33,interpolation=3))
        while len(r)<9: r.append(np.zeros_like(r[0]))
        o.append(np.hstack(r[:9]))
    cv2.imwrite(sys.argv[4],np.vstack(o))
elif sys.argv[3]=='--kare':
    o=[]
    for n in map(int,sys.argv[4].split(',')):
        h=next(kareler(n,n+1)); o.append(tam(n,h,len(sys.argv)>6))
    cv2.imwrite(sys.argv[5],np.hstack(o))
else:
    a,b=int(sys.argv[3]),min(int(sys.argv[4]),N);     p=subprocess.Popen(f'ffmpeg -nostdin -v error -y -f rawvideo -pix_fmt bgr24 -s 1080x1920 -r 25 -i - -vf scale=out_color_matrix=bt709:out_range=tv -c:v libx264 -preset veryfast -crf 10 -pix_fmt yuv420p -colorspace bt709 -color_primaries bt709 -color_trc bt709 {sys.argv[5]}'.replace('-nostdin ','').split(),stdin=subprocess.PIPE)
    for n,h in enumerate(kareler(a,b),a):
        p.stdin.write(tam(n,h).tobytes())
    p.stdin.close(); assert p.wait()==0
