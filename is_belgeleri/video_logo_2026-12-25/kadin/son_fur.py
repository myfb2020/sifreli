# D4 sonundaki 'Fur': A3'ün 'Fur'u, uzatılıp D4'ün tonuna getirilir
import numpy as np,subprocess
from s_duzelt import oku,yaz
from bienna_duzelt import koy,f0,S
A3,D4=oku('h_A3.wav'),oku('h_D4.wav')
def ger(x,tempo,pitch,ad='_g.wav'):
    yaz('_g0.wav',x); subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-i','_g0.wav','-af',f'rubberband=tempo={tempo}:pitch={pitch}:formant=preserved:transients=smooth','-ar','48000',ad],check=True); return oku(ad)
def rms(x): return np.sqrt((x**2).mean())
def yap(ad,a,b,uz,pitch,g=.012):
    s=A3[int((a-.05)*S):int((b+.05)*S)]; t=(b-a)/uz; y=ger(s,t,pitch); y=y[int(.05/t*S):int(.05/t*S)+int(uz*S)]
    h=9.460; y=y*rms(D4[int(h*S):int((h+uz)*S)])/rms(y); n=len(y); k=int(.05*S); y[-k:]*=np.linspace(1,.35,k)
    yaz(ad,koy(D4,y,h,g)); return f0(y)
if __name__=='__main__':
    for i,(a,b,uz,p) in enumerate(((2.772,2.862,.15,1.06),(2.772,2.875,.19,1.08),(2.785,2.85,.13,1.05)),1):
        print(i,yap(f'fd{i}.wav',a,b,uz,p)[:14:3])
    # 4: cümle içi olmayan bütün 'Bienna Fur' (A3) + 5: yalnız sonu
def butun(ad,son,uz,h=8.955,kis=.03):
    """sondaki 'Bienna Fur'un bütünü A3'ten; son: kesim yeri, uz: uzatma, kis: sondaki yumuşak kısılma"""
    s=A3[int(2.25*S):int((son+.04)*S)]; y=ger(s,1/uz,1.0) if uz!=1 else s.copy(); y=y[int(.03*uz*S):int((son-2.25)*uz*S)]
    y*=rms(D4[int(8.95*S):int(9.6*S)])/rms(y); k=int(kis*uz*S); y[-k:]*=np.cos(np.linspace(0,np.pi/2,k))**2
    x=D4.copy(); a,b=int(8.92*S),int(9.755*S); w=np.ones(b-a); m=int(.01*S); w[:m]=np.linspace(1,0,m); w[-m:]=np.linspace(0,1,m); w[m:-m]=0
    x[a:b]*=np.maximum(w,.03); i=int(h*S); x[i:i+len(y)]+=y; yaz(ad,x)
def nafur(ad,bas,yer,son,uz,kis=.045,g=.02):
    """D4'ün kendi 'Bien'i + A3'ün 'na Fur'u (ek yeri uzun n'nin içinde)"""
    s=A3[int((bas-.04)*S):int((son+.04)*S)]; y=ger(s,1/uz,1.0) if uz!=1 else s.copy(); y=y[int(.04*uz*S):int((son-bas+.04)*uz*S)].copy()
    n=int(.02*S); i=int(yer*S); y*=rms(D4[i-n:i+n])/rms(y[:2*n]) if 0 else rms(D4[int(9.27*S):int(9.33*S)])/rms(y[int((2.61-bas)*uz*S):int((2.66-bas)*uz*S)])
    k=int(kis*uz*S); y[-k:]*=np.cos(np.linspace(0,np.pi/2,k))**2
    m=int(g*S); y[:m]*=np.sin(np.linspace(0,np.pi/2,m)); x=D4.copy(); b=int(9.755*S); w=np.full(b-i,.0); w[:m]=np.cos(np.linspace(0,np.pi/2,m)); q=int(.03*S); w[-q:]=np.linspace(0,1,q)
    x[i:b]*=w; x[i:i+len(y)]+=y; yaz(ad,x)
