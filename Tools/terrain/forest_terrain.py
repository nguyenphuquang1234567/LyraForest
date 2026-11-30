"""Forest TDM map terrain generator (heightmap + paint-layer weights + gameplay masks).

Map "Hollow Pines": 6v6 team deathmatch in a temperate European forest.
Units: metres, Unreal axes (X east, Y south in top view, Z up). Landscape: N x N vertices, CELL m apart, centred on 0.

Layout (rough point symmetry about the centre, different art per side):
  Blue spawn   - logging camp, NW plateau          (-100, -95)  +9 m
  Red spawn    - hunting lodge, SE plateau          (100, 95)   +7 m
  Stream       - SW -> NE through the middle, shallow, in a valley ~4 m deep
  Cabins       - Blue-side mid rise                 (-22, -30)  +3 m
  Sawmill      - Red-side mid rise                  (24, 32)    +3 m
  NE ridge     - rock outcrops + military outpost   (75, -75)   +14 m
  SW hollow    - boulder hill + trench line + mud   (-75, 75)   +6 m
  Lanes        - NE ridge trail, centre logging road (ford), SW trail; cross links
Outputs (in OUT dir): height_r16.png (16-bit), layer_<name>.png (8-bit), masks.npz, preview.png, layout.json
"""
import json, math, os, sys
import numpy as np
from scipy import ndimage
from PIL import Image

N = 1009                 # vertices per side (8x8 components of 2x2 sections of 63 quads)
CELL = 0.5               # metres between vertices -> 504 m
HALF = (N - 1) * CELL / 2
PLAY = 125.0             # playable half-size (m)
SEED = 20261127
rng = np.random.default_rng(SEED)

xs = np.linspace(-HALF, HALF, N)
X, Y = np.meshgrid(xs, xs)          # X[j, i] = east, Y[j, i] = south (row j = +Y)


# ---------------------------------------------------------------- noise
def value_noise(scale_m, octaves=5, persistence=0.5, lacunarity=2.0, seed=0):
    """fBm of smoothly interpolated lattice noise, ~[-1, 1]."""
    r = np.random.default_rng(SEED + seed)
    out = np.zeros((N, N))
    amp, freq, norm = 1.0, 1.0 / scale_m, 0.0
    for _ in range(octaves):
        cells = int(math.ceil(2 * HALF * freq)) + 3
        lat = r.uniform(-1, 1, (cells, cells))
        lat = ndimage.gaussian_filter(lat, 0.6, mode='wrap')
        gx = (X + HALF) * freq + 1
        gy = (Y + HALF) * freq + 1
        out += amp * ndimage.map_coordinates(lat, [gy, gx], order=3, mode='wrap')
        norm += amp
        amp *= persistence
        freq *= lacunarity
    return out / norm


def ridged(scale_m, octaves=4, seed=0):
    n = value_noise(scale_m, octaves, 0.55, 2.1, seed)
    return 1.0 - np.abs(n) * 2.0


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- polylines
def polyline_dist(points, return_t=False):
    """Distance (m) from every vertex to a polyline; also arc-length param if asked."""
    pts = np.asarray(points, float)
    best = np.full((N, N), np.inf)
    best_s = np.zeros((N, N))
    acc = 0.0
    for a, b in zip(pts[:-1], pts[1:]):
        ab = b - a
        L = float(np.hypot(*ab))
        t = np.clip(((X - a[0]) * ab[0] + (Y - a[1]) * ab[1]) / (L * L), 0, 1)
        d = np.hypot(X - (a[0] + t * ab[0]), Y - (a[1] + t * ab[1]))
        m = d < best
        best = np.where(m, d, best)
        best_s = np.where(m, acc + t * L, best_s)
        acc += L
    return (best, best_s) if return_t else best


def chaikin(points, iters=3):
    p = np.asarray(points, float)
    for _ in range(iters):
        q = [p[0]]
        for a, b in zip(p[:-1], p[1:]):
            q += [0.75 * a + 0.25 * b, 0.25 * a + 0.75 * b]
        q.append(p[-1])
        p = np.array(q)
    return p


# ---------------------------------------------------------------- layout
STREAM = chaikin([(-260, 150), (-170, 120), (-105, 80), (-58, 58), (-18, 30), (10, 9), (44, -17),
                  (86, -33), (130, -70), (180, -112), (260, -150)], 4)
