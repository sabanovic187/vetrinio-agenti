"""Mjesta (SETS), rekviziti (PROPS) i vrijeme (WEATHER) za Chuck Goes First. Tlo je uvijek na y=G0, širina kadra 0..1080."""
from draw import *
G0=1450; GY=1400; FL=520; TOP=GY-5*FL-60
def lerp(a,b,k): return a+(b-a)*k
def grad(c,top,bot,y0=-400,y1=1500): c.drawRect(skia.Rect.MakeLTRB(-3000,-9000,4000,6000),skia.Paint(Shader=skia.GradientShader.MakeLinear([(0,y0),(0,y1)],[hx(top),hx(bot)])))
def shade(h,k): return '%02X%02X%02X'%tuple(int(max(0,min(255,int(h[i:i+2],16)*k))) for i in(0,2,4))
def stars(c,t,n=240,seed=3):
    r=random.Random(seed)
    for i in range(n): x,y,z=r.uniform(-700,1800),r.uniform(-3600,1900),r.uniform(2,6); el(c,x,y,z,z,P('FFFFFF',.45+.45*math.sin(t*2+i)**2))
def ground(c,col,edge=None,y=GY-20):
    rr(c,-1600,y,4300,3000,0,P(col))
    if edge: rr(c,-1600,y,4300,16,0,P(edge))
def hills(c,col,y,h,seed,step=420):
    r=random.Random(seed)
    for i in range(-3,7): x=i*step+r.uniform(-60,60); el(c,x,y,step*.75,h*r.uniform(.7,1.2),P(col))
def skyline(c,col='7FB9CC',a=.55,seed=4):
    r=random.Random(seed)
    for i in range(-8,26): rr(c,i*80-20,GY-250-r.random()*380,86,1600,8,P(col,a))
def clouds(c,t,ys=(300,560,-60,-500,-1000,-1450,-1900,-2350)):
    for i,y in enumerate(ys): cloud(c,(160+i*330)%1000+12*t,y,.8+.15*(i%3))
def earth(c,x,y,r,t,spin=6):
    el(c,x,y,r*1.08,r*1.08,P('BFE6F5',.25)); el(c,x,y,r,r,P('3E8FD0')); c.save(); q=skia.Path(); q.addOval(skia.Rect.MakeLTRB(x-r,y-r,x+r,y+r)); c.clipPath(q,True)
    for i,(a,b,w,h) in enumerate(((-.5,-.35,.42,.3),(-.25,.3,.24,.42),(.45,-.25,.5,.34),(.55,.35,.26,.2),(1.3,-.2,.4,.4),(1.5,.35,.3,.3))):
        dx=((a+t*spin/100+1.2)%2.9)-1.45; el(c,x+dx*r,y+b*r,w*r*max(.25,1-abs(dx)*.55),h*r,P('6CBF6B' if i%2 else '58AC62'))
    el(c,x,y-r*.95,r*.5,r*.16,P('FFFFFF')); el(c,x,y+r*.97,r*.55,r*.16,P('FFFFFF'))
    for i in range(4): dx=((i*.8+t*spin/70)%3)-1.5; rr(c,x+dx*r,y+(-.55+i*.34)*r,r*.55,r*.07,r*.035,P('FFFFFF',.75))
    el(c,x+r*.62,y+r*.25,r*.95,r*1.25,P(INK,.0)); c.restore()
def moon(c,x,y,r):
    el(c,x,y,r,r,P('E6E6F2'))
    for a,b,k in((-.4,-.3,.22),(.3,-.45,.13),(.35,.2,.26),(-.25,.45,.16),(-.6,.15,.09)): el(c,x+a*r,y+b*r,k*r,k*r*.9,P('C9CCE0'))
def sun(c,x,y,r,t,face=False):
    for i in range(14): a=i/14*2*math.pi+t*.25; L=r*(1.28+.07*math.sin(t*5+i)); poly(c,[(x+r*.98*math.cos(a-.13),y+r*.98*math.sin(a-.13)),(x+L*math.cos(a),y+L*math.sin(a)),(x+r*.98*math.cos(a+.13),y+r*.98*math.sin(a+.13))],P('FFB84D'))
    el(c,x,y,r,r,P('FFD23F'))
    if face: eyes(c,x,y-r*.1,r/95,0,.5); curve(c,(x-r*.25,y+r*.32),(x,y+r*.5),(x+r*.25,y+r*.32),P('7A2333',1,r*.07))
def building(c,t,eye,fl):
    from people import neighbour
    rr(c,500,TOP,900,5*FL+60,0,P('D9776B')); rr(c,500,TOP,34,5*FL+60,0,P('B95C57')); r=random.Random(9)
    for i in range(70): rr(c,560+r.random()*470,TOP+r.random()*(5*FL),46,15,5,P('C4665E'))
    rr(c,478,TOP-34,920,44,8,P('FFE9CC'))
    for n in range(1,5): rr(c,488,GY-n*FL-8,900,18,4,P('FFE9CC')); neighbour(c,n,t,eye,fl); el(c,574,GY-n*FL-270,34,34,P('FFF3DC')); text(c,str(n),574,GY-n*FL-270,42,INK)
    rr(c,560,GY-400,480,400,10,P('FFE9CC')); rr(c,590,GY-280,230,200,8,P('7FD6D0')); poly(c,[(610,GY-100),(700,GY-262),(736,GY-262),(646,GY-100)],P('FFFFFF',.35)); rr(c,850,GY-290,160,290,8,P('3B4A8C')); el(c,874,GY-140,9,9,P('FFD27A'))
    for i in range(6): col='FF6B4A' if i%2==0 else 'FFF3DC'; rr(c,545+i*85,GY-420,85,74,0,P(col)); el(c,587+i*85,GY-346,42.5,20,P(col))
    for x in(600,980): rr(c,x,TOP-120,16,130,0,P(INK))
    sign(c,520,TOP-360,1,False)
