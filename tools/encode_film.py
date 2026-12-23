#!/usr/bin/env python3
"""Assemble the rendered Vostok 1 frames into the finished 4:12 short film.

  * 3024 JPEG frames (252 s @ 12 fps) -> 1280x720, 24 fps H.264 MP4
  * Cyrillic title cards and shot captions drawn with ffmpeg's drawtext
  * A synthesised ambient / engine / telemetry soundtrack (numpy -> WAV)

Usage:
    python3 tools/encode_film.py
    python3 tools/encode_film.py --frames /tmp/opencode/film/frames --out vostok-1-film.mp4
    python3 tools/encode_film.py --skip-audio     # video only (for quick checks)
"""
import argparse
import math
import os
import shutil
import subprocess
import sys
import tempfile
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS_IN = 12
FPS_OUT = 24
DURATION = 252.0
WIDTH, HEIGHT = 1280, 720
FONT_BOLD = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FONT_COND = '/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf'
FONT_SERIF = '/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf'


# ----------------------------------------------------------------- soundtrack
def build_audio(path, duration=DURATION, sr=48000):
    print('synthesising soundtrack...', flush=True)
    n = int(duration * sr)
    rng = np.random.default_rng(19610412)
    mix = np.zeros((n, 2), dtype=np.float32)

    def add_at(t0, sig, gain=1.0, pan=0.0):
        i0 = int(round(t0 * sr))
        if i0 >= n:
            return
        i1 = min(n, i0 + len(sig))
        if i1 <= max(0, i0):
            return
        s = sig[:i1 - i0].astype(np.float32) * gain
        gl = math.cos((pan + 1.0) * math.pi / 4.0)
        gr = math.sin((pan + 1.0) * math.pi / 4.0)
        if i0 < 0:
            s = s[-i0:]
            i0 = 0
        mix[i0:i1, 0] += s * gl
        mix[i0:i1, 1] += s * gr

    def env_pts(tt, pts):
        x = [p[0] for p in pts]
        y = [p[1] for p in pts]
        return np.interp(tt, x, y, left=0.0, right=0.0).astype(np.float32)

    def band_noise(m, f_lo, f_hi, seed=None, tilt=0.0):
        r = np.random.default_rng(seed if seed is not None else 0)
        w = r.standard_normal(m).astype(np.float32)
        sp = np.fft.rfft(w)
        fr = np.fft.rfftfreq(m, 1.0 / sr)
        lo = np.maximum(fr, 1.0)
        mask = (fr >= f_lo) & (fr <= f_hi)
        sp *= mask
        if tilt:
            sp *= (lo / max(f_lo, 1.0)) ** (-tilt)
        out = np.fft.irfft(sp, n=m).astype(np.float32)
        sd = float(np.std(out))
        return out / (sd + 1e-7)

    def smooth_gate(tt, pts):
        return env_pts(tt, pts)

    def chord_layer(tt, freqs, amps, detune=0.0025, lfo_rates=None, phase_seed=1):
        r = np.random.default_rng(phase_seed)
        out = np.zeros(len(tt), dtype=np.float32)
        for f, a in zip(freqs, amps):
            ph = r.uniform(0, 2 * math.pi)
            vib = 1.0 + detune * np.sin(2 * math.pi * (0.07 + r.uniform(0, 0.05)) * tt + ph)
            phase = 2 * math.pi * f * np.cumsum(vib) / sr
            sig = np.sin(phase).astype(np.float32)
            sig += 0.28 * np.sin(2 * phase + 0.3 * ph).astype(np.float32)
            if lfo_rates:
                sig *= (0.72 + 0.28 * np.sin(2 * math.pi * lfo_rates * tt + ph)).astype(np.float32)
            out += sig * a
        return out

    full_t = np.arange(n, dtype=np.float32) / sr

    # --- steppe wind / air (full timeline, different envelopes) ----------------
    wind = band_noise(n, 90.0, 950.0, seed=11, tilt=0.5)
    wind2 = band_noise(n, 400.0, 2600.0, seed=12, tilt=0.8)
    w_env = env_pts(full_t, [(0, 0.0), (1.5, 0.035), (30.0, 0.04), (40.0, 0.065),
                             (50.0, 0.05), (55.0, 0.01), (57.0, 0.0), (158.0, 0.0),
                             (163.0, 0.055), (176.0, 0.04), (196.0, 0.032),
                             (224.0, 0.018), (238.0, 0.008), (251.5, 0.0), (252.0, 0.0)])
    slow_mod = (0.80 + 0.20 * np.sin(2 * math.pi * 0.065 * full_t) +
                0.08 * np.sin(2 * math.pi * 0.19 * full_t + 1.1)).astype(np.float32)
    wmix = (wind * 0.022 + wind2 * 0.008) * w_env * slow_mod
    mix[:, 0] += wmix
    mix[:, 1] += np.roll(wmix, 173) * 0.92

    # --- ignition + liftoff rumble (31..56 s) ----------------------------------
    t0, t1 = 31.0, 56.6
    m = int((t1 - t0) * sr)
    tt = np.arange(m, dtype=np.float32) / sr
    e = env_pts(tt, [(0.0, 0.0), (1.5, 0.12), (3.5, 0.42), (7.5, 0.78), (10.0, 1.0),
                     (16.0, 0.92), (20.5, 0.62), (23.5, 0.32), (25.0, 0.08), (25.6, 0.0)])
    rum = band_noise(m, 18.0, 150.0, seed=21, tilt=0.7)
    mid = band_noise(m, 120.0, 900.0, seed=22, tilt=1.1)
    hiss = band_noise(m, 600.0, 3200.0, seed=23, tilt=1.4)
    # crackling / combustion flutter
    flut = (0.75 + 0.25 * np.sin(2 * math.pi * 11.0 * tt + 0.4) *
            np.sin(2 * math.pi * 5.3 * tt)).astype(np.float32)
    sub = (0.55 * np.sin(2 * math.pi * 43.0 * tt) +
           0.35 * np.sin(2 * math.pi * 57.0 * tt + 0.5) +
           0.18 * np.sin(2 * math.pi * 86.0 * tt + 1.3)).astype(np.float32)
    eng = ((rum * 0.20 + mid * 0.085 * flut + hiss * 0.03 * flut) + sub * 0.18) * e
    add_at(t0, eng, 1.0, 0.0)

    # --- cosmic pad (56..162 s) ------------------------------------------------
    t0, t1 = 55.5, 163.0
    m = int((t1 - t0) * sr)
    tt = np.arange(m, dtype=np.float32) / sr
    pad = chord_layer(tt, [73.42, 110.0, 146.83, 185.0, 220.0, 329.63],
                      [0.55, 0.42, 0.34, 0.22, 0.18, 0.085],
                      detune=0.0022, lfo_rates=0.045, phase_seed=3)
    pe = env_pts(tt, [(0.0, 0.0), (3.0, 0.55), (28.0, 0.60), (74.0, 0.66),
                      (80.0, 0.78), (86.0, 0.50), (96.0, 0.55), (106.0, 0.42),
                      (107.5, 0.0)])
    add_at(t0, pad * pe, 0.030, 0.0)
    # soft high shimmer
    sh = chord_layer(tt, [587.33, 880.0, 1174.66], [0.25, 0.18, 0.10],
                     detune=0.004, lfo_rates=0.09, phase_seed=4)
    add_at(t0, sh * pe, 0.010, 0.25)

    # --- telemetry beeps (56..134) --------------------------------------------
    for i, bt in enumerate([58.5, 64.0, 69.5, 75.0, 80.5, 86.0, 91.5, 97.0,
                            102.5, 108.0, 113.5, 119.0, 124.5, 130.0]):
        f = 780.0 if i % 2 == 0 else 1040.0
        m = int(0.13 * sr)
        tb = np.arange(m, dtype=np.float32) / sr
        beep = np.sin(2 * math.pi * f * tb) * np.exp(-tb * 26.0).astype(np.float32)
        add_at(bt, beep, 0.022, -0.35 if i % 2 == 0 else 0.35)

    # --- retro burn (134..140) -------------------------------------------------
    t0, t1 = 134.0, 140.6
    m = int((t1 - t0) * sr)
    tt = np.arange(m, dtype=np.float32) / sr
    e = env_pts(tt, [(0.0, 0.0), (0.6, 0.75), (4.8, 0.85), (5.8, 0.25), (6.6, 0.0)])
    rb = band_noise(m, 30.0, 420.0, seed=31, tilt=0.8)
    rh = band_noise(m, 500.0, 2600.0, seed=32, tilt=1.2)
    add_at(t0, (rb * 0.15 + rh * 0.045) * e, 1.0, 0.0)

    # --- re-entry plasma roar (140..152) --------------------------------------
    t0, t1 = 140.0, 152.6
    m = int((t1 - t0) * sr)
    tt = np.arange(m, dtype=np.float32) / sr
    e = env_pts(tt, [(0.0, 0.18), (2.0, 0.65), (5.5, 1.0), (9.0, 0.85),
                     (11.4, 0.35), (12.6, 0.0)])
    cr = band_noise(m, 180.0, 3800.0, seed=41, tilt=0.9)
    cr *= (0.72 + 0.28 * np.sin(2 * math.pi * 23.0 * tt) * np.sin(2 * math.pi * 7.1 * tt)).astype(np.float32)
    low = band_noise(m, 25.0, 170.0, seed=42, tilt=0.6)
    add_at(t0, (cr * 0.075 + low * 0.20) * e, 1.0, 0.0)

    # --- landing: soft thump, chute flutter, gentle harmonic bed (162..252) ----
    m = int(0.8 * sr)
    tt = np.arange(m, dtype=np.float32) / sr
    thump = np.sin(2 * math.pi * 62.0 * tt * (1.0 - 0.5 * tt)) * np.exp(-tt * 9.0)
    add_at(162.2, thump.astype(np.float32), 0.055, 0.0)
    flutter = band_noise(int(34.0 * sr), 140.0, 1000.0, seed=51, tilt=0.9)
    tf = np.arange(len(flutter), dtype=np.float32) / sr
    fe = env_pts(tf, [(0.0, 0.0), (2.5, 0.5), (14.0, 0.6), (28.0, 0.45), (34.0, 0.0)])
    fl = flutter * fe * (0.74 + 0.26 * np.sin(2 * math.pi * 3.1 * tf) ** 2).astype(np.float32)
    add_at(164.0, fl, 0.045, -0.15)

    t0, t1 = 195.0, 252.1
    m = int((t1 - t0) * sr)
    tt = np.arange(m, dtype=np.float32) / sr
    warm = chord_layer(tt, [73.42, 110.0, 146.83, 185.0, 220.0, 293.66],
                       [0.55, 0.45, 0.34, 0.26, 0.20, 0.12],
                       detune=0.0018, lfo_rates=0.05, phase_seed=6)
    we = env_pts(tt, [(0.0, 0.0), (5.0, 0.42), (22.0, 0.5), (29.0, 0.55),
                      (42.0, 0.95), (48.0, 1.0), (54.0, 0.75), (57.0, 0.0)])
    add_at(t0, warm * we, 0.026, 0.0)
    # rising sun swell (224..238)
    ts = np.arange(int(15.0 * sr), dtype=np.float32) / sr
    swell = chord_layer(ts, [293.66, 369.99, 440.0, 587.33, 880.0],
                        [0.5, 0.4, 0.35, 0.25, 0.12], detune=0.003,
                        lfo_rates=0.11, phase_seed=7)
    se = env_pts(ts, [(0.0, 0.0), (4.0, 0.35), (11.0, 0.95), (13.5, 0.8), (15.0, 0.0)])
    add_at(224.0, swell * se, 0.020, 0.1)
    # quiet bell tones over end credits
    for bt, f in [(239.0, 587.33), (242.2, 739.99), (245.6, 880.0), (248.9, 1174.66)]:
        m = int(2.6 * sr)
        tb = np.arange(m, dtype=np.float32) / sr
        bell = (np.sin(2 * math.pi * f * tb) + 0.35 * np.sin(2 * math.pi * 2.0 * f * tb) +
                0.15 * np.sin(2 * math.pi * 3.0 * f * tb))
        bell *= np.exp(-tb * 2.1)
        env = np.minimum(1.0, tb / 0.012)
        add_at(bt, (bell * env).astype(np.float32), 0.030, 0.0)

    # gentle master fades
    fade_in = int(0.7 * sr)
    fade_out = int(2.5 * sr)
    mix[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)[:, None]
    mix[-fade_out:] *= np.linspace(1.0, 0.0, fade_out, dtype=np.float32)[:, None]

    peak = float(np.max(np.abs(mix)))
    if peak > 0:
        mix *= (0.90 / peak)
    pcm = np.clip(mix * 32767.0, -32768, 32767).astype('<i2')
    with wave.open(path, 'wb') as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    print(f'soundtrack written: {path} ({os.path.getsize(path) / 1e6:.1f} MB, peak {peak:.3f})', flush=True)


