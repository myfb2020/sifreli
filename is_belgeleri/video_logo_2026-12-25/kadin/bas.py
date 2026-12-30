import cv2,numpy as np,json
from ortak import *
O=json.load(open('olcu.json'))
for k,n in SIRA:
    c=cv2.VideoCapture(k+'.mp4'); W=[];H=[];F=[]
    for j in list(range(2,n,12))+[n-3]:
        c.set(1,j); im=c.read()[1]; on,a=anahtar(im); m=a>.5
        t=np.where(m[:,250:500].sum(1)>8)[0][0]; w=m[t:t+240,200:560].sum(1)
        W.append(np.sort(w[:130])[-20:].mean())      # saç/baş genişliği
        hsv=cv2.cvtColor(im,cv2.COLOR_BGR2HSV); s=((hsv[...,0]<18)&(hsv[...,1]>50)&(hsv[...,1]<170)&(hsv[...,2]>110)&m)[t:t+230,200:560]
        F.append(np.sort(s.sum(1))[-60:].mean())      # yüz genişliği
    s=O[k][2]; print(k,'olcek',s,'sac',round(np.median(W),1),'->',round(np.median(W)*s,1),'yuz',round(np.median(F),1),'->',round(np.median(F)*s,1),'son/bas',round(W[0]*s),round(W[-1]*s))
