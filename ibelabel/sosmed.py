"""Posting otomatis Ibel & Abel: YouTube (@ibeldanabel), Facebook (halaman Ibel & Abel), Instagram (@ibeldanabel).
python sosmed.py cek     -> periksa izin ketiga akun, tidak memposting apa pun
python sosmed.py izin    -> kirim link izin Google ke Telegram, tunggu balasannya di sana, simpan izin (terenkripsi)
python sosmed.py jalan   -> posting episode di jadwal.json yang "disetujui": true dan sudah waktunya
Aturan: episode tanpa "disetujui": true TIDAK PERNAH diposting. Token tidak pernah dicetak (repo ini publik)."""
import base64,datetime,hashlib,json,os,re,subprocess,sys,time,urllib.parse
import requests
HERE=os.path.dirname(os.path.abspath(__file__));ENV=lambda k:os.environ.get(k,'').strip()
YT_ID,YT_RAHASIA,META,TG=ENV('YT_CLIENT_ID'),ENV('YT_CLIENT_SECRET'),ENV('IG_ACCESS_TOKEN'),ENV('TELEGRAM_BOT_TOKEN')
FB=ENV('IBEL_META_TOKEN')  # token khusus halaman Facebook (aplikasi Deutscheasy Bot, sudah Live); Instagram tetap memakai META
CHANNEL='UCAUhhqfet8qo3fzWxIgxwrg';NAMA='ibeldanabel';HALAMAN='1566037036596712';BISNIS='1352143347985363';G='https://graph.facebook.com/v23.0'
KUNCI=os.path.join(HERE,'yt_izin.enc');JADWAL=os.path.join(HERE,'jadwal.json');PENGALIH='https://developers.google.com/oauthplayground'
IZIN='https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly'
WIB=datetime.timezone(datetime.timedelta(hours=7));kini=lambda:datetime.datetime.now(WIB);RAHASIA=set()
def bersih(s):
    s=str(s)
    for r in(YT_RAHASIA,META,FB,TG,_segar(),*RAHASIA):
        if r: s=s.replace(r,'***')
    return re.sub(r'(access_token|refresh_token|code)=[^&\s"]+',r'\1=***',s)
log=lambda *a:print(*[bersih(x) for x in a],flush=True)
def _f():
    from cryptography.fernet import Fernet
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256((YT_RAHASIA+'|ibelabel').encode()).digest()))
def _segar():
    if not(YT_RAHASIA and os.path.exists(KUNCI)): return ''
    try: return _f().decrypt(open(KUNCI,'rb').read()).decode()
    except Exception: return ''
def kabari(t):
    cid=ENV('TELEGRAM_CHAT_ID');f=os.path.join(HERE,'..','telegram_chat_id.txt')
    if not cid and os.path.exists(f): cid=open(f).read().strip()
    for i in range(4 if TG and cid else 0):
        try:
            r=requests.post(f'https://api.telegram.org/bot{TG}/sendMessage',timeout=30,data=dict(chat_id=cid,text=bersih(t) if 'accounts.google.com' not in t else t,disable_web_page_preview='true'))
            if r.ok: return
            log('telegram',r.status_code)
        except requests.RequestException as x: log('telegram',type(x).__name__)
        time.sleep(5*(i+1))
# ---------- YouTube
def yt_token():
    r=requests.post('https://oauth2.googleapis.com/token',timeout=30,data=dict(client_id=YT_ID,client_secret=YT_RAHASIA,refresh_token=_segar(),grant_type='refresh_token'))
    if not r.ok: raise RuntimeError(f"izin YouTube ditolak: {r.json().get('error_description') or r.json().get('error')}")
    RAHASIA.add(r.json()['access_token']);return r.json()['access_token']
def yt_channel(tok):
    d=requests.get('https://www.googleapis.com/youtube/v3/channels',params=dict(part='snippet',mine='true'),headers={'Authorization':'Bearer '+tok},timeout=30).json()
    return next(((c['id'],c['snippet']['title']) for c in d.get('items',[])),('','(tidak ada)'))
def _tukar(kode):
    """tukar kode Google jadi izin tersimpan -> '' kalau berhasil, atau alasan gagal"""
    kode=urllib.parse.unquote(kode.split('code=')[-1].split('&')[0]).strip();print('::add-mask::'+kode,flush=True)
    r=requests.post('https://oauth2.googleapis.com/token',timeout=30,data=dict(code=kode,client_id=YT_ID,client_secret=YT_RAHASIA,redirect_uri=PENGALIH,grant_type='authorization_code'))
    if not r.ok or not r.json().get('refresh_token'): return 'kode ditolak Google: '+str(r.json().get('error_description') or r.json().get('error') or 'tanpa refresh token')
    RAHASIA.update((r.json()['access_token'],r.json()['refresh_token']));c,n=yt_channel(r.json()['access_token'])
    if c!=CHANNEL: return 'salah channel ('+n+'), harus Ibel & Abel'
    open(KUNCI,'wb').write(_f().encrypt(r.json()['refresh_token'].encode()));kabari('✅ Izin YouTube Ibel & Abel sudah tersimpan.');print('izin tersimpan untuk',n);return ''
