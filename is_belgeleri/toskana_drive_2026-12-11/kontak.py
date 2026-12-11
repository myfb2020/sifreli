import cv2, json, sys, pathlib, numpy as np
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from esle import hali_kes
S = pathlib.Path(sys.argv[1]); U = pathlib.Path('/home/user/sifreli/uretim_takip/uretim')
K = json.load(open(U / 'tasarim_varlik/foto_kutu.json'))
F = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
def sayfa(ogeler, ad, kol=8, w=200, h=280):
    rows = (len(ogeler) + kol - 1) // kol
    c = Image.new('RGB', (kol * w, rows * (h + 28)), 'white'); d = ImageDraw.Draw(c)
    for i, (et, im) in enumerate(ogeler):
        im = Image.fromarray(cv2.cvtColor(im, cv2.COLOR_BGR2RGB)); im.thumbnail((w - 6, h))
        x, y = (i % kol) * w, (i // kol) * (h + 28)
        c.paste(im, (x + 3, y + 26)); d.text((x + 4, y + 2), et, fill='black', font=F)
    c.save(S / ad, quality=80)
p = [(q.stem, (lambda im, k: im[k[1]:k[3], k[0]:k[2]])(cv2.imread(str(q)), K[q.stem])) for q in sorted((U / 'katalog_tohum/model').glob('TOS-*.jpg'))]
sayfa(p, 'program.jpg')
d = [(q.stem, hali_kes(cv2.imread(str(q)))) for q in sorted((S / 'd').glob('*.jpg'))]
sayfa(d[:24], 'drive1.jpg'); sayfa(d[24:], 'drive2.jpg')
