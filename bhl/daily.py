"""
Big Head Life daily: winning-content report -> Gemini writes N relatable caricature Shorts -> engine renders
-> Telegram preview -> YouTube (scheduled) + Instagram Reels (published).

Secrets/env: GEMINI_API_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID (optional, falls back to telegram_chat_id.txt),
YT_CLIENT_ID, YT_CLIENT_SECRET, BHL_YT_REFRESH_TOKEN (optional: YouTube upload),
IG_ACCESS_TOKEN + IG_USER_ID (optional: Instagram Reels), CF_ACCOUNT_ID + CF_API_TOKEN (optional: AI backgrounds),
BHL_VIDEOS (default 2), BHL_SLOTS (WIB publish times, default 07:30,20:30), MODE (daily | preview).
"""
import datetime
import json
import os
import random
import re
import sys
import time

import subprocess
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import engine  # noqa: E402

GEMINI = os.environ.get('GEMINI_API_KEY', '').strip()
TG = os.environ.get('TELEGRAM_BOT_TOKEN', '').strip()
YT_ID = os.environ.get('YT_CLIENT_ID', '').strip()
YT_SECRET = os.environ.get('YT_CLIENT_SECRET', '').strip()
YT_REFRESH = os.environ.get('BHL_YT_REFRESH_TOKEN', '').strip()
if not YT_REFRESH and YT_SECRET:  # token saved (encrypted) by the "Big Head Life Auth" workflow
    try:
        from auth import load_refresh_token
        YT_REFRESH = load_refresh_token(YT_SECRET)
    except Exception:
        YT_REFRESH = ''
IG_TOKEN = os.environ.get('IG_ACCESS_TOKEN', '').strip()
IG_USER = os.environ.get('IG_USER_ID', '').strip()
IG_VER = os.environ.get('IG_API_VERSION', 'v23.0').strip()
# graph.facebook.com = Unified login / system-user token (new Meta apps); graph.instagram.com = old Instagram-login tokens
IG_HOST = os.environ.get('IG_GRAPH_HOST', 'graph.facebook.com').strip()
N = int(os.environ.get('BHL_VIDEOS', '2') or 2)
SLOTS = [s.strip() for s in os.environ.get('BHL_SLOTS', '07:30,20:30').split(',') if s.strip()]
VOICE = os.environ.get('BHL_VOICE', 'am_puck').strip() or 'am_puck'  # Big Head Life's signature voice
MODE = os.environ.get('MODE', 'daily').strip().lower()
OUT = os.path.join(ROOT, 'out')
DONE = os.path.join(HERE, 'done.txt')
CONF_DIR = os.path.join(HERE, 'configs')
SECRETS = [s for s in (GEMINI, TG, YT_SECRET, YT_REFRESH, IG_TOKEN) if s]


def scrub(text):
    text = str(text)
    for s in SECRETS:
        text = text.replace(s, '***')
    return text


def log(*a):
    print(scrub(' '.join(str(x) for x in a)), flush=True)


def err(e):
    r = getattr(e, 'response', None)
    if r is not None:
        try:
            body = r.json()
            msg = (body.get('error') or {}).get('message') if isinstance(body.get('error'), dict) else body.get('error')
        except ValueError:
            msg = r.text[:200]
        return scrub(f'HTTP {r.status_code}: {msg}')
    return scrub(f'{type(e).__name__}: {str(e)[:200]}')


# ---------------- ideas from the Winning Content Finder ----------------
def winning_report():
    try:
        items = requests.get('https://api.github.com/repos/andikarzk-tech/winning-finder/contents/reports', timeout=30).json()
        names = sorted(i['name'] for i in items if i.get('name', '').endswith('.md'))
        if not names:
            return ''
        txt = requests.get(f'https://raw.githubusercontent.com/andikarzk-tech/winning-finder/main/reports/{names[-1]}',
                           timeout=30).text
        return txt[:5000]
    except Exception as e:
        log('winning report not available:', err(e))
        return ''


def done_titles():
    if not os.path.exists(DONE):
        return []
    return [l.strip() for l in open(DONE, encoding='utf-8') if l.strip()][-200:]


