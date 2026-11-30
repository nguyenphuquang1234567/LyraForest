"""Minimap for Hollow Pines, top-left of the HUD (run in the editor, never while PIE runs).

User: "make me a minimap in the top-left corner".
  - Map image: capture_map() takes orthographic top-down BaseColor and Normal captures of the playable square
    (+-127 m around the origin, boundary volumes) at 2048 px (12.4 cm/px); Tools/ui/minimap_image.py (system python3)
    shades the base colour with a hillshade from the normals, darkened a little so markers read on it, and writes
    Saved/Generated/Minimap/T_Minimap_HollowPines.png.
    Image orientation as captured: up = +X world, right = +Y world, so tex U = (Y + 12700) / 25400,
    V = (12700 - X) / 25400.
  - M_UI_ForestMinimap (UI domain): one Custom HLSL node draws the round minimap: heading-up (rotated by the view yaw),
    ZOOM of the map across its diameter, dark rim, the player's arrow in the middle, up to 6 teammate dots (blue
    circles, Mate0..5 = (U, V, visible, 0)) and up to 6 enemies (red diamonds, Enemy0..5 - user: "show me where the
    opponents are too"); a soldier beyond the edge sits on the rim at his bearing; outside the playable square is dark.
  - W_ForestMinimap: 240 px image of a dynamic instance; every frame the widget sets the player's U, V and yaw and every
    other living soldier, split by team.
  - HUD: ShooterCore's W_ShooterHUDLayout has no top-left slot: an extension point 'HUD.Slot.Minimap' is added at
    (24, 24); the 6v6 experience (B_ForestTDM_6v6) adds W_ForestMinimap there.

  - Palette ids shared by several classes (Image / Border GetDynamicMaterial, MID / parameter-collection setters) are
    created through _write_dsl with the right class (OVERRIDES); the stock write_graph_dsl takes the first match.

    import sys; sys.path.append('<LyraForest>/Tools/ui'); import ue_minimap as mm
    await mm.capture_map(call_tool)        # then: python3 Tools/ui/minimap_image.py
    await mm.build(call_tool)
"""
import os

import unreal

MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
DIR = '/ForestOps/UI/Minimap'
TEX = DIR + '/T_Minimap_HollowPines'
MAT = DIR + '/M_UI_ForestMinimap'
WIDGET = DIR + '/W_ForestMinimap'
PNG = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'Saved', 'Generated', 'Minimap',
                                   'T_Minimap_HollowPines.png'))
HALF = 12700.0                 # cm, playable half-size (boundary volumes at +-127 m)
ZOOM = 0.40                    # map fraction across the minimap diameter (~100 m)
MATES = 6
ENEMIES = 6

