"""What worked on OUR channel: the best and worst of our own uploads (from lab/stats.json, refreshed daily)."""
import json, os, urllib.request

RAW = 'https://raw.githubusercontent.com/andikarzk-tech/parallel-earth-studio/main/lab/stats.json'


def _load():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stats.json')
    try:
        return json.load(open(p))
    except Exception:
        try:
            return json.loads(urllib.request.urlopen(RAW, timeout=20).read())
        except Exception:
            return {}


def own_brief(key, n=6, min_age_days=2):
    import datetime
    d = _load().get(key) or {}
    now = datetime.datetime.utcnow()
    vids = [v for v in d.get('videos', []) if v.get('privacy') == 'public'
            and (now - datetime.datetime.fromisoformat(v['date'])).days >= min_age_days]
    if len(vids) < 6:
        return ''
    vids.sort(key=lambda v: -v['views'])
    med = vids[len(vids) // 2]['views'] or 1
    top = '\n'.join(f'- "{v["title"].replace(" #shorts", "")}" — {v["views"]} views ({v["views"] / med:.1f}x our median)' for v in vids[:n])
    low = '\n'.join(f'- "{v["title"].replace(" #shorts", "")}" — {v["views"]} views' for v in vids[-4:])
    return ('OUR OWN CHANNEL RESULTS (real viewers — the strongest signal you have, use it):\n'
            f'Our biggest hits:\n{top}\nOur flops:\n{low}\n'
            'Make today\'s videos close cousins of the hits: the same kind of everyday situation / topic family and the same '
            'kind of title and first line, but a NEW moment (never a repeat). Steer away from whatever the flops have in common.')


if __name__ == '__main__':
    import sys
    print(own_brief(sys.argv[1] if len(sys.argv) > 1 else 'bhl'))
