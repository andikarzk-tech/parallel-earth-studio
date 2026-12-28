"""Deutscheasy harian: ambil naskah berikutnya -> buat video Doni -> kirim ke Telegram dengan caption siap salin.
Bank naskah dulu (sudah diperiksa); kalau habis, Gemini menulis naskah baru dan memeriksanya sekali lagi."""
import datetime,html,json,os,random,re,sys,time
import requests
import engine as e
HERE=e.HERE;RIW=os.path.join(HERE,'riwayat.json');ENV=lambda k:os.environ.get(k,'').strip()
KEY,TG=ENV('GEMINI_API_KEY'),ENV('TELEGRAM_BOT_TOKEN');UJI=ENV('MODE').startswith('preview');HARI=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7))).strftime('%Y-%m-%d')
log=lambda *a:print(*[str(x).replace(KEY or '\0','***').replace(TG or '\0','***') for x in a],flush=True)
BATAS=time.time()+420   # paling lama 7 menit untuk Gemini, setelah itu pakai naskah lama
def gemini(prompt,suhu):
    if not KEY or time.time()>BATAS: return None
    H={'x-goog-api-key':KEY};U='https://generativelanguage.googleapis.com/v1beta/'
    try: N=[m['name'] for m in requests.get(U+'models',params={'pageSize':200},headers=H,timeout=30).json().get('models',[]) if 'generateContent' in m.get('supportedGenerationMethods',[])]
    except Exception as x: log('daftar model gagal',x);N=[]
    N=[n for n in N if 'flash' in n and not any(b in n for b in('image','tts','audio','live','embedding','vision','robotics','computer'))];N.sort(key=lambda n:(float((re.findall(r'(\d+(?:\.\d+)?)',n) or [0])[0]),'lite' not in n,'preview' not in n),reverse=True)
    for m in (N or ['models/gemini-2.5-flash'])[:4]:
        for _ in range(2):
            if time.time()>BATAS: return None
            try:
                q=requests.post(U+m+':generateContent',headers=H,timeout=90,json={'contents':[{'role':'user','parts':[{'text':prompt}]}],'generationConfig':{'temperature':suhu}})
                if q.status_code==429: log(m,'jatah habis (429)');time.sleep(12);continue
                q.raise_for_status();return ''.join(p.get('text','') for p in q.json()['candidates'][0]['content']['parts'])
            except Exception as x: log(m,'gagal',str(x)[:150]);time.sleep(5)
PROMO=['Mau belajar bareng tutor dari nol? Chat Deutscheasy, lesnya online.','Materi di sini gratis. Kalau mau lebih terarah, ada les privat online di Deutscheasy. Chat aja, ya.',
 'Lagi persiapan Ausbildung, kuliah, atau kerja di Jerman? Belajar bareng tutor di Deutscheasy, online dari mana saja.','Butuh teman latihan bicara? Tutor Deutscheasy siap bantu lewat les online. Chat dulu juga boleh.']
LARANG=re.compile(r'dijamin|pasti (lolos|lulus|diterima)|gaji|gratis|nomor satu|terbaik|testimoni|\d+ ?(siswa|orang) sudah|visa',re.I)
def periksa(ep):
    """-> daftar masalah (kosong = lolos)"""
    X=[];B=ep['baris'];J=[b['jenis'] for b in B]
    if ep['seri'] not in e.SERI: X.append('seri tidak dikenal')
    if not J or J[0]!='h' or J.count('h')!=1 or J[-1]!='u' or J.count('u')!=1: X.append('susunan harus h ... u')
    if not 1<=sum(b['jenis']=='d' and not b['salah'] for b in B)<=3: X.append('butuh 1-3 kalimat Jerman yang benar')
    if not 4<=len(B)<=7: X.append('jumlah baris 4-7')
    for b in B:
        if b['jenis']=='u': continue
        if b['pose'] not in e.doni.POSE: X.append('pose '+b['pose'])
        if len(b['teks'])>(75 if b['jenis']=='d' else 110): X.append('terlalu panjang: '+b['teks'])
        if b['teks'].count('*')%2: X.append('bintang ganjil')
        if b['jenis']=='h' and len(b['layar'])>38: X.append('teks hook kepanjangan')
    if any(e.ikon(n) is None for n in ep['ikon']): X.append('ikon tidak ada')
    if len(ep.get('tagar',[]))!=5 or '#deutscheasy' not in ep['tagar']: X.append('harus 5 tagar termasuk #deutscheasy')
    if not 20<len(ep.get('caption',''))<260: X.append('caption')
    if LARANG.search(json.dumps(ep,ensure_ascii=False)): X.append('ada klaim terlarang')
    return X
