# A5: 'siparişlerinizi'nin p patlamasını / 'sip' hecesini aynı kadının öbür çekiminden al
import numpy as np
from s_duzelt import oku,yaz
X=oku('h_A5.wav'); K={k:oku(f'h_{k}.wav') for k in ('A3','A4','B4')}
def koy(ad,k,a,b,hedef,db=0,g=.004):
    x=X.copy(); s=K[k][int(a*48000):int(b*48000)]*10**(db/20); i=int(hedef*48000); w=np.ones(len(s)); m=int(g*48000)
    w[:m]=np.linspace(0,1,m); w[-m:]=np.linspace(1,0,m); x[i:i+len(s)]=x[i:i+len(s)]*(1-w)+s*w; yaz(ad,x)
koy('pd1.wav','A3',7.205,7.445,7.200,2)
koy('pd2.wav','B4',4.995,5.035,7.415,0)
koy('pd3.wav','B4',4.995,5.035,7.415,5)
koy('pd4.wav','A3',7.205,8.10,7.205,2,.008)
koy('pd5.wav','B4',4.88,5.035,7.297,-3)
