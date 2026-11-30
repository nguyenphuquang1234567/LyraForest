"""Ground blood that sticks to the surface (run in the editor, never while PIE runs).

REMOVED 2026-11-29 (user: "remove the blood", "delete the whole blood pack from the game"): the decal branch of
GCNL_Character_DamageTaken was deleted, M_ForestBloodDecal and the Vefects "Free Blood VFX" pack were moved out of
Content (to the macOS Trash). Kept as a record only: this script cannot run without the pack.

Play-test: "the blood streak has to stick to the map surface". GCNL_Character_DamageTaken spawned the Vefects
NS_Blood_Splat_Directional_01_Floor_Once at the soldier's feet height (actor - 88 cm) with a flat rotation: a sprite
plane - on a slope one end floats, the other is buried; on roots, rocks and logs it hovers.
Now the stain is a deferred decal: a trace finds whatever is under the point behind the hit soldier (landscape, rock,
log), the decal is projected along the surface normal, so it follows slopes and bumps, and fades out after 40 s.

M_ForestBloodDecal: Vefects' directional splat mask (T_VFX_Splat_Directional_01) cut at a threshold for a crisp edge,
dark red, darker where the pool is thick, wet (roughness 0.12), splat normal map, x DecalLifetimeOpacity (fade).

Second pass (seen in PIE): T_VFX_Splat_Directional_01 covers 1.1 % of its square (thin droplets, the main cluster in a
corner), so on the ground it showed as two red specks. Now T_VFX_Splat_Directional_02 (9.3 %: a blob in one corner and
a spray of droplets running diagonally away from it), clamped so nothing wraps; the cue turns the decal so the spray
runs along the shot (SPRAY_ROLL_DEG) and makes it 1 m across.

    import sys; sys.path.append('<LyraForest>/Tools/fx'); import ue_blood_decal as bd
    bd.make_material()
"""
import unreal

MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
DIR = '/Game/ForestOpsShared/Effects'      # /Game, not the ForestOps plugin: Lyra's /Game damage cue references it and loads
                                          # at editor start-up, before the ForestOps game feature is mounted
MAT = DIR + '/M_ForestBloodDecal'
MASK = '/Game/Vefects/VFX_Free_Blood/VFX/Textures/T_VFX_Splat_Directional_02'
NORMAL = '/Game/Vefects/VFX_Free_Blood/VFX/Textures/T_VFX_Splat_Directional_02_N'
THRESHOLD = 0.25               # mask cut for a crisp edge: saturate((R - THRESHOLD) * 5)
SHARPNESS = 5.0


def _sampler(tex):
    c = tex.get_editor_property('compression_settings')
    srgb = tex.get_editor_property('srgb')
    T, S = unreal.TextureCompressionSettings, unreal.MaterialSamplerType
    if c == T.TC_NORMALMAP:
        return S.SAMPLERTYPE_NORMAL
    if c == T.TC_MASKS:
        return S.SAMPLERTYPE_MASKS
    if c in (T.TC_GRAYSCALE, T.TC_ALPHA):
        return S.SAMPLERTYPE_GRAYSCALE if srgb else S.SAMPLERTYPE_LINEAR_GRAYSCALE
    return S.SAMPLERTYPE_COLOR if srgb else S.SAMPLERTYPE_LINEAR_COLOR


def _tex(mat, path, x, y):
    t = unreal.load_asset(path)
    e = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureSample, x, y)
    e.set_editor_property('texture', t)
    e.set_editor_property('sampler_type', _sampler(t))
    e.set_editor_property('sampler_source', unreal.SamplerSourceMode.SSM_CLAMP_WORLD_GROUP_SETTINGS)   # no wrapped blobs
    return e


def _const(mat, v, x, y):
    e = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant, x, y)
    e.set_editor_property('r', v)
    return e


