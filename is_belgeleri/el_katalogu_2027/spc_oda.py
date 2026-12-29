"""Yuvarlak SPC, tanitim_video/oda.jpg zemininde GERÇEK daire olarak. python spc_oda.py KOD [CIKTI]
Perspektif parke çizgilerinden ölçüldü (81 çizginin 80'i aynı noktada): kaçış noktaları V1 (tahta boyu), V2 (tahta eni), odak F."""
import json, sys, cv2, numpy as np
from yerlestir import KOK
V1, V2, F = (1501, -99), (-10082, -99), 2820  # V2 ufku yatay tutar (ölçülen eğim 0,8° yok sayıldı: elips simetrik)
MERKEZ, YARI_EN, UST = (925, 945), 508, 203  # UST = kesimin üst kenarı (geniş kesim: sehpa, koltuk, pencere görünür); halının ortası (px) ve görünen yarı genişliği
def parcali(kod):
    """SPC'nin tabanı YOK (kullanıcı 2026-12-29): yalnız yuvarlaklar + aralarındaki koyu bağlantı parçaları; boşluktan yer görünür.
    Yuvarlaklar spc_daireler_<no>.json (fotoğraf pikseli: x, y, yarıçap)"""
    im=cv2.imdecode(np.fromfile(KOK/f"katalog_tohum/model/{kod}.jpg",np.uint8),1); D=np.array(json.load(open(f"spc_daireler_{kod[4:]}.json"))); s=3; h,w=im.shape[:2]
    a=np.zeros((h*s,w*s),np.uint8)
    for x,y,r in D: cv2.circle(a,(round((x+.5)*s*16),round((y+.5)*s*16)),round((r-1.8)*s*16),255,-1,cv2.LINE_AA,4)
    a=cv2.resize(a,(w,h),interpolation=cv2.INTER_AREA); g=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY).astype(np.float32)
    ic=np.zeros((h,w),np.uint8); cv2.fillPoly(ic,[cv2.convexHull(np.int32(D[:,:2]))],1); ic=cv2.dilate(ic,np.ones((35,35),np.uint8))
    k=((g<120)&(ic>0)).astype(np.uint8); k=cv2.morphologyEx(k,cv2.MORPH_OPEN,np.ones((5,5),np.uint8)); a=np.maximum(a,(cv2.GaussianBlur(k.astype(np.float32),(0,0),.8)*255).astype(np.uint8))
    c=(D[:,:2]-D[:,2:]).min(0),(D[:,:2]+D[:,2:]).max(0); x0,y0=np.int32(c[0]); x1,y1=np.int32(c[1])+1; return im[y0:y1,x0:x1],a[y0:y1,x0:x1]
im=cv2.imdecode(np.fromfile('../tanitim_video/oda.jpg',np.uint8),1); h,w=im.shape[:2]; R,A=parcali(sys.argv[1]); H,W=R.shape[:2]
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
a=kc(A)/255; g=kc(cv2.merge([(R[...,i]*(A/255.)).astype(np.float32) for i in range(3)]))/np.maximum(a,1e-3)[...,None]  # kenarda beyaz taban sızmasın
le=np.zeros((h,w),np.uint8); cv2.fillPoly(le,[np.int32([[262,1035],[300,1012],[336,1005],[336,1022],[300,1040],[262,1050]])],255); im=cv2.inpaint(im,le,7,cv2.INPAINT_TELEA)  # koltuk altındaki açık leke
f=im.astype(np.float32); L=cv2.GaussianBlur(cv2.cvtColor(im,cv2.COLOR_BGR2GRAY).astype(np.float32),(0,0),45); z=np.median(L[a>.5]); I=np.clip(L/z,.75,1.12)**.8
g*=I[...,None]*np.float32([.93,.98,1.02])*.9
ge=cv2.GaussianBlur(np.roll(a,9,0),(0,0),11); f*=(1-.30*ge*(1-a))[...,None]; f*=(1-.40*cv2.GaussianBlur(np.roll(a,3,0),(0,0),2.2)*(1-a))[...,None]; o=f*(1-a[...,None])+g*a[...,None]
al=np.clip(a-np.roll(a,-5,0),0,1); o*=(1-.35*cv2.GaussianBlur(al,(0,0),1.3))[...,None]
e=dis(r); print(sys.argv[1],"elips",np.ptp(e,0).round(),"oran",round(float(np.ptp(e[:,1])/np.ptp(e[:,0])),2),"y",e[:,1].min().round(),e[:,1].max().round())
cv2.imencode('.jpg',o.clip(0,255).astype(np.uint8)[UST:UST+1030,120:],[1,94])[1].tofile(sys.argv[2] if len(sys.argv)>2 else 'sahne/spc.jpg')
