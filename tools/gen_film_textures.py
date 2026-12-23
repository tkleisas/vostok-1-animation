"""Generate textures used by the Blender short film (tools/build_film.py).

    python3 tools/gen_film_textures.py

Outputs assets/textures/film/:
    stars_eq.png        equirectangular starfield for space world/backgrounds
    smoke_puff.png      soft billowing smoke sprite (RGBA)
    smoke_wisp.png      thinner vapour/dust sprite (RGBA)
    sun_glow.png        warm radial sun glow / flare sprite (RGBA)
    chute_orange.png    orange/white 16-gore canopy stripes
    chute_white.png     off-white 16-gore canopy stripes
"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'assets', 'textures', 'film')
os.makedirs(OUT, exist_ok=True)
rng = np.random.default_rng(42)


def fbm(shape, beta=2.0, seed=0):
    r = np.random.default_rng(seed)
    w = r.standard_normal(shape)
    F = np.fft.fft2(w)
    fy = np.fft.fftfreq(shape[0])[:, None]
    fx = np.fft.fftfreq(shape[1])[None, :]
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1.0
    out = np.real(np.fft.ifft2(F / (f ** beta)))
    out -= out.mean(); out /= out.std() + 1e-9
    return out


# ------------------------------------------------------------------- stars
W, H = 2048, 1024
stars = np.zeros((H, W, 3), dtype=np.float32)
# faint milky-way style band
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
band = np.exp(-((yy - H * 0.52 - np.sin(xx / W * 2 * np.pi) * H * 0.10) / (H * 0.11)) ** 2)
mw = fbm((H, W), 2.4, 7) * 0.5 + 0.5
stars += band[:, :, None] * (mw[:, :, None] ** 2) * np.array([0.10, 0.11, 0.16]) * 0.35
N = 5200
xs = rng.integers(0, W, N); ys = rng.integers(0, H, N)
mag = rng.power(0.35, N) * 0.85 + 0.08
temp = rng.random(N)
for i in range(N):
    c = np.array([1.0, 0.97, 0.93]) if temp[i] > 0.35 else (np.array([1.0, 0.82, 0.62]) if temp[i] > 0.15 else np.array([0.72, 0.84, 1.0]))
    # draw a tiny gaussian-ish dot (wrap horizontally near seam)
    x0, y0 = xs[i], ys[i]
    r = 0 if mag[i] < 0.45 else (1 if mag[i] < 0.8 else 2)
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            w = np.exp(-(dx * dx + dy * dy) / (0.55 + r * 0.8)) * mag[i]
            px = (x0 + dx) % W; py = min(H - 1, max(0, y0 + dy))
            stars[py, px] += c * w
img = np.clip(stars, 0, 1) ** (1 / 2.2)
Image.fromarray((img * 255).astype(np.uint8)).save(os.path.join(OUT, 'stars_eq.png'))

# ------------------------------------------------------------- smoke sprites
def make_puff(seed, lobes, size=256, softness=1.0, shade=0.55, dense=1.0):
    r = np.random.default_rng(seed)
    im = Image.new('L', (size, size), 0)
    dr = ImageDraw.Draw(im)
    for k in range(lobes):
        a = r.random() * 2 * np.pi; d = r.random() * size * 0.25
        cx = size / 2 + np.cos(a) * d; cy = size / 2 + np.sin(a) * d
        rad = size * (0.15 + r.random() * 0.22)
        dr.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=int(115 + r.random() * 140))
    im = im.filter(ImageFilter.GaussianBlur(size * 0.036 * softness))
    a = np.asarray(im).astype(np.float32) / 255.0
    a = np.clip((a - 0.015) * 1.85, 0, 1)
    # denser toward the centre
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    rr = np.sqrt((xx - size / 2) ** 2 + (yy - size / 2) ** 2) / (size / 2)
    a *= np.clip(1.22 - rr * 0.86, 0, 1)
    n = fbm((size, size), 2.0, seed + 3) * 0.5 + 0.5
    a = np.clip(a * (0.72 + 0.55 * n) * dense, 0, 1)
    # colour: sunlit warm billows on top, cooler shaded underside with cloud relief
    lig = (0.78 + 0.40 * (0.5 - yy / size) + 0.16 * (0.5 - xx / size)
           + 0.34 * (n - 0.5))
    lig = np.clip(lig, 0.28, 1.0)
    col = np.stack([lig * 1.0, lig * 0.975, lig * 0.94], axis=-1)
    col *= (1.0 - 0.22 * rr[..., None] * shade)
    rgba = np.zeros((size, size, 4), dtype=np.float32)
    rgba[..., :3] = np.clip(col, 0, 1)
    rgba[..., 3] = a
    return Image.fromarray((rgba * 255).astype(np.uint8), 'RGBA')

make_puff(11, 11, 256, 0.85, 0.45, 1.0).save(os.path.join(OUT, 'smoke_puff.png'))
make_puff(23, 14, 256, 0.55, 0.3, 0.72).save(os.path.join(OUT, 'smoke_wisp.png'))

# ------------------------------------------------------------------ sun glow
S = 512
yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
r = np.sqrt((xx - S / 2) ** 2 + (yy - S / 2) ** 2) / (S / 2)
core = np.exp(-(r * 11) ** 2)
halo = np.exp(-(r * 3.0) ** 1.4) * 0.45
streak = np.exp(-np.abs(xx - S / 2) / (S * 0.025)) * np.exp(-(np.abs(yy - S / 2) / (S * 0.16)) ** 2) * 0.25
streak += np.exp(-np.abs(yy - S / 2) / (S * 0.02)) * np.exp(-(np.abs(xx - S / 2) / (S * 0.12)) ** 2) * 0.15
inten = np.clip(core + halo + streak, 0, 1)
rgba = np.zeros((S, S, 4), dtype=np.float32)
rgba[..., 0] = 1.0
rgba[..., 1] = 0.86 + 0.12 * core
rgba[..., 2] = 0.62 + 0.34 * core
rgba[..., 3] = inten
Image.fromarray((np.clip(rgba, 0, 1) * 255).astype(np.uint8), 'RGBA').save(os.path.join(OUT, 'sun_glow.png'))

# --------------------------------------------------------------- chutes
def chute_tex(path, c1, c2, gores=16):
    w, h = 1024, 128
    im = Image.new('RGB', (w, h), c1)
    dr = ImageDraw.Draw(im)
    gw = w // gores
    for i in range(gores):
        col = c1 if i % 2 == 0 else c2
        dr.rectangle((i * gw, 0, (i + 1) * gw, h), fill=col)
    # seams + subtle panel shading top->bottom
    arr = np.asarray(im).astype(np.float32) / 255.0
    yy = np.linspace(0, 1, h)[:, None, None]
    arr *= (0.84 + 0.22 * np.sin(yy * np.pi))
    for i in range(gores + 1):
        x = min(w - 1, i * gw)
        arr[:, max(0, x - 1):min(w, x + 2), :] *= 0.72
    Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8)).save(path)

chute_tex(os.path.join(OUT, 'chute_orange.png'), (236, 102, 30), (238, 232, 220))
chute_tex(os.path.join(OUT, 'chute_white.png'), (240, 238, 230), (216, 213, 204))
print('film textures ->', OUT)
