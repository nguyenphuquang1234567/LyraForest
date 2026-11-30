"""Places the Hollow Pines buildings and fortifications from Tools/forest/out/structures.json (run in the editor).

prefab -> the cabins captured from the Modular Rural Cabins showcase map (Tools/fab/cabin_prefabs.json: Blueprint wall /
          roof / porch pieces and static meshes with transforms relative to the cabin centre), set on the highest ground
          under the footprint (the pack's bottom extenders skirt the downhill side)
mesh   -> one entry of MESHES: a scanned mesh, optionally stacked (sandbag walls 3 rows, log walls 3 rows) for
          waist-high TPS cover; the scanned Megascans pieces get convex-hull collision first (they import without any)
Everything is tagged "ForestStructure" and filed under Structures/<site>; re-running replaces the previous placement.

    import sys; sys.path.append('<LyraForest>/Tools/forest'); import ue_structures as us; us.build()
"""
import json
import math
import os

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
MS = '/Game/Fab/Megascans/3D/'
RC = '/Game/Modular_Rural_Cabin/Meshes/'
# name: (mesh path or None to look up by asset name in the cabins pack, rows stacked, row height m, hulls)
MESHES = {
    'Sandbag_Wall':    (MS + 'Military_Trenches_Barrier_Sandbag_Canvas_01_yd0laif/High/SM_yd0laif_tier_1/StaticMeshes/SM_yd0laif_tier_1', 3, 0.40, 3),
    'Sandbag_Round':   (MS + 'Military_Trenches_Barrier_Sandbag_Canvas_Round_yd0hfdp/High/SM_yd0hfdp_tier_1/StaticMeshes/SM_yd0hfdp_tier_1', 2, 0.54, 3),
    'Sandbag_Stack':   (MS + 'Military_Trenches_Equipment_Sandbag_Canvas_Stack_ydztabv/High/SM_ydztabv_tier_1/StaticMeshes/SM_ydztabv_tier_1', 1, 0.0, 2),
    'Sandbag_Pile':    (MS + 'Military_Trenches_Pile_Sandbag_Canvas_01_yd0tae2/High/SM_yd0tae2_tier_1/StaticMeshes/SM_yd0tae2_tier_1', 1, 0.0, 2),
    'Dirt_Revetment':  (MS + 'Military_Trenches_Wall_Dirt_Corner_03_ydymfjv/High/SM_ydymfjv_tier_1/StaticMeshes/SM_ydymfjv_tier_1', 1, 0.0, 4),
    'Corrugated_Wall': (MS + 'Military_Trenches_Wall_Metal_Corrugated_16_ydxkeid/High/SM_ydxkeid_tier_1/StaticMeshes/SM_ydxkeid_tier_1', 1, 0.0, 2),
    'LogWall_Stack':   (MS + 'Industrial_Sawmill_Log_Wall_Wood_Weathered_02_yblvcfz/High/SM_yblvcfz_tier_1/StaticMeshes/SM_yblvcfz_tier_1', 3, 0.40, 2),
    'Log_Chunks':      (MS + 'Industrial_Sawmill_Log_Chunks_Wood_Weathered_yc2jdjb/High/SM_yc2jdjb_tier_1/StaticMeshes/SM_yc2jdjb_tier_1', 1, 0.0, 2),
    'Ammo_Crates':     (MS + 'Military_Wooden_Box_ud4nfhofa/High/SM_ud4nfhofa_tier_1/StaticMeshes/SM_ud4nfhofa_tier_1', 1, 0.0, 1),
    'Log_Pile_1': (None, 1, 0.0, 0), 'Log_Pile_2': (None, 1, 0.0, 0), 'Log_Pile_3': (None, 1, 0.0, 0),
    'Fence_Old_1': (None, 1, 0.0, 0),
}
CABIN_NAMES = {'Fence_Old_1': 'Fence_Old_1_2m'}


def _site_of(p, sites):
    best = min(sites.items(), key=lambda kv: math.hypot(kv[1]['x'] - p['x'], kv[1]['y'] - p['y']))
    return best[0]


