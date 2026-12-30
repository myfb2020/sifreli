import os,sys,subprocess,numpy as np
os.environ['HF_HUB_DISABLE_XET']='1'
from faster_whisper import WhisperModel
m=WhisperModel('small',compute_type='int8',cpu_threads=2)
for k in sys.argv[1:]:
    r=subprocess.run(['ffmpeg','-nostdin','-v','error','-i',k+'.mp4','-ac','1','-ar','16000','-f','s16le','-'],capture_output=True).stdout
    s,_=m.transcribe(np.frombuffer(r,'<i2').astype('float32')/32768,language='tr',word_timestamps=True)
    print('##',k,' '.join(f"{w.word.strip()}[{w.start:.2f}-{w.end:.2f}]" for x in s for w in x.words))
