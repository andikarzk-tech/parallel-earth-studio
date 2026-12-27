"""Doni: tokoh 2D Deutscheasy, digambar dengan kode (cairo). Satuan: 1 = setengah tinggi kepala; titik nol = lantai di antara kaki."""
import math
import cairocffi as cairo

def rgb(h): return tuple(int(h[i:i+2],16)/255 for i in(0,2,4))
GARIS=rgb('3a2420');KULIT=rgb('d99a6c');KULIT_G=rgb('c4825a');RAMBUT=rgb('231a1e');RAMBUT_T=rgb('41323a')
KAOS=rgb('eeb02c');KAOS_G=rgb('d6951a');CELANA=rgb('8d9299');CELANA_G=rgb('747981');SANDAL=rgb('26262b')
IRIS=rgb('5b3419');PIPI=rgb('ee7f6b');BIBIR=rgb('8f3b36');LIDAH=rgb('e2726c');PUTIH=(1,1,1)
LW=.045

# target tangan (dari tengah bahu: x keluar, y ke bawah), bentuk tangan, miring kepala, condong badan, arah siku
# (kiri layar), (kanan layar)
POSE={
 'santai':  dict(l=(1.25,1.95,'rileks'),r=(1.25,1.95,'rileks'),tilt=.02,lean=0),
 'jelas':   dict(l=(1.2,1.9,'rileks'),r=(1.75,.45,'buka'),tilt=.05,lean=.02),
 'jelas2':  dict(l=(1.75,.5,'buka'),r=(1.75,.5,'buka'),tilt=-.03,lean=0),
 'tunjuk':  dict(l=(1.2,1.9,'rileks'),r=(1.8,-1.3,'tunjuk'),tilt=.06,lean=.02),
 'bingung': dict(l=(1.2,1.95,'rileks'),r=(.98,-1.5,'garuk'),tilt=-.13,lean=-.02),
 'mikir':   dict(l=(.0,1.15,'kepal'),r=(.28,.02,'dagu'),tilt=-.09,lean=0),
 'aha':     dict(l=(1.2,1.9,'rileks'),r=(1.62,-1.0,'tunjuk'),tilt=.09,lean=.03),
 'jempol':  dict(l=(1.15,1.95,'rileks'),r=(1.45,.05,'jempol'),tilt=.07,lean=.02),
 'jempol2': dict(l=(1.45,.05,'jempol'),r=(1.45,.05,'jempol'),tilt=.03,lean=0),
 'lambai':  dict(l=(1.2,1.95,'rileks'),r=(1.75,-1.25,'buka'),tilt=.08,lean=.02),
 'kaget':   dict(l=(1.25,-.75,'buka'),r=(1.25,-.75,'buka'),tilt=0,lean=-.03),
 'pinggang':dict(l=(1.0,1.55,'kepal'),r=(1.0,1.55,'kepal'),tilt=.05,lean=0),
 'dengar':  dict(l=(1.2,1.95,'rileks'),r=(1.3,-1.15,'telinga'),tilt=.15,lean=.05),
 'semangat':dict(l=(1.0,1.55,'kepal'),r=(1.35,-1.05,'kepal'),tilt=.05,lean=0),
 'salah':   dict(l=(1.2,-.1,'buka'),r=(1.2,-.1,'buka'),tilt=-.05,lean=-.02),
}
# alis naik, alis miring (+ = sedih/khawatir), bukaan mata, lirik x, lirik y, senyum (-1..1)
MUKA={
 'senang': (.10,.00,1.0,0,0,.9),'biasa':(.0,.0,1.0,0,0,.45),'bingung':(.10,.30,1.0,.5,-.5,-.35),'kaget':(.34,.08,1.28,0,0,-.1),
 'mikir': (.08,-.12,.82,.6,-.6,-.1),'yakin':(.05,-.12,.9,0,0,.8),'malu':(.12,.34,.9,-.4,.2,.25),'semangat':(.22,.0,1.12,0,0,1.0),
 'serius':(-.04,-.16,.92,0,0,.1),
}
MUKA_POSE={'santai':'senang','jelas':'senang','jelas2':'biasa','tunjuk':'yakin','bingung':'bingung','mikir':'mikir','aha':'semangat','jempol':'senang',
 'jempol2':'semangat','lambai':'semangat','kaget':'kaget','pinggang':'yakin','dengar':'senang','semangat':'semangat','salah':'serius'}

