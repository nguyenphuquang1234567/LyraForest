"""PIE checks for the soldier's MetaHuman body, retargeted from Lyra's hidden mannequin by the IK Retargeter.

Run in the editor (execute_python) while L_HollowPines plays in PIE:

    import sys; sys.path.append('<LyraForest>/Tools/tests'); import ue_retarget_checks as rc
    rc.soldiers()                       # per soldier: anim classes and tick groups of mannequin, body, face, outfit
    await rc.sample(frames=90)          # body vs mannequin over distinct frames, summary per metric (see sample())
    rc.kill(bot_index)                  # kill one bot of the other team (Lyra damage effect): ragdoll test
    await rc.sample(frames=90, only=[bot_index])

All distances in cm, angles in degrees, world space. The body is scaled to the mannequin's height, so world space is
where hands, feet and the weapon have to agree.
"""
import asyncio
import math

import unreal

PART_CLASS = '/ForestOps/Characters/Soldier/B_ForestSoldierPart.B_ForestSoldierPart_C'
DAMAGE_GE = '/Game/GameplayEffects/Damage/GE_Damage_Basic_SetByCaller.GE_Damage_Basic_SetByCaller_C'
ENDS = ('hand_l', 'hand_r', 'ball_l', 'ball_r', 'head')
LIMBS = {'arm_l': ('upperarm_l', 'lowerarm_l', 'hand_l'), 'arm_r': ('upperarm_r', 'lowerarm_r', 'hand_r'),
         'leg_l': ('thigh_l', 'calf_l', 'foot_l'), 'leg_r': ('thigh_r', 'calf_r', 'foot_r')}
WORLD = unreal.RelativeTransformSpace.RTS_WORLD


def world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()


def _parts():
    w = world()
    if not w:
        raise RuntimeError('PIE is not running')
    cls = unreal.load_class(None, PART_CLASS)
    out = []
    for part in unreal.GameplayStatics.get_all_actors_of_class(w, cls):
        pawn = part.get_attach_parent_actor()
        if not pawn:
            continue
        meshes = {c.get_name(): c for c in part.get_components_by_class(unreal.SkeletalMeshComponent)}
        out.append({'pawn': pawn, 'mannequin': pawn.get_editor_property('mesh'), 'body': meshes.get('Body'),
                    'face': meshes.get('Face'), 'meshes': meshes})
    out.sort(key=lambda s: s['pawn'].get_name())
    return out


def _anim(mesh):
    inst = mesh.get_anim_instance() if mesh else None
    return inst.get_class().get_name() if inst else None


def soldiers():
    rows = []
    for i, s in enumerate(_parts()):
        rows.append({'i': i, 'pawn': s['pawn'].get_name()[-18:], 'local': s['pawn'].is_locally_controlled(),
                     'body': _anim(s['body']), 'face': _anim(s['face']),
                     'others': {n: _anim(m) for n, m in s['meshes'].items() if n not in ('Body', 'Face')},
                     'ragdoll': s['mannequin'].is_simulating_physics('pelvis')})
    return rows


def _pos(mesh, bone):
    return mesh.get_socket_transform(bone, WORLD).translation


def _rot(mesh, bone):
    return mesh.get_socket_transform(bone, WORLD).rotation


def _sub(a, b):
    return (a.x - b.x, a.y - b.y, a.z - b.z)


