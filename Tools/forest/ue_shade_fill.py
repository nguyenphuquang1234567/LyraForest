"""Lift the forest shade of Hollow Pines (run in the editor, never while PIE runs).

Play-test report: "the shaded areas are far too dark". Measured on the same editor view (ground only, 8-bit sRGB):
sun patches p95 182, shade median 24 - about 45:1 in linear light, where a sunlit forest floor is roughly 6-10:1.
Causes, found by switching one thing at a time:
  - the Sky Light was a captured-scene light WITHOUT real-time capture: its cubemap had been captured once, from a much
    darker sky than the current 75 000 lux sun / Sky Atmosphere gives, so the whole sky fill was far too weak
    (sky light 0 -> shade 3, 0.5 -> 12, 1 -> 19 with the old capture);
  - Lumen also occludes much of the sky under the canopy (masked leaves count as solid), so even a correct sky leaves
    deep shade near the trunks.
Fix: real-time sky capture (always matches the Sky Atmosphere / clouds), sky light x3 as a gameplay fill (soldiers in
the shade must stay readable), a 10 % Lumen sky-light leak as a floor for heavily occluded spots (cabin interiors stay
dark enough at 10 %), and local exposure lifting the darkest tones a little (shadow contrast 0.8).

    import sys; sys.path.append('<LyraForest>/Tools/forest'); import ue_shade_fill as sf
    sf.apply()
"""
import unreal

SKY_INTENSITY = 3.0
SKY_LEAKING = 0.10
SHADOW_CONTRAST = 0.80


def apply(save=True):
    if unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world():
        raise RuntimeError('PIE is running')
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    sky = unreal.GameplayStatics.get_all_actors_of_class(world, unreal.SkyLight)[0].get_component_by_class(unreal.SkyLightComponent)
    sky.set_editor_property('real_time_capture', True)
    sky.set_editor_property('intensity', SKY_INTENSITY)
    sky.recapture_sky()
    ppv = unreal.GameplayStatics.get_all_actors_of_class(world, unreal.PostProcessVolume)[0]
    s = ppv.get_editor_property('settings')
    for name, value in (('lumen_skylight_leaking', SKY_LEAKING), ('local_exposure_shadow_contrast_scale', SHADOW_CONTRAST),
                        ('local_exposure_highlight_contrast_scale', 1.0)):
        s.set_editor_property('override_' + name, name != 'local_exposure_highlight_contrast_scale')
        s.set_editor_property(name, value)
    s.set_editor_property('auto_exposure_bias', -0.5)
    ppv.set_editor_property('settings', s)
    out = {'sky_real_time': sky.get_editor_property('real_time_capture'), 'sky_intensity': sky.get_editor_property('intensity')}
    s = ppv.get_editor_property('settings')
    for name in ('lumen_skylight_leaking', 'local_exposure_shadow_contrast_scale', 'auto_exposure_bias'):
        out[name] = round(s.get_editor_property(name), 3)
    if save:
        out['saved'] = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
    return out
