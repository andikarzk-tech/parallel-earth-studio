"""Build the Big Head Life 3D background library once (Cloudflare Workers AI, free daily quota).
Resumable: only missing images are generated, so it simply continues the next day if the quota runs out."""
import base64
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import LIB_DIR, LIB_STYLE, LOCATIONS  # noqa: E402

LIGHT = {'day': 'bright daytime, sunlight through the windows',
         'night': 'night time, dark blue window, warm lamps and screen glow'}
NIGHT_TOO = ('office', 'bedroom', 'living', 'kitchen', 'street', 'cafe')


def main():
    acc, tok = os.environ.get('CF_ACCOUNT_ID', '').strip(), os.environ.get('CF_API_TOKEN', '').strip()
    if not (acc and tok):
        print('CF secrets missing')
        return
    os.makedirs(LIB_DIR, exist_ok=True)
    todo = [(s, 'day') for s in LOCATIONS] + [(s, 'night') for s in NIGHT_TOO]
    made = 0
    for slug, tod in todo:
        out = os.path.join(LIB_DIR, f'{slug}_{tod}.jpg')
        if os.path.exists(out):
            continue
        prompt = f'{LOCATIONS[slug][1]}, {LIGHT[tod]}. {LIB_STYLE}'
        try:
            r = requests.post(f'https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/@cf/black-forest-labs/flux-1-schnell',
                              headers={'Authorization': f'Bearer {tok}'}, json={'prompt': prompt, 'steps': 8}, timeout=180)
            img = (r.json().get('result') or {}).get('image')
        except Exception as e:
            print(f'{slug}_{tod}: failed {type(e).__name__}')
            continue
        if not img:
            print(f'{slug}_{tod}: {r.text[:160]}')
            if 'allocation' in r.text or r.status_code == 429:
                break
            continue
        open(out, 'wb').write(base64.b64decode(img))
        made += 1
        print(f'{slug}_{tod}: ok')
    have = len([f for f in os.listdir(LIB_DIR) if f.endswith('.jpg')])
    print(f'made {made}, library {have}/{len(todo)}')


if __name__ == '__main__':
    main()
