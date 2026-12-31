# Jurassic — backdrop brief

**Status (28 Dec 2026):** the environment is built and loops, and the real, rigged dinosaurs are in it (the grey
stand-ins remain behind `JUR_PLACEHOLDERS=1`). Palette not yet approved; the full render has not been run.

## The look

Owner's brief: *"a wide open grassy meadow with dinosaurs roaming about. Should show a herd of diplodocus raising
themselves up on their back feet to eat from high trees and Stegosaurus and triceratops"*, in light greens with reds
and yellows.

Seen from a knoll (camera 2.2 m above it, 28 mm lens, looking very slightly up), in low warm sun from the left and a
little behind the camera:

| Layer | Contents |
|---|---|
| Sky | Blender's physical sky, a drifting layer of broken cloud, thin high streaks, soft cloud shadows crossing the meadow |
| Far | A hazy volcano right of centre, low blue ranges, wooded hills, a dark tree line 350 m out |
| Middle | The feeding stand: six very tall araucarias (monkey-puzzle and umbrella forms, 21–27 m, foliage from 12 m up) left of centre, 75–95 m out, with tree ferns and cycads under them. A forest wing closes the right side, with a ginkgo turning gold |
| Near | A pool fed by a small river in the right foreground, horsetails on its banks; red-earth animal trails; rocks, fallen logs; tree fern and cycads framing the left edge |
| Ground | A grass sward (170,000 instanced tufts, thinning with distance), rusty seed heads, drifts of ferns (some with cinnamon spore fronds) |
| Animals | 6 sauropods at the stand (D1-D3 rear up to feed a third of a loop apart, so one is always at full height; D4, D5 stand, D6 is a juvenile), 3 Stegosaurus and 4 Triceratops walking closed circuits, 9 Pachycephalosaurus grazing far out, 3 pterosaurs circling. Light green hides, pale bellies, rust bands, red-orange plates, red and yellow eye-spots on the Triceratops frills |

The yellows and reds come from the light, the seed heads, rusty fern fronds, the golden ginkgos, cycad cones and the
red soil and sandstone; the animals' markings add the rest.

## Files

- `blender/layout.py` — the map (pure numpy): `ground_h(x, y)`, water, trails, the stand's trees, every animal's
  place, the walking circuits and `walk_pose()`, optional slots for small animals and pterosaurs, `screen()`.
  Run `python layout.py` for a printed list of where each animal is and how big it is in the frame.
- `blender/plants.py` — plants, rocks and logs built from ribbons and tubes (numpy).
- `blender/skytex.py` — tileable cloud and cloud-shadow textures, written to `build/jurassic/blender/`.
- `blender/scene.py` — terrain, materials, scattering, water, sky, haze, and `dinosaurs()`, which places the real
  animals from `layout.py`. `JUR_DINOS=0` builds the scene without animals; `JUR_PLACEHOLDERS=1` builds it with
  the grey stand-ins instead.
- `blender/dinos.py` (+ `dino_core.py`, `dino_sauropod.py`, `dino_paint.py`) — the downloaded models: loaders,
  walk / rear up / idle / graze / soar, foot-locked walk clips, painted markings. Credits in `CREDITS.md`.

## How the loop works (1,200 frames)

- Wind: grass and plants tip about their feet in two travelling waves (9 and 14 cycles per loop) with slow gusts;
  trees bend and their leaves flutter (3, 7, 13 and 19 cycles). All whole numbers of cycles.
- Clouds: one tileable texture; two copies, one drift apart (520 m), slide with the wind and cross-fade, so the
  last frame equals the first. Cloud shadows: a tileable mask on an invisible sheet slides exactly one tile.
- Water ripples: wave textures whose phase turns whole times per loop. Pollen and midges ride closed curves.
- Walkers: closed circuits whose far ends are out of sight. A lap takes 3 loops (Stegosaurus) or 4 (Triceratops)
  and carries that many identical animals evenly spaced, so each takes the next one's place every loop.
- The camera and the sun do not move.

## Render

Cycles on the GPU (OptiX, denoised), 40 samples, 2 diffuse bounces, AgX "Medium High Contrast", motion blur on
(only the walkers use it; plants have it switched off, which also keeps the scene's BVH quick to build).
Haze is a low box of fog that absorbs and glows without scattering.
