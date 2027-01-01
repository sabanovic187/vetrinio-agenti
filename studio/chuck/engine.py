"""Režija: iz 'ep' (JSON s apsolutnim vremenima) crta bilo koji kadar. frame(c,t) zavisi samo od t, pa se render dijeli na procese.
  python engine.py part ep.json 0 300 out.mp4      python engine.py sheet ep.json sheet.png 0.5 2.1 ...      python engine.py still ep.json thumb.jpg 1.0"""
import sys,json,subprocess
from world import *
REST=((-118,-205),(118,-235)); SHRUG=((-175,-300),(175,-300)); HIPS=((-96,-215),(96,-215)); CHEER=((-165,-420),(165,-420)); DOWN=((-120,-110),(120,-110)); HEAD=((-112,-455),(112,-455))
S=math.sin
def osc(a,b): return ((-a[0]-b[0],-a[1]-b[1]),(a[0]-b[0],-a[1]+b[1]))
def a_jump(u,t,d):
    p=u%1.5; cr=ease(p/.18)*(1-ease((p-.18)/.08)); q=cl((p-.24)/.75); h=4*q*(1-q)*330; return dict(crouch=cr,h=h,air=ease(h/90),arms=CHEER if h>20 else DOWN)
def a_walk(u,t,d,sp=7,amp=52):
    s=S(u*sp); return dict(legs=((-26+amp*s,-18-max(0,S(u*sp+1.57))*34),(26-amp*s,-18-max(0,-S(u*sp+1.57))*34)),arms=((-104-50*s,-205),(104-50*s,-205)),h=7*abs(S(u*sp)))
def a_enter(u,t,d): k=cl(u/1.1); p=a_walk(u,t,d,11,62) if k<1 else {}; p['dx']=-760*(1-k); return p
def a_exit(u,t,d): p=a_walk(u,t,d,15,70); p['dx']=1000*max(0,u-.25)**1.4; p['tilt']=10*ease(u/.3); return p
def a_run(u,t,d): p=a_walk(u,t,d,17,74); p['tilt']=9; return p
def a_float(u,t,d): s=S(t*2.1); return dict(air=1,fl=1,h=90*ease(u/.9)+26*s,tilt=7*S(t*1.3),arms=osc((170,300),(0,70*s)))
def a_rise(u,t,d): s=S(t*3.4); return dict(air=1,fl=1,h=235*u,tilt=6*S(t*1.5),arms=osc((160,300),(0,90*s)))
def a_launch(u,t,d): cr=ease(u/.25)*(1-ease((u-.25)/.06)); q=max(0,u-.28); return dict(crouch=cr,h=2500*(1-math.exp(-q*1.5))*ease(q/.25),air=ease(q/.1),fall=ease(q/.15)*.7,arms=DOWN if q<=0 else CHEER)
def a_fall(u,t,d): return dict(fall=1,fl=1,air=.8,h=-1250*u,tilt=7*S(t*5),arms=osc((150,410),(0,45*S(t*13))))
def a_drop(u,t,d):
    T_=.42; 
    if u<T_: return dict(fall=1,h=1900*(1-(u/T_)**2),arms=HEAD)
    v=u-T_; q=math.exp(-v*6)*math.cos(v*17); return dict(sx=1+.34*q,sy=1-.38*q,h=0)
