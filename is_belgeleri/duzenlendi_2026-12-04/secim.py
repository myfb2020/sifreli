import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
D, U, K = sys.argv[1:4]
def kare(im, T):
    w,h = im.size; m=min(w,h); return im.crop(((w-m)//2,(h-m)//2,(w+m)//2,(h+m)//2)).resize((T,T), Image.LANCZOS)
def aktar(a_im, b_im):
    a = np.asarray(a_im, float); b = np.asarray(b_im, float)
    for c in range(3): a[...,c] = (a[...,c]-a[...,c].mean())/(a[...,c].std()+1e-6)*b[...,c].std()+b[...,c].mean()
    return Image.fromarray(np.clip(a,0,255).astype('uint8'))
dok = lambda ad: Image.open(f'{U}/tasarim_varlik/doku/{ad}.jpg').convert('RGB')
yeni = lambda ad: Image.open(f'{D}/kucuk/{ad}.jpg').convert('RGB')
T=260
S = [  # (ad, kaynak türü, dosya, eski doku, açıklama)
 ('RN01 Gri/vizon','aktar','DSCF1461','acik_gri_keten','yeni doku + kartela rengi (işaretli)'),
 ('RN02 Koyu gri/gümüş','aktar','DSCF1493','gri_keten','işaret yok → yeni doku + kartela rengi?'),
 ('RN03 Krem/bej','aktar','DSCF1472','krem_keten','işaret yok → yeni doku + kartela rengi?'),
 ('RN04 Antrasit/siyah','aktar','DSCF1478','antrasit_keten','yeni doku + kartela rengi (işaretli)'),
 ('RN05 Vizon/sütlü kahve','aynen','DSCF1466','vizon_keten','düzenlenmiş foto aynen (işaretli)'),
 ('RN06 Koyu kahve','aktar','DSCF1487','kahve_keten','yeni doku + kartela rengi (işaretli)'),
 ('RN07 Ekru/beyaz','aktar','DSCF1483','beyaz_keten','yeni doku + kartela rengi (işaretli)'),
 ('Altın','aynen','DSCF1537','altin','yeni foto (işaretli)'),
 ('Gümüş','aynen','DSCF1545','gumus','yeni foto (işaretli)'),
 ('Gümüş sim','eski',None,'gumus_sim','şimdiki kalır (işaretli)'),
 ('Peluş siyah','aynen','DSCF1529','pelus_siyah','yeni foto (işaretli)'),
 ('Peluş beyaz','eski',None,'pelus_beyaz','şimdiki kalır (işaretli)'),
 ('BN04','aktar','Deneme_1','bienca_bn04','Deneme_1 + BN04 rengi (işaretli)'),
]
fnt=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',15); fb=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',16)
W=5; H=(len(S)+W-1)//W
s=Image.new('RGB',(W*(T+12), H*(T+56)),'white'); d=ImageDraw.Draw(s)
for i,(ad,tur,dosya,eski,acik) in enumerate(S):
    x,y=(i%W)*(T+12),(i//W)*(T+56)
    e=kare(dok(eski),T)
    im = e if tur=='eski' else (kare(yeni(dosya),T) if tur=='aynen' else aktar(kare(yeni(dosya),T), e))
    s.paste(im,(x,y)); d.text((x,y+T+3),ad,fill='black',font=fb); d.text((x,y+T+23),acik,fill=(90,70,40),font=fnt)
s.save(f'{K}/3_secilenler.jpg',quality=86)
# kürk + 1478 ayrıntı
fs=['DSCF2183','DSCF2247','DSCF2291','DSCF1478']
T2=420; s2=Image.new('RGB',(len(fs)*(T2+12), T2+34),'white'); d2=ImageDraw.Draw(s2)
for i,f in enumerate(fs):
    im=yeni(f); im.thumbnail((T2,T2)); s2.paste(im,(i*(T2+12),0)); d2.text((i*(T2+12),T2+6),f,fill='black',font=fb)
s2.save(f'{K}/4_kurk_ve_1478.jpg',quality=86)
