"""ForestOps soldier: Lyra's hidden mannequin -> MetaHuman body through Unreal's IK Retargeter (run in the editor).

Replaces the hand-written pose follower (UForestOpsFollowPoseAnimInstance on the body) with the engine's runtime
retargeting, the setup Epic uses for MetaHumans:

  IK_Mannequin              Lyra's own IK Rig for the UE5 mannequin (source, unchanged)
  IK_ForestSoldier          copy of Epic's MetaHuman IK Rig (/MetaHumanCharacter/.../IK_MH_IKRig: same chain names as
                            IK_Mannequin, one Full Body IK solver, goals on hands and balls of the feet) previewing
                            the Mason body
  RTG_LyraToForestSoldier   IK Retargeter, op stack:
      Scale Source          the body is scaled to the mannequin's height (ue_soldier.SCALE) while the retargeter works
                            in each mesh's own component space: scale the mannequin up by 1/SCALE so the retargeted
                            pose, shrunk back by the body's scale, lands on the mannequin in world space
      Pelvis Motion         pelvis follows the mannequin's
      FK Chains             every chain copies the mannequin's rotations (spine, neck, head, arms, legs, fingers)
      Pole Vector Alignment elbows / knees point where the mannequin's do (before IK: run after IK it would also
                            rotate the hands that IK just placed)
      Run IK Rig            Full Body IK on hands and feet, with a Blend to Source child op putting the goals exactly
                            on the mannequin's hands and feet (position and rotation): Lyra attaches the weapon to the
                            mannequin's hand and plants the mannequin's feet, so the visible hands hold the gun and
                            the visible feet stand on the ground
  ABP_ForestSoldierBody     anim BP of the body: Retarget Pose From Mesh (source = the mannequin, the first skeletal
                            mesh up the attachment chain) -> Output Pose. Parent class UForestOpsBodyAnimInstance
                            orders the evaluation (after the mannequin and after physics, face and outfit after the
                            body) and hands the outfit meshes their own pose copy.

    import sys; sys.path.append('<LyraForest>/Tools/characters'); import ue_soldier_retarget as sr
    await sr.build(call_tool)   # (execute_python) rig + retargeter + anim BP + hook-up on B_ForestSoldierPart
    sr.report()                 # what the assets contain

The retarget pose of the target ("Lyra Grip") turns Mason's hands like the mannequin's reference hands, see
align_hands(). The anim graph node needs the BlueprintToolset (call_tool), the rest is plain editor Python.
"""
import unreal

import ue_soldier

EAL = unreal.EditorAssetLibrary
FOL = unreal.ForestOpsEditorLibrary
SRC = unreal.RetargetSourceOrTarget.SOURCE
TGT = unreal.RetargetSourceOrTarget.TARGET

DIR = '/ForestOps/Characters/Soldier/Rig'
EPIC_MH_RIG = '/MetaHumanCharacter/Animation/Retargeting/IK_MH_IKRig'
LYRA_RIG = '/Game/Characters/Heroes/Mannequin/Rig/IK_Mannequin'
LYRA_MESH = '/Game/Characters/Heroes/Mannequin/Meshes/SKM_Manny'
BODY_MESH = '/Game/Fab/MetaHuman/Unpacked/ForestSoldier/Body/SKM_Mason_BodyMesh'
BODY_SKELETON = '/MetaHumanCharacter/Female/Medium/NormalWeight/Body/metahuman_base_skel'
RIG = DIR + '/IK_ForestSoldier'
RTG = DIR + '/RTG_LyraToForestSoldier'
ABP = DIR + '/ABP_ForestSoldierBody'
BODY_ANIM_PARENT = '/Script/ForestOpsRuntime.ForestOpsBodyAnimInstance'

SOURCE_SCALE = 1.0 / ue_soldier.SCALE        # 174.7 / 162.6: mannequin -> Mason size
LIMBS = ('LeftArm', 'RightArm', 'LeftLeg', 'RightLeg')


def _tools():
    return unreal.AssetToolsHelpers.get_asset_tools()


def make_rig():
    if not EAL.does_asset_exist(RIG):
        EAL.duplicate_asset(EPIC_MH_RIG, RIG)
    rig = unreal.load_asset(RIG)
    c = unreal.IKRigController.get_controller(rig)
    c.set_skeletal_mesh(unreal.load_asset(BODY_MESH))
    EAL.save_loaded_asset(rig, False)
    return {'mesh': c.get_skeletal_mesh().get_path_name(), 'chains': len(c.get_retarget_chains()),
            'goals': [str(g.get_editor_property('goal_name')) for g in c.get_all_goals()]}


