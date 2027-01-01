"""Crtanje za Chuck Goes First (skia, 1080x1920, 30 fps): likovi, osnovni oblici, brojevi i titlovi."""
import skia,math,random,os
W,H,FPS=1080,1920,30
F=skia.Typeface.MakeFromFile(os.path.join(os.path.dirname(os.path.abspath(__file__)),'Poppins-Bold.ttf')); assert F
def hx(h): h=h.lstrip('#'); return skia.Color(int(h[:2],16),int(h[2:4],16),int(h[4:],16))
def P(col,a=1,w=0):
    p=skia.Paint(AntiAlias=True,Color=hx(col)); p.setAlphaf(a)
    if w: p.setStyle(skia.Paint.kStroke_Style);p.setStrokeWidth(w);p.setStrokeCap(skia.Paint.kRound_Cap);p.setStrokeJoin(skia.Paint.kRound_Join)
    return p
def cl(x,a=0,b=1): return max(a,min(b,x))
def ease(x): x=cl(x); return x*x*(3-2*x)
def rr(c,x,y,w,h,r,p): c.drawRoundRect(skia.Rect.MakeXYWH(x,y,w,h),r,r,p)
def el(c,x,y,a,b,p): c.drawOval(skia.Rect.MakeLTRB(x-a,y-b,x+a,y+b),p)
def poly(c,pts,p,close=True):
    q=skia.Path(); q.moveTo(*pts[0]); [q.lineTo(*z) for z in pts[1:]]
    if close:q.close()
    c.drawPath(q,p)
def curve(c,a,b,d,p):
    q=skia.Path(); q.moveTo(*a); q.quadTo(*b,*d); c.drawPath(q,p)
def text(c,s,x,y,z,col,out=None,ow=0,scale=1):
    f=skia.Font(F,z); w=f.measureText(s); c.save(); c.translate(x,y); c.scale(scale,scale)
    if out: c.drawString(s,-w/2,z*.35,f,P(out,1,ow))
    c.drawString(s,-w/2,z*.35,f,P(col)); c.restore()
INK='22264B'
def eyes(c,x,y,s,lx,ly,wide=1,blink=0):
    for d in(-1,1):
        ex=x+d*34*s
        if blink: curve(c,(ex-20*s,y),(ex,y+12*s),(ex+20*s,y),P(INK,1,7*s)); continue
        el(c,ex,y,25*s*wide,31*s*wide,P('FFFFFF')); el(c,ex+lx*11*s,y+ly*14*s,11*s,13*s,P(INK)); el(c,ex+lx*11*s+4*s,y+ly*14*s-5*s,4*s,4*s,P('FFFFFF'))
