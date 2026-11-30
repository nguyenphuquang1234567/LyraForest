"""Hollow Pines audio (run in the editor): forest footsteps through Lyra's context effects, ambience, weapon reports.

Footsteps - Lyra plays footsteps from AnimNotify_LyraContextEffects: the foot trace's physical surface is mapped to a
  SurfaceType.* tag (Config/DefaultGame.ini LyraContextEffectsSettings, surfaces in DefaultEngine.ini, tags in
  DefaultGameplayTags.ini) and CFX_DefaultSkin picks the sound for (AnimEffect.Footstep.Walk|Land, surface tag).
  For every forest surface this makes
    PM_Forest_<Surface>      physical material with that surface type
    MS_Forest_FS_<Surface>   preset of Lyra's sfx_Character_FS_Concrete_nl_meta with the "Footsteps" wave array swapped
    MS_Forest_Land_<Surface> preset of sfx_Character_Land_Concrete_nl_meta (same waves, Lyra's landing processing)
  (Lyra's random pick / pitch / gear-foley layers / attenuation / concurrency stay as they are), adds the CFX entries,
  and assigns the physical materials to the landscape layer infos and to the meshes the level is built from.
  Footstep recordings: Fab "Footsteps Sounds - Volume 02" (/Game/Footsteps_Volume_02/WAV). Rock keeps Lyra's concrete.
  Water (wading in the stream) has no physical material of its own on the level: ULyraContextEffectComponent sets
  SurfaceType.Water when the foot is under the stream's surface (ForestWater trace channel). Its steps are made by
  make_wading.py (Tools/audio/wading/*.wav, slush boot steps + water splashes); import_wading_waves() brings them in.
Ambience - Fab "Essential Ambience SFX": two non-spatialized beds (birds/animals, wind in the trees) and spatialized
  stream loops every STREAM_SPACING_M along the stream (Tools/terrain/out/layout.json) with natural-sound falloff.
Weapons - the fire cues are set per weapon in Tools/weapons/ue_weapons.py (AR rifle, SMG pistol-calibre report,
  marksman rifle the heavy shotgun report); apply_weapon_cues() re-applies them without rebuilding the weapons.

    import sys; sys.path.append('<LyraForest>/Tools/audio'); import ue_forest_audio as fa
    await fa.footstep_metasounds(call_tool)   # inside execute_python (MetaSound toolset calls)
    fa.build()
    # wading only: fa.import_wading_waves(); await fa.footstep_metasounds(call_tool, only=('Water',)); fa.context_effects()
"""
import json
import math
import os

import unreal

EAL = unreal.EditorAssetLibrary
FOL = unreal.ForestOpsEditorLibrary
HERE = os.path.dirname(os.path.abspath(__file__))
PM_DIR = '/ForestOps/Audio/PhysicalMaterials'
MS_DIR = '/ForestOps/Audio/Footsteps'
WAV_DIR = '/Game/Footsteps_Volume_02/WAV'
WATER_WAV_DIR = '/ForestOps/Audio/Footsteps/Water'
WADING_WAVS = os.path.join(HERE, 'wading')
FS_PARENT = '/Game/Audio/MetaSounds/sfx_Character_FS_Concrete_nl_meta.sfx_Character_FS_Concrete_nl_meta'
LAND_PARENT = '/Game/Audio/MetaSounds/sfx_Character_Land_Concrete_nl_meta.sfx_Character_Land_Concrete_nl_meta'
CFX = '/Game/ContextEffects/CFX_DefaultSkin'
SFX_CLASS = '/Game/Audio/Classes/SFX'
AMB = '/Game/Essential_Ambience_SK/CUE/'

# surface: (EPhysicalSurface index - must match Config/DefaultEngine.ini, footstep wave name prefixes or None = Lyra)
SURFACES = {
    'Grass':       (4, ['Foostep_Grass_', 'Footstep_Grass_Alternative_']),
    'ForestFloor': (5, ['Footstep_Soft_Surface_']),          # leaf / needle litter, moss
    'Dirt':        (6, ['Footstep_Boots_']),
    'Gravel':      (7, ['Footstep_Sand_']),                  # road gravel, sandbags
    'Mud':         (8, ['Footstep_Mud_']),                   # stream banks and bed
    'Wood':        (9, ['Footstep_Wood_']),
    'Metal':       (10, ['Footstep_Metal_']),
    'Rock':        (11, None),
    'Water':       (12, ['Wade_']),                          # wading in the stream (set in code, see the docstring)
}
LAYER_SURFACE = {'Grass': 'Grass', 'Moss': 'ForestFloor', 'NeedleLitter': 'ForestFloor', 'LeafLitter': 'ForestFloor',
                 'Mud': 'Mud', 'Gravel': 'Gravel', 'Rock': 'Rock', 'Dirt': 'Dirt'}
