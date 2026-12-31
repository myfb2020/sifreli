# 'gör'ün sonundaki hışırtılı r'yi yumuşat: 4 okumayı kes, r kuyruğunu 0/6/12 dB kıs + kısalt
import numpy as np,subprocess
S=48000
def oku(f): return np.frombuffer(subprocess.run(['ffmpeg','-nostdin','-v','error','-i',f,'-f','f32le','-ac','1','-ar',str(S),'-'],capture_output=True).stdout,np.float32).copy()
def yaz(f,x): subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-f','f32le','-ar',str(S),'-ac','1','-i','-',f],input=x.astype(np.float32).tobytes())
x=oku('h_K6.wav'); r=oku('refg.wav')
def duz(s): return ' '.join(f"{20*np.log10(s[i:i+1440].std()+1e-6):.0f}" for i in range(0,len(s)-1440,1440))
print('ref son 0.45',duz(r[-int(.9*S):]))
for n,(a,b,rr) in enumerate([(.18,2.86,2.585),(3.68,6.36,6.10),(7.42,10.14,9.845),(11.40,14.06,13.785)],1):
    for d in (0,8,14):
        s=x[int(a*S):int(b*S)].copy(); i=int((rr-a)*S); m=int(.03*S); g=np.ones(len(s)); g[i:i+m]=np.linspace(1,10**(-d/20),m); g[i+m:]=10**(-d/20)
        if d: u=int(.13*S); g[i+m:i+m+u]*=np.cos(np.linspace(0,np.pi/2,u)); g[i+m+u:]=0
        yaz(f'g{n}_{d}.wav',np.r_[np.zeros(4800),s*g,np.zeros(9600)])
