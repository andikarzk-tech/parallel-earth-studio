"""python longform/run.py <channel> [auto|preview|script]
auto = make + upload (scheduled public), preview = make, no upload, script = only write and print the script."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lf  # noqa: E402
from profiles import PROFILES  # noqa: E402


def main():
    key = sys.argv[1]
    mode = (sys.argv[2] if len(sys.argv) > 2 else 'auto').lower()
    p = PROFILES[key]
    if mode == 'script':
        s = lf.make_script(p, os.environ.get('LF_TOPIC'), [])
        print(json.dumps(s, ensure_ascii=False, indent=1))
        return
    lf.produce(p, upload=(mode == 'auto'), topic=os.environ.get('LF_TOPIC') or None)


if __name__ == '__main__':
    main()
