import wave,numpy as np
from pathlib import Path
for y in sorted(Path('ham').glob('*.wav')):
    f=wave.open(str(y)); sr=f.getframerate(); assert f.getnchannels()==1 and f.getsampwidth()==2
    x=np.frombuffer(f.readframes(f.getnframes()),np.int16)/32768
    n=sr//100; r=np.sqrt((x[:len(x)//n*n].reshape(-1,n)**2).mean(1)); a=np.where(r>.006)[0]
    x=x[max(0,a[0]*n-int(.06*sr)):min(len(x),(a[-1]+1)*n+int(.15*sr))].copy()
    r=np.sqrt((x[:len(x)//n*n].reshape(-1,n)**2).mean(1)); k=.11/np.sqrt((r[r>.01]**2).mean()); x*=k
    p=abs(x).max(); 
    if p>.9: x=np.where(abs(x)>.7,np.sign(x)*(.7+.25*np.tanh((abs(x)-.7)/.25)),x)
    e=int(.02*sr); x[:e]*=np.linspace(0,1,e); x[-e:]*=np.linspace(1,0,e)
    o=wave.open(f'../ses/{y.name}','wb'); o.setnchannels(1); o.setsampwidth(2); o.setframerate(sr); o.writeframes((x*32767).astype('<i2').tobytes()); o.close()
    print(y.stem,round(len(x)/sr,1),round(k,2),round(p,2),end=' | ')