def _cid():
    f=os.path.join(HERE,'..','telegram_chat_id.txt');return ENV('TELEGRAM_CHAT_ID') or (open(f).read().strip() if os.path.exists(f) else '')
def izin():
    """kirim link Google ke Telegram, lalu tunggu balasan berisi alamat hasil izin di chat bot yang sama (hanya dari pemilik)"""
    B=f'https://api.telegram.org/bot{TG}/';mulai=time.time();batas=mulai+float(ENV('IZIN_MENIT') or 25)*60;lihat=set();cid=_cid()
    try: d=requests.get(B+'getUpdates',params=dict(timeout=0),timeout=30).json()
    except requests.RequestException as x: log('telegram',type(x).__name__);sys.exit(1)
    if not d.get('ok'): log('bot tidak bisa membaca pesan:',d.get('description'));sys.exit(1)
    lihat|={u['update_id'] for u in d['result']}
    u='https://accounts.google.com/o/oauth2/v2/auth?'+urllib.parse.urlencode(dict(client_id=YT_ID,redirect_uri=PENGALIH,response_type='code',scope=IZIN,access_type='offline',prompt='consent select_account'))
    kabari('🔑 Izin upload YouTube untuk IBEL & ABEL\n\n1) Buka link di bawah, pilih akun Google, lalu pilih channel IBEL & ABEL, klik Izinkan.\n2) Setelah pindah halaman, salin seluruh alamat halamannya.\n3) Tempel dan kirim alamat itu DI SINI, sebagai balasan ke bot ini. Saya menunggu 25 menit, dan pesannya langsung saya hapus setelah dibaca.\n\n'+u);print('link izin dikirim, menunggu balasan di Telegram',flush=True)
    while time.time()<batas:
        try: d=requests.get(B+'getUpdates',params=dict(timeout=20,offset=max(lihat)+1 if lihat else None),timeout=40).json()
        except requests.RequestException as x: log('telegram',type(x).__name__);time.sleep(5);continue
        if not d.get('ok'): log('telegram:',d.get('description'));time.sleep(8);continue
        for q in d['result']:
            if q['update_id'] in lihat: continue
            lihat.add(q['update_id']);m=q.get('message') or {};t=m.get('text') or ''
            if str((m.get('chat') or {}).get('id'))!=cid or 'code=' not in t: continue
            print('::add-mask::'+t.replace('\n',' '),flush=True)
            try: requests.post(B+'deleteMessage',timeout=30,data=dict(chat_id=cid,message_id=m['message_id']))
            except requests.RequestException: pass
            g=_tukar(t)
            if not g: return
            log(g);kabari('⚠️ Belum berhasil: '+g+'.\nBuka lagi link izin di atas, lalu kirim alamat barunya di sini.')
    print('waktu tunggu habis');kabari('⌛ Waktu tunggu izin YouTube Ibel & Abel habis. Minta Claude mengirim link lagi.');sys.exit(1)
