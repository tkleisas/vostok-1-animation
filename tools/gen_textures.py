"""Generate the tiling PBR texture sets used by the pad GLB and the web app.

Run with the system Python (needs numpy + Pillow):

    python3 tools/gen_textures.py

Outputs:
    assets/textures/steppe/  steppe_albedo.jpg, steppe_normal.jpg,
                             steppe_macro.png, soil_albedo.jpg,
                             snow_albedo.jpg
    assets/textures/pad/     concrete_albedo.jpg, concrete_normal.jpg,
                             concrete_dark_albedo.jpg, steel_albedo.jpg,
                             steel_normal.jpg, steel_dark_albedo.jpg,
                             red_albedo.jpg, white_albedo.jpg,
                             hazard_albedo.jpg, asphalt_albedo.jpg

All textures are seamless (FFT-synthesised periodic noise).  Textures are
generated rather than photographed so the repository keeps a single
self-contained source of truth and no external licences.
"""
import os
import numpy as np
from PIL import Image, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_STEPPE = os.path.join(ROOT, 'assets', 'textures', 'steppe')
OUT_PAD = os.path.join(ROOT, 'assets', 'textures', 'pad')
os.makedirs(OUT_STEPPE, exist_ok=True)
os.makedirs(OUT_PAD, exist_ok=True)


# ---------------------------------------------------------------- noise utils
def fbm(shape, beta=2.0, seed=0, aniso=(1.0, 1.0)):
    """Periodic (tileable) power-law noise, zero mean / unit std.
    aniso=(sx, sy) scales frequency axes: sx<1 stretches features along x."""
    rng = np.random.default_rng(seed)
    w = rng.standard_normal(shape)
    F = np.fft.fft2(w)
    fy = np.fft.fftfreq(shape[0])[:, None] * aniso[1]
    fx = np.fft.fftfreq(shape[1])[None, :] * aniso[0]
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1.0
    filt = 1.0 / (f ** beta)
    filt[0, 0] = 0.0
    out = np.real(np.fft.ifft2(F * filt))
    out -= out.mean()
    out /= out.std() + 1e-9
    return out


def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def to01(x):
    return np.clip(x * 0.5 + 0.5, 0.0, 1.0)


def mix(a, b, t):
    if t.ndim == 2:
        t = t[:, :, None]
    return a * (1.0 - t) + b * t


def rgb(r, g, b):
    return np.array([r, g, b], dtype=np.float32) / 255.0


def save_jpg(arr, path, quality=90):
    img = Image.fromarray(np.clip(arr * 255.0 + 0.5, 0, 255).astype(np.uint8))
    img.convert('RGB').save(path, quality=quality, optimize=True)


def normal_from_height(h, strength=2.0):
    """Tileable tangent-space normal map (OpenGL / glTF convention: +Y up)."""
    dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5
    dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5
    nx = -dx * strength
    ny = dy * strength          # image rows grow downward -> flip for +Y
    nz = np.ones_like(h)
    l = np.sqrt(nx * nx + ny * ny + nz * nz)
    n = np.stack([nx / l, ny / l, nz / l], axis=-1)
    return n * 0.5 + 0.5


# ------------------------------------------------------------------- steppe
print('steppe...')
S = 1024
n_large = fbm((S, S), beta=2.8, seed=11)
n_mid = fbm((S, S), beta=2.0, seed=12)
n_fine = fbm((S, S), beta=1.15, seed=13)
n_soil = fbm((S, S), beta=2.3, seed=14)
# wind-combed dry-grass streaks (stretched along one diagonal-ish axis)
n_streak = fbm((S, S), beta=1.5, seed=15, aniso=(0.35, 1.8))
n_speck = fbm((S, S), beta=0.6, seed=16)

tan = rgb(158, 136, 92)
olive = rgb(116, 111, 72)
soil = rgb(112, 92, 64)
pale = rgb(186, 165, 118)
dark = rgb(88, 76, 55)

col = np.empty((S, S, 3), dtype=np.float32)
col[:] = tan
col = mix(col, olive, sstep(-0.6, 0.5, n_mid) * 0.55)
col = mix(col, soil, sstep(0.1, 0.9, n_soil) * 0.42)
col = mix(col, pale, sstep(0.0, 0.9, n_large) * 0.28)
col = mix(col, dark, sstep(0.35, 1.1, -n_large + 0.4 * n_soil) * 0.20)
# fine mottling + dry-grass fibre streaks
col *= (0.90 + 0.13 * n_fine + 0.09 * n_streak)[:, :, None]
# scattered pale straw stalks and dark clods
col = mix(col, pale * 1.08, (sstep(1.15, 1.9, n_speck) * 0.55))
col = mix(col, dark * 0.8, (sstep(1.3, 2.0, -n_speck) * 0.35))
# gentle large-scale tonal drift so tiles never read flat
col *= (0.94 + 0.10 * n_large)[:, :, None]
save_jpg(np.clip(col, 0, 1), os.path.join(OUT_STEPPE, 'steppe_albedo.jpg'), 90)