def limb(c,a,b,d,col,w): curve(c,a,b,d,P(col,1,w))
def hero(c,x,y,t,fl=0,air=0,crouch=0,fall=0,look=(.5,0),wide=1,blink=0,mouth='smile',brow=0,tilt=None,arms=None,sc=1,legs=None,wear='',skin='F6B98C',eye='',sx=1,sy=1,spin=0):
    """Chuck. (x,y)=feet, about 510 px tall. fl 0..1 hair/strings float up; air 0..1 limbs spread in the air; crouch 0..1;
    fall 0..1 screaming fall pose; look=(-1..1,-1..1); wide 1..1.4 eye size; mouth smile|open|o|flat|scream; brow px raised;
    arms/legs=((lx,ly),(rx,ry)) hand/foot positions relative to feet;
    wear helmet|scuba|sunglasses|scarf; skin = face colour; eye dizzy; sx,sy squash; spin = rotation around the belly. Returns the right-hand position relative to (x,y)."""
    cr=crouch; w1=math.sin(t*3.1);w2=math.sin(t*2.3+1)
    c.save(); c.translate(x,y); c.scale(sc,sc)
    if spin: c.translate(0,-250); c.rotate(spin); c.translate(0,250)
    c.rotate(6*math.sin(t*1.5)*air if tilt is None else tilt); c.scale(sx,sy)
    c.scale(1+.08*cr,1-.13*cr)
    if fall: c.scale(1-.1*fall,1+.18*fall)
    # legs
    sp=26+30*air
    for d in(-1,1):
        fx=d*sp+air*12*(w1 if d>0 else w2); fy=-18-air*(22+16*(w2 if d>0 else w1))
        if legs: fx,fy=legs[0 if d<0 else 1]
        limb(c,(d*26,-150),((d*(34+22*air) if not legs else fx*.5+d*22),-85+(0 if not legs else min(0,fy+18)*.5)),(fx,fy),'3B4A8C',40)
        c.save();c.translate(fx,fy+6);c.rotate(d*14*air); rr(c,-26+d*8,-16,56,34,16,P('FFFFFF')); rr(c,-26+d*8,8,56,11,5,P('FF6B4A'));c.restore()
    # arms
    up=max(air,fl*.45); hl=(-118-30*up,-205-up*(70+25*w1)); hr=(118+30*up,-235-up*(50+25*w2))
    if fall: hl=(-95,-430); hr=(95,-430)
    if arms: hl,hr=arms
    limb(c,(-56,-262),(-112,-215-20*up),hl,'E8503A',38); limb(c,(56,-262),(112,-205-20*up),hr,'E8503A',38)
    for h in(hl,hr): el(c,*h,21,21,P(skin))
    # body
    b=skia.Path(); b.moveTo(-60,-290); b.quadTo(0,-318,60,-290); b.quadTo(84,-200,76,-138); b.quadTo(0,-116,-76,-138); b.quadTo(-84,-200,-60,-290); c.drawPath(b,P('FF6B4A'))
    c.save();c.clipPath(b,True); rr(c,-90,-320,42,210,0,P('E8503A')); c.restore()
    rr(c,-38,-200,76,46,18,P('E8503A')); 
    lift=fl*16
    limb(c,(-16,-286),(-20,-262-lift),(-18-10*fl,-244-lift*2),'FFF3DC',6); limb(c,(16,-286),(20,-262-lift),(18+10*fl,-246-lift*2),'FFF3DC',6)
    # head
    hy=-395+4*math.sin(t*4); 
    el(c,-104,hy+10,20,24,P('E9A273'));el(c,104,hy+10,20,24,P(skin))
    rr(c,-104,hy-98,208,200,92,P(skin))
    # hair, strands rise
    hp=skia.Path(); hp.moveTo(-108,hy-12); hp.quadTo(-116,hy-112,0,hy-118); hp.quadTo(116,hy-112,108,hy-12); hp.quadTo(86,hy-52,40,hy-58); hp.quadTo(-50,hy-40,-108,hy-12); c.drawPath(hp,P('4A2C4F'))
    L=35+85*fl+70*fall
    for i in range(7):
        a=(i-3); bx=a*27; by=hy-104+abs(a)*7; s=math.sin(t*4+i)*9*fl
        tip=(bx+a*9*fl+s+(1-fl)*(14), by-L*(1-.07*abs(a)))
        poly(c,[(bx-19,by+14),tip,(bx+19,by+14)],P('4A2C4F'))
    # face
    lx,ly=look; bl=blink
    if eye=='dizzy':
        for d in(-1,1):
            el(c,d*34,hy+2,28,32,P('FFFFFF')); q=skia.Path(); q.moveTo(d*34,hy+2)
            for k in range(1,26): q.lineTo(d*34+k*.95*math.cos(k*.55+t*9*d),hy+2+k*.95*math.sin(k*.55+t*9*d))
            c.drawPath(q,P(INK,1,5))
    else: eyes(c,0,hy+2,1,lx,ly,wide,bl)
    br=brow+12*fl
    for d in(-1,1): limb(c,(d*56,hy-46-br),(d*36,hy-58-br),(d*16,hy-46-br),'4A2C4F',9)
    el(c,0,hy+34,10,8,P('E9A273'))
    if mouth=='scream': el(c,0,hy+68,20,26,P('7A2333'))
    elif mouth=='flat': limb(c,(-22,hy+66),(0,hy+58),(22,hy+66),'7A2333',7)
    elif mouth=='open':
        m=skia.Path(); m.moveTo(-34,hy+54); m.quadTo(0,hy+62,34,hy+54); m.quadTo(24,hy+94,0,hy+94); m.quadTo(-24,hy+94,-34,hy+54); c.drawPath(m,P('7A2333')); el(c,0,hy+84,14,7,P('FF8A80'))
    elif mouth=='o': el(c,0,hy+66,13,15,P('7A2333'))
    elif mouth=='teeth':
        rr(c,-36,hy+52,72,30,12,P('7A2333')); rr(c,-31,hy+56,62,22,8,P('FFFFFF')); [rr(c,-16+i*15,hy+56,2.5,22,0,P('C9CCE0')) for i in range(3)]
    elif mouth=='puff':
        for d in(-1,1): el(c,d*58,hy+52,32+3*math.sin(t*9),28,P('EE9C86'))
        el(c,0,hy+62,9,7,P('7A2333'))
    elif mouth=='tongue': limb(c,(-26,hy+56),(0,hy+70),(26,hy+56),'7A2333',7); rr(c,-2,hy+62,26,34,13,P('FF8A80'))
    else: limb(c,(-22,hy+58),(0,hy+74),(22,hy+58),'7A2333',7)
    if wear=='helmet':
        el(c,0,hy-8,150,158,P('BFE6F5',.28)); el(c,0,hy-8,150,158,P('FFFFFF',.95,11)); curve(c,(-104,hy-70),(-96,hy-112),(-50,hy-130),P('FFFFFF',.85,13)); rr(c,-92,hy+124,184,34,16,P('E6E6F2')); el(c,64,hy+141,8,8,P('FF6B4A'))
    elif wear=='scuba':
        rr(c,-82,hy-36,164,78,34,P('2BB5A8',1,14)); rr(c,-82,hy-36,164,78,34,P('BFE6F5',.25)); rr(c,-32,hy+52,64,34,15,P(INK)); limb(c,(30,hy+68),(130,hy+70),(112,hy-120),'FFD23F',13)
    elif wear=='sunglasses':
        for d in(-1,1): rr(c,d*40-35,hy-22,70,48,18,P(INK)); limb(c,(d*40-15,hy-8),(d*40-8,hy-12),(d*40+2,hy-12),'7FB9CC',6)
        rr(c,-10,hy-12,20,9,3,P(INK))
    elif wear=='scarf': rr(c,-84,hy+84,168,42,21,P('2BB5A8')); limb(c,(-58,hy+112),(-130,hy+120+16*math.sin(t*8)),(-190,hy+100+26*math.sin(t*8)),'2BB5A8',32)
    c.restore(); return (hr[0]*sc,hr[1]*sc)
