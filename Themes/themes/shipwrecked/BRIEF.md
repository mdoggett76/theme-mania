# Shipwrecked — design brief

**Status:** Phase 1 palette approved 13 Dec 2026: option B (lagoon-turquoise primary, sand-gold gradient, coral close). Options sheet: `build\shipwrecked\options\compare.png`. Start emblem, sound scheme and app icons (recoloured style) approved 13 Dec 2026. Next: the backdrop scene, once the earlier work is finished, then the parts that use its still. To be built after Nightmare.

## Look

- **Colours:** yellows and blues: deep-sea navy surfaces, sun gold or sand, ocean blue or lagoon turquoise.
- **Palette roles:** the same as the other themes. It has to look clearly different from Aqua (teal and coral under
  the sea), so it leans on the gold and the bright, sunny surface world.
- **Start button idea:** a ship's wheel, an anchor, or a palm tree on an island.
- **Sounds idea:** waves on the sand, a ship's bell, creaking timber, gulls, a dolphin's click and whistle, a
  splash.

## Backdrop (Blender, realistic)

A shipwreck just off the coast of a desert island. Dolphins swim around it in the sea; palm trees and other plants on
the island sway in the wind. It is a seamless loop of 40 s to 1 min (1,200–1,800 frames at 30 fps, 2560×1440), with
the first and last frames lining up.

| Layer | Contents |
|---|---|
| Sky | Bright tropical sky (or late-afternoon gold), drifting cumulus |
| Far | Open sea to the horizon, maybe a distant second island in haze |
| Island | A sandy beach and a rocky point; palm trees, bushes and beach grass, all swaying in the wind |
| Wreck | An old wooden sailing ship run aground on the reef, tilted, broken masts and torn rigging moving in the wind, waves breaking against the hull |
| Sea | Clear turquoise shallows over sand and reef, deeper blue beyond; gentle swell, surf on the beach and reef, foam |
| Life | Dolphins swimming around the wreck, surfacing and diving (some jumping); maybe gulls overhead (later decision) |

**How it loops seamlessly:** the ocean is a looping wave surface (Blender's ocean modifier on whole-number wave periods
or a looping displacement); the palms sway on whole-number cycles; dolphins swim looping paths around the wreck, keyed
in code like the Aqua fish, surfacing on a fixed rhythm; foam and spray are looping noise.

**Render:** Cycles for water caustics and refraction in the shallows. Expect 15–35 s a frame at full size.

**Downloads that may help (asked about first, with name, source, size and licence):**
- Poly Haven (CC0): a tropical or beach HDRI, sand and rock textures, maybe palm and plant models
- A shipwreck or old sailing ship model and a rigged dolphin (CC-BY, on Sketchfab, downloaded by you), credited in the
  installer

## Other parts (as Aqua)

- skin, Start button, splash, cursor, icons, sounds, Fences colours, Terminal, Steam, LaunchBox and Big Box, Edge,
  Big Box startup video

## Files

- `themes\shipwrecked\theme.jsonc`: palette (options A and B until approval)
- `themes\shipwrecked\blender\scene.py`: the backdrop
- `themes\shipwrecked\sounds.py`
- `shared\assets\shipwrecked\`: textures and models, listed in `shared\assets\ASSETS.md`
