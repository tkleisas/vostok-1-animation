# Vostok 1 — Launch, Orbit & Landing

An interactive WebGL visualization of **Yuri Gagarin's Vostok 1 mission**
(12 April 1961), rendered as one continuous shot: the 1961 Baikonur Site 1/5
launch complex, ignition and lift-off, the gravity turn with the sky darkening
to space, the two-petal shroud, the Korolev cross, core staging, the Block-E
burn, orbital insertion into the real 181 × 327 km orbit, then retrofire, the
delayed instrument-module separation, re-entry, the white parachute of the
descent module, Gagarin's ejection in his seat and descent under his own
orange canopies, and the two landings on the ploughed Saratov steppe near
Smelovka.

![Vostok 1: lift-off, Korolev cross, orbit and canopy descent](preview-mission.png)

## Running

It is a static site — no build step. Serve the directory with any web server:

```bash
python3 -m http.server 8000
# then open http://localhost:8000/launch.html
```

- `launch.html` — the full mission animation
- `index.html` — a model viewer for the Vostok 8K72K stack

## Controls

| Control | Action |
|---|---|
| `Space` / play button | play / pause |
| timeline slider | seek to any mission moment |
| `0.25×–2×` | playback rate (mission runs at ~67× real time) |
| `R` / restart | back to T−10 s |
| `C` / camera buttons | toggle auto camera / free look |
| `I` / chevron | collapse or expand the mission panel |
| `?t=0.62` | deep-link a normalized mission time (e.g. `&play=0` to freeze) |

Hover the timeline ticks for the published Moscow Time of each event. The
panel shows both the mission clock and the wall clock (MSK and UTC). On
narrow/portrait screens the panel starts collapsed to a compact clock and
phase bar, so the flight fills the screen; tap the chevron to open it.

![Mission panel collapsed in portrait](preview-mobile.png)

## The flight profile

The sequence is keyed to real event times, not hand-placed animations. The
event times below are the post-flight record used by RussianSpaceWeb, with
the launch at **09:06:59.7 MSK = 06:06:59.7 UTC**:

| Moscow time | T+ | Event |
|---|---|---|
| 09:06:59.7 | 0 | lift-off; “Poyekhali!” |
| 09:09:00 | 1 min 59 s | four strap-ons burn out and separate (Korolev cross) |
| 09:09:34 | 2 min 34 s | payload shroud splits into two petals |
| 09:11:56 | 4 min 56 s | Block-E ignition while Block A is still shutting down |
| 09:11:59 | 4 min 59 s | Block A core separation |
| 09:18:16 | 11 min 16 s | Block-E cutoff; 181 × 327 km orbit |
| 09:18:28 | 11 min 28 s | spacecraft separation from Block E |
| 10:25:00 | 78 min | TDU-1 retrofire (nominal 40 s, ~39 s actual) |
| 10:35:00 | 88 min | instrument module (PA) finally separates |
| 10:36:00 | 89 min | entry interface, ~120 km |
| 10:39:40 | 92 min 40 s | peak deceleration, ~8.5 g |
| 10:42:00 | 95 min | Gagarin ejects at 7 km |
| 10:44:00 | 97 min | descent module's main canopy at 2.5 km |
| 10:48:00 | 101 min | descent module lands |
| 10:53:00 | 106 min | Gagarin lands, ~1.5 km from the capsule |

The famous **108-minute** duration was the official record claim. The
post-flight report and later histories (RussianSpaceWeb, Siddiqi) give
**106 minutes**; the app uses the latter and labels the older figure in the
notes above. The orbit period is the 89.1 min in the FAI/NASA record.

The **delayed PA separation** is not a dramatisation: the TDU-1's leaking
valve made the engine shut down early, so the nominal separation command was
never issued and the spacecraft tumbled until the instrument module was
released about ten minutes later, over the Mediterranean. The app models the
tumble and late separation.

## What is simulated

- **Vehicle dynamics** — gravity turn, hot-staged Block-E ignition, the
  Korolev cross, a two-petal shroud jettison, core staging, retrograde TDU-1
  burn with the capsule tail-first, heat-shield-first re-entry, and Gagarin's
  ejection, seat release, twin-canopy descent and touchdown.
- **Telemetry** — live altitude, velocity, g-load, mass (with propellant
  burn and stage drops), range to pad, orbit period/inclination/perigee and
  apogee, and sky darkness. Values between the published anchors are
  interpolations for display.