HLSL = r"""
float2 p = UV - 0.5;
float r = length(p);
float a = radians(Yaw);
float s = sin(a), c = cos(a);
// texture axes: U = +Y world, V = -X world.  View forward (cos a, sin a) in world -> (s, -c) in UV;
// view right (-sin a, cos a) -> (c, s)
float2 fwd = float2(s, -c);
float2 rgt = float2(c, s);
float2 center = float2(CenterU, CenterV);
float2 uv = center + (fwd * (-p.y) + rgt * p.x) * Zoom;
float3 col = Tex.SampleLevel(TexSampler, uv, 0).rgb;
if (uv.x < 0 || uv.y < 0 || uv.x > 1 || uv.y > 1) col = float3(0.035, 0.04, 0.035);
// vignette toward the rim
col *= lerp(1.0, 0.72, smoothstep(0.30, 0.48, r));
// enemies: red diamonds, drawn first so teammates and the arrow stay on top
float3 foes[6] = { Enemy0, Enemy1, Enemy2, Enemy3, Enemy4, Enemy5 };
for (int k = 0; k < 6; k++)
{
    if (foes[k].z > 0.5)
    {
        float2 d = foes[k].xy - center;
        float2 sp = float2(dot(d, rgt), -dot(d, fwd)) / Zoom;
        float l = length(sp);
        if (l > 0.44) sp *= 0.44 / l;          // clamp to the rim
        float2 o = abs(p - sp);
        float dm = o.x + o.y;                   // diamond
        col = lerp(col, float3(0.02, 0.02, 0.02), smoothstep(0.031, 0.025, dm));
        col = lerp(col, float3(1.0, 0.16, 0.12), smoothstep(0.024, 0.018, dm));
    }
}
// teammates: blue circles
float3 mates[6] = { Mate0, Mate1, Mate2, Mate3, Mate4, Mate5 };     // vector parameters arrive as float3 (U, V, visible)
for (int i = 0; i < 6; i++)
{
    if (mates[i].z > 0.5)
    {
        float2 d = mates[i].xy - center;
        float2 sp = float2(dot(d, rgt), -dot(d, fwd)) / Zoom;
        float l = length(sp);
        if (l > 0.44) sp *= 0.44 / l;          // clamp to the rim
        float dd = length(p - sp);
        col = lerp(col, float3(0.02, 0.02, 0.02), smoothstep(0.024, 0.019, dd));
        col = lerp(col, float3(0.25, 0.62, 1.0), smoothstep(0.018, 0.013, dd));
    }
}
// player arrow (points up = view direction)
float2 q = p * float2(1.0, 1.0);
float2 A = float2(0.0, -0.040), B = float2(-0.026, 0.028), C = float2(0.026, 0.028);
float e0 = (B.x - A.x) * (q.y - A.y) - (B.y - A.y) * (q.x - A.x);
float e1 = (C.x - B.x) * (q.y - B.y) - (C.y - B.y) * (q.x - B.x);
float e2 = (A.x - C.x) * (q.y - C.y) - (A.y - C.y) * (q.x - C.x);
float inTri = (e0 <= 0 && e1 <= 0 && e2 <= 0) || (e0 >= 0 && e1 >= 0 && e2 >= 0) ? 1.0 : 0.0;
float notch = step(0.012, q.y) * step(abs(q.x) * 1.6, q.y - 0.012);       // swallow-tail cut
col = lerp(col, float3(1.0, 0.93, 0.55), inTri * (1.0 - notch));
// rim
float rim = smoothstep(0.468, 0.474, r) * (1.0 - smoothstep(0.494, 0.5, r));
col = lerp(col, float3(0.78, 0.80, 0.74), rim * 0.9);
float alpha = (1.0 - smoothstep(0.494, 0.5, r)) * 0.94;
return float4(col, alpha);
"""


SIZE = 240.0                   # px on a 1080p HUD
HUD = '/ShooterCore/UserInterface/W_ShooterHUDLayout.W_ShooterHUDLayout'
EXPERIENCE = '/ForestOps/Experiences/B_ForestTDM_6v6'
SLOT_TAG = 'HUD.Slot.Minimap'
UMG = 'UMGEditor.WidgetBlueprintEditorSubsystem.'

# Palette ids shared by several classes: editor_toolset's write_graph_dsl always creates the first match (UBorder's
# GetDynamicMaterial, the Material Parameter Collection setters), so _write_dsl creates these on the class named here.
OVERRIDES = {
    'Appearance|GetDynamicMaterial': 'Image',
    'Rendering|Material|SetScalarParameterValue': 'MaterialInstanceDynamic',
    'Rendering|Material|SetVectorParameterValue': 'MaterialInstanceDynamic',
}

