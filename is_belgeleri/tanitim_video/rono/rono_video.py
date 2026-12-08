# Rono renk uyumu videosu (20 sn, dikey 1080x1920): atölye çekimleri → katalog modeli → ZEMİN / BORDÜR değişimi → logo.
# Kullanım: python3 rono_video.py DURUM_KLASORU ATOLYE_KLASORU FONT_KLASORU ODA_RESMI CIKTI.mp4
import json, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
D, AT, F, ODA, OUT = sys.argv[1:6]
W, H, FPS = 1080, 1920, 30
LOGO = '/home/user/sifreli/uretim_takip/uretim/static/uretim/marka/logo.png'
ALTIN = (226, 194, 126); BEYAZ = (250, 246, 240); KOYU = (16, 14, 12)
def font(ad, b): return ImageFont.truetype(f'{F}/{ad}.ttf', b)
SANS = lambda b: font('plus-jakarta-sans-tam-700-normal', b)
SANS6 = lambda b: font('plus-jakarta-sans-tam-600-normal', b)
SERIF_I = lambda b: font('cormorant-garamond-tam-600-italic', b)
def yumusak(t): t = max(0, min(1, t)); return t * t * (3 - 2 * t)
def cikis(t): t = max(0, min(1, t)); return 1 - (1 - t) ** 3

_y = {}
def yazi(metin, f, renk=BEYAZ, aralik=0):
    a = (metin, f.path, f.size, renk, aralik)
    if a in _y: return _y[a]
    gen = int(f.getlength(metin) + aralik * len(metin)) + 60; yuk = int(f.size * 1.5) + 40
    im = Image.new('RGBA', (gen, yuk), (0, 0, 0, 0))
    def ciz(d, dx, dy, r):
        x = 30
        for ch in metin:
            d.text((x + dx, 20 + dy), ch, font=f, fill=r); x += f.getlength(ch) + aralik
    g = Image.new('RGBA', im.size, (0, 0, 0, 0)); ciz(ImageDraw.Draw(g), 0, 5, (0, 0, 0, 210))
    im.alpha_composite(g.filter(ImageFilter.GaussianBlur(9))); ciz(ImageDraw.Draw(im), 0, 0, renk)
    im = im.crop(im.getbbox()); _y[a] = im; return im
def koy(tv, im, cx, cy, s=1.0, a=1.0):
    if a <= 0: return
    s = min(s, (W - 60) / im.width)
    if abs(s - 1) > 0.004: im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.BICUBIC)
    if a < 1: im = im.copy(); im.putalpha(im.split()[3].point(lambda v: round(v * a)))
    tv.alpha_composite(im, (round(cx - im.width / 2), round(cy - im.height / 2)))
def pop(tv, im, cx, cy, t, sure=0.22):
    if t < 0: return
    c = 1.9; u = max(0, min(1, t / sure)); z = 1 + (c + 1) * (u - 1) ** 3 + c * (u - 1) ** 2
    koy(tv, im, cx, cy, 0.6 + 0.4 * z, yumusak(t / 0.08))
def hap(metin, f, renk=KOYU, zemin=ALTIN):
    """yuvarlak köşeli etiket"""
    g = int(f.getlength(metin)) + 64; y = int(f.size * 1.55)
    im = Image.new('RGBA', (g, y), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, g - 1, y - 1), y // 2, fill=zemin + (240,))
    d.text((32, y / 2), metin, font=f, fill=renk, anchor='lm'); return im

class Akis:
    def __init__(s):
        s.p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                                '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', OUT], stdin=subprocess.PIPE)
        s.n = 0
    def ekle(s, im): s.p.stdin.write(im.convert('RGB').tobytes()); s.n += 1
    def bitir(s): s.p.stdin.close(); s.p.wait()
A = Akis()