def _op(c, type_path, name):
    index = c.add_retarget_op(type_path)
    return str(c.set_op_name(unreal.Name(name), index))


def _settings(c, name):
    return c.get_op_controller(c.get_index_of_op_by_name(name))


def make_retargeter():
    if not EAL.does_asset_exist(RTG):
        _tools().create_asset(RTG.split('/')[-1], DIR, unreal.IKRetargeter, unreal.IKRetargetFactory())
    rtg = unreal.load_asset(RTG)
    source_rig, target_rig = unreal.load_asset(LYRA_RIG), unreal.load_asset(RIG)
    c = unreal.IKRetargeterController.get_controller(rtg)
    c.set_ik_rig(SRC, source_rig)
    c.set_ik_rig(TGT, target_rig)
    c.set_preview_mesh(SRC, unreal.load_asset(LYRA_MESH))
    c.set_preview_mesh(TGT, unreal.load_asset(BODY_MESH))

    c.remove_all_ops()
    names = {
        'scale': _op(c, '/Script/IKRig.IKRetargetScaleSourceOp', 'Scale Source'),
        'pelvis': _op(c, '/Script/IKRig.IKRetargetPelvisMotionOp', 'Pelvis Motion'),
        'fk': _op(c, '/Script/IKRig.IKRetargetFKChainsOp', 'FK Chains'),
        'poles': _op(c, '/Script/IKRig.IKRetargetAlignPoleVectorOp', 'Pole Vector Alignment'),
        'ik': _op(c, '/Script/IKRig.IKRetargetRunIKRigOp', 'Run IK Rig'),
    }
    names['blend'] = _op(c, '/Script/IKRig.IKRetargetBlendToSourceOp', 'Blend to Source')
    c.set_parent_op_by_name(unreal.Name(names['blend']), unreal.Name(names['ik']))
    c.assign_ik_rig_to_all_ops(SRC, source_rig)
    c.assign_ik_rig_to_all_ops(TGT, target_rig)
    c.auto_map_chains(unreal.AutoMapChainType.EXACT, True)

    scale = _settings(c, names['scale'])
    s = scale.get_settings()
    s.set_editor_property('source_scale_factor', SOURCE_SCALE)
    scale.set_settings(s)

    poles = _settings(c, names['poles'])
    s = poles.get_settings()
    chains = []
    for chain in s.get_editor_property('chains_to_align'):
        chain.set_editor_property('enabled', str(chain.get_editor_property('target_chain_name')) in LIMBS)
        chain.set_editor_property('align_alpha', 1.0)
        chains.append(chain)
    s.set_editor_property('chains_to_align', chains)
    poles.set_settings(s)

    blend = _settings(c, names['blend'])
    s = blend.get_settings()
    chains = []
    for chain in s.get_editor_property('chains'):
        on = str(chain.get_editor_property('target_chain_name')) in LIMBS
        chain.set_editor_property('blend_to_source', 1.0 if on else 0.0)
        chain.set_editor_property('translation_alpha', 1.0)
        chain.set_editor_property('rotation_alpha', 1.0)
        chains.append(chain)
    s.set_editor_property('chains', chains)
    blend.set_settings(s)

    align_hands(c)
    EAL.save_loaded_asset(rtg, False)
    return report_retargeter()


RTG_RAGDOLL = DIR + '/RTG_LyraToForestSoldier_Ragdoll'
RAGDOLL_DROPPED_OPS = ('Pole Vector Alignment', 'Blend to Source', 'Run IK Rig')


