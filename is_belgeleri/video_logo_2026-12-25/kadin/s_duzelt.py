# B4: 'siparişlerinizin' başındaki zayıf s yerine aynı kaydın dolgun s'si
import numpy as np,wave,sys
def oku(f):
    w=wave.open(f);return np.frombuffer(w.readframes(w.getnframes()),'<i2').astype(np.float64)/32768
def yaz(f,x):
    w=wave.open(f,'wb');w.setnchannels(1);w.setsampwidth(2);w.setframerate(48000);w.writeframes((x.clip(-1,1)*32767).astype('<i2').tobytes());w.close()
def bul(x,a,b):   # s'nin tiz enerjisi en dolu aralığı
    r=[(np.abs(np.fft.rfft(x[i:i+480]*np.hanning(480)))[45:120]**2).sum()/(1e-9+(np.abs(np.fft.rfft(x[i:i+480]*np.hanning(480)))[1:20]**2).sum()) for i in range(int(a*48000),int(b*48000),240)]
    r=np.array(r); return [a+i*.005 for i in np.where(r>3)[0]]
X=oku('h_B4.wav')
def duzelt(kay,uz,db,ad):
    x=X.copy(); t=bul(X,*kay); a,b=int((t[0]+.004)*48000),int((t[-1]+.004)*48000); s=X[a:b]
    n=int(uz*48000); g=len(s)
    if g<n:  # aynalı çapraz geçişle uzat
        c=480*2; y=s.copy()
        while len(y)<n:
            k=s[::-1] if (len(y)//g)%2 else s; w=np.linspace(0,1,c); y=np.concatenate([y[:-c],y[-c:]*np.sqrt(1-w)+k[:c]*np.sqrt(w),k[c:]])
        s=y[:n]
    else: s=s[-n:]
    s=s*10**(db/20); f=int(.045*48000); s[:f]*=np.sin(np.linspace(0,np.pi/2,f))**2
    son=int(4.884*48000); bas=son-n; m=int(.008*48000)
    es=x[bas:son+m].copy(); w=np.ones(len(es)); w[:240]=np.linspace(0,1,240); yeni=np.concatenate([s,s[-m:][::-1]])
    w[-2*m:]=np.linspace(1,0,2*m)
    x[bas:son+m]=es*(1-w)+yeni*w; yaz(ad,x); return round(t[0],3),round(t[-1],3),len(t)
if __name__=='__main__':
    i=0
    for kay in ((3.47,3.60),(6.24,6.36)):
        for uz,db in ((.11,0),(.11,4),(.14,2)):
            i+=1; print(i,kay,uz,db,duzelt(kay,uz,db,f'sd{i}.wav'))
