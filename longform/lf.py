"""Shared weekly long-form engine (16:9, 6-10 min, one theme per channel).

script (Gemini, chapters of narrated beats) -> Kokoro narration -> one visual clip per beat
(moving stock footage / AI illustration with camera move / 3D simulation / number card)
-> captions + chapter titles (ASS) + music bed -> MP4 + thumbnail -> YouTube (scheduled public) -> Telegram.

A channel is a PROFILE dict (see profiles.py). Env: GEMINI_API_KEY, PIXABAY_API_KEY, CF_ACCOUNT_ID, CF_API_TOKEN,
TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, YT_CLIENT_ID, YT_CLIENT_SECRET, LF_MODEL_DIR, LF_FONT_DIR.
"""
import base64
import datetime
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import time
import traceback

import numpy as np
import requests

W, H, FPS, SR = 1920, 1080, 30, 24000
HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.environ.get('LF_MODEL_DIR', os.path.join(HERE, '..', 'models'))
FONT_DIR = os.environ.get('LF_FONT_DIR', os.path.join(HERE, '..', 'fonts'))
KEY = os.environ.get('GEMINI_API_KEY', '').strip()
PIXABAY = os.environ.get('PIXABAY_API_KEY', '').strip()
CF_ACC, CF_TOK = os.environ.get('CF_ACCOUNT_ID', '').strip(), os.environ.get('CF_API_TOKEN', '').strip()
TG, TG_CHAT = os.environ.get('TELEGRAM_BOT_TOKEN', '').strip(), os.environ.get('TELEGRAM_CHAT_ID', '').strip()
if not TG_CHAT:   # same fallback as the Shorts pipelines
    for _f in (os.path.join(HERE, '..', 'telegram_chat_id.txt'), os.path.join(HERE, '..', 'data', 'telegram_chat_id.txt')):
        if os.path.exists(_f):
            TG_CHAT = open(_f).read().strip()
            break
YT_ID, YT_SECRET = os.environ.get('YT_CLIENT_ID', '').strip(), os.environ.get('YT_CLIENT_SECRET', '').strip()
VTYPES = ('footage', 'art', 'card', 'sim')
CHAP_CARD = 2.6   # seconds of chapter title card before chapters 2..n


def log(*a):
    print(*a, flush=True)


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError(f'{cmd[0]} failed: {(r.stderr or r.stdout)[-400:]}')
    return r


# ---------------------------------------------------------------- script
def gemini_models():
    r = requests.get('https://generativelanguage.googleapis.com/v1beta/models', params={'pageSize': 200},
                     headers={'x-goog-api-key': KEY}, timeout=30)
    r.raise_for_status()
    names = [m['name'] for m in r.json().get('models', []) if 'generateContent' in m.get('supportedGenerationMethods', [])]
    bad = ('image', 'tts', 'audio', 'live', 'embedding', 'vision', 'learnlm', 'gemma', 'robotics', 'computer', 'lite')
    good = [n for n in names if 'flash' in n and not any(b in n for b in bad)]
    good.sort(key=lambda n: (float((re.findall(r'(\d+(?:\.\d+)?)', n) or ['0'])[0]), 'preview' not in n), reverse=True)
    return good[:5] or ['models/gemini-2.5-flash']


def gemini_json(prompt, check, temperature=0.9):
    last = None
    for model in gemini_models():
        for attempt in range(3):
            try:
                r = requests.post(f'https://generativelanguage.googleapis.com/v1beta/{model}:generateContent', timeout=170,
                                  headers={'x-goog-api-key': KEY},
                                  json={'contents': [{'role': 'user', 'parts': [{'text': prompt}]}],
                                        'generationConfig': {'temperature': temperature, 'responseMimeType': 'application/json'}})
                if r.status_code in (429, 503):
                    log(f'{model}: {r.status_code}, waiting'); time.sleep(30 * (attempt + 1)); continue
                r.raise_for_status()
                txt = r.json()['candidates'][0]['content']['parts'][0]['text']
                obj = json.loads(txt[txt.find('{'):txt.rfind('}') + 1])
                check(obj)
                log(f'script from {model}')
                return obj
            except requests.exceptions.Timeout as e:
                last = e
                log(f'{model} timed out, next model')
                break
            except Exception as e:
                last = e
                log(f'{model} attempt {attempt + 1}: {str(e)[:240]}')
                time.sleep(8)
    raise RuntimeError(f'Gemini failed: {last}')


def words(s):
    return len(re.findall(r"[A-Za-z0-9']+", s or ''))


def check_script(p):
    def check(s):
        ch = s.get('chapters') or []
        assert 4 <= len(ch) <= 9, f'{len(ch)} chapters'
        n = sum(words(b.get('say')) for c in ch for b in c.get('beats', []))
        assert p['min_words'] <= n <= p['max_words'], f'{n} words (want {p["min_words"]}-{p["max_words"]})'
        for c in ch:
            assert str(c.get('title', '')).strip(), 'chapter without title'
            assert 3 <= len(c.get('beats') or []) <= 16, 'chapter beat count'
            for b in c['beats']:
                assert str(b.get('say', '')).strip(), 'empty beat'
                v = b.get('visual') or {}
                assert v.get('type') in p['visuals'], f'visual type {v.get("type")}'
        for k in ('title', 'description', 'thumb_text'):
            assert str(s.get(k, '')).strip(), f'missing {k}'
        assert len(s['title']) <= 95, 'title too long'
    return check