# ---------------- Gemini ----------------
def pick_models():
    r = requests.get('https://generativelanguage.googleapis.com/v1beta/models', headers={'x-goog-api-key': GEMINI}, timeout=30)
    r.raise_for_status()
    names = [m['name'] for m in r.json().get('models', []) if 'generateContent' in m.get('supportedGenerationMethods', [])]
    bad = ('image', 'tts', 'audio', 'embedding', 'live', 'thinking', 'robotics', 'computer', 'gemma', 'learnlm')
    good = [n for n in names if 'flash' in n and not any(b in n for b in bad)]

    def score(n):
        ver = re.search(r'gemini-(\d+(?:\.\d+)?)', n)
        return (float(ver.group(1)) if ver else 0, 'lite' not in n, 'preview' not in n and 'exp' not in n)
    good.sort(key=score, reverse=True)
    log('Gemini models to try:', good[:8])
    return good[:8] or ['models/gemini-3.5-flash-lite']


PROMPT = """You write daily YouTube Shorts / Instagram Reels for "Big Head Life": funny, relatable caricature animations.
The ONLY character is one cartoon guy with a huge head (call him "me" — first person). Global English audience.

Today's winning Shorts in our niche (titles + views, plus pattern notes):
<<<
{report}
>>>

Write {n} NEW videos that copy the PATTERN of what wins (relatable everyday pain, instant recognition, a twist),
never the content. Avoid these past titles: {avoid}

Rules for every video:
- 5 to 7 scenes, total narration 70 to 95 words (about 30 seconds). First scene = the hook (instantly relatable).
- Last scene is a punchline twist that makes people comment or share ("tag someone who...").
- "say": first-person narration, casual, short sentences, funny. No profanity, no real people, brands or copyrighted characters.
- "caption": 2-6 word meme caption shown on screen (ALL different from the narration wording).
- "expression": one of happy, shock, panic, sleepy, angry, sad, smug, cry, love, confused.
- "action": what "me" physically does (ACT it out, vary it every scene, it must match what the narration says he does):
  one of idle, talk, sit, sofa_sit, walk, run, jump, fall, facepalm, shrug, point, dance, sleep, shiver, type, celebrate,
  phone_look, phone_call, knock, peek, hide.
  sit = on a chair at a desk/table (office, class, meeting, cafe, kitchen table); sofa_sit = on the sofa at home;
  phone_look = reading/scrolling his phone; phone_call = phone at his ear talking; knock = knocking on a door;
  peek = peeking in through a window; hide = crouching behind the sofa; walk/run = he really moves through the place
  (run AWAY from the other character, walk UP TO them).
- "other": second character in the scene or none: one of none, boss, friend, mom, cat. Use it in 2-3 scenes for
  conflict/reaction (the boss staring, mom judging, the cat unimpressed). "other_expression": their face (same list).
- "event": none or drop. drop = an OBJECT in the scene falls / slips / spills (the food, the phone, the coffee, the money):
  the object falls to the floor on screen and "action" is HIS reaction (never "fall" — "fall" is only when HE falls).
  "event_obj": the object that drops: food, phone, coffee or money (else none).
  The picture must show exactly what the narration describes: whoever or whatever does the thing in the sentence is
  what moves on screen.
- "fx": visual effect or none: one of none, impact (big shock moment), speed, sparkle, rain (sad), idea, hearts, stars, fire (stress).
- "prop": one of none, alarm, phone, wallet, coffee, laptop, food, money, clock, bed, door, window, sofa.
  door = he stands by the room's door (someone arrives, leaving, delivery); window = the window scene; sofa = the sofa.
  phone/coffee/wallet/money are held in his hand; laptop sits on a desk (pair with action "type"); food is a plate on a
  table; alarm stands on a nightstand; clock hangs on the wall; bed + action "sleep" (or expression "sleepy") = he is
  lying in bed under a blanket, bed with another action = he stands in front of his bed.
- "sign": OPTIONAL, 1-4 words printed on a paper/note/letter he holds up, used in 1-2 key scenes where a document
  tells the joke (e.g. "RESIGNATION LETTER", "BILL: $900", "EXAM: 12/100"); only with prop none. Otherwise "".
- Keep the same "setting" text for consecutive scenes in the same place (only change it when the location changes).
- "setting": the place + time of day, using one of these places (the sets are drawn for them): living room, bedroom,
  kitchen, office, meeting room, classroom, cafe, restaurant, store, bus, bathroom, gym, street, park.
  e.g. "living room at night", "office in the morning", "street outside my house during the day".
- "title": under 60 chars, curiosity + relatable (e.g. "When the alarm rings for the 5th time").
- "description": 1-2 sentences + a question for the comments.
- "hashtags": 6-8 hashtags incl. #shorts #relatable #funny.

Return ONLY JSON: {{"videos": [{{"title": "...", "description": "...", "hashtags": "...",
"scenes": [{{"setting": "...", "expression": "...", "action": "...", "other": "...", "other_expression": "...",
"event": "none", "event_obj": "none", "fx": "...", "prop": "...", "sign": "", "caption": "...", "say": "..."}}]}}]}}"""