h = 0.55 * n_fine + 0.35 * n_mid + 0.25 * n_streak + 0.3 * n_speck
save_jpg(normal_from_height(h, 1.5), os.path.join(OUT_STEPPE, 'steppe_normal.jpg'), 92)

macro = np.zeros((256, 256, 3), dtype=np.float32)
macro[:, :, 0] = to01(fbm((256, 256), beta=3.0, seed=21))
macro[:, :, 1] = to01(fbm((256, 256), beta=1.9, seed=22))
macro[:, :, 2] = to01(fbm((256, 256), beta=1.1, seed=23))
Image.fromarray(np.clip(macro * 255 + 0.5, 0, 255).astype(np.uint8)).save(
    os.path.join(OUT_STEPPE, 'steppe_macro.png'))

print('soil + snow...')
S2 = 512
soil_base = rgb(108, 87, 66)
soil_dry = rgb(146, 122, 96)
soil_wet = rgb(80, 64, 50)
ns1 = fbm((S2, S2), beta=2.2, seed=31)
ns2 = fbm((S2, S2), beta=1.2, seed=32)
ns3 = fbm((S2, S2), beta=0.55, seed=33)
sc = np.empty((S2, S2, 3), dtype=np.float32)
sc[:] = soil_base
sc = mix(sc, soil_wet, sstep(0.0, 0.9, ns1) * 0.38)
sc = mix(sc, soil_dry, sstep(0.1, 1.0, -ns1 + 0.5 * ns2) * 0.52)
sc *= (0.92 + 0.13 * ns2 + 0.08 * ns3)[:, :, None]
# clods: small pale/dark lumps
sc = mix(sc, soil_dry * 1.15, sstep(1.2, 2.0, ns3) * 0.34)
sc = mix(sc, soil_wet * 0.82, sstep(1.25, 2.0, -ns3) * 0.30)
save_jpg(np.clip(sc, 0, 1), os.path.join(OUT_STEPPE, 'soil_albedo.jpg'), 90)

sn1 = fbm((S2, S2), beta=2.4, seed=41)
sn2 = fbm((S2, S2), beta=1.3, seed=42)
snow = np.empty((S2, S2, 3), dtype=np.float32)
snow[:] = rgb(222, 228, 233)
snow = mix(snow, rgb(196, 208, 220), sstep(-0.5, 0.6, sn1) * 0.5)
snow = mix(snow, rgb(238, 241, 243), sstep(0.0, 0.9, sn2) * 0.4)
# dirty edges / grit
snow = mix(snow, rgb(150, 142, 126), sstep(0.8, 1.8, -sn2 + 0.4 * sn1) * 0.35)
save_jpg(snow, os.path.join(OUT_STEPPE, 'snow_albedo.jpg'), 90)

# --------------------------------------------------------------------- pad
print('concrete...')
C = 1024
c_low = fbm((C, C), beta=2.6, seed=51)
c_mid = fbm((C, C), beta=1.8, seed=52)
c_fine = fbm((C, C), beta=0.9, seed=53)
c_streak = fbm((C, C), beta=1.7, seed=54, aniso=(1.8, 0.30))   # vertical drips
c_pore = fbm((C, C), beta=0.35, seed=55)

base = rgb(166, 160, 148)
light = rgb(186, 181, 169)
darkc = rgb(126, 121, 111)
stain = rgb(92, 88, 80)

cc = np.empty((C, C, 3), dtype=np.float32)
cc[:] = base
cc = mix(cc, light, sstep(-0.2, 0.9, c_low) * 0.5)
cc = mix(cc, darkc, sstep(0.0, 0.9, -c_low + 0.3 * c_mid) * 0.5)
# vertical rain/water streaks
cc = mix(cc, stain, sstep(0.45, 1.5, c_streak + 0.25 * c_mid) * 0.42)
# broad damp patches
cc = mix(cc, stain * 1.15, sstep(0.55, 1.4, c_low + 0.5 * c_mid) * 0.28)
cc *= (0.93 + 0.10 * c_fine + 0.07 * c_pore)[:, :, None]
# aggregate flecks
cc = mix(cc, darkc * 0.8, sstep(1.2, 2.0, c_pore) * 0.4)
cc = mix(cc, light * 1.06, sstep(1.3, 2.1, -c_pore) * 0.3)
save_jpg(np.clip(cc, 0, 1), os.path.join(OUT_PAD, 'concrete_albedo.jpg'), 90)
save_jpg(normal_from_height(0.6 * c_fine + 0.35 * c_mid + 0.25 * c_pore, 1.4),
         os.path.join(OUT_PAD, 'concrete_normal.jpg'), 92)

