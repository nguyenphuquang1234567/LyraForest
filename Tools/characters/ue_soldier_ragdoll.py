"""ForestOps soldier ragdoll: a physics asset and a death that read as a body, not a plastic doll (run in the editor).

What Lyra's death did (B_Hero_Default + PA_Mannequin), measured on the assets:
  - Ragdoll() gives the PELVIS ALONE a velocity change of (running velocity + 500 cm/s along it): a soldier shot
    while running had his pelvis yanked to ~11 m/s while the limbs hung back - stretched and flung like a doll;
  - knees: the twist limit (the knee's hinge) is +-60 deg around the STRAIGHT leg, so a corpse could bend its knees
    60 deg backwards (and forwards only 60); elbows bent 40 deg backwards. Epic's own MetaHuman physics asset
    (PHYS_Mason) has the same twist axes but rotates the knee frame so the straight leg sits at -54 deg: 6 deg of
    hyper-extension, 114 of flexion;
  - spine and neck joints 10 deg each: the torso fell like a board;
  - angular damping 0.01, no cap on the depenetration velocity (bodies sunk into the complex collision of logs and
    rocks were shot out at any speed).

    import sys; sys.path.append('<LyraForest>/Tools/characters'); import ue_soldier_ragdoll as rd
    rd.make_physics_asset()          # PA_ForestSoldier (copy of PA_Mannequin, edited)
    rd.assign()                      # B_Hero_Forest's mesh uses it (not while PIE runs: Blueprint compile)
    await rd.override_ragdoll(call_tool)   # B_Hero_Forest.Ragdoll keeps the body's momentum, no pelvis kick
"""
import math
import re

import unreal

EAL = unreal.EditorAssetLibrary
FOL = unreal.ForestOpsEditorLibrary
LYRA_PA = '/Game/Characters/Heroes/Mannequin/Rig/PA_Mannequin'
LYRA_RIG = '/Game/Characters/Heroes/Mannequin/Rig/IK_Mannequin'      # reference pose of SK_Mannequin
PA = '/ForestOps/Characters/Soldier/Rig/PA_ForestSoldier'
HERO = '/ForestOps/Characters/B_Hero_Forest'

# twist (hinge) angle of the STRAIGHT reference limb inside the +-limit, same convention and axes as PHYS_Mason
HINGES = {'calf_l': (-55.0, 60.0), 'calf_r': (-55.0, 60.0),           # knees: 5 deg hyper-extension, 115 flexion
          'lowerarm_l': (-62.0, 70.0), 'lowerarm_r': (62.0, 70.0)}    # elbows: 8 deg hyper-extension, 132 flexion
# swing1, swing2, twist limits (deg)
SPINE = {'spine_02': (15.0, 15.0, 12.0), 'spine_03': (15.0, 15.0, 12.0), 'spine_04': (15.0, 15.0, 12.0),
         'spine_05': (15.0, 15.0, 12.0), 'neck_01': (15.0, 15.0, 20.0), 'neck_02': (15.0, 15.0, 20.0)}
ANGULAR_DAMPING = 0.3
LINEAR_DAMPING = 0.05
MAX_DEPENETRATION = 100.0      # cm/s


def _vec(text, key):
    m = re.search(key + r'=\(X=([-\d.e]+),Y=([-\d.e]+),Z=([-\d.e]+)\)', text)
    return unreal.Vector(float(m.group(1)), float(m.group(2)), float(m.group(3)))


def _fmt(v):
    return '(X=%.6f,Y=%.6f,Z=%.6f)' % (v.x, v.y, v.z)


def _rot(q, v):
    return unreal.MathLibrary.quat_rotate_vector(q, v)


def _unrot(q, v):
    return unreal.MathLibrary.quat_rotate_vector(unreal.Quat(-q.x, -q.y, -q.z, q.w), v)


def _dot(a, b):
    return a.x * b.x + a.y * b.y + a.z * b.z


def _cross(a, b):
    return unreal.Vector(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x)


