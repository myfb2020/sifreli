"""Konuşma parçalarını dizer, müzikle karıştırır: python ses.py v1|v2|v3 → ses_vN.wav, kon_vN.wav (yalnız konuşma)
PARCA: (dosya, başı, sonu, videodaki yeri). Okunuşu bozuk sözcükler öteki çekimlerden (BENIOKU).
gor_yeni.wav = K6'nın 2. okuması (3,68–6,36 sn), 'gör'ün son r'si 8 dB kısık (gor.py: g2_8)."""
import sys,json,subprocess,numpy as np
def kon(a,b):
    n=len(a)+len(b)-1; m=1<<int(np.ceil(np.log2(n))); r=np.fft.irfft(np.fft.rfft(a,m)*np.fft.rfft(b,m),m)[:n]; i=(len(b)-1)//2; return r[i:i+len(a)]
S=48000; KD='../logo23/kadin/'
def oku(f,k=1): return np.frombuffer(subprocess.run(['ffmpeg','-nostdin','-v','error','-i',f,'-f','f32le','-ac',str(k),'-ar',str(S),'-'],capture_output=True).stdout,np.float32).reshape(-1,k).astype(np.float64).squeeze()
PARCA={
'v1':[('h_K4.wav',.10,3.98,1.85),('h_K4.wav',4.60,8.62,6.35),(KD+'h_A3.wav',2.25,2.858,10.76),('h_K4.wav',10.812,12.0,11.40),('h_K5.wav',.44,1.80,18.6),('gor_yeni.wav',.09,2.75,20.12)],
'v2':[('h_K2.wav',.04,.90,.45),('h_K1.wav',.12,.915,1.52),('h_K2.wav',1.735,3.86,2.315),('h_K3.wav',4.55,5.26,4.75),('h_K3.wav',5.44,6.42,6.2),('h_K16.wav',8.845,9.44,7.8),('h_K3.wav',7.5,10.80,9.66),(KD+'h_A3.wav',2.235,2.858,13.3,.06),('h_K3.wav',12.30,13.52,14.2),('h_K5.wav',.44,1.80,18.6),('gor_yeni.wav',.09,2.75,20.12)],
'v3':[]}
MUZ={'v1':('m1.wav',.55),'v2':('m2.wav',.62),'v3':('m3.wav',1)}
def konus(x):
    e=np.array([x[i:i+960].std() for i in range(0,len(x)-960,960)]); return np.sqrt((e[e>e.max()*.12]**2).mean())
_s={}
def dosya(f):
    if f not in _s: x=oku(f); _s[f]=x*(.1/konus(x))
    return _s[f]
def yap(v):
    N=23*S; y=np.zeros(N)
    for f,a,b,t,*sn in PARCA[v]:
        s=dosya(f)[int(a*S):int(b*S)].copy(); m=int(.008*S); s[:m]*=np.linspace(0,1,m); n=int((sn[0] if sn else .008)*S); s[-n:]*=np.cos(np.linspace(0,np.pi/2,n))**2; i=int(t*S); y[i:i+len(s)]+=s
    if PARCA[v]:
        y.astype(np.float32).tofile('_k.f32')
        subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-f','f32le','-ar',str(S),'-ac','1','-i','_k.f32','-af','highpass=f=70,acompressor=threshold=-22dB:ratio=2.2:attack=8:release=160,volume=9dB,alimiter=limit=0.8',f'kon_{v}.wav'],check=True); y=oku(f'kon_{v}.wav')[:N]; y=np.pad(y,(0,N-len(y)))
    mf,g=MUZ[v]; m=oku(mf,2)[:N]; m=np.pad(m,((0,N-len(m)),(0,0)))*g
    if PARCA[v]:
        e=(kon(np.abs(y),np.ones(2400)/2400)>.006).astype(float); w=np.hanning(int(.5*S)); w/=w.sum()
        e=np.minimum(1,kon((kon(e,np.ones(int(.35*S)))>.5).astype(float),w)); m*=(1-.76*e)[:,None]
    k=m*.5+y[:,None]*1.0; q=int(.7*S); k[-q:]*=np.cos(np.linspace(0,np.pi/2,q))[:,None]; k.astype(np.float32).tofile('_k.f32')
    c=['ffmpeg','-nostdin','-y','-f','f32le','-ar',str(S),'-ac','2','-i','_k.f32','-af']; L='loudnorm=I=-14.5:TP=-1.5:LRA=11'
    e=subprocess.run(c+[L+':print_format=json','-f','null','-'],capture_output=True,text=True).stderr; j=json.loads(e[e.rindex('{'):e.rindex('}')+1])
    subprocess.run(c+[L+f":measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true,aresample={S},atrim=0:23",f'ses_{v}.wav'],capture_output=True,check=True); print(v,j['input_i'])
if __name__=='__main__':
    for v in sys.argv[1:]: yap(v)