# scorched concrete (inside trench / flame deflector)
sc_low = fbm((512, 512), beta=2.4, seed=61)
sc_mid = fbm((512, 512), beta=1.4, seed=62)
sc_fine = fbm((512, 512), beta=0.7, seed=63)
soot = np.empty((512, 512, 3), dtype=np.float32)
soot[:] = rgb(50, 46, 41)
soot = mix(soot, rgb(84, 77, 68), sstep(-0.3, 0.8, sc_low) * 0.6)
soot = mix(soot, rgb(26, 24, 22), sstep(0.0, 0.9, -sc_low + 0.4 * sc_mid) * 0.7)
soot = mix(soot, rgb(122, 113, 99), sstep(0.9, 1.8, sc_mid) * 0.30)  # ash
soot *= (0.88 + 0.16 * sc_fine)[:, :, None]
save_jpg(np.clip(soot, 0, 1), os.path.join(OUT_PAD, 'concrete_dark_albedo.jpg'), 90)

print('steel...')
ST = 1024
s_low = fbm((ST, ST), beta=2.6, seed=71)
s_mid = fbm((ST, ST), beta=1.9, seed=72)
s_fine = fbm((ST, ST), beta=1.0, seed=73)
s_streak = fbm((ST, ST), beta=1.5, seed=74, aniso=(0.32, 1.9))   # vertical rust runs
s_rust = fbm((ST, ST), beta=2.1, seed=75)
s_pit = fbm((ST, ST), beta=0.5, seed=76)

paint = rgb(124, 130, 127)
paint_lt = rgb(146, 151, 147)
paint_dk = rgb(95, 101, 99)
rust = rgb(122, 66, 38)
rust_dk = rgb(74, 42, 27)
grime = rgb(58, 55, 50)

st = np.empty((ST, ST, 3), dtype=np.float32)
st[:] = paint
st = mix(st, paint_lt, sstep(-0.2, 0.9, s_low) * 0.45)
st = mix(st, paint_dk, sstep(0.0, 0.9, -s_low + 0.3 * s_mid) * 0.45)
# rust blooms + drips
rmask = sstep(0.55, 1.15, s_rust + 0.35 * s_streak)
st = mix(st, rust, rmask * 0.42)
st = mix(st, rust_dk, sstep(0.85, 1.55, s_rust + 0.5 * s_streak) * 0.38)
# grime streaks
st = mix(st, grime, sstep(0.7, 1.8, -s_streak + 0.35 * s_mid) * 0.24)
st *= (0.92 + 0.10 * s_fine + 0.05 * s_pit)[:, :, None]
st = mix(st, rust * 0.78, sstep(1.35, 2.1, s_pit) * 0.22)
save_jpg(np.clip(st, 0, 1), os.path.join(OUT_PAD, 'steel_albedo.jpg'), 90)
save_jpg(normal_from_height(0.4 * s_fine + 0.25 * s_mid + 0.3 * s_pit, 1.2),
         os.path.join(OUT_PAD, 'steel_normal.jpg'), 92)

# dark structural steel
dk = np.empty((512, 512, 3), dtype=np.float32)
dk[:] = rgb(66, 60, 54)
dk = mix(dk, rgb(92, 78, 64), sstep(-0.3, 0.8, s_streak[:512, :512]) * 0.5)
dk = mix(dk, rgb(34, 30, 27), sstep(0.0, 0.9, -s_rust[:512, :512]) * 0.55)
dk = mix(dk, rgb(120, 66, 40), sstep(0.55, 1.4, s_rust[:512, :512] + 0.4 * s_streak[:512, :512]) * 0.42)
dk *= (0.88 + 0.14 * s_fine[:512, :512])[:, :, None]
save_jpg(np.clip(dk, 0, 1), os.path.join(OUT_PAD, 'steel_dark_albedo.jpg'), 90)