def make_script(p, topic, done_titles):
    vt = {
        'footage': '"footage": real moving stock footage, give "query" = 2-4 plain English words a stock site would have (e.g. "solar flare sun", "city traffic night"). '
                   'Use footage ONLY when real camera footage can literally show what the words say; abstract ideas, the future, the inside of things -> art or card. '
                   + p.get('footage_rule', ''),
        'art': f'"art": an illustration made for this beat, give "prompt" = one concrete scene description (who/what, action, setting). Style is added automatically: {p["art_style"][:120]}',
        'card': '"card": a big number or short phrase on screen, give "big" (max 18 characters, e.g. "9.7 YEARS", "-273 °C") and "small" (max 50 characters)',
        'sim': '"sim": a 3D cartoon simulation of a physical event on Earth, give "event" (one of: gravity, vanish, flood, quake, meteor, darkness, freeze, heat, storm, moon, giant, shrink), '
               '"place" (backyard, street or beach), optional "target" (an everyday object) and "focus" (horizon, ground, car, house, trees, objects)',
    }
    mix = '; '.join(f'{k} {v}%' for k, v in p['mix'].items())
    prompt = f"""You write a long-form YouTube video (16:9, about {p['minutes']} minutes) for the channel "{p['name']}".
CHANNEL: {p['about']}
SERIES THEME (every long video of this channel stays inside it): {p['theme']}
TOPIC FOR THIS EPISODE: {topic or 'pick a fresh, specific, highly clickable topic inside the theme'}
Already made (do NOT repeat these subjects): {'; '.join(done_titles[-30:]) or 'none'}

WHY PEOPLE CLICK THIS CHANNEL (our best Shorts): {p['proof']}

STRUCTURE
- {p['min_words']}-{p['max_words']} words of narration in total, 5-7 chapters, 6-12 beats per chapter.
- A beat = 1-3 short spoken sentences (12-45 words) + ONE visual that shows exactly what those words say.
- Open with the strongest moment or question of the whole video in the first 2 beats (no greeting, no "in this video", no channel name).
- Every chapter ends with an open question or a teaser that pulls into the next chapter. Pay every promise off.
- Escalate: each chapter bigger or more surprising than the last. The last chapter gives the payoff and one sentence asking viewers to comment.
- Plain spoken English for a global audience, short sentences, concrete images, numbers that people can picture.
- {p['facts_rule']}
- Narrator voice: {p['narrator']}

VISUALS (field "visual" on every beat, "type" is one of {', '.join(p['visuals'])}):
{chr(10).join('- ' + vt[t] for t in p['visuals'])}
Target mix: {mix}. Never the same query/prompt twice. Never show text or logos in art prompts.

PACKAGING
- "title": max 70 characters, curiosity + stakes, no clickbait lies, no hashtags. {p['title_rule']}
- "thumb_text": 2-4 words in CAPS for the thumbnail (not the same words as the title).
- "thumb_prompt": one illustration for the thumbnail: a single dramatic, high-contrast subject, no text.
- "description": 2-3 sentences that make people want to watch (no chapters, no hashtags).
- "tags": 8-12 search phrases.
- "sources": 2-5 short source names for the facts used (e.g. "NASA", "Britannica"){', or [] if the channel has its own research log' if p.get('facts_doc') else ''}.

Return ONLY JSON:
{{"title": "...", "thumb_text": "...", "thumb_prompt": "...", "description": "...", "tags": ["..."], "sources": ["..."],
 "chapters": [{{"title": "short chapter title", "beats": [{{"say": "...", "visual": {{"type": "...", ...}}}}]}}]}}"""
    if p.get('facts_doc'):
        prompt += '\n\nRESEARCH LOG (the ONLY allowed source of statistics):\n' + p['facts_doc']
    s = gemini_json(prompt, check_script(p))
    if p.get('fact_check', True):
        s = fact_check(p, s)
    return s


def fact_check(p, s):
    prompt = ('You are a strict fact-checker and editor for a YouTube documentary script. Fix every statement that is false, exaggerated '
              'or presented as fact when it is only a theory; keep the structure, the beat count, the visuals and the length '
              f'(stay within {p["min_words"]}-{p["max_words"]} words). {p["facts_rule"]} Return the full corrected JSON in the same format.\n\n'
              + json.dumps(s, ensure_ascii=False))
    if p.get('facts_doc'):
        prompt += '\n\nRESEARCH LOG:\n' + p['facts_doc']
    try:
        return gemini_json(prompt, check_script(p), temperature=0.3)
    except Exception as e:
        log('fact-check pass failed, keeping draft:', e)
        return s


# ---------------------------------------------------------------- voice
def narrate(s, p, work):
    import soundfile as sf
    from kokoro_onnx import Kokoro
    k = Kokoro(os.path.join(MODEL_DIR, 'kokoro-v1.0.onnx'), os.path.join(MODEL_DIR, 'voices-v1.0.bin'))
    voice, speed = p['voice'], float(p.get('speed', 1.0))
    lang = 'en-gb' if voice.startswith('b') else 'en-us'
    parts, beats, t = [], [], 0.0
    for ci, ch in enumerate(s['chapters']):
        for bi, b in enumerate(ch['beats']):
            a, _ = k.create(str(b['say']).strip(), voice=voice, speed=speed, lang=lang)
            a = np.asarray(a, dtype=np.float32)
            idx = np.where(np.abs(a) > 0.01)[0]
            if len(idx):
                a = a[max(0, idx[0] - 600):idx[-1] + 2000]
            lead = CHAP_CARD if (bi == 0 and ci > 0) else (0.3 if bi == 0 else 0.12)   # chapter card plays in the silence
            tail = 0.35
            seg = np.concatenate([np.zeros(int(SR * lead), np.float32), a, np.zeros(int(SR * tail), np.float32)])
            beats.append({'ci': ci, 'bi': bi, 'start': t, 'dur': len(seg) / SR, 'speech': (t + lead, t + lead + len(a) / SR),
                          'say': str(b['say']).strip(), 'visual': b.get('visual') or {}})
            parts.append(seg)
            t += len(seg) / SR
    voice_wav = os.path.join(work, 'voice.wav')
    sf.write(voice_wav, np.concatenate(parts), SR)
    log(f'narration {t / 60:.1f} min, {len(beats)} beats')
    return beats, voice_wav, t


