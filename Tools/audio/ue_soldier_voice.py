"""Realistic death and 'I am hit' sounds for ForestOps soldiers (run in the editor, never while PIE runs).

Play-test: "change the death sound to a quality one", "and the sound when I get hit too".
  - Death: Lyra's /ShooterCore/GameplayCues/GCNL_Death played sfx_Death_nl_meta_Preset (random 'Lyra_EnemyDestroyed'
    sci-fi dissolve sounds, pitch +-2 semitones, with the attenuation of Lyra's dash effect).
  - Hit: GCNL_Character_DamageTaken plays sfx_Character_DamageTaken(WeakSpot)_nl_meta in 2D to the player who was hit
    (Lyra's stylised 'Plyr_BulletImpact' hits).
Both MetaSounds take a WaveAsset array ('Sounds') and play one entry at random, so ForestOps gets presets of the same
graphs filled with Gamemaster Audio's free "Human Vocalizations"
(https://www.fab.com/listings/98259abf-477f-4015-8abe-2c9f62eaefdb):
  - MS_ForestSoldierDeath: 27 short male death takes of four voices (0.7-1.7 s, no screams / long moans), pitch +-0.4
    semitones, on the dying soldier with ATT_ForestVoice (full volume within 2.5 m, gone at ~37 m, duller with distance);
  - MS_ForestSoldierHurt: 13 short pain grunts (0.29-0.47 s) of one voice - the player's own soldier - for both the
    body and the head hit sound.
A SoundCue made by SoundCueFactoryNew from Python came out empty (no nodes), hence MetaSound presets.

    import sys; sys.path.append('<LyraForest>/Tools/audio'); import ue_soldier_voice as sv
    await sv.build(call_tool)        # inside the editor's MCP Python (call_tool = the MCP tool caller)
"""
import json
import re

import unreal

EAL = unreal.EditorAssetLibrary
FOL = unreal.ForestOpsEditorLibrary
DIR = '/Game/ForestOpsShared/Audio'        # /Game, not the ForestOps plugin: Lyra's /Game and ShooterCore cues reference
                                          # these and load at editor start-up, before ForestOps is mounted
DEATH = 'MS_ForestSoldierDeath'
HURT = 'MS_ForestSoldierHurt'
ATT = '/Game/ForestOpsShared/Audio/ATT_ForestVoice'
SFX_CLASS = '/Game/Audio/Classes/SFX'
RANDOM_SOURCE = '/Game/Audio/MetaSounds/sfx_Random_nl_meta.sfx_Random_nl_meta'
HURT_SOURCE = '/Game/Audio/MetaSounds/sfx_Character_DamageTaken_nl_meta.sfx_Character_DamageTaken_nl_meta'
DEATH_CUE = '/ShooterCore/GameplayCues/GCNL_Death'
OLD_DEATH = "/Game/Audio/MetaSounds/sfx_Death_nl_meta_Preset.sfx_Death_nl_meta_Preset"
HIT_CUE = '/Game/GameplayCueNotifies/GCNL_Character_DamageTaken'
OLD_HURT = ('/Game/Audio/MetaSounds/sfx_Character_DamageTaken_nl_meta.sfx_Character_DamageTaken_nl_meta',
            '/Game/Audio/MetaSounds/sfx_Character_DamageTakenWeakSpot_nl_meta.sfx_Character_DamageTakenWeakSpot_nl_meta')
HV = '/Game/HumanVocalizations/HumanMale%s/Wavs/%s'
DEATH_TAKES = ([('C', 'voice_male_c_death_%02d' % i) for i in (1, 2, 3, 4, 8, 9, 10, 11, 12, 13, 17)]
               + [('D', 'voice_male_d_death_%02d' % i) for i in (2, 4, 5, 6, 7, 8, 9, 10)]
               + [('B', 'voice_male_grunt_pain_death_%02d' % i) for i in (2, 3, 4, 5, 7, 8, 10)]
               + [('B', 'voice_male_b_death_low_02')])
HURT_TAKES = [('A', 'voice_male_grunt_pain_%02d' % i) for i in range(1, 14)]


def make_attenuation():
    """Voice falloff. First version (inner 2.5 m, natural falloff to -60 dB at 37.5 m) was inaudible in play:
    -30 dB at 20 m, silent past ~30 m, where most forest kills happen. Now: full volume within 4 m, -11 dB at 20 m,
    -17 dB at 30 m, -27 dB at 45 m, -37 dB at 60 m, duller (low-pass) from 10 m on."""
    if not EAL.does_asset_exist(ATT):
        unreal.AssetToolsHelpers.get_asset_tools().create_asset(ATT.split('/')[-1], '/'.join(ATT.split('/')[:-1]),
                                                                unreal.SoundAttenuation, unreal.SoundAttenuationFactory())
    att = unreal.load_asset(ATT)
    s = att.get_editor_property('attenuation')
    s.set_editor_property('attenuate', True)
    s.set_editor_property('spatialize', True)
    s.set_editor_property('distance_algorithm', unreal.AttenuationDistanceModel.NATURAL_SOUND)
    s.set_editor_property('attenuation_shape', unreal.AttenuationShape.SPHERE)
    s.set_editor_property('attenuation_shape_extents', unreal.Vector(400.0, 0.0, 0.0))
    s.set_editor_property('falloff_distance', 6000.0)
    s.set_editor_property('d_b_attenuation_at_max', -40.0)
    s.set_editor_property('attenuate_with_lpf', True)
    s.set_editor_property('lpf_radius_min', 1000.0)
    s.set_editor_property('lpf_radius_max', 6000.0)
    s.set_editor_property('lpf_frequency_at_min', 20000.0)
    s.set_editor_property('lpf_frequency_at_max', 4000.0)
    att.set_editor_property('attenuation', s)
    EAL.save_loaded_asset(att, False)
    s = unreal.load_asset(ATT).get_editor_property('attenuation')
    return {n: round(float(s.get_editor_property(n)), 1) for n in ('falloff_distance', 'd_b_attenuation_at_max', 'lpf_radius_min')}


