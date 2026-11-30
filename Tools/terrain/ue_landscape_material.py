"""Builds M_ForestLandscape: an 8-layer height-blended landscape material from the Megascans surfaces (run in the editor).

Layer names match Tools/terrain/forest_terrain.py and ue_build_landscape.LAYERS. Each layer samples the surface's
BaseColor (B), Normal (N), ORM (AO/Roughness/Metallic) and Height (H) textures at a real-world tiling in metres,
packs them into MaterialAttributes and one LandscapeLayerBlend blends the attributes with LB_HeightBlend. Samplers use
the shared wrap sampler so 32 samples do not hit the 16-sampler limit; each landscape component only compiles the
layers painted in it.

    import sys; sys.path.append('<LyraForest>/Tools/terrain'); import ue_landscape_material as m; m.build(); m.make_instance()
"""
import unreal

MEL = unreal.MaterialEditingLibrary
MAT_PATH = '/ForestOps/Environment/Landscape'
MAT_NAME = 'M_ForestLandscape'
SURF = '/Game/Fab/Megascans/Surfaces'

# layer: (surface folder, code, tiling metres, base colour tint, desaturation 0..1 applied before the tint)
# Dirt: the Forest_Path scan is a reddish clay (mean sRGB 168,108,101) that reads pink on a sunlit road -> mostly
# desaturate it and tint it to a packed forest-soil brown.
LAYERS = {
    'LeafLitter':   ('Forest_Floor_vmhkbiqg', 'vmhkbiqg', 2.6, (1.0, 1.0, 1.0), 0.0),
    'NeedleLitter': ('Forest_Floor_Needles_sfjmafua', 'sfjmafua', 2.4, (1.0, 1.0, 1.0), 0.0),
    'Moss':         ('Mossy_Forest_Floor_vfylbge', 'vfylbge', 2.8, (0.95, 1.0, 0.95), 0.0),
    'Grass':        ('Wild_Grass_sfknaeoa', 'sfknaeoa', 2.0, (1.0, 1.0, 1.0), 0.0),
    'Mud':          ('Soil_Mud_peDhI20', 'peDhI20', 2.5, (1.0, 1.0, 1.0), 0.0),
    'Dirt':         ('Forest_Path_vl4lccvn', 'vl4lccvn', 3.0, (0.78, 0.62, 0.45), 0.8),
    'Rock':         ('Mossy_Rock_Cliff_vmbibbgg', 'vmbibbgg', 6.0, (1.0, 1.0, 1.0), 0.0),
    'Gravel':       ('Pebble_Ground_uk1medslw', 'uk1medslw', 1.6, (1.0, 1.0, 1.0), 0.0),
}


def _tex(folder, code, suffix):
    return unreal.load_asset(f'{SURF}/{folder}/High/{code}_tier_1/Textures/T_{code}_4K_{suffix}')


def _sample(mat, tex, uv, x, y, sampler_type, name):
    s = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameter2D, x, y)
    s.set_editor_property('parameter_name', name)
    s.set_editor_property('texture', tex)
    s.set_editor_property('sampler_type', sampler_type)
    s.set_editor_property('sampler_source', unreal.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS)
    s.set_editor_property('group', name.split('_')[0])
    MEL.connect_material_expressions(uv, '', s, 'UVs')
    return s