def a_tumble(u,t,d): return dict(air=1,fl=.8,h=70+40*S(t*2),spin=(u*230)%360,arms=osc((170,330),(0,40*S(t*6))))
def a_shiver(u,t,d): return dict(dx=6*S(t*62),arms=((-58,-212),(58,-222)),sx=.97)
def a_panic(u,t,d): p=a_walk(u,t,d,18,60); p['arms']=osc((120,440),(26*S(t*20),30*S(t*24))); p['dx']=90*S(u*3.6); return p
def a_squash(u,t,d): k=ease(u/.5); w=.02*S(t*30)*k; return dict(sx=1+.42*k+w,sy=1-.5*k-w,arms=((-150,-120),(150,-120)))
def a_stretch(u,t,d): k=ease(u/1.2); return dict(sx=1-.34*k,sy=1+.55*k+.03*S(t*9),arms=HEAD,fl=k)
def a_swim(u,t,d): s=S(t*4.5); return dict(air=.9,fl=.5,h=40*S(t*1.7),arms=osc((150,300),(60*s,95*s)),tilt=10*S(t*1.4))
def a_blown(u,t,d): return dict(tilt=-24-5*S(t*17),dx=-30-16*S(t*9)-60*ease(u/2),arms=((-190,-360+14*S(t*21)),(-120,-420+14*S(t*19))),fl=.4,legs=((-50,-18),(46,-18)))
def a_flag(u,t,d): return dict(spin=-82+7*S(t*19),h=190,dx=-40,arms=((120,-430),(70,-470)),fl=.5,air=.9)
def a_sink(u,t,d): return dict(h=-70*u,air=.6,fl=.7,arms=osc((120,430),(20*S(t*8),12*S(t*9))))
def a_wave(u,t,d): return dict(arms=((-118,-205),(150+28*S(t*13),-430)))
def a_point(u,t,d): return dict(arms=((-118,-205),(150,-455+8*S(t*6))))
def a_think(u,t,d): return dict(arms=((-70,-205),(46,-312)),tilt=3*S(t*2))
def a_sit(u,t,d): return dict(legs=((70,-46),(128,-40)),h=-34,arms=((-96,-170),(98,-175)))
def a_lean(u,t,d): return dict(tilt=5+2*S(t*3),arms=((-90,-215),(190,-250)))
def a_sneak(u,t,d): p=a_walk(u,t,d,5,44); p['crouch']=.5; p['arms']=((-60,-330),(90,-330)); p['dx']=70*u; return p
def a_dance(u,t,d): s=S(t*9); return dict(tilt=8*s,h=14*abs(s),arms=osc((150,360),(0,90*s)),legs=((-34-16*s,-18),(34-16*s,-18)))
def a_push(u,t,d): w=5*S(t*26); return dict(tilt=13,arms=((120,-300+w),(165,-255+w)),legs=((-96,-18),(22,-18)))
ACT={'stand':(lambda u,t,d:dict(arms=REST),'stands, breathing'),'shrug':(lambda u,t,d:dict(arms=SHRUG),'shrugs'),'hips':(lambda u,t,d:dict(arms=HIPS),'hands on hips, overconfident'),'cheer':(lambda u,t,d:dict(arms=osc((165,420),(0,14*S(t*12))),h=10*abs(S(t*7))),'arms up, celebrating'),
 'hide_face':(lambda u,t,d:dict(arms=((-48,-385),(48,-385)),crouch=.3),'covers his face'),'hold_head':(lambda u,t,d:dict(arms=HEAD),'hands on head'),'wave':(a_wave,'waves'),'point_up':(a_point,'points up'),'think':(a_think,'hand on chin'),'lean':(a_lean,'leans casually'),'sit':(a_sit,'sits on the ground'),
 'walk_in':(a_enter,'walks in from the left'),'run_out':(a_exit,'sprints out of frame to the right'),'run':(a_run,'runs on the spot'),'sneak':(a_sneak,'sneaks'),'dance':(a_dance,'dances'),'panic':(a_panic,'runs around screaming'),'push':(a_push,'pushes something heavy on his right'),
 'jump':(a_jump,'jumps up and lands, repeats'),'launch':(a_launch,'crouches, then shoots up out of frame'),'rise':(a_rise,'floats steadily upwards, camera follows'),'float':(a_float,'floats weightless'),'tumble':(a_tumble,'spins head over heels'),'fall':(a_fall,'falls screaming, camera follows (sets without ground)'),'drop_in':(a_drop,'drops from the sky and lands squashed like rubber'),
 'squash':(a_squash,'gets squashed flat by heavy weight or gravity'),'stretch':(a_stretch,'gets stretched like spaghetti'),'shiver':(a_shiver,'freezing'),'blown':(a_blown,'leans against a strong wind, sliding back'),'flag':(a_flag,'blown horizontal like a flag'),'swim':(a_swim,'swims'),'sink':(a_sink,'sinks slowly')}