def dog(c,x,y,rot,t,fl,run=0,flip=False,wear='',eye='',sx=1,sy=1):
    c.save();c.translate(x,y);c.scale((-1 if flip else 1)*sx,sy);c.rotate(rot); B='B86B3C';D='8C4A2A'
    for i,lx in enumerate((-78,-52,52,78)):
        s=math.sin(t*9+i*1.7)*16*fl+math.sin(t*22+i*1.9)*30*run; limb(c,(lx,20),(lx+s*.4,40),(lx+s,56),D if i%2 else B,20)
    limb(c,(-100,-8),(-130,-20),(-140,-48+math.sin(t*14)*14),B,13)
    rr(c,-112,-34,216,66,33,P(B)); el(c,0,18,80,13,P('D99563'))
    el(c,122,-44,44,40,P(B)); rr(c,128,-50,62,34,17,P('D99563')); el(c,188,-42,10,9,P(INK))
    ea=40*fl; c.save();c.translate(104,-62);c.rotate(18+ea*1.9+8*math.sin(t*6)*fl); rr(c,-15,-2,30,66,15,P(D)); c.restore()
    el(c,134,-58,12,14,P('FFFFFF')); el(c,137,-57,6,8,P(INK)); rr(c,80,-42,14,52,7,P('2BB5A8'))
    if eye=='wide': el(c,136,-62,19,22,P('FFFFFF')); el(c,140,-60,7,9,P(INK)); el(c,168,-20,9,12,P('7A2333'))
    if wear=='helmet': el(c,140,-46,86,80,P('BFE6F5',.25)); el(c,140,-46,86,80,P('FFFFFF',.95,8))
    c.restore()
