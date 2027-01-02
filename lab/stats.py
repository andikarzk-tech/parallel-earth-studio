"""Viral lab: public numbers of every channel's uploads (no API keys), saved to lab/stats.json."""
import json, subprocess, sys, time, os
CHANNELS = {'pe': '@whatifparallelearth', 'gp': '@goldenpipsid', 'bhl': '@BigHeadLife', 'tn': '@tinynewslive',
            'htl': '@howtheylived1800s'}
out = {}
for key, h in CHANNELS.items():
    rows = []
    for tab in ('shorts', 'videos'):
        # full metadata per upload (the flat list has no view counts for Shorts); newest 80 per tab
        try:
            r = subprocess.run(['yt-dlp', '-j', '--skip-download', '--ignore-errors', '--no-warnings', '--playlist-end', '80',
                                f'https://www.youtube.com/{h}/{tab}'], capture_output=True, text=True, timeout=1500)
        except Exception as e:
            print(key, tab, 'error', e)
            continue
        for i, line in enumerate(l for l in r.stdout.splitlines() if l.strip().startswith('{')):
            try:
                e = json.loads(line)
            except Exception:
                continue
            rows.append({'id': e.get('id'), 'title': e.get('title'), 'views': e.get('view_count'), 'likes': e.get('like_count'),
                         'comments': e.get('comment_count'), 'date': e.get('upload_date'), 'tab': tab, 'rank': i,
                         'duration': e.get('duration')})
        if r.stderr.strip():
            print(key, tab, r.stderr.strip().splitlines()[-1][:200])
    out[key] = {'handle': h, 'videos': rows, 'at': time.strftime('%Y-%m-%d %H:%M')}
    vs = [v['views'] or 0 for v in rows if v['tab'] == 'shorts']
    print(key, len(rows), 'shorts', len(vs), 'median', sorted(vs)[len(vs) // 2] if vs else None)
json.dump(out, open(os.path.join(os.path.dirname(__file__), 'stats.json'), 'w'), indent=1)
