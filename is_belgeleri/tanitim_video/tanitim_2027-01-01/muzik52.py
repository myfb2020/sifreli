"""52. iş müziği (kendi üretimimiz, telif yok): 120 vuruş, Do majör / La minör, 120 sn; bölümlere göre giriş–hafif–tam–son.
python muzik52.py cikti.wav"""
import sys,wave,numpy as np
SR=44100; BAR=2.; V=.5; SURE=120; N=SURE*SR; rng=np.random.default_rng(5); NT=lambda m:440*2**((m-69)/12)
A=[[48,55,59,64,67],[45,52,55,60,64],[41,48,52,57,60],[43,50,55,59,62]]; KA=[36,33,29,31]          # Cmaj7 Am7 Fmaj7 G6
B=[[45,52,57,60,64],[41,48,53,57,60],[48,52,55,60,64],[43,50,55,59,62]]; KB=[33,29,36,31]          # Am F C G
C=[[41,48,53,57,60],[43,50,55,59,62],[40,47,52,55,59],[45,52,57,60,64]]; KC=[29,31,28,33]          # F G Em Am
# (bar, tür, akor) – videodaki bölüm kesmeleriyle aynı yerde
BOL=[(0,'giris','A'),(4,'hafif','A'),(10,'tam','A'),(18,'hafif','C'),(22,'tam','B'),(30,'hafif','C'),(34,'tam','B'),(44,'kirik','A'),(48,'tam','A'),(58,'son','A')]
AK=dict(A=(A,KA),B=(B,KB),C=(C,KC))
ad=('pad','ep','can','bas','kick','snap','shk','mel','tel','fx'); k={a:np.zeros(N+4*SR) for a in ad}
def ek(a,t,x):
    i=int(t*SR); m=min(len(x),len(k[a])-i)
    if m>0<=i: k[a][i:i+m]+=x[:m]
T=lambda s:np.arange(int(s*SR))/SR
def ep(f,s): t=T(s); return np.sin(2*np.pi*f*t+np.sin(4*np.pi*f*t)*1.1*np.exp(-t*4))*np.exp(-t*1.5)*np.minimum(1,t/.006)
def can(f,s=.7): t=T(s); return (np.sin(2*np.pi*f*t)+.3*np.sin(2*np.pi*f*2.76*t)*np.exp(-t*9))*np.exp(-t*5)*np.minimum(1,t/.002)
def pad(f,s): t=T(s); z=np.minimum(1,t/.5)*np.minimum(1,(s-t)/.5); return z*sum(np.sin(2*np.pi*f*(1+d)*h*t+h*d*900)/h**1.8 for h in(1,2,3) for d in(-.0022,.0019))*.5
def tel(f,s):   # koparılmış tel (Karplus–Strong benzeri, toplamsal)
    t=T(s); return sum(np.sin(2*np.pi*f*h*np.sqrt(1+.0003*h*h)*t)/h**1.15*np.exp(-t*(2.2+h*1.3)) for h in range(1,9))*np.minimum(1,t/.002)
def kick(): t=T(.4); return np.sin(2*np.pi*np.cumsum(46+95*np.exp(-t*30))/SR)*np.exp(-t*7.5)
def gur(n,w): x=rng.standard_normal(n); return x-np.convolve(x,np.ones(w)/w,'same')
def snap(): t=T(.16); return gur(len(t),9)*(np.exp(-t*38)+.5*np.exp(-np.maximum(0,t-.012)*60)*(t>.012))*.45
def shk(a=60): t=T(.09); return gur(len(t),4)*np.exp(-t*a)*np.minimum(1,t/.008)
MEL={'A':[[76,0,.75],[79,.75,.75],[74,1.5,.5],[72,2,1],[71,3,.5],[72,3.5,.5],[69,4,1.5],[72,5.5,.5],[74,6,1],[71,7,1]],
     'B':[[72,0,1],[76,1,.5],[74,1.5,.5],[72,2,1],[69,3,1],[76,4,1],[79,5,.5],[76,5.5,.5],[74,6,2]],
     'C':[[69,0,1.5],[72,1.5,.5],[74,2,1.5],[71,3.5,.5],[67,4,2],[72,6,2]]}   # nota, yer (sn), süre – 8 sn'lik ezgi
