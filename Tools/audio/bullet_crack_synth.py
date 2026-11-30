"""Synthesised supersonic bullet fly-by sounds for Hollow Pines (run with the system python3: numpy + scipy).

Play-test: "the bullet whizz-by sounds robotic, very annoying". Lyra's whizz-bys (/Game/Audio/Sounds/WhizBys, played by
sfx_WhizBys_nl_meta) are designed sci-fi 'zings': broadband noise plus fixed pitched partials (about 490 Hz on the close
set, 1.47 / 2.4 / 3.9 kHz on the mid / far sets) - a pitched whistle that repeats at 10 rounds a second. No free real
recording was found on Fab ("bullet whizz", "bullet flyby", "bullet crack": nothing).

A rifle bullet (5.56 / 7.62, Mach 2-3) that misses you is not a whistle: its shock cone reaches the ear as an N-wave -
a pressure jump, a linear fall below zero over ~0.3-0.9 ms and a jump back - heard as a dry, very loud "snap" (the
crack), followed within a few ms by its ground reflection (the typical double snap), then the forest: a dense
scattered tail from the trunks, brighter than room reverb, ~0.6-1 s. Close passes add a faint turbulent hiss of the
wake. The N-wave gets longer and softer with miss distance (T ~ r^1/4) and air absorption dulls it.

Each file is generated from that model with its own random seed (no two cracks alike, no pitched content):
    N-wave built at 384 kHz with a ~3 us rise, decimated to 48 kHz (anti-aliased) -> air / mic low-pass
    + ground reflection (1.5-5 ms, x0.5-0.7, darker) + one tree reflection (8-25 ms)
    + diffuse forest tail (band 300 Hz-8 kHz noise, builds in 20-35 ms, RT60 0.6-0.9 s, darkening as it decays)
    + wake hiss on close passes (3-9 kHz noise, 25 ms decay, sweeping down)
Stereo: the crack leads and is louder on the left (the source graph swaps L/R by side), tails decorrelated.
'Receding' files (played by Lyra's graph after the oncoming one) are only a faint darkening forest tail.

    python3 Tools/audio/bullet_crack_synth.py [out_dir]     (default Saved/Generated/BulletCracks)
"""
import os
import sys
import zlib

import numpy as np
from scipy import signal
from scipy.io import wavfile

SR = 48000
OS = 8                                   # oversampling for the N-wave
# name: (count, N-wave ms range, loudness target = max 50 ms RMS dBFS, low-pass Hz, tail dB, hiss dB, snap decay ms)
# Loudness targets are Lyra's own whizz-by levels per set (Close -17.8, Mid -29.7, Far -29.8 dB) +1-2 dB: a first pass
# normalised by peak (-3 dBFS) came out 9 dB quieter to the ear than Lyra's, because a bare N-wave lasts < 1 ms.
SETS = {
    'Oncoming_Close': (4, (0.28, 0.45), -16.0, 16000, -16.0, -22.0, 4.0),
    'Oncoming_Mid': (5, (0.42, 0.62), -28.0, 11000, -14.0, -30.0, 6.0),
    'Oncoming_Far': (6, (0.60, 0.90), -29.0, 7000, -11.0, None, 8.0),
    'Receding_Close': (4, None, -30.0, 9000, 0.0, -34.0, None),
    'Receding_Mid': (5, None, -36.0, 7000, 0.0, None, None),
    'Receding_Far': (6, None, -38.0, 5000, 0.0, None, None),
}
PEAK_CEILING = 10 ** (-1.0 / 20)


def _butter(x, kind, f, order=2):
    if kind == 'band':
        sos = signal.butter(order, [f[0] / (SR / 2), min(f[1] / (SR / 2), 0.99)], 'bandpass', output='sos')
    else:
        sos = signal.butter(order, min(f / (SR / 2), 0.99), kind, output='sos')
    return signal.sosfilt(sos, x)


