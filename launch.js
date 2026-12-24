/*
 * Vostok 1 - launch sequence and orbit.
 *
 * One continuous shot: Baikonur pad -> ignition -> ascent with the sky
 * darkening -> booster staging -> fairing separation -> orbital insertion,
 * after which the camera pulls back and the 3KA capsule orbits the Earth.
 *
 * Scale note: the Earth sphere's radius animates 6000 -> 5455. While it is
 * huge the surface reads as a flat steppe and the rocket is 1:1; as it
 * shrinks the same geometry becomes a globe with the capsule in low orbit.
 * The launch site stays pinned to y=0 throughout, so there is no jump at
 * the hand-over.
 *
 * Earth imagery: NASA Blue Marble (public domain) - see
 * assets/textures/earth/SOURCES.md
 */
import * as THREE from 'three';
import { OrbitControls } from './vendor/controls/OrbitControls.js';
import { GLTFLoader } from './vendor/loaders/GLTFLoader.js';

const GLB = './assets/vostok-1.glb';
const TEX = './assets/textures/earth/';

/* ==================================================================== *
 *  mission timeline
 * ==================================================================== */
/* The clock runs a little past the 106-minute landing so the capsule
   and Gagarin can settle on the steppe before the playback ends. */
const MISSION_END = 106 * 60 + 40;   // 10:53:40 MSK, just after Gagarin is down
/* the orbit actually flown: an overburn of the Block A core put Vostok 1
   into 181 x 327 km, higher than the planned 175 x 302 km.  The period is
   the 89.1 min in the FAI/NASA record, not the rounded 90 min often quoted. */
const ORBIT_PERIOD = 89.1 * 60;
const T_IGNITE = 0.055, T_LIFT = 0.115;
const DURATION = 95;                          // s of real playback for the whole mission
const T_REVEAL_A = 0.200, T_REVEAL_B = 0.560;

/* Ascent events on the real Vostok 1 clock (launch 09:06:59.7 MSK):
   the four strap-ons drop at T+119 s, the shroud at T+154 s, Block A at
   T+299 s, Block E cuts off at T+676 s and the spacecraft separates at
   09:18:28 MSK - T+688 s. */
const EV_BOOST_SEP = 119, EV_FAIR_SEP = 154, EV_CORE_SEP = 299;
const EV_ORBIT = 676, EV_SPACECRAFT_SEP = 688;
/* Descent, following the post-flight report and RussianSpaceWeb:
   TDU-1 retrofire 10:25:00 (78 min), PA/instrument module finally
   separates 10:35:00 (88 min), entry interface ~10:36, peak heating
   ~10:39-40, Gagarin ejects at 7 km at 10:42:00 (95 min), the descent
   module's main canopy opens at 2.5 km, the capsule lands 10:48:00
   (101 min) and Gagarin lands 10:53:00 (106 min) - not the old
   108-minute figure, which was a record claim. */
const EV_RETRO = 4680, EV_RETRO_END = 4719;
const EV_PA_SEP = 5280, EV_ENTRY = 5340;
const EV_PLASMA_PK = 5560, EV_EJECT = 5700, EV_GAG_CHUTE = 5720;
const EV_CHUTE = 5820, EV_TOUCH = 6060, EV_GAG_TOUCH = 6360;

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const sstep = (e0, e1, x) => { const t = clamp((x - e0) / (e1 - e0)); return t * t * (3 - 2 * t); };
const lerp = (a, b, t) => a + (b - a) * t;

/* readouts, keyed on normalised t */
function keyframe(t, pts) {
  if (t <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++) {
    if (t <= pts[i][0]) {
      const [t0, v0] = pts[i - 1], [t1, v1] = pts[i];
      return lerp(v0, v1, sstep(t0, t1, t));
    }
  }
  return pts[pts.length - 1][1];
}
/* --- readouts ----------------------------------------------------------- *
 * Keyed on the MISSION clock through tAtMission, defined after the T_*
 * anchors below, so the numbers can never drift away from the events.
 * The anchors follow the published record: ~1.65 km/s at ~47 km when the
 * strap-ons drop at T+119 s, the shroud off near 70 km, the core finishing
 * at ~5.4 km / ~145 km (Gerchik cites 5.5 km/s) and the Block-E topping
 * out at 7.84 km/s around 186 km, injecting into the 181 x 327 km orbit
 * TASS announced. Values BETWEEN the anchors are interpolations for
 * display, not telemetry. The tables are built further down, after the
 * T_* anchors exist. */

/* --- mass -------------------------------------------------------------- *
 * Two separate effects, which is why the curve is never smooth:
 *   - propellant burning off continuously, and
 *   - whole stages vanishing INSTANTLY when jettisoned.
 * Component masses are balanced so what remains after the Block-E lets go
 * is the 4.725 t Vostok spacecraft: 286.9 t liftoff = 158.36 t strap-on
 * propellant + 14.84 t strap-on structure + 93.60 t core propellant +
 * 6.80 t core structure + 0.80 t shroud + 6.335 t Block-E propellant +
 * 1.44 t Block-E structure + 4.725 t spacecraft.
 * -------------------------------------------------------------------- */
/* Stage masses from the 8K72K record: strap-ons 4 x 43.3 t (3.71 t dry),
   core 100.4 t (6.8 t dry), Block E 7.775 t (1.44 t dry), shroud 0.8 t,
   spacecraft 4.725 t.  The sum is 286.9 t; the round 287 t figure is the
   usual quoted launch mass. */
const M0 = 286.9;
const M_BO_PROP = 158.36, M_BO_DRY = 14.84;   // 4 x RD-107 strap-ons
const M_CO_PROP = 93.60,  M_CO_DRY = 6.80;    // RD-108 core
const M_3E_PROP = 6.335,  M_3E_DRY = 1.44;    // Block-E
const M_FAIR = 0.80;                          // payload shroud
function massTonnes(sec) {
  let m = M0;
  m -= M_BO_PROP * clamp(sec / 118);
  m -= M_CO_PROP * clamp(sec / 299);
  if (sec >= 301) m -= M_3E_PROP * clamp((sec - 301) / 375);
  if (sec >= EV_FAIR_SEP) m -= M_FAIR;           // step down
  if (sec >= EV_BOOST_SEP) m -= M_BO_DRY;        // step down
  if (sec >= EV_CORE_SEP) m -= M_CO_DRY;         // step down
  if (sec >= EV_SPACECRAFT_SEP) m -= M_3E_DRY;   // step down
  return m;
}

const missionTime = (t) => keyframe(t, [[0, -10], [0.055, -2], [0.115, 0], [0.200, EV_BOOST_SEP],
                                       [0.250, EV_FAIR_SEP], [0.400, EV_CORE_SEP],
                                       [0.560, EV_ORBIT], [0.585, EV_SPACECRAFT_SEP],
                                       [1, MISSION_END]]);

/* Invert the clock so the staging instants and the readout can never drift
   apart: every event is placed by its real mission time, not by hand. */
function tAtMission(sec) {
  let lo = 0, hi = 1;
  for (let i = 0; i < 48; i++) {
    const mid = (lo + hi) / 2;
    if (missionTime(mid) < sec) lo = mid; else hi = mid;
  }
  return (lo + hi) / 2;
}
const T_BOOST_SEP = tAtMission(EV_BOOST_SEP);
const T_FAIR_SEP = tAtMission(EV_FAIR_SEP);
const T_CORE_SEP = tAtMission(EV_CORE_SEP);
const T_ORBIT = tAtMission(EV_ORBIT);
const T_SEP = tAtMission(EV_SPACECRAFT_SEP);
/* The Block-E's RD-0109 was hot-staged: it fired at ~T+296 s, through the
   open interstage truss, just before the core burned out and let go. */
const T_BLE_IGN = tAtMission(296);
const T_MAXQ = tAtMission(62);          // max-Q near T+62 s, ~13 km
const T_RETRO = tAtMission(EV_RETRO);
const T_RETRO_END = tAtMission(EV_RETRO_END);
const T_PA_SEP = tAtMission(EV_PA_SEP);
const T_ENTRY = tAtMission(EV_ENTRY);
const T_EJECT = tAtMission(EV_EJECT);
const T_GAG_CHUTE = tAtMission(EV_GAG_CHUTE);
const T_CHUTE = tAtMission(EV_CHUTE);
const T_TOUCH = tAtMission(EV_TOUCH);
const T_GAG_TOUCH = tAtMission(EV_GAG_TOUCH);

/* --- readouts ----------------------------------------------------------- *
 * Keyed on the MISSION clock through tAtMission so the numbers can never
 * drift away from the events. The anchors follow the published record:
 * ~1.65 km/s at ~47 km when the strap-ons drop at T+119 s, the shroud off
 * near 70 km, the core finishing at ~5.4 km/s / ~145 km (Gerchik cites
 * 5.5 km/s) and the Block-E topping out at 7.84 km/s around 186 km,
 * injecting into the 181 x 327 km orbit TASS announced. Values BETWEEN the
 * anchors are interpolations for display, not telemetry. */
const ALT_KM = [
  [T_LIFT, 0], [tAtMission(10), 0.3], [tAtMission(20), 1.4], [tAtMission(30), 3],
  [tAtMission(40), 5.5], [tAtMission(62), 13], [tAtMission(85), 26],
  [tAtMission(100), 36], [T_BOOST_SEP, 47], [T_FAIR_SEP, 68],
  [tAtMission(200), 95], [tAtMission(250), 122], [T_CORE_SEP, 145],
  [tAtMission(400), 168], [tAtMission(500), 186], [T_ORBIT, 186],
  /* 181 x 327 km: apogee half a period after insertion (T+3364 s), then
     the TDU-1 burn at T+4680 s drops the perigee into the atmosphere.
     The PA finally separates at 10:35, entry interface follows at 10:36,
     and the capsule decelerates from ~60 km to ejection at 7 km. */
  [tAtMission(3364), 327], [T_RETRO, 252], [T_RETRO_END, 250],
  [T_PA_SEP, 150], [T_ENTRY, 120], [tAtMission(5480), 62],
  [tAtMission(5560), 30], [T_EJECT, 7], [T_CHUTE, 2.5],
  [tAtMission(5980), 0.8], [T_TOUCH, 0], [1, 0],
];
const VEL_MS = [
  [T_LIFT, 0], [tAtMission(10), 60], [tAtMission(20), 140], [tAtMission(30), 240],
  [tAtMission(40), 360], [tAtMission(62), 650], [tAtMission(85), 1050],
  [tAtMission(100), 1350], [T_BOOST_SEP, 1650], [T_FAIR_SEP, 2400],
  [tAtMission(200), 3200], [tAtMission(250), 4300], [T_CORE_SEP, 5400],
  [tAtMission(400), 6300], [tAtMission(500), 6900], [T_ORBIT, 7840],
  /* the TDU-1 shaves off ~150 m/s; the atmosphere does the rest, taking the
     capsule subsonic by ~10 km and down to ~30 m/s under the main canopy */
  [T_RETRO, 7680], [T_RETRO_END, 7530], [T_PA_SEP, 7520], [T_ENTRY, 7480],
  [tAtMission(5480), 6100], [tAtMission(5560), 3200], [T_EJECT, 180],
  [T_CHUTE, 30], [tAtMission(5980), 8], [T_TOUCH, 5], [1, 0],
];
/* Proper acceleration - what the crew feels: ~0.6 g off the pad, ~2.7 g
   by T+60 s, peaking ~4.5 g at strap-on burnout, sagging when the
   boosters let go, climbing to ~3.1 g at core cutoff,
   then the long low-thrust Block-E burn below 1 g until cutoff. After the
   orbital free-fall the retro burn nudges ~0.3 g, then the re-entry
   builds to the ~8 g Gagarin reported, easing through the parachute
   opening shock to 1 g under the canopy. */
const ACC_G = [
  [T_LIFT, 0], [tAtMission(5), 0.60], [tAtMission(30), 1.50], [tAtMission(62), 2.70],
  [tAtMission(95), 3.70], [T_BOOST_SEP - 0.004, 4.50], [T_BOOST_SEP + 0.004, 0.90],
  [tAtMission(160), 1.50], [tAtMission(220), 2.20], [tAtMission(270), 2.80],
  [T_CORE_SEP - 0.004, 3.10], [T_CORE_SEP + 0.004, 0.45],
  [tAtMission(450), 0.60], [T_ORBIT - 0.004, 0.75], [T_ORBIT + 0.004, 0.02],
  [T_RETRO - 0.002, 0], [T_RETRO + 0.002, 0.30], [T_RETRO_END - 0.002, 0.30],
  [T_RETRO_END + 0.002, 0], [T_PA_SEP, 0.10],
  [tAtMission(5480), 3.20], [tAtMission(5560), 8.50], [tAtMission(5620), 4.00],
  [T_EJECT, 1.00], [T_CHUTE - 0.002, 1.0], [T_CHUTE + 0.002, 3.5],
  [tAtMission(5900), 1.0], [1, 1],
];

/* [normalised timeline position, label, real mission second] */
const PHASES = [
  [0.000, 'T-00:10  pre-launch', -10],
  [T_IGNITE, 'ignition  -  32 chambers', -2],
  [T_LIFT, 'lift-off  -  "Poyekhali!"', 0],
  [T_MAXQ, 'max dynamic pressure', 62],
  [T_BOOST_SEP, 'strap-on separation  -  Korolev cross', 119],
  [T_FAIR_SEP, 'payload shroud jettison', 154],
  [T_BLE_IGN, 'Block-E ignition  -  hot staging', 296],
  [T_CORE_SEP, 'core separation  -  Block-E burn', 299],
  [T_ORBIT, 'orbital insertion  -  181 x 327 km', 676],
  [T_SEP, 'Vostok 1 in orbit', 688],
  [T_RETRO, 'retrofire  -  TDU-1 burn', 4680],
  [T_PA_SEP, 'instrument module separation', 5280],
  [T_ENTRY, 'entry interface  -  120 km', 5340],
  [tAtMission(EV_PLASMA_PK), 'peak heating  -  8.5 g', 5560],
  [T_EJECT, 'Gagarin ejects  -  7 km', 5700],
  [T_CHUTE, 'capsule parachute  -  2.5 km', 5820],
  [T_TOUCH, 'capsule touchdown  -  10:48', 6060],
  [T_GAG_TOUCH, 'Gagarin touchdown  -  Saratov', 6360],
];
/* --- world altitude ---------------------------------------------------- *
 * The climb is staged in VEHICLE-scale units so the pad visibly falls away:
 * ~1.2 vehicle lengths by max-Q, ~4 by strap-on separation (T+119 s) and
 * ~5.5 by fairing separation, easing off as the trajectory flattens. The
 * table is LINEAR in mission seconds - smoothstep easing stalls the motion
 * at every knot and the climb read as slow pulsing hops. The reveal below
 * then anchors the surface so the capsule still ends exactly ORBIT_ALT
 * above the globe whatever this curve reaches.
 * ---------------------------------------------------------------------- */
const ORBIT_ALT = 150;                                   // capsule altitude, scene units
/* linear-in-mission-seconds interpolation for the climb table */
function worldAltMs(sec) {
  const pts = WA_M;
  if (sec <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++) {
    if (sec <= pts[i][0]) {
      const [s0, v0] = pts[i - 1], [s1, v1] = pts[i];
      return lerp(v0, v1, (sec - s0) / (s1 - s0));
    }
  }
  return pts[pts.length - 1][1];
}
const WA_M = [[0, 0], [8, 3], [16, 12], [24, 26], [32, 42], [45, 62], [60, 85],
              [80, 115], [100, 140], [EV_BOOST_SEP, 145], [EV_FAIR_SEP, 185],
              [220, 232], [EV_CORE_SEP, 270], [450, 295], [EV_ORBIT, 310]];
const worldAlt = (t) => (t <= T_LIFT ? 0 : worldAltMs(missionTime(t)));
/* Earth radius: huge while the "ground" reads flat, then shrinks to a globe.
   The final radius is fixed by ORBIT_ALT so the capsule sits at its true
   low-orbit ratio: ~175 km (the orbit's perigee, where insertion happened)
   on a 6 371 km planet = 0.0275 radii. Picking the radius rather than moving
   the capsule keeps the ascent monotonic, so the vehicle never appears to
   sink back towards the surface: across the reveal the apparent
   altitude/radius ratio only rises. */
const EARTH_R = ORBIT_ALT / 0.0275;                      // 5455
/* The capsule is drawn far larger than life so it stays visible - but it was
   ~2% of the Earth's radius, which read as a beach ball parked on the surface
   rather than a spacecraft in low orbit. Keep the same exaggeration as the
   launch scene (it has to match the pad scale) but cut it hard: the vehicle is
   now a small object just above the limb and the planet dominates. */
const ORBIT_CAP_SCALE = 46;   // ~30 px on screen: a small craft over a vast planet
const earthRadius = (t) => lerp(6000, EARTH_R, sstep(T_REVEAL_A, T_REVEAL_B, t));
/* Above roughly 30 km the vehicle is out of the dense air and the sky starts
   to go black. Keyed to real ALTITUDE, not the timeline parameter, so it stays
   correct no matter how the climb curve is retimed. */
const skyDark = (t) => sstep(12, 80, keyframe(t, ALT_KM));
/* --- gravity turn ------------------------------------------------------ *
 * The R-7 pitches over early and hard: ~20 deg from vertical by T+40 s,
 * ~63 deg at strap-on separation, ~72 when the shroud goes, and by core
 * cutoff (T+299 s) it is flying nearly parallel to the horizon - Gagarin
 * noted the trajectory "levelled out almost parallel to the horizon" by
 * the end of the second-stage burn, then even dipped slightly. The Block-E
 * therefore burns almost level, trading altitude for the final 2.4 km/s.
 * -------------------------------------------------------------------- */
const PITCH_DEG = [
  [0, 0], [tAtMission(20), 6], [tAtMission(40), 20], [tAtMission(60), 33],
  [tAtMission(85), 48], [T_BOOST_SEP, 63], [T_FAIR_SEP, 72], [tAtMission(200), 80],
  [T_CORE_SEP, 88], [tAtMission(400), 89], [T_ORBIT, 89.5], [1, 89.5],
];
const pitchAt = (t) => keyframe(t, PITCH_DEG) * Math.PI / 180;
/* metres per scene unit on the globe scale (ORBIT_ALT spans 175 km) */
const M_PER_UNIT = 175000 / ORBIT_ALT;

/* Downrange angle in radians of orbital arc, integrated from the HORIZONTAL
   component of the speed. The old version advanced at a constant rate from
   the pad, and later revisions flew too shallow a pitch; with the profile
   above the integration lands ~0.48 rad downrange at insertion - about
   3 000 km, matching the ~10-minute ground track over central Russia. */
const DOWN = (() => {
  const N = 900, tab = [0];
  let a = 0, prev = 0;
  for (let i = 1; i <= N; i++) {
    const t = (i / N) * T_SEP;
    const h0 = keyframe(prev, VEL_MS) * Math.sin(pitchAt(prev));
    const h1 = keyframe(t, VEL_MS) * Math.sin(pitchAt(t));
    /* integrate over MISSION seconds, not the 95 s playback timeline */
    a += 0.5 * (h0 + h1) * (missionTime(t) - missionTime(prev)) / M_PER_UNIT / EARTH_R;
    tab.push(a);
    prev = t;
  }
  return { N, tab, at: a };
})();
const downAngle = (t) => {
  if (t <= T_SEP) {
    const x = clamp(t / T_SEP) * DOWN.N;
    const i = Math.min(DOWN.N - 1, Math.floor(x));
    return lerp(DOWN.tab[i], DOWN.tab[i + 1], x - i);
  }
  return DOWN.at + ((missionTime(t) - EV_SPACECRAFT_SEP) / ORBIT_PERIOD) * Math.PI * 2;
};
const orbitAngle = downAngle;
/* downrange in real kilometres, for the range readout */
/* slant range to the pad at the moment of retrofire (great-circle arc of
   the ground track): after the burn the readout converges from here to the
   landing site's real ~1,400 km */
const RANGE_AT_RETRO = (() => {
  const w = ((downAngle(T_RETRO) % (Math.PI * 2)) + Math.PI * 2) % (Math.PI * 2);
  return Math.hypot(keyframe(T_RETRO, ALT_KM),
                    Math.min(w, Math.PI * 2 - w) * EARTH_R * M_PER_UNIT / 1000);
})();
/* Mission seconds per second of wall clock. Reported globally rather than
   sampled locally, because the keyframe easing has zero slope at each
   breakpoint and a local difference reads 0 there. */
const timeCompression = () => (MISSION_END * RATE) / DURATION;
/* Real sidereal-ish rate. This used to be exaggerated 2.5x "for legibility",
   which silently decoupled the ground track from the orbital geometry - the
   capsule sat at one latitude while the texture beneath it showed another. */
const earthSpin = (t) => (missionTime(t) / 3600) * (15 * Math.PI / 180);

/* --- descent path ------------------------------------------------------- *
 * From retrofire on, the capsule's world position blends from the orbital
 * pose into a scripted descent that ends on the steppe. Everything is
 * deterministic in t (seeks land on the right frame): the descent starts
 * where the orbital pose puts the capsule at retrofire, then travels a
 * fixed distance along the flight direction while the world-space height
 * runs down the LAND_ALT table. Heights are scene units above the steppe
 * plane (y = -BLOCK_H), mirroring the ascent's worldAlt mechanism.
 * ---------------------------------------------------------------------- */
const LAND_ALT = [
  [T_RETRO, 150], [T_PA_SEP, 150], [T_ENTRY, 120], [tAtMission(5480), 62],
  [tAtMission(5560), 30], [T_EJECT, 7], [T_CHUTE, 2.5],
  [tAtMission(5980), 0.8], [T_TOUCH, 0], [1, 0],
];
function landAlt(t) {
  if (t <= LAND_ALT[0][0]) return LAND_ALT[0][1];
  for (let i = 1; i < LAND_ALT.length; i++) {
    if (t <= LAND_ALT[i][0]) {
      const [t0, v0] = LAND_ALT[i - 1], [t1, v1] = LAND_ALT[i];
      return lerp(v0, v1, (t - t0) / (t1 - t0));       // linear, like WA_M
    }
  }
  return 0;
}
/* the capsule's pure orbital world position at time tt (ignores landing) */
function orbitCapPos(tt, out) {
  const RE2 = earthRadius(tt), h2 = worldAlt(tt), a2 = orbitAngle(tt);
  const surfY2 = lerp(-BLOCK_H, h2 - ORBIT_ALT, sstep(T_REVEAL_A, T_REVEAL_B, tt));
  const capR2 = RE2 + (h2 - surfY2);
  out.set(0, capR2 * Math.cos(a2), capR2 * Math.sin(a2)).applyQuaternion(qOrbit);
  out.y += surfY2 - RE2;
  return out;
}
const LAND_DIST = 620;                    // horizontal travel over the steppe
const _lp0 = new THREE.Vector3(), _lp1 = new THREE.Vector3();
function landPose(t, out) {
  const posA = orbitCapPos(T_RETRO, _lp0);
  const fdA = orbitCapPos(T_RETRO + 0.002, _lp1).sub(posA);
  fdA.y *= 0.25;                          // nearly level flight at retrofire
  fdA.normalize();
  const s = sstep(T_RETRO, T_TOUCH, t);
  /* The capsule group's origin is the SA/PA interface: the descent
     module's heat shield sits only ~0.04 units below it.  Put that face on
     the steppe, not the old whole-spacecraft centre 2.28 units higher
     (which left the capsule visibly floating).  The landing distance is
     compressed for framing - the real capsule and Gagarin were 1.5 km apart. */
  out.set(posA.x + fdA.x * LAND_DIST * s,
          -BLOCK_H + 0.04 + landAlt(t),
          posA.z + fdA.z * LAND_DIST * s);
  return out;
}
/* Gagarin ejected at 7 km at 10:42 and landed under his personal canopy at
   10:53, about 1.5 km from the descent module (10:48).  His path tracks the
   capsule's descent up to the ejection, then drifts sideways on a stretched
   clock; the separation is compressed to keep both in one camera frame. */
const _gp0 = new THREE.Vector3(), _gp1 = new THREE.Vector3(), _gp2 = new THREE.Vector3();
function gagPose(t, out) {
  const posA = orbitCapPos(T_RETRO, _gp0);
  const fdA = orbitCapPos(T_RETRO + 0.002, _gp1).sub(posA);
  fdA.y *= 0.25;
  fdA.normalize();
  const side = _gp2.set(-fdA.z, 0, fdA.x);
  const capS = sstep(T_RETRO, T_TOUCH, T_EJECT);   // path fraction at ejection
  const tFire = T_EJECT + 0.0022;                  // ~2 s after pyrotechnic hatch blow
  const s = sstep(tFire, T_GAG_TOUCH, t);
  const along = LAND_DIST * lerp(capS, 1, s);
  const gagAlt = 7 * (1 - sstep(tFire, T_GAG_TOUCH, t));
  out.set(posA.x + fdA.x * along + side.x * 12 * s,
          -BLOCK_H + gagAlt,
          posA.z + fdA.z * along + side.z * 12 * s);
  // Rocket-powered seat ejection arc: blasts cleanly out of the open side hatch
  const launch = sstep(tFire, tFire + 0.0055, t);
  const fade = 1 - sstep(tFire + 0.0055, tFire + 0.032, t);
  const ej = launch * fade;
  out.x += side.x * (0.9 * launch + 4.8 * ej);
  out.z += side.z * (0.9 * launch + 4.8 * ej);
  out.y += 2.8 * ej;
  return out;
}

/* ==================================================================== *
 *  renderer / scene
 * ==================================================================== */
const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setSize(innerWidth, innerHeight);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.02;
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x000000);
const pmrem = new THREE.PMREMGenerator(renderer);

const camera = new THREE.PerspectiveCamera(40, innerWidth / innerHeight, 0.5, 200000);
camera.position.set(95, 22, 78);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.enabled = false;            // off while the auto rig drives
controls.minDistance = 20;
controls.maxDistance = 60000;

