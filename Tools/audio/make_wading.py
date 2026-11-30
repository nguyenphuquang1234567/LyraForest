"""Wading footsteps for the Hollow Pines stream, built from real recordings already in the projects (run outside Unreal).

No wading recordings exist in the Fab packs on this machine (Footsteps Volume 02 has none; DEV_LOG section 8 "one gap").
Each step here is two real recordings layered:
  - a wet boot step: Fab "Essential Footsteps" (MarketDistrict/Content/Essential_Foosteps_SK) slush walk / run / jog /
    land takes, high-passed and slightly darkened (the bed is under water);
  - a slosh: a single lapping-water splash cut from Fab "Essential Ambience SFX" calm seaside / beach loops
    (LyraForest/Content/Essential_Ambience_SK/WAV/Water), found by onset detection: a sharp rise that dies away within
    0.3 s (so not continuous surf), high-passed at 180 Hz (no surf rumble), shaped with a short fade-in and a decay.
The SoundWave .uasset files keep the imported WAV verbatim (editor bulk data), so they are read directly, without Unreal.
Levels are matched to the forest mud footsteps (Footsteps Volume 02, RMS median) + WADE_GAIN_DB.

    python3 -I Tools/audio/make_wading.py      # writes Tools/audio/wading/Wade_NN.wav, WadeLand_NN.wav, report.json
"""
import glob
import io
import json
import os

import numpy as np
from scipy import signal
from scipy.io import wavfile
from scipy.ndimage import median_filter

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.normpath(os.path.join(HERE, '..', '..'))
PROJECTS = os.path.dirname(PROJ)
OUT = os.path.join(HERE, 'wading')
SR = 48000
SEED = 7
N_WALK, N_LAND = 10, 4
WADE_GAIN_DB = 4.0          # wading splashes: between a mud step and the gravel (sand) step the stream bed played before
SLUSH = os.path.join(PROJECTS, 'MarketDistrict', 'Content', 'Essential_Foosteps_SK', 'WAV', 'Slush')
WATER = os.path.join(PROJ, 'Content', 'Essential_Ambience_SK', 'WAV', 'Water')
# The most transient-rich water loops (measured: sharp rises that die away within 0.3 s): breaking waves, a brook, a river,
# lapping seaside water. Underwater bubbles add the body of the displaced water under the splash.
# (Ambience_Forest_Stream_1 is splashy too, but its brook has birds and a steady ~3 kHz insect line all through.)
SLOSH_SOURCES = ['Ambience_Waves_1', 'Ambience_Seaside_Calm_2_without_Animal', 'Ambience_Seaside_Calm_3_Loud',
                 'Ambience_River_1', 'Ambience_Beach_2_without_Birds', 'Ambience_Seaside_Calm_1', 'Ambience_Beach_1']
# Bird chirps hide in some loops: a segment is rejected when a narrow spectral peak (1.5-8 kHz) stands TONAL_DB over the
# local spectral median and stays at the same pitch (+-3 bins, 47 Hz each) for TONAL_FRAMES 10 ms frames. A splash is
# broadband, its peaks jump about. Calibrated on the loops: Beach_3_Birds 44 % / Forest_Stream_1 38 % of 0.5 s windows
# flagged, the bird-free loops 0-3 %.
TONAL_DB, TONAL_FRAMES = 18.0, 4
BUBBLES = 'Ambience_Submerged_Bubbles_2'
RISE, DECAY, OVER_MEDIAN = 1.8, 0.55, 2.0
REFERENCE = os.path.join(PROJ, 'Content', 'Footsteps_Volume_02', 'WAV')


