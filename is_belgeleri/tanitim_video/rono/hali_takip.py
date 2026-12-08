"""Canva klibindeki halının yerini kare kare izler (zemin düzlemi homografisi).
Kullanım: python hali_takip.py KARE_KLASORU CIKTI.json x1,y1,...,x4,y4 BAS SON
(BAS. karedeki dört köşe; BAS..SON kareleri, 1'den başlar). Çıktı: köşeler + homografiler (BAS karesinden)"""
import sys, json, glob
import numpy as np, cv2
kl, cikti, q = sys.argv[1], sys.argv[2], sys.argv[3]
Q = np.array([float(v) for v in q.split(',')], np.float32).reshape(4, 2)
bas, son = int(sys.argv[4]), int(sys.argv[5])
kareler = sorted(glob.glob(kl + '/*.png'))[bas - 1:son]
onceki = cv2.cvtColor(cv2.imread(kareler[0]), cv2.COLOR_BGR2GRAY)
H = np.eye(3); sonuc = [Q.tolist()]; hler = [H.tolist()]
def maske(H, sekil):
    q = cv2.perspectiveTransform(Q[None], H)[0]
    m = q.mean(0); q = m + (q - m) * 1.5           # halı + çevresindeki zemin
    mk = np.zeros(sekil, np.uint8); cv2.fillConvexPoly(mk, q.astype(np.int32), 255)
    return mk
for yol in kareler[1:]:
    gri = cv2.cvtColor(cv2.imread(yol), cv2.COLOR_BGR2GRAY)
    p0 = cv2.goodFeaturesToTrack(onceki, 1500, 0.005, 6, mask=maske(H, gri.shape))
    p1, st, _ = cv2.calcOpticalFlowPyrLK(onceki, gri, p0, None, winSize=(31, 31), maxLevel=4)
    p0r, st2, _ = cv2.calcOpticalFlowPyrLK(gri, onceki, p1, None, winSize=(31, 31), maxLevel=4)
    iyi = (st[:, 0] == 1) & (st2[:, 0] == 1) & (np.linalg.norm(p0 - p0r, axis=2)[:, 0] < 1.0)
    Hs, ic = cv2.findHomography(p0[iyi], p1[iyi], cv2.RANSAC, 2.0)
    H = Hs @ H; H /= H[2, 2]
    sonuc.append(cv2.perspectiveTransform(Q[None], H)[0].tolist()); hler.append(H.tolist())
    print(yol[-7:-4], int(iyi.sum()), int(ic.sum()), [round(v) for v in np.array(sonuc[-1]).ravel()])
    onceki = gri
json.dump({'bas': bas, 'koseler': sonuc, 'H': hler}, open(cikti, 'w'))
