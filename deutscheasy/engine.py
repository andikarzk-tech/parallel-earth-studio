"""Mesin video Deutscheasy: satu episode -> video 1080x1920 (Doni bicara, kartu teks, musik). Semua gratis, tanpa kredit AI."""
import math,os,re,subprocess,random
import numpy as np,cairocffi as cairo
from scipy.signal import lfilter,resample_poly
import doni
from doni import rgb,halus,pegas
HERE=os.path.dirname(os.path.abspath(__file__));W,H,FPS,SR=1080,1920,30,44100
MODEL=os.environ.get('SUARA_DIR',os.path.join(HERE,'model'))
SID=int(os.environ.get('SUARA','5'));NADA=1.07   # suara lelaki muda, sedikit dinaikkan
F1,F2='DE Baloo Tebal','DE Baloo'
TUA=rgb('3a2420');ABU=rgb('7a6258');MERAH=rgb('d93a32');HIJAU=rgb('2f9e5b')
SERI={'Salah Kaprah':('e2502f','fff1cf','ffdf9a'),'Siap Interview':('2467b3','fff4d6','ffe2a0'),'Siap Kerja':('12857c','fdf3d2','f9e09a'),'Fakta Jerman':('7a48b5','fff3d8','ffe0a6'),
 'Kata Ajaib':('c93a78','fff2d9','ffddab'),'Pelafalan':('2f8f4e','fbf4cf','f3e294'),'Sehari di Jerman':('d2691a','fff3d3','ffdc94'),'Kalimat Penyelamat':('12857c','fff3d3','ffe09c')}
AJAK=['Sekarang giliran kamu!','Ayo ulangi bareng Doni!','Coba kamu ucapkan!','Giliran kamu, ulangi!']
TUTUP=[('Mau lancar dari nol? Chat Deutscheasy sekarang!','Mau lancar dari nol?'),('Belajar bareng tutor, online dari mana saja. Chat Deutscheasy!','Belajar online dari mana saja'),
 ('Mau persiapan Ausbildung? Mulai dari bahasanya. Chat Deutscheasy!','Mau persiapan Ausbildung?'),('Mau dibimbing dari A satu? Chat Deutscheasy sekarang!','Mau dibimbing dari A1?')]

def baca_bank(fn=os.path.join(HERE,'bank.txt')):
    E=[]
    for l in open(fn,encoding='utf8'):
        l=l.strip()
        if not l or l[0]=='#': continue
        if l[0]=='@': a,b,c=[x.strip() for x in l[1:].split('|')];E.append(dict(id=a,seri=b,ikon=[x.strip() for x in c.split(',')],baris=[]));continue
        e=E[-1];k,_,s=l.partition(' ')
        if k=='c': e['caption']=s.replace('*','')
        elif k=='t': e['tagar']=s.split()
        elif k=='u': e['baris'].append(dict(jenis='u'))
        else:
            p=[x.strip() for x in s.split('|')];d=dict(jenis=k[0],pose=p[0],teks=p[1])
            if k=='h': d['layar']=p[2]
            if k[0]=='d': d.update(arti=p[2],salah=k=='d!')
            e['baris'].append(d)
    return E

# ---------- suara ----------
_T=None
def ucap(teks,bhs,laju):
    global _T
    import sherpa_onnx as s
    if _T is None:
        p=lambda n:os.path.join(MODEL,n)
        _T=s.OfflineTts(s.OfflineTtsConfig(model=s.OfflineTtsModelConfig(supertonic=s.OfflineTtsSupertonicModelConfig(*[p(n+'.int8.onnx') for n in('duration_predictor','text_encoder','vector_estimator','vocoder')],p('tts.json'),p('unicode_indexer.bin'),p('voice.bin')),num_threads=os.cpu_count() or 2)))
    g=s.GenerationConfig();g.sid=SID;g.speed=laju/NADA;g.num_steps=12;g.extra={'lang':bhs};a=_T.generate(teks,g);x=np.array(a.samples,'f4')
    x=np.interp(np.arange(0,len(x)-1,NADA*a.sample_rate/SR),np.arange(len(x)),x)
    i=np.flatnonzero(np.abs(x)>.012*np.abs(x).max());x=x[max(0,i[0]-600):i[-1]+2200];n=len(x);x=x*np.minimum(1,np.minimum(np.arange(n),np.arange(n)[::-1])/400)
    return x/np.sqrt((x[np.abs(x)>.05*np.abs(x).max()]**2).mean())*.12