def read_uasset_wav(path):
    """(sample rate, mono float32) of the WAV stored in a SoundWave package."""
    data = open(path, 'rb').read()
    i = data.find(b'RIFF')
    if i < 0 or data[i + 8:i + 12] != b'WAVE':
        raise ValueError('no WAV in ' + path)
    size = int.from_bytes(data[i + 4:i + 8], 'little')
    rate, x = wavfile.read(io.BytesIO(data[i:i + 8 + size]))
    if x.dtype.kind in 'iu':
        x = x.astype(np.float32) / float(np.iinfo(x.dtype).max)
    x = x.astype(np.float32)
    if x.ndim == 2:
        x = x.mean(axis=1)
    if rate != SR:
        g = np.gcd(rate, SR)
        x = signal.resample_poly(x, SR // g, rate // g).astype(np.float32)
    return x


def sos(kind, freq, order=4):
    return signal.butter(order, freq, btype=kind, fs=SR, output='sos')


def active(x, floor_db=-45.0):
    """x without its leading / trailing silence."""
    env = np.abs(x)
    thr = env.max() * 10 ** (floor_db / 20)
    idx = np.flatnonzero(env > thr)
    return x[idx[0]:idx[-1] + 1] if len(idx) else x


def rms(x):
    return float(np.sqrt(np.mean(x ** 2) + 1e-12))


def fade(x, fade_in_s, fade_out_s):
    x = x.copy()
    n_in, n_out = int(fade_in_s * SR), int(fade_out_s * SR)
    if n_in:
        x[:n_in] *= 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n_in))
    if n_out:
        x[-n_out:] *= 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, n_out))
    return x


