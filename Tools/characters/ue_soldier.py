"""ForestOps soldier: one MetaHuman (Mason in the Tactical Soldier outfit + helmet) for all 12 players and bots.

The MetaHuman is assembled outside this project (see Docs/DEV_LOG.md, "MetaHuman soldier"): MetaHuman Creator needs
~10 GB on top of the editor, so it runs in the minimal helper project ~/Documents/Unreal Projects/MHBuild and its
output (/Game/Fab/MetaHuman/Unpacked/ForestSoldier, Optimized pipeline, Medium quality) is copied here.

This script (run in the LyraForest editor) turns that output into a Lyra character part:
  B_ForestSoldierPart       copy of the assembled BP_ForestSoldier; its Body runs ABP_ForestSoldierBody (Unreal's IK
                            Retargeter from Lyra's hidden mannequin, built by ue_soldier_retarget.py; before that
                            UForestOpsFollowPoseAnimInstance, which now drives the outfit from the body) and is
                            scaled to the mannequin's height (Mason's head joint 174.7 cm, the mannequin's 162.6 cm)
  B_ForestSoldierCosmetics  Lyra controller cosmetics component that gives every pawn that part (replaces Lyra's
                            B_PickRandomCharacter Manny/Quinn picker in the forest experience)

    import sys; sys.path.append('<LyraForest>/Tools/characters'); import ue_soldier as us; us.build()
"""
import unreal

EAL = unreal.EditorAssetLibrary
FOL = unreal.ForestOpsEditorLibrary
SRC_BP = '/Game/Fab/MetaHuman/Unpacked/ForestSoldier/BP_ForestSoldier'
DIR = '/ForestOps/Characters/Soldier'
PART = DIR + '/B_ForestSoldierPart'
COSMETICS = DIR + '/B_ForestSoldierCosmetics'
EXPERIENCE = '/ForestOps/Experiences/B_ForestTDM_6v6'
LYRA_PICKER = '/Game/Characters/Cosmetics/B_PickRandomCharacter.B_PickRandomCharacter_C'
SCALE = 162.6 / 174.7          # mannequin head joint height / Mason head joint height (reference poses)
BODY_ANIM_CLASS = DIR + '/Rig/ABP_ForestSoldierBody.ABP_ForestSoldierBody_C'   # ue_soldier_retarget.py


MAT_DIR = DIR + '/Materials'
HELMET_PLASTIC_TEX = '/Game/Fab/MetaHuman/Helmet_Outfit_v1/Texture/helmetfortex_Plasticparts_BaseColor'
OUTFIT_HIDDEN_SLOTS = ('M_Sniper',)          # the outfit's slung sniper rifle: players carry the Lyra weapons
HELMET_FIX_SLOTS = ('WorldGridMaterial',)    # helmet straps / NVG mount ship without a material
# team armbands (tape on both upper arms, as in force-on-force exercises): bone-space offset along the upper arm
# (MetaHuman left-side bones point +X down the limb, right-side -X), size of the band in cm
BAND_ALONG_CM = 15.0
BAND_DIAMETER_CM = 23.0
BAND_HEIGHT_CM = 5.0
MEL = unreal.MaterialEditingLibrary


def _template(bp_path, component):
    name = bp_path.split('/')[-1]
    return unreal.find_object(None, '%s.%s_C:%s_GEN_VARIABLE' % (bp_path, name, component))


def _compile_save(path):
    bp = unreal.load_asset(path)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    return EAL.save_loaded_asset(bp, False)


def _material(name, build):
    path = '%s/%s' % (MAT_DIR, name)
    if EAL.does_asset_exist(path):
        mat = unreal.load_asset(path)
        MEL.delete_all_material_expressions(mat)
    else:
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, MAT_DIR, unreal.Material, unreal.MaterialFactoryNew())
    build(mat)
    MEL.recompile_material(mat)
    EAL.save_loaded_asset(mat, False)
    return mat


def _const(mat, value, x, y):
    e = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant, x, y)
    e.set_editor_property('r', value)
    return e


