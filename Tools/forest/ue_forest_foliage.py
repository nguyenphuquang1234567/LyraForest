"""Turns Tools/forest/out/trees.json (forest_scatter.py) into foliage on the open level (run in the editor).

One FoliageType_InstancedStaticMesh asset per tree mesh in /ForestOps/Environment/Foliage/Trees, set up for a
competitive shooter: no cull distance (sightlines), trunk-only collision blocking everything (BlockAll; the meshes
carry Use-Simple-As-Complex trunk hulls from ue_tree_collision.py), wind (WPO) only within WPO_DISABLE_CM, Nanite.
Existing instances of these types are replaced, so the script can be re-run after re-scattering. Artists can keep
painting/erasing with the Foliage tool afterwards (painting settings: random yaw, the scale range of the scatter).

    import sys; sys.path.append('<LyraForest>/Tools/forest'); import ue_forest_foliage as ff
    ff.prepare_meshes(); ff.build()
"""
import json
import os

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
FT_DIR = '/ForestOps/Environment/Foliage/Trees'
PROPS_DIR = '/ForestOps/Environment/Foliage/Props'
WPO_DISABLE_CM = 3000          # wind animation within 30 m only (measured: 50 m -> 30 m saves ~1 ms GPU)


def prepare_meshes(trees_json=None):
    """Nanite + area preservation + trunk-only collision flags on the Project Nature spruces (scanned trees are done
    by ue_tree_collision)."""
    data = json.load(open(trees_json or os.path.join(HERE, 'out', 'trees.json')))
    done = []
    for name, t in data['types'].items():
        if not name.startswith('Spruce'):
            continue
        sm = unreal.load_asset(t['mesh'])
        ns = sm.get_editor_property('nanite_settings')
        changed = False
        if not ns.enabled:
            ns.set_editor_property('enabled', True)
            ns.set_editor_property('shape_preservation', unreal.NaniteShapePreservation.PRESERVE_AREA)
            sm.set_editor_property('nanite_settings', ns)
            changed = True
        bs = sm.get_editor_property('body_setup')
        if bs.get_editor_property('collision_trace_flag') != unreal.CollisionTraceFlag.CTF_USE_SIMPLE_AS_COMPLEX:
            bs.set_editor_property('collision_trace_flag', unreal.CollisionTraceFlag.CTF_USE_SIMPLE_AS_COMPLEX)
            changed = True
        if changed:
            unreal.EditorAssetLibrary.save_loaded_asset(sm, False)
            done.append(name)
    return done


def ensure_type(name, mesh_path, scale_range=(0.9, 1.1), collision=True, ft_dir=FT_DIR, wind=True):
    path = '%s/FT_%s' % (ft_dir, name)
    ft = unreal.load_asset(path) if unreal.EditorAssetLibrary.does_asset_exist(path) else None
    if ft is None:
        at = unreal.AssetToolsHelpers.get_asset_tools()
        ft = at.create_asset('FT_' + name, ft_dir, unreal.FoliageType_InstancedStaticMesh, None)
    ft.set_editor_property('mesh', unreal.load_asset(mesh_path))
    ft.set_editor_property('cull_distance', unreal.Int32Interval(0, 0))
    ft.set_editor_property('evaluate_world_position_offset', wind)
    ft.set_editor_property('world_position_offset_disable_distance', WPO_DISABLE_CM)
    ft.set_editor_property('cast_shadow', True)
    ft.set_editor_property('cast_dynamic_shadow', True)
    # wind must not invalidate virtual shadow map pages every frame: measured 25 ms -> 0.7 ms ShadowDepths
    ft.set_editor_property('shadow_cache_invalidation_behavior', unreal.ShadowCacheInvalidationBehavior.RIGID)
    ft.set_editor_property('random_yaw', True)
    ft.set_editor_property('random_pitch_angle', 2.0)
    ft.set_editor_property('align_to_normal', False)
    ft.set_editor_property('scaling', unreal.FoliageScaling.UNIFORM)
    ft.set_editor_property('scale_x', unreal.FloatInterval(scale_range[0], scale_range[1]))
    ft.set_editor_property('ground_slope_angle', unreal.FloatInterval(0.0, 38.0))
    ft.set_editor_property('z_offset', unreal.FloatInterval(-30.0, -10.0))
    body = ft.get_editor_property('body_instance')
    body.set_editor_property('collision_profile_name', 'BlockAll' if collision else 'NoCollision')
    ft.set_editor_property('body_instance', body)
    unreal.EditorAssetLibrary.save_loaded_asset(ft, False)
    return ft


def build(trees_json=None, only=None, ft_dir=FT_DIR):
    """trees.json -> Foliage/Trees; props.json (types carry 'kind') -> pass ft_dir=PROPS_DIR: no wind, BlockAll."""
    data = json.load(open(trees_json or os.path.join(HERE, 'out', 'trees.json')))
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    report = {}
    for name, rows in data['instances'].items():
        if only and name not in only:
            continue
        t = data['types'][name]
        if not unreal.EditorAssetLibrary.does_asset_exist(t['mesh']):
            report[name] = 'missing mesh ' + t['mesh']
            continue
        scales = [r[6] for r in rows] or [1.0]
        ft = ensure_type(name, t['mesh'], (round(min(scales), 2), round(max(scales), 2)), ft_dir=ft_dir, wind='kind' not in t)
        unreal.InstancedFoliageActor.remove_all_instances(world, ft)
        xf = [unreal.Transform(location=unreal.Vector(r[0], r[1], r[2]),
                               rotation=unreal.Rotator(roll=r[5], pitch=r[4], yaw=r[3]),
                               scale=unreal.Vector(r[6], r[6], r[6])) for r in rows]
        if xf:
            unreal.InstancedFoliageActor.add_instances(world, ft, xf)
        report[name] = len(xf)
    return report


def check_ground(trees_json=None, n=40):
    """Line-traces the landscape under a sample of instances: returns (instance z - ground z) in cm."""
    import random
    data = json.load(open(trees_json or os.path.join(HERE, 'out', 'trees.json')))
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    rows = [r for v in data['instances'].values() for r in v]
    random.seed(7)
    out = []
    for r in random.sample(rows, min(n, len(rows))):
        hit = unreal.SystemLibrary.line_trace_single(world, unreal.Vector(r[0], r[1], 10000), unreal.Vector(r[0], r[1], -10000),
                                                    unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [], unreal.DrawDebugTrace.NONE, True)
        if hit:
            out.append(round(r[2] - hit.to_tuple()[4].z, 1))
    return out
