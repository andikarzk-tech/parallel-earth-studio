#!/bin/bash
# Render one 3D clip with its sound: clip.sh '<spec json>' out.mp4 [fps]
# spec: {"place","event","p0","p1","dur","cam","seed","target"}
set -e
cd "$(dirname "$0")"
spec="$1"; out="$2"; fps="${3:-30}"
dur=$(python3 -c "import json,sys; print(json.loads(sys.argv[1]).get('dur', 6))" "$spec")
ev=$(python3 -c "import json,sys; d=json.loads(sys.argv[1]); print(d.get('event','gravity'), d.get('p0',0), d.get('p1',1), d.get('seed',3))" "$spec")
b64=$(printf '%s' "$spec" | base64 -w0)
tmp="${out%.mp4}"
node capture.mjs "http://localhost:${SIM_PORT:-8765}/render.html?spec=${b64}" "${tmp}_v.mp4" "$dur" "$fps"
python3 sfx.py "${tmp}_a.wav" "$dur" $ev
ffmpeg -v error -y -i "${tmp}_v.mp4" -i "${tmp}_a.wav" -c:v copy -c:a aac -b:a 160k -shortest "$out"
