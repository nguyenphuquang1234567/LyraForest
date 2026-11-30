"""PCG understory for Hollow Pines (run in the editor through the Unreal MCP python tool).

Builds /ForestOps/Environment/PCG/PCG_ForestUnderstory: one branch per understory layer, each
    Get Landscape Data -> Surface Sampler -> Intersection with a channel of T_Mask_Understory (density = mask)
    -> To Point -> Attribute Noise (Density += U(-0.5, 0.5), clamped) -> Density Filter [0.5, 1]   (keeps a point with p = mask)
    -> [Self Pruning] -> Transform Points -> Static Mesh Spawner (weighted variants)
The RGBA mask comes from Tools/forest/forest_understory.py (R ferns, G beech regeneration, B spruce regeneration,
A alder regeneration) and already excludes roads, trails, clearings, the stream and tree trunks, so the graph stays
simple and designers can tune densities/meshes in the graph. A PCG Volume over the whole landscape generates it on
demand; the generated instances are saved with the level (nothing runs at game time).
Concealment: ferns and saplings (not seedlings) get a bounds box and the ForestConcealment collision profile
(Config/DefaultEngine.ini: query-only, blocks the Visibility channel only). AI sight (UAISense_Sight traces Visibility)
cannot see through dense understory - a crouched soldier in ferns is hidden, a standing one is not - while bullets
(Lyra weapon channels), the camera and movement pass through. Footstep traces in it report forest-floor ground.

    import sys; sys.path.append('<LyraForest>/Tools/forest'); import ue_forest_pcg as fp
    fp.import_mask(); fp.prepare_meshes(); fp.add_concealment_collision(); g = fp.build_graph(); await fp.generate(g)
"""
import os

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
MASK_PNG = os.path.join(HERE, 'out', 'understory_mask.png')
MASK_DIR, MASK_NAME = '/ForestOps/Environment/Landscape/Masks', 'T_Mask_Understory'
GRAPH_DIR, GRAPH_NAME = '/ForestOps/Environment/PCG', 'PCG_ForestUnderstory'
VOLUME_LABEL = 'PCG_ForestUnderstory'
HALF_CM = 25200.0
CONCEAL_PROFILE = 'ForestConcealment'
# beyond this distance (x r.ViewDistanceScale) Nanite rasterises the leaves as opaque, see ue_foliage_lod.py
PIXEL_PROGRAMMABLE_CM = 0          # measured: no GPU gain in the dense forest (PIE 14.9 vs 12.8 ms VisBuffer), so off
CONCEAL_PM = '/ForestOps/Audio/PhysicalMaterials/PM_Forest_ForestFloor'

F = '/Game/Fab/Megascans/Plants/'
FERNS = ([(F + 'Bracken_Fern_seEoW/High/seEoW_tier_1/StaticMeshes/SM_seEoW_Var%s' % v, 2) for v in 'ABCDEF']
         + [(F + 'Common_Fern_rhDso/High/rhDso_tier_1/StaticMeshes/SM_rhDso_Var%s' % v, 3) for v in 'ABC']
         + [(F + 'Lady_Fern_wdvlditia/High/wdvlditia_tier_1/StaticMeshes/SM_wdvlditia_Var%s' % v, 2) for v in 'ABCDEFGHI'])
B = '/Game/EuropeanBeech/Geometry/SimpleWind/SM_EuropeanBeech_'
PN = '/Game/PN_interactiveSpruceForest/Meshes/small/spruce_small_0'
AL = '/Game/BlackAlder/Geometry/SimpleWind/SM_BlackAlder_'

# name, mask channel, candidate points per m2, prune extent (cm, 0 = none), meshes, scale range, upright,
# cull start/end (cm), wind
LAYERS = [
    ('Ferns', 'RED', 2.0, 0, FERNS, (0.75, 1.25), False, (9000, 15000), True),
    ('BeechRegen', 'GREEN', 0.25, 90, [(B + 'Seedling_0%d' % i, 3) for i in range(1, 5)] + [(B + 'Sapling_0%d' % i, 1) for i in range(1, 5)],
     (0.8, 1.2), True, (12000, 20000), True),
    ('SpruceRegen', 'BLUE', 0.15, 110, [(PN + '%d' % i, 3) for i in range(1, 5)] + [(PN + '%d' % i, 1) for i in range(5, 8)],
     (0.9, 1.35), True, (12000, 20000), True),
    ('AlderRegen', 'ALPHA', 0.2, 90, [(AL + 'Seedling_0%d' % i, 2) for i in (1, 2)] + [(AL + 'Sapling_0%d' % i, 1) for i in range(1, 7)],
     (0.85, 1.2), True, (12000, 20000), True),
]


