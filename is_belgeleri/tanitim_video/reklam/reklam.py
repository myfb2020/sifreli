# Bayiye reklam (dikey 1080x1920, 30 fps): müziğin vuruşuna göre kesme, büyük hareketli yazılar, koyu + altın.
# Kullanım: python3 reklam.py SCRATCH_VIDEO_KLASORU FONT_KLASORU CIKTI.mp4 [SURE_SN]
# Müzik ve ses ayrı eklenir (ffmpeg). 120 BPM: vuruş 0,5 sn, ölçü 2 sn.
import json, subprocess, sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
S, F, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
SURE = float(sys.argv[4]) if len(sys.argv) > 4 else 26.0
W, H, FPS = 1080, 1920, 30
VURUS = 0.5
LOGO = '/home/user/sifreli/uretim_takip/uretim/static/uretim/marka/logo.png'
ALTIN = (226, 194, 126); KOYU_ALTIN = (184, 146, 74); BEYAZ = (250, 246, 240)

def font(ad, boy): return ImageFont.truetype(f'{F}/{ad}.ttf', boy)
SANS = lambda b: font('plus-jakarta-sans-tam-700-normal', b)
SANS6 = lambda b: font('plus-jakarta-sans-tam-600-normal', b)
SERIF_I = lambda b: font('cormorant-garamond-tam-600-italic', b)
SERIF = lambda b: font('cormorant-garamond-tam-700-normal', b)

def yumusak(t): t = max(0, min(1, t)); return t * t * (3 - 2 * t)
def cikis(t): t = max(0, min(1, t)); return 1 - (1 - t) ** 3
def zipla(t):  # 0→1, biraz taşar (pop)
    t = max(0, min(1, t)); c = 1.9
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2

def zemin():
    tv = Image.new('RGB', (W, H), (16, 14, 12))
    isik = Image.new('L', (W, H), 0); ImageDraw.Draw(isik).ellipse((-300, 300, W + 300, H - 200), fill=70)
    isik = isik.filter(ImageFilter.GaussianBlur(260))
    tv.paste(Image.new('RGB', (W, H), (70, 54, 34)), (0, 0), isik)
    return tv.convert('RGBA')
ZEMIN = zemin()

_yazi = {}
def yazi(metin, f, renk=BEYAZ, golge=True):
    a = (metin, f.path, f.size, renk)
    if a in _yazi: return _yazi[a]
    x0, y0, x1, y1 = f.getbbox(metin)
    p = 30; im = Image.new('RGBA', (x1 - x0 + 2 * p, y1 - y0 + 2 * p), (0, 0, 0, 0))
    if golge:
        g = Image.new('RGBA', im.size, (0, 0, 0, 0)); ImageDraw.Draw(g).text((p - x0, p - y0 + 6), metin, font=f, fill=(0, 0, 0, 200))
        im.alpha_composite(g.filter(ImageFilter.GaussianBlur(10)))
    ImageDraw.Draw(im).text((p - x0, p - y0), metin, font=f, fill=renk)
    _yazi[a] = im; return im

def koy(tv, im, cx, cy, olcek=1.0, a=1.0):
    if a <= 0 or olcek <= 0.01: return
    if abs(olcek - 1) > 0.005: im = im.resize((max(1, round(im.width * olcek)), max(1, round(im.height * olcek))), Image.BICUBIC)
    if a < 1: im = im.copy(); im.putalpha(im.split()[3].point(lambda v: round(v * a)))
    tv.alpha_composite(im, (round(cx - im.width / 2), round(cy - im.height / 2)))

def pop(tv, im, cx, cy, t, sure=0.22, bitis=None):
    """t: yazının başlangıcından beri geçen sn; bitis: kaybolma anı (göreli)"""
    if t < 0: return
    a = yumusak(t / 0.08)
    if bitis is not None and t > bitis: a *= 1 - yumusak((t - bitis) / 0.12)
    koy(tv, im, cx, cy, 0.55 + 0.45 * zipla(t / sure), a)

def kaydir_gel(tv, im, cx, cy, t, yon=1, bitis=None):
    if t < 0: return
    u = cikis(t / 0.3); a = yumusak(t / 0.15)
    if bitis is not None and t > bitis: a *= 1 - yumusak((t - bitis) / 0.12)
    koy(tv, im, cx + yon * 160 * (1 - u), cy, 1, a)

def kapla(im, s=1.0, kx=0.5, ky=0.5):
    """resmi ekranı dolduracak biçimde kırp (s: yakınlaştırma)"""
    o = max(W / im.width, H / im.height) * s
    r = im.resize((round(im.width * o), round(im.height * o)), Image.BICUBIC)
    x = round((r.width - W) * kx); y = round((r.height - H) * ky)
    return r.crop((x, y, x + W, y + H))

