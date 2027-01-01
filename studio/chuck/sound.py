"""Muzika i efekti napravljeni kodom. python sound.py ep.json voice.wav mix.wav
Nivoi: muzika 18 dB ispod glasa, najglasniji efekat 6.5 dB ispod glasa."""
import sys,json,numpy as np,soundfile as sf
from scipy.signal import butter,sosfilt,resample_poly
SR=48000; rng=np.random.default_rng(1); hz=lambda m:440*2**((m-69)/12); T=lambda d:np.arange(int(d*SR))/SR
def put(b,a,t,g=1):
    i=int(max(0,t)*SR); a=a[:max(0,len(b)-i)]; b[i:i+len(a)]+=a*g
def swp(f0,f1,d): t=T(d); return np.sin(2*np.pi*np.cumsum(f0*(f1/f0)**(t/d))/SR)
def noise(d,a,b): return sosfilt(butter(2,[a,b],'band',fs=SR,output='sos'),rng.normal(size=int(d*SR)))
def env(d,a=.01,p=2): t=T(d); return np.minimum(1,t/a)*(1-t/d)**p
def mar(f,d=.5): t=T(d); return (np.sin(2*np.pi*f*t)+.35*np.sin(2*np.pi*f*3.9*t)*np.exp(-t*25))*np.exp(-t*8)*np.minimum(1,t/.003)
def rms(x): y=x[np.abs(x)>1e-4]; return 20*np.log10(np.sqrt(np.mean(y**2))) if len(y) else -90
def p90(x,w=2400): n=len(x)//w; r=np.sqrt((x[:n*w].reshape(n,w)**2).mean(1)); r=r[r>1e-4]; return (20*np.log10(np.percentile(r,90)),20*np.log10(r.max())) if len(r) else (-90,-90)
def add(*xs): n=max(map(len,xs)); return sum(np.pad(x,(0,n-len(x))) for x in xs)
FX={'boing':lambda:swp(180,640,.28)*env(.28)*.8,'whoosh':lambda:noise(.45,500,3000)*env(.45,.12)*.7,'pop':lambda:swp(420,820,.08)*env(.08)*.7,'ding':lambda:mar(hz(84),.6)*.6,'tick':lambda:mar(hz(84),.15)*.5,
 'thud':lambda:add(swp(95,38,.5)*env(.5,.004),noise(.3,60,400)*env(.3,.003)*.8),'splash':lambda:noise(.7,300,5000)*env(.7,.01,3)*.8,'zap':lambda:swp(1400,180,.22)*env(.22)*np.sign(swp(60,60,.22))*.5,'whistle':lambda:swp(1500,420,1.1)*env(1.1,.03,.6)*.4,
 'rumble':lambda:noise(1.1,35,160)*env(1.1,.15,1)*1.6,'sparkle':lambda:sum(np.pad(mar(hz(m),.3),(int(i*.06*SR),int((4-i)*.06*SR))) for i,m in enumerate((84,88,91,96)))*.35,'squeak':lambda:swp(900,1500,.12)*env(.12)*.5,'gulp':lambda:np.concatenate([swp(420,170,.14)*env(.14),swp(200,420,.08)*env(.08)])*.7,
 'clink':lambda:mar(hz(96),.3)*.5,'alarm':lambda:np.concatenate([swp(700,700,.16)*env(.16,.01,.4),swp(520,520,.16)*env(.16,.01,.4)]*2)*.35,'wind':lambda:noise(1.3,250,1100)*env(1.3,.4,1)*.7,'freeze':lambda:add(mar(hz(98),.5),np.pad(mar(hz(103),.5),(int(.07*SR),0)))*.4,'down':lambda:swp(520,70,.55)*env(.55,.01,1)*.7}
MUSIC={'bouncy':(.143*2,(60,67,64,67,60,69,65,67),(48,55,48,53),.5,0),'sneaky':(.33,(57,60,57,63,62,57,56,60),(45,45,52,51),.45,0),'floaty':(.44,(76,79,83,86,83,79,78,83),(48,52,45,43),.25,.07),'tense':(.24,(57,57,60,57,57,63,57,62),(33,33,33,32),.4,.05),'epic':(.3,(60,64,67,72,71,67,64,67),(36,43,41,43),.5,.06),'silence':None,'sad':(.5,(72,71,67,64,69,67,64,60),(45,41,48,43),.35,.05)}
def music(b,style,t0,t1):
    if not MUSIC.get(style): return
    st,mel,bass,g,pad=MUSIC[style]; k=0; t=t0
    while t<t1-.05:
        if not(k%8 in(3,) and k//8%2): put(b,mar(hz(mel[(k+(k//8)*3)%8]),.9),t,g)
        if k%2==0: put(b,mar(hz(bass[(k//2)%4]+(12 if bass[0]<40 else 0)),.45),t,.7)
        k+=1; t+=st
    if pad:
        d=t1-t0; x=T(d); put(b,sum(np.sin(2*np.pi*hz(m)*x+.8*np.sin(2*np.pi*(.3+.07*i)*x)) for i,m in enumerate((bass[0]+12,bass[0]+19,bass[0]+28)))*np.minimum(1,x/.4)*np.minimum(1,(d-x)/.05),t0,pad)
    n0,n1=int(t1*SR),min(len(b),int((t1+1)*SR)); b[n0:n1]*=np.linspace(1,0,n1-n0)**6 if n1>n0 else 1
if __name__=='__main__':
    ep=json.load(open(sys.argv[1],encoding='utf8')); vo,sr=sf.read(sys.argv[2]); vo=resample_poly(vo,SR//8000,sr//8000) if sr!=SR else vo; N=int(ep['dur']*SR); vo=np.pad(vo,(0,max(0,N-len(vo))))[:N]; mu=np.zeros(N); fx=np.zeros(N)
    for s in ep['music']: music(mu,s['style'],s['t0'],s['t1'])
    for f in ep['fx']: put(fx,FX[f['name']](),f['t'],.5 if f['name']=='tick' else 1)
    if rms(mu)>-80: mu*=10**((rms(vo)-18-rms(mu))/20)
    if rms(fx)>-80: fx*=10**((p90(vo)[0]-6.5-p90(fx)[1])/20)
    m=vo+mu+fx; sf.write(sys.argv[3],m/np.abs(m).max()*.9,SR); print(json.dumps({'music_vs_voice':round(rms(mu)-rms(vo),1),'fx_vs_voice':round(p90(fx)[1]-p90(vo)[0],1)}))