# World (X, Y) -> map texture (U, V): U = (Y + HALF) / (2 HALF), V = (HALF - X) / (2 HALF)
_U = '(/ (+ (.y %s) 12700.0) 25400.0)'
_V = '(/ (- 12700.0 (.x %s)) 25400.0)'
_MATE = '(`Utilities|String|StringToName` (`Utilities|String|Append` "Mate" (`Utilities|String|ToString(Integer)` %s)))'
_ENEMY = '(`Utilities|String|StringToName` (`Utilities|String|Append` "Enemy" (`Utilities|String|ToString(Integer)` %s)))'
GRAPH = r"""
(event `UserInterface|EventConstruct`
  ; [0.2 0.45 0.25] ForestOps minimap: MapImage's material becomes a dynamic instance the widget drives every frame
  (bind mid (`Appearance|GetDynamicMaterial` :self (`Variables|W_ForestMinimap|GetMapImage`)))
  (`Variables|Minimap|SetMapMID` mid))

(event `UserInterface|EventTick` (`MyGeometry` `InDeltaTime`)
  (bind mid (`Variables|Minimap|GetMapMID`))
  (bind pawn (`Player|GetOwningPlayerPawn`))
  (`Utilities|IsValid` mid
    (:`Is Valid`
      (`Utilities|IsValid` pawn
        (:`Is Valid`
          ; [0.2 0.45 0.25] Player: map centre and heading (the map turns with the view, the arrow always points up)
          (bind loc (`Transformation|GetActorLocation` :self pawn))
          (`Rendering|Material|SetScalarParameterValue` :self mid :ParameterName "CenterU" :Value %(U_LOC)s)
          (`Rendering|Material|SetScalarParameterValue` :self mid :ParameterName "CenterV" :Value %(V_LOC)s)
          (bind rot (`Pawn|GetControlRotation` :self (`Widget|GetOwningPlayer`)))
          (`Rendering|Material|SetScalarParameterValue` :self mid :ParameterName "Yaw" :Value (.yaw rot))
          ; [0.15 0.35 0.6] Soldiers: every living soldier but the player - teammates Mate0..5, enemies Enemy0..5 = (U, V, 1)
          (`Variables|Minimap|SetMateSlot` 0)
          (`Variables|Minimap|SetEnemySlot` 0)
          (bind (mePart myTeam myDisplay) (`Teams|FindTeamfromObject` :Agent pawn))
          (for ps (`Class|GameStateBase|GetPlayerArray` :self (`Game|GetGameState`))
            (bind other (`PlayerState|GetPawn` :self ps))
            (`Utilities|IsValid` other
              (:`Is Valid`
                (if (!= other pawn)
                  (bind (part tid display) (`Teams|FindTeamfromObject` :Agent ps))
                  (if part
                    (bind hc (`Lyra|Health|FindHealthComponent` :Actor other))
                    (`Utilities|IsValid` hc
                      (:`Is Valid`
                        (`Lyra|Health|IsDeadorDying` :self hc
                          (:`True`)
                          (:`False`
                            (bind oloc (`Transformation|GetActorLocation` :self other))
                            (if (== tid myTeam)
                              (if (< (`Variables|Minimap|GetMateSlot`) 6)
                                (bind slot (`Variables|Minimap|GetMateSlot`))
                                (`Rendering|Material|SetVectorParameterValue` :self mid :ParameterName %(MATE_SLOT)s
                                  :Value (`Utilities|Struct|MakeLinearColor` :R %(U_OLOC)s :G %(V_OLOC)s :B 1.0 :A 0.0))
                                (`Variables|Minimap|SetMateSlot` (+ slot 1)))
                              (else
                                (if (< (`Variables|Minimap|GetEnemySlot`) 6)
                                  (bind eslot (`Variables|Minimap|GetEnemySlot`))
                                  (`Rendering|Material|SetVectorParameterValue` :self mid :ParameterName %(ENEMY_SLOT)s
                                    :Value (`Utilities|Struct|MakeLinearColor` :R %(U_OLOC)s :G %(V_OLOC)s :B 1.0 :A 0.0))
                                  (`Variables|Minimap|SetEnemySlot` (+ eslot 1))))))))
                      (:`Is Not Valid`)))))
              (:`Is Not Valid`)))
          ; [0.15 0.35 0.6] Unused markers off
          (for i (range (`Variables|Minimap|GetMateSlot`) 6)
            (`Rendering|Material|SetVectorParameterValue` :self mid :ParameterName %(MATE_I)s
              :Value (`Utilities|Struct|MakeLinearColor` :R 0.0 :G 0.0 :B 0.0 :A 0.0)))
          (for j (range (`Variables|Minimap|GetEnemySlot`) 6)
            (`Rendering|Material|SetVectorParameterValue` :self mid :ParameterName %(ENEMY_J)s
              :Value (`Utilities|Struct|MakeLinearColor` :R 0.0 :G 0.0 :B 0.0 :A 0.0))))
        (:`Is Not Valid`)))
    (:`Is Not Valid`)))
""" % {'U_LOC': _U % 'loc', 'V_LOC': _V % 'loc', 'U_OLOC': _U % 'oloc', 'V_OLOC': _V % 'oloc',
       'MATE_SLOT': _MATE % 'slot', 'MATE_I': _MATE % 'i', 'ENEMY_SLOT': _ENEMY % 'eslot', 'ENEMY_J': _ENEMY % 'j'}