# surfaces whose footstep waves are not in WAV_DIR, and landing waves that differ from the step waves
WAVE_DIRS = {'Water': WATER_WAV_DIR}
LAND_PREFIXES = {'Water': ['WadeLand_']}                     # a jump into the stream splashes harder
# static mesh path fragments -> surface (first match wins)
MESH_SURFACE = [
    ('Corrugated', 'Metal'), ('Metal', 'Metal'),
    ('Sandbag', 'Gravel'), ('Wall_Dirt', 'Dirt'),
    ('Wooden_Box', 'Wood'), ('Log', 'Wood'), ('Sawmill', 'Wood'), ('Fallen', 'Wood'), ('Stump', 'Wood'),
    ('Branch', 'Wood'), ('Trunk', 'Wood'), ('Modular_Rural_Cabin', 'Wood'),
    ('EuropeanBeech', 'Wood'), ('BlackAlder', 'Wood'), ('Spruce', 'Wood'),
    ('Rock', 'Rock'), ('Boulder', 'Rock'), ('Cliff', 'Rock'), ('Stone', 'Rock'),
]
STREAM_SPACING_M = 30.0
STREAM_LIMIT_M = 150.0


def _waves(prefixes, path=WAV_DIR):
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    out = []
    for a in ar.get_assets_by_path(path, True):
        n = str(a.asset_name)
        if str(a.asset_class_path.asset_name) == 'SoundWave' and any(n.startswith(p) and n[len(p):].isdigit() for p in prefixes):
            out.append('%s.%s' % (a.package_name, n))
    return sorted(out)


def physical_materials():
    pms = {}
    for name, (index, _) in SURFACES.items():
        path = '%s/PM_Forest_%s' % (PM_DIR, name)
        if EAL.does_asset_exist(path):
            pm = unreal.load_asset(path)
        else:
            pm = unreal.AssetToolsHelpers.get_asset_tools().create_asset('PM_Forest_' + name, PM_DIR, unreal.PhysicalMaterial, unreal.PhysicalMaterialFactoryNew())
        # (Python only lists the surface types registered when the editor started: set it by enum name)
        FOL.set_property_from_text(pm, 'SurfaceType', 'SurfaceType%d' % index)
        EAL.save_loaded_asset(pm, False)
        pms[name] = pm
    return pms


def import_wading_waves():
    """Imports make_wading.py's Tools/audio/wading/*.wav as SoundWaves in WATER_WAV_DIR (replacing earlier imports)."""
    tasks = []
    for f in sorted(os.listdir(WADING_WAVS)):
        if f.endswith('.wav'):
            t = unreal.AssetImportTask()
            t.set_editor_property('filename', os.path.join(WADING_WAVS, f))
            t.set_editor_property('destination_path', WATER_WAV_DIR)
            t.set_editor_property('replace_existing', True)
            t.set_editor_property('automated', True)
            t.set_editor_property('save', True)
            tasks.append(t)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
    return [str(p) for t in tasks for p in t.get_editor_property('imported_object_paths')]


async def footstep_metasounds(call_tool, only=None):
    """Presets of Lyra's footstep / landing MetaSounds with the forest recordings (MetaSound toolset)."""
    made = {}
    for name, (_, prefixes) in SURFACES.items():
        if not prefixes or (only and name not in only):
            continue
        for kind, parent in (('FS', FS_PARENT), ('Land', LAND_PARENT)):
            waves = _waves(LAND_PREFIXES.get(name, prefixes) if kind == 'Land' else prefixes, WAVE_DIRS.get(name, WAV_DIR))
            asset = 'MS_Forest_%s_%s' % (kind, name)
            if EAL.does_asset_exist('%s/%s' % (MS_DIR, asset)):
                EAL.delete_asset('%s/%s' % (MS_DIR, asset))
            builder = 'ForestOps_%s_%s' % (kind, name)
            await call_tool('MetaSoundToolset.MetaSoundAuthoringToolset.CreateSourcePresetBuilder', presetName=builder, referencedSourcePath=parent)
            rep = await call_tool('MetaSoundToolset.MetaSoundAuthoringToolset.SetDefaults', builderName=builder,
                                  defaults=[{'node': '', 'pin': 'Footsteps', 'value': json.dumps(waves)}])
            path = await call_tool('MetaSoundToolset.MetaSoundAuthoringToolset.BuildToAsset', builderName=builder,
                                   assetName=asset, packagePath=MS_DIR, author='LyraForest')
            made[asset] = (len(waves), str(rep['bOk']) if hasattr(rep, '__getitem__') else str(rep), str(path))
    return made


