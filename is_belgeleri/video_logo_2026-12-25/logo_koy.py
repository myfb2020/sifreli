"""Videonun üst ortasına Bienna Fur logosu (yalnız altın çizgiler; siyah daire yok). Ses aynen kopyalanır, süre/ölçü/kare hızı değişmez.
python logo_koy.py GIRIS.mp4 CIKTI.mp4 [--kare SANIYE,SANIYE… ONIZLEME.jpg] ; ortam: ORAN (kısa kenarın payı), UST (yükseklik payı)
Renk: logonun altı koyuysa açık altın, açıksa koyu bronz; kesmede hemen, sahne içinde yumuşak geçer. Altında çok hafif gölge/aydınlık."""
import json, os, subprocess, sys
from pathlib import Path
import cv2, numpy as np
LOGO = Path(__file__).resolve().parents[2] / "uretim_takip/uretim/static/uretim/marka/logo.png"
ORAN, UST = float(os.environ.get("ORAN", 0.24)), float(os.environ.get("UST", 0.045))
ACIK, KOYU = np.array([244, 214, 148], np.float32), np.array([84, 56, 22], np.float32)
gir, cik = sys.argv[1], sys.argv[2]
b = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", gir], capture_output=True, text=True).stdout)["streams"]
v = next(s for s in b if s["codec_type"] == "video"); W, H, HIZ = v["width"], v["height"], v["r_frame_rate"]; fps = eval(HIZ)
D = 2 * round(min(W, H) * ORAN / 2); X, Y = (W - D) // 2, round(H * UST); P = D // 3
lg = cv2.imread(str(LOGO), cv2.IMREAD_UNCHANGED).astype(np.float32)
cizgi = np.clip((lg[..., 2] - 70) / 110, 0, 1) * lg[..., 3] / 255
cizgi = np.clip(cv2.resize(cizgi, (D, D), interpolation=cv2.INTER_AREA) * 1.12, 0, 1)
x0, y0, x1, y1 = max(0, X - P), max(0, Y - P), min(W, X + D + P), min(H, Y + D + P)
M = np.zeros((y1 - y0, x1 - x0), np.float32); M[Y - y0:Y - y0 + D, X - x0:X - x0 + D] = cizgi
hale = np.clip(cv2.GaussianBlur(M, (0, 0), D / 45) * 1.5, 0, 1)   # çizginin hemen çevresi
yy, xx = np.mgrid[y0:y1, x0:x1]; r = np.hypot(xx - X - D / 2, yy - Y - D / 2) / (D / 2)
perde = np.clip(1 - (r - 0.55) / 0.85, 0, 1); perde = perde * perde * (3 - 2 * perde)   # dairenin altında kenarsız perde
def oku():
    p = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-i", gir, "-map", "0:v:0", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, bufsize=W * H * 3)
    while len(t := p.stdout.read(W * H * 3)) == W * H * 3: yield np.frombuffer(t, np.uint8).reshape(H, W, 3)
    p.wait()
