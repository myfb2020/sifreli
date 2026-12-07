# 2 dakikalık tanıtım videosu: açılış + uygulama kaydı (telefon çerçevesi) + Odamda gör sahneleri + kapanış.
# Kareler doğrudan ffmpeg'e akar (bellekte tutulmaz). 1080x1920, 30 fps.
import json, subprocess, sys
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, sys.argv[1]); import ar_sahne
S = sys.argv[1]; OUT = sys.argv[2]
W, H, FPS = 1080, 1920, 30
LOGO = '/home/user/sifreli/uretim_takip/uretim/static/uretim/marka/logo.png'

def zemin():
    g = Image.new('RGB', (1, 256))
    for y in range(256):
        t = y / 255; a = (238, 230, 220); b = (218, 205, 190)
        g.putpixel((0, y), tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3)))
    return g.resize((W, H), Image.BICUBIC).convert('RGBA')
ZEMIN = zemin()

def golgeli(im, yaricap=28, kaydir=(0, 22), koyu=110):
    p = yaricap * 2
    tuval = Image.new('RGBA', (im.width + 2 * p, im.height + 2 * p), (0, 0, 0, 0))
    a = im.split()[3].point(lambda v: v * koyu // 255)
    g = Image.new('RGBA', im.size, (40, 28, 18, 0)); g.putalpha(a)
    tuval.alpha_composite(g, (p + kaydir[0], p + kaydir[1]))
    tuval = tuval.filter(ImageFilter.GaussianBlur(yaricap)); tuval.alpha_composite(im, (p, p))
    return tuval, p

def yazi(ad, gen=None):
    im = Image.open(f'{S}/yazi2/{ad}.png').convert('RGBA')
    if gen: im = im.resize((gen, round(im.height * gen / im.width)), Image.LANCZOS)
    return im

def saydam(im, a):
    if a >= 1: return im
    im = im.copy(); im.putalpha(im.split()[3].point(lambda v: round(v * max(0, a)))); return im

def ortaya(tv, im, y, a=1.0, x=None):
    if a <= 0: return
    tv.alpha_composite(saydam(im, a), ((tv.width - im.width) // 2 if x is None else int(x), int(y)))

def yumusak(t):
    t = max(0, min(1, t)); return t * t * (3 - 2 * t)

class Akis:
    def __init__(self):
        self.p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                                   '-c:v', 'libx264', '-preset', 'medium', '-crf', '19', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', OUT], stdin=subprocess.PIPE)
        self.n = 0; self.son = None; self.gecis = None
    def ekle(self, im):
        im = im.convert('RGB')
        if self.gecis:  # bölüm geçişi: önceki son kareden yumuşak geçiş
            onceki, kalan, toplam = self.gecis
            im = Image.blend(onceki, im, yumusak(1 - kalan / toplam))
            self.gecis = (onceki, kalan - 1, toplam) if kalan > 1 else None
        self.p.stdin.write(im.tobytes()); self.son = im; self.n += 1
    def gec(self, kare=12):
        if self.son is not None: self.gecis = (self.son, kare, kare)
    def bitir(self):
        self.p.stdin.close(); self.p.wait()
A = Akis()

# ---------- A: açılış (logo + 6 model tam ekran) ----------
ZAMAN = []  # (saniye, bölüm) seslendirme için
def isaretle(ad): ZAMAN.append((round(A.n / FPS, 1), ad))
isaretle('acilis')
logo = Image.open(LOGO).convert('RGBA').resize((380, 380), Image.LANCZOS)
logo_g, logo_p = golgeli(logo, 20, (0, 12), 90)
i1 = yazi('intro1')
for f in range(int(3.5 * FPS)):
    t = f / FPS; tv = ZEMIN.copy()
    ortaya(tv, logo_g, 470 - logo_p, yumusak(t / 0.9))
    ortaya(tv, i1, 920 + 30 * (1 - yumusak((t - 0.6) / 1.0)), yumusak((t - 0.6) / 1.0))
    A.ekle(tv)
from PIL import ImageOps
def tam_ekran(yol):
    im = ImageOps.exif_transpose(Image.open(yol)).convert('RGB')
    o = max(W / im.width, H / im.height)
    arka = im.resize((round(im.width * o), round(im.height * o)), Image.BICUBIC)
    arka = arka.crop(((arka.width - W) // 2, (arka.height - H) // 2, (arka.width - W) // 2 + W, (arka.height - H) // 2 + H))
    arka = arka.filter(ImageFilter.GaussianBlur(40)).point(lambda v: v * 0.62)
    o2 = min(W / im.width, H / im.height)
    on = im.resize((round(im.width * o2), round(im.height * o2)), Image.LANCZOS)
    return arka, on
modeller = [tam_ekran(f'{S}/modeller/{a}') for a in ('1_yuvarlak.jpg', '2_nehir.jpg', '2b_nehir_rono.jpg', '3_dalga.jpg', '4_balliksirti.jpg', '5_renkli.jpg', '6_beyaz_kurk.jpg')]
MS, MG = 2.4, 0.5
A.gec(12); isaretle('modeller')
def model_karesi(k, yer):
    arka, on = modeller[k]; s = 1 + 0.06 * yer
    tv = arka.copy()
    o = on.resize((round(on.width * s), round(on.height * s)), Image.BICUBIC)
    tv.paste(o, ((W - o.width) // 2, (H - o.height) // 2))
    return tv
for f in range(int(len(modeller) * MS * FPS)):
    t = f / FPS; n = min(int(t / MS), len(modeller) - 1); yerel = t - n * MS
    if n > 0 and yerel < MG:
        im = Image.blend(model_karesi(n - 1, 1 + yerel / MS), model_karesi(n, yerel / MS), yumusak(yerel / MG))
    else: im = model_karesi(n, yerel / MS)
    A.ekle(im)
A.gec(14)

# ---------- telefon çerçevesi ----------
EG, EY = 840, round(1992 * 840 / 1170)
CX, CY = (W - EG) // 2, 430
cerceve = Image.new('RGBA', (EG + 40, EY + 40), (0, 0, 0, 0))
d = ImageDraw.Draw(cerceve); d.rounded_rectangle((0, 0, EG + 39, EY + 39), 74, fill=(22, 19, 17, 255))
d.rounded_rectangle((2, 2, EG + 37, EY + 37), 72, outline=(120, 96, 60, 255), width=2)
cerceve_g, cp = golgeli(cerceve, 34, (0, 30), 130)
maske = Image.new('L', (EG, EY), 0); ImageDraw.Draw(maske).rounded_rectangle((0, 0, EG - 1, EY - 1), 56, fill=255)
OLCEK = EG / 390
basliklar = {}
def baslik(b):
    if b not in basliklar: basliklar[b] = yazi(b)
    return basliklar[b]
durum = {'bolum': None, 'bas': 0}
def sahne(ekran_rgb, bolum, isaret=None):
    """telefon çerçevesi + başlık; isaret = (x, y, u) dokunma halkası ekran pikselinde"""
    tv = ZEMIN.copy(); tv.alpha_composite(cerceve_g, (CX - 20 - cp, CY - 20 - cp))
    sc = ekran_rgb
    if isaret:
        x, y, u = isaret
        kat = Image.new('RGBA', sc.size, (0, 0, 0, 0)); dd = ImageDraw.Draw(kat)
        r = 28 + 36 * u; a = round(210 * (1 - u * 0.7))
        dd.ellipse((x - r, y - r, x + r, y + r), fill=(184, 146, 74, round(a * 0.45)), outline=(255, 255, 255, a), width=4)
        sc = Image.alpha_composite(sc.convert('RGBA'), kat).convert('RGB')
    tv.paste(sc, (CX, CY), maske)
    if bolum != durum['bolum']: durum.update(bolum=bolum, bas=A.n)
    bt = (A.n - durum['bas']) / FPS
    ortaya(tv, baslik(bolum), 50 + 20 * (1 - yumusak(bt / 0.4)), yumusak(bt / 0.4))
    return tv

# ---------- Odamda gör sahnesi ----------
oda = Image.open(f'{S}/ref/oda_tasarim.png').convert('RGB')
OW, OH = oda.size; ORAN = EG / EY
kose = ar_sahne.kose_hesap()
merkez = (sum(p[0] for p in kose) / 4, sum(p[1] for p in kose) / 4)
def kirp(img, cx, cy, z):
    w = OW / z; h = w / ORAN
    if h > OH: h = OH; w = h * ORAN
    x0 = min(max(cx - w / 2, 0), OW - w); y0 = min(max(cy - h / 2, 0), OH - h)
    return img.resize((EG, EY), Image.BICUBIC, box=(x0, y0, x0 + w, y0 + h)), (x0, y0, w / EG)
def ar_sahnesi(hali_dosya, altin, etiket, bolum, sure=15.0):
    hali = ar_sahne.kenar_temizle(Image.open(hali_dosya).convert('RGBA'), altin)
    tam = ar_sahne.yerlestir(oda, hali, kose)
    ipucu = yazi('ar_ipucu'); temsili = yazi('temsili'); et = yazi(etiket)
    yol = [(0.0, (OW / 2, OH * 0.55, 1.0)), (3.0, (OW / 2 + 40, OH * 0.58, 1.04)), (4.5, (OW / 2 + 40, OH * 0.58, 1.04)),
           (sure - 2.0, (merkez[0] + 40, merkez[1] - 260, 1.14)), (sure, (merkez[0] + 40, merkez[1] - 260, 1.14))]
    def kamera(t):
        for (t0, a), (t1, b) in zip(yol, yol[1:]):
            if t <= t1:
                u = yumusak((t - t0) / max(t1 - t0, 1e-6)); return tuple(a[i] + (b[i] - a[i]) * u for i in range(3))
        return yol[-1][1]
    for f in range(int(sure * FPS)):
        t = f / FPS; cx, cy, z = kamera(t)
        if t < 3.0: kaynak = oda
        elif t < 4.2:  # halı yere iner: hafif büyükten oturur + belirir
            u = yumusak((t - 3.0) / 1.2); s = 1 + 0.08 * (1 - u)
            k2 = [(merkez[0] + (x - merkez[0]) * s, merkez[1] + (y - merkez[1]) * s) for x, y in kose]
            kaynak = Image.blend(oda, ar_sahne.yerlestir(oda, hali, k2), u)
        else: kaynak = tam
        ekran, (x0, y0, ol) = kirp(kaynak, cx, cy, z)
        ekran = ekran.convert('RGBA')
        if t < 3.2:  # yer tarama halkası + ipucu
            mx, my = (merkez[0] - x0) / ol, (merkez[1] - y0) / ol
            kat = Image.new('RGBA', ekran.size, (0, 0, 0, 0)); dd = ImageDraw.Draw(kat)
            for i in range(2):
                ph = ((t * 0.9 + i * 0.5) % 1); r = 40 + 160 * ph; a = round(220 * (1 - ph))
                dd.ellipse((mx - r, my - r * 0.45, mx + r, my + r * 0.45), outline=(255, 255, 255, a), width=5)
            ekran.alpha_composite(kat)
            ortaya(ekran, ipucu, 60, yumusak(t / 0.5) * (1 - yumusak((t - 2.8) / 0.4)))
        if t > 4.0: ortaya(ekran, et, 60, yumusak((t - 4.0) / 0.6))
        ortaya(ekran, temsili, EY - temsili.height - 34, 1.0)
        A.ekle(sahne(ekran.convert('RGB'), bolum))

# ---------- B: uygulama kaydı ----------
film = json.load(open(f'{S}/film3.json'))
onceki = None
ar2_yapildi = False
for i, k in enumerate(film):
    b = k['bolum']
    if not ZAMAN or ZAMAN[-1][1] != b: isaretle(b)
    if b == 'secim' and not ar2_yapildi:  # tasarımın 3B'sinden sonra: tasarım odada
        A.gec(12); isaretle('ar2'); ar_sahnesi(f'{S}/ref/tasarim_1400.webp', True, 'ar_bna', 'ar2', 9.0); ar2_yapildi = True; A.gec(12); onceki = None
    ek = Image.open(k['ad']).convert('RGB').resize((EG, EY), Image.LANCZOS)
    n = max(1, round(k['sure'] * FPS))
    for f in range(n):
        t = f / FPS
        gor = Image.blend(onceki, ek, yumusak(t / 0.4)) if (k.get('gecis') and onceki is not None and t < 0.4) else ek
        isaret = None
        if k.get('dokun'):
            isaret = (k['dokun'][0] * OLCEK, k['dokun'][1] * OLCEK, yumusak(t / (n / FPS)))
        A.ekle(sahne(gor, b, isaret))
    onceki = ek
    if k.get('gor'):  # açılan Odamda gör sayfasından sonra: oda sahnesi
        A.gec(12); isaretle('ar1'); ar_sahnesi(f'{S}/kesik/DPT-539.webp', False, 'ar_dpt', 'ar1', 11.0); A.gec(12); onceki = None
B_son = A.n

# ---------- C: kapanış ----------
A.gec(14); isaretle('kapanis')
hali = Image.open(f'{S}/ref/tasarim_1400.webp').convert('RGBA')
o = min(820 / hali.width, 1120 / hali.height); hali = hali.resize((round(hali.width * o), round(hali.height * o)), Image.LANCZOS)
hali_g, hp = golgeli(hali, 36, (0, 34), 140)
o1 = yazi('outro1'); o2 = yazi('outro2'); o3 = yazi('outro3')
for f in range(int(3.5 * FPS)):
    t = f / FPS; tv = ZEMIN.copy(); s = 0.94 + 0.06 * yumusak(t / 3.5)
    h2 = hali_g.resize((round(hali_g.width * s), round(hali_g.height * s)), Image.BILINEAR)
    ortaya(tv, h2, 1230 - h2.height // 2, yumusak(t / 0.6))
    ortaya(tv, o1, 90 + 20 * (1 - yumusak((t - 0.4) / 0.7)), yumusak((t - 0.4) / 0.7))
    A.ekle(tv)
A.gec(14)
for f in range(int(4.0 * FPS)):
    t = f / FPS; tv = ZEMIN.copy()
    ortaya(tv, logo_g, 500 - logo_p, yumusak((t - 0.2) / 0.7))
    ortaya(tv, o2, 930, yumusak((t - 0.6) / 0.7))
    ortaya(tv, o3, 1120, yumusak((t - 1.0) / 0.7))
    A.ekle(tv)
A.bitir()
print('kare', A.n, 'süre', round(A.n / FPS, 1))
json.dump(ZAMAN, open(f'{S}/zaman3.json', 'w'))
print(ZAMAN)
