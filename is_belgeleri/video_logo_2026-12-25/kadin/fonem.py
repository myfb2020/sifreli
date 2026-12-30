import os,sys,json,subprocess,numpy as np,onnxruntime as ort
from huggingface_hub import hf_hub_download as g
M={'ipa':('onnx-community/wav2vec2-lv-60-espeak-cv-ft-ONNX','onnx/model_int8.onnx'),'tr':('onnx-community/wav2vec2-large-xlsr-turkish-ONNX','onnx/model_int8.onnx'),'ipa53':('qnighy/wav2vec2-xlsr-53-espeak-cv-ft-ONNX','onnx/model_q4.onnx')}
def yuk(k):
    r,f=M[k]; v={i:s for s,i in json.load(open(g(r,'vocab.json'))).items()}
    o=ort.SessionOptions(); o.intra_op_num_threads=2; return ort.InferenceSession(g(r,f),o),v
def ses(f):
    return np.frombuffer(subprocess.run(['ffmpeg','-nostdin','-v','error','-i',f,'-ac','1','-ar','16000','-f','f32le','-'],capture_output=True).stdout,np.float32)
if __name__=='__main__':
    k=sys.argv[1]; S,v=yuk(k); D='../logo23/kadin/'
    for w in sys.argv[2:]:
        f,a,b=w.split(','); a,b=float(a),float(b); x=ses(f if '/' in f else D+f)
        x=(x-x.mean())/(x.std()+1e-7); y=S.run(None,{S.get_inputs()[0].name:x[None].astype(np.float32)})[0][0]
        p=y.argmax(1); L=[];q=-1
        for i,c in enumerate(p):
            if c!=q and v[c] not in('<pad>','<s>','</s>','[PAD]'): L.append((i*.02,v[c]))
            q=c
        print(k,f,' '.join(f'{c}' for t,c in L if a<=t<=b),'|',' '.join(f'{c}{t:.2f}' for t,c in L if a<=t<=b))