- **Effects** — nozzle-anchored shader plumes with animated soft edges and
  mach diamonds, per-nozzle booster/vernier jets, a particle sheath for turbulent flame,
  staging flashes, re-entry plasma and trail, trench-deflected pad smoke with
  flickering flame light, LOX boil-off vapour before launch, and steppe dust.
  The four strap-ons pivot about their own centres and kick nose-outward into
  a readable symmetric cross.
- **Environment** — launch-day sky (12 April 1961 was cloudless, ~15 °C, light
  wind, with the sun ~47° up at 11:07 local), physically styled sky gradient
  and sun disc, outdoor image-based lighting generated from the sky, real-time
  sun shadows, NASA Blue Marble Earth with clouds, night lights and an
  atmosphere limb, and the correct 64.95° orbit inclination over Baikonur.
- **Launch complex** — Baikonur **Site 1/5 ("Gagarin's Start")**, rebuilt in
  Blender: riveted 40 × 40 m steel launch platform on the concrete block over
  the flame pit, with the splayed deflector and trench mouth; four
  counterweighted **tulip** support arms that peel outward at lift-off; two
  **service-truss gantry halves** with semi-circular platforms that swing
  back before ignition; two retracting cable/fuelling masts; apron with
  formwork, stains, expansion joints and a `1/5` stencil; rail line with
  flatcars, tank cars and a shunter; propellant spheres and piping, water
  tower, command bunker, workshop, concrete-panel fence, unlit floodlights
  (it was 11 a.m.), power poles, and hazy distant site context (MIK-style
  assembly hall, workshops, telemetry masts). All flat-colour primitive pad
  geometry has been replaced by the textured GLB from `tools/build_pad.py`.
- **Models** — the R-7/Vostok 8K72K stack and 3KA spacecraft (GLB), plus a
  rebuilt **SK-1 cosmonaut** (`tools/build_cosmonaut.py`) and a landing site
  reconstructed from Gagarin's own post-flight report: freshly ploughed soft
  field (furrows), a ravine with a stream, a hut with picket fence and bare
  April trees, lingering snow patches, dry steppe grass, dirt road to Engels
  and the distant Volga. The descent module lies charred on its side under a
  collapsed **white** canopy; Gagarin's **orange** main and reserve canopies
  deflate and drape onto the field beside him. The 1.5 km separation is
  compressed to 12 m for framing.

### The cosmonaut (SK-1)

`tools/build_cosmonaut.py` builds Gagarin at 1.58 m sole-to-crown (the museum
suit measures 158 × 50 × 38 cm; Gagarin was 1.57 m):

- bright orange Lavsan/nylon coverall with cloth folds and ribbed soft-joint
  bellows at the knees and elbows, thigh pockets, and a soft inflated
  silhouette;
- rigid white helmet with a curved, rounded-rectangle sliding visor, slim
  bolted metal frame, hinge bosses, padded neck collar and rubber neck curtain,
  and arched red **СССР** lettering above the visor;
- UV-mapped skin with separate eye whites, brown irises, pupils and eyebrows,
  a soft white flight cap, broadened cheeks and a subtle smile;
- grey/white parachute harness with buckles, soft back pack and risers,
  circular chest ventilator with coloured ports and twin hoses, pressure
  gauge, forearm mirror, leather flying gloves with metal wrist bearings and
  orange gauntlet cuffs, and tall black leather boots with straps and buckles;
- embedded fabric/leather normal maps and facial textures, plus an articulated
  rig for seated ejection poses, head movement and breathing, and an ejection
  seat and drogue for the first part of the descent.

### The descent

![Gagarin under his canopies and the final tableau on the ploughed field](preview-landing.png)

The descent module comes down under a white canopy (Gagarin saw “a white
parachute and next to it a black, charred ball”), collapses its canopy beside
the capsule and rolls onto its side. Gagarin ejects at ~7 km in the seat,
which falls away at ~4 km; his orange PS-6415 main canopy opens almost
immediately and the reserve canopy also deploys lower down, so he lands under
two canopies on the ploughed field beside a ravine, hut and the Volga. Every
suspension line shares its attachment point with the scalloped gore seam in
the canopy mesh. At touchdown both canopies deflate into wrinkled fabric
heaps, the camera holds the SK-1 close-up during the final descent, and then
frames Gagarin in the foreground with the charred SA behind him. Soft contact
shadows ground both.

### The 8K72K model

![8K72K stack](preview.png)

The stack is generated from `tools/build_vostok.py` at true scale (metres):

- 38.36 m overall, 10.3 m span over the fins;
- Block A core 28.0 m × 2.95 m with an RD-108 (four chambers + four
  verniers) and the open interstage truss;
