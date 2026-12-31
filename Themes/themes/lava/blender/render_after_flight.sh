#!/bin/bash
# Queued 27 Dec 2026: re-render the Lava backdrop once the Flight render has finished (or stopped).
cd "$(dirname "$0")/../../.." || exit 1
PY="$LOCALAPPDATA/Programs/Python/Python312/python.exe"
say() { echo "[$(date '+%d %b %H:%M:%S')] $*"; }
busy() { tasklist //FI "IMAGENAME eq $1" 2>/dev/null | grep -qi "$1"; }
say "waiting for the Flight render"
idle=0
while ! grep -q "FLIGHT RENDER DONE" build/flight/render_all.log 2>/dev/null; do
  if busy blender.exe || busy ffmpeg.exe || busy python.exe; then idle=0; else idle=$((idle+1)); fi
  if [ $idle -ge 10 ]; then say "Flight is not running and did not finish - starting Lava anyway"; break; fi
  sleep 60
done
set -e
F=build/lava/blender/frames
if [ -d "$F" ] && [ ! -d "${F}_render1_20261227" ]; then mv "$F" "${F}_render1_20261227"; mkdir "$F"; say "first render's frames set aside"; fi
say "rendering Lava (1200 frames)"
"$PY" engine/blender/run.py lava render > build/lava/render_log.txt 2>&1
say "LAVA RENDER DONE: $(ls $F | grep -c '^frame_') frames"
