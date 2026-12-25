import subprocess,json,sys,re,difflib,wave
from pathlib import Path
import numpy as np
from faster_whisper import WhisperModel
a=sys.argv[1]; SEC=sys.argv[2:]; M=json.load(open('metin.json')); w=WhisperModel('small',compute_type='int8',cpu_threads=1)
n=lambda s: re.sub(r'[^\wçğıöşü ]','',s.lower().replace('’','').replace("'",''))
for k in sorted(M):
    if not k.startswith(a) or (SEC and k not in SEC): continue
    y=f'ham/{k}.wav'
    if not Path(y).exists(): continue
    raw=subprocess.run(['ffmpeg','-v','error','-i',y,'-ar','16000','-ac','1','-f','f32le','-'],capture_output=True).stdout
    t=' '.join(s.text for s in w.transcribe(np.frombuffer(raw,np.float32),language='tr',beam_size=3)[0]).strip()
    f=wave.open(y); x=np.frombuffer(f.readframes(f.getnframes()),np.int16).astype(float); sr=f.getframerate(); sn=len(x)/sr
    # perde: 40 ms özilinti ortancası
    p=[]
    for i in range(0,len(x)-1920,960):
        c=x[i:i+1920]
        if c.std()<600: continue
        c=c-c.mean(); r=np.correlate(c,c,'full')[1919:]; j=r[sr//300:sr//70].argmax()+sr//300
        if r[j]>.5*r[0]: p.append(sr/j)
    o=difflib.SequenceMatcher(None,n(M[k]),n(t)).ratio()
    print(k,f'{o:.2f} {sn:.1f}sn {len(M[k])/sn:.1f}h/sn {np.median(p) if p else 0:.0f}Hz', '' if o>.97 else '\n   M: '+M[k]+'\n   D: '+t)
