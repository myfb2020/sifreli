import numpy as np,subprocess,sys
def oku(f): return np.frombuffer(subprocess.run(['ffmpeg','-v','error','-i',f,'-f','f32le','-ac','1','-ar','48000','-'],capture_output=True).stdout,np.float32).copy()
bas={'A3':0,'B3':247,'C3':444,'D4':640}; X={k:oku(f't_{k}.wav') for k in bas}
def konus(x):
    e=np.array([x[i:i+960].std() for i in range(0,len(x)-960,960)]); return np.sqrt((e[e>e.max()*.12]**2).mean()),np.sort(e)[:max(3,len(e)//20)].mean()
r={k:konus(x) for k,x in X.items()}; print({k:(round(20*np.log10(a),1),round(20*np.log10(b+1e-9),1)) for k,(a,b) in r.items()})
for v,n,ek in (('bayi_tanitim',916,-1),('bayi_uygulama',917,0)):
    y=np.zeros(n*1920,np.float32)
    for k,b in bas.items():
        b=b+(ek if k=='D4' else 0); x=X[k]*(r['B3'][0]/r[k][0]); g=np.ones(len(x),np.float32); m=480; g[:240]=np.linspace(0,1,240); g[-m:]=np.linspace(1,0,m)
        s=b*1920; L=min(len(x),len(y)-s); y[s:s+L]+=(x*g)[:L]
    y.tofile('y.f32')
    f='highpass=f=70,acompressor=threshold=-20dB:ratio=2.2:attack=8:release=160,alimiter=limit=0.84,'
    c=['ffmpeg','-v','info','-y','-f','f32le','-ar','48000','-ac','1','-i','y.f32','-af']
    e=subprocess.run(c+[f+'loudnorm=I=-15:TP=-1.5:LRA=11:print_format=json','-f','null','-'],capture_output=True,text=True).stderr
    import json; j=json.loads(e[e.rindex('{'):e.rindex('}')+1])
    f2=f+f"loudnorm=I=-15:TP=-1.5:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true,aresample=48000"
    subprocess.run(c+[f2,'-ac','2',f'ses_{v}.wav'],capture_output=True,check=True); print(v,j['input_i'])
