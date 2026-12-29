"""Odadaki düz yeşil yer tutucuya halının GERÇEK katalog resmi oturtulur (desen yeniden çizilmez).
python yerlestir.py KOD ODA.png CIKTI.jpg [--cevir]   (OpenCV; yalnız geliştirmede)"""
import json, sys
from pathlib import Path
import cv2, numpy as np
KOK = Path(__file__).resolve().parents[2] / "uretim_takip/uretim"
KUTU = json.loads((KOK / "tasarim_varlik/foto_kutu.json").read_text(encoding="utf-8"))

def hali(kod):
    """(BGR, alfa, şekil): fotoğraftaki halı kutusu, kenardaki beyaz şerit kırpılmış"""
    im = cv2.imdecode(np.fromfile(KOK / f"katalog_tohum/model/{kod}.jpg", np.uint8), 1); k = KUTU.get(kod)
    x0, y0, x1, y1, s = k; h = im[y0:y1, x0:x1]; p = max(3, int(min(h.shape[:2]) * .012)); h = h[p:-p, p:-p]; H, W = h.shape[:2]
    a = np.full((H, W), 255, np.uint8)
    if s != "dikdortgen":
        a[:] = 0; cv2.ellipse(a, (W//2, H//2), (W//2-3, H//2-3), 0, 0, 360, 255, -1, cv2.LINE_AA)
    return h, a, s

def yesil(im):
    f = im.astype(np.float32); d = f[..., 1] - np.maximum(f[..., 0], f[..., 2]); m = ((d > 26) & (f[..., 1] > 1.35*f[..., 2])).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)); n, l, s, _ = cv2.connectedComponentsWithStats(m); m = (l == 1+s[1:, 4].argmax()).astype(np.uint8)
    cs, _ = cv2.findContours(m, 0, cv2.CHAIN_APPROX_NONE); c = max(cs, key=cv2.contourArea); o = np.zeros_like(m); cv2.drawContours(o, [c], -1, 1, -1)
    # öndeki eşya (sehpa) halının üstünde kalsın: dış hattın içinde yalnız yeşil olan yer halıdır; ayak aralarındaki küçük yeşiller de
    ham = ((d > 14) & (f[..., 1] > 1.15*f[..., 2])).astype(np.uint8) & cv2.dilate(cv2.fillConvexPoly(np.zeros_like(m), cv2.convexHull(c), 1), np.ones((9, 9), np.uint8))
    ham = cv2.morphologyEx(ham, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)); return ham, c

def kose(c):
    """dörtgen: köşeler arası noktalara doğru uydurulup kesiştirilir (yuvarlatılmış köşe / hafif dalga etkilemez)"""
    hull = cv2.convexHull(c); e = .02 * cv2.arcLength(hull, True); q = cv2.approxPolyDP(hull, e, True)[:, 0]
    while len(q) > 4: e *= 1.15; q = cv2.approxPolyDP(hull, e, True)[:, 0]
    q = q.astype(np.float32); m = q.mean(0); q = q[np.argsort(np.arctan2(q[:, 1]-m[1], q[:, 0]-m[0]))]  # sol üst, sağ üst, sağ alt, sol alt
    P = c[:, 0].astype(np.float32); L = []
    for i in range(4):
        a, b = q[i], q[(i+1) % 4]; u = (b-a)/np.linalg.norm(b-a); t = (P-a) @ u; d = np.abs((P-a) @ np.array([-u[1], u[0]])); n = np.linalg.norm(b-a)
        s = P[(t > .08*n) & (t < .92*n) & (d < .02*n)]; vx, vy, x, y = cv2.fitLine(s, cv2.DIST_HUBER, 0, .01, .01).ravel(); L.append((vx, vy, x, y))
    def kes(p, r):
        A = np.array([[p[0], -r[0]], [p[1], -r[1]]]); t = np.linalg.solve(A, [r[2]-p[2], r[3]-p[3]]); return [p[2]+p[0]*t[0], p[3]+p[1]*t[0]]
    return np.float32([kes(L[i-1], L[i]) for i in range(4)])

def oran(q, w, h):
    """yerdeki dörtgenin gerçek en/derinlik oranı (merkez = resmin ortası, odak bilinmiyor; Zhang)"""
    H = cv2.getPerspectiveTransform(np.float32([[0, 0], [1, 0], [1, 1], [0, 1]]), q - np.float32([w/2, h/2])).astype(float); a, b = H[:, 0], H[:, 1]
    f2 = -(a[0]*b[0]+a[1]*b[1]) / (a[2]*b[2]) if abs(a[2]*b[2]) > 1e-12 else -1
    if not (.4*w)**2 < f2 < (2.5*w)**2: f2 = (1.0*w)**2
    n = lambda v: np.sqrt((v[0]**2+v[1]**2)/f2 + v[2]**2); return n(a)/n(b), np.sqrt(f2)/w

