import pathlib, traceback
from PIL import Image, ImageDraw, ImageFont
from uretim import foto_temel as ft, parcali as pc
D=pathlib.Path('/tmp/claude-0/s/390887117506/scratchpad/gk2')
ESKI=ft.DUZ_KLASORU
F=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",20)
def ciz(v, yeni):
    ft.DUZ_KLASORU=(D/'duz_yeni') if yeni else ESKI
    ft._foto.cache_clear()
    try: return ft.bilesik(v,900)
    finally: ft.DUZ_KLASORU=ESKI; ft._foto.cache_clear()
for p in sorted((D/'duz_yeni').glob('*.jpg')):
    kod=p.stem
    if not ft.uygun_mu(kod): continue
    try:
        b=ft.referans(kod); v=dict(b)
        aile=pc.AILE_MALZEMELERI.get(kod[:3])
        ad=[m for m in aile['zemin'] if m!=b.get('zemin')]; v['zemin']=ad[1]
        ims=[ciz(b,False),ciz(b,True),ciz(v,True)]
        if any(i is None for i in ims): print(kod,'NONE'); continue
        H=420; ims=[i.convert('RGB').resize((round(i.width*H/i.height),H)) for i in ims]
        S=Image.new('RGB',(sum(i.width+8 for i in ims),H+30),'white'); x=0
        for i in ims: S.paste(i,(x,30)); x+=i.width+8
        ImageDraw.Draw(S).text((4,4),kod+'  programda: şimdiki | yeni | yeni + zemin değişti',fill='black',font=F)
        S.save(D/'program'/f'{kod}.jpg',quality=85); print(kod,'tamam')
    except Exception: print(kod,'HATA'); traceback.print_exc()
