"""Bot lane waypoints for UForestBotSquadComponent (run in the editor): TargetPoints every ~SPACING_M along the logging
road (lane C) and the two flank trails (NE, SW) from Tools/terrain/out/layout.json, ordered from the blue spawn to the
red spawn, tagged ["ForestLane", <lane>, <index>], 0.5 m above the ground, in outliner folder Gameplay/Lanes/<lane>.
Replaces existing lane points.
"""
import json
import math
import os

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
SPACING_M = 20.0
LANES = {'C': 'road', 'NE': 'trail_ne', 'SW': 'trail_sw'}


def _resample(pts, step):
    out = [pts[0]]
    acc = 0.0
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        seg = math.hypot(x1 - x0, y1 - y0)
        d = step - acc
        while d <= seg:
            out.append((x0 + (x1 - x0) * d / seg, y0 + (y1 - y0) * d / seg))
            d += step
        acc = (acc + seg) % step
    if math.hypot(out[-1][0] - pts[-1][0], out[-1][1] - pts[-1][1]) > step * 0.4:
        out.append(pts[-1])
    else:
        out[-1] = pts[-1]
    return out


def place(terrain_dir=None):
    lay = json.load(open(os.path.join(terrain_dir or os.path.join(HERE, 'out'), 'layout.json')))
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    for a in eas.get_all_level_actors():
        if 'ForestLane' in [str(t) for t in a.tags]:
            eas.destroy_actor(a)
    counts = {}
    for lane, key in LANES.items():
        pts = lay['road'] if key == 'road' else lay['trails'][key]
        for i, (x, y) in enumerate(_resample([tuple(p) for p in pts], SPACING_M)):
            hit = unreal.SystemLibrary.line_trace_single(world, unreal.Vector(x * 100, y * 100, 8000), unreal.Vector(x * 100, y * 100, -3000),
                                                         unreal.TraceTypeQuery.ECC_VISIBILITY, False, [], unreal.DrawDebugTrace.NONE, True)
            z = (hit.to_tuple()[4].z if hit else 0.0) + 50.0
            tp = eas.spawn_actor_from_class(unreal.TargetPoint, unreal.Vector(x * 100, y * 100, z))
            tp.set_actor_label('Lane_%s_%02d' % (lane, i))
            tp.tags = [unreal.Name('ForestLane'), unreal.Name(lane), unreal.Name(str(i))]
            tp.set_folder_path('Gameplay/Lanes/%s' % lane)
            counts[lane] = i + 1
    return counts


# Roam areas for UForestBotSquadComponent: where a bot goes once it has walked its lane to the end (the enemy spawn).
# Sites and bridges from layout.json, the middle of each link trail, and 1/3 and 2/3 along each lane; nothing within
# ROAM_SPAWN_CLEAR_M of a spawn, so bots do not camp the spawns.
ROAM_SITES = ('cabins', 'sawmill', 'outpost_ne', 'trenches_sw')
ROAM_BRIDGES = ('road_1', 'trail_ne_1', 'trail_sw_1', 'link_hollow_swamp_1')
ROAM_LINKS = ('link_ridge_bridge', 'link_hollow_swamp', 'link_cabins_north', 'link_sawmill_south')
ROAM_SPAWN_CLEAR_M = 45.0
ROAM_MERGE_M = 20.0          # points closer than this to an earlier one are dropped (one area, one point)


def _along(pts, f):
    """Point at fraction f of a polyline's length."""
    segs = [math.hypot(x1 - x0, y1 - y0) for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:])]
    goal = sum(segs) * f
    for ((x0, y0), (x1, y1)), s in zip(zip(pts[:-1], pts[1:]), segs):
        if goal <= s and s > 0:
            return (x0 + (x1 - x0) * goal / s, y0 + (y1 - y0) * goal / s)
        goal -= s
    return tuple(pts[-1])


def roam_points(lay):
    pts = {}
    for name in ROAM_SITES:
        pts[name] = (lay['sites'][name]['x'], lay['sites'][name]['y'])
    for name in ROAM_BRIDGES:
        pts['bridge_' + name] = (lay['bridges'][name]['x'], lay['bridges'][name]['y'])
    for name in ROAM_LINKS:
        pts[name] = _along([tuple(p[:2]) for p in lay['trails'][name]], 0.5)
    for lane, key in LANES.items():
        line = [tuple(p[:2]) for p in (lay['road'] if key == 'road' else lay['trails'][key])]
        for f in (1.0 / 3.0, 2.0 / 3.0):
            pts['lane_%s_%d' % (lane, round(f * 3))] = _along(line, f)
    spawns = [(lay['sites'][s]['x'], lay['sites'][s]['y']) for s in ('spawn_blue', 'spawn_red')]
    kept = {}
    for k, v in pts.items():
        if min(math.hypot(v[0] - sx, v[1] - sy) for sx, sy in spawns) < ROAM_SPAWN_CLEAR_M:
            continue
        if any(math.hypot(v[0] - u[0], v[1] - u[1]) < ROAM_MERGE_M for u in kept.values()):
            continue
        kept[k] = v
    return kept


def place_roam(terrain_dir=None):
    """TargetPoints tagged ["ForestRoam", <name>], 0.5 m above the ground (Camera trace: ferns ignored), in outliner
    folder Gameplay/Roam. Replaces existing roam points. Save the level afterwards."""
    lay = json.load(open(os.path.join(terrain_dir or os.path.join(HERE, 'out'), 'layout.json')))
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    for a in eas.get_all_level_actors():
        if 'ForestRoam' in [str(t) for t in a.tags]:
            eas.destroy_actor(a)
    placed = {}
    for name, (x, y) in roam_points(lay).items():
        hit = unreal.SystemLibrary.line_trace_single(world, unreal.Vector(x * 100, y * 100, 8000), unreal.Vector(x * 100, y * 100, -3000),
                                                     unreal.TraceTypeQuery.ECC_CAMERA, False, [], unreal.DrawDebugTrace.NONE, True)
        z = (hit.to_tuple()[4].z if hit else 0.0) + 50.0
        tp = eas.spawn_actor_from_class(unreal.TargetPoint, unreal.Vector(x * 100, y * 100, z))
        tp.set_actor_label('Roam_' + name)
        tp.tags = [unreal.Name('ForestRoam'), unreal.Name(name)]
        tp.set_folder_path('Gameplay/Roam')
        placed[name] = [round(x, 1), round(y, 1), round(z / 100.0, 1)]
    return placed
