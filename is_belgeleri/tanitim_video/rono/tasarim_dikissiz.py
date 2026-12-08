"""Video için: tasarlanan halıyı (RNO-012 + fikir 1, 8, 0 = videodaki 6. durum) birleşim çizgileri ve parça ton farkı
OLMADAN çizer. Programa dokunmaz: parcali_gorsel.ciz kaynağı bellekte değiştirilir.
manage.py shell < tasarim_dikissiz.py ; CIKTI ortam değişkeni (png)"""
import inspect, os, types
from uretim import parcali as pc, parcali_gorsel as pg
kay = inspect.getsource(pg)
eski1 = 'ton.paste(131 if p.get("yon") == "yatay" else 125 if p.get("yon") == "dikey" else 128 + (sira % 3 - 1) * 2,'
eski2 = '        if egri and p.get("halka"):'
assert eski1 in kay and eski2 in kay
kay = kay.replace(eski1, 'ton.paste(128,')                     # parça parça ton farkı yok
kay = kay.replace(eski2, '        if True:  # aynı malzemeli komşu parçalar tek parça: yalnız malzeme sınırı\n'
                         '            gruplar.setdefault(p["malzeme"], []).append(p)\n            continue\n' + eski2)
m = types.ModuleType('pg_video'); m.__dict__.update({'__name__': 'uretim.pg_video', '__package__': 'uretim'})
m.__dict__['__file__'] = pg.__file__
exec(compile(kay, pg.__file__, 'exec'), m.__dict__)
v = dict(pc.hazir_degerler('RNO-012')); fik = pc.SECILI_FIKIRLER['RNO-012']
for i in [1, 8, 0]: v.update(fik[i % len(fik)])
im = m.ciz(v, 2000)
im.save(os.environ['CIKTI']); print('tamam', im.size)