# 1. geçiş: logonun altındaki parlaklık + kesmeler
isik, kes, onc = [], [0], None
for i, k in enumerate(oku()):
    a = k[Y:Y + D, X:X + D].astype(np.float32); isik.append(float((a @ [0.299, 0.587, 0.114]).mean()))
    s = cv2.resize(k, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    if onc is not None and abs(s - onc).mean() > 26: kes.append(i)
    onc = s
kes.append(len(isik)); acik_zemin = np.zeros(len(isik), np.float32)
for s, e in zip(kes, kes[1:]):
    d = float(np.mean(isik[s:min(e, s + 6)]) > 140); t = []
    for q in isik[s:e]:
        d = 1.0 if q > 158 else 0.0 if q < 122 else d; t.append(d)
    n = int(fps * 0.6); t = np.pad(np.array(t, np.float32), n, mode="edge"); g = np.exp(-0.5 * (np.arange(-n, n + 1) / (fps * 0.1)) ** 2)
    acik_zemin[s:e] = np.convolve(t, g / g.sum(), "valid")
print(Path(gir).name, f"{W}x{H} {len(isik)} kare, logo {D}px, parlaklık {min(isik):.0f}-{max(isik):.0f}, kesme {kes[1:-1]}, açık zemin payı {acik_zemin.mean():.2f}")
def yumusak(x, a, b): x = np.clip((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x)
TUR = os.environ.get("TUR", "cizgi")   # cizgi: sahneye göre altın/bronz çizgi · daire: logonun aslı (siyah daire + altın) · siyah: yalnız siyah çizgi
asil = cv2.resize(lg / np.array([255, 255, 255, 255], np.float32), (D, D), interpolation=cv2.INTER_AREA)
def daire(k, guc=0.94):
    k = k.copy(); a = k[y0:y1, x0:x1].astype(np.float32); g = np.zeros(M.shape, np.float32); s_ = np.s_[Y - y0:Y - y0 + D, X - x0:X - x0 + D]
    g[s_] = asil[..., 3]; a *= 1 - 0.35 * np.clip(cv2.GaussianBlur(g, (0, 0), D / 22) - g * 0, 0, 1)[..., None]
    m = asil[..., 3:] * guc; a[s_] = a[s_] * (1 - m) + asil[..., 2::-1] * 255 * m
    k[y0:y1, x0:x1] = np.clip(a + 0.5, 0, 255).astype(np.uint8); return k
def siyah(k):
    k = k.copy(); a = k[y0:y1, x0:x1].astype(np.float32); o = np.clip(0.22 * perde + 0.45 * hale, 0, 0.6)[..., None]
    a = a * (1 - o) + np.array([252, 248, 240], np.float32) * o; m = M[..., None]; k[y0:y1, x0:x1] = np.clip(a * (1 - m) + 14 * m + 0.5, 0, 255).astype(np.uint8); return k
def koy(k, q):
    if TUR == "daire": return daire(k)
    if TUR == "siyah": return siyah(k)
    k = k.copy(); a = k[y0:y1, x0:x1].astype(np.float32)
    yer = cv2.GaussianBlur(a @ np.array([0.299, 0.587, 0.114], np.float32), (0, 0), D / 9)   # yarısı açık yarısı koyuysa parça parça uyar
    q = ((1 - q) * yumusak(yer, 180, 222) + q * yumusak(yer, 62, 108))[..., None]
    zem = np.array([20, 15, 10], np.float32) * (1 - q) + np.array([252, 248, 240], np.float32) * q; renk = ACIK * (1 - q) + KOYU * q
    o = np.clip(0.26 * perde + 0.42 * hale, 0, 0.6)[..., None] * (1 - 0.45 * q); a = a * (1 - o) + zem * o
    m = M[..., None] * 0.95; k[y0:y1, x0:x1] = np.clip(a * (1 - m) + renk * m + 0.5, 0, 255).astype(np.uint8); return k
if "--kare" in sys.argv:
    j = sys.argv.index("--kare"); ist = [min(len(isik) - 1, round(float(s) * fps)) for s in sys.argv[j + 1].split(",")]
    c = [cv2.resize(koy(k, acik_zemin[i]), (round(W * 700 / H), 700), interpolation=cv2.INTER_AREA) for i, k in enumerate(oku()) if i in ist]
    cv2.imwrite(sys.argv[j + 2], np.hstack(c)[..., ::-1], [1, 88]); sys.exit()
renkler = [x for a, x in (("color_space", "-colorspace"), ("color_transfer", "-color_trc"), ("color_primaries", "-color_primaries")) if v.get(a) and v[a] != "unknown" for x in (x, v[a])]
# rgb↔yuv aynı matrisle (kaynak belirtmiyorsa ffmpeg'in varsayılanı bt601) → renk kaymaz
f = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", HIZ, "-i", "pipe:0", "-i", gir, "-map", "0:v", "-map", "1:a?", "-c:a", "copy",
    "-c:v", "libx264", "-preset", "slow", "-crf", "15", "-pix_fmt", "yuv420p", *renkler, "-movflags", "+faststart", cik], stdin=subprocess.PIPE)
for i, k in enumerate(oku()): f.stdin.write(koy(k, acik_zemin[i]).tobytes())
f.stdin.close(); assert f.wait() == 0
