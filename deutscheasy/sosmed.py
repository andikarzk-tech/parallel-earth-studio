"""Posting otomatis Deutscheasy: YouTube Shorts (@deutscheasyid) dan Instagram Reels (@deutscheasy_).
python sosmed.py cek            -> periksa izin YouTube dan Instagram
python sosmed.py izin           -> tanpa CODE: kirim link izin Google ke Telegram; dengan CODE: simpan izin (terenkripsi)
python sosmed.py terbitkan      -> terbitkan Reels yang antre (dijadwalkan jam 19 WIB)
python sosmed.py batal          -> batalkan Reels yang antre
python sosmed.py unggah VIDEO EP.json -> unggah satu video jadi (YouTube terjadwal, Instagram antre)
Token tidak pernah dicetak atau disimpan tanpa enkripsi (repo ini publik)."""
import base64,datetime,hashlib,json,os,re,subprocess,sys,time,urllib.parse
import requests
HERE=os.path.dirname(os.path.abspath(__file__));ENV=lambda k:os.environ.get(k,'').strip()
YT_ID,YT_RAHASIA,IG,TG=ENV('YT_CLIENT_ID'),ENV('YT_CLIENT_SECRET'),ENV('IG_ACCESS_TOKEN'),ENV('TELEGRAM_BOT_TOKEN')
CHANNEL='UCLrlmaNuPW_LohLUh2v9pMQ';IG_NAMA='deutscheasy_';BISNIS='1352143347985363';G='https://graph.facebook.com/v23.0';JAM=19
KUNCI=os.path.join(HERE,'yt_izin.enc');ANTRE=os.path.join(HERE,'ig_antre.json');PENGALIH='https://developers.google.com/oauthplayground'
IZIN='https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly'
WIB=datetime.timezone(datetime.timedelta(hours=7));kini=lambda:datetime.datetime.now(WIB)
def bersih(s):
    s=str(s)
    for r in(YT_RAHASIA,IG,TG,_segar()):
        if r: s=s.replace(r,'***')
    return re.sub(r'(access_token|refresh_token|code)=[^&\s"]+',r'\1=***',s)
log=lambda *a:print(*[bersih(x) for x in a],flush=True)
def _f():
    from cryptography.fernet import Fernet
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256((YT_RAHASIA+'|deutscheasy').encode()).digest()))
def _segar():
    if not(YT_RAHASIA and os.path.exists(KUNCI)): return ''
    try: return _f().decrypt(open(KUNCI,'rb').read()).decode()
    except Exception: return ''
def kabari(t):
    cid=ENV('TELEGRAM_CHAT_ID');f=os.path.join(HERE,'..','telegram_chat_id.txt')
    if not cid and os.path.exists(f): cid=open(f).read().strip()
    for i in range(4 if TG and cid else 0):  # gangguan Telegram tidak boleh menggagalkan posting
        try:
            r=requests.post(f'https://api.telegram.org/bot{TG}/sendMessage',timeout=30,data=dict(chat_id=cid,text=t,disable_web_page_preview='true'))
            if r.ok: return
            log('telegram',r.status_code)
        except requests.RequestException as x: log('telegram',type(x).__name__)
        time.sleep(5*(i+1))
# ---------- YouTube
def yt_token(segar=None):
    r=requests.post('https://oauth2.googleapis.com/token',timeout=30,data=dict(client_id=YT_ID,client_secret=YT_RAHASIA,refresh_token=segar or _segar(),grant_type='refresh_token'))
    if not r.ok: raise RuntimeError(f"izin YouTube ditolak: {r.json().get('error_description') or r.json().get('error')}")
    return r.json()['access_token']
def yt_channel(tok):
    d=requests.get('https://www.googleapis.com/youtube/v3/channels',params=dict(part='snippet',mine='true'),headers={'Authorization':'Bearer '+tok},timeout=30).json()
    return next(((c['id'],c['snippet']['title']) for c in d.get('items',[])),('','(tidak ada)'))
