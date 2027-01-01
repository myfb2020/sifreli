"""A videosunun sunuculu bölümünde duvardaki gömülü logo plakasını duvar rengiyle kapatır (sonra köşeye bizim logo gelir)."""
import cv2,numpy as np,subprocess
c=cv2.VideoCapture('src/A.mp4'); W,H=1080,1920; F=np.float32
cx,cy,R=551,171,130; o=5; x0,y0,x1,y1=cx-R-40,cy-R-30,cx+R+40,cy+R+40
yy,xx=np.mgrid[y0:y1,x0:x1]; r=np.hypot(xx-cx,yy-cy); M=(r<R).astype(F); yum=cv2.GaussianBlur((r<R-4).astype(F),(0,0),4)[...,None]
p=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s','1080x1920','-r','30','-i','-','-c:v','libx264','-preset','fast','-crf','12','-g','15','-pix_fmt','yuv420p','cA1.mp4'],stdin=subprocess.PIPE)
rng=np.random.default_rng(1); on=None; i=0
while True:
    ok,k=c.read()
    if not ok: break
    k=cv2.resize(k,(W,H),interpolation=cv2.INTER_AREA); s=cv2.resize(k,(54,96)).astype(F)
    if on is not None and abs(s-on).mean()>18: print('kesme',i/30); break
    on=s; b=k[y0:y1,x0:x1].astype(F); kb=cv2.resize(b,None,fx=1/o,fy=1/o,interpolation=3); m=cv2.resize(M,(kb.shape[1],kb.shape[0]),interpolation=3)>0
    f=kb.copy(); f[m]=kb[~m].mean(0)
    for bl in(25,13,7,3):
        for _ in range(60 if bl>5 else 250): g=cv2.blur(f,(bl,bl),borderType=cv2.BORDER_REPLICATE); f[m]=g[m]
    d=cv2.resize(f,(b.shape[1],b.shape[0]),interpolation=cv2.INTER_CUBIC)+cv2.GaussianBlur(rng.standard_normal(b.shape[:2]).astype(F),(0,0),.8)[...,None]*2.2
    k[y0:y1,x0:x1]=np.clip(b*(1-yum)+d*yum,0,255).astype(np.uint8); p.stdin.write(k.tobytes())
    if i in(0,45,90,140): cv2.imwrite(f'ls_{i}.png',k[:900])
    i+=1
p.stdin.close(); p.wait()
