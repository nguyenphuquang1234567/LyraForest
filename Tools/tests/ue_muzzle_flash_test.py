"""Muzzle flash test: size, direction and place of the flash when the player fires soon after taking out a gun.

Run in the editor (execute_python) while L_HollowPines plays in PIE, in the first seconds of a match (no enemy near):
    import sys; sys.path.append('<LyraForest>/Tools/tests'); import ue_muzzle_flash_test as mf
    await mf.run(slots=(1, 2))      # about 40 s per two guns: one call for all three would pass MCP's 60 s limit
    await mf.run(slots=(0,))        # needs the picture (see below)

Lyra hides a gun that has just been taken out: for the first 0.43 s of AM_MM_Rifle_Equip the curve ScaleDownWeaponR
makes ABP_ItemAnimLayersBase scale the bone weapon_r, and the gun attached to it, to 5 %. Firing in that time is
allowed; the fire montage then cuts the equip montage short and the gun is back at full size and in its aiming pose
almost at once (0.03 s in one capture). A flash that keeps its size or direction relative to the hidden gun comes out
20 times too big and points somewhere else. Each case switches to a gun, fires one short press DELAYS after the switch
and looks at every flash on every frame for WATCH_S:
    size       largest world scale of a flash (1 = right)
    angle      largest angle between the flash and the aim direction in the frame the flash appeared (degrees)
    offset     largest distance between the flash and the gun's Muzzle socket (cm)
    turned     how far the view turned meanwhile (degrees), and the mouse movement the game received. A flash keeps
               the direction of its shot, so turning the view is not an error. The view turned in some shots of two
               early runs and in none of the 54 cases recorded since (the cause was not found).
The bones only follow the animation while the soldier is rendered, so this test turns rendering on for its run (and
off again). The editor's "Use Less CPU when in Background" is off in memory meanwhile.
"""
import asyncio
import math

import unreal

DELAYS = (0.05, 0.1, 0.2, 0.3, 0.4, 1.0)
WATCH_S = 0.45
SETTLE_S = 1.7
FLASHES = ('FXS_NS_MuzzleFlash_03', 'FXS_NS_MuzzleFlash_05')
GUNS = {'B_AR_C': 'AR4', 'B_SMG_C': 'KA-74U', 'B_Sniper_C': 'KA-Val'}
MAX_SIZE, MIN_SIZE, MAX_ANGLE, MAX_OFFSET = 1.05, 0.95, 15.0, 5.0


def _world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()


def _time():
    return unreal.GameplayStatics.get_time_seconds(_world())


async def _wait(seconds):
    end = _time() + seconds
    while _time() < end:
        await asyncio.sleep(0.0)


def _throttle(value):
    cdo = unreal.get_default_object(unreal.load_class(None, '/Script/UnrealEd.EditorPerformanceSettings'))
    old = cdo.get_editor_property('bThrottleCPUWhenNotForeground')
    cdo.set_editor_property('bThrottleCPUWhenNotForeground', value)
    return old


def _gun(pawn):
    for actor in pawn.get_attached_actors():
        if actor.get_class().get_name() in GUNS:
            return actor, actor.get_component_by_class(unreal.SkeletalMeshComponent)
    return None, None


def _flashes(mesh):
    found = []
    for child in mesh.get_children_components(True):
        if isinstance(child, unreal.NiagaraComponent) and child.get_asset() and child.get_asset().get_name() in FLASHES:
            found.append(child)
    return found


def _angle(a, b):
    dot = max(-1.0, min(1.0, a.x * b.x + a.y * b.y + a.z * b.z))
    return math.degrees(math.acos(dot))


def _select(pawn, slot):
    tag = unreal.GameplayTag()
    tag.import_text('(TagName="InputTag.Ability.Quickslot.SelectSlot")')
    payload = unreal.GameplayEventData()
    payload.set_editor_property('event_magnitude', float(slot))
    unreal.AbilitySystemLibrary.send_gameplay_event_to_actor(pawn, tag, payload)


