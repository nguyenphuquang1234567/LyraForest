"""Builds the Hollow Pines landscape inside the running UE 5.9 editor (run through the Unreal MCP python tool).

Inputs: the output folder of Tools/terrain/forest_terrain.py (height_r16.png, layer_<Name>.png, layout.json).
Uses the experimental UE 5.9 script API unreal.LandscapeEditorSubsystem (create_landscape, import_heightmap_from_file,
create_target_layer_info, add_target_layer, import_weightmap_from_file).

    import importlib, sys; sys.path.append('<LyraForest>/Tools/terrain'); import ue_build_landscape as b
    b.build(terrain_dir, material_path)          # creates the landscape actor in the open level
"""
import json
import os

import unreal

LAYERS = ['LeafLitter', 'NeedleLitter', 'Moss', 'Grass', 'Mud', 'Dirt', 'Rock', 'Gravel']
LAYER_INFO_FOLDER = '/ForestOps/Environment/Landscape/LayerInfos'


def _subsystem():
    return unreal.get_editor_subsystem(unreal.LandscapeEditorSubsystem)


def build(terrain_dir, material_path=None, label='Landscape_HollowPines'):
    layout = json.load(open(os.path.join(terrain_dir, 'layout.json')))
    n = layout['N']                       # vertices per side (1009)
    cell_cm = layout['cell_m'] * 100.0    # 50 cm
    quads_per_section = 63
    sections_per_component = 2           # 2x2 sections -> 126 quads per component
    comps = (n - 1) // (quads_per_section * sections_per_component)
    assert comps * quads_per_section * sections_per_component == n - 1, 'N must be 1 + k*126'

    les = _subsystem()
    material = unreal.load_asset(material_path) if material_path else None
    # create_landscape takes the world-space CENTRE of the landscape (the actor itself ends up at the min corner)
    landscape = les.create_landscape(
        unreal.Vector(0.0, 0.0, 0.0), unreal.Rotator(0.0, 0.0, 0.0),
        unreal.Vector(cell_cm, cell_cm, layout['z_scale']),
        unreal.IntPoint(comps, comps), sections_per_component, quads_per_section, material)
    landscape.set_actor_label(label)

    edit_layer = les.get_edit_layer_names(landscape)[0]
    les.import_heightmap_from_file(landscape, edit_layer, os.path.join(terrain_dir, 'height_r16.png'), False, False)

    for name in LAYERS:
        info = unreal.load_asset(f'{LAYER_INFO_FOLDER}/LI_{name}.LI_{name}')
        if info is None:
            info = les.create_target_layer_info(name, LAYER_INFO_FOLDER)
        les.add_target_layer(landscape, name, info)
        les.import_weightmap_from_file(landscape, edit_layer, name, os.path.join(terrain_dir, f'layer_{name}.png'), False, False)

    return {'landscape': landscape.get_path_name(), 'components': comps, 'resolution': str(les.get_landscape_resolution(landscape)),
            'edit_layer': str(edit_layer), 'target_layers': [str(x) for x in les.get_target_layer_names(landscape)]}


def update(terrain_dir, label='Landscape_HollowPines'):
    """Re-imports height and paint layers into the existing landscape (after re-running forest_terrain.py)."""
    les = _subsystem()
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    lands = [a for a in eas.get_all_level_actors() if isinstance(a, unreal.Landscape)]
    landscape = ([a for a in lands if a.get_actor_label() == label] or lands)[0]
    edit_layer = les.get_edit_layer_names(landscape)[0]
    les.import_heightmap_from_file(landscape, edit_layer, os.path.join(terrain_dir, 'height_r16.png'), False, False)
    for name in LAYERS:
        les.import_weightmap_from_file(landscape, edit_layer, name, os.path.join(terrain_dir, f'layer_{name}.png'), False, False)
    return {'landscape': landscape.get_actor_label(), 'edit_layer': str(edit_layer)}