def road(c):
    ground(c,'E9D8C0'); rr(c,-1600,GY+150,4300,3000,0,P('5B6288')); rr(c,-1600,GY+146,4300,16,0,P('C7B59C'))
    for i in range(-6,12): rr(c,-100+i*260,GY+330,150,18,8,P('FFF3DC',.8))
# ---- mjesta: f(c,t,Y,fl) ; Y = visina kamere (paralaksa), fl = bestežinsko stanje 0..1
def s_street(c,t,Y,fl):
    k=cl((960-Y)/2600); m=lambda a,b:'%02X%02X%02X'%tuple(int(lerp(int(a[i:i+2],16),int(b[i:i+2],16),k)) for i in(0,2,4)); c.save(); c.translate(0,(Y-960)*1.0); grad(c,m('8FD8E8','5FB4E0'),m('FFE3C2','CDEEF3'),0,1920); c.restore()
    c.save(); c.translate(0,(Y-960)*.65); el(c,190,420,78,78,P('FFF3DC',.9)); skyline(c); c.restore(); c.save(); c.translate(0,(Y-960)*.45); clouds(c,t); c.restore(); building(c,t,Y+40,fl); road(c)
def s_city(c,t,Y,fl):
    grad(c,'8FD8E8','FFE3C2'); el(c,830,330,84,84,P('FFF3DC',.9)); clouds(c,t); skyline(c,'A9D3DA',1,7); r=random.Random(21)
    for i in range(-4,10):
        x=i*210-40; h=r.choice((420,560,700,820)); col=('D9776B','F0B27A','7FA8C9','8E9CC9','E8C07A')[i%5]; rr(c,x,GY-h,196,h+40,10,P(col)); rr(c,x-8,GY-h-14,212,26,8,P(shade(col,.85)))
        for a in range(3):
            for b in range(int(h/130)): rr(c,x+26+a*54,GY-h+40+b*120,36,62,6,P('FFF3DC' if (a+b+i)%4 else 'FFD27A'))
    road(c)
def s_park(c,t,Y,fl):
    grad(c,'8FD8E8','FFF3DC'); el(c,820,340,84,84,P('FFF3DC',.95)); clouds(c,t); hills(c,'A8DBA0',GY+10,330,2); hills(c,'86CB86',GY+30,190,5,340)
    for x,s in((-60,1),(960,1.25),(1200,.9)): tree(c,x,GY+10,t,s)
    ground(c,'7CC47A'); rr(c,-1600,GY+120,4300,110,0,P('E9D8C0'))
    for i in range(-6,14): x=i*130+40; limb(c,(x,GY+300),(x+4,GY+280),(x+12,GY+268),'5FA964',9); limb(c,(x,GY+300),(x-5,GY+282),(x-12,GY+272),'5FA964',9)
def s_desert(c,t,Y,fl):
    grad(c,'8FD0E8','FFE0B0'); clouds(c,t,(-300,-800,-1300,-1800,-2300)); el(c,800,360,100,100,P('FFF3DC')); hills(c,'F2C98E',GY+20,300,3,520); hills(c,'EDB873',GY+40,170,8,430); ground(c,'F2CC8F')
    for x,s in((70,1),(1010,1.3)): limb(c,(x,GY),(x,GY-120*s),(x,GY-260*s),'58AC62',54*s); limb(c,(x,GY-110*s),(x+80*s,GY-110*s),(x+78*s,GY-190*s),'58AC62',34*s); limb(c,(x,GY-80*s),(x-70*s,GY-80*s),(x-70*s,GY-150*s),'58AC62',34*s)
def s_arctic(c,t,Y,fl):
    grad(c,'9CCBEA','EAF6FB'); clouds(c,t,(560,-300,-800,-1300,-1800,-2300)); el(c,820,380,80,80,P('FFF3DC')); r=random.Random(5)
    for i in range(-3,7): x=i*260; h=r.uniform(220,460); poly(c,[(x-200,GY),(x+10,GY-h),(x+230,GY)],P('BFE0F0')); poly(c,[(x+10,GY-h),(x+70,GY-h*.62),(x+20,GY-h*.7),(x-40,GY-h*.66)],P('FFFFFF'))
    ground(c,'F4FAFD','D5E9F3')
    for i in range(-3,7): el(c,i*260+80,GY+230,110,14,P('D5E9F3'))
def s_beach(c,t,Y,fl):
    grad(c,'8FD8E8','FFE9CC',0,1000); el(c,790,420,100,100,P('FFF3DC')); clouds(c,t,(260,560,-300,-900,-1500,-2100)); rr(c,-1600,930,4300,900,0,P('3E8FD0'))
    for j in range(4):
        for i in range(-3,9): el(c,i*210+60*math.sin(t*.8+j)+j*70,980+j*85,74,8,P('BFE6F5',.6))
    el(c,540,GY+1300,2400,1330,P('F2DDB0')); el(c,540,GY+1318,2400,1330,P('F7E6C4'))
def s_ocean(c,t,Y,fl):
    """Površina okeana: likovi plutaju na vodi."""
    grad(c,'8FD8E8','FFE9CC',0,1200); el(c,790,420,100,100,P('FFF3DC')); clouds(c,t,(260,560,760))
def over_ocean(c,t,Y,fl):
    for j,(col,a) in enumerate((('3E8FD0',.82),('357FBE',.95),('2C6CA8',1))):
        q=skia.Path(); y0=GY-90+j*130; q.moveTo(-1600,y0)
        for i in range(0,90): x=-1600+i*50; q.lineTo(x,y0+20*math.sin(x/150+t*(2+j*.5)+j))
        q.lineTo(2900,5000); q.lineTo(-1600,5000); q.close(); c.drawPath(q,P(col,a))