def _about(v, k, angle_deg):
    """Rodrigues: v rotated about unit axis k."""
    a = math.radians(angle_deg)
    kxv = _cross(k, v)
    kv = _dot(k, v)
    return unreal.Vector(v.x * math.cos(a) + kxv.x * math.sin(a) + k.x * kv * (1 - math.cos(a)),
                         v.y * math.cos(a) + kxv.y * math.sin(a) + k.y * kv * (1 - math.cos(a)),
                         v.z * math.cos(a) + kxv.z * math.sin(a) + k.z * kv * (1 - math.cos(a)))


def _templates(pa):
    return [unreal.find_object(None, p) for p in
            re.findall(r"PhysicsConstraintTemplate'([^']+)'", FOL.get_property_as_text(pa, 'ConstraintSetup'))]


def _bodies(pa):
    return [unreal.find_object(None, p) for p in
            re.findall(r"SkeletalBodySetup'([^']+)'", FOL.get_property_as_text(pa, 'SkeletalBodySetups'))]


def twist_at_reference(pa_path=PA, rig_path=LYRA_RIG):
    """Twist angle of each hinge (child frame vs parent frame about the twist axis) in the reference pose."""
    rig = unreal.IKRigController.get_controller(unreal.load_asset(rig_path))
    out = {}
    for tmpl in _templates(unreal.load_asset(pa_path)):
        t = FOL.get_property_as_text(tmpl, 'DefaultInstance')
        joint = re.search(r'JointName="([^"]+)"', t).group(1)
        if joint not in HINGES:
            continue
        q1 = rig.get_ref_pose_transform_of_bone(re.search(r'ConstraintBone1="([^"]+)"', t).group(1)).rotation
        q2 = rig.get_ref_pose_transform_of_bone(re.search(r'ConstraintBone2="([^"]+)"', t).group(1)).rotation
        p1, s1 = _rot(q1, _vec(t, 'PriAxis1')), _rot(q1, _vec(t, 'SecAxis1'))
        s2 = _rot(q2, _vec(t, 'SecAxis2'))
        out[joint] = (round(math.degrees(math.atan2(_dot(_cross(s2, s1), p1), _dot(s2, s1))), 1),
                      re.search(r'TwistLimitDegrees=([\d.]+)', t).group(1))
    return out


def make_physics_asset():
    if EAL.does_asset_exist(PA):
        EAL.delete_asset(PA)
    EAL.duplicate_asset(LYRA_PA, PA)
    pa = unreal.load_asset(PA)
    rig = unreal.IKRigController.get_controller(unreal.load_asset(LYRA_RIG))
    for tmpl in _templates(pa):
        t = FOL.get_property_as_text(tmpl, 'DefaultInstance')
        joint = re.search(r'JointName="([^"]+)"', t).group(1)
        new = t
        if joint in HINGES:
            target, limit = HINGES[joint]
            q1 = rig.get_ref_pose_transform_of_bone(re.search(r'ConstraintBone1="([^"]+)"', t).group(1)).rotation
            q2 = rig.get_ref_pose_transform_of_bone(re.search(r'ConstraintBone2="([^"]+)"', t).group(1)).rotation
            p1, s1 = _rot(q1, _vec(t, 'PriAxis1')), _rot(q1, _vec(t, 'SecAxis1'))
            # parent frame: twist axis aligned with the child's, secondary axis turned so the straight reference
            # limb reads `target` degrees of twist
            s2 = _about(s1, p1, -target)
            new = re.sub(r'PriAxis2=\([^)]*\)', 'PriAxis2=' + _fmt(_unrot(q2, p1)), new)
            new = re.sub(r'SecAxis2=\([^)]*\)', 'SecAxis2=' + _fmt(_unrot(q2, s2)), new)
            new = re.sub(r'TwistLimitDegrees=[\d.]+', 'TwistLimitDegrees=%.6f' % limit, new)
        elif joint in SPINE:
            s1, s2, tw = SPINE[joint]
            new = re.sub(r'Swing1LimitDegrees=[\d.]+', 'Swing1LimitDegrees=%.6f' % s1, new)
            new = re.sub(r'Swing2LimitDegrees=[\d.]+', 'Swing2LimitDegrees=%.6f' % s2, new)
            new = re.sub(r'TwistLimitDegrees=[\d.]+', 'TwistLimitDegrees=%.6f' % tw, new)
        if new != t:
            FOL.set_property_from_text(tmpl, 'DefaultInstance', new)
    for body in _bodies(pa):
        t = FOL.get_property_as_text(body, 'DefaultInstance')
        new = re.sub(r'AngularDamping=[\d.]+', 'AngularDamping=%.6f' % ANGULAR_DAMPING, t)
        extra = ',LinearDamping=%.6f,bOverrideMaxDepenetrationVelocity=True,MaxDepenetrationVelocity=%.6f' \
                % (LINEAR_DAMPING, MAX_DEPENETRATION)
        new = new[:-1] + extra + ')'
        FOL.set_property_from_text(body, 'DefaultInstance', new)
    EAL.save_loaded_asset(pa, False)
    return report()