- four strap-ons 19.8 m × 2.68 m with RD-107 engines, verniers, fins,
  raceways and tank seams;
- Block E third stage with the RD-0109 nozzle visible through the truss;
- a two-petal, 2.7 m payload shroud that clears the whole spacecraft;
- the 3KA spacecraft as a separate **SA** (2.30 m sphere, heat shield,
  hatch, Vzor window, portholes, antennas) and **PA** (2.25 m instrument
  module with TDU-1, 16 cold-gas thrusters, tanks and radiator shutters),
  giving the correct 4.55 m / 4.73 t spacecraft;
- painted markings around the whole stack: vertical **CCCP** on the core,
  shroud and strap-ons, **ВОСТОК** on the core, large red stars on the core,
  shroud and boosters, and the hammer-and-sickle emblem on both the core and
  the shroud. The letters are geometry; the stars and emblem are small alpha
  decals wrapped onto curved sheets (`tools/star_source.png`,
  `tools/emblem_source.png`) so they follow the tank instead of standing off
  it. There is no 4K atlas.

The viewer's staging slider separates the strap-ons, fins, shroud petals,
core/truss, Block E and spacecraft; the capsule and PA are preserved as a
group so the model remains inspectable.

## The short film (4:12)

A 252-second (4:12 — a nod to 12 April) Blender short film, pre-rendered in
EEVEE with its own cut-ins inside Gagarin's Vostok cabin and encoded to
**`vostok-1-film.mp4`** (1280×720, 24 fps, H.264 + stereo AAC). The 21 shots
follow the whole mission: Site 1/5 and Gagarin at the pad while the service
gantries are still closed, retraction of the gantries, ignition, lift-off
with dense billowing pad smoke and the sky deepening from blue to black (the
engine plumes narrow at each nozzle and expand down-range), the Korolev cross,
shroud petals, core separation, the spacecraft drifting after Block E, four
cabin-window cut-ins of Yuri looking out at Earth, retrofire, re-entry plasma,
ejection and descent under the orange canopies, the Smelovka tableau, and a
sunrise over the limb behind the end titles. The soundtrack — engine rumble,
wind, telemetry beeps and a synthesised score — is built directly in Python.

The film is regenerated from the same assets as the web app:

```bash
python3 tools/gen_film_textures.py                                       # film sprite/sky textures
blender --background --factory-startup --python tools/build_film.py -- --stills "26,157"  # quick stills
blender --background --factory-startup --python tools/build_film.py -- --frames 0 3024 --outdir /tmp/opencode/film/frames
python3 tools/encode_film.py --frames /tmp/opencode/film/frames --out vostok-1-film.mp4
```

For the full 3024-frame render (12 fps, frame-doubled to 24 fps in the encode)
`tools/build_film.py` accepts `--frames A B` ranges, so the work can be split
across parallel Blender processes. `tools/encode_film.py` synthesises the
score, draws the Cyrillic title cards with ffmpeg `drawtext`, and writes the
final MP4. The film reuses `assets/vostok-1.glb`, `assets/baikonur-pad.glb`
and `assets/gagarin.glb` (the interior copy seats Yuri in the chair, slides
the curved visor open and closed, and adds subtle head and breathing motion),
plus the
generated textures in `assets/textures/film/`. The cabin seen in the film is
a closed 360° cylindrical shell with a round porthole cut-out, so no starfield
leaks through the back wall.

## Project layout

```
index.html / main.js          model viewer
launch.html / launch.js       mission animation (simulation, environment, cameras)
assets/vostok-1.glb           R-7/Vostok 8K72K + 3KA (from tools/build_vostok.py)
assets/baikonur-pad.glb       Site 1/5 launch complex + site context (tools/build_pad.py)
assets/gagarin.glb            SK-1 cosmonaut (tools/build_cosmonaut.py)
assets/textures/earth/        NASA Blue Marble Earth
assets/textures/pad/          generated concrete/steel/white/hazard/asphalt PBR maps
assets/textures/steppe/       generated steppe, soil and snow maps
assets/textures/suit/         generated fabric and leather normal maps
assets/textures/film/         generated film sprites (stars, smoke, glow, canopies)
vendor/                       three.js + addons (no npm required)
tools/gen_textures.py         regenerates all procedural PBR textures (system Python)
tools/build_pad.py            Blender generator for the launch complex GLB
tools/build_cosmonaut.py      Blender generator for the SK-1 cosmonaut GLB
tools/build_vostok.py         Blender generator for the rocket + 3KA GLB
tools/gen_film_textures.py    procedural sprite/sky textures for the short film
tools/build_film.py           Blender short-film scene + 21-shot renderer (4:12)
tools/encode_film.py          ffmpeg encoder, Cyrillic titles and synthesiser
vostok-1-film.mp4             finished 4:12 short film (1280x720, 24 fps)
preview.png                   the 8K72K model
preview-mission.png           four key moments of the flight
preview-landing.png           descent under canopies and the final tableau
```

