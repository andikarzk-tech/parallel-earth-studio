"""Golden Pips daily run: 3 Shorts a day -> rendered -> uploaded to the Golden Pips YouTube channel (scheduled) + Telegram copy.
Weekdays: XAUUSD daily brief (real data, templated script) + Backtest Lab + trader mindset. Weekends: lesson + mindset + lesson.
Env: GEMINI_API_KEY, TELEGRAM_BOT_TOKEN, YT_CLIENT_ID, YT_CLIENT_SECRET, GP_YT_REFRESH_TOKEN, GP_VIDEOS (default 3), MODE (auto|preview)
"""
import os, json, re, time, random, traceback, subprocess, datetime
import requests
import engine, data

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'out'); os.makedirs(OUT, exist_ok=True)
CONF_DIR = os.path.join(ROOT, 'configs'); os.makedirs(CONF_DIR, exist_ok=True)
DONE_FILE = os.path.join(ROOT, 'topics_done.txt')
CHAT_FILE = os.path.join(os.path.dirname(ROOT), 'telegram_chat_id.txt')
NOW = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
WIB = NOW + datetime.timedelta(hours=7)
DAY = f'{WIB:%Y-%m-%d}'   # nama file pakai tanggal WIB, sama dengan cek 'stok hari ini' di workflow (dulu UTC -> brief ter-upload 3x)
MODE = (os.environ.get('MODE') or 'auto').lower()
N = int(os.environ.get('GP_VIDEOS', '2')) if os.environ.get('GP_VIDEOS', '2').strip().isdigit() else 2
KEY = os.environ.get('GEMINI_API_KEY', '').strip()
TG = os.environ.get('TELEGRAM_BOT_TOKEN', '').strip()
YT_ID = os.environ.get('YT_CLIENT_ID', '').strip()
YT_SECRET = os.environ.get('YT_CLIENT_SECRET', '').strip()
YT_REFRESH = os.environ.get('GP_YT_REFRESH_TOKEN', '').strip()
PREVIEW = MODE.startswith('preview')   # preview | preview-brief | preview-lesson | preview-mindset
YT_ON = bool(YT_ID and YT_SECRET and YT_REFRESH) and not PREVIEW
SLOTS = {'brief': '14:00', 'lesson': '20:00', 'mindset': '02:00', 'lesson2': '08:00', 'setup': '02:00'}   # WIB = 07:00, 13:00, 19:00, 01:00 UTC
PROMPT = open(os.path.join(ROOT, 'prompt.txt'), encoding='utf-8').read()

# Backtest Lab: one tested idea per video (facts in method.md). (topic, chart pattern)
LESSONS = [('Scalping gold on M5: 1,400 variations tested', 'trend'), ('Fair value gaps tested on 9.7 years of gold', 'fvg'),
           ('Order blocks tested: do they really work?', 'ob'), ('Triple SuperTrend alignment: tested and failed', 'trend'),
           ('Elliott Wave 3: the one pattern that passed', 'bos'), ('The Turtle 55-day breakout on gold', 'bos'),
           ('The 70% win-rate RSI scalper that failed', 'trend'), ('Break and retest vs the breakout itself', 'bos'),
           ('Why we test every strategy against random entries', 'trend'), ('In-sample vs out-of-sample: how strategies fool you', 'trend'),
           ('The 0.30 dollar cost that kills most gold strategies', 'trend'), ('Wyckoff spring tested on gold', 'sweep'),
           ('Liquidity sweeps: what the backtest said', 'sweep'), ('NFP straddle: buy and sell stops around the news', 'trend'),
           ('Harmonic patterns (Gartley, Bat) put to the test', 'choch'), ('Bollinger Band mean reversion on gold', 'trend'),
           ('Daily pivot points: breakout and bounce tested', 'bos'), ('London and New York session breakouts tested', 'bos'),
           ('MACD divergence: profitable, but not why you think', 'choch'), ('Double bottom and head and shoulders tested', 'choch'),
           ('Ichimoku on H4: why we rejected it anyway', 'trend'), ('Squeeze breakouts: tighter ranges did worse', 'bos'),
           ('Seasonality: is there a best hour to trade gold?', 'trend'), ('Strategy A: the H4 trend pullback explained', 'trend'),
           ('Strategy B: the 24-hour breakout explained', 'bos'), ('Why our old SMC method failed the test', 'fvg'),
           ('Optimizing strategy weights: the overfitting trap', 'trend'), ('Risk 1% vs 3% per trade: the drawdown math from our tests', 'trend'),
           ('Most edges are the trend in disguise', 'trend'), ('Prop firm mode: dynamic risk from drawdown room', 'trend')]
