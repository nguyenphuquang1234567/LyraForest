"""ForestOps weapons built from Lyra's own rifle (run in the editor). Lyra's ShooterCore assets stay untouched.

For each weapon the /ShooterCore/Weapons/Rifle set is duplicated into /ForestOps/Weapons/<Name> (ID_, WID_, B_,
B_WeaponInstance_, GA fire/reload, GE damage, AbilitySet, pickup data), renamed, and its internal references are
re-pointed to the copies (UEditorAssetLibrary::DuplicateDirectory leaves them pointing at the rifle). Then the
held mesh (an FPS Weapon Bundle "_Y" mesh: barrel along +Y like Lyra's SK_Rifle, so Lyra's weapon_r attach transform
fits), the damage, fire interval, range and spread are set. The rifle's gameplay cue, ammo counter and reticle are
shared (one cue per tag). Semi-automatic weapons take a copy of Lyra's pistol fire ability instead of the auto one.

    import sys; sys.path.append('<LyraForest>/Tools/weapons'); import ue_weapons as uw; uw.build_all()
"""
import unreal

EAL = unreal.EditorAssetLibrary
SRC = '/ShooterCore/Weapons/Rifle'
FPS = '/Game/FPS_Weapon_Bundle/Weapons/Meshes/'

WEAPONS = {
    # name: mesh, pickup static mesh, damage, fire interval s, semi-auto, max range cm, spread multipliers
    #       (standing still, crouching, jumping), bullet sweep radius, magazine
    'AR':     dict(mesh=FPS + 'AR4/SK_AR4', pickup=FPS + 'AR4/SM_AR4', damage=22.0, interval=0.100, semi=False,
                   range=25000.0, spread=(0.8, 0.6, 1.6), sweep=4.0, display='AR4 Assault Rifle',
                   cue='GameplayCue.Weapon.Rifle.Fire'),
    'SMG':    dict(mesh=FPS + 'KA74U/SK_KA74U_Y', pickup=FPS + 'KA74U/SM_KA74U_Y', damage=16.0, interval=0.070, semi=False,
                   range=9000.0, spread=(1.1, 0.8, 2.0), sweep=5.0, display='KA-74U Carbine',
                   cue='GameplayCue.Weapon.Pistol.Fire'),          # lighter, snappier report than the rifle
    'Sniper': dict(mesh=FPS + 'KA_Val/SK_KA_Val_Y', pickup=FPS + 'KA_Val/SM_KA_Val_Y', damage=90.0, interval=1.000, semi=True,
                   range=50000.0, spread=(0.6, 0.45, 3.0), sweep=1.5, display='KA-Val Marksman Rifle', mag=10,
                   cue='GameplayCue.Weapon.Shotgun.Fire'),        # heavy single report + bigger camera kick
}


def _cls(path):
    bp = unreal.load_asset(path)
    return bp.generated_class() if bp else None


def _cdo(path):
    return unreal.get_default_object(_cls(path))


def _compile_save(path):
    bp = unreal.load_asset(path)
    if isinstance(bp, unreal.Blueprint):
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    EAL.save_loaded_asset(bp, False)


