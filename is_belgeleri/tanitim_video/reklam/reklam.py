# Bayiye reklam (dikey 1080x1920, 30 fps): müziğin vuruşuna göre kesme, büyük hareketli yazılar, koyu + altın.
# Kullanım: python3 reklam.py SCRATCH_VIDEO_KLASORU FONT_KLASORU CIKTI.mp4 [SURE_SN]
# Müzik ve ses ayrı eklenir (ffmpeg). 120 BPM: vuruş 0,5 sn, ölçü 2 sn.
import json, subprocess, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import ar_sahne
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
S, F, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
SURE = float(sys.argv[4]) if len(sys.argv) > 4 else 125.5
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
    olcek = min(olcek, (W - 70) / im.width)  # yazı/resim ekran dışına taşmasın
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
MODELLER = [m.rotate(-90, expand=True) if m.width > m.height else m for m in MODELLER]  # yatay resim dik çevrilir
MODEL_TAM = [tam_ekran(m) for m in MODELLER]
logo = Image.open(LOGO).convert('RGBA')
film = json.load(open(f'{S}/film3.json'))
def bolum(ad): return [k['ad'] for k in film if k['bolum'] == ad]
_kare = {}
def kare(yol):
    if yol not in _kare:
        if len(_kare) > 60: _kare.clear()
        im = Image.open(yol).convert('RGB')
        if yol.endswith('adim3/0461.jpg'):  # deneme sunucusunun adresi yerine gerçek adres
            d = ImageDraw.Draw(im); d.rectangle((112, 902, 1058, 988), fill=(255, 255, 255))
            d.text((126, 945), 'https://uretim.biennafur.com/gor/f7RDUpGBtu', font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 40), fill=(20, 20, 20), anchor='lm')
        _kare[yol] = im.resize((EG, EY), Image.LANCZOS)
    return _kare[yol]

# telefon çerçevesi
EG = 860; EY = round(1992 * EG / 1170)
PX, PY = (W - EG) // 2, 382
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
def zaman(bas, son):
    """kadın sesine göre zaman çizelgesi (2026-12-08): ilk tasarımdaki saniyeler → sesli sürüm"""
    YENI = {0: (0, 5.5), 4: (5.5, 9), 6: (9, 18), 13: (18, 19.5), 14: (19.5, 25.5), 20: (25.5, 26.5), 21: (26.5, 38.5)}
    return YENI.get(bas, (bas + 10.5, son + 10.5))
def sahne(bas, son):
    bas, son = zaman(bas, son)
    def kaydet(fn): SAHNELER.append((bas, son, fn)); return fn
    return kaydet

# 0–4: KANCA — halılar vuruşta değişir, soru belirir
KANCA = MODELLER + [MODELLER[0]]
KANCA_TAM = [tam_ekran(m) for m in KANCA]
@sahne(0, 4)
def kanca(t):
    i = int(t / VURUS) % len(KANCA); y = (t % VURUS) / VURUS
    tv = karart(KANCA_TAM[i], 0.62 if t < 3.3 else 0.82).convert('RGBA')
    if t < 3.3:
        pop(tv, yazi('Müşteriniz soruyor:', SANS(70), ALTIN), W / 2, 620, t - 0.15, bitis=3.05)
        pop(tv, yazi('“Evimde', SERIF_I(190)), W / 2, 860, t - 1.0, bitis=3.05)
        pop(tv, yazi('nasıl', SERIF_I(190)), W / 2, 1040, t - 1.55, bitis=3.05)
        pop(tv, yazi('durur?”', SERIF_I(190)), W / 2, 1220, t - 2.0, bitis=3.05)
    else:
        pop(tv, yazi('Artık cevabı', SANS(96)), W / 2, 860, t - 3.4)
        pop(tv, yazi('cebinizde.', SERIF_I(200), ALTIN), W / 2, 1040, t - 3.9)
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
    adim = 9.0 / 7; i = min(int(t / adim), 6); y = (t - i * adim) / adim
    s = 0.92 + 0.08 * cikis(y / 0.35)  # küçükten tam boya; kenarlar kesilmez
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