def _mesh(name):
    path = MESHES[name][0]
    if path:
        return unreal.load_asset(path)
    asset_name = CABIN_NAMES.get(name, name)
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    for a in ar.get_assets_by_path(RC, True):
        if str(a.asset_name) == asset_name and str(a.asset_class_path.asset_name) == 'StaticMesh':
            return unreal.load_asset(str(a.package_name))
    return None


def ensure_collision():
    import ue_tree_collision as tc
    done = []
    smes = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    for name, (path, rows, rh, hulls) in MESHES.items():
        if not path or not hulls:
            continue
        sm = unreal.load_asset(path)
        # (StaticMeshEditorSubsystem.get_simple_collision_count ignores convex hulls -> ask GeometryScript)
        if sm and unreal.GeometryScript_Collision.get_simple_collision_shape_count(unreal.GeometryScript_Collision.get_simple_collision_from_static_mesh(sm)) == 0:
            r = tc.prop_collision(path, hulls=hulls)
            done.append((name, r['shapes']))
    return done


def _spawn_mesh(eas, sm, loc, rot, folder):
    a = eas.spawn_actor_from_object(sm, loc, rot)
    a.tags = [unreal.Name('ForestStructure')]
    a.set_folder_path(folder)
    return a


def build(plan_path=None, layout_path=None):
    plan = json.load(open(plan_path or os.path.join(HERE, 'out', 'structures.json')))
    lay = json.load(open(layout_path or os.path.join(HERE, '..', 'terrain', 'out', 'layout.json')))
    prefabs = json.load(open(os.path.join(HERE, '..', 'fab', 'cabin_prefabs.json')))
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for a in eas.get_all_level_actors():
        if 'ForestStructure' in [str(t) for t in a.tags]:
            eas.destroy_actor(a)
    counts = {}
    missing = set()
    for p in plan:
        folder = 'Structures/' + _site_of(p, lay['sites'])
        yaw = p['yaw']
        cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        if p['kind'] == 'prefab':
            z0 = p['z_max'] * 100.0 + 3.0
            for it in prefabs[p['name']]['items']:
                x = p['x'] * 100.0 + it['x'] * cy - it['y'] * sy
                y = p['y'] * 100.0 + it['x'] * sy + it['y'] * cy
                loc = unreal.Vector(x, y, z0 + it['z'])
                rot = unreal.Rotator(roll=it['roll'], pitch=it['pitch'], yaw=it['yaw'] + yaw)
                if it['mesh']:
                    sm = unreal.load_asset(it['mesh'])
                    a = _spawn_mesh(eas, sm, loc, rot, folder) if sm else None
                else:
                    cls = unreal.load_class(None, it['cls'])
                    a = eas.spawn_actor_from_class(cls, loc, rot) if cls else None
                    if a:
                        a.tags = [unreal.Name('ForestStructure')]
                        a.set_folder_path(folder)
                if a:
                    a.set_actor_scale3d(unreal.Vector(it['sx'], it['sy'], it['sz']))
                else:
                    missing.add(it['mesh'] or it['cls'])
            counts[p['name']] = counts.get(p['name'], 0) + 1
            continue
        sm = _mesh(p['name'])
        if sm is None:
            missing.add(p['name'])
            continue
        rows, rh = MESHES[p['name']][1], MESHES[p['name']][2]
        base = p['z'] * 100.0 - 4.0
        if p['name'] == 'Ammo_Crates':
            offs = [(0, 0, 0), (35, 0, 0), (0, 28, 0), (17, 14, 24)]
        else:
            offs = [(0, 0, r * rh * 100.0) for r in range(rows)]
        for k, (ox, oy, oz) in enumerate(offs):
            # rows keep one heading: turning every other row 180 deg made the curved sandbag barriers cross and the
            # log walls (one-piece fence scans) look broken (third play-test). Run Tools/forest/ue_fortify_align.py
            # afterwards: it stacks rows along the ground normal and grounds every piece.
            jit = (k % 2) * 8.0
            x = p['x'] * 100.0 + (ox + jit) * cy - oy * sy
            y = p['y'] * 100.0 + (ox + jit) * sy + oy * cy
            _spawn_mesh(eas, sm, unreal.Vector(x, y, base + oz), unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw), folder)
        counts[p['name']] = counts.get(p['name'], 0) + 1
    return {'placed': counts, 'missing': sorted(missing)}
