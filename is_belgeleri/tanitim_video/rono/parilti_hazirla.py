"""Rono geçişlerindeki altın parlama çizgisi: değişen bölgenin kenarı DÜZ dikdörtgenler olarak.
Doku farkı (Bienca/Rono dokusu iki çizimde farklı düşer) leke yapmasın: yalnız gerçek renk farkı alınır,
sonra her bölge sınırı dikdörtgene oturtulur. Çıktı: KLASOR/parilti_NN.png (rono_video.py okur).
Kullanım (OpenCV gerekir): python parilti_hazirla.py KLASOR"""
import sys, json, numpy as np, cv2
from PIL import Image, ImageFilter
D = sys.argv[1].rstrip('/') + '/'
durum = json.load(open(D + 'durumlar.json'))
HALI = [Image.open(D + '%02d.png' % i).convert('RGBA') for i in range(len(durum))]
def maske(a, b):
    ra = np.asarray(a, np.int16)[..., :3]; rb = np.asarray(b, np.int16)[..., :3]
    x = np.abs(ra - rb).sum(2) > 45
    A = np.asarray(a.convert('RGB').filter(ImageFilter.GaussianBlur(9)), np.int16)
    B = np.asarray(b.convert('RGB').filter(ImageFilter.GaussianBlur(9)), np.int16)
    gercek = Image.fromarray(((np.abs(A - B).sum(2) > 35) * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(9)).filter(ImageFilter.MaxFilter(25))
    x = x & (np.asarray(gercek) > 0) & (np.asarray(a)[..., 3] > 128)
    m = Image.fromarray((x * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))
    return np.asarray(m.filter(ImageFilter.MaxFilter(21)).filter(ImageFilter.MinFilter(21)))  # aralıkları kapat
for i in range(1, len(durum)):
    if durum[i]['tip'] not in ('zemin', 'bordur'): continue
    m = maske(HALI[i - 1], HALI[i]); h, w = m.shape
    kont, _ = cv2.findContours(m, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    c = np.zeros((h, w), np.uint8); kutular = []
    for k in kont:
        if cv2.contourArea(k) < 0.03 * h * w: continue
        x, y, bw, bh = cv2.boundingRect(k)
        if any(abs(x - X) < 12 and abs(y - Y) < 12 and abs(bw - BW) < 24 and abs(bh - BH) < 24 for X, Y, BW, BH in kutular): continue
        kutular.append((x, y, bw, bh)); cv2.rectangle(c, (x + 2, y + 2), (x + bw - 3, y + bh - 3), 255, 9)
    Image.fromarray(c).filter(ImageFilter.GaussianBlur(2)).save(D + 'parilti_%02d.png' % i)
    print(i, durum[i]['tip'], len(kutular), 'dikdörtgen')
