import cv2, numpy as np, sys, json, pathlib
D=pathlib.Path(__file__).parent
HEDEF_EN=1600
def kutu(im):
    hsv=cv2.cvtColor(im,cv2.COLOR_BGR2HSV)
    m=((im.min(axis=2)<225)|(hsv[:,:,1]>40)).astype(np.uint8)*255
    m=cv2.morphologyEx(m,cv2.MORPH_CLOSE,np.ones((15,15),np.uint8))
    n,l,st,_=cv2.connectedComponentsWithStats(m)
    i=1+np.argmax(st[1:,cv2.CC_STAT_AREA]); x,y,w,h=st[i,:4]; return x,y,w,h
def artik(ob,w):
    k=0.5
    a=cv2.cvtColor(cv2.resize(ob,None,fx=k,fy=k),cv2.COLOR_BGR2GRAY); b=cv2.cvtColor(cv2.resize(w,None,fx=k,fy=k),cv2.COLOR_BGR2GRAY)
    f=cv2.calcOpticalFlowFarneback(a,b,None,0.5,4,25,4,7,1.5,0); return np.linalg.norm(f,axis=2)/k
def sift_H(ob,g):
    sift=cv2.SIFT_create(8000)
    k1,d1=sift.detectAndCompute(cv2.cvtColor(ob,cv2.COLOR_BGR2GRAY),None); k2,d2=sift.detectAndCompute(cv2.cvtColor(g,cv2.COLOR_BGR2GRAY),None)
    if d1 is None or d2 is None: return None
    m=cv2.BFMatcher().knnMatch(d2,d1,k=2); iyi=[a for a,b in m if a.distance<0.75*b.distance]
    if len(iyi)<12: return None
    p2=np.float32([k2[a.queryIdx].pt for a in iyi]); p1=np.float32([k1[a.trainIdx].pt for a in iyi])
    H,_=cv2.findHomography(p2,p1,cv2.RANSAC,6.0); return H
def kutu_H(ob,g,W,H):
    x,y,w,h=kutu(g)
    S=np.array([[W/w,0,-x*W/w],[0,H/h,-y*H/h],[0,0,1]],np.float64)
    # ECC ile ince ayar (küçük ölçekte)
    k=0.25
    a=cv2.GaussianBlur(cv2.cvtColor(cv2.resize(ob,None,fx=k,fy=k),cv2.COLOR_BGR2GRAY),(0,0),2).astype(np.float32)
    gw=cv2.warpPerspective(g,S,(W,H),flags=cv2.INTER_AREA,borderValue=(255,255,255))
    b=cv2.GaussianBlur(cv2.cvtColor(cv2.resize(gw,None,fx=k,fy=k),cv2.COLOR_BGR2GRAY),(0,0),2).astype(np.float32)
    M=np.eye(3,dtype=np.float32)
    try:
        _,M=cv2.findTransformECC(a,b,M,cv2.MOTION_HOMOGRAPHY,(cv2.TERM_CRITERIA_EPS|cv2.TERM_CRITERIA_COUNT,200,1e-6),None,5)
        Sk=np.diag([k,k,1]); Mi=np.linalg.inv(Sk)@M@Sk   # küçük ölçekteki M: a(x) ~ b(M x)
        return np.linalg.inv(Mi)@S
    except cv2.error:
        return S
def hizala(kod, ek=""):
    o=cv2.imread(str(D/'giris'/f'{kod}.jpg')); g=cv2.imread(str(D/'cikis'/f'{kod}{ek}.png'))
    W=HEDEF_EN; H=round(o.shape[0]*W/o.shape[1]); ob=cv2.resize(o,(W,H),interpolation=cv2.INTER_CUBIC)
    cm=160/W; aday={}
    for ad,Hm in (('sift',sift_H(ob,g)),('kutu',kutu_H(ob,g,W,H))):
        if Hm is None: continue
        w=cv2.warpPerspective(g,Hm,(W,H),flags=cv2.INTER_CUBIC,borderValue=(255,255,255)); mag=artik(ob,w)
        aday[ad]=(float(np.percentile(mag,95)),w,mag)
    ad=min(aday,key=lambda a:aday[a][0]); _,w,mag=aday[ad]
    la=cv2.cvtColor(cv2.GaussianBlur(ob,(0,0),6),cv2.COLOR_BGR2LAB).astype(float); lb=cv2.cvtColor(cv2.GaussianBlur(w,(0,0),6),cv2.COLOR_BGR2LAB).astype(float)
    de=np.linalg.norm(la-lb,axis=2)
    cv2.imwrite(str(D/'hizali'/f'{kod}{ek}.jpg'),w,[cv2.IMWRITE_JPEG_QUALITY,93])
    hm=np.clip(cv2.resize(mag,(W,H))*cm/2.0,0,1); renk=cv2.applyColorMap((hm*255).astype(np.uint8),cv2.COLORMAP_JET)
    gri=cv2.cvtColor(cv2.cvtColor(ob,cv2.COLOR_BGR2GRAY),cv2.COLOR_GRAY2BGR)
    cv2.imwrite(str(D/'hizali'/f'{kod}{ek}_kayma.jpg'),cv2.addWeighted(gri,0.5,renk,0.5,0),[cv2.IMWRITE_JPEG_QUALITY,85])
    return dict(kod=kod+ek,yontem=ad,diger={a:round(v[0]*cm,2) for a,v in aday.items()},kayma_ort_cm=round(float(np.median(mag))*cm,2),kayma_95_cm=round(float(np.percentile(mag,95))*cm,2),
                kayma_99_cm=round(float(np.percentile(mag,99))*cm,2),renk_dE_ort=round(float(np.median(de)),1),renk_dE_95=round(float(np.percentile(de,95)),1))
if __name__=='__main__':
    ek=sys.argv[2] if len(sys.argv)>2 else ""
    for kod in sys.argv[1].split(','):
        try: print(json.dumps(hizala(kod,ek),ensure_ascii=False),flush=True)
        except Exception as e: print(json.dumps(dict(kod=kod,hata=str(e))),flush=True)