# The ragdoll bodies were Lyra's thin mannequin's; the soldier wears a plate carrier, a helmet with NVG and a backpack
# whose back face sits 41 cm (Mason) = 38 cm (mannequin scale) behind the spine. A corpse lying on its back rested
# its capsules on the ground while ~30 cm of backpack (and the helmet) went into it: the body sank into the map.
GEAR_RADIUS = {'pelvis': 15.5, 'spine_02': 14.0, 'spine_03': 13.8, 'spine_04': 15.0, 'spine_05': 16.2,
               'head': 12.8, 'upperarm_l': 8.0, 'upperarm_r': 8.0, 'lowerarm_l': 6.6, 'lowerarm_r': 6.6,
               'thigh_l': 10.3, 'thigh_r': 10.3, 'calf_l': 9.0, 'calf_r': 9.0}
BOOT = {'X': 1.15, 'Y': 1.08, 'Z': 1.15}                  # foot boxes (full extents) for boots
BACKPACK_CENTER = unreal.Vector(0.0, -25.0, 130.0)        # mannequin component space: behind the back
BACKPACK_SIZE = (36.0, 26.0, 48.0)                       # width (X), depth (Y), height (Z) in the same space


def _scale_number(text, key, value):
    return re.sub(key + r'=[-\d.]+', '%s=%.6f' % (key, value), text, count=1)


