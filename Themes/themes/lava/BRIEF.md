# Lava — design brief

**Status:** Phase 1 palette approved 13 Dec 2026: option A (molten orange primary, magma-red gradient, crimson close). Options sheet: `build\lava\options\compare.png`. Start emblem (volcano) approved 13 Dec 2026. Sound scheme and app icons (recoloured style) approved 13 Dec 2026. Next: the backdrop scene, once the earlier work is finished, then the parts that use its still. To be built after Jungle, Frontier, the Aqua re-render and the Reactor Blender rebuild are finished and in the installer.

## Look

- **Colours:** dark reds, oranges and blacks: cooled basalt surfaces, molten orange, deep magma red.
- **Palette roles:** the same as the other themes. Warnings are sulphur yellow, because amber would sit on top of the
  orange.
- **Start button idea:** a small volcano cone with a glowing crater, or a lava drop.
- **Sounds idea:** low rumbles, a hiss of steam, a crackle of cooling rock.

## Backdrop (Blender, realistic)

A large volcano throwing lava into the air. The lava runs down its sides into a lava pool at the bottom.
It is a seamless loop of 40 s to 1 min (1,200–1,800 frames at 30 fps, 2560×1440), with the first and last frames lining
up.

| Layer | Contents |
|---|---|
| Sky | Dark, smoky dusk or night sky; ash plume lit orange from below; faint stars or a low moon through gaps |
| Volcano | A big cone filling the middle distance: displaced terrain, dark basalt with rough rock texture, glowing cracks |
| Eruption | Lava fountain at the crater: glowing bombs thrown up on ballistic arcs, cooling (orange to dark red to black) as they fall, plus sparks and embers |
| Lava flows | Rivers of lava down the slopes: bright cores, dark crusted plates drifting on top, glow lighting the rock and smoke |
| Lava pool | A lake at the foot: slow-moving crust plates, bright seams between them, bubbling, heat shimmer |
| Smoke and steam | Volumetric ash plume from the crater, steam where lava meets the pool edge |
| Foreground | Dark silhouetted rocks framing the bottom, lit by the glow |

**How it loops seamlessly (the same tools as Jungle):**
- **Lava bombs and embers:** each bomb's arc is calculated in code and keyed. A bomb launched near the end of the loop
  lands after it restarts, so the same bombs are mid-air at frame 0 and at the last frame.
- **Flows and the pool:** the surface pattern moves in a loop (noise driven round a circle), so the crust drifts
  downhill and returns exactly to where it started.
- **Smoke:** volumetric noise animated the same way, so there is no simulation cache to break the loop.
- **Light:** the glow pulses a whole number of times per loop.

**Render:** Cycles. The lava is emissive, so it lights the scene itself; the smoke volume is the slow part. Expect 15–30 s
a frame.

**Downloads that may help (asked about first, with name, source, size and licence):**
- Poly Haven (CC0): rock and lava-rock textures, a night or dusk HDRI sky
- A real volcano height map (for example from NASA/USGS, public domain) for a realistic cone shape

## Other parts (as Aqua)

- skin, Start button, splash, cursor, icons, sounds, Fences colours, Terminal, Steam, LaunchBox and Big Box, Edge,
  Big Box startup video

## Files

- `themes\lava\theme.jsonc`: palette (options A and B until approval)
- `themes\lava\blender\scene.py`: the backdrop (using `engine\blender\bltools.py`)
- `themes\lava\sounds.py`
- `shared\assets\lava\`: textures, listed in `shared\assets\ASSETS.md`
