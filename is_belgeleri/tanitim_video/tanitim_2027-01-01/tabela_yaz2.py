from tabela2 import *
import subprocess
W,Hh=(X1-X0)*S,(Y1-Y0)*S; q=np.float32([[X0,Y0],[X1,Y0],[X1,Y1],[X0,Y1]]); P=np.load('tabela_P2.npy')
B0,B1,SOL,SAG,N0,KA,KB=72,224,92,1296,450,47,-48     # harf kutusu, 'MARI' sonu, kayma; 'NA SERIES' N1'den başlar
N1=557; xs=np.arange(W,dtype=np.float32)
def rampa(a,b): return np.clip((xs-a)/(b-a),0,1)
FARK=[None]
def duzelt(x,tam):
    x=x.astype(np.float32); u=cv2.GaussianBlur(x[B0-16:B0].mean(0)[None],(0,0),12)[0]; d=cv2.GaussianBlur(x[B1:B1+16].mean(0)[None],(0,0),12)[0]
    if tam: FARK[0]=u-d
    else: u=d+FARK[0]
    t=(np.arange(B0,B1)-B0+8)/(B1-B0+16.); bg=u[None]*(1-t)[:,None,None]+d[None]*t[:,None,None]; k=x[B0:B1]-bg
    k=k*(rampa(SOL-14,SOL)*(1-rampa(SAG,SAG+14)))[None,:,None]
    a=k*(1-rampa(N0-5,N0+5))[None,:,None]; b=k*rampa(N1-4,N1+4)[None,:,None]; T=lambda m,s:np.roll(m,s,1)
    y=x.copy(); kenar=np.minimum(1,np.minimum(np.arange(B1-B0),np.arange(B1-B0)[::-1])/8.)[:,None,None]*(rampa(SOL-30,SOL-14)*(1-rampa(SAG+14,SAG+30)))[None,:,None]
    y[B0:B1]+=(bg+T(a,KA)+T(b,KB)-x[B0:B1])*kenar; return y-x
if __name__=='__main__':
    B=[];p=subprocess.Popen('ffmpeg -nostdin -v error -y -f rawvideo -pix_fmt bgr24 -s 1080x1920 -r 30 -i - -c:v libx264 -preset veryfast -crf 9 -pix_fmt yuv420p ../tanitim46/st_4380m.mp4'.replace('-nostdin ','').split(),stdin=subprocess.PIPE); O=[]
    BIR=np.full((1920,1080),255,np.uint8)
    for i,k in enumerate(L):
        M=cv2.getPerspectiveTransform(q,P[i].astype(np.float32)); G=serit(M); v=cv2.warpPerspective(BIR,G,(W,Hh),flags=cv2.WARP_INVERSE_MAP|cv2.INTER_NEAREST)
        if v[B1-10:B1,SOL:SAG].any(): f=duzelt(al(k,M),v[B0-16:B0].all()); h=cv2.warpPerspective(cv2.GaussianBlur(f,(0,0),.9),G,(1080,1920)); k=np.clip(k+h,0,255).round().astype(np.uint8)
        p.stdin.write(k.tobytes())
        if i in(170,190,205,215,240,255,270,288,310,335): O.append(cv2.resize(k[0:300,100:1060],(960,300)))
    c=cv2.VideoCapture('st_4380.mp4'); n=0
    while 1:
        ok,k=c.read()
        if not ok: break
        if n>=len(L): p.stdin.write(k.tobytes())
        n+=1
    p.stdin.close(); p.wait(); print(n); cv2.imwrite('k/yeni2.jpg',np.vstack([np.hstack(O[i:i+2]) for i in range(0,10,2)]))
