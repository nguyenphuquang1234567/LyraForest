"""Sets the material usage flags the Hollow Pines meshes need (run in the editor with the map loaded).

A material only gets shaders for the usages flagged on its base UMaterial. When a Nanite mesh uses a material without
bUsedWithNanite, the engine logs "missing usage flag Nanite! Default Material will be used in game" and renders the
mesh through the classic (non-Nanite) path: the PN spruce pack (4987 trees) cost ~11 ms RenderVelocities and ~10 ms
BasePass per frame because of it. Instanced meshes need bUsedWithInstancedStaticMeshes the same way (otherwise their
fallback / ray tracing representation draws the default material). The editor does not always auto-set these flags,
and a cooked or -game build never does, so set them on the base materials and save those.

    import sys; sys.path.append('<LyraForest>/Tools/forest'); import ue_material_usage as mu
    mu.scan()   # report only
    mu.fix()    # set flags, recompile, save the changed base materials
"""
import unreal

EAL = unreal.EditorAssetLibrary
MEL = unreal.MaterialEditingLibrary


def _components():
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors()
    for actor in actors:
        for comp in actor.get_components_by_class(unreal.StaticMeshComponent):
            mesh = comp.get_editor_property('static_mesh')
            if mesh:
                yield comp, mesh


def scan():
    """Returns {base material path: set of usage property names it is missing}."""
    need = {}
    for comp, mesh in _components():
        instanced = isinstance(comp, unreal.InstancedStaticMeshComponent)
        nanite = mesh.has_valid_nanite_data()
        for mat in comp.get_materials():
            if not mat:
                continue
            base = mat.get_base_material()
            if not base:
                continue
            missing = need.setdefault(base.get_path_name(), set())
            if nanite and not base.get_editor_property('used_with_nanite'):
                missing.add('used_with_nanite')
            if instanced and not base.get_editor_property('used_with_instanced_static_meshes'):
                missing.add('used_with_instanced_static_meshes')
    return {path: sorted(m) for path, m in need.items() if m}


def fix():
    changed = {}
    for path, missing in scan().items():
        base = unreal.load_asset(path)
        for prop in missing:
            base.set_editor_property(prop, True)
        MEL.recompile_material(base)
        EAL.save_loaded_asset(base, False)
        changed[path] = missing
    return changed
