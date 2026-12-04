import sys, os
from PIL import Image, ImageDraw, ImageFont
Image.MAX_IMAGE_PIXELS = None
ham, cikis = sys.argv[1], sys.argv[2]
os.makedirs(cikis + '/kucuk', exist_ok=True)
fs = sorted(f for f in os.listdir(ham) if f.endswith('.png'))
T = 300; kart = []
for f in fs:
    im = Image.open(os.path.join(ham, f)); bilgi = im.size
    im.thumbnail((1200, 1200)); im = im.convert('RGB'); im.save(f'{cikis}/kucuk/{f[:-4]}.jpg', quality=88)
    k = im.copy(); k.thumbnail((T, T)); kart.append((f[:-4], bilgi, k))
W = 6; H = (len(kart) + W - 1) // W
s = Image.new('RGB', (W * (T + 10), H * (T + 40)), 'white'); d = ImageDraw.Draw(s)
fnt = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 14)
for i, (ad, bilgi, k) in enumerate(kart):
    x, y = (i % W) * (T + 10), (i // W) * (T + 40)
    s.paste(k, (x, y)); d.text((x, y + T + 4), f'{ad} {bilgi[0]}x{bilgi[1]}', fill='black', font=fnt)
s.save(f'{cikis}/ozet.jpg', quality=85); print(len(kart))
