import pickle,struct,numpy as np,onnx
from onnx import helper as H,numpy_helper as N,TensorProto as T
f=open('syncnet_v2.model','rb')
class S: pass
def reb(st,off,size,stride,*a): return ('T',st,off,size,stride)
class U(pickle.Unpickler):
    def find_class(s,m,n):
        if 'rebuild_tensor' in n: return reb
        if n.endswith('Storage'): return n
        if n=='OrderedDict':
            import collections; return collections.OrderedDict
        return lambda *a,**k:None
    def persistent_load(s,p): return p
for _ in range(3): U(f).load()
o=U(f).load(); keys=U(f).load(); D={}
types={}
def gez(v):
    if isinstance(v,tuple) and v and v[0]=='T': types[v[1][2]]=v[1][1]
sd=o if isinstance(o,dict) else o.__dict__
for v in sd.values(): gez(v)
dt={'FloatStorage':'f4','LongStorage':'i8','DoubleStorage':'f8'}
for k in keys:
    n=struct.unpack('<q',f.read(8))[0]; t=np.dtype(dt[types[k]]); D[k]=np.frombuffer(f.read(n*t.itemsize),t)
W={}
for k,v in sd.items():
    _,st,off,size,_s=v; n=int(np.prod(size)) if size else 1; W[k]=D[st[2]][off:off+n].reshape(size).copy()
print(len(W),[ (k,v.shape) for k,v in W.items()][:4])
def net(ad,pre,fc,kat,giris):
    nd,ini=[],[]; x='x'; i=0
    def I(n,a): ini.append(N.from_array(a.astype('f4'),n)); return n
    for c in kat:
        if c[0]=='C':
            _,st,pd=c; w=W[f'{pre}.{i}.weight']; b=W[f'{pre}.{i}.bias']; nd.append(H.make_node('Conv',[x,I(f'w{i}',w),I(f'b{i}',b)],[f'c{i}'],strides=st,pads=pd*2)); i+=1
            nd.append(H.make_node('BatchNormalization',[f'c{i-1}']+[I(f'{q}{i}',W[f'{pre}.{i}.{q}']) for q in('weight','bias','running_mean','running_var')],[f'n{i}'])); i+=1
            nd.append(H.make_node('Relu',[f'n{i-1}'],[f'r{i}'])); x=f'r{i}'; i+=1
        else: nd.append(H.make_node('MaxPool',[x],[f'p{i}'],kernel_shape=c[1],strides=c[2],pads=c[3]*2)); x=f'p{i}'; i+=1
    nd.append(H.make_node('Flatten',[x],['fl']))
    nd.append(H.make_node('Gemm',['fl',I('g0w',W[fc+'.0.weight']),I('g0b',W[fc+'.0.bias'])],['g0'],transB=1))
    nd.append(H.make_node('BatchNormalization',['g0']+[I('g1'+q,W[f'{fc}.1.{q}']) for q in('weight','bias','running_mean','running_var')],['g1'])); nd.append(H.make_node('Relu',['g1'],['g2']))
    nd.append(H.make_node('Gemm',['g2',I('g3w',W[fc+'.3.weight']),I('g3b',W[fc+'.3.bias'])],['y'],transB=1))
    m=H.make_model(H.make_graph(nd,ad,[H.make_tensor_value_info('x',T.FLOAT,giris)],[H.make_tensor_value_info('y',T.FLOAT,[None,1024])],ini),opset_imports=[H.make_opsetid('',15)]); m.ir_version=8; onnx.save(m,ad+'.onnx')
net('ses','netcnnaud','netfcaud',[('C',[1,1],[1,1]),('P',[1,1],[1,1],[0,0]),('C',[1,1],[1,1]),('P',[3,3],[1,2],[0,0]),('C',[1,1],[1,1]),('C',[1,1],[1,1]),('C',[1,1],[1,1]),('P',[3,3],[2,2],[0,0]),('C',[1,1],[0,0])],[None,1,13,20])
z=[0,0,0]; net('dudak','netcnnlip','netfclip',[('C',[1,2,2],z),('P',[1,3,3],[1,2,2],z),('C',[1,2,2],[0,1,1]),('P',[1,3,3],[1,2,2],[0,1,1]),('C',[1,1,1],[0,1,1]),('C',[1,1,1],[0,1,1]),('C',[1,1,1],[0,1,1]),('P',[1,3,3],[1,2,2],z),('C',[1,1,1],z)],[None,3,5,224,224])
