import sys, pathlib
from PIL import Image, ImageDraw, ImageFont
D=pathlib.Path(__file__).parent
F="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
def f(n): return ImageFont.truetype(F,n)
def satir(kod, ek=""):
    o=Image.open(D/'giris'/f'{kod}.jpg').convert('RGB'); w=Image.open(D/'hizali'/f'{kod}{ek}.jpg'); km=Image.open(D/'hizali'/f'{kod}{ek}_kayma.jpg')
    H=620; sc=lambda im: im.resize((round(im.width*H/im.height),H),Image.LANCZOS)
    oo=o.resize(w.size,Image.BICUBIC)
    # yakın: sol üst köşe bölgesi (genişliğin %35'i)
    s=round(w.width*0.35); bx=(0,0,s,s)
    zo=oo.crop(bx).resize((H,H),Image.BICUBIC); zw=w.crop(bx).resize((H,H),Image.LANCZOS)
    parcalar=[(sc(o),'Şimdiki'),(sc(w),'Yeni (Gemini)'),(zo,'Şimdiki · yakın'),(zw,'Yeni · yakın'),(sc(km),'Kayma (mavi=yok, kırmızı≥2 cm)')]
    Wt=sum(p.width for p,_ in parcalar)+12*(len(parcalar)+1)
    S=Image.new('RGB',(Wt,H+70),'white'); d=ImageDraw.Draw(S)
    d.text((12,8),kod,fill='black',font=f(30)); x=12
    for p,b in parcalar:
        S.paste(p,(x,60)); d.text((x,40),b,fill=(90,90,90),font=f(16)); x+=p.width+12
    return S
if __name__=='__main__':
    ek=sys.argv[2] if len(sys.argv)>2 else ""
    for kod in sys.argv[1].split(','):
        satir(kod,ek).save(D/'hizali'/f'{kod}{ek}_sayfa.jpg',quality=88)