ROAD = chaikin([(-100, -95), (-64, -64), (-26, -31), (-2, 2), (2, 14), (26, 33), (64, 64), (100, 95)], 3)
TRAILS = {
    'trail_ne': chaikin([(-100, -95), (-48, -112), (18, -102), (75, -75), (104, -22), (112, 40), (100, 95)], 3),
    'trail_sw': chaikin([(-100, -95), (-112, -40), (-104, 18), (-97, 62), (-82, 100), (-18, 102), (48, 112), (100, 95)], 3),
    'link_ridge_bridge': chaikin([(75, -75), (58, -42), (44, -20)], 2),
    'link_hollow_swamp': chaikin([(-82, 100), (-64, 66), (-44, 20)], 2),
    'link_cabins_north': chaikin([(-26, -31), (4, -62), (18, -102)], 2),
    'link_sawmill_south': chaikin([(26, 33), (-4, 64), (-18, 102)], 2),
}
SITES = {  # name: (x, y, radius m, height m, kind)
    'spawn_blue':  (-100, -95, 20, 9.0, 'clearing'),
    'spawn_red':   (100, 95, 20, 7.0, 'clearing'),
    'cabins':      (-22, -30, 16, 3.0, 'clearing'),
    'sawmill':     (24, 32, 16, 3.0, 'clearing'),
    'outpost_ne':  (75, -75, 14, 14.0, 'clearing'),
    'trenches_sw': (-82, 100, 15, 6.0, 'clearing'),
}
BRIDGES = {'ford': (0, 10), 'footbridge': (44, -17), 'log_bridge': (-46, 47)}

# ---------------------------------------------------------------- height
sd, ss = polyline_dist(STREAM, return_t=True)
gorge = np.exp(-(sd / 16.0) ** 2)                 # the stream cuts through the ridge/hill instead of over them
h = np.zeros((N, N))
# gentle rolling base
h += 3.2 * value_noise(90, 5, 0.5, 2.0, 1)
h += 1.1 * value_noise(28, 4, 0.5, 2.0, 2)
# NE ridge: elongated rise along NW-SE-ish axis through the outpost
rd = polyline_dist(chaikin([(30, -125), (75, -75), (125, -40)], 2))
h += 12.5 * np.exp(-(rd / 26.0) ** 2) * (0.85 + 0.25 * ridged(40, 3, 3)) * (1 - 0.95 * gorge)
# SW boulder hill
hd = np.hypot(X + 90, Y - 106)
h += 6.0 * np.exp(-(hd / 22.0) ** 2) * (1 - 0.95 * gorge)
# spawn shoulders (broad)
for k in ('spawn_blue', 'spawn_red'):
    sx, sy, r, z, _ = SITES[k]
    h += z * 0.55 * np.exp(-(np.hypot(X - sx, Y - sy) / 45.0) ** 2)
# boundary hills rising outside the playable box (rounded-square p-norm: max(|x|,|y|) has creases on the diagonals)
edge = (np.abs(X) ** 6 + np.abs(Y) ** 6) ** (1.0 / 6.0)
h += 34.0 * smoothstep(PLAY + 10, HALF - 20, edge) ** 1.4 * (0.75 + 0.35 * value_noise(60, 4, 0.5, 2, 4))

# stream valley carve (relative), plus channel
valley = np.exp(-(sd / 13.0) ** 2)
h -= 4.6 * valley
# make valley floor follow a gentle downstream slope (SW high -> NE low)
h -= 0.006 * (ss - ss.mean()) * valley
# channel width and depth wander along the stream (1D noise on the arc length) so the water edge is irregular
_k = np.random.default_rng(SEED + 21).uniform(-1, 1, int(ss.max() / 18) + 3)
_wn = np.interp(ss / 18.0, np.arange(_k.size), ndimage.gaussian_filter1d(_k, 1.0) * 1.6)
cw = 2.7 + 1.1 * _wn                                  # half-width of the wet channel, ~1.6..3.8 m
cdepth = 0.8 + 0.25 * np.interp(ss / 31.0, np.arange(_k.size), _k[::-1])
channel = smoothstep(cw + 0.9, cw * 0.45, sd)          # 1 in the water channel
h -= cdepth * channel + 0.15 * value_noise(6, 2, 0.5, 2, 5) * channel
# rough, uneven banks (stones, roots) in a band just outside the water
_band = smoothstep(cw + 5.0, cw + 1.5, sd) * (1 - channel)
h += 0.22 * value_noise(2.5, 3, 0.55, 2, 22) * _band