# 21–28: 3B hızlı (çevir → üstten → yandan → dön)
B3 = bolum('3b'); UST = bolum('3b_ust'); YAN = bolum('3b_yan'); DON = bolum('3b_don')
def sira(liste, u, bas=0):
    return kare(liste[min(len(liste) - 1, bas + int(max(0, u) * (len(liste) - bas)))])
def iki(a, b): return [(a, SANS(76), BEYAZ, 0.0), (b, SERIF_I(120), ALTIN, 0.2)]
@sahne(21, 28)
def uc_b(t):
    if t < 5.0: e = sira(B3, t / 5.0, 25); cap = iki('Parmağınızla', 'çevirin'); ct = t
    elif t < 6.0: e = sira(UST, (t - 5) / 1.0); cap = iki('Üstten', 'bakın'); ct = t - 5
    elif t < 8.0: e = sira(YAN, (t - 6) / 2.0); cap = iki('Kalınlığı', 'görün'); ct = t - 6
    else: e = sira(DON, (t - 8) / 4.0); cap = iki('Her yönden', 'gösterin'); ct = t - 8
    tv = telefon(e, darbe=darbe(t)); ust_yazi(tv, cap, ct); return tv

# 28–30: kart 03
@sahne(28, 30)
def kart3(t):
    tv = ZEMIN.copy(); numara_karti(tv, t, '03', 'Müşterinizin', 'odasında'); return tv

# 30–32.5: Odamda gör'e dokun → sayfa açılır
ODA = [k for k in film if k['bolum'] == 'odamda']
@sahne(30, 32.5)
def odamda(t):
    if t < 1.2:
        k = ODA[1]; isaret = None
        if ODA[0].get('dokun'): x, y = ODA[0]['dokun']; isaret = (x * EG / 390, y * EG / 390, yumusak(t / 1.0))
        tv = telefon(kare(ODA[0]['ad']), giris=min(1, t / 0.4), isaret=isaret)
    else: tv = telefon(kare(ODA[2]['ad']), darbe=darbe(t) * 0.5)
    ust_yazi(tv, iki('“Odamda Gör”e', 'dokunun'), t); return tv

# Odamda gör: tam ekran oda sahnesi
oda = Image.open(f'{S}/ref/oda_tasarim.png').convert('RGB'); OW, OH = oda.size; ORAN = W / H
kose = [(x * 3, y * 3) for x, y in [(178, 505), (392, 520), (446, 785), (98, 765)]]; merkez = (sum(p[0] for p in kose) / 4, sum(p[1] for p in kose) / 4)
def kirp(img, cx, cy, z):
    w = OW / z; h = w / ORAN
    if h > OH: h = OH; w = h * ORAN
    x0 = min(max(cx - w / 2, 0), OW - w); y0 = min(max(cy - h / 2, 0), OH - h)
    return img.resize((W, H), Image.BICUBIC, box=(x0, y0, x0 + w, y0 + h)), (x0, y0, w / W)
