"""ForestOps aiming: magnified sniper optic + per-weapon aiming accuracy (run in the editor after a ForestOps build).

  reticle        Tools/ui/out/T_ForestScopeReticle.png (Tools/ui/scope_reticle.py) -> /ForestOps/UI/T_ForestScopeReticle
                 (UI texture group, no mips, never streamed)
  sensitivity    UForestOpsInputModifierFOVScale appended to the look mappings of Lyra's IMC_ADS_Speed (the context
                 GA_ADS pushes while aiming): look speed follows tan(FOV/2), so 16 deg scoped aim is not 4x twitchier
  scope          UForestOpsScopeComponent added to B_Hero_Forest by the forest experience (client side)
  accuracy       SpreadAngleMultiplier_Aiming per weapon instance (Lyra blends it in with the ADS camera); the marksman
                 rifle is inaccurate from the hip and near pinpoint through the scope

    import sys; sys.path.append('<LyraForest>/Tools/weapons'); import ue_scope as sc; sc.build()
"""
import os

import unreal

EAL = unreal.EditorAssetLibrary
FOL = unreal.ForestOpsEditorLibrary
HERE = os.path.dirname(os.path.abspath(__file__))
UI_DIR = '/ForestOps/UI'
IMC_ADS = '/ShooterCore/Input/Mappings/IMC_ADS_Speed'
EXPERIENCE = '/ForestOps/Experiences/B_ForestTDM_6v6'
HERO = '/ForestOps/Characters/B_Hero_Forest.B_Hero_Forest_C'
SCOPE_COMPONENT = '/Script/ForestOpsRuntime.ForestOpsScopeComponent'
# weapon: (aiming, standing still, crouching) spread multipliers
ACCURACY = {
    'AR': (0.55, 0.8, 0.6),
    'SMG': (0.7, 1.1, 0.8),
    'Sniper': (0.04, 0.6, 0.45),
}


def import_reticle():
    task = unreal.AssetImportTask()
    task.set_editor_property('filename', os.path.join(HERE, '..', 'ui', 'out', 'T_ForestScopeReticle.png'))
    task.set_editor_property('destination_path', UI_DIR)
    task.set_editor_property('destination_name', 'T_ForestScopeReticle')
    task.set_editor_property('replace_existing', True)
    task.set_editor_property('automated', True)
    task.set_editor_property('save', False)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    tex = unreal.load_asset(UI_DIR + '/T_ForestScopeReticle')
    tex.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_EDITOR_ICON)
    tex.set_editor_property('lod_group', unreal.TextureGroup.TEXTUREGROUP_UI)
    tex.set_editor_property('mip_gen_settings', unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
    tex.set_editor_property('never_stream', True)
    tex.set_editor_property('srgb', True)
    EAL.save_loaded_asset(tex, False)
    return tex.get_path_name()


def patch_ads_imc():
    imc = unreal.load_asset(IMC_ADS)
    km = imc.get_editor_property('default_key_mappings')
    maps = list(km.get_editor_property('mappings'))
    added = []
    for i, m in enumerate(maps):
        act = m.get_editor_property('action')
        if not act or act.get_name() not in ('IA_Look_Mouse', 'IA_Look_Stick'):
            continue
        mods = list(m.get_editor_property('modifiers'))
        if any(isinstance(x, unreal.ForestOpsInputModifierFOVScale) for x in mods):
            continue
        mod = unreal.new_object(unreal.ForestOpsInputModifierFOVScale, outer=imc)    # reference FOV 70 = Lyra's ADS
        mods.append(mod)
        m.set_editor_property('modifiers', mods)
        maps[i] = m
        added.append(act.get_name())
    km.set_editor_property('mappings', maps)
    imc.set_editor_property('default_key_mappings', km)
    EAL.save_loaded_asset(imc, False)
    return added


def add_scope_component():
    exp = unreal.load_asset(EXPERIENCE)
    edef = unreal.get_default_object(exp.generated_class())
    for action in edef.get_editor_property('actions'):
        if action.get_class().get_name() != 'GameFeatureAction_AddComponents':
            continue
        text = FOL.get_property_as_text(action, 'ComponentList')
        if SCOPE_COMPONENT in text:
            return 'already there'
        entry = '(ActorClass="%s",ComponentClass="%s",bServerComponent=False)' % (HERO, SCOPE_COMPONENT)
        FOL.set_property_from_text(action, 'ComponentList', text[:-1] + ',' + entry + ')')
        unreal.BlueprintEditorLibrary.compile_blueprint(exp)
        EAL.save_loaded_asset(exp, False)
        return 'added'
    return 'no AddComponents action'


def set_accuracy():
    done = {}
    for name, (aim, still, crouch) in ACCURACY.items():
        path = '/ForestOps/Weapons/%s/B_WeaponInstance_%s' % (name, name)
        bp = unreal.load_asset(path)
        cdo = unreal.get_default_object(bp.generated_class())
        cdo.set_editor_property('spread_angle_multiplier_aiming', aim)
        cdo.set_editor_property('spread_angle_multiplier_standing_still', still)
        cdo.set_editor_property('spread_angle_multiplier_crouching', crouch)
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        done[name] = EAL.save_loaded_asset(bp, False)
    return done


def build():
    return {'reticle': import_reticle(), 'imc': patch_ads_imc(), 'scope': add_scope_component(), 'accuracy': set_accuracy()}
