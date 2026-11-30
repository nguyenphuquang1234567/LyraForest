"""Hollow Pines understory masks (for PCG) and cover props (rocks, deadwood) - offline, numpy.

Inputs: Tools/terrain/out/masks.npz + layout.json, Tools/forest/out/trees.json (forest_scatter.py).
Outputs (Tools/forest/out):
  understory_mask.png  RGBA8 2048^2 over the whole landscape (+-252 m), read by the PCG graph (ue_forest_pcg.py):
                         R ferns, G broadleaf regeneration (beech), B conifer regeneration (spruce),
                         A wet regeneration (alder) - each a 0..1 probability
  props.json           same format as trees.json: boulders, outcrop clusters, fallen trees/logs, stumps, snags
  understory_preview.png

Ecology: regeneration and ferns follow the light that reaches the floor (1 - canopy cover, crowns rasterised from
trees.json), ferns favour moist ground and grow in patches, nothing grows on roads/trails/clearings or against a
trunk. Gameplay: inside the playable square regeneration is halved (eye-level sightlines); boulders and fallen trees
are biased towards the edges of the lanes (4-16 m from a road/trail) so fights along the lanes have cover.
"""
import json
import math
import os

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
TER = os.path.join(HERE, '..', 'terrain', 'out')
OUT = os.path.join(HERE, 'out')
RES = 2048
SEED = 20261129

MS = '/Game/Fab/Megascans/3D/'
PROPS = {
    # name: (mesh, footprint radius m at scale 1, collision, kind, scale range)
    'Rock_Large':        (MS + 'Nordic_Forest_Rock_Large_tjjubfufa/High/tjjubfufa_tier_1/StaticMeshes/tjjubfufa_tier_1', 1.6, 'rock', (0.8, 1.6)),
    'Rock_Formation':    (MS + 'Mossy_Rock_Formation_plFhY/High/plFhY_tier_1/StaticMeshes/plFhY_tier_1', 1.7, 'rock', (0.9, 1.8)),
    'Rock_Ledge':        (MS + 'Nordic_Forest_Ledge_Rock_Medium_xislecsqx/High/xislecsqx_tier_1/StaticMeshes/xislecsqx_tier_1', 1.7, 'rock', (0.9, 1.6)),
    'Boulder_Mossy':     (MS + 'Mossy_Forest_Boulder_wfstcdnaw/High/wfstcdnaw_tier_1/StaticMeshes/wfstcdnaw_tier_1', 1.0, 'rock', (0.8, 1.5)),
    'Boulder':           (MS + 'Forest_Boulder_wgosajs/High/wgosajs_tier_1/StaticMeshes/wgosajs_tier_1', 0.6, 'rock', (0.9, 1.8)),
    'Rock_Cluster':      (MS + 'Nordic_Forest_Cluster_Medium_xisgcic/High/xisgcic_tier_1/StaticMeshes/xisgcic_tier_1', 1.0, 'rock', (0.8, 1.4)),
    'Fallen_Tree_Large': (MS + 'Large_Fallen_Tree_wgyvfinaw/High/wgyvfinaw_tier_1/StaticMeshes/wgyvfinaw_tier_1', 3.4, 'log', (0.9, 1.3)),
    'Fallen_Tree':       (MS + 'Fallen_Tree_rgzoN/High/rgzoN_tier_1/StaticMeshes/rgzoN_tier_1', 0.9, 'log', (1.6, 2.6)),
    'Fallen_Log':        (MS + 'Fallen_Log_rjjw2/High/rjjw2_tier_1/StaticMeshes/rjjw2_tier_1', 0.8, 'log', (1.6, 2.6)),
    'Stump_Mossy':       (MS + 'Mossy_Tree_Stump_qdyf7/High/qdyf7_tier_1/StaticMeshes/qdyf7_tier_1', 0.85, 'stump', (0.8, 1.2)),
    'Dead_Tree':         (MS + 'Dead_Tree_qlEtl/High/qlEtl_tier_1/StaticMeshes/qlEtl_tier_1', 1.2, 'snag', (1.0, 1.6)),
    'Root_Ledge':        (MS + 'Nordic_Forest_Ledge_Root_Large_xj1odjt/High/xj1odjt_tier_1/StaticMeshes/xj1odjt_tier_1', 3.9, 'root', (0.8, 1.1)),
}


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def rotator_from_xz(x, z):
    """UE FRotationMatrix::MakeFromXZ(X, Z).Rotator() -> (pitch, yaw, roll) degrees."""
    z = z / np.linalg.norm(z)
    y = np.cross(z, x)
    y /= np.linalg.norm(y)
    x = np.cross(y, z)
    pitch = math.degrees(math.atan2(x[2], math.hypot(x[0], x[1])))
    yaw = math.degrees(math.atan2(x[1], x[0]))
    sy = np.array([-math.sin(math.radians(yaw)), math.cos(math.radians(yaw)), 0.0])
    roll = math.degrees(math.atan2(float(z @ sy), float(y @ sy)))
    return pitch, yaw, roll