# red-oxide painted steel (accents, primer panels)
rd = np.empty((512, 512, 3), dtype=np.float32)
rd[:] = rgb(128, 54, 38)
rd = mix(rd, rgb(154, 74, 48), sstep(-0.3, 0.8, s_low[:512, :512]) * 0.45)
rd = mix(rd, rgb(86, 38, 30), sstep(0.0, 0.9, -s_low[:512, :512]) * 0.5)
rd = mix(rd, rgb(104, 62, 42), sstep(0.55, 1.4, s_rust[:512, :512]) * 0.45)
rd *= (0.90 + 0.12 * s_fine[:512, :512])[:, :, None]
save_jpg(np.clip(rd, 0, 1), os.path.join(OUT_PAD, 'red_albedo.jpg'), 90)

# dirty white paint (tanks, water tower)
wh = np.empty((512, 512, 3), dtype=np.float32)
wh[:] = rgb(206, 204, 194)
wh = mix(wh, rgb(226, 224, 214), sstep(-0.3, 0.8, s_low[:512, :512]) * 0.5)
wh = mix(wh, rgb(144, 142, 132), sstep(0.45, 1.5, s_streak[:512, :512] + 0.2 * s_mid[:512, :512]) * 0.45)
wh = mix(wh, rgb(120, 76, 48), sstep(0.8, 1.6, s_rust[:512, :512]) * 0.35)
wh *= (0.92 + 0.10 * s_fine[:512, :512])[:, :, None]
save_jpg(np.clip(wh, 0, 1), os.path.join(OUT_PAD, 'white_albedo.jpg'), 90)

# hazard stripes (yellow/black, worn)
H = 256
yy, xx = np.mgrid[0:H, 0:H].astype(np.float32)
stripe = ((xx + yy) % 64.0) / 64.0
yellow = rgb(206, 166, 44)
black = rgb(34, 32, 28)
hz = np.where((stripe < 0.5)[:, :, None], yellow, black).astype(np.float32)
worn = fbm((H, H), beta=1.8, seed=81)
hz = mix(hz, rgb(120, 114, 100), sstep(0.35, 1.2, worn) * 0.45)
hz *= (0.86 + 0.16 * 0.5 * (worn + 1))[:, :, None]
save_jpg(np.clip(hz, 0, 1), os.path.join(OUT_PAD, 'hazard_albedo.jpg'), 88)

# asphalt / road
a_low = fbm((512, 512), beta=2.4, seed=91)
a_mid = fbm((512, 512), beta=1.4, seed=92)
a_fine = fbm((512, 512), beta=0.7, seed=93)
asp = np.empty((512, 512, 3), dtype=np.float32)
asp[:] = rgb(72, 72, 70)
asp = mix(asp, rgb(92, 91, 87), sstep(-0.3, 0.8, a_low) * 0.5)
asp = mix(asp, rgb(48, 48, 47), sstep(0.0, 0.9, -a_low + 0.3 * a_mid) * 0.5)
asp = mix(asp, rgb(110, 108, 100), sstep(0.9, 1.8, a_mid) * 0.35)   # dust
asp = mix(asp, rgb(130, 122, 104), sstep(0.4, 1.3, a_low * 0.6 + a_mid * 0.4) * 0.25)
asp *= (0.90 + 0.14 * a_fine)[:, :, None]
save_jpg(np.clip(asp, 0, 1), os.path.join(OUT_PAD, 'asphalt_albedo.jpg'), 88)

print('done ->', OUT_STEPPE, OUT_PAD)

# ------------------------------------------------------------------ suit
print('suit fabric + leather...')
OUT_SUIT = os.path.join(ROOT, 'assets', 'textures', 'suit')
os.makedirs(OUT_SUIT, exist_ok=True)
F = 256
yy, xx = np.mgrid[0:F, 0:F].astype(np.float32)
# plain-weave: crossed threads -> alternating over/under bumps
u = xx / F * 2 * np.pi * 36
v = yy / F * 2 * np.pi * 36
weave = np.sin(u) * np.sin(v)
warp = np.abs(np.sin(u * 0.5)) * 0.5
hgt = weave * 0.75 + warp * 0.35 + fbm((F, F), beta=0.8, seed=101) * 0.25
Image.fromarray(np.clip(normal_from_height(hgt, 2.2) * 255 + 0.5, 0, 255).astype(np.uint8)).save(
    os.path.join(OUT_SUIT, 'fabric_normal.png'))
# leather grain
lg = fbm((F, F), beta=1.5, seed=102) * 0.6 + fbm((F, F), beta=0.7, seed=103) * 0.4
Image.fromarray(np.clip(normal_from_height(lg, 1.4) * 255 + 0.5, 0, 255).astype(np.uint8)).save(
    os.path.join(OUT_SUIT, 'leather_normal.png'))
print('done ->', OUT_SUIT)