def izin():
    kode=ENV('CODE')
    if not kode:
        u='https://accounts.google.com/o/oauth2/v2/auth?'+urllib.parse.urlencode(dict(client_id=YT_ID,redirect_uri=PENGALIH,response_type='code',scope=IZIN,access_type='offline',prompt='consent select_account'))
        kabari('🔑 Izin upload YouTube untuk DEUTSCHEASY\n\n1) Buka link di bawah, pilih akun Google, lalu pilih channel DEUTSCHEASY, klik Izinkan.\n2) Setelah pindah halaman, salin seluruh alamat halamannya dan kirim ke Claude (kodenya hanya berlaku beberapa menit).\n\n'+u);print('link izin dikirim ke Telegram');return
    kode=urllib.parse.unquote(kode.split('code=')[-1].split('&')[0]);r=requests.post('https://oauth2.googleapis.com/token',timeout=30,data=dict(code=kode,client_id=YT_ID,client_secret=YT_RAHASIA,redirect_uri=PENGALIH,grant_type='authorization_code'))
    if not r.ok or not r.json().get('refresh_token'): log('kode ditolak',r.json().get('error_description') or r.json().get('error') or 'tanpa refresh token');sys.exit(1)
    c,n=yt_channel(r.json()['access_token'])
    if c!=CHANNEL: log('SALAH CHANNEL:',n,'- ulangi dan pilih Deutscheasy');sys.exit(1)
    open(KUNCI,'wb').write(_f().encrypt(r.json()['refresh_token'].encode()));kabari('✅ Izin YouTube Deutscheasy sudah tersimpan.');print('izin tersimpan untuk',n)
def tayang(menit=20):
    t=kini().replace(hour=JAM,minute=0,second=0,microsecond=0)
    while t<kini()+datetime.timedelta(minutes=menit): t+=datetime.timedelta(days=1)
    return t
def judul(ep):
    s=re.sub(r'\*','',ep['baris'][0]['teks']).strip()
    if 'jerman' not in s.lower() and len(s)<=68: s+=' | Bahasa Jerman'
    return (s[:91]+' #shorts')
def teks(ep,no,yt=False):
    import daily
    de='\n'.join(f"🇩🇪 {b['teks']}\n🇮🇩 {b['arti']}" for b in ep['baris'] if b['jenis']=='d' and not b['salah'])
    return ep['caption']+('\n\n'+de if yt else '')+'\n\n'+daily.PROMO[no%len(daily.PROMO)]+'\n\nSuara & animasi: AI\n\n'+' '.join(ep['tagar'])
