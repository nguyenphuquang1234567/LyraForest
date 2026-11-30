"""Options > Controls page: display names and categories of the keyboard / mouse bindings (run in the editor).

Lyra builds the page from the Enhanced Input user settings: one row per player-mappable mapping, grouped by the mapping's
display category (ULyraGameSettingRegistry::InitializeMouseAndKeyboardSettings, which LyraForest sorts by the category
and row order below - keep both lists in sync with that C++ file). Names come from the input action's
PlayerMappableKeySettings, or from the mapping's own settings when it overrides them (Lyra's W/A/S/D moves).
IA_SwitchShoulder had no settings, so V was missing from the page; it gets them here.

    import sys; sys.path.append('<LyraForest>/Tools/input'); import ue_controls as uc
    uc.apply()          # sets names / categories, saves the changed assets (at most 8 per batch, GC in between)
    uc.report()         # [action, key, display name, category] for every keyboard / mouse mapping
"""
import unreal

IMCS = ['/Game/Input/Mappings/IMC_Default', '/ShooterCore/Input/Mappings/IMC_ShooterGame_KBM', '/ForestOps/Input/IMC_ForestOps']

# input action -> (display name, category); the row order on the page follows the C++ RowOrder list
ACTIONS = {
    'IA_Jump': ('Jump', 'Movement'),
    'IA_Crouch': ('Crouch', 'Movement'),
    'IA_Ability_Dash': ('Dash', 'Movement'),
    'IA_AutoRun': ('Auto-Run', 'Movement'),
    'IA_Weapon_Fire': ('Fire', 'Combat'),
    'IA_Weapon_Fire_Auto': ('Fire (Automatic)', 'Combat'),
    'IA_ADS': ('Aim Down Sights', 'Combat'),
    'IA_Weapon_Reload': ('Reload', 'Combat'),
    'IA_Melee': ('Melee', 'Combat'),
    'IA_Grenade': ('Throw Grenade', 'Combat'),
    'IA_QuickSlot1': ('Weapon 1 - AR4', 'Weapons'),
    'IA_QuickSlot2': ('Weapon 2 - KA-74U', 'Weapons'),
    'IA_QuickSlot3': ('Weapon 3 - KA-Val', 'Weapons'),
    'IA_QuickSlot_CycleForward': ('Next Weapon', 'Weapons'),
    'IA_QuickSlot_CycleBackward': ('Previous Weapon', 'Weapons'),
    'IA_SwitchShoulder': ('Switch Shoulder', 'Camera'),
    'IA_ShowScoreboard': ('Scoreboard', 'Other'),
    'IA_Emote': ('Emote', 'Other'),
}
# Lyra's IMC_Default moves override the action's settings per key
MOVE_KEYS = {'W': 'Move Forward', 'S': 'Move Backward', 'A': 'Move Left', 'D': 'Move Right'}
NEW_SETTINGS_NAME = {'IA_SwitchShoulder': 'SwitchShoulder'}


def _mappings(imc):
    return list(imc.get_editor_property('default_key_mappings').get_editor_property('mappings'))


def _set_text(obj, prop, value):
    if str(obj.get_editor_property(prop)) != value:
        obj.set_editor_property(prop, value)
        return True
    return False


def apply():
    changed = {}
    for path in IMCS:
        imc = unreal.load_asset(path)
        for m in _mappings(imc):
            action = m.get_editor_property('action')
            key = str(m.get_editor_property('key').get_editor_property('key_name'))
            if not action:
                continue
            if action.get_name() == 'IA_Move' and key in MOVE_KEYS:
                s = m.get_editor_property('player_mappable_key_settings')
                if s and (_set_text(s, 'display_name', MOVE_KEYS[key]) | _set_text(s, 'display_category', 'Movement')):
                    changed[imc.get_path_name()] = imc
                continue
            spec = ACTIONS.get(action.get_name())
            if not spec:
                continue
            s = action.get_editor_property('player_mappable_key_settings')
            if s is None:
                s = unreal.new_object(unreal.PlayerMappableKeySettings, outer=action)
                s.set_editor_property('name', NEW_SETTINGS_NAME.get(action.get_name(), action.get_name()))
                action.set_editor_property('player_mappable_key_settings', s)
                changed[action.get_path_name()] = action
            if _set_text(s, 'display_name', spec[0]) | _set_text(s, 'display_category', spec[1]):
                changed[action.get_path_name()] = action
    assets = list(changed.values())
    saved = []
    for i in range(0, len(assets), 8):
        for a in assets[i:i + 8]:
            a.modify()
            saved.append([a.get_name(), unreal.EditorAssetLibrary.save_loaded_asset(a, False)])
        unreal.SystemLibrary.collect_garbage()
    return saved


def report():
    rows = []
    for path in IMCS:
        imc = unreal.load_asset(path)
        for m in _mappings(imc):
            action = m.get_editor_property('action')
            key = str(m.get_editor_property('key').get_editor_property('key_name'))
            if not action or 'Gamepad' in key or key == 'Mouse2D':
                continue
            behavior = str(m.get_editor_property('setting_behavior'))
            s = m.get_editor_property('player_mappable_key_settings') if 'OVERRIDE' in behavior else action.get_editor_property('player_mappable_key_settings')
            rows.append([action.get_name(), key, str(s.get_editor_property('display_name')) if s else None,
                         str(s.get_editor_property('display_category')) if s else None])
    return rows