# Winner format (Dec 2026 outliers: "CHoCH + BOS + Golden Zone | SMC Short Entry Strategy" 167K views on a 1.2K channel, 22 s):
# one animated entry model on the chart, almost no talk, 20-30 seconds.
SETUPS = [('CHoCH + FVG retest entry', ['choch', 'fvg']), ('Liquidity sweep + CHoCH reversal', ['sweep', 'choch']),
          ('BOS + order block entry', ['bos', 'ob']), ('Sell-side sweep into fair value gap', ['sweep', 'fvg']),
          ('Bearish CHoCH + FVG short', ['choch_bear', 'fvg_bear']), ('Order block mitigation entry', ['ob']),
          ('BOS + FVG continuation', ['bos', 'fvg']), ('Bearish sweep + order block short', ['sweep_bear', 'ob_bear'])]
MINDSET = ['why most backtests lie (and how to catch it)', 'a 20 percent drawdown is normal for a real system', 'months with zero trades are part of the plan',
           'growing risk slowly: 0.5 to 0.75 to 1 percent', 'why scalping feels productive but loses money', 'two losses and the day is over',
           'trusting a system during a losing streak', 'process over outcome', 'why a 46 percent win rate can still be profitable',
           'never moving your stop loss further away', 'drawdown math: lose 50 percent, need 100 percent', 'trading less to earn more',
           'revenge trading', 'fear of missing out on a breakout', 'boredom trades', 'the danger of changing rules after one bad week',
           'publishing losses: why honesty beats hype', 'expectations: about 1.5 percent a month in calm years']
METHOD = open(os.path.join(ROOT, 'method.md'), encoding='utf-8').read()


def log(*a):
    print(*[re.sub(r'key=[^&\s]+', 'key=***', str(x)) for x in a], flush=True)


def done():
    return [l.strip() for l in open(DONE_FILE, encoding='utf-8')] if os.path.exists(DONE_FILE) else []


def mark(topic):
    with open(DONE_FILE, 'a', encoding='utf-8') as f:
        f.write(topic + '\n')


def next_item(pool, key=lambda x: x):
    d = done()
    fresh = [p for p in pool if key(p) not in d]
    if not fresh:   # whole pool done: start a new round, oldest first
        order = {k: i for i, k in enumerate(d)}
        fresh = sorted(pool, key=lambda p: order.get(key(p), -1))
    return fresh[0]


def made_titles(days=3):
    """yt_title of every video made in the last few days (stops the same daily brief going up twice)."""
    out = set()
    for f in os.listdir(CONF_DIR):
        if f.endswith('.json') and f[:10] >= f'{WIB - datetime.timedelta(days=days):%Y-%m-%d}':
            try:
                out.add(json.load(open(os.path.join(CONF_DIR, f), encoding='utf-8')).get('yt_title'))
            except Exception:
                pass
    return out


# ---------------- Gemini ----------------
def pick_models():
    r = requests.get('https://generativelanguage.googleapis.com/v1beta/models', params={'pageSize': 200}, headers={'x-goog-api-key': KEY}, timeout=30)
    r.raise_for_status()
    names = [m['name'] for m in r.json().get('models', []) if 'generateContent' in m.get('supportedGenerationMethods', [])]
    bad = ('image', 'tts', 'audio', 'live', 'embedding', 'vision', 'learnlm', 'gemma', 'robotics', 'computer')
    good = [n for n in names if 'flash' in n and not any(b in n for b in bad)]

    def score(n):
        v = re.findall(r'(\d+(?:\.\d+)?)', n)
        return (float(v[0]) if v else 0, 'lite' not in n, 'preview' not in n and 'exp' not in n)
    good.sort(key=score, reverse=True)
    return (good + [n for n in names if n not in good and not any(b in n for b in bad)])[:7]


CUR_FMT = ['']