def import_mask():
    """(Re)imports the RGBA mask as an uncompressed, mip-less, linear texture that PCG can sample on the CPU."""
    task = unreal.AssetImportTask()
    task.set_editor_property('filename', MASK_PNG)
    task.set_editor_property('destination_path', MASK_DIR)
    task.set_editor_property('destination_name', MASK_NAME)
    task.set_editor_property('replace_existing', True)
    task.set_editor_property('automated', True)
    task.set_editor_property('save', False)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    t = unreal.load_asset('%s/%s' % (MASK_DIR, MASK_NAME))
    t.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_EDITOR_ICON)
    t.set_editor_property('srgb', False)
    t.set_editor_property('mip_gen_settings', unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
    t.set_editor_property('never_stream', True)
    t.set_editor_property('lod_group', unreal.TextureGroup.TEXTUREGROUP_UI)
    unreal.EditorAssetLibrary.save_loaded_asset(t, False)
    return t


def prepare_meshes():
    """Nanite (area-preserving, for foliage) on understory meshes that do not have it yet."""
    done = []
    for layer in LAYERS:
        for path, _ in layer[4]:
            sm = unreal.load_asset(path)
            if sm is None:
                continue
            ns = sm.get_editor_property('nanite_settings')
            if not ns.enabled:
                ns.set_editor_property('enabled', True)
                ns.set_editor_property('shape_preservation', unreal.NaniteShapePreservation.PRESERVE_AREA)
                sm.set_editor_property('nanite_settings', ns)
                unreal.EditorAssetLibrary.save_loaded_asset(sm, False)
                done.append(path.split('/')[-1])
    return done


def _conceals(path):
    return 'Seedling' not in path


def add_concealment_collision():
    """A bounds box (simple collision) on every concealing understory mesh that has none."""
    done = []
    for layer in LAYERS:
        for path, _ in layer[4]:
            if not _conceals(path):
                continue
            sm = unreal.load_asset(path)
            if sm is None:
                continue
            geo = unreal.GeometryScript_Collision.get_simple_collision_from_static_mesh(sm)
            if unreal.GeometryScript_Collision.get_simple_collision_shape_count(geo) == 0:
                unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem).add_simple_collisions(sm, unreal.ScriptCollisionShapeType.BOX)
                unreal.EditorAssetLibrary.save_loaded_asset(sm, False)
                done.append(path.split('/')[-1])
                if len(done) % 8 == 0:
                    unreal.SystemLibrary.collect_garbage()
    return done


def _descriptor(mesh, cull, wind, conceal=False):
    d = unreal.PCGSoftISMComponentDescriptor()
    d.set_editor_property('static_mesh', mesh)
    body = d.get_editor_property('body_instance')
    body.set_editor_property('collision_profile_name', CONCEAL_PROFILE if conceal else 'NoCollision')
    if conceal:
        body.set_editor_property('phys_material_override', unreal.load_asset(CONCEAL_PM))
    d.set_editor_property('body_instance', body)
    d.set_editor_property('can_ever_affect_navigation', False)
    d.set_editor_property('instance_start_cull_distance', cull[0])
    d.set_editor_property('instance_end_cull_distance', cull[1])
    d.set_editor_property('evaluate_world_position_offset', wind)
    d.set_editor_property('world_position_offset_disable_distance', 2000)
    d.set_editor_property('nanite_pixel_programmable_distance', PIXEL_PROGRAMMABLE_CM)
    d.set_editor_property('shadow_cache_invalidation_behavior', unreal.ShadowCacheInvalidationBehavior.RIGID)
    d.set_editor_property('visible_in_ray_tracing', False)
    d.set_editor_property('affect_distance_field_lighting', False)
    d.set_editor_property('cast_shadow', True)
    return d


