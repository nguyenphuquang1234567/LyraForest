"""Hit feedback hookup (run in the editor after building ForestOpsRuntime).

    import sys; sys.path.append('<LyraForest>/Tools/ui'); import ue_damage_feedback as df
    df.import_vignette()        # Tools/ui/out/T_ForestDamageVignette.png (from damage_vignette.py) -> /ForestOps/UI
    df.add_component()          # UForestOpsDamageFeedbackComponent on the hero, through the forest experience
"""
import os

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
FOL = unreal.ForestOpsEditorLibrary
EAL = unreal.EditorAssetLibrary
EXPERIENCE = '/ForestOps/Experiences/B_ForestTDM_6v6'
HERO = '/ForestOps/Characters/B_Hero_Forest.B_Hero_Forest_C'
COMPONENT = '/Script/ForestOpsRuntime.ForestOpsDamageFeedbackComponent'


def import_vignette():
    task = unreal.AssetImportTask()
    task.set_editor_property('filename', os.path.join(HERE, 'out', 'T_ForestDamageVignette.png'))
    task.set_editor_property('destination_path', '/ForestOps/UI')
    task.set_editor_property('destination_name', 'T_ForestDamageVignette')
    task.set_editor_property('replace_existing', True)
    task.set_editor_property('automated', True)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    tex = unreal.load_asset('/ForestOps/UI/T_ForestDamageVignette')
    tex.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_EDITOR_ICON)
    tex.set_editor_property('mip_gen_settings', unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
    tex.set_editor_property('lod_group', unreal.TextureGroup.TEXTUREGROUP_UI)
    tex.set_editor_property('never_stream', True)
    return EAL.save_loaded_asset(tex, False)


def add_component():
    exp = unreal.load_asset(EXPERIENCE)
    edef = unreal.get_default_object(exp.generated_class())
    for action in edef.get_editor_property('actions'):
        if action.get_class().get_name() != 'GameFeatureAction_AddComponents':
            continue
        text = FOL.get_property_as_text(action, 'ComponentList')
        if COMPONENT in text:
            return 'already there'
        entry = '(ActorClass="%s",ComponentClass="%s",bServerComponent=False)' % (HERO, COMPONENT)
        FOL.set_property_from_text(action, 'ComponentList', text[:-1] + ',' + entry + ')')
        unreal.BlueprintEditorLibrary.compile_blueprint(exp)
        EAL.save_loaded_asset(exp, False)
        return 'added'
    return 'no AddComponents action'