# ---------------------------------------------------------------- visuals
def _dl(url, path):
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(path, 'wb') as f:
            for c in r.iter_content(1 << 20):
                f.write(c)
    return path


def pixabay_video(q, used):
    if not PIXABAY:
        return None
    for qq in (q, ' '.join(q.split()[:2])):
        r = requests.get('https://pixabay.com/api/videos/', timeout=30,
                         params={'key': PIXABAY, 'q': qq[:100], 'per_page': 30, 'safesearch': 'true'})
        hits = [h for h in r.json().get('hits', []) if h['id'] not in used and h.get('duration', 0) >= 5]
        land = [h for h in hits if (h.get('videos', {}).get('large') or h.get('videos', {}).get('medium') or {}).get('width', 0)
                >= (h.get('videos', {}).get('large') or h.get('videos', {}).get('medium') or {}).get('height', 1)]
        hits = land or hits
        if hits:
            h = random.Random(q).choice(hits[:5])
            for size in ('large', 'medium', 'small'):
                v = h.get('videos', {}).get(size) or {}
                if v.get('url') and v.get('height', 0) >= 720:
                    used.add(h['id'])
                    return v['url']
    return None


_CF_OFF = [False]


def cf_image(prompt, path, seed):
    if not (CF_ACC and CF_TOK) or _CF_OFF[0]:
        return None
    for model, extra in (('@cf/black-forest-labs/flux-1-schnell', {'steps': 4}),):
        try:
            r = requests.post(f'https://api.cloudflare.com/client/v4/accounts/{CF_ACC}/ai/run/{model}', timeout=120,
                              headers={'Authorization': f'Bearer {CF_TOK}'}, json={'prompt': prompt[:2000], **extra})   # no seed: flux-schnell rejects it
            img = (r.json().get('result') or {}).get('image')
            if img:
                open(path, 'wb').write(base64.b64decode(img))
                return path
            err = str(r.json().get('errors'))
            log('cloudflare image:', err[:200])
            if 'neurons' in err.lower() or 'quota' in err.lower() or r.status_code == 429:
                _CF_OFF[0] = True
        except Exception as e:
            log('cloudflare image failed:', e)
    return None


_POLL_LAST = [0.0]


def pollinations(prompt, path, seed):
    """Free, no daily quota (one request at a time, so requests are paced). Long-form uses it FIRST to keep the shared
    Cloudflare quota (10k neurons/day) for the daily Shorts pipelines."""
    import urllib.parse
    url = 'https://image.pollinations.ai/prompt/' + urllib.parse.quote(prompt[:900]) + f'?width=1344&height=768&seed={seed}&nologo=true&model=flux'
    for attempt in range(3):
        wait = 6 - (time.time() - _POLL_LAST[0])
        if wait > 0:
            time.sleep(wait)
        try:
            r = requests.get(url, timeout=150)
            _POLL_LAST[0] = time.time()
        except Exception as e:
            log('pollinations failed:', e)
            _POLL_LAST[0] = time.time()
            continue
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(15 * (attempt + 1))
            continue
        if r.ok and r.headers.get('content-type', '').startswith('image'):
            open(path, 'wb').write(r.content)
            from PIL import Image
            im = Image.open(path).convert('RGB')   # cut the small watermark in the bottom-right corner
            im.crop((0, 0, int(im.width * 0.94), int(im.height * 0.93))).save(path, quality=95)
            return path
        log('pollinations', r.status_code, r.headers.get('content-type', ''))
    return None


ENC = ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p', '-r', str(FPS)]
GRADE = 'eq=contrast=1.05:saturation=1.08'


def clip_footage(src, dur, out, fade_in, fade_out):
    vf = f'scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1,{GRADE}'
    vf += _fades(dur, fade_in, fade_out)
    run(['ffmpeg', '-y', '-v', 'error', '-stream_loop', '-1', '-i', src, '-t', f'{dur:.3f}', '-an', '-vf', vf] + ENC + [out])


def clip_still(img, dur, out, fade_in, fade_out, seed):
    """Ken Burns: slow zoom + drift over the still, rendered as a crop on a pre-scaled 1.25x image (fast)."""
    rnd = random.Random(seed)
    zin = rnd.random() < 0.6
    dx, dy = rnd.choice([-1, 1]), rnd.choice([-1, 0, 1])
    n = max(2, int(round(dur * FPS)))
    z0, z1 = (1.0, 1.12) if zin else (1.12, 1.0)
    big_w, big_h = int(W * 1.25), int(H * 1.25)
    zexp = f"({z0}+({z1}-{z0})*on/{n})"
    vf = (f'scale={big_w}:{big_h}:force_original_aspect_ratio=increase,crop={big_w}:{big_h},'
          f"zoompan=z='{zexp}':x='(iw-iw/zoom)/2+{dx}*(iw-iw/zoom)/2*(on/{n}-0.5)':y='(ih-ih/zoom)/2+{dy}*(ih-ih/zoom)/2*(on/{n}-0.5)'"
          f':d={n}:s={W}x{H}:fps={FPS},setsar=1,{GRADE}')
    vf += _fades(dur, fade_in, fade_out)
    run(['ffmpeg', '-y', '-v', 'error', '-loop', '1', '-i', img, '-frames:v', str(n), '-vf', vf] + ENC + [out])