MOOD={'happy':dict(mouth='smile',wide=1,brow=0,look=(.4,0)),'smug':dict(mouth='smile',wide=.86,brow=14,look=(.7,-.1)),'excited':dict(mouth='open',wide=1.15,brow=12,look=(.2,-.4)),'confused':dict(mouth='flat',wide=1.05,brow=10,look=(.7,-.5)),'worried':dict(mouth='flat',wide=1.18,brow=12,look=(.2,.5)),'shocked':dict(mouth='o',wide=1.3,brow=18,look=(0,0)),
 'terrified':dict(mouth='scream',wide=1.4,brow=20,look=(0,.3)),'deadpan':dict(mouth='flat',wide=.95,brow=0,look=(0,0)),'dizzy':dict(mouth='tongue',eye='dizzy',brow=6),'freezing':dict(mouth='teeth',skin='A9CDE8',wide=1.15,brow=8,look=(0,0)),'hot':dict(mouth='tongue',skin='F2826A',wide=1,brow=10,look=(0,-.2)),'straining':dict(mouth='teeth',skin='EE8C78',wide=.9,brow=-6,look=(0,0)),
 'holding_breath':dict(mouth='puff',wide=1.25,brow=14,look=(0,0)),'looking_down':dict(mouth='o',wide=1.25,brow=12,look=(.1,1)),'looking_up':dict(mouth='o',wide=1.2,brow=14,look=(.1,-1)),'sleepy':dict(mouth='flat',blink=1,brow=0)}
DOG={'stand':'stands, wags tail','look':'stares at the viewer, wide-eyed','run':'runs on the spot','run_in':'runs in from the right','run_out':'bolts out of frame','jump':'hops','float':'floats paddling its legs','rise':'floats up beside Chuck','tumble':'spins in the air','fall':'falls beside Chuck','panic':'runs in circles','swim':'paddles','shiver':'freezes','squash':'gets squashed flat','stretch':'gets even longer','blown':'hangs in the wind like a flag','launch':'shoots up out of frame','drop_in':'drops from the sky, bounces','on_back':'lies on its back, legs up','follow':'copies what Chuck is doing'}
FOLLOW={'rise':'rise','float':'float','fall':'fall','launch':'launch','run':'run','run_out':'run_out','walk_in':'run_in','panic':'panic','tumble':'tumble','squash':'squash','stretch':'stretch','shiver':'shiver','blown':'blown','flag':'blown','swim':'swim','sink':'float','drop_in':'drop_in','jump':'jump','dance':'jump','cheer':'jump'}
MOVES={'still':'does not move','hover':'hovers','fall':'falls down through the frame','rise':'rises out of frame','fly_left':'crosses the frame right to left','fly_right':'crosses left to right','grow':'grows huge','shrink':'shrinks to nothing','spin':'spins','shake':'trembles','bounce':'bounces','drop':'drops in from above and stops','pop':'pops into existence','orbit':'circles around','slide_in':'slides in from the right','swing':'swings'}
SLOT={'left':(215,0),'center':(540,0),'right':(850,0),'up_left':(235,640),'up':(540,560),'up_right':(845,640),'backdrop':(540,820)}
CAM={'wide':'everything visible','medium':'Chuck from the knees up plus his surroundings','close':'big close-up of Chuck\'s face','feet':'close-up of Chuck\'s shoes and the ground','dog':'close-up of the dog','prop':'close-up of the first prop','far':'very wide, Chuck looks tiny'}
CX={'left':310,'center':540,'right':770}
P0=dict(dx=0,h=0,tilt=0,spin=0,fl=0,air=0,crouch=0,fall=0,sx=1,sy=1,arms=REST,legs=((-26,-18),(26,-18)),wide=1,brow=0,look=(.4,0))
def mixv(a,b,k): return tuple(mixv(x,y,k) for x,y in zip(a,b)) if isinstance(a,tuple) else a+(b-a)*k
def pose(keys,t,st):
    i=max([j for j,k in enumerate(keys) if k['t']<=t] or [0]); k=keys[i]
    def one(k):
        u=max(0,t-k['t']); p=dict(P0); p.update(ACT[k['do']][0](u,t,0)); m=MOOD[k['mood']]; p.update({a:b for a,b in m.items() if a in P0}); d=p.get('air',0); 
        if d>.2 and 'legs' not in ACT[k['do']][0](u,t,0): p['legs']=tuple((s*(26+30*d)+12*d*S(t*3.1+s),-18-d*(22+16*S(t*2.3+s))) for s in(-1,1))
        return p,m
    p,m=one(k)
    if i and t-k['t']<.2:
        q,_=one(keys[i-1]); e=ease((t-k['t'])/.2); nb=k['do'] in('launch','fall','rise','run_out','walk_in','drop_in')
        p={a:(p[a] if nb and a in('h','dx') else mixv(q[a],p[a],e)) if a in q else p[a] for a in p}
    return p,m,k