def validate(cfg):
    sc = cfg.get('scenes')
    setup = (cfg.get('format') or CUR_FMT[0]) == 'setup'
    assert isinstance(sc, list) and (3 if setup else 5) <= len(sc) <= 8, 'need 5-8 scenes'
    assert sc[0].get('type') in (('chart',) if setup else ('hook',)) and sc[-1].get('type') == 'cta', 'first hook (entry model: chart), last cta'
    if setup:
        assert len(str(sc[-1].get('say', '')).split()) <= 16, 'entry model cta too long'
    for s in sc:
        assert s.get('type') in engine.SCENES and str(s.get('say', '')).strip(), 'bad scene'
        if s['type'] == 'chart':
            p = str(s.get('pattern', 'trend')).lower()
            assert p in engine.PATTERNS, f'bad pattern {p}'
            s['pattern'] = p + ('_bear' if str(s.get('direction', 'bull')).lower().startswith('bear') else '')
    words = sum(len(str(s['say']).split()) for s in sc)
    assert (35 if setup else 60) <= words <= (80 if setup else 130), f'{words} words'
    banned = re.compile(r'\b(buy now|sell now|guaranteed|get rich|signal)\b', re.I)
    assert not banned.search(json.dumps(cfg)), 'banned phrase'
    assert cfg.get('yt_title'), 'missing yt_title'


def gemini(models, user):
    for rnd in range(2):
        if rnd:
            log(f'Gemini busy, waiting {90 * rnd} s'); time.sleep(90 * rnd)
        for model in models:
            for attempt in range(2):
                try:
                    r = requests.post(f'https://generativelanguage.googleapis.com/v1beta/{model}:generateContent', headers={'x-goog-api-key': KEY}, timeout=150,
                                      json={'contents': [{'role': 'user', 'parts': [{'text': user}]}],
                                            'generationConfig': {'temperature': 0.9, 'responseMimeType': 'application/json'}})
                    if r.status_code == 429:
                        log('rate limited, waiting 40 s'); time.sleep(40); continue
                    r.raise_for_status()
                    txt = r.json()['candidates'][0]['content']['parts'][0]['text']
                    cfg = json.loads(txt[txt.find('{'):txt.rfind('}') + 1])
                    validate(cfg)
                    return cfg
                except requests.exceptions.Timeout:
                    log(f'{model} timed out'); break
                except Exception as e:
                    log(f'{model} attempt {attempt + 1} failed: {str(e)[:160]}'); time.sleep(8)
    cfg = cloudflare_llm(user)
    if cfg:
        return cfg
    raise RuntimeError('Gemini and Cloudflare AI unavailable')


def cloudflare_llm(user):
    """Fallback writer when Gemini is overloaded: Cloudflare Workers AI (free daily quota)."""
    acc, tok = os.environ.get('CF_ACCOUNT_ID', '').strip(), os.environ.get('CF_API_TOKEN', '').strip()
    if not (acc and tok):
        return None
    for model in ('@cf/meta/llama-3.3-70b-instruct-fp8-fast', '@cf/meta/llama-3.1-8b-instruct'):
        for attempt in range(2):
            try:
                r = requests.post(f'https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/{model}', timeout=180,
                                  headers={'Authorization': f'Bearer {tok}'},
                                  json={'messages': [{'role': 'system', 'content': 'You return only valid JSON, no prose.'},
                                                     {'role': 'user', 'content': user}], 'max_tokens': 3000, 'temperature': 0.8})
                body = r.json()
                res = (body.get('result') or {}).get('response')
                if res is None:
                    raise RuntimeError(f'{r.status_code} ' + json.dumps(body.get('errors') or body)[:200])
                if isinstance(res, dict):
                    cfg = res
                else:
                    txt = str(res or '')
                    cfg = json.loads(txt[txt.find('{'):txt.rfind('}') + 1])
                validate(cfg)
                log(f'cloudflare {model} wrote the script')
                return cfg
            except Exception as e:
                log(f'cloudflare {model} attempt {attempt + 1} failed: {str(e)[:160]}'); time.sleep(5)
    return None


EDITOR = ('You are a strict editor and fact-checker for a gold trading research Short. Fix anything that contradicts the METHOD (research log), '
          'any trading claim that is wrong, any buy/sell instruction for the live market, any profit promise, any number that is not in the research log or pure math. '
          'Make the hook sharper and every line easier to follow. Keep the exact same JSON schema, scene types, scene order, patterns and 70-110 '
          'spoken words. Return only the full JSON.')