# flatten sites to their plateau height, blending with surroundings
for name, (sx, sy, r, z, kind) in SITES.items():
    d = np.hypot(X - sx, Y - sy)
    local = ndimage.uniform_filter(h, size=int(r / CELL))   # keep some of the local shape
    target = 0.6 * z + 0.4 * local
    w = smoothstep(r + 14, r * 0.7, d) * (1 - smoothstep(9.0, 4.0, sd))
    h = h * (1 - w) + (target + 0.08 * value_noise(5, 2, 0.5, 2, 6)) * w

# grade roads/trails: pull toward a smoothed copy of the height along their path, cut a slight crown/ruts
def grade(points, width, strength=0.85):
    global h
    d = polyline_dist(points)
    smooth = ndimage.gaussian_filter(h, sigma=10 / CELL)
    w = smoothstep(width * 0.5 + 3.0, width * 0.5, d) * strength * (1 - smoothstep(7.0, 2.5, sd))
    h = h * (1 - w) + smooth * w
    return d

road_d = grade(ROAD, 4.2, 0.9)
trail_d = {k: grade(p, 1.8 if k.startswith('trail') else 1.5, 0.6) for k, p in TRAILS.items()}
# stream crossings (fords / bridges) = where a road or trail meets the channel; replaces the hand-placed BRIDGES
BRIDGES = {}
for _name, _d in [('road', road_d)] + list(trail_d.items()):
    _lab, _n = ndimage.label((_d < 1.2) & (sd < 1.6))
    for _i in range(1, _n + 1):
        _jj, _ii = np.nonzero(_lab == _i)
        BRIDGES['%s_%d' % (_name, _i)] = (round(float(X[_jj, _ii].mean()), 1), round(float(Y[_jj, _ii].mean()), 1))

# wheel ruts on the logging road (two grooves 0.85 m off the centreline, 6 cm deep)
ruts = np.exp(-((road_d - 0.85) / 0.22) ** 2) * smoothstep(2.6, 1.4, road_d)
h -= 0.06 * ruts

# micro detail everywhere except water
h += 0.12 * value_noise(3.0, 3, 0.5, 2, 7) * (1 - channel)

# stream bed: lower any hump so the bed only falls downstream (SW -> NE); carve fades out 8 m from the centreline
_ts = np.arange(0, ss.max(), 0.5)
_bed = np.array([h[(np.abs(ss - t) < 0.4) & (sd < 0.6)].min() if ((np.abs(ss - t) < 0.4) & (sd < 0.6)).any() else np.nan for t in _ts])
_ok = ~np.isnan(_bed)
_bed = np.interp(_ts, _ts[_ok], _bed[_ok])
_target = ndimage.uniform_filter1d(np.minimum.accumulate(_bed), 21, mode='nearest')
_target = np.minimum(_target, np.minimum.accumulate(_bed) + 0.05)
_excess = np.clip(np.interp(ss, _ts, _bed) - np.interp(ss, _ts, _target), 0, None)
h -= _excess * smoothstep(8.0, 3.0, sd)

# rock outcrops on the ridge and hill (bumps that will host scanned rocks)
outcrops = []
for _ in range(26):
    t = rng.uniform(0, 1)
    if rng.uniform() < 0.6:
        cx, cy = 30 + 95 * t + rng.normal(0, 8), -125 + 85 * t + rng.normal(0, 10)
    else:
        a = rng.uniform(0, 2 * math.pi); rr = rng.uniform(4, 20)
        cx, cy = -90 + rr * math.cos(a), 106 + rr * math.sin(a)
    if abs(cx) < PLAY - 6 and abs(cy) < PLAY - 6:
        outcrops.append((round(cx, 1), round(cy, 1), round(rng.uniform(2.5, 6.0), 1)))

# ---------------------------------------------------------------- slope & masks
gy_, gx_ = np.gradient(h, CELL)
slope_deg = np.degrees(np.arctan(np.hypot(gx_, gy_)))
water_mask = channel > 0.5
wet = np.clip(valley * 1.2 + 0.3 * value_noise(35, 3, 0.5, 2, 8), 0, 1)