EJA={'Chat':'Cet','Deutscheasy':'Doitch Easy','W':'we','V':'fe','Z':'zet','F-nya':'ef-nya','F':'ef','E':'e','I':'i'}
eja=lambda q:' '.join(EJA.get(k.rstrip('.,!?'),k.rstrip('.,!?'))+k[len(k.rstrip('.,!?')):] for k in q.split())
VOK=dict(a='A',e='E',i='E',o='O',u='U',ä='E',ö='O',ü='U',y='U',m='M',b='M',p='M',f='M',v='M',w='M')
def baris_suara(b,seg=None):
    """-> audio, daftar kata [(mulai, selesai, kata, bahasa)], jalur mulut per frame [(buka, bentuk)]"""
    if not seg: seg=[(b['teks'],'de')] if b['jenis']=='d' else [(q,'de' if i%2 else 'id') for i,q in enumerate(re.sub(r'\*([,.!?]+)',r'\1*',b['teks']).split('*')) if re.search(r'\w',q)]
    A=[];K=[];t=0
    for q,bh in seg:
        q=q.strip();x=ucap((q if bh=='de' else eja(q))+('' if q[-1] in '.!?,' else '.' if bh=='de' else ','),bh,.88 if bh=='de' else 1.07)
        n=SR//100;env=np.array([np.sqrt((x[i:i+n]**2).mean()) for i in range(0,len(x)-n,n)]);v=np.cumsum(env>.12*env.max())/max(1,(env>.12*env.max()).sum())
        kata=q.split();c=np.cumsum([0]+[len(k)+.6 for k in kata]);c=c/c[-1];w=lambda f:np.searchsorted(v,f)/100
        for i,k in enumerate(kata): K.append((t+w(c[i]+1e-6),t+w(c[i+1]),k,bh))
        A.append(x);A.append(np.zeros(int(.05*SR)));t+=len(x)/SR+.05
    x=np.concatenate(A);nf=int(len(x)/SR*FPS)+1;h=SR//FPS;e=np.array([np.sqrt((x[max(0,i*h-h//2):i*h+h]**2).mean()) if i*h<len(x) else 0 for i in range(nf)]);e=np.clip(e/(np.percentile(e,92)+1e-6),0,1);M=[]
    for i in range(nf):
        t=i/FPS;s='A'
        for a,z,k,_ in K:
            if a<=t<z:
                k=re.sub(r'[^\wäöüß]','',k.lower()) or 'a';j=min(len(k)-1,int((t-a)/(z-a)*len(k)));s=VOK.get(k[j]) or next((VOK[y] for y in k[j:]+k[::-1] if VOK.get(y,'M')!='M'),'A');break
        M.append((float(e[i])*(.35 if s=='M' else 1) if e[i]>.13 else 0,s))
    return x,K,M
def petik(f,dur,r):
    n=int(dur*SR);p=int(SR/f);b=np.zeros(n);b[:p]=r.uniform(-1,1,p);b=lfilter([.5,.5],[1],b);a=np.zeros(p+2);a[0]=1;a[p]=-.498;a[p+1]=-.498;return lfilter([1],a,b)*np.exp(-np.arange(n)/SR*2.2)