def yt_unggah(video,e,t):
    tok=yt_token();c,n=yt_channel(tok)
    if c!=CHANNEL: raise RuntimeError('izin ini untuk channel lain: '+n)
    st=dict(selfDeclaredMadeForKids=True,embeddable=True,containsSyntheticMedia=True)  # serial untuk anak
    st.update(dict(privacyStatus='private',publishAt=t.astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')) if t>kini()+datetime.timedelta(minutes=20) else dict(privacyStatus='public'))
    isi=dict(snippet=dict(title=e['judul'][:100],description=e['deskripsi'][:4900],tags=e.get('tag',[]),categoryId='1',defaultLanguage='id',defaultAudioLanguage='id'),status=st);uk=str(os.path.getsize(video))
    r=requests.post('https://www.googleapis.com/upload/youtube/v3/videos',timeout=60,params=dict(uploadType='resumable',part='snippet,status'),headers={'Authorization':'Bearer '+tok,'Content-Type':'application/json; charset=UTF-8','X-Upload-Content-Type':'video/mp4','X-Upload-Content-Length':uk},data=json.dumps(isi))
    if not r.ok: raise RuntimeError(f'YouTube {r.status_code}: {r.text[:250]}')
    with open(video,'rb') as f: r=requests.put(r.headers['Location'],data=f,timeout=1800,headers={'Content-Type':'video/mp4','Content-Length':uk})
    if not r.ok: raise RuntimeError(f'YouTube {r.status_code}: {r.text[:250]}')
    return 'https://www.youtube.com/shorts/'+r.json()['id']
# ---------- Meta
def _get(p,tok=None,**k): return requests.get(f'{G}/{p}',params=dict(k,access_token=tok or META),timeout=30).json()
def meta():
    """-> (halaman {id,token}, id Instagram, catatan)"""
    H=None;I=None;C=[]
    for p in('me/accounts','me/assigned_pages') if FB else ():
        d=_get(p,FB,fields='id,name,username,access_token,tasks',limit=100)
        if 'error' in d: C.append(f"{p.split('/')[-1]}: {d['error'].get('message','')[:110]}");continue
        for x in d.get('data',[]):
            if x.get('access_token'): RAHASIA.add(x['access_token'])
            C.append(f"{p.split('/')[-1]}: {x.get('name')} tugas={','.join(x.get('tasks',[])) or '-'}")
            if x['id']==HALAMAN and x.get('access_token'): H=dict(id=x['id'],token=x['access_token'])
    for p in('me/assigned_instagram_accounts',BISNIS+'/owned_instagram_accounts',BISNIS+'/instagram_accounts') if META else ():
        for x in _get(p,fields='id,username',limit=100).get('data',[]):
            if x.get('username','').lower()==NAMA: I=I or x['id']
    return H,I,C
def fb_unggah(video,e,H):
    u=f"{G}/{H['id']}/video_reels";r=requests.post(u,timeout=60,data=dict(upload_phase='start',access_token=H['token']))
    if not r.ok: raise RuntimeError('Facebook mulai: '+r.json().get('error',{}).get('message','')[:200])
    v=r.json()['video_id']
    with open(video,'rb') as f: r=requests.post(r.json()['upload_url'],data=f,timeout=1800,headers={'Authorization':'OAuth '+H['token'],'offset':'0','file_size':str(os.path.getsize(video))})
    if not r.ok: raise RuntimeError('Facebook unggah: '+r.text[:200])
    r=requests.post(u,timeout=90,data=dict(upload_phase='finish',video_id=v,video_state='PUBLISHED',title=e['judul'][:250],description=e['caption'][:2100],access_token=H['token']))
    if not r.ok: raise RuntimeError('Facebook terbit: '+r.json().get('error',{}).get('message','')[:200])
    return 'https://www.facebook.com/reel/'+v
def ig_unggah(video,e,i):
    r=requests.post(f'{G}/{i}/media',timeout=60,data=dict(media_type='REELS',upload_type='resumable',caption=e['caption'][:2100],share_to_feed='true',thumb_offset=str(int(e.get('sampul',3)*1000)),access_token=META))
    if not r.ok: raise RuntimeError('Instagram: '+r.json().get('error',{}).get('message','')[:200])
    j=r.json()
    with open(video,'rb') as f: r=requests.post(j.get('uri') or f"https://rupload.facebook.com/ig-api-upload/v23.0/{j['id']}",data=f,timeout=1800,headers={'Authorization':'OAuth '+META,'offset':'0','file_size':str(os.path.getsize(video))})
    if not r.ok: raise RuntimeError('Instagram unggah: '+r.text[:200])
    for _ in range(50):
        time.sleep(12);s=_get(j['id'],fields='status_code,status')
        if s.get('status_code')=='FINISHED': break
        if s.get('status_code') in('ERROR','EXPIRED'): raise RuntimeError('Instagram memproses: '+str(s.get('status'))[:200])
    else: raise RuntimeError('Instagram terlalu lama memproses')
    r=requests.post(f'{G}/{i}/media_publish',timeout=90,data=dict(creation_id=j['id'],access_token=META))
    if not r.ok: raise RuntimeError('Instagram terbit: '+r.json().get('error',{}).get('message','')[:200])
    return _get(r.json()['id'],fields='permalink').get('permalink') or r.json()['id']
# ---------- jadwal
baca=lambda:json.load(open(JADWAL)) if os.path.exists(JADWAL) else []
def catat(ide,kanal,nilai):
    """simpan hasil per kanal lalu langsung dorong ke repo, supaya tidak pernah posting dobel"""
    D=baca();next(e for e in D if e['id']==ide).setdefault('hasil',{})[kanal]=nilai;json.dump(D,open(JADWAL,'w'),ensure_ascii=False,indent=1)
    if ENV('GITHUB_ACTIONS'):
        for c in('git add jadwal.json','git -c user.name=ibelabel-bot -c user.email=bot@users.noreply.github.com commit -qm "ibel abel: status posting"'): subprocess.run(c,shell=True,cwd=HERE)
        for _ in range(4):
            if subprocess.run('git pull --rebase -q origin main && git push -q origin HEAD:main',shell=True,cwd=HERE).returncode==0: return
            time.sleep(8)
        raise SystemExit('status tidak tersimpan; berhenti supaya tidak posting dobel')
def jalan():
    batas=float(ENV('TUNGGU') or 0)*60;kerja=[]
    for e in baca():
        if e.get('disetujui') is not True: print('lewati',e['id'],'(belum disetujui)');continue
        t=datetime.datetime.fromisoformat(e['tayang']);h=e.get('hasil',{});kerja+=[(t,e['id'],k) for k in('youtube','facebook','instagram') if k in e.get('kanal',('youtube','facebook','instagram')) and k not in h]
    if not kerja: print('tidak ada yang perlu diposting');return
    gagal=0;V={}
    def video(e):
        if e['id'] not in V:
            p=f"/tmp/{e['id']}.mp4";r=requests.get(e['video'],timeout=600);r.raise_for_status();open(p,'wb').write(r.content)
            if hashlib.sha256(r.content).hexdigest()!=e['sha256']: raise RuntimeError('file video tidak sama dengan yang disetujui')
            V[e['id']]=p
        return V[e['id']]
    for t,ide,k in sorted(kerja,key=lambda q:(q[2]!='youtube',q[0])):
        e=next(x for x in baca() if x['id']==ide);s=(t-kini()).total_seconds()
        if k in e.get('hasil',{}): continue
        if s>(7*86400 if k=='youtube' else batas): print(ide,k,'belum waktunya');continue
        if k!='youtube' and s<-2*86400: print(ide,k,'terlewat lebih dari 2 hari, tidak diposting');continue
        try:
            H=I=None
            if k!='youtube':
                H,I,_=meta()
                if not(H if k=='facebook' else I): print(ide,k,'akun belum terhubung');continue
                if s>0: print('menunggu',round(s/60),'menit',flush=True);time.sleep(s+3)
            elif not _segar(): print('youtube: izin belum ada');continue
            v=video(e);catat(ide,k,'sedang diproses')
            l=yt_unggah(v,e,t) if k=='youtube' else fb_unggah(v,e,H) if k=='facebook' else ig_unggah(v,e,I);catat(ide,k,l);print(ide,k,l);kabari(f"{'🗓️ Terjadwal' if k=='youtube' and t>kini()+datetime.timedelta(minutes=20) else '✅ Tayang'} · {e['judul']}\n{k.capitalize()}: {l}"+(f"\nTayang otomatis {t:%d/%m %H:%M} WIB" if k=='youtube' and t>kini()+datetime.timedelta(minutes=20) else ''))
        except Exception as x: gagal+=1;log(ide,k,x);kabari(f"⚠️ Ibel & Abel · {k} gagal: {bersih(x)[:200]}\nCek dulu apakah sudah tayang sebelum mengulang.")
    if gagal: sys.exit(1)
def cek():
    try: print('YouTube:',yt_channel(yt_token())[1] if _segar() else 'izin belum ada')
    except Exception as x: log('YouTube:',x)
    V=[e['hasil']['youtube'].split('/')[-1] for e in baca() if str(e.get('hasil',{}).get('youtube','')).startswith('http')]
    if V and _segar():
        for v in requests.get('https://www.googleapis.com/youtube/v3/videos',params=dict(part='snippet,status,contentDetails,processingDetails',id=','.join(V[-20:])),headers={'Authorization':'Bearer '+yt_token()},timeout=30).json().get('items',[]):
            t=v['status'];print('Video YT:',v['snippet']['title'],'|',t.get('uploadStatus'),'|',t.get('privacyStatus'),'| tayang',t.get('publishAt','-'),'| anak',t.get('madeForKids'),'| AI',t.get('containsSyntheticMedia'),'|',v['contentDetails'].get('duration'),v['contentDetails'].get('definition'),'| proses',v.get('processingDetails',{}).get('processingStatus'),'| ditolak',t.get('rejectionReason') or t.get('failureReason') or '-')
    for n,t in(('Facebook',FB),('Instagram',META)): print(f'Izin token {n}:',', '.join(sorted(p['permission'] for p in _get('me/permissions',t).get('data',[]) if p.get('status')=='granted')) if t else 'token belum ada')
    H,I,C=meta();print('Halaman Facebook:','TERHUBUNG' if H else 'belum terjangkau');print('Instagram @'+NAMA+':','TERHUBUNG' if I else 'belum terjangkau')
    for x in C: log(' -',x)
if __name__=='__main__': dict(cek=cek,izin=izin,jalan=jalan)[sys.argv[1].strip().lower()]()
