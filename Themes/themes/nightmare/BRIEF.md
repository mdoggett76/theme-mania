# Nightmare — design brief

**Status:** Phase 1 palette approved 13 Dec 2026: option A (spectral violet primary, midnight-blue gradient, blood-red close). Options sheet: `build\nightmare\options\compare.png`. Start emblem, sound scheme and app icons (recoloured style) approved 13 Dec 2026. Next: the backdrop scene, once the earlier work is finished, then the parts that use its still. To be built
after Lava and Glacial.

## Look

- **Colours:** dark blues and purples with a spooky feel: blue-violet black surfaces, spectral purple, midnight blue.
- **Palette roles:** the same as the other themes. Warnings are jack-o'-lantern orange so they stand out from the
  purples.
- **Start button idea:** an owl's face, a crescent moon behind a bare branch, or a bat.
- **Sounds idea:** an owl's hoot, bat flutters, creaking branches, wind through the trees, a low eerie drone, a distant
  bell.

## Backdrop (Blender, realistic)

A misty forest at night: spooky, twisted trees, with owls and bats flying around. It is a seamless loop of 40 s to
1 min (1,200–1,800 frames at 30 fps, 2560×1440), with the first and last frames lining up.

| Layer | Contents |
|---|---|
| Sky | Night sky with a large moon low behind the trees, thin drifting cloud, faint stars |
| Far | Tree silhouettes fading into mist (volumetric fog), moonlight shafts between trunks |
| Mid | Gnarled, twisted bare trees with hanging branches; an old path winding into the fog |
| Near | Big crooked trunks and roots framing the view, dead leaves, ferns, a fallen log; ground mist creeping |
| Life | An owl sitting on a tree branch, its eyes glowing yellow (decided 14 Dec 2026: sitting, not flying); bats flitting in small groups across the moon |
| Light | Cold blue moonlight, purple fill in the fog; maybe a few faint will-o'-the-wisp lights drifting (later decision) |

**How it loops seamlessly:** the fog is looping noise (a whole number of cycles per loop); branches sway on whole-number
cycles; bats and owls fly on paths that leave the frame and come back in, or circle, keyed in code (as the jungle
birds); an owl that lands takes off again before the loop ends.

**Render:** Cycles with volumetric fog. Expect 20–40 s a frame at full size.

**Downloads that may help (asked about first, with name, source, size and licence):**
- Poly Haven (CC0): a night or moonlit HDRI, bark and forest-floor textures, dead tree or root models
- Rigged owl and bat models (CC-BY, on Sketchfab, downloaded by you), credited in the installer

## Other parts (as Aqua)

- skin, Start button, splash, cursor, icons, sounds, Fences colours, Terminal, Steam, LaunchBox and Big Box, Edge,
  Big Box startup video

## Files

- `themes\nightmare\theme.jsonc`: palette (options A and B until approval)
- `themes\nightmare\blender\scene.py`: the backdrop
- `themes\nightmare\sounds.py`
- `shared\assets\nightmare\`: textures and models, listed in `shared\assets\ASSETS.md`

## Models chosen (14 Dec 2026)

- Owl: "Great Horned Owl" by cmp_innovation_studio (CC BY), sitting on a branch of the near tree, eyes glowing yellow.
- Bats: "Bat" by theice9 (CC BY, wing-flap animation), thinned and flown in small groups across the moon.
- Near tree: "Dead tree" by YN14R (CC BY); the mid and far trees are built in code and fade into the mist.
- Poly Haven (CC0, downloaded): dead tree trunks, root cluster, pine roots, tree stump, fern, Kloppenheim 02 night HDRI.
- Sketchfab files are downloaded by the user into `shared\assets\nightmare\models\owl`, `bat` and `deadtree`.
- **Done 14 Dec 2026:** all three Sketchfab models downloaded and prepared by `themes\nightmare\blender\prep_models.py`
  into `build\nightmare\blender\models` (owl.blend, bat.blend, tree.blend). Credits still to add to `theme.jsonc` CREDITS
  and a `themes\nightmare\CREDITS.md` when the scene is built.
- **Scene started 14 Dec 2026:** `themes\nightmare\blender\scene.py` (Cycles, 1,200 frames, about 20 s a frame at
  2560x1440). Moon low on the left (the sky photo's own moon is cut out), mist volume creeping round once a loop,
  the near dead tree on the right with a scanned Poly Haven branch for the owl (eyes glow yellow, three blinks a loop),
  copies of the dead tree mirrored and leaning fading into the fog, three bat groups crossing the moon
  (frames ~168, ~654, ~933), Poly Haven logs, root cluster, stump and dulled ferns. Test stills sent for review.

**More movement added 14 Dec 2026** (asked for, so it is not just the bats and the owl):
- Clouds: three ragged cloud banks drift left to right across the sky at their own times; two pass over the moon, dimming it and the moonlight on the forest.
- Owl: turns its head to look around and back, six times a loop; the eye glow and eye lights turn with it.
- Wind: the nearer trees sway, and about 240 dead leaves blow across the ground, some fluttering down first.
- Creature eyes: four pairs (yellow, red, green) open in the dark beside trunks 17-40 m away, blink once and close, each at its own time; placed only where the camera can see them.
- Wisps: three pale blue-green lights bob slowly through the mist.
