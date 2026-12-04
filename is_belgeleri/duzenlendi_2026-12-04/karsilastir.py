import sys, os
from PIL import Image, ImageDraw, ImageFont, ImageStat
D, U = sys.argv[1], sys.argv[2]
RN = [('RN01','acik_gri_keten','#a09489'),('RN02','gri_keten','#676361'),('RN03','krem_keten','#bfad99'),('RN04','antrasit_keten','#2b2c30'),
      ('RN05','vizon_keten','#7c6d5a'),('RN06','kahve_keten','#513b32'),('RN07','beyaz_keten','#d3cbc2')]
aday = ['DSCF1461','DSCF1466','DSCF1472','DSCF1478','DSCF1483','DSCF1487','DSCF1493','DSCF2104','DSCF1551']
def ort(im):
    w,h = im.size; c = im.crop((w//4,h//4,3*w//4,3*h//4)); return tuple(round(v) for v in ImageStat.Stat(c.convert('RGB')).mean)
renk = {a: ort(Image.open(f'{D}/kucuk/{a}.jpg')) for a in aday}
for a,v in renk.items(): print(a, v, '#%02x%02x%02x'%v)
def hx(h): return tuple(int(h[i:i+2],16) for i in (1,3,5))
T=260; fnt=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',15)
s=Image.new('RGB',(T*5+40, len(RN)*(T+30)),'white'); d=ImageDraw.Draw(s)
for i,(k,dok,h) in enumerate(RN):
    y=i*(T+30)
    kart=Image.open(f'{U}/static/uretim/kartela/{k}.jpg').convert('RGB'); kart.thumbnail((T,T)); s.paste(kart,(0,y))
    dk=Image.open(f'{U}/tasarim_varlik/doku/{dok}.jpg').convert('RGB'); dk.thumbnail((T,T)); s.paste(dk,(T+10,y))
    yakin=sorted(aday,key=lambda a: sum((renk[a][j]-ort(dk)[j])**2 for j in range(3)))[:3]
    for j,a in enumerate(yakin):
        im=Image.open(f'{D}/kucuk/{a}.jpg'); w,hh=im.size; m=min(w,hh); im=im.crop(((w-m)//2,(hh-m)//2,(w+m)//2,(hh+m)//2)).resize((T,T)); s.paste(im,((T+10)*(j+2),y))
        d.text(((T+10)*(j+2), y+T+4), a, fill='black', font=fnt)
    d.text((0,y+T+4), f'{k} kart (şimdiki)', fill='black', font=fnt); d.text((T+10,y+T+4), f'{k} doku (şimdiki) {ort(dk)}', fill='black', font=fnt)
s.save(f'{D}/rn_karsilastir.jpg', quality=85)
