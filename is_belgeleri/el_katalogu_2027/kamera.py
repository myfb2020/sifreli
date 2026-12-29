"""Gerçek oda fotoğrafına (halısız ya da halısı örtülecek) halının GERÇEK katalog resmini kamera hesabıyla serer.
python kamera.py [SAHNE …]   (OpenCV; ölçüler 900 px genişliğe göre, halı cm)"""
import sys
import cv2, numpy as np
from pathlib import Path
from yerlestir import hali
B = Path(__file__).resolve().parent
# oda, kod, ufuk y, odak, asıl resmin boyu, kamera boyu (cm), halı merkezi (x, y), dönüş°, halı kısa kenarı cm, kesit (x0,y0,x1,y1), ek ayar
SAHNE = {
 "rono2":    ("s_beyaz", "RNO-025", 252, 800, 500, 105, (440, 482), 90, 185, (0, 116, 900, 600), {}),
 "lazerli2": ("s_dag", "LTS-005", 224, 700, 437, 127, (462, 483), 90, 172, (20, 0, 865, 610), {"isik": .45, "kat": .93}),
 "bienca2":  ("s_yesil", "BNA-030", 328, 1000, 748, 110, (435, 708), 90, 122, (0, 235, 900, 885), {}),
 "peluche2": ("s_mavi", "PCH-012", 20, 1200, 358, 170, (428, 392), 96, 188, (60, 0, 860, 578), {"isik": .5}),
 "fox":      ("s_deri", "TKA-335", 170, 800, 600, 130, (462, 440), 90, 185, (40, 5, 860, 597), {"kurk": 1}),
 "spc2":     ("s_yuvarlak", "SPC-734", 0, 0, 600, 0, None, 20, 0, (60, 20, 860, 598), {"elips": 1, "isik": .5}),
}
def P(yh, f, h, H, px=450.):
    """yer (X sağ, Z ileri; cm) → resim (900 ölçeği)"""
    cy = h/2; t = np.arctan2(cy-yh, f); c, s = np.cos(t), np.sin(t)
    return np.array([[f, px*c, px*s*H], [0, -f*s+cy*c, (f*c+cy*s)*H], [0, c, s*H]])
def pr(M, p): q = np.c_[p, np.ones(len(p))] @ M.T; return q[:, :2]/q[:, 2:]
def elips_kamera(im):
    """yerdeki yuvarlak halının dış hattından kamera: (izdüşüm, merkez, yarıçap)"""
    from itertools import product
    lab = cv2.cvtColor(im, cv2.COLOR_BGR2LAB).astype(np.float32); h, w = im.shape[:2]; k = 900/w
    m = ((lab[..., 2] > 139) & (lab[..., 0] < 225)).astype(np.uint8); m[:int(360/k)] = 0; m = cv2.morphologyEx(cv2.morphologyEx(m, 3, np.ones((25, 25))), 2, np.ones((25, 25)))
    n, l, s, _ = cv2.connectedComponentsWithStats(m); m = (l == 1+s[1:, 4].argmax()).astype(np.uint8); c = max(cv2.findContours(m, 0, 1)[0], key=cv2.contourArea)
    return cv2.convexHull(c)[:, 0]*k
def coz(c, h):
    a = np.linspace(0, 2*np.pi, 181)[:-1]; cc = np.c_[np.cos(a), np.sin(a)]
    def hata(v, tam=False):
        yh, X, Z, R, ro = v; M = P(yh, 760., h, 1.); T = cv2.getRotationMatrix2D((450, h/2), ro, 1); M = np.vstack([T, [0, 0, 1]]) @ M
        if tam: return M
        q = pr(M, np.array([X, Z])+R*cc); d = np.hypot(q[:, None, 0]-c[None, :, 0], q[:, None, 1]-c[None, :, 1]); return np.r_[d.min(1), d.min(0)]
    v = np.array([60., 0., 1.8, .5, 0.]); mu = 1.
    for _ in range(80):
        e = hata(v); J = np.stack([(hata(v+d)-e)/d.sum() for d in np.diag([.5, .002, .002, .002, .1])], 1); A = J.T@J; dv = np.linalg.solve(A+mu*np.diag(np.diag(A)), -J.T@e)
        if (hata(v+dv)**2).sum() < (e**2).sum(): v = v+dv; mu *= .4
        else: mu *= 4
    print("   elips çözüm", v.round(2), "hata px", np.abs(hata(v)).mean().round(2)); return hata(v, True), v
