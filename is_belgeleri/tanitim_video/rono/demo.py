import json, subprocess
from PIL import Image, ImageDraw, ImageFont, ImageFilter
W,H,FPS=1080,1920,30
F='../reklam/font/'
l=json.load(open('liste.json'))
sec=[]
for kod in ['RNO-004','RNO-010','RNO-011','RNO-012']:
    sec += [x for x in l if x.startswith(kod)][:7]
# ahşap zemin: oda resminin alt kısmı
oda=Image.open('../video/ref/oda_tasarim.png').convert('RGB')
zem=oda.crop((0,1500,1536,2731)).resize((W,H),Image.BICUBIC).point(lambda v:v*0.78)
def hali(a):
    im=Image.open(a).convert('RGBA'); o=W*1.45/im.width
    im=im.resize((round(im.width*o),round(im.height*o)),Image.LANCZOS)
    return im.convert('RGB'), im.split()[3]
H_=[hali(a) for a in sec]
def kare(i):
    im,m=H_[i]; tv=zem.copy()
    x=W-110-im.width; y=H-300-im.height
    gol=Image.new('L',tv.size,0); gol.paste(m,(x+14,y+22)); gol=gol.filter(ImageFilter.GaussianBlur(22))
    tv.paste((20,14,8),(0,0),gol.point(lambda v:v*0.6))
    tv.paste(im,(x,y),m); return tv
font=lambda b,ad='plus-jakarta-sans-tam-700-normal': ImageFont.truetype(F+ad+'.ttf',b)
def yaz(tv,kod):
    d=ImageDraw.Draw(tv)
    for txt,f,y,c in [('RONO SERİSİ',font(54),540,(250,246,240)),('Renkleri siz seçin',font(124,'cormorant-garamond-tam-600-italic'),690,(226,194,126)),('kartelamızla, uyum içinde',font(56,'plus-jakarta-sans-tam-600-normal'),860,(250,246,240)),(kod,font(44,'plus-jakarta-sans-tam-600-normal'),960,(235,228,218))]:
        w=d.textlength(txt,font=f); d.text(((W-w)/2+3,y+4),txt,font=f,fill=(0,0,0)); d.text(((W-w)/2,y),txt,font=f,fill=c)
p=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-c:v','libx264','-crf','20','-pix_fmt','yuv420p','demo.mp4'],stdin=subprocess.PIPE)
K=[kare(i) for i in range(len(sec))]
ADIM=0.5
for f in range(int(len(sec)*ADIM*FPS)):
    t=f/FPS; i=int(t/ADIM); y=(t-i*ADIM)/ADIM
    im=K[i] if (i==0 or y>0.2) else Image.blend(K[i-1],K[i],y/0.2)
    im=im.copy(); yaz(im, sec[i].split('_')[0]); p.stdin.write(im.tobytes())
p.stdin.close(); p.wait(); print(len(sec))