def script(models, fmt, force=None):
    if fmt == 'lesson':
        topic, pat = next_item(LESSONS, key=lambda x: x[0])
        if force:
            topic, pat = next(((t, p) for t, p in LESSONS if force.lower() in t.lower()), (force, 'bos'))
        task = (f'FORMAT: BACKTEST LAB about "{topic}". Use the RESEARCH LOG facts for this topic (exact numbers only from there). '
                f'Use one chart scene with pattern "{pat}" to show what the idea looks like (direction bull unless the topic says bearish). '
                f'Suggested flow: hook (the claim or myth), chart (the idea), stat (the tested result, e.g. profit factor or pass count), '
                f'points (why it passed or failed), cta.')
        name = topic
    elif fmt == 'setup':
        name, pats = next_item(SETUPS, key=lambda x: x[0])
        steps = ', '.join(f'chart (pattern "{p.split("_")[0]}", direction {"bear" if p.endswith("_bear") else "bull"})' for p in pats)
        task = (f'FORMAT: ENTRY MODEL "{name}" (winner format: 20-30 seconds, the chart does the talking). '
                f'Exactly these scenes and NO hook scene: {steps}, cta. Total spoken words 35-60. '
                f'The chart is on screen from the first frame: the first chart say STARTS with a hook of max 8 words that names the '
                f'model as a {len(pats)}-step recipe (e.g. "Gold entry model in {len(pats)} steps."), then the step. '
                f'Each chart scene: head = the step name (e.g. ["STEP 1","*CHoCH*"]), say = one short sentence per label, in order. '
                f'cta: max 12 words. If the RESEARCH LOG has a tested result for this idea, give it in a few words '
                f'(e.g. "Backtest: FVG alone lost money, PF 0.92."), then "Not financial advice." '
                f'yt_title: "<pattern names joined by +> | Gold Entry Model" + 📈 for a bull model or 📉 for a bear model, max 60 chars, ends with #shorts.')
    else:
        name = next_item(MINDSET)
        task = (f'FORMAT: TRADER MINDSET about "{name}". No chart scenes. Suggested flow: hook, quote, stat (simple math), points, cta.')
    base = (PROMPT + '\n\nRESEARCH LOG (GoldenPipsID\'s own tested system and results; call it "the Golden Pips System"; '
            'never contradict it, never add rules or numbers that are not in it):\n' + METHOD + '\n\n' + task + '\nReturn only the JSON.')
    CUR_FMT[0] = fmt
    cfg = gemini(models, base)
    try:   # second pass: strict editor against the method and the policy rules
        if fmt == 'setup':
            raise RuntimeError('entry model stays short (no editor pass)')
        better = gemini(models[:3], EDITOR + '\n\nMETHOD:\n' + METHOD + '\n\nSCRIPT:\n' + json.dumps(cfg, ensure_ascii=False))
        if len(better.get('scenes', [])) == len(cfg['scenes']):
            cfg = better
            log('editor pass accepted')
    except Exception as e:
        log('editor pass skipped:', str(e)[:120])
    cfg['format'] = fmt
    cfg['topic'] = name
    cfg.setdefault('title', name)
    cfg['voice'] = 'am_michael'
    cfg['speed'] = 1.05
    for s in cfg['scenes']:
        if s['type'] == 'hook' or (fmt == 'setup' and s is cfg['scenes'][0]):
            s['tag'] = engine.TAGS[fmt]
        if fmt == 'setup' and s['type'] == 'chart':
            s['big'] = True   # winner layout: chart fills most of the screen
    return cfg


# ---------------- YouTube ----------------
def yt_token():
    r = requests.post('https://oauth2.googleapis.com/token', timeout=30,
                      data={'client_id': YT_ID, 'client_secret': YT_SECRET, 'refresh_token': YT_REFRESH, 'grant_type': 'refresh_token'})
    if r.status_code != 200:
        raise RuntimeError(f'YouTube token error {r.status_code}: {r.text[:200]}')
    return r.json()['access_token']


GP_HANDLE = os.environ.get('GP_CHANNEL_HANDLE', '@goldenpipsid').lower()
_CHANNEL_OK = {}