def make_materials():
    def invisible(mat):
        mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_MASKED)
        mat.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_UNLIT)
        mat.set_editor_property('used_with_skeletal_mesh', True)
        MEL.connect_material_property(_const(mat, 0.0, -300, 0), '', unreal.MaterialProperty.MP_OPACITY_MASK)

    def plastic(mat):
        mat.set_editor_property('used_with_skeletal_mesh', True)
        tex = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -500, 0)
        tex.set_editor_property('texture', unreal.load_asset(HELMET_PLASTIC_TEX))
        MEL.connect_material_property(tex, 'RGB', unreal.MaterialProperty.MP_BASE_COLOR)
        MEL.connect_material_property(_const(mat, 0.62, -300, 200), '', unreal.MaterialProperty.MP_ROUGHNESS)

    def band(mat):
        # Lyra's team display assets set "TeamColor" on every mesh of the pawn and its character parts
        col = MEL.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -700, 0)
        col.set_editor_property('parameter_name', 'TeamColor')
        col.set_editor_property('default_value', unreal.LinearColor(0.35, 0.35, 0.35, 1.0))
        mul = MEL.create_material_expression(mat, unreal.MaterialExpressionMultiply, -400, 0)
        mul.set_editor_property('const_b', 0.6)          # matte tape, not a glowing UI color
        MEL.connect_material_expressions(col, '', mul, 'A')
        MEL.connect_material_property(mul, '', unreal.MaterialProperty.MP_BASE_COLOR)
        MEL.connect_material_property(_const(mat, 0.85, -300, 200), '', unreal.MaterialProperty.MP_ROUGHNESS)

    return {'invisible': _material('M_ForestInvisible', invisible),
            'plastic': _material('M_ForestHelmetPlastic', plastic),
            'band': _material('M_ForestTeamBand', band)}


def _override_slots(component, slot_names, material):
    mesh = component.get_editor_property('skeletal_mesh_asset')
    slots = [str(s.get_editor_property('material_slot_name')) for s in mesh.get_editor_property('materials')]
    overrides = list(component.get_editor_property('override_materials'))
    overrides += [None] * (len(slots) - len(overrides))
    hits = 0
    for i, s in enumerate(slots):
        if s in slot_names:
            overrides[i] = material
            hits += 1
    component.set_editor_property('override_materials', overrides)
    return hits


def _add_bands(bp, band_material):
    """Two cylinder bands under Body, attached to upperarm_l / upperarm_r (sockets set on the SCS nodes)."""
    subs = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    lib = unreal.SubobjectDataBlueprintFunctionLibrary
    handles = subs.k2_gather_subobject_data_for_blueprint(bp)
    by_name = {}
    for h in handles:
        o = lib.get_object(subs.k2_find_subobject_data_from_handle(h))
        if o:
            by_name[o.get_name().replace('_GEN_VARIABLE', '')] = h
    added = []
    for side, bone, sign in (('L', 'upperarm_l', 1.0), ('R', 'upperarm_r', -1.0)):
        name = 'TeamBand_' + side
        if name not in by_name:
            params = unreal.AddNewSubobjectParams(parent_handle=by_name['Body'], new_class=unreal.StaticMeshComponent, blueprint_context=bp)
            new_handle, fail = subs.add_new_subobject(params)
            subs.rename_subobject(new_handle, unreal.Text(name))
            added.append(name)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    # SimpleConstructionScript / SCS_Node are not exposed to Python: reach them through the reflected text form
    import re
    scs_path = re.search(r"'([^']+)'", FOL.get_property_as_text(bp, 'SimpleConstructionScript')).group(1)
    scs = unreal.find_object(None, scs_path)
    node_paths = re.findall(r"SCS_Node'([^']+)'", FOL.get_property_as_text(scs, 'AllNodes'))
    nodes = {}
    for p in node_paths:
        n = unreal.find_object(None, p)
        if n:
            nodes[FOL.get_property_as_text(n, 'InternalVariableName')] = n
    for side, bone, sign in (('L', 'upperarm_l', 1.0), ('R', 'upperarm_r', -1.0)):
        comp = _template(PART, 'TeamBand_' + side)
        if 'TeamBand_' + side in nodes:
            FOL.set_property_from_text(nodes['TeamBand_' + side], 'AttachToName', bone)
        comp.set_editor_property('static_mesh', unreal.load_asset('/Engine/BasicShapes/Cylinder'))
        comp.set_editor_property('override_materials', [band_material])
        comp.set_editor_property('relative_location', unreal.Vector(sign * BAND_ALONG_CM, 0.0, 0.0))
        comp.set_editor_property('relative_rotation', unreal.Rotator(roll=0.0, pitch=90.0, yaw=0.0))
        d, hgt = BAND_DIAMETER_CM / 100.0, BAND_HEIGHT_CM / 100.0
        comp.set_editor_property('relative_scale3d', unreal.Vector(d, d, hgt))
        comp.set_collision_profile_name('NoCollision')
        comp.set_editor_property('cast_shadow', False)
        comp.set_editor_property('can_ever_affect_navigation', False)
    return added


