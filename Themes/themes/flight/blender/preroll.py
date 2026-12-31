"""Run inside Blender on the Flight scene built WITHOUT the gap in the clouds (FL_GAP=0, flight_nogap.blend):

  frames -PRE .. -1    -> build/flight/blender/frames_pre/pre_NN.png   (the pre-roll)
  frames 0 .. FADE-1   -> build/flight/blender/frames_nogap/frame_NNNN.png

The pre-roll frames show the same clouds as frames N-PRE .. N-1 (the field repeats every loop), but their render
noise follows on into frame 0's. upscale.py blends them into the last frames so the loop has no jump in the
denoiser's soft blotches where it wraps (16 Dec 2026).

The frames without the gap (27 Dec 2026): the loop starts without the gap and upscale.py fades into the frames that
have it, so the gap opens far ahead instead of popping in where the loop wraps (see scene.py). Resumable."""
import os
import bpy

PRE, FADE = 30, 210
sc = bpy.context.scene
work = os.path.dirname(bpy.data.filepath)
for d in ("frames_pre", "frames_nogap"):
    os.makedirs(os.path.join(work, d), exist_ok=True)
for f in range(-PRE, FADE):
    path = os.path.join(work, "frames_pre", f"pre_{-f:02d}.png") if f < 0 else \
        os.path.join(work, "frames_nogap", f"frame_{f:04d}.png")
    if os.path.exists(path):
        continue
    sc.frame_set(f)
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("no-gap frame", f, "->", path, flush=True)
