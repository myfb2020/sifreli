"""Deneme sayfası için halı resimleri: programın çizimi, 3 ölçü, uzun kenar yatay, beyaz pay kesik (WebP).
Kullanım: halilar.py CIKIS_KLASORU"""
import sys, pathlib, os, json

sys.path.insert(0, '/home/user/sifreli/uretim_takip')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'fabrika.settings')
import django; django.setup()
from PIL import Image
from uretim import foto_temel as ft, parcali_gorsel as pg
S = pathlib.Path(sys.argv[1]); S.mkdir(parents=True, exist_ok=True)
MODELLER = [('BNA-002', {}, 'BNA-002'), ('BNA-002', {'zemin': 'bienca_bn02'}, 'BNA-002 · BN02 zemin'), ('RNO-012', {}, 'RNO-012'), ('IPS-476', {}, 'IPS-476')]
OLCU = [(80, 150), (120, 180), (160, 230), (200, 300), (250, 350), (300, 400)]
liste = []
for i, (kod, ek, ad) in enumerate(MODELLER):
    for en, boy in OLCU:
        v = dict(ft.referans(kod)); v.update(ek); v['en'], v['boy'] = en, boy
        im = ft.bilesik(v, 1500) or pg.ciz(v, 1500)
        g = im.convert('L'); w, h = g.size; px = g.load()
        sat = lambda y: sum(px[x, y] < 205 for x in range(0, w, 3)) / len(range(0, w, 3))
        sut = lambda x: sum(px[x, y] < 205 for y in range(0, h, 3)) / len(range(0, h, 3))
        ys = [y for y in range(h) if sat(y) > 0.5]; xs = [x for x in range(w) if sut(x) > 0.5]
        im = im.convert('RGB').crop((min(xs), min(ys), max(xs) + 1, max(ys) + 1)).rotate(90, expand=True)
        im.thumbnail((1100, 1100), Image.LANCZOS)
        ad_dosya = f'hali_{i}_{en}x{boy}.webp'; im.save(S / ad_dosya, quality=86)
        liste.append({'m': i, 'en': en, 'boy': boy, 'dosya': ad_dosya})
        print(ad_dosya, im.size, 'oran', round(im.width / im.height, 3), 'beklenen', round(boy / en, 3))
json.dump({'modeller': [m[2] for m in MODELLER], 'olculer': OLCU, 'resimler': liste}, open(S / 'halilar.json', 'w'), ensure_ascii=False)
