"""Resaves the project's Niagara systems so their compiled scripts match UE 5.9 (run in the editor).

Lyra's effects were saved by UE 5.8. Under 5.9 their scripts no longer match their graphs
(UNiagaraScript::AreScriptAndSourceSynchronized), so UNiagaraSystem::PostLoad marks them for an on-demand compile
(fx.Niagara.OnDemandCompileEnabled 2) and the first activation in a game process waits for that compile - in the
uncooked -game perf runs NS_CharacterSpawnIn (respawn effect) stalled the game up to 80 s, the weapon effects 5-15 s,
in every run, because nothing stored the result. Saving a system compiles it first (UNiagaraSystem::PreSave ->
WaitForCompilationComplete) and stores the up-to-date script data in the package. A cooked build compiles these at
cook time, so this only matters for editor and -game sessions - but those are where the game is played and measured.

    import sys; sys.path.append('<LyraForest>/Tools/fx'); import ue_niagara_resave as nr
    paths = nr.systems()            # every NiagaraSystem outside the engine
    nr.resave(paths[0:5])           # small batches: each save may wait for a compile
"""
import time

import unreal

ROOTS = ('/Game', '/ShooterCore', '/ForestOps', '/TopDownArena')


def systems():
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    flt = unreal.ARFilter(class_paths=[unreal.TopLevelAssetPath('/Script/Niagara', 'NiagaraSystem')],
                          package_paths=list(ROOTS), recursive_paths=True)
    return sorted({str(a.package_name) for a in ar.get_assets(flt)})


def resave(paths):
    done = []
    for path in paths:
        t0 = time.time()
        system = unreal.load_asset(path)
        if system is None:
            done.append((path, 'load failed'))
            continue
        ok = unreal.EditorAssetLibrary.save_loaded_asset(system, False)
        done.append((path.split('/')[-1], ok, round(time.time() - t0, 1)))
    unreal.SystemLibrary.collect_garbage()
    return done
