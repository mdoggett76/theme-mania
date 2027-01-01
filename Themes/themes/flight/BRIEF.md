# Flight — design brief

**Status:** Phase 1 palette approved 13 Dec 2026: option A (sky-blue primary, cloud-white gradient, beacon-red close). Options sheet: `build\flight\options\compare.png`. Start emblem, sound scheme and app icons (recoloured style) approved 13 Dec 2026. Next: the backdrop scene, once the earlier work is finished, then the parts that use its still. To be built after Nightmare and
Shipwrecked.

## Look

- **Colours:** whites and light blues: storm-slate grey-blue surfaces, sky blue, cloud white. The close button is a
  red like an aircraft's anti-collision beacon.
- **Palette roles:** the same as the other themes. It has to look clearly different from Glacial (cyan and deep navy),
  so its surfaces are greyer and lighter and its gradient runs to white, not to deep blue.
- **Start button idea:** a stylised aircraft or a pair of wings.
- **Sounds idea:** wind rushing past, a soft cabin chime ("bing-bong"), a jet's distant roar, a swish through cloud.

## Backdrop (Blender, realistic)

Flying through clouds: the camera moves forward through a sky of volumetric clouds. It is a seamless loop of 40 s to
1 min (1,200–1,800 frames at 30 fps, 2560×1440), with the first and last frames lining up.

| Layer | Contents |
|---|---|
| Sky | A high, clear blue sky above, a low sun giving a warm rim to the clouds |
| Far | A sea of clouds below to the horizon, slowly passing |
| Mid and near | Towering cumulus and wisps the camera flies between and through, with light shafts |
| Motion | A gentle bank and drift so it feels like flight, not a straight track |

**How it loops seamlessly:** the clouds are volumetric noise. The camera flies forward through a cloud field that
repeats (the noise is tiled along the flight direction, so the end of the loop is exactly the start, one tile on);
the bank and drift are whole-number sine cycles per loop.

**Render:** Cycles volumetrics (slow: expect 30–60 s a frame at full size; may need denoising and fewer bounces).

**Downloads that may help (asked about first, with name, source, size and licence):**
- Poly Haven (CC0): a clear-sky HDRI for the light
- Possibly none: the clouds can be made entirely in code

## Other parts (as Aqua)

- skin, Start button, splash, cursor, icons, sounds, Fences colours, Terminal, Steam, LaunchBox and Big Box, Edge,
  Big Box startup video

## Files

- `themes\flight\theme.jsonc`: palette (options A and B until approval)
- `themes\flight\blender\scene.py`: the backdrop
- `themes\flight\sounds.py`
