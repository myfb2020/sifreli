import sys, json, shutil
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
H, D, CIK = sys.argv[1], sys.argv[2], sys.argv[3]   # ham PNG, hedef doku klasörü, önizleme klasörü
# kod: (çekim, px/cm tam boyda (odak uzaklığından), hedef px/cm, en fazla cm (en, boy))
KAYNAK = {"bn02": ("2177", 130.0, 25, (48, 32)), "bn03": ("1829", 130.0, 25, (48, 32)),
          "bn04": ("2370", 51.1, 20, (58, 60)), "bn05": ("1523", 186.9, 30, (33, 21))}
olc = json.load(open(f"{D}/olcek.json"))
shutil.copy(f"{D}/bienca_bn05.jpg", f"{D}/bienca_bn01.jpg"); olc["bienca_bn01"] = olc["bienca_bn05"]  # eski BN05 = BN01
for kod, (n, pxcm, hedef, (cen, cboy)) in KAYNAK.items():
    im = Image.open(f"{H}/DSCF{n}.png").convert("RGB")
    w = min(im.width, round(cen * pxcm)); h = min(im.height, round(cboy * pxcm))
    x, y = (im.width - w) // 2, (im.height - h) // 2
    c = im.crop((x, y, x + w, y + h))
    k = hedef / pxcm; c = c.resize((round(w * k), round(h * k)), Image.LANCZOS)
    c.save(f"{D}/bienca_{kod}.jpg", quality=90)
    olc[f"bienca_{kod}"] = round(c.width / hedef, 1)
    c.save(f"{CIK}/doku_{kod}.jpg", quality=85)
    print(kod, n, c.size, olc[f"bienca_{kod}"], "cm")
json.dump(olc, open(f"{D}/olcek.json", "w"), ensure_ascii=False, indent=1)
