"""Kontrol tabakası: her adımın kareleri (kaydırma hariç) altyazısıyla. python3 tabaka.py film.json CIKTI_ON EK"""
import json, sys, textwrap
from PIL import Image, ImageDraw, ImageFont
F = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 15)
film = json.load(open(sys.argv[1])); W = 300 if film["tur"] == "telefon" else 560; N = 6 if W == 300 else 4
h = []
for no, a in enumerate(film["adimlar"], 1):
    for k in [k for k in a["kareler"] if k["sure"] >= .5]:
        i = Image.open(k["ad"]).convert("RGB"); o = W / i.width; i = i.resize((W, int(i.height * o))); d = ImageDraw.Draw(i)
        s = o * {"telefon": 2.5, "tablet": 5 / 3, "ofis": 1.5}[film["tur"]]
        if "dokun" in k: x, y = [v * s for v in k["dokun"]]; d.ellipse((x - 9, y - 9, x + 9, y + 9), outline="red", width=3)
        if "kutu" in k: x, y, w, b = [v * s for v in k["kutu"]]; d.rectangle((x, y, x + w, y + b), outline="red", width=3)
        t = Image.new("RGB", (W, i.height + 58), "white"); t.paste(i, (0, 58)); ImageDraw.Draw(t).text((3, 2), textwrap.fill(f"{no}. {a['metin']}", W // 9)[:150], fill="black", font=F); h.append(t)
sat = 2 if W == 300 else 5
for p in range(0, len(h), N * sat):
    g = h[p:p + N * sat]; b = g[0].height; k = Image.new("RGB", (N * (W + 6), sat * (b + 6)), "gray")
    for j, t in enumerate(g): k.paste(t, (j % N * (W + 6), j // N * (b + 6)))
    k.save(f"{sys.argv[2]}_{p // (N * sat) + 1}.jpg", quality=80)
