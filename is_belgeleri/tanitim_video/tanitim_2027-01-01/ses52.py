"""Konuşmaları dizer, müzikle karıştırır → ses52.wav, kon52.wav (yalnız konuşma). (dosya, başı, sonu, videodaki yeri, sondan kısma [sn, dB])"""
import sys,json,subprocess,numpy as np
T='../tanitim46/'; KD='../logo23/kadin/'; S=48000; N=120*S
def oku(f,k=1): return np.frombuffer(subprocess.run(['ffmpeg','-nostdin','-v','error','-i',f,'-f','f32le','-ac',str(k),'-ar',str(S),'-'],capture_output=True).stdout,np.float32).reshape(-1,k).astype(np.float64).squeeze()
PARCA=[(T+'h_K7.wav',3.17,5.10,4.95),(T+'h_K4.wav',.10,3.98,7.85),
 ('h_C.wav',.0,9.35,12.13),(T+'h_K8.wav',.04,3.72,21.9,.20,7),
 ('h_B.wav',.0,8.45,35.92),(T+'h_K8.wav',7.82,9.06,45.1),(T+'h_K8.wav',9.985,11.35,46.55),
 ('h_A.wav',.0,9.15,59.95),(T+'h_K10.wav',1.0,1.54,73.4),(T+'h_K10.wav',1.88,2.46,76.4),(T+'h_K10.wav',9.86,10.72,79.3),(T+'h_K10.wav',3.9,4.52,81.35),(T+'h_K10.wav',5.02,6.04,83.3),(T+'h_K10.wav',6.26,6.95,85.35),(T+'h_K10.wav',7.18,7.7,87.4),
 (T+'h_K7.wav',10.82,14.1,90.3,.16,6),(T+'h_K9.wav',.02,3.36,97.02),(T+'h_K9.wav',11.74,14.75,101.3),
 (T+'h_K5.wav',.44,1.80,105.3),(T+'gor_yeni.wav',.09,2.75,106.82),
 (T+'h_K4.wav',4.60,8.62,110.05),(KD+'h_A3.wav',2.25,2.858,114.18),(T+'h_K4.wav',10.812,12.0,114.82),(T+'h_K3.wav',12.30,13.52,117.5)]
def kon(a,b):
    n=len(a)+len(b)-1; m=1<<int(np.ceil(np.log2(n))); r=np.fft.irfft(np.fft.rfft(a,m)*np.fft.rfft(b,m),m)[:n]; i=(len(b)-1)//2; return r[i:i+len(a)]
def konus(x): e=np.array([x[i:i+960].std() for i in range(0,len(x)-960,960)]); return np.sqrt((e[e>e.max()*.12]**2).mean())
_s={}
def dosya(f):
    if f not in _s:
        x=oku(f)
        if f in('h_A.wav','h_B.wav','h_C.wav'): x=oku('_t.wav') if 0 else x
        _s[f]=x*(.1/konus(x))
    return _s[f]
y=np.zeros(N)
for f,a,b,t,*k in PARCA:
    s=dosya(f)[int(a*S):int(b*S)].copy(); m=int(.008*S); s[:m]*=np.linspace(0,1,m); n=int((.25 if f.startswith('h_') else .012)*S); s[-n:]*=np.cos(np.linspace(0,np.pi/2,n))**2
    if k: q=int((k[0]+.06)*S); g=10**(-k[1]/20); r=int(.06*S); s[-q:-q+r]*=np.linspace(1,g,r); s[-q+r:]*=g
    i=int(t*S); y[i:i+len(s)]+=s
y.astype(np.float32).tofile('_k.f32')
subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-f','f32le','-ar',str(S),'-ac','1','-i','_k.f32','-af','highpass=f=75,acompressor=threshold=-22dB:ratio=2.2:attack=8:release=160,volume=9dB,alimiter=limit=0.8','kon52.wav'],check=True); y=oku('kon52.wav')[:N]; y=np.pad(y,(0,N-len(y)))
m=oku('m52.wav',2)[:N]; m=np.pad(m,((0,N-len(m)),(0,0)))*.6
# atölye bölümü: çekimin kendi dikiş / zımba sesi müziğin altında
at=oku(T+'../logo23/ham/rono_uyum.mp4',2)[int(.05*S):int(8.0*S)]; at=at/abs(at).max()*.30; q=int(.3*S); at[:q]*=np.linspace(0,1,q)[:,None]; at[-q:]*=np.linspace(1,0,q)[:,None]; m[89*S:89*S+len(at)]+=at
e=(kon(np.abs(y),np.ones(2400)/2400)>.012).astype(float); w=np.hanning(int(.55*S)); w/=w.sum(); e=np.minimum(1,kon((kon(e,np.ones(int(.4*S)))>.5).astype(float),w)); m*=(1-.70*e)[:,None]
k=m*.5+y[:,None]; k.astype(np.float32).tofile('_k.f32'); c=['ffmpeg','-nostdin','-y','-f','f32le','-ar',str(S),'-ac','2','-i','_k.f32','-af']; L='loudnorm=I=-14.5:TP=-1.5:LRA=11'
j=subprocess.run(c+[L+':print_format=json','-f','null','-'],capture_output=True,text=True).stderr; j=json.loads(j[j.rindex('{'):j.rindex('}')+1])
subprocess.run(c+[L+f":measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true,aresample={S},atrim=0:120",'ses52.wav'],capture_output=True,check=True); print(j['input_i'],j['input_tp'])
