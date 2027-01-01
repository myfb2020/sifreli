"""PSOLA ile konuşma uzatma (yankısız) + yankı ölçümü: LPC artığının basıklığı (yankı/faz dağılması düşürür), tepe/ortalama"""
import sys,numpy as np,subprocess,parselmouth as pm
from parselmouth.praat import call
from scipy.signal import lfilter
S=48000
def oku(f,a=0,b=None):
    x=np.frombuffer(subprocess.run(['ffmpeg','-v','error','-i',f,'-f','f32le','-ac','1','-ar','48000','-'],capture_output=True).stdout,np.float32).astype(float); return x[int(a*S):None if b is None else int(b*S)]
def psola(x,k): # k: süre çarpanı
    s=pm.Sound(x,S); return call(s,'Lengthen (overlap-add)',100,400,k).values[0]
def olc(x):
    from scipy.signal import resample_poly
    y=resample_poly(x,1,3); n=480; K=[]
    for i in range(0,len(y)-n,240):
        w=y[i:i+n]*np.hanning(n)
        if np.sqrt((w**2).mean())<.02*abs(y).max(): continue
        r=np.correlate(w,w,'full')[n-1:n+17]; R=np.array([[r[abs(a-b)] for a in range(16)] for b in range(16)])+np.eye(16)*r[0]*1e-3; a=np.linalg.solve(R,r[1:17]); e=lfilter(np.r_[1,-a],[1],y[i:i+n]); e=e-e.mean(); K.append((e**4).mean()/(e**2).mean()**2)
    return np.median(K),np.mean(K)
if __name__=='__main__':
    T='../tanitim46/'; a=oku(T+'h_K11.wav',0,3.45); k=oku(T+'h_K9.wav',11.74,14.75)
    for ad,x in(('K11 çekim',a),('K11 rubberband',oku('a88.wav',0,3.45/.88)),('K11 psola',psola(a,1/.88)),('v3 cümle1',oku(T+'h_Y1.wav')),('K9 çekim',k),('v3 cümle2',oku(T+'h_Y3.wav')),('K9 psola',psola(k,1/.92))): print('%-16s basıklık orta %.2f ort %.2f  süre %.2f'%((ad,)+olc(x)+(len(x)/S,)))