async def fit_gear(call_tool):
    """Bodies fitted to the equipped soldier + a backpack box; depenetration back to the engine default."""
    if _pie_running():
        raise RuntimeError('PIE is running')
    pa = unreal.load_asset(PA)
    rig = unreal.IKRigController.get_controller(unreal.load_asset(LYRA_RIG))
    changed = {}
    for body in _bodies(pa):
        bone = str(body.get_editor_property('bone_name'))
        geom = FOL.get_property_as_text(body, 'AggGeom')
        new = geom
        if bone in GEAR_RADIUS and 'SphylElems' in geom:
            new = _scale_number(new, 'Radius', GEAR_RADIUS[bone])
        if bone.startswith('foot_') and 'BoxElems' in geom:
            for axis, k in BOOT.items():
                m = re.search(r',%s=([\d.]+)' % axis, new)
                if m:
                    new = new.replace(m.group(0), ',%s=%.6f' % (axis, float(m.group(1)) * k), 1)
        if new != geom:
            FOL.set_property_from_text(body, 'AggGeom', new)
            changed[bone] = re.search(r'Radius=([\d.]+)', new).group(1)[:5] if 'Radius' in new else 'boots'
        inst = FOL.get_property_as_text(body, 'DefaultInstance')
        if 'bOverrideMaxDepenetrationVelocity=True' in inst:
            FOL.set_property_from_text(body, 'DefaultInstance',
                                       inst.replace('bOverrideMaxDepenetrationVelocity=True', 'bOverrideMaxDepenetrationVelocity=False'))
    # backpack: a box on spine_04, axes aligned with the mannequin's component axes in the reference pose
    ref = rig.get_ref_pose_transform_of_bone('spine_04')
    inv = unreal.Quat(-ref.rotation.x, -ref.rotation.y, -ref.rotation.z, ref.rotation.w)
    local = unreal.MathLibrary.quat_rotate_vector(inv, BACKPACK_CENTER - ref.translation)
    local_rot = inv.rotator()
    await call_tool('PhysicsToolsets.PhysicsAssetToolset.SetBox', physicsAsset={'refPath': pa.get_path_name()},
                    boneName='spine_04', shapeName='backpack', center={'x': local.x, 'y': local.y, 'z': local.z},
                    rotation={'pitch': local_rot.pitch, 'yaw': local_rot.yaw, 'roll': local_rot.roll},
                    extentX=BACKPACK_SIZE[0], extentY=BACKPACK_SIZE[1], extentZ=BACKPACK_SIZE[2])
    EAL.save_loaded_asset(pa, False)
    shapes = await call_tool('PhysicsToolsets.PhysicsAssetToolset.GetBodyShapes', physicsAsset={'refPath': pa.get_path_name()},
                             boneName='spine_04')
    return {'radii': changed, 'spine_04_shapes': [(s['shapeName'], s['shapeType'], round(s.get('radius', 0), 1),
                                                   [round(s['center'][k], 1) for k in 'xyz']) for s in shapes]}


def _pie_running():
    return bool(unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world())


def assign():
    """B_Hero_Forest's mesh (Lyra's hidden mannequin) simulates and takes hits with PA_ForestSoldier."""
    if _pie_running():
        raise RuntimeError('PIE is running: Blueprint compiles fail during PIE')
    bp = unreal.load_asset(HERO)
    mesh = unreal.get_default_object(bp.generated_class()).get_editor_property('mesh')
    mesh.set_editor_property('physics_asset_override', unreal.load_asset(PA))
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    saved = EAL.save_loaded_asset(bp, False)
    mesh = unreal.get_default_object(unreal.load_asset(HERO).generated_class()).get_editor_property('mesh')
    return {'saved': saved, 'physics_asset_override': mesh.get_editor_property('physics_asset_override').get_path_name(),
            'status': FOL.get_property_as_text(bp, 'Status')}


RAGDOLL_DSL = """(fn `Ragdoll`
  (bind _mesh (`self.Mesh`))
  (`PrimitiveComponent.SetCollisionProfileName` _mesh "Ragdoll" true)
  (`SkeletalMeshComponent.SetAllBodiesBelowSimulatePhysics` _mesh (`self.RagdollImpulseBone`) true true)
  (`SkeletalMeshComponent.SetAllPhysicsLinearVelocity` _mesh (`CharacterMovementComponent.GetLastUpdateVelocity` (`self.CharacterMovement`)) false))
"""


async def override_ragdoll(call_tool):
    """B_Hero_Forest overrides Lyra's Ragdoll(): every body keeps the soldier's velocity (momentum), instead of the
    pelvis alone getting (velocity + 500 cm/s along it) as a velocity change."""
    if _pie_running():
        raise RuntimeError('PIE is running: Blueprint compiles fail during PIE')
    path = HERO + '.' + HERO.split('/')[-1]
    await call_tool('BlueprintToolsets.BlueprintToolset.AddFunctionGraph', blueprint={'refPath': path}, graphName='Ragdoll')
    read = await call_tool('BlueprintToolsets.BlueprintDslToolset.Read', assetPath=path, scope='Ragdoll')
    write = await call_tool('BlueprintToolsets.BlueprintDslToolset.Edit', assetPath=path, scope='Ragdoll',
                            revision=read['revision'], edits=[{'oldString': read['dsl'], 'newString': RAGDOLL_DSL}])
    bp = unreal.load_asset(HERO)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    saved = EAL.save_loaded_asset(bp, False)
    after = await call_tool('BlueprintToolsets.BlueprintDslToolset.Read', assetPath=path, scope='Ragdoll')
    return {'saved': saved, 'status': FOL.get_property_as_text(bp, 'Status'), 'dsl': after['dsl'],
            'warnings': write.get('warnings', [])}


