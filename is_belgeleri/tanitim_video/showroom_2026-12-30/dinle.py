import sys
from faster_whisper import WhisperModel
import wave,numpy as np
def oku(f):
    w=wave.open(f);return np.frombuffer(w.readframes(w.getnframes()),"<i2").astype("float32")/32768
m=WhisperModel('small',compute_type='int8')
for f in sys.argv[1:]:
    s,i=m.transcribe(oku(f),language='tr',word_timestamps=True)
    print('==',f)
    for x in s: print(' '.join(f'{w.word.strip()}[{w.start:.2f}-{w.end:.2f}]' for w in x.words))