def halus(x): x=max(0,min(1,x));return x*x*(3-2*x)
def pegas(x):
    if x<=0:return 0
    if x>=1:return 1
    return 1-math.exp(-6.2*x)*math.cos(7.5*x)*(1-x)
def isi(c,k,lw=LW,g=GARIS):
    c.set_source_rgb(*k)
    if lw: c.fill_preserve();c.set_source_rgb(*g);c.set_line_width(lw);c.stroke()
    else: c.fill()
def oval(c,x,y,a,b,r=0):
    c.save();c.translate(x,y);c.rotate(r);c.scale(a,b);c.new_sub_path();c.arc(0,0,1,0,2*math.pi);c.restore()
def garis(c,p,w,k):
    c.set_line_cap(cairo.LINE_CAP_ROUND);c.set_line_join(cairo.LINE_JOIN_ROUND);c.set_source_rgb(*k);c.set_line_width(w);c.move_to(*p[0])
    for q in p[1:]: c.line_to(*q)
    c.stroke()
def halusan(c,P,tutup=True):
    """kurva Catmull-Rom lewat titik-titik P"""
    n=len(P);c.move_to(*P[0])
    for i in range(n if tutup else n-1):
        a,b,d,e=P[(i-1)%n],P[i],P[(i+1)%n],P[(i+2)%n]
        if not tutup:
            if i==0:a=b
            if i==n-2:e=d
        c.curve_to(b[0]+(d[0]-a[0])/6,b[1]+(d[1]-a[1])/6,d[0]-(e[0]-b[0])/6,d[1]-(e[1]-b[1])/6,*d)
    if tutup:c.close_path()

def tangan(c,x,y,sudut,bentuk,sisi):
    """sudut = arah lengan bawah; tangan digambar menghadap +x lalu diputar"""
    c.save();c.translate(x,y);c.rotate(sudut);c.scale(1,sisi)
    def jari(p,w=.17):
        garis(c,p,w+2*LW,GARIS)
    def jari2(p,w=.17): garis(c,p,w,KULIT)
    if bentuk in('buka','telinga'):
        J=[[(.2,-.13),(.5,-.27)],[(.24,-.04),(.6,-.09)],[(.24,.06),(.59,.09)],[(.2,.14),(.5,.25)]];T=[[(.05,-.16),(.16,-.4)]]
    elif bentuk in('tunjuk','garuk'):
        J=[[(.2,-.1),(.66,-.14)]];T=[[(.05,.12),(.24,.2)]]
    elif bentuk=='jempol': J=[];T=[]
    elif bentuk=='rileks': J=[[(.2,-.09),(.42,-.07)],[(.2,.0),(.45,.03)],[(.2,.09),(.4,.12)]];T=[[(.06,-.14),(.24,-.24)]]
    elif bentuk=='dagu': J=[];T=[]
    else: J=[];T=[]
    if bentuk=='jempol':
        # ibu jari selalu tegak ke atas layar
        c.save();c.scale(1,sisi);c.rotate(-sudut);jari([(0,-.06),(0,-.46)],.2);c.restore()
    for p in J+T: jari(p)
    oval(c,.14,0,.25,.215);isi(c,KULIT)
    for p in J+T: jari2(p)
    if bentuk=='jempol':
        c.save();c.scale(1,sisi);c.rotate(-sudut);jari2([(0,-.06),(0,-.46)],.2);c.restore()
    if bentuk in('kepal','jempol','tunjuk','garuk','dagu'):
        c.set_source_rgb(*KULIT_G);c.set_line_width(.035);c.set_line_cap(cairo.LINE_CAP_ROUND)
        for k in(-.07,.03,.12): c.move_to(.24,k);c.line_to(.35,k)
        c.stroke()
    c.restore()