def report():
    pa = unreal.load_asset(PA)
    body = FOL.get_property_as_text(_bodies(pa)[0], 'DefaultInstance')
    spine = {}
    for tmpl in _templates(pa):
        t = FOL.get_property_as_text(tmpl, 'DefaultInstance')
        joint = re.search(r'JointName="([^"]+)"', t).group(1)
        if joint in SPINE:
            spine[joint] = [re.search(k + r'=([\d.]+)', t).group(1)[:5] for k in
                            ('Swing1LimitDegrees', 'Swing2LimitDegrees', 'TwistLimitDegrees')]
    return {'hinges_twist_at_ref_and_limit': twist_at_reference(),
            'spine_neck_limits': spine,
            'body0': {k: (re.search(k + r'=([^,)]+)', body).group(1) if re.search(k + r'=([^,)]+)', body) else None)
                      for k in ('AngularDamping', 'LinearDamping', 'bOverrideMaxDepenetrationVelocity',
                                'MaxDepenetrationVelocity', 'bUseCCD')}}


# --- Corpse twitch (play-test, fourth round): bodies of the same ragdoll that are not joined by a constraint still
# collide with each other. With the gear-sized shapes (fit_gear) many of them overlap in the reference pose - spine_04 /
# spine_02 by 13 cm, pelvis / spine_03 12, spine_03 / spine_05 8.6, neck_01 / head 8.1, spine_05 / upper arms 5.8, ... -
# so the solver pushes them apart every step while the joints pull them back: the corpse jerks while falling and
# then creeps forever, never sleeping (measured: awake 100 % for 5 s, 0.5-1 mm per frame). Unreal's fix is to disable
# collision for those pairs (PhysicsAsset CollisionDisableTable), which Python cannot reach; a constraint with every
# linear and angular motion FREE and Disable Collision set has the same effect and no other: it adds no force.

def _shape_prims(pa_path, shapes_by_bone, rig):
    prims = []
    for bone, shapes in shapes_by_bone.items():
        tf = rig.get_ref_pose_transform_of_bone(bone)
        for s in shapes:
            r = s['rotation']
            q = tf.rotation * unreal.Rotator(roll=r['roll'], pitch=r['pitch'], yaw=r['yaw']).quaternion()
            c = tf.transform_location(unreal.Vector(s['center']['x'], s['center']['y'], s['center']['z']))
            if s['shapeType'] == 'Capsule':
                ax = q.rotate_vector(unreal.Vector(0, 0, 1)) * (s['length'] / 2.0)
                prims.append((bone, 'cap', c - ax, c + ax, s['radius'], None, None))
            elif s['shapeType'] == 'Sphere':
                prims.append((bone, 'cap', c, c, s['radius'], None, None))
            elif s['shapeType'] == 'Box':
                prims.append((bone, 'box', c, c, 0.0, q, (s['extentX'] / 2.0, s['extentY'] / 2.0, s['extentZ'] / 2.0)))
    return prims


def _seg_dist(p1, q1, p2, q2):
    best = 1e9
    for i in range(13):
        a = p1 + (q1 - p1) * (i / 12.0)
        d = q2 - p2
        n = d.dot(d)
        t = 0.0 if n < 1e-9 else max(0.0, min(1.0, (a - p2).dot(d) / n))
        best = min(best, (a - (p2 + d * t)).length())
    return best


def _point_box(p, c, q, e):
    lp = q.unrotate_vector(p - c)
    dx, dy, dz = abs(lp.x) - e[0], abs(lp.y) - e[1], abs(lp.z) - e[2]
    return math.sqrt(max(dx, 0) ** 2 + max(dy, 0) ** 2 + max(dz, 0) ** 2) + min(max(dx, dy, dz), 0.0)