## Rebuilding the models

Everything is regenerable from scripts (Blender 5.2 + MPFB extension for the
cosmonaut; system Python with NumPy/Pillow for textures):

```bash
python3 tools/gen_textures.py                                            # PBR textures
blender --background --factory-startup --python tools/build_vostok.py     # rocket + 3KA
blender --background --factory-startup --python tools/build_pad.py        # Site 1/5 pad
blender --background --factory-startup --python tools/build_cosmonaut.py  # gagarin.glb
```

`tools/build_vostok.py` writes `assets/vostok-source.blend` and
`assets/vostok-1.glb`. `tools/build_pad.py` writes `assets/baikonur-pad.glb`
with named hinge nodes (`Gantry_L/R`, `Tulip_0..3`, `Mast_L/R`) that
`launch.js` animates. `tools/build_cosmonaut.py` writes `assets/gagarin.glb`
(1.58 m, ~46k triangles, embedded normal maps and facial textures). The old
4K paint atlas has been retired: the livery is geometry plus two small curved
decals (star and hammer-and-sickle), so the markings stay flush and crisp at
any distance.

## Credits

- [three.js](https://threejs.org) (MIT) — rendering.
- NASA Blue Marble Earth imagery (public domain) — see
  `assets/textures/earth/SOURCES.md`.
- [MPFB — MakeHuman Plugin for Blender](http://www.makehumancommunity.org/) —
  cosmonaut base mesh, CC0 eye/eyebrow assets and facial colour maps.
- Flight profile and spacecraft data:
  [RussianSpaceWeb — Vostok 1](https://www.russianspaceweb.com/vostok1.html),
  [launch](https://www.russianspaceweb.com/vostok1_launch.html),
  [landing](https://www.russianspaceweb.com/vostok1_landing.html) and
  [the 8K72K](https://www.russianspaceweb.com/vostok_lv.html);
  [Vostok spacecraft](https://en.wikipedia.org/wiki/Vostok_%28spacecraft%29);
  [Vostok 1](https://en.wikipedia.org/wiki/Vostok_1);
  [Gunter's Space Page — Vostok-3K](https://space.skyrocket.de/doc_sdat/vostok-3k.htm).
- Pad and mission research:
  [RussianSpaceWeb — Gagarin's pad (Site 1)](https://www.russianspaceweb.com/baikonur_r7_1.html);
  [Wikipedia — Gagarin's Start](https://en.wikipedia.org/wiki/Gagarin%27s_Start);
  NASA Technical Memorandum 75109, *Baykonur* (R-7 launch system, tulip
  trusses and service trusses);
  [Gagarin's 13 April 1961 post-flight report](https://digitalarchive.umd.edu/document/top-secret-report-major-yuri-gagarin);
  [ESA — The flight of Vostok 1](https://www.esa.int/articles/about-us/who-we-are/history/the-flight-of-vostok-1);
  12 April 1961 Baikonur weather/sun-position reconstructions.
- SK-1 suit research:
  [Smithsonian NASM — Gagarin's space suit](https://robustdesignconcepts.com/files/spaceshipone/www.nasm.si.edu/exhibitions/gal114/SpaceRace/sec300/sec350.htm);
  [SK-1 spacesuit](https://en.wikipedia.org/wiki/SK-1_spacesuit);
  [RR Auction — SK-1 assembly description](https://www.rrauction.com/auctions/lot-detail/345694606349617-cosmonaut-sk-1-vostok-suit-assembly-prototype-or-display/);
  [Science Museum — SK-1, white helmet with red CCCP](https://blog.sciencemuseum.org.uk/helen-sharmans-spacesuit/);
  [Moscow Museum of Cosmonautics — SK-1](https://ar.culture.ru/ru/subject/skafandr-sk-1).
- Livery reference: the full-scale 8K72K at VDNKh, Moscow
  ([Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Vostok_8K72K_in_VDNKh_(1).jpg),
  CC BY-SA 4.0).
- Hammer-and-sickle source: public-domain SVG/PNG from Wikimedia Commons,
  kept as `tools/emblem_source.png`.
- All pad/steppe/suit PBR textures are procedurally generated by
  `tools/gen_textures.py`.