def _write_dsl(graph, code):
    """editor_toolset's BlueprintDslTools.write_graph_dsl (full rewrite), with OVERRIDES applied when nodes are created.
    Returns the compile errors the graph has afterwards."""
    import toolset_registry
    from editor_toolset.toolsets import blueprint as bpt, blueprint_dsl
    BT = unreal.BlueprintToolset

    def create(g, type_id, pos):
        cls = OVERRIDES.get(type_id)
        return BT.create_node(g, type_id, pos, getattr(unreal, cls).static_class() if cls else None)

    tr = blueprint_dsl.Transpiler(
        graph, create, BT.connect_pins, bpt._get_node_info, BT.set_pin_value, lambda g: BT.find_nodes(g),
        delete_node_fn=BT.delete_node, find_node_types_fn=lambda f: bpt._find_node_types(graph, f),
        add_comment_box_fn=bpt._add_comment_box, set_node_note_fn=BT.set_node_note,
        set_node_note_pinned_fn=BT.set_node_note_pinned, remove_comment_box_fn=BT.remove_comment_box,
        list_comment_boxes_fn=BT.list_comment_boxes, set_variable_get_purity_fn=bpt._set_variable_get_purity,
        add_node_pin_fn=bpt._grow_node_pin, set_create_delegate_event_fn=BT.set_create_event_function,
        break_pins_fn=BT.disconnect_pins, set_node_pos_fn=lambda n, x, y: n.set_node_pos(unreal.IntPoint(x, y)))
    with toolset_registry.tool_raising_exceptions():
        tr.transpile(code, '', old_source=None)
    bp = unreal.Blueprint.cast(graph.get_outer())
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    for entry_node, pos in tr.placed_entries:
        entry_node.set_node_pos(pos)
    errors = []
    for g in unreal.BlueprintEditorLibrary.list_graphs(bp):
        editor = unreal.BlueprintGraphEditor.get_graph_editor(g)
        for node in editor.list_nodes_with_errors():
            errors.append('%s: %s' % (node.get_node_title(), ' '.join(str(node.get_editor_property('ErrorMsg')).split())))
    return errors


async def capture_map(call_tool, level='/ForestOps/Maps/L_HollowPines.L_HollowPines'):
    """BaseColor and Normal top-down captures of the editor world for minimap_image.py (camera 90 m up, straight down,
    yaw 0: image up = +X, right = +Y)."""
    import base64
    folder = os.path.dirname(PNG)
    os.makedirs(folder, exist_ok=True)
    out = {}
    for mode in ('BaseColor', 'Normal'):
        r = await call_tool('SceneCaptureToolset.SceneCaptureToolset.Capture', world={'refPath': level},
                            camera={'location': {'x': 0, 'y': 0, 'z': 9000}, 'rotation': {'pitch': -90, 'yaw': 0, 'roll': 0},
                                    'projectionMode': 'Orthographic', 'orthoWidth': 2 * HALF,
                                    'orthographicClipPlanes': {'x': 10, 'y': 12000}},
                            mode=mode, options={'width': 2048, 'height': 2048})
        img = r['image']
        with open(os.path.join(folder, 'map_%s.png' % mode), 'wb') as f:
            f.write(base64.b64decode(img['data'] if isinstance(img, dict) else img))
        out[mode] = (r['width'], r['height'])
    return out


