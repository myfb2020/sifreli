"""python degis.py v1 a-b[,c-d]  → vN_m_sessiz.mp4: eski logosuz görüntüden yalnız verilen kare aralıkları yeniden çizilir"""
import sys,subprocess,numpy as np
from multiprocessing import Pool
from cizim import ciz,W,H,FPS
v=sys.argv[1]; A=[i for r in sys.argv[2].split(',') for i in range(*map(int,r.split('-')))]
def f(i): return i,ciz(v,i/FPS)
if __name__=='__main__':
    o=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-i',f'{v}_sessiz.mp4','-f','rawvideo','-pix_fmt','bgr24','-'],stdout=subprocess.PIPE,bufsize=W*H*3)
    p=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-vf','scale=out_color_matrix=bt709','-c:v','libx264','-preset','fast','-crf','12','-pix_fmt','yuv420p','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',f'{v}_m_sessiz.mp4'],stdin=subprocess.PIPE)
    S=set(A); n=0; F=[]
    with Pool(3) as h:
        it=h.imap(f,A,chunksize=8)
        while len(t:=o.stdout.read(W*H*3))==W*H*3:
            if n in S:
                i,k=next(it); assert i==n; e=np.frombuffer(t,np.uint8).reshape(H,W,3); d=abs(k[700:1300:8,::8].astype(int)-e[700:1300:8,::8]).mean(); F.append(d); t=k.tobytes()
            p.stdin.write(t); n+=1
    p.stdin.close(); p.wait(); print(v,n,'orta bölge farkı en çok %.2f ort %.2f'%(max(F),np.mean(F)))