def dogpose(do,u,t,d):
    """-> dx, h, rot, fl, run, sx, sy, eye"""
    s=S(t*2.3); f=dict(dx=0,h=0,rot=0,fl=0,run=0,sx=1,sy=1,eye='')
    f.update({'stand':{},'look':dict(eye='wide'),'run':dict(run=1,h=6*abs(S(t*18))),'run_in':dict(run=1 if u<.9 else 0,dx=700*(1-cl(u/.9))),'run_out':dict(run=1,dx=1100*max(0,u-.15)**1.5,eye='wide'),'jump':dict(h=90*abs(S(t*5)),fl=.6),'float':dict(fl=1,h=150*ease(u/1)+24*s,rot=-14+12*s),'rise':dict(fl=1,h=235*u+190*ease(u/1.5),rot=-18-22*u,eye='wide'),
     'tumble':dict(fl=1,h=170+20*s,rot=-u*200),'fall':dict(fl=1,h=-1250*u+190+30*s,rot=-28+12*S(t*6),eye='wide'),'panic':dict(run=1,dx=110*S(u*4),eye='wide',flip=math.cos(u*4)<0),'swim':dict(fl=1,run=.5,h=16*s,rot=-6+5*s),'shiver':dict(dx=5*S(t*60),eye='wide'),'squash':dict(sx=1+.25*ease(u/.5),sy=1-.5*ease(u/.5),eye='wide'),
     'stretch':dict(sx=1+.5*ease(u/1.2),sy=1-.15*ease(u/1.2),eye='wide'),'blown':dict(fl=1,h=110+14*S(t*13),rot=12+7*S(t*17),eye='wide',dx=-40*ease(u/2)),'launch':dict(fl=1,h=3000*max(0,u-.35)**2+300*max(0,u-.35),rot=-60*ease((u-.3)/.2),eye='wide'),'drop_in':dict(fl=1 if u<.42 else 0,h=1900*(1-cl(u/.42)**2),sy=1-.35*math.exp(-max(0,u-.42)*6)*math.cos(max(0,u-.42)*17)*(u>.42),eye='wide'),'on_back':dict(rot=180,fl=.7,h=-6)}[do]); return f
def camera(sh,t,px,h,dx,dh):
    u=(t-sh['t0'])/max(.1,sh['t1']-sh['t0']); e=ease(u); m=sh.get('move','push'); cam=sh['cam']
    X,Y,Z={'wide':(540,960,1),'medium':((px*.65+540*.35),G0-370-h,1.3),'close':(px,G0-375-h,2.35),'feet':(px,G0-75-h,5),'dog':(dx,G0-120-dh,2),'far':(540,1180,.62),'prop':(540,960,1)}[cam]
    if cam=='prop' and sh['props']: q=sh['props'][0]; x,y=(q['x'],q.get('y') or 0) if 'x' in q else SLOT[q['slot']]; X,Y,Z=lerp(x,540,.1),(y or G0-130*q['size']),1.7/max(1,.85*q['size'])
    if cam in('wide','far'): Y-=max(0,h-260) if h>0 else h
    Z*={'push':1+.09*e,'pull':1.1-.1*e,'hold':1+.02*e,'crash':1+.45*ease(u/.25)}.get(m,1+.05*e)
    if sh.get('whip') and t-sh['t0']<.16: X+=700*(1-ease((t-sh['t0'])/.16))
    k=sh.get('shake',0); sx=k*13*S(t*83); sy=k*10*S(t*71+1); return X+sx,Y+sy,Z