def make_ragdoll_retargeter():
    """FK-only copy of the retargeter for dead soldiers: a ragdoll's limbs are often straight and fold freely, and
    Full Body IK / pole alignment on that pose gave a different elbow and knee solution from frame to frame (measured:
    elbow direction changing 8x more per frame than the ragdoll's own, i.e. a twitching corpse). Copying the ragdoll's
    rotations moves the body exactly as the physics does; no weapon is held, so nothing needs the hands pinned."""
    if EAL.does_asset_exist(RTG_RAGDOLL):
        EAL.delete_asset(RTG_RAGDOLL)
    EAL.duplicate_asset(RTG, RTG_RAGDOLL)
    rtg = unreal.load_asset(RTG_RAGDOLL)
    c = unreal.IKRetargeterController.get_controller(rtg)
    for name in RAGDOLL_DROPPED_OPS:
        index = c.get_index_of_op_by_name(unreal.Name(name))
        if index >= 0:
            c.remove_retarget_op(index)
    EAL.save_loaded_asset(rtg, False)
    return [str(c.get_op_name(i)) for i in range(c.get_num_retarget_ops())]


GRIP_POSE = 'Lyra Grip'
HAND_BONES = ('hand_l', 'hand_r')


def _qmul(a, b):
    """Hamilton product a * b of (x, y, z, w) tuples, same order as FQuat::operator*."""
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def _q(transform):
    r = transform.rotation
    return (r.x, r.y, r.z, r.w)


def align_hands(c):
    """Target retarget pose with the hands turned like the mannequin's reference hands.

    Joint positions of the two reference poses agree within 1-3 cm (after Scale Source) and joint rotations within
    3 degrees, except the wrists: Mason's reference hands are turned 21 degrees from the mannequin's. The hand joints
    are oriented the same way relative to the fingers on both skeletons (metacarpals within 5-15 degrees), so that is
    a difference of pose, not of joint axes. FK and IK retarget rotations relative to the retarget poses, so left
    alone Mason's hands would stay 21 degrees off the mannequin's - off the grip of the weapon Lyra attaches to the
    mannequin's hand. The offset is local (retarget pose = reference local rotation * offset), so
    offset = target reference global^-1 * source reference global."""
    source = unreal.IKRigController.get_controller(unreal.load_asset(LYRA_RIG))
    target = unreal.IKRigController.get_controller(unreal.load_asset(RIG))
    poses = [str(p) for p in c.get_retarget_poses(TGT).keys()]
    if GRIP_POSE not in poses:
        c.create_retarget_pose(unreal.Name(GRIP_POSE), TGT)
    c.set_current_retarget_pose(unreal.Name(GRIP_POSE), TGT)
    offsets = {}
    for bone in HAND_BONES:
        qs = _q(source.get_ref_pose_transform_of_bone(bone))
        qt = _q(target.get_ref_pose_transform_of_bone(bone))
        qt_inv = (-qt[0], -qt[1], -qt[2], qt[3])
        d = _qmul(qt_inv, qs)
        c.set_rotation_offset_for_retarget_pose_bone(unreal.Name(bone), unreal.Quat(d[0], d[1], d[2], d[3]), TGT)
        offsets[bone] = d
    return offsets


BT = 'BlueprintToolsets.BlueprintToolset.'
# IK at every LOD (-1): from the shoulder camera the player's own soldier already renders the MetaHuman body at LOD 2,
# and without IK the hands sit 3-4 cm off the weapon (FK retarget alone, measured in PIE)
LOD_THRESHOLD_FOR_IK = -1