def n_wave(rng, t_ms):
    """Band-limited N-wave of duration t_ms (peak 1), at SR."""
    hi = SR * OS
    n = int(t_ms * 1e-3 * hi)
    asym = rng.uniform(0.85, 1.0)                      # rear shock slightly weaker
    x = np.zeros(n + hi // 100)
    x[:n] = np.linspace(1.0, -asym, n)
    g = signal.windows.gaussian(25, std=1.2 * OS / 8 * 3)   # ~3 us rise
    x = np.convolve(x, g / g.sum(), mode='same')
    return signal.resample_poly(x, 1, OS)


def forest_tail(rng, length_s, rt60, delay_s, build_s):
    n = int(length_s * SR)
    t = np.arange(n) / SR
    bright = _butter(rng.standard_normal(n), 'band', (300, 8000))
    dark = _butter(_butter(rng.standard_normal(n), 'band', (200, 3000)), 'low', 2500)
    mix = np.clip((t - delay_s) / max(rt60 * 0.6, 1e-3), 0, 1)        # darkens as it decays
    tail = bright * (1 - mix) + dark * mix * 1.3
    env = np.exp(-6.91 * np.clip(t - delay_s, 0, None) / rt60)
    env *= np.clip((t - delay_s) / build_s, 0, 1) ** 1.5
    return tail * env / (np.max(np.abs(tail * env)) + 1e-12)


def wake_hiss(rng, length_s):
    n = int(length_s * SR)
    t = np.arange(n) / SR
    hi = _butter(rng.standard_normal(n), 'band', (6000, 10000))
    lo = _butter(rng.standard_normal(n), 'band', (2500, 6000))
    sweep = np.clip(t / 0.04, 0, 1)
    h = hi * (1 - sweep) + lo * sweep
    env = np.exp(-t / 0.025) * np.clip(t / 0.002, 0, 1)
    h *= env
    return h / (np.max(np.abs(h)) + 1e-12)


def max_rms50(mono):
    w = int(0.05 * SR)
    return float(np.max(np.convolve(mono ** 2, np.ones(w) / w, mode='valid'))) ** 0.5


def snap(rng, length_s, decay_ms, lp):
    """The few ms of broadband 'snap' a real crack recording carries after the N-wave (ear / mic and the closest
    surfaces); without it the crack is a click."""
    n = int(length_s * SR)
    t = np.arange(n) / SR
    s = _butter(rng.standard_normal(n), 'band', (1200, min(lp, 12000)))
    s *= np.exp(-t / (decay_ms * 1e-3))
    return s / (np.max(np.abs(s)) + 1e-12)


def make(name, idx, spec):
    count, t_range, target_db, lp, tail_db, hiss_db, snap_ms = spec
    rng = np.random.default_rng(zlib.crc32(('%s_%d' % (name, idx)).encode()))
    length = 0.9 if name.startswith('Oncoming') else 0.45
    n = int(length * SR)
    pre = int(0.004 * SR)
    left = np.zeros(n)
    right = np.zeros(n)
    if t_range:
        crack = n_wave(rng, rng.uniform(*t_range))
        crack = _butter(_butter(crack, 'low', lp, 4), 'high', 80)
        body = np.zeros(len(crack) + int(0.04 * SR))
        body[:len(crack)] += crack
        body += snap(rng, len(body) / SR, snap_ms * rng.uniform(0.8, 1.2), lp) * 0.5
        body = np.tanh(2.2 * body / np.max(np.abs(body))) / np.tanh(2.2)          # recorded cracks saturate
        dry = np.zeros(n)
        taps = [(body, 0.0, 1.0),
                (_butter(body, 'low', lp * 0.45, 2), rng.uniform(0.0015, 0.005), rng.uniform(0.5, 0.7)),   # ground
                (_butter(body, 'low', lp * 0.35, 2), rng.uniform(0.005, 0.015), rng.uniform(0.25, 0.4)),   # trunks
                (_butter(body, 'low', lp * 0.25, 2), rng.uniform(0.015, 0.035), rng.uniform(0.15, 0.25))]
        for sig, delay, gain in taps:
            s0 = pre + int(delay * SR)
            m = min(len(sig), n - s0)
            dry[s0:s0 + m] += sig[:m] * gain
        itd = int(rng.uniform(0.0001, 0.0004) * SR)
        left += dry
        right[itd:] += dry[:n - itd] * 10 ** (-rng.uniform(1.5, 4.0) / 20)
        scale = np.max(np.abs(dry))
    else:
        scale = 1.0
    rt60 = rng.uniform(0.6, 0.9) if t_range else rng.uniform(0.35, 0.5)
    tail_gain = scale * 10 ** (tail_db / 20)
    left += forest_tail(rng, length, rt60, 0.006 if t_range else 0.0, rng.uniform(0.02, 0.035)) * tail_gain
    right += forest_tail(rng, length, rt60, 0.006 if t_range else 0.0, rng.uniform(0.02, 0.035)) * tail_gain
    if hiss_db is not None:
        hiss = wake_hiss(rng, length) * scale * 10 ** (hiss_db / 20)
        left[pre:] += hiss[:n - pre]
        right[pre:] += np.roll(hiss, int(0.0003 * SR))[:n - pre] * 0.8
    stereo = np.stack([left, right], axis=1)
    fade = int(0.03 * SR)
    stereo[-fade:] *= np.linspace(1, 0, fade)[:, None]
    stereo *= 10 ** (target_db / 20) / (max_rms50(stereo.mean(axis=1)) + 1e-12)     # loudness, not peak
    over = np.abs(stereo) > PEAK_CEILING * 0.7                                          # soft limiter
    stereo[over] = np.sign(stereo[over]) * (PEAK_CEILING * 0.7 + PEAK_CEILING * 0.3 *
                                            np.tanh((np.abs(stereo[over]) - PEAK_CEILING * 0.7) / (PEAK_CEILING * 0.3)))
    return (np.clip(stereo, -1, 1) * 32767).astype(np.int16)


def main(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    report = []
    for name, spec in SETS.items():
        for i in range(1, spec[0] + 1):
            data = make(name, i, spec)
            path = os.path.join(out_dir, 'sfx_AR_Whizbys_%s_%02d.wav' % (name, i))
            wavfile.write(path, SR, data)
            x = data.astype(np.float64).mean(axis=1) / 32768
            spec_mag = np.abs(np.fft.rfft(x * np.hanning(len(x)))) + 1e-12
            fr = np.fft.rfftfreq(len(x), 1 / SR)
            band = (fr > 100) & (fr < 16000)
            flat = np.exp(np.mean(np.log(spec_mag[band]))) / np.mean(spec_mag[band])
            report.append('%-44s peak %6.1f dBFS  loudness (max 50 ms RMS) %6.1f dBFS  flatness %.2f' % (
                os.path.basename(path), 20 * np.log10(np.max(np.abs(data)) / 32768 + 1e-12),
                20 * np.log10(max_rms50(x) + 1e-12), flat))
    return report


if __name__ == '__main__':
    here = os.path.dirname(os.path.abspath(__file__))
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, '..', '..', 'Saved', 'Generated', 'BulletCracks')
    print('\n'.join(main(os.path.abspath(out))))
