"""
One-time YouTube authorisation for the Big Head Life channel, run from GitHub Actions.

Step 1 (no CODE): sends the Google consent link to Telegram.
Step 2 (CODE=...): exchanges the code for a refresh token and stores it ENCRYPTED in bhl/yt_token.enc,
using a key derived from the YT_CLIENT_SECRET GitHub secret. Nobody has to copy the token anywhere.
"""
import base64
import hashlib
import os
import sys
import urllib.parse

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN_FILE = os.path.join(HERE, 'yt_token.enc')
REDIRECT = 'https://developers.google.com/oauthplayground'
SCOPES = 'https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly'


def fernet(secret):
    from cryptography.fernet import Fernet
    key = base64.urlsafe_b64encode(hashlib.sha256((secret + '|big-head-life').encode()).digest())
    return Fernet(key)


def load_refresh_token(secret):
    if not (secret and os.path.exists(TOKEN_FILE)):
        return ''
    try:
        return fernet(secret).decrypt(open(TOKEN_FILE, 'rb').read()).decode()
    except Exception:
        return ''


def main():
    cid = os.environ['YT_CLIENT_ID'].strip()
    secret = os.environ['YT_CLIENT_SECRET'].strip()
    code = os.environ.get('CODE', '').strip()
    tg, chat = os.environ.get('TELEGRAM_BOT_TOKEN', '').strip(), os.environ.get('TELEGRAM_CHAT_ID', '').strip()
    if not chat and os.path.exists(os.path.join(os.path.dirname(HERE), 'telegram_chat_id.txt')):
        chat = open(os.path.join(os.path.dirname(HERE), 'telegram_chat_id.txt')).read().strip()

    def say(text):
        print(text)
        if tg and chat:
            requests.post(f'https://api.telegram.org/bot{tg}/sendMessage', timeout=30,
                          data={'chat_id': chat, 'text': text, 'disable_web_page_preview': 'true'})

    if not code:
        url = 'https://accounts.google.com/o/oauth2/v2/auth?' + urllib.parse.urlencode({
            'client_id': cid, 'redirect_uri': REDIRECT, 'response_type': 'code', 'scope': SCOPES,
            'access_type': 'offline', 'prompt': 'consent select_account'})
        say('🔑 Izin YouTube untuk Big Head Life\n\n1) Buka link ini, pilih akun Google, lalu pilih channel BIG HEAD LIFE, '
            'klik Izinkan/Allow.\n2) Salin kode (teks setelah code= di alamat halaman, sampai sebelum &scope).\n'
            '3) Jalankan workflow "Big Head Life Auth" lagi dan tempel kode itu di kolom code.\n\n' + url)
        return

    code = urllib.parse.unquote(code.split('code=')[-1].split('&')[0])
    r = requests.post('https://oauth2.googleapis.com/token', timeout=30, data={
        'code': code, 'client_id': cid, 'client_secret': secret, 'redirect_uri': REDIRECT,
        'grant_type': 'authorization_code'})
    if not r.ok:
        say(f'❌ Kode ditolak Google ({r.status_code}): {r.json().get("error_description", r.json().get("error"))}\n'
            'Ulangi langkah 1 (kode hanya berlaku sekali dan beberapa menit).')
        sys.exit(1)
    rt = r.json().get('refresh_token')
    if not rt:
        say('❌ Google tidak memberi refresh token. Ulangi dari langkah 1.')
        sys.exit(1)
    print(f'::add-mask::{rt}')
    # which channel did we get?
    at = r.json()['access_token']
    ch = requests.get('https://www.googleapis.com/youtube/v3/channels', timeout=30,
                      params={'part': 'snippet', 'mine': 'true'}, headers={'Authorization': f'Bearer {at}'}).json()
    name = (ch.get('items') or [{}])[0].get('snippet', {}).get('title', '?')
    open(TOKEN_FILE, 'wb').write(fernet(secret).encrypt(rt.encode()))
    say(f'✅ YouTube terhubung ke channel: {name}\nUpload otomatis Big Head Life aktif mulai run berikutnya.'
        + ('' if 'big head' in name.lower() else '\n⚠️ Ini BUKAN channel Big Head Life. Ulangi dan pilih channel yang benar.'))


if __name__ == '__main__':
    main()
