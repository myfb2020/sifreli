import cv2, numpy as np, pathlib
from PIL import Image, ImageDraw, ImageFont
D=pathlib.Path(__file__).parent/'kartela'
F=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",22)
def lab(a): return cv2.cvtColor(a,cv2.COLOR_BGR2LAB).astype(np.float32)
satirlar=[]
for ad,baslik in [('krem_keten','Rono RN03 Krem/bej'),('kahve_keten','Rono RN06 Koyu kahve'),('pelus_krem','Krem peluş')]:
    o=cv2.imread(str(D/f'{ad}.jpg')); y=cv2.imread(str(D/f'{ad}_yeni.png'))
    L=lab(y)
    # ışık farkını sil (büyük bulanıklık ile böl)
    b=cv2.GaussianBlur(L[:,:,0],(0,0),y.shape[1]/6); L[:,:,0]=L[:,:,0]/np.maximum(b,1)*b.mean()
    # renk: kartela ortalaması + saçılımı
    Lo=lab(o)
    for c in range(3):
        L[:,:,c]=(L[:,:,c]-L[:,:,c].mean())/(L[:,:,c].std()+1e-6)*Lo[:,:,c].std()+Lo[:,:,c].mean()
    z=cv2.cvtColor(np.clip(L,0,255).astype(np.uint8),cv2.COLOR_LAB2BGR)
    z=cv2.resize(z,(1200,1200),interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(D/f'{ad}_duz.jpg'),z,[cv2.IMWRITE_JPEG_QUALITY,92])
    de=float(np.linalg.norm(lab(z).reshape(-1,3).mean(0)-Lo.reshape(-1,3).mean(0)))
    print(ad,'renk farkı dE',round(de,2))
    # sayfa: eski tek | yeni tek | eski 2x2 | yeni 2x2 (aynı fiziksel boyut)
    S=420
    def karo(p,n): im=Image.open(p).convert('RGB').resize((S//n,S//n),Image.LANCZOS); T=Image.new('RGB',(S,S))
    def karo(p,n):
        im=Image.open(p).convert('RGB').resize((S//n,S//n),Image.LANCZOS); T=Image.new('RGB',(S//n*n,S//n*n))
        for i in range(n):
            for j in range(n): T.paste(im,(i*(S//n),j*(S//n)))
        return T
    parca=[(karo(D/f'{ad}.jpg',1),'Şimdiki'),(karo(D/f'{ad}_duz.jpg',1),'Yeni'),(karo(D/f'{ad}.jpg',2),'Şimdiki · 2×2 döşeme'),(karo(D/f'{ad}_duz.jpg',2),'Yeni · 2×2 döşeme')]
    R=Image.new('RGB',(4*S+50,S+70),'white'); d=ImageDraw.Draw(R); d.text((10,6),baslik,fill='black',font=F)
    for i,(p,t) in enumerate(parca): R.paste(p,(10+i*(S+10),60)); d.text((10+i*(S+10),36),t,fill=(90,90,90),font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",16))
    satirlar.append(R)
T=Image.new('RGB',(satirlar[0].width,sum(r.height for r in satirlar)),'white'); yy=0
for r in satirlar: T.paste(r,(0,yy)); yy+=r.height
T.save(D/'kartela_once_sonra.jpg',quality=88)