def _wave_path(voice, name):
    for v in (voice, 'A', 'B', 'C', 'D'):
        path = HV % (v, name)
        if EAL.does_asset_exist(path):
            return '%s.%s' % (path, name)
    return None


async def _preset(call_tool, name, parent, takes, pitch, gain):
    waves = [p for p in (_wave_path(v, n) for v, n in takes) if p]
    path = '%s/%s' % (DIR, name)
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    builder = 'forestops_' + name
    await call_tool('MetaSoundToolset.MetaSoundAuthoringToolset.CreateSourcePresetBuilder', presetName=builder,
                    referencedSourcePath=parent)
    defaults = [{'pin': 'Sounds', 'value': json.dumps(waves)}]
    if pitch is not None:
        defaults += [{'pin': 'Min', 'value': str(-pitch)}, {'pin': 'Max', 'value': str(pitch)}]
    if gain is not None:
        defaults.append({'pin': 'Gain', 'value': str(gain)})
    report = await call_tool('MetaSoundToolset.MetaSoundAuthoringToolset.SetDefaults', builderName=builder, defaults=defaults)
    await call_tool('MetaSoundToolset.MetaSoundAuthoringToolset.BuildToAsset', builderName=builder, assetName=name,
                    packagePath=DIR, author='ForestOps')
    asset = unreal.load_asset(path)
    asset.set_editor_property('sound_class_object', unreal.load_asset(SFX_CLASS))
    if name == DEATH:
        asset.set_editor_property('attenuation_settings', unreal.load_asset(ATT))
    EAL.save_loaded_asset(asset, False)
    return {'waves': len(waves), 'defaults_ok': report.get('bOk') if isinstance(report, dict) else report,
            'errors': report.get('errors') if isinstance(report, dict) else None}


def hook_death():
    bp = unreal.load_asset(DEATH_CUE)
    cdo = unreal.get_default_object(bp.generated_class())
    text = FOL.get_property_as_text(cdo, 'BurstEffects')
    new_ref = "%s/%s.%s" % (DIR, DEATH, DEATH)
    new = text.replace("/Script/MetasoundEngine.MetaSoundSource'%s'" % OLD_DEATH,
                       "/Script/MetasoundEngine.MetaSoundSource'%s'" % new_ref)
    if new != text:
        FOL.set_property_from_text(cdo, 'BurstEffects', new)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    EAL.save_loaded_asset(bp, False)
    after = FOL.get_property_as_text(unreal.get_default_object(unreal.load_asset(DEATH_CUE).generated_class()), 'BurstEffects')
    return re.findall(r"BurstSounds=\(\(.*?Sound=\"([^\"]+)\"", after)


async def hook_hurt(call_tool):
    asset = HIT_CUE + '.' + HIT_CUE.split('/')[-1]
    read = await call_tool('BlueprintToolsets.BlueprintDslToolset.Read', assetPath=asset, scope='OnExecute')
    dsl, rev = read['dsl'], read['revision']
    new_ref = '%s/%s.%s' % (DIR, HURT, HURT)
    edits = [{'oldString': '"%s"' % old, 'newString': '"%s"' % new_ref} for old in OLD_HURT if '"%s"' % old in dsl]
    if edits:
        await call_tool('BlueprintToolsets.BlueprintDslToolset.Edit', assetPath=asset, scope='OnExecute', revision=rev, edits=edits)
    bp = unreal.load_asset(HIT_CUE)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    EAL.save_loaded_asset(bp, False)
    again = await call_tool('BlueprintToolsets.BlueprintDslToolset.Read', assetPath=asset, scope='OnExecute')
    return {'replaced': len(edits), 'hurt_refs': again['dsl'].count(new_ref),
            'old_left': sum(again['dsl'].count(o) for o in OLD_HURT)}


async def build(call_tool):
    if unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world():
        raise RuntimeError('PIE is running')
    out = {'attenuation': make_attenuation(),
           'death': await _preset(call_tool, DEATH, RANDOM_SOURCE, DEATH_TAKES, 0.4, 1.0),
           'hurt': await _preset(call_tool, HURT, HURT_SOURCE, HURT_TAKES, None, None)}
    out['death_cue_sounds'] = hook_death()
    out['hit_cue'] = await hook_hurt(call_tool)
    return out