# ----------------------------------------------------------------- title cards
# (start, end, text, font, size, x, y, alpha)
# x/y are ffmpeg expressions in the 1280x720 output frame.
TITLES = [
    (0.8, 6.0, 'БАЙКОНУР · 12 АПРЕЛЯ 1961', FONT_BOLD, 50, '(w-text_w)/2', 272, 1.0),
    (1.4, 6.0, '«ВОСТОК-1» · ПЕРВЫЙ ЧЕЛОВЕК В КОСМОСЕ', FONT_COND, 24,
     '(w-text_w)/2', 344, 0.92),
    (10.4, 18.4, 'ЮРИЙ ГАГАРИН · 27 ЛЕТ', FONT_COND, 24, 64, 638, 0.90),
    (20.2, 29.8, 'СВЕДЕНИЕ ФЕРМ ОБСЛУЖИВАНИЯ · СТАРТОВЫЙ КОМПЛЕКС №1', FONT_COND, 22,
     64, 638, 0.85),
    (32.5, 39.8, 'ЗАЖИГАНИЕ · БАЙКОНУР', FONT_COND, 22, 64, 638, 0.85),
    (42.8, 47.6, 'ПОЕХАЛИ!', FONT_BOLD, 68, '(w-text_w)/2', 560, 1.0),
    (67.5, 77.0, 'СХЕМА КОРОЛЁВА · ОТДЕЛЕНИЕ БОКОВЫХ БЛОКОВ', FONT_COND, 22,
     64, 638, 0.88),
    (89.5, 99.0, 'ПЕРВЫЙ ВЗГЛЯД НА ЗЕМЛЮ С ОРБИТЫ', FONT_COND, 24,
     '(w-text_w)/2', 638, 0.92),
    (112.5, 121.0, 'ОТДЕЛЕНИЕ ТРЕТЬЕЙ СТУПЕНИ', FONT_COND, 22, 64, 638, 0.85),
    (123.0, 133.0, 'ЗЕМЛЯ В ИЛЛЮМИНАТОРЕ', FONT_COND, 24, 64, 638, 0.88),
    (152.5, 161.0, '108 МИНУТ · ОДИН ВИТОК', FONT_COND, 24, 64, 638, 0.88),
    (163.0, 171.5, 'КАТАПУЛЬТИРОВАНИЕ · 7 КМ НАД ЗЕМЛЁЙ', FONT_COND, 24,
     64, 638, 0.90),
    (197.0, 207.5, 'СМЕЛОВКА · САРАТОВСКАЯ ОБЛАСТЬ · 12 АПРЕЛЯ 1961', FONT_COND, 24,
     '(w-text_w)/2', 638, 0.92),
    (224.5, 233.5, 'ВОСХОД СОЛНЦА НАД ЗЕМЛЁЙ', FONT_COND, 22, 64, 638, 0.80),
    (238.8, 251.4, 'ПОЕХАЛИ!', FONT_BOLD, 70, '(w-text_w)/2', 248, 1.0),
    (239.8, 251.4, '108 МИНУТ · ОДИН ВИТОК · ПЕРВЫЙ ЧЕЛОВЕК В КОСМОСЕ',
     FONT_COND, 27, '(w-text_w)/2', 362, 0.96),
    (240.8, 251.4, 'ЮРИЙ ГАГАРИН · 12 АПРЕЛЯ 1961', FONT_COND, 25,
     '(w-text_w)/2', 414, 0.94),
    (241.8, 251.4, 'по мотивам полёта «Восток-1»', FONT_COND, 19,
     '(w-text_w)/2', 474, 0.72),
]