def s_underwater(c,t,Y,fl):
    grad(c,'5FC0D8','1F5F98',-200,1700)
    for i in range(5): x=i*260-60+30*math.sin(t*.6+i); poly(c,[(x,-600),(x+90,-600),(x+330,1900),(x+80,1900)],P('FFFFFF',.07))
    bubbles(c,t); r=random.Random(3)
    for i in range(5): fish(c,(r.uniform(0,1500)+t*(60+20*i))%1700-300,r.uniform(250,1250),.45+.1*(i%3),t+i,('FFB84D','FF8A80','8E5BA6')[i%3])
def s_deepsea(c,t,Y,fl):
    grad(c,'0E2A52','07132B',-200,1500); bubbles(c,t,10); hills(c,'12315C',GY+60,260,6); ground(c,'1B3E6B','2A5687')
    for i,x in enumerate((120,960)): limb(c,(x,GY),(x-10,GY-90),(x,GY-170),'2A5687',80); [el(c,x+14*math.sin(t*2+k),GY-200-((t*70+k*55)%330),20+k*5,16+k*4,P('9FB4CF',.28)) for k in range(6)]
    r=random.Random(8)
    for i in range(22): el(c,r.uniform(0,1080),r.uniform(200,1350)+10*math.sin(t+i),5,5,P('7FD6D0',.35+.35*math.sin(t*3+i)))
def s_space(c,t,Y,fl): grad(c,'1B1E4B','3A2C66',-300,1900); stars(c,t); el(c,900,260,10,10,P('FFD27A'))
def s_orbit(c,t,Y,fl): s_space(c,t,Y,fl); earth(c,540,2350,1000,t,2)
def s_moon(c,t,Y,fl):
    grad(c,'14173D','2C2A5E'); stars(c,t); earth(c,800,420,130,t); hills(c,'9EA3C0',GY+20,240,4); ground(c,'C9CCE0')
    for x,y,a in((120,150,120),(700,90,80),(960,260,150),(380,320,110)): el(c,x,GY+y,a,a*.26,P('B0B4D0')); el(c,x,GY+y+6,a*.84,a*.19,P('9EA3C0'))
def s_mars(c,t,Y,fl):
    grad(c,'F0B27A','FBD9B0'); el(c,800,380,48,48,P('FFF3DC')); hills(c,'D98A5F',GY+20,360,3,500); hills(c,'C9714B',GY+30,190,9,380); ground(c,'C4633F','B3552F'); r=random.Random(2)
    for i in range(12): el(c,r.uniform(-300,1400),GY+r.uniform(60,420),r.uniform(18,46),r.uniform(12,24),P('A84D2F'))
def s_clouds(c,t,Y,fl):
    """Visoko u oblacima, bez tla."""
    c.save(); c.translate(0,Y-960); grad(c,'5FB4E0','CDEEF3',0,1920); el(c,820,330,90,90,P('FFF3DC')); c.restore(); r=random.Random(6)
    for i in range(70): cloud(c,r.uniform(-300,1400)+14*t,-5200+i*120,r.uniform(.7,1.6))
def s_gasgiant(c,t,Y,fl):
    """Plinoviti div (Jupiter, Saturn): nema tla, samo slojevi oblaka."""
    c.save(); c.translate(0,Y-960); grad(c,'E8A66B','8A4B3A',0,1920); c.restore()
    for i in range(70):
        y=-3200+i*150; q=skia.Path(); q.moveTo(-1600,y)
        for k in range(0,90): x=-1600+k*50; q.lineTo(x,y+22*math.sin(x/170+t*(1+.3*(i%3))+i))
        for k in range(89,-1,-1): x=-1600+k*50; q.lineTo(x,y+80+22*math.sin(x/210+t+i*2))
        q.close(); c.drawPath(q,P(('F4D0A0','D98A5F','FFF0D8','B8654A')[i%4],.55))
def s_sun(c,t,Y,fl):
    grad(c,'FF7A3D','FFC23F'); 
    for i in range(7): x=i*220-120; h=260+120*math.sin(t*2+i*1.7); limb(c,(x,GY),(x+90,GY-h*2),(x+190,GY),'FFE08A',34)
    ground(c,'FFD23F','FFF0B0')
    for i in range(16): el(c,(i*173)%1300-100,GY+60+(i*67)%380,60+10*math.sin(t*4+i),16,P('FF9A3D',.75))
def s_lava(c,t,Y,fl):
    grad(c,'5A2A4A','F0703F'); hills(c,'6B3048',GY+10,520,4,560); hills(c,'4F2340',GY+20,260,7,400); ground(c,'3D1D33')
    for i in range(6): x=i*230-80; el(c,x,GY+130+(i%2)*170,110,26,P('FF7A3D')); el(c,x+14*math.sin(t*2+i),GY+128+(i%2)*170,74,15,P('FFD23F'))
    r=random.Random(4)
    for i in range(20): el(c,r.uniform(0,1080)+20*math.sin(t+i),GY-((t*120+r.uniform(0,1400))%1400),6,6,P('FFB84D',.8))
def s_underground(c,t,Y,fl):
    """Presjek Zemlje: što dublje, to toplije."""
    L=('8C6A4A','7A5238','6B3D38','8A3A35','B8452F','E0662F','FF9A3D','FFD23F'); 
    for i,col in enumerate(L): rr(c,-1600,GY-1700+i*620,4300,640,0,P(col))
    for i in range(50): r=random.Random(i); el(c,r.uniform(-200,1300),r.uniform(-500,4300),r.uniform(18,60),r.uniform(14,40),P('000000',.13))
    rr(c,90,-4000,900,9000,0,P('2B1A26',.72))
