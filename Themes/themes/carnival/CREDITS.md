# Carnival backdrop: credits

The showground, tent, rides, props, sky and all costumes' added pieces are original work made for Theme Mania.
The performers use the following third-party material.

## MakeHuman / MPFB (the figures)

- **MPFB 2.0.18** (MakeHuman Plugin For Blender), by the MakeHuman community (Joel Palmius and contributors).
  The add-on is licensed **GPL v3**. It is a tool used at build time only; none of its code is part of the
  rendered video or of the Theme Mania package. https://static.makehumancommunity.org/mpfb.html
- **MakeHuman system assets** (base mesh, skins, eyes, eyebrows, hair, clothes, shoes, hats), by the MakeHuman
  team (Data Collection AB, Joel Palmius, Jonas Hauquier and contributors). Licence: **CC0 1.0** (public domain).
  http://www.makehumancommunity.org
  Used: the base mesh with MPFB's Mixamo-compatible skeleton; skins (young/middle-aged/old, several ethnicities);
  low-poly eyes; eyebrow001; hair afro01, short01-04, ponytail01, braid01, long01; clothes male_worksuit01,
  male_casualsuit03, male_casualsuit05, male_elegantsuit01, female_casualsuit01; shoes01, shoes03, shoes04, shoes05.
  The circus costumes are these clothes re-cut and re-coloured, plus modelled pieces and painted make-up of our own.

## Mixamo (the movement)

- Movement clips from **Mixamo** (Adobe), downloaded by the owner with his own Adobe account:
  `walk_normal`, `walk_happy`, `walk_silly`, `walk_strut`, `Cartwheel`, `flip`, `Bow`, `wave`, `idle`.
  (`handstand` was downloaded but is not used: it is a breakdance move.)
- Only the **motion** is used, re-targeted onto the MakeHuman figures, and it appears only in the **rendered
  video**, which Mixamo's terms allow. The Mixamo files themselves, and Mixamo's character, are not part of Theme
  Mania and must not be passed on: they stay in `shared/assets/carnival/mixamo/` and are never packaged.
  https://www.mixamo.com
- The juggling (arms, head and balls), the hat tip, the raised-arm poses, the head turns and the timing of every
  act are animated by hand in `blender/performers.py`.

## Sketchfab models

None of the models downloaded from Sketchfab into `shared/assets/carnival/models/` is used in the backdrop.
The character models (Clown, Ringmaster, Unicycle) are not used for the performers: every figure is a MakeHuman
figure in a costume made here. The tents, rides, booths and carts (Circus Tent, Ferris Wheel, Carousel, Roller
Coaster, Bumper Cars, Swans Roundabout, Ticket Booth, Popcorn Cart) were downloaded for reference only: the scene
builds its own in code (`blender/tent.py`, `rides.py`, `props.py`) and never opens those files (checked 29 Dec 2026:
the only file the scene imports from `shared/assets` is the Mixamo motion, in `blender/mocap.py`). So no Creative
Commons Attribution credit is owed for Carnival. If a later version does use one of them, add its author, title,
licence and link here and to `CREDITS` in `theme.jsonc` (the list is in `shared/assets/carnival/DOWNLOAD-LIST.md`).

## Where the credits are shown

Theme Mania shows a short version when Carnival is selected: `CREDITS_NOTE` and `CREDITS` in `theme.jsonc` go into
`build/carnival/theme.json` ("credits"), which the app's `show_credits` reads. It names MakeHuman and MPFB with
thanks and says the movement is Mixamo's; none of the three requires a credit.