def lengan(c,sx,sy,tx,ty,sisi,bentuk,depan=True):
    A,B=1.02,1.0;dx,dy=tx-sx,ty-sy;d=max(.35,min(A+B-.02,math.hypot(dx,dy)));u=math.atan2(dy,dx)
    k=math.acos(max(-1,min(1,(A*A+d*d-B*B)/(2*A*d))))
    # siku mengarah keluar/bawah
    c1=(sx+A*math.cos(u+k),sy+A*math.sin(u+k));c2=(sx+A*math.cos(u-k),sy+A*math.sin(u-k))
    nilai=lambda p:p[0]*sisi*1.0+p[1]*.55
    ex,ey=max((c1,c2),key=nilai);hx,hy=sx+d*math.cos(u),sy+d*math.sin(u);w=.34
    pts=[(sx,sy),(ex,ey),(hx,hy)]
    garis(c,pts,w+2*LW,GARIS)
    a=math.atan2(hy-ey,hx-ex);tangan(c,hx,hy,a,bentuk,-1 if sisi>0 else 1)
    garis(c,pts,w,KULIT)
    # lengan kaos
    f=.62;mx,my=sx+(ex-sx)*f,sy+(ey-sy)*f;L=math.atan2(ey-sy,ex-sx);nx,ny=-math.sin(L),math.cos(L)
    c.move_to(sx+nx*.29,sy+ny*.29);c.line_to(mx+nx*.33,my+ny*.33);c.line_to(mx-nx*.33,my-ny*.33);c.line_to(sx-nx*.29,sy-ny*.29)
    c.close_path();c.set_line_join(cairo.LINE_JOIN_ROUND);isi(c,KAOS)
    oval(c,sx,sy,.285,.285);isi(c,KAOS,0)
    c.set_source_rgb(*KAOS_G);c.set_line_width(.035);g=.55;px,py=sx+(ex-sx)*g,sy+(ey-sy)*g;c.move_to(px+nx*.29,py+ny*.29);c.line_to(px-nx*.29,py-ny*.29);c.stroke()

def mulut(c,buka,bentuk,senyum):
    """buka 0..1; bentuk A E O U M"""
    if buka<.06:
        s=senyum;c.set_source_rgb(*BIBIR);c.set_line_width(.055);c.set_line_cap(cairo.LINE_CAP_ROUND)
        if s>.7:
            c.move_to(-.3,-.03);c.curve_to(-.17,.3*s,.17,.3*s,.3,-.03);c.close_path();jalur=c.copy_path();c.save();c.clip();c.set_source_rgb(*rgb('6b2424'));c.paint();c.set_source_rgb(1,1,1);c.rectangle(-.3,-.05,.6,.13);c.fill();c.restore();c.new_path();c.append_path(jalur)
            c.set_source_rgb(*GARIS);c.set_line_width(.04);c.set_line_join(cairo.LINE_JOIN_ROUND);c.stroke()
        else: c.move_to(-.2,-.02*s);c.curve_to(-.08,.17*s,.08,.17*s,.2,-.02*s);c.stroke()
        return
    a,b={'A':(.25,.25),'E':(.29,.15),'O':(.17,.23),'U':(.12,.15),'M':(.2,.03)}[bentuk];b=max(.03,b*buka**.7);a*=1+.06*senyum;up=.03 if senyum>0 else 0
    c.move_to(-a,-up);c.curve_to(-a*.8,-b*.55-up,a*.8,-b*.55-up,a,-up);c.curve_to(a*.95,b*1.35,-a*.95,b*1.35,-a,-up);c.close_path()
    jalur=c.copy_path();c.save();c.clip();c.set_source_rgb(*rgb('6b2424'));c.paint()
    if bentuk in 'AE' and b>.06: c.set_source_rgb(1,1,1);c.rectangle(-a,-b-.05,2*a,b*.75+.05);c.fill()
    oval(c,0,b*1.15,a*.7,b*.55);c.set_source_rgb(*LIDAH);c.fill();c.restore()
    c.new_path();c.append_path(jalur);c.set_source_rgb(*GARIS);c.set_line_width(.04);c.stroke()

