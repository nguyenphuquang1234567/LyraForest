"""HUD health bar test: W_Healthbar scaled to the player's max health (200, ForestOpsRegenComponent).

Run in the editor (execute_python) BEFORE starting PIE; it waits for the PIE world, then samples every frame:
the local player's health / max health, the bar material's Health_Current / Health_Updated (fractions of max health,
as W_Healthbar's Health Changed event sets them), the HUD number and W_Healthbar's HealthMax variable. It applies
DamageSelf (Lyra cheat) and takes game viewport screenshots with the UI (Saved/Screenshots) at full health, after the
damage, during regeneration and when healed again.

    import sys; sys.path.append('<LyraForest>/Tools/tests'); import ue_healthbar_test as ht
    ht.start(out='/path/healthbar_test.json')      # then start PIE; results are written when the test is done

Checks (in the JSON summary):
  - spawn_min_current: lowest Health_Current before the damage. The first spawn raises max health 100 -> 200 at full
    health; that must not look like a heal from half a bar (expect 1.0).
  - after_damage: bar fraction, health and number a second after DamageSelf (expect 0.5, 100, 100 for 100 damage).
  - mismatches: frames where Health_Updated differs from health / max health by more than 0.01 (expect 0).
"""
import json

import unreal

WIDGET_CLASS = '/Game/UI/Hud/W_Healthbar.W_Healthbar_C'
DAMAGE = 100.0
DAMAGE_AT = 9.0                    # s after the PIE world appears (the player spawns during the first ~5 s)
SHOTS = [('full', 8.0), ('damaged', 10.2), ('regen', 15.0), ('healed', 19.5)]
END_AT = 20.0
WAIT_FOR_PIE = 120.0               # s

_test = None


def _world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()


class _HealthbarTest:
    def __init__(self, out):
        self.out = out
        self.t = 0.0
        self.waited = 0.0
        self.started = False
        self.samples = []
        self.events = []
        self.shots = list(SHOTS)
        self.damaged_at = None
        self.done = False
        self.widget_class = unreal.load_class(None, WIDGET_CLASS)
        self.handle = unreal.register_slate_post_tick_callback(self._tick)

    def _sample(self, world):
        pc = unreal.GameplayStatics.get_player_controller(world, 0)
        pawn = pc.get_controlled_pawn() if pc else None
        hc = pawn.get_component_by_class(unreal.LyraHealthComponent) if pawn else None
        widgets = unreal.WidgetLibrary.get_all_widgets_of_class(world, self.widget_class, False) or []
        w = widgets[0] if widgets else None
        mid = w.get_editor_property('BarBorderMID') if w else None
        num = w.get_editor_property('HealthNumber') if w else None
        return {
            't': round(self.t, 3),
            'health': round(hc.get_health(), 2) if hc else None,
            'max': round(hc.get_max_health(), 2) if hc else None,
            'cur': round(mid.get_scalar_parameter_value('Health_Current'), 4) if mid else None,
            'upd': round(mid.get_scalar_parameter_value('Health_Updated'), 4) if mid else None,
            'target': round(num.get_target_value(), 2) if num else None,
            'text': str(num.get_text()) if num else None,
            'var_max': round(w.get_editor_property('HealthMax'), 2) if w else None,
        }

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
            self.samples.append(self._sample(world))
            pc = unreal.GameplayStatics.get_player_controller(world, 0)
            if self.damaged_at is None and self.t >= DAMAGE_AT and pc:
                unreal.SystemLibrary.execute_console_command(world, 'DamageSelf %.0f' % DAMAGE, pc)
                self.damaged_at = self.t
                self.events.append([round(self.t, 3), 'DamageSelf %.0f' % DAMAGE])
            while self.shots and self.t >= self.shots[0][1] and pc:
                name = self.shots.pop(0)[0]
                unreal.SystemLibrary.execute_console_command(world, 'shot showui', pc)
                self.events.append([round(self.t, 3), 'shot ' + name])
                unreal.log('HBTEST shot %s at %.2f s' % (name, self.t))
            if self.t >= END_AT:
                self._finish('done')
        except Exception as e:
            unreal.log_warning('HBTEST error: %s' % e)
            self._finish('error %s' % e)

    def _finish(self, why):
        self.done = True
        unreal.unregister_slate_post_tick_callback(self.handle)
        full = [s for s in self.samples if s['cur'] is not None]
        before = [s for s in full if self.damaged_at is None or s['t'] < self.damaged_at]
        after = [s for s in full if self.damaged_at is not None and s['t'] >= self.damaged_at + 1.0]
        mismatches = [s for s in full if s['health'] is not None and s['max'] and abs(s['upd'] - s['health'] / s['max']) > 0.01]
        summary = {
            'why': why,
            'frames': len(self.samples),
            'first_widget_t': full[0]['t'] if full else None,
            'spawn_min_current': min((s['cur'] for s in before), default=None),
            'spawn_min_updated': min((s['upd'] for s in before), default=None),
            'spawn_numbers': sorted({s['text'] for s in before if s['text']}),
            'after_damage': after[0] if after else None,
            'mismatches': len(mismatches),
            'first_mismatches': mismatches[:5],
            'last': self.samples[-1] if self.samples else None,
            'events': self.events,
        }
        with open(self.out, 'w') as f:
            json.dump({'summary': summary, 'samples': self.samples[::3]}, f, indent=1)
        unreal.log('HBTEST finished (%s): %s' % (why, json.dumps(summary)[:600]))


def start(out):
    global _test
    _test = _HealthbarTest(out)
    return 'healthbar test armed; start PIE'
