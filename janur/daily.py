"""Janur Digital Undangan — 1 video promosi per hari (IG Reels, FB Reels, TikTok).

Alur: pilih format (rotasi, tidak pernah sama 2 hari berturut-turut) -> Gemini menulis hook, teks layar & caption
-> rekam halaman demo di janurdigital.github.io (Playwright) -> rakit video 1080x1920 dengan FFmpeg + musik
buatan sendiri (bebas royalti) -> kirim ke Telegram untuk dicek Andika, lalu diposting.

Env: GEMINI_API_KEY, TELEGRAM_BOT_TOKEN, (opsional) TELEGRAM_CHAT_ID, CF_ACCOUNT_ID, CF_API_TOKEN,
     JD_FORMAT (paksa satu format), MODE (auto | preview = tidak dicatat di riwayat)
Uji lokal: JD_SITE=http://localhost:8000  JD_FONT_CSS=/path/fonts.css  (font Google diganti file lokal)
"""
import os, re, json, time, math, random, wave, html, shutil, datetime, subprocess
import requests
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'out')
TMP = os.path.join(ROOT, 'tmp')
HIST = os.path.join(ROOT, 'history.json')
CHAT_FILE = os.path.join(os.path.dirname(ROOT), 'telegram_chat_id.txt')
SITE = os.environ.get('JD_SITE', 'https://janurdigital.github.io').rstrip('/')
FONT_CSS = os.environ.get('JD_FONT_CSS', '')
KEY = os.environ.get('GEMINI_API_KEY', '').strip()
TG = os.environ.get('TELEGRAM_BOT_TOKEN', '').strip()
MODE = (os.environ.get('MODE') or 'auto').lower()
WIB = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=7)
DAY = f'{WIB:%Y-%m-%d}'
W, H = 1080, 1920
SX, SY, SW, SH = 180, 400, 720, 1280          # layar HP di dalam video
FPS = 30

FORMATS = ['demo', 'cetak_digital', 'pov', 'fitur', 'pilih_tema', 'tips', 'bts']
NAMA_FORMAT = {'demo': 'Demo scroll', 'cetak_digital': 'Cetak vs Digital', 'pov': 'POV tamu', 'fitur': 'Fitur 5 detik',
               'pilih_tema': 'Pilih tema', 'tips': 'Tips pernikahan', 'bts': 'Behind the scene'}
FITUR = {   # id: (selector bagian halaman, demo yang dipakai, deskripsi untuk penulis)
    'maps': ('section[aria-label="Waktu dan tempat"]', None, 'tombol Google Maps: tamu tinggal klik, langsung diarahkan ke lokasi acara'),
    'rsvp': ('section[aria-label="Konfirmasi kehadiran"]', None, 'konfirmasi kehadiran: tamu isi nama & jumlah tamu, terkirim langsung ke WhatsApp mempelai'),
    'amplop': ('section[aria-label="Amplop digital"]', None, 'amplop digital: nomor rekening tampil rapi dan bisa disalin sekali ketuk'),
    'countdown': ('section[aria-label="Hitung mundur"]', None, 'hitung mundur hari, jam, menit, detik menuju hari pernikahan'),
    'galeri': ('section[aria-label="Galeri"]', 'contoh-premium', 'galeri foto prewedding (paket Premium)'),
    'nama': (None, None, 'nama tamu tertulis di sampul setiap undangan, dibuat dari link khusus per tamu'),
    'kalender': ('section[aria-label="Waktu dan tempat"]', None, 'tombol simpan ke kalender HP supaya tamu tidak lupa tanggalnya'),
}
DEMOS = ['contoh-jawa', 'contoh-premium', 'contoh-modern']
BANNED = re.compile(r'(laris|terlaris|testimoni|ribuan|ratusan|puluhan|pelanggan puas|dipercaya|best ?seller|nomor ?1|#1\b|terbaik di|'
                    r'paling murah|termurah|gratis selamanya|dijamin|garansi|viral)', re.I)


def log(*a):
    print(*[re.sub(r'(key=|bot)[A-Za-z0-9:_-]{20,}', r'\1***', str(x)) for x in a], flush=True)


# ---------------- riwayat & harga ----------------
def history():
    try:
        return json.load(open(HIST, encoding='utf-8'))
    except Exception:
        return []


def pick_format(hist):
    forced = os.environ.get('JD_FORMAT', '').strip()
    if forced in FORMATS:
        return forced
    last = hist[-1]['format'] if hist else FORMATS[-1]
    i = (FORMATS.index(last) + 1) % len(FORMATS) if last in FORMATS else 0
    return FORMATS[i]


def prices():
    """Harga dibaca langsung dari tema/paket.js di situs, supaya video tidak pernah memakai harga yang salah."""
    info = {'basic': 79000, 'premium': 129000, 'eksklusif': 199000, 'promo': 0, 'sampai': ''}
    try:
        js = requests.get(SITE + '/tema/paket.js', timeout=30).text
        for pid in ('basic', 'premium', 'eksklusif'):
            m = re.search(r'id:\s*"%s"[^}]*?harga:\s*(\d+)' % pid, js, re.S)
            if m:
                info[pid] = int(m.group(1))
        m = re.search(r'promoNominal:\s*(\d+)', js)
        s = re.search(r'promoSampai:\s*"(\d{4}-\d{2}-\d{2})"', js)
        if m and s and DAY <= s.group(1):
            info['promo'], info['sampai'] = int(m.group(1)), s.group(1)
    except Exception as e:
        log('paket.js tidak terbaca, pakai harga cadangan:', e)
    return info


