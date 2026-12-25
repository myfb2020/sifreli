import sys,json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.argv=[sys.argv[0]]
import tts,io,contextlib
D=Path('/home/user/sifreli/is_belgeleri/yardim_video/seslendirme'); L=[]
for a,f in (('istasyon','1_istasyon'),('bayi','2_bayi'),('ofis','3_ofis')):
    for i,m in enumerate(x for x in (D/f'{f}.txt').read_text().split('\n\n') if x.strip()): L.append((f'{a}_{i+1:02d}',m.strip()))
json.dump(dict(L),open('metin.json','w'),ensure_ascii=False)
def g(x):
    y=Path(f'ham/{x[0]}.wav')
    if y.exists(): return
    for _ in range(12):
        if tts.oku(x[1],'Iapetus',str(y)): return
        tts.time.sleep(20)
    print('OLMADI',x[0])
with contextlib.redirect_stdout(open('uret2.log','w')), ThreadPoolExecutor(4) as p: list(p.map(g,L))