def yt_unggah(video,ep,no):
    tok=yt_token();c,n=yt_channel(tok)
    if c!=CHANNEL: raise RuntimeError('izin ini untuk channel lain: '+n)
    t=tayang(45);isi=dict(snippet=dict(title=judul(ep),description=teks(ep,no,True)[:4900],tags=[x.strip('#') for x in ep['tagar']]+['belajar bahasa jerman','bahasa jerman pemula'],categoryId='27',defaultLanguage='id',defaultAudioLanguage='id'),
        status=dict(privacyStatus='private',publishAt=t.astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z'),selfDeclaredMadeForKids=False,embeddable=True));uk=str(os.path.getsize(video))
    r=requests.post('https://www.googleapis.com/upload/youtube/v3/videos',timeout=60,params=dict(uploadType='resumable',part='snippet,status'),headers={'Authorization':'Bearer '+tok,'Content-Type':'application/json; charset=UTF-8','X-Upload-Content-Type':'video/mp4','X-Upload-Content-Length':uk},data=json.dumps(isi))
    if not r.ok: raise RuntimeError(f'YouTube {r.status_code}: {r.text[:250]}')
    with open(video,'rb') as f: r=requests.put(r.headers['Location'],data=f,timeout=1800,headers={'Content-Type':'video/mp4','Content-Length':uk})
    if not r.ok: raise RuntimeError(f'YouTube {r.status_code}: {r.text[:250]}')
    return r.json()['id'],t
# ---------- Instagram
def _get(p,**k): return requests.get(f'{G}/{p}',params=dict(k,access_token=IG),timeout=30).json()
def ig_id():
    """cari akun @deutscheasy_ yang bisa dijangkau token; None kalau belum terhubung"""
    lihat=[]
    for p,f in(('me/accounts','name,instagram_business_account{id,username}'),(BISNIS+'/owned_instagram_accounts','id,username'),(BISNIS+'/instagram_accounts','id,username'),(BISNIS+'/instagram_business_accounts','id,username'),(BISNIS+'/owned_pages','name,instagram_business_account{id,username}'),('me/assigned_pages','name,instagram_business_account{id,username}'),('me/assigned_instagram_accounts','id,username')):
        d=_get(p,fields=f,limit=100)
        if 'error' in d: lihat.append(f"{p.split('/')[-1]}: {d['error'].get('message','')[:110]}");continue
        for x in d.get('data',[]):
            a=x.get('instagram_business_account') or (x if 'username' in x else {});lihat.append(f"{p.split('/')[-1]}: {x.get('name','')} @{a.get('username','-')}")
            if a.get('username','').lower()==IG_NAMA: return a['id'],lihat
    return None,lihat
def ig_antre(video,ep,no):
    i,l=ig_id()
    if not i: raise RuntimeError('akun @'+IG_NAMA+' belum terhubung ke aplikasi Meta')
    try: d=float(subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',video],capture_output=True,text=True).stdout)
    except Exception: d=12.
    r=requests.post(f'{G}/{i}/media',timeout=60,data=dict(media_type='REELS',upload_type='resumable',caption=teks(ep,no)[:2100],share_to_feed='true',thumb_offset=str(int(min(d*.12,2.6)*1000)),access_token=IG))
    if not r.ok: raise RuntimeError('Instagram: '+r.json().get('error',{}).get('message','')[:200])
    j=r.json()
    with open(video,'rb') as f: r=requests.post(j.get('uri') or f"https://rupload.facebook.com/ig-api-upload/v23.0/{j['id']}",data=f,timeout=900,headers={'Authorization':'OAuth '+IG,'offset':'0','file_size':str(os.path.getsize(video))})
    if not r.ok: raise RuntimeError('Instagram unggah: '+r.text[:200])
    for _ in range(40):
        time.sleep(12);s=_get(j['id'],fields='status_code,status')
        if s.get('status_code')=='FINISHED': break
        if s.get('status_code') in('ERROR','EXPIRED'): raise RuntimeError('Instagram memproses: '+str(s.get('status'))[:200])
    else: raise RuntimeError('Instagram terlalu lama memproses')
    t=tayang(0)
    if t-kini()>datetime.timedelta(hours=22.5): t=kini()  # wadah Instagram hangus setelah 24 jam, jadi tayangkan sekarang saja
    q=dict(id=ep['id'],akun=i,wadah=j['id'],dibuat=time.time(),tayang=t.isoformat())
    if ENV('SEKARANG')=='1' or t<=kini():
        if terbit_satu(q): return kini()
        raise RuntimeError('Instagram menolak menerbitkan')
    simpan([x for x in antrean() if x['id']!=ep['id']]+[q]);return t
def antrean():
    if not os.path.exists(ANTRE): return []
    q=json.load(open(ANTRE));return q if isinstance(q,list) else [q]
def simpan(Q):
    if Q: json.dump(sorted(Q,key=lambda q:q['tayang']),open(ANTRE,'w'),indent=1)
    elif os.path.exists(ANTRE): os.remove(ANTRE)
sisa=lambda q:(datetime.datetime.fromisoformat(q['tayang'])-kini()).total_seconds()
def terbit_satu(q):
    """-> True kalau selesai diurus (tayang atau tidak bisa ditolong), False kalau perlu dicoba lagi"""
    if time.time()-q['dibuat']>23.8*3600: kabari(f"⚠️ Reels Deutscheasy ({q['id']}) tidak jadi tayang: antreannya kedaluwarsa. Unggah manual dari Telegram.");log('kedaluwarsa',q['id']);return True
    r=requests.post(f"{G}/{q['akun']}/media_publish",timeout=90,data=dict(creation_id=q['wadah'],access_token=IG))
    if not r.ok: log('gagal terbit',q['id'],r.text[:300]);q['coba']=q.get('coba',0)+1;q['coba']==1 and kabari(f"⚠️ Reels Deutscheasy ({q['id']}) gagal tayang, akan dicoba lagi: "+bersih(r.json().get('error',{}).get('message',''))[:200]);return False
    l=''
    try: l=_get(r.json()['id'],fields='permalink').get('permalink','')
    except Exception as x: log('tautan',type(x).__name__)
    print('Reels tayang',q['id'],l);kabari('📸 Reels Deutscheasy sudah tayang\n'+l);return True
def terbitkan(paksa=False):
    """terbitkan semua yang sudah waktunya. Jadwal GitHub sering telat 5-10 jam, jadi proses yang datang lebih awal menunggu sampai jamnya (TUNGGU = menit maksimal)"""
    Q=antrean();batas=float(ENV('TUNGGU') or 0)*60
    if not Q: print('tidak ada Reels yang antre');return
    dekat=min(map(sisa,Q))
    if 0<dekat<=batas and not paksa:
        print(f'menunggu {dekat/60:.0f} menit sampai jam tayang',flush=True);time.sleep(dekat+5);subprocess.run(['git','pull','-q','--rebase','origin','main'],cwd=HERE);Q=antrean()
    siap=[q for q in Q if paksa or sisa(q)<=0]
    if not siap: print('belum waktunya');return
    gagal=[q for q in siap if not terbit_satu(q)];simpan([q for q in Q if q not in siap]+gagal)
    if gagal: sys.exit(1)
def gambar():
    """posting gambar di ig_gambar.json yang belum punya tautan, berurutan; berhenti di kegagalan pertama supaya tidak dobel"""
    F=os.path.join(HERE,'ig_gambar.json');D=json.load(open(F));i,_=ig_id()
    if not i: raise RuntimeError('akun belum terhubung')
    for d in D:
        if d['tautan']: continue
        r=requests.post(f'{G}/{i}/media',timeout=60,data=dict(image_url=d['url'],caption=d['caption'],access_token=IG))
        if not r.ok: log('wadah gagal',d['id'],r.text[:300]);sys.exit(1)
        w=r.json()['id']
        for _ in range(20):
            s=_get(w,fields='status_code').get('status_code')
            if s in('FINISHED','ERROR'): break
            time.sleep(4)
        if s!='FINISHED': log('gambar gagal diproses',d['id'],s);sys.exit(1)
        d['tautan']='sedang diterbitkan';json.dump(D,open(F,'w'),ensure_ascii=False,indent=1)
        r=requests.post(f'{G}/{i}/media_publish',timeout=90,data=dict(creation_id=w,access_token=IG))
        if not r.ok: log('terbit gagal',d['id'],r.text[:300]);d['tautan']='';json.dump(D,open(F,'w'),ensure_ascii=False,indent=1);sys.exit(1)
        d['tautan']=_get(r.json()['id'],fields='permalink').get('permalink') or r.json()['id'];json.dump(D,open(F,'w'),ensure_ascii=False,indent=1);print('gambar tayang',d['id'],d['tautan'],flush=True);time.sleep(8)
def unggah(video,ep,no):
    """-> catatan untuk Telegram, jumlah yang berhasil"""
    C=[];n=0;H=ENV('HANYA')
    if H=='ig': pass
    elif _segar():
        try: v,t=yt_unggah(video,ep,no);C.append(f'▶️ YouTube: tayang otomatis {t:%d/%m %H:%M} WIB\nhttps://studio.youtube.com/video/{v}/edit');n+=1
        except Exception as x: log('youtube',x);C.append('⚠️ YouTube gagal: '+bersih(x)[:160])
    else: C.append('⚠️ YouTube: izin belum ada, unggah manual')
    if IG and H!='yt':
        try: t=ig_antre(video,ep,no);C.append(f'📸 Instagram: tayang otomatis sekitar {t:%d/%m %H:%M} WIB');n+=1
        except Exception as x: log('instagram',x);C.append('⚠️ Instagram gagal: '+bersih(x)[:160])
    return '\n'.join(C),n
def cek():
    try: print('YouTube:',yt_channel(yt_token())[1] if _segar() else 'izin belum ada')
    except Exception as x: log('YouTube:',x)
    if not IG: print('Instagram: token belum ada');return
    print('Izin token:',', '.join(p['permission'] for p in _get('me/permissions').get('data',[]) if p.get('status')=='granted'));i,l=ig_id();print('Instagram @'+IG_NAMA+':','TERHUBUNG' if i else 'belum terjangkau')
    for x in l: log(' -',x)
if __name__=='__main__':
    a=sys.argv[1]
    if a=='cek': cek()
    elif a=='izin': izin()
    elif a=='terbitkan': terbitkan(len(sys.argv)>2)
    elif a=='gambar': gambar()
    elif a=='batal': os.path.exists(ANTRE) and os.remove(ANTRE);print('antrean dikosongkan')
    elif a=='unggah': D=json.load(open(sys.argv[3]));c,n=unggah(sys.argv[2],D['ep'],D['no']);print(c);kabari('Deutscheasy: '+D['ep']['id']+'\n\n'+c);sys.exit(0 if n else 1)
