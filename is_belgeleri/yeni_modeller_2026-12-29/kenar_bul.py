"""Drive 'Yeni Eklenecek' 18–24 Aralık resimleri: halının dört kenarını / dairesini bulur.
python kenar_bul.py HAM_KLASOR CIKTI  (OpenCV; yalnız geliştirmede) → CIKTI/kenar.json + kontrol sayfaları"""
import glob, json, os, sys
import cv2, numpy as np
KOD = {1:"FDA-640",2:"FDA-641",15:"FDA-642",16:"FDA-643",17:"FDA-644",18:"FDA-645",22:"FDA-646",24:"FDA-647",23:"FDA-648",
       21:"FDA-649",27:"FDA-650",25:"FDA-651",26:"FDA-652",32:"FDA-653",33:"FDA-654",8:"RNO-025",10:"RNO-026",19:"RNO-027",
       31:"RNO-028",14:"RNO-029",12:"RNO-030",13:"RNO-031",7:"RNO-032",4:"RNO-033",3:"IPS-486",30:"ETL-001"}
ESIK = {4: 3.5, 10: 5, 19: 40, 12: 26, 13: 26, 14: 26, 8: 16, 30: 26, 1: 20, 3: 16}
def maske(im, no):
    lab = cv2.cvtColor(cv2.GaussianBlur(im, (0, 0), 1.2), cv2.COLOR_BGR2LAB).astype(np.float32)
    h, w = lab.shape[:2]; k = 6
    # zemin: kenar çerçevesinden ikinci derece yüzey (ışık geçişi)
    y, x = np.mgrid[0:h, 0:w]; x = x / w - .5; y = y / h - .5
    c = np.zeros((h, w), bool); c[:k] = c[-k:] = True; c[:, :k] = c[:, -k:] = True
    A = lambda m: np.stack([np.ones(m.sum()), x[m], y[m], x[m]**2, y[m]**2, x[m]*y[m]], 1)
    f = np.zeros((h, w), np.float32); t = np.ones((h, w), bool)
    for i in range(3):
        k_, *_ = np.linalg.lstsq(A(c), lab[..., i][c], rcond=None); f += (lab[..., i] - (A(t) @ k_).reshape(h, w))**2 * (1 if i else .6)
    m = (np.sqrt(f) > ESIK.get(no, 11)).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)); m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    n, l, s, _ = cv2.connectedComponentsWithStats(m); m = (l == 1 + s[1:, 4].argmax()).astype(np.uint8)
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); d = np.zeros_like(m); cv2.drawContours(d, cs, -1, 1, -1); return d
def dogru(t, u):
    """u = a t + b, aykırılar atılır"""
    s = np.ones(len(t), bool)
    for _ in range(8):
        a, b = np.polyfit(t[s], u[s], 1); r = np.abs(u - a*t - b); s = r <= max(1.5, np.median(r)*2.5)
    return a, b
def dortgen(m):
    h, w = m.shape; ys = np.where(m.any(1))[0]; xs = np.where(m.any(0))[0]; y0, y1, x0, x1 = ys[0], ys[-1], xs[0], xs[-1]
    Y = np.arange(int(y0+(y1-y0)*.06), int(y1-(y1-y0)*.06)); X = np.arange(int(x0+(x1-x0)*.06), int(x1-(x1-x0)*.06))
    sol = dogru(Y, m[Y].argmax(1).astype(float)); sag = dogru(Y, w-1-m[Y, ::-1].argmax(1).astype(float))
    ust = dogru(X, m[:, X].argmax(0).astype(float)); alt = dogru(X, h-1-m[::-1, X].argmax(0).astype(float))
    def kes(v, q): yy = (q[0]*v[1]+q[1])/(1-q[0]*v[0]); return [v[0]*yy+v[1], yy]
    return np.float32([kes(sol, ust), kes(sag, ust), kes(sag, alt), kes(sol, alt)])
if __name__ == "__main__":
    H, C = sys.argv[1:3]; R = {}; K = []
    for no, kod in KOD.items():
        im = cv2.imread(glob.glob(f"{H}/{no:02d}.*")[0]); m = maske(im, no); g = im.copy()
        if no in (12, 7):
            c = max(cv2.findContours(m, 0, cv2.CHAIN_APPROX_NONE)[0], key=len); e = cv2.fitEllipse(c); R[kod] = {"no": no, "elips": [list(e[0]), list(e[1]), e[2]]}
            cv2.ellipse(g, e, (0, 0, 255), 2); a = f"{e[1][0]:.0f}x{e[1][1]:.0f}"
        else:
            q = dortgen(m); R[kod] = {"no": no, "dortgen": q.tolist()}; cv2.polylines(g, [np.int32(np.round(q))], True, (0, 0, 255), 2)
            a = " ".join(f"{p[0]:.0f},{p[1]:.0f}" for p in q)
        print(no, kod, im.shape[1::-1], a)
        h, w = g.shape[:2]; o = 420/h; t = cv2.resize(g, None, fx=o, fy=o, interpolation=3)[:, :330]
        k = np.full((430, 500, 3), 255, np.uint8); k[5:5+t.shape[0], :t.shape[1]] = t
        if "dortgen" in R[kod]:
            for j, p in enumerate(R[kod]["dortgen"]):  # köşe yakınları
                x, y = int(np.clip(p[0], 30, w-30)), int(np.clip(p[1], 30, h-30)); k[5+j*105:105+j*105, 340:490] = cv2.resize(g[y-30:y+30, x-30:x+30], (150, 100), interpolation=0)
        cv2.putText(k, kod, (5, 425), 0, .7, (200, 0, 0), 2); K.append(k)
    json.dump(R, open(C + "/kenar.json", "w"), indent=0)
    while len(K) % 5: K.append(np.full_like(K[0], 255))
    for i in range(0, len(K), 15): cv2.imwrite(f"{C}/kenar_{i//15+1}.jpg", np.vstack([np.hstack(K[j:j+5]) for j in range(i, min(i+15, len(K)), 5)]))
