"""Programın kendi çizimiyle halı resimleri (oda denemesi için). Kullanım: hali_ciz.py CIKIS_KLASORU"""
import sys, pathlib, os
sys.path.insert(0, '/home/user/sifreli/uretim_takip')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'fabrika.settings')
import django; django.setup()
from uretim import foto_temel as ft, parcali as pc
S = pathlib.Path(sys.argv[1]); S.mkdir(parents=True, exist_ok=True)
kod = 'BNA-002'
b = ft.referans(kod)
print('referans', {k: b[k] for k in ('en', 'boy', 'zemin') if k in b})
aile = pc.AILE_MALZEMELERI.get(kod[:3]); print('zeminler', aile['zemin'])
for ad, deg in [('asil', {}), ('zemin2', {'zemin': [m for m in aile['zemin'] if m != b.get('zemin')][1]})]:
    v = dict(b); v.update(deg); v['en'], v['boy'] = 200, 300
    im = ft.bilesik(v, 1800)
    if im is None:
        from uretim import parcali_gorsel as pg
        im = pg.ciz(v, 1800); print(ad, 'cizim')
    im.save(S / f'{ad}.png'); print(ad, im.size, im.mode)