def build():
    at = unreal.AssetToolsHelpers.get_asset_tools()
    full = f'{MAT_PATH}/{MAT_NAME}'
    if unreal.EditorAssetLibrary.does_asset_exist(full):
        # rebuild in place: the landscape keeps referencing the same asset
        mat = unreal.load_asset(full)
        MEL.delete_all_material_expressions(mat)
    else:
        mat = at.create_asset(MAT_NAME, MAT_PATH, unreal.Material, unreal.MaterialFactoryNew())
    mat.set_editor_property('use_material_attributes', True)

    world = MEL.create_material_expression(mat, unreal.MaterialExpressionWorldPosition, -2400, 0)
    world_xy = MEL.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -2200, 0)
    world_xy.set_editor_property('r', True)
    world_xy.set_editor_property('g', True)
    MEL.connect_material_expressions(world, '', world_xy, '')

    blend = MEL.create_material_expression(mat, unreal.MaterialExpressionLandscapeLayerBlend, 600, 0)
    layers = []
    y = -1600
    for name, (folder, code, tiling, tint, desat) in LAYERS.items():
        uvscale = MEL.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -2200, y + 120)
        uvscale.set_editor_property('parameter_name', f'{name}_TilingMeters')
        uvscale.set_editor_property('default_value', tiling)
        uvscale.set_editor_property('group', name)
        cm = MEL.create_material_expression(mat, unreal.MaterialExpressionMultiply, -2000, y + 120)
        cm.set_editor_property('const_b', 100.0)
        MEL.connect_material_expressions(uvscale, '', cm, 'A')
        uv = MEL.create_material_expression(mat, unreal.MaterialExpressionDivide, -1800, y)
        MEL.connect_material_expressions(world_xy, '', uv, 'A')
        MEL.connect_material_expressions(cm, '', uv, 'B')

        b = _sample(mat, _tex(folder, code, 'B'), uv, -1500, y, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, f'{name}_BaseColor')
        n = _sample(mat, _tex(folder, code, 'N'), uv, -1500, y + 220, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, f'{name}_Normal')
        # Megascans import settings: ORM = TC_Masks, H = TC_Alpha (BC4) -> matching sampler types
        o = _sample(mat, _tex(folder, code, 'ORM'), uv, -1500, y + 440, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, f'{name}_ORM')
        h = _sample(mat, _tex(folder, code, 'H'), uv, -1500, y + 660, unreal.MaterialSamplerType.SAMPLERTYPE_ALPHA, f'{name}_Height')

        tint_p = MEL.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -1250, y - 80)
        tint_p.set_editor_property('parameter_name', f'{name}_Tint')
        tint_p.set_editor_property('default_value', unreal.LinearColor(tint[0], tint[1], tint[2], 1.0))
        tint_p.set_editor_property('group', name)
        col = MEL.create_material_expression(mat, unreal.MaterialExpressionMultiply, -1000, y)
        if desat > 0:
            ds_p = MEL.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -1450, y - 160)
            ds_p.set_editor_property('parameter_name', f'{name}_Desaturation')
            ds_p.set_editor_property('default_value', desat)
            ds_p.set_editor_property('group', name)
            ds = MEL.create_material_expression(mat, unreal.MaterialExpressionDesaturation, -1200, y - 40)
            MEL.connect_material_expressions(b, 'RGB', ds, '')
            MEL.connect_material_expressions(ds_p, '', ds, 'Fraction')
            # desaturated luminance is brighter than the clay's red channel average -> tint carries the colour
            MEL.connect_material_expressions(ds, '', col, 'A')
        else:
            MEL.connect_material_expressions(b, 'RGB', col, 'A')
        MEL.connect_material_expressions(tint_p, '', col, 'B')

        attrs = MEL.create_material_expression(mat, unreal.MaterialExpressionMakeMaterialAttributes, -700, y)
        MEL.connect_material_expressions(col, '', attrs, 'BaseColor')
        MEL.connect_material_expressions(n, 'RGB', attrs, 'Normal')
        MEL.connect_material_expressions(o, 'G', attrs, 'Roughness')
        MEL.connect_material_expressions(o, 'R', attrs, 'AmbientOcclusion')
        MEL.connect_material_expressions(o, 'B', attrs, 'Metallic')

        layer = unreal.LayerBlendInput()
        layer.set_editor_property('layer_name', name)
        layer.set_editor_property('blend_type', unreal.LandscapeLayerBlendType.LB_HEIGHT_BLEND)
        layer.set_editor_property('preview_weight', 1.0 if name == 'LeafLitter' else 0.0)
        layers.append((layer, attrs, h))
        y += 900

    blend.set_editor_property('layers', [l for l, _, _ in layers])
    for i, (layer, attrs, h) in enumerate(layers):
        MEL.connect_material_expressions(attrs, '', blend, f'Layer {layer.get_editor_property("layer_name")}')
        MEL.connect_material_expressions(h, 'R', blend, f'Height {layer.get_editor_property("layer_name")}')
    MEL.connect_material_property(blend, '', unreal.MaterialProperty.MP_MATERIAL_ATTRIBUTES)
    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat, False)
    return mat


# Look tuning on top of the scans, measured against captures from the same camera (2026-11-28): under the midday
# sun the Forest_Floor litter averaged to a pale sand at 30+ m and the beech leaves to a copper / clay red once
# darkened, so the instance darkens both litters and pulls their red down; Dirt keeps 92 % desaturation.
INSTANCE = 'MI_ForestLandscape'
INSTANCE_TINTS = {
    'LeafLitter_Tint': (0.44, 0.43, 0.40),
    'NeedleLitter_Tint': (0.54, 0.52, 0.47),
    'Dirt_Tint': (0.58, 0.48, 0.38),
}
INSTANCE_SCALARS = {'Dirt_Desaturation': 0.92}


def make_instance(assign=True):
    """Creates / updates MI_ForestLandscape (parameter overrides only: no shader compile) and assigns it to the
    level's landscape. Save the level afterwards."""
    full = f'{MAT_PATH}/{INSTANCE}'
    if unreal.EditorAssetLibrary.does_asset_exist(full):
        mi = unreal.load_asset(full)
    else:
        mi = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            INSTANCE, MAT_PATH, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(mi, unreal.load_asset(f'{MAT_PATH}/{MAT_NAME}'))
    for name, (r, g, b) in INSTANCE_TINTS.items():
        MEL.set_material_instance_vector_parameter_value(mi, name, unreal.LinearColor(r, g, b, 1.0))
    for name, value in INSTANCE_SCALARS.items():
        MEL.set_material_instance_scalar_parameter_value(mi, name, value)
    MEL.update_material_instance(mi)
    unreal.EditorAssetLibrary.save_loaded_asset(mi, False)
    if assign:
        for actor in unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors():
            if isinstance(actor, unreal.Landscape):
                actor.set_editor_property('landscape_material', mi)
    return mi
