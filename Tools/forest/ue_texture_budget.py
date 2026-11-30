"""Texture memory of the three tree packs (run in the editor, never while PIE runs).

Play-test: "why does it keep saying TEXTURE STREAMING POOL" (2026-11-28, second time). Measured in PIE (ListTextures,
Medium textures): 1145 textures in memory, 2423 MB; the tree packs alone 1879 MB (EuropeanBeech 944, BlackAlder 565,
PN_interactiveSpruceForest 370): 17 textures at 8192 px fully resident (768 MB), 96 at 4096+ (1.9 GB), and 4096 px
impostor atlases without mips (16 MB each, non-streaming, summer *and* winter sets) - while the MacBook (24 GB unified
memory, GPU memory is system RAM) had ~80 MB free, 12 GB wired and was swapping.

At third-person distances a 2048 px tileable bark / leaf atlas is enough, so every texture of these packs above CAP:
  - with mips: LODBias so the largest resident mip is CAP (no re-encode, applies at once, reverts by setting 0); a
    bias the pack already set higher is kept;
  - without mips (impostor atlases): MaxTextureSize = CAP (re-encoded at CAP).

    import sys; sys.path.append('<LyraForest>/Tools/forest'); import ue_texture_budget as tb
    tb.apply(dry_run=True)      # report only
    tb.apply()

Memory: the first run (130 textures in one call) pushed the editor to a 73 GB footprint with swap full on the 24 GB
MacBook and froze it (texture source data stays in RAM after a rebuild until garbage collection). apply() now handles
BATCH textures per call and collects garbage after each; call it repeatedly until 'remaining' is 0, and check memory
(`top -l 1 -o mem`, `sysctl vm.swapusage`) between calls.
"""
import math

import unreal

EAL = unreal.EditorAssetLibrary
PACKS = ('/Game/EuropeanBeech', '/Game/BlackAlder', '/Game/PN_interactiveSpruceForest')
CAP = 2048
BATCH = 8                      # textures changed per apply() call, garbage collected after each save

# bytes per texel by compression (BC1 0.5, BC3/BC5/BC7 1, uncompressed 4); mips add 1/3
_BPP = {'TC_DEFAULT': 0.5, 'TC_NORMALMAP': 1.0, 'TC_MASKS': 1.0, 'TC_GRAYSCALE': 1.0, 'TC_ALPHA': 1.0,
        'TC_BC7': 1.0, 'TC_HDR': 8.0, 'TC_VECTOR_DISPLACEMENTMAP': 4.0}


def _mb(t, size, mips):
    """Rough size for the report (TC_DEFAULT counted as BC1; the real figures come from ListTextures in PIE)."""
    comp = str(t.get_editor_property('compression_settings')).split('.')[-1].split(':')[0]
    bpp = _BPP.get(comp, 1.0)
    return size * size * bpp * (4.0 / 3.0 if mips else 1.0) / 1048576


def _save(t):
    EAL.save_loaded_asset(t, False)
    unreal.SystemLibrary.collect_garbage()          # drop the source data the rebuild loaded


def apply(dry_run=False, cap=CAP, packs=PACKS, batch=BATCH):
    """Changes at most `batch` textures per call (0 = no limit); 'remaining' says how many still need it."""
    if unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world():
        raise RuntimeError('PIE is running')
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    report = {'biased': 0, 'resized': 0, 'kept': 0, 'mb_before': 0.0, 'mb_after': 0.0, 'changed': [], 'remaining': 0}
    budget = [batch if batch > 0 else 10 ** 9]

    def take():
        if dry_run or budget[0] <= 0:
            return False
        budget[0] -= 1
        return True
    for pack in packs:
        flt = unreal.ARFilter(package_paths=[pack], recursive_paths=True,
                              class_paths=[unreal.TopLevelAssetPath('/Script/Engine', 'Texture2D')])
        for a in ar.get_assets(flt):
            t = unreal.load_asset(str(a.package_name))
            size = max(t.blueprint_get_size_x(), t.blueprint_get_size_y())
            if size <= cap:
                continue
            mips = 'NO_MIPMAPS' not in str(t.get_editor_property('mip_gen_settings'))
            if mips:
                bias = t.get_editor_property('lod_bias')
                need = int(round(math.log2(size / cap)))
                top = size >> max(bias, 0)
                report['mb_before'] += _mb(t, top, True)
                if bias >= need:
                    report['kept'] += 1
                    report['mb_after'] += _mb(t, top, True)
                    continue
                report['mb_after'] += _mb(t, size >> need, True)
                report['changed'].append((t.get_name(), size, 'lod_bias %d -> %d' % (bias, need)))
                if take():
                    report['biased'] += 1
                    t.set_editor_property('lod_bias', need)
                    _save(t)
                else:
                    report['remaining'] += 1
            else:
                current = t.get_editor_property('max_texture_size')
                top = min(size, current) if current > 0 else size
                report['mb_before'] += _mb(t, top, False)
                if 0 < current <= cap:
                    report['kept'] += 1
                    report['mb_after'] += _mb(t, top, False)
                    continue
                report['mb_after'] += _mb(t, cap, False)
                report['changed'].append((t.get_name(), size, 'max_texture_size %d -> %d' % (current, cap)))
                if take():
                    report['resized'] += 1
                    t.set_editor_property('max_texture_size', cap)
                    _save(t)
                else:
                    report['remaining'] += 1
    report['mb_before'] = round(report['mb_before'])
    report['mb_after'] = round(report['mb_after'])
    return report