def zemin_doldur(im):
    """deri odası: yerdeki eski post silinir (düz sıva zemin: yumuşak ışık + ince doku)"""
    h, w = im.shape[:2]; k = w/900; f = im.astype(np.float32); m = np.zeros((h, w), np.uint8)
    cv2.fillPoly(m, [(np.array([(108, 384), (150, 368), (250, 362), (300, 350), (370, 333), (420, 323), (520, 322), (600, 326), (628, 334), (645, 331), (660, 343), (690, 343), (710, 352), (765, 357), (774, 373), (727, 381), (728, 405), (716, 431), (667, 447), (700, 467), (800, 502), (804, 545), (813, 549), (807, 579), (750, 576), (640, 527), (600, 514), (440, 521), (368, 507), (353, 480), (361, 446), (340, 431), (290, 430), (180, 434), (144, 411), (143, 398), (106, 397)])*k).astype(np.int32)], 1)
    r = .125; km = cv2.resize(im, None, fx=r, fy=r, interpolation=3); mm = cv2.dilate(cv2.resize(m, km.shape[1::-1], interpolation=0), np.ones((5, 5))); ok = cv2.erode(((mm == 0) & (km.min(2) > 165) & (km.max(2).astype(int)-km.min(2) < 34)).astype(np.uint8), np.ones((5, 5))).astype(np.float32); ok[:int(318*k*r)] = 0
    a = km.astype(np.float32); say = ok[..., None]*a; ag = ok.copy()
    for sg in (6, 14, 30, 60):  # yakından uzağa doldur
        b = cv2.GaussianBlur(say, (0, 0), sg)/np.maximum(cv2.GaussianBlur(ok, (0, 0), sg), 1e-4)[..., None]; g = cv2.GaussianBlur(ok, (0, 0), sg) > .12; bos = (ag == 0) & g; a[bos] = b[bos]; ag[bos] = 1
    a = cv2.GaussianBlur(a, (0, 0), 5); y = cv2.resize(a, (w, h), interpolation=cv2.INTER_CUBIC); y += np.random.default_rng(3).normal(0, 1.6, (h, w, 1))
    al = cv2.GaussianBlur(cv2.dilate(m, np.ones((7, 7))).astype(np.float32), (0, 0), 4)[..., None]; return (f*(1-al)+y*al).clip(0, 255).astype(np.uint8)
