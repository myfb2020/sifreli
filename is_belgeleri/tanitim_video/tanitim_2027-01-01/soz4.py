"""97–104 sözleri, yankısız (PSOLA): 1) K11 'Uygulamamızı açın' + K9 'kendi halınızı' (işlemsiz) + K11 'tasarlayın'  2) K9 'Ölçüyü, rengi ve deseni siz seçin'"""
import numpy as np,subprocess
from uzat import oku,psola,olc,S
T='../tanitim46/'; r=.88; a=psola(oku(T+'h_K11.wav',0,3.66),1/r); seg=oku(T+'h_K9.wav',.10,1.07); rms=lambda x:np.sqrt((x**2).mean()); ta,tb=1.68/r,2.52/r
seg=seg*rms(a[int(ta*S):int(tb*S)])/rms(seg)
def sol(x,n=480): x=x.copy(); w=np.linspace(0,1,n); x[:n]*=w; x[-n:]*=w[::-1]; return x
y=np.zeros(int(3.95*S)); p=sol(a[:int((1.40/r+.03)*S)]); y[:len(p)]+=p; b=int(tb*S)+240-len(seg); y[b:b+len(seg)]+=sol(seg); i=int(tb*S)-240; q=sol(a[i:int(3.45/r*S)]); y[i:i+len(q)]+=q
z=psola(oku(T+'h_K9.wav',11.70,14.80),1/.92)
for ad,x in(('Z1',y),('Z3',z)):
    x.astype(np.float32).tofile('_x.f32'); subprocess.run(f'ffmpeg -v error -y -f f32le -ar 48000 -ac 1 -i _x.f32 -c:a pcm_f32le {T}h_{ad}.wav && ffmpeg -v error -y -i {T}h_{ad}.wav -ar 16000 {T}{ad}.wav',shell=True,check=True); print(ad,round(len(x)/S,2),olc(x))
