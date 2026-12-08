"""Tasarım resmindeki parça birleşim (dikiş) çizgilerini siler: ince, uzun, düz koyu çizgiler -> çevresinden doldurulur.
Kullanım: python dikis_sil.py GIRIS.jpg CIKTI.png [kontrol.png]"""
import sys, numpy as np, cv2
im = cv2.imread(sys.argv[1]); g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.int16)
yerel = cv2.medianBlur(g.astype(np.uint8), 11).astype(np.int16)
koyu = (((yerel - g) > 14) | (np.abs(yerel - g) > 5) & (cv2.Laplacian(cv2.GaussianBlur(g.astype(np.uint8), (0, 0), 3), cv2.CV_16S) != 0) & (g < 110)).astype(np.uint8) * 255  # koyu ince çizgiler; koyu bantta zayıf olanlar da
cizgi = np.zeros_like(koyu)
for k in (np.ones((1, 61), np.uint8), np.ones((61, 1), np.uint8)):  # yalnız uzun düz çizgiler
    cizgi |= cv2.morphologyEx(koyu, cv2.MORPH_OPEN, k)
# çapraz köşe dikişleri (45°)
for k in (np.eye(41, dtype=np.uint8), np.fliplr(np.eye(41, dtype=np.uint8)).copy()):
    cizgi |= cv2.morphologyEx(koyu, cv2.MORPH_OPEN, k)
cizgi = cv2.dilate(cizgi, np.ones((3, 3), np.uint8), iterations=1)
# halının dış kenarına dokunma (kenar çizgisi biye)
h, w = g.shape; kenar = np.zeros_like(cizgi); ys, xs = np.nonzero(g < 200)
y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
kenar[y0 + 14:y1 - 14, x0 + 14:x1 - 14] = 255
cizgi &= kenar
son = cv2.inpaint(im, cizgi, 5, cv2.INPAINT_TELEA)
cv2.imwrite(sys.argv[2], son)
if len(sys.argv) > 3:
    k = im.copy(); k[cizgi > 0] = (0, 0, 255); cv2.imwrite(sys.argv[3], k)
print('silinen piksel', int((cizgi > 0).sum()))
