# Lightning — design brief

**Status:** version-2 candidate. Palette is a first proposal (28 Dec 2026, not yet approved). The backdrop scene is
built and laid out; the 1,200-frame render has not been run.

## Look

- **Owner's brief:** dark blues and purples with bright yellow highlights. An impressive lightning storm in the sky
  over a town at night, with forked lightning that lights up the sky and the town below.
- **Colours in the picture:** violet and indigo storm clouds with a dim magenta-violet glow under the cloud base,
  violet-white lightning, warm yellow windows, street lamps
  and a lit clock face (the "bright yellow highlights").

## Backdrop (Blender, Cycles)

Seen from a hillside across a wide river: a town of about 2,000 houses climbs the far slope, with dark wooded hills
behind it and a towering storm that fills the frame from the hill skyline to the top.

| Layer | Contents |
|---|---|
| River | Wide dark water along the bottom edge, drifting ripples; reflects the windows, the lamps and every flash. Two bridges |
| Town | Houses with pitched roofs, chimneys with pots and dormers on a warped street grid (no ruler-straight streets), a church with a spire, a town hall with a lit clock tower, three quay warehouses, a mill with a tall stack, a school, about 800 street lamps (the nearest 260 are real lights), wet roofs and roads, about 47,000 windows of which about one in eight is lit; a few switch off and on during the loop |
| Trees and hills | Garden and riverside trees (several lobes each near the camera), dense dark woods above the town whose crowns grow with distance so they close into one canopy, open fields between them, ridged hills with lone trees, a chapel and a radio mast with red lamps on the skyline, a few far farm lights |
| Storm wall | One 15 km wide cumulonimbus mass 2.5 to 7 km away: an uneven dark base at 430 to 690 m with ragged cloud hanging from it, a broken front rank of towers, taller towers and a filled mass behind. OpenVDB density grid made with numpy (25 m voxels) |
| Rain | Slanting rain curtains under the base and a band of heavy rain (the rain core) about 4.5 km away that closes the view under the base; in the same grid |
| Scud | Low ragged cloud fragments below the base, drifting towards the viewer (its own grid, 12.5 m voxels), and the same field mirrored as a second, higher layer in front of the towers' lower flanks, so the sky is never quite still. Dark, so they pass as shadowy shreds in front of the storm; they cast no shadows and are left out of reflections, which keeps the loop exact |
| Lightning | 8 strikes: 2 big near ground strikes (frames 300 and 790) that leave a tower high up and land just beyond the town, with a thicker core and a third level of fine forks, 1 middle-distance one, 3 distant ones from the base in the rain, 2 crawlers that leave the cloud, run along under the cloud base and go back in. 10 softer sheet-lightning glows in between |

**Lightning in detail** (`blender/bolts.py`): each bolt is a randomised fractal channel (midpoint displacement) with
side forks and sub-forks, drawn as an emissive tube that tapers along the forks. A strike is 2 to 4 return strokes
down the same channel over 11 to 19 frames: each stroke is at full strength in one frame and then loses 38% of its
light per frame, the next stroke arrives before the light has gone, and after the last stroke the afterglow runs on
for about nine frames. The forks light on the first stroke only. Point lights along the channel and inside the cloud
above it make the cloud glow from within and light the rain and the cloud base; the three far strikes and the
middle-distance one have one more light beside the channel under the cloud base, so the sky round the bolt lights up.

**How a strike lights the town** (changed 30 Dec 2026; the owner said the town looked as if it was glitching, not
being lit): the town has lights of its own for each strike, because the channel's lights are too far away to reach
it without burning the hills white. The *key* is two point lights on the channel itself below the cloud (three along
a crawler), blue-white, reaching the houses and the riverside trees: the light comes from where the bolt is, so
roofs and walls facing the bolt catch it, the others stay dark, houses throw sharp shadows away from it, the side of
the town nearer the bolt is brighter, and the hills hide the town from a strike that lands behind them. The *fill*
is a wide soft parallel light from steeply above at 30% of the key (the cloud base lit by the strike); it also puts
the sheen on the river and the wet roads. All of a strike's lights follow the same brightness curve, so the sky and
the town brighten and fade together. Before this change the town had only an even parallel light with a one-frame
on/off curve, and the three far strikes flashed the whole town while the sky did not change at all.

Sheet lightning is a cluster of lights placed where there is just enough cloud between them and the camera (optical
depth 4 to 6) to show as a broad glow.

Strike frames: 62, 205, 300, 520, 612, 790, 872, 1076. Glows: 128, 171, 396, 447, 571, 702, 738, 955, 1003, 1148.

**How it loops seamlessly (1,200 frames, 40 s at 30 fps):**
- Every strike and glow is keyed frame by frame and lies wholly inside the loop; frames 0 and 1200 are both quiet.
- The scud field repeats every 1,200 m along its drift and moves exactly one tile per loop (30 m/s). The near end
  of its row is overhead, above the view; the far end is hidden behind the rain core.
- The river ripples are two cross-faded drifting copies (4 cycles per loop); switching windows use whole cycles.
- The storm wall, the town and the camera do not move.

**Render:** Cycles on OptiX, 20 samples with the OptiX denoiser, 2 volume bounces, no motion blur, bloom in the
compositor plus a wide soft halo round the lightning channels only, AgX "Medium High Contrast". Between strikes the
scene is lit by a dim violet sky, a weak violet fill light, a low violet light that reaches in under the cloud base,
the town's own lights and two dim magenta upward glows (over the town and under the cloud base beyond the hills)
that stand for light pollution on the underside of the storm.

## Files

- `themes\lightning\theme.jsonc`: palette
- `themes\lightning\blender\scene.py`: materials, lights, keyframes, render settings (test switches in its docstring)
- `themes\lightning\blender\town.py`: the land and the town as numpy data
- `themes\lightning\blender\clouds.py`: the two cloud grids
- `themes\lightning\blender\bolts.py`: fractal bolts and the timetable of the loop
- `build\lightning\blender\`: generated scene, cloud grids (`wall_25m_v9.vdb`, `scud_12.5m_v8.vdb`) and tests
- `build\lightning\preview\lightning_layout_sheet.jpg`: six frames across the loop

## Desktop parts (added 29 Dec 2026, built; not yet applied to a PC or heard by the owner)

- **Start emblem** (`app\ThemeMania.Builder\Art\Emblems.Newer.cs`, `START_EMBLEM = "bolt"`): a yellow bolt with a white-hot core striking out of a
  violet storm cloud.
- **Sounds** (`sounds.py`): charged chimes with an electric flutter, sparks and buzzing arcs, rain and rolling thunder;
  D minor pentatonic. Errors are a crack of lightning and thunder; warnings a wavering live-wire hum.
- **Icons**: warm colours go to lightning yellow (hue 50), cool colours to storm indigo-violet (hue 252), by way of
  magenta.
- **Still**: `still_0300.png`, the big fork on the right (also the lock screen picture and the splash).
- **Palette fixes**: `TEXT_2` and `TEXT_INACTIVE` lifted slightly to pass 4.5:1; Terminal yellow and purple set to
  the theme's own. Everything else is the first proposal, unchanged.
