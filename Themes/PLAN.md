# Theme library plan

| Phase | Work | Status |
|---|---|---|
| 0 | Theme library: shared engine, per-theme config, Build-Theme / Setup-Theme | Done 12 Dec 2026 (Reactor rebuilds byte-identical) |
| 1 | Aqua palette and preview sheet for sign-off | Done 12 Dec 2026: approved with coral close button (option A) |
| 2 | Aqua animated backdrop: coral reef, fish, sharks, turtles, seamless loop | Done 12 Dec 2026 (40 s loop, 3D-lit creatures) |
| 3 | Aqua desktop parts: skin, accent, cursor, icons, sounds, Fences values | Done 12 Dec 2026 (skin installed via .wba, coral Start button, loading splash) |
| 4 | Aqua app themes: Terminal, Edge, Steam, LaunchBox, Big Box, startup screens, startup video | Done 12 Dec 2026 |
| 5 | Aqua packaging: build, setup, undo notes, app switching, OneDrive copy | Done 12 Dec 2026: this PC switched to Aqua; DeskScapes, CursorFX and Fences switch by script, WindowBlinds and Edge need one or two clicks |
| 6 | **Theme Installer app** for other Windows machines (below) | Next |

## Phase 6: Theme Installer app

**Status (13 Dec 2026): built and tested on this PC; Sandbox test still to do.**

- App: `installer\theme_installer.py`. It drives `Setup-Theme.ps1 -Check` (Refresh) and `-Only` (Apply), so the
  window and the script can't drift apart. Colours come from each theme's `ui` block in `theme.json`.
- Package: `python installer\make_package.py` → `build\installer\Output\ThemeInstaller-Setup.exe`. It needs
  PyInstaller (pip) and Inno Setup (portable, `D:\Tools\InnoSetup\6.7.4`). It installs per user, with no admin
  rights, to `%LOCALAPPDATA%\Programs\Theme Installer`; the app asks for admin when opened.
- No Python on the target: `ThemeInstaller.exe --run-script <script> ...` runs the engine scripts, and
  Setup-Theme uses it through `THEME_PYTHON`.
- Icons on another PC: the Icons step collects that PC's shortcut icons into
  `%ProgramData%\ThemeInstaller\icons` and makes the theme's versions there and then (`shared\icons\machine.txt`
  records which PC the shared set came from).
- Not shipped: this PC's icons, Blender files, and intermediate build files. The skin template ships without its
  fonts from version 2 (decided 28 Dec 2026, for the theme creator).
- LaunchBox is found from its Start menu shortcut or the usual folders when it isn't at `D:\LaunchBox`.
- Rebuild the package after any theme changes (for example, the new Aqua backdrop).

A Windows program, shipped as one `Setup.exe`, that installs any theme in the library on any Windows 11 PC.
The PC doesn't need Python or anything else from this project.

### The window

- **Theme** drop-down, filled from the themes bundled in the app. Reactor and Aqua to start; a new theme appears
  once it's built and added. A preview image of the selected theme shows beside it.
- **One line per item**, each showing whether it's installed:

  | Item | Detected by |
  |---|---|
  | Window skin (WindowBlinds 11) | Stardock install + skins folder |
  | Animated backdrop (DeskScapes) | Stardock install |
  | Cursor (CursorFX) | Stardock install |
  | Desktop fences (Fences) | Stardock install. The app shows the colour values to set; Fences can't be set by a script |
  | Windows accent colours | always available |
  | Icons | always available |
  | Sound scheme | always available |
  | Windows Terminal | its settings file exists |
  | Microsoft Edge | Edge installed |
  | Steam | Steam install, plus the Millennium add-on |
  | LaunchBox | LaunchBox folder, plus the ApexCarpio theme |
  | Big Box | Big Box present, plus its Default theme unpacked |

  - Installed → a ticked checkbox and a green "Installed" mark.
  - Not installed → the line is greyed out with no checkbox, plus a hint of what to install.
  - Installed but not ready → amber note with the reason. Examples: "Millennium add-on missing", "close Steam
    first", "ApexCarpio theme missing". The checkbox stays off until the problem is gone.
- **Refresh** runs every check again, so newly installed software is found without restarting the app.
- **Apply** applies the selected theme to the ticked items, with a progress list per item.
  - Backups are taken first.
  - Windows asks for administrator rights once (needed for folder and drive icons).
  - It switches DeskScapes, CursorFX and Fences itself (engine\apply_app_choices.ps1, tested). It opens WindowBlinds
    with the theme selected for one click, because WindowBlinds only switches live from its own window, and opens
    Edge's extensions page, because Edge only takes an unpacked theme by hand.
- **Restore** (suggested addition) puts the items back to how they were before the first Apply, from those backups.

### How it's built

- **The app:** a C#/Avalonia program with a Python helper built into an .exe with PyInstaller (up to 2.3.0 it was one
  Python program with a tkinter window). See "version 3.0.0" at the end.
- **The engine stays the engine:** each part becomes a unit with three jobs, *check*, *apply* and *manual steps*. The
  app and `Setup-Theme.ps1` both drive the same units, so behaviour can't drift between them. Phases 1-5 are built
  in that shape as we go.
- **Ships prebuilt:** skin, cursor, sounds, backdrop video, Edge theme and startup video for each theme.
- **Made on the target PC:** the parts that depend on what's installed there:
  - icons, from that PC's own shortcuts (icon extraction moves into the engine)
  - the Steam theme, from that Steam version
  - the LaunchBox and Big Box themes, from that PC's copies
- **Installer:** Inno Setup makes `Setup.exe`, with a Start menu entry and a normal uninstall. It's a free tool;
  I'll ask before downloading it.
- **Tested** on a clean Windows Sandbox or virtual machine with nothing installed, then with the apps added one at a
  time, using Refresh.