async def make_anim_bp(call_tool, parent_class=None):
    """ABP_ForestSoldierBody: Retarget Pose From Mesh -> Output Pose. Needs the editor's BlueprintToolset (call_tool
    of execute_python), since anim graph nodes cannot be created from the Python API."""
    parent = parent_class or unreal.load_class(None, BODY_ANIM_PARENT) or unreal.AnimInstance
    if not EAL.does_asset_exist(ABP):
        factory = unreal.AnimBlueprintFactory()
        factory.set_editor_property('target_skeleton', unreal.load_asset(BODY_SKELETON))
        factory.set_editor_property('parent_class', parent)
        factory.set_editor_property('preview_skeletal_mesh', unreal.load_asset(BODY_MESH))
        _tools().create_asset(ABP.split('/')[-1], DIR, unreal.AnimBlueprint, factory)
    bp = unreal.load_asset(ABP)
    graphs = await call_tool(BT + 'ListGraphs', blueprint={'refPath': bp.get_path_name()})
    anim_graph = [g for g in graphs if g['refPath'].replace(':', '.').split('.')[-1] == 'AnimGraph'][0]

    async def find(node_class):
        found = await call_tool(BT + 'FindNodes', graph=anim_graph, nodeClass={'refPath': node_class})
        return found

    retarget = await find('/Script/IKRigDeveloper.AnimGraphNode_RetargetPoseFromMesh')
    if not retarget:
        types = await call_tool(BT + 'FindNodeTypes', graph=anim_graph, typeIdFilter='|RetargetPoseFromMesh')
        type_id = [t for t in types if t.endswith('|RetargetPoseFromMesh')][0]      # 'Misc.|RetargetPoseFromMesh'
        created = await call_tool(BT + 'CreateNode', graph=anim_graph, typeId=type_id, pos={'x': -400, 'y': 0})
        retarget = [created]
    root = (await find('/Script/AnimGraph.AnimGraphNode_Root'))[0]
    node = unreal.find_object(None, retarget[0]['refPath'])
    FOL.set_property_from_text(node, 'Node', '(RetargetFrom=ParentSkeletalMeshComponent,IKRetargeterAsset="%s",LODThresholdForIK=%d)'
                               % (RTG + '.' + RTG.split('/')[-1], LOD_THRESHOLD_FOR_IK))

    infos = await call_tool(BT + 'GetNodeInfos', nodes=[retarget[0], root])
    pose_out = [p for p in infos[0]['outputPins'] if p['name'] == 'Pose'][0]
    result_in = [p for p in infos[1]['inputPins'] if p['name'] == 'Result'][0]
    if not result_in['connectedPins']:
        await call_tool(BT + 'ConnectPins', outputPin=pose_out['pinId'], inputPin=result_in['pinId'])
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    EAL.save_loaded_asset(bp, False)
    infos = await call_tool(BT + 'GetNodeInfos', nodes=[retarget[0], root])
    return {'parent': (parent.static_class() if isinstance(parent, type) else parent).get_name(),
            'node': FOL.get_property_as_text(node, 'Node')[:600],
            'retarget_pins': [(p['name'], len(p['connectedPins'])) for p in infos[0]['inputPins'] + infos[0]['outputPins']],
            'root_pins': [(p['name'], len(p['connectedPins'])) for p in infos[1]['inputPins']]}


RAGDOLL_WARM_ALPHA = 0.001     # alive: keeps the FK-only node evaluated (its processor initialised, its pose current)
RAGDOLL_BLEND_SPEED = 6.0      # per second: alive -> ragdoll weight in ~0.17 s