def s_room(c,t,Y,fl):
    grad(c,'F7D9B0','F7D9B0'); r=random.Random(1)
    for i in range(-4,12): rr(c,i*130,-800,10,2200,0,P('F2CC9A'))
    rr(c,560,500,380,420,16,P('FFF3DC')); rr(c,580,520,340,380,8,P('8FD8E8')); cloud(c,720+8*t,660,.6); rr(c,744,520,12,380,0,P('FFF3DC')); rr(c,90,560,230,170,10,P('B86B3C')); rr(c,106,576,198,138,4,P('7FD6D0')); text(c,'CHUCK',205,645,48,'E8503A')
    ground(c,'C98A5B','A86B42'); el(c,540,GY+90,620,70,P('2BB5A8')); el(c,540,GY+90,540,56,P('7FD6D0'))
def s_bedroom(c,t,Y,fl):
    grad(c,'4B4F8C','6A5E9C'); rr(c,600,420,360,420,16,P('FFF3DC')); rr(c,620,440,320,380,8,P('1B1E4B')); moon(c,820,560,56); rr(c,774,440,12,380,0,P('FFF3DC')); ground(c,'5A4A7C','4A3C68')
    rr(c,620,GY-230,620,200,30,P('B86B3C')); rr(c,600,GY-190,660,120,30,P('7FD6D0')); rr(c,620,GY-235,190,80,34,P('FFFFFF'))
def s_kitchen(c,t,Y,fl):
    grad(c,'BFE6DF','DDF6F2'); [rr(c,i*120,y*120-400,112,112,8,P('FFFFFF',.35)) for i in range(-5,15) for y in range(0,16)]; rr(c,560,GY-340,900,340,14,P('FFF3DC')); rr(c,540,GY-370,960,44,10,P('B86B3C'))
    for i in range(4): rr(c,584+i*190,GY-300,170,270,8,P('F2DDB0')); el(c,736+i*190,GY-170,9,9,P('B86B3C'))
    rr(c,-60,GY-820,230,820,24,P('E6E6F2')); rr(c,140,GY-700,14,160,7,P('9EA3C0')); rr(c,140,GY-420,14,200,7,P('9EA3C0')); ground(c,'E8C9A0','D0AC80')
def s_lab(c,t,Y,fl):
    grad(c,'CFE3F0','EAF2F7'); rr(c,520,420,500,380,18,P(INK)); rr(c,536,436,468,348,10,P('2F3A6B'))
    q=skia.Path(); q.moveTo(560,620); [q.lineTo(560+i*9,620+90*math.sin(i*.35+t*5)*math.sin(i*.07)) for i in range(48)]; c.drawPath(q,P('7FD6D0',1,8)); ground(c,'B8C6D6','9AACBF')
    rr(c,640,GY-250,600,30,10,P('7F8DA3')); rr(c,680,GY-220,24,200,0,P('7F8DA3')); [poly(c,[(x-14,GY-340),(x+14,GY-340),(x+44,GY-250),(x-44,GY-250)],P(k)) for x,k in((760,'FF8A80'),(880,'7FD6D0'),(1000,'FFD23F'))]
def s_stadium(c,t,Y,fl):
    grad(c,'8FD8E8','FFF3DC'); rr(c,-1600,620,4300,900,0,P('8E9CC9')); r=random.Random(12)
    for j in range(7):
        for i in range(-3,24): b=14*abs(math.sin(t*5+i+j)); el(c,i*62+(j%2)*30,690+j*92-b,24,26,P(('F6B98C','A9714B','F3C9A5','E9A273')[(i+j)%4])); rr(c,i*62+(j%2)*30-28,716+j*92-b,56,60,16,P(('FF6B4A','2BB5A8','FFD23F','8E5BA6','3B4A8C')[(i*3+j)%5]))
    ground(c,'7CC47A'); rr(c,-1600,GY+120,4300,12,0,P('FFFFFF'))
def s_night(c,t,Y,fl): grad(c,'1B1E4B','5A4A8C'); stars(c,t,70); moon(c,810,380,95); skyline(c,'2F3468',1); r=random.Random(5); [rr(c,r.uniform(-100,1200),r.uniform(GY-420,GY-60),16,22,3,P('FFD27A',.85)) for _ in range(70)]; ground(c,'6B6796'); rr(c,-1600,GY+150,4300,3000,0,P('3A3C66'))
def s_lookdown(c,t,Y,fl):
    """Pogled pravo dolje s velike visine na ulicu (Chuckove patike su u kadru)."""
    c.drawPaint(P('E9D8C0')); c.save(); c.translate(540,800); z=.78+.02*t%.4; c.scale(z,z); c.rotate(3*math.sin(t*1.3))
    for i in range(-16,17): rr(c,-3000,i*95,6000,3,0,P('D3C0A4')); rr(c,i*95,-3000,3,6000,0,P('D3C0A4'))
    rr(c,-3300,-3000,2950,6000,0,P('5B6288')); rr(c,-362,-3000,14,6000,0,P('C7B59C')); [rr(c,-620,i*230,16,130,6,P('FFF3DC',.8)) for i in range(-9,9)]
    rr(c,330,-3000,2900,6000,0,P('B95C57')); rr(c,348,-3000,2900,6000,0,P('D9776B')); [rr(c,210,-330+i*62,150,62,0,P('FF6B4A' if i%2==0 else 'FFF3DC')) for i in range(7)]
    rr(c,-560,-250,150,290,46,P(INK,.2)); rr(c,-572,-262,150,290,46,P('2BB5A8')); rr(c,-556,-190,118,52,16,P('DDF6F2')); rr(c,-556,-52,118,36,12,P('DDF6F2')); rr(c,-556,-130,118,70,14,P('1F948A'))
    for x,y,a,b in((-120,-420,'F2C14E','4A2C4F'),(60,300,'8E5BA6','E6E6F2'),(-230,330,'FFF3DC','F0A04B')): el(c,x+6,y+6,34,34,P(INK,.18)); el(c,x,y,34,34,P(a)); el(c,x,y,20,20,P(b))
    c.restore()
    for d in(-1,1):
        c.save(); c.translate(540+d*120,1260+math.sin(t*5+d)*16); c.rotate(d*9+4*math.sin(t*4+d)); limb(c,(d*14,760),(d*6,330),(0,150),'3B4A8C',150); rr(c,-72,-120,144,290,72,P('FF6B4A')); rr(c,-62,-112,124,270,62,P('FFFFFF')); [limb(c,(-28,-8+i*38),(0,-16+i*38),(28,-8+i*38),'C9CCE0',9) for i in range(3)]; c.restore()
