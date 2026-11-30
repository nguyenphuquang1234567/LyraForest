"""Bot weapon test: which gun the bots hold at which distance from their enemy, gun switches, reloads, shots and hits.

Run in the editor (execute_python) BEFORE starting PIE; it waits for the PIE world, turns rendering off, plays
DURATION_S game seconds at SLOMO speed, writes the JSON and ends PIE itself (no long MCP call).
    import sys; sys.path.append('<LyraForest>/Tools/tests'); import ue_bot_weapon_test as bw
    bw.start(out='/path/weapons.json')            # then start PIE; poll for the file
    bw.summary('/path/weapons.json')              # offline: tables per gun and distance, and the checks

Comparing guns at one distance: natural fights under 15 m are rare (2-3 % of the fighting), so
    bw.start(out, sight_m=14)                     # bots see only 14 m (in memory, put back afterwards): close fights
    bw.start(out, sight_m=14, only_rifle=True)    # the same with the AR4 only (the other guns leave the quick bar)
Such runs are for the tables; the checks are for normal runs.

An editor in the background runs at ~3 fps ("Use Less CPU when in Background"), which changes how often bots shoot
and think: the test turns that off in memory while it runs (not saved), and summary() calls a run with too few samples
invalid.

Only bots (AI controllers) are measured. "Engaged" = the bot focuses an enemy pawn (BTS_SetFocus: an enemy it sees).
Shots are magazine decreases, finished reloads are magazine increases (so a cancelled reload is not counted), both per
quick bar slot. A shot without an enemy in focus is "blind". Every life also records its time below LOW_HEALTH and
with NeedsCover set, and when NeedsCover was set (Docs/DEV_LOG.md, section 23). Hits, damage and kills come from every
victim's OnHealthChanged, attributed to the gun the attacking bot holds at that moment. At EMPTY_AT_S, before any enemy
is near, one bot's KA-74U and another bot's KA-Val lose their magazine: each must take that gun out, reload it and go
back to the AR4.
Slots: 0 AR4, 1 KA-74U, 2 KA-Val (InitialInventoryItems of B_Hero_Forest).
"""
import json
import math

import unreal

WAIT_FOR_PIE = 120.0
WARMUP_S = 4.0
EMPTY_AT_S = 3.0
SLOMO = 2.0
MAX_FPS = 60
SAMPLE_S = 0.1
DURATION_S = 240.0
BIN_M = 5.0
LONG_FRAME_S = 0.15
OUT_OF_SIGHT_M = 65.0      # the bots' sight ends at 60 m (LoseSightRadius)
NEW_LIFE_S = 5.0           # a soldier younger than this can only know an enemy that far away from the last life
LOW_HEALTH = 0.4           # BTService_ForestCombatState: below this health a bot asks for cover without being hit
SLOT_NAMES = ('AR4', 'KA-74U', 'KA-Val')
SIGHT_CONFIG = ('/ForestOps/Bot/B_AI_Controller_Forest.B_AI_Controller_Forest_C:AIPerception_GEN_VARIABLE.'
                'AISenseConfig_Sight_1')
TAG_MAG = 'Lyra.ShooterGame.Weapon.MagazineAmmo'
TAG_SPARE = 'Lyra.ShooterGame.Weapon.SpareAmmo'
TAG_RELOAD = 'Event.Movement.Reload'

_test = None


def _throttle(value=None):
    """Reads (and sets, in memory only) the editor's "Use Less CPU when in Background"."""
    cdo = unreal.get_default_object(unreal.load_class(None, '/Script/UnrealEd.EditorPerformanceSettings'))
    old = cdo.get_editor_property('bThrottleCPUWhenNotForeground')
    if value is not None:
        cdo.set_editor_property('bThrottleCPUWhenNotForeground', value)
    return old


def _tag(name):
    tag = unreal.GameplayTag()
    tag.import_text('(TagName="%s")' % name)
    return tag


def _dist_m(a, b):
    p, q = a.get_actor_location(), b.get_actor_location()
    return math.sqrt((p.x - q.x) ** 2 + (p.y - q.y) ** 2 + (p.z - q.z) ** 2) / 100.0


