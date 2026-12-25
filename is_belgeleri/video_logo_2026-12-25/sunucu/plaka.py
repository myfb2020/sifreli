import cv2,numpy as np,sys
v=sys.argv[1]; bas=float(sys.argv[2])
m=np.load(f'eski_{v}.npy'); K=np.ones((3,3),np.uint8)
def maske(t):
    i=min(int(round(t*5)),len(m)-1); u=(m[max(0,i-1):i+2]>40).any(0).astype(np.uint8)
    return cv2.dilate(cv2.resize(u,(1080,1920),interpolation=cv2.INTER_NEAREST),cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(35,35)))
if __name__=='__main__':
    c=cv2.VideoCapture(f'../ham/{v}.mp4'); fr=[];ma=[]
    n=0
    while True:
        ok=c.grab()
        if not ok: break
        t=n/25; n+=1
        if t<bas or n%30: continue
        _,im=c.retrieve(); fr.append(im); ma.append(maske(t))
    fr=np.stack(fr); ma=np.stack(ma).astype(bool); print(fr.shape)
    p=np.zeros((1920,1080,3),np.float32); s=np.zeros((1920,1080),np.float32)
    for y in range(0,1920,120):
        x=np.where(ma[:,y:y+120,:,None],np.nan,fr[:,y:y+120].astype(np.float32))
        import warnings; warnings.simplefilter('ignore')
        p[y:y+120]=np.nanmedian(x,0); s[y:y+120]=np.nanstd(x,0).max(-1)
    gor=np.isnan(p[...,0]); p[gor]=(255,0,255); s[gor]=0
    np.save(f'plaka_{v}.npy',np.dstack([p,gor[...,None],s[...,None]]).astype(np.float32))
    cv2.imwrite(f'pl_{v}.png',np.hstack([p,np.repeat(np.clip(s*6,0,255)[...,None],3,2)]).astype(np.uint8))
