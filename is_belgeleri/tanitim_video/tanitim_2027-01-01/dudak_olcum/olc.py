"""python olc.py VIDEO SES T0 T1 [ses_kayma]  → dudak/ses kayması (sn; + = ses geç)  T: video sn, ses aynı zaman çizgisi"""
import sys,subprocess,numpy as np,cv2,onnxruntime as ort,python_speech_features as P
so=ort.SessionOptions(); so.intra_op_num_threads=4; A=ort.InferenceSession('ses.onnx',so); L=ort.InferenceSession('dudak.onnx',so)
def olc(v,s,t0,t1,at0=None,yaz=True):
    at0=t0 if at0 is None else at0; n=t1-t0
    w,h=map(int,subprocess.run(['ffprobe','-v','error','-select_streams','v','-show_entries','stream=width,height','-of','csv=p=0',v],capture_output=True,text=True).stdout.strip().split(',')[:2])
    r=subprocess.run(['ffmpeg','-nostdin','-v','error','-ss',str(t0),'-t',str(n),'-i',v,'-r','25','-f','rawvideo','-pix_fmt','bgr24','-'],capture_output=True).stdout; K=np.frombuffer(r,np.uint8).reshape(-1,h,w,3)
    a=np.frombuffer(subprocess.run(['ffmpeg','-nostdin','-v','error','-ss',str(at0),'-t',str(n),'-i',s,'-ac','1','-ar','16000','-f','s16le','-'],capture_output=True).stdout,np.int16)
    d=cv2.FaceDetectorYN.create('face_detection_yunet_2023mar.onnx','',(w//2,h//2),.7); B=[]
    for k in K:
        f=d.detect(cv2.resize(k,(w//2,h//2),interpolation=3))[1]
        B.append([np.nan]*3 if f is None else (lambda q:[(q[0]+q[2]/2)*2,(q[1]+q[3]/2)*2,max(q[2],q[3])])(max(f,key=lambda q:q[14])))
    B=np.array(B,float)
    if np.isnan(B[:,0]).mean()>.5: print('yüz yok',np.isnan(B[:,0]).mean()); return
    for j in range(3): g=~np.isnan(B[:,j]); B[:,j]=np.interp(np.arange(len(B)),np.where(g)[0],B[g,j]); q=np.pad(B[:,j],6,'edge'); B[:,j]=np.median(np.lib.stride_tricks.sliding_window_view(q,13),1)
    if yaz: print('  kutu',[(round(float(B[i,0])),round(float(B[i,1])),round(float(B[i,2]))) for i in range(0,len(B),max(1,len(B)//6))])
    F=[]; cs=.4
    for k,(mx,my,bs) in zip(K,B):
        bp=int(bs*(1+2*cs)); q=cv2.copyMakeBorder(k,bp,bp,bp,bp,cv2.BORDER_CONSTANT,value=(110,110,110)); x,y=mx+bp,my+bp; c=q[int(y-bs):int(y+bs*(1+2*cs)),int(x-bs*(1+cs)):int(x+bs*(1+cs))]; F.append(cv2.resize(c,(224,224)))
    F=np.stack(F).astype(np.float32).transpose(3,0,1,2); M=P.mfcc(a,16000).T.astype(np.float32); N=min(len(K),M.shape[1]//4)-5
    if yaz: cv2.imwrite('yuz_%s_%g.jpg'%(v.split('/')[-1][:-4],t0),np.hstack([F[:,i].transpose(1,2,0) for i in range(0,F.shape[1],max(1,F.shape[1]//8))]))
    lv=np.concatenate([L.run(None,{'x':np.stack([F[:,i:i+5] for i in range(j,min(N,j+8))])})[0] for j in range(0,N,8)]); la=A.run(None,{'x':np.stack([M[None,:,i*4:i*4+20] for i in range(N)])})[0]
    V=12; p=np.pad(la,((V,V),(0,0))); D=np.array([np.linalg.norm(p[i:i+2*V+1]-lv[i]+1e-6,axis=1) for i in range(N)]); m=D.mean(0); i=m.argmin()
    if yaz: print(f'{v} {t0}-{t1}: kayma {(i-V)*.04:+.2f} sn  güven {np.median(m)-m.min():.2f}  uzaklık {m.min():.2f}  (0: {m[V]:.2f})',' '.join('%.1f'%x for x in m[4:21]),flush=True)
    return F
if __name__=='__main__':
    for q in sys.argv[1:]: v,s,a,b,*c=q.split(','); olc(v,s,float(a),float(b),float(c[0]) if c else None)
