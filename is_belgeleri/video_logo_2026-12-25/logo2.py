"""Doğal görünen logo (3. tur): füme cam plaka + altın kabartma. Kaynak logo 1024 px; 720p videolar 1080p'ye büyütülür (logo keskin olsun).
python logo2.py AD GIRIS CIKTI [--kare SN,SN… RESIM] ; yer/zaman `yerler.json` [AD] = {"yer": [[t0, t1, x_orta, y_ust, cap, tur?], …] (oran: x→en, y→boy, cap→kısa kenar), "sil": [[x0,y0,x1,y1,t0,t1], …]}
Ses aynen kopyalanır; süre ve kare hızı değişmez."""
import json, os, subprocess, sys
from functools import lru_cache
from pathlib import Path
import cv2, numpy as np
KOK = Path(__file__).resolve().parents[2]; F = np.float32
AD, gir, cik = sys.argv[1:4]
v = next(s for s in json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", gir], capture_output=True, text=True).stdout)["streams"] if s["codec_type"] == "video")
w0, h0, HIZ = v["width"], v["height"], v["r_frame_rate"]; fps = eval(HIZ); S = 1.5 if min(w0, h0) == 720 else 1; W, H = round(w0 * S), round(h0 * S)
AYAR = json.load(open(Path(__file__).with_name("yerler.json"))).get(AD, {}); YER = AYAR.get("yer") or [[0, 1e9, 0.5, 0.042 if H > W else 0.035, 0.25 if H > W else 0.2]]
_k = cv2.imread(str(KOK / "mobil/magaza/ikon/ios_1024.png")).astype(F)[..., 2]; _k = np.clip((_k - 40) / 170, 0, 1)
_k[545:, :][:, 100:925] = np.maximum(_k[545:, :], cv2.GaussianBlur(cv2.dilate(_k[545:, :], np.ones((3, 3))), (0, 0), 0.8))[:, 100:925]   # ince yazı/çizgi küçülünce kaybolmasın
def yumusak(x, a, b): x = np.clip((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x)
GRI = np.array([.299, .587, .114], F)
@lru_cache(8)
def parca(D):
    """D çapında plaka: çizgi maskesi, plaka maskesi, gölge, kabartma normali; pay P."""
    P = D // 3; N = D + 2 * P; ic = round(D * 0.945); c = np.zeros((N, N), F); o = (N - ic) // 2
    c[o:o + ic, o:o + ic] = cv2.resize(_k, (ic, ic), interpolation=cv2.INTER_AREA)
    y, x = np.mgrid[:N, :N].astype(F); r = np.hypot(x - N / 2 + .5, y - N / 2 + .5); disk = np.clip(D / 2 - r + .5, 0, 1)
    g = cv2.GaussianBlur(np.roll(disk, round(D * .045), 0), (0, 0), D * .07) * .55 + cv2.GaussianBlur(np.roll(disk, round(D * .012), 0), (0, 0), D * .018) * .35
    yk = cv2.GaussianBlur(c, (0, 0), max(.7, D / 330)); nx, ny = cv2.Sobel(yk, cv2.CV_32F, 1, 0), cv2.Sobel(yk, cv2.CV_32F, 0, 1)
    kab = np.clip(-(nx * .6 + ny) * .35, -1, 1)                        # ışık sol üstten
    kenar = np.exp(-((r - D / 2 + 1.6) / max(1.0, D / 200)) ** 2) * (.35 + .65 * np.clip((N / 2 - y) / (D / 2) * .8 + (N / 2 - x) / (D / 2) * .5, 0, 1))
    cg = cv2.GaussianBlur(np.roll(c, max(1, D // 160), 0), (0, 0), D / 190) * .7   # harflerin cama düşen gölgesi
    return P, N, np.clip(c, 0, 1), disk, np.clip(g, 0, .75), kab, kenar, cg, (x - N / 2) / D, (y - N / 2) / D
RAMPA = np.array([[70, 42, 12], [150, 104, 40], [214, 164, 78], [246, 212, 138], [255, 242, 206]], F); RX = np.array([0, .28, .55, .8, 1], F)
def altin(t): return np.stack([np.interp(t, RX, RAMPA[:, i]) for i in range(3)], -1).astype(F)
def koy(k, t, cx, yu, cap, guc, tur, q=0.0):
    D = 2 * round(min(W, H) * cap / 2); P, N, c, disk, golge, kab, kenar, cg, nx, ny = parca(D); X, Y = round(W * cx - D / 2) - P, round(H * yu) - P
    x0, y0, x1, y1 = max(0, X), max(0, Y), min(W, X + N), min(H, Y + N); s = np.s_[y0 - Y:y1 - Y, x0 - X:x1 - X]; a = k[y0:y1, x0:x1].astype(F)
    c, disk, golge, kab, kenar, cg, nx, ny = (m[s] for m in (c, disk, golge, kab, kenar, cg, nx, ny))
    if tur == "cizgi":   # sahneye göre altın / bronz çizgi (değişen halılar videosu)
        yer = cv2.GaussianBlur(a @ GRI, (0, 0), D / 9); z = ((1 - q) * yumusak(yer, 180, 222) + q * yumusak(yer, 62, 108))[..., None]
        ha = np.clip(cv2.GaussianBlur(c, (0, 0), D / 45) * 1.5, 0, 1)[..., None] * .42 * (1 - .45 * z); zem = np.array([20, 15, 10], F) * (1 - z) + np.array([252, 248, 240], F) * z
        renk = altin(np.clip(.66 + kab * .5 + .12 * np.sin(nx * 5 + ny * 3), 0, 1)) * (1 - z) + np.array([88, 58, 22], F) * (1 + kab[..., None] * .5) * z
        y = a * (1 - ha) + zem * ha; m = c[..., None] * .97; y = y * (1 - m) + renk * m
    else:
        b = cv2.GaussianBlur(a, (0, 0), D / 11, borderType=cv2.BORDER_REPLICATE); ort = (a[disk > .5].mean(0) if (disk > .5).any() else a.mean((0, 1)))
        isik = float(np.clip(.80 + (ort @ GRI) / 255 * .45, .8, 1.12)); ton = ort / max(1., ort.max())
        y = a * (1 - golge[..., None] * np.array([.92, .95, 1.], F))
        cam = np.array([15, 12, 10], F) + b * .13 + (np.array([30, 27, 23], F) * isik) * np.clip(.42 - ny * .95 - nx * .35, 0, 1)[..., None] ** 1.6   # üstten vuran ışık + sahnenin yansıması
        cam *= 1 - .45 * cg[..., None]
        kay = ((t / 6.5) % 1) * 2.6 - 1.3; parilti = np.exp(-((nx + ny * .45 - kay) / .13) ** 2)      # 6,5 sn'de bir ağır ağır geçen ışık
        cam += parilti[..., None] * np.array([20, 18, 15], F)
        met = altin(np.clip(.60 - ny * .42 - nx * .16 + kab * .75 + .10 * np.sin(nx * 9 + ny * 4) + parilti * .42, 0, 1)) * isik * (.88 + .12 * ton)
        d = disk[..., None] * .965; y = y * (1 - d) + cam * d; ke = kenar[..., None] * .75 * disk[..., None]; y = y * (1 - ke) + altin(np.full_like(nx, .62)) * isik * ke
        m = c[..., None] * disk[..., None]; y = y * (1 - m) + met * m
    y = a * (1 - guc) + y * guc; k[y0:y1, x0:x1] = np.clip(y + .5, 0, 255).astype(np.uint8)
def oku():
    vf = ["-vf", f"scale={W}:{H}:flags=lanczos"] if S != 1 else []
    p = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-i", gir, "-map", "0:v:0", *vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, bufsize=W * H * 3)
    while len(t := p.stdout.read(W * H * 3)) == W * H * 3: yield np.frombuffer(t, np.uint8).reshape(H, W, 3).copy()
    p.wait()
Q = None
if any(len(y) > 5 and y[5] == "cizgi" for y in YER):   # 1. geçiş: zemin açık mı koyu mu, kesmeler
    y = YER[0]; D = round(min(W, H) * y[4]); X, Y = round(W * y[2] - D / 2), round(H * y[3]); L, kes, onc = [], [0], None
    for i, k in enumerate(oku()):
        L.append(float((k[Y:Y + D, X:X + D].astype(F) @ GRI).mean())); s = cv2.resize(k, (32, 32), interpolation=cv2.INTER_AREA).astype(F)
        if onc is not None and abs(s - onc).mean() > 26: kes.append(i)
        onc = s
    kes.append(len(L)); Q = np.zeros(len(L), F)
    for s, e in zip(kes, kes[1:]):
        d = float(np.mean(L[s:min(e, s + 6)]) > 140); t = []
        for z in L[s:e]: d = 1. if z > 150 else 0. if z < 122 else d; t.append(d)
        n = int(fps * .4); t = np.pad(np.array(t, F), n, mode="edge"); g = np.exp(-.5 * (np.arange(-n, n + 1) / (fps * .1)) ** 2); Q[s:e] = np.convolve(t, g / g.sum(), "valid")
def isle(k, i):
    t = i / fps
    for x0, y0, x1, y1, t0, t1 in AYAR.get("sil", []):   # düz zemindeki eski marka yazısı: iki yanındaki zeminle doldur
        if t0 <= t <= t1:
            X0, Y0, X1, Y1 = round(x0 * W), round(y0 * H), round(x1 * W), round(y1 * H); so, sa = k[Y0:Y1, X0 - 12:X0].astype(F).mean(1, keepdims=True), k[Y0:Y1, X1:X1 + 12].astype(F).mean(1, keepdims=True)
            g = np.linspace(0, 1, X1 - X0, dtype=F)[None, :, None]; k[Y0:Y1, X0:X1] = np.clip(so * (1 - g) + sa * g + .5, 0, 255).astype(np.uint8)
    siy = yumusak(float(k[::16, ::16].mean()), 3, 14)   # kapanıştaki siyah karede logo da söner
    for y in YER:
        t0, t1, cx, yu, cap = y[:5]; g = min(1, (t - t0) / .35 if t0 > 0 else 1, (t1 - t) / .35 if t1 < 1e8 else 1) * siy
        if g > 0: koy(k, t, cx, yu, cap, float(yumusak(g, 0, 1)), y[5] if len(y) > 5 else "cam", 0 if Q is None else float(Q[i]))
    return k
if "--kare" in sys.argv:
    j = sys.argv.index("--kare"); ist = {round(float(s) * fps) for s in sys.argv[j + 1].split(",")}; c = []
    for i, k in enumerate(oku()):
        if i in ist: c.append(isle(k, i))
        if i > max(ist): break
    cv2.imwrite(sys.argv[j + 2], np.hstack(c)[..., ::-1]); sys.exit()
renkler = [q for a, b in (("color_space", "-colorspace"), ("color_transfer", "-color_trc"), ("color_primaries", "-color_primaries")) if v.get(a, "unknown") != "unknown" for q in (b, v[a])]
bt = v.get("color_space") == "bt709"   # rgb↔yuv kaynağın matrisiyle
f = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", HIZ, "-i", "pipe:0", "-i", gir, "-map", "0:v", "-map", "1:a?", "-c:a", "copy", *(["-vf", "scale=out_color_matrix=bt709"] if bt else []),
    "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", *renkler, "-movflags", "+faststart", cik], stdin=subprocess.PIPE)
for i, k in enumerate(oku()): f.stdin.write(isle(k, i).tobytes())
f.stdin.close(); assert f.wait() == 0; print(AD, W, H, i + 1, "kare")
