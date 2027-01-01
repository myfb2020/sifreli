"""Duvardaki 'MARIANA SERIES' → 'MARINA SERIES' (st_4380'in ilk 5,4 sn'si): duvar düzlemi her karede izlenir, 5. harf (A) silinir, iki yan ortaya kayar; fark kareye geri eklenir."""
import cv2,numpy as np,sys
K='st_4380.mp4'; c=cv2.VideoCapture(K); L=[c.read()[1] for _ in range(346)]
R=150; X0,Y0,X1,Y1=330,372,800,478; S=3; ref=L[R]
g=lambda k:cv2.cvtColor(k,6)
def serit(H): # H: ref→kare
    A=np.array([[1/S,0,X0],[0,1/S,Y0],[0,0,1]],float); return H@A
def al(k,H): M=serit(H); return cv2.warpPerspective(k,M,((X1-X0)*S,(Y1-Y0)*S),flags=cv2.INTER_CUBIC|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REPLICATE)
def izle():
    sf=cv2.SIFT_create(4000,contrastThreshold=.015); m=np.zeros(ref.shape[:2],np.uint8); m[390:560,10:1075]=255
    kr,dr=sf.detectAndCompute(g(ref),m); Hs=[None]*len(L); H=np.eye(3)
    for i in list(range(R,-1,-1))+list(range(R+1,len(L))):
        if i==R+1: H=Hs[R].copy()
        mi=cv2.warpPerspective(m,H,(1080,1920)); ki,di=sf.detectAndCompute(g(L[i]),cv2.dilate(mi,np.ones((25,25))))
        q=[a for a,b in cv2.BFMatcher().knnMatch(dr,di,k=2) if a.distance<.75*b.distance]
        A=np.float32([kr[a.queryIdx].pt for a in q]); B=np.float32([ki[a.trainIdx].pt for a in q]); H2,inl=cv2.findHomography(A,B,cv2.RANSAC,1.5); H=H2; Hs[i]=H
        if i%30==0: print(i,len(q),int(inl.sum()))
    # zamanda yumuşat (titreme olmasın)
    P=np.array([cv2.perspectiveTransform(np.float32([[[X0,Y0]],[[X1,Y0]],[[X1,Y1]],[[X0,Y1]]]),h)[:,0] for h in Hs]); np.save('tabela_P2.npy',P); return P
if __name__=='__main__':
    P=izle(); q=np.float32([[X0,Y0],[X1,Y0],[X1,Y1],[X0,Y1]]); a=[]
    for i in(6,150,180,198,210,250,288,300,330,345): a.append(al(L[i],cv2.getPerspectiveTransform(q,P[i].astype(np.float32))))
    for x in a:
        for u in range(0,x.shape[1],60): cv2.line(x,(u,0),(u,14 if u%300 else 30),(0,0,255),1)
    cv2.imwrite('k/serit2.png',np.vstack(a)); d=np.diff(P,2,axis=0); print('titreme px',abs(d).mean(),abs(d).max())
