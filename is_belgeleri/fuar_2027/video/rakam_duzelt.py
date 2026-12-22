"""Fuar videosundaki paket halı sayılarını düzeltir (18→21, 31→32, 45→48).

Her karede eski rakam şablon eşlemeyle bulunur (kayan / solan geçişlerde de), OpenCV ile silinir (inpaint) ve
aynı yazı tipiyle (Plus Jakarta Sans 600, programdaki tasarim_varlik/yazi) aynı renkte yeniden yazılır.
Kullanım: python rakam_duzelt.py GIRDI.mp4 CIKTI_SESSIZ.mp4 [--dene t1,t2,...]
"""
import subprocess
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

YAZI = "/home/user/sifreli/uretim_takip/uretim/tasarim_varlik/yazi/jakarta-600.ttf"
G, H, FPS = 720, 1280, 25

# (eski, yeni, kaynak saniye, yaklaşık rakam kutusu x0,y0,x1,y1)
SABLONLAR = [
    ("18", "21", 19.0, (300, 220, 340, 252)),
    ("31", "32", 25.0, (396, 220, 432, 252)),
    ("45", "48", 36.0, (298, 220, 338, 252)),
    ("18", "21", 45.0, (74, 762, 112, 790)),
    ("31", "32", 45.0, (305, 762, 342, 790)),
    ("45", "48", 45.0, (536, 762, 578, 790)),
]
ESIK = 0.72      # oturmuş yazı
ZAYIF = 0.55     # geçişte (solma, kayma, perde) aynı yazının izi: güçlü bulunan karenin ±UZAK karesinde
UZAK = 20
BANT = 45        # dikeyde arama payı (özet sayfası aşağıdan yukarı kayar)


def kare_oku(yol, t):
    cap = cv2.VideoCapture(yol)
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, k = cap.read()
    cap.release()
    return k


def krem(im):
    b, g, r = [im[..., i].astype(int) for i in range(3)]
    return (r > 150) & (g > 130) & (b > 90) & (r - b < 100) & (r >= b)


def hazirla(yol):
    sablonlar = []
    for eski, yeni, t, (x0, y0, x1, y1) in SABLONLAR:
        k = kare_oku(yol, t)
        m = krem(k[y0:y1, x0:x1])
        ys, xs = np.where(m)
        bx0, by0, bx1, by1 = x0 + xs.min(), y0 + ys.min(), x0 + xs.max() + 1, y0 + ys.max() + 1
        par = cv2.cvtColor(k[by0 - 3:by1 + 3, bx0 - 3:bx1 + 3], cv2.COLOR_BGR2GRAY)
        # yazı boyu: '1' ve '8' gibi rakamların yüksekliği eşit; yazdığımız rakamın mürekkep yüksekliği buna oturtulur
        boy = by1 - by0
        s = 10
        while True:
            f = ImageFont.truetype(YAZI, s)
            bb = f.getbbox(eski)
            if bb[3] - bb[1] >= boy:
                break
            s += 1
        renk = k[by0:by1, bx0:bx1][m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]].reshape(-1, 3)
        renk = tuple(int(v) for v in np.percentile(renk, 75, axis=0)[::-1])
        esik = float(np.median(par)) + 0.4 * (float(par.max()) - float(np.median(par)))
        murekkep = (par > esik).astype(np.uint8) * 255
        temiz = cv2.inpaint(k, cv2.dilate(np.pad(murekkep, ((by0 - 3, H - by1 - 3), (bx0 - 3, G - bx1 - 3))),
                                         np.ones((3, 3), np.uint8), iterations=2), 4, cv2.INPAINT_TELEA)
        tg = cv2.cvtColor(temiz, cv2.COLOR_BGR2GRAY)[by0 - 3:by1 + 3, bx0 - 3:bx1 + 3].astype(float)
        fark = float(np.percentile((par.astype(float) - tg)[murekkep > 0], 80))
        sablonlar.append({"murekkep": murekkep, "fark": fark, "eski": eski, "yeni": yeni, "sablon": par, "kutu": (bx0, by0, bx1, by1), "yazi": f,
                          "renk": renk, "kontrast": float(par.max()) - float(np.median(par))})
    return sablonlar


