"""One-time YouTube authorisation for a long-form channel that has no upload token yet (Tiny News, Papibel's jurnal, ...).
Run from GitHub Actions (workflow "Long Form Auth"):
  step 1, CODE empty: sends the Google consent link to Telegram;
  step 2, CODE=...: exchanges the code and stores the refresh token ENCRYPTED in longform/tokens/<channel>.enc
  (key derived from the YT_CLIENT_SECRET secret, same scheme as bhl/auth.py). Nobody copies the token anywhere."""
import base64
import hashlib
import os
import sys
import urllib.parse

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
REDIRECT = 'https://developers.google.com/oauthplayground'
SCOPES = 'https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly'


def _fernet(secret, key):
    from cryptography.fernet import Fernet
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256((secret + '|longform|' + key).encode()).digest()))


def token_file(key):
    return os.path.join(HERE, 'tokens', key + '.enc')


def load(key):
    secret = os.environ.get('YT_CLIENT_SECRET', '').strip()
    if not (secret and os.path.exists(token_file(key))):
        return ''
    try:
        return _fernet(secret, key).decrypt(open(token_file(key), 'rb').read()).decode()
    except Exception:
        return ''


def main():
    from profiles import PROFILES
    key = os.environ['CHANNEL'].strip()
    p = PROFILES[key]
    cid, secret = os.environ['YT_CLIENT_ID'].strip(), os.environ['YT_CLIENT_SECRET'].strip()
    code = os.environ.get('CODE', '').strip()
    tg, chat = os.environ.get('TELEGRAM_BOT_TOKEN', '').strip(), os.environ.get('TELEGRAM_CHAT_ID', '').strip()
    cf = os.path.join(HERE, '..', 'telegram_chat_id.txt')
    if not chat and os.path.exists(cf):
        chat = open(cf).read().strip()

    def say(text):
        print(text)
        if tg and chat:
            requests.post(f'https://api.telegram.org/bot{tg}/sendMessage', timeout=30,
                          data={'chat_id': chat, 'text': text, 'disable_web_page_preview': 'true'})

    if not code:
        url = 'https://accounts.google.com/o/oauth2/v2/auth?' + urllib.parse.urlencode({
            'client_id': cid, 'redirect_uri': REDIRECT, 'response_type': 'code', 'scope': SCOPES,
            'access_type': 'offline', 'prompt': 'consent select_account'})
        say(f'🔑 Izin YouTube untuk video panjang {p["name"]}\n\n1) Buka link ini, pilih akun Google, lalu pilih channel {p["name"].upper()}, '
            'klik Izinkan/Allow.\n2) Salin kode (teks setelah code= di alamat halaman, sampai sebelum &scope).\n'
            f'3) Jalankan workflow "Long Form Auth" lagi: channel = {key}, tempel kode itu di kolom code.\n\n' + url)
        return
    code = urllib.parse.unquote(code.split('code=')[-1].split('&')[0])
    r = requests.post('https://oauth2.googleapis.com/token', timeout=30, data={
        'code': code, 'client_id': cid, 'client_secret': secret, 'redirect_uri': REDIRECT, 'grant_type': 'authorization_code'})
    if not r.ok:
        say(f'❌ Kode ditolak Google ({r.status_code}): {r.json().get("error_description", r.json().get("error"))}\n'
            'Ulangi langkah 1 (kode hanya berlaku sekali dan beberapa menit).')
        sys.exit(1)
    rt = r.json().get('refresh_token')
    if not rt:
        say('❌ Google tidak memberi refresh token. Ulangi dari langkah 1.')
        sys.exit(1)
    print(f'::add-mask::{rt}')
    ch = requests.get('https://www.googleapis.com/youtube/v3/channels', timeout=30, params={'part': 'snippet', 'mine': 'true'},
                      headers={'Authorization': f'Bearer {r.json()["access_token"]}'}).json()
    sn = (ch.get('items') or [{}])[0].get('snippet', {})
    name, handle = sn.get('title', '?'), str(sn.get('customUrl', '')).lower()
    if p.get('channel_check') and p['channel_check'].lower() not in (handle, name.lower()):
        say(f'⚠️ Token ini milik channel "{name}" ({handle}), BUKAN {p["name"]}. Tidak disimpan. Ulangi dan pilih channel yang benar.')
        sys.exit(1)
    os.makedirs(os.path.dirname(token_file(key)), exist_ok=True)
    open(token_file(key), 'wb').write(_fernet(secret, key).encrypt(rt.encode()))
    say(f'✅ YouTube terhubung ke channel: {name}\nVideo panjang mingguan {p["name"]} akan diunggah otomatis mulai run berikutnya.')


if __name__ == '__main__':
    sys.path.insert(0, HERE)
    main()
