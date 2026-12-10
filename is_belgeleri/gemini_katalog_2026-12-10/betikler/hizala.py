import cv2, numpy as np, sys, json, pathlib
D=pathlib.Path(__file__).parent
HEDEF_EN=1600
def hizala(kod, ek=""):
    o=cv2.imread(str(D/'giris'/f'{kod}.jpg')); g=cv2.imread(str(D/'cikis'/f'{kod}{ek}.png'))
    S=HEDEF_EN/o.shape[1]; W,H=HEDEF_EN, round(o.shape[0]*S)
    ob=cv2.resize(o,(W,H),interpolation=cv2.INTER_CUBIC)
    sift=cv2.SIFT_create(8000)
    k1,d1=sift.detectAndCompute(cv2.cvtColor(ob,cv2.COLOR_BGR2GRAY),None)
    k2,d2=sift.detectAndCompute(cv2.cvtColor(g,cv2.COLOR_BGR2GRAY),None)
    m=cv2.BFMatcher().knnMatch(d2,d1,k=2)
    iyi=[a for a,b in m if a.distance<0.75*b.distance]
    p2=np.float32([k2[a.queryIdx].pt for a in iyi]); p1=np.float32([k1[a.trainIdx].pt for a in iyi])
    Hm,mask=cv2.findHomography(p2,p1,cv2.RANSAC,6.0)
    ic=int(mask.sum())
    w=cv2.warpPerspective(g,Hm,(W,H),flags=cv2.INTER_CUBIC,borderValue=(255,255,255))
    # artık kayma: küçük ölçekte optik akış
    k=0.5
    a=cv2.cvtColor(cv2.resize(ob,None,fx=k,fy=k),cv2.COLOR_BGR2GRAY); b=cv2.cvtColor(cv2.resize(w,None,fx=k,fy=k),cv2.COLOR_BGR2GRAY)
    f=cv2.calcOpticalFlowFarneback(a,b,None,0.5,4,25,4,7,1.5,0)
    mag=np.linalg.norm(f,axis=2)/k  # hedef piksel
    cm=160/W   # yaklaşık: en 160 cm
    # renk farkı (Lab, bulanık)
    la=cv2.cvtColor(cv2.GaussianBlur(ob,(0,0),6),cv2.COLOR_BGR2LAB).astype(float); lb=cv2.cvtColor(cv2.GaussianBlur(w,(0,0),6),cv2.COLOR_BGR2LAB).astype(float)
    de=np.linalg.norm(la-lb,axis=2)
    sonuc=dict(kod=kod, eslesen=len(iyi), uyan=ic, kayma_ort_cm=round(float(np.median(mag))*cm,2), kayma_95_cm=round(float(np.percentile(mag,95))*cm,2),
               kayma_99_cm=round(float(np.percentile(mag,99))*cm,2), renk_dE_ort=round(float(np.median(de)),1), renk_dE_95=round(float(np.percentile(de,95)),1))
    cv2.imwrite(str(D/'hizali'/f'{kod}{ek}.jpg'),w,[cv2.IMWRITE_JPEG_QUALITY,93])
    # kayma ısı haritası
    hm=np.clip(cv2.resize(mag,(W,H))*cm/2.0,0,1)  # 2 cm = tam kırmızı
    renk=cv2.applyColorMap((hm*255).astype(np.uint8),cv2.COLORMAP_JET)
    gri=cv2.cvtColor(cv2.cvtColor(ob,cv2.COLOR_BGR2GRAY),cv2.COLOR_GRAY2BGR)
    cv2.imwrite(str(D/'hizali'/f'{kod}{ek}_kayma.jpg'),cv2.addWeighted(gri,0.5,renk,0.5,0),[cv2.IMWRITE_JPEG_QUALITY,85])
    return sonuc
if __name__=='__main__':
    ek=sys.argv[2] if len(sys.argv)>2 else ""
    for kod in sys.argv[1].split(','): print(json.dumps(hizala(kod,ek)))
