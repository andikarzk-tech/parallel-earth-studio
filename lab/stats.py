"""Viral lab: public numbers of every channel's uploads via the YouTube Data API, saved to lab/stats.json.
Public video data can be read with any token that has read scope; Parallel Earth's token has it."""
import json, os, time, requests
CHANNELS = {'pe': '@whatifparallelearth', 'gp': '@goldenpipsid', 'bhl': '@BigHeadLife', 'tn': '@tinynewslive',
            'htl': '@howtheylived1800s'}
API = 'https://www.googleapis.com/youtube/v3/'
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bhl'))
from auth import load_refresh_token          # Big Head Life's token carries youtube.readonly
tok = requests.post('https://oauth2.googleapis.com/token', timeout=30, data={
    'client_id': os.environ['YT_CLIENT_ID'], 'client_secret': os.environ['YT_CLIENT_SECRET'],
    'refresh_token': load_refresh_token(os.environ['YT_CLIENT_SECRET'].strip()), 'grant_type': 'refresh_token'}).json()['access_token']
H = {'Authorization': f'Bearer {tok}'}


def get(path, **params):
    r = requests.get(API + path, headers=H, params=params, timeout=30)
    r.raise_for_status()
    return r.json()


out = {}
for key, handle in CHANNELS.items():
    ch = get('channels', part='snippet,statistics,contentDetails', forHandle=handle).get('items', [])
    if not ch:
        print(key, 'not found')
        continue
    ch = ch[0]
    uploads = ch['contentDetails']['relatedPlaylists']['uploads']
    ids, page = [], None
    while len(ids) < 300:
        d = get('playlistItems', part='contentDetails', playlistId=uploads, maxResults=50, **({'pageToken': page} if page else {}))
        ids += [i['contentDetails']['videoId'] for i in d.get('items', [])]
        page = d.get('nextPageToken')
        if not page:
            break
    vids = []
    for k in range(0, len(ids), 50):
        d = get('videos', part='snippet,statistics,contentDetails,status', id=','.join(ids[k:k + 50]))
        for v in d.get('items', []):
            st = v.get('statistics', {})
            vids.append({'id': v['id'], 'title': v['snippet']['title'], 'date': v['snippet']['publishedAt'][:16],
                         'views': int(st.get('viewCount', 0)), 'likes': int(st.get('likeCount', 0)),
                         'comments': int(st.get('commentCount', 0)), 'duration': v['contentDetails']['duration'],
                         'privacy': v.get('status', {}).get('privacyStatus')})
    s = ch['statistics']
    out[key] = {'handle': handle, 'subs': int(s.get('subscriberCount', 0)), 'views': int(s.get('viewCount', 0)),
                'count': int(s.get('videoCount', 0)), 'videos': vids, 'at': time.strftime('%Y-%m-%d %H:%M')}
    vs = sorted(v['views'] for v in vids)
    print(key, 'subs', out[key]['subs'], 'videos', len(vids), 'median', vs[len(vs) // 2] if vs else None, 'max', vs[-1] if vs else None)
json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stats.json'), 'w'), indent=1)