def s_earthview(c,t,Y,fl): s_space(c,t,Y,fl); earth(c,540,900,400,t,14)
SETS={k:dict(f=f,g=g,over=o,about=a) for k,f,g,o,a in (
 ('street',s_street,1,None,'sidewalk beside a 4-floor apartment building with funny neighbours in the windows (granny, cat, man with noodles, kid). Use chuck "rise" here to float up past the floors'),
 ('city',s_city,1,None,'downtown with many buildings'),('park',s_park,1,None,'green park'),('desert',s_desert,1,None,'sand and cactus'),('arctic',s_arctic,1,None,'ice and snow'),
 ('beach',s_beach,1,None,'sand with the sea behind'),('ocean',s_ocean,1,over_ocean,'open sea surface, characters bob waist-deep in the water'),('underwater',s_underwater,0,None,'blue water with fish, no ground'),
 ('deepsea',s_deepsea,1,None,'dark ocean floor with vents'),('space',s_space,0,None,'black sky and stars, no ground'),('orbit',s_orbit,0,None,'floating above the curved Earth'),('moon',s_moon,1,None,'grey Moon surface, Earth in the sky'),
 ('mars',s_mars,1,None,'red rocky planet'),('clouds',s_clouds,0,None,'high in the sky, no ground (falling, flying)'),('gasgiant',s_gasgiant,0,None,'Jupiter/Saturn: coloured gas bands, NO ground, things only fall'),('sun',s_sun,1,None,'surface of the Sun'),
 ('lava',s_lava,1,None,'volcano with lava pools'),('underground',s_underground,0,None,'shaft through the layers of the Earth, no ground'),('room',s_room,1,None,"Chuck's living room"),('bedroom',s_bedroom,1,None,'dark bedroom at night'),
 ('kitchen',s_kitchen,1,None,'kitchen'),('lab',s_lab,1,None,'science lab'),('stadium',s_stadium,1,None,'stadium with a jumping crowd'),('night',s_night,1,None,'city street at night'),
 ('lookdown',s_lookdown,0,None,"straight down at the street from high up, Chuck's own shoes dangling (chuck and dog are drawn automatically, give no chuck/dog/props)"),('earthview',s_earthview,0,None,'the whole Earth seen from space (usually no characters)'))}
# ---- rekviziti: f(c,t) crta oko (0,0), veličina oko 200 px
def tree(c,x,y,t,s=1): rr(c,x-20*s,y-170*s,40*s,175*s,8,P('8C5A3C')); [el(c,x+a*s+4*math.sin(t+a),y+b*s,r*s,r*s,P(k)) for a,b,r,k in((-60,-220,84,'5FA964'),(60,-230,88,'5FA964'),(0,-310,100,'6CBF6B'))]
def fish(c,x,y,s,t,col='FFB84D',flip=False):
    c.save(); c.translate(x,y); c.scale(-s if flip else s,s); w=14*math.sin(t*9); poly(c,[(-80,0),(-150,-55+w),(-150,55+w)],P(shade(col,.8))); el(c,0,0,100,62,P(col)); poly(c,[(-10,-55),(30,-100),(50,-45)],P(shade(col,.8))); el(c,55,-12,17,19,P('FFFFFF')); el(c,60,-11,8,10,P(INK)); c.restore()
def bubbles(c,t,n=18):
    r=random.Random(9)
    for i in range(n): a=r.uniform(7,26); x=r.uniform(0,1080); y=1800-((t*(90+a*3)+r.uniform(0,1900))%1900); el(c,x+12*math.sin(t*2+i),y,a,a,P('FFFFFF',.5,4))
