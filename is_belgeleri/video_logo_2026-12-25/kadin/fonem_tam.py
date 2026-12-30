import sys
from fonem import *
S,v=yuk('tr')
for f in sys.argv[1:]:
    x=ses(f); o=[]
    for a,b in ((0,9.95),(9.75,17.8),(17.6,25.5),(25.4,36.7)):
        y=x[int(a*16000):int(b*16000)]; y=(y-y.mean())/y.std(); p=S.run(None,{S.get_inputs()[0].name:y[None].astype(np.float32)})[0][0].argmax(1)
        o.append(''.join(v[c].replace('|',' ') for i,c in enumerate(p) if (i==0 or c!=p[i-1]) and v[c] not in('<pad>','<s>','</s>','[PAD]')))
    print(f[-32:],'\n  '+'\n  '.join(o))
