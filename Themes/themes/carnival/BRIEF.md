# Carnival backdrop

**The look.** A circus showground just after sunset. A big red-and-yellow striped big top stands left of centre,
its canvas glowing from the show lights inside, with a marquee arch whose CIRCUS sign is filled with bulbs. Behind
and to the right is a funfair: a Ferris wheel rising behind the tent, a drop tower, carousel, swing ride,
helter-skelter, a row of stalls, and a 54 m wooden roller coaster with a steel loop filling the right of the sky.
The sky runs from orange on the horizon through red to dusky violet, with bands of cloud lit from below. Thousands
of warm bulbs carry the picture: yellows, oranges and reds throughout.

**Layers (near to far; metres, plan in `blender/layout.py`).**
1. Grass verge and a trodden sawdust promenade, 12-20 m from the camera, where the performers are (see below).
2. Forecourt: barber-pole light poles with strings of bulbs and bunting, popcorn cart, ticket wagon, cage wagon,
   band wagon, crates and barrels, a line of painted banners.
3. The big top (38 m x 24 m): sagging panels, scalloped valance, side poles, guy ropes and stakes, four king poles
   with pennants, porch with tied-back drapes, ring and seats visible through the door.
4. Midway: six stalls with prizes, then the carousel (turning, horses rising and falling), swing ride, helter-skelter.
5. Skyline: Ferris wheel, drop tower, roller coaster with two trains, small booths, masts with strings of lights,
   three searchlights, trees.
6. Sky (procedural) and a distance haze added in the compositor.

**The performers (`blender/performers.py`, `costumes.py`, `figures.py`, `mocap.py`).** Twelve MakeHuman figures of
different build, height, age and skin, in costumes made from the MakeHuman pack's clothes plus modelled pieces and
make-up painted in the skin shader. The camera looks over a low grassy bank
(`layout.bank_height`, 0.95 m at its crest, sloping evenly down to the promenade) so that the nearest performers
stand large in the picture with their feet above the taskbar. Near lanes on the crest (figures 25-28% of the frame
height), taking turns so that no more than two are in the picture: Bobo, the big clown in spotted yellow dungarees
(silly walk, waves); the ringmaster (red tailcoat, top hat, cane; tips his hat twice); Lena the acrobat in a teal
sequinned unitard (struts and turns a cartwheel in the middle); Jack, a juggler in a gold waistcoat (three balls
while walking). On the slope of the bank (20%): Otto, the old juggler, keeps five balls up on the left; Kenji and
Rosa, acrobats, stand right of centre and take turns to back-flip, throw their arms up, bow, wave and stretch.
Front path: Pip, the small harlequin clown. Middle path: Stretch, the tall clown. Back path: a visiting couple.
Wagon path: Mei, juggling three balls. Entry frames are in `performers.START`.
Walks, cartwheel, flip, bow, wave and idle are Mixamo clips re-targeted onto MPFB's Mixamo-compatible skeleton; the
juggling (arms, head, balls in a true cascade), hat tip, raised arms and head turns are animated in code.
**Building needs** the MakeHuman add-on and the clips: set `BLENDER_USER_EXTENSIONS=D:/Tools/Blender/extensions_tm`
in the shell before `run.py carnival build` (run.py does not set it); the clips are read from
`shared/assets/carnival/mixamo/` and are never packaged (licence: see `CREDITS.md`). `CV_PEOPLE=placeholders`
builds the old mannequins instead.

**How the loop works (1,200 frames, 40 s).** Everything is driven by the frame number with whole cycles per loop:
carousel 3 turns, swing ride 5, drop tower 2 climbs and drops, Ferris wheel a quarter turn (6 of its 24 identical
gondola steps), flags/bunting/bulb chases/searchlights whole cycles. The coaster circuit takes exactly two loops and
two identical trains run half a circuit apart, so the picture repeats every loop. Each walker crosses once per loop with a whole number of walk cycles
at the clip's own stride, starts and ends out of the picture and waits far below the ground in between; those
jumps (and the balloons') are keyed between two frames, outside the shutter, so motion blur cannot streak them.
The acts on the spot are routines exactly one loop long; the juggling beats divide the loop. Clouds drift with two cross-faded copies. `run.py carnival check` compares frame 1200 with frame 0.

**Render.** Cycles on the GPU (OptiX denoiser), 80 samples, motion blur, AgX High Contrast. The bulbs are emissive
meshes that are not sampled as lamps; about 75 real lamps stand in for them. Bloom (Glare) and haze (Mist pass)
in the compositor. Scene modules: `scene.py` (sky, ground, lights, build), `tent.py`, `props.py`, `rides.py`,
`kit.py` (drivers, lamps, flutter), `mats.py` (materials), `meshkit.py` (mesh builder), `layout.py` (the plan, the
walk paths and `ground_height`, importable outside Blender).
