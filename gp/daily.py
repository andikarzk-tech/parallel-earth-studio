"""Golden Pips daily run: 3 Shorts a day -> rendered -> uploaded to the Golden Pips YouTube channel (scheduled) + Telegram copy.
Weekdays: XAUUSD daily brief (real data, templated script) + SMC lesson + trader mindset. Weekends: lesson + mindset + lesson.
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
MODE = (os.environ.get('MODE') or 'auto').lower()
N = int(os.environ.get('GP_VIDEOS', '3') or 3)
KEY = os.environ.get('GEMINI_API_KEY', '').strip()
TG = os.environ.get('TELEGRAM_BOT_TOKEN', '').strip()
YT_ID = os.environ.get('YT_CLIENT_ID', '').strip()
YT_SECRET = os.environ.get('YT_CLIENT_SECRET', '').strip()
YT_REFRESH = os.environ.get('GP_YT_REFRESH_TOKEN', '').strip()
PREVIEW = MODE.startswith('preview')   # preview | preview-brief | preview-lesson | preview-mindset
YT_ON = bool(YT_ID and YT_SECRET and YT_REFRESH) and not PREVIEW
SLOTS = {'brief': '14:00', 'lesson': '20:00', 'mindset': '02:00', 'lesson2': '08:00'}   # WIB = 07:00, 13:00, 19:00, 01:00 UTC
PROMPT = open(os.path.join(ROOT, 'prompt.txt'), encoding='utf-8').read()

LESSONS = [('Break of Structure (BOS)', 'bos'), ('Change of Character (CHoCH)', 'choch'), ('Fair Value Gap (FVG)', 'fvg'),
           ('Order Blocks', 'ob'), ('Liquidity Sweeps', 'sweep'), ('Equal highs and equal lows as liquidity', 'sweep'),
           ('Mitigation: why price returns to an order block', 'ob'), ('Displacement and imbalance', 'fvg'),
           ('Market structure: higher highs and higher lows', 'trend'), ('A bearish break of structure', 'bos'),
           ('Premium vs discount: where to buy and sell in a range', 'trend'), ('Risk to reward ratio', 'trend'),
           ('Position sizing for gold', 'trend'), ('Where to place your stop loss', 'ob'), ('Gold during the London and New York sessions', 'trend'),
           ('Multiple timeframe analysis', 'choch'), ('Inducement: the trap before the real move', 'sweep'), ('Why most breakouts fail', 'sweep'),
           ('Trading the retest of a fair value gap', 'fvg'), ('A bearish change of character', 'choch'), ('Bearish order blocks', 'ob'),
           ('Buy-side liquidity above equal highs', 'sweep')]
MINDSET = ['revenge trading', 'overtrading', 'cutting losses fast', 'the 1% risk rule', 'drawdown math', 'waiting for your setup',
           'keeping a trading journal', 'fear of missing out', 'detaching from the money', 'consistency beats home runs',
           'following your trading plan', 'when to stop trading for the day', 'confidence after a losing streak', 'process over outcome',
           'the danger of moving your stop loss', 'why a 50% win rate can still be profitable', 'boredom and impulsive trades',
           'trading less to earn more']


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


def validate(cfg):
    sc = cfg.get('scenes')
    assert isinstance(sc, list) and 5 <= len(sc) <= 8, 'need 5-8 scenes'
    assert sc[0].get('type') == 'hook' and sc[-1].get('type') == 'cta', 'first hook, last cta'
    for s in sc:
        assert s.get('type') in engine.SCENES and str(s.get('say', '')).strip(), 'bad scene'
        if s['type'] == 'chart':
            p = str(s.get('pattern', 'trend')).lower()
            assert p in engine.PATTERNS, f'bad pattern {p}'
            s['pattern'] = p + ('_bear' if str(s.get('direction', 'bull')).lower().startswith('bear') else '')
    words = sum(len(str(s['say']).split()) for s in sc)
    assert 90 <= words <= 200, f'{words} words'
    banned = re.compile(r'\b(buy now|sell now|guaranteed|get rich|signal)\b', re.I)
    assert not banned.search(json.dumps(cfg)), 'banned phrase'
    assert cfg.get('yt_title'), 'missing yt_title'


def gemini(models, user):
    for rnd in range(3):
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
    raise RuntimeError('Gemini unavailable')


def script(models, fmt):
    if fmt == 'lesson':
        topic, pat = next_item(LESSONS, key=lambda x: x[0])
        task = (f'FORMAT: SMC LESSON about "{topic}". Use at least one chart scene with pattern "{pat}" '
                f'(direction bull unless the topic says bearish). Suggested flow: hook, chart, points (how to use it), '
                f'chart or stat (common mistake / second example), cta.')
        name = topic
    else:
        name = next_item(MINDSET)
        task = (f'FORMAT: TRADER MINDSET about "{name}". No chart scenes. Suggested flow: hook, quote, stat (simple math), points, cta.')
    cfg = gemini(models, PROMPT + '\n\n' + task + '\nReturn only the JSON.')
    cfg['format'] = fmt
    cfg['topic'] = name
    cfg.setdefault('title', name)
    cfg['voice'] = 'am_michael'
    cfg['speed'] = 1.05
    for s in cfg['scenes']:
        if s['type'] == 'hook':
            s['tag'] = engine.TAGS[fmt]
    return cfg


# ---------------- YouTube ----------------
def yt_token():
    r = requests.post('https://oauth2.googleapis.com/token', timeout=30,
                      data={'client_id': YT_ID, 'client_secret': YT_SECRET, 'refresh_token': YT_REFRESH, 'grant_type': 'refresh_token'})
    if r.status_code != 200:
        raise RuntimeError(f'YouTube token error {r.status_code}: {r.text[:200]}')
    return r.json()['access_token']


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
    desc = (f"{cfg.get('description', '')}\n\nGolden Pips - gold (XAUUSD) trading education: smart money concepts, daily gold brief and trader mindset.\n"
            "Educational content only. Not financial advice. Trading involves risk.\n\n" + str(cfg.get('hashtags', '')))
    tags = list(dict.fromkeys([w.lstrip('#') for w in re.split(r'[\s,]+', str(cfg.get('hashtags', ''))) if w.strip('#')] +
                              ['xauusd', 'gold trading', 'smart money concepts', 'Golden Pips']))[:15]
    body = {'snippet': {'title': title[:100], 'description': desc[:4900], 'tags': tags, 'categoryId': '27',
                        'defaultLanguage': 'en', 'defaultAudioLanguage': 'en'},
            'status': {'privacyStatus': 'private', 'publishAt': when_utc.strftime('%Y-%m-%dT%H:%M:%S.000Z'),
                       'selfDeclaredMadeForKids': False, 'embeddable': True}}
    size = os.path.getsize(path)
    last = None
    for attempt in range(3):
        try:
            tok = yt_token()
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
            return vid, when_wib
        except Exception as e:
            last = e
            log('youtube upload attempt', attempt + 1, 'failed:', e)
            if any(x in str(e) for x in ('invalid_grant', 'quotaExceeded', 'uploadLimitExceeded')):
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
    weekend = NOW.weekday() >= 5
    order = ['lesson', 'mindset', 'lesson2'] if weekend else ['brief', 'lesson', 'mindset']
    if PREVIEW:
        return [MODE.split('-', 1)[1]] if '-' in MODE else order[:1]
    return order[:N]


def main():
    cid = chat_id()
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
            json.dump(keep, open(os.path.join(CONF_DIR, f'{NOW:%Y-%m-%d}_{i:02d}.json'), 'w'), ensure_ascii=False, indent=1)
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
