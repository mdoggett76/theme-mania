# Glacial — design brief

**Status:** Phase 1 palette approved 13 Dec 2026: option B (glacier cyan primary, deep sapphire gradient, ice-white close; the close glyph on inactive windows was lightened so it reads). Options sheet: `build\glacial\options\compare.png`. Start emblem (ice crystal) approved 13 Dec 2026. Sound scheme and app icons (recoloured style) approved 13 Dec 2026. Next: the backdrop scene, once the earlier work is finished, then the parts that use its still. To be built after Lava.

## Look

- **Colours:** whites and blues: deep polar-water navy surfaces, ice white, glacier blue.
- **Palette roles:** the same as the other themes. It has to look clearly different from Aqua (teal and coral), so
  Glacial stays cold blue and white with no teal.
- **Start button idea:** an ice crystal or a snowflake.
- **Sounds idea:** ice creaking and cracking, a soft splash, wind.

## Backdrop (Blender, realistic)

Large icebergs floating in a polar sea, with chunks of ice breaking away into the water. It is a seamless loop of 40 s
to 1 min (1,200–1,800 frames at 30 fps, 2560×1440), with the first and last frames lining up.

| Layer | Contents |
|---|---|
| Sky | Low polar sun or soft overcast, high cloud; maybe a faint aurora if it's a dusk scene |
| Far | Distant glacier front or ice shelf, snowy mountains in haze |
| Icebergs | Two or three big bergs: sculpted ice with layered blue bands, translucent edges (subsurface scattering), meltwater streaks, a waterline notch |
| Water | Dark cold ocean with gentle swell, reflections, small ice floes and brash ice drifting |
| Calving | Chunks breaking off a berg's face and falling into the sea: splash, spray, ripples spreading, then the chunk bobbing and drifting |
| Foreground | Ice floes and slush near the camera, maybe a seal or birds (later decision) |

**How it loops seamlessly:** this is the hard part. A berg that loses a chunk doesn't look the same at the end of the
loop as at the start. Options, to try with previews:
1. **Hidden restart:** the camera sees two calving faces. Each calves once per loop, and each face is restored while the
   other one's splash and spray hide it, or while it is out of view behind another berg.
2. **Drifting bergs:** the bergs drift slowly across the view and out of frame, and identical ones drift in from the
   other side. Every chunk that breaks off goes with its berg.
3. **Falling ice without a scar:** only loose ice falls (an overhang's snow and ice falling off and floating away),
   so the berg's shape never visibly changes.

The splash itself would be made in code (spray particles and expanding ripple rings keyed per event), not a fluid
simulation, so it loops exactly.

**Render:** Cycles, for ice translucency (subsurface and refraction) and water reflections. Expect 15–40 s a frame.

**Downloads that may help (asked about first, with name, source, size and licence):**
- Poly Haven (CC0): an arctic or overcast HDRI sky, snow and ice textures
- Maybe a scanned iceberg or ice model (CC0 or CC-BY), or the bergs are sculpted in code

## Other parts (as Aqua)

- skin, Start button, splash, cursor, icons, sounds, Fences colours, Terminal, Steam, LaunchBox and Big Box, Edge,
  Big Box startup video

## Files

- `themes\glacial\theme.jsonc`: palette (options A and B until approval)
- `themes\glacial\blender\scene.py`: the backdrop
- `themes\glacial\sounds.py`
- `shared\assets\glacial\`: textures, listed in `shared\assets\ASSETS.md`
