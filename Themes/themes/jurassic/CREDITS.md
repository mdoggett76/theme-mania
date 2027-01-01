# Jurassic: credits for the dinosaur models

The dinosaurs in the Jurassic backdrop are built from models downloaded from Sketchfab under the Creative Commons
Attribution licence. Each one is credited below. The models were changed for this backdrop: resized, re-coloured
in places, and given new or looped motion (details per model).

Where the licence comes from: the two `.glb` files carry their title, author, licence and link inside the file, and
the Pteradactal entry below is copied from that. The other four arrived as `.zip` archives with no licence
information inside, so their entries rely on `shared/assets/jurassic/DOWNLOAD-LIST.md` and on the licence shown on
each Sketchfab page when it was downloaded (28 Dec 2026). Check those four pages again before publishing.

## Models used

| Animal in the backdrop | Model title | Author | Licence | Link |
|---|---|---|---|---|
| Long-necked sauropod (the "Diplodocus" herd) | Paluxysaurus | FreddyFoxFreddy | CC BY 4.0 (per download list) | https://sketchfab.com/3d-models/paluxysaurus-afb6b5c7221b4f43a40762cdd9cdf90c |
| Stegosaurus | PBR Stegasaurus (Animated) | Ferocious Industries | CC BY 4.0 (per download list) | https://sketchfab.com/3d-models/pbr-stegasaurus-animated-ec254ea1554941fe8a131f62db0faf3d |
| Triceratops | triceratops | victory_ | CC BY 4.0 (per download list) | https://sketchfab.com/3d-models/triceratops-5e2fa21610ab4cd59abcbcb15007ffd5 |
| Pachycephalosaurus | PBR Pachycephalasaurus (Animated) | Ferocious Industries | CC BY 4.0 (per download list) | https://sketchfab.com/3d-models/6eea5cee4afa4730bf75c6329a43e56d |
| Pterosaur | Animated Flying Pteradactal Dinosaur Loop | LasquetiSpice (https://sketchfab.com/LasquetiSpice) | CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/), from the file | https://sketchfab.com/3d-models/animated-flying-pteradactal-dinosaur-loop-09f6b1ff7bfd4a2d8d9c0b9827f2a708 |

## Where the credits are shown

Theme Mania lists these five models (animal, title, author, link to the model's page, link to the licence) when
Jurassic is selected: `CREDITS_NOTE`, `CREDITS` and `CREDITS_LICENCE_URL` in `theme.jsonc` go into
`build/jurassic/theme.json` ("credits"), which the app's `show_credits` reads. This file and `theme.jsonc` are both in
the installed app (`themes/jurassic/`). The model files themselves are never packaged.

## What was changed

- **Paluxysaurus**: scaled to 25 m. Colour and displacement maps reduced from 8k to 4k. The walk cycle is the
  artist's. The standing idle and the rear-up-and-feed motion were made for this project on the artist's skeleton
  (`themes/jurassic/blender/dino_sauropod.py`).
- **PBR Stegasaurus (Animated)**: scaled to 8 m. Green colour map from the pack; the plates are tinted red-orange
  in the material. Walk, eat, drink and idle clips are the artist's.
- **triceratops**: scaled to 8.5 m. The dark teal paint is shifted to olive green in the material. Eat and idle
  clips are the artist's; the model has no walk, so its walk was made for this project.
- **PBR Pachycephalasaurus (Animated)**: scaled to 4.5 m. Green, red and brown pattern maps from the pack. All
  clips are the artist's.
- **Animated Flying Pteradactal Dinosaur Loop**: scaled to a 5.5 m wingspan. The flight loop is the artist's.

## Downloaded but not used

| Folder | Model | Author | Why not |
|---|---|---|---|
| `Brontosaurus` | Brontosaurus | PusztaiAndras | A sculpt with no skeleton; the Paluxysaurus has one, with a walk |
| `stegasaurus 2` | Stegosaurus | PusztaiAndras | A sculpt with no skeleton |
| `triceratops 2` | Triceratops dinosaur | wojciechmiedziocha | No skeleton |

## Files

The original downloads are untouched in `shared/assets/jurassic/models/<folder>`. Model and texture files only
were unpacked from each archive into an `extracted` subfolder beside it.