def check_channel(tok):
    """Refuse to upload unless the token belongs to the Golden Pips channel (protects Parallel Earth)."""
    if 'ok' in _CHANNEL_OK:
        return
    r = requests.get('https://www.googleapis.com/youtube/v3/channels', params={'part': 'snippet', 'mine': 'true'},
                     headers={'Authorization': f'Bearer {tok}'}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f'WRONG_CHANNEL_CHECK: cannot read the token channel ({r.status_code}). Re-authorize with scopes '
                           'youtube.upload + youtube.readonly and pick Golden Pips.')
    items = r.json().get('items') or []
    sn = items[0]['snippet'] if items else {}
    handle, title = str(sn.get('customUrl', '')).lower(), str(sn.get('title', ''))
    if handle != GP_HANDLE and title.strip().lower() != 'golden pips':
        raise RuntimeError(f'WRONG_CHANNEL: token belongs to "{title}" ({handle}), not Golden Pips. Upload blocked.')
    _CHANNEL_OK['ok'] = True
    log(f'channel check ok: {title} {handle}')


# Playlist per format, found by title prefix on the channel (no hard-coded IDs).
PLAYLISTS = {'brief': 'Gold System Check', 'lesson': 'Backtest Lab', 'mindset': 'Trader Mindset', 'setup': 'Gold Entry Models'}
_PL_CACHE = {}
_PL_WARNED = {}


def add_to_playlist(tok, vid, fmt):
    """Best effort: never blocks the upload. Needs the 'youtube' (or youtube.force-ssl) OAuth scope."""
    prefix = PLAYLISTS.get(fmt)
    if not prefix:
        return
    try:
        if not _PL_CACHE:
            r = requests.get('https://www.googleapis.com/youtube/v3/playlists', timeout=30,
                             params={'part': 'snippet', 'mine': 'true', 'maxResults': 50},
                             headers={'Authorization': f'Bearer {tok}'})
            for it in (r.json().get('items') or []) if r.status_code == 200 else []:
                _PL_CACHE[it['snippet']['title']] = it['id']
        pid = next((i for t, i in _PL_CACHE.items() if t.lower().startswith(prefix.lower())), None)
        if not pid:
            log('playlist not found:', prefix); return
        r = requests.post('https://www.googleapis.com/youtube/v3/playlistItems', params={'part': 'snippet'}, timeout=30,
                          headers={'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json'},
                          data=json.dumps({'snippet': {'playlistId': pid, 'resourceId': {'kind': 'youtube#video', 'videoId': vid}}}))
        if r.status_code == 200:
            log('playlist added:', prefix)
            return
        log('playlist add failed', r.status_code, r.text[:200])
        cid = chat_id()
        if r.status_code == 403 and TG and cid and not _PL_WARNED:
            _PL_WARNED['x'] = 1
            requests.post(f'https://api.telegram.org/bot{TG}/sendMessage', timeout=60, data={'chat_id': cid, 'text':
                          f'ℹ️ Golden Pips: video {vid} belum masuk playlist "{prefix}" — token YouTube belum punya izin playlist '
                          '(perlu otorisasi ulang dengan scope youtube). Bisa ditambahkan manual di Studio.'})
    except Exception as e:
        log('playlist error:', e)


def publish_time(slot):
    h, m = (int(x) for x in slot.split(':'))
    now_wib = NOW + datetime.timedelta(hours=7)
    t = now_wib.replace(hour=h, minute=m, second=0, microsecond=0)
    while t < datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=7, minutes=45):
        t += datetime.timedelta(days=1)
    return t - datetime.timedelta(hours=7), t


