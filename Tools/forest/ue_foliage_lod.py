"""Distance-based Nanite cost control for the Hollow Pines vegetation (run in the editor).

Masked leaves are the most expensive part of the forest frame: Nanite has to run the material's opacity mask per
pixel (programmable rasterisation) for every leaf card on screen. Beyond NanitePixelProgrammableDistance a mesh is
rasterised as opaque instead (fixed-function path, no alpha test). Far canopy reads as foliage mass at that size,
near leaves keep their cut-out shapes. The engine multiplies the distance by r.ViewDistanceScale, so each scalability
preset gets its own effective distance (Low 0.4x ... Epic 1.0x).

  trees  -> foliage types under /ForestOps/Environment/Foliage (IFA components follow the foliage type)
  understory -> the PCG static mesh spawner descriptors (then regenerate PCG_ForestUnderstory)

    import sys; sys.path.append('<LyraForest>/Tools/forest'); import ue_foliage_lod as fl
    fl.apply_trees(6000); fl.apply_pcg(3000); (then ue_forest_pcg.generate)
"""
import unreal

EAL = unreal.EditorAssetLibrary
FT_DIR = '/ForestOps/Environment/Foliage'
PCG_GRAPH = '/ForestOps/Environment/PCG/PCG_ForestUnderstory'


def apply_trees(distance_cm):
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    done = []
    for a in ar.get_assets_by_path(FT_DIR, True):
        if 'FoliageType' not in str(a.asset_class_path.asset_name):
            continue
        ft = unreal.load_asset(str(a.package_name))
        if ft.get_editor_property('nanite_pixel_programmable_distance') != float(distance_cm):
            ft.set_editor_property('nanite_pixel_programmable_distance', float(distance_cm))
            EAL.save_loaded_asset(ft, False)
            done.append(str(a.asset_name))
            if len(done) % 10 == 0:
                unreal.SystemLibrary.collect_garbage()
    return done


def apply_pcg(distance_cm):
    graph = unreal.load_asset(PCG_GRAPH)
    changed = 0
    for node in graph.get_editor_property('nodes'):
        settings = node.get_settings()
        if not isinstance(settings, unreal.PCGStaticMeshSpawnerSettings):
            continue
        sel = settings.get_editor_property('mesh_selector_parameters')
        entries = list(sel.get_editor_property('mesh_entries'))
        for e in entries:
            d = e.get_editor_property('descriptor')
            d.set_editor_property('nanite_pixel_programmable_distance', int(distance_cm))
            e.set_editor_property('descriptor', d)
            changed += 1
        sel.set_editor_property('mesh_entries', entries)
    EAL.save_loaded_asset(graph, False)
    return changed