def _fades(dur, fade_in, fade_out):
    f = ''
    if fade_in:
        f += ',fade=t=in:st=0:d=0.35'
    if fade_out:
        f += f',fade=t=out:st={max(0.0, dur - 0.45):.3f}:d=0.45'
    return f


def font(weight='Black', size=80):
    from PIL import ImageFont
    for fn in (f'InterDisplay-{weight}.otf', 'InterDisplay-Black.otf'):
        fp = os.path.join(FONT_DIR, fn)
        if os.path.exists(fp):
            return ImageFont.truetype(fp, size)
    return ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', size)


def card_png(big, small, p, path, bg_img=None):
    from PIL import Image, ImageDraw, ImageFilter
    acc = p['accent']
    if bg_img and os.path.exists(bg_img):
        im = Image.open(bg_img).convert('RGB')
        im = _cover(im, W, H).filter(ImageFilter.GaussianBlur(18))
        im = Image.blend(im, Image.new('RGB', (W, H), (8, 10, 18)), 0.62)
    else:
        im = Image.new('RGB', (W, H), p.get('card_bg', (12, 14, 24)))
        g = Image.new('L', (W, H))
        gd = ImageDraw.Draw(g)
        for r in range(0, 900, 6):
            gd.ellipse([W / 2 - 1.4 * r, H / 2 - r, W / 2 + 1.4 * r, H / 2 + r], fill=int(60 * (1 - r / 900)))
        im = Image.composite(Image.new('RGB', (W, H), tuple(int(c * 0.5) for c in acc)), im, g)
    d = ImageDraw.Draw(im)
    big = str(big)[:24]
    size = 230
    while size > 80 and d.textlength(big, font=font('Black', size)) > W * 0.86:
        size -= 10
    fb = font('Black', size)
    bw = d.textlength(big, font=fb)
    d.text(((W - bw) / 2, H / 2 - size * 0.75), big, font=fb, fill=acc)
    if small:
        fs = font('Bold', 58)
        lines = _wrap(d, str(small)[:90], fs, W * 0.8)
        y = H / 2 + size * 0.45
        for ln in lines[:2]:
            lw = d.textlength(ln, font=fs)
            d.text(((W - lw) / 2, y), ln, font=fs, fill=(240, 240, 245))
            y += 72
    im.save(path, quality=92)
    return path


def chapter_png(ci, title, p, path, bg_img=None):
    from PIL import Image, ImageDraw, ImageFilter
    if bg_img and os.path.exists(bg_img):
        im = _cover(Image.open(bg_img).convert('RGB'), W, H).filter(ImageFilter.GaussianBlur(24))
        im = Image.blend(im, Image.new('RGB', (W, H), (6, 8, 14)), 0.7)
    else:
        im = Image.new('RGB', (W, H), (8, 10, 16))
    d = ImageDraw.Draw(im)
    fk, ft = font('Bold', 46), font('Black', 120)
    k = f'CHAPTER {ci + 1}'
    d.text(((W - d.textlength(k, font=fk)) / 2, H / 2 - 150), k, font=fk, fill=p['accent'])
    lines = _wrap(d, str(title).upper(), ft, W * 0.82)[:2]
    y = H / 2 - 70
    for ln in lines:
        d.text(((W - d.textlength(ln, font=ft)) / 2, y), ln, font=ft, fill=(255, 255, 255))
        y += 135
    d.rectangle([W / 2 - 60, y + 30, W / 2 + 60, y + 38], fill=p['accent'])
    im.save(path, quality=92)
    return path


def _wrap(d, s, f, maxw):
    out, cur = [], ''
    for w in s.split():
        t = (cur + ' ' + w).strip()
        if d.textlength(t, font=f) <= maxw:
            cur = t
        else:
            if cur:
                out.append(cur)
            cur = w
    if cur:
        out.append(cur)
    return out


def _cover(im, w, h):
    from PIL import Image
    s = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * s + 1), int(im.height * s + 1)), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


# event-first shots only (no reaction close-ups in long-form)
SHOTS = {'gravity': ['objects', 'car', 'house', 'trees'], 'vanish': ['objects', 'car', 'house', 'ground'], 'flood': ['ground', 'car', 'house', 'horizon'],
         'quake': ['ground', 'house', 'car', 'trees'], 'meteor': ['horizon', 'house'], 'darkness': ['horizon', 'house'],
         'freeze': ['horizon', 'trees', 'car', 'ground'], 'heat': ['horizon', 'trees', 'ground'], 'storm': ['horizon', 'trees', 'house'],
         'moon': ['horizon'], 'giant': ['objects', 'house', 'car'], 'shrink': ['objects', 'house', 'trees']}


