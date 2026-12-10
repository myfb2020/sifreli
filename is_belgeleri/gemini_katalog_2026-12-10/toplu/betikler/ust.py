import sys
from PIL import Image, ImageDraw, ImageFont
F=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',16)
ads=sys.argv[1].split(','); cikti=sys.argv[2]; T=300
rows=[]
for a in ads:
  k=a.split('_')[0]; n=Image.open(f'duzelt/{a}.jpg'); o=Image.open(f'giris/{k}.jpg').convert('RGB').resize(n.size)
  s=round(min(n.size)*0.42)
  ims=[]
  for bx in [(0,0,s,s),(n.width-s,n.height-s,n.width,n.height)]:
    ims+= [o.crop(bx).resize((T,T)), Image.blend(o.crop(bx),n.crop(bx),0.5).resize((T,T))]
  c=Image.new('RGB',(4*(T+4),T+22),'white')
  for i,im in enumerate(ims): c.paste(im,(i*(T+4),22))
  ImageDraw.Draw(c).text((2,2),a+'  sol üst: eski | üst üste    sağ alt: eski | üst üste',fill='black',font=F); rows.append(c)
W=rows[0].width; per=2
S=Image.new('RGB',(per*W+10,((len(rows)+1)//per)*(T+28)),'white')
for i,r in enumerate(rows): S.paste(r,((i%per)*(W+10),(i//per)*(T+28)))
S.save(cikti,quality=80)