def naskah_baru(bank,riw):
    contoh=open(os.path.join(HERE,'bank.txt'),encoding='utf8').read();lama=sorted({x for r in riw for x in r.get('de',[])}|{b['teks'] for p in bank for b in p['baris'] if b['jenis']=='d'});seri=random.choice([s for s in e.SERI if not riw or s!=riw[-1]['seri']]);salah=''
    for n in range(4):
        t=gemini(f"""Kamu guru bahasa Jerman level A1-A2 untuk orang Indonesia yang mau Ausbildung, kuliah, atau kerja di Jerman.
Tulis SATU naskah video pendek baru untuk seri "{seri}", dibawakan tokoh kartun Doni. Ikuti persis format dan gaya contoh ini:

{contoh[:5200]}

ATURAN: hanya format itu, tanpa penjelasan. id = satu kata unik huruf kecil. Bahasa Indonesia santai dan jelas. Kalimat Jerman harus benar 100% dan dipakai penutur asli. Kata Jerman di baris i dan h diapit *bintang*.
Angka ditulis dengan huruf di kalimat yang diucapkan. Susunan: h, lalu 2-5 baris i/d, lalu u, c, t. Tepat 5 tagar termasuk #deutscheasy. Teks hook maksimal 34 huruf.
Pose: {', '.join(e.doni.POSE)}. Ikon: {', '.join(sorted(f[:-4] for f in os.listdir(os.path.join(HERE,'ikon'))))}.
Jangan memberi janji (lulus, diterima, gaji, visa) dan jangan mengarang fakta hukum atau angka tentang Jerman.
JANGAN mengulang kalimat ini: {' / '.join(lama)[-5000:]}
{salah}""",.9)
        if not t: break
        try:
            f='/tmp/baru.txt';open(f,'w',encoding='utf8').write(re.sub(r'```\w*','',t));ep=e.baca_bank(f)[0];X=periksa(ep)
            if any(p['id']==ep['id'] for p in bank): ep['id']+=HARI
            if any(b['jenis']=='d' and b['teks'] in lama for b in ep['baris']): X.append('kalimat sudah pernah dipakai')
        except Exception as x: X=['format rusak '+str(x)[:80]]
        if not X:
            c=gemini('Kamu penguji bahasa Jerman (penutur asli) yang sangat teliti. Periksa naskah ini: ejaan, tata bahasa, arti Indonesia, dan kebenaran penjelasannya. Baris "d!" memang sengaja salah, periksa apakah benar-benar salah atau janggal. Jawab baris pertama hanya LOLOS atau GAGAL, baris kedua alasannya.\n\n'+t,.1) or 'GAGAL tidak terperiksa'
            if c.strip().upper().startswith('LOLOS'): return ep
            X=[c[:300]]
        log('naskah ditolak',X);salah='Percobaan sebelumnya ditolak karena: '+'; '.join(X)
    return None
def pilih(bank,riw):
    if ENV('EPISODE'):
        ep=next((p for p in bank if p['id']==ENV('EPISODE')),None)
        if ep: return ep,'bank'
    pakai=[r['id'] for r in riw];sisa=[p for p in bank if p['id'] not in pakai]
    if sisa and not ENV('NASKAH_BARU'): return next((p for p in sisa if not riw or p['seri']!=riw[-1]['seri']),sisa[0]),'bank'
    ep=naskah_baru(bank,riw)
    if ep: return ep,'baru'
    return min(bank,key=lambda p:max([i for i,x in enumerate(pakai) if x==p['id']] or [-1])),'ulang'
