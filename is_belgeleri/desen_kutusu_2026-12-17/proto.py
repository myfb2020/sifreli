import os, sys, io
sys.path.insert(0, "/home/user/sifreli/uretim_takip")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "fabrika.settings")
import django; django.setup()
from PIL import Image, ImageDraw, ImageFont
from uretim import parcali as pc, parcali_gorsel as pg, hali_gorsel as hg

def bant(kod, m, z, k="altin", boy=240):
    b = hg.desen_bilgisi().get(kod, {})
    gen = max(8.0, min(24.0, float(b.get("en_cm") or 14)))
    yan = round(gen * 4.4 + 12)
    v = pc.temizle({"duzen": "halkali", "sekil": "dikdortgen", "en": yan, "boy": yan, "halka_sayisi": 1,
                    "h1_tur": "desenli", "h1_gen": gen, "h1_malzeme": m, "h1_desen": kod, "zemin": z,
                    "orta": "duz", "madalyon": "yok", "kenar": "biye", "kenar_renk": k, "desen_alti": "yok"}, {kod})
    kenar = 2.4  # biye + pay (cm)
    yuk = gen + kenar + 2.2         # biye + bant + biraz zemin
    gen_cm = yuk * 1.25             # kutu biraz yatay: bant boyunca daha çok desen
    px = boy * 2 / gen_cm
    tam = pg.ciz(v, int(yan * px))
    W, H = tam.size
    pay = (W - yan * px) / 2  # çizimde gölge payı varsa
    # üst bant ortası
    x0 = W / 2 - gen_cm * px / 2
    # halının üst kenarını bul: ortadaki sütunda arka plandan farklı ilk piksel
    t = tam.convert("RGB"); arka = t.getpixel((W // 2, 1)); y_ust = 0
    for y in range(H // 3):
        p = t.getpixel((W // 2, y))
        if sum(abs(p[i] - arka[i]) for i in range(3)) > 40: y_ust = y; break
    y0 = y_ust - int(0.6 * px)
    kes = t.crop((int(x0), y0, int(x0 + gen_cm * px), int(y0 + yuk * px)))
    return kes.resize((boy, int(boy * yuk / gen_cm)), Image.LANCZOS)

out = sys.argv[1]
kodlar = sys.argv[2].split(",")
m, z = sys.argv[3], sys.argv[4]
ims = []
from django.test import RequestFactory
for kod in kodlar:
    eski = Image.open(io.BytesIO(pg.desen_ornegi(kod, m, z, "altin"))).convert("RGB").resize((180, 180))
    yeni = bant(kod, m, z).convert("RGB")
    yeni = yeni.resize((int(180 * yeni.width / yeni.height) if False else 230, int(230 * yeni.height / yeni.width)))
    ims.append((kod, eski, yeni))
w = 20 + 180 + 30 + 230 + 20; h = 60 + len(ims) * 200
s = Image.new("RGB", (w, h), (243, 236, 228)); d = ImageDraw.Draw(s)
f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 18)
d.text((20, 20), "Şimdi", fill=(40, 30, 20), font=f); d.text((230, 20), "Öneri", fill=(40, 30, 20), font=f)
for i, (kod, e, y) in enumerate(ims):
    yy = 60 + i * 200
    s.paste(e, (20, yy)); s.paste(y, (230, yy + (180 - y.height) // 2))
    d.text((470 - 10, yy + 80), "", fill=0, font=f)
    d.text((20, yy + 182), kod, fill=(90, 80, 70), font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 13))
s.save(out, quality=90)
