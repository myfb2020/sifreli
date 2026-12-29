"""kenar.json'dan katalog resmi: halı düz dikdörtgene (yuvarlakta daireye) çekilir, beyaz zemin + hafif gölge.
python uygula.py HAM_KLASOR KENAR_JSON CIKTI → CIKTI/KOD.jpg + CIKTI/kutu.json (foto_kutu.json biçimi)"""
import glob, json, sys
import cv2, numpy as np
from kenar_bul import maske
H, J, C = sys.argv[1:4]; R = json.load(open(J)); KUTU = {}
PAY = {4: (5, 5, 6, 6), 13: (3, 2, 3, 3), 14: (3, 2, 3, 3), 19: (9, 7, 9, 9), 30: (5, 5, 6, 6), 3: (2, 3, 3, 3), 1: (4, 4, 5, 5)}  # sol, üst, sağ, alt (px içeri)
CEVIR = {1, 4}       # yatay çekim → dik (katalogda bütün halılar dik)
EN = 1150
for kod, r in R.items():
    no = r["no"]; im = cv2.imread(glob.glob(f"{H}/{no:02d}.*")[0]); h0, w0 = im.shape[:2]
    if "elips" in r:
        (cx, cy), (a, b), aci = r["elips"]; p = 5 if no == 12 else 4; W = Hh = int(round((a + b) / 2 - 2 * p)); sekil = "yuvarlak"
        # eksenleri eşitle (dönme yok: hafif basıklık yalnız dikey/yatay ölçekle)
        c, s = abs(np.cos(np.radians(aci))), abs(np.sin(np.radians(aci))); gx = np.hypot(a*c, b*s) / 2 - p; gy = np.hypot(a*s, b*c) / 2 - p
        q = np.float32([[cx-gx, cy-gy], [cx+gx, cy-gy], [cx+gx, cy+gy], [cx-gx, cy+gy]])
    else:
        q = np.float32(r["dortgen"]); sekil = "dikdortgen"; l, t, g, b = PAY.get(no, (2, 2, 2, 2)); q += np.float32([[l, t], [-g, t], [-g, -b], [l, -b]])
        W = int(round((np.linalg.norm(q[1]-q[0]) + np.linalg.norm(q[2]-q[3])) / 2)); Hh = int(round((np.linalg.norm(q[3]-q[0]) + np.linalg.norm(q[2]-q[1])) / 2))
    o = min(1, EN / min(W, Hh), 1900 / max(W, Hh)); W, Hh = int(W*o), int(Hh*o)
    M = cv2.getPerspectiveTransform(q, np.float32([[0, 0], [W, 0], [W, Hh], [0, Hh]]))
    hali = cv2.warpPerspective(im, M, (W, Hh), flags=cv2.INTER_AREA if o < .8 else cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    A = np.full((Hh, W), 255, np.uint8)
    if sekil == "yuvarlak":
        A = np.zeros((Hh*4, W*4), np.uint8); cv2.ellipse(A, (W*2, Hh*2), (W*2-4, Hh*2-4), 0, 0, 360, 255, -1); A = cv2.resize(A, (W, Hh), interpolation=cv2.INTER_AREA)
    if no in (3, 19):    # dalgalı kenar: zemin görünen yerler beyaz kalsın
        A = cv2.GaussianBlur(cv2.warpPerspective(maske(im, no)*255, M, (W, Hh)), (0, 0), 1)
    if no in CEVIR: hali, A = cv2.rotate(hali, cv2.ROTATE_90_CLOCKWISE), cv2.rotate(A, cv2.ROTATE_90_CLOCKWISE); W, Hh = Hh, W
    p = int(max(min(W, Hh)*.09, max(W, Hh)*.05)); T = np.full((Hh+2*p, W+2*p, 3), 255, np.float32); a = np.zeros(T.shape[:2], np.float32); a[p:p+Hh, p:p+W] = A/255
    k = W/160; go = cv2.GaussianBlur(np.roll(a, (int(k*1.2), int(k*.6)), (0, 1)), (0, 0), max(2, k*1.3)); T *= (1-.085*go)[..., None]
    u = T[p:p+Hh, p:p+W]; al = (A/255)[..., None]; u[:] = u*(1-al) + hali*al
    cv2.imwrite(f"{C}/{kod}.jpg", T.round().clip(0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 87, cv2.IMWRITE_JPEG_OPTIMIZE, 1, cv2.IMWRITE_JPEG_PROGRESSIVE, 1])
    KUTU[kod] = [p, p, p+W, p+Hh, sekil]; e = hali[2:8].reshape(-1, 3).mean(0).round(); print(kod, (W, Hh), "kenar rengi", e[::-1])
json.dump(KUTU, open(C + "/kutu.json", "w"))