def is_tonal(seg):
    """True when the segment holds a sustained narrow tone (a bird, an insect) in 1.5-8 kHz."""
    f, _, z = signal.stft(seg, fs=SR, nperseg=1024, noverlap=1024 - SR // 100)
    band = (f >= 1500) & (f <= 8000)
    mag = 20 * np.log10(np.abs(z[band]) + 1e-9)
    prominence = mag - median_filter(mag, size=(41, 1), mode='nearest')
    run, last = 0, None
    for k, v in zip(prominence.argmax(axis=0), prominence.max(axis=0)):
        if v > TONAL_DB:
            run = run + 1 if last is not None and abs(int(k) - last) <= 3 else 1
            last = int(k)
            if run >= TONAL_FRAMES:
                return True
        else:
            run, last = 0, None
    return False


def splash_onsets(x, name, band=(180.0, None), check_tonal=True, length_s=0.8):
    """Single splashes in a water loop: (score, onset sample, ...) for sharp rises that die away within 0.3 s."""
    y = signal.sosfilt(sos('highpass', band[0]), x)
    if band[1]:
        y = signal.sosfilt(sos('lowpass', band[1]), y)
    hop, win = SR // 100, SR // 50
    frames = np.lib.stride_tricks.sliding_window_view(y, win)[::hop]
    e = np.sqrt((frames ** 2).mean(axis=1))
    med = np.median(e)
    found = []
    for t in range(50, len(e) - 40):                               # not the file's first 0.5 s (its fade-in is no splash)
        if e[t] < OVER_MEDIAN * med or e[t] < e[t - 1] or e[t] < e[t + 1]:
            continue
        rise = e[t] / max(e[t - 5], 1e-9)
        decay = e[t + 30] / e[t]
        if rise > RISE and decay < DECAY:
            onset = (t - 2) * hop
            if check_tonal and is_tonal(y[onset:onset + int(length_s * SR)]):
                continue
            found.append((float(e[t] / med * rise), onset, name, round(float(rise), 2), round(float(decay), 2)))
    found.sort(reverse=True)
    picked = []
    for f in found:
        if all(abs(f[1] - p[1]) > SR // 2 for p in picked if p[2] == f[2]):
            picked.append(f)
    return picked, y


def main():
    rng = np.random.default_rng(SEED)
    os.makedirs(OUT, exist_ok=True)
    ref = [active(read_uasset_wav(p)) for p in sorted(glob.glob(os.path.join(REFERENCE, '**', 'Footstep_Mud_*.uasset'), recursive=True))]
    target_rms = float(np.median([rms(r) for r in ref])) * 10 ** (WADE_GAIN_DB / 20)

    per_source, filtered = [], {}
    for name in SLOSH_SOURCES:
        path = os.path.join(WATER, name + '.uasset')
        if not os.path.exists(path):
            path = os.path.join(WATER, '..', 'Forest', name + '.uasset')
        if not os.path.exists(path):
            raise SystemExit('missing ' + name)
        picked, y = splash_onsets(read_uasset_wav(path), name)
        filtered[name] = y
        per_source.append(picked)
    candidates = sorted((c for p in per_source for c in p), reverse=True)
    if len(candidates) < N_WALK + N_LAND:
        raise SystemExit('only %d splash onsets found' % len(candidates))
    land_src = candidates[:N_LAND]                                 # the biggest splashes for landings
    walk_src = []                                                  # the rest round-robin over the sources (variety)
    for rank in range(max(len(p) for p in per_source)):
        for p in per_source:
            if rank < len(p) and p[rank] not in land_src and len(walk_src) < N_WALK:
                walk_src.append(p[rank])
    bubbles, bubble_y = splash_onsets(read_uasset_wav(os.path.join(WATER, BUBBLES + '.uasset')), BUBBLES, band=(80.0, 3000.0),
                                      check_tonal=False)

    steps = {k: [active(read_uasset_wav(p)) for p in sorted(glob.glob(os.path.join(SLUSH, 'Footstep_Slush_Boots_%s_[0-9]*.uasset' % k)))]
             for k in ('Walk', 'Jog', 'Run', 'Land', 'Jump')}
    step_pool = steps['Walk'] + steps['Jog'] + steps['Run']
    wet = lambda s: signal.sosfilt(sos('lowpass', 6500.0, 2), signal.sosfilt(sos('highpass', 120.0), s))

    report = []
    for kind, sources, pool, length_s, slosh_gain, step_gain in (
            ('Wade', walk_src, step_pool, 0.42, 1.0, 0.55), ('WadeLand', land_src, steps['Land'] + steps['Jump'], 0.75, 1.0, 0.7)):
        for i, (_, onset, name, rise, decay) in enumerate(sources):
            y = filtered[name]
            start = max(0, onset - int(0.015 * SR))
            slosh = fade(y[start:start + int(length_s * SR)], 0.008, length_s * 0.6)
            lag = int(0.025 * SR)                                  # the water answers just after the boot lands
            for attempt in range(12):                              # a mix with no tonal layer (bubble resonance, boot squeak)
                step_idx = int(rng.integers(len(pool)))
                step = wet(pool[step_idx])[:int(length_s * SR)]
                out = np.zeros(int((length_s + 0.06) * SR), np.float32)
                out[:len(step)] += step_gain * step / max(rms(step), 1e-9)
                out[lag:lag + len(slosh)] += slosh_gain * slosh / max(rms(slosh), 1e-9)
                if bubbles and attempt < 8:                        # displaced water under the splash
                    b_on = bubbles[int(rng.integers(len(bubbles)))][1]
                    bub = fade(bubble_y[b_on:b_on + int(length_s * 0.8 * SR)], 0.01, length_s * 0.5)
                    out[lag:lag + len(bub)] += 0.35 * bub / max(rms(bub), 1e-9)
                if not is_tonal(out):
                    break
            else:
                raise SystemExit('no tonal-free mix for %s %d' % (kind, i + 1))
            out = fade(out, 0.002, 0.05)
            out *= target_rms / rms(active(out))
            peak = float(np.abs(out).max())
            if peak > 0.89:                                        # -1 dBFS
                out *= 0.89 / peak
            file = '%s_%02d.wav' % (kind, i + 1)
            wavfile.write(os.path.join(OUT, file), SR, (np.clip(out, -1, 1) * 32767).astype(np.int16))
            spec = np.abs(np.fft.rfft(out * np.hanning(len(out))))
            freqs = np.fft.rfftfreq(len(out), 1 / SR)
            report.append({'file': file, 'slosh': name, 'onset_s': round(onset / SR, 3), 'rise': rise, 'decay_300ms': decay,
                           'step': step_idx, 'duration_s': round(len(out) / SR, 3), 'peak_dbfs': round(20 * np.log10(float(np.abs(out).max())), 1),
                           'rms_dbfs': round(20 * np.log10(rms(active(out))), 1),
                           'centroid_hz': int((spec * freqs).sum() / spec.sum())})
    meta = {'target_rms_dbfs': round(20 * np.log10(target_rms), 1), 'reference_mud_steps': len(ref),
            'splash_onsets_found': len(candidates), 'files': report}
    json.dump(meta, open(os.path.join(OUT, 'report.json'), 'w'), indent=1)
    print(json.dumps({k: v for k, v in meta.items() if k != 'files'}))
    for r in report:
        print(r)


if __name__ == '__main__':
    main()
