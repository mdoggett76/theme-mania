# Eclipse — backdrop brief

**Status:** backdrop scene built 28 Dec 2026 for checking; palette is a first proposal (not yet approved). The
1,200-frame render has not been run.

## Look

A total solar eclipse over a modern city, seen with a long lens across a wide river. The skyline (towers with
setbacks, crowns, spires and antennas, lower blocks, far hills) fills the lower third, a suspension bridge crosses in
front of it, and the river in the foreground mirrors the sky. The Sun sits large in the upper middle, a little right
of centre. Daylight is a warm golden haze, so the picture lives in the theme's yellows and oranges; totality is near
black with corona gold and an orange horizon.

## Layers

| Layer | Contents |
|---|---|
| Sun, Moon, corona | One additive plane far behind the city: the Sun's disc, the Moon's cover (slightly rough limb, which makes Baily's beads), the corona picture, pink chromosphere rim and prominences, and the glare of whatever part of the Sun is uncovered (the diamond ring) |
| Corona picture | Made with numpy (`ecl_corona.py`, saved as `build/eclipse/blender/corona.exr`): rays follow dipole-like field lines, fanning from the poles and gathering into two long helmet streamers plus four smaller ones |
| Sky | World shader: three-colour gradient (horizon, middle, top), glow round the Sun, thin cloud streaks, three planets and a few stars |
| City | About 560 buildings in four rows by distance, windows drawn by the shader (each with its own switch-on point), red beacons, quay lights; haze mixed in by distance |
| Bridge | Suspension bridge with deck lights and cable lights |
| Water | Glossy plane with looping ripples; Sun glitter from a Sun lamp; the corona's soft path of light and a few dim, irregular lamp reflections are drawn on it |
| Light | Sun lamp behind the city, plus a broad warm lamp from the right in daylight so buildings have a lit and a shaded side |

## How the loop works

One loop (40 s, 1,200 frames) is one eclipse: first contact 2.5 s, deep crescent about 10 s, diamond ring and second
contact 12.4 s, totality to 25.6 s (13 s), second diamond ring, Sun whole again at 37.5 s. `ecl_timeline.py` works
out every animated number per frame from the Moon's position and stores them as keyframes in one node group
(`EclipseCtl`). The Moon is never drawn, it only hides the Sun and corona, so with the Moon clear of the Sun every
number is constant: frame 1200 (Moon gone off the lower left) equals frame 0 (Moon not yet arrived from the upper
right). Ripples, clouds, star twinkle, beacons and the corona's shimmer run on whole cycles per loop.

The exposure change a camera would make is built into the numbers: the light starts to fail about 7.5 s into the
loop and goes gradually over the last 4 to 5 s before second contact (half dark at about 10.3 s), while the corona,
the horizon glow, stars and city lights come up; it returns the same way after third contact. Street
lights switch on first and windows follow over a second or two, and they go off the same way.

## Render

Cycles, 80 samples, OptiX denoiser, AgX Medium High Contrast, no motion blur, light bloom in the compositor.
About 6 to 13 s a frame at 2560x1440, measured while another Blender job shared the GPU. Loop check: max
difference 2, no pixels differing by more than 8.

Test switches: `EC_SAMPLES`, `EC_BLOOM`, `EC_TEX` (corona picture size).

## Desktop parts (added 29 Dec 2026, built; not yet applied to a PC or heard by the owner)

- **Start emblem** (`app\ThemeMania.Builder\Art\Emblems.Newer.cs`, `START_EMBLEM = "eclipse"`): the Moon's black disc with gold-to-orange corona
  streamers, a bright inner ring and the diamond ring's sparkle on the upper-left limb.
- **Sounds** (`sounds.py`): soft singing-bowl tones that beat slowly, glowing pads, a faint high glint (the diamond
  ring), a deep sinking drone and a hush of wind; low register, long dark reverb. Errors are the light going out.
- **Icons**: everything stays between corona gold (hue 46) and deep orange (hue 20). The first values went the long
  way round the colour wheel and gave green, red and pink icons.
- **Still**: `still_0600.png`, totality with the corona (also the lock screen picture and the splash).
- **Palette fixes**: `TEXT_2` lifted slightly to pass 4.5:1; Terminal yellow set to corona gold. Everything else is
  the first proposal, unchanged.
