"""Trunk-only simple collision for scanned tree meshes (run in the editor through the Unreal MCP python tool).

The Megascans tree meshes ship without simple collision, and Lyra's weapon traces are complex traces, so with the
default flags every leaf card would stop bullets and the 477k-triangle LOD0 would be cooked as complex collision.
For each tree we take the bark ("Trunk" material) triangles of a mid LOD, cut them at the crown base, fit a few convex
hulls and make them the only collision (Use Simple As Complex): bullets, pawns, cameras and AI sight hit the trunk,
not the foliage.

    import sys; sys.path.append('<LyraForest>/Tools/forest'); import ue_tree_collision as tc
    tc.trunk_collision('/Game/EuropeanBeech/Geometry/SimpleWind/SM_EuropeanBeech_Forest_03')
"""
import unreal

GS_ASSET = unreal.GeometryScript_AssetUtils
GS_SEL = unreal.GeometryScript_MeshSelection
GS_DEC = unreal.GeometryScript_MeshDecomposition
GS_BOOL = unreal.GeometryScript_MeshBooleans
GS_COLL = unreal.GeometryScript_Collision
GS_Q = unreal.GeometryScript_MeshQueries


def _bbox(dm):
    b = GS_Q.get_mesh_bounding_box(dm)
    return [round(v / 100.0, 2) for v in (b.min.x, b.min.y, b.min.z, b.max.x, b.max.y, b.max.z)]


def _slab_extent(trunk, z0, z1):
    """Horizontal size (m) of the bark triangles between z0 and z1 (cm), or 0 if none."""
    box = unreal.Box(unreal.Vector(-5000, -5000, z0), unreal.Vector(5000, 5000, z1))
    trunk, sel = GS_SEL.select_mesh_elements_in_box(trunk, box, unreal.GeometryScriptMeshSelectionType.TRIANGLES, False, 1)
    slab = unreal.DynamicMesh()
    GS_DEC.copy_mesh_selection_to_mesh(trunk, slab, sel)
    if GS_Q.get_num_triangle_i_ds(slab) == 0:
        return 0.0
    b = GS_Q.get_mesh_bounding_box(slab)
    return max(b.max.x - b.min.x, b.max.y - b.min.y) / 100.0


def trunk_collision(mesh_path, trunk_slots=('Trunk', 'Tileable'), min_cut_m=3.0, max_cut_m=14.0, branch_growth_m=1.2,
                    lod=4, lod_type="SOURCE_MODEL", hulls=4, core_radius_m=None, apply=True, save=True):
    """Cuts the bark at the first height where a 1 m slab is branch_growth_m wider than the trunk at 2-3 m.

    core_radius_m keeps only bark within that distance of the mesh's vertical axis (bushy young trees whose branches
    start at the ground would otherwise get a hull around the whole lower crown)."""
    sm = unreal.load_asset(mesh_path)
    slots = [str(s.material_slot_name) for s in sm.get_editor_property('static_materials')]
    ids = [slots.index(s) for s in trunk_slots if s in slots]
    if not ids:
        return {'mesh': mesh_path, 'error': 'no trunk slot in %s' % slots}

    dm = unreal.DynamicMesh()
    opts = unreal.GeometryScriptCopyMeshFromAssetOptions()
    opts.set_editor_property('apply_build_settings', True)
    read = unreal.GeometryScriptMeshReadLOD()
    read.set_editor_property('lod_type', getattr(unreal.GeometryScriptLODType, lod_type))
    read.set_editor_property('lod_index', lod)
    dm, outcome = GS_ASSET.copy_mesh_from_static_mesh_v2(sm, dm, opts, read, True)

    trunk = unreal.DynamicMesh()
    for i, mid in enumerate(ids):
        dm, sel = GS_SEL.select_mesh_elements_by_material_id(dm, mid)
        GS_DEC.copy_mesh_selection_to_mesh(dm, trunk, sel, i > 0)

    top = sm.get_bounds().origin.z + sm.get_bounds().box_extent.z
    ref = _slab_extent(trunk, 200.0, 300.0)
    cut_z = min(max_cut_m * 100.0, 0.5 * top)
    profile = []
    h = 300.0
    while h + 100.0 <= cut_z:
        e = _slab_extent(trunk, h, h + 100.0)
        profile.append(round(e, 2))
        if e > ref + branch_growth_m:
            cut_z = h
            break
        h += 100.0
    cut_z = max(min_cut_m * 100.0, cut_z)

    cut = unreal.GeometryScriptMeshPlaneCutOptions()
    cut.set_editor_property('fill_holes', True)
    GS_BOOL.apply_mesh_plane_cut(trunk, unreal.Transform(location=unreal.Vector(0, 0, cut_z)), cut)
    if core_radius_m:
        r = core_radius_m * 100.0
        box = unreal.Box(unreal.Vector(-r, -r, -100.0), unreal.Vector(r, r, cut_z + 1.0))
        trunk, sel = GS_SEL.select_mesh_elements_in_box(trunk, box, unreal.GeometryScriptMeshSelectionType.TRIANGLES, False, 3)
        core = unreal.DynamicMesh()
        GS_DEC.copy_mesh_selection_to_mesh(trunk, core, sel)
        trunk = core

    copts = unreal.GeometryScriptCollisionFromMeshOptions()
    copts.set_editor_property('method', unreal.GeometryScriptCollisionGenerationMethod.CONVEX_HULLS)
    copts.set_editor_property('max_convex_hulls_per_mesh', hulls)
    copts.set_editor_property('convex_hull_target_face_count', 20)
    copts.set_editor_property('max_shape_count', hulls)
    copts.set_editor_property('emit_transaction', False)
    coll = GS_COLL.generate_collision_from_mesh(trunk, copts)
    n = GS_COLL.get_simple_collision_shape_count(coll)
    res = {'mesh': mesh_path.split('/')[-1], 'top_m': round(top / 100, 1), 'ref_m': round(ref, 2), 'profile': profile,
           'cut_m': round(cut_z / 100, 1), 'trunk_bbox_m': _bbox(trunk), 'shapes': n, 'tris': GS_Q.get_num_triangle_i_ds(trunk)}
    if apply and n:
        sopts = unreal.GeometryScriptSetSimpleCollisionOptions()
        sopts.set_editor_property('emit_transaction', False)
        GS_COLL.set_simple_collision_of_static_mesh(coll, sm, sopts)
        bs = sm.get_editor_property('body_setup')
        bs.set_editor_property('collision_trace_flag', unreal.CollisionTraceFlag.CTF_USE_SIMPLE_AS_COMPLEX)
        res['convex'] = len(bs.get_editor_property('agg_geom').get_editor_property('convex_elems'))
        if save:
            unreal.EditorAssetLibrary.save_loaded_asset(sm, False)
    return res