def hali_sil(im):
    """mavi oda: eski yuvarlak halının yerine aynı parkenin alt parçası (Poisson ile kaynaşır)"""
    h, w = im.shape[:2]; k = w/900; m = np.zeros((h, w), np.uint8); cv2.ellipse(m, (int(306*k), int(307*k)), (int(163*k), int(45*k)), 0, 0, 360, 255, -1)
    m[:, :] = np.where(cv2.rectangle(np.zeros_like(m), (int(425*k), 0), (int(446*k), int(279*k)), 255, -1) > 0, 0, m)
    dy, dx = int(112*k), int(20*k); kay = np.roll(np.roll(im, -dy, 0), -dx, 1); x, y, a, b = cv2.boundingRect(m)
    return cv2.seamlessClone(kay, im, m, (x+a//2, y+b//2), cv2.NORMAL_CLONE)
def ser(ad):
    oda, kod, yh, od, h9, Hk, mer, don, kisa, kes, ek = SAHNE[ad]
    im = cv2.imdecode(np.fromfile(B/f"oda/{oda}.jpg", np.uint8), 1); h, w = im.shape[:2]; k = w/900
    if oda == "s_deri": im = zemin_doldur(im)
    if oda == "s_mavi": im = hali_sil(im)
    R, A, s = hali(kod); H, W = R.shape[:2]
    if s == "oval":  # asıl biçim: kısa kenarları yarım daire
        A[:] = 0; r = W//2-6; cv2.rectangle(A, (W//2-r, r+6), (W//2+r, H-r-6), 255, -1); [cv2.circle(A, (W//2, y), r, 255, -1, cv2.LINE_AA) for y in (r+6, H-r-6)]
    if ek.get("elips"):
        M, v = coz(elips_kamera(im), h9); c0, yk = np.array([v[1], v[2]]), (v[3]*1.012,)*2
    else:
        M = P(yh, od, h9, Hk); q = np.linalg.inv(M) @ [*mer, 1]; c0 = q[:2]/q[2]; yk = (kisa/2, kisa/2*H/W)
    a = np.deg2rad(don); u, g = np.array([np.cos(a), np.sin(a)]), np.array([np.sin(a), -np.cos(a)])  # halının eni, aşağısı
    Q = np.float32([c0-u*yk[0]-g*yk[1], c0+u*yk[0]-g*yk[1], c0+u*yk[0]+g*yk[1], c0-u*yk[0]+g*yk[1]]); q = pr(M, Q).astype(np.float32); print(ad, kod, "köşeler", q.round().tolist())
    T = cv2.getPerspectiveTransform(np.float32([[0, 0], [W, 0], [W, H], [0, H]]), q*k); ss = 2; TT = np.diag([ss, ss, 1.]) @ T; T1 = lambda x, i: cv2.resize(cv2.warpPerspective(x, TT, (w*ss, h*ss), flags=1, borderMode=i), (w, h), interpolation=3)
    if ek.get("kurk"):  # kürk kenarı: düz çizgi yerine tüy uçları
        r = np.random.default_rng(5); p = 14; A = cv2.copyMakeBorder(A[p:-p, p:-p], p, p, p, p, 0); g1 = cv2.GaussianBlur(r.normal(0, 1, A.shape).astype(np.float32), (0, 0), 3); g1 /= g1.std(); dd = cv2.distanceTransform((A > 0).astype(np.uint8), 2, 5)
        A = (np.clip(dd-6-5*g1, 0, 3)/3*255*(A > 0)).astype(np.uint8)
    G = T1(R, cv2.BORDER_REPLICATE).astype(np.float32); al = T1(A, cv2.BORDER_CONSTANT).astype(np.float32)/255; f = im.astype(np.float32)
    bl = lambda x, sg: cv2.GaussianBlur(x, (0, 0), sg*k)
    # odanın ışığı: yerin yumuşatılmış parlaklığı (halının altında kalan yer)
    Y = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32); gen = cv2.dilate((al > .3).astype(np.uint8), np.ones((3, 3))).astype(np.float32); y = bl(Y*gen, 9)/np.maximum(bl(gen, 9), 1e-3); o = np.median(y[al > .5]); isik = np.clip(y/o, .45, 1.7)**ek.get("isik", .6)*ek.get("kat", 1.)
    ac = f[Y > np.percentile(Y, 92)].mean(0); G = G*isik[..., None]*(ac/ac.mean())**.5
    # yere düşen gölge + ön kenarda kalınlık
    kal = 3 if ek.get("kurk") or kod[:3] in ("LTS", "SPC", "PCH") else 2; go = bl(np.roll(al, int(kal*k), 0), 3)*.38+bl(np.roll(al, int(2*k), 0), 9)*.17; f *= (1-go*(1-al))[..., None]
    yan = np.clip(np.roll(al, max(1, int(kal*.6*k)), 0)-al, 0, 1); f = f*(1-yan[..., None])+(G.mean()*0+cv2.blur(G, (9, 9)))*.45*yan[..., None]
    out = f*(1-al[..., None])+G*al[..., None]; x0, y0, x1, y1 = (int(v*k) for v in kes); out = out[y0:min(y1, h), x0:min(x1, w)].clip(0, 255).astype(np.uint8)
    e = 2800 if ad == "rono2" else 1900; out = cv2.resize(out, (e, round(e*out.shape[0]/out.shape[1])), interpolation=3)
    cv2.imencode(".jpg", out, [1, 94])[1].tofile(B/f"sahne/{ad}.jpg"); print("  ", out.shape[1::-1], "oran", round(out.shape[1]/out.shape[0], 3))
if __name__ == "__main__":
    for ad in sys.argv[1:] or SAHNE: ser(ad)
