import pathlib, random
from PIL import Image, ImageDraw, ImageFont
from uretim import foto_temel as ft, parcali as pc
D=pathlib.Path('/tmp/claude-0/s/390887117506/scratchpad/gk')
ESKI=ft.DUZ_KLASORU
F=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",22)
f2=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",16)
def ciz(v, yeni):
    ft.DUZ_KLASORU = (D/'duz_yeni') if yeni else ESKI
    if yeni:  # kutulu modeller de yeni klasörden
        pass
    ft._foto.cache_clear(); im=ft.bilesik(v, uzun_kenar=1400); ft._foto.cache_clear()
    ft.DUZ_KLASORU=ESKI
    return im
for kod in ['BNA-018','BNA-019','IPS-442','IPS-457','IPS-476','RNO-004','RNO-010','RNO-011','RNO-012']:
    b=ft.referans(kod)
    v=dict(b)
    # zemin başka renk (aynı aileden)
    aile=pc.AILE_MALZEMELERI[kod[:3]]
    adaylar=[m for m in aile['zemin'] if m!=b.get('zemin')]
    v['zemin']=adaylar[1]
    ims=[]
    for vv,t in [(b,'model'),(v,'zemin değişti')]:
        for yeni in (False,True):
            im=ciz(vv,yeni)
            ims.append((im,f"{'Yeni foto' if yeni else 'Şimdiki'} · {t}"))
    H=700; ims=[(im.resize((round(im.width*H/im.height),H),Image.LANCZOS),t) for im,t in ims if im is not None]
    W=sum(i.width for i,_ in ims)+10*(len(ims)+1)
    S=Image.new('RGB',(W,H+70),'white'); d=ImageDraw.Draw(S); d.text((10,6),kod+'  (programın çizimi)',fill='black',font=F); x=10
    for im,t in ims: S.paste(im,(x,60)); d.text((x,38),t,fill=(90,90,90),font=f2); x+=im.width+10
    S.save(D/'program'/f'{kod}.jpg',quality=88); print(kod, v['zemin'], len(ims))