/* Launch-day sun: 12 April 1961, 11:07 local solar time at Baikonur
   (45.92 N) puts the sun ~47 deg above the horizon in the south-south-east.
   The azimuth here is chosen to rake across the pad from the camera's left
   so the service trusses throw readable shadows onto the deck. */
const SUNLIGHT_DIR = new THREE.Vector3(-0.42, 0.735, 0.53).normalize();
const sun = new THREE.DirectionalLight(0xfff0d8, 3.2);
sun.position.copy(SUNLIGHT_DIR).multiplyScalar(280);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
sun.shadow.camera.left = -95; sun.shadow.camera.right = 95;
sun.shadow.camera.top = 95; sun.shadow.camera.bottom = -95;
sun.shadow.camera.near = 20; sun.shadow.camera.far = 620;
sun.shadow.bias = -0.0005;
sun.shadow.normalBias = 0.08;
scene.add(sun);
scene.add(sun.target);
const hemi = new THREE.HemisphereLight(0xa8c8ff, 0x77654a, 0.42);
scene.add(hemi);

/* ==================================================================== *
 *  sky dome + stars
 * ==================================================================== */
const SKY_R = 90000;
const skyUni = {
  uDark:  { value: 0 },
  uZen:   { value: new THREE.Color(0.115, 0.285, 0.66) },
  uHaze:  { value: new THREE.Color(0.70, 0.82, 0.94) },
  uSun:   { value: SUNLIGHT_DIR.clone() },
};
const SKY_VERT = /* glsl */`
  varying vec3 vDir;
  void main() {
    vDir = normalize( position );
    gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );
  }`;
const SKY_FRAG = /* glsl */`
  uniform float uDark;
  uniform vec3  uZen, uHaze, uSun;
  varying vec3 vDir;
  void main() {
    vec3 d = normalize( vDir );
    float h = d.y;
    vec3 sun = normalize( uSun );
    float sd = max( dot( d, sun ), 0.0 );
    // Rayleigh-style gradient: pale haze band at the horizon -> deep zenith blue
    float up = clamp( h, 0.0, 1.0 );
    vec3 col = mix( uHaze, uZen, pow( up, 0.42 ) );
    // brighter, slightly warm haze packed close to the horizon
    float band = exp( -abs( h ) * 16.0 );
    col = mix( col, uHaze * 1.06, band * 0.55 );
    // Mie forward-scatter glow around the sun, stronger low down
    col += vec3( 1.0, 0.93, 0.82 ) * pow( sd, 5.0 ) * 0.11 * ( 0.35 + 0.65 * exp( - up * 2.2 ) );
    col += vec3( 1.0, 0.95, 0.86 ) * pow( sd, 90.0 ) * 0.35;
    // sun disc (half a degree) + tight halo
    col += vec3( 1.0, 0.97, 0.90 ) * smoothstep( 0.99984, 0.99995, sd ) * 14.0;
    col += vec3( 1.0, 0.92, 0.78 ) * pow( sd, 1400.0 ) * 2.2;
    // below the horizon: fade to the same aerial haze the ground fog uses
    float below = smoothstep( 0.0, -0.055, h );
    col = mix( col, vec3( 0.66, 0.72, 0.78 ), below );
    // day -> space
    col *= ( 1.0 - uDark );
    gl_FragColor = vec4( col, 1.0 );
  }`;
const sky = new THREE.Mesh(
  new THREE.SphereGeometry(SKY_R, 48, 32),
  new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, fog: false,
    uniforms: skyUni, vertexShader: SKY_VERT, fragmentShader: SKY_FRAG,
  })
);
sky.frustumCulled = false;
scene.add(sky);

/* Outdoor image-based lighting generated from our own sky (replaces the
   studio RoomEnvironment): bright sky dome over warm steppe-coloured ground. */
{
  const envScene = new THREE.Scene();
  const envSky = new THREE.Mesh(
    new THREE.SphereGeometry(60, 32, 16),
    new THREE.ShaderMaterial({
      side: THREE.BackSide,
      uniforms: {
        uZen: skyUni.uZen, uHaze: skyUni.uHaze, uSun: skyUni.uSun,
      },
      vertexShader: SKY_VERT,
      fragmentShader: /* glsl */`
        uniform vec3 uZen, uHaze, uSun; varying vec3 vDir;
        void main() {
          vec3 d = normalize( vDir );
          float up = clamp( d.y, 0.0, 1.0 );
          vec3 col = mix( uHaze, uZen, pow( up, 0.42 ) );
          float sd = max( dot( d, normalize( uSun ) ), 0.0 );
          col += vec3( 1.0, 0.92, 0.8 ) * pow( sd, 6.0 ) * 0.5;
          col = mix( col, vec3( 0.33, 0.29, 0.22 ), smoothstep( 0.0, -0.08, d.y ) );
          gl_FragColor = vec4( col, 1.0 );
        }`,
    })
  );
  envScene.add(envSky);
  scene.environment = pmrem.fromScene(envScene, 0.03).texture;
  scene.environmentIntensity = 0.45;
}

/* --- stars --- */
function starTexture() {
  const s = 64, c = document.createElement('canvas'); c.width = c.height = s;
  const g = c.getContext('2d');
  const rg = g.createRadialGradient(s / 2, s / 2, 0, s / 2, s / 2, s / 2);
  rg.addColorStop(0, 'rgba(255,255,255,1)');
  rg.addColorStop(0.25, 'rgba(255,255,255,.75)');
  rg.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = rg; g.fillRect(0, 0, s, s);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}
{
  const N = 2600, pos = new Float32Array(N * 3), col = new Float32Array(N * 3), sz = new Float32Array(N);
  for (let i = 0; i < N; i++) {
    // uniform on the sphere
    const u = Math.random() * 2 - 1, th = Math.random() * Math.PI * 2;
    const r = Math.sqrt(1 - u * u);
    pos[i * 3] = r * Math.cos(th) * SKY_R * 0.92;
    pos[i * 3 + 1] = u * SKY_R * 0.92;
    pos[i * 3 + 2] = r * Math.sin(th) * SKY_R * 0.92;
    // a few blue/amber stars, mostly white
    const w = Math.random();
    const c3 = new THREE.Color().setHSL(w < 0.12 ? 0.08 : w < 0.24 ? 0.6 : 0.14, 0.25, 0.86);
    col[i * 3] = c3.r; col[i * 3 + 1] = c3.g; col[i * 3 + 2] = c3.b;
    sz[i] = 0.5 + Math.pow(Math.random(), 3) * 2.2;
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  g.setAttribute('aSize', new THREE.BufferAttribute(sz, 1));
  const m = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, fog: false, blending: THREE.AdditiveBlending,
    uniforms: { uTex: { value: starTexture() }, uOpacity: { value: 0 } },
    vertexShader: /* glsl */`
      attribute float aSize; varying vec3 vC;
      void main() {
        vC = color;
        vec4 mv = modelViewMatrix * vec4( position, 1.0 );
        gl_PointSize = aSize * 3.0;
        gl_Position = projectionMatrix * mv;
      }`,
    fragmentShader: /* glsl */`
      uniform sampler2D uTex; uniform float uOpacity; varying vec3 vC;
      void main() {
        vec4 t = texture2D( uTex, gl_PointCoord );
        gl_FragColor = vec4( vC * t.rgb, t.a * uOpacity );
      }`,
    vertexColors: true,
  });
  const stars = new THREE.Points(g, m);
  stars.frustumCulled = false;
  scene.add(stars);
  var starsMat = m;   // eslint-disable-line
}

/* ==================================================================== *
 *  ground + launch pad
 * ==================================================================== */
/* The steppe is dust, not a mirror: keeping the IBL off it, plus a low
   specular, stops grazing-angle Fresnel turning the whole plain into a
   bright studio sheen. */
const BLOCK_H = 16;                              // concrete block height below the deck
const envTexLoader = new THREE.TextureLoader();
const steppeTex = envTexLoader.load('./assets/textures/steppe/steppe_albedo.jpg');
steppeTex.wrapS = steppeTex.wrapT = THREE.RepeatWrapping;
steppeTex.colorSpace = THREE.SRGBColorSpace;
steppeTex.anisotropy = renderer.capabilities.getMaxAnisotropy();
const steppeMacroTex = envTexLoader.load('./assets/textures/steppe/steppe_macro.png');
steppeMacroTex.wrapS = steppeMacroTex.wrapT = THREE.RepeatWrapping;
steppeMacroTex.colorSpace = THREE.NoColorSpace;

const groundMat = new THREE.MeshStandardMaterial({ map: steppeTex, roughness: 1, metalness: 0 });
groundMat.envMapIntensity = 0.0;
groundMat.specularIntensity = 0.06;
/* Multi-scale world-space sampling of the steppe set: three rotated/offset
   taps plus a macro-variation texture hide the tile completely, from the
   landing camera right out to the horizon. */
groundMat.onBeforeCompile = (sh) => {
  sh.uniforms.uMacro = { value: steppeMacroTex };
  sh.vertexShader = sh.vertexShader
    .replace('#include <common>', '#include <common>\nvarying vec3 vGWorld;')
    .replace('#include <worldpos_vertex>', '#include <worldpos_vertex>\n  vGWorld = ( modelMatrix * vec4( transformed, 1.0 ) ).xyz;');
  sh.fragmentShader = sh.fragmentShader
    .replace('#include <common>', '#include <common>\nuniform sampler2D uMacro;\nvarying vec3 vGWorld;')
    .replace('#include <map_fragment>', /* glsl */`
      vec2 gxz = vGWorld.xz;
      float camDist = length( gxz - cameraPosition.xz );
      vec3 cA = texture2D( map, gxz * 0.011 ).rgb;
      vec3 cB = texture2D( map, mat2( 0.82, 0.57, -0.57, 0.82 ) * gxz * 0.047 + 0.37 ).rgb;
      vec3 cC = texture2D( map, mat2( -0.42, 0.91, -0.91, -0.42 ) * gxz * 0.19 + 0.11 ).rgb;
      vec2 mu = gxz * 0.00085;
      float mR = texture2D( uMacro, mu ).r;
      float mG = texture2D( uMacro, mu * 3.3 + 0.37 ).g;
      float mB = texture2D( uMacro, gxz * 0.019 ).b;
      // patchy dry / greener steppe drift at the ~1 km scale, constant per patch
      vec3 avg = mix( vec3( 0.205, 0.212, 0.122 ), vec3( 0.285, 0.232, 0.138 ), smoothstep( 0.24, 0.78, mR ) );
      avg = mix( avg, vec3( 0.330, 0.275, 0.175 ), smoothstep( 0.42, 0.86, mG ) * 0.45 );
      avg *= 0.88 + 0.24 * mB;
      // near-field: blended, de-saturated taps of the steppe albedo
      vec3 ncol = cA * 0.44 + cB * 0.36 + cC * 0.20;
      ncol = mix( vec3( dot( ncol, vec3( 0.30, 0.50, 0.20 ) ) ), ncol, 0.72 );
      ncol *= ( 0.84 + 0.30 * mG ) * 1.62;
      // distance fade: past ~150 m the micro detail dissolves into the patch colour
      float nearF = 1.0 - smoothstep( 70.0, 560.0, camDist );
      vec3 gcol = mix( avg, ncol, nearF );
      diffuseColor.rgb *= gcol;
    `);
};
/* 120 x 120 km plane: the steppe sits at BLOCK_H below the launch deck, so
   the concrete block and flame trench stand proud of grade as at Site 1/5. */
const ground = new THREE.Mesh(new THREE.PlaneGeometry(120000, 120000, 1, 1), groundMat);
ground.rotation.x = -Math.PI / 2;
ground.position.y = -BLOCK_H;
ground.receiveShadow = true;
ground.renderOrder = -10;      // draw the base plain before any decal-like landing surfaces
scene.add(ground);
/* Haze so the steppe fades into the horizon instead of ending in a hard
   edge. near/far are pushed out of range once the air thins, and the
   colour darkens with the sky, so nothing is left hanging in orbit. */
scene.fog = new THREE.Fog(0xc6d8e8, 260, 4600);

/* --- Baikonur Site 1/5 launch complex --------------------------------- *
 * The physical pad is modelled in Blender (tools/build_pad.py) and loaded
 * as a GLB: riveted 40x40 m launch platform on piers over the flame pit,
 * four counterweighted "tulip" support arms, two service-truss gantries
 * that swing down before launch, two retracting cable/fuel masts, apron,
 * rail line with rolling stock, tank farm, bunker, fences, floodlights
 * (unlit: Vostok 1 lifted off at 11:07 local) and distant site context.
 * ---------------------------------------------------------------------- */
const pad = new THREE.Group();
scene.add(pad);
const padAnim = { gantryL: null, gantryR: null, mastL: null, mastR: null, tulips: [] };
const _qPad = new THREE.Quaternion();
const _vPad = new THREE.Vector3();
function padRotate(node, axis, ang) {
  if (!node) return;
  _qPad.setFromAxisAngle(_vPad.set(axis[0], axis[1], axis[2]), ang);
  node.quaternion.copy(_qPad).multiply(node.userData.q0);
}
new GLTFLoader().load('./assets/baikonur-pad.glb', (gltf) => {
  const root = gltf.scene;
  root.traverse((o) => {
    if (!o.isMesh) return;
    o.castShadow = true;
    o.receiveShadow = true;
    o.frustumCulled = false;
    const m = o.material;
    if (m && m.isMeshStandardMaterial) {
      m.envMapIntensity = 0.55;
      const nm = (m.name || '').toLowerCase();
      if (nm.includes('glass')) {
        // floodlight glass: unlit at 11 a.m., only a cold sky reflection
        m.color.setHex(0x0d141a); m.roughness = 0.22; m.metalness = 0.45;
        m.envMapIntensity = 1.3;
      }
    }
  });
  pad.add(root);
  const g = (n) => root.getObjectByName(n);
  for (const [key, name] of [['gantryL', 'Gantry_L'], ['gantryR', 'Gantry_R'],
                             ['mastL', 'Mast_L'], ['mastR', 'Mast_R']]) {
    const o = g(name);
    if (o) { o.userData.q0 = o.quaternion.clone(); padAnim[key] = o; }
  }
  // hinge axes for the tulips: tangent to their azimuth around the pad centre
  for (let i = 0; i < 4; i++) {
    const o = g('Tulip_' + i);
    if (!o) continue;
    o.userData.q0 = o.quaternion.clone();
    const phi = Math.atan2(o.position.z, o.position.x);
    o.userData.axis = [-Math.sin(phi), 0, Math.cos(phi)];
    padAnim.tulips.push(o);
  }
  for (const o of [padAnim.mastL, padAnim.mastR]) {
    if (!o) continue;
    const s = Math.sign(o.position.x);
    // mast azimuth is +-60 deg: tangent = (-u.z, 0, u.x)
    o.userData.axis = [-0.866, 0, s * 0.5];
  }
}, undefined, (err) => showErr('pad: ' + err));

/* --- apron markings, trench soot decals and the flag (canvas overlays) - */
(function padOverlays() {
  const decal = (w, h, draw, opts = {}) => {
    const c = document.createElement('canvas'); c.width = w; c.height = h;
    draw(c.getContext('2d'), w, h);
    const tex = new THREE.CanvasTexture(c);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = renderer.capabilities.getMaxAnisotropy();
    return new THREE.Mesh(new THREE.PlaneGeometry(opts.pw || 10, opts.ph || 5),
      new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false,
        opacity: opts.opacity ?? 1, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }));
  };
  // stencilled site number on the apron: bare "1/5" + country stencil
  const mark = decal(1024, 512, (g, w, h) => {
    g.clearRect(0, 0, w, h);
    g.fillStyle = 'rgba(232,228,214,0.80)';
    g.font = 'bold 300px "DejaVu Sans Mono", monospace';
    g.textAlign = 'center'; g.textBaseline = 'middle';
    g.fillText('1/5', w / 2, h * 0.42);
    g.font = 'bold 74px "DejaVu Sans Mono", monospace';
    g.fillStyle = 'rgba(232,228,214,0.62)';
    g.fillText('С С С Р', w / 2, h * 0.83);
  }, { pw: 21, ph: 10.5 });
  mark.rotation.x = -Math.PI / 2;
  mark.position.set(6, -15.675, 44);
  pad.add(mark);

  // soft soot plume above the flame-trench mouth and around the central aperture
  const sootTex = (() => {
    const c = document.createElement('canvas'); c.width = c.height = 256;
    const g = c.getContext('2d');
    const rg = g.createRadialGradient(128, 150, 8, 128, 128, 128);
    rg.addColorStop(0, 'rgba(8,7,6,0.82)'); rg.addColorStop(0.45, 'rgba(18,15,12,0.42)');
    rg.addColorStop(1, 'rgba(24,20,16,0)');
    g.fillStyle = rg; g.fillRect(0, 0, 256, 256);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
  })();
  const sootMat = new THREE.MeshBasicMaterial({ map: sootTex, transparent: true, depthWrite: false,
    polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 });
  const sm = new THREE.Mesh(new THREE.PlaneGeometry(34, 22), sootMat);
  sm.position.set(0, -10.0, 22.62); pad.add(sm);            // above the mouth on the lintel
  const sm2 = new THREE.Mesh(new THREE.PlaneGeometry(38, 26), sootMat);
  sm2.rotation.x = -Math.PI / 2; sm2.position.set(0, 0.03, 4); pad.add(sm2);
  const sm3 = new THREE.Mesh(new THREE.PlaneGeometry(30, 16), sootMat.clone());
  sm3.material.opacity = 0.85;
  sm3.rotation.x = -Math.PI / 2; sm3.position.set(0, -15.66, 36); pad.add(sm3);

  // Soviet flag on a mast left of the pad (1955-1980 flag: hammer, sickle, star)
  const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.14, 16.2, 10),
    new THREE.MeshStandardMaterial({ color: 0x6f6a62, roughness: 0.6, metalness: 0.4 }));
  pole.position.set(-35.0, -7.6, 20.0); pole.castShadow = true; pad.add(pole);
  const c = document.createElement('canvas'); c.width = 300; c.height = 200;
  const g = c.getContext('2d');
  g.fillStyle = '#b3261e'; g.fillRect(0, 0, 300, 200);
  const gold = '#f2c94c';
  g.fillStyle = gold; g.beginPath();
  for (let i = 0; i < 10; i++) {
    const a = -Math.PI / 2 + i * Math.PI / 5, rr = i % 2 ? 8.5 : 20;
    const x = 64 + Math.cos(a) * rr, y = 38 + Math.sin(a) * rr;
    if (i === 0) g.moveTo(x, y); else g.lineTo(x, y);
  }
  g.closePath(); g.fill();
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
  const flag = new THREE.Mesh(new THREE.PlaneGeometry(4.8, 3.2),
    new THREE.MeshStandardMaterial({ map: tex, side: THREE.DoubleSide, roughness: 0.85 }));
  flag.position.set(-32.55, -1.15, 20.0); flag.rotation.y = 0.16; flag.castShadow = true; pad.add(flag);
  const emblem = new Image();
  emblem.onload = () => {
    const e = document.createElement('canvas'); e.width = e.height = 120;
    const eg = e.getContext('2d');
    eg.drawImage(emblem, 0, 0, 120, 120);
    eg.globalCompositeOperation = 'source-in';
    eg.fillStyle = gold; eg.fillRect(0, 0, 120, 120);
    g.globalCompositeOperation = 'source-over';
    g.drawImage(e, 22, 54, 88, 88);
    tex.needsUpdate = true;
  };
  emblem.src = './tools/emblem_source.png';
})();

/* ==================================================================== *
 *  Earth
 * ==================================================================== */
const texLoader = new THREE.TextureLoader();
const earthGroup = new THREE.Group();     // sits at the planet's centre
/* --- orbit geometry --------------------------------------------------- *
 * Vostok 1 flew at 64.95 deg inclination from Baikonur (45.92 N). The pivot
 * used to be a bare rotation about X, which put the orbital plane straight
 * through the Earth's spin axis - i.e. a 90 deg POLAR orbit, which is why the
 * capsule kept crossing the poles. Build the frame explicitly instead: the
 * plane's normal is the Earth's axis tilted by (90 - inclination), and the
 * pad sits on the radius the trajectory launches along.
 * -------------------------------------------------------------------- */
const LAT_PAD = 45.92 * Math.PI / 180, ORBIT_INC = 64.95 * Math.PI / 180;
const AXIAL_TILT = 0.41;                   // 23.4 deg, sets the pole's bearing
/* Earth's spin axis. Defined relative to the launch radius so the pad keeps
   the frame it was modelled in: the launch radius is world up, and the axis
   sits (90 - latitude) away from it, which is what puts the pad at 45.92 N. */
const EARTH_AXIS = new THREE.Vector3(0, Math.cos(Math.PI / 2 - LAT_PAD),
                                     -Math.sin(Math.PI / 2 - LAT_PAD))
                     .applyAxisAngle(new THREE.Vector3(0, 1, 0), AXIAL_TILT).normalize();
/* Spin the globe so the TEXTURE's Baikonur (45.92 N, 63.34 E) sits under
   the launch radius. Without this the pad stood over the wrong longitude -
   the Black Sea instead of the Kazakh steppe - and the surface under the
   ascent read as dark ocean. */
const SPIN0 = (() => {
  const q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), EARTH_AXIS).invert();
  const padDir = new THREE.Vector3(0, 1, 0).applyQuaternion(q);      // pad dir in globe space
  const phiPad = Math.atan2(padDir.z, padDir.x);
  const lon = 63.34 * Math.PI / 180;
  /* SphereGeometry puts texture longitude L at azimuth atan2(sin, -cos) of L+pi */
  const phiTex = Math.atan2(Math.sin(lon + Math.PI), -Math.cos(lon + Math.PI));
  return phiTex - phiPad;
})();
const qOrbit = (() => {
  const r0 = new THREE.Vector3(0, 1, 0);                    // launch radius
  const axisE = EARTH_AXIS;
  const north = axisE.clone().addScaledVector(r0, -axisE.dot(r0)).normalize();
  const east = new THREE.Vector3().crossVectors(axisE, r0).normalize();
  /* Launch bearing. A vertical launch from latitude L reaches inclination
     |sin(A)| cos(L) - due north gives a 90 deg polar orbit, due east gives
     exactly L - so inverting yields the north-north-east bearing the R-7
     used from Baikonur: 37.5 deg. */
  const azim = Math.asin(clamp(Math.cos(ORBIT_INC) / Math.cos(LAT_PAD), -1, 1));
  const vhat = new THREE.Vector3().copy(north).multiplyScalar(Math.cos(azim))
                .addScaledVector(east, Math.sin(azim)).normalize();
  /* The orbital normal must be perpendicular to BOTH the launch radius and
     the launch direction; that pins it exactly and keeps the basis
     orthonormal. */
  const n = new THREE.Vector3().crossVectors(vhat, r0).normalize();
  if (n.dot(axisE) < 0) n.negate();
  const z = new THREE.Vector3().crossVectors(n, r0).normalize();      // flight azimuth
  return new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(n, r0, z));
})();
const orbitNormal = new THREE.Vector3(1, 0, 0).applyQuaternion(qOrbit);
const orbitPivot = new THREE.Group();     // capsule's orbital frame
scene.add(earthGroup, orbitPivot);

/* ==================================================================== *
 *  landing site: Saratov steppe near Smelovka, 12 April 1961
 *
 *  Gagarin's report: a freshly ploughed, soft field; a ravine with a
 *  stream, a hut beyond it, patches of snow still lying in the grassland,
 *  a road toward Engels and the Volga glinting in the distance.  The SA
 *  lay charred ~1.5 km away under a white canopy; Gagarin came down under
 *  his orange canopies.  Separation is compressed to 45 m for framing.
 * ==================================================================== */
const LAND_SITE = landPose(1, new THREE.Vector3());
const LAND_FD = (() => {
  const pA = orbitCapPos(T_RETRO, new THREE.Vector3());
  const d = orbitCapPos(T_RETRO + 0.002, new THREE.Vector3()).sub(pA);
  d.y = 0; d.normalize(); return d;
})();
const LAND_SIDE = new THREE.Vector3(-LAND_FD.z, 0, LAND_FD.x);
const LAND_SEP = 12;                                  // 1.5 km compressed for framing
const GAG_SITE = LAND_SITE.clone().addScaledVector(LAND_SIDE, LAND_SEP);
const LAND_CENTER = LAND_SITE.clone().addScaledVector(LAND_SIDE, LAND_SEP * 0.5);
const LAND_VIEW = (() => {
  // three-quarter view of Gagarin from his sunlit front side
  const perp = new THREE.Vector3(-LAND_SIDE.z, 0, LAND_SIDE.x);
  if (perp.x * -0.50 + perp.z * 0.84 < 0) perp.multiplyScalar(-1);
  return new THREE.Vector3().copy(LAND_SIDE).multiplyScalar(-0.80)
    .addScaledVector(perp, 0.60).normalize();
})();
const LAND_VIEW_H = new THREE.Vector3(LAND_VIEW.x, 0, LAND_VIEW.z).normalize();
const LAND_VPERP = new THREE.Vector3(-LAND_VIEW.z, 0, LAND_VIEW.x);
const GROUND_Y = -BLOCK_H;
const _lc1 = new THREE.Color();