def kepala(c,m,buka,bentuk,kedip,t,lag):
    al,mi,mt,lx,ly,se=m
    # rambut belakang
    halusan(c,[(-.98,-.1),(-1.02,-.55),(-.72,-1.0),(0,-1.12),(.72,-1.0),(1.02,-.55),(.98,-.1),(.8,.2),(-.8,.2)]);isi(c,RAMBUT)
    for s in(-1,1):
        oval(c,s*.93,.1,.16,.235,s*.12);isi(c,KULIT);c.set_source_rgb(*KULIT_G);c.set_line_width(.04);c.arc(s*.94,.1,.085,-1.2+(math.pi if s<0 else 0),1.2+(math.pi if s<0 else 0));c.stroke()
    W=[(-.88,-.35),(-.89,.1),(-.8,.5),(-.5,.86),(0,.98),(.5,.86),(.8,.5),(.89,.1),(.88,-.35),(.6,-.85),(0,-.98),(-.6,-.85)]
    halusan(c,W);isi(c,KULIT)
    # brewok tipis
    c.save();halusan(c,W);c.clip();halusan(c,[(-1,.22),(-.72,.36),(-.42,.42),(-.2,.33),(0,.3),(.2,.33),(.42,.42),(.72,.36),(1,.22),(1,1.2),(-1,1.2)]);c.set_source_rgba(*RAMBUT,.17);c.fill()
    c.set_source_rgba(*RAMBUT,.42);c.set_line_width(.028);c.set_line_cap(cairo.LINE_CAP_ROUND)
    for i in range(44):
        a=.35+2.44*((i*.618)%1);q=.8+.14*((i*.377)%1);x,y=.86*q*math.cos(a),.98*q*math.sin(a)
        if y>.42: c.move_to(x,y);c.line_to(x*1.01,y+.035)
    c.stroke();c.restore()
    dx,dy=lx*.05,ly*.03
    for s in(-1,1):  # pipi
        oval(c,s*.58+dx,.34+dy,.17,.115);c.set_source_rgba(*PIPI,.5);c.fill()
    for s in(-1,1):  # mata
        x,y=s*.36+dx,.02+dy;a,b=.195,.235*mt*(1-kedip)
        if b<.045:
            c.set_source_rgb(*GARIS);c.set_line_width(.06);c.set_line_cap(cairo.LINE_CAP_ROUND);c.move_to(x-.17,y+.02);c.curve_to(x-.08,y+.1,x+.08,y+.1,x+.17,y+.02);c.stroke();continue
        c.save();oval(c,x,y,a,b);c.clip();c.set_source_rgb(1,1,1);c.paint()
        ix,iy=x+lx*.075,y+ly*.08;oval(c,ix,iy,.125,.135);c.set_source_rgb(*IRIS);c.fill();oval(c,ix,iy,.065,.07);c.set_source_rgb(.07,.04,.04);c.fill();oval(c,ix-.045,iy-.055,.036,.036);c.set_source_rgb(1,1,1);c.fill();c.restore()
        c.new_path();c.set_source_rgb(*GARIS);c.set_line_width(.035);oval(c,x,y,a,b);c.stroke();c.set_line_width(.07);c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.save();c.translate(x,y);c.scale(a,b);c.arc(0,0,1,math.pi*1.1,math.pi*1.9);c.restore();c.stroke()
        # alis
        by=y-.37-al*.55;c.set_source_rgb(*RAMBUT);c.set_line_width(.105);c.move_to(x-s*.17,by-mi*.32);c.curve_to(x-s*.05,by-.07-mi*.12,x+s*.08,by-.06+mi*.1,x+s*.2,by+.03+mi*.22);c.stroke()
    c.set_source_rgb(*rgb('a8633f'));c.set_line_width(.06);c.set_line_cap(cairo.LINE_CAP_ROUND);c.move_to(-.1+dx*1.5,.24+dy);c.curve_to(-.07+dx*1.5,.35+dy,.08+dx*1.5,.35+dy,.11+dx*1.5,.23+dy);c.stroke()
    c.save();c.translate(dx*1.2,.6+dy);mulut(c,buka,bentuk,se);c.restore()
    # poni jabrik berantakan
    q=lag
    P=[(-.93,-.18),(-1.12,-.5),(-.98,-.52),(-1.2,-.92),(-.9,-.86),(-.98,-1.3),(-.62,-1.08),(-.52,-1.52),(-.25,-1.16),(.02,-1.6),(.2,-1.17),(.55,-1.5),(.58,-1.08),(1.0,-1.28),(.9,-.86),(1.2,-.86),(.98,-.52),(1.12,-.46),(.93,-.18),(.8,-.5),(.66,-.38),(.52,-.68),(.3,-.42),(.12,-.7),(-.1,-.44),(-.26,-.72),(-.46,-.42),(-.58,-.68),(-.76,-.4),(-.82,-.52)]
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    for i,(x,y) in enumerate(P):
        if y<-1.0: x+=q*(-y-.9)*.5
        (c.line_to if i else c.move_to)(x,y)
    c.close_path();isi(c,RAMBUT,.06,RAMBUT)
    c.set_source_rgb(*RAMBUT_T);c.set_line_width(.05);c.set_line_cap(cairo.LINE_CAP_ROUND)
    for x0,y0,x1,y1 in((-.5,-.95,-.42,-1.22),(.02,-1.0,.02,-1.28),(.45,-.95,.5,-1.2),(-.8,-.75,-.92,-.92),(.76,-.72,.9,-.84)): c.move_to(x0,y0);c.line_to(x1+q*.12,y1)
    c.stroke()

