"""Yuvarlak SPC: tanitim_video/oda.jpg üstüne elle hesaplanan perspektifle. python spc_oda.py KOD"""
import sys, cv2, numpy as np
from yerlestir import hali
im=cv2.imdecode(np.fromfile('../tanitim_video/oda.jpg',np.uint8),1); h,w=im.shape[:2]; R,A,s=hali(sys.argv[1]); H,W=R.shape[:2]
q=np.float32([[790-401,752],[790+401,752],[790+759,1468],[790-759,1468]]); M=cv2.getPerspectiveTransform(np.float32([[0,0],[W,0],[W,H],[0,H]]),q)
g=cv2.warpPerspective(R,M,(w,h),flags=cv2.INTER_AREA).astype(np.float32); a=cv2.warpPerspective(A,M,(w,h)).astype(np.float32)/255
f=im.astype(np.float32); L=cv2.GaussianBlur(cv2.cvtColor(im,cv2.COLOR_BGR2GRAY).astype(np.float32),(0,0),22); z=np.median(L[a>.5]); I=np.clip(L/z,.6,1.5)**.8
g*=I[...,None]*np.float32([.94,.985,1.03])*.93
ge=cv2.GaussianBlur(np.roll(a,9,0),(0,0),11); f*=(1-.38*ge*(1-a))[...,None]; o=f*(1-a[...,None])+g*a[...,None]
al=np.clip(a-np.roll(a,-5,0),0,1); o*=(1-.35*cv2.GaussianBlur(al,(0,0),1.3))[...,None]
cv2.imencode('.jpg',o.clip(0,255).astype(np.uint8)[440:1549],[1,94])[1].tofile('sahne/spc.jpg')
