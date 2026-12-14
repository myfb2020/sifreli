# Eşdikdörtgen (360°) dış mekân fotoğrafından pencere için düz görünüm keser
import cv2, numpy as np, sys
kaynak, cikti, lon0, lat0, hfov = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5])
im = cv2.imread(kaynak); H, W = im.shape[:2]
w, h = 1600, 1100
f = (w / 2) / np.tan(np.radians(hfov / 2))
x, y = np.meshgrid(np.arange(w) - w / 2, np.arange(h) - h / 2)
d = np.stack([x, -y, np.full_like(x, f)], -1).astype(np.float64)
d /= np.linalg.norm(d, axis=-1, keepdims=True)
a = np.radians(lat0); R = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
d = d @ R.T
lon = np.degrees(np.arctan2(d[..., 0], d[..., 2])) + lon0; lat = np.degrees(np.arcsin(d[..., 1]))
mx = ((lon / 360 + 0.5) % 1) * W; my = (0.5 - lat / 180) * H
gun = cv2.remap(im, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_AREA if False else cv2.INTER_LINEAR)
cv2.imwrite(cikti + '_gun.jpg', gun, [cv2.IMWRITE_JPEG_QUALITY, 86])
# gece: koyu, mavi; gökyüzü (parlak mavi) lacivert
f32 = gun.astype(np.float32) / 255
hsv = cv2.cvtColor(gun, cv2.COLOR_BGR2HSV)
gok = ((hsv[..., 0] > 90) & (hsv[..., 0] < 130) & (hsv[..., 1] > 40)) | (hsv[..., 2] > 235)
gok = cv2.GaussianBlur(gok.astype(np.float32), (0, 0), 6)[..., None]
lum = f32.mean(-1, keepdims=True)
gece = lum * np.array([0.16, 0.09, 0.07]) * 0.9  # BGR: mavimsi
gokr = np.linspace(0, 1, h)[:, None, None]
lacivert = np.array([0.19, 0.09, 0.05]) * (1 - gokr * 0.4) + np.array([0.33, 0.25, 0.23]) * gokr * 0.4
gece = gece * (1 - gok) + lacivert * gok
cv2.imwrite(cikti + '_gece.jpg', np.clip(gece * 255, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 86])
