"""Slims scanned Nanite meshes for a 24 GB Mac (run in the editor, a few meshes per call, without the forest map open).

The Megascans tree packs ship every tree with Nanite *and* 6 classic LODs (up to 1.1 M vertices each) plus an
impostor LOD whose material pulls in 4K-8K impostor textures. With Nanite on, none of that is drawn, but the editor
still loads it: opening L_HollowPines cost ~6.5 GB of CPU memory. For each mesh: drop the impostor material slot's
material (unreferenced -> never loaded), remove LODs 1..N, and keep a small Nanite fallback (relative error 1.0) for
ray tracing / non-Nanite paths. Saves each mesh and runs garbage collection.

    import sys; sys.path.append('<LyraForest>/Tools/forest'); import ue_strip_lods as sl
    sl.strip_many(sl.targets()[0:4])
"""
import unreal

SMES = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
ROOTS = ['/Game/EuropeanBeech/Geometry/SimpleWind', '/Game/BlackAlder/Geometry/SimpleWind',
         '/Game/PN_interactiveSpruceForest/Meshes', '/Game/Fab/Megascans/Plants']


def targets():
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    out = []
    for root in ROOTS:
        f = unreal.ARFilter(package_paths=[root], recursive_paths=True,
                            class_paths=[unreal.TopLevelAssetPath('/Script/Engine', 'StaticMesh')])
        out += sorted(str(a.package_name) for a in ar.get_assets(f)
                      if '/ExampleContent/' not in str(a.package_name) and '/low/' not in str(a.package_name))
    return out


def strip(path):
    """All edits are made without change notifications, then ONE rebuild (remove_lods or set_nanite_settings)."""
    sm = unreal.load_asset(path)
    if sm is None:
        return path, 'missing'
    never = unreal.PropertyAccessChangeNotifyMode.NEVER
    lods0 = SMES.get_lod_count(sm)
    ns = sm.get_editor_property('nanite_settings')
    if not ns.enabled:
        return path.split('/')[-1], 'not nanite, skipped (%d lods)' % lods0
    did = []
    mats = sm.get_editor_property('static_materials')
    if any(str(m.material_slot_name) == 'Impostor' and m.material_interface for m in mats):
        for m in mats:
            if str(m.material_slot_name) == 'Impostor':
                m.set_editor_property('material_interface', None)
        sm.set_editor_property('static_materials', mats, never)
        did.append('impostor-mat')
    fb = (ns.get_editor_property('fallback_target') != unreal.NaniteFallbackTarget.RELATIVE_ERROR
          or ns.get_editor_property('fallback_relative_error') < 0.99)
    if fb:
        ns.set_editor_property('fallback_target', unreal.NaniteFallbackTarget.RELATIVE_ERROR)
        ns.set_editor_property('fallback_relative_error', 1.0)
        did.append('fallback')
    if lods0 > 1:
        if fb:
            SMES.set_nanite_settings(sm, ns, False)
        SMES.remove_lods(sm)                      # the one rebuild
        did.append('lods %d->%d' % (lods0, SMES.get_lod_count(sm)))
    elif did:
        SMES.set_nanite_settings(sm, ns, True)    # the one rebuild
    if did:
        unreal.EditorAssetLibrary.save_loaded_asset(sm, False)
    return path.split('/')[-1], ','.join(did) or 'ok already'


def strip_many(paths, log_path=None):
    """One mesh at a time; each is saved, its package unloaded and garbage collected before the next, so editor memory
    stays at baseline + one mesh build (~6 GB for a 477k-triangle tree with all its LODs)."""
    res = []
    for p in paths:
        r = strip(p)
        res.append(r)
        pkg = unreal.find_package(p) if hasattr(unreal, 'find_package') else None
        if pkg is None:
            obj = unreal.find_asset(p) if hasattr(unreal, 'find_asset') else None
            pkg = obj.get_package() if obj else None
        if pkg is not None:
            unreal.EditorLoadingAndSavingUtils.unload_packages([pkg])
        unreal.SystemLibrary.collect_garbage()
        if log_path:
            with open(log_path, 'a') as f:
                f.write('%s %s\n' % r)
    return res