def ask_gemini(report, n, avoid):
    try:
        sys.path.insert(0, os.path.join(HERE, '..', 'lab'))
        from own import own_brief
        mine = own_brief('bhl')
    except Exception as e:
        log('own results unavailable:', e)
        mine = ''
    report = (mine + '\n\n' + (report or '')).strip()
    prompt = PROMPT.format(report=report or '(no report today — use evergreen relatable topics)', n=n,
                           avoid='; '.join(avoid[-60:]) or 'none')
    last = None
    models = pick_models()
    for model in models + models[:3]:  # second pass over the best ones after the backoffs
        for attempt in range(3):
            try:
                r = requests.post(f'https://generativelanguage.googleapis.com/v1beta/{model}:generateContent',
                                  headers={'x-goog-api-key': GEMINI}, timeout=180,
                                  json={'contents': [{'parts': [{'text': prompt}]}],
                                        'generationConfig': {'temperature': 1.0, 'responseMimeType': 'application/json'}})
                r.raise_for_status()
                txt = r.json()['candidates'][0]['content']['parts'][0]['text']
                vids = json.loads(re.search(r'\{.*\}', txt, re.S).group(0)).get('videos', [])
                vids = [v for v in vids if valid(v)]
                if vids:
                    log(f'{model}: {len(vids)} videos')
                    return vids[:n]
                last = 'no valid videos in answer'
            except Exception as e:
                last = err(e)
                log(f'{model} attempt {attempt + 1}:', last)
                if ' 429' in last or 'quota' in last.lower() or ' 404' in last:
                    break  # this model's quota is gone: try the next model straight away
                time.sleep(15 * (attempt + 1))  # 503 high demand: back off and retry
    raise RuntimeError(f'Gemini failed: {last}')


def valid(v):
    sc = v.get('scenes') if isinstance(v, dict) else None
    if not v.get('title') or not isinstance(sc, list) or not 3 <= len(sc) <= 9:
        return False
    for s in sc:
        if not isinstance(s, dict) or not str(s.get('say', '')).strip():
            return False
        if str(s.get('expression', '')).lower() not in engine.EXPRESSIONS:
            s['expression'] = 'happy'
        if str(s.get('prop', '')).lower() not in engine.PROPS:
            s['prop'] = 'none'
        if str(s.get('action', '')).lower() not in engine.ACTIONS:
            s['action'] = 'talk'
        s['sign'] = str(s.get('sign') or '').strip()[:40] if s.get('prop', 'none') == 'none' else ''
    return True


# ---------------- Telegram ----------------
def chat_id():
    cid = os.environ.get('TELEGRAM_CHAT_ID', '').strip()
    f = os.path.join(ROOT, 'telegram_chat_id.txt')
    if not cid and os.path.exists(f):
        cid = open(f).read().strip()
    return cid


def tg_text(cid, text):
    if TG and cid:
        requests.post(f'https://api.telegram.org/bot{TG}/sendMessage', timeout=30,
                      data={'chat_id': cid, 'text': scrub(text)[:4000], 'disable_web_page_preview': 'true'})


def tg_video(cid, path, caption):
    if not (TG and cid):
        return
    try:
        with open(path, 'rb') as f:
            requests.post(f'https://api.telegram.org/bot{TG}/sendVideo', timeout=300,
                          data={'chat_id': cid, 'caption': scrub(caption)[:1000], 'supports_streaming': 'true'},
                          files={'video': f}).raise_for_status()
    except Exception as e:
        log('telegram video failed:', err(e))
        tg_text(cid, caption)