def campur(a,b,k): return a+(b-a)*k
def gambar(c,pose,sebelum,umur,t,buka=0,bentuk='A',muka=None,muka_sebelum=None,bicara=0):
    """pose sekarang & sebelumnya, umur = detik sejak ganti pose, t = waktu global"""
    k=pegas(umur/.55);p,q=POSE[pose],POSE[sebelum];n=halus(umur/.22)
    m=[campur(a,b,n) for a,b in zip(MUKA[muka_sebelum or MUKA_POSE[sebelum]],MUKA[muka or MUKA_POSE[pose]])]
    if muka in(None,) and pose=='bingung': m[3]=.5*math.sin(t*1.6)
    nap=math.sin(t*2.1);ang=.012*nap+bicara*.022*math.sin(t*7.3);tilt=campur(q['tilt'],p['tilt'],k)+ang;lean=campur(q['lean'],p['lean'],k)+.008*math.sin(t*1.3)
    lompat=0
    if pose in('kaget','semangat','jempol2') and umur<.4: lompat=.32*math.sin(math.pi*umur/.4)
    c.save()
    oval(c,0,.02,1.35-lompat*.6,.13);c.set_source_rgba(.35,.2,.05,.16);c.fill();c.translate(0,-lompat)
    # kaki
    for s in(-1,1):
        x=s*.46;garis(c,[(x*.9,-2.3),(x*1.05,-.22)],.36+2*LW,GARIS);garis(c,[(x*.9,-2.3),(x*1.05,-.22)],.36,KULIT)
        fx=x*1.05+s*.1;oval(c,fx,-.05,.4,.1);isi(c,SANDAL,0);oval(c,fx,-.15,.33,.15);isi(c,KULIT);garis(c,[(fx-.17,-.21),(fx+s*.06,-.1),(fx+.17,-.21)],.06,SANDAL)
        for j in(-.16,-.05,.06,.16): c.set_source_rgb(*KULIT_G);c.set_line_width(.025);c.move_to(fx+j,-.08);c.line_to(fx+j,-.04);c.stroke()
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    # celana pendek
    c.move_to(-.84,-2.75);c.line_to(.84,-2.75);c.line_to(.9,-1.38);c.line_to(.1,-1.38);c.line_to(0,-1.95);c.line_to(-.1,-1.38);c.line_to(-.9,-1.38);c.close_path();isi(c,CELANA)
    c.set_source_rgb(*CELANA_G);c.set_line_width(.04)
    for s in(-1,1): c.move_to(s*.14,-1.5);c.line_to(s*.86,-1.5);c.move_to(s*.8,-2.3);c.line_to(s*.6,-1.98)
    c.stroke()
    c.translate(0,-2.55);c.rotate(lean);c.translate(0,2.55);b=1+.008*nap
    by=-4.42*b
    H=[]
    for sisi,key in((-1,'l'),(1,'r')):
        a0,a1=q[key],p[key];x=campur(a0[0],a1[0],k)*sisi;y=by+.12+campur(a0[1],a1[1],k);kind=(a1 if umur>.12 else a0)[2]
        if pose in('lambai',) and sisi>0: x+=.22*math.sin(t*9);
        if pose=='bingung' and sisi>0: x+=.06*math.sin(t*13);y+=.05*math.sin(t*13+1)
        if pose in('jelas','jelas2','salah') : x+=sisi*.07*math.sin(t*3.1+sisi)*bicara;y+=.12*math.sin(t*4.3+sisi)*bicara
        if pose=='salah': x+=.16*math.sin(t*9)
        if pose in('tunjuk','aha') and sisi>0: y+=.06*math.sin(t*5)
        if pose=='semangat' and sisi>0: y+=.16*math.sin(t*8)
        x+=sisi*.012*nap;y+=.02*nap;H.append((sisi,x,y,kind))
    depan=lambda h:h[3] in('dagu','garuk','telinga') or abs(h[1])<.95 or pose in('kaget',)
    # leher
    garis(c,[(0,-4.3),(0,-4.95)],.5+2*LW,GARIS);garis(c,[(0,-4.3),(0,-4.95)],.5,KULIT_G)
    # badan
    halusan(c,[(-.86,-2.5),(-.86,-3.4),(-.9,by+.25),(-.72,by-.06),(-.32,by-.18),(0,by-.08),(.32,by-.18),(.72,by-.06),(.9,by+.25),(.86,-3.4),(.86,-2.5),(0,-2.44)]);isi(c,KAOS)
    c.set_source_rgb(*KAOS_G);c.set_line_width(.07);c.move_to(-.33,by-.17);c.curve_to(-.2,by+.17,.2,by+.17,.33,by-.17);c.stroke()
    c.set_line_width(.035);c.move_to(-.82,-2.62);c.curve_to(-.3,-2.56,.3,-2.56,.82,-2.62);c.move_to(.62,-3.0);c.line_to(.42,-2.86);c.move_to(-.62,-3.15);c.line_to(-.46,-3.02);c.stroke()
    for h in H:
        if not depan(h): lengan(c,h[0]*.74,by+.2,h[1],h[2],h[0],h[3])
    c.save();c.translate(0,-4.92+.015*nap);c.rotate(tilt);c.translate(0,-.88)
    f=t%3.7;kedip=1-abs(f-.09)/.09 if f<.18 else 0
    kepala(c,m,buka,bentuk,max(0,kedip),t,-(campur(q['tilt'],p['tilt'],k)-p['tilt'])*3+.03*nap);c.restore()
    for h in H:
        if depan(h): lengan(c,h[0]*.74,by+.2,h[1],h[2],h[0],h[3])
    c.restore()

if __name__=='__main__':
    P=list(POSE);w,h=360,480;S=cairo.ImageSurface(cairo.FORMAT_RGB24,w*5,h*3);c=cairo.Context(S);c.set_source_rgb(1,.96,.82);c.paint()
    for i,p in enumerate(P):
        c.save();c.rectangle(i%5*w,i//5*h,w,h);c.clip();c.translate(i%5*w+w/2,i//5*h+h-20);c.scale(54,54);gambar(c,p,p,2,.7+i*.37,buka=[0,.9,.8,.9,0][i%5],bentuk='AEOUA'[i%5]);c.restore()
    S.write_to_png('/tmp/doni.png')