def make(name):
    spec = WEAPONS[name]
    dst = '/ForestOps/Weapons/' + name
    log = []
    if not EAL.does_directory_exist(dst):
        EAL.duplicate_directory(SRC, dst)
        ar = unreal.AssetRegistryHelpers.get_asset_registry()
        for a in ar.get_assets_by_path(dst, False):
            old = str(a.package_name)
            short = str(a.asset_name)
            if short.startswith(('GCN_', 'W_')):
                EAL.delete_asset(old)                       # shared with the rifle
                continue
            new_short = short.replace('RifleAuto', name).replace('Rifle', name)
            if new_short != short:
                EAL.rename_asset(old, '%s/%s' % (dst, new_short))
        log.append('duplicated')
    P = lambda s: '%s/%s' % (dst, s)
    fire_path = P('GA_Weapon_Fire_%s_Auto' % name)
    if spec['semi']:
        # semi-automatic: a copy of Lyra's pistol fire ability (one shot per press) replaces the auto ability
        semi_path = P('GA_Weapon_Fire_%s' % name)
        if not EAL.does_asset_exist(semi_path):
            EAL.duplicate_asset('/ShooterCore/Weapons/Pistol/GA_Weapon_Fire_Pistol', semi_path)
        if EAL.does_asset_exist(fire_path):
            EAL.delete_asset(fire_path)
        fire_path = semi_path

    # --- re-point references
    wid = _cdo(P('WID_' + name))
    # (setting ActorToSpawn on the struct copies is silently dropped -> text round trip)
    t = unreal.ForestOpsEditorLibrary.get_property_as_text(wid, 'ActorsToSpawn')
    unreal.ForestOpsEditorLibrary.set_property_from_text(
        wid, 'ActorsToSpawn', t.replace(SRC + '/B_Rifle.B_Rifle_C', '%s/B_%s.B_%s_C' % (dst, name, name)))
    wid.set_editor_property('instance_type', _cls(P('B_WeaponInstance_' + name)))
    wid.set_editor_property('ability_sets_to_grant', [unreal.load_asset(P('AbilitySet_Shooter' + name))])

    # LyraAbilitySet entries are EditDefaultsOnly: rebuild the array as text and import it with the ForestOps helper
    aset = unreal.load_asset(P('AbilitySet_Shooter' + name))
    entries = []
    for g in aset.get_editor_property('granted_gameplay_abilities'):
        c = g.get_editor_property('ability')
        cn = c.get_name() if c else ''
        cpath = c.get_path_name() if c else ''
        if cn.startswith('GA_Weapon_Fire_Rifle'):
            cpath = _cls(fire_path).get_path_name()
        elif cn.startswith('GA_Weapon_Reload_Rifle'):
            cpath = _cls(P('GA_Weapon_Reload_' + name)).get_path_name()
        tag = str(g.get_editor_property('input_tag').get_editor_property('tag_name'))
        entries.append('(Ability="%s",AbilityLevel=%d,InputTag=(TagName="%s"))' % (cpath, g.get_editor_property('ability_level'), tag))
    ok = unreal.ForestOpsEditorLibrary.set_property_from_text(aset, 'GrantedGameplayAbilities', '(' + ','.join(entries) + ')')
    log.append('abilityset %s %d entries' % (ok, len(entries)))
    EAL.save_loaded_asset(aset, False)

    fire = _cdo(fire_path)
    fire.set_editor_property('ge_damage', _cls(P('GE_Damage_' + name)))
    fire.set_editor_property('fire_delay_time_secs', spec['interval'])
    rifle_fire = _cdo(SRC + '/GA_Weapon_Fire_Rifle_Auto')
    fire.set_editor_property('character_fire_montage', rifle_fire.get_editor_property('character_fire_montage'))
    # firing sound + muzzle flash: one of Lyra's fire cues per weapon (GA_Weapon_Fire executes "Gameplay Cue TagFiring")
    FOL_ = unreal.ForestOpsEditorLibrary
    FOL_.set_property_from_text(fire, 'Gameplay Cue TagFiring', '(TagName="%s")' % spec.get('cue', 'GameplayCue.Weapon.Rifle.Fire'))
    FOL_.set_property_from_text(fire, 'GameplayCue_Impact', '(TagName="GameplayCue.Weapon.Rifle.Impact")')

    # damage: Executions[].CalculationModifiers[].ModifierMagnitude.ScalableFloatMagnitude is EditDefaultsOnly ->
    # export the property as text, swap the BaseDamage value, re-import (ForestOps editor helpers)
    import re
    ge = _cdo(P('GE_Damage_' + name))
    txt = unreal.ForestOpsEditorLibrary.get_property_as_text(ge, 'Executions')
    new_txt, n = re.subn(r'(ScalableFloatMagnitude=\(Value=)[0-9.\-]+', lambda mm: mm.group(1) + '%.6f' % spec['damage'], txt, count=1)
    ok = unreal.ForestOpsEditorLibrary.set_property_from_text(ge, 'Executions', new_txt) if n else False
    log.append('damage %s (%d)' % (ok, n))

    wi = _cdo(P('B_WeaponInstance_' + name))
    wi.set_editor_property('max_damage_range', spec['range'])
    wi.set_editor_property('bullet_trace_sweep_radius', spec['sweep'])
    a, b, c = spec['spread']
    wi.set_editor_property('spread_angle_multiplier_standing_still', a)
    wi.set_editor_property('spread_angle_multiplier_crouching', b)
    wi.set_editor_property('spread_angle_multiplier_jumping_or_falling', c)

    idd = _cdo(P('ID_' + name))
    frags = idd.get_editor_property('fragments')
    mesh = unreal.load_asset(spec['mesh'])
    FOL = unreal.ForestOpsEditorLibrary
    for f in frags:
        cn = f.get_class().get_name()
        if cn == 'InventoryFragment_EquippableItem':
            log.append('equip %s' % FOL.set_property_from_text(f, 'EquipmentDefinition', _cls(P('WID_' + name)).get_path_name()))
        elif cn == 'InventoryFragment_PickupIcon':
            FOL.set_property_from_text(f, 'SkeletalMesh', mesh.get_path_name())
            FOL.set_property_from_text(f, 'DisplayName', 'NSLOCTEXT("ForestOps", "%sName", "%s")' % (name, spec['display']))
        elif cn == 'InventoryFragment_SetStats' and spec.get('mag'):
            st = FOL.get_property_as_text(f, 'InitialItemStats')
            import re as _re
            st = _re.sub(r'(MagazineSize"\),\s*)[0-9]+', lambda mm: mm.group(1) + str(spec['mag']), st)
            st = _re.sub(r'(MagazineAmmo"\),\s*)[0-9]+', lambda mm: mm.group(1) + str(spec['mag']), st)
            st = _re.sub(r'(SpareAmmo"\),\s*)[0-9]+', lambda mm: mm.group(1) + str(spec['mag'] * 3), st)
            log.append('stats %s' % FOL.set_property_from_text(f, 'InitialItemStats', st))

    pick = unreal.load_asset(P('WeaponPickupData_' + name))
    for prop, val in (('inventory_item_definition', _cls(P('ID_' + name))), ('display_mesh', unreal.load_asset(spec['pickup']))):
        try:
            pick.set_editor_property(prop, val)
        except Exception as exc:
            log.append('pickup %s: %s' % (prop, str(exc)[:60]))
    EAL.save_loaded_asset(pick, False)

    # held mesh: the B_<name> component template (inherited from B_Weapon, overridden in the rifle copy)
    tmpl = unreal.find_object(None, '%s/B_%s.B_%s_C:SkeletalMesh_GEN_VARIABLE' % (dst, name, name))
    if tmpl:
        tmpl.set_editor_property('skeletal_mesh_asset', mesh)
        # a plain anim instance: Lyra's AN_PlayWeaponMontage plays rifle montages on it (ignored for this skeleton)
        # instead of reading a None anim instance
        tmpl.set_editor_property('anim_class', unreal.AnimInstance)
        log.append('mesh set')
    else:
        log.append('mesh template not found')

    for s in ('B_' + name, 'B_WeaponInstance_' + name, 'WID_' + name, 'ID_' + name, 'GE_Damage_' + name,
              'GA_Weapon_Reload_' + name):
        _compile_save(P(s))
    _compile_save(fire_path)
    # verify the mesh survived compilation
    tmpl = unreal.find_object(None, '%s/B_%s.B_%s_C:SkeletalMesh_GEN_VARIABLE' % (dst, name, name))
    m = tmpl.get_editor_property('skeletal_mesh_asset') if tmpl else None
    log.append('held mesh after compile: %s' % (m.get_name() if m else None))
    return log


def build_all():
    return {n: make(n) for n in WEAPONS}
