#!/bin/bash
# The whole Flight backdrop render (Git Bash). Resumable: run it again after a crash or restart and it carries on.
#   bash themes/flight/blender/render_all.sh [--after-lava]
# --after-lava: first wait for the Lava render to finish (queued 27 Dec 2026).
cd "$(dirname "$0")/../../.." || exit 1
PY="$LOCALAPPDATA/Programs/Python/Python312/python.exe"
BL="${BLENDER:-/d/Tools/Blender/blender-5.3.1-windows-x64/blender.exe}"
W=build/flight/blender
say() { echo "[$(date '+%d %b %H:%M:%S')] $*"; }
if [ "$1" = "--after-lava" ]; then
  say "waiting for the Lava render"
  while tasklist //FI "IMAGENAME eq blender.exe" 2>/dev/null | grep -qi blender.exe || \
        tasklist //FI "IMAGENAME eq ffmpeg.exe" 2>/dev/null | grep -qi ffmpeg.exe; do sleep 60; done
  n=$(ls build/lava/blender/frames 2>/dev/null | grep -c '^frame_')
  if [ "$n" -lt 1200 ]; then say "Lava stopped with only $n of 1200 frames - Flight not started"; exit 2; fi
  sleep 90      # let Lava's encode step begin and finish (checked again below)
  while tasklist //FI "IMAGENAME eq ffmpeg.exe" 2>/dev/null | grep -qi ffmpeg.exe; do sleep 20; done
fi
set -e
export PYTHONPATH="$(cygpath -w "$PWD/engine/blender");$(cygpath -w "$PWD/themes/flight/blender")"
GPU="import sys; sys.path.insert(0, r'$(cygpath -w "$PWD/engine/blender")'); import bltools; print('render device:', bltools.use_gpu())"
L="$W/render_all_detail.log"      # the full output of every step
say "1/6 build the scene with the gap"
"$PY" engine/blender/run.py flight build --res 1280x720 >> "$L" 2>&1
say "2/6 build the scene without the gap"
FL_GAP=0 "$BL" -b --factory-startup --python themes/flight/blender/scene.py -- "$(cygpath -w "$PWD/$W/flight_nogap.blend")" --res 1280x720 >> "$L" 2>&1
say "3/6 pre-roll and the first frames without the gap (240 frames)"
"$BL" -b "$(cygpath -w "$PWD/$W/flight_nogap.blend")" -y --python-expr "$GPU" --python themes/flight/blender/preroll.py >> "$L" 2>&1
[ "$(ls $W/frames_nogap | grep -c '^frame_')" -ge 210 ] && [ "$(ls $W/frames_pre | grep -c '^pre_')" -ge 30 ] || { say "no-gap frames incomplete"; exit 3; }
say "4/6 the 1200 frames with the gap"
"$PY" engine/blender/run.py flight anim >> "$L" 2>&1
say "5/6 scale up to 2560x1440 and blend the loop ends"
"$PY" themes/flight/blender/upscale.py
say "6/6 encode"
BACKDROP_FRAMES_DIR="$(cygpath -w "$PWD/$W/frames_up")" "$PY" engine/blender/run.py flight encode
say "FLIGHT RENDER DONE"