def yt_upload(path, cfg, slot):
    when_utc, when_wib = publish_time(slot)
    title = str(cfg.get('yt_title') or cfg.get('title')).strip()
    if '#shorts' not in title.lower() and len(title) < 90:
        title += ' #shorts'
    desc = (f"{cfg.get('description', '')}\n\nGolden Pips - data-driven gold (XAUUSD) trading. Strategies are backtested on 9.7 years of XAUUSD "
            "with costs included; the surviving system runs as a live MT5 forward test. Live results (wins and losses): https://t.me/goldenpipsid\n"
            "Scripts are AI-assisted and fact-checked against our research log; narration is an AI voice.\n"
            "Educational content only. Not financial advice. Past performance does not guarantee future results.\n\n" + str(cfg.get('hashtags', '')))
    tags = list(dict.fromkeys([w.lstrip('#') for w in re.split(r'[\s,]+', str(cfg.get('hashtags', ''))) if w.strip('#')] +
                              ['xauusd', 'gold trading', 'gold backtest', 'Golden Pips']))[:15]
    body = {'snippet': {'title': title[:100], 'description': desc[:4900], 'tags': tags, 'categoryId': '27',
                        'defaultLanguage': 'en', 'defaultAudioLanguage': 'en'},
            'status': {'privacyStatus': 'private', 'publishAt': when_utc.strftime('%Y-%m-%dT%H:%M:%S.000Z'),
                       'selfDeclaredMadeForKids': False, 'embeddable': True}}
    size = os.path.getsize(path)
    last = None
    for attempt in range(3):
        try:
            tok = yt_token()
            check_channel(tok)
            r = requests.post('https://www.googleapis.com/upload/youtube/v3/videos', timeout=60,
                              params={'uploadType': 'resumable', 'part': 'snippet,status', 'notifySubscribers': 'true'},
                              headers={'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json; charset=UTF-8',
                                       'X-Upload-Content-Type': 'video/mp4', 'X-Upload-Content-Length': str(size)}, data=json.dumps(body))
            if r.status_code != 200:
                raise RuntimeError(f'init {r.status_code}: {r.text[:300]}')
            with open(path, 'rb') as f:
                r = requests.put(r.headers['Location'], data=f, timeout=1800,
                                 headers={'Authorization': f'Bearer {tok}', 'Content-Type': 'video/mp4', 'Content-Length': str(size)})
            if r.status_code not in (200, 201):
                raise RuntimeError(f'upload {r.status_code}: {r.text[:300]}')
            vid = r.json()['id']
            log('youtube uploaded', vid, f'publish {when_wib:%Y-%m-%d %H:%M} WIB')
            add_to_playlist(tok, vid, cfg.get('format', ''))
            return vid, when_wib
        except Exception as e:
            last = e
            log('youtube upload attempt', attempt + 1, 'failed:', e)
            if any(x in str(e) for x in ('invalid_grant', 'quotaExceeded', 'uploadLimitExceeded', 'WRONG_CHANNEL')):
                break
            time.sleep(20 * (attempt + 1))
    raise RuntimeError(str(last)[:300])


# ---------------- Telegram ----------------
def chat_id():
    cid = os.environ.get('TELEGRAM_CHAT_ID', '').strip()
    if not cid and os.path.exists(CHAT_FILE):
        cid = open(CHAT_FILE).read().strip()
    return cid


def tg_video(cid, path, cfg, yt):
    if not (TG and cid):
        return
    cap = f"🟡 GOLDEN PIPS - {cfg['format'].upper()}\n\n<b>{cfg.get('yt_title')}</b>\n\n"
    if yt and yt[0]:
        cap += f"📅 Sudah diunggah, tayang {yt[1]:%d %b %H:%M} WIB.\nCek dulu, hapus sebelum tayang jika ada yang salah:\nhttps://studio.youtube.com/video/{yt[0]}/edit"
    elif yt:
        cap += f"⚠️ Upload YouTube gagal: {yt[1]}"
    else:
        cap += '🧪 Preview / tidak diunggah.'
    with open(path, 'rb') as f:
        r = requests.post(f'https://api.telegram.org/bot{TG}/sendVideo', timeout=300,
                          data={'chat_id': cid, 'caption': cap[:1024], 'parse_mode': 'HTML', 'supports_streaming': 'true', 'width': 1080, 'height': 1920},
                          files={'video': (os.path.basename(path), f, 'video/mp4')})
    log('telegram', r.status_code)
    txt = '\n'.join(f"{i + 1}. {s.get('say', '')}" for i, s in enumerate(cfg['scenes']))
    requests.post(f'https://api.telegram.org/bot{TG}/sendMessage', timeout=60, data={'chat_id': cid, 'text': ('📝 Naskah:\n' + txt)[:4000]})


# ---------------- main ----------------
def plan():
    weekend = WIB.weekday() >= 5
    # entry model first every day (winner format); then brief on weekdays, Backtest Lab on weekends
    order = ['setup', 'lesson', 'mindset'] if weekend else ['setup', 'brief', 'lesson']
    if PREVIEW:
        return [MODE.split('-', 1)[1]] if '-' in MODE else order[:1]
    return order[:N]


PAUSE_UNTIL = '2027-01-16'   # 2 Jan 2027: Shorts otomatis dijeda 2 minggu (median view 1/video, sinyal konten massal)