def rp(n):
    return 'Rp' + f'{n:,}'.replace(',', '.')


def tgl_id(iso):
    bulan = 'Januari Februari Maret April Mei Juni Juli Agustus September Oktober November Desember'.split()
    y, m, d = map(int, iso.split('-'))
    return f'{d} {bulan[m - 1]} {y}'


def price_detail(p):
    d = p['promo']
    t = (f"Basic {rp(p['basic'] - d)}, Premium {rp(p['premium'] - d)}, Eksklusif {rp(p['eksklusif'] - d)}")
    if d:
        t += f" (harga promo pembukaan sampai {tgl_id(p['sampai'])}; normal {rp(p['basic'])} / {rp(p['premium'])} / {rp(p['eksklusif'])})"
    return t + f". \"Mulai {rp(p['basic'] - d)}\" HANYA boleh untuk paket Basic, jangan dikaitkan dengan Premium/foto/galeri/musik."


def price_text(p):
    mulai = p['basic'] - p['promo']
    if p['promo']:
        return f"mulai {rp(mulai)} (promo pembukaan sampai {tgl_id(p['sampai'])}, harga normal {rp(p['basic'])})"
    return f'mulai {rp(mulai)}'


# ---------------- naskah ----------------
PROMPT = """Kamu copywriter media sosial untuk "Janur Digital Undangan", jasa undangan pernikahan digital (link web, dibuka di HP,
disebar lewat WhatsApp) dari Kabupaten Semarang, Jawa Tengah. Penonton: calon pengantin & keluarganya di Indonesia.
Tulis teks untuk 1 video vertikal 15-20 detik format "{fmt}".
{brief}

FAKTA YANG BOLEH DIPAKAI (jangan menambah fakta lain):
- 2 tema: Jawa Klasik (hijau tua & emas) dan Modern Minimalis (krem & hijau).
- Fitur: nama tamu di setiap undangan, hitung mundur, Google Maps, simpan ke kalender, konfirmasi hadir via WhatsApp,
  amplop digital, link khusus per tamu. Paket Premium: foto, galeri, musik latar.
- Harga per paket: {harga}. Undangan jadi maksimal 1x24 jam setelah pembayaran terkonfirmasi. Pesan & bayar QRIS lewat link di bio / WhatsApp.

ATURAN WAJIB:
- Bahasa Indonesia santai, hangat, sopan. Boleh 1 emoji per teks, tidak wajib.
- DILARANG: klaim jumlah pelanggan/order, testimoni, kata laris/terlaris/terbaik/termurah/dijamin/viral, harga pesaing,
  angka apa pun selain harga di atas, "1x24 jam", dan tanggal promo.
- Hook <= 7 kata, harus bikin berhenti scroll di 1 detik pertama. Tiap baris teks layar <= 9 kata. CTA <= 6 kata.
- Hindari mirip hook lama ini: {old}

Balas HANYA JSON:
{{"hook": "...", "lines": ["...", "...", "..."], "cta": "...", "caption": "2-3 kalimat, ajak chat WA / cek link di bio", "hashtags": ["#...", "..."]}}
lines berisi {n} teks. hashtags 3-5 buah."""

BRIEF = {
    'demo': 'Layar HP men-scroll undangan contoh paket Premium dari sampul sampai RSVP. Teks layar menyebut fitur yang sedang terlihat, berurutan: sampul & foto, waktu & lokasi, hitung mundur & galeri, konfirmasi hadir.',
    'cetak_digital': 'Perbandingan undangan cetak vs undangan digital (tanpa angka harga cetak). Tiap baris berbentuk "Cetak: ... · Digital: ...", soal kepraktisan, waktu, menyebar, dan fitur. Layar HP menampilkan undangan digital tema Jawa.',
    'pov': 'POV: penonton adalah tamu yang menerima undangan dari sahabatnya lewat WhatsApp. Hook diawali "POV:". Baris berikutnya reaksi/pengalaman tamu saat membuka undangan (namanya tertulis, musik, lokasi tinggal klik).',
    'fitur': 'Jelaskan SATU fitur saja dengan cepat: {fitur}. Hook menyebut manfaatnya. Baris menjelaskan cara kerjanya dari sisi tamu dan mempelai.',
    'pilih_tema': 'Tiga desain ditampilkan berurutan: 1 Jawa Klasik, 2 Jawa Klasik + foto (Premium), 3 Modern Minimalis. Hook mengajak penonton memilih & komentar angkanya. lines: 1 baris saja berisi ajakan komentar.',
    'tips': 'Tips ringan seputar persiapan menyebar undangan pernikahan (etika, waktu sebar, daftar tamu, konfirmasi hadir). Hook berupa janji tips. Tiap baris = 1 tips singkat. Promosi hanya halus di CTA.',
    'bts': 'Behind the scene: pemesan mengisi form data di HP, lalu data itu berubah jadi undangan jadi. Teks layar menjelaskan langkah: isi data, lihat pratinjau, kirim ke WA & bayar QRIS, undangan jadi.',
}
N_LINES = {'pilih_tema': 1}

