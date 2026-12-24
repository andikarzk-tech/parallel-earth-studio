"""Set the given Golden Pips videos to private (duplicates cleanup).
Env: YT_CLIENT_ID, YT_CLIENT_SECRET, GP_YT_REFRESH_TOKEN, IDS (comma-separated video ids).
Only touches videos that belong to the Golden Pips channel."""
import os
import sys

import requests

API = 'https://www.googleapis.com/youtube/v3'
r = requests.post('https://oauth2.googleapis.com/token', timeout=30, data={
    'client_id': os.environ['YT_CLIENT_ID'].strip(), 'client_secret': os.environ['YT_CLIENT_SECRET'].strip(),
    'refresh_token': os.environ['GP_YT_REFRESH_TOKEN'].strip(), 'grant_type': 'refresh_token'})
r.raise_for_status()
H = {'Authorization': f"Bearer {r.json()['access_token']}"}
print('token scope:', r.json().get('scope'))

me = requests.get(f'{API}/channels', params={'part': 'snippet', 'mine': 'true'}, headers=H, timeout=30).json()
cid = (me.get('items') or [{}])[0].get('id')
print('token channel:', cid, (me.get('items') or [{}])[0].get('snippet', {}).get('title'))

ids = [i.strip() for i in os.environ['IDS'].split(',') if i.strip()]
v = requests.get(f'{API}/videos', params={'part': 'snippet,status', 'id': ','.join(ids)}, headers=H, timeout=30).json()
fail = 0
for it in v.get('items', []):
    vid, sn, st = it['id'], it['snippet'], it['status']
    if sn.get('channelId') != cid:
        print('SKIP (not this channel):', vid)
        fail += 1
        continue
    if st.get('privacyStatus') == 'private':
        print('already private:', vid, sn.get('title'))
        continue
    body = {'id': vid, 'status': {'privacyStatus': 'private', 'embeddable': st.get('embeddable', True),
                                  'license': st.get('license', 'youtube'), 'publicStatsViewable': st.get('publicStatsViewable', True),
                                  'selfDeclaredMadeForKids': st.get('madeForKids', False)}}
    u = requests.put(f'{API}/videos', params={'part': 'status'}, json=body, headers=H, timeout=30)
    print('PRIVATE' if u.ok else f'FAILED {u.status_code} {u.text[:200]}', vid, sn.get('title'))
    fail += 0 if u.ok else 1
missing = set(ids) - {it['id'] for it in v.get('items', [])}
if missing:
    print('not found:', missing)
sys.exit(1 if fail else 0)
