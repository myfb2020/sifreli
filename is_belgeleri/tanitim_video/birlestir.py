# Tanıtım videosu birleştirici: açılış (katalog) + uygulama kaydı (telefon çerçevesi) + kapanış. 1080x1920, 30 fps.
import json, math, subprocess, sys
from PIL import Image, ImageDraw, ImageFilter
S = sys.argv[1]; OUT = sys.argv[2]
W, H, FPS = 1080, 1920, 30
LOGO = '/home/user/sifreli/uretim_takip/uretim/static/uretim/marka/logo.png'

def zemin():
    g = Image.new('RGB', (1, 256))
    for y in range(256):
        t = y / 255; a = (238, 230, 220); b = (218, 205, 190)
        g.putpixel((0, y), tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3)))
    return g.resize((W, H), Image.BICUBIC)
ZEMIN = zemin()

def golgeli(im, yaricap=28, kaydir=(0, 22), koyu=110):
    """RGBA resmin altına yumuşak gölge: (resim, sol-üst payı)."""
    p = yaricap * 2
    tuval = Image.new('RGBA', (im.width + 2 * p, im.height + 2 * p), (0, 0, 0, 0))
    a = im.split()[3].point(lambda v: v * koyu // 255)
    g = Image.new('RGBA', im.size, (40, 28, 18, 0)); g.putalpha(a)
    tuval.alpha_composite(g, (p + kaydir[0], p + kaydir[1]))
    tuval = tuval.filter(ImageFilter.GaussianBlur(yaricap))
    tuval.alpha_composite(im, (p, p))
    return tuval, p

def yazi(ad, gen=None):
    im = Image.open(f'{S}/yazi/{ad}.png').convert('RGBA')
    if gen: im = im.resize((gen, round(im.height * gen / im.width)), Image.LANCZOS)
    return im

def saydam(im, a):
    if a >= 1: return im
    im = im.copy(); im.putalpha(im.split()[3].point(lambda v: round(v * max(0, a)))); return im

def ortaya(tuval, im, y, a=1.0, x=None):
    if a <= 0: return
    tuval.alpha_composite(saydam(im, a), ((W - im.width) // 2 if x is None else x, int(y)))

def yumusak(t):  # 0..1
    t = max(0, min(1, t)); return t * t * (3 - 2 * t)

kareler = []  # her biri fonksiyon(tuval) değil, hazır RGBA resim
def ekle(im): kareler.append(im.convert('RGB'))

# ---------- A: açılış ----------
logo = Image.open(LOGO).convert('RGBA').resize((380, 380), Image.LANCZOS)
logo_g, logo_p = golgeli(logo, 20, (0, 12), 90)
i1 = yazi('intro1'); i2 = yazi('intro2')
for f in range(int(3.0 * FPS)):
    t = f / FPS; tv = ZEMIN.convert('RGBA')
    ortaya(tv, logo_g, 470 - logo_p, yumusak(t / 0.8))
    ortaya(tv, i1, 920 + 30 * (1 - yumusak((t - 0.5) / 0.9)), yumusak((t - 0.5) / 0.9))
    ekle(tv)
halilar = ['TOS-035', 'DPT-546', 'SPC-736', 'DPT-534', 'HMK-162', 'FDA-635', 'TOS-038', 'SPC-734']
hr = []
for k in halilar:
    im = Image.open(f'{S}/kesik/{k}.webp').convert('RGBA')
    o = min(820 / im.width, 1180 / im.height); im = im.resize((round(im.width * o), round(im.height * o)), Image.LANCZOS)
    hr.append(golgeli(im, 30, (0, 26), 120))
SURE = 0.75; GEC = 0.25
for f in range(int(len(hr) * SURE * FPS)):
    t = f / FPS; tv = ZEMIN.convert('RGBA')
    ortaya(tv, i2, 110, yumusak(t / 0.5))
    n = min(int(t / SURE), len(hr) - 1); yerel = t - n * SURE
    def ciz(k, a, yer):
        im, p = hr[k]; s = 1 + 0.04 * yer
        im2 = im.resize((round(im.width * s), round(im.height * s)), Image.BILINEAR)
        ortaya(tv, im2, 1180 - im2.height // 2, a)
    if n > 0 and yerel < GEC:
        ciz(n - 1, 1, 1 + yerel / SURE); ciz(n, yumusak(yerel / GEC), yerel / SURE)
    else:
        ciz(n, 1, yerel / SURE)
    if t < 0.3:  # açılıştan geçiş
        onceki = kareler[int(3.0 * FPS) - 1]
        tv = Image.blend(onceki.convert('RGBA'), tv, yumusak(t / 0.3))
    ekle(tv)
A_SON = len(kareler)

# ---------- B: uygulama kaydı ----------
film = json.load(open(f'{S}/film.json'))
EG, EY = 840, round(1992 * 840 / 1170)  # ekran
CX, CY = (W - EG) // 2, 420
cerceve = Image.new('RGBA', (EG + 40, EY + 40), (0, 0, 0, 0))
ImageDraw.Draw(cerceve).rounded_rectangle((0, 0, EG + 39, EY + 39), 74, fill=(22, 19, 17, 255))
ImageDraw.Draw(cerceve).rounded_rectangle((2, 2, EG + 37, EY + 37), 72, outline=(120, 96, 60, 255), width=2)
cerceve_g, cp = golgeli(cerceve, 34, (0, 30), 130)
maske = Image.new('L', (EG, EY), 0); ImageDraw.Draw(maske).rounded_rectangle((0, 0, EG - 1, EY - 1), 56, fill=255)
basliklar = {b: yazi(b) for b in ['vitrin', 'model', 'zemin', 'bordur', 'olcu', '3b', 'secim']}
OLCEK = EG / 390
def ekran(ad):
    return Image.open(ad).convert('RGB').resize((EG, EY), Image.LANCZOS)
onceki_ekran = None; onceki_bolum = None; bolum_bas = 0
for i, k in enumerate(film):
    ek = ekran(k['ad'])
    sure = k['sure']
    if k['bolum'] == '3b' and sure < 0.1: sure = 1 / 30  # çevirme kareleri: 30 fps akıcı
    n = max(1, round(sure * FPS))
    for f in range(n):
        t = f / FPS
        gor = ek
        if k.get('gecis') and onceki_ekran is not None and t < 0.35:
            gor = Image.blend(onceki_ekran, ek, yumusak(t / 0.35))
        tv = ZEMIN.convert('RGBA')
        tv.alpha_composite(cerceve_g, (CX - 20 - cp, CY - 20 - cp))
        sc = gor.copy()
        if k.get('dokun'):
            x, y = k['dokun'][0] * OLCEK, k['dokun'][1] * OLCEK
            u = yumusak(t / (n / FPS))
            kat = Image.new('RGBA', sc.size, (0, 0, 0, 0)); d = ImageDraw.Draw(kat)
            r = 26 + 34 * u; a = round(200 * (1 - u * 0.7))
            d.ellipse((x - r, y - r, x + r, y + r), fill=(184, 146, 74, round(a * 0.45)), outline=(255, 255, 255, a), width=4)
            sc = Image.alpha_composite(sc.convert('RGBA'), kat).convert('RGB')
        tv.paste(sc, (CX, CY), maske)
        # başlık
        b = k['bolum']
        if b != onceki_bolum: bolum_bas = len(kareler); onceki_bolum = b
        bt = (len(kareler) - bolum_bas) / FPS
        ortaya(tv, basliklar[b], 70 + 20 * (1 - yumusak(bt / 0.35)), yumusak(bt / 0.35))
        if len(kareler) - A_SON < 9:  # açılıştan geçiş
            tv = Image.blend(kareler[A_SON - 1].convert('RGBA'), tv, yumusak((len(kareler) - A_SON) / 9))
        ekle(tv)
    onceki_ekran = ek
B_SON = len(kareler)

# ---------- C: kapanış ----------
hali = Image.open(f'{S}/ref/tasarim_1400.webp').convert('RGBA')
o = min(820 / hali.width, 1120 / hali.height); hali = hali.resize((round(hali.width * o), round(hali.height * o)), Image.LANCZOS)
hali_g, hp = golgeli(hali, 36, (0, 34), 140)
o1 = yazi('outro1'); o2 = yazi('outro2'); o3 = yazi('outro3')
son_b = kareler[B_SON - 1].convert('RGBA')
for f in range(int(3.6 * FPS)):
    t = f / FPS; tv = ZEMIN.convert('RGBA')
    s = 0.94 + 0.06 * yumusak(t / 3.6)
    h2 = hali_g.resize((round(hali_g.width * s), round(hali_g.height * s)), Image.BILINEAR)
    ortaya(tv, h2, 1230 - h2.height // 2, yumusak(t / 0.5))
    ortaya(tv, o1, 90 + 20 * (1 - yumusak((t - 0.3) / 0.6)), yumusak((t - 0.3) / 0.6))
    if t < 0.4: tv = Image.blend(son_b, tv, yumusak(t / 0.4))
    ekle(tv)
C1 = kareler[-1].convert('RGBA')
for f in range(int(3.4 * FPS)):
    t = f / FPS; tv = ZEMIN.convert('RGBA')
    ortaya(tv, logo_g, 500 - logo_p, yumusak((t - 0.2) / 0.6))
    ortaya(tv, o2, 930, yumusak((t - 0.5) / 0.6))
    ortaya(tv, o3, 1120, yumusak((t - 0.9) / 0.6))
    if t < 0.45: tv = Image.blend(C1, tv, yumusak(t / 0.45))
    ekle(tv)

print('kare', len(kareler), 'süre', round(len(kareler) / FPS, 1), 'A', round(A_SON / FPS, 1), 'B', round((B_SON - A_SON) / FPS, 1))
p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                      '-c:v', 'libx264', '-preset', 'slow', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', OUT], stdin=subprocess.PIPE)
for k in kareler: p.stdin.write(k.tobytes())
p.stdin.close(); p.wait()