def sim_clip(v, dur, out, seed, sim_dir):
    ev = v.get('event') if v.get('event') in SHOTS else 'heat'
    focus = v.get('focus') if v.get('focus') in SHOTS[ev] else SHOTS[ev][seed % len(SHOTS[ev])]
    spec = {'place': v.get('place') if v.get('place') in ('backyard', 'street', 'beach') else 'street', 'event': ev,
            'target': str(v.get('target', '') or ''), 'cam': random.Random(seed).choice(['hero', 'wide']), 'focus': focus,
            'seed': seed, 'p0': 0.15, 'p1': 1.0, 'dur': round(dur + 0.4, 2), 'scale': float(os.environ.get('LF_SIM_SCALE', '0.6')), 'wide': 1}
    tmp = out[:-4] + '_sim.mp4'
    import socket
    with socket.socket() as so:   # the 3D kit is served over http (ES modules)
        if so.connect_ex(('127.0.0.1', 8765)) != 0:
            subprocess.Popen([sys.executable, '-m', 'http.server', '8765'], cwd=sim_dir, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(1.5)
    env = dict(os.environ, SIM_W=str(W), SIM_H=str(H))
    run(['bash', os.path.join(sim_dir, 'clip.sh'), json.dumps(spec), tmp, str(FPS)], timeout=2400, env=env)
    return tmp


def make_visuals(beats, p, work, s):
    used, n = set(), len(beats)
    seeds = int(hashlib.md5(s['title'].encode()).hexdigest()[:6], 16)
    sim_left = int(p.get('max_sims', 0))
    stats = {}
    last_img = None
    for i, b in enumerate(beats):
        v, dur = b['visual'], b['dur'] - (CHAP_CARD if (b['bi'] == 0 and b['ci'] > 0) else 0)
        fi = b['bi'] == 0
        fo = (i + 1 == n) or beats[i + 1]['bi'] == 0
        out = os.path.join(work, f'v{i:03d}.mp4')
        kind = v.get('type')
        order = {'sim': ['sim', 'footage', 'art', 'card'], 'footage': ['footage', 'art', 'card'],
                 'art': ['art', 'footage', 'card'], 'card': ['card']}.get(kind, ['footage', 'art', 'card'])
        if 'footage' not in p['visuals']:
            order = [o for o in order if o != 'footage']
        done = None
        for k in order:
            try:
                if k == 'sim':
                    if sim_left <= 0 or not p.get('sim_dir') or dur > 14:
                        continue
                    src = sim_clip(v, dur, out, seeds + i, p['sim_dir'])
                    clip_footage(src, dur, out, fi, fo)
                    sim_left -= 1
                elif k == 'footage':
                    q = v.get('query') or v.get('prompt') or b['say']
                    url = pixabay_video(' '.join(str(q).split()[:5]), used)
                    if not url:
                        continue
                    src = _dl(url, out[:-4] + '_src.mp4')
                    clip_footage(src, dur, out, fi, fo)
                elif k == 'art':
                    pr = f"{str(v.get('prompt') or v.get('query') or b['say']).strip().rstrip('.')}. {p['art_style']}"
                    img = out[:-4] + '.jpg'
                    if not (pollinations(pr, img, seeds + i) or cf_image(pr, img, seeds + i)):
                        continue
                    last_img = img
                    clip_still(img, dur, out, fi, fo, seeds + i)
                else:
                    big = v.get('big') or (b['say'].split('.')[0][:18])
                    png = card_png(big, v.get('small', ''), p, out[:-4] + '_card.jpg', last_img)
                    clip_still(png, dur, out, fi, fo, seeds + i)
                done = k
                break
            except Exception as e:
                log(f'  beat {i + 1} {k} failed: {str(e)[:200]}')
        if not done:
            raise RuntimeError(f'no visual for beat {i + 1}')
        if b['bi'] == 0 and b['ci'] > 0:   # chapter card in the lead-in silence, then the beat visual
            body = out[:-4] + '_body.mp4'
            os.replace(out, body)
            png = chapter_png(b['ci'], s['chapters'][b['ci']]['title'], p, out[:-4] + '_chap.jpg', last_img)
            card = out[:-4] + '_chap.mp4'
            clip_still(png, CHAP_CARD, card, True, True, seeds + 999 + i)
            lst = out[:-4] + '_parts.txt'
            open(lst, 'w').write(f"file '{os.path.abspath(card)}'\nfile '{os.path.abspath(body)}'\n")
            run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', lst, '-c', 'copy', out])
        b['clip'], b['made'] = out, done
        stats[done] = stats.get(done, 0) + 1
        if (i + 1) % 10 == 0:
            log(f'  visuals {i + 1}/{n} {stats}')
    log('visuals done', stats)
    return stats


# ---------------------------------------------------------------- audio
def music_bed(total, beats, seed, path, mood='calm'):
    """Copyright-free ambient pad (synthesised), ducked under the narration."""
    import soundfile as sf
    sr = 24000
    n = int(total * sr) + sr
    t = np.arange(n) / sr
    rnd = np.random.default_rng(seed)
    roots = {'calm': [220.0, 174.6, 196.0, 164.8], 'tense': [146.8, 138.6, 155.6, 130.8], 'bright': [261.6, 196.0, 220.0, 174.6]}[mood]
    bar = 8.0
    out = np.zeros(n, np.float32)
    for k in range(int(total / bar) + 2):
        f = roots[k % len(roots)]
        i0 = int(k * bar * sr)
        m = min(n - i0, int((bar + 2) * sr))
        if m <= 0:
            break
        x = np.arange(m) / sr
        env = np.minimum(1, x / 2.5) * np.minimum(1, np.maximum(0, (bar + 2 - x) / 2.5))
        chord = sum(np.sin(2 * np.pi * f * r * x + rnd.random() * 6) * a for r, a in ((1, .5), (1.5, .3), (2, .25), (2.52, .12), (0.5, .35)))
        shimmer = 0.06 * np.sin(2 * np.pi * f * 4 * x) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.25 * x))
        out[i0:i0 + m] += (env * (chord + shimmer)).astype(np.float32)
    out /= max(1e-6, np.abs(out).max())
    duck = np.full(n, 1.0, np.float32)
    for b in beats:
        a, z = int(b['speech'][0] * sr), int(b['speech'][1] * sr)
        duck[a:z] = 0.38
    k = int(0.3 * sr)
    duck = np.convolve(duck, np.ones(k) / k, 'same').astype(np.float32)
    out = out * duck * 0.16
    fade = int(3 * sr)
    out[:fade] *= np.linspace(0, 1, fade)
    out[-fade:] *= np.linspace(1, 0, fade)
    sf.write(path, out, sr)
    return path