# ---------------- YouTube ----------------
def publish_time(slot):
    h, m = (int(x) for x in slot.split(':'))
    now_wib = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=7)
    t = now_wib.replace(hour=h, minute=m, second=0, microsecond=0)
    while t < now_wib + datetime.timedelta(minutes=45):
        t += datetime.timedelta(days=1)
    return t - datetime.timedelta(hours=7), t


def yt_upload(path, v, slot):
    r = requests.post('https://oauth2.googleapis.com/token', timeout=30,
                      data={'client_id': YT_ID, 'client_secret': YT_SECRET, 'refresh_token': YT_REFRESH,
                            'grant_type': 'refresh_token'})
    r.raise_for_status()
    tok = r.json()['access_token']
    when_utc, when_wib = publish_time(slot)
    title = str(v['title']).strip()
    if '#shorts' not in title.lower() and len(title) < 90:
        title += ' #shorts'
    tags = [w.lstrip('#') for w in re.split(r'[\s,]+', v.get('hashtags', '')) if w.strip('#')]
    tags = list(dict.fromkeys(tags + ['relatable', 'funny', 'cartoon', 'Big Head Life']))[:15]
    desc = f"{v.get('description', '')}\n\nSubscribe for a new relatable moment every day 😅\n\n{v.get('hashtags', '')}"
    body = {'snippet': {'title': title[:100], 'description': desc[:4900], 'tags': tags, 'categoryId': '23',
                        'defaultLanguage': 'en', 'defaultAudioLanguage': 'en'},
            'status': {'privacyStatus': 'private', 'publishAt': when_utc.strftime('%Y-%m-%dT%H:%M:%S.000Z'),
                       'selfDeclaredMadeForKids': False, 'containsSyntheticMedia': False}}
    size = os.path.getsize(path)
    r = requests.post('https://www.googleapis.com/upload/youtube/v3/videos', timeout=60,
                      params={'uploadType': 'resumable', 'part': 'snippet,status'},
                      headers={'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json; charset=UTF-8',
                               'X-Upload-Content-Type': 'video/mp4', 'X-Upload-Content-Length': str(size)},
                      data=json.dumps(body))
    r.raise_for_status()
    with open(path, 'rb') as f:
        r = requests.put(r.headers['Location'], data=f, timeout=1800,
                         headers={'Authorization': f'Bearer {tok}', 'Content-Type': 'video/mp4', 'Content-Length': str(size)})
    r.raise_for_status()
    return r.json()['id'], when_wib


# ---------------- Instagram Reels (Instagram API with Instagram Login) ----------------
IG_TAGS = '#relatable #funny #comedy #relatablememes #reels #cartoon #everydaylife'


def ig_caption(v):
    """Instagram-native caption: no YouTube tags (#shorts reads as a repost), a follow reason and a question for comments."""
    title = re.sub(r'\s*#\w+', '', v['title']).strip()
    tags = [t for t in re.split(r'\s+', v.get('hashtags', '')) if t.startswith('#') and t.lower() not in ('#shorts', '#youtubeshorts', '#short', '#ytshorts')]
    tags = ' '.join(dict.fromkeys(tags + IG_TAGS.split()))
    return (f"{title} 😅\n\n{v.get('description', '').strip()}\n\nHas this ever happened to you? Tell me below 👇\n"
            f"Follow @big.head.life for a new relatable moment every day.\n\n{tags}")[:2100]


def ig_cover_ms(path):
    """Cover frame at ~35% of the Reel: character on screen and mid-reaction (the first frame is the entry animation)."""
    try:
        d = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                                 capture_output=True, text=True).stdout.strip())
        return int(d * 0.35 * 1000)
    except Exception:
        return 4000