def _add(table, slot, dist, amount=1.0):
    key = '%d|%d' % (slot, int(dist // BIN_M))
    table[key] = table.get(key, 0.0) + amount


def _set_sight(radius, lose_radius):
    """Sets the sight of the bots that spawn from now on (cm, in memory only) and returns the old values.

    Changing Guns on the Blueprint's defaults the same way does nothing: spawned actors only copy the properties that
    differed from the C++ defaults when the Blueprint was loaded."""
    config = unreal.find_object(None, SIGHT_CONFIG)
    old = (config.get_editor_property('sight_radius'), config.get_editor_property('lose_sight_radius'))
    config.set_editor_property('sight_radius', radius)
    config.set_editor_property('lose_sight_radius', lose_radius)
    return old


class _WeaponTest:
    def __init__(self, out, duration, sight_m, only_rifle):
        self.out, self.duration, self.only_rifle = out, duration, only_rifle
        self.sight = _set_sight(sight_m * 100.0, sight_m * 120.0) if sight_m else None
        self.waited, self.started, self.set_up, self.done = 0.0, False, False, False
        self.next_sample, self.last_time = WARMUP_S, None
        self.tags = [_tag(TAG_MAG), _tag(TAG_SPARE), _tag(TAG_RELOAD)]
        self.lived, self.reported_life = set(), {}
        self.emptied = {}              # controller name -> (pawn name, slot whose magazine was emptied)
        self.bots = {}                 # controller name -> last state
        self.bound = {}                # pawn name -> health component whose delegate is bound
        self.data = {'engaged': {}, 'shots': {}, 'hits': {}, 'damage': {}, 'kills': {}, 'calm': {}, 'switches': [],
                     'reloads': {}, 'reload_starts': {}, 'unarmed_s': 0.0, 'min_total_ammo': {}, 'bots_seen': 0,
                     'calm_reload': {}, 'known_at_respawn': [], 'respawns': 0, 'damage_to_player': {},
                     'shot_gaps': {}, 'long_frames': [], 'lives': 0, 'samples': 0, 'bad_attribution': 0,
                     'aimed_shots': 0, 'blind_shots': {}, 'cover_lives': {}}
        self.throttle = _throttle(False)
        self.handle = unreal.register_slate_post_tick_callback(self._tick)

    def _world(self):
        return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()

    def _on_health(self, comp, old, new, instigator):
        if self.done or new >= old or instigator is None:
            return
        victim = comp.get_owner()
        attacker = instigator.get_pawn() if isinstance(instigator, unreal.PlayerState) else instigator
        if not isinstance(attacker, unreal.Pawn) or victim is None:
            self.data['bad_attribution'] += 1
            return
        ctrl = attacker.get_controller()
        if not isinstance(ctrl, unreal.AIController):
            return                     # the idle local player
        bar = ctrl.get_component_by_class(unreal.LyraQuickBarComponent)
        slot = bar.get_active_slot_index() if bar else -1
        d = _dist_m(attacker, victim)
        _add(self.data['hits'], slot, d)
        _add(self.data['damage'], slot, d, old - new)
        if victim == unreal.GameplayStatics.get_player_pawn(self._world(), 0):
            _add(self.data['damage_to_player'], slot, d, old - new)
        if new <= 0.0:
            _add(self.data['kills'], slot, d)

    def _empty_magazines(self, world):
        """One bot's KA-74U and another bot's KA-Val lose their magazine (False until two bots have their guns)."""
        ready = []
        for ch in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.LyraCharacter):
            ctrl = ch.get_controller()
            if not isinstance(ctrl, unreal.AIController):
                continue
            bar = ctrl.get_component_by_class(unreal.LyraQuickBarComponent)
            items = list(bar.get_slots()) if bar else []
            if len(items) == 3 and all(items):
                ready.append((ctrl.get_name(), ch.get_name(), items))
        if len(ready) < 2:
            return False
        for (ctrl, pawn, items), slot in zip(sorted(ready)[:2], (1, 2)):
            items[slot].remove_stat_tag_stack(self.tags[0], items[slot].get_stat_tag_stack_count(self.tags[0]))
            self.emptied[ctrl] = (pawn, slot)
            self.data['calm_reload'][ctrl] = {'slot': slot, 'timeline': []}
        return True

    def _sample(self, world, now, dt):
        self.data['samples'] += 1
        soldiers = unreal.GameplayStatics.get_all_actors_of_class(world, unreal.LyraCharacter)
        seen = 0
        for ch in soldiers:
            health = unreal.LyraHealthComponent.find_health_component(ch)
            if health is None or health.is_dead_or_dying():
                continue
            if ch.get_name() not in self.bound:
                health.on_health_changed.add_callable(self._on_health)
                self.bound[ch.get_name()] = health
            ctrl = ch.get_controller()
            if not isinstance(ctrl, unreal.AIController):
                continue
            seen += 1
            bar = ctrl.get_component_by_class(unreal.LyraQuickBarComponent)
            if bar is None:
                continue
            slot = bar.get_active_slot_index()
            items = list(bar.get_slots())
            if self.only_rifle and slot == 0:
                for other in (1, 2):           # every time: after a respawn the guns arrive some frames later
                    if items[other]:
                        bar.remove_item_from_slot(other)
                items[1:] = [None, None]
            mags = [i.get_stat_tag_stack_count(self.tags[0]) if i else -1 for i in items]
            spares = [i.get_stat_tag_stack_count(self.tags[1]) if i else -1 for i in items]
            reloading = ch.has_matching_gameplay_tag(self.tags[2])
            if self.emptied.get(ctrl.get_name(), ('',))[0] == ch.get_name():
                timeline = self.data['calm_reload'][ctrl.get_name()]['timeline']
                step = [slot, mags[self.emptied[ctrl.get_name()][1]]]
                if now < 20.0 and (not timeline or timeline[-1][1:] != step):
                    timeline.append([round(now, 1)] + step)
            focus = ctrl.get_focus_actor()
            d = _dist_m(ch, focus) if isinstance(focus, unreal.Pawn) else None
            board = ctrl.get_component_by_class(unreal.BlackboardComponent)
            cover = bool(board and board.get_value_as_bool('NeedsCover'))
            low = health.get_health_normalized() < LOW_HEALTH
            s = self.bots.get(ctrl.get_name())
            if s is None or s['pawn'] != ch.get_name():
                s = {'pawn': ch.get_name(), 'born': now, 'slot': slot, 'mags': mags, 'reloading': False, 'dist': 30.0,
                     'switched': None, 'shot': {}, 'cover_since': None}
                if ctrl.get_name() in self.lived:
                    self.data['respawns'] += 1
                self.lived.add(ctrl.get_name())
                self.bots[ctrl.get_name()] = s
                self.data['lives'] += 1
                continue
            if now - s['born'] < NEW_LIFE_S and ctrl.get_name() not in self.reported_life.get(ch.get_name(), ()):
                known = ctrl.get_component_by_class(unreal.AIPerceptionComponent).get_known_perceived_actors(None)
                far = [round(_dist_m(ch, a)) for a in known if a and _dist_m(ch, a) > OUT_OF_SIGHT_M]
                if far:
                    self.data['known_at_respawn'].append([round(now, 1), round(now - s['born'], 1), far])
                    self.reported_life[ch.get_name()] = (ctrl.get_name(),)
            if d is not None:
                s['dist'] = d
                _add(self.data['engaged'], slot, d, dt)
            else:
                self.data['calm'][str(slot)] = self.data['calm'].get(str(slot), 0.0) + dt
            life = self.data['cover_lives'].setdefault(ch.get_name(), {
                'bot': ctrl.get_name()[-2:], 'born': round(now, 1), 'alive_s': 0.0, 'low_s': 0.0, 'cover_s': 0.0,
                'cover_low_s': 0.0, 'cover_still_s': 0.0, 'longest_cover_s': 0.0, 'cover_starts': [], 'shots': 0,
                'blind': 0, 'blind_low': 0})
            life['alive_s'] += dt
            life['low_s'] += dt if low else 0.0
            if cover:
                if s['cover_since'] is None:
                    s['cover_since'] = now
                    life['cover_starts'].append(round(now, 1))
                life['cover_s'] += dt
                life['cover_low_s'] += dt if low else 0.0
                life['cover_still_s'] += dt if ch.get_velocity().length() < 10.0 else 0.0
                life['longest_cover_s'] = max(life['longest_cover_s'], round(now - s['cover_since'], 1))
            else:
                s['cover_since'] = None
            if slot < 0 and now - s['born'] > 1.5:
                self.data['unarmed_s'] += dt
            if 0 <= slot < len(mags):
                total = mags[slot] + spares[slot]
                k = str(slot)
                self.data['min_total_ammo'][k] = min(self.data['min_total_ammo'].get(k, 9999), total)
            if slot != s['slot'] and slot >= 0 and s['slot'] >= 0:
                self.data['switches'].append({
                    't': round(now, 2), 'age': round(now - s['born'], 2), 'bot': ctrl.get_name(),
                    'from': s['slot'], 'to': slot,
                    'dist': round(d, 1) if d is not None else None,
                    'cut_reload': bool(s['reloading']) and mags[s['slot']] <= s['mags'][s['slot']],
                    'mag_from': mags[s['slot']], 'mag_to': mags[slot], 'mag_to_before': s['mags'][slot],
                    'since_last': round(now - s['switched'], 2) if s['switched'] else None})
                s['switched'] = now
            for i, (old, new) in enumerate(zip(s['mags'], mags)):
                if old < 0 or new < 0:
                    continue
                if new < old:
                    _add(self.data['shots'], i, s['dist'], old - new)
                    life['shots'] += old - new
                    if d is not None:
                        self.data['aimed_shots'] += old - new
                    else:              # no enemy in focus: the bot fires wherever it happens to look
                        why = 'running to cover' if cover else 'other'
                        self.data['blind_shots'][why] = self.data['blind_shots'].get(why, 0) + old - new
                        life['blind'] += old - new
                        life['blind_low'] += old - new if low else 0
                    if i in s['shot'] and now - s['shot'][i] < 5.0:
                        self.data['shot_gaps'].setdefault(str(i), []).append(round(now - s['shot'][i], 2))
                    s['shot'][i] = now
                elif new > old:
                    self.data['reloads'][str(i)] = self.data['reloads'].get(str(i), 0) + 1
            if reloading and not s['reloading']:
                self.data['reload_starts'][str(slot)] = self.data['reload_starts'].get(str(slot), 0) + 1
            s.update(slot=slot, mags=mags, reloading=reloading)
        self.data['bots_seen'] = max(self.data['bots_seen'], seen)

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
            now = unreal.GameplayStatics.get_time_seconds(world)
            if not self.emptied and not self.only_rifle and EMPTY_AT_S < now < EMPTY_AT_S + 5.0:
                self._empty_magazines(world)
            if not self.set_up and now > WARMUP_S:
                # numbers only, no picture needed: no rendering (keeps the user's laptop cool)
                for cmd in ('ShowFlag.Rendering 0', 't.MaxFPS %d' % MAX_FPS, 'slomo %g' % SLOMO):
                    unreal.SystemLibrary.execute_console_command(world, cmd)
                self.set_up = True
            elif self.set_up and dt > LONG_FRAME_S:
                self.data['long_frames'].append([round(now, 2), round(dt, 2)])
            if now >= self.next_sample:
                step = now - self.last_time if self.last_time is not None else SAMPLE_S
                self.last_time = now
                self.next_sample = now + SAMPLE_S
                self._sample(world, now, step)
            if now >= self.duration:
                self._finish('done')
        except Exception as e:
            unreal.log_warning('BOTWEAPONTEST error: %s' % e)
            self._finish('error %s' % e)

    def _finish(self, why):
        self.done = True
        unreal.unregister_slate_post_tick_callback(self.handle)
        _throttle(self.throttle)
        if self.sight:
            _set_sight(*self.sight)
        for health in self.bound.values():
            try:
                health.on_health_changed.remove_callable(self._on_health)
            except Exception:
                pass                   # the pawn is already gone
        world = self._world()
        if world is not None:
            unreal.SystemLibrary.execute_console_command(world, 'slomo 1')
        self.data['why'], self.data['game_seconds'] = why, round(self.last_time or 0.0, 1)
        with open(self.out, 'w') as f:
            json.dump(self.data, f)
        unreal.log('BOTWEAPONTEST finished (%s)' % why)
        if world is not None:
            unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_end_play()


def start(out, duration=DURATION_S, sight_m=None, only_rifle=False):
    global _test
    unreal.load_asset('/ForestOps/Bot/B_AI_Controller_Forest')
    _test = _WeaponTest(out, duration, sight_m, only_rifle)
    return 'bot weapon test armed; start PIE'


def _band(table, slot, lo, hi):
    return sum(v for k, v in table.items()
               for s, b in [map(int, k.split('|'))] if s == slot and lo <= b * BIN_M < hi)


def summary(path, close=15.0, far=50.0, variation=0.2, margin=3.0, slack=3.0, cover_hold=3.5, cover_cooldown=7.0):
    """Tables per gun and distance, and the checks. close / far (m), variation and margin (m) are the bot controller's
    Guns distances, GunDistanceVariation and GunRangeMargin; slack (m) covers the movement between two samples.
    cover_hold / cover_cooldown (s) are CoverHoldTime / CoverCooldown of BTService_ForestCombatState. Half a second of
    slack covers its ticks (0.25 s at most) and the samples (0.1 s)."""
    d = json.load(open(path))
    expected = max(d['game_seconds'] - WARMUP_S, 0.1) / SAMPLE_S
    valid = d['why'] == 'done' and d['samples'] > 0.6 * expected
    out = {'valid': valid, 'samples': '%d of %d' % (d['samples'], expected), 'why': d['why'],
           'game_seconds': d['game_seconds'], 'bots': d['bots_seen'], 'lives': d['lives'],
           'finished reloads per slot': d['reloads'], 'reload starts per slot': d['reload_starts'],
           'lowest magazine + spare': d['min_total_ammo'], 'unarmed_s': round(d['unarmed_s'], 1),
           'calm seconds per slot': {k: round(v) for k, v in d['calm'].items()},
           'bad_attribution': d['bad_attribution']}
    bands = [('< 10 m', 0.0, 10.0), ('10-15 m', 10.0, 15.0), ('15-25 m', 15.0, 25.0), ('25-40 m', 25.0, 40.0),
             ('> 40 m', 40.0, 1e9), ('all', 0.0, 1e9)]
    for label, lo, hi in bands:
        rows = {}
        for slot, name in enumerate(SLOT_NAMES):
            t = _band(d['engaged'], slot, lo, hi)
            shots, hits = _band(d['shots'], slot, lo, hi), _band(d['hits'], slot, lo, hi)
            dmg, kills = _band(d['damage'], slot, lo, hi), _band(d['kills'], slot, lo, hi)
            if t or shots:
                all_t = sum(_band(d['engaged'], i, lo, hi) for i in range(len(SLOT_NAMES)))
                rows[name] = {'engaged_s': round(t, 1), 'share %': round(100.0 * t / all_t) if all_t else None,
                              'shots/s': round(shots / t, 2) if t else None,
                              'hit %': round(100.0 * hits / shots, 1) if shots else None,
                              'damage/s': round(dmg / t, 1) if t else None, 'kills': int(kills),
                              'damage to player': round(_band(d['damage_to_player'], slot, lo, hi))}
        out[label] = rows

    def median(values):
        values = sorted(values)
        return values[len(values) // 2] if values else None

    blind = sum(d.get('blind_shots', {}).values())
    out['shots without an enemy in focus'] = {
        'aimed': d.get('aimed_shots'), 'blind': d.get('blind_shots'),
        'blind %': round(100.0 * blind / (blind + d['aimed_shots']), 1) if blind + d.get('aimed_shots', 0) else None}
    lives = list(d.get('cover_lives', {}).values())
    cover_gaps = [b - a for v in lives for a, b in zip(v.get('cover_starts', []), v.get('cover_starts', [])[1:])]
    if lives:
        def total(key):
            return round(sum(v[key] for v in lives))

        def most_cover(seconds):
            """The most cover the design allows in that many seconds: the first cover_hold of every cover_cooldown."""
            return seconds // cover_cooldown * cover_hold + min(seconds % cover_cooldown, cover_hold)
        out['cover (seconds, all bots)'] = {
            'alive': total('alive_s'), 'below 40 % health': total('low_s'), 'NeedsCover': total('cover_s'),
            'NeedsCover below 40 % health': total('cover_low_s'),
            'most the design allows below 40 % health': round(sum(most_cover(v['low_s']) for v in lives)),
            'NeedsCover, standing still': total('cover_still_s'),
            'cover requests': sum(len(v.get('cover_starts', [])) for v in lives),
            'longest NeedsCover in one go': max(v['longest_cover_s'] for v in lives),
            'requests longer than %g s: lives' % (cover_hold + 0.5):
                sum(v['longest_cover_s'] > cover_hold + 0.5 for v in lives),
            'shortest time between two requests of one life': round(min(cover_gaps), 1) if cover_gaps else None,
            'requests less than %g s apart' % (cover_cooldown - 0.5):
                '%d of %d' % (sum(g < cover_cooldown - 0.5 for g in cover_gaps), len(cover_gaps)),
            'blind shots below 40 % health': total('blind_low')}
        out['lives with the most blind shots'] = [
            {k: round(v, 1) if isinstance(v, float) else v for k, v in life.items()}
            for life in sorted(lives, key=lambda v: -v['blind'])[:6]]
    long_frames = d.get('long_frames', [])
    out['long frames (game time, real seconds)'] = long_frames[:12]
    out['long frames within 1 s after a switch'] = sum(
        1 for t, _ in long_frames if any(0.0 <= t - s['t'] <= 1.0 for s in d['switches']))
    out['seconds between two shots (shortest, median)'] = {
        SLOT_NAMES[int(k)]: [min(v), median(v)] for k, v in d.get('shot_gaps', {}).items()}
    switches = d['switches']
    gaps = [s['since_last'] for s in switches if s['since_last'] is not None and s['to'] != 1]
    pairs = {}
    for s in switches:
        k = '%s -> %s%s' % (SLOT_NAMES[s['from']], SLOT_NAMES[s['to']], '' if s['dist'] is not None else ' (no enemy)')
        pairs.setdefault(k, []).append(s['dist'])
    out['switches'] = {
        'count': len(switches),
        'per bot and minute': round(len(switches) / max(d['bots_seen'], 1) / max(d['game_seconds'] / 60.0, 0.01), 2),
        'pairs (count, shortest and longest distance in m)':
            {k: [len(v)] + ([min(v), max(v)] if v[0] is not None else []) for k, v in pairs.items()},
        'shortest gap before a switch to another gun than the KA-74U (s)': min(gaps) if gaps else None,
        'to an empty magazine with an enemy in sight':
            sum(1 for s in switches if s.get('mag_to_before', s['mag_to']) == 0 and s['dist'] is not None),
        'cutting a reload short, not to the KA-74U': sum(1 for s in switches if s['cut_reload'] and s['to'] != 1)}

    lo_k, hi_k = 1.0 - variation, 1.0 + variation
    limits = {(0, 1): (0.0, close * hi_k - margin), (2, 1): (0.0, close * hi_k - margin),
              (1, 0): (close * lo_k + margin, far * hi_k + margin),
              (2, 0): (close * lo_k - margin, far * hi_k - margin),
              (0, 2): (far * lo_k + margin, 1e9), (1, 2): (far * lo_k + margin, 1e9)}
    wrong = [s for s in switches if s['dist'] is not None and
             not limits[(s['from'], s['to'])][0] - slack <= s['dist'] <= limits[(s['from'], s['to'])][1] + slack]
    out['switches at a wrong distance'] = wrong[:10]
    far = [s for s in switches if s['dist'] is not None and s['dist'] > OUT_OF_SIGHT_M]
    unseen = [s for s in far if s.get('age', 0.0) < NEW_LIFE_S]
    out['switches for an enemy beyond %g m (game time, age, distance)' % OUT_OF_SIGHT_M] = [
        (s['t'], s.get('age'), s['dist']) for s in far[:10]]
    out['respawns'] = d.get('respawns')
    out['new lives that still know an enemy from the last one (game time, age, distances)'] = d.get('known_at_respawn')
    out['seconds with an enemy out of sight in focus'] = round(
        sum(_band(d['engaged'], i, OUT_OF_SIGHT_M, 1e9) for i in range(len(SLOT_NAMES))), 1)

    def reloaded_then_rifle(entry):
        full = [i for i, (_, slot, mag) in enumerate(entry['timeline']) if slot == entry['slot'] and mag in (10, 30)]
        return bool(full) and any(slot == 0 for _, slot, _ in entry['timeline'][full[0] + 1:])

    calm = d.get('calm_reload', {})
    out['emptied guns: [game time, slot in hand, rounds in the emptied gun]'] = {
        '%s (%s)' % (k[-2:], SLOT_NAMES[v['slot']]): v['timeline'] for k, v in calm.items()}

    def share_within(slot, lo, hi, low, high, min_s=5.0):
        """Is the gun's share of the fighting between lo and hi m within low..high (if there was enough fighting)?"""
        t_all = sum(_band(d['engaged'], i, lo, hi) for i in range(len(SLOT_NAMES)))
        return low < _band(d['engaged'], slot, lo, hi) / t_all < high if t_all >= min_s else 'not enough fights there'

    out['checks'] = {
        'all three guns fired': all(_band(d['shots'], s, 0.0, 1e9) > 0 for s in range(3)),
        'every gun reloads': all(d['reloads'].get(str(s), 0) > 0 for s in range(3)),
        'bots switch guns, always at an allowed distance': len(switches) > 0 and not wrong,
        'a new life knows no enemy from the last one': not unseen and not d.get('known_at_respawn'),
        'up close (< 10 m) mostly the KA-74U': share_within(1, 0.0, 10.0, 0.5, 1.1),
        'at 25-40 m mostly the AR4': share_within(0, 25.0, 40.0, 0.6, 1.1),
        'some but not all bots use the KA-Val (10-60 % beyond 45 m)': share_within(2, 45.0, 1e9, 0.1, 0.6),
        'no switch to an empty gun with an enemy in sight':
            out['switches']['to an empty magazine with an enemy in sight'] == 0,
        'no reload cut short, except to take the KA-74U':
            out['switches']['cutting a reload short, not to the KA-74U'] == 0,
        'empty guns are reloaded when no enemy is near, then the AR4 again':
            len(calm) == 2 and all(reloaded_then_rifle(v) for v in calm.values()),
        'bots hardly ever fire without an enemy in focus (< 5 %)':
            blind < 0.05 * (blind + d['aimed_shots']) if blind + d.get('aimed_shots', 0) else 'not recorded',
        'bots take cover': any(v.get('cover_starts') for v in lives) if lives else 'not recorded',
        'a bot asks for cover for %g s at most' % cover_hold:
            all(v['longest_cover_s'] <= cover_hold + 0.5 for v in lives) if lives else 'not recorded',
        'at least %g s between two cover requests of one life' % cover_cooldown:
            min(cover_gaps) >= cover_cooldown - 0.5 if cover_gaps else 'not recorded',
        'never unarmed': d['unarmed_s'] < 0.5,
        'never out of ammo': bool(d['min_total_ammo']) and min(d['min_total_ammo'].values()) > 0}
    return out