def make_part():
    mats = make_materials()
    if not EAL.does_asset_exist(PART):
        EAL.duplicate_asset(SRC_BP, PART)
    bp = unreal.load_asset(PART)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    body = _template(PART, 'Body')
    root = _template(PART, 'Root')
    log = {'body': bool(body), 'root': bool(root)}
    # IK Retargeter anim BP when ue_soldier_retarget.py has built it, the hand-written follower otherwise
    body.set_editor_property('anim_class', unreal.load_class(None, BODY_ANIM_CLASS) or unreal.ForestOpsFollowPoseAnimInstance)
    # MetaHuman assembly sets OnlyTickPoseWhenRendered: a soldier stepping out from behind a tree showed his last
    # pose for a frame, then snapped (third play-test). Body / outfit / helmet always animate; the face (RigLogic) not.
    for name in ('Body', 'SkeletalMesh', 'SkeletalMesh1'):
        comp = _template(PART, name)
        if comp:
            comp.set_editor_property('visibility_based_anim_tick_option',
                                     unreal.VisibilityBasedAnimTickOption.ALWAYS_TICK_POSE_AND_REFRESH_BONES)
    # Lyra's ChildActorComponent resets the part's root transform when it attaches it: scale Body (Face, outfit and
    # helmet are attached under it)
    root.set_editor_property('relative_scale3d', unreal.Vector(1.0, 1.0, 1.0))
    body.set_editor_property('relative_scale3d', unreal.Vector(SCALE, SCALE, SCALE))
    log['hidden_slots'] = _override_slots(_template(PART, 'SkeletalMesh'), OUTFIT_HIDDEN_SLOTS, mats['invisible'])
    log['helmet_slots'] = _override_slots(_template(PART, 'SkeletalMesh1'), HELMET_FIX_SLOTS, mats['plastic'])
    log['bands_added'] = _add_bands(bp, mats['band'])
    log['saved'] = _compile_save(PART)
    body = _template(PART, 'Body')
    log['anim_class_after'] = str(body.get_editor_property('anim_class').get_name()) if body else None
    return log


OUTFIT_LOD_SETTINGS = DIR + '/LODS_ForestSoldierOutfit'
OUTFIT_MESHES = ('/Game/Fab/MetaHuman/Unpacked/ForestSoldier/Clothing/Mason_Outfits',     # uniform, vest, kit: 77k verts
                 '/Game/Fab/MetaHuman/Unpacked/ForestSoldier/Clothing/Mason_Outfits_2')   # helmet + NVG: 48k verts
# (screen size, triangle fraction): the assembled outfit and helmet come with a single LOD, i.e. ~125k skinned
# vertices per soldier at any distance, drawn in the depth, base, velocity and shadow passes (measured -game
# 1080p: RenderVelocities 8.7-12.4 ms, BasePass 7.5-13.6 ms). LOD0 stays for the own soldier seen from the shoulder
# camera (~0.36 of the screen height at 3 m); LOD3 from ~15 m.
OUTFIT_LODS = ((1.0, 1.0), (0.30, 0.35), (0.15, 0.12), (0.07, 0.04))