def import_texture():
    if not EAL.does_asset_exist(TEX):
        task = unreal.AssetImportTask()
        task.set_editor_property('filename', PNG)
        task.set_editor_property('destination_path', DIR)
        task.set_editor_property('destination_name', TEX.split('/')[-1])
        task.set_editor_property('automated', True)
        task.set_editor_property('save', False)
        task.set_editor_property('replace_existing', True)
        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    tex = unreal.load_asset(TEX)
    tex.set_editor_property('lod_group', unreal.TextureGroup.TEXTUREGROUP_UI)
    tex.set_editor_property('never_stream', True)
    tex.set_editor_property('srgb', True)
    EAL.save_loaded_asset(tex, False)
    return (tex.blueprint_get_size_x(), tex.blueprint_get_size_y())


def _scalar(mat, name, value, x, y):
    e = MEL.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, x, y)
    e.set_editor_property('parameter_name', name)
    e.set_editor_property('default_value', value)
    return e


def make_material():
    if EAL.does_asset_exist(MAT):              # rebuilt in place: W_ForestMinimap's brush references it
        mat = unreal.load_asset(MAT)
        MEL.delete_all_material_expressions(mat)
    else:
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(MAT.split('/')[-1], DIR, unreal.Material,
                                                                      unreal.MaterialFactoryNew())
    mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_TRANSLUCENT)
    mat.set_editor_property('material_domain', unreal.MaterialDomain.MD_UI)
    custom = MEL.create_material_expression(mat, unreal.MaterialExpressionCustom, -300, 0)
    custom.set_editor_property('code', HLSL)
    custom.set_editor_property('output_type', unreal.CustomMaterialOutputType.CMOT_FLOAT4)
    custom.set_editor_property('description', 'ForestMinimap')
    names = (['UV', 'Tex', 'CenterU', 'CenterV', 'Yaw', 'Zoom'] + ['Mate%d' % i for i in range(MATES)]
             + ['Enemy%d' % i for i in range(ENEMIES)])
    inputs = []
    for n in names:
        ci = unreal.CustomInput()
        ci.set_editor_property('input_name', n)
        inputs.append(ci)
    custom.set_editor_property('inputs', inputs)
    uv = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureCoordinate, -700, -200)
    tex = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureObjectParameter, -700, -100)
    tex.set_editor_property('parameter_name', 'MapTex')
    tex.set_editor_property('texture', unreal.load_asset(TEX))
    ok = [MEL.connect_material_expressions(uv, '', custom, 'UV'),
          MEL.connect_material_expressions(tex, '', custom, 'Tex'),
          MEL.connect_material_expressions(_scalar(mat, 'CenterU', 0.5, -700, 0), '', custom, 'CenterU'),
          MEL.connect_material_expressions(_scalar(mat, 'CenterV', 0.5, -700, 60), '', custom, 'CenterV'),
          MEL.connect_material_expressions(_scalar(mat, 'Yaw', 0.0, -700, 120), '', custom, 'Yaw'),
          MEL.connect_material_expressions(_scalar(mat, 'Zoom', ZOOM, -700, 180), '', custom, 'Zoom')]
    for i in range(MATES):
        v = MEL.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -700, 260 + 70 * i)
        v.set_editor_property('parameter_name', 'Mate%d' % i)
        v.set_editor_property('default_value', unreal.LinearColor(0, 0, 0, 0))
        ok.append(MEL.connect_material_expressions(v, '', custom, 'Mate%d' % i))
    for i in range(ENEMIES):
        v = MEL.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -1000, 260 + 70 * i)
        v.set_editor_property('parameter_name', 'Enemy%d' % i)
        v.set_editor_property('default_value', unreal.LinearColor(0, 0, 0, 0))
        ok.append(MEL.connect_material_expressions(v, '', custom, 'Enemy%d' % i))
    rgb = MEL.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -100, -60)
    for k, on in (('r', True), ('g', True), ('b', True), ('a', False)):
        rgb.set_editor_property(k, on)
    alpha = MEL.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -100, 60)
    for k, on in (('r', False), ('g', False), ('b', False), ('a', True)):
        alpha.set_editor_property(k, on)
    ok += [MEL.connect_material_expressions(custom, '', rgb, ''),
           MEL.connect_material_expressions(custom, '', alpha, ''),
           MEL.connect_material_property(rgb, '', unreal.MaterialProperty.MP_EMISSIVE_COLOR),
           MEL.connect_material_property(alpha, '', unreal.MaterialProperty.MP_OPACITY)]
    MEL.recompile_material(mat)
    EAL.save_loaded_asset(mat, False)
    return ok