FALLBACK = {
    'demo': [{'hook': 'Undangan nikah yang dibuka tamu di HP', 'lines': ['Nama tamu tertulis di sampulnya', 'Lokasi tinggal klik, langsung ke Maps', 'Hitung mundur & galeri foto', 'Konfirmasi hadir langsung ke WhatsApp'], 'cta': 'Cek contohnya di link bio'}],
    'cetak_digital': [{'hook': 'Masih bingung: cetak atau digital?', 'lines': ['Cetak: diantar satu-satu · Digital: 1 link via WA', 'Cetak: denah di kertas · Digital: tinggal klik Maps', 'Cetak: tunggu kabar · Digital: konfirmasi hadir otomatis'], 'cta': 'Pilih yang praktis, chat WA'}],
    'pov': [{'hook': 'POV: sahabatmu kirim undangan ini', 'lines': ['Namamu tertulis di sampulnya', 'Tinggal klik, langsung ke lokasi', 'Konfirmasi hadir cukup sekali ketuk'], 'cta': 'Mau yang begini? Chat WA'}],
    'fitur': [{'hook': 'Tamu nggak bakal nyasar lagi', 'lines': ['Tinggal ketuk tombol di undangan', 'Langsung terbuka di aplikasi peta', 'Tanpa kirim share-lock satu per satu'], 'cta': 'Pesan lewat link di bio'}],
    'pilih_tema': [{'hook': 'Kamu pilih yang mana: 1, 2, atau 3?', 'lines': ['Tulis angkanya di komentar ya 👇'], 'cta': 'Lihat semua contoh di bio'}],
    'tips': [{'hook': '3 tips sebar undangan tanpa drama', 'lines': ['Sebar 3-4 minggu sebelum hari H', 'Tulis nama tamu satu per satu', 'Minta konfirmasi hadir lebih awal'], 'cta': 'Undangan digital, chat WA'}],
    'bts': [{'hook': 'Dari isi form jadi undangan', 'lines': ['Isi data mempelai di HP', 'Lihat pratinjaunya langsung', 'Kirim ke WA & bayar QRIS', 'Undangan jadi, siap disebar'], 'cta': 'Coba isi form di link bio'}],
}


def check(cfg, fmt, p):
    n = N_LINES.get(fmt, 3)
    lines = [str(x).strip() for x in cfg.get('lines', []) if str(x).strip()]
    assert n <= len(lines) <= n + 1, f'jumlah lines {len(lines)}'
    hook, cta = str(cfg.get('hook', '')).strip(), str(cfg.get('cta', '')).strip()
    assert hook and cta and len(hook.split()) <= 8 and len(cta.split()) <= 7, 'hook/cta terlalu panjang'
    assert all(len(x.split()) <= (14 if fmt == 'cetak_digital' else 10) for x in lines), 'baris terlalu panjang'
    blob = ' '.join([hook, cta, *lines, str(cfg.get('caption', ''))])
    assert not BANNED.search(blob), 'kata terlarang: ' + BANNED.search(blob).group(0)
    allowed = [rp(p['basic'] - p['promo']), rp(p['basic']), rp(p['premium'] - p['promo']), rp(p['premium']),
               rp(p['eksklusif'] - p['promo']), rp(p['eksklusif']), '1x24', '1 x 24', '24 jam']
    if p['sampai']:
        allowed += [tgl_id(p['sampai']), tgl_id(p['sampai']).replace(' Desember ', ' Des ')]
    rest = blob
    for a in sorted(allowed, key=len, reverse=True):
        rest = rest.replace(a, '')
    rest = re.sub(r'\b1\b', '', rest)                 # "1 link", "1 klik"
    if fmt == 'pilih_tema':
        rest = re.sub(r'\b[123]\b', '', rest)
    if fmt == 'tips':
        rest = re.sub(r'\b\d\b', '', rest)          # "3 tips", "3-4 minggu" untuk tips umum
    assert not re.search(r'\d', rest), 'ada angka yang tidak diizinkan'
    harga = {'basic': (rp(p['basic'] - p['promo']), rp(p['basic'])), 'premium': (rp(p['premium'] - p['promo']), rp(p['premium'])),
             'eksklusif': (rp(p['eksklusif'] - p['promo']), rp(p['eksklusif']))}
    for kal in re.split(r'(?<=[.!?\n])\s+', blob):
        low = kal.lower()
        for pk, (h1, h2) in harga.items():
            lain = [x for k2, v in harga.items() if k2 != pk for x in v if x not in (h1, h2)]
            if pk in low and any(x in kal for x in lain) and h1 not in kal and h2 not in kal:
                raise AssertionError(f'harga tidak cocok dengan paket {pk}: "{kal[:80]}"')
        if re.search(r'foto|galeri|musik', low) and harga['basic'][0] in kal and 'basic' not in low and 'premium' not in low:
            raise AssertionError('harga Basic dipakai untuk fitur Premium')
    tags = [t if t.startswith('#') else '#' + t for t in cfg.get('hashtags', []) if str(t).strip()][:5]
    return {'hook': hook, 'lines': lines[:n + 1], 'cta': cta, 'caption': str(cfg.get('caption', '')).strip(),
            'hashtags': [re.sub(r'[^#\w]', '', t) for t in tags] or ['#undangandigital', '#undanganpernikahan', '#janurdigital']}


