import sys, pathlib
from PIL import Image, ImageDraw, ImageFont
D=pathlib.Path(__file__).parent
B=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",22); N=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",15)
def sayfa(ads, cikti, baslik, H=330, sat=3):
    kartlar=[]
    for a in ads:
        k=a.split('_')[0]; o=Image.open(D/'giris'/f'{k}.jpg').convert('RGB'); n=Image.open(D/'duzelt'/f'{a}.jpg')
        s=round(n.width*0.30); bx=(0,0,s,s); oo=o.resize(n.size,Image.BICUBIC)
        p=[o.resize((round(o.width*H/o.height),H)), n.resize((round(n.width*H/n.height),H),Image.LANCZOS),
           oo.crop(bx).resize((H//2,H//2)), n.crop(bx).resize((H//2,H//2),Image.LANCZOS)]
        W=p[0].width+p[1].width+H//2+24; c=Image.new('RGB',(W,H+30),'white'); d=ImageDraw.Draw(c)
        d.text((2,2),k,fill='black',font=B); d.text((120,7),'şimdiki | yeni | köşe: üst şimdiki, alt yeni',fill=(110,110,110),font=N)
        c.paste(p[0],(0,30)); c.paste(p[1],(p[0].width+8,30)); x=p[0].width+p[1].width+16
        c.paste(p[2],(x,30)); c.paste(p[3],(x,30+H//2)); kartlar.append(c)
    rows=[kartlar[i:i+sat] for i in range(0,len(kartlar),sat)]
    W=max(sum(k.width+16 for k in r) for r in rows); S=Image.new('RGB',(W,60+len(rows)*(H+46)),'white')
    ImageDraw.Draw(S).text((10,12),baslik,fill='black',font=B); y=60
    for r in rows:
        x=0
        for k in r: S.paste(k,(x,y)); x+=k.width+16
        y+=H+46
    S.save(D/cikti,quality=84)
ads=open(D/'secim.txt').read().split()
A=[a for a in ads if a[:3] in ('BNA','IPS','PCH','RNO')]; Bg=[a for a in ads if a not in A]
sayfa(A[:12],'t1.jpg','Bienca (BNA) 1/2')
sayfa(A[12:16]+[a for a in A if a.startswith('IPS')],'t2.jpg','Bienca 2/2 + İpek Peluş')
sayfa([a for a in A if a[:3] in ('PCH','RNO')],'t3.jpg','Peluche + Rono')
sayfa(Bg,'t4.jpg','Deri / kürk denemesi (5 model)')