# ---------------------------------------------------------------- captions + chapters (ASS)
def ass_time(t):
    t = max(0.0, t)
    return f'{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}'


def ass_color(rgb, a=0):
    r, g, b = rgb
    return f'&H{a:02X}{b:02X}{g:02X}{r:02X}'


def write_ass(beats, s, p, path):
    acc = ass_color(p['accent'])
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Inter Display,62,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,5,2,2,160,160,70,1
Style: Chap,Inter Display,104,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,1,0,1,6,3,5,120,120,60,1
Style: Kick,Inter Display,46,{acc},{acc},&H00000000,&H00000000,-1,0,0,0,100,100,4,0,1,4,2,5,120,120,60,1
Style: Tag,Inter Display,34,&H40FFFFFF,&H40FFFFFF,&H64000000,&H00000000,-1,0,0,0,100,100,2,0,1,2,0,7,48,48,40,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    total = beats[-1]['start'] + beats[-1]['dur']
    ev.append(f'Dialogue: 0,{ass_time(0)},{ass_time(total)},Tag,,0,0,0,,{p["name"].upper()}')
    for b in beats:
        a, z = b['speech']
        toks = b['say'].split()
        if not toks:
            continue
        groups, cur = [], []
        for w in toks:
            cur.append(w)
            if len(cur) >= 7 or (len(cur) >= 4 and re.search(r'[.,;:!?]$', w)):
                groups.append(cur); cur = []
        if cur:
            groups.append(cur)
        lens = [sum(len(w) + 1 for w in g) for g in groups]
        tot = sum(lens)
        t = a
        for g, ln in zip(groups, lens):
            d = (z - a) * ln / tot
            ev.append(f'Dialogue: 1,{ass_time(t)},{ass_time(t + d - 0.02)},Cap,,0,0,0,,{_ass_txt(" ".join(g))}')
            t += d
    open(path, 'w', encoding='utf-8').write(head + '\n'.join(ev) + '\n')


def _ass_txt(s):
    return str(s).replace('{', '(').replace('}', ')').replace('\n', ' ')


# ---------------------------------------------------------------- assembly
def assemble(beats, voice_wav, music_wav, ass_path, out):
    work = os.path.dirname(out)
    lst = os.path.join(work, 'clips.txt')
    open(lst, 'w').write(''.join(f"file '{os.path.abspath(b['clip'])}'\n" for b in beats))
    silent = os.path.join(work, 'silent.mp4')
    run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', lst, '-c', 'copy', silent])
    fonts = os.path.abspath(FONT_DIR)
    run(['ffmpeg', '-y', '-v', 'error', '-i', silent, '-i', voice_wav, '-i', music_wav,
         '-filter_complex', f"[0:v]ass={ass_path}:fontsdir={fonts}[v];"
                            '[1:a]aresample=48000,volume=1.0[a1];[2:a]aresample=48000[a2];'
                            '[a1][a2]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]',
         '-map', '[v]', '-map', '[a]', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-pix_fmt', 'yuv420p',
         '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', out], timeout=7200)
    return out


