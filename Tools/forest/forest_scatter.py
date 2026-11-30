"""Hollow Pines tree scatter (offline, numpy): layered variable-radius dart throwing over the terrain masks.

Reads Tools/terrain/out/masks.npz + layout.json (written by Tools/terrain/forest_terrain.py) and writes
Tools/forest/out/trees.json:
    {"types": {<foliage type>: {"mesh": <asset path>, "layer": .., "collision": bool}},
     "instances": {<foliage type>: [[x_cm, y_cm, z_cm, yaw, pitch, roll, scale], ...]},
     "stats": {...}}
plus out/trees_preview.png (crowns over the terrain preview).  ue_forest_foliage.py turns that into foliage.

Model: trees are placed layer by layer, big first - veterans, clearing-edge trees, canopy, sub-canopy. Every tree
gets a personal-space radius s (k * crown radius * local clumping noise); trees of the same or a bigger layer keep
s_new + s_old apart, smaller layers may stand under a bigger crown but keep s_new + 0.55 * crown_old from its trunk.
Species follow the terrain masks: spruce where 'conifer' is high (ridge, boundary hills), black alder on the wet
stream banks, beech elsewhere. Nothing grows where 'no_tree' (roads, trails, stream, site clearings) or on cliffs.
Inside the playable square trees are a bit sparser (sightlines for 6v6), outside denser (visual wall).

    python3 forest_scatter.py [--no-alder]
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
TER = os.path.join(HERE, '..', 'terrain', 'out')
OUT = os.path.join(HERE, 'out')
SEED = 20261128

B = '/Game/EuropeanBeech/Geometry/SimpleWind/SM_EuropeanBeech_'
PN = '/Game/PN_interactiveSpruceForest/Meshes/'
AL = '/Game/BlackAlder/Geometry/SimpleWind/SM_BlackAlder_'

# foliage type: mesh, crown radius at scale 1 (m), trunk radius (m), layer, spacing k, scale range, weight
# crown radius ~0.85 * half the mean footprint; layer 0 veteran, 1 edge, 2 canopy, 3 sub-canopy
BEECH = {
    'Beech_Forest_01': (B + 'Forest_01', 13.2, 0.9, 0, 0.80, (0.90, 1.00), 1.0),
    'Beech_Forest_02': (B + 'Forest_02', 10.3, 0.9, 0, 0.80, (0.90, 1.00), 1.0),
    'Beech_Field_01':  (B + 'Field_01', 9.8, 0.8, 1, 0.75, (0.85, 1.00), 1.0),
    'Beech_Forest_03': (B + 'Forest_03', 6.5, 0.6, 2, 0.72, (0.88, 1.10), 1.0),
    'Beech_Forest_04': (B + 'Forest_04', 6.4, 0.7, 2, 0.72, (0.88, 1.10), 1.0),
    'Beech_Forest_05': (B + 'Forest_05', 4.5, 0.5, 2, 0.78, (0.90, 1.12), 1.2),
    'Beech_Forest_06': (B + 'Forest_06', 2.8, 0.35, 3, 0.85, (0.85, 1.15), 1.0),
    'Beech_Forest_07': (B + 'Forest_07', 3.4, 0.3, 3, 0.85, (0.85, 1.15), 1.0),
    'Beech_Forest_08': (B + 'Forest_08', 1.8, 0.2, 3, 0.95, (0.80, 1.20), 0.8),
}
SPRUCE = {
    # Project Nature spruces are 10-17 m young trees: scaled up to forest heights (half = bare lower stem)
    'Spruce_Half_01': (PN + 'half/high/spruce_half_01', 1.65, 0.16, 2, 0.95, (1.55, 1.90), 1.0),
    'Spruce_Half_02': (PN + 'half/high/spruce_half_02', 1.80, 0.16, 2, 0.95, (1.65, 2.00), 1.0),
    'Spruce_Half_03': (PN + 'half/high/spruce_half_03', 1.90, 0.16, 2, 0.95, (1.55, 1.85), 1.0),
    'Spruce_Half_04': (PN + 'half/high/spruce_half_04', 1.75, 0.16, 2, 0.95, (1.60, 1.90), 1.0),
    'Spruce_Full_01': (PN + 'full/high/spruce_full_01', 2.10, 0.16, 3, 0.90, (1.15, 1.60), 1.0),
    'Spruce_Full_02': (PN + 'full/high/spruce_full_02', 2.95, 0.16, 1, 0.80, (1.20, 1.60), 0.7),
    'Spruce_Full_03': (PN + 'full/high/spruce_full_03', 2.85, 0.16, 1, 0.80, (1.20, 1.60), 0.7),
}
ALDER = {
    'Alder_Forest_01': (AL + 'Forest_01', 3.5, 0.45, 2, 0.85, (0.90, 1.10), 1.0),
    'Alder_Forest_02': (AL + 'Forest_02', 2.7, 0.45, 2, 0.85, (0.90, 1.10), 1.0),
    'Alder_Forest_03': (AL + 'Forest_03', 3.1, 0.50, 2, 0.85, (0.90, 1.10), 1.0),
    'Alder_Forest_04': (AL + 'Forest_04', 2.8, 0.40, 3, 0.90, (0.90, 1.10), 1.0),
    'Alder_Forest_05': (AL + 'Forest_05', 2.8, 0.40, 3, 0.90, (0.90, 1.10), 1.0),
    'Alder_Forest_06': (AL + 'Forest_06', 1.3, 0.15, 3, 1.00, (0.90, 1.15), 0.7),
    'Alder_Forest_07': (AL + 'Forest_07', 1.7, 0.30, 3, 1.00, (0.90, 1.15), 0.7),
    'Alder_Forest_08': (AL + 'Forest_08', 1.25, 0.12, 3, 1.00, (0.90, 1.15), 0.7),
    'Alder_Forest_09': (AL + 'Forest_09', 1.6, 0.30, 3, 1.00, (0.90, 1.15), 0.5),
    'Alder_Field_01':  (AL + 'Field_01', 5.2, 0.70, 1, 0.80, (0.90, 1.05), 1.0),
    'Alder_Field_02':  (AL + 'Field_02', 7.0, 0.80, 1, 0.80, (0.90, 1.05), 0.6),
    'Alder_Field_04':  (AL + 'Field_04', 4.1, 0.70, 1, 0.80, (0.90, 1.05), 0.8),
}
# weight multipliers inside the playable square: bushy young trees block eye-level sightlines
PLAY_WEIGHT = {'Beech_Forest_08': 0.25, 'Alder_Forest_09': 0.4, 'Spruce_Full_01': 0.5}
VETERAN_TARGET = {'play': 6, 'outside': 22}
PLAY_SPACING = 1.22        # inside the playable square: sparser
OUT_SPACING = 0.92         # outside: denser visual wall
SUB_ACCEPT_PLAY = 0.45     # fraction of sub-canopy candidates kept inside the playable square


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


class Terrain:
    def __init__(self):
        m = np.load(os.path.join(TER, 'masks.npz'))
        self.lay = json.load(open(os.path.join(TER, 'layout.json')))
        self.N, self.cell, self.half = self.lay['N'], self.lay['cell_m'], self.lay['half_m']
        self.play = self.lay['playable_half_m']
        self.h = m['height'].astype(np.float64)
        self.slope = m['slope'].astype(np.float64)
        self.no_tree = m['no_tree'].astype(np.float64)
        self.conifer = m['conifer'].astype(np.float64)
        self.wet = m['wet'].astype(np.float64)
        self.water = m['water'].astype(np.float64)
        self.stream = m['stream_dist'].astype(np.float64)
        rng = np.random.default_rng(SEED)
        # clumping (0.82..1.22 multiplier on spacing) and glades (1 = open glade) as smooth random fields
        f = ndimage.gaussian_filter(rng.normal(size=(self.N, self.N)), 18 / self.cell, mode='wrap')
        self.clump = 1.02 + 0.2 * np.tanh(f / f.std())
        g = ndimage.gaussian_filter(rng.normal(size=(self.N, self.N)), 10 / self.cell, mode='wrap')
        self.glade = smoothstep(1.3, 1.8, g / g.std())
        self.ok = ((self.no_tree < 0.35) * (1 - smoothstep(0.15, 0.35, self.no_tree)) * smoothstep(38, 30, self.slope)
                   * (1 - self.water) * (1 - 0.9 * self.glade))

    def sample(self, arr, x, y):
        fx = np.clip((np.asarray(x) + self.half) / self.cell, 0, self.N - 1.001)
        fy = np.clip((np.asarray(y) + self.half) / self.cell, 0, self.N - 1.001)
        i0, j0 = np.floor(fx).astype(int), np.floor(fy).astype(int)
        tx, ty = fx - i0, fy - j0
        return (arr[j0, i0] * (1 - tx) * (1 - ty) + arr[j0, i0 + 1] * tx * (1 - ty)
                + arr[j0 + 1, i0] * (1 - tx) * ty + arr[j0 + 1, i0 + 1] * tx * ty)

    def inside_play(self, x, y, margin=0.0):
        return (np.abs(x) < self.play + margin) & (np.abs(y) < self.play + margin)


class Packer:
    """Spatial hash of placed trees with personal-space s and under-crown radius u."""

    def __init__(self, cell=5.0):
        self.cell = cell
        self.grid = {}
        self.x, self.y, self.s, self.u, self.layer = [], [], [], [], []
        self.max_r = 0.0

    def fits(self, x, y, s, layer):
        reach = s + self.max_r
        c0, c1 = int(math.floor((x - reach) / self.cell)), int(math.floor((x + reach) / self.cell))
        r0, r1 = int(math.floor((y - reach) / self.cell)), int(math.floor((y + reach) / self.cell))
        for cx in range(c0, c1 + 1):
            for cy in range(r0, r1 + 1):
                for k in self.grid.get((cx, cy), ()):
                    d = math.hypot(self.x[k] - x, self.y[k] - y)
                    need = s + (self.u[k] if (layer == 3 and self.layer[k] < 3) else self.s[k])
                    if d < max(need, 2.2):
                        return False
        return True

    def add(self, x, y, s, u, layer):
        k = len(self.x)
        self.x.append(x); self.y.append(y); self.s.append(s); self.u.append(u); self.layer.append(layer)
        self.grid.setdefault((int(math.floor(x / self.cell)), int(math.floor(y / self.cell))), []).append(k)
        self.max_r = max(self.max_r, s, u)


_SP = os.path.join(OUT, 'structures.json')
STRUCTURES = json.load(open(_SP)) if os.path.exists(_SP) else []


def main():
    no_alder = '--no-alder' in sys.argv
    T = Terrain()
    rng = np.random.default_rng(SEED + 1)
    cat = dict(BEECH)
    cat.update(SPRUCE)
    if not no_alder:
        cat.update(ALDER)
    P = Packer()
    inst = {k: [] for k in cat}
    edge = T.half - 3.0

    def species_probs(x, y):
        c = T.sample(T.conifer, x, y)
        w = T.sample(T.wet, x, y)
        sd = T.sample(T.stream, x, y)
        p_spruce = np.clip(smoothstep(0.38, 0.66, c), 0.05, 0.93)   # some mixing both ways
        p_alder = 0.0 if no_alder else float(smoothstep(0.55, 0.85, w) * smoothstep(34.0, 14.0, sd))
        return float(p_spruce), p_alder

    def pick(names, inside=False):
        w = np.array([cat[n][6] * (PLAY_WEIGHT.get(n, 1.0) if inside else 1.0) for n in names], float)
        return names[rng.choice(len(names), p=w / w.sum())]

    def try_place(name, x, y, inside):
        mesh, crown, trunk, layer, k, (s0, s1), _ = cat[name]
        if T.sample(T.no_tree, x, y) > 0.35 or T.sample(T.water, x, y) > 0.05:
            return False
        if any(math.hypot(x - ox, y - oy) < 0.7 * osz + 1.5 for ox, oy, osz in T.lay['outcrops']):
            return False                                  # rock outcrops (forest_understory.py places the rocks)
        if any(math.hypot(x - st['x'], y - st['y']) < st['r'] + 2.0 for st in STRUCTURES):
            return False                                  # buildings / fortifications (structures_plan.py)
        scale = rng.uniform(s0, s1)
        r = crown * scale
        s = k * r * float(T.sample(T.clump, x, y)) * (PLAY_SPACING if inside else OUT_SPACING)
        if not P.fits(x, y, s, layer):
            return False
        P.add(x, y, s, 0.55 * r, layer)
        slope = float(T.sample(T.slope, x, y))
        sink = min(80.0, 10.0 + 100.0 * math.tan(math.radians(min(slope, 40.0))) * trunk * scale)
        z = float(T.sample(T.h, x, y)) * 100.0 - sink
        inst[name].append([round(x * 100, 1), round(y * 100, 1), round(z, 1), round(rng.uniform(0, 360), 1),
                           round(rng.normal(0, 1.0), 2), round(rng.normal(0, 1.0), 2), round(scale, 3)])
        return True

    def candidates(n, weight_fn=None):
        x = rng.uniform(-edge, edge, n)
        y = rng.uniform(-edge, edge, n)
        p = T.sample(T.ok, x, y)
        if weight_fn is not None:
            p = p * weight_fn(x, y)
        keep = rng.uniform(size=n) < p
        return x[keep], y[keep]

    # 0 - veterans: broadleaf zone, limited counts inside / outside the playable square
    vets = [n for n in cat if cat[n][3] == 0]
    counts = {'play': 0, 'outside': 0}
    x, y = candidates(4000, lambda x, y: 1 - smoothstep(0.3, 0.5, T.sample(T.conifer, x, y)))
    for xi, yi in zip(x, y):
        inside = bool(T.inside_play(xi, yi, -8))
        key = 'play' if inside else 'outside'
        if counts[key] < VETERAN_TARGET[key] and try_place(pick(vets), xi, yi, inside):
            counts[key] += 1

    # 1 - clearing / road edge trees (open-grown beech, full-crowned spruce)
    near_edge = lambda x, y: smoothstep(0.02, 0.15, T.sample(T.no_tree, x, y)) * (1 - smoothstep(0.25, 0.45, T.sample(T.no_tree, x, y)))
    x, y = candidates(30000, lambda x, y: near_edge(x, y) * 0.35)
    for xi, yi in zip(x, y):
        ps, pa = species_probs(xi, yi)
        genus = 'Alder' if rng.uniform() < pa else ('Spruce' if rng.uniform() < ps else 'Beech')
        names = [n for n in cat if cat[n][3] == 1 and n.startswith(genus)]
        if names:
            inside = bool(T.inside_play(xi, yi))
            try_place(pick(names, inside), xi, yi, inside)

    # 2 - canopy, 3 - sub-canopy
    for layer, n_cand in ((2, 260000), (3, 340000)):
        x, y = candidates(n_cand)
        for xi, yi in zip(x, y):
            inside = bool(T.inside_play(xi, yi))
            if layer == 3 and inside and rng.uniform() > SUB_ACCEPT_PLAY:
                continue
            ps, pa = species_probs(xi, yi)
            u = rng.uniform()
            genus = 'Alder' if u < pa else ('Spruce' if rng.uniform() < ps else 'Beech')
            names = [n for n in cat if cat[n][3] == layer and n.startswith(genus)]
            if not names:
                names = [n for n in cat if cat[n][3] == layer and n.startswith('Beech')]
            try_place(pick(names, inside), xi, yi, inside)

    # ----------------------------------------------------------------- output + checks
    os.makedirs(OUT, exist_ok=True)
    stats = {'total': sum(len(v) for v in inst.values()), 'per_type': {k: len(v) for k, v in inst.items()},
             'veterans': counts}
    allx = np.array([p[0] for v in inst.values() for p in v]) / 100.0
    ally = np.array([p[1] for v in inst.values() for p in v]) / 100.0
    inside = T.inside_play(allx, ally)
    area_play = (2 * T.play) ** 2 / 1e4
    area_out = ((2 * T.half) ** 2 - (2 * T.play) ** 2) / 1e4
    stats['per_ha'] = {'play': round(float(inside.sum()) / area_play, 1), 'outside': round(float((~inside).sum()) / area_out, 1)}
    stats['max_no_tree_at_trunk'] = round(float(T.sample(T.no_tree, allx, ally).max()), 3)
    # nearest-neighbour trunk distance
    from scipy.spatial import cKDTree
    kd = cKDTree(np.c_[allx, ally])
    d, _ = kd.query(np.c_[allx, ally], k=2)
    stats['nn_m'] = {'min': round(float(d[:, 1].min()), 2), 'p10': round(float(np.percentile(d[:, 1], 10)), 2),
                     'median': round(float(np.median(d[:, 1])), 2)}
    types = {k: {'mesh': cat[k][0], 'layer': cat[k][3], 'trunk_m': cat[k][2], 'crown_m': cat[k][1]} for k in cat}
    json.dump({'types': types, 'instances': inst, 'stats': stats}, open(os.path.join(OUT, 'trees.json'), 'w'))

    img = Image.open(os.path.join(TER, 'preview.png')).convert('RGB')
    d = ImageDraw.Draw(img, 'RGBA')
    col = {'Beech': (210, 170, 60, 120), 'Spruce': (40, 120, 70, 140), 'Alder': (90, 200, 200, 130)}
    for k, v in inst.items():
        crown = cat[k][1]
        c = col[k.split('_')[0]]
        for p in v:
            px, py = (p[0] / 100 + T.half) / T.cell, (p[1] / 100 + T.half) / T.cell
            r = crown * p[6] / T.cell * 0.5
            d.ellipse([px - r, py - r, px + r, py + r], fill=c)
            d.point((px, py), fill=(20, 10, 0, 255))
    img.save(os.path.join(OUT, 'trees_preview.png'))
    print(json.dumps(stats, indent=1))


if __name__ == '__main__':
    main()