async def self_overlaps(call_tool, pa_path=PA, margin=0.0):
    """Pairs of bodies that collide with each other (no constraint between them) and overlap in the reference pose."""
    ref = pa_path + '.' + pa_path.split('/')[-1]
    rig = unreal.IKRigController.get_controller(unreal.load_asset(LYRA_RIG))
    names = await call_tool('PhysicsToolsets.PhysicsAssetToolset.GetBodyNames', physicsAsset={'refPath': ref})
    cons = await call_tool('PhysicsToolsets.PhysicsAssetToolset.GetConstraints', physicsAsset={'refPath': ref})
    joined = set(frozenset((c['bone1Name'], c['bone2Name'])) for c in cons)
    shapes = {}
    for b in names:
        shapes[b] = await call_tool('PhysicsToolsets.PhysicsAssetToolset.GetBodyShapes', physicsAsset={'refPath': ref}, boneName=b)
    prims = _shape_prims(pa_path, shapes, rig)
    worst = {}
    for i in range(len(prims)):
        for j in range(i + 1, len(prims)):
            a, b = prims[i], prims[j]
            pair = frozenset((a[0], b[0]))
            if a[0] == b[0] or pair in joined:
                continue
            if a[1] == 'cap' and b[1] == 'cap':
                d = _seg_dist(a[2], a[3], b[2], b[3]) - a[4] - b[4]
            else:
                cap, box = (a, b) if a[1] == 'cap' else (b, a)
                if cap[1] != 'cap':
                    continue
                d = min(_point_box(cap[2] + (cap[3] - cap[2]) * (k / 8.0), box[2], box[5], box[6]) for k in range(9)) - cap[4]
            if d < margin:
                worst[pair] = max(worst.get(pair, 0.0), round(margin - d, 1))
    return sorted(((sorted(p), v) for p, v in worst.items()), key=lambda x: -x[1])


async def disable_self_overlaps(call_tool, pa_path=PA, margin=0.5):
    """Free, collision-disabling constraint for every pair overlapping (or closer than margin cm) at rest."""
    if _pie_running():
        raise RuntimeError('PIE is running')
    ref = pa_path + '.' + pa_path.split('/')[-1]
    pa = unreal.load_asset(pa_path)
    lib = unreal.ConstraintInstanceBlueprintLibrary
    free = unreal.AngularConstraintMotion.ACM_FREE
    lfree = unreal.LinearConstraintMotion.LCM_FREE if hasattr(unreal.LinearConstraintMotion, 'LCM_FREE') else unreal.LinearConstraintMotion.FREE
    added = []
    for (b1, b2), depth in await self_overlaps(call_tool, pa_path, margin):
        await call_tool('PhysicsToolsets.PhysicsAssetToolset.AddConstraint', physicsAsset={'refPath': ref}, bone1Name=b1, bone2Name=b2)
        acc = pa.get_constraint_by_bone_names(b1, b2)
        lib.set_linear_limits(acc, lfree, lfree, lfree, 0.0)
        lib.set_angular_limits(acc, free, 0.0, free, 0.0, free, 0.0)
        lib.set_disable_collision(acc, True)
        lib.set_projection_params(acc, False, 0.0, 0.0)
        added.append((b1, b2, depth))
    pa.modify()
    EAL.save_loaded_asset(pa, False)
    return {'added': added, 'left': await self_overlaps(call_tool, pa_path, 0.0)}