all_trail = np.minimum.reduce([trail_d[k] for k in trail_d])
paths = np.minimum(road_d, all_trail)

layers = {}
lv = value_noise(18, 4, 0.5, 2, 9)
conifer = np.clip(0.5 + 0.9 * (h - 4) / 10 + 0.4 * value_noise(70, 3, 0.5, 2, 10), 0, 1)     # higher = conifers
layers['NeedleLitter'] = conifer
layers['LeafLitter'] = 1 - conifer
layers['Moss'] = np.clip((wet - 0.25) * 1.6 + 0.35 * lv, 0, 1) * (1 - smoothstep(25, 40, slope_deg))
clear_w = np.zeros((N, N))
for name, (sx, sy, r, z, kind) in SITES.items():
    clear_w = np.maximum(clear_w, smoothstep(r + 6, r * 0.5, np.hypot(X - sx, Y - sy)))
layers['Grass'] = np.clip(clear_w * (0.75 + 0.35 * lv) + 0.25 * smoothstep(0.2, 0.7, value_noise(40, 3, .5, 2, 11)) * (1 - conifer), 0, 1)
layers['Dirt'] = np.maximum(smoothstep(2.6, 1.6, road_d), smoothstep(1.4, 0.7, all_trail) * 0.95)
layers['Mud'] = np.clip(np.maximum(ruts * 0.9, smoothstep(5.5, 3.0, sd) * (1 - channel)) + 0.5 * (wet > 0.8) * smoothstep(0.3, 0.7, lv), 0, 1)
layers['Gravel'] = channel
layers['Rock'] = smoothstep(30, 42, slope_deg)

# weight blending: priority stack (later overrides earlier), then normalise to sum 1
order = ['LeafLitter', 'NeedleLitter', 'Moss', 'Grass', 'Mud', 'Dirt', 'Rock', 'Gravel']
final = {}
remaining = np.ones((N, N))
for name in reversed(order):           # top priority first
    w = np.clip(layers[name], 0, 1) * remaining
    if name in ('LeafLitter',):
        w = remaining * layers['LeafLitter'] / np.maximum(layers['LeafLitter'] + layers['NeedleLitter'], 1e-6)
    final[name] = w
    remaining = remaining - w
final['LeafLitter'] += np.clip(remaining, 0, 1)   # leftovers
tot = sum(final.values())
for k in final:
    final[k] = final[k] / np.maximum(tot, 1e-6)

# gameplay / PCG masks: where trees and big props may NOT go
no_tree = np.zeros((N, N))
no_tree = np.maximum(no_tree, smoothstep(5.5, 3.5, road_d))
no_tree = np.maximum(no_tree, smoothstep(3.2, 1.6, all_trail))
no_tree = np.maximum(no_tree, smoothstep(cw + 2.4, cw + 0.3, sd))
for name, (sx, sy, r, z, kind) in SITES.items():
    no_tree = np.maximum(no_tree, smoothstep(r + 2, r - 3, np.hypot(X - sx, Y - sy)))
broadleaf = 1 - conifer

# ---------------------------------------------------------------- outputs
out = sys.argv[1] if len(sys.argv) > 1 else 'out'
os.makedirs(out, exist_ok=True)
zmin, zmax = float(h.min()), float(h.max())
# Unreal: height uint16 32768 = 0 m at scale Z=100 -> 1 unit = 1/128 cm. Use landscape Z scale so range fits.
ZSCALE = 100.0                                   # landscape actor Z scale -> +-256 m range
units_per_m = 100.0 / (ZSCALE / 128.0)           # = 128 units per metre
h16 = np.clip(np.round(32768 + h * units_per_m), 0, 65535).astype(np.uint16)
Image.fromarray(h16, mode='I;16').save(os.path.join(out, 'height_r16.png'))
h16.tofile(os.path.join(out, 'height.r16'))
for k, w in final.items():
    Image.fromarray(np.clip(np.round(w * 255), 0, 255).astype(np.uint8), mode='L').save(os.path.join(out, f'layer_{k}.png'))
