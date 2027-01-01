# Frontier — design brief

**Status:** Phase 1 done: palette approved 13 Dec 2026 (option B: hull-white primary, signal-red gradient and close). NASA Earth maps downloaded to `shared\assets\frontier\nasa`. Preview: `build\frontier\preview\theme_sheet.png`. Start emblem, sound scheme and app icons approved 13 Dec 2026. Next: backdrop scene, then the parts that use its still.

## Look

- **Colours:** reds, dark greys and whites. Think spacecraft hull, warning markings and instrument lights.
- **Palette roles to fill:** the same as Reactor and Aqua.
- **Watch at the palette step:** `RED` is also the close button's role, and Reactor already uses red. Frontier needs
  to look clearly different, so:
  - the primary is a signal red or orange-red
  - the close button is a brighter or whiter red
  - near-white panel lines on dark gunmetal
  - options get approved before anything is built
- **Start button idea:** a mission patch or a small station silhouette.

## Backdrop (Blender, realistic)

A space station floating in orbit with the Earth behind it, rotating realistically, and debris drifting past. It is a
seamless 40-second loop (1,200 frames at 30 fps, 2560×1440).

| Layer | Contents |
|---|---|
| Background | Star field (no twinkle; real stars don't twinkle in space), faint Milky Way |
| Earth | Large in frame, lower part of the view. See the Earth notes below |
| Station | Modular: pressurised modules, trusses, big solar arrays, radiators, docking port, small blinking nav lights. Built procedurally with realistic metal, foil and panel materials; it can turn slowly or hold still |
| Debris | Tumbling panels, bolts, insulation scraps and small rocks, crossing at different depths and speeds, with motion blur |

**Earth notes:**
- **Textures:**
  - NASA Blue Marble day colour, Black Marble city lights on the night side, plus clouds, bump and an ocean specular mask
  - NASA imagery is public domain, so it is safe to ship in a video
- **Look:** a thin atmosphere glow at the edge (volume or rim shader), and the sun glinting off the oceans
- **Rotation:**
  - must loop seamlessly, so the Earth turns a whole number of times per loop, or a whole number of cloud-texture repeats
  - real Earth rotation is far too slow to see in 40 s; seen from orbit, the surface drifts by quickly
  - the plan is to move the ground track (texture offset) by exactly one tile of a seamless texture per loop, or rotate one full turn over several loops' length
  - to decide at the backdrop step, with a preview

**Render:** Cycles, for real sunlight, hard shadows, metal reflections and the atmosphere glow.
- Space scenes are cheaper to render than the jungle: mostly black, no mist.
- Expect roughly 10–30 s a frame.

**Downloads needed (to be asked about first, with name, source, size and licence):**
- NASA Earth textures, about 50–300 MB depending on resolution
- maybe a star-field or Milky Way map: ESO or NASA (public domain or CC-BY)

## Other parts (as Aqua)

- skin, Start button, splash, cursor, icons, sounds (soft computer chirps, airlock hiss), Fences colours, Terminal,
  Steam, LaunchBox and Big Box, Edge, Big Box startup video

## Files

- `themes\frontier\theme.jsonc`: palette (after approval)
- `themes\frontier\backdrop.py`: calls `engine\blender\run.py frontier …`
- `themes\frontier\blender\scene.py`: using `engine\blender\bltools.py`
- `themes\frontier\sounds.py`
- `shared\assets\frontier\`: Earth and star textures, listed in `shared\assets\ASSETS.md`