def gemini(prompt):
    if not KEY:
        return None
    try:
        r = requests.get('https://generativelanguage.googleapis.com/v1beta/models', params={'pageSize': 200}, headers={'x-goog-api-key': KEY}, timeout=30)
        names = [m['name'] for m in r.json().get('models', []) if 'generateContent' in m.get('supportedGenerationMethods', [])]
    except Exception as e:
        log('daftar model gagal', e); names = []
    bad = ('image', 'tts', 'audio', 'live', 'embedding', 'vision', 'learnlm', 'gemma', 'robotics', 'computer')
    flash = [n for n in names if 'flash' in n and not any(b in n for b in bad)]
    flash.sort(key=lambda n: (float((re.findall(r'(\d+(?:\.\d+)?)', n) or [0])[0]), 'lite' not in n, 'preview' not in n), reverse=True)
    for model in (flash or ['models/gemini-2.5-flash'])[:4]:
        for attempt in range(2):
            try:
                r = requests.post(f'https://generativelanguage.googleapis.com/v1beta/{model}:generateContent', headers={'x-goog-api-key': KEY}, timeout=120,
                                  json={'contents': [{'role': 'user', 'parts': [{'text': prompt}]}],
                                        'generationConfig': {'temperature': 1.0, 'responseMimeType': 'application/json'}})
                if r.status_code == 429:
                    time.sleep(30); continue
                r.raise_for_status()
                txt = r.json()['candidates'][0]['content']['parts'][0]['text']
                return json.loads(txt[txt.find('{'):txt.rfind('}') + 1])
            except Exception as e:
                log(f'{model} gagal: {str(e)[:150]}'); time.sleep(5)
    return None


def cloudflare(prompt):
    acc, tok = os.environ.get('CF_ACCOUNT_ID', '').strip(), os.environ.get('CF_API_TOKEN', '').strip()
    if not (acc and tok):
        return None
    try:
        r = requests.post(f'https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/@cf/meta/llama-3.3-70b-instruct-fp8-fast', timeout=150,
                          headers={'Authorization': f'Bearer {tok}'},
                          json={'messages': [{'role': 'system', 'content': 'Balas hanya JSON valid.'}, {'role': 'user', 'content': prompt}], 'max_tokens': 800})
        res = (r.json().get('result') or {}).get('response')
        return res if isinstance(res, dict) else json.loads(str(res)[str(res).find('{'):str(res).rfind('}') + 1])
    except Exception as e:
        log('cloudflare gagal', str(e)[:150]); return None


def write_script(fmt, fitur, p, hist):
    old = '; '.join(h.get('hook', '') for h in hist[-20:]) or '-'
    brief = BRIEF[fmt].format(fitur=FITUR[fitur][2] if fitur else '')
    prompt = PROMPT.format(fmt=NAMA_FORMAT[fmt], brief=brief, harga=price_detail(p), old=old, n=N_LINES.get(fmt, 3))
    for writer in (gemini, gemini, cloudflare):
        cfg = writer(prompt)
        if not cfg:
            continue
        try:
            return check(cfg, fmt, p), writer.__name__
        except AssertionError as e:
            log('naskah ditolak:', e)
            prompt += f'\n\nPERHATIAN: versi sebelumnya ditolak karena "{e}". Perbaiki.'
    pool = FALLBACK[fmt]
    cfg = dict(random.choice(pool))
    cfg['caption'] = (f"Undangan pernikahan digital, tinggal sebar lewat WhatsApp. Harga {price_text(p)}. "
                      "Lihat contohnya & pesan lewat link di bio ✨")
    cfg['hashtags'] = ['#undangandigital', '#undanganpernikahan', '#undanganonline', '#weddingindonesia', '#janurdigital']
    return check(cfg, fmt, p), 'cadangan'


