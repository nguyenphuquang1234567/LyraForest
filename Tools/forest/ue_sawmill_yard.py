"""Hollow Pines sawmill wood yard, rebuilt (run in the editor, never while PIE runs).

The first yard (structures_plan.py -> ue_structures.py) read as debris, not a yard:
  - 'LogWall_Stack' = three Megascans "Industrial Sawmill Log Wall" scans stacked on top of each other with the middle
    one turned 180 deg. The scan is one standalone fence piece with cut, dirt-covered ends: the stacks looked broken;
  - five "Log Chunks" scans dropped on a 4 m circle, three log piles in a line, all with pitch / roll 0 on a slope
    (one end floating, the other buried).

Now: firewood stacks (Modular Rural Cabin Log_Pile_1/2/3: 1.2-2.6 m long, 0.75 m deep, 0.8-1.0 m high, waist-high
cover) set end to end in rows parallel to the logging road, two rows on the west side forming an alley, two short
rows on the east side clear of the office cabin and of the side road; a few billets lie at the row ends. Every piece
sits on the landscape: pitch and roll follow the ground under its footprint, sunk 6 cm.

    import sys; sys.path.append('<LyraForest>/Tools/forest'); import ue_sawmill_yard as yard
    yard.rebuild()
"""
import math

import unreal

FOLDER = 'Structures/sawmill'
SITE = (24.0, 32.0)              # m (layout.json sites.sawmill)
ROAD_YAW = 39.0                  # deg: logging road through the site (structures_plan road_dir)
REMOVE = ('SM_yblvcfz', 'SM_yc2jdjb', 'Log_Pile_')
PILE = '/Game/Modular_Rural_Cabin/Meshes/Props/Log_Pile_%d'
BILLET = '/Game/Modular_Rural_Cabin/Meshes/Props/Log_%d'
LENGTH = {1: 2.58, 2: 2.23, 3: 1.20}       # m along the stack's local Y
GAP = 0.12                                 # m between stacks in a row
SINK = 6.0                                 # cm into the ground

# rows: (b across the road [m, + = office side], a where the row starts [m along the road], stacks, gaps after index)
ROWS = [
    (-7.5, -12.0, [1, 2, 1, 3, None, 2, 1, 2]),     # west row, a 3 m walk-through gap in the middle (None)
    (-10.2, -9.5, [2, 1, 3]),                        # second west row behind it: an alley between the two
    (7.5, -12.5, [1, 2, 3]),                         # east, before the side road / office cabin
    (7.5, 7.2, [2, 1]),                              # east, past them
]
BILLETS = [(-7.9, -13.0, 1, 75), (-7.2, 11.4, 4, -60), (-10.6, -10.6, 5, 20), (7.9, -13.3, 2, 100), (7.0, 12.0, 6, -30)]


def _world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()


def _to_world(a, b):
    u = (math.cos(math.radians(ROAD_YAW)), math.sin(math.radians(ROAD_YAW)))
    p = (-u[1], u[0])
    return ((SITE[0] + u[0] * a + p[0] * b) * 100.0, (SITE[1] + u[1] * a + p[1] * b) * 100.0)


def _ground(x, y, world):
    """Landscape point under (x, y) in cm, skipping trees and props."""
    ignore = []
    for _ in range(8):
        hit = unreal.SystemLibrary.line_trace_single(world, unreal.Vector(x, y, 20000.0), unreal.Vector(x, y, -20000.0),
                                                     unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, True, ignore,
                                                     unreal.DrawDebugTrace.NONE, True)
        if not hit:
            return None
        t = hit.to_tuple()
        actor = t[9]
        if actor and 'Landscape' in actor.get_class().get_name():
            return t[4]                                   # impact point
        if not actor:
            return t[4]
        ignore.append(actor)
    return None


def _place(world, mesh_path, x, y, yaw, half_x, half_y, label):
    """Spawn a static mesh with its local X / Y footprint resting on the ground."""
    sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    mesh = unreal.load_asset(mesh_path)
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    ax, ay = unreal.Vector(c, s, 0.0), unreal.Vector(-s, c, 0.0)
    pts = {}
    for key, (fx, fy) in {'c': (0, 0), 'xp': (1, 0), 'xn': (-1, 0), 'yp': (0, 1), 'yn': (0, -1)}.items():
        pts[key] = _ground(x + (ax.x * fx * half_x + ay.x * fy * half_y), y + (ax.y * fx * half_x + ay.y * fy * half_y), world)
    if any(v is None for v in pts.values()):
        return None
    xdir = pts['xp'] - pts['xn']
    ydir = pts['yp'] - pts['yn']
    zx = xdir.y * ydir.z - xdir.z * ydir.y
    zy = xdir.z * ydir.x - xdir.x * ydir.z
    zz = xdir.x * ydir.y - xdir.y * ydir.x
    n = math.sqrt(zx * zx + zy * zy + zz * zz) or 1.0
    sign = 1.0 if zz >= 0 else -1.0
    zdir = unreal.Vector(sign * zx / n, sign * zy / n, sign * zz / n)
    rot = unreal.MathLibrary.make_rot_from_xz(xdir, zdir)
    base_z = (pts['c'].z + pts['xp'].z + pts['xn'].z + pts['yp'].z + pts['yn'].z) / 5.0
    loc = unreal.Vector(pts['c'].x, pts['c'].y, base_z) - zdir * SINK
    actor = sub.spawn_actor_from_object(mesh, loc, rot)
    actor.set_folder_path(FOLDER)
    actor.set_actor_label(label)
    return actor


def rebuild():
    if unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world():
        raise RuntimeError('PIE is running')
    world = _world()
    sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    removed = []
    for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.StaticMeshActor):
        mesh = a.static_mesh_component.static_mesh if a.static_mesh_component else None
        if str(a.get_folder_path()) == FOLDER and mesh and mesh.get_name().startswith(REMOVE):
            removed.append(mesh.get_name())
            sub.destroy_actor(a)
    placed = []
    stack_yaw = ROAD_YAW - 90.0                      # stacks are long along local Y: Y along the road
    for r, (b, a0, stacks) in enumerate(ROWS):
        a = a0
        for i, idx in enumerate(stacks):
            if idx is None:
                a += 3.0
                continue
            half = LENGTH[idx] / 2.0
            x, y = _to_world(a + half, b)
            actor = _place(world, PILE % idx, x, y, stack_yaw, 37.0, half * 100.0, 'Sawmill_WoodStack_%d_%d' % (r, i))
            placed.append((actor.get_actor_label(), round(actor.get_actor_rotation().pitch, 1),
                           round(actor.get_actor_rotation().roll, 1)) if actor else ('failed', a, b))
            a += LENGTH[idx] + GAP
    for i, (b, a, idx, dyaw) in enumerate(BILLETS):
        x, y = _to_world(a, b)
        actor = _place(world, BILLET % idx, x, y, ROAD_YAW + dyaw, 30.0, 12.0, 'Sawmill_Billet_%d' % i)
        placed.append((actor.get_actor_label(), 0, 0) if actor else ('failed', a, b))
    saved = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
    return {'removed': removed, 'placed': placed, 'saved': saved}
