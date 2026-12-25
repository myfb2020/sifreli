import cv2,numpy as np,onnxruntime as ort,sys,time
v,par,top=sys.argv[1],int(sys.argv[2]),int(sys.argv[3])
o=ort.SessionOptions(); o.intra_op_num_threads=1; S=ort.InferenceSession('../z/hs.onnx',o); ad=S.get_inputs()[0].name
c=cv2.VideoCapture(f'../ham/{v}.mp4'); N=int(c.get(7)); T=v=='bayi_tanitim'
kes=lambda n:(330,500,1080,1920) if T and n<50 else ((540,840,1080,1920) if T else (360,700,1080,1920))
L=[n for n in range(N) if n%2==0 or (T and 25<=n<=55)]; L=L[len(L)*par//top:len(L)*(par+1)//top]; out={}
c.set(1,L[0]); p=L[0]; t0=time.time()
for n in L:
    while p<n: c.grab(); p+=1
    ok,im=c.read(); p+=1
    if not ok: print("son kare",n); break
    x0,y0,x1,y1=kes(n); f=cv2.cvtColor(im[y0:y1,x0:x1],cv2.COLOR_BGR2RGB)
    f=cv2.resize(f,(320,320),interpolation=cv2.INTER_AREA).astype(np.float32); f/=f.max(); f=(f-(.485,.456,.406))/(.229,.224,.225)
    d=S.run(None,{ad:f.transpose(2,0,1)[None].astype(np.float32)})[0][0,0]; d=(d-d.min())/(d.max()-d.min())
    out[str(n)]=(d*255).astype(np.uint8)
np.savez(f'ince_{v}_{par}.npz',**out); print(v,par,len(L),round(time.time()-t0),flush=True)