# ---------- 1) atölye: 4 çekim × 1 sn ----------
def kareler(yol, bas, sure, hiz=0.4):  # yavaş çekim (hareket ara karelerle akıcı), her dikiş görünsün (kullanıcı 2026-12-08)
    """çekimden bas'tan itibaren sure*hiz sn'lik bölüm, ekranı dolduracak biçimde (telefon dönüşü ffmpeg'de)"""
    n = round(sure * FPS)
    cmd = ['ffmpeg', '-loglevel', 'error', '-ss', str(bas), '-t', str(sure * hiz + 0.2), '-i', yol,
           '-vf', f'scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},minterpolate=fps=60:mi_mode=mci:mc_mode=aobmc:vsbmc=1,setpts=PTS/{hiz},fps={FPS}',
           '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    ham = subprocess.run(cmd, capture_output=True, check=True).stdout
    k = [Image.frombytes('RGB', (W, H), ham[i * W * H * 3:(i + 1) * W * H * 3]) for i in range(min(n, len(ham) // (W * H * 3)))]
    while len(k) < n: k.append(k[-1])
    return k
# (çekim, başlangıç sn, ekranda sn): dikiş anları + zımbanın iki vuruşu (3,02 ve 4,46 sn'deki)
CEKIM = [('IMG_3845.mov', 1.0, 2.0), ('IMG_3846.mov', 4.6, 2.0), ('IMG_3848.mov', 8.5, 2.0), ('IMG_3847.mov', 2.85, 1.0), ('IMG_3847.mov', 4.29, 1.0)]
HIZ = 0.4  # bütün giriş ağır çekim (kullanıcı 2026-12-08)
# çekimlerin kendi makine sesi (gerçek hız), her parça ayrı ayrı aynı güce getirilir
SR = 48000; ses_parca = []
# çekimin kendi sesi görüntüyle aynı oranda yavaşlatılır (rubberband: ses tonu korunur, iğne/zımba vuruşu keskin kalır)
for ad, bas, GIRIS in CEKIM:
    ham = subprocess.run(['ffmpeg', '-loglevel', 'error', '-ss', str(bas), '-t', str(GIRIS * HIZ + 0.1), '-i', f'{AT}/{ad}', '-vn', '-ac', '1', '-ar', str(SR),
                          '-af', f'highpass=f=90,rubberband=tempo={HIZ}:transients=crisp:detector=percussive,equalizer=f=2500:t=q:w=1.2:g=4',
                          '-f', 's16le', '-'], capture_output=True, check=True).stdout
    x = np.frombuffer(ham, np.int16).astype(np.float32) / 32768
    # vuruş belirginleştirici: her iğne / zımba vuruşu öne çıksın, aradaki motor uğultusu kısılsın
    def zarf(sig, ms):
        n = max(1, int(ms / 1000 * SR)); return np.convolve(np.abs(sig), np.ones(n) / n, 'same') + 1e-6
    hizli, yavas = zarf(x, 4), zarf(x, 80)
    g = np.clip((hizli / yavas) ** 1.8, 0.2, 5.0); g = np.convolve(g, np.ones(int(0.002 * SR)) / int(0.002 * SR), 'same')
    x = x * g
    x = x / (np.max(np.abs(x)) + 1e-9) * (0.95 if 'IMG_3847' in ad else 0.8)  # zımba vuruşu en güçlü
    n_ = int(GIRIS * SR); x = np.pad(x, (0, max(0, n_ - len(x))))[:n_]; k = int(0.06 * SR)
    x[:k] *= np.linspace(0, 1, k) ** 0.5; x[-k:] *= np.linspace(1, 0, k) ** 0.5; ses_parca.append(x)
ses = np.concatenate(ses_parca)
# aynı odada geçiyormuş gibi: hafif yankı, parçalar birbirine karışsın
for gec, g in ((0.043, 0.28), (0.071, 0.2), (0.113, 0.14), (0.19, 0.08)):
    d = int(gec * SR); ses[d:] += g * ses[:-d].copy()
np.save(OUT.replace('.mp4', '_atolye.npy'), ses)
onceki = None; t_bas = 0.0
for j, (ad, bas, GIRIS) in enumerate(CEKIM):
    for f, im in enumerate(kareler(f'{AT}/{ad}', bas, GIRIS)):
        t = t_bas + f / FPS; y = f / FPS
        s = 1.05 - 0.05 * y / GIRIS  # hafif yaklaşma hissi
        im = im.resize((round(W * s), round(H * s)), Image.BICUBIC).crop(((round(W * s) - W) // 2, (round(H * s) - H) // 2, (round(W * s) - W) // 2 + W, (round(H * s) - H) // 2 + H))
        tv = im.convert('RGBA')
        alt = Image.new('RGBA', (W, 700), (0, 0, 0, 0)); da = ImageDraw.Draw(alt)
        for yy in range(700): da.line((0, yy, W, yy), fill=(8, 6, 4, round(200 * yy / 700)))
        tv.alpha_composite(alt, (0, H - 700))
        pop(tv, yazi('Atölyemizde,', SANS(80)), W / 2, H - 420, t - 0.15)
        pop(tv, yazi('el emeğiyle', SERIF_I(150), ALTIN), W / 2, H - 280, t - 0.5)
        gk = 0.25 if GIRIS > 1.5 else 0.08
        if j and y < gk: tv = Image.blend(onceki, tv, y / gk)  # yumuşak geçiş
        if f == round(GIRIS * FPS) - 1: onceki = tv
        A.ekle(tv)
    t_bas += GIRIS

# ---------- 2) Rono: katalog → zemin → bordür ----------
oda = Image.open(ODA).convert('RGB')
ZEMIN = oda.crop((0, 1400, oda.width, oda.height)).resize((W, H), Image.BICUBIC).point(lambda v: round(v * 0.62)).convert('RGBA')
ust = Image.new('RGBA', (W, 520), (0, 0, 0, 0)); du = ImageDraw.Draw(ust)
for yy in range(520): du.line((0, yy, W, yy), fill=(8, 6, 4, round(215 * (1 - yy / 520) ** 0.8)))
ZEMIN.alpha_composite(ust)
durum = json.load(open(f'{D}/durumlar.json'))
HALI = [Image.open(f'{D}/{d["n"]:02d}.png').convert('RGBA') for d in durum]
HW, HH = HALI[0].size; HX, HY = (W - HW) // 2, 455
golge = Image.new('L', (W, H), 0); golge.paste(HALI[0].split()[3], (HX + 16, HY + 26))
golge = golge.filter(ImageFilter.GaussianBlur(26)).point(lambda v: round(v * 0.75))
ZEMIN.paste((10, 6, 2, 255), (0, 0), golge)
yy_, xx_ = np.mgrid[0:HH, 0:HW]
UZAK = np.maximum(np.abs(xx_ - HW / 2) / (HW / 2), np.abs(yy_ - HH / 2) / (HH / 2))  # 0 orta → 1 kenar (dikdörtgen)
def fark_maskesi(a, b):
    x = np.abs(np.asarray(a, np.int16)[..., :3] - np.asarray(b, np.int16)[..., :3]).sum(2) > 45
    m = Image.fromarray((x * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))
    # desenli/dokulu malzemede fark leke leke çıkar: bölgeyi tek parça yap (kapat + delikleri doldur + kırıntıyı at),
    # yoksa altın çizgi bütün ortaya leke olarak yayılır
    m = m.filter(ImageFilter.MaxFilter(25)).filter(ImageFilter.MinFilter(25))
    m = m.filter(ImageFilter.MinFilter(15)).filter(ImageFilter.MaxFilter(15))
    d = Image.new('L', (m.width + 2, m.height + 2), 0); d.paste(m, (1, 1))
    ImageDraw.floodfill(d, (0, 0), 128)
    m = d.crop((1, 1, m.width + 1, m.height + 1)).point(lambda q: 0 if q == 128 else 255)
    return m
def kenar_cizgisi(m):
    k = Image.fromarray(np.clip(np.asarray(m.filter(ImageFilter.MaxFilter(7)), np.int16) - np.asarray(m.filter(ImageFilter.MinFilter(7)), np.int16), 0, 255).astype(np.uint8))
    return k.filter(ImageFilter.GaussianBlur(2))
GECIS = {}
for i in range(1, len(durum)):
    if durum[i]['tip'] in ('zemin', 'bordur', 'ikisi'):
        m = fark_maskesi(HALI[i - 1], HALI[i]); GECIS[i] = (m, kenar_cizgisi(m))
BAS = yazi('RONO SERİSİ', SANS(46), ALTIN, aralik=10)
BAS2 = yazi('Halını sen tasarla', SERIF_I(118), ALTIN)
def rono_kare(i, y, sure):
    """i: durum, y: durum başından beri geçen sn"""
    d = durum[i]; tv = ZEMIN.copy(); yeni = HALI[i]
    gs = min(0.4, sure * 0.55)  # geçiş süresi
    if i > 0 and y < gs and d['tip'] in GECIS:
        p = cikis(y / gs); eski = np.asarray(HALI[i - 1], np.float32); ye = np.asarray(yeni, np.float32)
        if d['tip'] == 'zemin': a = np.clip((p * 1.15 - UZAK) / 0.12, 0, 1)        # ortadan dışa
        elif d['tip'] == 'bordur': a = np.clip((UZAK - (1 - p * 1.15)) / 0.12, 0, 1)  # kenardan içe
        else: a = np.full(UZAK.shape, p)
        h = Image.fromarray((eski * (1 - a[..., None]) + ye * a[..., None]).astype(np.uint8), 'RGBA')
    elif i > 0 and y < 0.15 and d['tip'] == 'katalog':  # model değişimi: kısa geçiş
        h = Image.blend(HALI[i - 1], yeni, y / 0.15)
    else: h = yeni
    s = 1.0 if d['tip'] != 'katalog' else 0.965 + 0.035 * cikis(y / 0.3)
    if s != 1: h2 = h.resize((round(HW * s), round(HH * s)), Image.BICUBIC); tv.alpha_composite(h2, (HX + (HW - h2.width) // 2, HY + (HH - h2.height) // 2))
    else: tv.alpha_composite(h, (HX, HY))
    if i in GECIS and d['tip'] != 'ikisi':  # değişen bölgenin altın çizgisi
        a = max(0.0, 1 - max(0, y - gs) / 0.45) if y > gs * 0.5 else y / (gs * 0.5)
        if a > 0:
            c = GECIS[i][1].point(lambda v: round(min(255, v * 2.2) * a))
            parl = Image.new('RGBA', (HW, HH), ALTIN + (255,)); parl.putalpha(c); tv.alpha_composite(parl, (HX, HY))
            parl.putalpha(c.filter(ImageFilter.GaussianBlur(10))); tv.alpha_composite(parl, (HX, HY))
    koy(tv, BAS, W / 2, 120); koy(tv, BAS2, W / 2, 250)
    return tv
t0 = A.n
for i, d in enumerate(durum):
    for f in range(round(d['sure'] * FPS)): A.ekle(rono_kare(i, f / FPS, d['sure']))

# ---------- 2b) Canva yapay zekâ klibi: halı döşenmiş salonda (isteğe bağlı, ortam değişkeni ODA_KLIP) ----------
import os
klip = os.environ.get('ODA_KLIP')
if klip:
    son_rono = rono_kare(len(durum) - 1, durum[-1]['sure'], durum[-1]['sure'])
    ham = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', klip, '-vf', f'fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}',
                          '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, check=True).stdout
    nk = len(ham) // (W * H * 3)
    for f in range(nk):
        im = Image.frombytes('RGB', (W, H), ham[f * W * H * 3:(f + 1) * W * H * 3]).convert('RGBA')
        if f < 9: im = Image.blend(son_rono, im, f / 9)
        A.ekle(im)

# ---------- 3) kapanış ----------
logo = Image.open(LOGO).convert('RGBA').resize((420, 420), Image.LANCZOS)
son = HALI[-1]
for f in range(round(4.5 * FPS)):
    t = f / FPS; tv = Image.new('RGBA', (W, H), KOYU + (255,))
    isik = Image.new('L', (W, H), 0); ImageDraw.Draw(isik).ellipse((-300, 200, W + 300, H - 300), fill=70)
    tv.paste((70, 54, 34), (0, 0), isik.filter(ImageFilter.GaussianBlur(240)))
    sz = 1 + 0.5 * (1 - min(1, t / 0.35)) ** 2
    koy(tv, logo, W / 2, 640, sz, yumusak(t / 0.12))
    pop(tv, yazi('Halını tasarla,', SERIF_I(140)), W / 2, 1000, t - 0.4)
    pop(tv, yazi('odanda gör.', SERIF_I(140), ALTIN), W / 2, 1150, t - 0.8)
    pop(tv, yazi('www.biennafur.com', SANS(54), ALTIN), W / 2, 1420, t - 1.3)
    if t < 0.1: tv.alpha_composite(Image.new('RGBA', (W, H), (255, 248, 235, round(200 * (1 - t / 0.1)))))
    if t > 3.9: tv = Image.blend(tv, Image.new("RGBA", (W, H), (0, 0, 0, 255)), yumusak((t - 3.9) / 0.6))
    A.ekle(tv)
A.bitir(); print('kare', A.n, 'sn', A.n / FPS)
