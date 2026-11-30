"""Fire rate test: the player holds the trigger with each gun; the time between two shots must be the gun's own delay.

Run in the editor (execute_python) while L_HollowPines plays in PIE, in the first seconds of a match:
    import sys; sys.path.append('<LyraForest>/Tools/tests'); import ue_fire_rate_test as fr
    await fr.run()            # about 15 s, no picture needed

A shot is a decrease of the gun's magazine, looked at on every frame. An automatic gun fires again on the first frame
after its fire ability (GA_Weapon_Fire) has ended, so a gap is its FireDelayTimeSecs plus up to about two frames, never
less: at 60 fps the AR4 (0.1 s) fires about 510 rounds per minute and the KA-74U (0.07 s) 600. The editor's
"Use Less CPU when in Background" is off in memory during the run.
"""
import asyncio

import unreal

GUNS = {'AR4': (0, 0.1), 'KA-74U': (1, 0.07), 'KA-Val': (2, 1.0)}   # quick bar slot, FireDelayTimeSecs
HOLD_S = {'AR4': 2.0, 'KA-74U': 1.5, 'KA-Val': 6.5}
SETTLE_S = 2.0
TOLERANCE_S = 0.02            # on top of two frames: one for the timer, one to fire again
MAG = 'Lyra.ShooterGame.Weapon.MagazineAmmo'
SIZE = 'Lyra.ShooterGame.Weapon.MagazineSize'


def _world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()


def _time():
    return unreal.GameplayStatics.get_time_seconds(_world())


async def _wait(seconds):
    end = _time() + seconds
    while _time() < end:
        await asyncio.sleep(0.0)


def _tag(name):
    tag = unreal.GameplayTag()
    tag.import_text('(TagName="%s")' % name)
    return tag


def _throttle(value):
    cdo = unreal.get_default_object(unreal.load_class(None, '/Script/UnrealEd.EditorPerformanceSettings'))
    old = cdo.get_editor_property('bThrottleCPUWhenNotForeground')
    cdo.set_editor_property('bThrottleCPUWhenNotForeground', value)
    return old


def _key(down):
    pc = unreal.GameplayStatics.get_player_controller(_world(), 0)
    unreal.SystemLibrary.execute_console_command(_world(), 'Input.%skey LeftMouseButton' % ('+' if down else '-'), pc)


async def _hold(pc, name):
    slot, delay = GUNS[name]
    pawn, bar = pc.get_controlled_pawn(), pc.get_component_by_class(unreal.LyraQuickBarComponent)
    payload = unreal.GameplayEventData()
    payload.set_editor_property('event_magnitude', float(slot))
    select = _tag('InputTag.Ability.Quickslot.SelectSlot')
    unreal.AbilitySystemLibrary.send_gameplay_event_to_actor(pawn, select, payload)
    await _wait(SETTLE_S)
    item, mag = list(bar.get_slots())[slot], _tag(MAG)
    item.add_stat_tag_stack(mag, item.get_stat_tag_stack_count(_tag(SIZE)) - item.get_stat_tag_stack_count(mag))
    last, shots, start = item.get_stat_tag_stack_count(mag), [], _time()
    frames, seen = 0, start          # game frames: this loop runs more than once per frame
    _key(True)
    while _time() < start + HOLD_S[name]:
        await asyncio.sleep(0.0)
        time, now = _time(), item.get_stat_tag_stack_count(mag)
        if time != seen:
            frames, seen = frames + 1, time
        if now < last:
            shots.append(time)
        last = now
    _key(False)
    gaps = [b - a for a, b in zip(shots, shots[1:])]
    frame = HOLD_S[name] / max(frames, 1)
    row = {'gun': name, 'meant gap s': delay, 'shots': len(shots), 'frame ms': round(1000 * frame, 1),
           'shortest gap s': round(min(gaps), 3) if gaps else None,
           'longest gap s': round(max(gaps), 3) if gaps else None,
           'average gap s': round(sum(gaps) / len(gaps), 3) if gaps else None}
    if gaps:
        row['rounds per minute'] = round(60 * len(gaps) / sum(gaps))
        row['ok'] = min(gaps) >= delay - 0.01 and max(gaps) <= delay + 2 * frame + TOLERANCE_S
    else:
        row['ok'] = False
    return row


async def run(guns=('KA-Val', 'AR4', 'KA-74U')):
    world = _world()
    if world is None:
        return 'PIE is not running'
    throttle = _throttle(False)
    for cmd in ('ShowFlag.Rendering 0', 't.MaxFPS 60', 'slomo 1'):
        unreal.SystemLibrary.execute_console_command(world, cmd)
    try:
        pc = unreal.GameplayStatics.get_player_controller(world, 0)
        rows = [await _hold(pc, name) for name in guns]
    finally:
        _key(False)
        _throttle(throttle)
    return {'guns ok': '%d of %d' % (sum(r['ok'] for r in rows), len(rows)), 'rows': rows}