async def make_ragdoll_switch(call_tool):
    """Anim graph: Blend(A = IK retarget, B = FK-only ragdoll retarget, Alpha = RagdollBlend) -> Output Pose.
    Event graph: RagdollBlend moves to 1 while the mannequin simulates physics (dead soldier), else stays at
    RAGDOLL_WARM_ALPHA. A Blend Poses by bool would evaluate the ragdoll node for the first time on the frame of the
    death; a retarget node outputs the reference pose (A-pose) until its first evaluation has a source pose, so the
    body would flash towards the A-pose for one frame. The tiny weight keeps that node ready at a negligible cost."""
    bp_path = ABP + '.' + ABP.split('/')[-1]
    graphs = await call_tool(BT + 'ListGraphs', blueprint={'refPath': bp_path})
    g = {x['refPath'].replace(':', '.').split('.')[-1]: x for x in graphs}
    ev_graph, anim_graph = g['EventGraph'], g['AnimGraph']

    async def find(graph, node_class):
        return await call_tool(BT + 'FindNodes', graph=graph, nodeClass={'refPath': node_class})

    async def create(graph, type_id, x, y, declaring=None):
        args = dict(graph=graph, typeId=type_id, pos={'x': x, 'y': y})
        if declaring:
            args['declaringClass'] = {'refPath': declaring}
        return await call_tool(BT + 'CreateNode', **args)

    async def pins(node):
        info = (await call_tool(BT + 'GetNodeInfos', nodes=[node]))[0]
        out = {('in', p['name']): p for p in info['inputPins']}
        out.update({('out', p['name']): p for p in info['outputPins']})
        return out

    async def connect(a, a_pin, b, b_pin):
        pa, pb = await pins(a), await pins(b)
        await call_tool(BT + 'ConnectPins', outputPin=pa[('out', a_pin)]['pinId'], inputPin=pb[('in', b_pin)]['pinId'])

    async def set_pin(node, name, value):
        await call_tool(BT + 'SetPinValue', pin=(await pins(node))[('in', name)]['pinId'], value=value)

    if await find(anim_graph, '/Script/AnimGraph.AnimGraphNode_TwoWayBlend'):
        return 'already there'

    # anim graph
    root = (await find(anim_graph, '/Script/AnimGraph.AnimGraphNode_Root'))[0]
    alive = (await find(anim_graph, '/Script/IKRigDeveloper.AnimGraphNode_RetargetPoseFromMesh'))[0]
    root_pins, alive_pins = await pins(root), await pins(alive)
    for linked in root_pins[('in', 'Result')]['connectedPins']:
        await call_tool(BT + 'DisconnectPins', outputPin=linked, inputPin=root_pins[('in', 'Result')]['pinId'])
    types = await call_tool(BT + 'FindNodeTypes', graph=anim_graph, typeIdFilter='|RetargetPoseFromMesh')
    ragdoll = await create(anim_graph, [t for t in types if t.endswith('|RetargetPoseFromMesh')][0], -400, 250)
    FOL.set_property_from_text(unreal.find_object(None, ragdoll['refPath']), 'Node',
                               '(RetargetFrom=ParentSkeletalMeshComponent,IKRetargeterAsset="%s")'
                               % (RTG_RAGDOLL + '.' + RTG_RAGDOLL.split('/')[-1]))
    blend = await create(anim_graph, 'Animation|Blends|TwoWayBlend', -120, 60)
    alpha_get = await create(anim_graph, 'Variables|Body|GetRagdollBlend', -400, 420)
    await connect(alive, 'Pose', blend, 'A')
    await connect(ragdoll, 'Pose', blend, 'B')
    await connect(alpha_get, 'RagdollBlend', blend, 'Alpha')
    await connect(blend, 'Pose', root, 'Result')

    # event graph: RagdollBlend = FInterpToConstant(RagdollBlend, mannequin ragdoll ? 1 : warm, dt, speed)
    event = await call_tool(BT + 'AddEvent', blueprint={'refPath': bp_path}, eventName='BlueprintUpdateAnimation',
                            position={'x': 0, 'y': 0})
    source = await create(ev_graph, 'Body|GetSourceMesh', 0, 200)
    valid = await create(ev_graph, 'Utilities|IsValid', 250, 0)          # the exec macro (Is Valid / Is Not Valid)
    physics = await create(ev_graph, 'Physics|IsSimulatingPhysics', 250, 350)
    select = await create(ev_graph, 'Math|Float|SelectFloat', 500, 350)
    current = await create(ev_graph, 'Variables|Body|GetRagdollBlend', 500, 520)
    interp = await create(ev_graph, 'Math|Interpolation|FInterptoConstant', 750, 350)
    setter = await create(ev_graph, 'Variables|Body|SetRagdollBlend', 1000, 0)
    await connect(event, 'then', valid, 'exec')
    await connect(source, 'ReturnValue', valid, 'InputObject')
    await connect(source, 'ReturnValue', physics, 'self')
    await set_pin(physics, 'BoneName', 'pelvis')
    await connect(physics, 'ReturnValue', select, 'bPickA')
    await set_pin(select, 'A', '1.0')
    await set_pin(select, 'B', str(RAGDOLL_WARM_ALPHA))
    await connect(current, 'RagdollBlend', interp, 'Current')
    await connect(select, 'ReturnValue', interp, 'Target')
    await connect(event, 'DeltaTimeX', interp, 'DeltaTime')
    await set_pin(interp, 'InterpSpeed', str(RAGDOLL_BLEND_SPEED))
    await connect(valid, 'Is Valid', setter, 'execute')
    await connect(interp, 'ReturnValue', setter, 'RagdollBlend')

    bp = unreal.load_asset(ABP)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    cdo = unreal.get_default_object(bp.generated_class())
    cdo.set_editor_property('ragdoll_blend', RAGDOLL_WARM_ALPHA)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    EAL.save_loaded_asset(bp, False)
    return {'status': FOL.get_property_as_text(bp, 'Status'),
            'ragdoll_blend_default': unreal.get_default_object(bp.generated_class()).get_editor_property('ragdoll_blend')}


FINGER_TIPS = ('thumb_03', 'index_03', 'middle_03', 'ring_03', 'pinky_03')


