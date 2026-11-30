"""Puts the Hollow Pines stream water in the open level (run in the editor after stream_water.py).

Imports Tools/terrain/out/stream_water.obj -> /ForestOps/Environment/Water/SM_StreamWater and the ripple normal map,
builds M_StreamWater (Single Layer Water: clear forest-stream water with a slight tannin tint, two ripple normals
panning downstream along the ribbon's U axis) and places one StaticMeshActor "Stream_Water" at the origin (the mesh is
in world coordinates). The stream is ankle-deep and players wade along the bed: the water collides with nothing but the
ForestWater trace channel (profile ForestWaterSurface, Config/DefaultEngine.ini), which footsteps probe to play the
wading sounds (ULyraContextEffectComponent, LyraForestWading). wading_collision() applies it to the placed pieces.

    import sys; sys.path.append('<LyraForest>/Tools/terrain'); import ue_stream_water as sw; sw.build()
"""
import os

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = '/ForestOps/Environment/Water'
MEL = unreal.MaterialEditingLibrary
WATER_PROFILE = 'ForestWaterSurface'


def _import(path, name):
    task = unreal.AssetImportTask()
    task.set_editor_property('filename', path)
    task.set_editor_property('destination_path', DIR)
    task.set_editor_property('destination_name', name)
    task.set_editor_property('replace_existing', True)
    task.set_editor_property('automated', True)
    task.set_editor_property('save', False)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    return unreal.load_asset('%s/%s' % (DIR, name))


def _const3(mat, v, x, y):
    e = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, x, y)
    e.set_editor_property('constant', unreal.LinearColor(v[0], v[1], v[2], 1.0))
    return e


def _const(mat, v, x, y):
    e = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant, x, y)
    e.set_editor_property('r', v)
    return e