def p_clock(c,t): el(c,0,0,100,100,P(INK)); el(c,0,0,86,86,P('FFF3DC')); [rr(c,78*math.sin(i*math.pi/6)-4,-78*math.cos(i*math.pi/6)-4,8,8,4,P(INK)) for i in range(12)]; limb(c,(0,0),(0,0),(62*math.sin(t*6),-62*math.cos(t*6)),INK,9); limb(c,(0,0),(0,0),(40*math.sin(t*.9),-40*math.cos(t*.9)),'E8503A',12)
def p_thermo(c,t): rr(c,-34,-150,68,230,34,P('FFFFFF')); el(c,0,90,62,62,P('FFFFFF')); el(c,0,90,46,46,P('FF5A45')); h=60+130*ease(t/1.3); rr(c,-16,90-h,32,h,14,P('FF5A45')); [rr(c,24,-110+i*40,26,7,3,P(INK)) for i in range(5)]
def p_cold(c,t): rr(c,-34,-150,68,230,34,P('FFFFFF')); el(c,0,90,62,62,P('FFFFFF')); el(c,0,90,46,46,P('3E8FD0')); h=190-130*ease(t/1.3); rr(c,-16,90-h,32,h,14,P('3E8FD0')); [rr(c,24,-110+i*40,26,7,3,P(INK)) for i in range(5)]
def p_rocket(c,t): [poly(c,[(-34,110),(0,190+40*math.sin(t*30+i)),(34,110)],P(k)) for i,k in enumerate(('FF6B4A','FFD23F'))]; poly(c,[(-60,40),(-110,120),(-50,110)],P('E8503A')); poly(c,[(60,40),(110,120),(50,110)],P('E8503A')); rr(c,-60,-120,120,240,56,P('FFF3DC')); poly(c,[(-54,-90),(0,-200),(54,-90)],P('FF6B4A')); el(c,0,-30,32,32,P(INK)); el(c,0,-30,23,23,P('8FD8E8'))
def p_ufo(c,t): el(c,0,-34,74,64,P('BFE6F5',.8)); el(c,0,10,150,44,P('8E9CC9')); [el(c,x,18,12,12,P('FFD23F' if int(t*5+i)%2 else 'FF6B4A')) for i,x in enumerate((-95,-32,32,95))]
def p_bird(c,t): w=60*math.sin(t*14); el(c,0,0,62,42,P('3E8FD0')); el(c,52,-26,32,30,P('3E8FD0')); poly(c,[(80,-30),(112,-18),(80,-10)],P('FFB84D')); el(c,60,-32,8,9,P('FFFFFF')); el(c,62,-32,4,5,P(INK)); poly(c,[(-26,-8),(30,-8),(-10,-70-w)],P('2F74B0'))
def p_whale(c,t): el(c,0,0,230,110,P('4A6FA8')); el(c,20,46,180,58,P('CFE3F0')); poly(c,[(-200,-10),(-320,-90+20*math.sin(t*3)),(-290,20)],P('4A6FA8')); el(c,140,-16,14,16,P('FFFFFF')); el(c,143,-15,7,9,P(INK)); curve(c,(120,50),(170,62),(214,24),P(INK,1,7))
def p_shark(c,t): el(c,0,0,200,66,P('7F8DA3')); el(c,20,26,160,34,P('E6E6F2')); poly(c,[(-20,-55),(20,-140),(60,-50)],P('7F8DA3')); poly(c,[(-180,0),(-270,-80+20*math.sin(t*7)),(-250,60)],P('7F8DA3')); el(c,120,-18,12,13,P('FFFFFF')); el(c,122,-17,6,8,P(INK)); [poly(c,[(110+i*18,22),(119+i*18,40),(128+i*18,20)],P('FFFFFF')) for i in range(4)]
def p_cow(c,t): [rr(c,x,30,22,80,8,P('FFF3DC')) for x in(-90,-50,40,80)]; rr(c,-115,-60,230,120,54,P('FFFFFF')); el(c,-40,-20,38,30,P(INK)); el(c,50,10,30,24,P(INK)); el(c,0,58,26,18,P('FF8A80')); rr(c,95,-110,92,86,34,P('FFFFFF')); rr(c,120,-62,80,42,20,P('FFB8A8')); eyes(c,140,-84,.45,.5,0); limb(c,(-115,-30),(-150,0),(-140,50+10*math.sin(t*4)),'FFFFFF',10)
def p_meteor(c,t): [poly(c,[(20,-60),(210+30*math.sin(t*20+i),-210+i*26),(64,20)],P(k,.9)) for i,k in enumerate(('FF6B4A','FFB84D','FFD23F'))]; el(c,0,0,90,84,P('7A5A58')); [el(c,x,y,r,r*.85,P('5F4446')) for x,y,r in((-30,-20,20),(30,25,26),(20,-40,13))]
def p_house(c,t): rr(c,-120,-90,240,200,8,P('FFE9CC')); poly(c,[(-150,-80),(0,-210),(150,-80)],P('E8503A')); rr(c,-30,10,64,100,6,P('3B4A8C')); rr(c,-96,-50,54,54,6,P('7FD6D0')); rr(c,52,-50,54,54,6,P('7FD6D0'))
def p_phone(c,t): rr(c,-58,-110,116,220,22,P(INK)); rr(c,-48,-92,96,176,10,P('7FD6D0')); rr(c,-34,-70,68,16,8,P('FFFFFF')); rr(c,-34,-44,46,16,8,P('FFFFFF')); el(c,0,40,24,24,P('FF6B4A'))
def p_bolt(c,t): poly(c,[(10,-170),(-70,20),(-10,10),(-30,170),(80,-40),(16,-30),(60,-170)],P('FFD23F',1 if int(t*12)%3 else .35))
def p_fire(c,t): [poly(c,[(-90*s,90),(-60*s+10*math.sin(t*13+i),-20*s),(0+18*math.sin(t*11+i),-150*s-20*math.sin(t*17+i)),(62*s,-20*s),(90*s,90)],P(k)) for i,(s,k) in enumerate(((1,'FF6B4A'),(.68,'FFB84D'),(.38,'FFF0B0')))]
def p_ice(c,t): rr(c,-130,-130,260,260,26,P('BFE6F5',.75)); poly(c,[(-90,-100),(-20,-100),(-90,20)],P('FFFFFF',.7)); rr(c,-130,-130,260,260,26,P('FFFFFF',.9,8))
def p_wave(c,t):
    q=skia.Path(); q.moveTo(-420,420); q.cubicTo(-300,-200,40,-420,260,-200); q.cubicTo(120,-240,60,-60,190,420); q.close(); c.drawPath(q,P('3E8FD0')); q=skia.Path(); q.moveTo(-250,420); q.cubicTo(-160,-60,20,-260,200,-215); q.cubicTo(60,-200,10,0,60,420); q.close(); c.drawPath(q,P('7FC8F0')); [el(c,250+22*math.sin(t*5+i)-i*26,-200+i*9,30,26,P('FFFFFF')) for i in range(6)]
