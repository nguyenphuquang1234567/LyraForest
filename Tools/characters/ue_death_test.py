"""Death test for ForestOps soldiers (run in the editor during PIE).

Kills enemy bots in front of the player from known directions and measures what the death component produces:
  - which death animation side was picked (LogForestOpsDeath lines, read from the log afterwards);
  - per-frame motion of the visible MetaHuman body bones (twitch: frames that still move after the corpse froze);
  - each body bone's height above the ground once the corpse lies still (negative / small = clipping into it).

The damage comes from the player's ability system (the instigator Lyra passes on is the player's state), unlike
Lyra's DamageTarget cheat, which makes the target damage itself (no direction).

    import sys; sys.path.append('<LyraForest>/Tools/characters'); import ue_death_test as dt
    dt.start(out='/path/death_test.json')          # schedules the kills; results are written when done
"""
import json
import math

import unreal

BONES = ['pelvis', 'spine_03', 'spine_05', 'head', 'hand_l', 'hand_r', 'lowerarm_l', 'lowerarm_r', 'foot_l', 'foot_r', 'calf_l']
# victim yaw relative to the direction from the player to the victim -> side the shot comes from
CASES = [('Front', 180.0), ('Back', 0.0), ('Left', -90.0), ('Right', 90.0)]
KILL_EVERY = 6.5     # s
FIRST_KILL = 1.5     # s
SAMPLE_FOR = 4.4     # s per victim (Lyra removes the corpse about 5 s after death)
DIST = 700.0         # cm in front of the player
SHOTS = [0.35, 0.8, 1.4, 2.4, 4.2]   # s after each kill: game viewport screenshots (Saved/Screenshots)

_test = None


def _world():
    return unreal.UnrealEditorSubsystem().get_game_world()


def _team(obj):
    try:
        ok, team, _ = unreal.LyraTeamStatics.find_team_from_object(obj)
        return team if ok else -1
    except Exception:
        return -1


def _alive(pawn):
    hc = pawn.get_component_by_class(unreal.LyraHealthComponent)
    return hc is not None and not hc.is_dead_or_dying()


def _body_mesh(pawn):
    for actor in pawn.get_attached_actors():
        for comp in actor.get_components_by_class(unreal.SkeletalMeshComponent):
            anim = comp.get_anim_instance()
            if anim and 'ForestSoldierBody' in anim.get_class().get_name():
                return comp
    return None


def _ground_z(world, loc, ignore):
    hit = unreal.SystemLibrary.line_trace_single(world, loc + unreal.Vector(0, 0, 60), loc - unreal.Vector(0, 0, 250),
                                                  unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, ignore,
                                                  unreal.DrawDebugTrace.NONE, True)
    return hit.to_tuple()[4].z if hit and hit.to_tuple()[0] else None   # ImpactPoint


def _find_spot(world, player):
    """A clear patch DIST ahead of the player (any heading), with sight from the player's eyes."""
    base = player.get_actor_location()
    yaw0 = player.get_actor_rotation().yaw
    eye = base + unreal.Vector(0, 0, 60)
    for dyaw in (0, 25, -25, 50, -50, 75, -75, 100, -100, 135, -135, 180):
        yaw = yaw0 + dyaw
        d = unreal.Vector(math.cos(math.radians(yaw)), math.sin(math.radians(yaw)), 0)
        p = base + d * DIST
        g = unreal.SystemLibrary.line_trace_single(world, p + unreal.Vector(0, 0, 400), p - unreal.Vector(0, 0, 600),
                                                    unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [player],
                                                    unreal.DrawDebugTrace.NONE, True)
        gz = g.to_tuple()[4].z if g and g.to_tuple()[0] else None
        if gz is None:
            continue
        spot = unreal.Vector(p.x, p.y, gz + 95.0)
        actors = unreal.SystemLibrary.capsule_overlap_actors(world, spot, 40.0, 85.0,
                                                             [unreal.ObjectTypeQuery.OBJECT_TYPE_QUERY1, unreal.ObjectTypeQuery.OBJECT_TYPE_QUERY2],
                                                             None, [player])
        blockers = [a for a in (actors or []) if not isinstance(a, (unreal.Volume, unreal.LandscapeProxy))]
        if blockers:
            continue
        sight = unreal.SystemLibrary.line_trace_single(world, eye, spot + unreal.Vector(0, 0, 40),
                                                        unreal.TraceTypeQuery.TRACE_TYPE_QUERY2, False, [player],
                                                        unreal.DrawDebugTrace.NONE, True)
        if sight and sight.to_tuple()[0]:
            continue
        return spot, yaw
    return None, None


