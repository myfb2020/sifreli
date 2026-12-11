"""Yeni resmi programın çiziminde dener (katalog fotoğrafının kopyası, kutusuna yeni kesit)."""
import sys, pathlib, shutil
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, '/home/user/sifreli/uretim_takip')
import os; os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'fabrika.settings')
import django; django.setup()
from uretim import foto_temel as ft, parcali as pc
S = pathlib.Path(sys.argv[1]); tur = sys.argv[2]
G = S / 'gecici_foto'; G.mkdir(exist_ok=True)
F = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
ESKI = ft.FOTO_KLASORU
for kod in sys.argv[3].split(','):
    x0, y0, x1, y1, _ = ft.KUTU[kod]
    tam = Image.open(ESKI / f'{kod}.jpg').convert('RGB'); tam.paste(Image.open(S / 'cikis' / f'{kod}_{tur}.jpg').convert('RGB'), (x0, y0)); tam.save(G / f'{kod}.jpg', quality=95)
    def ciz(v, yeni):
        ft.FOTO_KLASORU = G if yeni else ESKI; ft._foto.cache_clear()
        try: return ft.bilesik(v, 900)
        finally: ft.FOTO_KLASORU = ESKI; ft._foto.cache_clear()
    b = ft.referans(kod); v = dict(b)
    aile = pc.AILE_MALZEMELERI.get(kod[:3]); ad = [m for m in aile['zemin'] if m != b.get('zemin')]; v['zemin'] = ad[1]
    v2 = dict(b); v2['en'], v2['boy'] = 200, 300
    ims = [ciz(b, False), ciz(b, True), ciz(v, True), ciz(v2, True)]
    print(kod, [None if i is None else i.size for i in ims])
    ims = [i for i in ims if i is not None]
    H = 520; ims = [i.convert('RGB').resize((round(i.width * H / i.height), H)) for i in ims]
    T = Image.new('RGB', (sum(i.width + 10 for i in ims), H + 34), 'white'); x = 0
    for i in ims: T.paste(i, (x, 34)); x += i.width + 10
    ImageDraw.Draw(T).text((4, 4), kod + '  programda: şimdiki | yeni | yeni + zemin değişti | yeni 200×300', fill='black', font=F)
    T.save(S / 'b' / f'{kod}_program.jpg', quality=86)