def p_bus(c,t): rr(c,-210,-130,420,210,34,P('FFD23F')); [rr(c,-184+i*96,-104,78,74,12,P('DDF6F2')) for i in range(4)]; rr(c,-210,10,420,16,0,P(INK)); [(el(c,x,84,42,42,P(INK)),el(c,x,84,18,18,P('C9CCE0'))) for x in(-120,120)]
def p_plane(c,t): rr(c,-210,-42,420,84,42,P('FFFFFF')); poly(c,[(-30,10),(60,10),(-60,130),(-110,130)],P('C9CCE0')); poly(c,[(-200,-20),(-150,-20),(-190,-120),(-230,-120)],P('FF6B4A')); [el(c,-90+i*44,-10,11,13,P('3B4A8C')) for i in range(6)]; rr(c,160,-22,40,24,10,P('8FD8E8'))
def p_satellite(c,t): [rr(c,x,-36,130,72,6,P('3E6FC0')) for x in(-190,60)]; rr(c,-50,-60,100,120,14,P('E6E6F2')); limb(c,(0,-60),(0,-80),(0,-110),INK,8); el(c,0,-116,16,16,P('FF6B4A' if int(t*3)%2 else 'FFD23F'))
def p_pizza(c,t): poly(c,[(-110,-80),(110,-80),(0,140)],P('FFD27A')); rr(c,-125,-110,250,46,23,P('C98A5B')); [el(c,x,y,20,20,P('E8503A')) for x,y in((-46,-36),(40,-30),(0,30))]
def p_icecream(c,t): poly(c,[(-56,0),(56,0),(0,160)],P('E0A460')); el(c,-36,-22,50,50,P('FF8A80')); el(c,36,-22,50,50,P('FFF3DC')); el(c,0,-76,54,54,P('7FD6D0')); el(c,10,40+((t*90)%150),12,18,P('FF8A80'))
def p_weight(c,t): poly(c,[(-90,90),(90,90),(62,-60),(-62,-60)],P('3A3C5C')); curve(c,(-34,-60),(0,-140),(34,-60),P('3A3C5C',1,22)); text(c,'1 TON',0,20,44,'FFFFFF')
def p_scale(c,t): rr(c,-130,20,260,56,20,P('E6E6F2')); el(c,0,20,86,70,P('E6E6F2')); el(c,0,12,64,52,P('FFFFFF')); a=-1.1+2.2*ease(t/.9)+.08*math.sin(t*25); limb(c,(0,30),(0,30),(50*math.sin(a),30-50*math.cos(a)),'E8503A',8)
def p_balloon(c,t): curve(c,(0,90),(14*math.sin(t*3),150),(0,220),P(INK,1,5)); el(c,0,0,76,92,P('FF6B4A')); el(c,-26,-36,16,24,P('FFFFFF',.5)); poly(c,[(-14,104),(14,104),(0,86)],P('E8503A'))
def p_tv(c,t): rr(c,-160,-120,320,220,22,P(INK)); rr(c,-140,-100,280,180,12,P('7FD6D0')); rr(c,-40,100,80,24,0,P(INK)); [rr(c,-140+i*40,-100,40,180,0,P(k)) for i,k in enumerate(('FF6B4A','FFD23F','7CC47A','2BB5A8','3E8FD0','8E5BA6','FF8A80'))]
def p_umbrella(c,t): q=skia.Path(); q.moveTo(-150,0); q.cubicTo(-140,-170,140,-170,150,0); q.close(); c.drawPath(q,P('8E5BA6')); [el(c,-100+i*100,0,50,16,P('7A4A94')) for i in range(3)]; rr(c,-6,-10,12,200,6,P(INK))
def p_hole(c,t): el(c,0,0,190,48,P('2B1A26')); el(c,0,8,160,34,P('14090F'))
def p_blackhole(c,t):
    for i,k in enumerate(('8E5BA6','FF6B4A','FFB84D','FFF0B0')): c.save(); c.rotate(-16); el(c,0,0,(250-i*30)*(1+.02*math.sin(t*4+i)),(92-i*12),P(k)); c.restore()
    el(c,0,0,118,118,P('07071A')); el(c,0,0,118,118,P('FFF0B0',.9,7))
def p_magnet(c,t): curve(c,(-64,90),(-64,-130),(0,-130),P('E8503A',1,54)); curve(c,(0,-130),(64,-130),(64,90),P('E8503A',1,54)); [rr(c,x-27,60,54,46,0,P('E6E6F2')) for x in(-64,64)]
def p_pigeon(c,t): el(c,0,0,58,46,P('9EA3C0')); el(c,42,-46,26,26,P('7F8DA3')); poly(c,[(64,-50),(88,-42),(64,-36)],P('FFB84D')); el(c,48,-50,7,8,P('FFFFFF')); el(c,50,-50,4,5,P(INK)); poly(c,[(-46,-6),(-100,-22),(-96,16)],P('7F8DA3')); [limb(c,(x,40),(x,54),(x+6,64),'FFB84D',7) for x in(-10,14)]
def p_crowd(c,t):
    for i,x in enumerate((-230,-115,0,115,230)): b=-16*abs(math.sin(t*6+i)); rr(c,x-52,-10+b,104,170,40,P(('2BB5A8','8E5BA6','FFD23F','3B4A8C','FF8A80')[i])); rr(c,x-46,-110+b,92,104,42,P(('F6B98C','A9714B','F3C9A5','E9A273','F6B98C')[i])); rr(c,x-48,-122+b,96,36,18,P((INK,'4A2C4F','F2C14E','E6E6F2','8C5A3C')[i])); eyes(c,x,-60+b,.55,0,-.3)