def yerlestir(kod, oda, cevir=None, notr=False):
    im = cv2.imdecode(np.fromfile(oda, np.uint8), 1); h, w = im.shape[:2]; m, c = yesil(im); R, A, s = hali(kod); f = im.astype(np.float32)
    if s == "yuvarlak":
        (cx, cy), (a, b), t = cv2.fitEllipse(c); a, b = (a, b) if a > b else (b, a); k = b/a  # yatay elips
        q = np.float32([[cx-a/2*(1-.10*(1-k)), cy-b/2], [cx+a/2*(1-.10*(1-k)), cy-b/2], [cx+a/2*(1+.10*(1-k)), cy+b/2], [cx-a/2*(1+.10*(1-k)), cy+b/2]]); bilgi = f"elips {k:.2f}"
    else:
        q = kose(c); o, od = oran(q, w, h); hk = R.shape[1]/R.shape[0]
        if cevir is None: cevir = abs(np.log(o*hk)) < abs(np.log(o/hk))
        if cevir: R, A = cv2.rotate(R, 0), cv2.rotate(A, 0)
        bilgi = f"yer oranı {o:.2f} (odak {od:.2f}w), halı {R.shape[1]/R.shape[0]:.2f}"
    H, W = R.shape[:2]; M = cv2.getPerspectiveTransform(np.float32([[0, 0], [W, 0], [W, H], [0, H]]), q); ss = 2
    M2 = np.diag([ss, ss, 1.]) @ M; g = cv2.warpPerspective(R, M2, (w*ss, h*ss), flags=cv2.INTER_AREA if 0 else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    g = cv2.resize(g, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32)
    # odanın ışığı: yeşilin parlaklığı (gölge + pencere ışığı), kenarda dışarı sızmasın
    I = f[..., 1]; ic = cv2.erode(m, np.ones((9, 9), np.uint8)).astype(np.float32); bl = lambda x, sg: cv2.GaussianBlur(x, (0, 0), sg)
    r = w/2400; y = bl(I*ic, 6*r)/np.maximum(bl(ic, 6*r), 1e-3); u = bl(I*ic, 60*r)/np.maximum(bl(ic, 60*r), 1e-3); y = np.where(ic > 0, y, u)
    isik = y/np.median(I[ic > 0]); isik = np.clip(isik, .35, 1.6)**.85
    lum = np.median(I[ic > 0])/178.; isik *= np.clip(lum, .72, 1.12)
    # ışığın rengi: yerin / duvarın değil, açık tonların ortalaması
    ac = f[(f.sum(2) > np.percentile(f.sum(2), 90)) & (m == 0)].mean(0); renk = (ac/ac.mean())**(.12 if notr else .45)  # notr: açık renkli halı sarı odada kendi rengini korur
    g = g*isik[..., None]*renk; g = 255*(1-np.exp(-g/255*1.0*1.25))/(1-np.exp(-1.25))*.55 + g*.45 if 0 else g
    a = bl(cv2.dilate(m, np.ones((3, 3), np.uint8)).astype(np.float32), .9*r+.3)
    # yeşil yansımayı çevreden al
    cev = cv2.dilate(m, np.ones((int(70*r)|1,)*2, np.uint8)) > 0; mx = np.maximum(f[..., 0], f[..., 2]); f[..., 1] = np.where(cev & (m == 0), np.minimum(f[..., 1], mx*.5+f[..., 0]*.0+(f[..., 0]+f[..., 2])*.27), f[..., 1])
    ge = bl(np.roll(m.astype(np.float32), int(5*r), 0), 7*r); f *= (1-.30*ge*(1-a))[..., None]  # temas gölgesi
    out = f*(1-a[..., None]) + g*a[..., None]
    # halının ön kenarında ince kalınlık gölgesi
    al = np.clip(m.astype(np.float32)-np.roll(m, -max(2, int(4*r)), 0), 0, 1); out *= (1-.35*bl(al, 1.2*r))[..., None]
    return out.clip(0, 255).astype(np.uint8), bilgi

if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if x[:2] != "--"]; o, b = yerlestir(a[0], a[1], True if "--cevir" in sys.argv else False if "--duz" in sys.argv else None, "--notr" in sys.argv)
    cv2.imencode(".jpg", o, [1, 94])[1].tofile(a[2]); print(a[0], o.shape[1::-1], b)
