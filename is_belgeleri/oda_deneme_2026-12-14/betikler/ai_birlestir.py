"""Yapay zekânın gerçekçileştirdiği oda resmine bizim halıyı AYNEN geri koyar (desen/renk değişmesin).
Kullanım: ai_birlestir.py CIZIM.png MASKE.png AI.png CIKTI.jpg
- AI resmi çizime SIFT + homografi ile oturtulur (yapay zekâ kadrajı biraz kaydırabilir).
- Halı çizimden alınır; yalnız ışığı (büyük ölçekte aydınlık/gölge) yapay zekânın resminden aktarılır.
- Halının üstündeki eşyalar (sehpa ayağı vb.) maskede siyah olduğu için yapay zekânın resminden kalır."""
import sys
import cv2
import numpy as np

ciz_yol, maske_yol, ai_yol, cikti = sys.argv[1:5]
ciz = cv2.imread(ciz_yol)
H, W = ciz.shape[:2]
maske = cv2.imread(maske_yol, 0)
ai = cv2.imread(ai_yol)
# Canva dışa aktarımı en-boy oranını değiştirebiliyor: önce çizim boyuna getirilir, sonra ECC ile ince hizalama
ai = cv2.resize(ai, (W, H), interpolation=cv2.INTER_AREA)
g1, g2 = cv2.cvtColor(ciz, cv2.COLOR_BGR2GRAY), cv2.cvtColor(ai, cv2.COLOR_BGR2GRAY)
k = 0.25
k1, k2 = cv2.resize(g1, None, fx=k, fy=k), cv2.resize(g2, None, fx=k, fy=k)
k1, k2 = [cv2.GaussianBlur(cv2.Canny(x, 40, 120).astype(np.float32), (0, 0), 2) for x in (k1, k2)]
dis = cv2.resize(((maske < 100) * 255).astype(np.uint8), (k1.shape[1], k1.shape[0]))
Hm = np.eye(3, dtype=np.float32)
try:
    _, Hm = cv2.findTransformECC(k1, k2, Hm, cv2.MOTION_HOMOGRAPHY,
                                 (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 300, 1e-6), dis, 5)
    print("ECC tamam")
except cv2.error as h:
    print("ECC olmadı", h)
S_ = np.diag([1 / k, 1 / k, 1]).astype(np.float32)
Hb = S_ @ Hm @ np.linalg.inv(S_)
ai_h = cv2.warpPerspective(ai, Hb, (W, H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REFLECT)

# halı maskesi: biraz içeri, yumuşak kenar
m = (maske > 150).astype(np.uint8)
m = cv2.erode(m, np.ones((3, 3), np.uint8), iterations=1)
a = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 1.2)[..., None]


def bulanik(goruntu, s):  # maskeli bulanıklaştırma (halı dışı karışmasın)
    pay = cv2.GaussianBlur(goruntu * m[..., None], (0, 0), s)
    if pay.ndim == 2:
        pay = pay[..., None]
    payda = cv2.GaussianBlur(m.astype(np.float32), (0, 0), s)[..., None]
    return pay / np.maximum(payda, 1e-4)


f_ciz, f_ai = ciz.astype(np.float32), ai_h.astype(np.float32)
L_ciz = cv2.cvtColor(ciz, cv2.COLOR_BGR2LAB).astype(np.float32)
L_ai = cv2.cvtColor(ai_h, cv2.COLOR_BGR2LAB).astype(np.float32)
# büyük ölçekte ışık oranı (gölge, lamba ışığı) + hafif renk sıcaklığı farkı
s = 18
oran = (bulanik(L_ai[..., :1], s) + 4) / (bulanik(L_ciz[..., :1], s) + 4)
oran = np.clip(oran, 0.45, 1.8)
yeni = L_ciz.copy()
yeni[..., :1] = np.clip(L_ciz[..., :1] * oran, 0, 255)
renk_farki = bulanik(L_ai[..., 1:], 40) - bulanik(L_ciz[..., 1:], 40)
yeni[..., 1:] = np.clip(L_ciz[..., 1:] + 0.5 * renk_farki, 0, 255)
hali = cv2.cvtColor(yeni.astype(np.uint8), cv2.COLOR_LAB2BGR).astype(np.float32)
out = f_ai * (1 - a) + hali * a
# yapay zekânın kadrajı biraz dar olabilir: geçerli bölgenin içine kırp (aynı en-boy oranı), sağ kenardaki duvar kıyısı da atılır
gecerli = cv2.warpPerspective(np.ones((H, W), np.uint8), Hb, (W, H), flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP)
ys, xs = np.where(gecerli > 0)
x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
for _ in range(200):
    if gecerli[y0:y1, x0:x1].min() > 0:
        break
    x0, x1, y0, y1 = x0 + 3, x1 - 3, y0 + 2, y1 - 2
x1 = min(x1, int(W * 0.965))
out = out[y0:y1, x0:x1]
print("kırpma", x0, y0, x1, y1)
cv2.imwrite(cikti, np.clip(out, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 92])
cv2.imwrite(cikti.replace(".jpg", "_cizim_kirp.jpg"), ciz[y0:y1, x0:x1], [cv2.IMWRITE_JPEG_QUALITY, 92])
cv2.imwrite(cikti.replace(".jpg", "_hizali_ai.jpg"), ai_h, [cv2.IMWRITE_JPEG_QUALITY, 90])
print("tamam", cikti)