def kirim(ep,out,T,asal,sisa,no=0,pesan=''):
    cid=ENV('TELEGRAM_CHAT_ID');f=os.path.join(HERE,'..','telegram_chat_id.txt')
    if not cid and os.path.exists(f): cid=open(f).read().strip()
    if not(TG and cid): log('Telegram belum diatur');return False
    A=f'https://api.telegram.org/bot{TG}/';de=[f"• {b['teks']} = {b['arti']}" for b in ep['baris'] if b['jenis']=='d' and not b['salah']]
    cap=f"🇩🇪 <b>DEUTSCHEASY</b> · {ep['seri']}{' · UJI COBA' if UJI else ''}\n{HARI} · {T:.0f} detik\n\n"+html.escape('\n'.join(de))+('\n\n⚠️ Naskah baru buatan AI. Minta tutor mengecek kalimat Jermannya sebelum diposting.' if asal=='baru' else '')+(f'\n\nSisa naskah siap pakai: {sisa}' if asal=='bank' and sisa<=7 else '')+pesan+'\n\nTikTok & fanspage Facebook: posting manual. Nyalakan label "konten buatan AI".'
    with open(out,'rb') as v: q=requests.post(A+'sendVideo',timeout=300,data=dict(chat_id=cid,caption=cap[:1024],parse_mode='HTML',supports_streaming='true',width=1080,height=1920),files={'video':(f"deutscheasy_{ep['id']}.mp4",v,'video/mp4')})
    log('telegram',q.status_code,'' if q.ok else q.text[:200])
    if q.ok: requests.post(A+'sendMessage',timeout=60,data=dict(chat_id=cid,parse_mode='HTML',text='<pre>'+html.escape(ep['caption']+'\n\n'+PROMO[no%len(PROMO)]+'\nSuara & animasi: AI\n\n'+' '.join(ep['tagar']))+'</pre>'))
    return q.ok
def tunggal(): return json.load(open(RIW)) if os.path.exists(RIW) else []
def cek(bank):
    for p in bank:
        if periksa(p): print(p['id'],periksa(p))
    assert len({p['id'] for p in bank})==len(bank);print(len(bank),'naskah')
def siapkan(out):
    """tahap 1: pilih naskah, buat suara dan garis waktu untuk Blender"""
    import tiga_d
    bank=e.baca_bank();riw=tunggal();ep,asal=pilih(bank,riw);pakai=[r['id'] for r in riw];log(HARI,ep['id'],ep['seri'],asal)
    T=tiga_d.siapkan(ep,out,len(riw));json.dump(dict(ep=ep,asal=asal,no=len(riw),tanggal=HARI,durasi=T,sisa=len([p for p in bank if p['id'] not in pakai])-1),open(out+'/ep.json','w'),ensure_ascii=False)
def selesai(out,frames):
    """tahap 3: rakit video 3D (atau 2D kalau gambar 3D tidak lengkap), kirim ke Telegram, catat"""
    global HARI
    import tiga_d
    D=json.load(open(out+'/ep.json'));ep,no,HARI=D['ep'],D['no'],D['tanggal'];G=json.load(open(out+'/garis.json'));video=f"{out}/{HARI}_{ep['id']}.mp4";T=D['durasi'];teks=ENV('TEKS')!='tidak'
    kurang=[f for f in range(G['frame']) if not os.path.exists(f'{frames}/{f:04d}.png')];tiga=not kurang
    if tiga: tiga_d.rakit(out,frames,video,teks=teks)
    else: log('gambar 3D kurang',len(kurang),'-> pakai versi 2D');e.FPS=30;T,_=e.buat(ep,video,no=no,teks=teks)
    log('video','3D' if tiga else '2D',round(T,1),'detik',round(os.path.getsize(video)/1e6,1),'MB')
    # hanya naskah dari bank (sudah diperiksa) yang diposting otomatis; naskah baru buatan AI dan ulangan menunggu Andika
    catatan,terposting='',0
    if not UJI and teks and D['asal']=='bank':
        import sosmed
        catatan,terposting=sosmed.unggah(video,ep,no)
    elif not UJI: catatan='Tidak diposting otomatis. Cek dulu, lalu unggah manual.'
    ok=kirim(ep,video,T,D['asal'],D['sisa'],no,('' if tiga else '\n\n⚠️ Render 3D gagal hari ini, jadi ini versi 2D.')+('\n\n'+html.escape(catatan) if catatan else ''))
    if (ok or terposting) and not UJI:
        riw=tunggal();riw.append(dict(tanggal=HARI,id=ep['id'],seri=ep['seri'],asal=D['asal'],de=[b['teks'] for b in ep['baris'] if b['jenis']=='d']));json.dump(riw,open(RIW,'w'),ensure_ascii=False,indent=1)
    if TG and not ok: sys.exit(1)
if __name__=='__main__':
    if '--cek' in sys.argv: cek(e.baca_bank())
    elif sys.argv[1]=='siapkan': siapkan(sys.argv[2])
    else: selesai(sys.argv[2],sys.argv[3])
