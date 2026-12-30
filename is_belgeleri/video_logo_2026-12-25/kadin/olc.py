import cv2,numpy as np,sys
from ortak import anahtar
# baş üstü, omuz genişliği, orta: parçanın 12 karesinden ortanca
for k in sys.argv[1:]:
    c=cv2.VideoCapture(k+'.mp4'); n=int(c.get(7)); o=[]
    for j in np.linspace(3,n-12,12).astype(int):
        c.set(1,j); im=c.read()[1]; m=anahtar(im)[1]>.5
        t=np.where(m[:,200:560].any(1))[0][0]; h=np.where(m[t:t+190].any(0))[0]; w=[np.diff(np.where(r)[0][[0,-1]])[0] for r in m[560:640:20]]
        ha=[np.diff(np.where(r)[0][[0,-1]])[0] for r in m[t+150:t+200:10]]
        o.append((t,(h[0]+h[-1])/2,np.mean(w),np.mean(ha)))
    print(k,n,np.median(o,0).round(1),np.ptp(o,0).round(1))
