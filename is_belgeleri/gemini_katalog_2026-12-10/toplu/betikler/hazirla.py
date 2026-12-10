import json, sys
from PIL import Image
U='/home/user/sifreli/uretim_takip/uretim/'
K=json.load(open(U+'tasarim_varlik/foto_kutu.json'))
bilgi={}
for kod in sys.argv[1].split(','):
    try:
        im=Image.open(U+f'tasarim_varlik/foto_duz/{kod}.jpg').convert('RGB'); sek='dikdortgen'
    except FileNotFoundError:
        x0,y0,x1,y1,sek=K[kod]; im=Image.open(U+f'katalog_tohum/model/{kod}.jpg').convert('RGB').crop((x0,y0,x1,y1))
    im.save(f'giris/{kod}.jpg',quality=95); bilgi[kod]={'sekil':sek,'en':im.width,'boy':im.height}
    print(kod,sek,im.size)
try: eski=json.load(open('bilgi.json'))
except FileNotFoundError: eski={}
eski.update(bilgi); json.dump(eski,open('bilgi.json','w'),indent=1)