function hash2(x, y) { const h = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return h - Math.floor(h); }
function vnoise2(x, y) {
  const xi = Math.floor(x), yi = Math.floor(y), xf = x - xi, yf = y - yi;
  const u = xf * xf * (3 - 2 * xf), v = yf * yf * (3 - 2 * yf);
  return lerp(lerp(hash2(xi, yi), hash2(xi + 1, yi), u),
              lerp(hash2(xi, yi + 1), hash2(xi + 1, yi + 1), u), v);
}
function fbm2(x, y, oct = 4) {
  let a = 0.5, f = 1, s = 0, t = 0;
  for (let i = 0; i < oct; i++) { s += a * vnoise2(x * f, y * f); t += a; a *= 0.5; f *= 2.03; }
  return s / t;
}
function rng32(seed) {
  let a = seed >>> 0;
  return () => { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
function terrainH(x, z) {
  const d = Math.hypot(x - LAND_CENTER.x, z - LAND_CENTER.z);
  const edge = 1 - sstep(125, 172, d);
  const flat = Math.min(1, Math.max(0, (Math.hypot(x - GAG_SITE.x, z - GAG_SITE.z) - 16) / 16)) *
               Math.min(1, Math.max(0, (Math.hypot(x - LAND_SITE.x, z - LAND_SITE.z) - 10) / 14));
  const h = (fbm2(x * 0.024 + 3.1, z * 0.024 + 7.7, 3) - 0.5) * 1.7 +
            (fbm2(x * 0.09 + 1.3, z * 0.09 + 5.1, 2) - 0.5) * 0.30;
  return h * flat * edge;
}

/* --- freshly ploughed field around Gagarin's touchdown ---------------- */
const PLOW_RA = 30, PLOW_RB = 9.0, FURROW = 1.35, FURROW_AMP = 0.070;
function plowMask(u, v) {
  const rho = Math.hypot(u / PLOW_RA, v / PLOW_RB);
  const wob = (fbm2(u * 0.06 + 7.3, v * 0.06 + 2.1, 2) - 0.5) * 0.16;
  return 1 - sstep(0.74, 1.03, rho + wob);
}

/* Cut a hole in the 120 km base plane around the landing site: the detailed
   landing patch fills it exactly, so no two ground surfaces ever overlap
   (which caused depth-fighting against the huge base triangles). */
{
  const sh = new THREE.Shape();
  sh.moveTo(-60000, -60000); sh.lineTo(60000, -60000);
  sh.lineTo(60000, 60000); sh.lineTo(-60000, 60000); sh.closePath();
  const hpath = new THREE.Path();
  hpath.absarc(LAND_CENTER.x, -LAND_CENTER.z, 168, 0, Math.PI * 2, true);
  sh.holes.push(hpath);
  ground.geometry.dispose();
  ground.geometry = new THREE.ShapeGeometry(sh, 48);
}

const landingSite = new THREE.Group();
scene.add(landingSite);

/* --- steppe terrain patch around the landing site --------------------- */
const landNormTex = envTexLoader.load('./assets/textures/steppe/steppe_normal.jpg');
landNormTex.wrapS = landNormTex.wrapT = THREE.RepeatWrapping;
landNormTex.colorSpace = THREE.NoColorSpace;
const soilTex = envTexLoader.load('./assets/textures/steppe/soil_albedo.jpg');
soilTex.wrapS = soilTex.wrapT = THREE.RepeatWrapping; soilTex.colorSpace = THREE.SRGBColorSpace;
const snowTex = envTexLoader.load('./assets/textures/steppe/snow_albedo.jpg');
snowTex.wrapS = snowTex.wrapT = THREE.RepeatWrapping; snowTex.colorSpace = THREE.SRGBColorSpace;
for (const t of [landNormTex, soilTex, snowTex]) t.anisotropy = renderer.capabilities.getMaxAnisotropy();

const landPatchMat = new THREE.MeshStandardMaterial({
  map: steppeTex, normalMap: landNormTex, normalScale: new THREE.Vector2(0.55, 0.55),
  roughness: 1, metalness: 0, vertexColors: true, envMapIntensity: 0.0, side: THREE.DoubleSide,
});
landPatchMat.color.setRGB(1.03, 1.06, 1.22);
landPatchMat.specularIntensity = 0.05;
{
  const segs = 72, rings = 28, R = 172;
  const pos = [], uv = [], col = [], idx = [];
  const cA = new THREE.Color(1.00, 0.97, 0.90), cB = new THREE.Color(0.80, 0.86, 0.70);
  const cC = new THREE.Color(1.06, 1.02, 0.94);
  const pushV = (wx, wz) => {
    // sink the base terrain beneath the ploughed field: the two surfaces
    // are then never near-coplanar, so there is no z-fighting from any angle
    const du = wx - GAG_SITE.x, dz = wz - GAG_SITE.z;
    const lu = du * LAND_FD.x + dz * LAND_FD.z, lv = du * LAND_SIDE.x + dz * LAND_SIDE.z;
    const h = terrainH(wx, wz) - 0.95 * plowMask(lu, lv);
    pos.push(wx - LAND_CENTER.x, GROUND_Y + 0.025 + h, wz - LAND_CENTER.z);
    uv.push(wx / 26, wz / 26);
    const n1 = fbm2(wx * 0.03 + 11, wz * 0.03 + 4, 2);
    const n2 = fbm2(wx * 0.11 + 2, wz * 0.11 + 9, 2);
    const c = _lc1.copy(cA).lerp(cB, sstep(0.35, 0.75, n1) * 0.55).lerp(cC, n2 * 0.35);
    col.push(c.r, c.g, c.b);
  };
  pushV(LAND_CENTER.x, LAND_CENTER.z);
  for (let i = 1; i <= rings; i++) {
    const rr = R * Math.pow(i / rings, 1.12);
    for (let j = 0; j < segs; j++) {
      const a = (j / segs) * Math.PI * 2;
      pushV(LAND_CENTER.x + Math.cos(a) * rr, LAND_CENTER.z + Math.sin(a) * rr);
    }
  }
  for (let j = 0; j < segs; j++) idx.push(0, 1 + (j + 1) % segs, 1 + j);
  for (let i = 1; i < rings; i++) {
    const r0 = 1 + (i - 1) * segs, r1 = 1 + i * segs;
    for (let j = 0; j < segs; j++) {
      const j1 = (j + 1) % segs;
      idx.push(r0 + j, r0 + j1, r1 + j1, r0 + j, r1 + j1, r1 + j);
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  geo.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  geo.setIndex(idx);
  geo.computeVertexNormals();
  const mesh = new THREE.Mesh(geo, landPatchMat);
  mesh.position.set(LAND_CENTER.x, 0, LAND_CENTER.z);
  mesh.receiveShadow = true;
  landingSite.add(mesh);
  // the patch positions were stored relative to LAND_CENTER
}

{
  const NU = 58, NV = 24;
  const pos = [], uv = [], col = [], idx = [];
  const U = new THREE.Vector3(LAND_FD.x, 0, LAND_FD.z);      // along furrows
  const V = new THREE.Vector3(LAND_SIDE.x, 0, LAND_SIDE.z);  // across furrows
  for (let j = 0; j <= NV; j++) {
    for (let i = 0; i <= NU; i++) {
      const u = (i / NU * 2 - 1) * (PLOW_RA + 3);
      const v = (j / NV * 2 - 1) * (PLOW_RB + 3);
      const m = plowMask(u, v);
      const wx = GAG_SITE.x + U.x * u + V.x * v;
      const wz = GAG_SITE.z + U.z * u + V.z * v;
      // furrows across the plough direction, with a soft trough at the centre
      const wob = Math.sin(u * 0.13) * 0.35 + Math.sin(u * 0.31 + 1.7) * 0.14;
      const fur = Math.cos((v / FURROW) * Math.PI * 2 + Math.PI + wob);
      const clod = (fbm2(wx * 0.55 + 3.3, wz * 0.55 + 8.1, 2) - 0.5) * 0.040;
      const h = m * (0.075 + fur * FURROW_AMP + clod);
      pos.push(wx - GAG_SITE.x, GROUND_Y + 0.060 + h, wz - GAG_SITE.z);
      uv.push(wx / 2.6, wz / 2.6);
      const shade = 0.76 + 0.34 * (fur * 0.5 + 0.5) + (fbm2(wx * 0.25, wz * 0.25, 2) - 0.5) * 0.16;
      col.push(shade * 1.02, shade * 0.98, shade * 0.92);
    }
  }
  for (let j = 0; j < NV; j++) for (let i = 0; i < NU; i++) {
    const a = j * (NU + 1) + i, b = a + 1, c = a + NU + 1, d = c + 1;
    idx.push(a, c, b, b, c, d);
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  geo.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  geo.setIndex(idx);
  geo.computeVertexNormals();
  const mat = new THREE.MeshStandardMaterial({ map: soilTex, roughness: 1, metalness: 0,
    vertexColors: true, envMapIntensity: 0.0, side: THREE.DoubleSide,
    polygonOffset: true, polygonOffsetFactor: -8, polygonOffsetUnits: -8 });
  mat.color.setRGB(1.45, 1.42, 1.38);
  mat.specularIntensity = 0.04;
  const mesh = new THREE.Mesh(geo, mat);
  mesh.position.set(GAG_SITE.x, 0, GAG_SITE.z);
  mesh.receiveShadow = true;
  landingSite.add(mesh);
}

/* --- lingering snow patches in the grassland -------------------------- */
{
  const snowMat = new THREE.MeshStandardMaterial({ map: snowTex, roughness: 0.72, metalness: 0,
    vertexColors: true, envMapIntensity: 0.25, side: THREE.DoubleSide });
  const list = [[-34, 26, 8.5, 5.0, 0.4], [16, -34, 7.0, 4.4, 1.2], [56, 20, 9.0, 5.2, 0.2],
                [-10, 56, 6.0, 3.6, 0.9], [-48, -26, 8.0, 4.6, 0.6], [74, -30, 7.5, 4.8, 1.5],
                [-22, -52, 6.5, 3.8, 0.3], [38, 62, 5.5, 3.2, 1.0]];
  const U = new THREE.Vector3(LAND_FD.x, 0, LAND_FD.z);
  const V = new THREE.Vector3(LAND_SIDE.x, 0, LAND_SIDE.z);
  const pos = [], uv = [], col = [], idx = [];
  let base = 0;
  for (const [su, sv, rx, rz, rot] of list) {
    const cx = LAND_CENTER.x + U.x * su + V.x * sv;
    const cz = LAND_CENTER.z + U.z * su + V.z * sv;
    const N = 26, RINGS = 4;
    const cs = Math.cos(rot), sn = Math.sin(rot);
    const top = terrainH(cx, cz);
    const addV = (lx, lz, lift, shade) => {
      const wx = cx + cs * lx - sn * lz, wz = cz + sn * lx + cs * lz;
      pos.push(wx - cx, GROUND_Y + 0.055 + top + lift, wz - cz);
      uv.push(wx / 7.5, wz / 7.5);
      col.push(shade, shade, shade * 1.02);
    };
    addV(0, 0, 0.10, 1.0);
    for (let i = 1; i <= RINGS; i++) {
      const rr = i / RINGS;
      for (let j = 0; j < N; j++) {
        const a = (j / N) * Math.PI * 2;
        const wob = 0.78 + 0.34 * fbm2(Math.cos(a) * 2 + su, Math.sin(a) * 2 + sv, 2);
        addV(Math.cos(a) * rx * rr * wob, Math.sin(a) * rz * rr * wob,
             0.10 * (1 - rr * rr) + (1 - rr) * 0.02, 0.86 + 0.14 * (1 - rr));
      }
    }
    for (let j = 0; j < N; j++) idx.push(base, base + 1 + (j + 1) % N, base + 1 + j);
    for (let i = 1; i < RINGS; i++) {
      const r0 = base + 1 + (i - 1) * N, r1 = base + 1 + i * N;
      for (let j = 0; j < N; j++) {
        const j1 = (j + 1) % N;
        idx.push(r0 + j, r1 + j1, r1 + j, r0 + j, r0 + j1, r1 + j1);
      }
    }
    base += 1 + RINGS * N;
    // snow meshes are stored relative to their own centre: rebuild in world coords
    const cnt = 1 + RINGS * N;
    for (let k = pos.length - cnt * 3; k < pos.length; k += 3) {
      pos[k] += cx; pos[k + 2] += cz;
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  geo.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  geo.setIndex(idx);
  geo.computeVertexNormals();
  const mesh = new THREE.Mesh(geo, snowMat);
  mesh.receiveShadow = true;
  landingSite.add(mesh);
}

/* --- ravine with a stream behind the capsule, and a hut beyond it ----- */
const RAVINE_BASE = GAG_SITE.clone().addScaledVector(LAND_SIDE, 34);
{
  const NS = 26, s0 = -95, s1 = 95;
  const prof = [[-15, 0.0], [-8.5, 0.62], [-3.4, 0.20], [-1.7, 0.02], [1.7, 0.02], [3.4, 0.20],
                [8.5, 0.62], [15, 0.0]];
  const pos = [], uv = [], col = [], idx = [];
  const cOuter = new THREE.Color(0.90, 0.88, 0.78), cCrest = new THREE.Color(0.82, 0.80, 0.66);
  const cBank = new THREE.Color(0.48, 0.42, 0.32), cDamp = new THREE.Color(0.30, 0.27, 0.22);
  const waterPos = [], waterUv = [], waterIdx = [];
  for (let i = 0; i <= NS; i++) {
    const s = lerp(s0, s1, i / NS);
    const off = Math.sin(s * 0.028) * 8.0 + Math.sin(s * 0.061 + 1.2) * 2.2;
    const cx = RAVINE_BASE.x + LAND_FD.x * s + LAND_SIDE.x * off;
    const cz = RAVINE_BASE.z + LAND_FD.z * s + LAND_SIDE.z * off;
    for (let k = 0; k < prof.length; k++) {
      const [d, h] = prof[k];
      const wx = cx + LAND_SIDE.x * d, wz = cz + LAND_SIDE.z * d;
      const jag = (fbm2(wx * 0.2 + 5, wz * 0.2 + 1, 2) - 0.5) * 0.16 * (Math.abs(d) < 4 ? 1 : 0.4);
      pos.push(wx, GROUND_Y + 0.050 + h + jag, wz);
      uv.push(wx / 20, wz / 20);
      const wet = Math.max(0, 1 - Math.abs(d) / 3.6);
      const c = _lc1.copy(cOuter).lerp(cCrest, 1 - wet).lerp(cBank, wet * 0.8).lerp(cDamp, wet * wet * 0.6);
      col.push(c.r, c.g, c.b);
    }
    // stream surface ribbon (2 verts per ring)
    waterPos.push(cx - LAND_SIDE.x * 1.95, GROUND_Y + 0.095, cz - LAND_SIDE.z * 1.95,
                  cx + LAND_SIDE.x * 1.95, GROUND_Y + 0.095, cz + LAND_SIDE.z * 1.95);
    waterUv.push(0, s / 18, 1, s / 18);
  }
  const NP = prof.length;
  for (let i = 0; i < NS; i++) for (let k = 0; k < NP - 1; k++) {
    const a = i * NP + k, b = a + 1, c = a + NP, d = c + 1;
    idx.push(a, c, b, b, c, d);
  }
  for (let i = 0; i < NS; i++) {
    const a = i * 2, b = a + 1, c = a + 2, d = a + 3;
    waterIdx.push(a, c, b, b, c, d);
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  geo.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  geo.setIndex(idx); geo.computeVertexNormals();
  const bankMat = new THREE.MeshStandardMaterial({ map: steppeTex, normalMap: landNormTex,
    normalScale: new THREE.Vector2(0.7, 0.7), roughness: 1, metalness: 0, vertexColors: true,
    envMapIntensity: 0.0, side: THREE.DoubleSide });
  bankMat.color.setRGB(1.0, 1.02, 1.15);
  const banks = new THREE.Mesh(geo, bankMat);
  banks.castShadow = true; banks.receiveShadow = true;
  landingSite.add(banks);
  const wgeo = new THREE.BufferGeometry();
  wgeo.setAttribute('position', new THREE.Float32BufferAttribute(waterPos, 3));
  wgeo.setAttribute('uv', new THREE.Float32BufferAttribute(waterUv, 2));
  wgeo.setIndex(waterIdx); wgeo.computeVertexNormals();
  const waterMat = new THREE.MeshStandardMaterial({ color: 0x4d6478, roughness: 0.10, metalness: 0.15,
    envMapIntensity: 1.5 });
  const water = new THREE.Mesh(wgeo, waterMat);
  landingSite.add(water);
}
/* hut with a pitched roof, fence and a few bare trees beyond the ravine */
const HUT_POS = RAVINE_BASE.clone().addScaledVector(LAND_FD, 18).addScaledVector(LAND_SIDE, -26);
{
  const hut = new THREE.Group();
  const g = hut;
  const wallMat = new THREE.MeshStandardMaterial({ color: 0x6b5a48, roughness: 0.95 });
  const roofMat = new THREE.MeshStandardMaterial({ color: 0x4a4640, roughness: 0.9 });
  const darkMat = new THREE.MeshStandardMaterial({ color: 0x22201d, roughness: 0.9 });
  const addBox = (w, h, d, x, y, z, mat, ry = 0, rx = 0) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
    m.position.set(x, y, z); m.rotation.set(rx, ry, 0); m.castShadow = true; m.receiveShadow = true;
    g.add(m); return m;
  };
  addBox(7.4, 2.7, 4.2, 0, 1.35, 0, wallMat);
  // gabled roof as a proper prism with closed gable ends
  {
    const W = 4.1, ZH = 2.45, H0 = 2.68, HR = 3.85, X0 = -4.0, X1 = 4.0;
    const vs = [
      X0, H0, -ZH,  X0, H0, ZH,  X0, HR, 0,
      X1, H0, -ZH,  X1, H0, ZH,  X1, HR, 0,
    ];
    const g2 = new THREE.BufferGeometry();
    const roofIdx = [0, 1, 2, 3, 5, 4, 0, 2, 5, 0, 5, 3, 1, 4, 5, 1, 5, 2];
    const roofGeo = new THREE.BufferGeometry();
    roofGeo.setAttribute('position', new THREE.Float32BufferAttribute(vs, 3));
    roofGeo.setIndex(roofIdx);
    roofGeo.computeVertexNormals();
    const roofM = new THREE.Mesh(roofGeo, roofMat);
    roofM.castShadow = true; roofM.receiveShadow = true;
    g.add(roofM);
    // gable infill triangles in wall colour
    for (const sideX of [X0, X1]) {
      const tg = new THREE.BufferGeometry();
      tg.setAttribute('position', new THREE.Float32BufferAttribute(
        [sideX, H0, -ZH, sideX, H0, ZH, sideX, HR, 0], 3));
      tg.setIndex([0, 1, 2]); tg.computeVertexNormals();
      const tm = new THREE.Mesh(tg, new THREE.MeshStandardMaterial({ color: 0x6b5a48, roughness: 0.95, side: THREE.DoubleSide }));
      g.add(tm);
    }
  }
  addBox(0.9, 1.9, 0.08, -1.8, 0.98, 2.13, darkMat);
  addBox(1.1, 0.9, 0.08, 1.5, 1.65, 2.13, darkMat);
  addBox(0.45, 1.5, 0.45, 1.8, 4.05, 0.5, roofMat);        // stove chimney
  const y0 = GROUND_Y + terrainH(HUT_POS.x, HUT_POS.z) - 0.02;
  hut.position.set(HUT_POS.x, y0, HUT_POS.z);
  hut.rotation.y = 0.55;
  landingSite.add(hut);
  // picket fence around the hut plot
  for (let i = 0; i < 14; i++) {
    const f = new THREE.Mesh(new THREE.BoxGeometry(0.07, 0.95, 0.07), wallMat);
    const aa = -1.1 + i * 0.24;
    f.position.set(HUT_POS.x + Math.cos(aa) * 9 + 1.5, GROUND_Y + 0.48, HUT_POS.z + Math.sin(aa) * 7 + 2.0);
    landingSite.add(f);
    if (i < 13) {
      const r = new THREE.Mesh(new THREE.BoxGeometry(0.035, 0.05, 2.2), wallMat);
      const a2 = aa + 0.12;
      r.position.set(HUT_POS.x + Math.cos(a2) * 9 + 1.5, GROUND_Y + 0.72, HUT_POS.z + Math.sin(a2) * 7 + 2.0);
      r.rotation.y = -a2 + Math.PI / 2; landingSite.add(r);
    }
  }
  // bare April trees (trunk + a few limbs) clustered by the hut
  const rnd = rng32(41261);
  const barkMat = new THREE.MeshStandardMaterial({ color: 0x3b332b, roughness: 0.95 });
  for (let t = 0; t < 7; t++) {
    const tx = HUT_POS.x + (rnd() - 0.5) * 22 - 5, tz = HUT_POS.z + (rnd() - 0.5) * 16 + 3;
    const th = 3.4 + rnd() * 2.2;
    const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.10, th, 6), barkMat);
    trunk.position.set(tx, GROUND_Y + th / 2, tz); trunk.castShadow = true; landingSite.add(trunk);
    for (let b = 0; b < 3; b++) {
      const bl = 0.9 + rnd() * 1.2;
      const br = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.042, bl, 5), barkMat);
      const yy = GROUND_Y + th * (0.58 + 0.1 * b);
      const aa = rnd() * Math.PI * 2, tilt = 0.45 + rnd() * 0.5;
      br.position.set(tx + Math.cos(aa) * Math.sin(tilt) * bl * 0.45,
                      yy + Math.cos(tilt) * bl * 0.42, tz + Math.sin(aa) * Math.sin(tilt) * bl * 0.45);
      br.rotation.set(Math.sin(aa) * tilt, 0, -Math.cos(aa) * tilt);
      br.castShadow = true; landingSite.add(br);
    }
  }
}
/* dirt road toward Engels and the distant Volga glint */
{
  const roadMap = soilTex.clone(); roadMap.needsUpdate = true; roadMap.repeat.set(60, 1);
  const roadMat = new THREE.MeshStandardMaterial({ map: roadMap, color: 0xb7a487, roughness: 1 });
  const roadGeo = new THREE.PlaneGeometry(520, 4.2); roadGeo.rotateX(-Math.PI / 2);
  const road = new THREE.Mesh(roadGeo, roadMat);
  const rpos = RAVINE_BASE.clone().addScaledVector(LAND_SIDE, 24).addScaledVector(LAND_FD, 6);
  road.rotation.y = Math.atan2(-LAND_FD.z, LAND_FD.x);
  road.position.set(rpos.x, GROUND_Y + 0.065, rpos.z);
  road.receiveShadow = true;
  landingSite.add(road);
  // distant water band (the Volga lies beyond the fields toward Saratov)
  const volgaGeo = new THREE.PlaneGeometry(900, 140); volgaGeo.rotateX(-Math.PI / 2);
  const volga = new THREE.Mesh(volgaGeo,
    new THREE.MeshStandardMaterial({ color: 0x6f8aa2, roughness: 0.16, metalness: 0.15, envMapIntensity: 1.6 }));
  const vpos = RAVINE_BASE.clone().addScaledVector(LAND_SIDE, 300).addScaledVector(LAND_FD, 40);
  volga.rotation.y = Math.atan2(-LAND_FD.z, LAND_FD.x);
  volga.position.set(vpos.x, GROUND_Y + 0.45, vpos.z);
  landingSite.add(volga);
}
/* dry steppe grass tufts (instanced crossed blades with alpha texture) */
{
  const c = document.createElement('canvas'); c.width = 64; c.height = 64;
  const g = c.getContext('2d');
  g.clearRect(0, 0, 64, 64);
  const rnd = rng32(90210);
  for (let i = 0; i < 26; i++) {
    const x0 = 6 + rnd() * 52, lean = (rnd() - 0.5) * 24, h = 26 + rnd() * 32;
    const shade = 150 + Math.floor(rnd() * 80);
    g.strokeStyle = `rgba(${shade},${Math.floor(shade * 0.88)},${Math.floor(shade * 0.60)},0.95)`;
    g.lineWidth = 1.3 + rnd() * 1.5;
    g.beginPath(); g.moveTo(x0, 64);
    g.quadraticCurveTo(x0 + lean * 0.4, 64 - h * 0.6, x0 + lean, 64 - h);
    g.stroke();
  }
  const gtex = new THREE.CanvasTexture(c); gtex.colorSpace = THREE.SRGBColorSpace;
  const plane = new THREE.PlaneGeometry(0.62, 0.50);
  plane.translate(0, 0.25, 0);
  const g2 = plane.clone(); g2.rotateY(Math.PI / 2);
  const merged = new THREE.BufferGeometry();
  // merge two planes
  const pa = plane.attributes.position.array, pb = g2.attributes.position.array;
  const ua = plane.attributes.uv.array, ub = g2.attributes.uv.array;
  const na = plane.attributes.normal.array, nb = g2.attributes.normal.array;
  const ia = plane.index.array, ib = g2.index.array;
  merged.setAttribute('position', new THREE.Float32BufferAttribute([...pa, ...pb], 3));
  merged.setAttribute('uv', new THREE.Float32BufferAttribute([...ua, ...ub], 2));
  merged.setAttribute('normal', new THREE.Float32BufferAttribute([...na, ...nb], 3));
  merged.setIndex([...ia, ...Array.from(ib, (v) => v + pa.length / 3)]);
  const gm = new THREE.MeshStandardMaterial({ map: gtex, alphaTest: 0.42, side: THREE.DoubleSide,
    roughness: 1, metalness: 0, color: 0xffffff, envMapIntensity: 0.0 });
  const N = 950;
  const inst = new THREE.InstancedMesh(merged, gm, N);
  const rnd2 = rng32(777);
  const dummy = new THREE.Object3D();
  const U = new THREE.Vector3(LAND_FD.x, 0, LAND_FD.z);
  const V = new THREE.Vector3(LAND_SIDE.x, 0, LAND_SIDE.z);
  let n = 0, guard = 0;
  const colr = new THREE.Color();
  while (n < N && guard < N * 8) {
    guard++;
    const u = (rnd2() - 0.5) * 150, v = (rnd2() - 0.5) * 150;
    const wx = LAND_CENTER.x + U.x * u + V.x * v, wz = LAND_CENTER.z + U.z * u + V.z * v;
    const du = wx - GAG_SITE.x, dz = wz - GAG_SITE.z;
    const lu = du * U.x + dz * U.z, lv = du * V.x + dz * V.z;
    if (lu * lu / (PLOW_RA * PLOW_RA) + lv * lv / (PLOW_RB * PLOW_RB) < 1.12) continue;
    if (Math.hypot(wx - LAND_SITE.x, wz - LAND_SITE.z) < 3.5) continue;
    if (Math.hypot(wx - GAG_SITE.x, wz - GAG_SITE.z) < 3.2) continue;
    const ds = (wx - RAVINE_BASE.x) * LAND_SIDE.x + (wz - RAVINE_BASE.z) * LAND_SIDE.z;
    const along = (wx - RAVINE_BASE.x) * LAND_FD.x + (wz - RAVINE_BASE.z) * LAND_FD.z;
    if (Math.abs(along) < 96 && Math.abs(ds - (Math.sin(along * 0.028) * 8 + Math.sin(along * 0.061 + 1.2) * 2.2)) < 12) continue;
    const y = GROUND_Y + 0.045 + terrainH(wx, wz);
    dummy.position.set(wx, y, wz);
    dummy.rotation.set(0, rnd2() * Math.PI * 2, 0);
    const sc = 0.55 + rnd2() * 0.85;
    dummy.scale.set(sc, sc * (0.8 + rnd2() * 0.5), sc);
    dummy.updateMatrix();
    inst.setMatrixAt(n, dummy.matrix);
    const tone = 0.72 + rnd2() * 0.4;
    colr.setRGB(tone * 1.02, tone * 0.96, tone * 0.80);
    inst.setColorAt(n, colr);
    n++;
  }
  inst.count = n;
  inst.instanceMatrix.needsUpdate = true;
  if (inst.instanceColor) inst.instanceColor.needsUpdate = true;
  inst.frustumCulled = false;
  landingSite.add(inst);
}


const dayTex = texLoader.load(TEX + 'earth_day.jpg'); dayTex.colorSpace = THREE.SRGBColorSpace;
const nightTex = texLoader.load(TEX + 'earth_night.jpg'); nightTex.colorSpace = THREE.SRGBColorSpace;
const cloudTex = texLoader.load(TEX + 'earth_clouds.png'); cloudTex.colorSpace = THREE.SRGBColorSpace;
const normTex = texLoader.load(TEX + 'earth_normal.jpg'); normTex.colorSpace = THREE.NoColorSpace;
for (const tx of [dayTex, nightTex, cloudTex, normTex]) tx.anisotropy = renderer.capabilities.getMaxAnisotropy();

const SUN_DIR = new THREE.Vector3(0.62, 0.55, 0.56).normalize();
const earthMat = new THREE.MeshStandardMaterial({
  map: dayTex, normalMap: normTex,
  normalScale: new THREE.Vector2(0.9, 0.9),
  roughness: 0.92, metalness: 0.0,
  emissive: 0xffffff, emissiveMap: nightTex, emissiveIntensity: 1.0,
  transparent: true, opacity: 0,
});
/* Only light the city lights on the night side - and give the day side a
   boost: the sun term alone runs through the Lambert 1/pi and ACES, which
   crushed a ~0.2-albedo steppe to murky grey at the intensity the vehicle
   looks right at. A plain three.js light cannot be scoped to one object,
   so the planet's extra daylight lives here instead. */
earthMat.onBeforeCompile = (sh) => {
  sh.uniforms.uSunW = { value: SUN_DIR };
  sh.uniforms.uDayBoost = { value: 0.75 };
  sh.vertexShader = sh.vertexShader
    .replace('#include <common>', '#include <common>\nvarying vec3 vWPos;')
    .replace('#include <worldpos_vertex>', '#include <worldpos_vertex>\n  vWPos = ( modelMatrix * vec4( transformed, 1.0 ) ).xyz;');
  sh.fragmentShader = sh.fragmentShader
    .replace('#include <common>', '#include <common>\nuniform vec3 uSunW;\nuniform float uDayBoost;\nvarying vec3 vWPos;')
    .replace('#include <emissivemap_fragment>',
      '#include <emissivemap_fragment>\n' +
      '  float ndl = dot( normalize( vWPos ), normalize( uSunW ) );\n' +
      '  totalEmissiveRadiance *= smoothstep( 0.10, -0.22, ndl );\n' +
      '  totalEmissiveRadiance += texture2D( map, vMapUv ).rgb * uDayBoost * smoothstep( 0.06, 0.38, ndl );');
};
const earthMesh = new THREE.Mesh(new THREE.SphereGeometry(1, 128, 64), earthMat);
earthGroup.add(earthMesh);

const cloudMat = new THREE.MeshStandardMaterial({
  map: cloudTex, transparent: true, opacity: 0, depthWrite: false, roughness: 1, metalness: 0,
});
const cloudMesh = new THREE.Mesh(new THREE.SphereGeometry(1, 96, 48), cloudMat);
cloudMesh.scale.setScalar(1.012);
earthGroup.add(cloudMesh);

/* limb glow */
const atmoMat = new THREE.ShaderMaterial({
  transparent: true, side: THREE.BackSide, depthWrite: false, fog: false,
  blending: THREE.AdditiveBlending,
  uniforms: { uSun: { value: SUN_DIR }, uOpacity: { value: 0 } },
  vertexShader: /* glsl */`
    varying vec3 vN; varying vec3 vV;
    void main() {
      vN = normalize( mat3( modelMatrix ) * normal );
      vec4 wp = modelMatrix * vec4( position, 1.0 );
      vV = normalize( cameraPosition - wp.xyz );
      gl_Position = projectionMatrix * viewMatrix * wp;
    }`,
  fragmentShader: /* glsl */`
    uniform vec3 uSun; uniform float uOpacity; varying vec3 vN; varying vec3 vV;
    void main() {
      float rim = pow( 1.0 - abs( dot( normalize( vN ), normalize( vV ) ) ), 2.6 );
      float lit = smoothstep( -0.45, 0.35, dot( normalize( vN ), normalize( uSun ) ) );
      vec3 col = mix( vec3( 0.10, 0.22, 0.55 ), vec3( 0.42, 0.66, 1.0 ), rim );
      gl_FragColor = vec4( col * rim * ( 0.35 + lit * 0.9 ), rim * uOpacity );
    }`,
});
const atmoMesh = new THREE.Mesh(new THREE.SphereGeometry(1, 96, 48), atmoMat);
atmoMesh.scale.setScalar(1.055);
earthGroup.add(atmoMesh);

/* ==================================================================== *
 *  rocket
 * ==================================================================== */
const rocket = new THREE.Group();          // gltf.scene gets added here
orbitPivot.add(rocket);
const parts = {};
const craftMats = [];              // SA/PA materials, charred on re-entry
let capsule = null, saModule = null, paModule = null;
const craftMeshes = new Set();            // SA/PA and all their sub-meshes
const paMeshes = new Set();               // instrument-module sub-meshes

new GLTFLoader().load(GLB, (gltf) => {
  rocket.add(gltf.scene);
  gltf.scene.traverse((o) => {
    if (!o.isMesh) return;
    o.castShadow = false; o.receiveShadow = false;
    /* the descent module is bare aluminium; tone the metal down so it does
       not go black at grazing angles in the orbital view */
    if ((o.name === 'Vostok_SA' || o.name === 'Vostok_PA') && o.material) {
      o.material.metalness = 0.5; o.material.roughness = 0.42;
      if (!craftMats.some((c) => c.m === o.material)) {
        craftMats.push({ m: o.material, color: o.material.color.clone() });
      }
    }
    parts[o.name] = o;
  });
  /* The spacecraft is a parent empty with an SA and PA under it, so that
     the instrument module can be jettisoned at 10:35 while the sphere
     flies on.  The app moves the parent; the parts map keeps the child
     meshes for the camera/visibility logic. */
  capsule = gltf.scene.getObjectByName('Vostok_Capsule');
  saModule = gltf.scene.getObjectByName('Vostok_SA');
  paModule = gltf.scene.getObjectByName('Vostok_PA');
  if (capsule) capsule.traverse((o) => { if (o.isMesh) craftMeshes.add(o); });
  if (paModule) paModule.traverse((o) => { if (o.isMesh) paMeshes.add(o); });
  /* Every strap-on drifts along its own radial direction.  The strap-on
     and its fin share the BOOSTER's centre as pivot so the pair rotates as
     one rigid body about the booster's middle, flaring nose-outward into
     the Korolev cross. */
  const boostCenters = {};
  for (let i = 1; i <= 4; i++) {
    const b = parts['Booster_' + i];
    if (!b || !b.geometry) continue;
    if (!b.geometry.boundingBox) b.geometry.computeBoundingBox();
    boostCenters[i] = b.geometry.boundingBox.getCenter(new THREE.Vector3());
  }
  for (const name in SEP) {
    if (SEP[name].kind !== 'booster') continue;
    const idx = parseInt(name.split('_')[1], 10);
    const c = boostCenters[idx];
    if (!c) continue;
    SEP[name].c = c.clone();
    SEP[name].ang = Math.atan2(c.z, c.x);
  }
  rocket.traverse((o) => { if (o.isMesh) o.frustumCulled = false; });
  ready = true;
  prewarmSmoke(T);
}, undefined, (err) => showErr('rocket: ' + err));

/* staging offsets, in the rocket's own frame */
const SEP = {};
for (let i = 1; i <= 4; i++) {
  SEP['Booster_' + i] = { t0: T_BOOST_SEP, kind: 'booster', ang: 0 };
  SEP['Fin_' + i] = { t0: T_BOOST_SEP, kind: 'booster', ang: 0 };
}
/* The shroud is two petals (left/right), jettisoned together at T+154 s. */
SEP['Payload_Fairing_L'] = { t0: T_FAIR_SEP, kind: 'fairingL' };
SEP['Payload_Fairing_R'] = { t0: T_FAIR_SEP, kind: 'fairingR' };
/* At T+299 s the whole Block A core shuts down and is left behind, taking
   the interstage truss with it.  There is no separate "Stage2": the core
   is one stage. */
SEP['Core_Stage1'] = { t0: T_CORE_SEP, kind: 'core' };
SEP['Lattice_Frame'] = { t0: T_CORE_SEP, kind: 'core' };
/* Block E is the last stage: it keeps burning to insertion and only lets
   the spacecraft go at T+688 s, handled by the inOrbit cutoff. */

/* ==================================================================== *
 *  exhaust: flame + smoke
 *
 *  The plume is two shader cones - a bright inner core with shock
 *  diamonds and a turbulent outer sheath. Both share one GLSL pair:
 *  the vertex stage wobbles the silhouette and blooms the cone wider
 *  as the air thins; the fragment stage layers FBM noise scrolling
 *  down the plume over a white-hot -> orange -> dull-red ramp, with a
 *  view-angle falloff so the volume reads bright through the middle.
 * ==================================================================== */
const exhaust = new THREE.Group();
scene.add(exhaust);   // re-posed onto the vehicle every frame

function flameMaterial(core, len, freq, slope) {
  return new THREE.ShaderMaterial({
    transparent: true, depthWrite: false,
    side: THREE.FrontSide,   // back faces double-add against the front ones
                             // and moire into a fishnet - front only, both
                             // layers
    blending: THREE.AdditiveBlending, fog: false,
    uniforms: {
      uTime: { value: 0 }, uT: { value: 0 },
      uWide: { value: 0 },              // 0 at the pad .. 1 near vacuum
      uCore: { value: core }, uLen: { value: len },
      /* interior-noise frequency, in cells per scene unit, scaled to the
         plume's girth: the fat main cone can carry fine turbulence, but a
         narrow nozzle jet needs a longer wavelength */
      uFreq: { value: freq },
      /* cone slope (base radius / length): lets the shader build the TRUE
         analytic cone normal - the mesh normals interpolate linearly across
         each quad and the two split triangles crease along the diagonal,
         which reads as a visible triangle lattice on the plume */
      uSlope: { value: slope },
    },
    vertexShader: /* glsl */`
      uniform float uTime; uniform float uWide; uniform float uLen; uniform float uSlope;
      varying vec2 vUv; varying vec3 vPos; varying vec3 vN; varying vec3 vMV;
      void main() {
        vUv = uv; vPos = position;
        /* a plain smooth cone: turbulence lives in the fragment stage, and
           the vacuum bloom is a mesh scale (the normalMatrix keeps normals
           correct under non-uniform scaling - displacing vertices here
           without recomputing normals read as a triangle grid) */
        vec3 nModel = normalize( vec3( position.x, uSlope * length( position.xz ), position.z ) );
        vec4 mv = modelViewMatrix * vec4( position, 1.0 );
        vMV = mv.xyz;
        vN = normalize( normalMatrix * nModel );
        gl_Position = projectionMatrix * mv;
      }`,
    fragmentShader: /* glsl */`
      uniform float uTime; uniform float uT; uniform float uWide; uniform float uCore; uniform float uLen; uniform float uFreq;
      varying vec2 vUv; varying vec3 vPos; varying vec3 vN; varying vec3 vMV;
      float hash( vec3 p ) {
        p = fract( p * 0.3183099 + vec3( 0.1, 0.17, 0.13 ) );
        p *= 17.0;
        return fract( p.x * p.y * p.z * ( p.x + p.y + p.z ) );
      }
      /* gradient (Perlin) noise: quintic interpolation keeps the field
         C2-smooth, so no interpolation creases show under additive blending */
      vec3 hash3( vec3 p ) {
        p = vec3( dot( p, vec3( 127.1, 311.7, 74.7 ) ),
                  dot( p, vec3( 269.5, 183.3, 246.1 ) ),
                  dot( p, vec3( 113.5, 271.9, 124.6 ) ) );
        return fract( sin( p ) * 43758.5453123 ) * 2.0 - 1.0;
      }
      float noise( vec3 p ) {
        vec3 i = floor( p ), f = fract( p );
        vec3 u = f * f * f * ( f * ( f * 6.0 - 15.0 ) + 10.0 );
        return 1.6 * mix(
          mix( mix( dot( hash3( i ), f ),
                    dot( hash3( i + vec3( 1,0,0 ) ), f - vec3( 1,0,0 ) ), u.x ),
               mix( dot( hash3( i + vec3( 0,1,0 ) ), f - vec3( 0,1,0 ) ),
                    dot( hash3( i + vec3( 1,1,0 ) ), f - vec3( 1,1,0 ) ), u.x ), u.y ),
          mix( mix( dot( hash3( i + vec3( 0,0,1 ) ), f - vec3( 0,0,1 ) ),
                    dot( hash3( i + vec3( 1,0,1 ) ), f - vec3( 1,0,1 ) ), u.x ),
               mix( dot( hash3( i + vec3( 0,1,1 ) ), f - vec3( 0,1,1 ) ),
                    dot( hash3( i + vec3( 1,1,1 ) ), f - vec3( 1,1,1 ) ), u.x ), u.y ), u.z );
      }
      float fbm( vec3 p ) {
        float v = 0.0, a = 0.5;
        /* each octave is rotated AND shifted so the lattices never align:
           a plain summed value/gradient field shows its cell grid as a
           regular diamond pattern at plume brightness */
        mat3 R = mat3( 0.8, 0.6, 0.0, -0.6, 0.8, 0.0, 0.0, 0.0, 1.0 );
        for ( int i = 0; i < 6; i++ ) {
          v += a * noise( p );
          p = R * p * 2.13 + vec3( 1.7, 9.2, 4.3 );
          a *= 0.55;
        }
        return v;
      }
      void main() {
        /* position-based, not vUv - ConeGeometry flips v (1 at the apex) */
        float t = clamp( -vPos.y / uLen, 0.0, 1.0 );      // 0 nozzle .. 1 tail
        vec3 N = normalize( vN );
        vec3 V = normalize( -vMV );
        float limbRaw = max( dot( N, V ), 0.0 );
        float limb = pow( limbRaw, 0.65 );                 // bright through the middle
        /* FBM scrolling down the plume, sampled on the position itself:
           seamless around the axis with no atan singularity at the tip,
           which is what fishnetted the narrow nozzle jets */
        float scroll = uTime * ( 2.2 + uCore * 1.6 );
        float n  = fbm( vec3( vPos.x, vPos.y * 1.4 + scroll * 6.0, vPos.z ) * uFreq );
        /* the FBM stays an interior shimmer AND drives the fringe: the
           silhouette fade below is modulated by the same noise, so the
           plume boundary boils instead of sitting as a hard cone edge */
        float edgeW = mix( 0.22, 0.08, uCore ) * ( 0.75 + 0.5 * n );
        float edge = smoothstep( 0.0, edgeW, limbRaw );    // 0 AT the silhouette
        float body = smoothstep( 0.0, 0.05, t ) * ( 1.0 - 0.3 * t )
                   * edge * ( 0.78 + 0.3 * n );
        /* shock diamonds just downstream of the nozzles */
        float dia = exp( -t * ( 6.0 - uCore * 2.0 ) )
                  * pow( 0.5 + 0.5 * sin( t * ( 30.0 - uCore * 8.0 ) - 1.0 ), 2.0 );
        /* white-hot -> yellow -> orange -> dull red */
        vec3 col = mix( vec3( 1.00, 0.98, 0.92 ), vec3( 1.00, 0.85, 0.52 ), smoothstep( 0.02, 0.20, t ) );
        col = mix( col, vec3( 1.00, 0.55, 0.20 ), smoothstep( 0.18, 0.50, t ) );
        col = mix( col, vec3( 0.60, 0.25, 0.09 ), smoothstep( 0.45, 0.95, t ) );
        col = mix( col, vec3( 1.00, 0.97, 0.88 ), dia * ( 0.30 + 0.55 * uCore ) );
        float a  = body * mix( 0.65, 1.00, uCore ) * ( 1.0 - 0.22 * uWide );
        a += dia * limb * mix( 0.15, 0.40, uCore );
        a += ( 1.0 - smoothstep( 0.0, 0.12, t ) ) * limb * mix( 0.30, 0.60, uCore );
        /* ragged, animated tail: the cutoff threshold wanders with the
           noise, so the plume ends in tongues of flame and the base rim
           never shows as a hard circle */
        a *= 1.0 - smoothstep( 0.55, 1.05, t + 0.15 * n );
        gl_FragColor = vec4( col * ( 1.0 + dia * 0.9 ) * uT, a * uT * 1.5 );
        /* a ShaderMaterial skips the built-in tone mapping and sRGB encode -
           without these the plume renders at a fraction of its brightness */
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
}
/* A slightly truncated cone instead of ConeGeometry: ConeGeometry's apex
   ring collapses 37 vertices onto one point, and the degenerate ring
   mis-rasterises as an alternating-triangle lattice under additive
   blending. A tiny top radius keeps the silhouette identical and renders
   clean. */
function flameCone(r, len, radSeg, hSeg) {
  return new THREE.CylinderGeometry(Math.max(0.02, r * 0.015), r, len, radSeg, hSeg, true);
}
/* Wide enough to cover the four booster nozzles as well as the core. */
const FLAME_LEN = 28;                       // most of the vehicle's length
const FLAME_R = 3.6;
const flameGeo = flameCone(FLAME_R, FLAME_LEN, 48, 24);
flameGeo.translate(0, -FLAME_LEN / 2, 0);   // apex at y=0, plume hanging down
const flameMat = flameMaterial(0, FLAME_LEN, 0.35, FLAME_R / FLAME_LEN);
const flame = new THREE.Mesh(flameGeo, flameMat);
flame.renderOrder = 21;                     // after the smoke: the plume must
exhaust.add(flame);                         // ADD its light over the cloud
/* the hot inner core - narrower, whiter, diamonds at full strength */
const CORE_LEN = 9.0;
const coreGeo = flameCone(2.0, CORE_LEN, 32, 16);
coreGeo.translate(0, -CORE_LEN / 2, 0);
const coreMat = flameMaterial(1, CORE_LEN, 0.6, 2.0 / CORE_LEN);
const flameCore = new THREE.Mesh(coreGeo, coreMat);
flameCore.renderOrder = 20;
exhaust.add(flameCore);
/* the four strap-on nozzles burn alongside the core until they drop at
   T+119 s - one small plume per booster, on the booster's own axis */
const BOOSTER_LEN = 15;
const boosterGeo = flameCone(1.7, BOOSTER_LEN, 32, 14);
boosterGeo.translate(0, -BOOSTER_LEN / 2, 0);
const boosterMat = flameMaterial(0, BOOSTER_LEN, 0.5, 1.7 / BOOSTER_LEN);
const boosterFlames = [];
for (const [bx, bz] of [[2.775, 0], [0, -2.775], [-2.775, 0], [0, 2.775]]) {
  const m = new THREE.Mesh(boosterGeo, boosterMat);
  m.position.set(bx, 0.02, bz);
  /* each jet flares a few degrees outward, the way the strap-on plumes do */
  const ang = Math.atan2(bz, bx);
  const tip = new THREE.Vector3(-Math.sin(ang), 0, Math.cos(ang));
  m.setRotationFromQuaternion(new THREE.Quaternion().setFromAxisAngle(tip, 0.12));
  m.scale.set(1.15, 1, 1.15);         // a touch wider: the edge fade thins it
  m.renderOrder = 21;
  exhaust.add(m);
  boosterFlames.push(m);
}
/* the RD-108's four vernier chambers: small steering jets angled out from
   the core, burning through the whole core-stage burn */
const VER_LEN = 4.5;
const verGeo = flameCone(0.55, VER_LEN, 24, 8);
verGeo.translate(0, -VER_LEN / 2, 0);
const verMat = flameMaterial(1, VER_LEN, 1.0, 0.55 / VER_LEN);
const vernierFlames = [];
for (const ang of [Math.PI / 4, 3 * Math.PI / 4, 5 * Math.PI / 4, 7 * Math.PI / 4]) {
  const m = new THREE.Mesh(verGeo, verMat);
  m.position.set(Math.cos(ang) * 1.26, 0.72, Math.sin(ang) * 1.26);
  const tip = new THREE.Vector3(-Math.sin(ang), 0, Math.cos(ang));
  m.setRotationFromQuaternion(new THREE.Quaternion().setFromAxisAngle(tip, 0.55));
  m.renderOrder = 21;
  m.visible = false;
  exhaust.add(m);
  vernierFlames.push(m);
}
/* the Block-E's RD-0109, hot-staged through the open truss at ~T+294 s and
   burning to orbital insertion at T+676 s. The nozzle sits up at the
   Block-E's base, but once the core is gone the visible jet issues from
   the bottom of the remaining stack (the Block E nozzle at y ~ 28.6). */
const BLE_LEN = 14;
const bleGeo = flameCone(1.6, BLE_LEN, 32, 14);
bleGeo.translate(0, -BLE_LEN / 2, 0);
const bleMat = flameMaterial(1, BLE_LEN, 0.55, 1.6 / BLE_LEN);
const bleFlame = new THREE.Mesh(bleGeo, bleMat);
bleFlame.position.set(0, 28.55, 0);
bleFlame.renderOrder = 21;
bleFlame.visible = false;
exhaust.add(bleFlame);

function puffTexture() {
  /* multi-lobe billow: sunlit warm billows upper-left, cooler shaded
     underside lower-right, so sprites read as clouds rather than discs */
  const s = 128, c = document.createElement('canvas'); c.width = c.height = s;
  const g = c.getContext('2d');
  const lobes = [
    [64, 62, 46, 1.0], [46, 54, 34, 0.9], [82, 56, 34, 0.9], [60, 84, 34, 0.72],
    [84, 82, 26, 0.62], [40, 78, 24, 0.62], [64, 40, 26, 0.8],
  ];
  for (const [x, y, r, a] of lobes) {
    const rg = g.createRadialGradient(x, y, r * 0.05, x, y, r);
    rg.addColorStop(0, `rgba(255,255,255,${0.88 * a})`);
    rg.addColorStop(0.55, `rgba(250,250,248,${0.42 * a})`);
    rg.addColorStop(1, 'rgba(245,245,243,0)');
    g.fillStyle = rg; g.beginPath(); g.arc(x, y, r, 0, Math.PI * 2); g.fill();
  }
  g.globalCompositeOperation = 'source-atop';
  const sh = g.createLinearGradient(24, 18, 108, 122);
  sh.addColorStop(0, 'rgba(255,252,244,0.38)');
  sh.addColorStop(0.5, 'rgba(255,255,255,0)');
  sh.addColorStop(1, 'rgba(86,104,134,0.66)');
  g.fillStyle = sh; g.fillRect(0, 0, s, s);
  g.globalCompositeOperation = 'source-over';
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}
const puffTex = puffTexture();

/* Bright exhaust core. depthTest is off on purpose: the plume fires down
   into the pad's flame trench, so without this the whole exhaust is hidden
   behind the deflector. */
const glowMat = new THREE.SpriteMaterial({
  map: puffTex, transparent: true, depthWrite: false, depthTest: false,
  blending: THREE.AdditiveBlending, color: new THREE.Color(1.0, 0.70, 0.32),
  opacity: 0,
});
const glow = new THREE.Sprite(glowMat);
/* the pyrotechnic flash fired when the spacecraft separates at T+688 s,
   plus a real light so the hardware catches it */
const sepFlashMat = new THREE.SpriteMaterial({
  map: puffTex, transparent: true, depthWrite: false, depthTest: false,
  blending: THREE.AdditiveBlending, color: new THREE.Color(1.0, 0.82, 0.5), opacity: 0,
});
const sepFlash = new THREE.Sprite(sepFlashMat);
sepFlash.renderOrder = 24;
exhaust.add(sepFlash);
const sepLight = new THREE.PointLight(0xffd9a0, 0, 2500, 2);
sepLight.position.set(0, -4.5, 0);
exhaust.add(sepLight);
glow.renderOrder = 22;
exhaust.add(glow);
/* flame-trench mouth glow + two flickering lights that rake the pad,
   block, gantry trusses and apron while the engines are at full thrust */
const mouthGlowMat = new THREE.SpriteMaterial({
  map: puffTex, transparent: true, depthWrite: false, depthTest: true,
  blending: THREE.AdditiveBlending, color: new THREE.Color(1.0, 0.42, 0.12), opacity: 0,
});
const mouthGlow = new THREE.Sprite(mouthGlowMat);
mouthGlow.visible = false; mouthGlow.renderOrder = 22;
scene.add(mouthGlow);
const padLightA = new THREE.PointLight(0xffb066, 0, 190, 2);
const padLightB = new THREE.PointLight(0xffcf9a, 0, 150, 2);
scene.add(padLightA, padLightB);
/* staging flashes: one sharp pulse of vapour and pyrotechnic light at each
   separation - the "crown" of the Korolev cross at strap-on release, the
   shroud's jettison charge, and the core letting go. Posed in the vehicle
   frame (a child of exhaust), so they ride the gravity turn. */
const stageFlashes = [];
for (const [sy, sc] of [[17, 10], [35.5, 7], [28.5, 8]]) {
  const mat = new THREE.SpriteMaterial({
    map: puffTex, transparent: true, depthWrite: false, depthTest: false,
    blending: THREE.AdditiveBlending, color: new THREE.Color(1.0, 0.85, 0.55),
    opacity: 0,
  });
  const sp = new THREE.Sprite(mat);
  sp.position.set(0, sy, 0);
  sp.scale.setScalar(sc);
  sp.renderOrder = 23;
  sp.visible = false;
  exhaust.add(sp);
  stageFlashes.push({ sp, mat });
}
/* short flash envelope around a staging instant */
const flareAt = (t0, t) => sstep(t0 - 0.002, t0 + 0.004, t) *
                          (1 - sstep(t0 + 0.015, t0 + 0.055, t));
/* ==================================================================== *
 *  landing: retro plume, re-entry plasma glow, parachute
 *
 *  Unlike the ascent effects these are posed from the capsule's own
 *  blended world position (vehPos after the landing blend), not from the
 *  exhaust group's orbital frame - the descent leaves that frame behind.
 * ==================================================================== */
/* the TDU-1 retro engine: a short, tight kerolox jet firing FORWARD along
   the velocity vector while the capsule flies tail-first */
const RETRO_LEN = 9;
const retroGeo = flameCone(1.0, RETRO_LEN, 24, 12);
retroGeo.translate(0, -RETRO_LEN / 2, 0);
const retroMat = flameMaterial(1, RETRO_LEN, 0.6, 1.0 / RETRO_LEN);
const retroFlame = new THREE.Mesh(retroGeo, retroMat);
retroFlame.renderOrder = 21;
retroFlame.visible = false;
scene.add(retroFlame);
/* re-entry plasma: 3D paraboloid bow-shock sheath + outer ionized wake wrapping
   tightly around the visible charred Vostok SA sphere (local -Y = leading nose,
   local +Y = trailing wake) */
function makePlasmaSheath(rCap, yNose, yTail, rTail, outer) {
  const seg = 48, rings = 24;
  const pos = [], uvs = [], idx = [];
  pos.push(0, yNose, 0);
  uvs.push(0, 0.5);
  for (let ir = 1; ir <= rings; ir++) {
    const u = ir / rings;
    let y, r;
    if (u < 0.35) {
      const th = (u / 0.35) * (Math.PI * 0.5);
      y = yNose + rCap * (1 - Math.cos(th));
      r = rCap * Math.sin(th);
    } else {
      const w = (u - 0.35) / 0.65;
      y = (yNose + rCap) + (yTail - (yNose + rCap)) * Math.pow(w, 1.15);
      r = lerp(rCap, rTail, Math.pow(w, 0.72));
    }
    for (let ia = 0; ia < seg; ia++) {
      const a = 2 * Math.PI * ia / seg;
      pos.push(r * Math.cos(a), y, r * Math.sin(a));
      uvs.push(u, ia / seg);
    }
  }
  for (let ia = 0; ia < seg; ia++) idx.push(0, 1 + (ia + 1) % seg, 1 + ia);
  for (let ir = 0; ir < rings - 1; ir++) {
    const a0 = 1 + ir * seg, a1 = 1 + (ir + 1) * seg;
    for (let ia = 0; ia < seg; ia++) {
      const ia2 = (ia + 1) % seg;
      idx.push(a0 + ia, a0 + ia2, a1 + ia2, a0 + ia, a1 + ia2, a1 + ia);
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  geo.setIndex(idx);
  geo.computeVertexNormals();
  const mat = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, side: THREE.DoubleSide,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uTime: { value: 0 }, uPow: { value: 0 }, uOuter: { value: outer ? 1.0 : 0.0 },
    },
    vertexShader: `
      varying vec2 vUv; varying vec3 vNrm; varying vec3 vView;
      void main() {
        vUv = uv;
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        vNrm = normalize(normalMatrix * normal);
        vView = normalize(-mv.xyz);
        gl_Position = projectionMatrix * mv;
      }`,
    fragmentShader: `
      uniform float uTime, uPow, uOuter;
      varying vec2 vUv; varying vec3 vNrm; varying vec3 vView;
      float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
      float vnoise(vec2 p){
        vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f);
        return mix(mix(hash(i), hash(i+vec2(1,0)), f.x),
                   mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), f.x), f.y);
      }
      void main() {
        float u = vUv.x;
        float ang = vUv.y * 6.28318;
        // Flowing hypersonic plasma streaks from nose (u=0) -> wake (u=1)
        float n1 = vnoise(vec2(u * 6.5 - uTime * (uOuter > 0.5 ? 7.0 : 5.2), sin(ang) * 3.0 + cos(ang) * 3.0));
        float n2 = vnoise(vec2(u * 14.0 - uTime * 9.5, ang * 2.5));
        float streak = mix(0.55, 1.35, n1 * 0.65 + n2 * 0.35);
        // Fresnel rim glow so the charred Vostok SA sphere stays clearly visible inside
        float ndv = abs(dot(normalize(vNrm), normalize(vView)));
        float fresnel = pow(1.0 - ndv, uOuter > 0.5 ? 1.6 : 1.35);
        float noseCap = smoothstep(0.24, 0.0, u) * (uOuter > 0.5 ? 0.45 : 0.88);
        float axial = smoothstep(1.0, 0.15, u);
        float alpha = (mix(0.08, 0.92, fresnel) + noseCap) * axial * streak * uPow * (uOuter > 0.5 ? 0.55 : 0.92);
        // Color: blazing white-yellow stagnation nose -> fiery orange sheath -> deep crimson-violet wake
        vec3 cNose = vec3(1.0, 0.95, 0.78);
        vec3 cMid  = vec3(1.0, 0.36, 0.04);
        vec3 cTail = uOuter > 0.5 ? vec3(0.48, 0.07, 0.14) : vec3(0.75, 0.12, 0.02);
        vec3 col = mix(cNose, cMid, smoothstep(0.02, 0.32, u));
        col = mix(col, cTail, smoothstep(0.38, 0.92, u));
        gl_FragColor = vec4(col * (1.2 + 0.5 * noseCap), clamp(alpha, 0.0, 0.95));
      }`,
  });
  const m = new THREE.Mesh(geo, mat);
  m.renderOrder = outer ? 23 : 24;
  m.visible = false;
  scene.add(m);
  return m;
}
const plasmaSheath = makePlasmaSheath(1.28, -1.30, 3.8, 1.78, false);
const plasmaWake = makePlasmaSheath(1.46, -1.48, 6.8, 2.55, true);
const plasmaLight = new THREE.PointLight(0xff8840, 0, 300, 2);
scene.add(plasmaLight);
/* --- parachutes ------------------------------------------------------- *
 * The descent module came down under a WHITE canopy (Gagarin saw "a white
 * parachute and next to it a black, charred ball").  Gagarin's own PS-6415
 * system was ORANGE; the main canopy opened almost immediately after
 * ejection and the reserve canopy also deployed a little later, so he
 * landed under two canopies. */
function chuteTexture(orange, gores) {
  const goreWidth = 32;
  const c = document.createElement('canvas'); c.width = gores * goreWidth; c.height = 64;
  const g = c.getContext('2d');
  for (let i = 0; i < gores; i++) {
    g.fillStyle = orange ? (i % 2 ? '#de5a18' : '#efe9dd') : (i % 2 ? '#e4e0d6' : '#f5f2eb');
    g.fillRect(i * goreWidth, 0, goreWidth, 64);
  }
  g.strokeStyle = 'rgba(70,60,50,0.24)'; g.lineWidth = 1.6;
  for (let i = 0; i <= gores; i++) {
    g.beginPath(); g.moveTo(i * goreWidth, 0); g.lineTo(i * goreWidth, 64); g.stroke();
  }
  const sg = g.createLinearGradient(0, 0, 0, 64);
  sg.addColorStop(0, 'rgba(40,35,30,0.14)'); sg.addColorStop(0.5, 'rgba(255,255,255,0)');
  sg.addColorStop(1, 'rgba(40,35,30,0.20)');
  g.fillStyle = sg; g.fillRect(0, 0, c.width, 64);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = THREE.RepeatWrapping;
  return t;
}
function makeChute(radius, orange, linesN, lineLen) {
  const g = new THREE.Group();
  const capAng = Math.PI * 0.40;
  const geo = new THREE.SphereGeometry(radius, linesN * 4, 16, 0, Math.PI * 2, 0, capAng);
  const pos = geo.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
    const ang = Math.atan2(z, x), r = Math.hypot(x, z);
    const f = r / (radius * Math.sin(capAng));
    // scalloped rim between the gores + slight gore billow
    const sc = 1 + 0.020 * Math.cos(ang * linesN) * f * f + 0.010 * Math.cos(ang * linesN * 0.5) * f;
    pos.setXYZ(i, x * sc, y + radius * 0.035 * Math.cos(ang * linesN) * f * f, z * sc);
  }
  geo.computeVertexNormals();
  const mat = new THREE.MeshStandardMaterial({
    map: chuteTexture(orange, linesN), side: THREE.DoubleSide, roughness: 0.93, metalness: 0,
    transparent: true, envMapIntensity: 0.35,
  });
  const rimOffset = radius * Math.cos(capAng);
  const dome = new THREE.Mesh(geo, mat);
  // group origin = riser / harness attachment at y = 0; fabric rim sits lineLen above it
  dome.position.y = lineLen - rimOffset;
  dome.castShadow = true;
  g.add(dome);
  const apexY = radius * (1 - Math.cos(capAng));
  const rimR = radius * Math.sin(capAng);
  const linePts = [];
  for (let i = 0; i < linesN; i++) {
    const a = (i / linesN) * Math.PI * 2;
    const sc = 1.030 - 0.020 * (i % 2);
    const rimY = lineLen + radius * 0.035;
    const rr = 0.12;
    linePts.push(Math.cos(a) * rimR * sc, rimY, Math.sin(a) * rimR * sc,
                 Math.cos(a) * rr, 0, Math.sin(a) * rr);
  }
  const lineGeo = new THREE.BufferGeometry();
  lineGeo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(linePts), 3));
  const lines = new THREE.LineSegments(lineGeo,
    new THREE.LineBasicMaterial({ color: orange ? 0xd9c9b4 : 0xd0cdc5, transparent: true }));
  g.add(lines);
  g.userData = { dome, lines, apexY, rimR, lineLen, rimOffset, basePos: pos.array.slice(), draped: false };
  g.visible = false;
  scene.add(g);
  return g;
}
const chute = makeChute(12.0, false, 18, 11.0);       // SA: white main canopy
const gagChute = makeChute(4.2, true, 16, 3.9);        // Gagarin's orange main canopy
const gagReserve = makeChute(2.8, true, 14, 8.4);      // reserve canopy rides high above the main one

/* Deflating canopy: the dome is squashed almost flat while radial folds
   spread outward through the cloth, so a landed parachute lies as a
   wrinkled heap of fabric on the steppe instead of a standing balloon.
   collapse = 0 restores the inflated canopy (needed when seeking back). */
function drapeCanopy(group, collapse, seed) {
  const ud = group.userData;
  const pos = ud.dome.geometry.attributes.position;
  if (collapse <= 0.002) {
    if (ud.draped) {
      pos.array.set(ud.basePos); pos.needsUpdate = true;
      ud.dome.geometry.computeVertexNormals(); ud.draped = false;
    }
    return;
  }
  ud.draped = true;
  const base = ud.basePos, c = collapse;
  const ro = ud.rimOffset;
  const rmax = ud.rimR, rscale = 1 / Math.max(0.5, rmax * 0.16);
  for (let i = 0; i < pos.count; i++) {
    const x = base[i * 3], yr = base[i * 3 + 1] - ro, z = base[i * 3 + 2];
    const r = Math.hypot(x, z), ang = Math.atan2(z, x), f = r / rmax;
    // radial wrinkles (irregular, modest) + flattened crown + a soft bunched
    // mound of fabric; the rim settles onto the soil
    const wr = 1 + c * f * (0.085 * Math.sin(ang * 5 + seed) +
                            0.050 * Math.sin(ang * 9 + seed * 2.1) +
                            0.035 * Math.sin(ang * 13 + seed * 0.7));
    const mound = 0.42 * Math.pow(Math.max(0, 1 - f * 0.95), 1.6);
    let yf = yr * (1 - 0.90 * c);
    yf += c * (mound +
               0.11 * Math.sin(ang * 4 + r * rscale * 2.1 + seed) * f +
               0.07 * Math.sin(x * 0.75 + seed * 1.3) * Math.cos(z * 0.70 - seed * 0.8) * f);
    pos.setXYZ(i, x * wr * (1 + 0.04 * c), ro + Math.max(0.004, yf), z * wr * (1 - 0.07 * c));
  }
  pos.needsUpdate = true;
  ud.dome.geometry.computeVertexNormals();
}

/* soft contact shadows make the final ground contact readable - without
   them the capsule and Gagarin can look as if they hover over the steppe
   even when their geometry is exactly on it */
const shadowTex = (() => {
  const c = document.createElement('canvas'); c.width = c.height = 128;
  const g = c.getContext('2d');
  const rg = g.createRadialGradient(64, 64, 2, 64, 64, 64);
  rg.addColorStop(0, 'rgba(0,0,0,0.7)');
  rg.addColorStop(0.55, 'rgba(0,0,0,0.32)');
  rg.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = rg; g.fillRect(0, 0, 128, 128);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  return t;
})();
function contactShadow(size) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(size, size),
    new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false, opacity: 0,
      polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }));
  m.rotation.x = -Math.PI / 2;
  m.renderOrder = 2;
  scene.add(m);
  return m;
}
const capsuleShadow = contactShadow(1);
const gagShadow = contactShadow(1);
capsuleShadow.visible = gagShadow.visible = false;
/* the cosmonaut himself: Gagarin in his SK-1 suit (tools/build_cosmonaut.py) */
let cosmonaut = null;
const gagBones = {};
new GLTFLoader().load('./assets/gagarin.glb', (g) => {
  cosmonaut = g.scene;
  cosmonaut.visible = false;
  cosmonaut.traverse((o) => {
    if (o.isBone) {
      gagBones[o.name] = o;
      o.userData.restQuaternion = o.quaternion.clone();
      o.userData.restPosition = o.position.clone();
    }
    if (!o.isMesh) return;
    o.frustumCulled = false;
    o.castShadow = true;
    const mats = Array.isArray(o.material) ? o.material : [o.material];
    for (const m of mats) {
      if (!m) continue;
      if (m.isMeshStandardMaterial) m.envMapIntensity = 0.55;
      const mn = m.name || '';
      if (mn.indexOf('Visor') >= 0) {
        m.transparent = true; m.opacity = 0.24; m.depthWrite = false;
        m.envMapIntensity = 1.6; m.roughness = 0.04;
      } else if (mn.indexOf('Mirror') >= 0) {
        m.envMapIntensity = 1.6;
      }
    }
  });
  scene.add(cosmonaut);
}, undefined, (err) => showErr('cosmonaut: ' + err));

const _rigQ = new THREE.Quaternion();
const _rigAx = new THREE.Vector3();
function rotBoneModelAxis(b, ax, ay, az, angle) {
  if (!b || !angle) return;
  _rigAx.set(ax, ay, az).applyQuaternion(_rigQ.copy(b.userData.restQuaternion).invert()).normalize();
  b.quaternion.multiply(_rigQ.setFromAxisAngle(_rigAx, angle));
}

function poseCosmonautRig(t) {
  const bone = (name) => gagBones[name] || gagBones[name.replace('.', '')];
  const seated = 1 - sstep(T_SEAT_SEP, T_SEAT_SEP + 0.003, t);
  for (const b of Object.values(gagBones)) {
    b.quaternion.copy(b.userData.restQuaternion);
    b.position.copy(b.userData.restPosition);
  }
  const breath = Math.sin(NOW * 1.55) * 0.014;
  bone('Spine')?.scale.set(1 + breath, 1 + breath * 0.5, 1 + breath * 0.6);
  bone('Spine')?.rotateX(-0.08 * seated + Math.sin(NOW * 1.55) * 0.015);
  bone('Spine')?.rotateY(Math.sin(NOW * 0.35) * 0.030);
  for (const [sx, side] of [[1, 'L'], [-1, 'R']]) {
    bone(`Thigh.${side}`)?.rotateX(-1.28 * seated);
    bone(`Shin.${side}`)?.rotateX(1.28 * seated);
    bone(`Foot.${side}`)?.rotateX(0.10 * seated);
    bone(`UpperArm.${side}`)?.rotateX(-0.18 * seated + Math.sin(NOW * 0.65 + sx) * 0.05);
    bone(`Forearm.${side}`)?.rotateX(-0.32 * seated + Math.sin(NOW * 0.85 + sx * 0.8) * 0.09);
    bone(`Hand.${side}`)?.rotateX(Math.sin(NOW * 1.1 + sx) * 0.08);
  }
  const visorOpen = sstep(T_GAG_TOUCH + 0.002, T_GAG_TOUCH + 0.010, t);
  rotBoneModelAxis(bone('Visor'), 1, 0, 0, -1.32 * visorOpen);
  bone('Head')?.rotateY(Math.sin(NOW * 0.55) * 0.16 + Math.sin(NOW * 1.15 + 0.7) * 0.06);
  bone('Head')?.rotateX(Math.sin(NOW * 0.72 + 0.4) * 0.08);
  bone('Head')?.rotateZ(Math.sin(NOW * 0.48 + 1.1) * 0.055);
  const eyeYaw = Math.sin(NOW * 0.95 + 0.5) * 0.14 + Math.sin(NOW * 2.1) * 0.06;
  const eyePitch = Math.sin(NOW * 0.8 + 1.2) * 0.07;
  const blinkPhase = (NOW * 0.27 + 0.15) % 1.0;
  const blink = blinkPhase < 0.065 ? Math.sin(Math.PI * blinkPhase / 0.065) : 0;
  for (const side of ['L', 'R']) {
    rotBoneModelAxis(bone(`Eye.${side}`), 0, 1, 0, eyeYaw);
    rotBoneModelAxis(bone(`Eye.${side}`), 1, 0, 0, eyePitch);
    rotBoneModelAxis(bone(`Eyelid.${side}`), 1, 0, 0, 0.88 * blink);
  }
}

/* ejection seat with its small stabilising drogue: Gagarin left the SA in
   the seat at ~7 km and the seat dropped away at ~4 km, leaving him under
   the main canopy (his report, 13 April 1961) */
const ejectSeat = new THREE.Group();
{
  const gm = new THREE.MeshStandardMaterial({ color: 0x39473b, roughness: 0.72, metalness: 0.2 });
  const dm = new THREE.MeshStandardMaterial({ color: 0x1c1e20, roughness: 0.8, metalness: 0.3 });
  const addB = (w, h, d, x, y, z, mat) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
    m.position.set(x, y, z); m.castShadow = true; ejectSeat.add(m); return m;
  };
  addB(0.50, 0.72, 0.08, 0, 0.50, -0.29, gm);       // back (clear of pack)
  addB(0.28, 0.22, 0.09, 0, 1.12, -0.30, dm);       // headrest (clear of helmet)
  addB(0.06, 0.62, 0.07, -0.26, 0.38, -0.24, dm);
  addB(0.06, 0.62, 0.07, 0.26, 0.38, -0.24, dm);
  ejectSeat.visible = false;
  scene.add(ejectSeat);
}
// Twin solid-fuel ejection seat rocket booster plumes (under the seat)
const seatFlameMat = flameMaterial(0.32, 2.2, 0.45, 0.5);
const seatFlames = [-0.15, 0.15].map((sx) => {
  const g = new THREE.CylinderGeometry(0.11, 0.28, 2.2, 16, 1, true);
  g.translate(0, -1.1, 0);
  const m = new THREE.Mesh(g, seatFlameMat);
  m.position.set(sx, 0.04, -0.20);
  m.renderOrder = 22;
  m.visible = false;
  ejectSeat.add(m);
  return m;
});
// Jettisonable Vostok Hatch #1 + dark open hatchway + pyrotechnic bolt flash
const saHatch = new THREE.Mesh(
  new THREE.SphereGeometry(1.155, 20, 12, 0, Math.PI * 2, 0, 0.44),
  new THREE.MeshStandardMaterial({ color: 0x1c1a19, roughness: 0.78, metalness: 0.25, side: THREE.DoubleSide })
);
saHatch.visible = false;
scene.add(saHatch);
const saHatchHole = new THREE.Mesh(
  new THREE.CircleGeometry(0.49, 24),
  new THREE.MeshBasicMaterial({ color: 0x050506, side: THREE.DoubleSide })
);
saHatchHole.visible = false;
scene.add(saHatchHole);
const ejectFlashMat = new THREE.SpriteMaterial({
  map: puffTex, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
  color: new THREE.Color(1.0, 0.76, 0.32), opacity: 0,
});
const ejectFlash = new THREE.Sprite(ejectFlashMat);
ejectFlash.renderOrder = 25;
ejectFlash.visible = false;
scene.add(ejectFlash);
const T_SEAT_FIRE = T_EJECT + 0.0022;
const seatChute = makeChute(1.05, false, 10, 1.7);
function gagAltAt(t) { return 7 * (1 - sstep(T_EJECT, T_GAG_TOUCH, t)); }
function tAtGagAlt(km) {
  let lo = T_EJECT, hi = T_GAG_TOUCH;
  for (let i = 0; i < 32; i++) { const mid = (lo + hi) / 2; if (gagAltAt(mid) > km) lo = mid; else hi = mid; }
  return (lo + hi) / 2;
}
const T_SEAT_SEP = tAtGagAlt(4.0);
const T_RESERVE = tAtGagAlt(3.1);
const SMOKE_N = 170;
const smoke = [];
for (let i = 0; i < SMOKE_N; i++) {
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({
    map: puffTex, transparent: true, depthWrite: false, opacity: 0,
    color: new THREE.Color(0.90, 0.89, 0.87),
  }));
  sp.visible = false;
  scene.add(sp);
  smoke.push({ sp, age: 1e9, life: 1, vx: 0, vy: 0, vz: 0, s0: 1, s1: 1, alpha: 1 });
}
let smokeCursor = 0;
/* pre-launch LOX boil-off: a few slow vapour wisps around the stack while
   the vehicle is still fuelled and standing on the pad */
const VAPOR_N = 24;
const vapor = [];
for (let i = 0; i < VAPOR_N; i++) {
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({
    map: puffTex, transparent: true, depthWrite: false, opacity: 0,
    color: new THREE.Color(0xe6f0ff),
  }));
  sp.visible = false; scene.add(sp);
  vapor.push({ sp, seed: Math.random(), ang: Math.random() * Math.PI * 2,
               y: 8 + Math.random() * 20, r: 2.6 + Math.random() * 1.4,
               s: 1.5 + Math.random() * 1.8 });
}
/* ==================================================================== *
 *  plume particles: the turbulent sheath around the shader core
 *
 *  The cone core gives the coherent hypersonic-jet structure (and stays
 *  crisp); the sheath is a spray of additive glow particles that bloom,
 *  shear and break up downstream, so the plume boundary is a living
 *  fringe rather than a cone silhouette. The sim runs in world space,
 *  with the emitter posed from the exhaust group's frame every frame.
 *  Particle life is under a second, so seeks rebuild almost instantly
 *  and no prewarm pass is needed (unlike the long-lived smoke).
 * ==================================================================== */
const PLUME_N = 700;
const plume = {
  pos: new Float32Array(PLUME_N * 3),
  col: new Float32Array(PLUME_N * 3),
  size: new Float32Array(PLUME_N),
  alpha: new Float32Array(PLUME_N),
  vel: new Float32Array(PLUME_N * 3),
  age: new Float32Array(PLUME_N).fill(1e9),
  life: new Float32Array(PLUME_N).fill(1),
  seed: new Float32Array(PLUME_N),
  s0: new Float32Array(PLUME_N),
  s1: new Float32Array(PLUME_N),
  mode: new Uint8Array(PLUME_N),
  cursor: 0, acc: 0,
};
const plumeGeo = new THREE.BufferGeometry();
plumeGeo.setAttribute('position', new THREE.BufferAttribute(plume.pos, 3));
plumeGeo.setAttribute('color', new THREE.BufferAttribute(plume.col, 3));
plumeGeo.setAttribute('aSize', new THREE.BufferAttribute(plume.size, 1));
plumeGeo.setAttribute('aAlpha', new THREE.BufferAttribute(plume.alpha, 1));
const plumeMat = new THREE.ShaderMaterial({
  transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false,
  uniforms: { uTex: { value: puffTex } },
  vertexShader: /* glsl */`
    attribute float aSize; attribute float aAlpha;
    varying float vA; varying vec3 vC;
    void main() {
      vC = color; vA = aAlpha;
      vec4 mv = modelViewMatrix * vec4( position, 1.0 );
      gl_PointSize = aSize * ( 300.0 / max( 1.0, -mv.z ) );
      gl_Position = projectionMatrix * mv;
    }`,
  fragmentShader: /* glsl */`
    uniform sampler2D uTex; varying float vA; varying vec3 vC;
    void main() {
      vec4 t = texture2D( uTex, gl_PointCoord );
      gl_FragColor = vec4( vC * t.rgb, t.a * vA );
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
    }`,
  vertexColors: true,
});
const plumePts = new THREE.Points(plumeGeo, plumeMat);
plumePts.frustumCulled = false;
plumePts.renderOrder = 20;        // the cone core adds its light over the spray
scene.add(plumePts);

const _plumeOff = new THREE.Vector3(), _plumeDir = new THREE.Vector3();
const _plumeSide = new THREE.Vector3();
/* entry = { pow, pos, dir, scale }: the re-entry plasma trail. Emitted
   around the capsule's leading face with almost no jet speed - the capsule
   is moving, so the particles fall behind on their own and the turbulence
   tears the trail apart. */
function updatePlume(dt, thr, boThr, bleThr, wide, entry) {
  /* pick the active emitter: the base cluster while the core/boosters burn
     (the ring widens while the strap-ons are on), the Block-E nozzle at the
     bottom of the remaining stack during the third-stage burn */
  let power = 0, offY = 0.02, emitR = 1.1, jet = 46, mode = 0;
  if (thr > 0.02) {
    power = thr;
    emitR = boThr > 0.02 ? 2.3 : 1.1;
  }
  if (bleThr > 0.02) { power = bleThr; offY = 28.55; emitR = 0.9; jet = 26; }
  if (entry.pow > 0.02) {
    power = entry.pow; mode = 1; jet = 2.5; emitR = 1.2 * entry.scale;
  }
  if (power > 0) {
    if (mode === 0) _plumeDir.set(0, -1, 0).applyQuaternion(exhaust.quaternion);
    else _plumeDir.copy(entry.dir);
    plume.acc += power * (mode === 0 ? 430 : 170) * dt;
    while (plume.acc >= 1) {
      plume.acc -= 1;
      const i = plume.cursor; plume.cursor = (plume.cursor + 1) % PLUME_N;
      const ang = Math.random() * Math.PI * 2;
      const rr = emitR * Math.sqrt(Math.random());
      if (mode === 0) {
        _plumeOff.set(Math.cos(ang) * rr, offY, Math.sin(ang) * rr)
                .applyQuaternion(exhaust.quaternion);
        plume.pos[i * 3]     = exhaust.position.x + _plumeOff.x;
        plume.pos[i * 3 + 1] = exhaust.position.y + _plumeOff.y;
        plume.pos[i * 3 + 2] = exhaust.position.z + _plumeOff.z;
        _plumeSide.set(Math.cos(ang), 0, Math.sin(ang)).applyQuaternion(exhaust.quaternion);
      } else {
        /* a small sphere around the leading face, drift mostly backwards */
        _plumeOff.set((Math.random() - 0.5) * 2 * emitR,
                      (Math.random() - 0.5) * 2 * emitR,
                      (Math.random() - 0.5) * 2 * emitR);
        plume.pos[i * 3]     = entry.pos.x + entry.dir.x * emitR + _plumeOff.x;
        plume.pos[i * 3 + 1] = entry.pos.y + entry.dir.y * emitR + _plumeOff.y;
        plume.pos[i * 3 + 2] = entry.pos.z + entry.dir.z * emitR + _plumeOff.z;
        _plumeSide.set(Math.random() - 0.5, Math.random() - 0.5, Math.random() - 0.5).normalize();
      }
      const spread = (mode === 0 ? (2.0 + wide * 5) : 2.0 * entry.scale) * (0.4 + Math.random());
      const jv = jet * (0.85 + Math.random() * 0.3);
      const jdir = mode === 0 ? 1 : -1;   // the trail streams backwards
      plume.vel[i * 3]     = _plumeDir.x * jv * jdir + _plumeSide.x * spread;
      plume.vel[i * 3 + 1] = _plumeDir.y * jv * jdir + _plumeSide.y * spread;
      plume.vel[i * 3 + 2] = _plumeDir.z * jv * jdir + _plumeSide.z * spread;
      plume.age[i] = 0;
      plume.life[i] = mode === 0 ? 0.35 + Math.random() * 0.5 : 0.5 + Math.random() * 0.8;
      plume.seed[i] = Math.random() * 100;
      plume.mode[i] = mode;
      plume.s0[i] = (mode === 0 ? 1.2 : 0.8 * entry.scale) + Math.random() * 0.8;
      plume.s1[i] = plume.s0[i] * (mode === 0 ? (2.0 + wide * 1.5) : (2.5 + Math.random() * 1.5));
    }
  }
  for (let i = 0; i < PLUME_N; i++) {
    if (plume.age[i] > plume.life[i]) {
      if (plume.alpha[i] !== 0) plume.alpha[i] = 0;
      continue;
    }
    plume.age[i] += dt;
    const k = plume.age[i] / plume.life[i];
    /* drag + turbulence that grows with age: laminar at the nozzle,
       shearing and breaking up downstream */
    const drag = Math.pow(0.90, dt * 60);
    const sd = plume.seed[i];
    const turb = (2 + wide * 8) * k;
    plume.vel[i * 3]     = plume.vel[i * 3] * drag +
        Math.sin(plume.pos[i * 3 + 1] * 0.4 + NOW * 3.3 + sd) * turb * dt * 12;
    plume.vel[i * 3 + 1] = plume.vel[i * 3 + 1] * drag +
        Math.sin(plume.pos[i * 3 + 2] * 0.4 + NOW * 2.7 + sd * 1.7) * turb * dt * 6;
    plume.vel[i * 3 + 2] = plume.vel[i * 3 + 2] * drag +
        Math.cos(plume.pos[i * 3] * 0.4 + NOW * 3.9 + sd * 0.7) * turb * dt * 12;
    plume.pos[i * 3]     += plume.vel[i * 3] * dt;
    plume.pos[i * 3 + 1] += plume.vel[i * 3 + 1] * dt;
    plume.pos[i * 3 + 2] += plume.vel[i * 3 + 2] * dt;
    if (plume.mode[i] === 0) {
      /* white-hot -> orange -> dull red */
      const c1 = sstep(0.05, 0.4, k), c2 = sstep(0.35, 1.0, k);
      plume.col[i * 3]     = 1.0;
      plume.col[i * 3 + 1] = lerp(0.95, lerp(0.50, 0.16, c2), c1);
      plume.col[i * 3 + 2] = lerp(0.82, lerp(0.14, 0.05, c2), c1);
      plume.alpha[i] = Math.sin(Math.PI * Math.min(1, k * 1.12)) * 0.7 * (1 - 0.25 * wide);
    } else {
      /* plasma: orange-white at birth, cooling to dark embers */
      const c2 = sstep(0.15, 1.0, k);
      plume.col[i * 3]     = 1.0;
      plume.col[i * 3 + 1] = lerp(0.62, 0.10, c2);
      plume.col[i * 3 + 2] = lerp(0.30, 0.03, c2);
      plume.alpha[i] = Math.sin(Math.PI * Math.min(1, k * 1.06)) * 0.85;
    }
    plume.size[i] = lerp(plume.s0[i], plume.s1[i], k);
  }
  plumeGeo.attributes.position.needsUpdate = true;
  plumeGeo.attributes.color.needsUpdate = true;
  plumeGeo.attributes.aSize.needsUpdate = true;
  plumeGeo.attributes.aAlpha.needsUpdate = true;
}
/* ==================================================================== *
 *  camera rig
 *
 *  During the ascent the camera is defined RELATIVE to the rocket's base, so
 *  framing cannot drift away from it however the altitude curve behaves.
 *  From t=0.70 it hands over to a slow orbital chase around the Earth.
 * ==================================================================== */
// [t, camOffsetFromRocketBase, targetOffsetFromRocketBase]
const CAM_OFF = [
  [0.000, [-60, 15, 110], [0, 16.5, 0]],
  [0.055, [-56, 16, 98], [0, 16.5, 0]],
  [0.115, [-52, 16, 86], [0, 17, 0]],
  [0.200, [-50, 16, 80], [0, 17, 0]],
  [0.320, [-42, 13, 72], [0, 17, 0]],
  [0.420, [-38, 12, 64], [0, 16, 0]],
  [0.510, [-33, 11, 55], [0, 15, 0]],
  [0.560, [-30, 10, 50], [0, 15, 0]],
];
const CAP_LOCAL_Y = 35.115;  // 3KA centre in the rocket frame (32.84..37.39)
const camPos = new THREE.Vector3(), camTgt = new THREE.Vector3();
const _veh = new THREE.Vector3(), _cwp = new THREE.Vector3(), _qa = new THREE.Quaternion();
const _qSep = new THREE.Quaternion(), _qRoll = new THREE.Quaternion();
const _qCanA = new THREE.Quaternion(), _qCanB = new THREE.Quaternion();
const _sepOff = new THREE.Vector3(), _vSep = new THREE.Vector3(), _upSep = new THREE.Vector3(0, 1, 0);
const _ax = new THREE.Vector3(), _fw = new THREE.Vector3();
const exhOrigin = new THREE.Vector3();
const AXIS_X = new THREE.Vector3(1, 0, 0), UP = new THREE.Vector3(0, 1, 0);
const _a = new THREE.Vector3(), _b = new THREE.Vector3();
const _c = new THREE.Vector3(), _d = new THREE.Vector3(), _e = new THREE.Vector3();
const _f = new THREE.Vector3(), _g = new THREE.Vector3();
const _sepTip = new THREE.Vector3();   // staging: tangential axis of a jettisoned part
const _qb = new THREE.Quaternion(), _qc = new THREE.Quaternion();
const _qAtt = new THREE.Quaternion();
const _landPos = new THREE.Vector3(), _landNext = new THREE.Vector3();
const _landAxis = new THREE.Vector3(), _entryDir = new THREE.Vector3(), _lc = new THREE.Vector3();
const _landFwdAxis = new THREE.Vector3(), _tipAxis = new THREE.Vector3();
const _qw = new THREE.Quaternion(), _qTip = new THREE.Quaternion();
const _cOff = new THREE.Vector3(), _cOffNew = new THREE.Vector3(), _rocketWorld = new THREE.Vector3();

/* Camera handover to the orbital chase. Starting at insertion (T_ORBIT)
 * rather than at spacecraft separation: the orbit pose is thousands of
 * units from the planet centre, so blending into it while the ascent rig
 * is still running drags the camera off the vehicle. The capsule holds the
 * close framing through the Block-E burn, then the chase begins. */
const orbBlendAt = (t) => sstep(T_ORBIT, T_ORBIT + 0.12, t);
/* the capsule mesh snaps to the vehicle origin exactly at separation */
const capSnapAt = (t) => sstep(T_SEP, T_SEP + 0.02, t);
function cameraRig(t, h, RE, a, surfY, vehPos, capWorld, axis) {
  let idx = 0;
  if (t <= CAM_OFF[0][0]) idx = 0;
  else {
    for (let i = 1; i < CAM_OFF.length; i++) { if (t <= CAM_OFF[i][0]) { idx = i - 1; break; } }
    if (t > CAM_OFF[CAM_OFF.length - 1][0]) idx = CAM_OFF.length - 2;
  }
  const A = CAM_OFF[idx], B = CAM_OFF[Math.min(idx + 1, CAM_OFF.length - 1)];
  const k = B === A ? 0 : sstep(A[0], B[0], t);
  _a.set(...A[1]).lerp(_b.set(...B[1]), k).add(vehPos);   // ride with the vehicle
  camPos.copy(_a);
  _a.set(...A[2]).lerp(_b.set(...B[2]), k).add(vehPos);
  camTgt.copy(_a);

  /* Once the core stage is gone the vehicle is just the Block-E and the
     capsule, so the rig stops tracking the (now meaningless) rocket base and
     follows the capsule itself, tightening onto it. */
  const followCap = sstep(T_CORE_SEP, T_CORE_SEP + 0.05, t);
  if (followCap > 0) {
    /* Frame what is actually left, not the capsule alone: once the core is
       gone the second stage plus Block-E is still ~25 units tall, so a
       15-unit standoff just filled the frame with a blur. */
    const axDir = _ax.set(0, Math.cos(axis), Math.sin(axis)).applyQuaternion(qOrbit);
    const focus = _fw.copy(vehPos).addScaledVector(axDir, 33);
    camPos.lerp(_a.set(-22, 10, 38).add(focus), followCap);
    camTgt.lerp(focus, followCap);
  }

  /* hand over to the orbital chase.
     The camera is placed roughly radially outside the capsule (tilted back a
     little) so the Earth sits BEHIND it - otherwise the globe ends up beside
     the frame instead of behind the subject. */
  const orb = orbBlendAt(t);
  if (orb > 0) {
    const centre = _b.copy(earthGroup.position);
    const capR = RE + (h - surfY);
    /* sit radially outside the capsule, tilted back, so the globe is behind it */
    const capUp = _c.copy(capWorld).sub(centre).normalize();
    const right = _d.crossVectors(capUp, orbitNormal).normalize();
    const wantDir = _e.copy(capUp).applyAxisAngle(right, 0.55).normalize();
    // rotate the capsule's orbit-pivot position, then move to world space
    const cap = _f.copy(capWorld);
    /* Blend RADIUS and DIRECTION, not raw position. The orbit pose sits
       thousands of units away, so lerping the position yanks the camera
       clean off the vehicle as soon as the blend is even 7% non-zero. */
    const curDir = _g.copy(camPos).sub(centre);
    const curR = Math.max(curDir.length(), 1e-3);
    curDir.divideScalar(curR);
    const R = lerp(curR, capR * 1.55, orb);
    const dir = _g.lerp(wantDir, orb).normalize();
    camPos.copy(centre).addScaledVector(dir, R);
    camTgt.lerp(cap, orb);
  }
}

/* ==================================================================== *
 *  UI
 * ==================================================================== */
const seek = document.getElementById('seek');
const phaseEl = document.getElementById('phase');
const eventTimeEl = document.getElementById('eventTime');
const clockEl = document.getElementById('clock');
const altEl = document.getElementById('alt');
const velEl = document.getElementById('vel');
const accEl = document.getElementById('acc');
const massEl = document.getElementById('mass');
const rangeEl = document.getElementById('range');
const compEl = document.getElementById('comp');
const tOrbitEl = document.getElementById('tOrbit');
const tIncEl = document.getElementById('tInc');
const tPeApEl = document.getElementById('tPeAp');
const tDarkEl = document.getElementById('tDark');
const playBtn = document.getElementById('play');
let RATE = 1;
for (const b of document.getElementById('rateBtns').querySelectorAll('button')) {
  b.addEventListener('click', () => {
    RATE = +b.dataset.rate;
    for (const o of b.parentNode.children) o.classList.toggle('on', o === b);
  });
}
const autoBtn = document.getElementById('auto');
const freeBtn = document.getElementById('free');
const loadEl = document.getElementById('load');
const camModeEl = document.getElementById('camMode');

/* Collapsible panel.  On a portrait phone the info + camera panel would cover
   most of the frame, so it starts as a compact clock/phase bar; tapping the
   chevron opens the full scrollable sheet.  The choice is remembered. */
const uiPanel = document.getElementById('ui');
const uiToggle = document.getElementById('uiToggle');
const miniEl = document.getElementById('mini');
const UI_KEY = 'vostok.mission.panel';
let uiStored = null;
try { uiStored = localStorage.getItem(UI_KEY); } catch (e) { /* private mode */ }
const uiMq = matchMedia('(max-width: 760px), (orientation: portrait), (max-height: 520px)');
function setPanelCollapsed(collapsed, save = true) {
  uiPanel.classList.toggle('collapsed', collapsed);
  uiToggle.setAttribute('aria-expanded', String(!collapsed));
  uiToggle.setAttribute('aria-label', collapsed ? 'Expand mission panel' : 'Collapse mission panel');
  uiToggle.title = collapsed ? 'Expand panel' : 'Collapse panel';
  uiToggle.textContent = collapsed ? '+' : '\u2212';
  if (save) {
    try { localStorage.setItem(UI_KEY, collapsed ? '1' : '0'); } catch (e) { /* ignore */ }
  }
}
setPanelCollapsed(uiStored !== null ? uiStored === '1' : uiMq.matches, false);
uiToggle.addEventListener('click', () => {
  setPanelCollapsed(!uiPanel.classList.contains('collapsed'));
});
function syncPanelToViewport(e) {
  try {
    if (localStorage.getItem(UI_KEY) === null) setPanelCollapsed(e.matches, false);
  } catch (err) { /* ignore */ }
}
if (uiMq.addEventListener) uiMq.addEventListener('change', syncPanelToViewport);
else if (uiMq.addListener) uiMq.addListener(syncPanelToViewport);

/* Wall-clock helpers: the mission clock is the authoritative timebase, but
   the published event times are Moscow Time (UTC+3).  Showing both makes the
   sequence checkable against the sources. */
const MSK_LAUNCH = 9 * 3600 + 6 * 60 + 59.7;   // 09:06:59.7 MSK
function hhmmss(secOfDay) {
  const s = ((secOfDay % 86400) + 86400) % 86400;
  return String(Math.floor(s / 3600)).padStart(2, '0') + ':' +
         String(Math.floor((s % 3600) / 60)).padStart(2, '0') + ':' +
         String(Math.floor(s % 60)).padStart(2, '0');
}
const mskAt = (mt) => hhmmss(MSK_LAUNCH + mt);
const utcAt = (mt) => hhmmss(MSK_LAUNCH + mt - 3 * 3600);
function tClock(sec) {
  const sign = sec < 0 ? 'T\u2212' : 'T+';
  const a = Math.abs(sec);
  return sign + String(Math.floor(a / 60)).padStart(2, '0') + ':' +
         String(Math.floor(a % 60)).padStart(2, '0');
}

(function buildMarks() {
  const box = document.getElementById('marks');
  for (const [t, name, sec] of PHASES) {
    /* bare tick + tooltip: the early events cluster in the first quarter of
       the timeline, and text labels there overlap into an unreadable jumble */
    const i = document.createElement('i');
    i.style.left = (t * 100) + '%';
    i.title = tClock(sec) + '  ·  ' + mskAt(sec) + ' MSK — ' +
              name.replace(/\s{2}-\s{2}/, ' - ');
    box.appendChild(i);
  }
})();

let T = 0, playing = true, freeCam = false, ready = false;

/* deep links: ?t=0.62 jumps to a moment, ?play=0 freezes it there */
const QS = new URLSearchParams(location.search);
if (QS.has('t')) T = clamp(parseFloat(QS.get('t')) || 0);
if (QS.get('play') === '0') playing = false;

playBtn.onclick = () => { playing = !playing; playBtn.innerHTML = playing ? '&#9199; play' : '&#9193; pause'; };
document.getElementById('restart').onclick = () => { T = 0; playing = true; playBtn.innerHTML = '&#9199; play'; };
seek.addEventListener('input', () => { T = +seek.value / 1000; playing = false; prewarmSmoke(T); playBtn.innerHTML = '&#9193; pause'; });
function setCam(free) {
  freeCam = free;
  controls.enabled = free;
  autoBtn.classList.toggle('on', !free);
  freeBtn.classList.toggle('on', free);
  camModeEl.textContent = free ? 'free' : 'auto';
  if (free) { controls.target.copy(camTgt); controls.update(); }
}
autoBtn.onclick = () => setCam(false);
freeBtn.onclick = () => setCam(true);
setCam(false);

addEventListener('keydown', (e) => {
  if (e.code === 'Space') { e.preventDefault(); playBtn.click(); }
  if (e.key === 'r' || e.key === 'R') document.getElementById('restart').click();
  if (e.key === 'c' || e.key === 'C') setCam(!freeCam);
  if (e.key === 'i' || e.key === 'I') {
    setPanelCollapsed(!uiPanel.classList.contains('collapsed'));
  }
});

addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
});

/* ==================================================================== *
 *  per-frame update
 * ==================================================================== */
const tmp = new THREE.Vector3();
let smokeAcc = 0;
let dustFired = false;             // one-shot dust burst at touchdown
let NOW = 0;                      // shader clock for the exhaust flow
let shadowHalf = 0, shadowX = 0, shadowZ = 0;   // sun shadow frustum focus
let gagDustFired = false;
const _charCol = new THREE.Color(0.075, 0.065, 0.058);

/* ---- exhaust smoke simulation -------------------------------------- *
 * Kept separate from applyTimeline so it can be stepped independently:
 * the render loop only advances it by real dt, which on a slow GPU would
 * take many seconds of wall clock to build a visible cloud. prewarmSmoke()
 * fast-forwards the same code so seeking to a time shows the cloud that
 * would actually be there.
 * -------------------------------------------------------------------- */
/* The RD-108 core keeps burning after the strap-ons drop, so thrust is only
   cut at core-stage separation (T+299 s), not at booster separation. */
function throttleAt(t) {
  return sstep(T_IGNITE, T_IGNITE + 0.02, t) *
         (1 - sstep(T_CORE_SEP - 0.015, T_CORE_SEP + 0.025, t));
}

function updateSmoke(t, dt, dark) {
  if (ready && throttleAt(t) > 0.03) {
    const base = exhOrigin;
    /* the trail is keyed to the claimed ALTITUDE: it tightens hard as the
       air thins and stops being produced above ~65 km, so it never reads
       as a bright cloud hanging in space */
    const hi = keyframe(t, ALT_KM);
    const thin = lerp(1, 0.10, sstep(12, 55, hi));
    const wh = worldAlt(t);
    const nearPad = 1 - sstep(9, 24, wh);
    if (nearPad > 0.05) {
      /* On and just above the pad the exhaust does not fall as a tidy
         column: it is caught by the flame pit and deflector and driven out
         of the trench mouth as a rolling, ground-hugging cloud, with steam
         boiling up around the deck and the base of the stack. */
      smokeAcc += 86 * dt;
      while (smokeAcc >= 1) {
        smokeAcc -= 1;
        const p = smoke[smokeCursor];
        smokeCursor = (smokeCursor + 1) % SMOKE_N;
        p.age = 0;
        if (Math.random() < 0.64) {
          p.life = 5.2 + Math.random() * 4.2;
          p.sp.position.set((Math.random() * 2 - 1) * 9.0,
                            -13.0 + Math.random() * 8.0,
                            21.5 + Math.random() * 5.0);
          p.vx = (Math.random() * 2 - 1) * 5.0 + p.sp.position.x * 0.25;
          p.vy = 3.6 + Math.random() * 5.2;
          p.vz = 5.0 + Math.random() * 8.5;
          p.s0 = 6.5 + Math.random() * 4.5;
          p.s1 = p.s0 * (3.6 + Math.random() * 2.8);
          p.sp.material.color.setRGB(0.95, 0.94, 0.92);
        } else {
          p.life = 4.2 + Math.random() * 3.6;
          const ang = Math.random() * Math.PI * 2;
          const rad = 4.0 + Math.random() * 10.0;
          p.sp.position.set(Math.cos(ang) * rad, -3.0 + Math.random() * 7.0,
                            3.0 + Math.sin(ang) * rad * 0.8 + Math.random() * 12.0);
          p.vx = Math.cos(ang) * (2.5 + Math.random() * 4.0);
          p.vz = Math.sin(ang) * (2.5 + Math.random() * 4.0) + 2.5;
          p.vy = 3.4 + Math.random() * 4.2;
          p.s0 = 5.0 + Math.random() * 4.0;
          p.s1 = p.s0 * (3.4 + Math.random() * 2.8);
          p.sp.material.color.setRGB(0.97, 0.95, 0.92);
        }
        p.alpha = 1;
        p.sp.visible = true;
      }
    } else {
      /* in flight: puffs are born at the vehicle's own base and trail behind
         it, shrinking and tightening with height */
      const rate = lerp(70, 0, sstep(30, 65, hi));
      smokeAcc += rate * dt;
      while (smokeAcc >= 1) {
        smokeAcc -= 1;
        const spread = lerp(4, 16, sstep(0.12, 0.3, t)) * thin;
        const ang = Math.random() * Math.PI * 2;
        const rad = spread * (0.35 + Math.random() * 0.75);
        const p = smoke[smokeCursor];
        smokeCursor = (smokeCursor + 1) % SMOKE_N;
        p.age = 0; p.life = lerp(3.2, 7, sstep(0.1, 0.3, t));
        p.sp.position.copy(base);
        p.sp.position.x += Math.cos(ang) * rad;
        p.sp.position.y += 0.5 + Math.random() * 3.5;
        p.sp.position.z += Math.sin(ang) * rad;
        p.vx = Math.cos(ang) * lerp(2, 9, sstep(0.1, 0.3, t)) * thin;
        p.vz = Math.sin(ang) * lerp(2, 9, sstep(0.1, 0.3, t)) * thin;
        p.vy = lerp(2, 7, sstep(0.1, 0.32, t)) * thin;
        p.s0 = lerp(3, 9, sstep(0.1, 0.3, t)) * thin;
        p.s1 = p.s0 * (5 + Math.random() * 4);
        p.sp.material.color.setRGB(0.90, 0.89, 0.87);
        p.alpha = 1;
        p.sp.visible = true;
      }
    }
  }
  for (const p of smoke) {
    if (p.age > p.life) { if (p.sp.visible) p.sp.visible = false; continue; }
    p.age += dt;
    const k = p.age / p.life;
    p.sp.position.x += p.vx * dt;
    p.sp.position.y += p.vy * dt;
    p.sp.position.z += p.vz * dt;
    const damp = Math.pow(0.982, dt * 60);
    p.vy *= damp; p.vx *= damp; p.vz *= damp;
    const s = lerp(p.s0, p.s1, k);
    p.sp.scale.setScalar(s);
    /* the trail fades out fast once the air does, so it does not read as a
       bright cloud hanging around at 90 km */
    p.sp.material.opacity = Math.sin(Math.PI * Math.min(1, k * 1.02)) * 0.62 * p.alpha * (1 - dark * 0.97);
  }
}

/* Rebuild the cloud for time t without waiting in real time.
   The timeline runs 0..1 over DURATION seconds, while the particles
   integrate in real seconds, so each sub-step advances the sim by
   50 ms of wall clock and steps the timeline by the matching amount. */
function prewarmSmoke(t) {
  if (t <= T_IGNITE) return;
  const dtSub = 0.05;                 // same clamp the render loop uses
  const step = dtSub / DURATION;      // timeline units per sub-step
  for (let s = T_IGNITE; s < t; s += step) updateSmoke(s, dtSub, 0);
}

function applyTimeline(t, dt) {
  const RE = earthRadius(t);
  const h = worldAlt(t);
  const dark = skyDark(t);
  const a = orbitAngle(t);
  const altKm = keyframe(t, ALT_KM);

  /* --- sky / light --- */
  skyUni.uDark.value = dark;
  starsMat.uniforms.uOpacity.value = Math.pow(dark, 1.4) * 0.95;
  hemi.intensity = lerp(0.42, 0.025, dark);
  scene.environmentIntensity = lerp(0.45, 0.14, dark);
  sun.intensity = lerp(3.2, 3.6, dark);

  /* --- horizon haze --- */
  const fogAmt = (1 - sstep(10, 55, keyframe(t, ALT_KM))) * (1 - sstep(0.66, 0.74, t));
  scene.fog.near = lerp(260, 2e7, 1 - fogAmt);
  scene.fog.far = lerp(4600, 4e7, 1 - fogAmt);
  /* haze colour written in linear space so it lands on the sky shader's
     horizon value after tone-mapping + sRGB encode */
  scene.fog.color.setRGB(lerp(0.448, 0.02, dark), lerp(0.638, 0.02, dark), lerp(0.870, 0.04, dark));


  /* --- ground + pad --- */
  /* The flat ground plane is replaced by the real Earth at T_REVEAL_A, but
     leaving it opaque until then leaves a razor-straight horizon under a
     black sky, so fade it out between 35 and 70 km - overlapping the
     globe's fade-in so the two cross-fade instead of blinking. */
  const gFade = 1 - sstep(40, 75, keyframe(t, ALT_KM));
  groundMat.opacity = gFade;
  /* opaque while it is the solid steppe (so depth ordering is exact); it
     only joins the transparent pass for the high-altitude cross-fade */
  const gTrans = gFade < 0.995;
  if (groundMat.transparent !== gTrans) { groundMat.transparent = gTrans; groundMat.needsUpdate = true; }
  /* when fading out at altitude it must neither draw nor write depth, or
     it would occlude the Earth and stars behind it */
  ground.visible = gFade > 0.002;
  groundMat.depthWrite = !gTrans;
  /* the ground below falls away into darkness as the air thins - by strap-on
     separation (47 km) it must read as a dim, hazy plain, not noon steppe */
  const gDark = 1 - 0.85 * sstep(12, 50, keyframe(t, ALT_KM));
  groundMat.color.setScalar(gDark);
  /* No timer: the pad stays drawn for as long as the geometry can put it on
     screen, so how long you see it is set by how far the vehicle has actually
     climbed rather than by a cut-off. It goes once the steppe it stands on is
     gone. */
  pad.visible = gFade > 0.02;
  landingSite.visible = gFade > 0.02;

  /* --- pad mechanics ---
   * Two service-truss gantry halves enclose the stack at T-10 s, then fold
   * down to horizontal on their deck hinges during the countdown; the two
   * cable/fuelling masts lean away last; the four counterweighted "tulip"
   * arms hold the rocket at its waist through ignition and peel outward
   * under their counterweights the moment the stack starts to rise. */
  const gK = sstep(0.004, T_IGNITE - 0.018, t);
  const gEase = gK * gK * (3 - 2 * gK);
  padRotate(padAnim.gantryL, [0, 0, 1], 0.64 * gEase);
  padRotate(padAnim.gantryR, [0, 0, 1], -0.64 * gEase);
  const mK = sstep(T_IGNITE - 0.034, T_IGNITE - 0.006, t);
  const mEase = mK * mK * (3 - 2 * mK);
  for (const m of [padAnim.mastL, padAnim.mastR]) {
    if (m) padRotate(m, m.userData.axis, -1.12 * mEase);
  }
  const tuK = sstep(T_LIFT - 0.012, T_LIFT + 0.020, t);
  const tuEase = tuK * tuK * (3 - 2 * tuK);
  for (const o of padAnim.tulips) padRotate(o, o.userData.axis, -0.60 * tuEase);

  /* --- earth --- */
  /* The globe turns solid soon after the reveal starts: it is daylight for
     the whole ascent, and a half-transparent planet read as night at T+4.
     The surface anchor and radius keep their longer window below. */
  const eFade = sstep(T_REVEAL_A - 0.008, T_REVEAL_A + 0.075, t);
  /* reverse of the ascent cross-fade: once the capsule is back below ~75 km
     on the way down, the globe dissolves and the flat steppe returns
     (groundMat's gFade below already reverses on the same altitude band) */
  const eFadeOut = sstep(T_ENTRY, T_CHUTE, t) * (1 - sstep(40, 75, altKm));
  earthMat.opacity = eFade * (1 - eFadeOut);
  earthMat.transparent = true;
  cloudMat.opacity = eFade * (1 - eFadeOut) * 0.92;
  atmoMat.uniforms.uOpacity.value = eFade * (1 - eFadeOut);
  /* The globe's surface starts level with the steppe and eases to the true
     orbital ratio by T_REVEAL_B. Anchoring the surface (rather than the
     centre) keeps the vehicle's world height equal to h at every t, so the
     ascent stays monotonic while the limb ends up the right shape. */
  const surfY = lerp(-BLOCK_H, h - ORBIT_ALT, sstep(T_REVEAL_A, T_REVEAL_B, t));
  const capR = RE + (h - surfY);              // capsule radius from planet centre
  earthGroup.visible = eFade * (1 - eFadeOut) > 0.002;
  earthGroup.position.set(0, surfY - RE, 0);
  orbitPivot.position.set(0, surfY - RE, 0);
  earthGroup.scale.setScalar(RE);
  /* the globe's own +Y must be the polar axis defined above */
  earthGroup.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), EARTH_AXIS);
  earthGroup.children.forEach((c) => { if (c !== atmoMesh) c.rotation.set(0, 0, 0); });
  earthMesh.rotation.y = earthSpin(t) + SPIN0;
  cloudMesh.rotation.y = (earthSpin(t) + SPIN0) * 1.05;
  /* The capsule rides the pivot's +Y axis, so the orbit has to be driven
     about X. (rotation.y just spun the axis it sits on - a no-op, which is
     why the vehicle never actually travelled and the globe did all the
     moving.) The vehicle's own attitude adds the gravity turn, so its axis
     runs along the flight direction instead of pointing straight up. */
  const pitch = pitchAt(t);
  /* base orbital frame, then the downrange rotation about its own normal */
  orbitPivot.quaternion.copy(qOrbit).multiply(_qa.setFromAxisAngle(AXIS_X, a));
  /* fully reset the rocket's pose every frame: the landing blend below
     overwrites position AND quaternion, so only writing .y / .rotation.x
     here would leave the rocket stranded at the landing site after a
     restart or a seek back to the pad */
  rocket.position.set(0, capR, 0);
  rocket.rotation.set(pitch, 0, 0);
  /* in orbit the capsule is alone; bring it onto the orbit point and scale it
     up so it is legible next to the globe (a declared stylisation) */
  const orbBlend = orbBlendAt(t);
  rocket.scale.setScalar(lerp(1, ORBIT_CAP_SCALE, orbBlend));
  const capLocal = -CAP_LOCAL_Y * capSnapAt(t);
  if (capsule) capsule.position.y = capLocal;
  /* world position of the vehicle base, and of the capsule riding on it */
  const vehPos = _veh.set(0, capR * Math.cos(a), capR * Math.sin(a))
                    .applyQuaternion(qOrbit).add(earthGroup.position);
  const axis = a + pitch;                        // vehicle attitude in world
  const capWorld = _cwp.set(0, capLocal * Math.cos(axis), capLocal * Math.sin(axis))
                        .applyQuaternion(qOrbit).add(vehPos);

  /* --- landing: blend the orbital pose into the scripted descent ------- *
   * From retrofire on, the capsule's world position lerps from the orbital
   * arc onto the descent path (landPose), its attitude goes tail-first for
   * the burn, sphere-first through entry, vertical under the canopy, and
   * the exaggerated orbital display scale shrinks back to pad scale. */
  const landBlend = sstep(T_RETRO, T_ENTRY + 0.03, t);
  const attBlend = sstep(T_RETRO - 0.002, T_RETRO + 0.025, t);
  const capScaleNow = lerp(lerp(1, ORBIT_CAP_SCALE, orbBlend), 1,
                           sstep(T_RETRO, T_PA_SEP, t));
  if (landBlend > 0) {
    rocket.scale.setScalar(capScaleNow);
    landPose(t, _landPos);
    vehPos.lerp(_landPos, landBlend);
    /* re-pose the rocket so the capsule renders at the blended position */
    _qa.copy(qOrbit).multiply(_qb.setFromAxisAngle(AXIS_X, a)).invert();
    rocket.position.copy(vehPos).sub(earthGroup.position).applyQuaternion(_qa);
    /* flight direction from the descent path itself (deterministic) */
    landPose(Math.min(1, t + 0.0015), _landNext).sub(_landPos);
    const fd = _landNext.lengthSq() > 1e-9 ? _landNext.normalize() : _landNext.set(0, -1, 0);
    /* tail-first for the burn (engine, at the mesh's bottom, faces the
       direction of flight so the exhaust shoots forward), a 180-degree flip
       to sphere-first for entry, then hanging vertical under the canopy */
    /* The 3KA's heat shield is the face that was mated to the PA, i.e. the
       -Y end of the vehicle.  Retrofire flies the PA first (-Y forward), and
       re-entry keeps that same heat-shield-first attitude; there is no
       180-degree flip.  Only under the main canopy does +Y come upright. */
    _landAxis.copy(fd).negate();
    _landAxis.lerp(UP, sstep(T_CHUTE - 0.004, T_CHUTE + 0.004, t)).normalize();
    _qAtt.setFromUnitVectors(UP, _landAxis);
    _qc.copy(orbitPivot.quaternion).multiply(_qb.setFromAxisAngle(AXIS_X, pitch));
    _qc.slerp(_qAtt, attBlend);
    rocket.quaternion.copy(_qb.copy(orbitPivot.quaternion).invert().multiply(_qc));
    /* after touchdown the SA toppled onto its side and lay there charred
       (the recovery team found the sphere beside a ravine slope); roll it
       about its own centre so it settles on the steppe rather than sinking */
    const tipK = sstep(T_TOUCH + 0.002, T_TOUCH + 0.015, t);
    if (tipK > 0.001) {
      _tipAxis.set(LAND_FD.x, 0, LAND_FD.z);
      _qTip.setFromAxisAngle(_tipAxis, 1.12 * tipK);
      _qw.copy(orbitPivot.quaternion).multiply(rocket.quaternion);
      _cOff.set(0, 1.10, 0).applyQuaternion(_qw);
      _qw.premultiply(_qTip);
      _cOffNew.set(0, 1.10, 0).applyQuaternion(_qw);
      _rocketWorld.copy(vehPos).add(_cOff).sub(_cOffNew);
      _qa.copy(orbitPivot.quaternion).invert();
      rocket.quaternion.copy(_qa).multiply(_qw);
      rocket.position.copy(_rocketWorld).sub(earthGroup.position).applyQuaternion(_qa);
    }
    /* charring of the heat shield / SA surface during entry */
    const charK = sstep(70, 28, altKm) * sstep(T_ENTRY - 0.004, T_ENTRY + 0.02, t);
    if (charK > 0.001) {
      for (const c of craftMats) {
        c.m.color.copy(c.color).lerp(_charCol, charK);
        c.m.roughness = lerp(0.42, 0.86, charK);
        c.m.metalness = lerp(0.5, 0.18, charK);
      }
    } else {
      for (const c of craftMats) {
        c.m.color.copy(c.color); c.m.roughness = 0.42; c.m.metalness = 0.5;
      }
    }
    /* the capsule IS the vehicle by now - the camera targets vehPos */
    if (landBlend > 0.5) capWorld.copy(vehPos);
  } else {
    _landAxis.set(0, -1, 0);
    const charK0 = sstep(70, 28, altKm) * sstep(T_ENTRY - 0.004, T_ENTRY + 0.02, t);
    for (const c of craftMats) {
      c.m.color.copy(c.color).lerp(_charCol, charK0);
      c.m.roughness = lerp(0.42, 0.86, charK0);
      c.m.metalness = lerp(0.5, 0.18, charK0);
    }
  }

  /* --- sun shadow frustum: tight around the pad for launch, then it
     follows the capsule / Gagarin across the landing site --- */
  if (t < T_RETRO - 0.01) {
    if (shadowHalf !== 92) {
      shadowHalf = 92; shadowX = 0; shadowZ = 0;
      sun.target.position.set(0, 0, 0);
      sun.target.updateMatrixWorld();
      sun.position.copy(sun.target.position).addScaledVector(SUNLIGHT_DIR, 280);
      const sc = sun.shadow.camera;
      sc.left = -92; sc.right = 92; sc.top = 92; sc.bottom = -92;
      sc.updateProjectionMatrix();
    }
  } else {
    const withGag = t > T_GAG_CHUTE;
    const sfx = withGag ? (vehPos.x + GAG_SITE.x) * 0.5 : vehPos.x;
    const sfz = withGag ? (vehPos.z + GAG_SITE.z) * 0.5 : vehPos.z;
    const sfh = withGag ? 46 : 42;
    if (sfh !== shadowHalf || Math.abs(sfx - shadowX) + Math.abs(sfz - shadowZ) > 2.5) {
      shadowHalf = sfh; shadowX = sfx; shadowZ = sfz;
      sun.target.position.set(sfx, -BLOCK_H, sfz);
      sun.target.updateMatrixWorld();
      sun.position.copy(sun.target.position).addScaledVector(SUNLIGHT_DIR, 280);
      const sc = sun.shadow.camera;
      sc.left = -sfh; sc.right = sfh; sc.top = sfh; sc.bottom = -sfh;
      sc.updateProjectionMatrix();
    }
  }

  /* --- instrument module separation at 10:35 -------------------------- *
   * The TDU-1 burn was cut short by a leaking valve, so the nominal
   * separation command never came; the PA stayed attached while the
   * spacecraft tumbled, and finally let go ~10 minutes later over the
   * Mediterranean (Gagarin's own report).  Model that late separation:
   * the cone drifts ahead of the heat shield and tumbles away while the
   * SA continues alone. */
  const paSep = sstep(T_PA_SEP, T_PA_SEP + 0.012, t);
  if (paModule) {
    paModule.position.set(0, -16 * paSep, 2.5 * paSep);
    paModule.rotation.set(1.15 * paSep, 0.45 * paSep, 0.55 * paSep);
  }

  /* --- staging ---
   * Every separated piece keeps its own momentum: after the pyrotechnic
   * kick it goes on drifting/tumbling behind the accelerating rocket (in
   * the rocket's frame it recedes along -Y, falling away into the wake).
   * Nothing simply pops out of existence; a piece is only hidden once it
   * is hundreds of metres behind and too small to see. */
  for (const name in SEP) {
    const o = parts[name];
    if (!o) continue;
    const s = SEP[name];
    const dt = Math.max(0, t - s.t0);
    if (dt <= 0) { s.gone = false; }
    if (s.kind === 'booster') {
      /* Korolev cross: pyrotechnics shove each strap-on outward nose-first;
         it pivots about its own centre, then drifts radially and falls
         further and further behind the core, slowly tumbling */
      const kb = clamp(dt / 0.085, 0, 1);
      const e = 1 - (1 - kb) * (1 - kb);
      const after = Math.max(0, dt - 0.085);
      const ca = Math.cos(s.ang), sa = Math.sin(s.ang);
      _sepTip.set(-sa, 0, ca);                           // tangential hinge
      _qSep.setFromAxisAngle(_sepTip, -(1.42 * e + 0.50 * after));
      const roll = Math.sin(s.ang * 2.3 + 1.0) * 0.10 * e + 0.30 * after;
      _qRoll.setFromAxisAngle(_upSep, roll);
      _qSep.multiply(_qRoll);
      const fall = 1400 * after + 8200 * after * after;
      const offR = 24 * e + 20 * after;
      _sepOff.set(ca * offR, -9.0 * Math.pow(e, 1.7) - fall, sa * offR);
      o.quaternion.copy(_qSep);
      o.position.copy(s.c).add(_sepOff).sub(_vSep.copy(s.c).applyQuaternion(_qSep));
      s.gone = fall > 440;
    } else if (s.kind === 'core') {
      /* Block A core + interstage truss: shoved back, then falls away
         behind the Block-E burn, tumbling slowly as it recedes */
      const kc = clamp(dt / 0.07, 0, 1);
      const e = 1 - (1 - kc) * (1 - kc);
      const fall = 950 * dt + 5200 * dt * dt;
      o.position.set(0.8 * dt, -24 * e - fall, 0);
      o.rotation.set(0.42 * e + 1.15 * dt, 0.28 * dt, -0.22 * e - 0.6 * dt);
      s.gone = fall > 430;
    } else {
      /* two shroud petals peel sideways, then keep tumbling and trailing
         behind the stack */
      const side = s.kind === 'fairingL' ? 1 : -1;
      const kf = clamp(dt / 0.05, 0, 1);
      const e = 1 - (1 - kf) * (1 - kf);
      const fall = 900 * dt + 5200 * dt * dt;
      o.position.set(side * (30 * e + 14 * dt), 16 * e - fall, side * (3 * e + 4 * dt));
      o.rotation.set(0.3 * e + 0.8 * dt, side * (0.15 * e + 0.5 * dt), side * (1.05 * e + 1.9 * dt));
      s.gone = fall > 430;
    }
  }
  /* Spacecraft separation at T+688 s: Block E stays in view and keeps
     receding behind the capsule (slow tumble), turning into a distant
     tumbling speck rather than vanishing at a fixed instant */
  const dtSep = Math.max(0, t - T_SEP);
  const beK = clamp(dtSep / 0.02, 0, 1);
  const beE = 1 - (1 - beK) * (1 - beK);
  const blockEBack = 6.0 * beE + 60 * dtSep + 600 * dtSep * dtSep;
  for (const name of ['BlockE_Stage3']) {
    const o = parts[name];
    if (!o) continue;
    o.position.y = capLocal - blockEBack;
    o.rotation.set(0.22 * beE + 1.6 * dtSep, 0.7 * dtSep, 0.4 * dtSep);
  }
  const inOrbit = t >= T_SEP;
  const blockEGone = dtSep > 0 && blockEBack > 58;
  for (const name in parts) {
    const o = parts[name];
    /* the SA and PA are the spacecraft: they must survive every staging
       purge.  The PA itself is hidden once it has tumbled clear. */
    if (paMeshes.has(o)) { o.visible = t < T_PA_SEP + 0.040; continue; }
    if (craftMeshes.has(o)) { o.visible = true; continue; }
    if (inOrbit) {
      o.visible = name === 'BlockE_Stage3' && !blockEGone;
      continue;
    }
    const s = SEP[name];
    o.visible = !(s && s.gone);
  }

  /* --- exhaust --- */
  /* The plume is posed from the vehicle's own transform, so it stays locked to
     the engine bells instead of hanging vertically in world space once the
     rocket lays over into the gravity turn. */
  exhaust.position.copy(vehPos);
  exhaust.quaternion.copy(qOrbit).multiply(_qa.setFromAxisAngle(AXIS_X, axis));
  exhOrigin.copy(vehPos);
  const throttle = throttleAt(t);
  flame.visible = throttle > 0.02;
  flameCore.visible = flame.visible;
  flame.position.set(0, 0.02, 0);
  flameCore.position.set(0, 0.02, 0);
  glow.visible = throttle > 0.02;
  glow.position.set(0, 0.4, 0);
  glow.scale.setScalar(lerp(3, 6, throttle) * lerp(1, 0.8, sstep(T_BOOST_SEP, T_ORBIT, t)));
  glowMat.opacity = throttle * 0.45;
  const fs = lerp(0.6, 1.0, throttle);
  /* in thin air the plume blooms wide and faint; uTime drives the flow.
     The bloom is a mesh scale on x/z so the normals stay truthful. */
  const wide = sstep(15, 70, keyframe(t, ALT_KM));
  const bloom = 1 + wide * 1.1;
  /* while the strap-ons burn the core plume stays slim between them and
     opens to full width the moment they drop */
  const coreSlim = 1 - 0.45 * (1 - sstep(T_BOOST_SEP - 0.01, T_BOOST_SEP + 0.02, t));
  /* near the pad the plume is swallowed by the flame pit: shorten it so it
     does not punch through the deflector, and let the trench-mouth glow
     carry the light out of the opening */
  const padClamp = lerp(0.58, 1.0, sstep(3, 36, h));
  flame.scale.set(fs * bloom * coreSlim * 1.12, fs * padClamp, fs * bloom * coreSlim * 1.12);
  flameCore.scale.set(fs * (1 + wide * 0.8) * 1.06,
                      fs * lerp(0.82, 1.0, sstep(2, 20, h)),
                      fs * (1 + wide * 0.8) * 1.06);
  for (const m of [flameMat, coreMat, boosterMat, verMat, bleMat]) {
    m.uniforms.uWide.value = wide;
    m.uniforms.uTime.value = NOW;
  }
  flameMat.uniforms.uT.value = throttle * 0.8;   // dimmed: the particle
                                                 // sheath carries the detail
  coreMat.uniforms.uT.value = throttle;
  verMat.uniforms.uT.value = throttle;
  /* the strap-on jets die the instant their boosters separate at T+119 s */
  const boThr = throttle * (1 - sstep(T_BOOST_SEP - 0.004, T_BOOST_SEP + 0.006, t));
  boosterMat.uniforms.uT.value = boThr;
  const boPadY = lerp(0.90, 1.0, sstep(2, 26, h));
  for (const m of boosterFlames) { m.visible = boThr > 0.02; m.scale.y = boPadY; }
  for (const m of vernierFlames) m.visible = throttle > 0.02;
  /* flame-trench glow + warm flickering light bathing pad, tower and smoke */
  const padGlow = throttle * (1 - sstep(14, 58, h)) * (1 - dark);
  if (padGlow > 0.01) {
    const flick = 0.80 + 0.20 * Math.sin(NOW * 29.0) * Math.sin(NOW * 13.3 + 0.7);
    const kg = sstep(T_IGNITE, T_IGNITE + 0.012, t);
    mouthGlow.visible = true;
    mouthGlow.position.set(0, -12.0, 23.0);
    mouthGlow.scale.setScalar(lerp(3.2, 5.2, kg) * (1 + 0.25 * sstep(T_LIFT, T_LIFT + 0.03, t)));
    mouthGlowMat.opacity = padGlow * flick * 0.55;
    padLightA.position.set(0, -10.5, 25.0);
    padLightA.intensity = padGlow * flick * 1700;
    padLightB.position.set(0, 4.5, 7.0);
    padLightB.intensity = padGlow * flick * 700;
  } else if (mouthGlow.visible) {
    mouthGlow.visible = false; mouthGlowMat.opacity = 0;
    padLightA.intensity = 0; padLightB.intensity = 0;
  }
  /* pre-launch LOX boil-off wisps around the stack */
  const vapK = (1 - sstep(T_IGNITE - 0.004, T_IGNITE + 0.012, t)) * (1 - dark);
  for (const v of vapor) {
    if (vapK < 0.01) { if (v.sp.visible) v.sp.visible = false; continue; }
    const ph = (NOW * 0.16 + v.seed) % 1;
    const aa = v.ang + ph * 0.55;
    const rr = v.r + ph * 2.6;
    v.sp.visible = true;
    v.sp.position.set(Math.cos(aa) * rr, v.y - ph * 7.0 + Math.sin(ph * 6 + v.seed * 9) * 0.3,
                      Math.sin(aa) * rr);
    v.sp.scale.setScalar(v.s + ph * 4.5);
    v.sp.material.opacity = Math.sin(Math.PI * ph) * 0.20 * vapK;
  }
  /* the Block-E burn: hot-staged from T+294 s to cutoff at insertion,
     blooming hard in the near-vacuum above 145 km */
  const bleThr = sstep(T_BLE_IGN, T_BLE_IGN + 0.018, t) *
                 (1 - sstep(T_ORBIT - 0.012, T_ORBIT + 0.004, t));
  bleMat.uniforms.uT.value = bleThr;
  bleFlame.visible = bleThr > 0.02;
  bleFlame.scale.set(1.08 * (1 + wide * 1.1), 1, 1.08 * (1 + wide * 1.1));
  /* staging flashes at strap-on, shroud and core separation */
  const stagePulse = [flareAt(T_BOOST_SEP, t), flareAt(T_FAIR_SEP, t), flareAt(T_CORE_SEP, t)];
  for (let i = 0; i < 3; i++) {
    stageFlashes[i].sp.visible = stagePulse[i] > 0.01;
    stageFlashes[i].mat.opacity = stagePulse[i] * 0.55;
  }
  /* pyrotechnic separation at T+688 s: one hard flash at the interface,
     a light pop on the hardware, and it settles. The flash must sit ON the
     capsule / Block-E interface: the capsule snaps down to the rocket origin
     over the snap window while the whole rocket group is being scaled up for
     the orbital view, and the exhaust group this sprite rides in is NOT
     scaled - so track the rendered interface explicitly: capsule bottom in
     the rocket frame (baked base 32.84 + the snap shift) x the rocket scale. */
  const flare = sstep(T_SEP - 0.002, T_SEP + 0.004, t) * (1 - sstep(T_SEP + 0.02, T_SEP + 0.065, t));
  const ifY = (32.84 + capLocal) * lerp(1, ORBIT_CAP_SCALE, orbBlend);
  sepFlash.visible = flare > 0.01;
  sepFlash.position.set(0, ifY, 0);
  sepLight.position.set(0, ifY, 0);
  /* the chase camera pulls back fast, so the flash grows with the blend to
     keep its apparent size up while it fades - but stays a compact spark at
     the interface, not a ball that swallows the capsule */
  sepFlash.scale.setScalar((4 + 14 * sstep(T_SEP, T_SEP + 0.012, t)) * (1 + 8 * orbBlendAt(t)));
  sepFlashMat.opacity = flare * 0.85;
  sepLight.intensity = flare * 300;

  /* --- landing effects --- */
  /* the TDU-1 burn: a short, tight jet firing forward while the capsule
     flies tail-first */
  /* The 39 s burn is only ~0.2 s of the 95 s show; widen the envelope just
     enough for the flame to register, without moving the event itself. */
  const retroThr = sstep(T_RETRO, T_RETRO + 0.003, t) *
                   (1 - sstep(T_RETRO_END + 0.001, T_RETRO_END + 0.005, t));
  retroFlame.visible = retroThr > 0.02;
  if (retroFlame.visible) {
    retroFlame.position.copy(vehPos).addScaledVector(_landAxis, -2.70 * capScaleNow);
    retroFlame.quaternion.copy(_qAtt);
    retroFlame.scale.setScalar(capScaleNow);
    retroMat.uniforms.uT.value = retroThr;
    retroMat.uniforms.uWide.value = 1;              // it fires in vacuum
    retroMat.uniforms.uTime.value = NOW;
  }
  /* re-entry plasma: 3D bow-shock plasma sheath & outer ionized wake tightly
     wrapping the ALWAYS-VISIBLE charred Vostok SA capsule */
  const plasma = sstep(88, 62, altKm) * (1 - sstep(18, 8, altKm)) * attBlend;
  plasmaSheath.visible = plasmaWake.visible = plasma > 0.01;
  if (plasmaSheath.visible) {
    const flick = 0.85 + 0.15 * Math.sin(NOW * 29) * Math.sin(NOW * 17.3);
    // Center the bow-shock cup directly on the SA sphere (~1.12 units above SA/PA interface)
    _a.copy(vehPos).addScaledVector(_landAxis, 1.12 * capScaleNow);
    plasmaSheath.position.copy(_a);
    plasmaSheath.quaternion.copy(_qAtt);
    plasmaSheath.scale.setScalar(capScaleNow * (0.98 + 0.03 * flick));
    plasmaSheath.material.uniforms.uTime.value = NOW;
    plasmaSheath.material.uniforms.uPow.value = plasma * flick;
    plasmaWake.position.copy(_a);
    plasmaWake.quaternion.copy(_qAtt);
    plasmaWake.scale.setScalar(capScaleNow * (1.0 + 0.04 * flick));
    plasmaWake.material.uniforms.uTime.value = NOW;
    plasmaWake.material.uniforms.uPow.value = plasma * flick;
    plasmaLight.position.copy(_a).addScaledVector(_landAxis, -1.55 * capScaleNow);
    plasmaLight.intensity = plasma * flick * 160 * capScaleNow;
  } else {
    plasmaLight.intensity = 0;
  }
  /* the capsule's white canopy: reefed open over a moment, swaying gently;
     after touchdown it collapses and lies as a heap of white cloth beside
     the capsule (the descent module and its canopy are still there in the
     final tableau) */
  const chuteK = sstep(T_CHUTE, T_CHUTE + 0.008, t);
  const capCollapse = sstep(T_TOUCH - 0.0005, T_TOUCH + 0.008, t);
  chute.visible = chuteK > 0.005;
  if (chute.visible) {
    const ud = chute.userData;
    const swayA = 1 - sstep(T_TOUCH - 0.006, T_TOUCH, t);
    const sway = Math.sin(NOW * 0.9) * 0.070 * swayA;
    const cLow = Math.pow(capCollapse, 0.55);
    const colX = vehPos.x + (-13.0 * LAND_SIDE.x + 8.0 * LAND_FD.x);
    const colZ = vehPos.z + (-13.0 * LAND_SIDE.z + 8.0 * LAND_FD.z);
    // riser sits on top of the SA; lines stay attached through the descent
    chute.position.set(lerp(vehPos.x, colX, cLow), lerp(vehPos.y + 2.38, -BLOCK_H + 0.05, cLow),
                       lerp(vehPos.z, colZ, cLow));
    chute.rotation.set(Math.sin(NOW * 0.7 + 1) * 0.055 * swayA - capCollapse * 0.10,
                       capCollapse * 0.85,
                       sway + capCollapse * 0.14);
    chute.scale.set(lerp(0.25, 1, chuteK) * (1 + 0.04 * capCollapse),
                    lerp(0.35, 1, chuteK),
                    lerp(0.25, 1, chuteK) * (1 - 0.06 * capCollapse));
    ud.dome.position.y = -ud.rimOffset + ud.lineLen * (1 - capCollapse);
    ud.lines.scale.y = 1 - capCollapse;
    drapeCanopy(chute, capCollapse, 0.7);
    ud.dome.material.opacity = 1;
    ud.lines.material.opacity = 0.90 * (1 - sstep(0.02, 0.45, capCollapse));
  }
  /* --- Gagarin's own descent: 7 km pyrotechnic Hatch #1 blow (T_EJECT),
     ~2 s delay, then solid-rocket seat ejection (T_SEAT_FIRE), seat separation
     at 4 km, twin orange canopies, and touchdown on the Saratov steppe --- */
  const hatchT = (t - T_EJECT) / 0.0022;
  const saCenterY = vehPos.y + 1.12;
  saHatchHole.visible = t >= T_EJECT && t < T_TOUCH + 0.02;
  if (saHatchHole.visible) {
    saHatchHole.position.set(vehPos.x + LAND_SIDE.x * 1.14, saCenterY, vehPos.z + LAND_SIDE.z * 1.14);
    saHatchHole.lookAt(vehPos.x + LAND_SIDE.x * 3.0, saCenterY, vehPos.z + LAND_SIDE.z * 3.0);
  }
  saHatch.visible = t >= T_EJECT - 0.002 && t < T_EJECT + 0.014;
  if (saHatch.visible) {
    if (hatchT <= 0) {
      saHatch.position.set(vehPos.x, saCenterY, vehPos.z);
      saHatch.quaternion.setFromUnitVectors(UP, LAND_SIDE);
    } else {
      saHatch.position.set(
        vehPos.x + LAND_SIDE.x * (hatchT * 6.5),
        saCenterY + hatchT * 2.8 - hatchT * hatchT * 1.6,
        vehPos.z + LAND_SIDE.z * (hatchT * 6.5));
      saHatch.rotation.set(hatchT * 2.4, hatchT * 3.1, hatchT * 1.8);
    }
  }
  const flHatch = t >= T_EJECT ? (1 - sstep(T_EJECT, T_EJECT + 0.0014, t)) : 0;
  const flSeat = t >= T_SEAT_FIRE ? (1 - sstep(T_SEAT_FIRE, T_SEAT_FIRE + 0.0018, t)) : 0;
  const flEject = Math.max(flHatch, flSeat);
  ejectFlash.visible = flEject > 0.02;
  if (ejectFlash.visible) {
    ejectFlash.position.set(vehPos.x + LAND_SIDE.x * 1.35, saCenterY + 0.1, vehPos.z + LAND_SIDE.z * 1.35);
    ejectFlash.scale.setScalar(1.2 + flEject * 3.6);
    ejectFlashMat.opacity = flEject * 0.92;
  }

  const gagK = sstep(T_SEAT_FIRE, T_SEAT_FIRE + 0.003, t);
  const gagTouchK = sstep(T_GAG_TOUCH, T_GAG_TOUCH + 0.006, t);
  const airborneK = 1 - sstep(T_GAG_TOUCH - 0.002, T_GAG_TOUCH + 0.004, t);
  if (cosmonaut) {
    cosmonaut.visible = t >= T_SEAT_FIRE;
    if (cosmonaut.visible) {
      gagPose(t, _landPos);
      cosmonaut.position.copy(_landPos);
      const yaw = Math.atan2(vehPos.x - _landPos.x, vehPos.z - _landPos.z);
      _qa.setFromAxisAngle(UP, yaw);
      const swA = 0.85 * airborneK;
      _qb.setFromAxisAngle(AXIS_X, Math.sin(NOW * 1.35) * 0.055 * swA);
      _qc.setFromAxisAngle(_landFwdAxis.set(LAND_FD.x, 0, LAND_FD.z),
                           Math.sin(NOW * 1.12 + 1.3) * 0.085 * swA);
      cosmonaut.quaternion.copy(_qc).multiply(_qa).multiply(_qb);
      poseCosmonautRig(t);
    }
  }
  /* his orange main canopy (PS-6415): lines converge on his harness; the
     whole canopy swings like a pendulum from the riser and, after touchdown,
     collapses into a soft heap of cloth beside him */
  const gagChuteK = sstep(T_GAG_CHUTE, T_GAG_CHUTE + 0.003, t);
  const gagCollapse = sstep(T_GAG_TOUCH - 0.0010, T_GAG_TOUCH + 0.0065, t);
  gagChute.visible = gagChuteK > 0.005 && gagK > 0.01;
  if (gagChute.visible && cosmonaut) {
    const ud = gagChute.userData, gp = cosmonaut.position;
    const cLow = Math.pow(gagCollapse, 0.55);
    const tiltV = Math.sin(NOW * 1.12 + 2) * 0.060 * airborneK + gagCollapse * 0.14;
    const tiltD = Math.sin(NOW * 0.85 + 0.4) * 0.040 * airborneK - gagCollapse * 0.08;
    _qCanA.setFromAxisAngle(LAND_VIEW_H, tiltV);
    _qCanB.setFromAxisAngle(LAND_VPERP, tiltD);
    gagChute.quaternion.copy(_qCanA).multiply(_qCanB);
    if (gagCollapse > 0) {
      _qCanB.setFromAxisAngle(UP, gagCollapse * 0.65);
      gagChute.quaternion.premultiply(_qCanB);
    }
    const colX = gp.x + (-4.8 * LAND_SIDE.x + 0.8 * LAND_FD.x);
    const colZ = gp.z + (-4.8 * LAND_SIDE.z + 0.8 * LAND_FD.z);
    gagChute.position.set(lerp(gp.x, colX, cLow), lerp(gp.y + 1.48, -BLOCK_H + 0.055, cLow),
                          lerp(gp.z, colZ, cLow));
    gagChute.scale.set(lerp(0.28, 1, gagChuteK) * (1 + 0.04 * gagCollapse),
                       lerp(0.35, 1, gagChuteK),
                       lerp(0.28, 1, gagChuteK) * (1 - 0.06 * gagCollapse));
    ud.dome.position.y = -ud.rimOffset + ud.lineLen * (1 - gagCollapse);
    ud.lines.scale.y = 1 - gagCollapse;
    drapeCanopy(gagChute, gagCollapse, 1.9);
    ud.dome.material.opacity = 1;
    ud.lines.material.opacity = 0.85 * (1 - sstep(0.02, 0.38, gagCollapse));
  }
  /* his reserve canopy: deployed lower down (he landed under two); lines
     also converge on his harness, and it leans to the opposite side so both
     orange canopies read clearly */
  const resK = sstep(T_RESERVE, T_RESERVE + 0.004, t);
  const resCollapse = sstep(T_GAG_TOUCH - 0.0005, T_GAG_TOUCH + 0.0070, t);
  gagReserve.visible = resK > 0.005 && gagK > 0.01 && !!cosmonaut;
  if (gagReserve.visible && cosmonaut) {
    const ud = gagReserve.userData, gp = cosmonaut.position;
    const cLow = Math.pow(resCollapse, 0.55);
    const lean = 0.26 * resK + Math.sin(NOW * 1.0 + 0.8) * 0.040 * airborneK * resK;
    _qCanA.setFromAxisAngle(LAND_VIEW_H, -lean + resCollapse * 0.22);
    _qCanB.setFromAxisAngle(LAND_VPERP, 0.04 + Math.sin(NOW * 0.8 + 2.1) * 0.03 * airborneK);
    gagReserve.quaternion.copy(_qCanA).multiply(_qCanB);
    if (resCollapse > 0) {
      _qCanB.setFromAxisAngle(UP, resCollapse * 1.2);
      gagReserve.quaternion.premultiply(_qCanB);
    }
    const colX = gp.x + (1.6 * LAND_SIDE.x - 3.6 * LAND_FD.x);
    const colZ = gp.z + (1.6 * LAND_SIDE.z - 3.6 * LAND_FD.z);
    gagReserve.position.set(lerp(gp.x, colX, cLow), lerp(gp.y + 1.42, -BLOCK_H + 0.05, cLow),
                            lerp(gp.z, colZ, cLow));
    gagReserve.scale.set(lerp(0.20, 1, resK) * (1 + 0.04 * resCollapse),
                         lerp(0.35, 1, resK),
                         lerp(0.20, 1, resK) * (1 - 0.06 * resCollapse));
    ud.dome.position.y = -ud.rimOffset + ud.lineLen * (1 - resCollapse);
    ud.lines.scale.y = 1 - resCollapse;
    drapeCanopy(gagReserve, resCollapse, 3.4);
    ud.dome.material.opacity = 1;
    ud.lines.material.opacity = 0.85 * (1 - sstep(0.02, 0.38, resCollapse));
  }
  /* ejection seat + twin solid-fuel rocket flames + drogue: rockets out at
     T_SEAT_FIRE and falls away at about 4 km (T_SEAT_SEP) */
  if (cosmonaut && cosmonaut.visible && t >= T_SEAT_FIRE && t < T_SEAT_SEP + 0.012) {
    const seated = 1 - sstep(T_SEAT_SEP - 0.001, T_SEAT_SEP + 0.002, t);
    const fall = sstep(T_SEAT_SEP, T_SEAT_SEP + 0.012, t);
    const burn = sstep(T_SEAT_FIRE, T_SEAT_FIRE + 0.0008, t) *
                 (1 - sstep(T_SEAT_FIRE + 0.0038, T_SEAT_FIRE + 0.0055, t));
    const gp = cosmonaut.position;
    ejectSeat.visible = true;
    ejectSeat.quaternion.copy(cosmonaut.quaternion);
    ejectSeat.position.set(
      gp.x + LAND_FD.x * fall * 5.0,
      gp.y + 0.22 - fall * (5.0 + 30.0 * fall),
      gp.z + LAND_FD.z * fall * 5.0);
    ejectSeat.rotateX(-0.42 * burn + fall * 0.9);
    seatFlameMat.uniforms.uT.value = burn;
    seatFlameMat.uniforms.uWide.value = 0.25;
    seatFlameMat.uniforms.uTime.value = NOW;
    for (const sf of seatFlames) sf.visible = burn > 0.02;
    const drogK = sstep(T_SEAT_FIRE + 0.0042, T_SEAT_FIRE + 0.0062, t);
    seatChute.visible = seated > 0.04 && drogK > 0.02;
    if (seatChute.visible) {
      seatChute.position.set(ejectSeat.position.x + LAND_FD.x * 0.55,
                             ejectSeat.position.y + 1.15,
                             ejectSeat.position.z + LAND_FD.z * 0.55);
      seatChute.scale.setScalar(lerp(0.35, 1, drogK));
      seatChute.userData.dome.material.opacity = 0.95 * seated;
      seatChute.userData.lines.material.opacity = 0.85 * seated;
      seatChute.rotation.z = Math.sin(NOW * 2.1) * 0.05;
    }
  } else if (ejectSeat.visible) {
    ejectSeat.visible = false; seatChute.visible = false;
    for (const sf of seatFlames) sf.visible = false;
  }
  /* contact shadows: fade in as the capsule and Gagarin approach the
     steppe, then sit under them at touchdown */
  const capH = Math.max(0, landAlt(t));
  const gagH = Math.max(0, cosmonaut ? cosmonaut.position.y + BLOCK_H : 0);
  capsuleShadow.visible = t > T_RETRO;
  if (capsuleShadow.visible) {
    capsuleShadow.position.set(vehPos.x, -BLOCK_H + 0.09, vehPos.z);
    capsuleShadow.scale.setScalar(5.2);
    capsuleShadow.material.opacity = clamp(1 - capH / 14) * 0.52 *
      sstep(T_RETRO, T_RETRO + 0.01, t);
  }
  gagShadow.visible = !!(cosmonaut && cosmonaut.visible);
  if (gagShadow.visible) {
    gagShadow.position.set(cosmonaut.position.x, -BLOCK_H + 0.09, cosmonaut.position.z);
    gagShadow.scale.setScalar(2.1);
    gagShadow.material.opacity = clamp(1 - gagH / 10) * 0.55;
  }
  /* touchdown: one burst of steppe dust, reusing the smoke pool */
  if (t < T_TOUCH) dustFired = false;
  else if (!dustFired) {
    dustFired = true;
    for (let n = 0; n < 18; n++) {
      const p = smoke[n];
      const ang = Math.random() * Math.PI * 2;
      p.age = 0; p.life = 1.4 + Math.random() * 1.4;
      p.sp.position.set(vehPos.x + Math.cos(ang) * 1.2, vehPos.y + 0.1, vehPos.z + Math.sin(ang) * 1.2);
      p.vx = Math.cos(ang) * (1.6 + Math.random() * 2.6);
      p.vz = Math.sin(ang) * (1.6 + Math.random() * 2.6);
      p.vy = 0.6 + Math.random() * 1.2;
      p.s0 = 0.8; p.s1 = 3.2 + Math.random() * 2.4;
      p.alpha = 0.42;
      p.sp.material.color.setRGB(0.68, 0.60, 0.48);
      p.sp.visible = true;
    }
  }
  /* Gagarin's boots land in the soft ploughed soil with a small dust burst */
  if (t < T_GAG_TOUCH) gagDustFired = false;
  else if (!gagDustFired && cosmonaut) {
    gagDustFired = true;
    for (let n = 0; n < 10; n++) {
      const p = smoke[(30 + n) % SMOKE_N];
      const ang = Math.random() * Math.PI * 2;
      p.age = 0; p.life = 1.0 + Math.random() * 1.0;
      p.sp.position.set(cosmonaut.position.x + Math.cos(ang) * 0.28, cosmonaut.position.y + 0.08,
                        cosmonaut.position.z + Math.sin(ang) * 0.28);
      p.vx = Math.cos(ang) * (0.8 + Math.random() * 1.4);
      p.vz = Math.sin(ang) * (0.8 + Math.random() * 1.4);
      p.vy = 0.30 + Math.random() * 0.7;
      p.s0 = 0.25; p.s1 = 1.1 + Math.random() * 0.8;
      p.alpha = 0.40;
      p.sp.material.color.setRGB(0.55, 0.47, 0.37);
      p.sp.visible = true;
    }
  }

  /* the plasma trail streams opposite the heat shield's leading face */
  _entryDir.copy(_landAxis).negate();
  updatePlume(dt, throttle, boThr, bleThr, wide,
              { pow: plasma, pos: vehPos, dir: _entryDir, scale: capScaleNow });
  updateSmoke(t, dt, dark);

  /* --- camera --- */
  if (!freeCam) {
    cameraRig(t, h, RE, a, surfY, vehPos, capWorld, axis);
    /* landing chase: take over from the orbital camera just BEFORE
       retrofire (the burn is short on the compressed clock, so the camera
       must already be there), and tighten in as the capsule descends,
       lifting the target to frame the canopy once it is out */
    const camLand = sstep(T_RETRO - 0.015, T_RETRO + 0.008, t);
    if (camLand > 0) {
      const aspectFix = Math.max(1, 0.95 / camera.aspect);
      /* when the canopy is out the camera must sit far back and nearly
         level, or the dome fills the frame */
      const chuteVis = sstep(T_CHUTE - 0.004, T_CHUTE + 0.01, t) *
                       (1 - sstep(T_TOUCH, T_TOUCH + 0.010, t));
      const dist = (10 + 2.0 * capScaleNow) * lerp(1.6, 1.0, sstep(T_RETRO, T_CHUTE, t)) *
                   lerp(1, 2.4, chuteVis) * aspectFix;
      const ang = 0.8 + sstep(T_RETRO, T_TOUCH, t) * 1.2;   // slow arc around it
      _lc.set(Math.sin(ang) * dist, dist * lerp(0.38, 0.18, chuteVis), Math.cos(ang) * dist);
      camPos.lerp(_a.copy(vehPos).add(_lc), camLand);
      /* the SA centre is ~1.1 units above the group origin once the PA is
         gone; lift the aim point so the sphere is not framed low */
      const tgtUp = 7 * chuteVis + 1.1;
      camTgt.lerp(_b.copy(vehPos).add(_c.set(0, tgtUp, 0)), camLand);

      /* once Gagarin is under his canopies, follow HIM down: a close
         three-quarter view holding the figure, both orange canopies and
         the ploughed field (the SK-1 model is the star of this beat) */
      const gagCamK = (cosmonaut && cosmonaut.visible)
        ? sstep(T_GAG_CHUTE - 0.003, T_GAG_CHUTE + 0.007, t) : 0;
      if (gagCamK > 0.001) {
        const gg = cosmonaut.position;
        const nearG = sstep(T_GAG_TOUCH - 0.010, T_GAG_TOUCH + 0.0005, t);
        const midUp = lerp(4.95, 1.70, nearG);
        const gDist = 22.5 * aspectFix * lerp(1.0, 0.46, nearG);
        // fixed world view azimuth: sun over the camera's left shoulder
        _d.set(LAND_VIEW.x, 0.21, LAND_VIEW.z).normalize();
        _e.copy(_d).applyAxisAngle(UP, 0.14 * sstep(T_GAG_CHUTE, T_GAG_TOUCH, t));
        // keep the canopies and Gagarin right of the mission panel
        const sh = 2.6 * (1 - 0.50 * nearG);
        _f.set(gg.x + LAND_VPERP.x * sh, gg.y + midUp, gg.z + LAND_VPERP.z * sh);
        _lc.copy(_e).multiplyScalar(gDist);
        camPos.lerp(_a.copy(_f).add(_lc), gagCamK);
        camTgt.lerp(_f, gagCamK);
      }
      /* at the very end hold both landings in one frame: Gagarin in the
         foreground with the charred SA 16 m behind him, seen across the
         sunlit steppe */
      const duoK = (cosmonaut && cosmonaut.visible)
        ? sstep(T_GAG_TOUCH - 0.007, T_GAG_TOUCH + 0.0008, t) : 0;
      if (duoK > 0.001) {
        _e.set(-LAND_SIDE.z, 0, LAND_SIDE.x);           // perpendicular to the pair
        if (_e.x * -0.50 + _e.z * 0.84 < 0) _e.multiplyScalar(-1);
        _d.set(cosmonaut.position.x - LAND_SIDE.x * (LAND_SEP * 0.5 + 0.4),
               -BLOCK_H + 1.10,
               cosmonaut.position.z - LAND_SIDE.z * (LAND_SEP * 0.5 + 0.4));
        _f.set(_d.x + _e.x * 18.0 * aspectFix, -BLOCK_H + 4.0 * aspectFix,
               _d.z + _e.z * 18.0 * aspectFix);
        camPos.lerp(_f, duoK);
        camTgt.lerp(_d, duoK);
      }
    }
    /* a short jolt as the pyrotechnics fire, plus the shudder of ignition
       and the first seconds of lift-off */
    const shake = sstep(T_SEP - 0.003, T_SEP, t) * (1 - sstep(T_SEP + 0.006, T_SEP + 0.06, t));
    if (shake > 0) {
      const s = shake * 1.4;
      camPos.x += (Math.random() - 0.5) * s;
      camPos.y += (Math.random() - 0.5) * s;
      camPos.z += (Math.random() - 0.5) * s;
    }
    const liftShake = sstep(T_IGNITE, T_IGNITE + 0.012, t) *
                      (1 - sstep(T_LIFT + 0.004, T_LIFT + 0.052, t));
    if (liftShake > 0) {
      const s = liftShake * 0.95;
      camPos.x += (Math.random() - 0.5) * s;
      camPos.y += (Math.random() - 0.5) * s * 0.7;
      camPos.z += (Math.random() - 0.5) * s;
    }
    camera.position.copy(camPos);
    camera.lookAt(camTgt);
  } else {
    controls.update();
  }

  /* --- readouts --- */
  const mt = missionTime(t);
  const sign = mt < 0 ? '&minus;' : '+';
  const at = Math.abs(mt);
  clockEl.innerHTML = 'T' + sign + String(Math.floor(at / 60)).padStart(2, '0') + ':' +
                      String(Math.floor(at % 60)).padStart(2, '0');
  let phEntry = PHASES[0];
  for (const e of PHASES) if (t >= e[0]) phEntry = e;
  phaseEl.innerHTML = phEntry[1];
  eventTimeEl.textContent = 'Moscow ' + mskAt(mt) + '  ·  UTC ' + utcAt(mt);
  if (miniEl) {
    miniEl.textContent = clockEl.textContent + ' · ' +
      phEntry[1].replace(/\s{2}-\s{2}/, ' - ');
  }
  altEl.textContent = Math.round(keyframe(t, ALT_KM)) + ' km';
  velEl.textContent = Math.round(keyframe(t, VEL_MS) / 10) * 10 + ' m/s';
  accEl.textContent = keyframe(t, ACC_G).toFixed(2) + ' g';
  massEl.textContent = massTonnes(mt).toFixed(1) + ' t';
  /* Slant range back to the pad, in real km: the great-circle arc of the
     ground track (wrapped, so it shrinks again as the capsule laps the
     pad), not the integrated path length. After retrofire converge on the
     real figure: the landing site lies ~1,400 km from Baikonur. */
  const wrap = ((downAngle(t) % (Math.PI * 2)) + Math.PI * 2) % (Math.PI * 2);
  const arcKm = Math.min(wrap, Math.PI * 2 - wrap) * EARTH_R * M_PER_UNIT / 1000;
  let rangeKm = Math.hypot(altKm, arcKm);
  if (t > T_RETRO) rangeKm = lerp(RANGE_AT_RETRO, 1400, sstep(T_RETRO, T_TOUCH, t));
  rangeEl.textContent = rangeKm < 10 ? rangeKm.toFixed(1) + ' km' : Math.round(rangeKm) + ' km';
  compEl.textContent = timeCompression().toFixed(0) + '\u00d7';
  tOrbitEl.textContent = (ORBIT_PERIOD / 60).toFixed(2) + ' min';
  tIncEl.textContent = '64.95°';
  tPeApEl.textContent = '181 × 327 km';
  tDarkEl.textContent = Math.round(dark * 100) + '%';
  seek.value = Math.round(t * 1000);
}

/* ==================================================================== *
 *  loop
 * ==================================================================== */
let last = performance.now();
renderer.setAnimationLoop(() => {
  const now = performance.now();
  const dt = Math.min(0.05, (now - last) / 1000);
  last = now;
  NOW += dt;
  if (playing && ready) T = Math.min(1, T + dt * RATE / DURATION);
  applyTimeline(T, dt);
  renderer.render(scene, camera);
  if (ready && !window.__launchReady) {
    window.__launchReady = true;
    loadEl.classList.add('done');
  }
});