async def make_widget(call_tool):
    """W_ForestMinimap: SizeBox (SIZE x SIZE) -> Image 'MapImage' (M_UI_ForestMinimap), click-through; GRAPH drives it."""
    if EAL.does_asset_exist(WIDGET):
        EAL.delete_asset(WIDGET)
    path = WIDGET + '.' + WIDGET.split('/')[-1]
    bp = await call_tool(UMG + 'CreateWidgetBlueprint', folderPath=DIR, assetName=WIDGET.split('/')[-1],
                         parentClass={'refPath': '/Script/UMG.UserWidget'})
    ref = {'refPath': bp['refPath']}
    box = await call_tool(UMG + 'CreateAndAddWidget', widgetBlueprint=ref, widgetClass={'refPath': '/Script/UMG.SizeBox'},
                          widgetDisplayName='MinimapSize')
    await call_tool(UMG + 'CreateAndAddWidget', widgetBlueprint=ref, widgetClass={'refPath': '/Script/UMG.Image'},
                    widgetDisplayName='MapImage', parentWidget={'refPath': box['widget']['refPath']})
    box = unreal.find_object(None, path + ':WidgetTree.MinimapSize')
    img = unreal.find_object(None, path + ':WidgetTree.MapImage')
    box.set_width_override(SIZE)
    box.set_height_override(SIZE)
    brush = unreal.SlateBrush()
    brush.set_editor_property('resource_object', unreal.load_asset(MAT))
    brush.set_editor_property('image_size', unreal.Vector2D(SIZE, SIZE))
    img.set_editor_property('brush', brush)
    for w in (box, img):
        w.set_editor_property('visibility', unreal.SlateVisibility.HIT_TEST_INVISIBLE)
    await call_tool(UMG + 'ToggleWidgetAsVariable', widgetBlueprint=ref, widget={'refPath': path + ':WidgetTree.MapImage'},
                    bIsVariable=True)
    await call_tool('BlueprintToolsets.BlueprintToolset.AddObjectVariable', blueprint=ref, name='MapMID',
                    objectClass={'refPath': '/Script/Engine.MaterialInstanceDynamic'},
                    options={'category': 'Minimap', 'tooltip': 'Dynamic instance of M_UI_ForestMinimap on MapImage'})
    await call_tool('BlueprintToolsets.BlueprintToolset.AddVariable', blueprint=ref, name='MateSlot', typeName='int',
                    options={'category': 'Minimap', 'tooltip': 'Next free teammate marker (Mate0..Mate5) while a frame is drawn'})
    await call_tool('BlueprintToolsets.BlueprintToolset.AddVariable', blueprint=ref, name='EnemySlot', typeName='int',
                    options={'category': 'Minimap', 'tooltip': 'Next free enemy marker (Enemy0..Enemy5) while a frame is drawn'})
    await call_tool(UMG + 'CompileWidgetBlueprint', widgetBlueprint=ref)
    errors = _write_dsl(unreal.find_object(None, path + ':EventGraph'), GRAPH)
    ok = await call_tool(UMG + 'CompileWidgetBlueprint', widgetBlueprint=ref)
    EAL.save_asset(WIDGET, False)
    return {'compiled': ok, 'errors': errors}


async def update_widget(call_tool):
    """Brings the existing W_ForestMinimap up to GRAPH in place (the experience references it): adds missing
    variables, rewrites the event graph, compiles, saves."""
    path = WIDGET + '.' + WIDGET.split('/')[-1]
    ref = {'refPath': path}
    cdo = unreal.get_default_object(unreal.load_asset(WIDGET).generated_class())
    added = []
    for name, tip in (('MateSlot', 'Next free teammate marker (Mate0..Mate5) while a frame is drawn'),
                      ('EnemySlot', 'Next free enemy marker (Enemy0..Enemy5) while a frame is drawn')):
        try:
            cdo.get_editor_property(name)
        except Exception:
            await call_tool('BlueprintToolsets.BlueprintToolset.AddVariable', blueprint=ref, name=name, typeName='int',
                            options={'category': 'Minimap', 'tooltip': tip})
            added.append(name)
    await call_tool(UMG + 'CompileWidgetBlueprint', widgetBlueprint=ref)
    errors = _write_dsl(unreal.find_object(None, path + ':EventGraph'), GRAPH)
    ok = await call_tool(UMG + 'CompileWidgetBlueprint', widgetBlueprint=ref)
    EAL.save_asset(WIDGET, False)
    return {'added': added, 'compiled': ok, 'errors': errors}


