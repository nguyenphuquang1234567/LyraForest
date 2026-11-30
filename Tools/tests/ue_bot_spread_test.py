"""Bot spread test: where the soldiers are over a long match, to catch bots piling up at one point (lane ends).

Run in the editor (execute_python) BEFORE starting PIE; it waits for the PIE world, speeds the game up (slomo), samples
every soldier's position, team and life every SAMPLE_S game seconds for DURATION_S game seconds, then writes the JSON,
restores the time dilation and ends PIE.
    import sys; sys.path.append('<LyraForest>/Tools/tests'); import ue_bot_spread_test as bs
    bs.start(out='/path/spread.json')          # then start PIE; poll for the file
    bs.summary('/path/spread.json')            # offline: per-minute clustering and spawn-camping numbers

Summary per game minute: the biggest group of one team's bots standing within GROUP_M of each other, how many bots
stand within CAMP_M of the ENEMY spawn, and how many 20 m cells each bot has visited so far.
"""
import json
import math

import unreal

WAIT_FOR_PIE = 120.0
WARMUP_S = 6.0
SLOMO = 3.0
SAMPLE_S = 5.0
DURATION_S = 540.0
GROUP_M = 15.0
CAMP_M = 45.0
# layout.json sites (m): team 2 spawns at blue, team 1 at red
SPAWNS = {1: (100.0, 95.0), 2: (-100.0, -95.0)}

_test = None


def _team(actor):
    try:
        r = unreal.LyraTeamStatics.find_team_from_object(actor, False)
        return int(r[1]) if r[0] else -1
    except Exception:
        return -1


class _SpreadTest:
    def __init__(self, out):
        self.out = out
        self.t = 0.0
        self.waited = 0.0
        self.started = False
        self.sped_up = False
        self.next_sample = WARMUP_S
        self.done = False
        self.samples = []
        self.handle = unreal.register_slate_post_tick_callback(self._tick)

    def _world(self):
        return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()

    def _tick(self, dt):
        if self.done:
            return
        try:
            world = self._world()
            if world is None:
                if self.started:
                    return self._finish('PIE ended')
                self.waited += dt
                if self.waited > WAIT_FOR_PIE:
                    self._finish('no PIE world')
                return
            self.started = True
            gt = unreal.GameplayStatics.get_time_seconds(world)
            if not self.sped_up and gt > WARMUP_S:
                # positions only: no picture needed, so no rendering (keeps the user's laptop cool)
                unreal.SystemLibrary.execute_console_command(world, 'ShowFlag.Rendering 0')
                unreal.SystemLibrary.execute_console_command(world, 't.MaxFPS 30')
                unreal.SystemLibrary.execute_console_command(world, 'slomo %g' % SLOMO)
                self.sped_up = True
            if gt >= self.next_sample:
                self.next_sample = gt + SAMPLE_S
                me = unreal.GameplayStatics.get_player_pawn(world, 0)
                rows = []
                for ch in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.LyraCharacter):
                    loc = ch.get_actor_location()
                    rows.append([ch.get_name(), _team(ch), round(loc.x / 100.0, 1), round(loc.y / 100.0, 1), ch == me])
                self.samples.append({'t': round(gt, 1), 'soldiers': rows})
            if gt >= DURATION_S:
                self._finish('done')
        except Exception as e:
            unreal.log_warning('SPREADTEST error: %s' % e)
            self._finish('error %s' % e)

    def _finish(self, why):
        self.done = True
        unreal.unregister_slate_post_tick_callback(self.handle)
        world = self._world()
        if world is not None:
            unreal.SystemLibrary.execute_console_command(world, 'slomo 1')
        with open(self.out, 'w') as f:
            json.dump({'why': why, 'samples': self.samples}, f)
        unreal.log('SPREADTEST finished (%s): %d samples' % (why, len(self.samples)))
        if world is not None:
            unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_end_play()


def start(out):
    global _test
    _test = _SpreadTest(out)
    return 'bot spread test armed; start PIE'


def summary(path):
    """Per game minute: biggest same-team group within GROUP_M (bots only), bots camping the enemy spawn, mean cells."""
    data = json.load(open(path))
    cells = {}
    out = []
    for s in data['samples']:
        bots = [r for r in s['soldiers'] if not r[4] and r[1] in SPAWNS]
        for r in bots:
            cells.setdefault(r[0], set()).add((int(r[2] // 20), int(r[3] // 20)))
        biggest = 0
        for r in bots:
            n = sum(1 for q in bots if q[1] == r[1] and math.hypot(q[2] - r[2], q[3] - r[3]) <= GROUP_M)
            biggest = max(biggest, n)
        camp = 0
        for r in bots:
            enemy = SPAWNS[1 if r[1] == 2 else 2]
            if math.hypot(r[2] - enemy[0], r[3] - enemy[1]) <= CAMP_M:
                camp += 1
        out.append([s['t'], len(bots), biggest, camp, round(sum(len(c) for c in cells.values()) / max(len(cells), 1), 1)])
    per_min = {}
    for t, n, big, camp, mean_cells in out:
        m = int(t // 60)
        cur = per_min.setdefault(m, [0, 0, 0, 0.0])
        cur[0] = max(cur[0], big)
        cur[1] = max(cur[1], camp)
        cur[2] = max(cur[2], n)
        cur[3] = mean_cells
    return {'why': data['why'], 'samples': len(out),
            'per_minute [max group, max campers at enemy spawn, bots, mean 20 m cells visited]': per_min}