class _DeathTest:
    def __init__(self, out):
        self.out = out
        self.t = 0.0
        self.case = 0
        self.next_kill = FIRST_KILL
        self.victims = []          # dicts: side, name, start, body, samples, ground
        self.done = False
        world = _world()
        pc = unreal.GameplayStatics.get_player_controller(world, 0)
        unreal.SystemLibrary.execute_console_command(world, 'God', pc)
        self.handle = unreal.register_slate_post_tick_callback(self._tick)

    def _tick(self, dt):
        if self.done:
            return
        try:
            self.t += dt
            world = _world()
            if world is None:
                return self._finish('PIE ended')
            if self.case < len(CASES) and self.t >= self.next_kill:
                self._kill(world, *CASES[self.case])
                self.case += 1
                self.next_kill = self.t + KILL_EVERY
            for v in self.victims:
                while v['shots'] and self.t - v['start'] >= v['shots'][0]:
                    pc = unreal.GameplayStatics.get_player_controller(world, 0)
                    unreal.SystemLibrary.execute_console_command(world, 'Shot', pc)
                    unreal.log('DTEST shot %s +%.1f s' % (v['side'], v['shots'].pop(0)))
                if v['body'] is None or self.t - v['start'] > SAMPLE_FOR:
                    if v['body'] is not None and v.get('ground') is None:
                        v['ground'] = self._ground_gaps(world, v)
                    continue
                v['samples'].append([round(self.t - v['start'], 4)] + [
                    [round(c, 3) for c in v['body'].get_socket_location(b).to_tuple()] for b in BONES])
            if self.case >= len(CASES) and all(v['body'] is None or v.get('ground') is not None for v in self.victims):
                self._finish('all cases done')
        except Exception as e:
            unreal.log_warning('DTEST error: %s' % e)
            self._finish('error %s' % e)

    def _kill(self, world, side, yaw_rel):
        pc = unreal.GameplayStatics.get_player_controller(world, 0)
        player = pc.get_controlled_pawn()
        my_team = _team(player)
        bots = [p for p in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.LyraCharacter)
                if p != player and _alive(p) and _team(p) != my_team]
        if not bots:
            unreal.log_warning('DTEST no enemy bot alive for %s' % side)
            return
        spot, yaw = _find_spot(world, player)
        if spot is None:
            unreal.log_warning('DTEST no clear spot for %s' % side)
            return
        victim = bots[0]
        to_victim_yaw = yaw
        victim.set_actor_location_and_rotation(spot, unreal.Rotator(roll=0, pitch=0, yaw=to_victim_yaw + yaw_rel), False, True)
        ctrl = victim.get_controller()
        if ctrl:
            ctrl.set_control_rotation(unreal.Rotator(roll=0, pitch=0, yaw=to_victim_yaw + yaw_rel))
        # watch from the side, 4.5 m away, perpendicular to the fall (front / back hits fall along to_victim_yaw)
        side_yaw = to_victim_yaw + 90.0
        side_dir = unreal.Vector(math.cos(math.radians(side_yaw)), math.sin(math.radians(side_yaw)), 0)
        view = spot + side_dir * 450.0
        g = unreal.SystemLibrary.line_trace_single(world, view + unreal.Vector(0, 0, 400), view - unreal.Vector(0, 0, 600),
                                                    unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [player, victim],
                                                    unreal.DrawDebugTrace.NONE, True)
        if g and g.to_tuple()[0]:
            view = unreal.Vector(view.x, view.y, g.to_tuple()[4].z + 95.0)
        look_yaw = math.degrees(math.atan2(spot.y - view.y, spot.x - view.x))
        player.set_actor_location_and_rotation(view, unreal.Rotator(roll=0, pitch=0, yaw=look_yaw), False, True)
        pc.set_control_rotation(unreal.Rotator(roll=0, pitch=-18, yaw=look_yaw))
        # damage from the player's ability system
        src = unreal.AbilitySystemLibrary.get_ability_system_component(player)
        dst = unreal.AbilitySystemLibrary.get_ability_system_component(victim)
        game_data = unreal.load_asset('/Game/DefaultGameData')
        ge_class = game_data.get_editor_property('damage_gameplay_effect_set_by_caller')
        spec = src.make_outgoing_spec(ge_class, 1.0, src.make_effect_context())
        tag = unreal.GameplayTag()
        tag.import_text('(TagName="SetByCaller.Damage")')
        spec = unreal.AbilitySystemLibrary.assign_tag_set_by_caller_magnitude(spec, tag, 1000.0)
        src.apply_gameplay_effect_spec_to_target(spec, dst)
        body = _body_mesh(victim)
        self.victims.append(dict(side=side, name=victim.get_name(), start=self.t, body=body, samples=[], ground=None, shots=list(SHOTS)))
        unreal.log('DTEST kill %s: %s at (%.0f, %.0f, %.0f), body mesh %s' % (side, victim.get_name(), spot.x, spot.y, spot.z,
                                                                          body.get_name() if body else None))

    def _ground_gaps(self, world, v):
        body = v['body']
        owner = body.get_owner()
        if owner is None:
            return None
        ignore = [owner, owner.get_attach_parent_actor()]
        gaps = {}
        for b in BONES:
            loc = body.get_socket_location(b)
            gz = _ground_z(world, loc, ignore)
            gaps[b] = None if gz is None else round(loc.z - gz, 1)
        return gaps

    def _finish(self, why):
        if self.done:
            return
        self.done = True
        unreal.unregister_slate_post_tick_callback(self.handle)
        result = []
        for v in self.victims:
            s = v['samples']
            moves = []
            for a, b in zip(s, s[1:]):
                moves.append([b[0], round(max(math.dist(pa, pb) for pa, pb in zip(a[1:], b[1:])), 3)])
            result.append(dict(side=v['side'], name=v['name'], frames=len(s), ground=v['ground'], moves=moves))
        with open(self.out, 'w') as f:
            json.dump(dict(why=why, victims=result), f)
        unreal.log('DTEST finished (%s): %d victims -> %s' % (why, len(result), self.out))


def start(out):
    global _test
    _test = _DeathTest(out)
    return 'started'