def put_prop(c,q,t,sh,px,h):
    u=t-q['t']; 
    if u<0: return
    x,y=(q['x'],q.get('y') or 0) if 'x' in q else SLOT[q['slot']]; s=q['size']*(2.1 if q['slot']=='backdrop' else 1); gr=y==0; 
    if not gr and 'x' not in q and sh['cam'] in('medium','close') and sh.get('chuck') and q['slot']!='backdrop':
        X0,Y0,Z0=camera(dict(sh,move='hold',shake=0,whip=False),sh['t0'],CX[sh['chuck']['pos']],0,0,0); x=X0+(x-540)/Z0*(.92 if Z0<2 else 1.05); y=Y0+(y-960)/Z0; s/=Z0**.5
    y=y or G0-112*s+20; rot=0; do=q['do']; k=1; L=max(.6,sh['t1']-q['t'])
    if do=='hover': y+=22*S(t*2.2)
    elif do=='fall': y=-300+2500*(u/L)**1.3
    elif do=='rise': y-=90*u+420*u*u
    elif do=='fly_left': x=1400-1750*u/L; y+=20*S(t*3)
    elif do=='fly_right': x=-320+1750*u/L; y+=20*S(t*3)
    elif do=='grow': k=.35+1.35*ease(u/L)
    elif do=='shrink': k=1.15*(1-ease(u/L))+.02
    elif do=='spin': rot=u*190
    elif do=='shake': x+=8*S(t*60); y+=6*S(t*53)
    elif do=='bounce': y-=120*abs(S(u*5))
    elif do=='drop': T_=.38; y=y-1700*(1-cl(u/T_)**2)-(40*abs(S((u-T_)*13))*math.exp(-(u-T_)*6) if u>T_ else 0)
    elif do=='pop': k=ease(u/.14)*(1+.35*math.exp(-u*9)*math.cos(u*24)) 
    elif do=='orbit': x=540+390*math.cos(u*1.9); y=760+150*S(u*1.9); k=.8+.2*S(u*1.9)
    elif do=='slide_in': x+=800*(1-ease(u/.5))
    elif do=='swing': rot=16*S(t*3)
    if gr and do not in('fall','rise','fly_left','fly_right','orbit') and SETS[sh['set']]['g'] and q['f']!='hole': el(c,x,G0+12,110*s*k,13*s,P(INK,.16))
    if gr and do in('grow','shrink','pop'): y=G0-112*s*k+20
    c.save(); c.translate(x,y); c.rotate(rot); c.scale(s*k,s*k); (custom(q['shapes']) if q.get('shapes') else PROPS[q['f']])(c,t); c.restore()
def shot(c,sh,t):
    st=SETS[sh['set']]; g=st['g']; wl=1. if sh.get('weightless') else 0.; ch,dg=sh.get('chuck'),sh.get('dog'); px,h,dx,dh=540,0,820,0
    oc=sh['set']=='ocean'; lift=0 if g else 190
    if ch:
        p,m,key=pose(ch['keys'],t,st); px=CX[ch['pos']]+p['dx']; h=p['h']+lift+(-60+14*S(t*2) if oc else 0)
        if not g: h+=18*S(t*2); p['air']=max(.6,p['air']); p['fl']=max(.5,p['fl']) if sh['set'] not in('underwater',) else p['fl']
        if wl: p['fl']=1; h+=20+6*S(t*2.4)
    if dg:
        i=max([j for j,k in enumerate(dg['keys']) if k['t']<=t] or [0]); k=dg['keys'][i]; do=k['do']; dt=k['t']
        if do=='follow': do=FOLLOW.get(key['do'],'stand') if ch else 'stand'; dt=max(dt,key['t']) if ch else dt
        f=dogpose(do,max(0,t-dt),t,0); dx=dg['x']+f['dx']; dh=f['h']+(0 if g else 230+20*S(t*1.7))+(130+12*S(t*2.4) if oc else 0)
        if (wl or not g) and do in('stand','look'): f['fl']=1; f['rot']=-12+10*S(t*1.6); dh+=40*wl
    X,Y,Z=camera(sh,t,px,h,dx,dh); c.save(); c.translate(540,960); c.scale(Z,Z); c.translate(-X,-Y); st['f'](c,t,Y,wl)
    air=g and not oc
    for q in sh['props']:
        if q['slot']=='backdrop' or q.get('behind'): put_prop(c,q,t,sh,px,h)
    if air:
        if ch and h<1500: k=max(.25,1-max(0,h)/600); el(c,px,G0+8,110*k*p['sx'],15*k,P(INK,.22*k))
        if dg and dh<1500: k=max(.25,1-max(0,dh)/600); el(c,dx,G0+44,125*k,13*k,P(INK,.2*k))
    for q in sh['props']:
        if not(q['slot']=='backdrop' or q.get('behind') or q.get('front')): put_prop(c,q,t,sh,px,h)
    if dg: dog(c,dx,G0-12-dh,f['rot'],t,f['fl'],f['run'],flip=dg['flip'] if 'flip' in dg else f.get('flip',dg['x']>px and do not in('run_out',)),wear='helmet' if dg.get('helmet') else '',eye=f['eye'],sx=f['sx'],sy=f['sy'])
    if ch:
        bl=m.get('blink',0) or (1 if (t+.7)%2.9<.11 else 0); lx,ly=p['look']; wear=ch.get('wear','')
        hr=hero(c,px,G0-h,t,fl=p['fl'],air=p['air'],crouch=p['crouch'],fall=p['fall'],look=(lx+.25*S(t*1.1),ly),wide=p['wide'],blink=bl,mouth=m.get('mouth','smile'),brow=p['brow'],tilt=p['tilt'],arms=p['arms'],legs=p['legs'],wear=wear,skin=m.get('skin','F6B98C'),eye=m.get('eye',''),sx=p['sx'],sy=p['sy'],spin=p['spin'])
        if ch.get('hold') and not p['spin']: c.save(); a=math.radians(p['tilt']); x0,y0=hr[0]*p['sx'],hr[1]*p['sy']; c.translate(px+x0*math.cos(a)-y0*math.sin(a)+6,G0-h+x0*math.sin(a)+y0*math.cos(a)-(38 if ch['hold']!='balloon' else 130)); c.scale(.6,.6); PROPS[ch['hold']](c,t); c.restore()
        if key['mood'] in('worried','hot','straining'):
            for i in range(2): v=(t*1.1+i*.5)%1; el(c,px+(-1)**i*118,G0-h-480+110*v,8,12,P('7FC8F0',1-v))
    for q in sh['props']:
        if q.get('front'): put_prop(c,q,t,sh,px,h)
    if st['over']: st['over'](c,t,Y,wl)
    c.restore(); weather(c,sh.get('weather','none'),t)
