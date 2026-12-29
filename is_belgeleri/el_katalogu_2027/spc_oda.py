"""Yuvarlak SPC, tanitim_video/oda.jpg zemininde GERÇEK daire olarak. python spc_oda.py KOD [CIKTI]
Perspektif parke çizgilerinden ölçüldü (81 çizginin 80'i aynı noktada): kaçış noktaları V1 (tahta boyu), V2 (tahta eni), odak F."""
import sys, cv2, numpy as np
from yerlestir import hali
V1, V2, F = (1501, -99), (-10082, -99), 2820  # V2 ufku yatay tutar (ölçülen eğim 0,8° yok sayıldı: elips simetrik)
MERKEZ, YARI_EN, UST = (925, 935), 520, 185  # UST = kesimin üst kenarı (geniş kesim: sehpa, koltuk, pencere görünür); halının ortası (px) ve görünen yarı genişliği
im=cv2.imdecode(np.fromfile('../tanitim_video/oda.jpg',np.uint8),1); h,w=im.shape[:2]; R,A,_=hali(sys.argv[1]); H,W=R.shape[:2]
K=np.array([[F,0,w/2],[0,F,h/2],[0,0,1.]]); Ki=np.linalg.inv(K); b=lambda v:v/np.linalg.norm(v)
d1=b(Ki@[*V1,1]); d2=b(Ki@[*V2,1]); n=b(np.cross(d1,d2)); n*=np.sign(n[1])            # yerin normali
KAY=MERKEZ[0]-w/2; P=Ki@[w/2,MERKEZ[1],1]; P/=P@n                                                           # yerdeki merkez (kamera yüksekliği 1)
x=b(np.array([1.,0,0])-n*n[0]); y=np.cross(n,x); y*=np.sign(-(K@(P+.01*y))[1]/(K@(P+.01*y))[2]+MERKEZ[1]) # x: sağa, y: ileri
def dis(r):
    t=np.linspace(0,2*np.pi,400); q=(K@(P+r*(np.cos(t)[:,None]*x+np.sin(t)[:,None]*y)).T); return (q[:2]/q[2]).T
r=1.
for _ in range(20): r*=YARI_EN/(np.ptp(dis(r)[:,0])/2)
q=[K@(P+r*(sx*x+sy*y)) for sx,sy in ((-1,1),(1,1),(1,-1),(-1,-1))]; q=np.float32([v[:2]/v[2]+[KAY,0] for v in q])  # ortada hesaplanıp kaydırılır: elips tam simetrik
M=cv2.getPerspectiveTransform(np.float32([[0,0],[W,0],[W,H],[0,H]]),q); ss=2; M=np.diag([ss,ss,1.])@M
kc=lambda z:cv2.resize(cv2.warpPerspective(z,M,(w*ss,h*ss)),(w,h),interpolation=cv2.INTER_AREA).astype(np.float32)
g=kc(R); a=kc(A)/255
le=np.zeros((h,w),np.uint8); cv2.fillPoly(le,[np.int32([[262,1035],[300,1012],[336,1005],[336,1022],[300,1040],[262,1050]])],255); im=cv2.inpaint(im,le,7,cv2.INPAINT_TELEA)  # koltuk altındaki açık leke
f=im.astype(np.float32); L=cv2.GaussianBlur(cv2.cvtColor(im,cv2.COLOR_BGR2GRAY).astype(np.float32),(0,0),45); z=np.median(L[a>.5]); I=np.clip(L/z,.75,1.12)**.8
g*=I[...,None]*np.float32([.93,.98,1.02])*.9
ge=cv2.GaussianBlur(np.roll(a,9,0),(0,0),11); f*=(1-.38*ge*(1-a))[...,None]; o=f*(1-a[...,None])+g*a[...,None]
al=np.clip(a-np.roll(a,-5,0),0,1); o*=(1-.35*cv2.GaussianBlur(al,(0,0),1.3))[...,None]
e=dis(r); print(sys.argv[1],"elips",np.ptp(e,0).round(),"oran",round(float(np.ptp(e[:,1])/np.ptp(e[:,0])),2),"y",e[:,1].min().round(),e[:,1].max().round())
cv2.imencode('.jpg',o.clip(0,255).astype(np.uint8)[UST:UST+1109],[1,94])[1].tofile(sys.argv[2] if len(sys.argv)>2 else 'sahne/spc.jpg')
