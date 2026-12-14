"""Ek Canva resimlerini (b6 boş oda gündüz, b7 boş oda akşam, b8 renk kodlu, b9 mor zemin) b1'e oturtur.
Kullanım: hizala_ek.py CANVA_KLASORU IS_KLASORU"""
import sys, numpy as np, cv2
C, S = sys.argv[1:3]
ref = cv2.imread(f'{S}/b2.png'); H, W = ref.shape[:2]  # halısız gündüz (zaten b1'e oturtulmuş)
sift = cv2.SIFT_create(8000)
g1 = cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY); k1, d1 = sift.detectAndCompute(g1, None)
for a in ('b6', 'b7', 'b8', 'b9'):
    im = cv2.imread(f'{C}/{a}.png')
    if a == 'b7':  # akşam: gri ton farkı büyük, eşitle
        g2 = cv2.createCLAHE(3.0, (8, 8)).apply(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY))
    else: g2 = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    k2, d2 = sift.detectAndCompute(g2, None)
    es = [x for x, y in cv2.BFMatcher().knnMatch(d2, d1, k=2) if x.distance < 0.72 * y.distance]
    p2 = np.float32([k2[x.queryIdx].pt for x in es]); p1 = np.float32([k1[x.trainIdx].pt for x in es])
    Hm, ic = cv2.findHomography(p2, p1, cv2.RANSAC, 2.5)
    i = ic.ravel() > 0; h = np.linalg.norm(cv2.perspectiveTransform(p2[i][None], Hm)[0] - p1[i], axis=1)
    print(a, 'eşleşme', len(es), 'iç', int(i.sum()), 'hata %.2f' % np.median(h), 'ölçek %.3f' % np.sqrt(abs(np.linalg.det(Hm[:2, :2]))))
    cv2.imwrite(f'{S}/{a}.png', cv2.warpPerspective(im, Hm, (W, H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE))