_ar = {}
def ar_kare(dosya, altin, t, sure, ust, alt, etiket):
    if dosya not in _ar:
        hali = ar_sahne.kenar_temizle(Image.open(dosya).convert('RGBA'), altin)
        _ar[dosya] = (hali, ar_sahne.yerlestir(oda, hali, kose))
    hali, tam = _ar[dosya]
    yol = [(0.0, (816, OH * 0.63, 1.20)), (2.4, (816, OH * 0.64, 1.21)), (3.6, (816, OH * 0.64, 1.21)),
           (sure, (816, OH * 0.66, 1.26))]  # halının tamamı görünür, sağ üstteki cam kapı hep kadraj dışında
    for (t0, a), (t1, b) in zip(yol, yol[1:]):
        if t <= t1: u = yumusak((t - t0) / max(t1 - t0, 1e-6)); cx, cy, z = (a[i] + (b[i] - a[i]) * u for i in range(3)); break
    if t < 2.4: kaynak = oda
    elif t < 3.4:
        u = cikis((t - 2.4) / 1.0); s = 1 + 0.10 * (1 - u)
        k2 = [(merkez[0] + (x - merkez[0]) * s, merkez[1] + (y - merkez[1]) * s) for x, y in kose]
        kaynak = Image.blend(oda, ar_sahne.yerlestir(oda, hali, k2), min(1, u * 1.3))
    else: kaynak = tam
    ekran, (x0, y0, ol) = kirp(kaynak, cx, cy, z); tv = ekran.convert('RGBA')
    if t < 2.6:  # tarama halkası
        mx, my = (merkez[0] - x0) / ol, (merkez[1] - y0) / ol
        kat = Image.new('RGBA', tv.size, (0, 0, 0, 0)); dd = ImageDraw.Draw(kat)
        for i in range(2):
            ph = (t * 1.1 + i * 0.5) % 1; r = 50 + 230 * ph; a = round(230 * (1 - ph))
            dd.ellipse((mx - r, my - r * 0.42, mx + r, my + r * 0.42), outline=(255, 255, 255, a), width=6)
        tv.alpha_composite(kat)
        pop(tv, yazi('Telefonu yere doğru tutun', SANS(46)), W / 2, 240, t - 0.2, bitis=2.3)
    else:
        # üstte koyu degrade + yazılar
        serit = Image.new('RGBA', (W, 560), (0, 0, 0, 0)); ds = ImageDraw.Draw(serit)
        for yy in range(560): ds.line((0, yy, W, yy), fill=(10, 8, 6, round(190 * (1 - yy / 560))))
        tv.alpha_composite(serit)
        pop(tv, yazi(ust, SANS(80)), W / 2, 170, t - 2.9)
        pop(tv, yazi(alt, SERIF_I(130), ALTIN), W / 2, 300, t - 3.2)
        koy(tv, yazi(etiket, SANS6(40)), W / 2, H - 230, 1, yumusak((t - 4.0) / 0.4))
        if t < 2.75: flas(tv, 0.6 * (1 - (t - 2.4) / 0.35))
    koy(tv, yazi('Temsilî görüntü', SANS6(30), (235, 230, 222)), W - 190, H - 70, 1, 0.8)
    return tv
@sahne(32.5, 46)
def ar1(t): return ar_kare(f'{S}/kesik/DPT-539.webp', False, t, 13.5, 'Gerçek ölçüsünde,', 'gerçek odasında', 'Dana Patchwork · DPT-539 · 200 × 300 cm')

# 46–47.5: kart 04
@sahne(46, 47.5)
def kart4(t):
    tv = ZEMIN.copy(); numara_karti(tv, t, '04', 'WhatsApp’tan', 'gönderin'); return tv
GON = [k for k in film if k['bolum'] == 'gonder']
@sahne(47.5, 50)
def gonder(t):
    k = GON[-1]; e = kare(k['ad'])
    # 'WhatsApp'ta gönder' düğmesine dokunma (ekran koordinatı: kayıttan)
    isaret = (EG * 0.33, EY * 0.57, yumusak((t - 0.8) / 1.2)) if t > 0.8 else None
    tv = telefon(e, giris=min(1, t / 0.4), isaret=isaret); ust_yazi(tv, iki('Bağlantıyı', 'gönderin'), t); return tv

