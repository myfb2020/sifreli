import sys
from fonem import *
k=sys.argv[1]; S,v=yuk(k)
for f in sys.argv[2:]:
    x=ses(f); o=[]
    for a in (25.4,31.5,33.2):
        y=x[int(a*16000):int(36.6*16000)]; y=(y-y.mean())/y.std(); q=S.run(None,{S.get_inputs()[0].name:y[None].astype(np.float32)})[0][0].argmax(1)
        t=''.join(v[c].replace('|',' ') for i,c in enumerate(q) if (i==0 or c!=q[i-1]) and v[c] not in('<pad>','<s>','</s>','[PAD]')); o.append(t[-36:-18])
    print(k,f[-14:],o)