def make_material():
    if unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world():
        raise RuntimeError('PIE is running')
    if EAL.does_asset_exist(MAT):              # rebuilt in place: GCNL_Character_DamageTaken references it
        mat = unreal.load_asset(MAT)
        MEL.delete_all_material_expressions(mat)
    else:
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(MAT.split('/')[-1], DIR, unreal.Material,
                                                                      unreal.MaterialFactoryNew())
    # blend mode first: a Deferred Decal domain on the default Opaque blend fails to compile (Substrate decals need
    # Translucent = TranslucentGreyTransmittance)
    mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_TRANSLUCENT)
    mat.set_editor_property('material_domain', unreal.MaterialDomain.MD_DEFERRED_DECAL)
    mask = _tex(mat, MASK, -900, 0)
    normal = _tex(mat, NORMAL, -900, 400)
    # crisp edge: saturate((mask - THRESHOLD) * SHARPNESS)
    sub = MEL.create_material_expression(mat, unreal.MaterialExpressionSubtract, -600, 0)
    MEL.connect_material_expressions(mask, 'R', sub, 'A')
    MEL.connect_material_expressions(_const(mat, THRESHOLD, -750, 120), '', sub, 'B')
    mul = MEL.create_material_expression(mat, unreal.MaterialExpressionMultiply, -450, 0)
    MEL.connect_material_expressions(sub, '', mul, 'A')
    MEL.connect_material_expressions(_const(mat, SHARPNESS, -600, 120), '', mul, 'B')
    sat = MEL.create_material_expression(mat, unreal.MaterialExpressionSaturate, -300, 0)
    MEL.connect_material_expressions(mul, '', sat, '')
    fade = MEL.create_material_expression(mat, unreal.MaterialExpressionDecalLifetimeOpacity, -300, 150)
    opacity = MEL.create_material_expression(mat, unreal.MaterialExpressionMultiply, -150, 0)
    MEL.connect_material_expressions(sat, '', opacity, 'A')
    MEL.connect_material_expressions(fade, '', opacity, 'B')
    # colour: fresh dark red, darker in the thick middle of the pool
    light = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -600, -300)
    light.set_editor_property('constant', unreal.LinearColor(0.16, 0.006, 0.004, 1.0))
    dark = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -600, -200)
    dark.set_editor_property('constant', unreal.LinearColor(0.055, 0.002, 0.002, 1.0))
    lerp = MEL.create_material_expression(mat, unreal.MaterialExpressionLinearInterpolate, -300, -250)
    MEL.connect_material_expressions(light, '', lerp, 'A')
    MEL.connect_material_expressions(dark, '', lerp, 'B')
    MEL.connect_material_expressions(mask, 'R', lerp, 'Alpha')
    normal_out, normal_pin = normal, 'RGB'
    if normal.get_editor_property('sampler_type') != unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL:
        # Vefects stores the splat normal as a plain linear texture (0..1): unpack to -1..1
        unpack = MEL.create_material_expression(mat, unreal.MaterialExpressionConstantBiasScale, -600, 400)
        unpack.set_editor_property('bias', -0.5)
        unpack.set_editor_property('scale', 2.0)
        MEL.connect_material_expressions(normal, 'RGB', unpack, '')
        normal_out, normal_pin = unpack, ''
    ok = [MEL.connect_material_property(lerp, '', unreal.MaterialProperty.MP_BASE_COLOR),
          MEL.connect_material_property(opacity, '', unreal.MaterialProperty.MP_OPACITY),
          MEL.connect_material_property(_const(mat, 0.12, -150, 250), '', unreal.MaterialProperty.MP_ROUGHNESS),
          MEL.connect_material_property(normal_out, normal_pin, unreal.MaterialProperty.MP_NORMAL)]
    MEL.recompile_material(mat)
    EAL.save_loaded_asset(mat, False)
    errors = [str(e) for e in MEL.get_material_error_expressions(mat)] if hasattr(MEL, 'get_material_error_expressions') else []
    return {'connected': ok, 'errors': errors, 'samplers': (str(mask.get_editor_property('sampler_type')),
                                                          str(normal.get_editor_property('sampler_type')))}
