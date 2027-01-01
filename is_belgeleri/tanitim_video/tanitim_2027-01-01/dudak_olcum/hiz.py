# hece hızı, ton ve ses düzeyi: aday cümleleri beğenilmiş cümlelerle karşılaştır
import sys,numpy as np,parselmouth as pm
from uzat import oku,olc,S
T='../tanitim46/'
for ad,f,a,b,h in(('K4 beğenilen','h_K4',.15,3.95,22),('K7 atölye','h_K7',10.9,14.1,11),('K5 uyg.yayında','h_K5',.44,1.8,7),('K3 evinize özel','h_K3',7.5,10.75,17),('K5 halınızı tasarlayın','h_K5',2.84,4.3,8),('K11 native','h_K11',.15,3.3,16),('v4','h_Z1',.15,3.8,16),('K9','h_K9',.1,3.25,16),('K13-2','h_K13',5.6,9.15,16),('K13-1','h_K13',.9,4.25,16)):
    x=oku(T+f+'.wav',a,b); s=pm.Sound(x,S); p=s.to_pitch(.01,120,420).selected_array['frequency']; q=p[p>0]; hn=s.to_harmonicity_cc(.01,120.); v=hn.values[hn.values>-100]
    print('%-24s hece/sn %.1f  ton %.0f ±%.1f yt  HNR %.1f  basıklık %.1f'%(ad,h/(b-a),np.median(q),np.std(12*np.log2(q/np.median(q))),np.median(v),olc(x)[0]))