def _len(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _unit(v):
    n = _len(v)
    return (v[0] / n, v[1] / n, v[2] / n) if n > 1e-6 else (0.0, 0.0, 0.0)


def _qangle(a, b):
    d = abs(a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w)
    return math.degrees(2.0 * math.acos(min(1.0, d)))


def _pole(mesh, bones):
    """Unit direction the elbow / knee points to, perpendicular to the limb's root -> end axis."""
    root, mid, end = (_pos(mesh, b) for b in bones)
    axis = _unit(_sub(end, root))
    to_mid = _sub(mid, root)
    along = _dot(to_mid, axis)
    return _unit((to_mid[0] - along * axis[0], to_mid[1] - along * axis[1], to_mid[2] - along * axis[2]))


def _bend(mesh, bones):
    """Bend of the elbow / knee in degrees (0 = straight limb, where the pole direction is undefined)."""
    root, mid, end = (_pos(mesh, b) for b in bones)
    return 180.0 - _angle(_unit(_sub(root, mid)), _unit(_sub(end, mid)))


def _angle(u, v):
    return math.degrees(math.acos(max(-1.0, min(1.0, _dot(u, v)))))


def _stats(values):
    if not values:
        return None
    v = sorted(values)
    return {'median': round(v[len(v) // 2], 2), 'p95': round(v[min(len(v) - 1, int(len(v) * 0.95))], 2),
            'max': round(v[-1], 2), 'n': len(v)}


async def sample(frames=90, only=None):
    """Per soldier and frame, body vs mannequin:
      offset_<bone>   distance of the body's hand / ball of foot / head joint from the mannequin's
      hand_rot_<side> angle between the body's and the mannequin's hand joint (weapon grip)
      pole_<limb>     angle between the body's and the mannequin's elbow / knee direction (limbs bent > 15 deg)
      pole_jump_*     frame-to-frame change of the elbow / knee direction, body and mannequin (flips: body >> mannequin)
      jerk_body / jerk_mannequin   |p(t) - 2 p(t-1) + p(t-2)| of the right hand (twitching)
      face_head       distance of the face mesh's head joint from the body's (face one frame behind -> > 0 in motion)
    """
    parts = _parts()
    picked = [(i, s) for i, s in enumerate(parts) if only is None or i in only]
    # the MetaHuman meshes only tick when rendered (ONLY_TICK_POSE_WHEN_RENDERED): skip frames where they were not
    data = {i: {} for i, _ in picked}
    history = {i: {'body': [], 'mannequin': [], 'pole': {}} for i, _ in picked}
    last_frame = None
    seen = 0
    for _ in range(frames * 6):
        frame = unreal.SystemLibrary.get_frame_count()
        if frame == last_frame:
            await asyncio.sleep(0)
            continue
        last_frame = frame
        seen += 1
        for i, s in picked:
            body, man = s['body'], s['mannequin']
            if not body or not man or not body.was_recently_rendered(0.1):
                continue
            d = data[i]
            d.setdefault('lod', []).append(body.get_predicted_lod_level())
            for bone in ENDS:
                d.setdefault('offset_' + bone, []).append(_len(_sub(_pos(body, bone), _pos(man, bone))))
            for side in ('l', 'r'):
                d.setdefault('hand_rot_' + side, []).append(_qangle(_rot(body, 'hand_' + side), _rot(man, 'hand_' + side)))
            for limb, bones in LIMBS.items():
                pb, pm = _pole(body, bones), _pole(man, bones)
                if min(_bend(body, bones), _bend(man, bones)) < 15.0:
                    history[i]['pole'].pop(limb, None)      # nearly straight: no defined bend direction
                    continue
                d.setdefault('pole_' + limb, []).append(_angle(pb, pm))
                prev = history[i]['pole'].get(limb)
                if prev:
                    # same metric on the mannequin: what the animation itself does from frame to frame
                    d.setdefault('pole_jump_body', []).append(_angle(pb, prev[0]))
                    d.setdefault('pole_jump_mannequin', []).append(_angle(pm, prev[1]))
                    d.setdefault('pole_jump_excess', []).append(_angle(pb, prev[0]) - _angle(pm, prev[1]))
                history[i]['pole'][limb] = (pb, pm)
            for key, mesh in (('body', body), ('mannequin', man)):
                h = history[i][key]
                h.append(_pos(mesh, 'hand_r'))
                if len(h) >= 3:
                    a, b, c = h[-3], h[-2], h[-1]
                    d.setdefault('jerk_' + key, []).append(_len((c.x - 2 * b.x + a.x, c.y - 2 * b.y + a.y, c.z - 2 * b.z + a.z)))
            if s['face'] and s['face'].was_recently_rendered(0.1):
                d.setdefault('face_head', []).append(_len(_sub(_pos(s['face'], 'head'), _pos(body, 'head'))))
        if seen >= frames:
            break
        await asyncio.sleep(0)
    out = {'frames': seen}
    keys = sorted({k for d in data.values() for k in d})
    for k in keys:
        out[k] = _stats([v for d in data.values() for v in d.get(k, [])])
    out['per_soldier_hand_r'] = {i: _stats(d.get('offset_hand_r', [])) for i, d in data.items()}
    return out


def _tag(name):
    tag = unreal.GameplayTag()
    tag.import_text('(TagName="%s")' % name)
    return tag


FINGERS = ('thumb_03', 'index_03', 'middle_03', 'ring_03', 'pinky_03')


def fingers(index=None):
    """Finger tips of rendered soldiers (or soldier <index>): body vs mannequin (retarget) and outfit vs body (the outfit
    copies the body: 0 when the body evaluated the finger at its LOD), plus the LODs in use."""
    rows = []
    for i, s in enumerate(_parts()):
        if (index is not None and i != index) or not s['body'].was_recently_rendered(0.1):
            continue
        body, man, outfit = s['body'], s['mannequin'], s['meshes'].get('SkeletalMesh')
        row = {'i': i, 'lod_body': body.get_predicted_lod_level(), 'lod_outfit': outfit.get_predicted_lod_level() if outfit else None}
        for side in ('l', 'r'):
            for f in FINGERS:
                bone = '%s_%s' % (f, side)
                row['body-man ' + bone] = round(_len(_sub(_pos(body, bone), _pos(man, bone))), 2)
                if outfit:
                    row['outfit-body ' + bone] = round(_len(_sub(_pos(outfit, bone), _pos(body, bone))), 2)
        rows.append(row)
    return rows


def kill(index, damage=500.0):
    """Lyra's set-by-caller damage effect from the local player onto soldier <index> (friendly fire is off: pick a
    soldier of the other team; with the local player's own index this is a suicide like the DamageSelf cheat)."""
    s = _parts()[index]
    lib = getattr(unreal, 'AbilitySystemBlueprintLibrary', None) or unreal.AbilitySystemLibrary
    target = lib.get_ability_system_component(s['pawn'])
    player = unreal.GameplayStatics.get_player_controller(world(), 0).get_controlled_pawn()
    source = lib.get_ability_system_component(player)
    spec = source.make_outgoing_spec(unreal.load_class(None, DAMAGE_GE), 1.0, source.make_effect_context())
    spec = lib.assign_tag_set_by_caller_magnitude(spec, _tag('SetByCaller.Damage'), damage)
    source.apply_gameplay_effect_spec_to_target(spec, target)
    return {'pawn': s['pawn'].get_name(), 'ragdoll_now': s['mannequin'].is_simulating_physics('pelvis')}


CORPSE_BONES = ('pelvis', 'spine_04', 'head', 'hand_l', 'hand_r', 'lowerarm_r', 'calf_l', 'foot_l', 'foot_r')


async def corpse(index, frames=150):
    """Corpse twitch, per frame after a death: displacement of key bones on the ragdoll (hidden mannequin, physics) and
    on the MetaHuman body that follows it, plus whether any rigid body is still awake. A corpse at rest moves < 0.05 cm
    per frame; a self-colliding ragdoll keeps moving and never sleeps."""
    s = _parts()[index]
    man, body = s['mannequin'], s['body']
    rows = []
    last = None
    for _ in range(frames * 8):
        f = unreal.SystemLibrary.get_frame_count()
        if f == last:
            await asyncio.sleep(0)
            continue
        last = f
        inst = body.get_anim_instance()
        try:
            blend = float(inst.get_editor_property('RagdollBlend')) if inst else None
        except Exception:
            blend = None
        rows.append({'t': unreal.GameplayStatics.get_time_seconds(world()),
                     'awake': man.is_any_rigid_body_awake(),
                     'sim': man.is_simulating_physics('pelvis'),
                     'lod': body.get_predicted_lod_level(),
                     'rendered': body.was_recently_rendered(0.05),
                     'blend': blend,
                     'capsule': s['pawn'].get_actor_location(),
                     'man': [_pos(man, b) for b in CORPSE_BONES],
                     'body': [_pos(body, b) for b in CORPSE_BONES]})
        if len(rows) >= frames:
            break
    def steps(key):
        out = {b: [] for b in CORPSE_BONES}
        for a, c in zip(rows, rows[1:]):
            for k, b in enumerate(CORPSE_BONES):
                out[b].append(_len(_sub(c[key][k], a[key][k])))
        return out
    p0 = rows[0]['man'][0]
    track = [[round(r['man'][0].x - p0.x, 2), round(r['man'][0].y - p0.y, 2), round(r['man'][0].z - p0.z, 2)] for r in rows]
    # ground slope under the pelvis at the end
    g = []
    w = world()
    pe = rows[-1]['man'][0]
    for dx, dy in ((0, 0), (60, 0), (-60, 0), (0, 60), (0, -60)):
        h = unreal.SystemLibrary.line_trace_single(w, unreal.Vector(pe.x + dx, pe.y + dy, pe.z + 200), unreal.Vector(pe.x + dx, pe.y + dy, pe.z - 400),
                                                  unreal.TraceTypeQuery.TRACE_TYPE_QUERY2, False, [s['pawn']], unreal.DrawDebugTrace.NONE, True)
        g.append(h.to_tuple()[4].z if h else None)
    slope = None
    if None not in g:
        slope = round(math.degrees(math.atan(math.hypot(g[1] - g[2], g[3] - g[4]) / 120.0)), 1)
    return {'t0': rows[0]['t'], 'dt': [r['t'] - rows[0]['t'] for r in rows], 'awake': [r['awake'] for r in rows],
            'man_steps': steps('man'), 'body_steps': steps('body'), 'pelvis_track': track, 'ground_slope_deg': slope,
            'sim': [r['sim'] for r in rows], 'blend': [r['blend'] for r in rows],
            'lod': [r['lod'] for r in rows], 'rendered': [r['rendered'] for r in rows],
            'offsets': {b: [round(_len(_sub(r['body'][k], r['man'][k])), 2) for r in rows] for k, b in enumerate(CORPSE_BONES)},
            'capsule_to_pelvis': [round(_len(_sub(r['capsule'], r['man'][0])), 1) for r in rows],
            'vec': {b: {'man': [[r['man'][k].x, r['man'][k].y, r['man'][k].z] for r in rows],
                        'body': [[r['body'][k].x, r['body'][k].y, r['body'][k].z] for r in rows]}
                    for k, b in enumerate(CORPSE_BONES) if b in ('head', 'hand_r', 'hand_l', 'pelvis', 'foot_r')}}


async def parts_follow(index, frames=120, bones=('spine_04', 'head', 'hand_r', 'calf_l', 'foot_r')):
    """Per frame after a death: distance of each attached part mesh's bones (outfit, helmet, face, ...) from the same
    bones on the MetaHuman body. A part that evaluates a frame late shows an offset growing with the body's speed."""
    s = _parts()[index]
    body = s['body']
    meshes = {n: m for n, m in s['meshes'].items() if n != 'Body'}
    out = {'t': [], 'body_speed': {b: [] for b in bones}}
    for n in meshes:
        out[n] = {b: [] for b in bones}
    last, prev = None, None
    for _ in range(frames * 8):
        f = unreal.SystemLibrary.get_frame_count()
        if f == last:
            await asyncio.sleep(0)
            continue
        last = f
        out['t'].append(unreal.GameplayStatics.get_time_seconds(world()))
        cur = {b: _pos(body, b) for b in bones}
        for b in bones:
            out['body_speed'][b].append(_len(_sub(cur[b], prev[b])) if prev else 0.0)
        for n, m in meshes.items():
            for b in bones:
                if m.get_bone_index(b) >= 0:
                    out[n][b].append(round(_len(_sub(_pos(m, b), cur[b])), 2))
        prev = cur
        if len(out['t']) >= frames:
            break
    out['mesh_assets'] = {n: (m.get_skeletal_mesh_asset().get_name() if m.get_skeletal_mesh_asset() else None) for n, m in meshes.items()}
    return out


async def follow_lag(index, frames=100, bones=('head', 'hand_r', 'hand_l', 'pelvis', 'foot_r')):
    """Lag-like frames of the MetaHuman body behind the mannequin (alive or dead): for frames where a mannequin bone
    moved > 2 cm, ratio = |change of the body-mannequin offset| / |mannequin step|; ~0 when the body follows the same
    frame, ~1 when the body still shows the previous frame."""
    s = _parts()[index]
    man, body = s['mannequin'], s['body']
    prev = None
    ratios = []
    last = None
    n = 0
    for _ in range(frames * 8):
        f = unreal.SystemLibrary.get_frame_count()
        if f == last:
            await asyncio.sleep(0)
            continue
        last = f
        n += 1
        cur = {b: (_pos(man, b), _pos(body, b)) for b in bones}
        if prev and body.was_recently_rendered(0.05):
            for b in bones:
                step = _len(_sub(cur[b][0], prev[b][0]))
                if step > 2.0:
                    o1 = _sub(cur[b][1], cur[b][0])
                    o0 = _sub(prev[b][1], prev[b][0])
                    ratios.append(_len((o1[0] - o0[0], o1[1] - o0[1], o1[2] - o0[2])) / step)
        prev = cur
        if n >= frames:
            break
    ratios.sort()
    k = len(ratios)
    return {'n': k, 'median': ratios[k // 2] if k else None, 'lag_like_pct': round(100.0 * sum(1 for r in ratios if r > 0.6) / k, 1) if k else None}


async def ragdoll_spin(index, frames=110, bones=('upperarm_l', 'lowerarm_l', 'hand_l', 'lowerarm_r', 'hand_r', 'neck_01', 'head')):
    """Per frame after a death: how much each ragdoll bone rotates (deg/frame), split into twist (about the bone's own
    X axis, invisible on the mannequin) and swing; plus the same on the MetaHuman body."""
    s = _parts()[index]
    man, body = s['mannequin'], s['body']
    prev = None
    out = {b: {'twist': [], 'swing': [], 'body_twist': [], 'body_swing': []} for b in bones}
    last, n = None, 0
    def split(q0, q1):
        inv = unreal.Quat(-q0.x, -q0.y, -q0.z, q0.w)             # unit quaternion inverse
        d = inv * q1                                            # local delta
        w = max(-1.0, min(1.0, d.w))
        twist = math.degrees(2.0 * math.atan2(d.x, w))           # about local X
        total = math.degrees(2.0 * math.acos(abs(w)))
        swing = math.sqrt(max(total * total - twist * twist, 0.0))
        return abs(twist), swing
    for _ in range(frames * 8):
        f = unreal.SystemLibrary.get_frame_count()
        if f == last:
            await asyncio.sleep(0)
            continue
        last = f
        n += 1
        cur = {b: (man.get_socket_transform(b, WORLD).rotation, body.get_socket_transform(b, WORLD).rotation) for b in bones}
        if prev and man.is_simulating_physics('pelvis'):
            for b in bones:
                t, sw = split(prev[b][0], cur[b][0])
                bt, bs = split(prev[b][1], cur[b][1])
                out[b]['twist'].append(t); out[b]['swing'].append(sw)
                out[b]['body_twist'].append(bt); out[b]['body_swing'].append(bs)
        prev = cur
        if n >= frames:
            break
    return out