def _alpha_expr(s, e, f=0.7):
    return (f"if(lt(t,{s + f:.2f}),(t-{s:.2f})/{f:.2f},"
            f"if(gt(t,{e - f:.2f}),({e:.2f}-t)/{f:.2f},1))")


def build_filter(titles_dir):
    filters = [
        f'scale={WIDTH}:{HEIGHT}:flags=lanczos',
        f'fps={FPS_OUT}',
    ]
    for i, (s, e, text, font, size, x, y, op) in enumerate(TITLES):
        tf = os.path.join(titles_dir, f'title_{i:02d}.txt')
        with open(tf, 'w', encoding='utf-8') as f:
            f.write(text)
        filters.append(
            "drawtext="
            f"fontfile='{font}':textfile='{tf}':"
            f"fontsize={size}:fontcolor=white:"
            f"x='{x}':y='{y}':"
            f"borderw=2:bordercolor=black@0.35:"
            f"shadowx=3:shadowy=3:shadowcolor=black@0.75:"
            f"enable='between(t,{s:.2f},{e:.2f})':"
            f"alpha='{_alpha_expr(s, e)}'"
        )
    # subtle vignette-ish dark gradient boxes for readability on bright skies
    filt = ','.join(filters)
    return filt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--frames', default='/tmp/opencode/film/frames')
    ap.add_argument('--out', default=os.path.join(ROOT, 'vostok-1-film.mp4'))
    ap.add_argument('--work', default='/tmp/opencode/film/encode')
    ap.add_argument('--crf', type=int, default=18)
    ap.add_argument('--preset', default='medium')
    ap.add_argument('--skip-audio', action='store_true')
    args = ap.parse_args()

    n_frames = int(round(DURATION * FPS_IN))
    missing = [i for i in range(n_frames)
               if not os.path.exists(os.path.join(args.frames, f'f_{i:05d}.jpg'))]
    if missing:
        print(f'ERROR: {len(missing)} frames missing, first: {missing[:8]}', file=sys.stderr)
        sys.exit(1)
    print(f'found all {n_frames} frames in {args.frames}', flush=True)

    os.makedirs(args.work, exist_ok=True)
    titles_dir = os.path.join(args.work, 'titles')
    os.makedirs(titles_dir, exist_ok=True)
    audio_path = os.path.join(args.work, 'vostok1_score.wav')
    if not args.skip_audio:
        build_audio(audio_path)

    vf = build_filter(titles_dir)
    static_txt = os.path.join(titles_dir, 'filter.txt')
    with open(static_txt, 'w', encoding='utf-8') as f:
        f.write(vf)
    cmd = ['ffmpeg', '-y', '-hide_banner', '-loglevel', 'warning', '-stats',
           '-framerate', str(FPS_IN), '-i', os.path.join(args.frames, 'f_%05d.jpg')]
    if not args.skip_audio:
        cmd += ['-i', audio_path]
    cmd += ['-vf', vf, '-t', f'{DURATION:.3f}',
            '-c:v', 'libx264', '-preset', args.preset, '-crf', str(args.crf),
            '-pix_fmt', 'yuv420p', '-profile:v', 'high', '-level', '4.1',
            '-movflags', '+faststart']
    if not args.skip_audio:
        cmd += ['-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-shortest']
    else:
        cmd += ['-an']
    cmd += ['-metadata', 'title=Восток-1 · 12 апреля 1961',
            '-metadata', 'comment=A 4:12 Blender short film about Yuri Gagarin and Vostok 1',
            args.out]
    print('encoding:', ' '.join(cmd[:12]), '...', flush=True)
    subprocess.run(cmd, check=True)
    print('DONE', args.out, f'({os.path.getsize(args.out) / 1e6:.1f} MB)', flush=True)


if __name__ == '__main__':
    main()
