"""Wading footsteps test: the player walks along the stream bed, then on dry ground; every footstep sound is logged.

Run in the editor (execute_python) BEFORE starting PIE; it waits for the PIE world, then each frame lists the audio
components playing on every soldier (Lyra's context effects spawn footstep sounds attached to the mesh).
    import sys; sys.path.append('<LyraForest>/Tools/tests'); import ue_wading_test as wt
    wt.start(out='/path/wading_test.json')        # then start PIE; results are written when the test is done

Phases (seconds after the PIE world appears, player in god mode):
  WADE_AT  the player is put on the stream bed (a stream point inside the playable square, >= 15 m from bridges, water
           at least MIN_DEPTH_CM deep: the ForestWater trace hits the water surface over the bed) and walks downstream;
  DRY_AT   the player is put DRY_OFFSET_M beside the stream on dry ground and walks the same way.
Checks (summary): wade phase - MS_Forest_*_Water footsteps > 0 and no other surface; dry phase - no water footsteps;
bots - any bot footstep in the water during the run.
"""
import json
import math
import os

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
LAYOUT = os.path.join(HERE, '..', 'terrain', 'out', 'layout.json')
WADE_AT, DRY_AT, END_AT = 8.0, 15.0, 21.0
WAIT_FOR_PIE = 120.0
MIN_DEPTH_CM = 18.0
DRY_OFFSET_M = 14.0
FOREST_WATER = unreal.TraceTypeQuery.ECC_FOREST_WATER      # only the stream's water pieces block it

_test = None


def _world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()


def _trace(world, start, end, query, complex_=True):
    hit = unreal.SystemLibrary.line_trace_single(world, start, end, query, complex_, [], unreal.DrawDebugTrace.NONE, True)
    if hit is None:
        return None
    b = hit.to_tuple()                             # blocking_hit, ..., location, impact_point, ..., hit_actor (9), ...
    if not b[0]:
        return None
    return {'z': b[5].z, 'actor': b[9].get_actor_label() if b[9] else ''}


def _water_queries():
    return [getattr(unreal.TraceTypeQuery, 'TRACE_TYPE_QUERY%d' % i) for i in range(3, 12)]


def _find_water_query(world, x, y):
    """The trace type query that hits a Stream_Water piece at (x, y) (only the ForestWater channel does)."""
    for q in _water_queries():
        h = _trace(world, unreal.Vector(x, y, 5000.0), unreal.Vector(x, y, -5000.0), q)
        if h and h['actor'].startswith('Stream_Water'):
            return q
    return None


def _stream_point(world):
    """(x, y, bed z, water z, direction) of a deep stream point inside the playable square, away from the bridges."""
    global FOREST_WATER
    layout = json.load(open(LAYOUT))
    pts = layout['stream']
    bridges = [(b['x'], b['y']) for b in layout['bridges'].values()]
    vis = unreal.TraceTypeQuery.TRACE_TYPE_QUERY1
    order = sorted(range(5, len(pts) - 5), key=lambda i: math.hypot(pts[i][0], pts[i][1]))   # from the map centre out
    for i in order:
        x, y = pts[i]
        if max(abs(x), abs(y)) > 100 or min(math.hypot(x - bx, y - by) for bx, by in bridges) < 15:
            continue
        X, Y = x * 100.0, y * 100.0
        if FOREST_WATER is None:
            FOREST_WATER = _find_water_query(world, X, Y)
            if FOREST_WATER is None:
                continue
        water = _trace(world, unreal.Vector(X, Y, 5000.0), unreal.Vector(X, Y, -5000.0), FOREST_WATER)
        bed = _trace(world, unreal.Vector(X, Y, 5000.0), unreal.Vector(X, Y, -5000.0), vis, False)
        if water and bed and water['z'] - bed['z'] >= MIN_DEPTH_CM:
            dx, dy = pts[i + 4][0] - pts[i - 4][0], pts[i + 4][1] - pts[i - 4][1]
            n = math.hypot(dx, dy) or 1.0
            return {'index': i, 'x': X, 'y': Y, 'bed_z': bed['z'], 'water_z': water['z'], 'dir': (dx / n, dy / n)}
    return None


