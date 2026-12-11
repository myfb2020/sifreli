import json, sys, pathlib
from PIL import Image, ImageDraw, ImageFont
S = pathlib.Path(sys.argv[1]); U = pathlib.Path('/home/user/sifreli/uretim_takip/uretim')
K = json.load(open(U / 'tasarim_varlik/foto_kutu.json'))
F = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
E = [("TOS-035", "TOS-034"), ("TOS-037", "TOS-035 TOS-037"), ("TOS-038", "TOS-038"), ("TOS-040", "TOS-039 TOS-040"),
     ("TOS-043", "TOS-041 TOS-042"), ("TOS-044", "TOS-044a TOS-045b"), ("TOS-046", "TOS-046a TOS-047b"), ("TOS-048", "TOS-048a TOS-048b"),
     ("TOS-049", "TOS-049a TOS-049b"), ("TOS-050", "TOS-050a TOS-050b"), ("TOS-053", "TOS-052a TOS-052b"), ("TOS-055", "TOS-054"),
     ("TOS-058", "TOS-056"), ("TOS-059", "TOS-059"), ("TOS-060", "TOS-060"), ("TOS-062", "TOS-061"), ("TOS-063", "TOS-062 TOS-063"),
     ("TOS-064", "TOS-064y"), ("TOS-066", "TOS-067"), ("TOS-067", "TOS-066"), ("TOS-069", "TOS-069")]
H = 330
def kucult(im):
    im = im.convert('RGB'); return im.resize((round(im.width * H / im.height), H))
satir = []
for p, ds in E:
    x0, y0, x1, y1, _ = K[p]
    ims = [("Program " + p, kucult(Image.open(U / 'katalog_tohum/model' / f'{p}.jpg').crop((x0, y0, x1, y1))))]
    ims += [("Drive " + d.replace('y', ''), kucult(Image.open(S / 'd' / f'{d}.jpg'))) for d in ds.split()]
    w = sum(i.width + 14 for _, i in ims); c = Image.new('RGB', (w, H + 30), 'white'); dr = ImageDraw.Draw(c); x = 0
    for j, (et, i) in enumerate(ims):
        c.paste(i, (x, 30)); dr.text((x + 2, 3), et, fill=(0, 0, 0) if j == 0 else (150, 90, 0), font=F); x += i.width + 14
    satir.append(c)
for n in range(0, len(satir), 7):
    grp = satir[n:n + 7]; W = max(s.width for s in grp)
    out = Image.new('RGB', (W, sum(s.height + 16 for s in grp)), 'white'); y = 0
    for s in grp: out.paste(s, (0, y)); y += s.height + 16
    out.save(S / f'karsilastir_{n // 7 + 1}.jpg', quality=82); print(out.size)