### Things to settle before sharing it with other people

- The skin template contains Segoe UI font files (Microsoft's, not ours to redistribute) and parts of Stardock's
  template. Fine on your own PCs. For giving it to others, the fonts come out (Windows already has them; done in `build_skin.py` on 28 Dec 2026 - versions 1.1 to 1.3 on GitHub still carry them) and the
  Stardock parts need checking against their licence.
- Big Box, LaunchBox and Steam themes are generated from each user's own copy, so nothing of theirs is shipped.

## Next themes: Jungle and Frontier (Phase 1 palettes approved 13 Dec 2026)

Briefs are in `themes\jungle\BRIEF.md` and `themes\frontier\BRIEF.md`. They will be built after the Aqua backdrop
and installer work is finished. Each one follows Aqua's phases: palette, backdrop, desktop parts, app themes, packaging.

- **Backdrops from now on:** Blender, realistic, with the shared toolkit in `engine\blender`:
  - `bltools.py`: helpers inside Blender (loop drivers, camera, HDRI world, textures, EEVEE and Cycles settings,
    GPU with OptiX)
  - `run.py <slug> build|still|preview|check|anim|encode|render`: renders can be resumed after a restart
  - Smoke-tested in both engines: loop check passed
- **Third-party models and textures:** recorded in `shared\assets\ASSETS.md`, asked about before each download.
  They go in `shared\assets\<theme>\`.
- **Still to decide when each theme starts:**
  - palette options
  - for Jungle, where the realistic animal models come from: free CC0 or CC-BY, or paid
  - for Frontier, the size of the NASA Earth textures
- A theme folder without `theme.jsonc` is "planned". `Build-Theme.ps1` names planned themes but won't build them,
  and the installer leaves them out.

## Aqua re-render (to do at the end, reported 13 Dec 2026 after watching the full render)
**Started 13 Dec 2026, 22:25.** All eight items are in the scene. Schools, the fish swimming wave and the manta's wing
beat had stopped because Blender 5.3 silently ignored the scene's geometry-nodes input values (fixed in
`scene.set_inputs`, which now checks every value). Light shafts are now explicit glowing beams; bubbles are vent streams
plus scattered singles (`blender/bubbles.py`); jellyfish start on open sand hidden behind the reef (ray-tested);
the turtle has plated shell and scaled skin, bigger eyes, and flippers that point outwards and beat up and down;
five new species (butterflyfish, Moorish idol, wrasse, yellow tang, grouper) and 11 more fish in front; two more
schools; the loop is 1,800 frames. The code-built turtle still looked unrealistic, so it was replaced (22:30) by the scanned "Model 53A - Flatback Sea Turtle" (CC BY, downloaded by the user; `blender/turtle_scan.py`, credit in `theme.py` CREDITS and `CREDITS.md`). Render restarted from frame 0 with it; after encoding, rebuild Aqua's info/skin/edge/startupvideo and the installer so the credit shows. Old 40 s frames: `build\aqua\blender\frames_40s_*`.
1. Schools of fish no longer appear, so the scene feels empty. Bring them back.
2. Turtle: the eye is too small to see; the flippers pass through the body while swimming.
3. The jellyfish rising from bottom to top seems to come out of the rock. It must emerge from behind the rocks.
4. No bubbles. Add bubbles rising up the screen for depth.
5. The light shafts (slowed down earlier) no longer show at all.

Added 13 Dec 2026, later the same day:

6. More fish in the foreground, in a wider variety of species.
7. The turtle as a whole looks untextured. Improve it in code if that can look realistic; otherwise find a free
   (CC0/CC-BY) turtle model to download. Ask before downloading, giving the file, source and size, and credit it in the installer.
8. Make the loop 1 minute long (1,800 frames at 30 fps) so the extra detail has room. Every cycle in the scene has to
   fit a whole number of times into 1,800 frames, and the render takes about 1.5 times as long.

**13 Dec 2026, 23:50, overnight run (`tools/overnight_render.ps1`, log `build/overnight_*.log`):** sharks, manta, blue
tangs and yellow tangs replaced by downloaded CC BY models (`blender/prep_scans.py` + `blender/scans.py`, credits added);
clownfish now turn smoothly. Full Aqua render, then full Jungle render (snake fix, near branch with ants/anole/spider,
hummingbird at its flower) run unattended; old frames/videos in `backups/before_overnight_*`. After it: check both videos,
then rebuild Aqua and Jungle info/skin/edge/startup video and the installer. Known: the basilisk on the Jungle log is
mostly hidden by the log's near edge.

## Reactor backdrop rebuild in Blender (after the Aqua re-render; asked 13 Dec 2026)
**Started 14 Dec 2026:** `themes/reactor/blender/scene.py` (Cycles, 900 frames = 30 s, about 5.7 s a frame): bevelled 3D hex tiles with glowing seams, glowing tubes, rising sparks, moving green/red lights, bloom. `themes/reactor/backdrop.py` now drives it; the 2D original is `backdrop_2d.py`. Old video/stills in `backups/reactor_before_blender_*`. After the render: Build-Theme -Theme reactor -Only info,skin,edge,startupvideo, refresh DeskScapes, rebuild the installer.
So every theme's backdrop is a realistic Blender render, rebuild Reactor's animated background in Blender (engine/blender/run.py):
1. The hex pattern as real 3D geometry: bevelled hex cells lit by a light source, so they show shading, highlights and shadows.
2. The wavy lines with depth too, for example glowing tubes or ribbons that catch the light, instead of flat lines.
3. Keep Reactor's look: the same palette, layout and mood, a seamless loop, at 2560x1440. Then re-encode, refresh the
   DeskScapes backdrop and rebuild the installer.

## Next themes after that: Lava and Glacial (asked 13 Dec 2026)
**Started 14 Dec 2026.** Both backdrops are made entirely in code (no downloads), shared helpers in `engine/blender/gnkit.py`; `engine/backdrop.py` is the Build-Theme backdrop step for any Blender-scene theme.
- Lava (`themes/lava/blender/scene.py`, Cycles, 1,200 frames, ~8 s a frame): volcano height field with lava rivers and a crusted lava lake (flow-map crust drifting downhill), lava bombs and sparks on ballistic arcs, ash plume volume, crater light.
- Glacial (`themes/glacial/blender/scene.py`, Cycles, 1,200 frames): glacier front on the right with its top above the frame (brief option 3: no scar ever seen), three chunks a loop fall, splash (spray + mist + ripples + foam), drift away and roll under far off; ring-mesh icebergs, bobbing floes, swell, physical sky, hazed mountains.
After both renders: Build-Theme -Theme lava / glacial (all steps), then the installer.
Built once Jungle, Frontier, the Aqua re-render and the Reactor rebuild are done and in the installer. Briefs:
`themes\lava\BRIEF.md` and `themes\glacial\BRIEF.md`. Same phases as Jungle and Frontier: palette, backdrop, desktop
parts, app themes, packaging.
- **Lava:** dark reds, oranges and blacks. Backdrop: a large volcano throwing lava into the air; the lava runs down its
  sides into a lava pool at the bottom.
- **Glacial:** whites and blues. Backdrop: large icebergs floating, with chunks of ice breaking away into the water.
- **Backdrops:** Blender, realistic, a seamless loop of 40 s to 1 min (first and last frames line up).
- **Started early (no GPU):** briefs and palette options while the Jungle and Frontier renders run.

## Then: Nightmare and Shipwrecked (asked 13 Dec 2026)
Built after Lava and Glacial. Briefs: `themes\nightmare\BRIEF.md` and `themes\shipwrecked\BRIEF.md`. Same phases:
palette, backdrop, desktop parts, app themes, packaging.
- **Nightmare:** dark blues and purples, a spooky feel. Backdrop: a misty forest at night with spooky trees, and owls
  and bats flying around.
- **Shipwrecked:** yellows and blues. Backdrop: a shipwreck just off the coast of a desert island, dolphins swimming
  around it, palm trees and other plants on the island swaying in the wind.
- **Backdrops:** Blender, realistic, a seamless loop of 40 s to 1 min (first and last frames line up).
- **Started early (no GPU):** briefs and palette options; emblems, sounds and icons once the palettes are chosen.

## Last: Flight and Aurora (asked 13 Dec 2026)
Built after Nightmare and Shipwrecked. These complete the theme list (the user is adding no more). Briefs:
`themes\flight\BRIEF.md` and `themes\aurora\BRIEF.md`. Same phases and rules as the others.
- **Flight:** whites and light blues. Backdrop: flying through clouds.
- **Aurora:** shades of green. Backdrop: a silhouette of trees and buildings along the bottom, the northern lights
  in a starlit sky above.
- **Backdrops:** Blender, realistic, a seamless loop of 40 s to 1 min (first and last frames line up).
- **Started early (no GPU):** briefs and palette options; emblems, sounds and icons once the palettes are chosen.

## Jungle re-render (at the very end, after all other themes; asked 14 Dec 2026 after watching the overnight render)
The overnight Jungle render (14 Dec 2026) was otherwise approved and its theme files were built from it. Fix, then re-render:
1. The snake now moves all through the loop, but twice its animation stops and then restarts with a jerk.
   Make its motion continuous and seamless for the whole 1,200 frames.
2. The basilisk lizard on the fallen log is hardly visible (the log's near edge hides it). Move its route or the
   log so it is clearly in view.
Then rebuild Jungle's info/skin/edge/startup video and the installer.

## Frontier backdrop changes (at the very end, after the Jungle re-render; asked 14 Dec 2026)
The user reviewed Frontier's backdrop on the desktop. Change, then re-render:
1. Make the space station look lived in and part of the scene rather than a clean model pasted on top: wear,
   grime and panel variation, lit windows or small lights, matching light from the sun and the Earth.
2. Add realistic stars: many small points of varied brightness and slight colour, not a few big dots.
3. The glow around the Earth's edge is too solid and does not look right. Make it a thin, soft atmosphere that
   fades out, brighter on the sunlit side.
Then rebuild Frontier's info/skin/edge/startup video and the installer.
(The taskbar and title-bar colour change asked the same day is separate and done straight away.)

## Aqua second re-render (at the very end, after the Frontier backdrop changes; asked 14 Dec 2026)
**Started 17 Dec 2026, 16:20** (`build/overnight/aqua_rerender.py`, log `aqua_rerender_log.txt`): French angelfish
credit added; routes checked with `themes/aqua/blender/route_check.py` (manta clear of the jellyfish, grouper in the open
lane in front of the reef, front shark, tang, angelfish and damselfish clear of the coral; only the clownfish touch
their anemone and seagrass, as they should); test stills in `build/aqua/blender/test2`; loop check passed. Old frames:
`build/aqua/blender/frames_old_17dec` (delete once the new video is approved).
The user looked at the Aqua backdrop close up. Fix, then re-render (models found and downloaded now; the rest waits):
1. The manta ray swims through a jellyfish. Move the jellyfish (or the manta's path) so they never overlap.
2. The Moorish idol's tall dorsal fin looks strange. Decided 14 Dec 2026: replace both idols with the French
   angelfish model (denvr_3d, CC BY 4.0, folder `frenchangel`); no realistic idol model exists.
3. The parrotfish is too plain: replace it with a downloaded model.
4. The grouper is too plain (replace it with a model) and swims through the coral: move its route clear of the reef.
5. The yellow angelfish's fins flicker: use a model, or fix the fins (thicker fins / no overlapping faces).
6. The wrasse is too plain: replace it with a downloaded model.
Models (user downloads .glb into shared\assets\aqua\models\<folder>): parrotfish = Steephead Parrotfish
(ffish.asia, CC0, 9026105871bd...), grouper = Yellow Grouper E. awoara (ffish.asia, CC0, 17f6e5eb3efa...), wrasse =
Multicolorfin Rainbowfish (ffish.asia, CC0, e664129f0066...), blueangel = Blue-striped Angelfish (ffish.asia, CC0,
a5c0bb6877184...), frenchangel = French Angelfish (denvr_3d, CC BY 4.0, ff79beafce4a...). **Done 14 Dec 2026:** all five
downloaded, prepared (colour cards dropped; scans thinned tile by tile to 120k faces, the French angelfish to 60k),
cached in build\aqua\blender\scans, wired in (scans.py FILES; kind "idol" = French angelfish) and recorded in
ASSETS.md / CREDITS.md. Still to do at re-render: the French angelfish credit in theme.py CREDITS, sizes and swim
amplitudes checked in a test still, the jellyfish/manta and grouper/coral routes.
Check every crossing fish's route against the coral and rocks. Then rebuild Aqua's info/skin/edge/startup video and
the installer.

## Glacial third re-render (at the very end, after the Aqua second re-render; asked 15 Dec 2026)
The user checked the overnight Glacial render on 15 Dec 2026. Fix, then re-render:
1. The splash when the ice chunk falls: the droplets must be smaller and more transparent.
2. The flat floating ice pieces keep the same orientation when a wave passes under them, so they look as if they
   float in mid-air. Make them tilt (and bob) with the water surface under them.
3. Add colour: a base camp in the background - a tent and a flag (flapping in the wind), so people are there.
Then rebuild Glacial's info/skin/edge/startup video and the installer.

## Shipwrecked re-render (at the very end, after the Glacial third re-render; asked 16 Dec 2026)
The user reviewed the Shipwrecked render. Fix, then re-render:
1. The dolphins swim in water that is too shallow, and the leap looks wrong in water that shallow (the sand shows
   just under them). Move their routes, and above all the leap, into deep water (or deepen the lagoon where they swim).
2. Where the water meets the sand looks unnatural: a straight line the water never moves over. Make the water's edge
   natural all round the beach: the swash running up the sand and drawing back (whole cycles per loop), a wet band of
   darker sand that follows it, foam following the real shoreline, small breaking waves near the shore.
Done straight away (16 Dec 2026, no re-render needed): the taskbar's left (turquoise) end made lighter
(`TASKBAR_LEFT_WASH`), and the Fences colours now follow the taskbar gradient (rule for every theme, see README).
Then rebuild Shipwrecked's info/skin/edge/startup video and the installer.

**Status (17 Dec 2026, 19:55): both prepared and running unattended** (`build/overnight/glacial_shipwrecked.py`, log
`glacial_shipwrecked_log.txt`, resumable; backups in `backups/glacial_shipwrecked_rerender_20261217_191702`).
- Glacial: spray drops 0.02-0.075 (were 0.06-0.22), more of them, clear water material at alpha 0.45; floes keyed every
  frame to a plane fitted to the sea under them (swell + splash rings, `float_on_sea`), tilt up to ~6-12 deg; base camp
  on a new low snowy point on the left (`camp()`: orange mess tent, yellow and red domes, crates, red flag flapping in
  the wind off the glacier); SmallBerg moved from x -24 to -15 so it doesn't hide the camp (floes re-placed: 14).
- Shipwrecked: a 7.5 m deep basin under the dolphins (`BASIN`), dolphins cruise at about -2 m; the beach waterline
  wiggles (`shore_y`); shore waves 7 per loop that shoal, break and run up as a thin swash sheet, with foam and a wet
  band that follow it (`swash_terms`, used by the sea's nodes, the water shader and the sand shader); the hard line
  in the shallows (wet tint cut at -0.3 m) is gone. Sea grid 800 rows (was 380).
- Loop checks: water loops; the leftover differences (glints in Glacial, the hero palm in Shipwrecked) are the same in
  the old scenes. Old frames in `build/<theme>/blender/frames_old_17dec` until the new videos are approved.

## Glacial complete re-render (after Nightmare is finished; decided 14 Dec 2026: one full re-render, not patched frames)
Everything below goes into one full re-render of all 1200 frames (about 6-7 h), then `encode`, `check`, a scan for
one-frame pops, and a rebuild of Glacial's backdrop stills/startup video and the installer.
1. **Vanishing chunks - fixed in the scene already, needs the re-render.** The falling chunks and splash mist were
   driven by drivers reading their own clock property; Blender sometimes used the old clock value, so for one frame a
   floating chunk vanished (seen by the user near the floes, e.g. frames 541 and 840) or the mist jumped (the bright
   flash frames). `B.bake_self_drivers()` in engine/blender/bltools.py now bakes those to keyframes every 1/4 frame;
   the motion was checked against the formulas. glacial_scene.blend is already rebuilt with it.
2. **Spray drops - fixed in the scene already.** They looked like faceted crystals; `spray_group` now uses an
   IcoSphere with Subdivisions 3 and Set Shade Smooth (checked at frame 1040).
3. **Calmer sea sparkle - changed in the scene already** (user: "Calmer sea sparkle", then "Set it halfway").
   `sea_material`, halfway between the old sea and the calmest test: roughness 0.06 -> 0.095, ripple noise detail
   8 -> 6, bump 0.25 -> 0.2 (switches GLACIAL_SEA_ROUGH / _DETAIL / _BUMP). A 3 s comparison clip of old / halfway /
   calmest (frames 400-489) was made to confirm it in motion.
4. **Floes overlapping - fixed in the scene already** (user's recording, 14 Dec 2026: the flat floes on the left ran
   into each other). `floes()` now places them biggest first and keeps one only if it stays clear of every other
   floe, the small berg and the fallen chunks' floating paths, allowing for both drifting (16 floes; closest pair
   1.8 m apart over the whole loop).
5. **Chunks 0 and 1 merging - fixed in the scene already.** Chunk 1 landed almost on chunk 0 and they floated off
   together for about 19 s (frames 615-1175). Chunk 1 now lands at y 60 (was 54) and each chunk floats away faster
   than the one before (`chunk_drift`). Checked with mesh overlap tests every 5 frames: nothing touches.

## Start11 Start menu for every theme (asked 15 Dec 2026; edge line, chamfer and 50% solid added the same day) - done in the engine
The WindowBlinds part of Setup-Theme.ps1 also sets Start11's Start menu (no new installer option). Values live in
HKCU\Software\Stardock\Start8\Start8.ini\Start8 (text values, found by changing them in Start11 and comparing):
- `AccentColour` = highlight colour = the theme's SKIN_SELECTION (colours are stored as R + G*256 + B*65536)
- `MenuEdge` = 1 and `MenuEdgeColour` = edge line in the theme's primary accent (GREEN)
- `MenuShape` = 1: chamfered corners (0 = rounded; Opposite chamfer, Leaf and Ticket not mapped yet)
- `MenuAlphaValue` = how solid the menu is, out of 255: 50% solid = 128 (Start11 showed 78 as "30%")
- `S11_UseWallpaperEffect` = 1: show the desktop wallpaper behind the menu
Start11_64.exe is restarted to load them; old values are saved to start11_menu.json in the setup backup folder; the
settings window must be closed first (while open, Start11 ignores new values): setup asks, closes it, applies, then reopens it;
answering No skips the step. engine/theme.py writes these into theme.json as "start11";
a theme can override any of them with START11 = dict(...). New themes (Shipwrecked, Flight, Aurora) get this
automatically - check the highlight and edge line look right in the menu.

## Dialog button text (15 Dec 2026) - done in the engine, all 7 skins rebuilt
Older Windows dialogs that ignore dark mode (e.g. "Folder Access Denied") stay white - WindowBlinds can't recolour that
panel - and asked for black text on our dark buttons. build_skin.py's build_button_text() adds a Button.VFonts colour
file (push buttons, states 0-6, in UI_TEXT) so their text is light. NOT fixed: buttons with the administrator shield
(e.g. "Continue") still draw dark text - system ButtonText is already light, so they use another route WindowBlinds
doesn't override. Possible later: test with a shield button in a test window, or ask Stardock.

## Theme Installer self-update (18 Dec 2026)
- Version lives in `installer/release.json` (now 1.1.0), with the GitHub repo checked for updates (`mdoggett76/theme-installer`).
- On start the packaged app shows a splash (logo, version, "Checking for updates…"). `installer/updater.py` asks GitHub for the
  latest release; if its tag is newer it downloads `ThemeInstaller-Setup.exe` (checked against GitHub's size and SHA-256),
  runs it with `/SILENT /UPDATE=1 /DIR=<install folder>` and closes. Setup's `[Run] ... Check: IsUpdate` reopens the app.
  Offline / no release / bad download: it says so on the splash and opens as normal. "Skip this update" during download.
- Not checked when run from the library as a script, or with `--no-update`. Test against a local fake release with
  `THEME_INSTALLER_UPDATE_URL`.
- To release: bump `version` in release.json, `python installer/make_package.py`, `python installer/publish_release.py "notes"`.
- Tested 18 Dec: fake 1.2.0 on a local server → download, Setup, app reopened, second check said up to date.

## Theme files downloaded on demand (18 Dec 2026)
- GitHub dropped single uploads from this PC after ~80 MB, and gh can't look up uploads.github.com here, so large files
  are published as 40 MB parts by `installer/publish_release.py` (Python upload; gh only for sign-in and releases).
- The Setup no longer carries the backdrop videos, sounds or Big Box startup videos: 86 MB instead of 1,162 MB.
  Each theme keeps only its BACKDROP_STILL (the still its app skins use, also the window preview).
- `make_package.py` cuts those files into parts in `build/installer/publish/theme-files/` (sounds as one fixed-date zip
  per theme, so unchanged files keep the same parts), lists them in `theme_files.json` in the app, and cuts the Setup
  into `publish/setup/` + `setup.json`.
- GitHub: release `theme-files` (prerelease) holds all theme-file parts; each app version's release holds its Setup
  parts and setup.json. The updater (`updater.py`) and the app (`assets.py`) download parts, check every part and the
  whole file by SHA-256, and only then move the file into place.
- Applying: DeskScapes downloads the backdrop, Sounds the sounds zip, LaunchBox the startup video; the item list shows
  "downloads N MB". A failed backdrop/sounds download drops that item; LaunchBox goes ahead without its video.
  Setup-Theme.ps1 skips those items with a message when the files aren't there.
- Tested 18 Dec on a local fake server: all 30 theme files for the 10 themes downloaded identical to the originals; a
  damaged part was refused; the updater rebuilt the 86 MB Setup from its 3 parts exactly.

## 28 Dec 2026: Retro Mania replaces LaunchBox / Big Box

- The LaunchBox item is gone from Setup-Theme.ps1, the app and the package (LaunchBox is no longer used). The
  `engine\launchbox_*.py`, `bigbox_*.py` and `startup_pause_theme.py` scripts were removed (copies in
  `backups\launchbox_scripts_20261228`),
  and Build-Theme no longer makes the Big Box startup video.
- New item **Retro Mania**: selects Retro Mania's built-in theme `tm-<slug>` by writing `theme.id` in its
  `library.db` (`engine\retromania_theme.py`). The library is found the way Retro Mania finds it; the item is offered
  only when that Retro Mania has the theme. An open Retro Mania is closed and restarted (it reads the theme at start).
- A new Theme Mania theme needs a matching `tm-<slug>` theme in Retro Mania (`ThemeManiaThemes.cs`).

## Chrome, Firefox, VS Code and Notepad++ themes (added 29 Dec 2026) - built, not yet tried in the real programs

- Builders: in `app\ThemeMania.Builder` (colours shared through `AppColours.cs`). Build steps `chrome`, `firefox`, `vscode`, `notepadpp`; outputs in `build\<theme>\chrome_theme`,
  `firefox`, `vscode`, `notepadpp`. Built for all fifteen themes; the theme creator builds them for user themes too.
- Setup parts `Chrome`, `Firefox`, `VSCode`, `NotepadPP`; the work is in `app\ThemeMania.Builder\Setup` (`engine\app_install.py` up to 3.0.1)
  (tests: `python -I engine/test_app_install.py`, against made-up folders).
- Chrome is by hand only (Chrome 137+ ignores `--load-extension`). Firefox uses userChrome.css + user.js, because
  release Firefox refuses unsigned themes. Notepad++'s `config.xml` is only changed while Notepad++ is closed.
- Pictures of every theme's four app themes: `build\_v2\app_themes\<theme>.png` (`engine\app_preview.py`).
- None of the four programs was installed on the build PC, so nothing has been seen in the real programs yet.
  First real try: check Firefox's tab strip and address bar colours, that VS Code lists the copied extension, and
  that Notepad++ picks the theme up in dark mode.
- To do in the app (`installer\theme_mania.py`): list the four new parts.

## Lock screen picture, screensaver, second screen (added 29 Dec 2026) - built and tested without applying

- Build steps `lockscreen` and `screensaver` (in `app\ThemeMania.Builder`); outputs
  `build\<theme>\lockscreen\lockscreen_2560x1440.jpg` + `lockscreen.json` and `build\<theme>\screensaver\screensaver.json`.
  The picture is the theme's `BACKDROP_STILL` (or `LOCKSCREEN_STILL` if a theme names one; a frame of the video when
  the still is smaller than 2560x1440, as for Flight). A 3840x2160 picture is only made from a user theme's own
  picture of that size: nothing is enlarged. Built for fourteen themes; Mountains has no backdrop yet and is skipped
  with a warning. The theme creator runs both steps for user themes (`theme_maker.STEPS`).
- The screensaver is one program, `shared\screensaver\ThemeMania.scr`, compiled from `ThemeMania.cs` beside it with
  the C# compiler that is part of Windows (`csc.exe`, .NET Framework 4). It plays the video through the Windows Media
  Player component and reads what to play from `screensaver.ini` beside itself. Test it only with `/w` (small
  windows for a few seconds); never start a `.scr` by double-click or `Start-Process`, which runs it full screen.
- Setup parts `LockScreen` and `Screensaver`, and the option `-Monitors all|primary` (DeskScapes and Screensaver).
  The choices and the screensaver's registry values are in `app\ThemeMania.Builder\Setup` (`engine\win_install.py` up to 3.0.1; tests:
  `python -I engine/test_win_install.py`, against a stand-in for Windows kept in a file). The lock screen picture is
  set by `engine\set_lockscreen.ps1` (WinRT `LockScreen.SetImageFileAsync`, per user, no administrator rights).
- Pictures and logs: `build\_v2\win_parts\`.
- Nothing was applied to the build PC. Still to see for real: the lock screen call actually setting the picture and
  replacing Spotlight; the screensaver full screen on two screens, started by Windows after the wait; and which
  DeskScapes number is which screen (`-Monitors primary`).
- To do in the app (`installer\theme_mania.py`): list the two new parts, and offer the Monitors choice.

## 30 Dec 2026: System Mania item

- New item **System Mania**: selects System Mania's built-in theme `tm-<slug>` by writing `"Theme"` in
  `%LOCALAPPDATA%\SystemManiaData\settings.json` (done in `Setup-Theme.ps1`, no Python needed). The copy that counts
  is the open one, else the installed one (`-SystemMania <exe>` names another); the item is offered only when that
  copy's `SystemMania.dll` has the theme. An open System Mania is closed and restarted (it reads the theme at start).
- System Mania's background service has the same process name (session 0, "Services"). It is never closed, and
  neither the script nor the app counts it as an open System Mania.
- A new Theme Mania theme needs a matching entry in System Mania (`Theme.cs`, `ManiaThemes`).

## 31 Dec 2026: version 2.1.1, Velopack replaces the Inno Setup installer

- The window shows the version in its bottom right corner ("V2.1.1"; `theme_mania.version_label`).
- The program is packed, installed and updated by **Velopack** (vpk 1.2.161 from `dotnet-tools.json`, the Python
  package `velopack` 1.2.161), as System Mania and Retro Mania are. `make_package.py` freezes and stages as before,
  then runs `vpk pack` (about 8 seconds). Pack id `ThemeManiaApp`: the program lives in
  `%LOCALAPPDATA%\ThemeManiaApp\current`. The id differs from the name because `%LOCALAPPDATA%\ThemeMania` is
  already the data folder (settings, screensaver settings) and Velopack owns and deletes its own folder.
- Velopack replaces the program folder at every update, so the **library** moved out of it (`installer\paths.py`):
  `%LOCALAPPDATA%\ThemeMania\library` for a new install, or the folder named in
  `%LOCALAPPDATA%\ThemeMania\location.json`. The program ships the library files beside the exe and copies them
  over the library when its version changes (`paths.sync_library`; a marker file lists what was shipped so files
  dropped from a later version are removed). Downloads, the user's themes and backups are never touched.
- The update check (`updater.py`) asks Velopack's `UpdateManager` with a `GithubSource`. Releases carry
  `releases.win.json`, the full package and a delta. `build\installer\Releases` must be kept between versions:
  the next delta is made against it.
- **Bridge.** Copies up to 2.1.0 only know the old way (setup.json + parts of an Inno Setup program, run with
  /SILENT /UPDATE=1 /DIR=). Every release therefore still carries `ThemeMania-Bridge.exe` in parts: it writes
  location.json naming the old folder as the library (nothing moves, so everything Windows uses from it keeps
  working), runs Velopack's Setup silently, removes the old program files, uninstall entry and Start menu group, and
  opens the new app. It can be dropped once no copies older than 2.1.1 are left.
- Uninstalling (Velopack's hook) removes the library, if this app filled it, and the Startup shortcut; the data
  folder stays.
- Testing notes: `THEME_MANIA_DATA` names another data folder, `THEME_MANIA_UPDATE_URL` a local release feed,
  `THEME_MANIA_TEST_EXIT=library` makes the exe fill its library, print where it is and leave. Test installs with
  Velopack's portable zip or `Setup.exe --silent --installto <folder>` and a package made with `--shortcuts None`.
  The Claude app's shell is NOT a safe sandbox for installs: files it creates inside existing AppData folders, Start
  menu shortcuts and deletions all reach the real profile.
- Sizes: Setup 179 MB (Velopack compresses less than Inno's lzma2/ultra64 did: 139 MB), full package 172 MB, a
  delta for a small change under 1 MB.

## 31 Dec 2026: version 2.2.0, the theme catalogue for the Mania suite (PR 1)

- `engine\catalogue.py` writes every theme's name and colours to `%LOCALAPPDATA%\Mania\themes.json`, and
  `suite.json` beside it holds the suite's theme and a register of the installed Mania programs. The format belongs
  to mania-common (`docs/suite-contract.md`): change that first, never from here.
- The app writes the catalogue when it starts and when a user theme is made or deleted (`installer\suite.py`);
  `Setup-Theme.ps1` writes it and sets the suite theme before the Retro Mania and System Mania parts.
- Tested on this PC before the merge: the app run from the branch wrote themes.json (15 themes) at start, and
  applying Mountains to Retro Mania and System Mania wrote suite.json with `"theme": "mountains"`.
- To run a branch's app beside the installed copy in the notification area: `build\_v2\pr1_test\run_pr_app.py`
  (its own tray window name and settings file). Tk windows only take real mouse clicks.

## 31 Dec 2026: version 2.3.0, shared AI settings and Ollama (PR 2)

- `installer\shared_ai.py` reads and writes `%LOCALAPPDATA%\Mania\ai.json`: the engine, models, keys and where Ollama
  is, shared with Retro Mania. The format belongs to mania-common (`docs/suite-contract.md`): change that first.
- `ai_engine.Settings` brings in what `settings.json` held, once, and goes back to it whenever the shared file can't be
  used. Counts of use and the app's own values stay in `settings.json`.
- When nothing answers on this PC and a Mania program has installed Ollama, Theme Mania starts it, and stops it on exit.
- Checked on Windows before the release: all test suites pass; the one test skipped here (starting Ollama, whose
  stand-in is a shell script) was done by hand with a stand-in exe: started with "serve", stopped again on exit.
  Not checked: a real Ollama installed by Retro Mania, and reading a key Retro Mania saved.

## Version 3.0.0, the program in C# and Avalonia (stage 3 of the suite plan)

- The program is `app\ThemeMania` (C#). It replaces theme_mania.py and the other window, tray, schedule, settings and
  update modules named in older notes above. The theme engine, theme creator, AI and lighting code stay in Python and
  run as a helper, `installer\engine_host.py` (packaged as `python\ThemeManiaEngine.exe`).
- The package has the program at its top, the helper in `python\` and the library in `library\`. The library is still
  copied to `%LOCALAPPDATA%\ThemeMania\library` (or where `location.json` says) when the version changes.
- Fixed: in 2.1.1 to 2.3.0 the installed theme creator worked in the program folder instead of the library, so themes
  made there did not show in the list and were lost at the next update. The program now tells the helper which library
  to use (`THEME_MANIA_LIBRARY`). Before updating from those versions, copy any `my-*` folder out of
  `%LOCALAPPDATA%\ThemeManiaApp\current\themes` and `...\current\build`.
- Checked in Wine, with the 2.3.0 theme files: the package check, the packaged helper, the start of the program, and an
  update of an older library that keeps user themes and downloads. Not checked there: applying a theme, finding the apps
  on a PC, lighting, and the update through GitHub.

## 31 Dec 2026: version 3.0.1, Retro Mania and System Mania leave the list

- Both programs now have their own setting to follow Theme Mania, so they are no longer items under "Apps on this PC"
  and no longer parts of `Setup-Theme.ps1` (`-RetroManiaLibrary` and `-SystemMania` are gone, and so is
  `engine\retromania_theme.py`). The older notes above about those two parts no longer apply. The old part names are
  still accepted in `-Only` and ignored, for settings saved by earlier versions.
- The setup still writes the catalogue and sets the suite's theme, which is what the two programs follow. It now does
  so whenever a run includes the window skin, the accent colours or the backdrop, not only with their two parts.
- The log under Apply is taller: the list keeps 70 pixels less of the window, and the log is never under 120 pixels.

## Stage 4 of the suite plan: the theme engine moves to C#, a part at a time

The C# parts are in `app\ThemeMania.Builder` (`ThemeManiaBuilder.exe`, packaged beside `ThemeMania.exe`, whose copy of
.NET it shares). `Build-Theme.ps1` and `Setup-Theme.ps1` run it, and the app uses its classes directly. A theme is defined by
`themes\<theme>\theme.jsonc` (`user_theme.json` for one the user made). The info step writes every colour to
`build\<theme>\palette.json`, which the Python that is left reads.

| Part | What moves | Status |
|---|---|---|
| 1 | Firefox, VS Code and Notepad++ themes, and the colour sums they share | Done 1 Jan 2027: every file the same as from Python, for all 15 themes and 60 made-up user themes |
| 2 | Windows Terminal, and putting in place the browser and editor themes, the lock screen picture and the screensaver | Done 1 Jan 2027: same results as the Python in 148 made-up set-ups, and the same Terminal settings for all 15 themes |
| 3 | The first parts with pictures: Steam, Edge, Chrome, Directory Opus, lock screen, screensaver | Done 1 Jan 2027: for all 15 themes and 5 made-up user themes, every text file and every pixel the same as from Python. The icon of the Edge and Chrome themes followed in part 4 |
| 4 | Artwork and Start emblems, window skin, cursor and icons | Done 1 Jan 2027, for all 15 themes and 5 made-up user themes. Every pixel of the artwork, the icons and the skin is the same as from Python, except in words (START, the cursor's question mark, the skin's loading panel), which another library draws, and a few pixels of the cursor's spinning ring. The skin was compared on a made-up template, as the real one is not in the repository |
| 5 | The theme definitions and the catalogue made from them, the theme creator, moving backdrops made from a picture, and previews | Done 1 Jan 2027. Definitions and catalogue: the same values for all 15 themes. Creator: the same colours from 1,500 random choices and 18 pictures, and three whole user themes of 863 files each, every one the same but for the order of names, the way numbers are written, and the video. Moving backdrops: at most 1 level in 255 in a few pixels. Previews: every pixel the same |

Blender backdrops, the sound scripts, the AI, the device lighting and downloads stay Python, so the package keeps its Python
helper (the AI, lighting and downloads followed later, see below). `Setup-Theme.ps1` needs no Python any more. From part 3 on, pictures
are written by another library (SkiaSharp, which the app's window already uses), so they are compared by their pixels.

The drawing tools in `ThemeMania.Builder\Drawing` work as Pillow's do (its licence is beside them), so that the artwork
stays the same to the pixel. A new Start emblem is now a method in `Art\Emblems.Newer.cs`, not an `emblem.py` in the
theme's folder. Two aids are gone: the moving .gif previews of the cursors and the comparison sheet of recoloured icons. With part 5 the command
lines of `theme_maker.py` and `motion.py` are gone too: `ThemeManiaBuilder call <library> <name> <arguments.json>` asks
anything the app can ask, and the motion options that only the command line had (wind, where shimmer and embers start) went
with them. A user theme made before part 5 has its video made once more at its next rebuild, and its old `theme.py`,
`backdrop.py` and `sounds.py` are no longer read.

Each part replaces its Python in the same change, so nothing is kept twice.

Version 3.1.0 (1 Jan 2027) is the first release with all five parts.

Version 3.2.0 (1 Jan 2027) adds the AI, device lights and downloads in C#, the suite's shared update check, and the
setting for when the screensaver starts.

Version 3.3.0 (2 Jan 2027) adds the AI Skills window: what the theme creator's AI is told comes from the suite's skills
library (`Mania.Common.Ai`, `docs/ai-skills.md` in mania-common), and users can add to it there.

## After stage 4: the AI, the device lights and downloads in C#

- Done 1 Jan 2027, not released yet. They are in `ThemeMania.Builder`: `Asking\` (the AI), `Lighting\` (SteelSeries and
  Logitech) and `Library\Downloads.cs`. The older notes above about `ai_engine.py`, `shared_ai.py`, `rgb_gamesense.py`,
  `rgb_logitech.py` and `engine_host.py` no longer apply; those files are in the repository's history.
- The program no longer starts a helper that stays running. `python\ThemeManiaEngine.exe` only runs the sound scripts.
- The AI's settings, encryption of keys, list of services and starting of Ollama are mania-common's (`Mania.Common.Ai`).
  Asking stays here, because a palette needs longer answers from Ollama, plainer requests when Claude refuses one, wide
  pictures, and a refused picture told apart from a misshapen request.
- G HUB's DLL is now loaded by the program itself. A crash inside that DLL would close Theme Mania.
- Compared with the Python on a stand-in server: 1,500 made-up AI requests (same requests, answers, messages and counts,
  but for `NaN`, which is not JSON and is no longer accepted), 3,000 picture sizes, and everything sent to both makers'
  lights for 303 sets of colours.
- Not checked: a real AI service, real SteelSeries and Logitech devices, and a download from GitHub.

## Version 3.4.0: one Settings window

- Every setting is in `SettingsWindow`, laid out as Retro Mania's: sections down the left (AI Engine, AI Skills, Schedule,
  Misc, Administration), Save and Cancel at the bottom, no title bar. Each section is a page of its own (`AiEnginePage`,
  `AiSkills`, `SchedulePage`, `MiscPage`, `AdministrationPage`). The Schedule, Updates and AI Skills windows are gone.
- Nothing is kept until Save, and Cancel or Escape leaves everything as it was. Two exceptions: an AI skill is kept as it is
  saved on its page, and the device lights change as the box is ticked, to be seen (Cancel puts them back).
- The theme creator opens the same window with the two AI sections alone.
- The main window has only Settings… at the top and the version at the bottom; the log has the room gained.
- The Ollama the Mania programs share is started with Theme Mania when it is the chosen AI, and looked after every 10 seconds
  (`AskAi.KeepOllama`). It stops when the last Mania program using it closes: see mania-common's `docs/suite-contract.md`.
- "Download and install" closes, updates and reopens the program by itself (mania-common's `ProgramUpdates`).
