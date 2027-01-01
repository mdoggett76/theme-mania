# Aurora — design brief

**Status:** Phase 1 palette approved 13 Dec 2026: option A (aurora-mint primary, deep-teal gradient, aurora-violet close). Options sheet: `build\aurora\options\compare.png`. Start emblem, sound scheme and app icons (recoloured style) approved 13 Dec 2026. Next: the backdrop scene, once the earlier work is finished, then the parts that use its still. To be built after Flight. The
last theme on the list.

## Look

- **Colours:** shades of green: night-sky blue-green black surfaces, glowing aurora greens. The close button takes the
  violet or pink seen at the aurora's fringes.
- **Palette roles:** the same as the other themes. It has to look clearly different from Reactor (neon green with red)
  and Jungle (leaf greens with magenta), so it uses cool, glowing mint and teal greens on a night sky.
- **Start button idea:** an aurora ribbon over a mountain or tree line, or a star.
- **Sounds idea:** soft shimmering chimes, a low, airy pad, a gentle wind, crisp snow underfoot.

## Backdrop (Blender, realistic)

The northern lights in a starlit sky, above a silhouette of trees and buildings along the bottom. It is a seamless loop
of 40 s to 1 min (1,200–1,800 frames at 30 fps, 2560×1440), with the first and last frames lining up.

| Layer | Contents |
|---|---|
| Sky | Deep night sky full of stars, the Milky Way faint, a few twinkling |
| Aurora | Curtains of green light with violet and pink fringes, rippling and folding slowly, rays shimmering |
| Horizon | A faint glow, distant hills |
| Silhouette | Pine trees and buildings (a small town: houses, a church spire, cabins, perhaps a few lit windows) in black along the bottom |
| Ground | Snow, catching a little of the aurora's green light |

**How it loops seamlessly:** the aurora curtains are emissive volumes or sheets shaped by looping noise (4D noise
moving round a circle, so frame N matches frame 0); the stars twinkle on whole-number cycles; lit windows stay steady
or switch on and off once per loop.

**Render:** Cycles with emission and a little volume. Expect 10–30 s a frame at full size.

**Downloads that may help (asked about first, with name, source, size and licence):**
- Poly Haven (CC0): a night HDRI or star map, pine tree models
- Possibly simple building models (or they are built in code as silhouettes)

## Other parts (as Aqua)

- skin, Start button, splash, cursor, icons, sounds, Fences colours, Terminal, Steam, LaunchBox and Big Box, Edge,
  Big Box startup video

## Files

- `themes\aurora\theme.jsonc`: palette (options A and B until approval)
- `themes\aurora\blender\scene.py`: the backdrop
- `themes\aurora\sounds.py`
