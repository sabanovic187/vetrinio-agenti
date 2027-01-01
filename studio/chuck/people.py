"""Stanari u prozorima zgrade."""
from draw import *
GY,FL=1400,520
def neighbour(c,n,t,eye,fl,happy=0):
    """Window on floor n. eye=world y the neighbour looks at, fl=0..1 weightless."""
    cy=GY-n*FL-270; x=640; m=x+160
    rr(c,x-16,cy-166,352,332,18,P('FFE9CC')); rr(c,x,cy-150,320,300,10,P(['','FFD27A','7FD6D0','FFB59E','FFD27A'][n]))
    c.save(); c.clipRect(skia.Rect.MakeXYWH(x,cy-150,320,300),True)
    ly=cl((eye-cy)/300,-1,1); bob=(-26+10*math.sin(t*2+n))*fl; bl=1 if (t+n*.9)%3.1<.12 else 0
    if n==1:
        rr(c,m-80,cy+70+bob,160,160,60,P('8E5BA6')); el(c,m,cy+10+bob,70,70,P('F3C9A5')); el(c,m,cy-66+bob,40,32,P('E6E6F2')); rr(c,m-74,cy-50+bob,148,34,17,P('E6E6F2'))
        eyes(c,m,cy+10+bob,.8,-1,ly,1.1,bl); el(c,m,cy+50+bob,9,11,P('7A2333'))
        for i in range(4): blob(c,m+95+10*math.sin(t+i),cy+60-45*i*fl+bob,9-i,t,i,'7FB8F0')
    elif n==2:
        c.save();c.translate(m,cy+bob);c.rotate((160+14*math.sin(t*1.6))*fl); el(c,0,70,62,76,P('F0A04B'))
        for d in(-1,1): poly(c,[(d*62,-50),(d*52,-112),(d*10,-72)],P('F0A04B'))
        el(c,0,-28,70,58,P('F0A04B')); eyes(c,0,-32,.85,0 if fl>.3 else -1,0 if fl>.3 else ly,1.15,bl); el(c,0,2,8,6,P('7A2333'))
        for d in(-1,1):
            for i in(0,2): limb(c,(d*24,6),(d*60,2),(d*92,-6+8*i),'FFF3DC',4)
        c.restore()
    elif n==3:
        rr(c,m-85,cy+72+bob,170,180,60,P('3B4A8C')); rr(c,m-68,cy-60+bob,136,140,60,P('A9714B')); rr(c,m-70,cy-76+bob,140,44,22,P(INK)); eyes(c,m,cy+2+bob,.85,-1,ly,1.1,bl); rr(c,m-30,cy+40+bob,60,14,7,P(INK))
        for i in range(3): curve(c,(m+92+i*17,cy+88+bob),(m+80+i*17+14*math.sin(t*3+i),cy+40+bob),(m+96+i*17,cy+50-55*fl+bob),P('FFF3DC',1,8))
        poly(c,[(m+78,cy+84+bob),(m+150,cy+84+bob),(m+134,cy+128+bob),(m+94,cy+128+bob)],P('E8503A'))
    elif n==4:
        rr(c,m-70,cy+80,140,160,50,P('8E5BA6')); rr(c,m-72,cy-54,144,142,66,P('F6B98C')); rr(c,m-74,cy-72,148,50,25,P('F2C14E')); eyes(c,m,cy+14,.9,-1,ly,1.15,bl)
        limb(c,(m-18,cy+56),(m,cy+70),(m+18,cy+56),'7A2333',6)
        wv=math.sin(t*12)*14; limb(c,(m+62,cy+130),(m+112,cy+90),(m+108+wv,cy+20),'8E5BA6',26); el(c,m+110+wv,cy+6,17,17,P('F6B98C'))
    c.restore(); rr(c,x+156,cy-150,8,40,0,P('FFE9CC')); rr(c,x-34,cy+156,388,26,10,P('FFF3DC')); rr(c,x-34,cy+182,388,12,6,P(INK,.18))
