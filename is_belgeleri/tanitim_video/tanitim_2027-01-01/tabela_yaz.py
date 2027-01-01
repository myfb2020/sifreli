from tabela import *
import subprocess
W,Hh=(X1-X0)*S,(Y1-Y0)*S; q=np.float32([[X0,Y0],[X1,Y0],[X1,Y1],[X0,Y1]]); P=np.load('tabela_P.npy')
B0,B1,SOL,SAG,N0,KA,KB=72,224,92,1296,450,47,-48     # harf kutusu, 'MARI' sonu, kayma; 'NA SERIES' N1'den başlar
N1=557; xs=np.arange(W,dtype=np.float32)
def rampa(a,b): return np.clip((xs-a)/(b-a),0,1)
def duzelt(x):
    x=x.astype(np.float32); u=cv2.GaussianBlur(x[B0-16:B0].mean(0)[None],(0,0),12)[0]; d=cv2.GaussianBlur(x[B1:B1+16].mean(0)[None],(0,0),12)[0]
    t=(np.arange(B0,B1)-B0+8)/(B1-B0+16.); bg=u[None]*(1-t)[:,None,None]+d[None]*t[:,None,None]; k=x[B0:B1]-bg
    k=k*(rampa(SOL-14,SOL)*(1-rampa(SAG,SAG+14)))[None,:,None]
    a=k*(1-rampa(N0-5,N0+5))[None,:,None]; b=k*rampa(N1-4,N1+4)[None,:,None]; T=lambda m,s:np.roll(m,s,1)
    y=x.copy(); kenar=np.minimum(1,np.minimum(np.arange(B1-B0),np.arange(B1-B0)[::-1])/8.)[:,None,None]*(rampa(SOL-30,SOL-14)*(1-rampa(SAG+14,SAG+30)))[None,:,None]
    y[B0:B1]+=(bg+T(a,KA)+T(b,KB)-x[B0:B1])*kenar; return y-x
if __name__=='__main__':
    p=subprocess.Popen('ffmpeg -nostdin -v error -y -f rawvideo -pix_fmt bgr24 -s 1080x1920 -r 30 -i - -c:v libx264 -preset veryfast -crf 9 -pix_fmt yuv420p st_4380m.mp4'.replace('-nostdin ','').split(),stdin=subprocess.PIPE); O=[]
    for i,k in enumerate(L):
        M=cv2.getPerspectiveTransform(q,P[i].astype(np.float32)); f=duzelt(al(k,M)); G=serit(M)
        h=cv2.warpPerspective(cv2.GaussianBlur(f,(0,0),.9),G,(1080,1920),flags=cv2.INTER_AREA if 0 else cv2.INTER_LINEAR); y=np.clip(k+h,0,255).round().astype(np.uint8); p.stdin.write(y.tobytes())
        if i in(6,40,75,110,150,160): O.append(cv2.resize(y[330:560,140:940],(1600,460),interpolation=cv2.INTER_CUBIC))
    p.stdin.close(); p.wait(); cv2.imwrite('k/yeni.png',np.vstack(O))
