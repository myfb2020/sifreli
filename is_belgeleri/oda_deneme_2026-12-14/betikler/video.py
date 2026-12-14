"""Oda denemesi: resimler + kısa video (halı değişir, duvar rengi değişir, akşam olur, halıya yaklaşır).
Kullanım: video.py IS_KLASORU HALI_KLASORU CIKIS_KLASORU"""
import sys, subprocess, numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from yerlestir import yukle, hali_oku, olustur
S, HK, O = sys.argv[1:4]
d = yukle(S); H, W = d['b1'].shape[:2]
duvar = cv2.imread(f'{S}/duvar.png', 0).astype(np.float32) / 255
wgun = np.median(d['b2'][duvar > 0.9], axis=0).astype(np.float32)  # gündüz duvar rengi (BGR)
RENK = {'beyaz': None, 'adacayi': (156, 164, 142), 'vizon': (156, 136, 118), 'gece': (92, 104, 122)}  # RGB
def boya(im, ad):
    if RENK[ad] is None: return im
    hedef = np.float32(RENK[ad][::-1])
    yeni = im.astype(np.float32) * (hedef / wgun)[None, None, :]
    a = duvar[..., None]
    return np.clip(im * (1 - a) + yeni * a, 0, 255).astype(np.uint8)
hali = {k: hali_oku(f'{HK}/{k}.png') for k in ('asil', 'zemin2')}
taban = {}
def resim(h, dv, z):
    if (h, z) not in taban: taban[(h, z)] = olustur(d, hali[h], z)
    return boya(taban[(h, z)], dv)
SAHNE = [  # (bitiş sn, halı, duvar, zaman, yazı)
    (3.5, 'asil', 'beyaz', 'gun', 'BNA-002 · 200 × 300 cm'),
    (6.5, 'zemin2', 'beyaz', 'gun', 'Zemin rengi değişti: BN02'),
    (9.5, 'zemin2', 'adacayi', 'gun', 'Duvar: adaçayı yeşili'),
    (12.5, 'zemin2', 'vizon', 'gun', 'Duvar: vizon'),
    (16.0, 'zemin2', 'vizon', 'aksam', 'Akşam ışığı'),
    (20.5, 'zemin2', 'vizon', 'aksam', 'Yakından'),
]
GECIS = 0.8; FPS = 30; OW, OH = 1080, 1350
kare = {i: resim(*s[1:4]) for i, s in enumerate(SAHNE)}
for i, s in enumerate(SAHNE[:5]):
    cv2.imwrite(f'{O}/resim_{i + 1}_{s[1]}_{s[2]}_{s[3]}.jpg', kare[i], [cv2.IMWRITE_JPEG_QUALITY, 90])
yazi = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 34)
kucuk = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 24)
def etiket(img, metin, gor):
    if gor <= 0: return img
    p = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).convert('RGBA'); k = Image.new('RGBA', p.size)
    dr = ImageDraw.Draw(k); x0, y0, x1, y1 = dr.textbbox((0, 0), metin, font=yazi)
    w, h = x1 - x0 + 56, y1 - y0 + 30; x = (OW - w) // 2; y = OH - h - 60
    dr.rounded_rectangle((x, y, x + w, y + h), h // 2, fill=(20, 18, 16, int(190 * gor)))
    dr.text((x + 28 - x0, y + 15 - y0), metin, font=yazi, fill=(236, 214, 160, int(255 * gor)))
    ust = 'Bienna Fur · Odada gör (deneme)'; ux1, uy1 = dr.textbbox((0, 0), ust, font=kucuk)[2:]
    dr.rounded_rectangle((14, 14, 34 + ux1, 30 + uy1), 10, fill=(20, 18, 16, 150))
    dr.text((24, 20), ust, font=kucuk, fill=(255, 255, 255, 230))
    return cv2.cvtColor(np.asarray(Image.alpha_composite(p, k).convert('RGB')), cv2.COLOR_RGB2BGR)
# kamera: yavaş yaklaşma, sonunda halıya
hali_merkez = d['kose'].mean(0)
def kamera(t):
    if t < 16: z = 1 + 0.10 * t / 16; cx, cy = W / 2, H * 0.52 + (H * 0.04) * t / 16
    else:
        u = min(1, (t - 16) / 3.5); u = u * u * (3 - 2 * u)
        z = 1.10 + 0.75 * u; cx = W / 2 + (hali_merkez[0] - W / 2) * u; cy = H * 0.56 + (hali_merkez[1] + 40 - H * 0.56) * u
    cw = W / z; ch = cw * OH / OW
    if ch > H / 1.0: ch = H; cw = ch * OW / OH
    cx = min(max(cx, cw / 2), W - cw / 2); cy = min(max(cy, ch / 2), H - ch / 2)
    return cx - cw / 2, cy - ch / 2, cw / OW
toplam = SAHNE[-1][0]
ff = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{OW}x{OH}', '-r', str(FPS), '-i', '-',
                       '-c:v', 'libx264', '-preset', 'slow', '-crf', '19', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', f'{O}/odada_gor_deneme.mp4'], stdin=subprocess.PIPE)
bas = 0
for n in range(int(toplam * FPS)):
    t = n / FPS
    i = next(j for j, s in enumerate(SAHNE) if t < s[0]); s0 = 0 if i == 0 else SAHNE[i - 1][0]
    img = kare[i].astype(np.float32)
    gc = 1.4 if SAHNE[i][3] != SAHNE[i - 1][3] else GECIS
    if i > 0 and t - s0 < gc:
        u = (t - s0) / gc; u = u * u * (3 - 2 * u)
        img = kare[i - 1] * (1 - u) + img * u
    x0, y0, s = kamera(t)
    M = np.float32([[s, 0, x0], [0, s, y0]])
    cik = cv2.warpAffine(img, M, (OW, OH), flags=cv2.INTER_AREA | cv2.WARP_INVERSE_MAP)
    gor = min(1, (t - s0) / 0.5) * min(1, (SAHNE[i][0] - t) / 0.4) if t - s0 >= 0 else 0
    if i > 0 and SAHNE[i][4] == SAHNE[i - 1][4]: gor = 1
    cik = etiket(np.clip(cik, 0, 255).astype(np.uint8), SAHNE[i][4], max(0, gor))
    ff.stdin.write(cik.tobytes())
ff.stdin.close(); ff.wait(); print('video tamam', toplam, 'sn')
