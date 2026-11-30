"""PIE checks for aiming and bot aim (run in the editor while L_HollowPines is playing in PIE).

Python runs on the game thread, so every call is one snapshot; call repeatedly from the MCP client to sample over time.

    import sys; sys.path.append('<LyraForest>/Tools/tests'); import ue_pie_checks as pc
    pc.equip_sniper()        # gives the local player the marksman rifle (Lyra inventory + quick bar slot 3)
    pc.hold_ads(True)        # presses the right mouse button (console Input.+key): key -> IMC_ShooterGame -> IA_ADS
    pc.scope_state()         # camera FOV and scope alpha (capture the game viewport to see the overlay)
    pc.hold_ads(False)
    pc.bot_aim()             # per bot: focus pawn, aim error the controller applies, actual angle off the target

USubsystemBlueprintLibrary is not exposed to Python and UUserWidget::WidgetTree is not readable from it, hence the
console key commands and the visual check of the reticle.
"""
import math

import unreal

IA_ADS = '/ShooterCore/Input/Actions/IA_ADS.IA_ADS'
ID_SNIPER = '/ForestOps/Weapons/Sniper/ID_Sniper'
IMC_DEFAULT = '/ShooterCore/Input/Mappings/IMC_ShooterGame.IMC_ShooterGame'


def world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()


def player():
    w = world()
    if not w:
        raise RuntimeError('PIE is not running')
    return unreal.GameplayStatics.get_player_controller(w, 0)


def _component(actor, class_name):
    for c in actor.get_components_by_class(unreal.ActorComponent):
        if c.get_class().get_name().startswith(class_name) or class_name in [k.get_name() for k in _parents(c.get_class())]:
            return c
    return None


def _parents(cls):
    out = []
    while cls:
        out.append(cls)
        cls = cls.get_super_class() if hasattr(cls, 'get_super_class') else None
    return out


def equip_sniper(slot=2):
    pc = player()
    inv = pc.get_component_by_class(unreal.LyraInventoryManagerComponent)
    qb = _component(pc, 'B_QuickBarComponent') or _component(pc, 'LyraQuickBarComponent')
    item = inv.add_item_definition(unreal.load_asset(ID_SNIPER).generated_class(), 1)
    qb.add_item_to_slot(slot, item)
    qb.set_active_slot_index(slot)
    return {'slot': slot, 'item': item.get_name()}


def hold_ads(press=True, key='RightMouseButton'):
    pc = player()
    unreal.SystemLibrary.execute_console_command(world(), ('Input.+key ' if press else 'Input.-key ') + key, pc)
    return press


def ads_key():
    """Keys mapped to IA_ADS in Lyra's keyboard / mouse mapping context."""
    imc = unreal.load_asset(IMC_DEFAULT)
    keys = []
    for m in imc.get_editor_property('default_key_mappings').get_editor_property('mappings'):
        if m.get_editor_property('action') and m.get_editor_property('action').get_name() == 'IA_ADS':
            keys.append(str(m.get_editor_property('key').get_editor_property('key_name')))
    return keys


def scope_state():
    pc = player()
    pawn = pc.get_controlled_pawn()
    scope = pawn.get_component_by_class(unreal.ForestOpsScopeComponent) if pawn else None
    return {'fov': round(pc.player_camera_manager.get_fov_angle(), 2),
            'scope_alpha': round(scope.get_scope_alpha(), 3) if scope else None}


def bot_aim():
    w = world()
    rows = []
    for ctrl in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.AIController):
        pawn = ctrl.get_controlled_pawn()
        focus = ctrl.get_focus_actor()
        row = {'bot': ctrl.get_name()[-12:], 'focus': focus.get_name()[-14:] if focus else None}
        err = getattr(ctrl, 'get_current_aim_error', None)
        row['aim_error'] = round(err(), 2) if err else None
        if pawn and isinstance(focus, unreal.Pawn):
            eye = pawn.get_actor_eyes_view_point()[0]
            to = focus.get_actor_location() - eye
            want = math.degrees(math.atan2(to.y, to.x))
            have = ctrl.get_control_rotation().yaw
            row['yaw_off'] = round(((have - want + 180.0) % 360.0) - 180.0, 2)
            row['dist_m'] = round(to.length() / 100.0, 1)
        rows.append(row)
    return rows
