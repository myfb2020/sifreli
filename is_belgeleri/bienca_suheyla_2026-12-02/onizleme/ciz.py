import os, sys, io, django
sys.path.insert(0, "."); os.environ["DJANGO_SETTINGS_MODULE"] = "fabrika.settings"; django.setup()
from PIL import Image
from uretim import parcali as pc, parcali_gorsel as pg
from uretim.parcali_views import _desen_kodlari
cik = sys.argv[1]; dk = _desen_kodlari()
print(pc.hazir_degerler("BNA-018").get("zemin"), pc.hazir_degerler("BNA-019").get("zemin"))
for kod in ("BNA-018", "BNA-019"):
    b = pc.hazir_degerler(kod)
    for i in range(1, 6):
        v = pc.temizle({**b, "zemin": f"bienca_bn0{i}"}, dk)
        Image.open(io.BytesIO(pg.jpeg(v, 900))).save(f"{cik}/{kod}_bn0{i}.jpg", quality=88)
print("tamam", cik)
