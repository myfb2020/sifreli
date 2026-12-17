import sys, numpy as np
from PIL import Image, ImageFilter
Image.MAX_IMAGE_PIXELS=None
K='/tmp/claude-0/s/390887117506/scratchpad/kartela_kar'
sys.path.insert(0,'/home/user/sifreli/is_belgeleri/drive_2026-12-15/betikler')
def lin(a): a=a/255.0; return np.where(a<=0.04045,a/12.92,((a+0.055)/1.055)**2.4)
def srgb(a): a=np.clip(a,0,1); return np.where(a<=0.0031308,a*12.92,1.055*a**(1/2.4)-0.055)*255
M=np.array([[0.4124,0.3576,0.1805],[0.2126,0.7152,0.0722],[0.0193,0.1192,0.9505]])
W=np.array([0.95047,1,1.08883])
def f(t): return np.where(t>0.008856,np.cbrt(t),7.787*t+16/116)
def fi(t): return np.where(t>0.206893,t**3,(t-16/116)/7.787)
def lab(rgb):
    x=lin(rgb)@M.T/W; fx,fy,fz=f(x[...,0]),f(x[...,1]),f(x[...,2])
    return np.stack([116*fy-16,500*(fx-fy),200*(fy-fz)],-1)
def rgb(L):
    fy=(L[...,0]+16)/116; fx=fy+L[...,1]/500; fz=fy-L[...,2]/200
    x=np.stack([fi(fx),fi(fy),fi(fz)],-1)*W
    return srgb(x@np.linalg.inv(M).T)
def duzle(a):
    l=lin(a); Lm=l@np.array([.2126,.7152,.0722]); h,w=Lm.shape; k=32
    kk=Lm[:h//k*k,:w//k*k].reshape(h//k,k,w//k,k).mean((1,3))
    yy,xx=np.mgrid[0:kk.shape[0],0:kk.shape[1]]; yy=yy/kk.shape[0]-.5; xx=xx/kk.shape[1]-.5
    A=np.stack([np.ones_like(xx),xx,yy,xx*xx,yy*yy,xx*yy],-1).reshape(-1,6)
    c,*_=np.linalg.lstsq(A,np.log(np.maximum(kk,1e-4)).ravel(),rcond=None)
    Y,X=np.mgrid[0:h,0:w].astype(np.float32); Y=Y/h-.5; X=X/w-.5
    s=np.exp(c[1]*X+c[2]*Y+c[3]*X*X+c[4]*Y*Y+c[5]*X*Y)
    return srgb(l/s[...,None])
CW,CH=960,466
def kart(ad, cm_gen, pxcm, hedef=None, renk_oran=1.0, parilti=0.0, merkez=(.5,.5)):
    im=Image.open(f'{K}/asil/{ad}.png').convert('RGB'); w,h=im.size
    kw=min(w,round(cm_gen*pxcm)); kh=round(kw*CH/CW)
    if kh>h: kh=h; kw=round(kh*CW/CH)
    x0=int(min(max(merkez[0]*w-kw/2,0),w-kw)); y0=int(min(max(merkez[1]*h-kh/2,0),h-kh))
    # ışık düzeltmesini geniş alanda yap, sonra kes
    a=np.asarray(im,dtype=np.float32)
    b=a[max(0,y0-kh//2):y0+kh+kh//2, max(0,x0-kw//2):x0+kw+kw//2]
    oy=y0-max(0,y0-kh//2); ox=x0-max(0,x0-kw//2)
    sm=Image.fromarray(np.clip(b,0,255).astype('uint8')); fs=max(1,b.shape[1]//1500)
    d=duzle(np.asarray(sm.resize((b.shape[1]//fs,b.shape[0]//fs)),dtype=np.float32))
    oran=np.asarray(Image.fromarray(np.clip(d,0,255).astype('uint8')).resize((b.shape[1],b.shape[0]),Image.BILINEAR),dtype=np.float32)
    kucuk=np.asarray(sm.resize((b.shape[1]//fs,b.shape[0]//fs)).resize((b.shape[1],b.shape[0]),Image.BILINEAR),dtype=np.float32)
    b=b*np.clip(lin(oran)/np.maximum(lin(kucuk),1e-4),0.3,3)**(1/2.2)
    c=b[oy:oy+kh, ox:ox+kw]
    out=Image.fromarray(np.clip(c,0,255).astype('uint8'))
    # parıltı: küçültmede kaybolmasın diye parlak noktaların yerel en büyüğü korunur
    kc=np.asarray(out.resize((CW,CH),Image.LANCZOS),dtype=np.float32)
    if parilti:
        Lf=np.asarray(out.convert('L'),dtype=np.float32)
        tepe=Lf-np.asarray(out.convert('L').filter(ImageFilter.GaussianBlur(6)),dtype=np.float32)
        tepe=np.clip(tepe-np.percentile(tepe,99.3),0,None)
        tp=Image.fromarray(np.clip(tepe*4,0,255).astype('uint8')).filter(ImageFilter.MaxFilter(3)).resize((CW,CH),Image.BOX)
        t=np.asarray(tp,dtype=np.float32)[...,None]/255
        kc=kc+(255-kc)*np.clip(t*parilti,0,0.9)
    if hedef is not None:
        L=lab(kc); m=L.reshape(-1,3).mean(0); h_=np.array(hedef)
        L=L+(h_-m)*renk_oran
        kc=rgb(L)
    out=Image.fromarray(np.clip(kc,0,255).astype('uint8')).filter(ImageFilter.UnsharpMask(1.2,40,2))
    return out
if __name__=='__main__':
    simdi=lambda k: lab(np.asarray(Image.open(f'{K}/simdi/{k}.jpg').convert('RGB'),dtype=np.float32)).reshape(-1,3).mean(0)
    RONO={'RN01':'DSCF1461','RN02':'DSCF1493','RN03':'DSCF1472','RN04':'DSCF1478','RN05':'DSCF1466','RN06':'DSCF1487','RN07':'DSCF1483'}
    for k,ad in RONO.items():
        kart(ad,7.5,256,hedef=simdi(k),renk_oran=1.0,parilti=1.6).save(f'{K}/oneri/{k}.jpg',quality=88)
        kart(ad,7.5,256,parilti=1.6).save(f'{K}/oneri/{k}_ham.jpg',quality=88)
        print(k)
    BI={'BN01':('Deneme_1',None),'BN02':('DSCF1516',256),'BN03':('DSCF1829',130),'BN04':('DSCF2177',130),'BN05':('DSCF1523',190),'BN03b':('DSCF2370',72)}
    for k,(ad,px) in BI.items():
        im=Image.open(f'{K}/asil/{ad}.png'); w=im.size[0]
        pxcm=px or w/40
        kart(ad,40,pxcm,parilti=0.6).save(f'{K}/oneri/{k}.jpg',quality=88); print(k)
