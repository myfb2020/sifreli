# HLG/BT.2020 iPhone çekimi -> BT.709: ton aynı kalır (HLG eğrisi), yalnız renk uzayı çevrilir + hafif kontrast, sıcak beyaz
import numpy as np
N=33; g=np.linspace(0,1,N); b,gg,r=np.meshgrid(g,g,g,indexing='ij'); x=np.stack([r,gg,b],-1)
A,B,C=0.17883277,0.28466892,0.55991073
inv=lambda e:np.where(e<=.5,e*e/3,(np.exp((e-C)/A)+B)/12)
oet=lambda l:np.where(l<=1/12,np.sqrt(3*np.maximum(l,0)),A*np.log(np.maximum(12*l-B,1e-6))+C)
M=np.array([[1.6605,-.5876,-.0728],[-.1246,1.1329,-.0083],[-.0182,-.1006,1.1187]])
l=inv(x); y=l@M.T; Y=(l@np.array([.2627,.678,.0593]))[...,None]
SAT=.80; y=Y+(y-Y)*SAT
# gamut dışını griye doğru sıkıştır
mn=y.min(-1,keepdims=True); k=np.where(mn<0,Y/np.maximum(Y-mn,1e-9),1); y=Y+(y-Y)*k
mx=y.max(-1,keepdims=True); k=np.where(mx>1,(1-Y)/np.maximum(mx-Y,1e-9),1); y=Y+(y-Y)*np.clip(k,0,1)
o=oet(np.clip(y,0,1)); s=o*o*(3-2*o); o=o*.72+s*.28
with open('hlg.cube','w') as f:
    f.write(f'LUT_3D_SIZE {N}\n')
    for v in np.clip(o,0,1).reshape(-1,3): f.write('%.5f %.5f %.5f\n'%tuple(v))