def _footstep_sound(kind, name):
    if SURFACES[name][1] is None:
        return FS_PARENT if kind == 'FS' else LAND_PARENT
    return '%s/MS_Forest_%s_%s.MS_Forest_%s_%s' % (MS_DIR, kind, name, kind, name)


def context_effects():
    lib = unreal.load_asset(CFX)
    text = FOL.get_property_as_text(lib, 'ContextEffects')
    entries = []
    for name in SURFACES:
        tag = 'SurfaceType.' + name
        if '"%s"' % tag in text:
            continue
        for effect, kind in (('AnimEffect.Footstep.Walk', 'FS'), ('AnimEffect.Footstep.Land', 'Land')):
            entries.append('(EffectTag=(TagName="%s"),Context=(GameplayTags=((TagName="%s"))),Effects=("%s"))'
                           % (effect, tag, _footstep_sound(kind, name)))
    if entries:
        FOL.set_property_from_text(lib, 'ContextEffects', text[:-1] + ',' + ','.join(entries) + ')')
        EAL.save_loaded_asset(lib, False)
    return len(entries)


def assign_physical_materials(pms):
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    layers = {}
    for a in ar.get_assets_by_path('/ForestOps/Environment/Landscape/LayerInfos', True):
        n = str(a.asset_name).replace('_LayerInfo', '')
        if n in LAYER_SURFACE:
            li = unreal.load_asset(str(a.package_name))
            li.set_editor_property('phys_material', pms[LAYER_SURFACE[n]])
            EAL.save_loaded_asset(li, False)
            layers[n] = LAYER_SURFACE[n]
    # meshes placed in the level (structures, props, foliage trunks)
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    meshes = set()
    for actor in eas.get_all_level_actors():
        for c in actor.get_components_by_class(unreal.StaticMeshComponent):
            sm = c.get_editor_property('static_mesh')
            if sm:
                meshes.add(sm.get_path_name().split('.')[0])
    ifa = [a for a in eas.get_all_level_actors() if isinstance(a, unreal.InstancedFoliageActor)]
    for f in ifa:
        for c in f.get_components_by_class(unreal.InstancedStaticMeshComponent):
            sm = c.get_editor_property('static_mesh')
            if sm:
                meshes.add(sm.get_path_name().split('.')[0])
    # saving many packages at once renders a thumbnail per package and has pushed the editor past the memory
    # watchdog: only save what changed, and collect garbage every few saves
    counts, saved = {}, 0
    for path in sorted(meshes):
        surface = next((s for frag, s in MESH_SURFACE if frag in path), None)
        if not surface:
            continue
        sm = unreal.load_asset(path)
        body = sm.get_editor_property('body_setup') if sm else None
        if not body:
            continue
        if body.get_editor_property('phys_material') != pms[surface]:
            body.set_editor_property('phys_material', pms[surface])
            EAL.save_loaded_asset(sm, False)
            saved += 1
            if saved % 10 == 0:
                unreal.SystemLibrary.collect_garbage()
        counts[surface] = counts.get(surface, 0) + 1
    # complex-collision cabin pieces read the physical material of their render materials
    mats = 0
    for a in ar.get_assets_by_path('/Game/Modular_Rural_Cabin', True):
        if str(a.asset_class_path.asset_name) in ('MaterialInstanceConstant', 'Material'):
            m = unreal.load_asset(str(a.package_name))
            if m.get_editor_property('phys_material') != pms['Wood']:
                m.set_editor_property('phys_material', pms['Wood'])
                EAL.save_loaded_asset(m, False)
                mats += 1
                if mats % 10 == 0:
                    unreal.SystemLibrary.collect_garbage()
    return {'layers': layers, 'meshes': counts, 'meshes_saved': saved, 'cabin_materials_saved': mats}


