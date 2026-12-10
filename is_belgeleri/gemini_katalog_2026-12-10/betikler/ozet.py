import pathlib
from PIL import Image, ImageDraw, ImageFont
D=pathlib.Path(__file__).parent
B=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",24); N=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",17)
SEC={'BNA-018':'','BNA-019':'','IPS-442':'_2','IPS-457':'','IPS-476':'_2','RNO-004':'_2','RNO-010':'','RNO-011':'','RNO-012':''}
NOT={'IPS-457':'2. deneme reddedildi (oran değişti)','RNO-004':'2. deneme: altın biye düzeldi','IPS-442':'2. deneme: peluş kadife','IPS-476':'2. deneme: peluş kadife'}
H=430
def sat(kod):
    ek=SEC[kod]; o=Image.open(D/'giris'/f'{kod}.jpg').convert('RGB'); w=Image.open(D/'hizali'/f'{kod}{ek}.jpg')
    sc=lambda im: im.resize((round(im.width*H/im.height),H),Image.LANCZOS)
    oo=o.resize(w.size,Image.BICUBIC); s=round(w.width*0.33); bx=(0,0,s,s)
    p=[(sc(o),'Şimdiki'),(sc(w),'Yeni'),(oo.crop(bx).resize((H,H),Image.BICUBIC),'Şimdiki · köşe yakın'),(w.crop(bx).resize((H,H),Image.LANCZOS),'Yeni · köşe yakın')]
    return kod,NOT.get(kod,''),p
rows=[sat(k) for k in SEC]
W=max(sum(i.width for i,_ in p)+10*5 for _,_,p in rows)
for parti,(a,b) in enumerate([(0,5),(5,9)],1):
    R=rows[a:b]; S=Image.new('RGB',(W,len(R)*(H+70)),'white'); d=ImageDraw.Draw(S); y=0
    for kod,nt,p in R:
        d.text((10,y+6),kod,fill='black',font=B); d.text((160,y+12),nt,fill=(150,90,0),font=N); x=10
        for im,t in p: S.paste(im,(x,y+62)); d.text((x,y+40),t,fill=(90,90,90),font=N); x+=im.width+10
        y+=H+70
    S.save(D/f'1_katalog_once_sonra_{parti}.jpg',quality=86)
# programda: köşe yakın (1400 px çizim)