# 50–52.5: sohbet balonu (genel mesajlaşma görünümü, marka yok)
kesik_dpt = Image.open(f'{S}/kesik/DPT-539.webp').convert('RGBA')
@sahne(50, 52.5)
def balon(t):
    tv = ZEMIN.copy()
    pop(tv, yazi('Müşteriniz', SANS(76)), W / 2, 200, t)
    pop(tv, yazi('kendi evinde açar', SERIF_I(120), ALTIN), W / 2, 330, t - 0.2)
    u = zipla((t - 0.3) / 0.35)
    if t > 0.3:
        b = Image.new('RGBA', (760, 760), (0, 0, 0, 0)); d = ImageDraw.Draw(b)
        d.rounded_rectangle((0, 0, 759, 759), 46, fill=(248, 244, 238, 255))
        h = kesik_dpt.copy(); h.thumbnail((700, 470)); bg = Image.new('RGBA', (712, 490), (232, 224, 214, 255)); bg.alpha_composite(h, ((712 - h.width) // 2, (490 - h.height) // 2))
        m = Image.new('L', bg.size, 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, bg.width - 1, bg.height - 1), 30, fill=255)
        b.paste(bg, (24, 24), m)
        d.text((40, 540), 'Halınızı odanızda görün', font=SANS(40), fill=(30, 27, 24))
        d.text((40, 598), 'DPT-539 · 200 × 300 cm', font=SANS6(32), fill=(110, 100, 90))
        d.text((40, 660), 'uretim.biennafur.com', font=SANS6(30), fill=KOYU_ALTIN)
        koy(tv, b, W / 2, 1050, 0.6 + 0.4 * u, yumusak((t - 0.3) / 0.15))
    if t > 1.2:
        pop(tv, yazi('Giriş gerekmez · Uygulama gerekmez', SANS6(42), BEYAZ), W / 2, 1560, t - 1.2)
    return tv
@sahne(52.5, 55)
def musteri_tel(t):
    tv = telefon(kare(ODA[-1]['ad']), giris=min(1, t / 0.4), darbe=darbe(t) * 0.5)
    ust_yazi(tv, iki('O da kendi', 'odasında görür'), t); return tv

# 55–56.5: kart 05
@sahne(55, 56.5)
def kart5(t):
    tv = ZEMIN.copy(); numara_karti(tv, t, '05', 'Birlikte', 'tasarlayın'); return tv
def film_bolum(ad): return [k for k in film if k['bolum'] == ad]
def oynat(liste, t, sure, ilk=0):
    """kayıttaki süreleri sure'ye sıkıştırarak oynatır; dokunma halkası dahil"""
    top = sum(k['sure'] for k in liste[ilk:]); hedef = t / sure * top; acc = 0
    for k in liste[ilk:]:
        if acc + k['sure'] >= hedef:
            isaret = None
            if k.get('dokun'): isaret = (k['dokun'][0] * EG / 390, k['dokun'][1] * EG / 390, yumusak((hedef - acc) / k['sure']))
            return kare(k['ad']), isaret
        acc += k['sure']
    return kare(liste[-1]['ad']), None
TAS = film_bolum('tasarla'); ZEM = film_bolum('zemin'); BOR = film_bolum('bordur'); OL2 = film_bolum('olcu2'); B32 = film_bolum('3b2'); SEC = film_bolum('secim')
def tel_sahne(liste, sure, ust, alt, ilk=0, giris=False):
    def fn(t):
        e, isaret = oynat(liste, t, sure, ilk)
        tv = telefon(e, giris=min(1, t / 0.4) if giris else 1, darbe=darbe(t) * 0.5, isaret=isaret); ust_yazi(tv, iki(ust, alt), t); return tv
    return fn
sahne(56.5, 58)(tel_sahne(TAS, 1.5, 'Bir model', 'seçin', giris=True))
sahne(58, 61)(tel_sahne(ZEM, 3.0, 'Zemini', 'seçin'))
sahne(61, 63.5)(tel_sahne(BOR, 2.5, 'Bordürü', 'seçin'))
sahne(63.5, 65.5)(tel_sahne(OL2, 2.0, 'Ölçüyü', 'seçin'))
sahne(65.5, 69)(tel_sahne(B32, 3.5, 'Tasarımınız', '3B’de', ilk=30))
@sahne(69, 75)
def ar2(t): return ar_kare(f'{S}/ref/tasarim_1400.webp', True, t, 6.0, 'Hem de', 'odanızda', 'BNA-019 · 200 × 290 cm')
sahne(75, 77.5)(tel_sahne(SEC, 2.5, 'Tek dokunuşla', 'sipariş', giris=True))

# 77.5–79: kart 06
@sahne(77.5, 79)
def kart6(t):
    tv = ZEMIN.copy(); numara_karti(tv, t, '06', 'Siparişiniz', 'nerede?'); return tv
film4 = json.load(open(f'{S}/film4.json'))
SIP = [k for k in film4 if k['bolum'] == 'siparis']; MES = [k for k in film4 if k['bolum'] == 'mesaj']
sahne(79, 85)(tel_sahne(SIP, 6.0, 'Her adım', 'telefonunuzda', giris=True))
sahne(85, 91)(tel_sahne(MES, 6.0, 'Atölyeye', 'yazın', giris=False))

# 91–97: özet — vuruşta değişen resimler + büyük sözcük
OZET = [('Katalog', kare(KAT[40])), ('3B', kare(B3[120])), ('Odamda gör', None), ('WhatsApp', kare(GON[-1]['ad'])),
        ('Tasarım', kare(BOR[-1]['ad'])), ('Takip', kare(SIP[-1]['ad']))]
@sahne(91, 97)
def ozet(t):
    i = min(int(t), 5); y = t - i; sozcuk, e = OZET[i]
    if e is None: tv = ar_kare(f'{S}/kesik/DPT-539.webp', False, 9.0, 13.5, '', '', '')
    else:
        tv = ZEMIN.copy(); s = 0.93 + 0.07 * cikis(y / 0.3)
        st = telefon(e).resize((round(W * s), round(H * s)), Image.BICUBIC)
        tv.alpha_composite(st, ((W - st.width) // 2, (H - st.height) // 2))
    tv = karart(tv.convert('RGB'), 0.5).convert('RGBA')
    pop(tv, yazi(sozcuk, SERIF_I(220), ALTIN), W / 2, H / 2, y - 0.02)
    flas(tv, 0.5 * (1 - y / 0.1) if y < 0.1 else 0)
    return tv
@sahne(97, 101)
def slogan(t):
    tv = ZEMIN.copy()
    pop(tv, yazi('Daha az anlatın,', SANS(96)), W / 2, 820, t - 0.1)
    pop(tv, yazi('daha çok satın.', SERIF_I(170), ALTIN), W / 2, 1000, t - 0.9)
    return tv
@sahne(101, 115)
def kapanis(t):
    tv = ZEMIN.copy()
    s = 1.0 + 0.5 * (1 - zipla(t / 0.4)) if t < 0.4 else 1
    koy(tv, logo.resize((400, 400), Image.LANCZOS), W / 2, 560, s, yumusak(t / 0.1))
    if t < 7:
        pop(tv, yazi('Bienna Fur', SERIF(150)), W / 2, 900, t - 0.4)
        pop(tv, yazi('bayisi olun', SERIF_I(150), ALTIN), W / 2, 1060, t - 0.8)
        kaydir_gel(tv, yazi('Satışınızı büyütün.', SANS6(56)), W / 2, 1260, t - 1.4)
        kaydir_gel(tv, yazi('www.biennafur.com', SANS(60), ALTIN), W / 2, 1480, t - 2.0, yon=-1)
    else:
        u = t - 7
        pop(tv, yazi('Halını tasarla,', SERIF_I(140)), W / 2, 920, u)
        pop(tv, yazi('odanda gör.', SERIF_I(140), ALTIN), W / 2, 1070, u - 0.5)
        kaydir_gel(tv, yazi('www.biennafur.com', SANS(56), ALTIN), W / 2, 1400, u - 1.2)
    if t < 0.12: flas(tv, 0.8 * (1 - t / 0.12))
    if 14 - t < 1.2: tv = Image.blend(tv, Image.new('RGBA', (W, H), (0, 0, 0, 255)), yumusak((1.2 - (14 - t)) / 1.2))
    return tv

BASLA = float(os.environ.get('BASLA', 0)); BITIS = float(os.environ.get('BITIS', SURE))
for f in range(int(BASLA * FPS), int(min(SURE, BITIS) * FPS)):
    t = f / FPS
    for bas, son, fn in SAHNELER:
        if bas <= t < son: A.ekle(fn(t - bas)); break
    else: A.ekle(Image.new('RGB', (W, H), (0, 0, 0)))
A.bitir(); print('kare', A.n)
