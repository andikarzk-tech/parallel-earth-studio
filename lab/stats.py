"""Viral lab: public numbers of every channel's uploads (no API keys), saved to lab/stats.json."""
import json, subprocess, sys, time, os
CHANNELS = {'pe': '@whatifparallelearth', 'gp': '@goldenpipsid', 'bhl': '@BigHeadLife', 'tn': '@tinynewslive',
            'htl': '@howtheylived1800s'}
out = {}
for key, h in CHANNELS.items():
    rows = []
    for tab in ('shorts', 'videos'):
        try:
            r = subprocess.run(['yt-dlp', '--flat-playlist', '-J', f'https://www.youtube.com/{h}/{tab}'],
                               capture_output=True, text=True, timeout=300)
            d = json.loads(r.stdout or '{}')
        except Exception as e:
            print(key, tab, 'error', e)
            continue
        for i, e in enumerate(d.get('entries') or []):
            rows.append({'id': e.get('id'), 'title': e.get('title'), 'views': e.get('view_count'), 'tab': tab,
                         'rank': i, 'duration': e.get('duration')})
    out[key] = {'handle': h, 'videos': rows, 'at': time.strftime('%Y-%m-%d %H:%M')}
    vs = [v['views'] or 0 for v in rows if v['tab'] == 'shorts']
    print(key, len(rows), 'shorts', len(vs), 'median', sorted(vs)[len(vs) // 2] if vs else None)
json.dump(out, open(os.path.join(os.path.dirname(__file__), 'stats.json'), 'w'), indent=1)