def p_sofa(c,t): rr(c,-210,-120,420,180,44,P('8E5BA6')); rr(c,-230,-40,80,140,34,P('7A4A94')); rr(c,150,-40,80,140,34,P('7A4A94')); rr(c,-160,-10,320,90,26,P('A273BA'))
def p_lamp(c,t): rr(c,-9,-330,18,430,8,P(INK)); rr(c,-44,90,88,20,8,P(INK)); el(c,0,-340,44,44,P('FFD27A')); el(c,0,-340,80,80,P('FFD27A',.3))
def p_cup(c,t): c.save(); c.scale(1.7,1.7); cup(c,0,0,0); c.restore()
def p_button(c,t): rr(c,-110,20,220,70,20,P('3A3C5C')); el(c,0,18,82,30,P('B83A2A')); rr(c,-82,-20,164,38,0,P('B83A2A')); el(c,0,-20,82,30,P('FF5A45'))
def p_arrow(c,t): b=14*math.sin(t*8); poly(c,[(-34,-120+b),(34,-120+b),(34,20+b),(86,20+b),(0,130+b),(-86,20+b),(-34,20+b)],P('FF5A45')); poly(c,[(-34,-120+b),(34,-120+b),(34,20+b),(86,20+b),(0,130+b),(-86,20+b),(-34,20+b)],P('FFFFFF',1,10))
PROPS={n:f for n,f in list(globals().items()) if n.startswith('p_')}; PROPS={n[2:]:f for n,f in PROPS.items()}
PROPS.update(tree=lambda c,t:tree(c,0,110,t),car=lambda c,t:car(c,0,100,0,0),fish=lambda c,t:fish(c,0,0,1.1,t),earth=lambda c,t:earth(c,0,0,150,t),moon=lambda c,t:moon(c,0,0,140),sun=lambda c,t:sun(c,0,0,130,t),cloud=lambda c,t:cloud(c,0,0,1.5),sign=lambda c,t:(c.save(),c.scale(.7,.7),sign(c,-270,-180),c.restore()))
COL=dict(red='E8503A',orange='FF6B4A',yellow='FFD23F',green='58AC62',teal='2BB5A8',blue='3E8FD0',navy='22264B',purple='8E5BA6',pink='FF8A80',brown='8C5A3C',white='FFFFFF',cream='FFF3DC',grey='9EA3C0',dark='3A3C5C',sky='8FD8E8',sand='F2CC8F')
def custom(shapes):
    """Rekvizit koji je smislio AI: lista jednostavnih oblika u kvadratu -100..100."""
    def f(c,t):
        for s in shapes:
            k,p=s['s'],P(COL[s['c']]); v=s['v']
            if k=='ellipse': el(c,*v[:4],p)
            elif k=='rect': rr(c,v[0],v[1],v[2],v[3],v[4] if len(v)>4 else 10,p)
            elif k=='poly': poly(c,list(zip(v[::2],v[1::2])),p)
            elif k=='line': limb(c,tuple(v[:2]),((v[0]+v[2])/2,(v[1]+v[3])/2),tuple(v[2:4]),COL[s['c']],v[4] if len(v)>4 else 10)
            elif k=='eyes': eyes(c,v[0],v[1],v[2],0,0,1,1 if t%2.7<.12 else 0)
    return f
# ---- vrijeme i atmosfera preko kadra (ekranske koordinate)
def weather(c,w,t):
    r=random.Random(7)
    if w=='rain': [limb(c,(x,y),(x-7,y+30),(x-14,y+60),'BFE6F5',6) for x,y in((r.uniform(0,1150),(r.uniform(0,2000)+t*2100)%2000-60) for _ in range(70))]
    elif w=='snow': [el(c,x+24*math.sin(t*2+x),y,9,9,P('FFFFFF',.9)) for x,y in((r.uniform(0,1080),(r.uniform(0,2000)+t*240)%2000-40) for _ in range(70))]
    elif w=='wind': [rr(c,x,y,a,7,3,P('FFFFFF',.6)) for x,y,a in(((r.uniform(0,1600)+t*2300)%1700-400,r.uniform(200,1450),r.uniform(120,330)) for _ in range(18))]
    elif w=='speed_up': [rr(c,x,y,8,a,4,P('FFFFFF',.55)) for x,y,a in((r.uniform(0,1080),(r.uniform(0,2400)+t*3000)%2400-400,r.uniform(140,360)) for _ in range(18))]
    elif w=='ash': [el(c,x+30*math.sin(t+x),y,8,6,P('3A3C5C',.7)) for x,y in((r.uniform(0,1080),(r.uniform(0,2000)+t*160)%2000-40) for _ in range(60))]
    elif w=='meteors': [(limb(c,(x+90,y-180),(x+45,y-90),(x,y),'FFB84D',16),el(c,x,y,20,20,P('7A5A58'))) for x,y in((r.uniform(0,1300)-(t*900+k*300)%2200*.45,(t*900+k*300)%2200-200) for k in range(8))]
    elif w=='bubbles': bubbles(c,t,22)
    elif w=='heat': c.drawPaint(P('FF6B4A',.14+.05*math.sin(t*6)))
    elif w=='dark': c.drawPaint(P('0B0D2A',.55))
    elif w=='freeze': c.drawPaint(P('BFE6F5',.25))
    elif w=='alarm': c.drawPaint(P('FF2A2A',.22*(math.sin(t*9)>0)))
WEATHER=('none','rain','snow','wind','speed_up','ash','meteors','bubbles','heat','dark','freeze','alarm')