def prop_collision(mesh_path, hulls=6, lod=0, target_tris=60000, apply=True, save=True):
    """Multi-hull convex collision for scanned props used as cover (fallen trees, roots, rocks): one hull around a
    6 m fallen tree with branches would block shots well above the trunk. The mesh is simplified to target_tris
    first so the decomposition stays fast. Keeps complex traces on the hulls too (Use Simple As Complex)."""
    sm = unreal.load_asset(mesh_path)
    dm = unreal.DynamicMesh()
    opts = unreal.GeometryScriptCopyMeshFromAssetOptions()
    opts.set_editor_property('apply_build_settings', True)
    read = unreal.GeometryScriptMeshReadLOD()
    read.set_editor_property('lod_type', unreal.GeometryScriptLODType.SOURCE_MODEL)
    read.set_editor_property('lod_index', lod)
    dm, outcome = GS_ASSET.copy_mesh_from_static_mesh_v2(sm, dm, opts, read, True)
    tris0 = GS_Q.get_num_triangle_i_ds(dm)
    if tris0 > target_tris:
        sopt = unreal.GeometryScriptSimplifyMeshOptions()
        unreal.GeometryScript_MeshSimplification.apply_simplify_to_triangle_count(dm, target_tris, sopt)
    copts = unreal.GeometryScriptCollisionFromMeshOptions()
    copts.set_editor_property('method', unreal.GeometryScriptCollisionGenerationMethod.CONVEX_HULLS)
    copts.set_editor_property('max_convex_hulls_per_mesh', hulls)
    copts.set_editor_property('convex_hull_target_face_count', 24)
    copts.set_editor_property('max_shape_count', hulls)
    copts.set_editor_property('emit_transaction', False)
    coll = GS_COLL.generate_collision_from_mesh(dm, copts)
    n = GS_COLL.get_simple_collision_shape_count(coll)
    res = {'mesh': mesh_path.split('/')[-1], 'tris': tris0, 'shapes': n}
    if apply and n:
        sopts = unreal.GeometryScriptSetSimpleCollisionOptions()
        sopts.set_editor_property('emit_transaction', False)
        GS_COLL.set_simple_collision_of_static_mesh(coll, sm, sopts)
        sm.get_editor_property('body_setup').set_editor_property('collision_trace_flag', unreal.CollisionTraceFlag.CTF_USE_SIMPLE_AS_COMPLEX)
        if save:
            unreal.EditorAssetLibrary.save_loaded_asset(sm, False)
    return res
