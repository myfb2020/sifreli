import sys,wave,json,numpy as np
from faster_whisper import WhisperModel
m=WhisperModel(sys.argv[1],compute_type='int8',cpu_threads=4)
o={}
for k in sys.argv[2:]:
    w=wave.open(f'{k}.wav'); x=np.frombuffer(w.readframes(w.getnframes()),np.int16).astype(np.float32)/32768
    o[k]=[(w.word.strip(),round(float(w.start),2),round(float(w.end),2)) for s in m.transcribe(x,language='tr',word_timestamps=True)[0] for w in s.words]
    print(k,' '.join(f'{a}[{b}-{c}]' for a,b,c in o[k]),flush=True)
json.dump(o,open(f'soz_{sys.argv[2]}.json','w'),ensure_ascii=False)