def car(c,x,y,rot,lift):
    c.save();c.translate(x,y);c.rotate(rot)
    rr(c,-120,-190,220,110,50,P('2BB5A8')); rr(c,-92,-172,78,62,18,P('DDF6F2')); rr(c,0,-172,72,62,18,P('DDF6F2'))
    rr(c,-190,-120,380,82,36,P('2BB5A8')); rr(c,-190,-70,380,32,16,P('1F948A')); el(c,172,-88,14,16,P('FFE08A'))
    for w in(-110,110): el(c,w,-36+lift,40,40,P(INK)); el(c,w,-36+lift,17,17,P('C9CCE0'))
    c.restore()
def blob(c,x,y,r,t,i,col):
    q=skia.Path(); n=24
    for k in range(n+1):
        a=k/n*2*math.pi; R=r*(1+.14*math.sin(2*a+t*5+i)+.08*math.sin(3*a-t*4+i)); (q.lineTo if k else q.moveTo)(x+R*math.cos(a),y+R*math.sin(a))
    c.drawPath(q,P(col)); el(c,x-r*.3,y-r*.35,r*.22,r*.16,P('FFFFFF',.55))
def cup(c,x,y,rot):
    c.save();c.translate(x,y);c.rotate(rot); poly(c,[(-26,-44),(26,-44),(19,40),(-19,40)],P('FFF3DC')); poly(c,[(-24,-18),(24,-18),(21,14),(-21,14)],P('2BB5A8')); el(c,0,-44,26,7,P('5A3323'));c.restore()
def cloud(c,x,y,s):
    for a,b,r in((-70,0,42),(0,-22,62),(70,0,46)): el(c,x+a*s,y+b*s,r*s,r*s,P('FFFFFF',.85))
    rr(c,x-112*s,y,228*s,44*s,22*s,P('FFFFFF',.85))
def sign(c,x,y,s=1,post=True):
    """The channel-name billboard (x,y = top left, 540x260)."""
    c.save();c.translate(x,y);c.scale(s,s)
    if post:
        for a in(80,460): rr(c,a,240,16,130,0,P(INK))
    rr(c,0,0,540,260,26,P(INK)); rr(c,12,12,516,236,18,P('FFD23F')); text(c,'CHUCK',270,76,116,'E8503A'); text(c,'GOES FIRST',270,178,74,INK); c.restore()
def sky(c,top='8FD8E8',bot='FFE3C2'):
    c.drawPaint(skia.Paint(Shader=skia.GradientShader.MakeLinear([(0,0),(0,H)],[hx(top),hx(bot)])))
def counter(c,s,u,x=190,y=300,col='FFD23F'):
    """Big number; u = seconds since it changed."""
    text(c,str(s),x,y,250,col,INK,30,1+.45*(1-ease(u/.16)))
def chunks(W_):
    out=[];cur=[]
    for i,w in enumerate(W_):
        cur.append(w)
        if len(cur)==3 or w[0][-1] in '?.,!' or i+1==len(W_) or W_[i+1][3]!=w[3]: out.append(cur);cur=[]
    return out
def chunks2(W_):
    """Kao chunks(), ali bez usamljene zadnje riječi: 3+1 postaje 2+2."""
    o=chunks(W_)
    for a,b in zip(o,o[1:]):
        if len(a)==3 and len(b)==1 and a[-1][3]==b[0][3] and a[-1][0][-1] not in '?.,!': b.insert(0,a.pop())
    return o
def captions(c,t,CH,y=1570):
    for i,g in enumerate(CH):
        en=CH[i+1][0][1] if i+1<len(CH) else g[-1][2]+.25
        if g[0][1]<=t<min(en,g[-1][2]+.35): text(c,' '.join(w[0] for w in g),540,y,72,'FFFFFF',INK,18,.9+.1*ease((t-g[0][1])/.08))
