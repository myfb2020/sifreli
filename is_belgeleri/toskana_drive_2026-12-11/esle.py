"""Drive'daki Toskana fotoğraflarını programdaki TOS modelleriyle görüntü benzerliğinden eşleştirir."""
import cv2, numpy as np, json, sys, pathlib
S = pathlib.Path(sys.argv[1]); U = pathlib.Path('/home/user/sifreli/uretim_takip/uretim')
K = json.load(open(U / 'tasarim_varlik/foto_kutu.json'))
W, H = 48, 72


def hali_kes(im):
    """Ahşap zeminden halıyı kes: kenar şeritlerinin rengine uzak bölgenin kutusu."""
    lab = cv2.cvtColor(cv2.GaussianBlur(im, (0, 0), 3), cv2.COLOR_BGR2LAB).astype(np.float32)
    k = 25
    s = np.concatenate([lab[:k].reshape(-1, 3), lab[-k:].reshape(-1, 3), lab[:, :k].reshape(-1, 3), lab[:, -k:].reshape(-1, 3)])
    m = np.median(s, 0); d = np.linalg.norm(lab - m, axis=2)
    mask = (d > 18).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    n, l, st, _ = cv2.connectedComponentsWithStats(mask)
    i = 1 + np.argmax(st[1:, cv2.CC_STAT_AREA]); x, y, w, h = st[i, :4]
    return im[y:y + h, x:x + w]


def ozellik(im):
    h, w = im.shape[:2]
    if w > h: im = cv2.rotate(im, cv2.ROTATE_90_CLOCKWISE)
    r = cv2.resize(im, (W, H), interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(r, cv2.COLOR_BGR2LAB).astype(np.float32)
    g = lab[:, :, 0]
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0); gy = cv2.Sobel(g, cv2.CV_32F, 0, 1)
    return lab, np.hypot(gx, gy), h / w


prog = {}
for p in sorted((U / 'katalog_tohum/model').glob('TOS-*.jpg')):
    im = cv2.imread(str(p)); x0, y0, x1, y1, _ = K[p.stem]
    prog[p.stem] = ozellik(im[y0:y1, x0:x1])
sonuc = {}
for p in sorted((S / 'd').glob('*.jpg')):
    f = ozellik(hali_kes(cv2.imread(str(p))))
    skor = []
    for kod, g in prog.items():
        renk = float(np.mean(np.abs(f[0] - g[0])))
        yapi = float(np.mean(np.abs(f[1] / (f[1].mean() + 1e-3) - g[1] / (g[1].mean() + 1e-3))))
        oran = abs(np.log((f[2] if f[2] >= 1 else 1 / f[2]) / (g[2] if g[2] >= 1 else 1 / g[2])))
        skor.append((renk + 12 * yapi + 60 * oran, kod, round(renk, 1), round(yapi, 2)))
    skor.sort()
    sonuc[p.stem] = skor[:3]
    print(p.stem, '->', ' | '.join(f'{k} {s:.0f} (r{r} y{y})' for s, k, r, y in skor[:3]))
json.dump({k: [x[1] for x in v] for k, v in sonuc.items()}, open(S / 'esle.json', 'w'), indent=0)