def main():
    rng = np.random.default_rng(SEED)
    m = np.load(os.path.join(TER, 'masks.npz'))
    lay = json.load(open(os.path.join(TER, 'layout.json')))
    trees = json.load(open(os.path.join(OUT, 'trees.json')))
    N, cell, half, play = lay['N'], lay['cell_m'], lay['half_m'], lay['playable_half_m']
    px = 2 * half / RES                                   # metres per mask pixel

    def up(a):                                            # 1009 vertex grid -> RES pixel centres (bilinear)
        c = (np.arange(RES) + 0.5) * px / cell
        jj, ii = np.meshgrid(c, c, indexing='ij')
        return ndimage.map_coordinates(a.astype(np.float64), [jj, ii], order=1, mode='nearest')

    no_tree, conifer, wet = up(m['no_tree']), up(m['conifer']), up(m['wet'])
    slope, water, stream = up(m['slope']), up(m['water'].astype(float)), up(m['stream_dist'])
    path = up(m['path_dist'])
    xs = -half + (np.arange(RES) + 0.5) * px
    X, Y = np.meshgrid(xs, xs)
    inside = (np.abs(X) < play) & (np.abs(Y) < play)

    # canopy cover and trunk exclusion from the scattered trees
    cover = np.zeros((RES, RES))
    trunk_block = np.zeros((RES, RES), bool)
    yy, xx = np.mgrid[-60:61, -60:61] * px               # stamp up to ~15 m radius
    for name, rows in trees['instances'].items():
        t = trees['types'][name]
        crown = t['crown_m']
        for x, y, z, yaw, p, r, s in rows:
            x, y = x / 100.0, y / 100.0
            ci, cj = int((x + half) / px), int((y + half) / px)
            rc = crown * s
            n = int(min(60, rc / px + 1))
            i0, i1, j0, j1 = max(ci - n, 0), min(ci + n + 1, RES), max(cj - n, 0), min(cj + n + 1, RES)
            sub = np.hypot(xx[60 - (cj - j0):60 + (j1 - cj), 60 - (ci - i0):60 + (i1 - ci)],
                           yy[60 - (cj - j0):60 + (j1 - cj), 60 - (ci - i0):60 + (i1 - ci)])
            cover[j0:j1, i0:i1] += 0.9 * smoothstep(rc * 1.05, rc * 0.45, sub)
            tr = t['trunk_m'] * s + 0.45
            trunk_block[j0:j1, i0:i1] |= sub < tr
    light = 1 - np.clip(cover, 0, 1)

    def noise(scale_m, seed):
        r = np.random.default_rng(SEED + seed)
        f = ndimage.gaussian_filter(r.normal(size=(RES, RES)), scale_m / px, mode='wrap')
        return f / f.std()

    ok = (1 - smoothstep(0.08, 0.3, no_tree)) * (1 - water) * smoothstep(42, 32, slope) * (~trunk_block)
    patch = smoothstep(-0.3, 0.7, noise(6.0, 1)) * (0.6 + 0.4 * smoothstep(-1, 1, noise(25.0, 2)))
    patch2 = smoothstep(0.0, 1.0, noise(9.0, 3))
    broad = 1 - smoothstep(0.35, 0.65, conifer)
    regen_play = np.where(inside, 0.5, 1.0)
    wet_zone = smoothstep(0.45, 0.8, wet) * smoothstep(30.0, 8.0, stream)

    cwm = up(m['channel_w']) if 'channel_w' in m.files else np.full((RES, RES), 2.6)
    bank = (smoothstep(cwm + 0.2, cwm + 0.9, stream) * smoothstep(cwm + 6.0, cwm + 3.5, stream)
            * smoothstep(2.5, 4.0, path) * (1 - water) * (~trunk_block))
    fern = (np.maximum(ok, bank) * patch * (0.3 + 0.7 * smoothstep(0.2, 0.85, wet)) * (0.45 + 0.55 * light)
            * (1 - 0.5 * (1 - broad)))
    beech = ok * broad * (1 - wet_zone) * smoothstep(0.3, 0.75, light) * patch2 * regen_play
    spruce = ok * (1 - broad) * smoothstep(0.25, 0.7, light) * patch2 * regen_play
    alder = ok * wet_zone * smoothstep(0.15, 0.6, light) * regen_play
    sp0 = os.path.join(OUT, 'structures.json')
    if os.path.exists(sp0):
        keep = np.ones((RES, RES))
        for st in json.load(open(sp0)):
            keep *= smoothstep(st['r'] + 0.2, st['r'] + 1.2, np.hypot(X - st['x'], Y - st['y']))
        fern, beech, spruce, alder = fern * keep, beech * keep, spruce * keep, alder * keep
    rgba = np.stack([fern, beech, spruce, alder], -1)
    os.makedirs(OUT, exist_ok=True)
    Image.fromarray(np.clip(np.round(rgba * 255), 0, 255).astype(np.uint8), 'RGBA').save(os.path.join(OUT, 'understory_mask.png'))
    prev = np.clip(np.stack([fern * 0.3 + beech, fern + spruce * 0.6, alder + spruce * 0.4], -1) * 255, 0, 255).astype(np.uint8)
    Image.fromarray(prev).resize((1024, 1024)).save(os.path.join(OUT, 'understory_preview.png'))

    # ------------------------------------------------------------- props
    h = m['height'].astype(np.float64)
    gy, gx = np.gradient(h, cell)

    def samp(a, x, y):
        return float(ndimage.map_coordinates(a, [[(y + half) / cell], [(x + half) / cell]], order=1, mode='nearest')[0])

    tx = np.array([r[0] / 100 for v in trees['instances'].values() for r in v])
    ty = np.array([r[1] / 100 for v in trees['instances'].values() for r in v])
    from scipy.spatial import cKDTree
    tkd = cKDTree(np.c_[tx, ty])
    placed = []                                          # (x, y, radius)
    inst = {k: [] for k in PROPS}

    sp = os.path.join(OUT, 'structures.json')
    structures = json.load(open(sp)) if os.path.exists(sp) else []

    def free(x, y, rad, gap=2.0):
        if samp(m['no_tree'].astype(float), x, y) > 0.2 or samp(m['water'].astype(float), x, y) > 0.01:
            return False
        if any(math.hypot(x - st['x'], y - st['y']) < st['r'] + rad + 1.0 for st in structures):
            return False
        if tkd.query([x, y])[0] < rad * 0.6 + 1.0:
            return False
        return all(math.hypot(x - a, y - b) > rad + c + gap for a, b, c in placed)

    def put(name, x, y, scale, yaw, align=0.7, sink_frac=0.25, lie=False):
        mesh, rad, kind, _ = PROPS[name]
        nx, ny = -samp(gx, x, y), -samp(gy, x, y)
        n = np.array([nx * align, ny * align, 1.0])
        fwd = np.array([math.cos(math.radians(yaw)), math.sin(math.radians(yaw)), 0.0])
        fwd = fwd - n * (fwd @ n) / (n @ n)
        pitch, yw, roll = rotator_from_xz(fwd, n)
        sink = {'rock': 0.3, 'log': 0.12, 'stump': 0.1, 'snag': 0.25, 'root': 0.2}[kind] * scale
        z = samp(h, x, y) - sink
        inst[name].append([round(x * 100, 1), round(y * 100, 1), round(z * 100, 1), round(yw, 2), round(pitch, 2), round(roll, 2), round(scale, 3)])
        placed.append((x, y, rad * scale))

    # outcrops from the terrain layout: a large rock with 1-3 touching satellites
    for cx, cy, size in lay['outcrops']:
        ms = float(np.clip(size / (2 * PROPS['Rock_Large'][1]), *PROPS['Rock_Large'][3]))
        r_main = PROPS['Rock_Large'][1] * ms
        if not free(cx, cy, r_main, gap=0.5):
            continue
        put('Rock_Large', cx, cy, ms, rng.uniform(0, 360), align=0.5)
        for _ in range(int(rng.integers(1, 4))):
            name = str(rng.choice(['Rock_Formation', 'Rock_Ledge', 'Boulder_Mossy', 'Rock_Cluster']))
            sc = rng.uniform(*PROPS[name][3]) * 0.9
            r = PROPS[name][1] * sc
            ang = rng.uniform(0, 2 * math.pi)
            d = (r_main + r) * rng.uniform(0.55, 0.85)
            x, y = cx + d * math.cos(ang), cy + d * math.sin(ang)
            if (samp(m['no_tree'].astype(float), x, y) > 0.3 or samp(m['water'].astype(float), x, y) > 0.01
                    or tkd.query([x, y])[0] < r * 0.6 + 0.8):
                continue
            put(name, x, y, sc, rng.uniform(0, 360), align=0.5)

    # stream banks: half-sunk boulders and rock clusters along the water's edge, never at the fords/bridges
    pts = np.array(lay['stream'], float)
    seg = np.hypot(*np.diff(pts, axis=0).T)
    sarc = np.r_[0, np.cumsum(seg)]
    tt = np.arange(0, sarc[-1], 7.0)
    SP = np.c_[np.interp(tt, sarc, pts[:, 0]), np.interp(tt, sarc, pts[:, 1])]
    crossings = [(v['x'], v['y']) for v in lay['bridges'].values()]
    cwmap = m['channel_w'].astype(float) if 'channel_w' in m.files else None
    for i in range(1, len(SP) - 1):
        x0, y0 = SP[i]
        if abs(x0) > half - 15 or abs(y0) > half - 15 or min(math.hypot(x0 - cx, y0 - cy) for cx, cy in crossings) < 9.0:
            continue
        if rng.uniform() > 0.55:
            continue
        dx, dy = SP[i + 1] - SP[i - 1]
        L = math.hypot(dx, dy)
        nx, ny = -dy / L, dx / L
        cwi = samp(cwmap, x0, y0) if cwmap is not None else 2.6
        side = rng.choice([-1.0, 1.0])
        off = side * (cwi + rng.uniform(-0.6, 0.4))
        name = str(rng.choice(['Boulder_Mossy', 'Boulder', 'Rock_Cluster', 'Boulder']))
        sc = rng.uniform(*PROPS[name][3])
        x, y = x0 + off * nx, y0 + off * ny
        if tkd.query([x, y])[0] < PROPS[name][1] * sc * 0.6 + 0.8:
            continue
        put(name, x, y, sc, rng.uniform(0, 360), align=0.4)

    # a few fallen trees lying across the water: natural bridges and cover, away from the crossings
    spans = 0
    for i in rng.permutation(np.arange(3, len(SP) - 3)):
        if spans >= 4:
            break
        x0, y0 = SP[i]
        if abs(x0) > lay['playable_half_m'] - 10 or abs(y0) > lay['playable_half_m'] - 10:
            continue
        if min(math.hypot(x0 - cx, y0 - cy) for cx, cy in crossings) < 20.0:
            continue
        if any(math.hypot(x0 - a, y0 - b) < 45.0 for a, b, c in placed if c > 3.0):
            continue
        dx, dy = SP[i + 1] - SP[i - 1]
        yaw = math.degrees(math.atan2(dx, -dy)) + rng.normal(0, 12)      # roughly perpendicular to the flow
        put('Fallen_Tree_Large', x0, y0, rng.uniform(1.05, 1.25), yaw, align=0.2, sink_frac=0.1)
        spans += 1

    # scattered cover along lanes + general scatter
    want = {'Boulder_Mossy': 70, 'Boulder': 90, 'Rock_Cluster': 50, 'Rock_Formation': 25, 'Fallen_Tree_Large': 55,
            'Fallen_Tree': 60, 'Fallen_Log': 70, 'Stump_Mossy': 60, 'Dead_Tree': 25, 'Root_Ledge': 12}
    for name, n_want in want.items():
        mesh, rad, kind, (s0, s1) = PROPS[name]
        got, tries = 0, 0
        while got < n_want and tries < n_want * 400:
            tries += 1
            x, y = rng.uniform(-half + 15, half - 15, 2)
            d_path = samp(m['path_dist'].astype(float), x, y)
            lane = math.exp(-((d_path - 9.0) / 5.0) ** 2)                 # 4..16 m from a lane centre
            in_play = abs(x) < play and abs(y) < play
            p = (0.25 + 0.75 * lane) if in_play else 0.35
            if kind == 'rock':
                p *= 0.6 + 0.8 * smoothstep(8, 25, samp(m['slope'].astype(float), x, y))
            if rng.uniform() > p:
                continue
            s = rng.uniform(s0, s1)
            if not free(x, y, rad * s, gap=3.0 if kind in ('log', 'rock') else 1.5):
                continue
            yaw = rng.uniform(0, 360)
            if kind == 'log':
                # lie roughly along the contour so long logs don't bridge over hollows
                gxx, gyy = samp(gx, x, y), samp(gy, x, y)
                if math.hypot(gxx, gyy) > 0.05:
                    yaw = math.degrees(math.atan2(gxx, -gyy)) + rng.normal(0, 20)
            put(name, x, y, s, yaw, align=0.9 if kind in ('log', 'root') else 0.6)
            got += 1

    types = {k: {'mesh': v[0], 'layer': 9, 'trunk_m': 0.0, 'kind': v[2]} for k, v in PROPS.items()}
    stats = {k: len(v) for k, v in inst.items()}
    json.dump({'types': types, 'instances': inst, 'stats': stats}, open(os.path.join(OUT, 'props.json'), 'w'))
    cover_in = float((1 - light)[inside].mean())
    print(json.dumps({'props': stats, 'canopy_cover_play': round(cover_in, 3),
                      'mask_mean_play': [round(float(c[inside].mean()), 3) for c in (fern, beech, spruce, alder)],
                      'mask_mean_all': [round(float(c.mean()), 3) for c in (fern, beech, spruce, alder)]}, indent=1))


if __name__ == '__main__':
    main()