np.savez_compressed(os.path.join(out, 'masks.npz'), height=h.astype(np.float32), slope=slope_deg.astype(np.float32),
                    no_tree=no_tree.astype(np.float32), conifer=conifer.astype(np.float32),
                    broadleaf=broadleaf.astype(np.float32), wet=wet.astype(np.float32),
                    water=water_mask, stream_dist=sd.astype(np.float32), path_dist=paths.astype(np.float32),
                    channel_w=cw.astype(np.float32))

layout = {
    'N': N, 'cell_m': CELL, 'half_m': HALF, 'playable_half_m': PLAY, 'z_scale': ZSCALE,
    'height_m': {'min': round(zmin, 2), 'max': round(zmax, 2)},
    'sites': {k: {'x': v[0], 'y': v[1], 'r': v[2], 'z_hint': v[3], 'kind': v[4],
                  'z': round(float(h[int((v[1] + HALF) / CELL), int((v[0] + HALF) / CELL)]), 2)} for k, v in SITES.items()},
    'bridges': {k: {'x': v[0], 'y': v[1], 'z': round(float(h[int((v[1] + HALF) / CELL), int((v[0] + HALF) / CELL)]), 2)} for k, v in BRIDGES.items()},
    'stream': [[round(a, 2), round(b, 2)] for a, b in STREAM],
    'road': [[round(a, 2), round(b, 2)] for a, b in ROAD],
    'trails': {k: [[round(a, 2), round(b, 2)] for a, b in p] for k, p in TRAILS.items()},
    'outcrops': outcrops,
    'layers': order,
}
json.dump(layout, open(os.path.join(out, 'layout.json'), 'w'), indent=1)

# preview: hillshade x layer colours + overlays
light = np.array([-0.6, -0.5, 0.62]); light /= np.linalg.norm(light)
nx_, ny_ = -gx_, -gy_
nz_ = np.ones_like(nx_)
nrm = np.sqrt(nx_ ** 2 + ny_ ** 2 + nz_ ** 2)
shade = np.clip((nx_ * light[0] + ny_ * light[1] + nz_ * light[2]) / nrm, 0, 1)
pal = {'LeafLitter': (112, 86, 52), 'NeedleLitter': (92, 70, 48), 'Moss': (78, 102, 46), 'Grass': (104, 128, 60),
       'Mud': (70, 56, 42), 'Dirt': (140, 110, 78), 'Rock': (128, 126, 120), 'Gravel': (150, 146, 136)}
col = np.zeros((N, N, 3))
for k, c in pal.items():
    col += final[k][..., None] * np.array(c)
col *= (0.35 + 0.75 * shade)[..., None]
col = np.where(water_mask[..., None], np.array([58, 92, 108]) * (0.6 + 0.4 * shade[..., None]), col)
tree_ok = (1 - no_tree) * (smoothstep(36, 28, slope_deg))
col *= (1 - 0.35 * tree_ok)[..., None]            # darker = forested
img = Image.fromarray(np.clip(col, 0, 255).astype(np.uint8))
from PIL import ImageDraw
d = ImageDraw.Draw(img)
to_px = lambda x, y: ((x + HALF) / CELL, (y + HALF) / CELL)
d.rectangle([to_px(-PLAY, -PLAY), to_px(PLAY, PLAY)], outline=(255, 255, 255), width=2)
for name, (sx, sy, r, z, kind) in SITES.items():
    c = (70, 130, 255) if 'blue' in name else (255, 80, 70) if 'red' in name else (255, 220, 120)
    a, b = to_px(sx - r, sy - r), to_px(sx + r, sy + r)
    d.ellipse([a, b], outline=c, width=3)
    d.text(to_px(sx - r, sy - r - 9), name, fill=c)
for k, (bx, by) in BRIDGES.items():
    d.rectangle([to_px(bx - 2, by - 2), to_px(bx + 2, by + 2)], fill=(255, 255, 255))
for cx, cy, rr in outcrops:
    d.ellipse([to_px(cx - rr / 2, cy - rr / 2), to_px(cx + rr / 2, cy + rr / 2)], outline=(200, 200, 200))
img.save(os.path.join(out, 'preview.png'))
print(json.dumps({'height_range_m': [round(zmin, 2), round(zmax, 2)], 'sites': layout['sites'],
                  'bridges': layout['bridges'], 'outcrops': len(outcrops),
                  'max_slope_in_play': round(float(slope_deg[(np.abs(X) < PLAY) & (np.abs(Y) < PLAY)].max()), 1)}, indent=1))
