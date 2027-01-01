# Mountains — design brief

**Status:** 30 Dec 2026: the backdrop is being changed at the owner's request. The published video (cloud sea
rising over the range) looked glitchy in the cloud; the scene now has a few drifting clouds and five birds instead.
Built and tested (evidence in `build\_v2\mountains_fix\new\`); the 1,200-frame render has NOT been run, and the
published files in `build\mountains\backdrop\` are still the old video. Palette is a first proposal.

**Owner's brief:** "Mountains – Blues and whites. Background – an impressive mountain range in the alps with clouds
swirling over it. The top of the highest mountain must be peeking out above the cloud cover."

## Look

- **Colours:** snow white, deep alpine blue, blue-slate surfaces (`theme.jsonc`). The scene lives in the same family:
  white snow and cloud, deep blue sky and blue distance, dark grey rock with ochre bands.
- **View:** from a high viewpoint (4,800 m) across a valley to one dominant peak (about 5,800 m, steep and
  Matterhorn-like, right of centre) with a fore-summit and a shoulder peak. Ranks of jagged snow
  peaks up to 3,500 m, with glacier tongues in the valleys, recede to the horizon in blue haze. Low sun (15 degrees)
  from the left, warm white, with long blue shadows.

## Backdrop (Blender, Cycles)

| Layer | Contents |
|---|---|
| Sky | Painted gradient (deep blue overhead, pale at the horizon), no cirrus; Blender's physical sky lights the scene |
| Far | Cheap noise ranges out to 150 km under a thin box of absorbing, glowing fog (the blue distance) |
| Terrain | 40 x 38 km heightfield at 16 m (`blender/terrain.py`, numpy): warped ridged-multifractal ranges, 60 lesser horns, the highest peak built from several horns (`hero_peak`), droplet and thermal erosion. Snow is laid afterwards: it fills rills and gullies, lies by height, slope and aspect, follows the rock bands on the walls, and forms glacier tongues where the erosion's water ran. Rock shader: dipping bands of two thicknesses, upright cracks, ochre patches |
| Valley cloud | Three OpenVDB grids of one field repeating 5 km along x, held low (tops near 2,000 m): near (31.25 m voxels), middle (39.0625 m = 5 km / 128, read with cubic interpolation), far (125 m, to the horizon). Its top is still (no shader noise); it slides to the right |
| Drifting clouds | Seven separate cloud banks (`CL_BANKS` in `blender/scene.py`), each a cluster of puffs with a flat base near 2,400 m and billowed tops, baked once into one plain density grid (25 m voxels) that repeats every 10 km along x. **No cloud is higher than 3,100 m** (`CL_Z`; measured highest 3,038 m), so the summit pyramid (5,850 m) and its shoulders are always clear and the lesser peaks (up to 3,500 m) stand at about cloud-top height. The banks lie between 5.6 and 20 km from the camera, with clear air and mountains between them; they throw moving shadows on the snow |
| Birds | Five large soaring birds (`blender/birds.py`, wingspan 2.9 m): a pair circling left of the peak 75 to 150 m from the camera, a loose group of three to the right at 140 to 250 m. Each is one mesh (body, two-part wings with five spread primaries, tail fan) with two shape keys for the wingbeat. They glide on set wings at 6 to 9 m/s, bank into their turns (bank angle from the turn's sideways acceleration), and give three slow wingbeats (0.8 s each) once or twice per loop |

The summit banner cloud (`blender/banner.py`) is switched off. `MT_BANNER=1` at build time brings it back.

**What happens in the 40 seconds:** the whole range is in view all the time. The cloud banks drift steadily from
left to right, the nearest crossing the picture in about 25 seconds, the far ones more slowly; cloud passes in
front of the foot of the main peak (lower right) several times. The birds
circle. Nothing rises, falls or changes shape.

**Why the old cloud looked glitchy, and what the new clouds do about it.** Measured on the old scene (640x360,
mean change in the cloudy part of the picture, 0 to 255 scale): frame 600 to 601 as published 3.0; with the cloud's
slow shape change frozen 3.2 (so the shape change was not the cause); with the shader's fine noise removed 1.4; the
SAME frame rendered with another noise seed 4.5. So at 6 samples a pixel the picture of one and the same cloud
came out more different between two renders than between two neighbouring frames: the denoiser was guessing the
fine cloud detail from too little information, and because the cloud moved under the pixels it guessed afresh in
every frame. The fine shader noise in thick, bright cloud filling most of the picture roughly doubled it. Hence:
shapes baked into a grid (no shader noise at all), no change over time (the grid only slides), cloud over a small
part of the picture, 8 samples. Cloud drawn as a surface instead of a volume was tried (`MT_DRIFT_MESH=1`): it was
no steadier and looked like snow.

Measured on the new scene (2560x1440, frames 0 to 44): whole-picture change per frame 0.58 (old video: 1.2 to 2.6
in the cloudy part, 0.3 in the clear part); sky 0.09; rock and snow of the peak 0.11; inside the cloud by the foot
of the peak 1.4, of which a good part is the cloud's real movement. Not zero: the render's grain is the same
everywhere (about 2 between two seeds), frozen where nothing moves and freed where cloud moves. If the cloud still
shows a fine shimmer in the finished video, the remedies are more samples (cost rises in step, gain is slow) or a
3-frame blend in the encode step (measured: cloud change 1.4 down to 1.0).

**How it loops seamlessly**

- The valley cloud slides exactly one 5 km period and the drifting clouds exactly one 10 km period per loop; both
  fields repeat exactly. Each is shown only inside a fixed stretch of the world that ends outside the picture, so
  clouds enter and leave out of sight.
- Each bird flies exactly two circuits per loop and its wingbeat bursts lie inside the loop. Birds leave and enter
  the picture only by flying across its edge.
- Camera and sun are fixed.

**Render:** 2560x1440, Cycles OptiX, denoised, **8 samples**, 2 volume bounces, no motion blur (wingbeats are slow:
24 frames a beat, so they do not strobe), persistent data on. AgX "Medium High Contrast".
`python engine/blender/run.py mountains render` (or `build`, then `anim`). Generated data lives in
`build/mountains/blender/` and is rebuilt if missing.

**Render time, measured 30 Dec 2026 while another render was using the same graphics card:** 12 to 17 seconds a
frame at 2560x1440 (runs of 45, 66 and 10 frames); 8 to 9 seconds in one short spell. With and without the birds
the times overlap (the birds cost nothing measurable). Estimate for 1,200 frames: **about 5 hours with the card
shared, perhaps 3 hours with the card free (the second figure is not measured).**

**Loop, measured at 2560x1440, 8 samples:** `run.py mountains check`: largest difference 122, 22,368 pixels
(0.61 %) over 8, mean 0.47, all in cloud. What is left is render grain, shown by rendering a cloudy part of frames 0
and 1200 at 256 samples and blurring both by 4 pixels: 71 pixels over 8, largest 10 (two seeds of frame 0: none over
8, largest 5); the few remaining spots are single bright specks where cloud meets rock. Steps in the video (8
samples; whole picture / cloud at the foot of the peak / near valley cloud / middle-distance cloud): ordinary step
0.57 / 1.3 / 2.3 / 0.55; **frame 1199 to 0: 0.71 / 1.6 / 2.6 / 0.95**. So the join is one step with about a fifth
more change in the cloud than its neighbours: a single frame of extra grain every 40 seconds.

Two faults were found and fixed on 30 Dec 2026, both in the middle-distance valley cloud grid (then 50 m voxels):
a regular dotted pattern on flat thin cloud seen at a low angle (the voxels showing through linear interpolation;
more samples did not remove it; cubic interpolation does), and a real mismatch at the loop join (the grid slides 5 km
= 100 voxels per loop, which is not a whole number of OpenVDB's 8-voxel blocks, and frame 1200 then differed from
frame 0 in a striped pattern even at 256 samples). **Every grid's voxel must divide its period into a multiple of 8.**

**The old design** is still in the code: `MT_RISE=1` and `MT_SEA_DETAIL=3.2` at build time bring the rising,
churning sea back (`MT_DRIFT=0`, `MT_BIRDS=0` remove the new parts). Its timing tool is `blender/timeit.py`.
The files as published are in `backups\mountains_clouds_20261230-094553\`.

**Test switches:** see the docstring of `blender/scene.py`.

**Downloads:** none. Everything is made in code.

## Other parts

- skin, Start button emblem, splash, cursor, icons, sounds, Fences colours, Terminal, Steam, Edge: as the other themes,
  after the backdrop and palette are approved

## Desktop parts (added 29 Dec 2026, built with a stand-in picture; not yet applied to a PC or heard by the owner)

- **Start emblem** (`app\ThemeMania.Builder\Art\Emblems.Newer.cs`, `START_EMBLEM = "peak"`): a steep snow-capped peak with a shoulder peak, sunlit on
  the left and alpine blue in shadow, standing above a band of white cloud.
- **Sounds** (`sounds.py`): small clear bells in yodel-like leaps, an alphorn call with its echo, thin summit wind,
  ice-axe and karabiner taps; G major pentatonic. Errors are rock breaking away and falling.
- **Icons**: everything stays between deep alpine blue (hue 224) and sky blue (hue 208), muted. The first values
  went the long way round the colour wheel and gave purple and pink icons and a rainbow tint on greys.
- **Still**: `still_0300.png` (from the old video: the summit and a few island peaks above the cloud; to be replaced when the new backdrop is rendered). Until the backdrop is rendered,
  `build\mountains\backdrop\still_0300.png` is a copy of a test still (see `STAND-IN.txt` beside it).
- **Palette fixes**: `TEXT_2` lifted to pass 4.5:1; `GREEN_LO` (pressed buttons) changed from neutral grey to a
  snow-shadow blue. Everything else is the first proposal, unchanged.
- **Left to do after the render**: `Build-Theme.ps1 -Theme mountains -Only backdrop`, then
  `-Only skin,edge,chrome,firefox,lockscreen,screensaver` so the splash, new-tab pictures, lock screen picture and
  screensaver use the real frame and video.