# ---------------- rekam halaman (Playwright) ----------------
CARD_CSS = """
*{box-sizing:border-box;margin:0}
html,body{background:transparent;width:1080px}
body{font-family:Jost,system-ui,sans-serif;display:flex;justify-content:center;padding:0 70px}
.c{display:inline-block;text-align:center;border-radius:28px;padding:26px 40px;line-height:1.18;max-width:940px;text-wrap:balance}
.hook{background:#f5efe2;color:#16302a;font-weight:600;font-size:68px;box-shadow:0 18px 40px rgba(0,0,0,.35)}
.line{background:rgba(22,48,42,.92);color:#f5efe2;font-weight:500;font-size:54px;border:2px solid rgba(200,165,90,.7)}
.line b{color:#e3cf9d;font-weight:600}
.cta{background:#c8a55a;color:#16302a;font-weight:600;font-size:60px;border-radius:999px;padding:24px 54px}
.badge{background:#c8a55a;color:#16302a;font-weight:600;font-size:64px;border-radius:999px;padding:16px 48px}
"""
FRAME_HTML = """<!DOCTYPE html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Great+Vibes&family=Jost:wght@400;500;600&display=swap" rel="stylesheet">
<style>
*{margin:0;box-sizing:border-box} html,body{width:1080px;height:1920px;background:transparent;overflow:hidden}
.bg{position:absolute;inset:0;background-color:#16302a;
 background-image:radial-gradient(70% 45% at 50% 50%,rgba(200,165,90,.16),transparent 70%),url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='84' height='84' viewBox='0 0 56 56'%3E%3Cg fill='none' stroke='%23c8a55a' stroke-opacity='.12' stroke-width='1'%3E%3Cellipse cx='28' cy='14' rx='7' ry='12'/%3E%3Cellipse cx='28' cy='42' rx='7' ry='12'/%3E%3Cellipse cx='14' cy='28' rx='12' ry='7'/%3E%3Cellipse cx='42' cy='28' rx='12' ry='7'/%3E%3Ccircle cx='28' cy='28' r='2'/%3E%3C/g%3E%3C/svg%3E");
 clip-path:path(evenodd,'M0 0H1080V1920H0Z M{x1} {y0}H{x2}A{r} {r} 0 0 1 {xr} {y1}V{y2}A{r} {r} 0 0 1 {x2} {yb}H{x1}A{r} {r} 0 0 1 {xl} {y2}V{y1}A{r} {r} 0 0 1 {x1} {y0}Z')}
.ph{position:absolute;left:{fx}px;top:{fy}px;width:{fw}px;height:{fh}px;border-radius:{fr}px;border:14px solid #0c1a16;
 box-shadow:0 0 0 2px rgba(200,165,90,.75),0 30px 80px rgba(0,0,0,.55)}
.brand{position:absolute;left:0;right:0;top:1712px;text-align:center;color:#c8a55a;font-family:'Great Vibes',cursive;font-size:84px;line-height:1}
.url{position:absolute;left:0;right:0;top:1808px;text-align:center;color:#e3cf9d;font-family:Jost,sans-serif;font-size:34px;letter-spacing:.06em}
.note{position:absolute;left:0;right:0;top:1862px;text-align:center;color:rgba(245,239,226,.55);font-family:Jost,sans-serif;font-size:24px;letter-spacing:.12em;text-transform:uppercase}
</style></head><body><div class="bg"></div><div class="ph"></div>
<p class="brand">Janur Digital</p><p class="url">janurdigital.github.io · Chat WA</p><p class="note">Contoh desain · nama fiktif</p></body></html>"""


def frame_html():
    r = 34
    v = dict(x1=SX + r, x2=SX + SW - r, xr=SX + SW, xl=SX, y0=SY, y1=SY + r, y2=SY + SH - r, yb=SY + SH, r=r,
             fx=SX - 14, fy=SY - 14, fw=SW + 28, fh=SH + 28, fr=r + 14)
    out = FRAME_HTML
    for k, val in v.items():
        out = out.replace('{' + k + '}', str(val))
    return out


def card_html(kind, text):
    t = html.escape(text)
    if kind == 'line' and '·' in t:                       # "Cetak: ... · Digital: ..." jadi 2 baris
        a, b = [x.strip() for x in t.split('·', 1)]
        t = f'{a}<br><b>{b}</b>'
    return ('<!DOCTYPE html><html><head><meta charset="utf-8"><link href="https://fonts.googleapis.com/css2?family=Jost:wght@400;500;600&display=swap" rel="stylesheet">'
            f'<style>{CARD_CSS}</style></head><body><div class="c {kind}">{t}</div></body></html>')


class Rec:
    def __init__(self):
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright().start()
        exe = os.environ.get('JD_CHROME') or None
        self.b = self.pw.chromium.launch(executable_path=exe, args=['--no-sandbox'])
        self.fcss = open(FONT_CSS).read() if FONT_CSS else ''

    def page(self, w, h, dpr):
        pg = self.b.new_page(viewport={'width': w, 'height': h}, device_scale_factor=dpr)
        if self.fcss:
            def rt(route):
                if 'fonts.googleapis.com' in route.request.url:
                    route.fulfill(body=self.fcss, content_type='text/css')
                else:
                    route.abort()
            pg.route('https://fonts.g*/**', rt)
        return pg

    def demo(self, path, guest='Bapak-Ibu-Tamu'):
        pg = self.page(360, 640, 2)
        pg.goto(f'{SITE}/{path}/#{guest}', wait_until='networkidle', timeout=90000)
        pg.wait_for_timeout(1500)
        opening = os.path.join(TMP, f'{path}-open.png'); pg.screenshot(path=opening)
        pg.click('#openBtn'); pg.wait_for_timeout(1200)
        pg.evaluate('window.scrollTo({top:document.body.scrollHeight,behavior:"instant"})'); pg.wait_for_timeout(1500)
        pg.evaluate('window.scrollTo({top:0,behavior:"instant"})'); pg.wait_for_timeout(500)
        secs = pg.evaluate('''() => Object.fromEntries([...document.querySelectorAll("section[aria-label]")].map(s =>
                               [s.getAttribute("aria-label"), Math.round((s.getBoundingClientRect().top + scrollY - 16) * 2)]))''')
        full = os.path.join(TMP, f'{path}-full.png'); pg.screenshot(path=full, full_page=True)
        pg.close()
        return {'open': opening, 'full': full, 'h': img_h(full), 'sec': secs}

    def order(self):
        pg = self.page(360, 640, 2)
        pg.goto(f'{SITE}/order/?paket=premium', wait_until='networkidle', timeout=90000); pg.wait_for_timeout(1200)
        pg.evaluate("""() => { const d = {pemesan: 'Contoh Pemesan', p_panggilan: 'Bayu', p_lengkap: 'Bayu Aji Saputra, S.H.', p_ayah: 'Bapak Sutrisno',
            p_ibu: 'Ibu Purwanti', w_panggilan: 'Anin', w_lengkap: 'Anindya Putri Maharani, S.Ked.', w_ayah: 'Bapak Slamet Riyadi', w_ibu: 'Ibu Tri Wahyuni',
            a1_tgl: '2027-06-20', a1_mulai: '08:00', a1_tempat: 'Masjid Contoh', a1_alamat: 'Tengaran, Kab. Semarang'};
            for (const [k, v] of Object.entries(d)) { const el = document.querySelector(`[name="${k}"]`); if (el) el.value = v; } }""")  # data fiktif
        full = os.path.join(TMP, 'order-full.png'); pg.screenshot(path=full, full_page=True); pg.close()
        return {'full': full, 'h': img_h(full)}

    def render(self, html_str, path, w=W, h=None):
        pg = self.page(w, h or 400, 1)
        pg.set_content(html_str, wait_until='networkidle'); pg.wait_for_timeout(400)
        if h:
            pg.screenshot(path=path, omit_background=True)
        else:
            pg.locator('.c').screenshot(path=path, omit_background=True)
        pg.close()
        return path

    def close(self):
        self.b.close(); self.pw.stop()