async def force_animate_fingers(call_tool):
    """Sockets on the finger tips of the body mesh (bForceAlwaysAnimated, the default): a mesh only evaluates the bones
    its current LOD needs, and the Mason body drops index, ring and pinky (and metacarpals) from LOD 1 on - Lyra's Low
    preset (r.SkeletalMeshLODBias 2) already shows the player's own soldier at LOD 2. The outfit copies the body's pose,
    so its gloves need those fingers evaluated to close around the weapon."""
    mesh = unreal.load_asset(BODY_MESH)
    added, state = [], {}
    for side in ('l', 'r'):
        for tip in FINGER_TIPS:
            bone = '%s_%s' % (tip, side)
            name = 'AlwaysAnimated_' + bone
            if not mesh.find_socket(name):
                await call_tool('EditorToolset.SkeletalMeshToolset.AddSocket', mesh={'refPath': mesh.get_path_name()},
                                socketName=name, boneName=bone)
                added.append(name)
            socket = mesh.find_socket(name)
            state[name] = socket.get_editor_property('force_always_animated') if socket else None
    EAL.save_loaded_asset(mesh, False)
    return {'added': added, 'always_animated': state}


def hook_up():
    """Parent the anim BP to UForestOpsBodyAnimInstance (C++, ForestOpsRuntime) and give it to the part's Body."""
    bp = unreal.load_asset(ABP)
    parent = unreal.load_class(None, BODY_ANIM_PARENT)
    if not parent:
        raise RuntimeError('build ForestOpsRuntime first: %s missing' % BODY_ANIM_PARENT)
    unreal.BlueprintEditorLibrary.reparent_blueprint(bp, parent)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    EAL.save_loaded_asset(bp, False)
    part = unreal.load_asset(ue_soldier.PART)
    unreal.BlueprintEditorLibrary.compile_blueprint(part)
    body = ue_soldier._template(ue_soldier.PART, 'Body')
    body.set_editor_property('anim_class', unreal.load_class(None, ue_soldier.BODY_ANIM_CLASS))
    saved = ue_soldier._compile_save(ue_soldier.PART)
    body = ue_soldier._template(ue_soldier.PART, 'Body')
    return {'abp_parent': FOL.get_property_as_text(unreal.load_asset(ABP), 'ParentClass'),
            'body_anim_class': body.get_editor_property('anim_class').get_path_name(), 'saved': saved}


async def build(call_tool):
    return {'rig': make_rig(), 'retargeter': make_retargeter(), 'ragdoll_retargeter': make_ragdoll_retargeter(),
            'anim_bp': await make_anim_bp(call_tool), 'fingers': await force_animate_fingers(call_tool),
            'hook_up': hook_up(), 'ragdoll_switch': await make_ragdoll_switch(call_tool)}


def report_retargeter():
    rtg = unreal.load_asset(RTG)
    c = unreal.IKRetargeterController.get_controller(rtg)
    ops = []
    for i in range(c.get_num_retarget_ops()):
        n = c.get_op_name(i)
        ops.append('%s [%s] parent=%s on=%s' % (n, c.get_op_type_by_name(n).split('.')[-1], c.get_parent_op_by_name(n),
                                                c.get_retarget_op_enabled(i)))
    out = {'ops': ops, 'chain_map': {str(k): str(v) for k, v in c.get_chain_map().items()}}
    for name, field in (('Scale Source', 'source_scale_factor'), ):
        out[name] = _settings(c, name).get_settings().get_editor_property(field)
    out['poles_on'] = [str(ch.get_editor_property('target_chain_name')) for ch in
                       _settings(c, 'Pole Vector Alignment').get_settings().get_editor_property('chains_to_align')
                       if ch.get_editor_property('enabled')]
    out['blend_to_source'] = {str(ch.get_editor_property('target_chain_name')): ch.get_editor_property('blend_to_source')
                              for ch in _settings(c, 'Blend to Source').get_settings().get_editor_property('chains')}
    out['target_pose'] = str(c.get_current_retarget_pose_name(TGT))
    out['target_pose_offsets'] = {str(k): str(v) for k, v in
                                  c.get_retarget_pose_bone_rotation_offsets(c.get_current_retarget_pose_name(TGT), TGT).items()}
    out['validation'] = str(c.validate_retargeter())
    return out


def report():
    rig = unreal.IKRigController.get_controller(unreal.load_asset(RIG))
    return {'rig_mesh': rig.get_skeletal_mesh().get_path_name(), 'retargeter': report_retargeter()}