def outfit_lods():
    if not EAL.does_asset_exist(OUTFIT_LOD_SETTINGS):
        factory = unreal.DataAssetFactory()
        factory.set_editor_property('data_asset_class', unreal.SkeletalMeshLODSettings)
        unreal.AssetToolsHelpers.get_asset_tools().create_asset(OUTFIT_LOD_SETTINGS.split('/')[-1], DIR, unreal.SkeletalMeshLODSettings, factory)
    settings = unreal.load_asset(OUTFIT_LOD_SETTINGS)
    groups = ','.join('(ScreenSize=(Default=%.6f),ReductionSettings=(NumOfTrianglesPercentage=%.6f,NumOfVertPercentage=%.6f))'
                      % (sz, tri, tri) for sz, tri in OUTFIT_LODS)
    FOL.set_property_from_text(settings, 'LODGroups', '(' + groups + ')')
    EAL.save_loaded_asset(settings, False)
    sub = unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem)
    out = {}
    for path in OUTFIT_MESHES:
        mesh = unreal.load_asset(path)
        mesh.set_editor_property('lod_settings', settings)
        ok = sub.regenerate_lod(mesh, len(OUTFIT_LODS), True, False)
        EAL.save_loaded_asset(mesh, False)
        out[path.split('/')[-1]] = (ok, [sub.get_num_verts(mesh, i) for i in range(sub.get_lod_count(mesh))])
        unreal.SystemLibrary.collect_garbage()
    return out


def make_cosmetics():
    if not EAL.does_asset_exist(COSMETICS):
        factory = unreal.BlueprintFactory()
        factory.set_editor_property('parent_class', unreal.LyraControllerComponent_CharacterParts)
        unreal.AssetToolsHelpers.get_asset_tools().create_asset(COSMETICS.split('/')[-1], DIR, unreal.Blueprint, factory)
    bp = unreal.load_asset(COSMETICS)
    cdo = unreal.get_default_object(bp.generated_class())
    part_class = '%s.%s_C' % (PART, PART.split('/')[-1])
    ok = FOL.set_property_from_text(cdo, 'CharacterParts',
                                    '((Part=(PartClass="%s",SocketName="None",CollisionMode=NoCollision)))' % part_class)
    saved = _compile_save(COSMETICS)
    cdo = unreal.get_default_object(unreal.load_asset(COSMETICS).generated_class())
    return {'set': ok, 'saved': saved, 'parts': FOL.get_property_as_text(cdo, 'CharacterParts')}


def patch_experience():
    exp = unreal.load_asset(EXPERIENCE)
    edef = unreal.get_default_object(exp.generated_class())
    cosmetics_class = '%s.%s_C' % (COSMETICS, COSMETICS.split('/')[-1])
    changed = 0
    for action in edef.get_editor_property('actions'):
        if action.get_class().get_name() != 'GameFeatureAction_AddComponents':
            continue
        text = FOL.get_property_as_text(action, 'ComponentList')
        if LYRA_PICKER in text:
            FOL.set_property_from_text(action, 'ComponentList', text.replace(LYRA_PICKER, cosmetics_class))
            changed += 1
    saved = _compile_save(EXPERIENCE)
    return {'replaced': changed, 'saved': saved}


def fix_weapon_anim_instances():
    """Lyra's AN_PlayWeaponMontage plays a montage on the held weapon's anim instance: the FPS Weapon Bundle meshes
    have their own skeletons, so give them a plain UAnimInstance (montage requests are ignored, no 'Accessed None')."""
    done = {}
    for name in ('AR', 'SMG', 'Sniper'):
        path = '/ForestOps/Weapons/%s/B_%s' % (name, name)
        tmpl = unreal.find_object(None, '%s.B_%s_C:SkeletalMesh_GEN_VARIABLE' % (path, name))
        if tmpl:
            tmpl.set_editor_property('anim_class', unreal.AnimInstance)
            done[name] = _compile_save(path)
    return done


def build():
    return {'part': make_part(), 'cosmetics': make_cosmetics(), 'experience': patch_experience(),
            'weapons': fix_weapon_anim_instances()}