def build_graph():
    full = '%s/%s' % (GRAPH_DIR, GRAPH_NAME)
    if unreal.EditorAssetLibrary.does_asset_exist(full):
        unreal.EditorAssetLibrary.delete_asset(full)
    graph = unreal.AssetToolsHelpers.get_asset_tools().create_asset(GRAPH_NAME, GRAPH_DIR, unreal.PCGGraph, unreal.PCGGraphFactory())
    graph.set_editor_property('description', 'Hollow Pines understory: ferns and tree regeneration from T_Mask_Understory (see Tools/forest/ue_forest_pcg.py)')
    tex = unreal.load_asset('%s/%s' % (MASK_DIR, MASK_NAME))
    out_node = graph.get_output_node()
    log = []

    def node(cls, x, y, **props):
        n, s = graph.add_node_of_type(cls)
        for k, v in props.items():
            s.set_editor_property(k, v)
        n.set_node_position(x, y)
        return n, s

    def edge(a, ap, b, bp):
        r = graph.add_edge(a, ap, b, bp)
        log.append('%s.%s->%s.%s:%s' % (a.get_settings().get_class().get_name()[3:-8], ap, b.get_settings().get_class().get_name()[3:-8], bp, 'ok' if r else 'FAIL'))
        return r

    land, _ = node(unreal.PCGGetLandscapeSettings, -1200, 0)
    for li, (name, channel, ppm, prune, meshes, (s0, s1), upright, cull, wind) in enumerate(LAYERS):
        y = li * 400
        samp, _ = node(unreal.PCGSurfaceSamplerSettings, -900, y, points_per_squared_meter=ppm,
                       point_extents=unreal.Vector(25, 25, 25), looseness=1.0)
        texn, _ = node(unreal.PCGTextureSamplerSettings, -900, y + 180, texture=tex,
                       color_channel=getattr(unreal.PCGTextureColorChannel, channel), use_absolute_transform=True,
                       transform=unreal.Transform(location=unreal.Vector(0, 0, 0), scale=unreal.Vector(HALF_CM, HALF_CM, 1.0)),
                       filter=unreal.PCGTextureFilter.BILINEAR)
        inter, _ = node(unreal.PCGOuterIntersectionSettings, -650, y)
        topt, _ = node(unreal.PCGCollapseSettings, -550, y + 120)
        noise, ns = node(unreal.PCGAttributeNoiseSettings, -450, y, mode=unreal.PCGAttributeNoiseMode.ADD,
                         noise_min=-0.5, noise_max=0.5, clamp_result=True)
        dfilt, _ = node(unreal.PCGDensityFilterSettings, -250, y, lower_bound=0.5, upper_bound=1.0)
        prev = dfilt
        if prune:
            pr, prs = node(unreal.PCGSelfPruningSettings, -100, y)
            prev_pr = pr
        xf, _ = node(unreal.PCGTransformPointsSettings, 100, y,
                     rotation_min=unreal.Rotator(roll=-3.0 if upright else 0.0, pitch=-3.0 if upright else 0.0, yaw=0.0),
                     rotation_max=unreal.Rotator(roll=3.0 if upright else 0.0, pitch=3.0 if upright else 0.0, yaw=360.0),
                     absolute_rotation=upright, uniform_scale=True,
                     scale_min=unreal.Vector(s0, s0, s0), scale_max=unreal.Vector(s1, s1, s1),
                     offset_min=unreal.Vector(0, 0, -8.0), offset_max=unreal.Vector(0, 0, -2.0))
        spawn, ss = node(unreal.PCGStaticMeshSpawnerSettings, 350, y)
        sel = ss.get_editor_property('mesh_selector_parameters')
        entries = []
        for path, w in meshes:
            mesh = unreal.load_asset(path)
            if mesh is None:
                log.append('missing ' + path)
                continue
            e = unreal.PCGMeshSelectorWeightedEntry()
            e.set_editor_property('descriptor', _descriptor(mesh, cull, wind, _conceals(path)))
            e.set_editor_property('weight', w)
            entries.append(e)
        sel.set_editor_property('mesh_entries', entries)
        edge(land, 'Out', samp, 'Surface')
        edge(samp, 'Out', inter, 'Primary Source')
        edge(texn, 'Out', inter, 'Source1')
        edge(inter, 'Out', topt, 'In')
        edge(topt, 'Out', noise, 'In')
        edge(noise, 'Out', dfilt, 'In')
        if prune:
            # pruning works on point bounds: give the points a footprint first
            edge(dfilt, 'Out', xf, 'In')
            bm, _ = node(unreal.PCGBoundsModifierSettings, 220, y + 160,
                         mode=unreal.PCGBoundsModifierMode.SET,
                         bounds_min=unreal.Vector(-prune, -prune, -50), bounds_max=unreal.Vector(prune, prune, 50))
            edge(xf, 'Out', bm, 'In')
            edge(bm, 'Out', prev_pr, 'In')
            edge(prev_pr, 'Out', spawn, 'In')
        else:
            edge(dfilt, 'Out', xf, 'In')
            edge(xf, 'Out', spawn, 'In')
        edge(spawn, 'Out', out_node, 'Out')
    unreal.EditorAssetLibrary.save_loaded_asset(graph, False)
    return graph, log


def volume():
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for a in eas.get_all_level_actors():
        if isinstance(a, unreal.PCGVolume) and a.get_actor_label() == VOLUME_LABEL:
            return a
    a = eas.spawn_actor_from_class(unreal.PCGVolume, unreal.Vector(0, 0, 1300))
    a.set_actor_label(VOLUME_LABEL)
    a.set_actor_scale3d(unreal.Vector(HALF_CM / 100.0, HALF_CM / 100.0, 30.0))
    return a


async def generate(graph):
    vol = volume()
    comp = vol.get_component_by_class(unreal.PCGComponent)
    comp.set_graph(graph)
    comp.set_editor_property('generation_trigger', unreal.PCGComponentGenerationTrigger.GENERATE_ON_DEMAND)
    comp.set_editor_property('seed', 20261129)
    pes = unreal.get_editor_subsystem(unreal.PCGEditorSubsystem)
    result = await pes.execute_graph_instance(comp)
    return vol, comp, result