def tam_ekran(im, s=1.0):
    """bulanık arka + bütün resim ortada"""
    arka = kapla(im, 1.0).filter(ImageFilter.GaussianBlur(40)).point(lambda v: v * 0.5)
    o = min(W / im.width, H / im.height) * s
    on = im.resize((round(im.width * o), round(im.height * o)), Image.BICUBIC)
    arka.paste(on, ((W - on.width) // 2, (H - on.height) // 2)); return arka

def karart(im, k): return Image.blend(im, Image.new(im.mode, im.size, (8, 6, 4) if im.mode == 'RGB' else (8, 6, 4, 255)), k)

def flas(tv, a):
    if a > 0: tv.alpha_composite(Image.new('RGBA', (W, H), (255, 248, 235, round(255 * min(1, a)))))

# ---------- kaynaklar ----------
MODEL_AD = ('1_yuvarlak.jpg', '2_nehir.jpg', '2b_nehir_rono.jpg', '3_dalga.jpg', '4_balliksirti.jpg', '5_renkli.jpg', '6_beyaz_kurk.jpg')
MODELLER = [ImageOps.exif_transpose(Image.open(f'{S}/modeller/{a}')).convert('RGB') for a in MODEL_AD]
MODEL_TAM = [tam_ekran(m) for m in MODELLER]
logo = Image.open(LOGO).convert('RGBA')
film = json.load(open(f'{S}/film3.json'))
def bolum(ad): return [k['ad'] for k in film if k['bolum'] == ad]
_kare = {}
def kare(yol):
    if yol not in _kare:
        if len(_kare) > 60: _kare.clear()
        _kare[yol] = Image.open(yol).convert('RGB').resize((EG, EY), Image.LANCZOS)
    return _kare[yol]

# telefon çerçevesi
EG = 900; EY = round(1992 * EG / 1170)
PX, PY = (W - EG) // 2, 372
cer = Image.new('RGBA', (EG + 36, EY + 36), (0, 0, 0, 0))
dc = ImageDraw.Draw(cer); dc.rounded_rectangle((0, 0, EG + 35, EY + 35), 70, fill=(10, 9, 8, 255))
dc.rounded_rectangle((1, 1, EG + 34, EY + 34), 69, outline=KOYU_ALTIN + (255,), width=3)
parilti = Image.new('RGBA', (cer.width + 160, cer.height + 160), (0, 0, 0, 0))
ImageDraw.Draw(parilti).rounded_rectangle((80, 80, 80 + cer.width, 80 + cer.height), 70, fill=KOYU_ALTIN + (90,))
parilti = parilti.filter(ImageFilter.GaussianBlur(50))
MASKE = Image.new('L', (EG, EY), 0); ImageDraw.Draw(MASKE).rounded_rectangle((0, 0, EG - 1, EY - 1), 52, fill=255)

def telefon(ekran, giris=1.0, darbe=0.0, isaret=None):
    """koyu zeminde telefon; giris 0→1 aşağıdan gelir; darbe vuruşta hafif büyüme"""
    tv = ZEMIN.copy()
    st = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    st.alpha_composite(parilti, (PX - 18 - 80, PY - 18 - 80)); st.alpha_composite(cer, (PX - 18, PY - 18))
    sc = ekran.convert('RGBA')
    if isaret:
        x, y, u = isaret; kat = Image.new('RGBA', sc.size, (0, 0, 0, 0)); dd = ImageDraw.Draw(kat)
        r = 26 + 34 * u; a = round(220 * (1 - u * 0.7))
        dd.ellipse((x - r, y - r, x + r, y + r), fill=KOYU_ALTIN + (round(a * 0.45),), outline=(255, 255, 255, a), width=4)
        sc.alpha_composite(kat)
    st.paste(sc, (PX, PY), MASKE)
    s = 1 + 0.025 * darbe
    if giris < 1 or s != 1:
        dy = round((1 - cikis(giris)) * 900)
        if s != 1:
            st = st.resize((round(W * s), round(H * s)), Image.BICUBIC)
            st = st.crop(((st.width - W) // 2, (st.height - H) // 2 + 0, (st.width - W) // 2 + W, (st.height - H) // 2 + H))
        tv.alpha_composite(st, (0, dy))
    else: tv.alpha_composite(st)
    return tv

def darbe(t, bas=0.0):
    """her vuruşta kısa büyüme (0..1)"""
    if t < bas: return 0
    y = ((t - bas) % VURUS) / VURUS
    return max(0, 1 - y * 4)

def ust_yazi(tv, satirlar, t):
    """telefonun üstündeki yazı: [(metin, font, renk, baş_sn)]"""
    for (metin, f, renk, bas), y in zip(satirlar, (120, 250)):
        pop(tv, yazi(metin, f, renk), W / 2, y, t - bas)

def numara_karti(tv, t, no, s1, s2):
    """bölüm kartı: büyük altın numara + iki satır"""
    n = yazi(no, SERIF(420), ALTIN)
    koy(tv, n, W / 2, 700, 0.7 + 0.3 * zipla(t / 0.3), yumusak(t / 0.1))
    pop(tv, yazi(s1, SANS(92)), W / 2, 1060, t - 0.25)
    pop(tv, yazi(s2, SERIF_I(150), ALTIN), W / 2, 1200, t - 0.5)
    # çizgi
    u = cikis((t - 0.1) / 0.4); d = ImageDraw.Draw(tv)
    if u > 0: d.line((W / 2 - 260 * u, 930, W / 2 + 260 * u, 930), fill=KOYU_ALTIN + (255,), width=4)

# ---------- akış ----------
class Akis:
    def __init__(self):
        self.p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                                   '-c:v', 'libx264', '-preset', 'medium', '-crf', '19', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', OUT], stdin=subprocess.PIPE)
        self.n = 0
    def ekle(self, im): self.p.stdin.write(im.convert('RGB').tobytes()); self.n += 1
    def bitir(self): self.p.stdin.close(); self.p.wait()
A = Akis()

SAHNELER = []
def sahne(bas, son):
    def kaydet(fn): SAHNELER.append((bas, son, fn)); return fn
    return kaydet

# 0–4: KANCA — halılar vuruşta değişir, soru belirir
KANCA = MODELLER + [MODELLER[0]]
@sahne(0, 4)
def kanca(t):
    i = int(t / VURUS) % len(KANCA); y = (t % VURUS) / VURUS
    tv = karart(kapla(KANCA[i], 1.12 - 0.06 * y), 0.62 if t < 3 else 0.82).convert('RGBA')
    if t < 3:
        pop(tv, yazi('Müşteriniz soruyor:', SANS(70), ALTIN), W / 2, 620, t - 0.15, bitis=2.75)
        pop(tv, yazi('“Evimde', SERIF_I(190)), W / 2, 860, t - 0.9, bitis=2.75)
        pop(tv, yazi('nasıl', SERIF_I(190)), W / 2, 1040, t - 1.4, bitis=2.75)
        pop(tv, yazi('durur?”', SERIF_I(190)), W / 2, 1220, t - 1.9, bitis=2.75)
    else:
        pop(tv, yazi('Artık cevabı', SANS(96)), W / 2, 860, t - 3.0)
        pop(tv, yazi('cebinizde.', SERIF_I(200), ALTIN), W / 2, 1040, t - 3.45)
    return tv

# 4–6: LOGO düşer
@sahne(4, 6)
def logo_sahne(t):
    tv = ZEMIN.copy()
    # altın halka dalgası
    u = cikis(t / 0.9)
    if u < 1:
        k = Image.new('RGBA', (W, H), (0, 0, 0, 0)); r = 200 + 700 * u
        ImageDraw.Draw(k).ellipse((W / 2 - r, 760 - r, W / 2 + r, 760 + r), outline=ALTIN + (round(220 * (1 - u)),), width=10)
        tv.alpha_composite(k)
    s = 1.0 + 0.6 * (1 - zipla(t / 0.35)) if t < 0.35 else 1 + 0.03 * darbe(t)
    lg = logo.resize((440, 440), Image.LANCZOS)
    koy(tv, lg, W / 2, 760, s * 1.0, yumusak(t / 0.06))
    kaydir_gel(tv, yazi('BAYİ UYGULAMASI', SANS(56), ALTIN), W / 2, 1110, t - 0.5)
    pop(tv, yazi('Satışı kapatan halı uygulaması', SANS6(46)), W / 2, 1200, t - 0.9)
    flas(tv, 0.9 * (1 - t / 0.12) if t < 0.12 else 0)
    return tv

# 6–13: 7 model, vuruşla kesme (her model 1 sn)
KELIME = ['Deri', 'Kürk', 'Rono', 'Patchwork', 'Her desende', 'Her renkte', 'Her ölçüde']
@sahne(6, 13)
def modeller(t):
    i = min(int(t), 6); y = t - i
    s = 1.0 + 0.10 * (1 - cikis(y / 0.25)) + 0.03 * y
    tv = tam_ekran(MODELLER[i], s).convert('RGBA')
    # alt koyu şerit + kelime
    serit = Image.new('RGBA', (W, 520), (0, 0, 0, 0)); ds = ImageDraw.Draw(serit)
    for yy in range(520): ds.line((0, yy, W, yy), fill=(10, 8, 6, round(220 * yy / 520)))
    tv.alpha_composite(serit, (0, H - 520))
    pop(tv, yazi(KELIME[i], SERIF_I(160) if i < 4 else SERIF_I(130), ALTIN if i < 4 else BEYAZ), W / 2, H - 260, y - 0.05)
    koy(tv, yazi('190+ MODEL', SANS(52), BEYAZ), W / 2, 170, 1, yumusak(t / 0.2))
    flas(tv, 0.55 * (1 - y / 0.1) if y < 0.1 else 0)
    return tv

# 13–14: bölüm kartı 01
@sahne(13, 14)
def kart1(t):
    tv = ZEMIN.copy(); numara_karti(tv, t, '01', 'Bütün koleksiyon', 'cebinizde'); return tv

# 14–20: katalog → model → ölçü telefonda, hızlı
KAT = bolum('katalog'); MOD = bolum('model'); OLC = bolum('olcu')
@sahne(14, 20)
def uygulama1(t):
    if t < 2.2:   # katalog kaydırma (5,3 sn → 2,2 sn)
        e = kare(KAT[min(len(KAT) - 1, int(t / 2.2 * len(KAT)))]); cap = [('Dokunun,', SANS(76), BEYAZ, 0.0), ('kaydırın', SERIF_I(120), ALTIN, 0.2)]; ct = t
    elif t < 3.5:
        e = kare(MOD[-1] if t > 2.6 else MOD[0]); cap = [('Modeli', SANS(76), BEYAZ, 0.0), ('açın', SERIF_I(120), ALTIN, 0.2)]; ct = t - 2.2
    else:
        e = kare(OLC[min(len(OLC) - 1, int((t - 3.5) / 2.5 * len(OLC)))]); cap = [('Ölçüyü', SANS(76), BEYAZ, 0.0), ('yazın', SERIF_I(120), ALTIN, 0.2)]; ct = t - 3.5
    tv = telefon(e, giris=min(1, t / 0.45), darbe=darbe(t) * 0.6)
    ust_yazi(tv, cap, ct); return tv

# 20–21: bölüm kartı 02
@sahne(20, 21)
def kart2(t):
    tv = ZEMIN.copy(); numara_karti(tv, t, '02', 'Müşterinize', '3B’de gösterin'); return tv

# 21–26: 3B hızlı (çevir → üstten → yandan → dön), her vuruşta kesme hissi
B3 = bolum('3b'); UST = bolum('3b_ust'); YAN = bolum('3b_yan'); DON = bolum('3b_don')
@sahne(21, 26)
def uc_b(t):
    if t < 2.0: e = kare(B3[min(len(B3) - 1, 25 + int(t / 2.0 * (len(B3) - 25)))]); cap = [('Parmağınızla', SANS(76), BEYAZ, 0), ('çevirin', SERIF_I(120), ALTIN, 0.2)]; ct = t
    elif t < 3.0: e = kare(UST[min(len(UST) - 1, int((t - 2) * len(UST)))]); cap = [('Üstten', SANS(76), BEYAZ, 0), ('bakın', SERIF_I(120), ALTIN, 0.2)]; ct = t - 2
    elif t < 4.0: e = kare(YAN[min(len(YAN) - 1, int((t - 3) * len(YAN)))]); cap = [('Kalınlığı', SANS(76), BEYAZ, 0), ('görün', SERIF_I(120), ALTIN, 0.2)]; ct = t - 3
    else: e = kare(DON[min(len(DON) - 1, int((t - 4) / 1.0 * len(DON) * 0.5))]); cap = [('Her yönden', SANS(76), BEYAZ, 0), ('gösterin', SERIF_I(120), ALTIN, 0.2)]; ct = t - 4
    tv = telefon(e, darbe=darbe(t)); ust_yazi(tv, cap, ct)
    if SURE - 21 - t < 0.6: tv = Image.blend(tv, Image.new('RGBA', (W, H), (0, 0, 0, 255)), yumusak((0.6 - (SURE - 21 - t)) / 0.6))
    return tv

for f in range(int(SURE * FPS)):
    t = f / FPS
    for bas, son, fn in SAHNELER:
        if bas <= t < son: A.ekle(fn(t - bas)); break
    else: A.ekle(Image.new('RGB', (W, H), (0, 0, 0)))
A.bitir(); print('kare', A.n)