def musik(dur,seed):
    r=np.random.default_rng(seed);n=int(dur*SR);o=np.zeros(n+SR*2);bt=60/r.integers(100,112);akor=[[0,4,7,12],[7,11,14,19],[9,12,16,21],[5,9,12,17]];ak=[akor[i] for i in ([0,1,2,3],[0,2,3,1],[0,3,2,1])[r.integers(3)]];rt=196*2**(r.integers(0,5)/12);C={}
    pola=[[0,2,1,3,2,1,3,2],[0,1,2,3,2,3,1,2]][r.integers(2)];i=0
    while i*bt/2<dur:
        c=ak[(i//8)%4];f=rt*2**(c[pola[i%8]]/12)
        if f not in C: C[f]=petik(f,1.1,r)
        a=int(i*bt/2*SR);x=C[f]*(.9 if i%2==0 else .6);o[a:a+len(x)]+=x[:len(o)-a]
        if i%8==0:
            g=rt/2*2**(c[0]/12)
            if g not in C:C[g]=petik(g,1.6,r)
            x=C[g];o[a:a+len(x)]+=x[:len(o)-a]
        if i%2==1:
            x=r.standard_normal(1800)*np.exp(-np.arange(1800)/260)*.12;o[a:a+1800]+=x[:len(o)-a]
        i+=1
    o=o[:n];o/=np.abs(o).max();return o*np.minimum(1,np.arange(n)[::-1]/(SR*1.2))
def bunyi(k):
    t=np.arange(int(.5*SR))/SR
    if k=='pop': return np.sin(2*np.pi*(500+2400*t)*t)*np.exp(-t*38)*.22
    if k=='salah': return (np.sign(np.sin(2*np.pi*150*t))*.5+np.sin(2*np.pi*150*t))*(np.exp(-t*3)*((t<.14)|((t>.2)&(t<.42))))*.09
    if k=='benar': return sum(np.where(t>d,np.sin(2*np.pi*f*(t-d))*np.exp(-np.maximum(0,t-d)*9),0) for f,d in((1047,0),(1568,.1)))*.16
    if k=='ding': return (np.sin(2*np.pi*1319*t)+.4*np.sin(2*np.pi*2637*t))*np.exp(-t*7)*.13

def susun(ep,no=0):
    """-> garis waktu & audio"""
    L=[];suara=[];efek=[];t=.12;akhir_de=None;wr=False;B=list(ep['baris'])
    tu=TUTUP[no%len(TUTUP)];B.append(dict(jenis='z',pose='jempol' if no%2 else 'lambai',teks=tu[0],layar=tu[1]))
    for b in B:
        b=dict(b)
        if b['jenis']=='u':
            b.update(pose='dengar',teks=AJAK[no%len(AJAK)],de=akhir_de['teks'],arti=akhir_de['arti'])
            x,K,M=baris_suara(b,[(b['teks'],'id'),(b['de'],'de')]);diam=max(1.8,akhir_de['pjg']+.5);L.append(dict(b,a=t,z=t+len(x)/SR+diam,ucap=t+len(x)/SR,kata=[(t+p,t+q,k,h) for p,q,k,h in K],mulut=M));suara.append((t,x));efek.append((t+len(x)/SR+.05,'ding'));t+=len(x)/SR+diam;continue
        x,K,M=baris_suara(b);d=len(x)/SR;jeda=dict(h=.22,d=.42,i=.16,z=.9)[b['jenis']]
        if b['jenis']=='d':
            b['pjg']=d
            if not b['salah']: akhir_de=b;b['centang']=wr;wr=False
            else: wr=True
            efek.append((t+d+.05 if b['salah'] else max(0,t-.05),'salah' if b['salah'] else 'benar' if b['centang'] else 'pop'))
            if b['salah']: jeda=.85
        elif b['jenis']!='i': efek.append((max(0,t-.08),'pop'))
        L.append(dict(b,a=t,z=t+d+jeda,bicara_z=t+d,kata=[(t+p,t+q,k,h) for p,q,k,h in K],mulut=M));suara.append((t,x));t+=d+jeda
    n=int(t*SR);v=np.zeros(n+SR)
    for a,x in suara: i=int(a*SR);v[i:i+len(x)]+=x
    g=np.convolve(np.abs(v),np.ones(4000)/4000,'same');duck=1-.55*np.clip(g/.05,0,1);m=musik(t,no+7);v=v[:n]+m*.085*duck[:n]
    for a,k in efek: x=bunyi(k);i=int(a*SR);x=x[:n-i];v[i:i+len(x)]+=x*.8
    return L,v/max(1,np.abs(v).max()/.96),t

# ---------- gambar ----------
_f={}
def pilih(c,f,s): c.select_font_face(f);c.set_font_size(s)
def lebar(c,s): return c.text_extents(s)[4]
def pecah(c,kata,maks,f,ukuran,barismaks):
    while True:
        pilih(c,f,ukuran);sp=ukuran*.24;B=[[]];x=0
        for k in kata:
            w=lebar(c,k)
            if B[-1] and x+w>maks: B.append([]);x=0
            B[-1].append((k,w));x+=w+sp
        if len(B)<=barismaks and all(sum(w for _,w in b)+sp*(len(b)-1)<=maks for b in B): return B,ukuran,sp
        ukuran*=.94
def kotak(c,x,y,w,h,r):
    c.new_sub_path()
    for a,b,k in((x+w-r,y+r,-.5),(x+w-r,y+h-r,0),(x+r,y+h-r,.5),(x+r,y+r,1)): c.arc(a,b,r,k*math.pi,(k+.5)*math.pi)
    c.close_path()
def blok(c,kata,cx,y,maks,f,uk,bm,warna,rapat=1.02):
    """tulis kata per kata, warna(i)->rgb; kembalikan y bawah"""
    B,uk,sp=pecah(c,kata,maks,f,uk,bm);i=0;lh=uk*rapat
    for b in B:
        x=cx-(sum(w for _,w in b)+sp*(len(b)-1))/2;y+=lh
        for k,w in b: c.set_source_rgb(*warna(i));c.move_to(x,y-uk*.2);c.show_text(k);x+=w+sp;i+=1
    return y
def tinggi(c,kata,maks,f,uk,bm,rapat=1.02): B,uk,_=pecah(c,kata,maks,f,uk,bm);return len(B)*uk*rapat
def ikon(n):
    if n not in _f:
        p=os.path.join(HERE,'ikon',n+'.png');_f[n]=cairo.ImageSurface.create_from_png(p) if os.path.exists(p) else None
    return _f[n]
def tempel(c,n,x,y,s,r=0):
    g=ikon(n)
    if g is None or s<=0: return
    c.save();c.translate(x,y);c.rotate(r);c.scale(s/360,s/360);c.set_source_surface(g,-180,-180);c.paint();c.restore()
def latar(w):
    S=cairo.ImageSurface(cairo.FORMAT_RGB24,W,H);c=cairo.Context(S);c.set_source_rgb(*rgb(w[1]));c.paint();d=rgb(w[2])
    for y,a,p,al in((980,90,0,.45),(1220,70,1.7,.55),(1500,55,3.1,.75)):
        c.move_to(0,H)
        for x in range(0,W+20,20): c.line_to(x,y+a*math.sin(x/250+p)+a*.4*math.sin(x/120+p*2))
        c.line_to(W,H);c.close_path();c.set_source_rgba(*d,al);c.fill()
    c.arc(110,330,260,0,7);c.set_source_rgba(*d,.35);c.fill();c.arc(1010,760,190,0,7);c.fill();return S
def kilau(c,x,y,s,k,a):
    c.move_to(x,y-s);c.curve_to(x+s*.12,y-s*.12,x+s*.12,y-s*.12,x+s,y);c.curve_to(x+s*.12,y+s*.12,x+s*.12,y+s*.12,x,y+s);c.curve_to(x-s*.12,y+s*.12,x-s*.12,y+s*.12,x-s,y);c.curve_to(x-s*.12,y-s*.12,x-s*.12,y-s*.12,x,y-s);c.set_source_rgba(*k,a);c.fill()
def hiasan(c,t,ak):
    for i,(x,y,s) in enumerate([(95,1010,30),(990,905,36),(960,1330,24),(80,1420,26),(1000,1650,30),(300,850,20)]): kilau(c,x,y+8*math.sin(t*1.3+i),s*(.75+.25*math.sin(t*2.4+i*1.9)),(1,1,1),.9)
    c.set_line_width(9)
    for i,(x,y) in enumerate([(985,1120),(70,1230),(1010,1500),(60,1640)]):
        c.save();c.translate(x,y+10*math.sin(t+i*2));c.rotate(t*.3+i);c.set_source_rgba(*ak,.32)
        if i%2: c.rectangle(-19,-19,38,38)
        else: c.arc(0,0,21,0,2*math.pi)
        c.stroke();c.restore()
def kartu(c,l,t,ak):
    u=t-l['a'];k=pegas(u/.45) if u>=0 else 0;j=l['jenis'];cx=W/2
    if k<=0: return
    c.save();c.translate(cx,505);c.scale(.82+.18*k,.82+.18*k);c.translate(-cx,-470);aktif=lambda i:l['kata'][i][0]<=t if i<len(l['kata']) else True
    if j=='h':
        K=l['layar'].split();h=tinggi(c,K,900,F1,132,4,.98);y=480-h/2;B,uk,sp=pecah(c,K,900,F1,132,4)
        for lapis in(0,1):
            yy=y
            for b in B:
                x=cx-(sum(w for _,w in b)+sp*(len(b)-1))/2;yy+=uk*.98
                for q,w in b:
                    c.move_to(x,yy-uk*.2)
                    if lapis==0: c.text_path(q);c.set_source_rgb(1,1,1);c.set_line_width(26);c.set_line_join(cairo.LINE_JOIN_ROUND);c.stroke()
                    else: c.set_source_rgb(*(ak if b is B[-1] else TUA));c.show_text(q)
                    x+=w+sp
    elif j=='i':
        K=[k for _,_,k,_ in l['kata']];h=tinggi(c,K,840,F1,70,5,1.12)+74;y=470-h/2
        kotak(c,70,y,940,h,46);c.set_source_rgb(*ak);c.fill();c.move_to(560,y+h-2);c.line_to(640,y+h-2);c.line_to(606,y+h+46);c.close_path();c.fill()
        blok(c,K,cx,y+34,840,F1,70,5,lambda i:(rgb('ffd84d') if l['kata'][i][3]=='de' else (1,1,1)) if aktif(i) else tuple(.62*a+.38 for a in ak),1.12)
    elif j in 'du':
        teks=(l['teks'] if j=='d' else l['de']).split();arti=l['arti'].split();uk=112 if len(teks)<3 else 92
        h1=tinggi(c,teks,870,F1,uk,3);h2=tinggi(c,arti,820,F2,50,2);h=h1+h2+100+(64 if j=='u' else 0);y=470-h/2;sl=l.get('salah');tp=MERAH if sl else ak;sel=sl and t>l['bicara_z']
        gx=9*math.sin(u*55)*max(0,1-(t-l['bicara_z'])/.35) if sel else 0;c.translate(gx,0)
        kotak(c,60,y+12,960,h,50);c.set_source_rgba(.4,.22,.05,.16);c.fill();kotak(c,60,y,960,h,50);c.set_source_rgb(1,1,1);c.fill_preserve();c.set_source_rgb(*tp);c.set_line_width(9);c.stroke();yy=y+38
        if j=='u':
            g=max(0,min(1,(t-l['ucap'])/(l['z']-l['ucap']-.1)));pilih(c,F1,46);s='GILIRAN KAMU!' if t>l['ucap'] else 'DENGAR DULU...';w=lebar(c,s);c.set_source_rgb(*ak);c.move_to(cx-w/2+34,yy+42);c.show_text(s);tempel(c,'microphone',cx-w/2-16,yy+26,62*(1+.1*math.sin(t*10)),-.2)
            yy+=64;m=850;kotak(c,115,y+h-30,m,12,6);c.set_source_rgba(*ak,.2);c.fill()
            if g>.015: kotak(c,115,y+h-30,max(12,m*g),12,6);c.set_source_rgb(*ak);c.fill()
        KD=[k for k in l['kata'] if k[3]=='de'];ak2=l.get('bicara_z',l.get('ucap'))
        fw=lambda i:(tp if t<ak2+.1 and i<len(KD) and KD[i][0]<=t and (i+1>=len(KD) or KD[i+1][0]>t) else TUA)
        y2=blok(c,teks,cx,yy,870,F1,uk,3,fw)
        c.set_source_rgba(*tp,.35);c.set_line_width(4);c.move_to(cx-70,y2+10);c.line_to(cx+70,y2+10);c.stroke();blok(c,arti,cx,y2+14,820,F2,50,2,lambda i:ABU)
        if sel: tempel(c,'cross-mark',945,y+10,150*pegas((t-l['bicara_z'])/.35),.1)
        if l.get('centang'): tempel(c,'check-mark-button',945,y+10,130*pegas((u-.15)/.4),.08)
    elif j=='z':
        K=l['layar'].split();h=tinggi(c,K,860,F1,100,3);y=400-h/2;blok(c,K,cx,y,860,F1,100,3,lambda i:TUA);s=1+.035*math.sin(t*6);c.save();c.translate(cx,y+h+110);c.scale(s,s)
        kotak(c,-400,-62,800,134,67);c.set_source_rgba(.3,.2,0,.18);c.fill();kotak(c,-400,-72,800,134,67);c.set_source_rgb(*HIJAU);c.fill();pilih(c,F1,66);q='Chat Deutscheasy';w=lebar(c,q);c.set_source_rgb(1,1,1);c.move_to(-w/2,18);c.show_text(q);c.restore()
    c.restore()
def kepala_layar(c,ep,ak):
    c.save();c.translate(0,150);y=0;kotak(c,64,y,20,54,5);c.save();c.clip()
    for i,k in enumerate(('1b1b1b','d8232a','f6c21c')): c.set_source_rgb(*rgb(k));c.rectangle(64,y+i*18,20,18);c.fill()
    c.restore();pilih(c,F1,44);c.set_source_rgb(*TUA);c.move_to(98,y+42);c.show_text('Deutscheasy');pilih(c,F1,34);w=lebar(c,ep['seri']);kotak(c,W-64-w-48,y,w+48,54,27);c.set_source_rgb(*ak);c.fill();c.set_source_rgb(1,1,1);c.move_to(W-64-w-24,y+38);c.show_text(ep['seri']);c.restore()
PX=[122,150,134,160];
def bingkai(c,ep,L,t,bg,w,teks=True):
    ak=rgb(w[0]);c.set_source_surface(bg,0,0);c.paint();hiasan(c,t,ak);i=max([n for n,l in enumerate(L) if l['a']<=t] or [0]);l=L[i];p=L[i-1] if i else l;u=max(0,t-l['a'])
    ukur=lambda n:122 if L[n]['jenis'] in 'hz' else PX[1+n%3];s=ukur(max(0,i-1))+(ukur(i)-ukur(max(0,i-1)))*halus(u/.32);n=int((t-l['a'])*FPS);b,v=l['mulut'][n] if 0<=n<len(l['mulut']) else (0,'A')
    for q,(nm,x,y) in enumerate(zip(ep['ikon'],(185,190),(1010,1330))):
        m=t-.25-q*(L[1]['a'] if len(L)>1 else 2);tempel(c,nm,x+6*math.sin(t*1.7+q),y+14*math.sin(t*2+q*2),(230,190)[q]*pegas(m/.5) if m>0 else 0,.1*math.sin(t*1.5+q))
    c.save();c.translate(610,925+7.2*s);c.scale(s,s);muka='malu' if l.get('salah') and t>l['bicara_z'] else None
    doni.gambar(c,l['pose'],p['pose'],u if i else 9,t,b,v,muka,None,1 if b>0 else 0);c.restore()
    if teks: kepala_layar(c,ep,ak);kartu(c,l,t,ak)
def fon():
    d=os.path.expanduser('~/.fonts/deutscheasy')
    if not os.path.isdir(d): os.makedirs(d);[__import__('shutil').copy(os.path.join(HERE,'font',f),d) for f in os.listdir(os.path.join(HERE,'font')) if f.endswith('.ttf')];subprocess.run(['fc-cache','-f'],check=False)
def buat(ep,out,no=0,teks=True):
    import soundfile as sf
    fon();L,a,T=susun(ep,no);w=SERI.get(ep['seri'],SERI['Fakta Jerman']);bg=latar(w);wav=out+'.wav';sf.write(wav,a,SR);N=int(T*FPS)
    S=cairo.ImageSurface(cairo.FORMAT_RGB24,W,H);c=cairo.Context(S)
    P=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','bgr0','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-i',wav,'-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:v','libx264','-preset','veryfast','-crf','20','-af','loudnorm=I=-15:TP=-1.5','-ar','44100','-c:a','aac','-b:a','160k','-shortest','-movflags','+faststart',out],stdin=subprocess.PIPE)
    for f in range(N): bingkai(c,ep,L,f/FPS,bg,w,teks);S.flush();P.stdin.write(bytes(S.get_data()))
    P.stdin.close();assert P.wait()==0;os.remove(wav);return T,L
def lembar(ep,out,no=0):
    """lembar contoh: 8 gambar untuk diperiksa"""
    fon();L,a,T=susun(ep,no);w=SERI[ep['seri']];bg=latar(w);S=cairo.ImageSurface(cairo.FORMAT_RGB24,W,H);c=cairo.Context(S);n=len(L);kol=min(n,5);bar=-(-n//kol);O=cairo.ImageSurface(cairo.FORMAT_RGB24,kol*380,bar*676);o=cairo.Context(O)
    for i,l in enumerate(L):
        bingkai(c,ep,L,l['a']+(l['z']-l['a'])*.72,bg,w);S.flush();o.save();o.translate(i%kol*380,i//kol*676);o.scale(380/W,676/H);o.set_source_surface(S);o.paint();o.restore()
    O.write_to_png(out);return T