def frame(c,t,ep):
    sh=[s for s in ep['shots'] if s['t0']<=t+1e-6][-1]; shot(c,sh,t)
    if sh.get('flash') and t-sh['t0']<.14: c.drawPaint(P('FFFFFF',.7*(1-(t-sh['t0'])/.14)))
    for n in ep['numbers']:
        if n['t0']<=t<n['t1']:
            s=n['text']; u=t-n['t0']; col='FF5A45' if n.get('red') else 'FFD23F'
            if len(s)<=2: counter(c,s,u,col=col)
            else: f=skia.Font(F,200); z=min(200,200*960/max(1,f.measureText(s))); text(c,s,540,320,z,col,INK,z*.14,1+.1*(1-ease(u/.16)))
    captions(c,t,ep['_ch'])
def load(p): ep=json.load(open(p,encoding='utf8')); ep['_ch']=chunks2(ep['words']); return ep
def vocab(): return dict(sets={k:dict(about=v['about'],ground=bool(v['g'])) for k,v in SETS.items()},props=sorted(PROPS),colors=sorted(COL),weather=list(WEATHER),actions={k:v[1] for k,v in ACT.items()},moods=list(MOOD),dog=DOG,cams=CAM,moves=MOVES,slots=list(SLOT))
if __name__=='__main__':
    if sys.argv[1]=='vocab': open(sys.argv[2],'w',encoding='utf8').write(json.dumps(vocab(),indent=1,ensure_ascii=False)); sys.exit()
    m,ep=sys.argv[1],load(sys.argv[2]); s=skia.Surface(W,H); k=s.getCanvas()
    def go(t): k.resetMatrix(); k.clear(0xFF000000); frame(k,t,ep); return s.makeImageSnapshot()
    if m=='part':
        a,b,out=int(sys.argv[3]),int(sys.argv[4]),sys.argv[5]; p=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','rgba','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-c:v','libx264','-threads','2','-crf','18','-preset','veryfast','-pix_fmt','yuv420p',out],stdin=subprocess.PIPE)
        for i in range(a,b): p.stdin.write(go(i/FPS).toarray(colorType=skia.kRGBA_8888_ColorType).tobytes())
        p.stdin.close(); sys.exit(p.wait())
    elif m=='still': go(float(sys.argv[4])).save(sys.argv[3],skia.kJPEG,90)
    else:
        ts=[float(x) for x in sys.argv[4:]]; n=6; rows=-(-len(ts)//n); S_=skia.Surface(n*270,rows*480); so=skia.SamplingOptions(skia.FilterMode.kLinear,skia.MipmapMode.kLinear)
        for i,t in enumerate(ts): S_.getCanvas().drawImageRect(go(t),skia.Rect.MakeXYWH(i%n*270,i//n*480,270,480),so)
        S_.makeImageSnapshot().save(sys.argv[3],skia.kJPEG if sys.argv[3].endswith('jpg') else skia.kPNG,88)