# --- Corpse twitch, the real cause (measured in PIE, fourth round): the ragdoll's small bodies keep spinning about
# their own axes after the corpse has landed - hand 7 deg/frame (p95, 1 s after death), forearm 6, upper arm 7,
# head 4.7 - and never sleep (awake 100 % for 5 s). On the hidden mannequin a twist barely moves a joint position, but
# the IK Retargeter copies the rotations onto the MetaHuman, whose bone axes differ: wrists and head flick every frame.
# (The 'free constraint' idea for overlapping shapes was tried and reverted: it made the resting jitter 10x worse.)
# Fix: much more angular damping on the light extremities, heavier inertia on the hands, a sleep threshold that lets a
# landed corpse go to sleep, more solver iterations.
LIMB_DAMPING = {'hand': 4.0, 'lowerarm': 2.0, 'upperarm': 1.5, 'clavicle': 1.5, 'neck': 2.0, 'head': 2.0,
                'foot': 2.0, 'calf': 1.0, 'thigh': 0.8, 'spine': 0.6, 'pelvis': 0.5}
INERTIA = {'hand': 2.5, 'foot': 1.5}
SLEEP_MULTIPLIER = 15.0
SOLVER = '(PositionIterations=10,VelocityIterations=2,ProjectionIterations=1,CullDistance=1.000000)'


def _set_number(text, key, value):
    return re.sub(r'(?<![A-Za-z])%s=[-0-9.eE]+' % key, '%s=%.6f' % (key, value), text)


def stabilize(pa_path=PA):
    if _pie_running():
        raise RuntimeError('PIE is running')
    pa = unreal.load_asset(pa_path)
    paths = re.findall(r"SkeletalBodySetup'([^']+)'", FOL.get_property_as_text(pa, 'SkeletalBodySetups'))
    done = {}
    for p in paths:
        bs = unreal.load_object(None, p)
        bone = str(bs.get_editor_property('bone_name'))
        key = next((k for k in LIMB_DAMPING if bone.startswith(k)), None)
        text = FOL.get_property_as_text(bs, 'DefaultInstance')
        if key:
            text = _set_number(text, 'AngularDamping', LIMB_DAMPING[key])
        s = INERTIA.get(key)
        if s:
            text = re.sub(r'InertiaTensorScale=\([^)]*\)', 'InertiaTensorScale=(X=%.6f,Y=%.6f,Z=%.6f)' % (s, s, s), text)
        text = _set_number(text, 'CustomSleepThresholdMultiplier', SLEEP_MULTIPLIER)
        text = re.sub(r',?SleepFamily=\w+', '', text)
        text = text.rstrip(')') + ',SleepFamily=Custom)' if text.endswith(')') else text
        FOL.set_property_from_text(bs, 'DefaultInstance', text)
        after = FOL.get_property_as_text(bs, 'DefaultInstance')
        done[bone] = (re.search(r'AngularDamping=([-0-9.]+)', after).group(1), re.search(r'SleepFamily=(\w+)', after).group(1) if 'SleepFamily=' in after else 'Normal',
                      re.search(r'CustomSleepThresholdMultiplier=([-0-9.]+)', after).group(1))
    FOL.set_property_from_text(pa, 'SolverSettings', SOLVER)
    pa.modify()
    EAL.save_loaded_asset(pa, False)
    return {'bodies': done, 'solver': FOL.get_property_as_text(unreal.load_asset(pa_path), 'SolverSettings')}


# Remaining twitch after stabilize(): the head kept rotating 2-5 deg/frame at rest. The gear-sized head (12.8 cm) and
# neck_01 overlap by 8 cm in the reference pose and are not joined (head - neck_02 - neck_01), so they push each other
# forever; the torso has the same problem (spine_04 / spine_02 13 cm, pelvis / spine_03 12, spine_03 / spine_05 8.6,
# spine_05 / upper arms 5.8). The inner bodies are covered by their neighbours' shapes, so they stop colliding at all
# (they still carry mass and joints); the torso keeps pelvis + spine_04 (+ backpack box) + head for ground contact,
# and spine_04's capsule moves 5 cm up the spine (towards the chest) to clear the pelvis; the clavicles then touch it
# and stop colliding too (the upper arms and chest cover the shoulders).
NO_COLLISION = ('spine_02', 'spine_03', 'spine_05', 'neck_01', 'neck_02', 'clavicle_l', 'clavicle_r')
SPINE04_SHIFT = 5.0