def _ambient(cue_path, location, label, volume, attenuation=None, pitch=1.0):
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    a = eas.spawn_actor_from_class(unreal.AmbientSound, location)
    a.set_actor_label(label)
    a.set_folder_path('Audio/Ambience')
    comp = a.get_component_by_class(unreal.AudioComponent)
    comp.set_editor_property('sound', unreal.load_asset(cue_path))
    comp.set_editor_property('volume_multiplier', volume)
    comp.set_editor_property('pitch_multiplier', pitch)
    comp.set_editor_property('sound_class_override', unreal.load_asset(SFX_CLASS))
    if attenuation is None:
        comp.set_editor_property('allow_spatialization', False)       # 2D bed
    else:
        comp.set_editor_property('override_attenuation', True)
        comp.set_editor_property('attenuation_overrides', attenuation)
    return a


def ambience():
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for a in eas.get_all_level_actors():
        if a.get_actor_label().startswith('Amb_'):
            eas.destroy_actor(a)
    placed = [
        _ambient(AMB + 'Forest/Ambience_Countryside_1_Animal_Cue', unreal.Vector(0, 0, 3000), 'Amb_Forest_Birds', 0.45),
        _ambient(AMB + 'Forest/Ambience_Countryside_2_Wind_Cue', unreal.Vector(0, 0, 3000), 'Amb_Forest_Wind', 0.30),
    ]
    att = unreal.SoundAttenuationSettings()
    att.set_editor_property('attenuate', True)
    att.set_editor_property('spatialize', True)
    att.set_editor_property('distance_algorithm', unreal.AttenuationDistanceModel.NATURAL_SOUND)
    att.set_editor_property('attenuation_shape', unreal.AttenuationShape.SPHERE)
    att.set_editor_property('attenuation_shape_extents', unreal.Vector(500.0, 0.0, 0.0))   # full volume within 5 m
    att.set_editor_property('falloff_distance', 2500.0)
    lay = json.load(open(os.path.join(HERE, '..', 'terrain', 'out', 'layout.json')))
    pts = lay['stream']
    world = unreal.EditorLevelLibrary.get_editor_world()
    t_next, acc = 0.0, 0.0
    n = 0
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        seg = math.hypot(x1 - x0, y1 - y0)
        while t_next <= acc + seg:
            f = (t_next - acc) / seg if seg else 0.0
            x, y = x0 + (x1 - x0) * f, y0 + (y1 - y0) * f
            t_next += STREAM_SPACING_M
            if abs(x) > STREAM_LIMIT_M or abs(y) > STREAM_LIMIT_M:
                continue
            hit = unreal.SystemLibrary.line_trace_single(world, unreal.Vector(x * 100, y * 100, 20000), unreal.Vector(x * 100, y * 100, -20000),
                                                         unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [], unreal.DrawDebugTrace.NONE, True)
            z = hit.to_tuple()[4].z + 60.0 if hit else 0.0
            cue = AMB + ('Forest/Ambience_Forest_Stream_2_Water_Cue' if n % 2 == 0 else 'Water/Ambience_River_1_Cue')
            placed.append(_ambient(cue, unreal.Vector(x * 100, y * 100, z), 'Amb_Stream_%02d' % n, 0.55, att, 0.94 + 0.04 * (n % 4)))
            n += 1
        acc += seg
    return {'beds': 2, 'stream_sources': n}


def apply_weapon_cues():
    cues = {'AR': 'GameplayCue.Weapon.Rifle.Fire', 'SMG': 'GameplayCue.Weapon.Pistol.Fire', 'Sniper': 'GameplayCue.Weapon.Shotgun.Fire'}
    done = {}
    for name, tag in cues.items():
        ga = '/ForestOps/Weapons/%s/GA_Weapon_Fire_%s%s' % (name, name, '' if name == 'Sniper' else '_Auto')
        bp = unreal.load_asset(ga)
        cdo = unreal.get_default_object(bp.generated_class())
        FOL.set_property_from_text(cdo, 'Gameplay Cue TagFiring', '(TagName="%s")' % tag)
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        EAL.save_loaded_asset(bp, False)
        done[name] = FOL.get_property_as_text(unreal.get_default_object(bp.generated_class()), 'Gameplay Cue TagFiring')
    return done


def build():
    pms = physical_materials()
    return {'cfx_entries': context_effects(), 'physmats': assign_physical_materials(pms), 'ambience': ambience(),
            'weapon_cues': apply_weapon_cues()}
