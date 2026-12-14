"""3B oda denemesi dosyaları: Poly Haven doku/modelleri (CC0) → sayfa klasörü.
Renk verilecek dokular griye çevrilir, ortalama parlaklık sRGB 204 (doğrusal ~0,6): sayfa rengi bununla çarpar.
Kullanım: hazirla_3b.py UC_KLASORU HALI_KLASORU CIKIS"""
import sys, shutil, pathlib, json
from PIL import Image, ImageOps, ImageStat
U, HK, O = map(pathlib.Path, sys.argv[1:4]); O.mkdir(parents=True, exist_ok=True)
def gri(kaynak, hedef, boy=1024, ortalama=204):
    im = Image.open(kaynak).convert('L')
    im = im.resize((boy, boy), Image.LANCZOS)
    m = ImageStat.Stat(im).mean[0]
    im = im.point(lambda v: max(0, min(255, round(v * ortalama / m))))
    im.convert('RGB').save(hedef, quality=86)
(O / 'doku').mkdir(exist_ok=True)
gri(U / 'doku/rough_linen_renk.jpg', O / 'doku/keten.jpg')
gri(U / 'doku/velour_velvet_renk.jpg', O / 'doku/kadife.jpg')
gri(U / 'doku/painted_plaster_wall_renk.jpg', O / 'doku/siva.jpg', ortalama=220)
gri(U / 'doku/laminate_floor_02_renk.jpg', O / 'doku/parke.jpg')
for a, b in (('rough_linen_normal', 'keten_n'), ('velour_velvet_normal', 'kadife_n'), ('painted_plaster_wall_normal', 'siva_n'), ('laminate_floor_02_normal', 'parke_n'), ('laminate_floor_02_puruz', 'parke_p')):
    Image.open(U / f'doku/{a}.jpg').resize((1024, 1024), Image.LANCZOS).save(O / f'doku/{b}.jpg', quality=84)
for kod in ('modern_arm_chair_01', 'coffee_table_round_01', 'potted_plant_01', 'modern_wooden_cabinet'):
    if (O / 'model' / kod).exists(): shutil.rmtree(O / 'model' / kod)
    shutil.copytree(U / 'indir' / kod, O / 'model' / kod)
for p in HK.glob('hali_*.webp'): shutil.copy(p, O / p.name)
shutil.copy(HK / 'halilar.json', O / 'halilar.json')
print('tamam', round(sum(p.stat().st_size for p in O.rglob('*') if p.is_file()) / 1e6, 1), 'MB')