def ig_upload(path, v):
    base = f'https://{IG_HOST}/{IG_VER}'
    r = requests.post(f'{base}/{IG_USER}/media', timeout=60,
                      data={'media_type': 'REELS', 'upload_type': 'resumable', 'caption': ig_caption(v),
                            'share_to_feed': 'true', 'thumb_offset': str(ig_cover_ms(path)), 'access_token': IG_TOKEN})
    r.raise_for_status()
    j = r.json()
    cid, uri = j['id'], j.get('uri') or f'https://rupload.facebook.com/ig-api-upload/{IG_VER}/{j["id"]}'
    size = os.path.getsize(path)
    with open(path, 'rb') as f:
        r = requests.post(uri, data=f, timeout=600,
                          headers={'Authorization': f'OAuth {IG_TOKEN}', 'offset': '0', 'file_size': str(size)})
    r.raise_for_status()
    for _ in range(40):  # wait until Instagram has processed the video (up to ~10 min)
        time.sleep(15)
        st = requests.get(f'{base}/{cid}', params={'fields': 'status_code,status', 'access_token': IG_TOKEN}, timeout=30).json()
        code = st.get('status_code')
        if code == 'FINISHED':
            break
        if code in ('ERROR', 'EXPIRED'):
            raise RuntimeError(f"instagram processing {code}: {st.get('status')}")
    else:
        raise RuntimeError('instagram processing timeout')
    r = requests.post(f'{base}/{IG_USER}/media_publish', timeout=60, data={'creation_id': cid, 'access_token': IG_TOKEN})
    r.raise_for_status()
    return r.json().get('id')


def ig_refresh():
    """Long-lived Instagram tokens last 60 days; refreshing extends them. Run daily, harmless if it fails."""
    try:
        r = requests.get('https://graph.instagram.com/refresh_access_token', timeout=30,
                         params={'grant_type': 'ig_refresh_token', 'access_token': IG_TOKEN})
        if r.ok:
            log('instagram token refreshed, expires in', r.json().get('expires_in'), 's')
    except Exception as e:
        log('instagram token refresh failed:', err(e))


# ---------------- main ----------------
def main():
    cid = chat_id()
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(CONF_DIR, exist_ok=True)
    n = 1 if MODE == 'preview' else N
    fixed = os.environ.get('BHL_CONFIG', '').strip()      # preview an existing script (no Gemini call)
    if fixed and MODE == 'preview':
        vids = [json.load(open(os.path.join(HERE, fixed) if not os.path.isabs(fixed) else fixed))]
    else:
        vids = ask_gemini(winning_report(), n, done_titles())
    today = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=7)).strftime('%Y-%m-%d')
    if IG_TOKEN and IG_USER and MODE != 'preview' and 'instagram' in IG_HOST:
        ig_refresh()
    if MODE == 'preview' and not fixed:
        os.makedirs(os.path.join(HERE, 'previews'), exist_ok=True)
        json.dump(vids[0], open(os.path.join(HERE, 'previews', 'latest.json'), 'w'), indent=1)
    for i, v in enumerate(vids, 1):
        v['voice'] = VOICE  # one fixed narrator for the whole channel
        log(f'--- Video {i}/{len(vids)}: {v["title"]}')
        path = engine.build(v, OUT, log=log)
        notes = []
        if MODE != 'preview' and YT_ID and YT_SECRET and YT_REFRESH:
            try:
                vid, when = yt_upload(path, v, SLOTS[(i - 1) % len(SLOTS)])
                notes.append(f'📅 YouTube: tayang {when:%d %b %H:%M} WIB\nhttps://studio.youtube.com/video/{vid}/edit')
            except Exception as e:
                notes.append(f'⚠️ YouTube gagal: {err(e)}')
        if MODE != 'preview' and IG_TOKEN and IG_USER:
            try:
                mid = ig_upload(path, v)
                notes.append(f'📸 Instagram: Reels sudah tayang (id {mid})')
            except Exception as e:
                notes.append(f'⚠️ Instagram gagal: {err(e)}')
        cap = f"🧑‍🎨 Big Head Life {i}/{len(vids)}\n\n{v['title']}\n\n{v.get('description', '')}\n{v.get('hashtags', '')}"
        if notes:
            cap += '\n\n' + '\n'.join(notes)
        elif MODE == 'preview':
            cap += '\n\n🔎 PREVIEW: tidak diunggah.'
        tg_video(cid, path, cap)
        if MODE != 'preview':
            clean = {k: val for k, val in v.items() if not k.startswith('_')}
            clean['scenes'] = [{k: val for k, val in s.items() if not k.startswith('_')} for s in v['scenes']]
            json.dump(clean, open(os.path.join(CONF_DIR, f'{today}_{i}.json'), 'w'), indent=1, ensure_ascii=False)
            with open(DONE, 'a', encoding='utf-8') as f:
                f.write(v['title'].strip() + '\n')


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        log('FAILED:', err(e))
        tg_text(chat_id(), f'❌ Big Head Life gagal: {err(e)}')
        raise
