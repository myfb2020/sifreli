# A5: 'Bienna Fur olarak ... yayında' cümlesi A3'ten; B4: 'Katalogdaki tüm modelleri görebilir' B3'ten; D4: sondaki 'Fur' A3'ten
import numpy as np
from s_duzelt import oku,yaz
S=48000
def koy(x,s,hedef,g):
    x=x.copy(); i=int(hedef*S); m=int(g*S); w=np.ones(len(s)); w[:m]=np.sin(np.linspace(0,np.pi/2,m))**2; w[-m:]=w[:m][::-1]
    x[i:i+len(s)]=x[i:i+len(s)]*(1-w)+s*w; return x
def f0(x):
    y=x[::6]; o=[]
    for i in range(0,len(y)-400,80):
        s=y[i:i+400]-y[i:i+400].mean()
        if s.std()<.01: continue
        r=np.correlate(s,s,'full')[399:]; j=20+r[20:60].argmax()
        if r[j]>.5*r[0]: o.append((round(i/8000,2),round(8000/j)))
    return o
A3,B3,D4=oku('h_A3.wav'),oku('h_B3.wav'),oku('h_D4.wav'); A5,B4=oku('pd1.wav'),oku('sd3.wav')
yaz('a_yeni.wav',koy(A5,A3[int(2.22*S):int(5.54*S)],2.235,.012))
yaz('b_yeni.wav',koy(B4,B3[int(.05*S):int(2.32*S)],0,.012) if 0 else koy(B4,B3[int(.06*S):int(2.34*S)],.005,.004))
if __name__=='__main__':
    lev=lambda x,a,b:' '.join(f'{t:.2f}:{20*np.log10(x[int(t*S):int(t*S)+960].std()+1e-6):.0f}' for t in np.arange(a,b,.02))
    print('D4',lev(D4,8.9,9.9)); print('A3',lev(A3,2.24,3.0))
    print('f0 D4',f0(D4[int(8.95*S):int(9.75*S)])); print('f0 A3',f0(A3[int(2.28*S):int(3.0*S)]))