async def separate_torso(call_tool, pa_path=PA):
    if _pie_running():
        raise RuntimeError('PIE is running')
    ref = pa_path + '.' + pa_path.split('/')[-1]
    pa = unreal.load_asset(pa_path)
    paths = re.findall(r"SkeletalBodySetup'([^']+)'", FOL.get_property_as_text(pa, 'SkeletalBodySetups'))
    off = []
    for p in paths:
        bs = unreal.load_object(None, p)
        if str(bs.get_editor_property('bone_name')) in NO_COLLISION:
            FOL.set_property_from_text(bs, 'CollisionReponse', 'BodyCollision_Disabled')   # sic: the engine's spelling
            off.append((str(bs.get_editor_property('bone_name')), FOL.get_property_as_text(bs, 'CollisionReponse')))
    rig = unreal.IKRigController.get_controller(unreal.load_asset(LYRA_RIG))
    t4, t5 = rig.get_ref_pose_transform_of_bone('spine_04'), rig.get_ref_pose_transform_of_bone('spine_05')
    up = t5.translation - t4.translation
    up = up * (1.0 / up.length())
    local = t4.rotation.unrotate_vector(up) * SPINE04_SHIFT
    shapes = await call_tool('PhysicsToolsets.PhysicsAssetToolset.GetBodyShapes', physicsAsset={'refPath': ref}, boneName='spine_04')
    cap = [s for s in shapes if s['shapeType'] == 'Capsule'][0]
    if abs(cap['center']['x']) + abs(cap['center']['y']) + abs(cap['center']['z']) < 0.5:      # not shifted yet
        await call_tool('PhysicsToolsets.PhysicsAssetToolset.SetCapsule', physicsAsset={'refPath': ref}, boneName='spine_04',
                        shapeName='chest', center={'x': local.x, 'y': local.y, 'z': local.z}, rotation=cap['rotation'],
                        radius=cap['radius'], length=cap['length'])
        if cap['shapeName'] in ('None', ''):
            await call_tool('PhysicsToolsets.PhysicsAssetToolset.RemoveShape', physicsAsset={'refPath': ref}, boneName='spine_04',
                            shapeName='None')
    pa.modify()
    EAL.save_loaded_asset(pa, False)
    shapes = await call_tool('PhysicsToolsets.PhysicsAssetToolset.GetBodyShapes', physicsAsset={'refPath': ref}, boneName='spine_04')
    return {'collision_off': off, 'spine04_shapes': [(s['shapeType'], s['center'], s.get('radius')) for s in shapes]}


# The head still shook 2-6 deg/frame at rest after separate_torso(): mass ratios along the neck chain. Body volume
# (~ mass): spine_05 26 L - neck_01 1.9 L - neck_02 2.0 L - head 11.9 L; hand 0.8 L under a 3.2 L forearm. Two light
# links between two heavy bodies is the textbook source of joint jitter in an iterative solver. Mass scale brings the
# chain within ~3:1.
MASS_SCALE = {'neck_01': 4.0, 'neck_02': 4.0, 'hand_l': 2.0, 'hand_r': 2.0}


async def balance_masses(call_tool, pa_path=PA):
    if _pie_running():
        raise RuntimeError('PIE is running')
    ref = pa_path + '.' + pa_path.split('/')[-1]
    out = {}
    for bone, scale in MASS_SCALE.items():
        await call_tool('PhysicsToolsets.PhysicsAssetToolset.SetBodyMassScale', physicsAsset={'refPath': ref}, boneName=bone, massScale=scale)
        out[bone] = await call_tool('PhysicsToolsets.PhysicsAssetToolset.GetBodyMassScale', physicsAsset={'refPath': ref}, boneName=bone)
    pa = unreal.load_asset(pa_path)
    pa.modify()
    EAL.save_loaded_asset(pa, False)
    return out