def _refill(bar, slot):
    """Fills the magazine, so a later case does not fail for want of ammo."""
    item = list(bar.get_slots())[slot]
    tags = []
    for name in ('MagazineSize', 'MagazineAmmo'):
        tag = unreal.GameplayTag()
        tag.import_text('(TagName="Lyra.ShooterGame.Weapon.%s")' % name)
        tags.append(tag)
    item.add_stat_tag_stack(tags[1], item.get_stat_tag_stack_count(tags[0]) - item.get_stat_tag_stack_count(tags[1]))


def _key(down):
    pc = unreal.GameplayStatics.get_player_controller(_world(), 0)
    unreal.SystemLibrary.execute_console_command(_world(), 'Input.%skey LeftMouseButton' % ('+' if down else '-'), pc)


async def _case(pc, slot, delay):
    pawn = pc.get_controlled_pawn()
    bar = pc.get_component_by_class(unreal.LyraQuickBarComponent)
    if bar.get_active_slot_index() == slot:
        _select(pawn, (slot + 1) % 3)
        await _wait(SETTLE_S)
    _refill(bar, slot)
    _select(pawn, slot)
    await _wait(delay)
    gun, mesh = _gun(pawn)
    row = {'gun': GUNS[gun.get_class().get_name()], 'fired after s': delay,
           'gun size when firing': round(mesh.get_socket_transform(
               'Muzzle', unreal.RelativeTransformSpace.RTS_WORLD).scale3d.x, 3)}
    old = {f.get_path_name() for f in _flashes(mesh)}
    size, small, angle, offset, turned, mouse, aims, start = 0.0, 99.0, 0.0, 0.0, 0.0, 0.0, {}, _time()
    first_aim = pc.get_control_rotation().get_forward_vector()
    _key(True)
    while _time() < start + WATCH_S:
        if _time() > start + 0.04:
            _key(False)
        await asyncio.sleep(0.0)
        gun, mesh = _gun(pawn)
        if mesh is None:
            break                      # the player was killed
        aim = pc.get_control_rotation().get_forward_vector()
        turned = max(turned, _angle(aim, first_aim))
        mouse += sum(abs(v) for v in pc.get_input_mouse_delta()[:2])
        muzzle = mesh.get_socket_location('Muzzle')
        for flash in _flashes(mesh):
            if flash.get_path_name() in old or not flash.is_active():
                continue
            shot_aim = aims.setdefault(flash.get_path_name(), aim)
            s = flash.get_world_scale()
            size, small = max(size, s.x, s.y, s.z), min(small, s.x, s.y, s.z)
            angle = max(angle, _angle(flash.get_forward_vector(), shot_aim))
            offset = max(offset, (flash.get_world_location() - muzzle).length())
    _key(False)
    row.update({'flashes': len(aims), 'largest size': round(size, 2), 'smallest size': round(small, 2),
                'angle off the aim': round(angle), 'offset cm': round(offset, 1), 'view turned': round(turned),
                'mouse': round(mouse)})
    row['ok'] = (bool(aims) and size <= MAX_SIZE and small >= MIN_SIZE and angle <= MAX_ANGLE and offset <= MAX_OFFSET)
    await _wait(SETTLE_S)
    return row


async def run(slots=(1, 2, 0), delays=DELAYS):
    world = _world()
    if world is None:
        return 'PIE is not running'
    throttle = _throttle(False)
    for cmd in ('ShowFlag.Rendering 2', 't.MaxFPS 60'):
        unreal.SystemLibrary.execute_console_command(world, cmd)
    try:
        pc = unreal.GameplayStatics.get_player_controller(world, 0)
        bar = pc.get_component_by_class(unreal.LyraQuickBarComponent)
        for _ in range(200):
            if bar.get_active_slot_index() >= 0 and len([i for i in bar.get_slots() if i]) == 3:
                break
            await asyncio.sleep(0.05)
        await _wait(1.0)
        rows = [await _case(pc, slot, delay) for slot in slots for delay in delays]
    finally:
        _key(False)
        unreal.SystemLibrary.execute_console_command(world, 'ShowFlag.Rendering 0')
        _throttle(throttle)
    return {'cases ok': '%d of %d' % (sum(r['ok'] for r in rows), len(rows)), 'rows': rows}