def main():
    if os.environ.get('GITHUB_EVENT_NAME') == 'schedule' and DAY < PAUSE_UNTIL:
        log(f'Shorts otomatis Golden Pips dijeda sampai {PAUSE_UNTIL}. Tidak ada video dibuat.')
        return
    cid = chat_id()
    if MODE == 'reupload':   # GP_VIDEOS = "2026-11-29_01@20:00,new:Break of Structure@11:00" (slot = WIB time)
        models = None
        for item in [x.strip() for x in os.environ.get('GP_VIDEOS', '').split(',') if x.strip()]:
            name, slot = (item.split('@') + ['20:00'])[:2]
            try:
                if name.startswith('new:'):
                    models = models or pick_models()
                    cfg = script(models, 'lesson', force=name[4:])
                    key = f'{DAY}_re_{len(os.listdir(CONF_DIR))}'
                else:
                    key = name
                    cfg = json.load(open(os.path.join(CONF_DIR, name + '.json'), encoding='utf-8'))
                    cfg['yt_id_wrong_channel'] = cfg.pop('yt_id', None)
                path = engine.build(cfg, OUT, workers=2, log=log)
                vid, when = yt_upload(path, cfg, slot)
                tg_video(cid, path, cfg, (vid, when))
                keep = {k: v for k, v in cfg.items() if k != 'data'}
                keep['scenes'] = [{k: v for k, v in sc.items() if not k.startswith('_')} for sc in cfg['scenes']]
                keep['yt_id'] = vid
                json.dump(keep, open(os.path.join(CONF_DIR, key + '.json'), 'w'), ensure_ascii=False, indent=1)
            except Exception as e:
                traceback.print_exc()
                if TG and cid:
                    requests.post(f'https://api.telegram.org/bot{TG}/sendMessage', timeout=60,
                                  data={'chat_id': cid, 'text': f'⚠️ Golden Pips reupload {name} gagal: {str(e)[:300]}'})
        return
    if MODE == 'check':   # verify which channel the YouTube token belongs to, no video
        try:
            check_channel(yt_token())
            msg = '✅ Golden Pips: kunci YouTube benar (channel Golden Pips).'
        except Exception as e:
            msg = f'⛔ Golden Pips: {str(e)[:300]}'
        log(msg)
        if TG and cid:
            requests.post(f'https://api.telegram.org/bot{TG}/sendMessage', timeout=60, data={'chat_id': cid, 'text': msg})
        return
    log(f'Golden Pips | mode {MODE} | {NOW:%Y-%m-%d %H:%M} UTC | youtube {"on" if YT_ON else "off"} | plan {plan()}')
    models = None
    made = 0
    for i, slot_name in enumerate(plan(), 1):
        fmt = 'lesson' if slot_name == 'lesson2' else slot_name
        try:
            cfg = None
            if fmt == 'brief':
                d = data.brief_data(NOW, log)
                if d:
                    cfg = data.brief_config(d, NOW)
                    if not PREVIEW and cfg.get('yt_title') in made_titles():
                        log(f'brief already uploaded, skipped: {cfg.get("yt_title")}')
                        continue
                else:
                    log('no market data -> lesson instead'); fmt = 'lesson'
            if cfg is None:
                models = models or pick_models()
                cfg = script(models, fmt)
            log(f'[{i}] {fmt}: {cfg.get("yt_title")}')
            path = engine.build(cfg, OUT, workers=2, log=log)
            yt = None
            if YT_ON:
                try:
                    yt = yt_upload(path, cfg, SLOTS[slot_name])
                except Exception as e:
                    yt = (None, str(e)[:200])
            tg_video(cid, path, cfg, yt)
            keep = {k: v for k, v in cfg.items() if k != 'data'}
            keep['scenes'] = [{k: v for k, v in s.items() if not k.startswith('_')} for s in cfg['scenes']]
            if yt and yt[0]:
                keep['yt_id'] = yt[0]
            json.dump(keep, open(os.path.join(CONF_DIR, f'{DAY}_{i:02d}.json'), 'w'), ensure_ascii=False, indent=1)
            if fmt != 'brief' and not PREVIEW:
                mark(cfg['topic'])
            if PREVIEW:
                os.makedirs(os.path.join(CONF_DIR, 'preview'), exist_ok=True)
                subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', path, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '26',
                                '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', os.path.join(CONF_DIR, 'preview', 'latest.mp4')], check=True)
            made += 1
        except Exception as e:
            traceback.print_exc()
            if TG and cid:
                requests.post(f'https://api.telegram.org/bot{TG}/sendMessage', timeout=60,
                              data={'chat_id': cid, 'text': f'⚠️ Golden Pips video {i} ({fmt}) gagal: {str(e)[:300]}'})
    log(f'made {made} videos')


if __name__ == '__main__':
    main()
