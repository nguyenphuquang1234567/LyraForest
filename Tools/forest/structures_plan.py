"""Hollow Pines structure plan (offline): where every building / fortification goes, as data.

Writes Tools/forest/out/structures.json: [{kind, name, x, y, yaw, r}, ...] in metres / degrees (Unreal axes: x east,
y south, yaw 0 = +x). kind 'prefab' = a cabin assembled from the Modular Rural Cabins pack (Tools/fab/cabin_prefabs.json),
kind 'mesh' = one static mesh (key into MESHES in ue_structures.py). r = clearance radius: forest_scatter.py and
forest_understory.py keep trees and props out of it, ue_structures.py places from the same file.

Design: buildings sit at the edge of the site clearings facing the open ground (never on the spawn rings or the road),
fortifications face the likely approach (the stream valley / map centre) and give waist-high cover for a TPS.
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
TER = os.path.join(HERE, '..', 'terrain', 'out')
OUT = os.path.join(HERE, 'out')


def main():
    lay = json.load(open(os.path.join(TER, 'layout.json')))
    S = lay['sites']
    plan = []

    def add(kind, name, x, y, yaw, r):
        plan.append(dict(kind=kind, name=name, x=round(x, 2), y=round(y, 2), yaw=round(yaw % 360, 1), r=r))

    def toward(a, b):
        return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))

    def road_dir(x, y):
        pts = lay['road']
        best = None
        for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
            dx, dy = x1 - x0, y1 - y0
            L2 = dx * dx + dy * dy
            t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / L2))
            d = math.hypot(x0 + t * dx - x, y0 + t * dy - y)
            if best is None or d < best[0]:
                best = (d, dx / math.sqrt(L2), dy / math.sqrt(L2))
        return best[1], best[2]

    # --- cabins: two cabins facing each other across the logging road
    c = S['cabins']
    ux, uy = road_dir(c['x'], c['y'])
    px, py = -uy, ux
    ryaw = math.degrees(math.atan2(uy, ux))
    add('prefab', 'cabin_big', c['x'] + px * 10.5, c['y'] + py * 10.5, ryaw + 180, 10.5)
    add('prefab', 'cabin_small_porch', c['x'] - px * 9.5, c['y'] - py * 9.5, ryaw + 90, 5.6)
    add('mesh', 'Log_Pile_2', c['x'] - px * 8 + ux * 9, c['y'] - py * 8 + uy * 9, ryaw, 2.2)
    add('mesh', 'Fence_Old_1', c['x'] + px * 5 - ux * 9, c['y'] + py * 5 - uy * 9, ryaw, 1.4)

    # --- spawns: buildings at the outer edge, facing the spawn ring
    for key, prefab, dist in (('spawn_red', 'lodge', 15.5), ('spawn_blue', 'cabin_tiny', 15.0)):
        s = S[key]
        ox, oy = math.copysign(1, s['x']) / math.sqrt(2), math.copysign(1, s['y']) / math.sqrt(2)
        bx, by = s['x'] + ox * dist, s['y'] + oy * dist
        add('prefab', prefab, bx, by, toward((bx, by), (s['x'], s['y'])) - 90, 8.0 if prefab == 'lodge' else 4.6)
    b = S['spawn_blue']                                         # logging camp props: log piles on the outer arc
    for i, ang in enumerate((150, 175, 280, 300)):
        a = math.radians(ang)
        add('mesh', 'Log_Pile_%d' % (1 + i % 3), b['x'] + 16 * math.cos(a), b['y'] + 16 * math.sin(a), ang + 90, 2.4)

    # --- sawmill: a log yard - stacked log walls (cover), log piles in rows, chunks, a tiny office cabin
    s = S['sawmill']
    ux, uy = road_dir(s['x'], s['y'])
    px, py = -uy, ux
    ryaw = math.degrees(math.atan2(uy, ux))
    add('prefab', 'cabin_tiny', s['x'] + px * 12, s['y'] + py * 12, ryaw + 180, 4.6)
    for i, off in enumerate((-8, -2, 4)):
        add('mesh', 'Log_Pile_%d' % (1 + i % 3), s['x'] - px * 9 + ux * off, s['y'] - py * 9 + uy * off, ryaw, 2.6)
    # the wood yard itself (rows of firewood stacks along the road) is built by Tools/forest/ue_sawmill_yard.py: the
    # stacked 'LogWall_Stack' fence scans and the scattered 'Log_Chunks' that were here read as broken debris

    # --- NE outpost on the ridge: ring of round sandbags facing the valley, barrier rows, ammo, corrugated revetments
    o = S['outpost_ne']
    face = toward((o['x'], o['y']), (0, 0))                     # toward the map centre / stream
    for i, da in enumerate((-50, -25, 0, 25, 50)):
        a = math.radians(face + da)
        add('mesh', 'Sandbag_Round', o['x'] + 6.5 * math.cos(a), o['y'] + 6.5 * math.sin(a), face + da + 90, 1.6)
    for i, da in enumerate((-110, 110, 180)):
        a = math.radians(face + da)
        add('mesh', 'Sandbag_Wall', o['x'] + 7.5 * math.cos(a), o['y'] + 7.5 * math.sin(a), face + da + 90, 2.0)
    add('prefab', 'cabin_tiny', o['x'] - 10 * math.cos(math.radians(face)), o['y'] - 10 * math.sin(math.radians(face)), face + 90, 4.6)
    for i, (a_, d_) in enumerate(((60, 3.0), (100, 2.5), (-70, 3.2), (-120, 2.8))):
        a = math.radians(face + a_)
        add('mesh', 'Sandbag_Stack' if i % 2 else 'Ammo_Crates', o['x'] + d_ * math.cos(a), o['y'] + d_ * math.sin(a), face + a_, 0.9)
    for da in (-80, 80):
        a = math.radians(face + da)
        add('mesh', 'Corrugated_Wall', o['x'] + 9.5 * math.cos(a), o['y'] + 9.5 * math.sin(a), face + da + 90, 1.8)

    # --- SW trench line: three U-shaped sandbag fighting positions facing the stream crossing + dirt revetments
    t = S['trenches_sw']
    tgt = (lay['bridges']['trail_sw_1']['x'], lay['bridges']['trail_sw_1']['y'])
    face = toward((t['x'], t['y']), tgt)
    fx, fy = math.cos(math.radians(face)), math.sin(math.radians(face))
    sx, sy = -fy, fx
    for k, off in enumerate((-8.0, 0.0, 8.0)):
        cx, cy = t['x'] + sx * off + fx * 4.0, t['y'] + sy * off + fy * 4.0
        add('mesh', 'Sandbag_Wall', cx + fx * 1.4, cy + fy * 1.4, face + 90, 2.0)
        add('mesh', 'Sandbag_Round', cx + sx * 1.9, cy + sy * 1.9, face, 1.2)
        add('mesh', 'Sandbag_Round', cx - sx * 1.9, cy - sy * 1.9, face + 180, 1.2)
    add('mesh', 'Dirt_Revetment', t['x'] - fx * 4 + sx * 6, t['y'] - fy * 4 + sy * 6, face + 90, 2.8)
    add('mesh', 'Dirt_Revetment', t['x'] - fx * 4 - sx * 6, t['y'] - fy * 4 - sy * 6, face + 270, 2.8)
    add('mesh', 'Corrugated_Wall', t['x'] - fx * 7, t['y'] - fy * 7, face + 90, 1.8)
    add('mesh', 'Ammo_Crates', t['x'] - fx * 2, t['y'] - fy * 2 + 2, face, 0.9)

    # ground heights from the terrain: z = centre height, z_min = lowest ground under the footprint (prefabs sit on it
    # and their bottom extenders hide the gaps on the high side)
    import numpy as np
    from scipy import ndimage
    h = np.load(os.path.join(TER, 'masks.npz'))['height'].astype(np.float64)
    half, cell = lay['half_m'], lay['cell_m']

    def hs(x, y):
        return float(ndimage.map_coordinates(h, [[(y + half) / cell], [(x + half) / cell]], order=1, mode='nearest')[0])

    for p in plan:
        p['z'] = round(hs(p['x'], p['y']), 3)
        rr = p['r'] * 0.6
        ring = [hs(p['x'] + dx * rr, p['y'] + dy * rr) for dx in (-1, -0.5, 0, 0.5, 1) for dy in (-1, -0.5, 0, 0.5, 1)]
        p['z_min'], p['z_max'] = round(min(ring), 3), round(max(ring), 3)
    os.makedirs(OUT, exist_ok=True)
    json.dump(plan, open(os.path.join(OUT, 'structures.json'), 'w'), indent=1)
    print(json.dumps({'placements': len(plan), 'prefabs': sum(1 for p in plan if p['kind'] == 'prefab')}))


if __name__ == '__main__':
    main()
