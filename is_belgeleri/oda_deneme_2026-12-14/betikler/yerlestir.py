"""Programın halı çizimini oda resminin zeminine yerleştirir (perspektif, odanın ışığı, önde kalan eşya, temas gölgesi, kalınlık).
Kullanım (deneme): yerlestir.py IS_KLASORU HALI.png CIKIS.jpg [gun|aksam]"""
import sys, json, numpy as np, cv2
def yukle(S):
    d = {a: cv2.imread(f'{S}/{a}.png') for a in ('b1', 'b2', 'b3', 'b4')}
    d['kose'] = np.float32(json.load(open(f'{S}/kose_gun.json')))
    d['onde'] = cv2.imread(f'{S}/onde_gun.png', 0)
    d['hali'] = cv2.imread(f'{S}/hali_gun.png', 0)
    d['isik_gun'] = np.load(f'{S}/isik_gun.npy'); d['isik_aksam'] = np.load(f'{S}/isik_aksam.npy')
    return d
def hali_oku(yol, kenar=90):
    im = cv2.imread(yol)
    x0, y0 = kenar, kenar; im = im[y0:im.shape[0] - kenar + 7, x0:im.shape[1] - kenar + 1]  # çizimin beyaz payı
    return cv2.rotate(im, cv2.ROTATE_90_CLOCKWISE)  # uzun kenar yatay
def yuvarlak_maske(h, w, r):
    m = np.zeros((h, w), np.uint8); cv2.rectangle(m, (r, 0), (w - r, h), 255, -1); cv2.rectangle(m, (0, r), (w, h - r), 255, -1)
    for cx, cy in ((r, r), (w - r, r), (r, h - r), (w - r, h - r)): cv2.circle(m, (cx, cy), r, 255, -1, cv2.LINE_AA)
    return m
def olustur(d, hali, zaman='gun', pozlama=0.97):
    plaka = d['b2' if zaman == 'gun' else 'b4'].astype(np.float32)
    H, W = plaka.shape[:2]; k = d['kose']
    # 2 kat büyük çizip küçült: kenar keskin ve düzgün
    s = 2; h, w = hali.shape[:2]
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    M = cv2.getPerspectiveTransform(src, k * s)
    renk = cv2.warpPerspective(hali, M, (W * s, H * s), flags=cv2.INTER_CUBIC)
    alfa = cv2.warpPerspective(yuvarlak_maske(h, w, int(w * 0.01)), M, (W * s, H * s), flags=cv2.INTER_LINEAR)
    renk = cv2.resize(renk, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32)
    alfa = cv2.resize(alfa, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    # odanın ışığı: yeşil yer tutucunun parlaklığı
    gun = d['isik_gun']; ort = np.median(gun[d['hali'] > 0])
    isik = d['isik_gun' if zaman == 'gun' else 'isik_aksam'] / ort
    isik = cv2.GaussianBlur(isik, (0, 0), 2.5)
    isik = np.clip(isik, 0.45, 1.25) ** 0.85
    renk = renk * isik[..., None] * pozlama
    if zaman != 'gun':  # akşam ışığının rengi: zeminin akşam / gündüz oranı
        halka = (cv2.dilate(d['hali'], np.ones((61, 61))) > 0) & (d['hali'] == 0) & (d['onde'] == 0)
        oran = d['b4'][halka].mean(0) / np.maximum(d['b2'][halka].mean(0), 1)
        renk = renk * ((oran / oran.mean()) ** 0.7)[None, None, :]
    # fotoğrafın yumuşaklığı + hafif tane
    renk = cv2.GaussianBlur(renk, (0, 0), 0.7) + np.random.default_rng(1).normal(0, 1.6, renk.shape).astype(np.float32)
    sonuc = plaka.copy()
    # temas gölgesi (halının çevresinde, biraz önde)
    golge = cv2.GaussianBlur(alfa, (0, 0), 9) * 0.32
    sonuc *= (1 - golge)[..., None]
    # kalınlık: yakın kenarın altında ~1 cm koyu yan yüz
    yan = np.clip(np.roll(alfa, 4, axis=0) - alfa, 0, 1)
    kenar_renk = cv2.GaussianBlur(renk, (0, 0), 3) * 0.55
    sonuc = sonuc * (1 - yan[..., None]) + np.roll(kenar_renk, 4, axis=0) * yan[..., None]
    onde = cv2.GaussianBlur(d['onde'].astype(np.float32) / 255, (0, 0), 0.8)
    a = (alfa * (1 - onde))[..., None]
    sonuc = sonuc * (1 - a) + renk * a
    return np.clip(sonuc, 0, 255).astype(np.uint8)
if __name__ == '__main__':
    d = yukle(sys.argv[1]); z = sys.argv[4] if len(sys.argv) > 4 else 'gun'
    cv2.imwrite(sys.argv[3], olustur(d, hali_oku(sys.argv[2]), z), [cv2.IMWRITE_JPEG_QUALITY, 92])
