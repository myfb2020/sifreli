import cv2,numpy as np
c=cv2.VideoCapture('cRONO.mp4'); L=[]
for t in np.arange(8.3,12.4,.25):
    c.set(1,int(t*24)); L.append(c.read()[1][80:160])
L=np.array(L).astype(np.float32); m=L.mean(0); s=L.std(0).max(-1)
k=m.astype(np.uint8); cv2.imwrite('m.png',np.vstack([L[0].astype(np.uint8),k,cv2.cvtColor(np.clip(s*8,0,255).astype(np.uint8),8)]))
M=cv2.dilate((cv2.morphologyEx((m[...,2]>95).astype(np.uint8),cv2.MORPH_OPEN,np.ones((2,2)))*255),np.ones((15,15)))
b=cv2.inpaint(k,M,9,cv2.INPAINT_TELEA).astype(np.float32); al=np.clip((m-b)[...,2]/(225-b[...,2]),0,1)*(cv2.GaussianBlur(M,(3,3),0)>0); r=al[:,330:530]; a=np.zeros_like(al); a[:,440:640]=r
y=b*(1-a[...,None])+np.array([113,186,226],np.float32)*a[...,None]; np.save('rono_baslik.npy',y[:,300:780]); cv2.imwrite('m4.png',np.clip(y,0,255).astype(np.uint8))