def add_hud_slot():
    """Extension point 'HUD.Slot.Minimap' in ShooterCore's HUD layout, top-left (32, 40) - below the perf-stats text
    line, clear of everything else on a PC HUD (the left touch regions are hidden without touch input)."""
    fol = unreal.ForestOpsEditorLibrary
    bp = unreal.load_asset(HUD)
    ep = unreal.find_object(None, HUD + ':WidgetTree.ExtensionPoint_Minimap')
    canvas = unreal.find_object(None, HUD + ':WidgetTree.CanvasPanel_0')
    if ep is None:
        ep = unreal.get_editor_subsystem(unreal.WidgetBlueprintEditorSubsystem).create_and_add_widget(
            bp, unreal.UIExtensionPointWidget.static_class(), 'ExtensionPoint_Minimap', canvas, -1).widget
    fol.set_property_from_text(ep, 'ExtensionPointTag', '(TagName="%s")' % SLOT_TAG)
    slot = ep.slot
    slot.set_anchors(unreal.Anchors(unreal.Vector2D(0, 0), unreal.Vector2D(0, 0)))
    slot.set_alignment(unreal.Vector2D(0, 0))
    slot.set_auto_size(False)
    slot.set_position(unreal.Vector2D(32, 40))
    slot.set_size(unreal.Vector2D(SIZE, SIZE))
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    EAL.save_loaded_asset(bp, False)
    ep = unreal.find_object(None, HUD + ':WidgetTree.ExtensionPoint_Minimap')
    return {'tag': fol.get_property_as_text(ep, 'ExtensionPointTag'), 'pos': str(ep.slot.get_position()),
            'size': str(ep.slot.get_size())}


def add_to_experience():
    """B_ForestTDM_6v6 adds W_ForestMinimap to HUD.Slot.Minimap (its AddWidgets action, next to Lyra's HUD widgets)."""
    fol = unreal.ForestOpsEditorLibrary
    bp = unreal.load_asset(EXPERIENCE)
    cdo = unreal.get_default_object(bp.generated_class())
    actions = [a for a in cdo.get_editor_property('actions') if a.get_class().get_name() == 'GameFeatureAction_AddWidgets']
    if not actions:
        raise RuntimeError('no AddWidgets action on %s' % EXPERIENCE)
    action = actions[0]
    text = fol.get_property_as_text(action, 'Widgets')
    entry = '(WidgetClass="%s.%s_C",SlotID=(TagName="%s"))' % (WIDGET, WIDGET.split('/')[-1], SLOT_TAG)
    if SLOT_TAG not in text:                      # Lyra's class is not exposed to Python: edit the array as text
        new = '(' + entry + ')' if text in ('', '()') else text[:-1] + ',' + entry + ')'
        fol.set_property_from_text(action, 'Widgets', new)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    EAL.save_loaded_asset(bp, False)
    cdo = unreal.get_default_object(unreal.load_asset(EXPERIENCE).generated_class())
    action = [a for a in cdo.get_editor_property('actions') if a.get_class().get_name() == 'GameFeatureAction_AddWidgets'][0]
    return fol.get_property_as_text(action, 'Widgets')


async def build(call_tool):
    if unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world():
        raise RuntimeError('PIE is running')
    out = {'texture': import_texture(), 'material': make_material()}
    # the experience references the widget class: update it in place once it exists
    out['widget'] = await (update_widget(call_tool) if EAL.does_asset_exist(WIDGET) else make_widget(call_tool))
    out['hud'] = add_hud_slot()
    out['experience'] = add_to_experience()
    return out
