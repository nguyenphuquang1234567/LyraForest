"""Re-stack and ground the fortifications of Hollow Pines (run in the editor, never while PIE runs).

ue_structures.py stacked the same Megascans trench scan 2-3 times straight up (world Z) with every other row turned
180 deg and shifted 6 cm, base height taken at one point:
  - the round sandbag barrier is a curved piece: the flipped row curved the other way (an X of two arcs);
  - 2-3.4 m long pieces lay flat on slopes: one end in the air, the other in the ground.
Here every stack keeps its position and heading, rows keep the same heading (straight sandbag courses are bonded
by an alternating 8 cm shift along the wall instead), and the whole stack follows the ground under its footprint:
rows go up along the ground normal. Single pieces (corrugated sheet, dirt revetment, sandbag stack) are grounded the
same way; the small ammo boxes keep their height above the ground.

    import sys; sys.path.append('<LyraForest>/Tools/forest'); import ue_fortify_align as fa
    fa.rebuild(('Structures/outpost_ne', 'Structures/trenches_sw'))
    fa.ground_singles(('Structures/spawn_blue', 'Structures/cabins'), ('Log_Pile_', 'Fence_Old'))
"""
import math
from collections import defaultdict

import unreal

import ue_sawmill_yard as yard

ROW_HEIGHT = {'SM_yd0laif': 40.0, 'SM_yd0hfdp': 54.0}      # cm, as stacked by ue_structures.py
STAGGER = {'SM_yd0laif': 8.0}                              # cm along the wall, alternating rows
SMALL = ('SM_ud4nfhofa',)                                  # ammo boxes: keep their height above the ground
SINK = 4.0


def _ground_frame(world, x, y, yaw, half_x, half_y):
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    pts = {}
    for key, (fx, fy) in {'c': (0, 0), 'xp': (1, 0), 'xn': (-1, 0), 'yp': (0, 1), 'yn': (0, -1)}.items():
        pts[key] = yard._ground(x + c * fx * half_x - s * fy * half_y, y + s * fx * half_x + c * fy * half_y, world)
    if any(v is None for v in pts.values()):
        return None
    xd, yd = pts['xp'] - pts['xn'], pts['yp'] - pts['yn']
    zx, zy, zz = xd.y * yd.z - xd.z * yd.y, xd.z * yd.x - xd.x * yd.z, xd.x * yd.y - xd.y * yd.x
    n = math.sqrt(zx * zx + zy * zy + zz * zz) or 1.0
    sign = 1.0 if zz >= 0 else -1.0
    zdir = unreal.Vector(sign * zx / n, sign * zy / n, sign * zz / n)
    rot = unreal.MathLibrary.make_rot_from_xz(xd, zdir)
    base_z = sum(p.z for p in pts.values()) / 5.0
    return unreal.Vector(pts['c'].x, pts['c'].y, base_z), rot, zdir


def _mesh_key(actor):
    return actor.static_mesh_component.static_mesh.get_name()[:10]


def rebuild(folders):
    if unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world():
        raise RuntimeError('PIE is running')
    world = yard._world()
    sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    report = {}
    for folder in folders:
        actors = [a for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.StaticMeshActor)
                  if str(a.get_folder_path()) == folder and a.static_mesh_component.static_mesh]
        groups = defaultdict(list)                         # stacks: same mesh, same spot
        for a in actors:
            l = a.get_actor_location()
            key = None
            for k in groups:
                if k[0] == _mesh_key(a) and abs(k[1] - l.x) < 30 and abs(k[2] - l.y) < 30 and _mesh_key(a) not in SMALL:
                    key = k
                    break
            groups[key or (_mesh_key(a), l.x, l.y, id(a))].append(a)
        stacks = singles = 0
        for key, members in groups.items():
            members.sort(key=lambda a: a.get_actor_location().z)
            base = members[0]
            mesh = base.static_mesh_component.static_mesh
            bb = mesh.get_bounding_box()
            half_x, half_y = (bb.max.x - bb.min.x) / 2.0, (bb.max.y - bb.min.y) / 2.0
            l0, yaw = base.get_actor_location(), base.get_actor_rotation().yaw
            frame = _ground_frame(world, l0.x, l0.y, yaw, half_x, half_y)
            if frame is None:
                continue
            origin, rot, zdir = frame
            if key[0] in SMALL:
                # keep the box's height above the ground (the 4-box cluster has one box on top)
                above = l0.z - (yard._ground(l0.x, l0.y, world) or l0).z
                base.set_actor_location_and_rotation(unreal.Vector(l0.x, l0.y, origin.z + max(0.0, above)), rot, False, False)
                singles += 1
                continue
            xdir = unreal.MathLibrary.get_forward_vector(rot)
            rows = len(members)
            for a in members:
                sub.destroy_actor(a)
            for k in range(rows):
                shift = STAGGER.get(key[0], 0.0) * (1 if k % 2 else 0)
                loc = origin - zdir * SINK + zdir * (k * ROW_HEIGHT.get(key[0], 0.0)) + xdir * shift
                a = sub.spawn_actor_from_object(mesh, loc, rot)
                a.set_folder_path(folder)
            if rows > 1:
                stacks += 1
            else:
                singles += 1
        report[folder] = {'stacks': stacks, 'singles': singles}
    report['saved'] = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
    return report


def ground_singles(folders, prefixes):
    """Ground loose props (log piles, fences) of the camps: same position / heading, pitch and roll from the ground."""
    if unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world():
        raise RuntimeError('PIE is running')
    world = yard._world()
    done = []
    for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.StaticMeshActor):
        mesh = a.static_mesh_component.static_mesh
        if str(a.get_folder_path()) not in folders or not mesh or not mesh.get_name().startswith(prefixes):
            continue
        bb = mesh.get_bounding_box()
        l = a.get_actor_location()
        frame = _ground_frame(world, l.x, l.y, a.get_actor_rotation().yaw, (bb.max.x - bb.min.x) / 2.0, (bb.max.y - bb.min.y) / 2.0)
        if frame is None:
            continue
        origin, rot, zdir = frame
        a.set_actor_location_and_rotation(origin - zdir * SINK, rot, False, False)
        done.append(mesh.get_name())
    return {'grounded': done, 'saved': unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()}
