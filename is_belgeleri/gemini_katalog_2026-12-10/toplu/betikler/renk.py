import cv2, numpy as np, sys, pathlib
D=pathlib.Path(__file__).parent
def duzelt(ad):
    kod=ad.split('_')[0]
    o=cv2.imread(str(D/'giris'/f'{kod}.jpg')); n=cv2.imread(str(D/'hizali'/f'{ad}.jpg'))
    o=cv2.resize(o,(n.shape[1],n.shape[0]),interpolation=cv2.INTER_CUBIC)
    lo=cv2.cvtColor(o,cv2.COLOR_BGR2LAB).astype(np.float32); ln=cv2.cvtColor(n,cv2.COLOR_BGR2LAB).astype(np.float32)
    s=n.shape[1]/1600*14
    for c in (1,2):
        f=cv2.GaussianBlur(lo[:,:,c],(0,0),s)-cv2.GaussianBlur(ln[:,:,c],(0,0),s)
        ln[:,:,c]+=np.clip(f,-14,14)
    # parlaklık: yalnız büyük ölçekte ve sınırlı (ışık düzensizliği geri gelmesin)
    f=cv2.GaussianBlur(lo[:,:,0],(0,0),s*3)-cv2.GaussianBlur(ln[:,:,0],(0,0),s*3)
    ln[:,:,0]+=np.clip(f*0.5,-10,10)
    r=cv2.cvtColor(np.clip(ln,0,255).astype(np.uint8),cv2.COLOR_LAB2BGR)
    cv2.imwrite(str(D/'duzelt'/f'{ad}.jpg'),r,[cv2.IMWRITE_JPEG_QUALITY,93])
for a in sys.argv[1].split(','): duzelt(a)
