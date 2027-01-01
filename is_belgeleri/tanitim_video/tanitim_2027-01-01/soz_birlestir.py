import numpy as np,subprocess,sys
S=48000
def oku(f): return np.frombuffer(subprocess.run(['ffmpeg','-v','error','-i',f,'-f','f32le','-ac','1','-ar','48000','-'],capture_output=True).stdout,np.float32).astype(float)
a=oku('a88.wav'); k=oku('k9q.wav'); r=.88
rms=lambda x:np.sqrt((x**2).mean())
ka,kb=(.10-.05)/1.02,(1.07-.05)/1.02; seg=k[int(ka*S):int(kb*S)].copy()
ta,tb=1.68/r,2.52/r; print('hedef',round(ta,3),round(tb,3),'parça',round(kb-ka,3))
seg*=rms(a[int(ta*S):int(tb*S)])/rms(seg)
def sol(x,n=480): x=x.copy(); w=np.linspace(0,1,n); x[:n]*=w; x[-n:]*=w[::-1]; return x
b=int(tb*S)-len(seg)+int(.01*S); y=np.zeros(int(3.9*S)); p=sol(a[:b+240]); p=sol(a[:int((1.40/r+.03)*S)]); y[:len(p)]+=p; y[b:b+len(seg)]+=sol(seg); q=sol(a[int(tb*S)-120:int(3.45/r*S)]); i=int(tb*S)-120; q=q[:len(y)-i]; y[i:i+len(q)]+=q
y.astype(np.float32).tofile('_x.f32'); subprocess.run('ffmpeg -v error -y -f f32le -ar 48000 -ac 1 -i _x.f32 -c:a pcm_f32le ../tanitim46/h_Y1.wav',shell=True)
# hece tepe grafiği yerine: pencere seviyesi
for ad,x in(('a88',a[int(1.6*S):int(3.0*S)]),('Y1',y[int(1.6*S):int(3.0*S)])): print(ad,[round(float(rms(x[j:j+2400])),3) for j in range(0,len(x)-2400,2400)])