def material(normal_tex):
    full = '%s/M_StreamWater' % DIR
    if unreal.EditorAssetLibrary.does_asset_exist(full):
        mat = unreal.load_asset(full)
        MEL.delete_all_material_expressions(mat)
    else:
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset('M_StreamWater', DIR, unreal.Material, unreal.MaterialFactoryNew())
    mat.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_SINGLE_LAYER_WATER)
    mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_OPAQUE)

    tc = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureCoordinate, -1600, 0)
    tc.set_editor_property('u_tiling', 1.0)
    tc.set_editor_property('v_tiling', 1.8)              # ribbon is 7.2 m wide, u is 1 per 4 m
    normals = []
    for i, (speed, scale, y) in enumerate([((0.10, 0.012), 1.0, -200), ((0.055, -0.02), 0.57, 200)]):
        sc = MEL.create_material_expression(mat, unreal.MaterialExpressionMultiply, -1400, y)
        sc.set_editor_property('const_b', scale)
        MEL.connect_material_expressions(tc, '', sc, 'A')
        pan = MEL.create_material_expression(mat, unreal.MaterialExpressionPanner, -1200, y)
        pan.set_editor_property('speed_x', speed[0])
        pan.set_editor_property('speed_y', speed[1])
        MEL.connect_material_expressions(sc, '', pan, 'Coordinate')
        s = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameter2D, -950, y)
        s.set_editor_property('parameter_name', 'Ripples%d' % i)
        s.set_editor_property('texture', normal_tex)
        s.set_editor_property('sampler_type', unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
        MEL.connect_material_expressions(pan, '', s, 'UVs')
        normals.append(s)
    add = MEL.create_material_expression(mat, unreal.MaterialExpressionAdd, -650, 0)
    MEL.connect_material_expressions(normals[0], 'RGB', add, 'A')
    MEL.connect_material_expressions(normals[1], 'RGB', add, 'B')
    flat = MEL.create_material_expression(mat, unreal.MaterialExpressionLinearInterpolate, -450, 0)
    MEL.connect_material_expressions(_const3(mat, (0, 0, 1), -650, 150), '', flat, 'A')
    nrm = MEL.create_material_expression(mat, unreal.MaterialExpressionNormalize, -550, 0)
    MEL.connect_material_expressions(add, '', nrm, '')
    MEL.connect_material_expressions(nrm, '', flat, 'B')
    MEL.connect_material_expressions(_const(mat, 0.55, -650, 260), '', flat, 'Alpha')   # ripple strength
    MEL.connect_material_property(flat, '', unreal.MaterialProperty.MP_NORMAL)
    MEL.connect_material_property(_const3(mat, (0.015, 0.02, 0.016), -450, -250), '', unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(_const(mat, 0.05, -450, -150), '', unreal.MaterialProperty.MP_ROUGHNESS)
    MEL.connect_material_property(_const(mat, 0.5, -450, -80), '', unreal.MaterialProperty.MP_SPECULAR)

    out = MEL.create_material_expression(mat, unreal.MaterialExpressionSingleLayerWaterMaterialOutput, 0, 300)
    # coefficients per centimetre: ~35 cm deep stream stays clear with a faint brown-green (tannin) cast
    MEL.connect_material_expressions(_const3(mat, (0.0008, 0.0010, 0.0008), -300, 250), '', out, 'ScatteringCoefficients')
    MEL.connect_material_expressions(_const3(mat, (0.0045, 0.0028, 0.0052), -300, 350), '', out, 'AbsorptionCoefficients')
    MEL.connect_material_expressions(_const(mat, 0.1, -300, 450), '', out, 'PhaseG')
    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat, False)
    return mat


def disable_nanite(mesh):
    """Nanite does not support the SingleLayerWater shading model: such a mesh falls back to the classic path anyway
    and logs a warning per piece, so build the water as a classic mesh. Returns True if the mesh changed."""
    sme = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    settings = sme.get_nanite_settings(mesh)
    if not settings.enabled:
        return False
    settings.enabled = False
    sme.set_nanite_settings(mesh, settings, True)
    return True


def fix_nanite():
    """Turns Nanite off on the existing water_* pieces (built before disable_nanite was part of build())."""
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    changed = []
    for x in ar.get_assets_by_path(DIR, True):
        if str(x.asset_name).startswith('water_') and str(x.asset_class_path.asset_name) == 'StaticMesh':
            mesh = unreal.load_asset(str(x.package_name))
            if disable_nanite(mesh):
                unreal.EditorAssetLibrary.save_loaded_asset(mesh, False)
                changed.append(mesh.get_name())
    return changed


def build():
    tex = _import(os.path.join(HERE, 'out', 'T_StreamRipples_N.png'), 'T_StreamRipples_N')
    tex.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_NORMALMAP)
    tex.set_editor_property('srgb', False)
    unreal.EditorAssetLibrary.save_loaded_asset(tex, False)
    # the OBJ importer makes one static mesh per OBJ group (water_00..) - one ~40 m piece per actor culls nicely
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    for old in ar.get_assets_by_path(DIR, True):
        if str(old.asset_name).startswith('water_'):
            unreal.EditorAssetLibrary.delete_asset(str(old.package_name))
    _import(os.path.join(HERE, 'out', 'stream_water.obj'), 'SM_StreamWater')
    meshes = [unreal.load_asset(str(x.package_name)) for x in ar.get_assets_by_path(DIR, True)
              if str(x.asset_name).startswith('water_') and str(x.asset_class_path.asset_name) == 'StaticMesh']
    mat = material(tex)
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for a in eas.get_all_level_actors():
        if a.get_actor_label().startswith('Stream_Water'):
            eas.destroy_actor(a)
    lo, hi = [1e9] * 3, [-1e9] * 3
    for mesh in sorted(meshes, key=lambda m: m.get_name()):
        for i in range(len(mesh.get_editor_property('static_materials'))):
            mesh.set_material(i, mat)
        disable_nanite(mesh)
        unreal.EditorAssetLibrary.save_loaded_asset(mesh, False)
        actor = eas.spawn_actor_from_object(mesh, unreal.Vector(0, 0, 0))
        actor.set_actor_label('Stream_Water_' + mesh.get_name().split('_')[-1])
        actor.set_folder_path('Environment/Water')
        smc = actor.get_component_by_class(unreal.StaticMeshComponent)
        smc.set_collision_profile_name(WATER_PROFILE)
        smc.set_editor_property('cast_shadow', False)
        smc.set_editor_property('can_ever_affect_navigation', False)
        smc.set_editor_property('generate_overlap_events', False)
        bb = mesh.get_bounds()
        for k, (o, e) in enumerate(((bb.origin.x, bb.box_extent.x), (bb.origin.y, bb.box_extent.y), (bb.origin.z, bb.box_extent.z))):
            lo[k] = min(lo[k], (o - e) / 100.0)
            hi[k] = max(hi[k], (o + e) / 100.0)
    return {'pieces': len(meshes), 'bounds_m': [round(v, 1) for v in lo + hi]}


def wading_collision():
    """Water surface collision on the placed Stream_Water pieces: query only, the ForestWater trace channel alone (the
    footstep wading probe traces the mesh triangles). Navigation, movement, weapons and sight ignore it. Save the level."""
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    done = []
    for a in eas.get_all_level_actors():
        if not a.get_actor_label().startswith('Stream_Water'):
            continue
        smc = a.get_component_by_class(unreal.StaticMeshComponent)
        smc.set_editor_property('can_ever_affect_navigation', False)
        smc.set_editor_property('generate_overlap_events', False)
        smc.set_collision_profile_name(WATER_PROFILE)
        done.append((a.get_actor_label(), str(smc.get_collision_profile_name()), str(smc.get_collision_enabled())))
    return done