def img_h(path):
    from PIL import Image
    return Image.open(path).size[1]


# ---------------- musik (dibuat sendiri, bebas royalti) ----------------
def music(path, dur, seed):
    rnd = random.Random(seed)
    sr = 44100
    n = int(sr * dur)
    t = np.arange(n) / sr
    root = rnd.choice([57, 60, 62, 55])                    # A3 / C4 / D4 / G3
    prog = rnd.choice([[0, 7, 9, 5], [0, 5, 9, 7], [9, 5, 0, 7]])
    bpm = rnd.choice([72, 76, 80])
    bar = 4 * 60 / bpm
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    out = np.zeros((n, 2))
    for i in range(int(dur / bar) + 2):
        st = i * bar
        deg = prog[i % 4]
        minor = deg in (9, 2, 4)
        chord = [root + deg + x for x in ((0, 3, 7, 12) if minor else (0, 4, 7, 12))]
        a, b = int(st * sr), min(n, int((st + bar + 0.6) * sr))
        if a >= n:
            break
        tt = t[a:b] - st
        env = np.minimum(1, tt / 0.8) * np.exp(-tt / (bar * 1.4))
        for k, m in enumerate(chord[:3]):                   # pad lembut
            f = hz(m - 12)
            pad = (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(4 * np.pi * f * tt)) * env * 0.09
            out[a:b, 0] += pad * (1.0 - 0.15 * k); out[a:b, 1] += pad * (0.7 + 0.15 * k)
        step = bar / 8                                      # arpeggio seperti petikan/piano
        for j in range(8):
            m = chord[[0, 1, 2, 3, 2, 1, 2, 3][j]] + 12
            s2 = int((st + j * step) * sr)
            e2 = min(n, s2 + int(1.6 * sr))
            if s2 >= n:
                break
            t2 = t[s2:e2] - (st + j * step)
            f = hz(m)
            note = (np.sin(2 * np.pi * f * t2) + 0.25 * np.sin(4 * np.pi * f * t2) + 0.08 * np.sin(6 * np.pi * f * t2))
            note *= np.exp(-t2 * 3.2) * np.minimum(1, t2 / 0.005) * 0.11
            pan = 0.35 + 0.3 * (j % 2)
            out[s2:e2, 0] += note * (1 - pan); out[s2:e2, 1] += note * pan
    d = int(0.21 * sr)                                       # gema sederhana
    out[d:] += 0.28 * out[:-d][:, ::-1]
    fade = np.minimum(1, np.minimum(t / 1.0, (dur - t) / 1.8))[:, None]
    out = out * fade
    out = out / (np.abs(out).max() + 1e-9) * 0.5
    with wave.open(path, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((out * 32767).astype('<i2').tobytes())
    return path


# ---------------- video (FFmpeg) ----------------
def ff(args):
    cmd = ['ffmpeg', '-y', '-loglevel', 'error'] + args
    subprocess.run(cmd, check=True)


def seg_still(img, dur, path, zoom=True):
    frames = int(dur * FPS)
    vf = (f"scale={SW * 2}:{SH * 2},zoompan=z='1+0.07*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={SW}x{SH}:fps={FPS}"
          if zoom else f'scale={SW}:{SH},fps={FPS}')
    ff(['-loop', '1', '-framerate', str(FPS), '-t', f'{dur}', '-i', img, '-vf', vf + ',format=yuv420p', '-frames:v', str(frames),
        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', path])
    return path


def seg_scroll(img, y0, y1, dur, path, hold0=0.7, hold1=0.9):
    hmax = max(0, img_h(img) - SH)
    y0, y1 = max(0, min(y0, hmax)), max(0, min(y1, hmax))
    move = max(0.1, dur - hold0 - hold1)
    p = f'clip((t-{hold0})/{move},0,1)'
    y = f"{y0}+({y1 - y0})*({p})*({p})*(3-2*({p}))"
    ff(['-loop', '1', '-framerate', str(FPS), '-t', f'{dur}', '-i', img, '-vf', f"crop={SW}:{SH}:0:'{y}',format=yuv420p",
        '-frames:v', str(int(dur * FPS)), '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', path])
    return path


def concat(parts, path):
    lst = path + '.txt'
    open(lst, 'w').write(''.join(f"file '{p}'\n" for p in parts))
    ff(['-f', 'concat', '-safe', '0', '-i', lst, '-c', 'copy', path])
    return path


def compose(screen, frame, overlays, audio, total, path):
    """overlays: [(png, t0, t1, y)] — kartu teks muncul & hilang dengan fade."""
    args = ['-f', 'lavfi', '-i', f'color=c=0x16302a:s={W}x{H}:r={FPS}:d={total}', '-i', screen, '-loop', '1', '-i', frame]
    for png, *_ in overlays:
        args += ['-loop', '1', '-i', png]
    args += ['-i', audio]
    fc = [f'[0][1]overlay={SX}:{SY}:shortest=1[a0]', '[a0][2]overlay=0:0[b0]']
    last = 'b0'
    for i, (png, t0, t1, y) in enumerate(overlays):
        k = i + 3
        fc.append(f"[{k}]format=rgba,fade=in:st={t0}:d=0.25:alpha=1,fade=out:st={max(t0, t1 - 0.25)}:d=0.25:alpha=1[o{i}]")
        fc.append(f"[{last}][o{i}]overlay=(W-w)/2:{y}:enable='between(t,{t0},{t1})'[v{i}]")
        last = f'v{i}'
    na = len(overlays) + 3
    ff(args + ['-filter_complex', ';'.join(fc), '-map', f'[{last}]', '-map', f'{na}:a', '-t', f'{total}',
               '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-pix_fmt', 'yuv420p', '-r', str(FPS),
               '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', path])
    return path


# ---------------- rencana tiap format ----------------
def plan(fmt, fitur, rec):
    """Kembalikan daftar segmen layar: (jenis, gambar, argumen, durasi) + label angka (pilih_tema)."""
    badges = []
    if fmt in ('demo', 'pov'):
        d = rec.demo('contoh-premium', 'Sahabat-Terbaik' if fmt == 'pov' else 'Bapak-Ibu-Tamu')
        segs = [('still', d['open'], None, 3.0 if fmt == 'demo' else 4.0), ('scroll', d['full'], (0, d['h'] - SH), 14.0 if fmt == 'demo' else 13.0)]
    elif fmt == 'cetak_digital':
        d = rec.demo('contoh-jawa')
        segs = [('still', d['open'], None, 3.0), ('scroll', d['full'], (0, d['h'] - SH), 14.0)]
    elif fmt == 'tips':
        d = rec.demo(random.choice(['contoh-modern', 'contoh-premium']))
        segs = [('still', d['open'], None, 2.5), ('scroll', d['full'], (0, d['h'] - SH), 15.5, 0.5, 0.5)]
    elif fmt == 'fitur':
        sel, demo, _ = FITUR[fitur]
        d = rec.demo(demo or random.choice(DEMOS))
        label = {'maps': 'Waktu dan tempat', 'kalender': 'Waktu dan tempat', 'rsvp': 'Konfirmasi kehadiran', 'amplop': 'Amplop digital',
                 'countdown': 'Hitung mundur', 'galeri': 'Galeri'}.get(fitur)
        if fitur == 'nama' or label not in d['sec']:
            segs = [('still', d['open'], None, 8.0), ('scroll', d['full'], (0, d['sec'].get('Kedua mempelai', 900)), 6.0)]
        else:
            y = d['sec'][label]
            if fitur == 'kalender':
                y = y + 500
            segs = [('still', d['open'], None, 2.5), ('scroll', d['full'], (0, y), 4.5, 0.3, 0.2), ('still', d['full'], y, 8.0)]
    elif fmt == 'pilih_tema':
        segs, t = [], 0.0
        for i, path in enumerate(DEMOS):
            d = rec.demo(path)
            segs.append(('still', d['open'], None, 4.0))
            badges.append((f'{i + 1} · ' + ['Jawa Klasik', 'Jawa Klasik + Foto', 'Modern Minimalis'][i], t + 0.2, t + 3.9))
            t += 4.0
        segs.append(('scroll', d['full'], (0, min(1800, d['h'] - SH)), 4.5, 0.3, 0.3))
    elif fmt == 'bts':
        o = rec.order()
        d = rec.demo('contoh-premium')
        segs = [('scroll', o['full'], (0, min(o['h'] - SH, 3200)), 7.0, 0.4, 0.4), ('still', d['open'], None, 3.0),
                ('scroll', d['full'], (0, d['h'] - SH), 8.0, 0.4, 0.6)]
    return segs, badges


def build(fmt, fitur, cfg, rec, seed):
    segs, badges = plan(fmt, fitur, rec)
    parts = []
    for i, s in enumerate(segs):
        kind, img, arg, dur = s[:4]
        p = os.path.join(TMP, f'seg{i}.mp4')
        if kind == 'still' and arg is None:
            seg_still(img, dur, p)
        elif kind == 'still':                               # potongan diam dari halaman penuh pada posisi y
            from PIL import Image
            im = Image.open(img); y = max(0, min(arg, im.size[1] - SH))
            crop = os.path.join(TMP, f'crop{i}.png'); im.crop((0, y, SW, y + SH)).save(crop)
            seg_still(crop, dur, p)
        else:
            seg_scroll(img, arg[0], arg[1], dur, p, *(s[4:6] if len(s) > 4 else ()))
        parts.append(p)
    screen = concat(parts, os.path.join(TMP, 'screen.mp4'))
    total = round(sum(s[3] for s in segs), 2)

    frame = rec.render(frame_html(), os.path.join(TMP, 'frame.png'), W, H)
    ov = []
    hook_end = 3.2
    ov.append((rec.render(card_html('hook', cfg['hook']), os.path.join(TMP, 'hook.png')), 0.15, hook_end, 70))
    cta_start = total - 3.4
    if fmt == 'pilih_tema':
        for i, (txt, a, b) in enumerate(badges):
            ov.append((rec.render(card_html('badge', txt), os.path.join(TMP, f'badge{i}.png')), a, b, 1500))
        span = [(hook_end, cta_start)]
        for i, line in enumerate(cfg['lines'][:1]):
            ov.append((rec.render(card_html('line', line), os.path.join(TMP, f'line{i}.png')), hook_end + 0.1, cta_start, 90))
    else:
        lines = cfg['lines']
        step = (cta_start - hook_end) / max(1, len(lines))
        for i, line in enumerate(lines):
            a = hook_end + i * step + 0.1
            ov.append((rec.render(card_html('line', line), os.path.join(TMP, f'line{i}.png')), round(a, 2), round(a + step - 0.15, 2), 90))
    ov.append((rec.render(card_html('cta', cfg['cta']), os.path.join(TMP, 'cta.png')), round(cta_start, 2), total, 110))

    audio = music(os.path.join(TMP, 'music.wav'), total + 0.5, seed)
    out = os.path.join(OUT, f'janur_{DAY}_{fmt}.mp4')
    compose(screen, frame, ov, audio, total, out)
    return out, total


# ---------------- Telegram ----------------
def chat_id():
    cid = os.environ.get('TELEGRAM_CHAT_ID', '').strip()
    if not cid and os.path.exists(CHAT_FILE):
        cid = open(CHAT_FILE).read().strip()
    return cid


def tg_send(path, fmt, fitur, cfg, total, writer):
    cid = chat_id()
    if not (TG and cid):
        log('Telegram belum diatur, video hanya tersimpan sebagai artifact.'); return
    cap = (f"🌿 <b>JANUR DIGITAL</b> · {NAMA_FORMAT[fmt]}{' · ' + fitur if fitur else ''}\n{DAY} · {total:.0f} detik · naskah: {writer}\n\n"
           f"<b>{html.escape(cfg['hook'])}</b>\n\nCek dulu, lalu posting ke IG Reels, FB Reels & TikTok. Caption di pesan berikutnya.")
    with open(path, 'rb') as f:
        r = requests.post(f'https://api.telegram.org/bot{TG}/sendVideo', timeout=300,
                          data={'chat_id': cid, 'caption': cap[:1024], 'parse_mode': 'HTML', 'supports_streaming': 'true', 'width': W, 'height': H},
                          files={'video': (os.path.basename(path), f, 'video/mp4')})
    log('telegram video', r.status_code, r.text[:200] if r.status_code != 200 else '')
    caption = cfg['caption'] + '\n\n' + ' '.join(cfg['hashtags'])
    requests.post(f'https://api.telegram.org/bot{TG}/sendMessage', timeout=60,
                  data={'chat_id': cid, 'parse_mode': 'HTML', 'text': '📋 Caption (ketuk untuk salin):\n<pre>' + html.escape(caption) + '</pre>'})


def tg_text(msg):
    cid = chat_id()
    if TG and cid:
        requests.post(f'https://api.telegram.org/bot{TG}/sendMessage', timeout=60, data={'chat_id': cid, 'text': msg[:4000]})


# ---------------- main ----------------
def main():
    os.makedirs(OUT, exist_ok=True)
    shutil.rmtree(TMP, ignore_errors=True); os.makedirs(TMP)
    hist = history()
    fmt = pick_format(hist)
    fitur = None
    if fmt == 'fitur':
        used = [h.get('fitur') for h in hist if h.get('fitur')]
        fitur = next((f for f in FITUR if f not in used[-len(FITUR) + 1:]), random.choice(list(FITUR)))
        fitur = os.environ.get('JD_FITUR') if os.environ.get('JD_FITUR') in FITUR else fitur
    p = prices()
    log(f'Janur Digital | {DAY} | format {fmt} {fitur or ""} | harga {price_text(p)}')
    cfg, writer = write_script(fmt, fitur, p, hist)
    log('naskah', writer, json.dumps(cfg, ensure_ascii=False))
    rec = Rec()
    try:
        path, total = build(fmt, fitur, cfg, rec, seed=DAY + fmt)
    finally:
        rec.close()
    log('video', path, f'{total:.1f} s', f'{os.path.getsize(path) / 1e6:.1f} MB')
    tg_send(path, fmt, fitur, cfg, total, writer)
    if not MODE.startswith('preview'):
        hist.append({'date': DAY, 'format': fmt, 'fitur': fitur, 'hook': cfg['hook'], 'writer': writer})
        json.dump(hist[-120:], open(HIST, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        import traceback; traceback.print_exc()
        tg_text(f'⚠️ Janur Digital: video hari ini gagal dibuat ({str(e)[:300]}). Cek tab Actions.')
        raise
