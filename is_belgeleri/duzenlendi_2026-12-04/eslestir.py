import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageStat
D, U = sys.argv[1], sys.argv[2]
ES = [('RN01 Gri/vizon','acik_gri_keten','DSCF1461'),('RN02 Koyu gri/gümüş','gri_keten','DSCF1493'),('RN03 Krem/bej','krem_keten','DSCF1472'),
      ('RN04 Antrasit/siyah','antrasit_keten','DSCF1478'),('RN05 Vizon/sütlü kahve','vizon_keten','DSCF1466'),('RN06 Koyu kahve','kahve_keten','DSCF1487'),
      ('RN07 Ekru/beyaz','beyaz_keten','DSCF1483'),
      ('Altın','altin','DSCF1537'),('Gümüş','gumus','DSCF1545'),('Gümüş sim','gumus_sim','DSCF1576'),('Peluş siyah','pelus_siyah','DSCF1529'),('Peluş beyaz','pelus_beyaz','DSCF1551'),
      ('BN04 (Deneme_1?)','bienca_bn04','Deneme_1')]
def kare(im, T):
    w,h = im.size; m=min(w,h); return im.crop(((w-m)//2,(h-m)//2,(w+m)//2,(h+m)//2)).resize((T,T), Image.LANCZOS)
def aktar(kaynak, hedef):  # renk ortalama/sapma aktarımı (RGB), doku kaynaktan
    a = np.asarray(kaynak, float); b = np.asarray(hedef, float)
    for c in range(3):
        a[...,c] = (a[...,c]-a[...,c].mean())/(a[...,c].std()+1e-6)*b[...,c].std()+b[...,c].mean()
    return Image.fromarray(np.clip(a,0,255).astype('uint8'))
T=300; fnt=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',16)
s=Image.new('RGB',(T*3+20, len(ES)*(T+28)),'white'); d=ImageDraw.Draw(s)
for i,(ad,dok,yeni) in enumerate(ES):
    y=i*(T+28)
    dk=Image.open(f'{U}/tasarim_varlik/doku/{dok}.jpg').convert('RGB')
    yn=Image.open(f'{D}/kucuk/{yeni}.jpg').convert('RGB')
    s.paste(kare(dk,T),(0,y)); s.paste(kare(yn,T),(T+10,y)); s.paste(aktar(kare(yn,T),kare(dk,T)),(2*T+20,y))
    d.text((0,y+T+4), f'{ad} · şimdiki', fill='black', font=fnt); d.text((T+10,y+T+4), f'{yeni} (düzenlenmiş)', fill='black', font=fnt)
    d.text((2*T+20,y+T+4), 'yeni doku + kartela rengi', fill='black', font=fnt)
s.save(f'{D}/eslesme.jpg', quality=85)
