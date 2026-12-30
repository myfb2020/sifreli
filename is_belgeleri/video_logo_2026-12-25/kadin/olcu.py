import json,re,subprocess,sys
from ortak import SIRA
o=subprocess.run([sys.executable,'olc.py']+sorted({k for k,_ in SIRA}),capture_output=True,text=True).stdout; print(o)
d={}
for l in o.splitlines():
    v=re.findall(r'[\w.]+',l.replace('[',' ').replace(']',' ')); d[v[0]]=[float(v[2]),float(v[3]),round(560/float(v[4]),4)]
json.dump(d,open('olcu.json','w')); print(d)
