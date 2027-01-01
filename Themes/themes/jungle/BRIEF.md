# Jungle — design brief

**Status:** Palette, emblem, sounds and icons approved 13 Dec 2026. Backdrop with animals rendered and approved 13 Dec 2026 (`build\jungle\backdrop\Jungle Backdrop.mp4`, 40 s loop); skin, cursor, Edge theme and startup video built from its still. Next: installer + Sandbox test.

## Look

- **Colours:** different shades of green, from deep canopy shadow to bright sunlit leaf. Each role still needs its
  own shade, so the close button and warnings stand out from a mostly green theme.
- **Palette roles to fill** (the same as Reactor and Aqua): `GREEN` primary, `GRAD_END`, `RED` (close), `BG_0..3`,
  `LINE`, `TEXT`, `TEXT_2`, `WARN`, plus `FENCES` and `START_EMBLEM`.
- **Ideas to try at the palette step:**
  - close button: orchid magenta, or a toucan orange
  - Start button: a leaf or a fern frond, like Aqua's coral
- These get approved as options before anything is built, as with Aqua.

## Backdrop (Blender, realistic)

A jungle scene as a seamless 40-second loop (1,200 frames at 30 fps, 2560×1440), with animals moving past.

| Layer | Contents |
|---|---|
| Sky / light | Low sun through canopy gaps, god rays in light mist (volume), dappled light on the floor |
| Far | Hazy layered tree line, hanging vines, maybe a waterfall |
| Mid | Giant tree trunks with buttress roots, moss, ferns, palms, broad-leaf plants |
| Near | Leaves framing the edges, swaying gently |
| Animals | Monkeys (swinging or climbing), a tiger walking through, an elephant crossing far back, a toucan and other birds flying across, a snake on a branch, lizards on trunks |
| Small life (added 13 Dec 2026) | A few small spiders dropping on silk threads from leaves and branches, and climbing back up. A trail of ants walking up a branch. Both made in code (no models): they're tiny on screen, so they sit on a branch and leaves near the camera |

**Animal models: decided 13 Dec 2026, free first.**
- The user downloads the free CC-BY shortlist in `shared\assets\jungle\DOWNLOAD-LIST.md` into
  `shared\assets\jungle\models\<animal>`.
- Each one is test-rendered with `engine\blender\model_test.py`, then the user decides.
- Only the models that fall short get bought: a monkey for certain, maybe the tiger.
- Lizards are made in code.

**Realism approach (background):**
- **Plants and ground:** realistic scanned plants and ground textures are freely available under CC0 (Poly Haven), and
  plants can be scattered with geometry nodes.
- **Animals:** procedural animals like Aqua's fish won't look realistic for fur and skin (tiger, monkey, elephant). The
  realistic route is rigged and animated 3D models. Options:
  - free CC0 or CC-BY models (Poly Haven, Sketchfab "downloadable")
  - paid models (for example CGTrader or TurboSquid)
- **Licences:** a model must allow use in a video shown to other people. If the theme is shared through the installer,
  its licence must allow that too; only the rendered video is shipped, never the models.
- **Downloads:** every one is asked about first, with name, source, size and licence, and recorded in
  `shared/assets/ASSETS.md`.
- **Render:** Cycles (path traced) for realistic light through leaves and mist.
  - Expect roughly 20–60 s a frame on the RTX 4090, so 7–20 hours for the whole loop.
  - The render is resumable, so it can run overnight across restarts.

## Other parts (as Aqua)

- skin, Start button, splash, cursor (green), icons, sounds (birdsong and insects), Fences colours, Terminal,
  Steam, LaunchBox and Big Box, Edge, Big Box startup video

## Files

- `themes\jungle\theme.jsonc`: palette (after approval)
- `themes\jungle\backdrop.py`: calls `engine\blender\run.py jungle …`
- `themes\jungle\blender\scene.py`: the scene, using `engine\blender\bltools.py`
- `themes\jungle\sounds.py`
- `shared\assets\jungle\`: downloaded models and textures, all listed in `shared\assets\ASSETS.md`
