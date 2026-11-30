"""Visible, realistic muzzle flashes for the ForestOps weapons (run in the editor, never while PIE runs).

Third play-test, twice: "where is the new muzzle flash". The flash systems were spawned on every shot at the Muzzle
socket (25 live components counted in the user's PIE), yet nothing showed:
  - the AR / SMG used NEON WEX FXS_NS_MuzzleFlash_02_v2, which is a 'sonic boom' variant: a refraction ring, a ground
    mark and a spark burst - no flame, cone or star at all;
  - every NEON WEX material is unlit with plain emissive values made for a low-exposure demo map. Hollow Pines is lit
    in physical units (75 000 lux sun, auto exposure EV100 10.5-15): an emissive of a few units is thousands of times
    darker than the sunlit ground, so even a full flash vanishes in daylight.
Fix:
  - AR / SMG: FXS_NS_MuzzleFlash_03 (cone + star planes + flash sprite + flash light, no smoke - clean at 700-900 rpm);
    sniper: FXS_NS_MuzzleFlash_05 (same plus fireball, sparks and a smoke puff);
  - the flash materials get an Eye Adaptation Inverse node on Emissive (x FXBrightness): their brightness no longer
    depends on the camera exposure, so the flash reads the same in sun, shade or at night, as the pack's demo shows it.

    import sys; sys.path.append('<LyraForest>/Tools/weapons'); import ue_muzzle_flash as mf
    mf.apply()
"""
import unreal

MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
NW = '/Game/NW_MuzzleFX'
RIFLE_FLASH = NW + '/Particle_FX/FXS_NS_MuzzleFlash_03.FXS_NS_MuzzleFlash_03'
SNIPER_FLASH = NW + '/Particle_FX/FXS_NS_MuzzleFlash_05.FXS_NS_MuzzleFlash_05'
WEAPONS = {
    '/ForestOps/Weapons/AR/B_AR': RIFLE_FLASH,
    '/ForestOps/Weapons/SMG/B_SMG': RIFLE_FLASH,
    '/ForestOps/Weapons/Sniper/B_Sniper': SNIPER_FLASH,
}
# unlit materials of the two systems (the smoke is lit and stays as it is); DefaultSpriteMaterial is engine content and
# is replaced on the renderers that use it by FLASH_SPRITE (see the renderer pass in retarget_default_sprites)
MATERIALS = (
    NW + '/Materials/M_SpriteMaterial_Edited',
    NW + '/Materials/M_Muzzle_04_Material',
    NW + '/Materials/M_Muzzle_04_Double',
    NW + '/Materials/FromEpic/M_explosion_subUV_2',
)
BRIGHTNESS = 1.0


def _expressions(mat):
    return list(MEL.get_material_expressions(mat))


def compensate(path, brightness=BRIGHTNESS):
    """Emissive -> x FXBrightness -> Eye Adaptation Inverse -> Emissive. Idempotent."""
    mat = unreal.load_asset(path)
    prop = unreal.MaterialProperty.MP_EMISSIVE_COLOR
    src = MEL.get_material_property_input_node(mat, prop)
    if src is None:
        return 'no emissive'
    if isinstance(src, unreal.MaterialExpressionEyeAdaptationInverse):
        inputs = MEL.get_inputs_for_material_expression(mat, src)
        if inputs and inputs[0]:
            return 'already'
        # an Eye Adaptation Inverse with nothing on LightValueInput outputs 1/exposure (white): wire the chain into it
        muls = [e for e in _expressions(mat) if isinstance(e, unreal.MaterialExpressionMultiply)
                and any(isinstance(i, unreal.MaterialExpressionScalarParameter)
                        and str(i.get_editor_property('parameter_name')) == 'FXBrightness'
                        for i in MEL.get_inputs_for_material_expression(mat, e))]
        if not muls:
            return 'EAI without input and no FXBrightness multiply'
        ok = MEL.connect_material_expressions(muls[0], '', src, 'LightValueInput')
        MEL.recompile_material(mat)
        EAL.save_loaded_asset(mat, False)
        return ['repaired', ok]
    src_out = MEL.get_material_property_input_node_output_name(mat, prop)
    x, y = src.get_editor_property('material_expression_editor_x'), src.get_editor_property('material_expression_editor_y')
    param = MEL.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, x + 200, y + 160)
    param.set_editor_property('parameter_name', 'FXBrightness')
    param.set_editor_property('default_value', brightness)
    mul = MEL.create_material_expression(mat, unreal.MaterialExpressionMultiply, x + 420, y)
    eai = MEL.create_material_expression(mat, unreal.MaterialExpressionEyeAdaptationInverse, x + 640, y)
    ok = [MEL.connect_material_expressions(src, src_out, mul, 'A'),
          MEL.connect_material_expressions(param, '', mul, 'B'),
          MEL.connect_material_expressions(mul, '', eai, 'LightValueInput'),
          MEL.connect_material_property(eai, '', prop)]
    MEL.recompile_material(mat)
    EAL.save_loaded_asset(mat, False)
    return ok


def assign():
    done = {}
    for bp_path, fx in WEAPONS.items():
        bp = unreal.load_asset(bp_path)
        cdo = unreal.get_default_object(bp.generated_class())
        cdo.set_editor_property('Muzzle Flash System', unreal.load_asset(fx))
        cdo.set_editor_property('MuzzleFlashOneShot', True)
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        EAL.save_loaded_asset(bp, False)
        # re-read from the saved class default
        cdo = unreal.get_default_object(unreal.load_asset(bp_path).generated_class())
        done[bp_path.split('/')[-1]] = (cdo.get_editor_property('Muzzle Flash System').get_name(),
                                        cdo.get_editor_property('MuzzleFlashOneShot'))
    return done


def apply():
    if unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world():
        raise RuntimeError('PIE is running')
    return {'materials': {p.split('/')[-1]: compensate(p) for p in MATERIALS}, 'weapons': assign()}
