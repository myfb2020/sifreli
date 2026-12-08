"""Masa (ve üstündekiler) çokgenlerini kare kare izler: masa üstü düzleminin homografisi.
Kullanım: python masa_takip.py KARE_KLASORU CIKTI.json BAS SON CIKGENLER.json
CIKGENLER.json: {"ust": [[x,y],...], "ekler": [[[x,y],...], ...]}  (BAS karesinde; ust = izlenecek masa üstü)"""
import sys, json, glob
import numpy as np, cv2
kl, cikti, bas, son, cj = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
C = json.load(open(cj)); hepsi = [C['ust']] + C['ekler']
kareler = sorted(glob.glob(kl + '/*.png'))[bas - 1:son]
onceki = cv2.cvtColor(cv2.imread(kareler[0]), cv2.COLOR_BGR2GRAY)
H = np.eye(3); sonuc = {bas: hepsi}
for i, yol in enumerate(kareler[1:], bas + 1):
    gri = cv2.cvtColor(cv2.imread(yol), cv2.COLOR_BGR2GRAY)
    ust = cv2.perspectiveTransform(np.float32(C['ust'])[None], H)[0]
    mk = np.zeros(gri.shape, np.uint8); cv2.fillPoly(mk, [np.round(ust).astype(np.int32)], 255)
    mk = cv2.erode(mk, np.ones((9, 9), np.uint8))
    p0 = cv2.goodFeaturesToTrack(onceki, 400, 0.005, 5, mask=mk)
    p1, st, _ = cv2.calcOpticalFlowPyrLK(onceki, gri, p0, None, winSize=(25, 25), maxLevel=3)
    iyi = st[:, 0] == 1
    Hs, _ = cv2.findHomography(p0[iyi], p1[iyi], cv2.RANSAC, 2.0)
    H = Hs @ H; H /= H[2, 2]
    sonuc[i] = [cv2.perspectiveTransform(np.float32(c)[None], H)[0].tolist() for c in hepsi]
    onceki = gri
json.dump(sonuc, open(cikti, 'w')); print('tamam', len(sonuc))