for bi,(b0,tur,ak) in enumerate(BOL):
    b1=BOL[bi+1][0] if bi+1<len(BOL) else SURE//2; AKO,KO=AK[ak]; tam=tur=='tam'
    for b in range(b0,b1):
        t=b*BAR; i=(b-b0)%4; n=AKO[i]; g=b-b0
        for m in n[:4]: ek('pad',t-.25 if t else 0,pad(NT(m+(12 if m<48 else 0)),BAR+.5))
        if tur!='giris' or g>=2:
            for m in n[1:]:
                ek('ep',t,ep(NT(m),2.2)*.5)
                if tam or tur=='hafif': ek('ep',t+1.5,ep(NT(m),.6)*.22)
        for s in range(8):
            if tur in('hafif','son') and s%2 and g%2==0: continue
            ek('can',t+s*.25,can(NT(n[1+(s*2)%4]+12))*(.9 if s%2==0 else .5)*(.7 if not tam else 1))
        if tur in('kirik','giris') or (tam and g%2==1):
            for s,q in enumerate((0,2,3,1,4,3,2,1)): ek('tel',t+s*.25,tel(NT(n[q]+12),.9)*(.8 if s%4==0 else .5))
        if tur in('hafif','tam'):
            for s in ((0,.75,1.5) if tam else (0,1.)): t_=T(.6); ek('bas',t+s,(np.sin(2*np.pi*NT(KO[i])*t_)+.3*np.sin(4*np.pi*NT(KO[i])*t_))*np.exp(-t_*3.2)*np.minimum(1,t_/.006))
        if tam:
            for v in range(4): ek('kick',t+v*V,kick()*(1 if v%2==0 else .5))
            if g%4==3: ek('kick',t+1.75,kick()*.5)
            for v in(1,3): ek('snap',t+v*V,snap())
            for s in range(8): ek('shk',t+s*.25,shk()*(.65 if s%2 else .3))
        if tur=='hafif':
            ek('kick',t,kick()*.55); ek('kick',t+1.25,kick()*.3)
            for s in(1,3): ek('shk',t+s*.5,shk(40)*.5)
        if tur in('tam','son') and g%8<4 and not(tur=='tam' and g>=8 and ak=='B' and g%8<0):
            for m,y,s in MEL[ak]:
                if int(y//2)==g%4: ek('mel',b0*BAR+(g//4)*8+y,ep(NT(m+12),s+.6)*.55+can(NT(m+12),s+.6)*.3)
    if b1<SURE//2 and BOL[bi+1][1]=='tam':      # yükselen geçiş
        t=T(1.5); ek('fx',b1*BAR-1.5,np.convolve(rng.standard_normal(len(t)),np.ones(14)/14,'same')*(t/1.5)**2.6)
        t=T(1.6); ek('fx',b1*BAR,gur(len(t),6)*np.exp(-t*3.2)*.5); ek('kick',b1*BAR,kick()*.5)
def yan(x,d=(.25,.5,.75),g=(.32,.2,.1)):
    y=x.copy()
    for a,h in zip(d,g): n=int(a*SR); y[n:]+=h*x[:-n]
    return y
ir=rng.standard_normal((int(1.6*SR),2))*np.exp(-np.arange(int(1.6*SR))/SR*3.4)[:,None]; ir/=np.sqrt((ir**2).sum(0))
def ver(x,j): m=1<<22; m=m if m>len(x)+len(ir) else m*2; return np.fft.irfft(np.fft.rfft(x,m)*np.fft.rfft(ir[:,j],m),m)[:len(x)]
kuru=.075*k['pad']+.25*k['ep']+.14*yan(k['can'])+.36*k['bas']+.8*k['kick']+.28*k['snap']+.11*k['shk']+.16*yan(k['mel'],(.375,.75),(.28,.13))+.13*k['tel']+.10*k['fx']
ys=.10*k['pad']+.16*k['ep']+.10*k['can']+.14*k['mel']+.09*k['tel']+.10*k['snap']
st=np.stack([kuru+.55*ver(ys,j)+(.05 if j else -.05)*k['can']+(-.05 if j else .05)*k['tel'] for j in(0,1)],1)[:N]
st[-int(2.5*SR):]*=(np.linspace(1,0,int(2.5*SR))**1.4)[:,None]; st=np.tanh(st*1.1); st/=abs(st).max()*1.06
o=wave.open(sys.argv[1],'w'); o.setnchannels(2); o.setsampwidth(2); o.setframerate(SR); o.writeframes((st*32767).astype('<i2').tobytes()); o.close()
q=st.mean(1); print(' '.join('%d'%round(20*np.log10(q[i:i+4*SR].std()+1e-9)) for i in range(0,N,4*SR)))