def thumbnail(s, p, work, path):
    from PIL import Image, ImageDraw, ImageFilter
    seed = int(hashlib.md5(s['title'].encode()).hexdigest()[:6], 16)
    img = os.path.join(work, 'thumb_art.jpg')
    pr = f"{s.get('thumb_prompt') or s['title']}. {p['art_style']}, dramatic close-up composition, strong contrast"
    if not (pollinations(pr, img, seed) or cf_image(pr, img, seed)):
        arts = sorted(f for f in os.listdir(work) if re.match(r'v\d{3}\.jpg$', f))
        img = os.path.join(work, arts[len(arts) // 3]) if arts else None
    tw, th = 1280, 720
    if img and os.path.exists(img):
        im = _cover(Image.open(img).convert('RGB'), tw, th)
    else:
        im = Image.new('RGB', (tw, th), (14, 16, 28))
    shade = Image.new('L', (tw, th))
    sd = ImageDraw.Draw(shade)
    for x in range(tw):
        sd.line([(x, 0), (x, th)], fill=int(205 * max(0, 1 - x / (tw * 0.62)) ** 1.3))
    im = Image.composite(Image.new('RGB', (tw, th), (0, 0, 0)), im, shade)
    d = ImageDraw.Draw(im)
    txt = str(s['thumb_text']).upper().split()
    lines, cur = [], ''
    for w in txt:
        t = (cur + ' ' + w).strip()
        if len(t) <= 11 or not cur:
            cur = t
        else:
            lines.append(cur); cur = w
    lines.append(cur)
    lines = lines[:3]
    size = 150
    while size > 70 and max(d.textlength(l, font=font('Black', size)) for l in lines) > tw * 0.58:
        size -= 6
    f = font('Black', size)
    y = (th - len(lines) * size * 1.02) / 2
    for i, ln in enumerate(lines):
        col = p['accent'] if i == len(lines) - 1 else (255, 255, 255)
        for dx, dy in ((6, 6), (4, 4)):
            d.text((48 + dx, y + dy), ln, font=f, fill=(0, 0, 0))
        d.text((48, y), ln, font=f, fill=col, stroke_width=3, stroke_fill=(0, 0, 0))
        y += size * 1.02
    im.save(path, quality=90)
    return path


def contact_sheet(video, thumb, total, path):
    """8 frames across the video + the thumbnail, for a quick visual check (committed by preview runs)."""
    from PIL import Image
    tw, th = 640, 360
    sheet = Image.new('RGB', (tw * 3, th * 3), (0, 0, 0))
    for k, f in enumerate([0.03, 0.14, 0.26, 0.38, 0.5, 0.62, 0.75, 0.9]):
        fp = path[:-4] + f'_{k}.jpg'
        run(['ffmpeg', '-y', '-v', 'error', '-ss', f'{total * f:.2f}', '-i', video, '-frames:v', '1', '-vf', f'scale={tw}:{th}', fp])
        sheet.paste(Image.open(fp), ((k % 3) * tw, (k // 3) * th))
        os.remove(fp)
    sheet.paste(Image.open(thumb).convert('RGB').resize((tw, th)), (2 * tw, 2 * th))
    sheet.save(path, quality=80)


# ---------------------------------------------------------------- YouTube + Telegram
def publish_time(weekday, hhmm):
    """Next WIB weekday (0=Mon) at HH:MM at least 2 h away -> (utc, wib)."""
    h, m = (int(x) for x in hhmm.split(':'))
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=7)
    t = now.replace(hour=h, minute=m, second=0, microsecond=0)
    t += datetime.timedelta(days=(weekday - t.weekday()) % 7)
    while t < now + datetime.timedelta(hours=2):
        t += datetime.timedelta(days=7)
    return t - datetime.timedelta(hours=7), t


def yt_upload(p, path, thumb, title, desc, tags):
    refresh = p['refresh_token']()
    if not (YT_ID and YT_SECRET and refresh):
        raise RuntimeError('YouTube credentials missing')
    when_utc, when_wib = publish_time(*p['slot'])

    def token():
        r = requests.post('https://oauth2.googleapis.com/token', timeout=30,
                          data={'client_id': YT_ID, 'client_secret': YT_SECRET, 'refresh_token': refresh, 'grant_type': 'refresh_token'})
        if r.status_code != 200:
            raise RuntimeError(f'token {r.status_code}: {r.text[:200]}')
        return r.json()['access_token']
    tok = token()
    me = requests.get('https://www.googleapis.com/youtube/v3/channels', params={'part': 'snippet', 'mine': 'true'},
                      headers={'Authorization': f'Bearer {tok}'}, timeout=30).json()
    got = ((me.get('items') or [{}])[0].get('snippet') or {})
    if not got:   # upload-only tokens cannot read the channel: nothing to compare, the token secret is per channel anyway
        log('channel check skipped (token has no read scope)')
    elif p.get('channel_check') and p['channel_check'].lower() not in (str(got.get('customUrl', '')).lower(), str(got.get('title', '')).lower()):
        raise RuntimeError(f'token belongs to {got.get("title")} ({got.get("customUrl")}), not {p["channel_check"]}: upload blocked')
    body = {'snippet': {'title': title[:100], 'description': desc[:4900], 'tags': tags[:15], 'categoryId': p.get('category', '27'),
                        'defaultLanguage': 'en', 'defaultAudioLanguage': 'en'},
            'status': {'privacyStatus': 'private', 'publishAt': when_utc.strftime('%Y-%m-%dT%H:%M:%S.000Z'),
                       'selfDeclaredMadeForKids': False, 'embeddable': True, 'containsSyntheticMedia': True}}
    size = os.path.getsize(path)
    last = None
    for attempt in range(3):
        try:
            tok = token()
            r = requests.post('https://www.googleapis.com/upload/youtube/v3/videos', timeout=60,
                              params={'uploadType': 'resumable', 'part': 'snippet,status', 'notifySubscribers': 'true'},
                              headers={'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json; charset=UTF-8',
                                       'X-Upload-Content-Type': 'video/mp4', 'X-Upload-Content-Length': str(size)}, data=json.dumps(body))
            if r.status_code != 200:
                raise RuntimeError(f'init {r.status_code}: {r.text[:300]}')
            with open(path, 'rb') as f:
                r = requests.put(r.headers['Location'], data=f, timeout=3600,
                                 headers={'Authorization': f'Bearer {tok}', 'Content-Type': 'video/mp4', 'Content-Length': str(size)})
            if r.status_code not in (200, 201):
                raise RuntimeError(f'upload {r.status_code}: {r.text[:300]}')
            vid = r.json()['id']
            log('youtube uploaded', vid, f'publish {when_wib:%a %d %b %H:%M} WIB')
            break
        except Exception as e:
            last = e
            log('upload attempt', attempt + 1, 'failed:', e)
            if any(x in str(e) for x in ('invalid_grant', 'quotaExceeded', 'uploadLimitExceeded', 'blocked')):
                raise
            time.sleep(30 * (attempt + 1))
    else:
        raise RuntimeError(str(last)[:300])
    thumb_ok = ''
    try:
        with open(thumb, 'rb') as f:
            r = requests.post('https://www.googleapis.com/upload/youtube/v3/thumbnails/set', params={'videoId': vid}, timeout=120,
                              headers={'Authorization': f'Bearer {token()}', 'Content-Type': 'image/jpeg'}, data=f.read())
        thumb_ok = 'ok' if r.ok else f'{r.status_code} {r.text[:160]}'
    except Exception as e:
        thumb_ok = str(e)[:160]
    log('thumbnail:', thumb_ok)
    return vid, when_wib, thumb_ok


def tg_photo(path, caption):
    if not (TG and TG_CHAT):
        return
    for attempt in range(3):
        try:
            with open(path, 'rb') as f:
                r = requests.post(f'https://api.telegram.org/bot{TG}/sendPhoto', timeout=120,
                                  data={'chat_id': TG_CHAT, 'caption': caption[:1024], 'parse_mode': 'HTML'}, files={'photo': f})
            if r.ok:
                return
            log('telegram', r.status_code, r.text[:200])
        except Exception as e:
            log('telegram failed:', e)
        time.sleep(10)


def tg_text(text):
    if TG and TG_CHAT:
        try:
            requests.post(f'https://api.telegram.org/bot{TG}/sendMessage', timeout=60, data={'chat_id': TG_CHAT, 'text': text[:4000]})
        except Exception as e:
            log('telegram text failed:', e)


def fmt_ts(sec):
    sec = int(sec)
    return f'{sec // 60}:{sec % 60:02d}' if sec < 3600 else f'{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}'


# ---------------------------------------------------------------- main
def produce(p, upload=True, topic=None, script=None):
    state_path = os.path.join(HERE, 'state', p['key'] + '.json')
    os.makedirs(os.path.dirname(state_path), exist_ok=True)
    state = json.load(open(state_path)) if os.path.exists(state_path) else {'done': []}
    out_dir = os.path.join(HERE, '..', 'out', 'longform', p['key'])
    work = os.path.join(out_dir, 'work')
    os.makedirs(work, exist_ok=True)
    t0 = time.time()
    s = script or make_script(p, topic, [d['title'] for d in state['done']])
    json.dump(s, open(os.path.join(out_dir, 'script.json'), 'w'), ensure_ascii=False, indent=1)
    log(f"[{p['key']}] {s['title']} | {len(s['chapters'])} chapters, {sum(len(c['beats']) for c in s['chapters'])} beats, "
        f"{sum(words(b['say']) for c in s['chapters'] for b in c['beats'])} words")
    beats, voice_wav, total = narrate(s, p, work)
    stats = make_visuals(beats, p, work, s)
    music = music_bed(total, beats, len(s['title']), os.path.join(work, 'music.wav'), p.get('music', 'calm'))
    ass = os.path.join(work, 'subs.ass')
    write_ass(beats, s, p, ass)
    video = os.path.join(out_dir, re.sub(r'[^a-z0-9]+', '_', s['title'].lower()).strip('_')[:60] + '.mp4')
    assemble(beats, voice_wav, music, ass, video)
    thumb = thumbnail(s, p, work, os.path.join(out_dir, 'thumbnail.jpg'))
    try:
        contact_sheet(video, thumb, total, os.path.join(out_dir, 'sheet.jpg'))
    except Exception as e:
        log('contact sheet failed:', e)
    chapters = []
    for ci, ch in enumerate(s['chapters']):
        b0 = next(b for b in beats if b['ci'] == ci)
        chapters.append(f"{fmt_ts(0 if ci == 0 else b0['start'])} {ch['title']}")
    desc = (s['description'].strip() + '\n\n' + '\n'.join(chapters) + '\n\n' +
            (('Sources: ' + ', '.join(s.get('sources') or []) + '\n') if s.get('sources') else '') +
            p.get('desc_footer', '') + '\n\n' + ' '.join(p.get('hashtags', [])))
    tags = list(dict.fromkeys([str(t) for t in (s.get('tags') or [])] + p.get('tags', [])))
    open(os.path.join(out_dir, 'description.txt'), 'w').write(s['title'] + '\n\n' + desc)
    mins = total / 60
    log(f'[{p["key"]}] video ready: {mins:.1f} min, {os.path.getsize(video) / 1e6:.0f} MB, {(time.time() - t0) / 60:.0f} min to make')
    yt = None
    if upload:
        try:
            yt = yt_upload(p, video, thumb, s['title'], desc, tags)
        except Exception as e:
            traceback.print_exc()
            yt = ('', str(e)[:300], '')
    cap = f"📺 <b>{p['name']} - video panjang mingguan</b> ({mins:.1f} menit, 16:9)\n\n<b>{s['title']}</b>\n"
    if yt and yt[0]:
        cap += (f"\n📅 Sudah diunggah, tayang publik {yt[1]:%a %d %b %H:%M} WIB.\n"
                f"Cek fakta sebelum jam tayang:\nhttps://studio.youtube.com/video/{yt[0]}/edit")
        if yt[2] != 'ok':
            cap += f'\n⚠️ Thumbnail tidak terpasang ({yt[2][:80]}). Pasang manual dari gambar ini.'
    elif yt:
        cap += f'\n⚠️ Upload gagal: {yt[1][:200]}\nVideo ada di GitHub → Actions → artifact.'
        if 'credentials missing' in yt[1]:
            cap += f'\nChannel ini belum diberi izin upload: jalankan workflow "Long Form Auth" (channel {p["key"]}).'
    else:
        cap += '\n🧪 Mode uji: tidak diunggah. Video ada di GitHub → Actions → artifact.'
    tg_photo(thumb, cap)
    tg_text(f'📝 {p["name"]} - naskah video panjang (cek fakta):\n\n' + '\n\n'.join(
        f"{ci + 1}. {c['title'].upper()}\n" + ' '.join(b['say'] for b in c['beats']) for ci, c in enumerate(s['chapters'])))
    if upload and yt and yt[0]:
        state['done'].append({'title': s['title'], 'date': datetime.date.today().isoformat(), 'id': yt[0], 'minutes': round(mins, 1)})
        json.dump(state, open(state_path, 'w'), indent=1)
    return video, thumb, s, yt, stats