def bul(gri, s, en_cok=3):
    """Şablonun bu karedeki en iyi yerleri [(skor, x, y)] — x, y rakam kutusunun sol üstü.
    Çapraz geçişte iki sahnenin yazısı aynı anda görünebilir, bu yüzden birden çok tepe."""
    bx0, by0, bx1, by1 = s["kutu"]
    y0, y1 = max(0, by0 - 3 - BANT), min(H, by1 + 3 + BANT)
    r = cv2.matchTemplate(gri[y0:y1], s["sablon"], cv2.TM_CCOEFF_NORMED)
    th, tw = s["sablon"].shape
    yerler = []
    for _ in range(en_cok):
        _, skor, _, (mx, my) = cv2.minMaxLoc(r)
        if skor < ZAYIF:
            break
        yerler.append((float(skor), mx + 3, y0 + my + 3))
        r[max(0, my - th // 2):my + th // 2 + 1, max(0, mx - tw):mx + tw + 1] = -1
    return yerler


def secim(skorlar):
    """Her şablon için işlenecek kareler {kare: [(x, y, güçlü_mü)]}.
    skorlar[j][kare] = [(skor, x, y)]. Zayıf eşleşme ancak ±UZAK karede aynı yerde güçlü eşleşme varsa sayılır."""
    sonuc = []
    for liste in skorlar:
        guclu = [(i, x, y) for i, yer in enumerate(liste) for sk, x, y in yer if sk >= ESIK]
        sec = {}
        for i, yer in enumerate(liste):
            for sk, x, y in yer:
                if sk >= ESIK:
                    sec.setdefault(i, []).append((x, y, True))
                elif any(abs(j - i) <= UZAK and abs(gx - x) <= 12 and abs(gy - y) <= 70 for j, gx, gy in guclu):
                    sec.setdefault(i, []).append((x, y, False))
        sonuc.append(sec)
    return sonuc


def duzelt(kare, sablonlar, yerler):
    """yerler: [(şablon, x, y, güçlü_mü)]"""
    gri = cv2.cvtColor(kare, cv2.COLOR_BGR2GRAY)
    maske = np.zeros(gri.shape, np.uint8)
    adaylar = []
    for s, x, y, guclu in yerler:
        w, h = s["kutu"][2] - s["kutu"][0], s["kutu"][3] - s["kutu"][1]
        mm = np.zeros_like(maske)
        if guclu:
            bolge = kare[y - 2:y + h + 2, x - 2:x + w + 2]
            g = gri[y - 2:y + h + 2, x - 2:x + w + 2].astype(int)
            zemin = np.median(np.concatenate([g[0], g[-1], g[:, 0], g[:, -1]]))
            m = (g - zemin > 18) & krem(bolge)
            guclu = m.sum() >= 15  # solan yazıda renk krem değil → şablonun mürekkebi
        if guclu:
            mm[y - 2:y + h + 2, x - 2:x + w + 2] = m.astype(np.uint8) * 255
        else:
            # geçişte renk karışık: mürekkep yeri şablonun kendisinden
            mm[y - 3:y + h + 3, x - 3:x + w + 3] = s["murekkep"]
        mm = cv2.dilate(mm, np.ones((3, 3), np.uint8), iterations=2)
        maske |= mm
        adaylar.append((s, x, y, w, h, mm))
    if not adaylar:
        return kare, 0
    temiz = cv2.inpaint(kare, maske, 4, cv2.INPAINT_TELEA)
    tgri = cv2.cvtColor(temiz, cv2.COLOR_BGR2GRAY).astype(float)
    im = Image.fromarray(cv2.cvtColor(temiz, cv2.COLOR_BGR2RGB)).convert("RGBA")
    kat = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(kat)
    for s, x, y, w, h, mm in adaylar:
        # yazının ne kadar göründüğü: silinen mürekkebin zeminden parlaklık farkı / oturmuş yazınınki
        ic = np.zeros_like(mm)
        ic[y - 3:y + h + 3, x - 3:x + w + 3] = s["murekkep"]
        fark = gri.astype(float)[ic > 0] - tgri[ic > 0]
        alfa = float(np.clip(np.percentile(fark, 80) / max(s["fark"], 1), 0, 1)) if fark.size else 0
        f = s["yazi"]
        bb = f.getbbox(s["yeni"])
        # sağ kenar eski rakamın sağına, alt kenar eski rakamın altına (boşluk ve ÜRÜN yerinde kalır)
        d.text((x + w - bb[2], y + h - bb[3]), s["yeni"], font=f, fill=s["renk"] + (int(255 * alfa),))
    im = Image.alpha_composite(im, kat).convert("RGB")
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR), len(adaylar)


def kareler(yol):
    cap = cv2.VideoCapture(yol)
    while True:
        ok, k = cap.read()
        if not ok:
            break
        yield k


def main():
    girdi, cikti = sys.argv[1], sys.argv[2]
    sablonlar = hazirla(girdi)
    for s in sablonlar:
        print(s["eski"], "→", s["yeni"], "kutu", s["kutu"], "boy", s["yazi"].size, "renk", s["renk"], "fark", round(s["fark"]))
    bas, son = int(15 * FPS), int(51 * FPS)
    # 1. geçiş: her karede her şablonun en iyi yeri
    skorlar = [[[] for _ in range(son + 1)] for _ in sablonlar]
    for i, k in enumerate(kareler(girdi)):
        if i > son:
            break
        if i < bas:
            continue
        gri = cv2.cvtColor(k, cv2.COLOR_BGR2GRAY)
        for j, s in enumerate(sablonlar):
            skorlar[j][i] = bul(gri, s)
    secilen = secim(skorlar)
    for s, sec in zip(sablonlar, secilen):
        print(s["eski"], "güçlü", sum(v[2] for l in sec.values() for v in l), "geçiş", sum(not v[2] for l in sec.values() for v in l))
    if "--dene" in sys.argv:
        zamanlar = [float(t) for t in sys.argv[sys.argv.index("--dene") + 1].split(",")]
        istenen = {int(round(t * FPS)) for t in zamanlar}
        for i, k in enumerate(kareler(girdi)):
            if i in istenen:
                yer = [(s, *v) for s, sec in zip(sablonlar, secilen) for v in sec.get(i, [])]
                yeni, n = duzelt(k.copy(), sablonlar, yer)
                cv2.imwrite(f"{cikti}_{i / FPS:05.2f}.png", np.hstack([k, yeni]))
                print(i / FPS, n, [(y[0]["eski"], y[3]) for y in yer])
        return
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{G}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "16", "-preset", "slow",
                          "-pix_fmt", "yuv420p", cikti], stdin=subprocess.PIPE)
    sayac = 0
    for i, k in enumerate(kareler(girdi)):
        yer = [(s, *v) for s, sec in zip(sablonlar, secilen) for v in sec.get(i, [])]
        if yer:
            k, n = duzelt(k, sablonlar, yer)
            sayac += bool(n)
        p.stdin.write(k.tobytes())
    p.stdin.close()
    p.wait()
    print("kare", i + 1, "düzeltilen", sayac)


if __name__ == "__main__":
    main()
