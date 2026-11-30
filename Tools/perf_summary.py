"""Summarises the -game CSV captures written by Tools/perf_run.sh (Saved/PerfRuns/preset_<n>.csv).

Skips the first SKIP fraction of frames (boot, map load, first-use shader/PSO work), then reports per preset:
median / p95 frame time, FPS from the median, median game / render / RHI thread and GPU time, the share of frames
over 33.3 ms, and the costliest GPU passes (GPU/* columns, r.GPUCsvStatsEnabled 1). Writes Saved/PerfRuns/summary.json.

    python3 Tools/perf_summary.py
"""
import csv
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, '..', 'Saved', 'PerfRuns')
SKIP = 0.25
NAMES = {0: 'Low', 1: 'Medium', 2: 'High', 3: 'Epic (Ultra)'}


def pct(values, p):
    s = sorted(values)
    return s[min(len(s) - 1, int(round(p * (len(s) - 1))))]


def summarise(path):
    csv.field_size_limit(10 ** 9)
    rows = list(csv.reader(open(path)))
    hdr = rows[0]
    idx = {h: i for i, h in enumerate(hdr)}
    data = []
    for r in rows[1:]:
        try:
            float(r[idx['FrameTime']])
            data.append(r)
        except (ValueError, IndexError, KeyError):
            pass
    data = data[int(len(data) * SKIP):]

    def col(name):
        out = []
        for r in data:
            try:
                out.append(float(r[idx[name]]))
            except (ValueError, IndexError, KeyError):
                pass
        return out

    ft = col('FrameTime')
    res = {'frames': len(ft), 'frame_ms_median': round(statistics.median(ft), 1), 'frame_ms_p95': round(pct(ft, 0.95), 1),
           'fps_median': round(1000.0 / statistics.median(ft), 1),
           'over_33ms_pct': round(100.0 * sum(1 for x in ft if x > 33.34) / len(ft), 1)}
    for name in ('GameThreadTime', 'RenderThreadTime', 'RHIThreadTime', 'GPUTime'):
        v = col(name)
        if v:
            res[name.replace('Time', '_ms')] = round(statistics.median(v), 1)
    gpu = {}
    for h in hdr:
        if h.startswith('GPU/'):
            v = col(h)
            if v:
                gpu[h[4:]] = round(statistics.median(v), 2)
    res['gpu_top'] = sorted(gpu.items(), key=lambda kv: -kv[1])[:10]
    return res


def main():
    out = {}
    for n in range(4):
        path = os.path.join(RUNS, 'preset_%d.csv' % n)
        if os.path.exists(path):
            out[NAMES[n]] = summarise(path)
    json.dump(out, open(os.path.join(RUNS, 'summary.json'), 'w'), indent=1)
    for name, r in out.items():
        print('%-13s %5.1f fps  frame %5.1f ms (p95 %5.1f)  GT %4.1f  RT %4.1f  GPU %5.1f  >33ms %4.1f%%' % (
            name, r['fps_median'], r['frame_ms_median'], r['frame_ms_p95'], r.get('GameThread_ms', 0),
            r.get('RenderThread_ms', 0), r.get('GPU_ms', 0), r['over_33ms_pct']))
        print('              GPU: ' + ', '.join('%s %.1f' % kv for kv in r['gpu_top'][:6]))


if __name__ == '__main__':
    sys.exit(main())