class _WadingTest:
    def __init__(self, out):
        self.out = out
        self.t = 0.0
        self.waited = 0.0
        self.started = False
        self.done = False
        self.phase = 'spawn'
        self.point = None
        self.dry = None
        self.events = []
        self.playing = set()
        self.sounds = []
        self.handle = unreal.register_slate_post_tick_callback(self._tick)

    def _put(self, pawn, pc, x, y, z, yaw):
        pawn.set_actor_location(unreal.Vector(x, y, z + 100.0), False, True)
        pc.set_control_rotation(unreal.Rotator(0.0, 0.0, yaw))

    def _log_sounds(self, world, player):
        now = set()
        for ch in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.LyraCharacter):
            for c in ch.get_components_by_class(unreal.AudioComponent):
                snd = c.get_editor_property('sound')
                if not snd or not c.is_playing():
                    continue
                key = c.get_path_name()
                now.add(key)
                if key not in self.playing:
                    name = snd.get_name()
                    if 'FS_' in name or 'Land_' in name:
                        loc = ch.get_actor_location()
                        self.sounds.append({'t': round(self.t, 2), 'phase': self.phase, 'player': ch == player, 'sound': name,
                                            'x': round(loc.x), 'y': round(loc.y), 'z': round(loc.z)})
        self.playing = now

    def _tick(self, dt):
        if self.done:
            return
        try:
            world = _world()
            if world is None:
                if self.started:
                    return self._finish('PIE ended')
                self.waited += dt
                if self.waited > WAIT_FOR_PIE:
                    self._finish('no PIE world')
                return
            self.started = True
            self.t += dt
            pc = unreal.GameplayStatics.get_player_controller(world, 0)
            pawn = pc.get_controlled_pawn() if pc else None
            if pawn is None:
                return
            if self.phase == 'spawn' and self.t >= WADE_AT:
                unreal.SystemLibrary.execute_console_command(world, 'God', pc)
                self.point = _stream_point(world)
                if self.point is None:
                    return self._finish('no deep stream point found')
                p = self.point
                self._put(pawn, pc, p['x'], p['y'], p['bed_z'], math.degrees(math.atan2(p['dir'][1], p['dir'][0])))
                self.phase = 'wade'
                self.events.append([round(self.t, 2), 'wade at %d,%d (depth %.0f cm)' % (p['x'], p['y'], p['water_z'] - p['bed_z'])])
            elif self.phase == 'wade' and self.t >= DRY_AT:
                p = self.point
                nx, ny = -p['dir'][1], p['dir'][0]
                for side in (1.0, -1.0):
                    X, Y = p['x'] + side * nx * DRY_OFFSET_M * 100.0, p['y'] + side * ny * DRY_OFFSET_M * 100.0
                    if not _trace(world, unreal.Vector(X, Y, 5000.0), unreal.Vector(X, Y, -5000.0), FOREST_WATER):
                        bed = _trace(world, unreal.Vector(X, Y, 5000.0), unreal.Vector(X, Y, -5000.0), unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False)
                        self.dry = {'x': X, 'y': Y, 'z': bed['z'] if bed else p['bed_z'] + 100.0}
                        break
                if self.dry:
                    self._put(pawn, pc, self.dry['x'], self.dry['y'], self.dry['z'], math.degrees(math.atan2(p['dir'][1], p['dir'][0])))
                self.phase = 'dry'
                self.events.append([round(self.t, 2), 'dry at %s' % (self.dry,)])
            if self.phase in ('wade', 'dry') and self.point:
                d = self.point['dir']
                pawn.add_movement_input(unreal.Vector(d[0], d[1], 0.0), 1.0, True)
            self._log_sounds(world, pawn)
            if self.t >= END_AT:
                self._finish('done')
        except Exception as e:
            unreal.log_warning('WADETEST error: %s' % e)
            self._finish('error %s' % e)

    def _finish(self, why):
        self.done = True
        unreal.unregister_slate_post_tick_callback(self.handle)

        def count(phase, player):
            sel = [s for s in self.sounds if s['phase'] == phase and s['player'] == player]
            names = {}
            for s in sel:
                names[s['sound']] = names.get(s['sound'], 0) + 1
            return {'water': sum(v for k, v in names.items() if k.endswith('_Water')), 'other': sum(v for k, v in names.items() if not k.endswith('_Water')), 'by_sound': names}
        summary = {'why': why, 'trace_query': str(FOREST_WATER), 'point': self.point, 'dry': self.dry,
                   'wade_player': count('wade', True), 'dry_player': count('dry', True),
                   'bots_water_steps': len([s for s in self.sounds if not s['player'] and s['sound'].endswith('_Water')]),
                   'bots_steps': len([s for s in self.sounds if not s['player']]), 'events': self.events}
        with open(self.out, 'w') as f:
            json.dump({'summary': summary, 'sounds': self.sounds}, f, indent=1)
        unreal.log('WADETEST finished (%s): %s' % (why, json.dumps(summary)[:900]))


def start(out):
    global _test
    _test = _WadingTest(out)
    return 'wading test armed; start PIE'
