import cv2,numpy as np
SIRA=[('A3',243),('B3',192),('C3',192),('D4',277)]
def anahtar(im):
    """yeşil perdeden kes: ön çarpılmış renk (float 0-1 alfa)"""
    f=im.astype(np.float32); b,g,r=f[...,0],f[...,1],f[...,2]
    d=g-np.maximum(r,b)
    k=(d>28).astype(np.uint8); k=cv2.erode(k,np.ones((9,9),np.uint8)).astype(np.float32)
    kk=k[::8,::8]; ff=f[::8,::8]
    w=cv2.GaussianBlur(kk,(0,0),14)+1e-4
    plaka=np.dstack([cv2.GaussianBlur(ff[...,c]*kk,(0,0),14)/w for c in range(3)])
    plaka=cv2.resize(plaka,(im.shape[1],im.shape[0]),interpolation=cv2.INTER_CUBIC)
    pd=np.maximum(plaka[...,1]-np.maximum(plaka[...,0],plaka[...,2]),18)
    q=d/pd
    a=1-np.clip((q-.10)/(.80-.10),0,1)
    # en büyük parça + içi dolu (kemer/gömlek delikleri)
    h=(a>.5).astype(np.uint8); n,l,s,_=cv2.connectedComponentsWithStats(h)
    if n>2:
        i=1+s[1:,4].argmax(); h=(l==i).astype(np.uint8)
    yak=cv2.dilate(h,np.ones((7,7),np.uint8)); a*=yak
    on=f-(1-a)[...,None]*plaka                 # perdenin payını çıkar
    on=np.clip(on,0,255*a[...,None])
    m=np.maximum(on[...,0],on[...,2]); on[...,1]=np.minimum(on[...,1],m*1.0+ (on[...,1]-m).clip(0)*.0) # yeşil yansıma
    ic=cv2.erode((a>.98).astype(np.uint8),np.ones((9,9),np.uint8))==0   # kenarda yeşil yansıma
    on[...,1]=np.where(ic,np.minimum(on[...,1],(on[...,0]+on[...,2])*.5),on[...,1])
    return on,a
