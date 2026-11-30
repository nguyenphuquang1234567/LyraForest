# LyraForest — development log

6v6 team deathmatch third-person shooter in a realistic forest, built **on** the Lyra Starter Game (UE 5.9).
Measured results and estimates are kept apart: anything not measured is marked *estimate* or *not verified*.

This log is published with the code (section 20). It names many files that are not: Lyra itself, the asset packs, every
Unreal asset (`.uasset`, `.umap`), the config files, `Tools/fab`, generated output and most screenshots.

## Projects on disk

| Folder | Role |
|---|---|
| `~/Documents/Unreal Projects/LyraStarterGame/Lyra.uproject` | Pristine official Lyra (Fab artifact `Lyra_5.8`), only the 5.9 compatibility fixes below. Reference + regression baseline. |
| `~/Documents/Unreal Projects/LyraForest/LyraForest.uproject` | Development project (APFS clone of the verified pristine project). All game work happens here. |
| `~/Documents/Unreal Projects/TPS` | Third Person template the session started from; untouched. |

## 1. Obtaining Lyra (2026-11-27)

- Lyra Starter Game was in the Fab library (owned) but not on disk. Fab publishes Lyra builds up to **UE 5.8**
  (`Lyra_5.0` … `Lyra_5.8`), no 5.9 build. Downloaded `Lyra_5.8` (9821 files, 4.47 GB) in 93 s with a local script
  (`Tools/fab`, not published). File count verified against the manifest: 9821 / 9821.

## 2. UE 5.9 compatibility (pristine project) — measured

| Issue | Symptom | Fix |
|---|---|---|
| Engine association | project file says 5.8 | `EngineAssociation` 5.8 → 5.9 |
| UE 5.9 turns unreachable-code warnings into errors | 6 errors in `CommonUser` (`'break' will never be executed`, `loop will run at most once`, `code will never be executed`) | Behaviour-preserving edits in `CommonUserBasicPresence.cpp`, `CommonSessionSubsystem.cpp` (see `lyra59_compat.patch`) |
| Navmesh serialized by 5.8 is discarded by 5.9 (`Recreating dtNavMesh instance ... maxTiles (serialized: 96, 7 bits) vs calculated (36, 6 bits)`) | Static navmesh loads with 36 tiles / **0 active**, bots never move | Rebuilt navigation and resaved `L_Expanse`, `L_Expanse_Blockout` |
| Same, World Partition map `L_Convolution_Blockout` | 147 tiles / 0 active; `RebuildNavigation` in the editor builds nothing (geometry in unloaded cells) | **Open**: needs the `WorldPartitionNavigationDataBuilder` commandlet (headless). Not used by the forest game. |

Build: `LyraEditor Mac Development` first full build 328 s (4 parallel actions, nice 15), fix rebuild 12 s.
First editor start 361 s (global shader compile, 9 workers).

Verification on the pristine project:
- PIE `L_Expanse` / Elimination: 1 player + 3 bots, teams Red/Blue, Warmup → Playing phase, bots move (up to
  600 cm/s), deal damage, die and respawn at 100 HP (sampled every 2.5 s over 23 s).
- PIE frame time in the editor (M4 Pro, editor window, not a packaged build): frame 29.2 ms, game thread 8.6 ms,
  GPU 28.2 ms (median of 5 samples). Editor-hosted numbers, not representative of a standalone game.
- Automation: **17 / 17** `Project.Functional Tests.ShooterTests.*` passed (79.7 s, 0 errors, 0 warnings):
  crouch locomotion (6 directions), melee (pistol/rifle/shotgun), replication (client/server movement, crouch, jump),
  heal/damage spawners, auto-run, fire weapon.

## 3. Development project setup

- `LyraForest` = clone of the verified pristine project; `Lyra.uproject` renamed `LyraForest.uproject`.
- Lyra already enables: Substrate, Lumen GI + reflections with hardware ray tracing, Virtual Shadow Maps, TSR,
  virtual textures, mesh distance fields, `r.GPUSkin.Support16BitBoneIndex` / `UnlimitedBoneInfluences`.
- Added plugins: ForestOps (new game feature), PCG, PCGGeometryScriptInterop, ProceduralVegetationEditor,
  DynamicWind (Megaplants wind), MetaHumanCharacter (MetaHuman Creator, beta), HairStrands. `r.Nanite.Foliage=True`.

### Extensions to Lyra code (all marked `LyraForest` in the source)

- **Shoulder switching** — `ULyraCameraComponent::SetShoulderSide/ToggleShoulderSide`; `ULyraCameraMode_ThirdPerson`
  mirrors its lateral target offset by an eased side value (`ShoulderSwapSpeed`, re-synced on mode activation so
  ADS keeps the side). `ULyraGameplayAbility_SwitchShoulder` (local only, input-triggered) toggles it.
  These live in LyraGame because the camera classes are not exported to other modules.
- **Forest bot controller** — `ALyraForestBotController` (subclass of Lyra's player-bot controller, used by
  `B_AI_Controller_Forest`): detour crowd avoidance between trunks, acceleration-driven path following (Lyra's
  start / stop / pivot animation states work for bots), human-like aim with hold-fire while turning (section 9).
- **ForestOps game feature** (`Plugins/GameFeatures/ForestOps`, module `ForestOpsRuntime`):
  `UForestTDMSpawningComponent` — scores spawns by distance to the nearest living enemy, team side (actor tags
  `Team1`/`Team2`), nearby teammates, and enemy line of sight; random among near-best.
  (ShooterCore's TDM component maximises the distance to *any one* enemy.)

## Map design: "Hollow Pines" (generated by `Tools/terrain/forest_terrain.py`)

504 m landscape (1009² vertices, 0.5 m), 250 m playable square. Blue logging camp NW, Red hunting lodge SE,
shallow stream SW→NE through the middle (ford, footbridge, log bridge), cabins and sawmill on mid rises,
NE ridge with rock outcrops and a military outpost (+13 m), SW boulder hill with trenches. Three lanes
(NE ridge trail, centre logging road, SW trail) plus cross links. Outputs: 16-bit heightmap, 8 paint layers
(LeafLitter, NeedleLitter, Moss, Grass, Mud, Dirt, Rock, Gravel), no-tree / conifer / wetness masks for PCG.

## 4. Forest content (L_HollowPines)

| Part | How | Result |
|---|---|---|
| Trees | `Tools/forest/forest_scatter.py` (layered dart throwing, beech/spruce/alder catalogues, play-space thinning, structure / stream / outcrop exclusion) -> `ue_forest_foliage.py` (Instanced Foliage) | 7895 trees; foliage types: no cull, WPO off beyond 30 m, rigid VSM cache invalidation, trunk-only convex collision (`ue_tree_collision.py`) |
| Cover props | `forest_understory.py` -> props.json | 582 rocks, boulders, logs; fallen trunks across the stream |
| Understory | PCG graph `PCG_ForestUnderstory` sampling an RGBA density mask (`ue_forest_pcg.py`) | 14,696 instances (ferns, beech / spruce / alder regeneration), generated on demand, saved with the level |
| Structures | `structures_plan.py` + `ue_structures.py`: Modular Rural Cabins prefabs (captured from the pack's showcase map) + Megascans military / sawmill scans with convex collision | 227 actors: 2 cabins on the road, lodge (Red spawn), logging camp (Blue), sawmill log yard, NE sandbag outpost, SW trench line |
| Stream | `stream_water.py` + `ue_stream_water.py`: ribbon following the carved channel, Single Layer Water material | 10 pieces, 96 % of the channel wet, ~0.33 m deep, wadeable |
| Gameplay markers | NavBounds, boundary walls (+-127 m), 24 PlayerStarts, lane TargetPoints, 8 weapon pickups | nav paths verified between all sites |

Megascans tree packs ship 6 classic LODs + 8K impostors on top of Nanite; `ue_strip_lods.py` removed them on 71 meshes
(map load +6.5 GB -> ~+2 GB).

Forest floor colour: under the midday sun the leaf-litter scan averaged to a pale sand beyond ~30 m and the roads read
pink (`Docs/screenshots/forest_floor_before.png`). `MI_ForestLandscape` (parameter overrides of `M_ForestLandscape`,
no shader compile; `ue_landscape_material.make_instance`) darkens both litters and pulls their red down, Dirt 92 %
desaturated -> brown litter and grey-beige tracks (`forest_floor_after.png`, same camera).

## 5. Weapons (Tools/weapons/ue_weapons.py)

Built from Lyra's own rifle set (ID / WID / B_ / B_WeaponInstance / GA fire + reload / GE damage / AbilitySet / pickup),
duplicated into `/ForestOps/Weapons/<Name>` and re-pointed; FPS Weapon Bundle meshes in the hands.

| Weapon | Damage | Rate | Mode | Range | Fire report (Lyra cue) |
|---|---|---|---|---|---|
| AR4 assault rifle | 22 | 600 rpm | auto | 250 m | rifle |
| KA-74U carbine (SMG) | 16 | 857 rpm | auto | 90 m | pistol (lighter, snappier) |
| KA-Val marksman rifle | 90 | 60 rpm | semi, 10 rds | 500 m | shotgun (heavy single report, bigger kick) |

Until 2026-11-30 the KA-Val fired every 0.53 s (112 rpm); section 22 fixed it. The rates are upper limits: a gun fires
again on the first frame after its delay, so at 60 fps the AR4 fires 514 rpm and the KA-74U 600 (measured).

Spread while aiming (Lyra blends it in with the ADS camera): AR 0.55, SMG 0.7, marksman 0.04 (hip 0.6). Weapon meshes run a
plain `UAnimInstance` so Lyra's `AN_PlayWeaponMontage` no longer logs "Accessed None" (their skeletons are not Lyra's).

## 6. One MetaHuman for all 12 players (2026-11-28)

- Fab: "Mason - Editable MetaHuman Character Preset" + "Tactical Soldier Outfit for MetaHuman" (outfit + helmet, Chaos
  outfit assets). Outfit and helmet added to Mason's wardrobe, beard / moustache removed, buzz cut under the helmet.
- **Blocker found and worked around**: MetaHuman Creator editing loads ~10 GB (texture synthesis + face / body models);
  assembling peaked above 22 GB inside LyraForest (10 GB editor) and was stopped by the memory watchdog. Assembly runs
  in `~/Documents/Unreal Projects/MHBuild`, a minimal project with only MetaHuman / Python / MCP plugins (5 GB base):
  "Download Texture Sources" (2K, cloud, uses the stored Epic login), Optimized pipeline at Medium quality with the bake
  resolutions capped in memory (face 1K, eyes / teeth 512, body 1K, no pre-baked grooms) -> peak 19 GB, 54 MB output
  (`/Game/Fab/MetaHuman/Unpacked/ForestSoldier`), copied into LyraForest.
- Lyra integration (`Tools/characters/ue_soldier.py`): `B_ForestSoldierPart` (copy of the assembled actor) is the
  character part for every pawn; `B_ForestSoldierCosmetics` replaces Lyra's random Manny / Quinn picker in the forest
  experience. Team colour: tape armbands on both upper arms whose material reads Lyra's `TeamColor` parameter.
- Animation: Mason is ~7 % taller than Lyra's mannequin with a longer neck, so Copy Pose From Mesh would stretch him.
  New C++ `UForestOpsFollowPoseAnimInstance` (ForestOps): copies the hidden mannequin's local rotations, keeps
  Mason's bone lengths, places root / pelvis in world space, and solves both arms and legs with two-bone IK onto the
  mannequin's hands and feet. Measured in PIE: hands 0.0 cm, feet <= 1.4 cm, head 2.9 cm from the mannequin with the
  body scaled 0.9307 -> weapons and Lyra's left-hand IK stay in the visible hands, all of Lyra's animation is reused.
  (Replaced on the body by Unreal's IK Retargeter, section 13; the class now drives the outfit from the body.)
- MetaHuman clothing normally follows the body through leader pose, but a body hidden under gloves never evaluates
  the hand corrective joints the gloves are skinned to (144 joints left at the origin -> stretched gloves). The anim
  instance moves leader-pose followers onto their own follow-pose instance at BeginPlay.

## 7. Aiming and input

- Sniper optic: C++ `UForestOpsScopeComponent` (added to the hero by the experience): while Lyra's GA_ADS is active
  with the marksman rifle, the view eases to 16 deg (`ULyraCameraComponent::AddFieldOfViewOffset`), a round scope
  overlay (Slate, `T_ForestScopeReticle` from `Tools/ui/scope_reticle.py`: duplex reticle with mil-dots, dark eyepiece
  rim) is drawn under Lyra's HUD at viewport height, and the own meshes are hidden. Lyra's weapon reticle widgets
  (crosshair, spread markers and the small ammo arc beside them) are collapsed while scoped; hit markers, score,
  timer and health stay. Verified in PIE through the real key path: `Input.+key RightMouseButton` ->
  `IMC_ShooterGame` (IA_ADS = RightMouseButton / Gamepad_LeftTrigger) -> GA_ADS -> camera FOV 80 -> 16, scope alpha
  1.0, no Lyra crosshair in the capture (`Docs/screenshots/sniper_scope_pie.png`); `Input.-key` -> FOV back to 80.
- Look sensitivity follows the zoom: C++ input modifier `UForestOpsInputModifierFOVScale` (tan(FOV/2) ratio vs 70 deg)
  on the look mappings of Lyra's `IMC_ADS_Speed`.
- Raw mouse on macOS: `Config/Mac/MacEngine.ini` sets `io.Mac.HighPrecisionDisablesMouseAcceleration=1` (macOS mouse
  acceleration off via IOHID while the game captures the cursor, restored on release) and
  `io.Mac.HighPrecisionDisablesMouseCoalescing=1`; no mouse smoothing / view acceleration (DefaultInput.ini).
  Verified the CVar is 1 in the running editor; feel not verified by a person.
- Shoulder switching: see section 3.

## 8. Audio (Tools/audio/ue_forest_audio.py)

- Footsteps through Lyra's context effects: 8 new physical surfaces (Grass, ForestFloor, Dirt, Gravel, Mud, Wood, Metal,
  Rock) with `SurfaceType.*` tags; for each, presets of Lyra's footstep and landing MetaSounds with the "Footsteps"
  wave array swapped for recordings from Fab "Footsteps Sounds - Volume 02" (Lyra's random pick, gear foley,
  attenuation and concurrency kept; rock keeps Lyra's concrete). Physical materials on the 8 landscape layers, 98
  meshes and 107 cabin materials. Verified in PIE: traces report Dirt at the sites and roads, Grass in the cabin
  clearing, Gravel in the stream bed.
- Ambience: Fab "Essential Ambience SFX" - two non-spatialized beds (birds / animals, wind in trees) and 12 spatialized
  stream loops along the stream (5 m full volume, 25 m natural falloff); all 14 verified playing in PIE.
- Wading (2026-11-29, user: "add wading sounds"). Detection: a 6th trace channel `ForestWater` (default Ignore) and the
  collision profile `ForestWaterSurface` (query only, blocks that channel alone) on the 10 `Stream_Water` pieces, so
  bullets, AI sight, the camera, movement and the navmesh never see the water (verified: Visibility / Camera / Weapon
  traces still reach the bed). `ULyraContextEffectComponent::AnimMotionEffect` (LyraGame, `LyraForestWading`) probes
  from 1.5 m above the foot down to the bed the footstep trace hit; water at least 4 cm deep there turns the step into
  `SurfaceType.Water` instead of the bed's Gravel (a bridge deck is above the water, so it stays wood). Sounds: no
  wading recording exists in the packs on this machine, so `Tools/audio/make_wading.py` layers real recordings - slush
  boot steps (Fab "Essential Footsteps", from the MarketDistrict project) and single splashes cut from the "Essential
  Ambience" wave / river / calm-sea loops by onset detection (sharp rise, gone within 0.3 s), with a quiet layer of
  underwater bubbles; segments with a sustained narrow tone (birds, an insect) are rejected (detector calibrated on
  the loops: 38-44 % of the bird-laden loops' windows flagged, 0-3 % of the clean ones). 10 step and 4 landing
  variations, levelled between the mud and gravel steps -> `MS_Forest_FS_Water` / `MS_Forest_Land_Water` (Lyra's
  footstep / landing MetaSounds, random pick and pitch kept) and two CFX_DefaultSkin entries.
  Measured in PIE (`Tools/tests/ue_wading_test.py`, 80 s with 11 bots): the player walking down the stream (water
  26-38 cm) - 22 of 22 steps water, then 2 gravel steps where the bed rose above the water at the bank; the same walk
  on the bank 14 m away - 22 forest-floor steps, no water; a bot wading through the road ford - water steps. Log: 0
  errors, 0 warnings; editor peak 15.4 GB.
- Weapons: Lyra's MetaSound reports (close / distant layers, attenuation): rifle / pistol / shotgun cues per weapon.

## 9. Bots: concealment in the understory, human-like aim

AI sight (`UAISense_Sight`) traces the Visibility channel; ferns and saplings had no collision, so bots saw through
them. New collision profile `ForestConcealment` (query only, blocks Visibility only): bounds boxes on the 18 fern meshes,
applied to ferns and saplings through the PCG descriptors (seedlings stay collision-free). Measured in PIE through 40
fern instances: Visibility blocked 22/40 (the rest pass over low ferns or hit the ground first), Camera 0/40, Lyra
weapon channel 0/40 -> a crouched soldier in ferns is hidden from bots, bullets and the camera pass through.
(A profile `HelpMessage` containing parentheses silently disables the whole profile - keep it plain.)

Human-like aim (`ALyraForestBotController`, LyraGame, used by `B_AI_Controller_Forest`). Stock Lyra bots aim through
`AAIController::UpdateControlRotation`, which puts the control rotation exactly on the focal point every frame, and
Lyra's weapon traces follow the control rotation: a stock bot is on target the frame it sees someone. Now:
- the view turns toward the focus with an exponential approach (speed 10) capped at 420 deg/s;
- while the focus is a pawn, an angular error wanders around the target (two Perlin channels, vertical 60 %):
  4.5 deg when a target is (re)acquired, settling to 0.6 deg over 1.4 s of tracking, +1.2 deg while the bot runs,
  up to +2.25 deg for a target crossing the line of sight fast;
- Lyra's `BTS_Shoot` fires whenever a target is set (gameplay event `InputTag.Weapon.Fire`), even while the bot is
  still turning: the controller blocks the fire abilities (`BlockAbilitiesWithTags(Ability.Type.Action.WeaponFire)`,
  ref-counted like reloading) while the view is more than 7 deg off the target. (`Ability.Weapon.NoFiring` would not
  work: Lyra only lists it in SourceBlockedTags, which event-triggered activations never check against the owner.)

Measured in PIE (6v6, 45 s, 216 samples of bots focusing an enemy, 14 engagements): angle between the bot's aim and
the target while allowed to fire - median 0.72 deg / p90 1.9 deg beyond 40 m (median 0.58 m off at the target),
1.84 / 2.9 deg at 20-40 m, 1.89 / 5.1 deg under 20 m; 7 engagements started off target and came on target in
0.21-0.43 s with fire held meanwhile (9 % of samples). Stock behaviour for comparison: 0 deg from the first frame.
Teams still score (4 : 5 after 4 min 20 s with the player idle). Tuning values are `EditDefaultsOnly` on the class.

## 10. Performance - measured (MacBook Pro 14" M4 Pro, 16-core GPU, 24 GB, macOS 15.7)

Method (`Tools/perf_run.sh` + `Tools/perf_summary.py`): uncooked `-game` run of L_HollowPines (6v6: player + 11 bots
fighting), `-RenderOffScreen` (no window), output 1920x1080, CSV profiler for 600-900 frames, first 25 % dropped
(boot, first-use texture builds and PSO hitches). Each preset is written into the GameUserSettings.ini the -game
process reads (all groups = preset, sg.ResolutionQuality 50 / 71 / 87 / 100 % in runs 1-3, 50 / 71 / 77 / 100 % in run 4). Not a cooked / packaged build -
a packaged build would also have precompiled PSOs (fewer hitches); averages should be close.

Two measurement traps found on the way:
- `-ExecCmds="scalability N"` is undone a few frames in: Lyra re-applies the saved user quality (Epic) - the first
  four runs were all Epic and were discarded.
- `r.Nanite.MaxPixelsPerEdge` is not an ECVF_Scalability variable: the per-preset lines in DefaultScalability.ini were
  ignored ("Scalability.ini can only set ECVF_Scalability console variables"), every preset ran at 1. Now set from
  the ForestOps module on every scalability change (Low 5, Medium 4, High 3, Epic 2).

Run 1 (MaxPixelsPerEdge fixed):

| Preset | FPS (median) | Frame ms median / p95 | GPU ms | Top GPU passes (ms) |
|---|---|---|---|---|
| Low | 35.8 | 27.9 / 29.6 | 27.8 | RenderVelocities 8.7, BasePass 7.5, NaniteVisBuffer 6.4 |
| Medium | 23.1 | 43.4 / 90.5 | 42.2 | RenderVelocities 9.5, BasePass 9.1, NaniteVisBuffer 8.7 |
| High | 18.0 | 55.6 / 77.5 | 53.8 | BasePass 10.7, RenderVelocities 10.2, NaniteVisBuffer 9.5 |
| Epic | 11.2 | 89.7 / 140.4 | 87.5 | NaniteVisBuffer 16.9, BasePass 13.6, Lumen screen probes 13.0, RenderVelocities 12.4 |

Game thread 6-13 ms in all presets: GPU bound, and two classic (non-Nanite) passes, RenderVelocities and BasePass,
cost 16-26 ms although the whole forest is meant to be Nanite.

First guess, measured and **wrong**: the soldiers. The assembled outfit (77k vertices) and helmet (48k) had a single
LOD and Lyra keeps the GPU skin cache opt-in. Run 2 added 4 generated LODs for both (MetaHuman LODSync maps them to
1/2/3: 32k / 19k / 11k and 21k / 12k / 7k vertices) and `r.SkinCache.DefaultBehavior=1` - kept (cheaper soldiers at a
distance), but the frame barely moved:

| Preset | FPS (median) | Frame ms median / p95 | GPU ms |
|---|---|---|---|
| Low | 37.1 | 27.0 / 31.1 | 26.8 |
| Medium | 23.9 | 41.8 / 49.0 | 40.8 |
| High | 17.7 | 56.5 / 68.6 | 54.8 |
| Epic | 11.5 | 87.0 / 172.3 | 85.5 |

Actual cause, found by elimination: hiding the Instanced Foliage drops RenderVelocities 8.6 -> 0.1 ms and BasePass
7.7 -> 0.6 ms (PIE, show flags); hiding only the spruce family (7 meshes, 4987 instances) drops them 10.9 -> 0.0 and
13.8 -> 3.6 ms. The spruce meshes have valid Nanite data, but their base material (`MA_Summer`, PN Interactive Spruce
Forest pack) was saved without the Nanite usage flag. The log says it once per material instance at map load
("missing usage flag Nanite! Default Material will be used in game") and the engine draws such meshes through the
classic path. The editor did not set the flag automatically and a -game / cooked run never does. Same problem on the
Megascans 3D / plant masters (`M_MS_Base`, `M_MS_Foliage`, `M_MS_Base_Fuzz`, `M_MS_Billboard`: rocks, logs, ferns),
which also lacked the instanced static mesh usage. `Tools/forest/ue_material_usage.py` scans every static mesh
component of the level and sets the missing usages on the base materials (6 materials). The stream pieces
(Single Layer Water, not supported by Nanite) are now built as classic meshes (`ue_stream_water.disable_nanite`).

Tried and reverted (before the fix above): Nanite pixel-programmable distance on the vegetation (opaque raster of
far leaves) - no gain (PIE: VisBuffer 14.9 ms with it, 12.8 ms without).

Run 3 (material usage fixed; RenderVelocities gone, BasePass 0.4-0.6 ms):

| Preset | FPS (median) | Frame ms median / p95 | GPU ms | Top GPU passes (ms) |
|---|---|---|---|---|
| Low | 77.3 | 12.9 / 14.3 | 12.7 | NaniteVisBuffer 7.6, TSR 1.5, NaniteBasePass 0.8 |
| Medium | 37.7 | 26.5 / 54.8 | 25.4 | NaniteVisBuffer 9.8, TSR 2.7, VolumetricCloud 2.6 |
| High | 25.7 | 38.9 / 46.4 | 37.5 | NaniteVisBuffer 13.5, TSR 4.6, Lumen screen probes 4.2 |
| Epic | 14.5 | 68.9 / 94.8 | 67.3 | NaniteVisBuffer 21.0, Lumen screen probes 13.2, TSR 7.4 |

Second problem found in the raw frames: every run (16 of 16 logs, also before the fixes) had multi-second freezes,
4-26 per capture and up to 80 s, with the game and render threads both waiting. The log has the cause: Lyra's 5.8
Niagara systems are out of sync with their graphs under 5.9, `UNiagaraSystem` compiles them on demand at first use
(fx.Niagara.OnDemandCompileEnabled 2) and the game waits; nothing stored the result, so every run paid again -
`NS_CharacterSpawnIn` (respawn effect) up to 80 s, gun pads 17-60 s, muzzle flash / tracer / shell / impact decals
5-15 s. `Tools/fx/ue_niagara_resave.py` resaves the 30 systems the game uses (saving compiles and stores the script
data): the respawn effect now "compiles" in 0.09 s and no frame after start-up exceeds 0.5 s. A cooked build would
compile these at cook time; this mattered for editor / -game play and for these measurements.

High preset tuning: Nanite density for High = Medium's (`r.Nanite.MaxPixelsPerEdge` 4 instead of 3, ForestOps module)
and internal resolution 77 % instead of 87 % (`PerfIndexValues_ResolutionQuality="50 71 77 100 100"` in
`Config/DefaultScalability.ini`, what Lyra's overall quality setting applies; TSR outputs 1080p). Pixel-bound passes
dropped by the expected (77/87)^2: Lumen screen probes 4.2 -> 3.5 ms, shadow projection 2.3 -> 1.8 ms.

**Run 4 - final** (all fixes, `Saved/PerfRuns/preset_*.csv`, `summary.json`; run 1-3 data in sub-folders):

| Preset (internal res.) | FPS (median) | Frame ms median / p95 | Frames > 33.3 ms | GPU ms | Game thread ms | Top GPU passes (ms) |
|---|---|---|---|---|---|---|
| Low (50 %) | **76.3** | 13.1 / 14.4 | 0.0 % | 12.9 | 10.1 | NaniteVisBuffer 7.6, TSR 1.5, NaniteBasePass 0.9 |
| Medium (71 %) | **39.2** | 25.5 / 26.8 | 0.3 % | 24.4 | 10.6 | NaniteVisBuffer 9.8, TSR 2.7, NaniteBasePass 1.8, VolumetricCloud 1.6 |
| High (77 %) | **30.6** | 32.7 / 33.5 | 8.2 % | 31.1 | 10.7 | NaniteVisBuffer 9.7, TSR 3.7, Lumen screen probes 3.5, VolumetricCloud 2.2 |
| Epic / Ultra (100 %) | **14.7** | 68.1 / 74.4 | 99.8 % | 66.3 | 12.4 | NaniteVisBuffer 21.1, Lumen screen probes 13.5, TSR 7.4, NaniteBasePass 3.7 |

Longest frame in the measured part: Low 26 ms, Medium 40 ms, High 68 ms, Epic 143 ms. Start-up (first 25 %, not
counted) still has 2-3 frames of 0.5-1.3 s at Medium and above (first-use texture builds of 8K Megascans / impostor
textures that the uncooked -game encodes at "Final" quality, PSO creation) - not present in a cooked build.
Reading: 1080p on the M4 Pro (16-core GPU) holds 60+ fps at Low, ~40 at Medium, ~30 at High; Epic is the
no-compromise preset (native resolution, Lumen and Nanite at full quality) at ~15 fps. Every preset is GPU bound;
the masked-foliage Nanite raster (VisBuffer) is the main cost, then Lumen at Epic.
*Estimate, not measured*: a cooked Shipping build should land close to these medians (same GPU work) with fewer
start-up hitches; 1440p would cost roughly (pixels x 1.8) on the pixel-bound passes.

## 11. Status against the brief (2026-11-28)

| Requirement | Status | Evidence |
|---|---|---|
| Built on Lyra, extended not replaced | Done | Lyra 5.8 + 5.9 fixes; the game is a Lyra experience (`B_ForestTDM_6v6`: ShooterCore TDM rules, Lyra pawn, abilities, HUD, bots); LyraGame changes marked `LyraForest`, the rest in the ForestOps game feature |
| 6v6 team deathmatch | Done | player + 11 bots, Red / Blue, scoring in PIE and in every -game run |
| Realistic temperate forest from Fab / Megascans: landscape, PCG, foliage | Done | 504 m landscape with 8 scanned layers, 7,895 trees, 14,696 PCG understory instances, 582 cover props |
| Hills, valleys, stream, cabins, military structures, tactical routes | Done | NE ridge outpost, SW trench hill, stream with ford and bridges, cabins / sawmill / lodge / logging camp, 3 lanes + links |
| MetaHumans with AAA animation | Done, with limits | one MetaHuman for all 12 (user's direction), all of Lyra's animation through follow-pose IK (hands 0.0 cm on the weapon); no facial animation; head shaved under the helmet (groom dropped by the Medium pipeline) |
| Assault rifle, SMG, sniper | Done | sections 5 and 7 (16 deg optic, zoom-scaled sensitivity) |
| Improved bot AI | Done | crowd avoidance, acceleration paths, enemy-aware spawns, concealment, human-like aim (sections 3, 9) |
| Over-the-shoulder camera with shoulder switching | Done | section 3 |
| Raw mouse on Mac | Configured | IOHID acceleration off, no smoothing; feel not checked by a person |
| Nanite, Lumen, VSM, Substrate, TSR, volumetrics, light post | Done | Lyra's renderer settings (HWRT Lumen) + volumetric clouds, sky atmosphere, volumetric fog |
| Audio: ambience, wind, birds, surface footsteps, weapons, spatialisation | Done | section 8; wading footsteps in the stream built from real recordings (no dedicated wading recording) |
| Low / Medium / High / Ultra measured on the M4 Pro | Done | section 10, run 4: 76 / 39 / 31 / 15 fps at 1080p |

Open: measurements are uncooked -game runs (no packaged build); Ultra is ~15 fps at 1080p; no facial animation;
the wading sounds are layered from non-wading recordings and not yet judged by ear; real-mouse ADS and raw-mouse feel not tried by a person (the key path is verified with
`Input.+key`); uncooked start-up still encodes some 8K scan textures once (cached afterwards); Lyra's own
`L_Convolution_Blockout` navmesh (not used here) needs the World Partition navigation builder.

Fab content used: Lyra Starter Game (Lyra_5.8); Mason MetaHuman preset
(https://www.fab.com/listings/a8d33031-627b-4904-86b5-a7bb76805e9b); Tactical Soldier Outfit
(https://www.fab.com/listings/8547291f-699f-45b3-87ca-3fdf2db85bb7); Essential Ambience SFX
(https://www.fab.com/listings/c4e9f60e-f1c1-433c-8b1b-fb5867da0d64); Footsteps Sounds - Volume 02
(https://www.fab.com/listings/672beb9d-cfae-4cc6-ac61-7a954df4780b); Megascans surfaces, 3D scans and plants, European
Beech, Black Alder, PN Interactive Spruce Forest, Modular Rural Cabins, FPS Weapon Bundle. Installed but unused: Free
Weapon Sound Effects (https://www.fab.com/listings/1697af22-7e2a-410e-b8c0-88239216520d).

## 12. Fixes from the first play-test by the user (2026-11-28)

| Reported | Cause | Fix |
|---|---|---|
| Yellow "Turnkey failed / Build FAILED" text over the game | `Build/Scripts/Lyra.Automation.csproj` compiled the other build folder's generated AssemblyInfo (obj vs uatobj, CS0579) and referenced OneSkyLocalization, removed in 5.9 | csproj: `DefaultItemExcludes` obj/** + uatobj/**, OneSky reference removed; Turnkey now "ExitCode = 0" |
| Camera hitches / stutter | macOS trackpad scrolling arrives as touch gestures; non-shipping CommonInput always accepts Touch, so the input method flipped Touch/Mouse several times a second (mouse capture re-applied each time) | `CommonUI.ShouldMouseWheelAndGestureRefreshInputMethod=0` ([SystemSettings], DefaultEngine.ini) |
| "TEXTURE STREAMING POOL OVER 1.19 GiB" + blurry scans at Low | Low / Medium kept the engine pools (400 / 600 MB) | pools 1600 / 1800 / 2000 / 3000 MB (Low..Epic) |
| Muzzle flash / tracer start at the grip | FPS Weapon Bundle AR4 and KA-Val meshes have no `Muzzle` socket (KA-74U has one), so Lyra's fire cue used the mesh origin | `Muzzle` (on `b_gun_muzzleflash`, KA-74U orientation) and `ShellEject` (on `b_gun_shelleject`) sockets added; AR muzzle now 60 cm ahead of the grip |
| Arcade spread | Lyra rifle curve: 2.5 deg cone on the first hip shot, 15 deg after 12 shots | full-cone curves AR 0.8 -> 4.5 deg, SMG 1.2 -> 5.5, sniper 1.6 -> 4.0; ADS x0.4 / x0.5 / x0.03 |
| White sci-fi pistol in slot 2 | Lyra's `ID_Pistol` in the hero's initial inventory | loadout = AR4, KA-74U, KA-Val (`B_Hero_Forest.InitialInventoryItems`); the 8 sci-fi weapon / heal pads removed from the map |
| Sci-fi death and respawn | `GCNL_Death` spawned NS_DeathCubes on every mesh, `GCNL_Spawning` the materialize particles (both also failed on the MetaHuman: "no CPU access") | death: ragdoll + blood pool on the ground (Vefects Free Blood); respawn: no particles |
| No blood | `GCNL_Character_DamageTaken`: sparks, honeycomb decal, floating damage numbers | blood splat on the ground behind the hit, along the shot; decal and numbers removed (hit sounds kept) |
| "Exit Game" opened Lyra's main menu | `W_LyraGameMenu` ReturnButton opened `L_LyraFrontEnd` | it now quits (PIE: stops the session); `GameDefaultMap` and `EditorStartupMap` = L_HollowPines |

Free content added: Vefects "Free Blood VFX" (https://www.fab.com/listings/e91427a9-d3dd-448e-96ce-357a7c233107).
(Removed again on 2026-11-29 at the user's request, with all the blood: section 18.)
Verified in PIE: muzzle socket position, loadout, blood renders red, bots die / respawn with no errors and no
mesh-sampling warnings. Not yet judged by eye in normal play: the look of the ground blood and the ragdoll.

Second round of play-test fixes (same day):

| Reported | Cause | Fix | Verified |
|---|---|---|---|
| Walk through log walls and boulders | the Megascans scans' own collision hulls cover only part of the mesh (the sawmill log wall: one small hull at one end) | the 20 Megascans 3D meshes in the map (rocks, logs, sawmill, sandbags, crates, trench walls) use the mesh itself as collision (complex-as-simple, 1.5k-6.7k triangles from the Nanite fallback) | PIE: a pawn swept across a log wall stops 3.4-3.5 m short, across a boulder 3.7-4.0 m short (both axes) |
| Dead soldiers twitch | the MetaHuman read the hidden mannequin in PrePhysics, before physics writes the ragdoll pose at EndPhysics, and kept two-bone IK on the ragdoll's straight limbs | follow-pose meshes tick in PostPhysics; no IK while the mannequin simulates | PIE, 2.5 s after a death (165 frames): MetaHuman hand jerk median 1.4 cm / p95 3.6 cm vs the mannequin's 0.8 / 2.0; hand within 2.6 cm (median) of the ragdoll |
| Bodies sink into / pass through objects | as above (collision hulls) + fast ragdoll bodies without CCD | complex collision on the props; CCD on all 22 bodies of `PA_Mannequin` | not measured |
| Yellow effect above the head when hit | Lyra's camera lens hit indicator (`NCLE_DamageTaken`) | removed from `GCNL_Character_DamageTaken` - **correction: that change was not saved**, the cue still spawned it; removed again on the third play-test (`BurstEffects.BurstCameraLensEffect` = None) and checked in the saved asset | - |
| Wants a red full-screen hit indicator | - | C++ `UForestOpsDamageFeedbackComponent` (hero, via the experience): red vignette flash per hit (strength = damage / 35), red pulsing edges below 35 % health; texture from `Tools/ui/damage_vignette.py` | PIE capture after `DamageSelf 30` |
| Muzzle flash looks weak | Lyra's stylised rifle flash | NEON WEX Free Muzzle Flash FX (https://www.fab.com/listings/f81d7b34-525f-4700-9794-cb436a71dfb0, free Personal licence): AR / SMG `FXS_NS_MuzzleFlash_02_v2`, sniper `FXS_NS_MuzzleFlash_05` | not yet judged by eye |

## 13. Body animation through Unreal's IK Retargeter (2026-11-28)

The hand-written follower (section 6) is replaced on the MetaHuman body by Epic's runtime retargeting
(`Tools/characters/ue_soldier_retarget.py`, assets in `/ForestOps/Characters/Soldier/Rig`):

- `IK_ForestSoldier`: copy of Epic's MetaHuman IK Rig (`/MetaHumanCharacter/Animation/Retargeting/IK_MH_IKRig`, one Full
  Body IK solver, goals on hands and balls of the feet) previewing the Mason body. Source rig: Lyra's own `IK_Mannequin`
  (same 28 chain names, mapped one to one).
- `RTG_LyraToForestSoldier` op stack: Scale Source x1.0744 (the body is scaled 0.9307 to the mannequin's height while the
  retargeter works in each mesh's component space) -> Pelvis Motion -> FK Chains -> Pole Vector Alignment (arms, legs;
  before IK, because after IK it also turns the hands IK just placed) -> Run IK Rig with a Blend to Source child op
  (hands and feet exactly on the mannequin's, position and rotation: Lyra attaches the weapon to the mannequin's hand and
  plants the mannequin's feet).
- Reference poses: joint positions of the two skeletons agree within 1-3 cm after scaling and joint rotations within
  3 deg, except the wrists (21 deg; hand joint axes agree with the fingers within 5-15 deg, so it is a pose difference).
  Retargeting works relative to the retarget poses, so the target pose "Lyra Grip" turns Mason's hands like the
  mannequin's; without it the hands would sit 21 deg off the weapon grip.
- `ABP_ForestSoldierBody`: Retarget Pose From Mesh (source = the first skeletal mesh up the attachment chain, IK at every
  LOD) -> Output Pose. Parent class C++ `UForestOpsBodyAnimInstance`: body evaluates after the mannequin and after physics
  (ragdoll), face / outfit / helmet after the body, leader-pose outfit pieces get a pose copy
  (`UForestOpsFollowPoseAnimInstance`), the local player's own soldier stays at LOD 0.

Found while checking the hands (also true of the old follower):
- Lyra's Low / Medium presets bias skeletal meshes 2 / 1 LODs (`ViewDistanceQuality`, `r.SkeletalMeshLODBias`). The
  Mason body evaluates 342 joints at LOD 0 and only 184 at LOD 2 (no index / ring / pinky fingers, twist and
  corrective joints). Bones a mesh does not evaluate keep their last value (reference pose, or frozen at an earlier
  LOD) and the outfit copied them: spiky glove fingers, twisted sleeves. Fixes: the follower copies only
  `FillComponentSpaceTransformsRequiredBones` (bones evaluated this frame; others follow their parent rigidly);
  always-animated sockets on the ten finger tips of the body mesh (fingers evaluated at every LOD); the local player's
  soldier forced to LOD 0 through the MetaHuman LOD Sync component (at Low it showed body LOD 2 / outfit LOD 3 with
  the body's hands poking through the low-poly gloves).

Measured in PIE (12 soldiers, 30 fps cap; only soldiers being rendered, since MetaHuman meshes animate only then):

| | MetaHuman body vs Lyra's mannequin |
|---|---|
| Hands, balls of the feet (moving soldiers) | median 0.0 cm, p95 0.02 cm |
| Hand rotation (weapon grip) | median 0.0 deg, p95 0.0 deg |
| Head (FK only, longer neck) | median 1.3 cm, p95 3.9 cm |
| Elbow / knee direction (limbs bent > 15 deg) | knees median 1.1-2.2 deg, p95 <= 4.1; elbows p95 <= 8.4 |
| Frame-to-frame elbow / knee change beyond the mannequin's own | median 0.0 deg, p95 0.8 deg; the few larger values all on the first frame a soldier comes into view |
| Ragdoll (75-120 frames after a death) | hands median 0.1-0.6 cm (p95 <= 0.93), feet <= 0.07 cm; hand jerk median 0.24-0.48 cm vs the ragdoll's own 0.23 (old follower: 1.37 vs 0.79) |
| Finger tips at body LOD 2 | 0.7-1.7 cm (before: 56-85 cm, not evaluated); glove fingers 0.0 cm from the body's |
| Face head joint vs body head joint | median 0.0 cm, p95 0.0 cm |
| Cost | 0.16-0.28 ms per soldier on animation worker threads (Full Body IK 0.05-0.12 ms of it), editor PIE |

Checked by eye (offscreen captures beside the player's soldier, Low and High LOD settings): both gloves close around
the AR's pistol grip and handguard, no skin through the gloves (`Docs/screenshots/soldier_grip_ikretarget_low.png`,
`_high.png`; `soldier_grip_before_lowLOD.png` = retargeted body before the LOD fixes: spiky glove fingers). Not measured: the -game frame rate cost of keeping
the player's own soldier at LOD 0 in the Low / Medium presets. Known, unchanged: MetaHuman meshes skip animation while
not rendered (MetaHuman default `OnlyTickPoseWhenRendered`), so a soldier coming into view shows one stale frame.

Third play-test (same day), three reports, all fixed as saved asset changes in the running editor:

| Reported | Cause | Fix | Verified |
|---|---|---|---|
| Yellow effect still shows when hit | the round-2 removal of `NCLE_DamageTaken` had never been saved: `GCNL_Character_DamageTaken.BurstEffects.BurstCameraLensEffect` still named it | set to None, compiled, saved; re-read from the asset after the save | asset only, not in play |
| New muzzle flash not showing | Lyra's `B_WeaponFire` spawns the muzzle system once and then only flips `User.Trigger`, which Lyra's looping flash listens to. The NEON WEX flashes are one-shot (Loop Behavior Once, no user parameters, 0.8-1.2 s life): a new one spawned only after the previous finished, about 1 flash per 10-12 rounds | `B_Weapon` (Lyra) got `MuzzleFlashOneShot`: when set, `Fire` spawns the Muzzle Flash System at the `Muzzle` socket on every shot, aimed at the shot's impact point, and `B_WeaponFire` skips its muzzle branch; set on the AR, SMG and sniper | compile only, not in play (flash orientation / size not yet seen) |
| Dead soldiers twitch again | the IK Retargeter (section 13) kept Full Body IK and pole alignment on the ragdoll; the hand-written follower had IK off for ragdolls. Already visible in the section-13 ragdoll test: the body's elbow direction changed 1.95 deg per frame (median, p95 15) vs the ragdoll's own 0.24 (p95 8) - read then as noise | `RTG_LyraToForestSoldier_Ragdoll` (Scale Source, Pelvis Motion, FK Chains only); `ABP_ForestSoldierBody` blends IK retarget -> ragdoll retarget with `RagdollBlend` (event graph: 1 while the mannequin simulates physics, reached in ~0.17 s; 0.001 alive so the ragdoll node is already initialised on the frame of death - a first evaluation outputs the reference pose) | compile only, not in play |

Third play-test, continued:

| Reported | Cause | Fix | Verified |
|---|---|---|---|
| Death looks like plastic | Lyra's `Ragdoll()` gave the pelvis alone (running velocity + 500 cm/s) as a velocity change (body stretched and flung); `PA_Mannequin` knees hinge +-60 deg around the straight leg (60 deg backwards), elbows 40 deg backwards (Epic's MetaHuman PHYS_Mason: 6 deg); spine / neck joints 10 deg (torso falls like a board); angular damping 0.01; no depenetration cap | `PA_ForestSoldier` (copy): knee / elbow parent frames turned so the straight limb sits at -55 / -+62 deg of +-60 / 70 (5 / 8 deg hyper-extension, 115 / 132 flexion), spine / neck 15 deg, angular damping 0.3, linear 0.05, max depenetration 100 cm/s; `B_Hero_Forest` overrides `Ragdoll` (all bodies keep the soldier's velocity). `Tools/characters/ue_soldier_ragdoll.py` | asset values re-read; not in play |
| Broken wooden structures, scattered wood | the sawmill 'log walls' were three Megascans fence scans stacked with the middle one turned 180 deg (cut, dirt-covered ends showing), log chunks dropped on a circle, everything flat on the slope | the 12 fence pieces and 5 chunk piles removed; `ue_sawmill_yard.py`: 15 firewood stacks (Log_Pile_1/2/3) end to end in 4 rows parallel to the road, clear of the road / side road / office cabin, 5 billets, each piece pitched and rolled to the ground under it, sunk 6 cm | top-down and eye-level captures |
| "A lot of places like this" | the outpost and trench line stacked the same sandbag scans 2-3 high with every other row turned 180 deg (the curved barrier crossed itself) and laid 2-3.4 m pieces flat on slopes | `ue_fortify_align.py`: 20 stacks rebuilt with one heading per stack, rows up the ground normal (straight courses bonded by an 8 cm shift), 11 single pieces and the camps' log piles / fence grounded; `ue_structures.py` / `structures_plan.py` no longer produce flipped stacks or the fence piles | eye-level capture of the outpost; the outpost's round sandbag ring still sits on the ridge trail (layout, not fixed) |
| Soldiers' animation snaps | MetaHuman body / outfit / helmet only animated while rendered: a soldier reappearing from behind trees showed his last pose for a frame (measured earlier: every large elbow / knee jump was on such a frame). Lyra itself is not the cause: the hidden mannequin has one LOD and its blend / inertialization nodes run at every LOD; movement is Lyra's (6 m/s, 1200 cm/s2 acceleration, AI paths use acceleration) | `B_ForestSoldierPart` Body / outfit / helmet `AlwaysTickPoseAndRefreshBones` (face unchanged) | not in play |

| Body sinks into the ground when dead ("clipping cả thân vào map") | `PA_ForestSoldier` kept the mannequin's thin capsules: the MetaHuman's vest, pouches, backpack and boots stuck out of them, so the visible corpse lay inside the ground | `ue_soldier_ragdoll.fit_gear`: capsule radii fitted to the outfit (pelvis 15.5 cm, spine 13.8-16.2, head 12.8, upper / lower arms 8 / 6.6, thighs 10.3, calves 9), foot boxes x1.15 / 1.08 / 1.15, a 36 x 26 x 48 cm backpack box on `spine_04` | user's PIE, measured passively: corpse pelvis / spine 16-18 cm above the ground, the MetaHuman within ~1 cm of the ragdoll |

Fourth round (same day). This time every fix was checked in PIE in the user's editor (with permission), by game-view
captures and live queries, before it was reported:

| Reported | Cause | Fix | Verified in PIE |
|---|---|---|---|
| "Where is the new muzzle flash" (second time - the third-round fix was never seen in play) | the one-shot spawn worked (25 live flash components on the bots' rifles in the user's session) but nothing showed: the AR / SMG system `FXS_NS_MuzzleFlash_02_v2` is a 'sonic boom' variant (refraction ring, ground mark, sparks - no flame), and every NEON WEX material is unlit with emissive values made for a low-exposure demo; Hollow Pines is lit in physical units (75 000 lux sun, auto exposure EV100 10.5-15), so a flash of a few units is invisible in daylight | `Tools/weapons/ue_muzzle_flash.py`: AR / SMG -> `FXS_NS_MuzzleFlash_03` (cone, star planes, flash sprite, flash light, no smoke), sniper -> `_05` (plus fireball, sparks, smoke); the four flash materials get `x FXBrightness -> Eye Adaptation Inverse` on Emissive (brightness independent of exposure). Sprites still on Niagara's DefaultSpriteMaterial (glow / sparks) are not compensated | firing the AR: 8-10 `FXS_NS_MuzzleFlash_03` live on the player's rifle; captures during fire show an orange flame at the muzzle pointing at the aim point, none after release (`Docs/screenshots/muzzle_flash_fx03_pie.png`) |
| "A line under the feet, clipping wherever I go" + "red and yellow messages" | `GCNL_Dash` (Lyra's Shift dash) spawned `NS_CharacterDash` on every skeletal mesh of the soldier; the effect samples mesh triangles, which the MetaHuman meshes do not allow, so its team-coloured trail was drawn at each mesh origin - on the ground under the feet - and every dash logged 4 x 64 "no CPU access" lines | the Niagara spawn branch removed from `GCNL_Dash` (dash sound and timeline kept) | walk + dash (11.4 m): 0 `NS_CharacterDash` components, no new "no CPU access" lines in two PIE sessions |
| Red / yellow notifications in the left corner | Lyra's elimination feed (`W_EliminationFeed`, bottom left: "killer x victim" in team colours; offline PIE shows the computer name for the player). Lyra's nameplates (red / blue boxes, also clamped to the screen edge for soldiers off screen) are the other coloured labels | not changed - working as Lyra designed; removal / restyle offered | capture after a kill |
| Shaded areas far too dark | the Sky Light was a captured-scene light without real-time capture: its cubemap came from a much darker sky than the current sun / Sky Atmosphere. Editor view, ground only (8-bit sRGB): shade median 24 vs sun p95 182 (~45:1 linear; a sunlit forest floor is ~6-10:1). Lumen also treats masked canopy leaves as solid | `Tools/forest/ue_shade_fill.py`: real-time sky capture, sky light x3 (gameplay fill), Lumen sky-light leaking 0.1, local exposure shadow contrast 0.8; level saved | PIE capture (`Docs/screenshots/shade_fill_pie.png`; before: `shade_fill_editor_before.png`): shade dark but detailed, soldiers readable (sky light 0 / 0.5 / 1 gave shade 3 / 12 / 19 with the old capture; editor-view numbers after the change are unreliable because the editor viewport only redraws when captured) |
| Death sound (quality) | `GCNL_Death` played `sfx_Death_nl_meta_Preset` (sci-fi 'enemy destroyed' sounds, dash attenuation) | `Tools/audio/ue_soldier_voice.py`: `MS_ForestSoldierDeath`, a preset of Lyra's `sfx_Random_nl_meta` with 27 male death takes of four voices (Gamemaster Audio "Human Vocalizations", free, https://www.fab.com/listings/98259abf-477f-4015-8abe-2c9f62eaefdb), pitch +-0.4 semitones, `ATT_ForestVoice` | an enemy killed 10 m away: `MS_ForestSoldierDeath` playing on the corpse, following it as it falls |
| Hit sound | `GCNL_Character_DamageTaken` played `sfx_Character_DamageTaken(WeakSpot)` only when the shooter was not locally controlled; offline every bot is locally controlled, so with bots the player never heard it | `MS_ForestSoldierHurt` (preset of the damage-taken graph, 13 short pain grunts of one voice) for body and head hits; the hit-marker branch now needs a local *human* shooter (`IsLocallyControlled and IsPlayerControlled`), so bot hits reach the damage-taken branch | an enemy hitting the player twice: `MS_ForestSoldierHurt` active both times (`au.DumpActiveSounds`) |

No free flesh-impact sound was found on Fab (searched "bullet impact flesh", "body hit", "flesh impact", "gore"); character
hits still have no impact sound of their own (`GCN_Weapon_Impact` has none for SurfaceType1). The SoundCue route
(`SoundCueFactoryNew.initial_sound_waves` from Python) produced an empty cue; it was deleted.

Fourth round, continued:

| Reported | Cause | Fix | Verified |
|---|---|---|---|
| "I don't hear any sound" (the new death / hit sounds) | the new MetaSounds do play - recorded at the engine output (`AudioMixerLibrary.start/stop_recording_output`, editor world, 2D): grunt peak -7 dB, new death -10 dB, Lyra's old death -12 dB - but `ATT_ForestVoice` faded the death cry to -30 dB at 20 m and silence past ~30 m, where most forest kills happen. The hit grunt only plays when a bot hits the player | `ATT_ForestVoice`: full volume within 4 m, natural falloff to -40 dB at 64 m (-11 dB at 20 m, -17 at 30 m, -27 at 45 m), low-pass from 10 m (`ue_soldier_voice.make_attenuation`) | asset values re-read; engine recordings of all three sounds. Distance behaviour not re-measured in PIE (the editor world's listener is not at the viewport camera, so the editor test was meaningless) |
| Bullet whizz-by "sounds robotic" | Lyra's whizz-bys (`/Game/Audio/Sounds/WhizBys`, `sfx_WhizBys_nl_meta`) are designed sci-fi zings: broadband noise plus fixed pitched partials (~490 Hz on the close set, 1.47 / 2.4 / 3.9 kHz on mid / far). No free real recording on Fab ("bullet whizz", "bullet flyby", "bullet crack") | `Tools/audio/bullet_crack_synth.py` synthesises supersonic cracks: band-limited N-wave (0.28-0.9 ms by distance) + 4-8 ms snap body, soft saturation, ground / trunk reflections (1.5-35 ms), forest tail (RT60 0.6-0.9 s, darkening), wake hiss on close passes; 30 files with Lyra's names re-imported over the originals, so Lyra's distance / side logic stays. Loudness matched per set to Lyra's +1-2 dB (a first pass normalised by peak was 9 dB quieter to the ear) | engine output: the crack peaks 4-5 ms after onset, 50 ms loudness -27 dB vs -32 dB for Lyra's whizz. In the running editor the MetaSound kept playing the OLD audio after the re-import until `lib_WhizBy` and `sfx_WhizBys_nl_meta` were re-registered (`CommitBuilderToAsset`) |

Match rules (user, 2026-11-28: "how many kills to win?" -> "set 50 / 15 min"):

| Before | Cause | Now | Verified |
|---|---|---|---|
| first team to 15 eliminations, or most eliminations after 12:00 (draw on a tie) - HUD "/15", timer from 12:00 | Lyra's `B_TeamDeathMatchScoring.GameStarted` picks 30 kills / 20 min when 6+ `LyraCharacter`s exist as the match starts, else 15 / 12 min; in Hollow Pines the count ran before the bots had spawned | `B_TeamDeathMatchScoring` got `FixedTargetScore` / `FixedMatchSeconds` (0 = Lyra's rule, so Lyra's own modes are unchanged); `/ForestOps/Experiences/B_ForestTDMScoring` (child, 50 / 900 s) replaces it in `B_ForestTDM_6v6` | compiled; saved files re-read (experience references only the child; child defaults 50 / 900); no other action set adds the Lyra component. Not yet seen in PIE |

Fifth round (same day; user: "make me a minimap in the top-left corner", "blood has to stick to the map surface",
"dead soldiers still twitch - can't you fix it?", "remove Lyra's death sound"). Short PIE runs in the user's editor
with permission (30 fps cap, 50 % screen percentage, restored afterwards):

| Reported | Cause | Fix | Verified |
|---|---|---|---|
| Blood stain does not stick to the ground | `GCNL_Character_DamageTaken` spawned Vefects' `NS_Blood_Splat_Directional_01_Floor_Once` at the soldier's feet height (actor - 88 cm) with a flat rotation: a sprite plane - on a slope one end floats and the other is buried; over roots, rocks and logs it hovers | `Tools/fx/ue_blood_decal.py`: `M_ForestBloodDecal` (deferred decal: Vefects' `T_VFX_Splat_Directional_02` - a blob in one corner and droplets spraying diagonally away, 9.3 % of the square - cut at a threshold for a crisp edge, clamped (no wrapped copies), dark red, darker where thick, roughness 0.12, splat normal map, x DecalLifetimeOpacity; Substrate needs blend mode Translucent set *before* the decal domain). The cue traces down (Camera channel, so ferns do not catch it) at a point 55 cm behind the hit soldier along the shot and spawns a 1.2 m decal on whatever it hits (landscape, rock, log), X axis into the surface so it follows slopes and bumps, turned -135 deg about the surface normal so the blob lies at the soldier's feet and the droplets spray along the shot; fades out from 30 to 40 s. The Niagara floor splat is removed. First pass used `_Directional_01` (1.1 % coverage, thin droplets in a corner): in PIE it showed as two red specks | PIE: decals sit at their trace hit (0 cm off the surface) with X along the surface normal (dot 1.0); test decals placed along the view showed the spray direction (-45 deg ran sideways, -135 deg along the shot); bots' own hits left clearly visible splats flat on the trail around a wounded soldier (`Docs/screenshots/blood_decal_pie.png`) |
| "Remove Lyra's death sound" | the killer-side elimination sound in `GCNL_Character_DamageTaken` (`DamageGivenKill` branch, played to the local player who made the kill) | branch removed; the soldiers' own death cries (`MS_ForestSoldierDeath`) and hit grunts unchanged | saved asset re-read (and the .uasset's strings): no `DamageGivenKill` reference left; hit grunt, hit-marker sound, hit lens effect and hit montages kept. Not listened to in PIE |
| Dead soldiers twitch | the ragdoll never came to rest: hands, forearms, upper arms and head kept turning 6-7 deg per frame on the ground and never fell asleep, and the retargeter copies every rotation onto the MetaHuman. The thick gear capsules of the previous round overlap inside the torso (spine / clavicle / neck bodies pushing each other apart every solver step), and the neck links (1.9-2.0 L) sit between a 26 L chest and a 12 L head | `ue_soldier_ragdoll.py`: `stabilize` (angular damping hands 4, forearms 2, upper arms / clavicles 1.5, neck / head 2, feet 2, calves 1, thighs 0.8, spine 0.6, pelvis 0.5; hand / foot inertia x2.5 / x1.5; sleep threshold x15; 10 position / 2 velocity iterations), `separate_torso` (spine_02 / 03 / 05, neck_01 / 02 and clavicle bodies no collision; the chest capsule moved 5 cm forward), `balance_masses` (neck x4, hands x2); `B_Hero_Forest.FreezeCorpse` puts all 22 bodies to sleep 2.5 s after the death (landed by then). Tried and reverted: constraints that disable collision between overlapping bodies (10x worse); `a.ParallelBlendPhysics 0` changed nothing | PIE kills on flat and sloped ground, from 1.5 s after the death: frames where a bone turns > 3 deg - arms 41-55 % -> 7-17 %, head 52 % -> 30 %; after the 2.5 s freeze the corpse moves 0.002 cm per frame. Some falls still show head jitter before the freeze |

Minimap (`Tools/ui/ue_minimap.py`, `Tools/ui/minimap_image.py`, assets in `/ForestOps/UI/Minimap`):

- Map image: orthographic top-down BaseColor and Normal captures of the playable square (+-127 m, 2048 px, 12.4 cm/px),
  base colour shaded by a hillshade from the normals, slightly darkened for the markers (`T_Minimap_HollowPines`, UI
  group, not streamed). Image up = +X world, right = +Y: U = (Y + 12700) / 25400, V = (12700 - X) / 25400.
- `M_UI_ForestMinimap` (UI domain, one Custom HLSL node): round, heading-up (turns with the view), 40 % of the map across
  its diameter (~48 m radius), vignette and rim, the player's arrow in the centre, up to 6 teammate dots (blue; a
  teammate beyond the edge sits on the rim at his bearing), outside the playable square dark.
- `W_ForestMinimap` (240 px, click-through): Construct makes the image's material dynamic; Tick sets CenterU / CenterV /
  Yaw from the owning pawn and control rotation, and Mate0..Mate5 = (U, V, 1) for the teammates (PlayerArray; same
  team by `FindTeamFromObject`, alive by `IsDeadOrDying`, not the player), the rest off.
- HUD: ShooterCore's `W_ShooterHUDLayout` had no top-left slot: new tag `HUD.Slot.Minimap` (ShooterCoreTags.ini) and
  `ExtensionPoint_Minimap` at (32, 40), 240 x 240, top-left anchor; `B_ForestTDM_6v6`'s AddWidgets action adds the
  widget there (Lyra's other experiences just have an empty slot).
- Tooling: the Python graph DSL (widget Blueprints) creates nodes by palette id and takes the first match when several
  classes share one - here UBorder's `GetDynamicMaterial` and the Material Parameter Collection setters instead of
  UImage's / the MID's. `ue_minimap._write_dsl` runs the same transpiler with the class given for those ids.

Verified in PIE: the widget's material parameters equal the player's location / yaw (CenterU 0.928, CenterV 0.3236,
Yaw -111.89); Mate0..3 = the four living teammates' map positions to 4 decimals, the fifth (health 0, dying) left
out, Mate4 / 5 off. In a capture taken on the same frame the dots sit within ~3 px of the positions computed from the
world, and the edge of the playable square 18 m behind the player at the computed place
(`Docs/screenshots/minimap_pie.png`). Not checked: how the 240 px minimap looks at resolutions other than the PIE
window.

Sixth round (same day; user, after restarting the editor: "can't control the mouse", then a Message Log full of red
errors: "so many errors - didn't you playtest? fix everything"):

| Reported | Cause | Fix | Verified |
|---|---|---|---|
| Message Log full of `Accessed None trying to read property CallFunc_SpawnDecalAtLocation_ReturnValue` (84 in 3 minutes) + 3 Load Errors at editor start-up | Lyra's `/Game/GameplayCueNotifies/GCNL_Character_DamageTaken` and ShooterCore's `GCNL_Death` are loaded at editor start-up (GameplayCue manager), before the ForestOps game feature mounts (it depends on ShooterCore, so it registers after it). Their hard references to ForestOps content - the blood decal material, the hurt and death MetaSounds - loaded as null for the whole editor session: no blood, no hurt / death sound, and `SetFadeOut` on the null decal at every hit. It did not show before because the assets were created in the running editor; only a restart exposed it | the four assets moved to `/Game/ForestOpsShared` (`Effects/M_ForestBloodDecal`, `Audio/MS_ForestSoldierHurt`, `Audio/MS_ForestSoldierDeath`, `Audio/ATT_ForestVoice`) with references fixed up and saved - the two cues were first reloaded from disk, because in memory they held the nulls and saving them would have made the loss permanent; `IsValid` before `SetFadeOut`, so a missing decal can no longer raise errors; `ue_blood_decal.py` / `ue_soldier_voice.py` point at the new folder | PIE, 62 s, 12 soldiers fighting: 0 errors in the log (no Accessed None, no Blueprint runtime error, no load error), 81 blood decals with the moved material, `MS_ForestSoldierHurt` and `MS_ForestSoldierDeath` active in `au.DumpActiveSounds`, no Lyra death / kill sound. Asset registry: no asset under `/Game/GameplayCueNotifies`, `/Game/GameplayCues`, `/ShooterCore/GameplayCues` or `/Game/ForestOpsShared` depends on `/ForestOps` (direct or second level). Not re-checked by another editor restart |
| "Can't control the mouse" | not reproduced. In a PIE run: game viewport holds Slate focus, mouse capture permanent with lock, cursor hidden, look / move not ignored, controller input enabled (CommonUIToolset `GetInputRoutingState`), and `IA_Look_Mouse` turned the camera 90 deg. The input-config log lines of the user's failing sessions are identical to the earlier working ones; the player settings saves (`SharedGameSettings`, `EnhancedInputUserSettings`) are unchanged since 13:27. Pixel Streaming 2 (engine plugin, `AutoStartStream`) streams every PIE in this editor session but not in earlier ones - ruled out: it only routes remote browser input, and routing was healthy with it streaming | none yet | waiting for the user's description (cursor visible? camera not turning?) |

Still in the Output Log (yellow, not in the Message Log): `FGameplayTagBlueprintPropertyMap::GameplayTagEventCallback
called with corrupted RegisteredOwner` - 4 in the 62 s run, 326 in a long session. Pristine Lyra logs it too (once in
one session): a dead pawn's anim instance stays subscribed to the PlayerState's ability system until garbage
collection, and every tag change in between hits it; with 12 soldiers dying and respawning it is frequent. No gameplay
effect; silencing it needs a change in Lyra's C++ (`ULyraAnimInstance`).

Known, not failing: `/ForestOps/Audio/PhysicalMaterials/PM_Forest_*` (used by ~200 `/Game` tree, rock, cabin and
Megascans meshes / materials) and `LODS_ForestSoldierOutfit` (used by `/Game/Fab/MetaHuman/.../Mason_Outfits`) are
ForestOps assets referenced from `/Game`. They load with the map, after ForestOps mounts, so they resolve; anything that
loads those `/Game` assets at start-up would hit the same null-reference problem.

Minimap enemies and the Lumen on-screen message (user: "in the minimap let me also see where the opponents are"):

| Change | Detail | Verified (PIE, 12 soldiers) |
|---|---|---|
| Enemies on the minimap | `M_UI_ForestMinimap` got `Enemy0..5` = (U, V, visible): red diamonds with a dark outline (shape differs from the blue teammate circles, so it reads without colour), drawn under the teammates and the arrow, clamped to the rim with their bearing past ~48 m. `W_ForestMinimap` (updated in place - the experience references it): every living soldier but the player goes to `Mate` (same team) or `Enemy` (other team), new `EnemySlot` counter, unused markers off. All living enemies are always shown, as asked | widget parameters equal the world: 6 living enemies -> `Enemy0..5`, 5 teammates -> `Mate0..4`, to 4 decimals; in a capture on the same frame every red diamond and blue dot sits where computed from the world (`Docs/screenshots/minimap_enemies_pie.png`); 0 errors in the run |
| Red "Lumen surface cache atlas oversubscribed by 9.9 %" on screen | Global Illumination Medium (the editor's level) uses the engine's 2048 surface-cache atlas: too small for the forest with the dense conifers at the 6v6 spawn in view. Same view at High (3584) and Epic (4096): no message | `DefaultScalability.ini` `[GlobalIlluminationQuality@1] r.LumenScene.SurfaceCache.AtlasSize=3072` (about twice the measured need). Same view at Medium with 3072: message gone. In the running editor the value is set from the console (console priority keeps 3072 at every level until the editor restarts; the ini applies from the next start) |

Texture streaming pool, second time (user: "why does it keep saying texture streaming pool"):

| Finding | Detail |
|---|---|
| Not the pool size | PIE, Medium textures (pool 1800 MB): STAT_Streaming RequiredPool 1602-1624 MiB at every view and texture level, non-streaming mips 933 MiB. Neither the window size (`r.Streaming.Boost 1.35`: +13 MiB) nor the sniper scope (FOV 16: +3 MiB) moved it; the message was not reproduced in short runs. With ~11 % headroom any spike goes over, and the streamer's budget mip bias keeps the message up until demand falls far |
| The content | `ListTextures` in PIE: 1145 textures, 2423 MB; the three tree packs 1879 MB (EuropeanBeech 944, BlackAlder 565, PN_interactiveSpruceForest 370). 17 textures at 8192 px fully resident (768 MB), 96 at 4096+ (1.9 GB); the non-streaming part is 4096 px impostor atlases without mips (16 MB each; EuropeanBeech loads its summer *and* winter sets). MetaHuman textures for the 12 soldiers: 16 MB |
| The machine | 24 GB MacBook (GPU memory is system RAM): ~80 MB free, 12 GB wired, 5.5 GB compressed, swapping |
| Fix | `Tools/forest/ue_texture_budget.py`: every texture of the three packs above 2048 px - with mips: LODBias so the top resident mip is 2048 (no re-encode, revert by 0; higher biases the packs already had are kept); impostor atlases without mips: MaxTextureSize 2048 (re-encoded). 115 textures (75 biased, 40 resized, 15 kept). Pool sizes left as they were (a brief 2400 MB attempt was reverted) |
| Result (PIE after an editor restart, Medium) | RequiredPool 452 MiB (was ~1610), non-streaming 528 MiB (was ~935), budget 1800 MiB: ~4x headroom |
| Cost of the change | the first run changed all 115 in one Python call: texture source data stayed in RAM, the editor reached a 73 GB footprint with swap 52.8 / 53.2 GB and froze; the user restarted it. The tool now changes 8 textures per call and garbage-collects after each save |

Mouse look and right-click aim dead in PIE (user, several times since the 19:40 editor restart: "can't control the
mouse", "it won't turn", "right mouse does not aim either"): **not the game**. A floating `Message Log` window
(2000 x 1200 at screen 512, 312 - opened by the start-up Load Errors / Asset Check messages, then restored by the editor
layout at every restart) lay over the level viewport (2027 x 1090 at 280, 392). Slate routed pointer input there:
`SlateInspectorToolset.HitTest` on the PIE `SViewport` reached it at only 5 of 25 sample points; the centre "belongs to
SListView ... in window 'Message Log'". Clicks never reached the viewport, so it never captured the mouse (no look) and
right clicks never reached the game (no ADS); keyboard focus was on the viewport, so keys worked. Ruled out on the way:
input config / capture mode (identical to working sessions), player settings saves, Pixel Streaming 2 (auto-streams PIE
in these sessions but only routes remote browser input), the game's look path (`IA_Look_Mouse` injected -> camera turned
90 deg). Fix: close the floating Message Log window (or dock it into the editor); closing it from a tool was refused by
the session's safety classifier, so the user closes it.

Mouse, continued - the Message Log was only part of it. With that window closed the user still could not turn
("I move the mouse but the view does not change", Bluetooth mouse; screenshot: PIE shows "Shift+F1 for Mouse Cursor",
i.e. the viewport holds the mouse). Root cause in UE 5.9's Mac platform layer (`ApplicationCore/Private/Mac/
MacApplication.cpp`, `Apple/AppleMouseController.cpp`): with `Slate.MacUseNewMouseControllerMovement` (default true) the
mouse deltas in high-precision (captured) mode come only from GameController's GCMouse. Every activation change - app
or window activation, wake, deminiaturize - calls `ReassociateMouseInput`, which sets every GCMouse
`mouseMovedHandler` to nil; the handlers are re-bound only inside `SetHighPrecisionMouseMode(true)`, i.e. the next time
capture *starts*. A game that is already holding the mouse then receives zero deltas for good: cursor hidden, capture
hint shown, camera frozen (and the earlier sessions also lost right-click aim to the Message Log window on top).
Fix: `DefaultEngine.ini [ConsoleVariables] Slate.MacUseNewMouseControllerMovement=0` (AppKit handles movement in all
modes, UE 5.8's path; read-only, read before Slate is created, so it needs an editor restart). Also
`DefaultGame.ini [/Script/PixelStreaming2Settings.PixelStreaming2PluginSettings] AutoStreamPlayInEditor=False`: the
unused Pixel Streaming 2 plugin started servers and an H.264 encode of the PIE viewport at every Play (CPU / GPU for
nobody) and turned off "Use less CPU in background".

Mouse, third attempt (did NOT work): with `Slate.MacUseNewMouseControllerMovement=0` the camera turned again, but
slowly ("slow as hell"). I reverted to the engine default (GCMouse) and added code that left and re-entered
high-precision mode after every activation change. The user, after restarting: "every time I enter the game, moving the
mouse does not turn the view". The analysis in the previous paragraph was also wrong: after `ReassociateMouseInput` the
engine falls back to AppKit deltas (`bMouseInputNeedsReassociation`) until GCMouse reports movement, and the log showed
the GCMouse handlers re-bound at every Play.

Mouse, fourth round (2026-11-28, ~22:00): the user's mouse is an Apple **Magic Mouse** (`hidutil`: Bluetooth, Apple
vendor 0x4c; no third-party mouse software running; macOS tracking speed 2.5). GCMouse lists two mice (trackpad and
Magic Mouse) but never turned the camera with it; the AppKit path does. Why AppKit felt slow, from the engine source:
`FMacApplication::ProcessMouseMovedEvent` forwards `FMath::TruncToInt` of every NSEvent delta and carries no remainder,
and game (high-precision) mode turns mouse coalescing off (`io.Mac.HighPrecisionDisablesMouseCoalescing`, default 1),
so the Magic Mouse sends many events of a fraction of a point each: slow and fine movement is dropped, the rest loses a
large share. Worse, `Config/Mac/MacEngine.ini` (an earlier session of mine) had
`io.Mac.HighPrecisionDisablesMouseAcceleration=1`, which switches the system acceleration curve off through IOHID while
the game holds the cursor; the engine's own help warns "for some pointing devices this will make the cursor very slow",
and with the Magic Mouse it made the deltas tiny, so truncation ate most of them. Now 0 (the macOS pointer feel at the
user's tracking speed; the system setting is never touched; live system value checked: 2.5, not stuck linear).
Fix: `Slate.MacUseNewMouseControllerMovement=0` again, and `ForestOpsMacMouse` in
`ForestOpsRuntimeModule.cpp` (replacing the re-entry code) adds an NSEvent local monitor (mouse moved / dragged) that,
while Slate is in high-precision mode, accumulates `delta * ForestOps.Mac.MouseScale - trunc(delta)` and sends the whole
points to `FSlateApplication::OnRawMouseMove` at `FCoreDelegates::OnBeginFrame` (before the frame pumps messages and
runs `FinishedInputThisFrame`), keeping the fraction. With scale 1 the camera receives exactly the deltas macOS reports.
`ForestOps.Mac.LogMouse` (default on) logs a 10 s summary while the game holds the mouse: points macOS sent, what the
engine forwarded, what ForestOps added. Verified: built without warnings; after a restart the log shows
`Slate.MacUseNewMouseControllerMovement:0`, no GCMouse controller, and the ForestOps line; a 2-minute PIE with the 12
soldiers (8 eliminations) logged 0 errors. Not verified by me: how it feels with the real Magic Mouse (I cannot move
it); the LogForestOpsMouse lines of the user's next session show how much the engine had been dropping.

Mouse, fifth round (user: "AppKit is still slow"). The LogForestOpsMouse line of that session settled it: "last 10 s:
1493 events; macOS 5635 x 292 pt, engine forwarded 5635 x 292, ForestOps added 0 x 0". With macOS acceleration on, the
Magic Mouse's AppKit deltas are whole points, so nothing was being truncated - the fourth round's fraction theory was
wrong for this mouse (the carry code stays, it costs nothing and its log line is how this was measured). The real
cause: the engine's mouse axis sensitivity, `AxisConfig` 0.07 per unit for Mouse2D / MouseX / MouseY (BaseInput.ini),
is tuned for raw mouse counts (Windows, ~300 per cm at 800 DPI), while AppKit gives screen points - 5635 points made
~394 degrees, barely one turn for 10 s of turning. Fix, Mac only: `Config/Mac/MacInput.ini` appends `+AxisConfig`
entries for Mouse2D (the key IA_Look_Mouse is bound to), MouseX and MouseY with Sensitivity 0.28 (4x; the last entry
per key wins in `UPlayerInput::ConditionalInitAxisProperties`). Also applied to the running editor's InputSettings
(no restart needed; new PIE sessions pick it up). Measured in PIE: `AddYawInput(10)` -> 10 degrees (legacy yaw scale
1), raw MouseX 10 for one tick -> 2.8 degrees (was 0.07 per unit); a 90 s PIE with the 12 soldiers (5 eliminations)
logged 0 errors. Not measured: the user's own feel; Options > mouse sensitivity scales on top (1.0 = 0.28 per point).

Shadows: the red "[VSM] Page Pool overflow" message. Log: "Page Pool overflow (21 page allocations were not served)"
with `r.Shadow.Virtual.MaxPhysicalPages` 512, the engine's value for Low and Medium shadows. `DefaultScalability.ini
[ShadowQuality@0] / [ShadowQuality@1] r.Shadow.Virtual.MaxPhysicalPages=2048` (the engine's High value, 128 MB of page
pool instead of 32 MB). After the restart the variable is 2048 and the 2-minute PIE logged no overflow.
Right-click with AR4 / KA-74U: Lyra's over-the-shoulder ADS only (80 -> 70 deg, barely visible); a sight / optic view
for them was offered and declined - only the KA-Val has the scope.

## 14. Deaths: shot-direction animation through an active ragdoll, no clipping, no twitch (2026-11-28)

User: "is there a death that looks professional", "fix the clipping when they die once and for all", "fix the body
twitching when dead, it is still there".

Found:
- Lyra's flow (`B_Hero_Default`, inherited by `B_Hero_Forest`): on `OnDeathStarted` a **random** one of six Epic mocap
  death montages (`AM_MM_Death_Front_01-03 / Back_01 / Left_01 / Right_01`), then after a random 0.1 - 0.6 s
  `Ragdoll`. Measured on the animations: about 1 s long, no root motion flag, the root slides 1.3 - 2.2 m and the head
  drops from 159 to 74 - 121 cm - a stagger meant to end in a ragdoll. Played without collision, it carried bodies into
  trees, rocks and slopes before the ragdoll took over. Names = side the hit comes from (Front_ staggers backwards,
  Back_ forwards, Left_ to the right, Right_ to the left).
- `PA_ForestSoldier`: the neck (`neck_01`, `neck_02`, 2 L bodies x mass scale 4 between a 26 L chest and a 12 L head,
  soft limits stiffness 1000 / damping 100) never came to rest: `neck_01` 400 - 850 deg/s, `neck_02` / head / clavicles
  200 - 480 deg/s, 2 - 4 s after death (per-body probe in PIE). The old `FreezeCorpse` (sleep at 2.5 s) only hid it.
- Its collision table had 2 overlapping pairs colliding (`pelvis-spine_03` -12 cm, `spine_05-upperarm_l` -5.8 cm) and
  184 separate pairs disabled. Enabling all separate pairs was tried: no corpse rested any more (2 - 7 m/s at 4 s);
  reverted.

Now:
- `UForestOpsDeathComponent` (C++, `DeathComponent` on `B_Hero_Forest`): records the last damage source
  (`ULyraHealthComponent::OnHealthChanged` instigator: Lyra passes the shooter's player state); `StartDeath` picks the
  montage of the side of the killing shot, turns the mannequin into a ragdoll at the first frame (every body collides
  with the world from the start), adds joint-space physical-animation motors toward the animated pose (orientation
  2000 / angular velocity 150, full for 0.6 s, fading out over 0.5 s), and pushes the upper body away from the shooter
  (120 cm/s, pelvis half, legs none - a push on every body threw the legs up). The corpse is at rest when pelvis, head,
  hands and feet stay inside 4 cm for 0.4 s (3 s at most; Lyra removes corpses about 4.2 s after death); then the
  bodies sleep, the MetaHuman meshes lock to LOD 0 and stop ticking (pose frozen), and the blood pool
  (`NS_Blood_Splat_01_Floor_Rot_Once`) is placed on the ground under `spine_03` (it used to appear where the soldier
  stood: removed from `GCNL_Death`).
- `B_Hero_Default`: the random montage and the delay moved into overridable functions `PlayDeathMontage` /
  `GetRagdollDelay` (Lyra's behaviour unchanged for other heroes). `B_Hero_Forest` overrides them (`StartDeath`, 0 s);
  its `Ragdoll` override does nothing and `FreezeCorpse` is gone.
- `PA_ForestSoldier`: neck and clavicle bodies removed; head and upper arms constrained to `spine_05` (frames computed
  from the mannequin's reference pose; hard limits, head 30 / 25 / 35 deg, upper arms 60 / 60 / 40 deg) - the MetaHuman
  gets rotations through FK retargeting, so no stretching. Linear damping 0.4 on every body, angular 2 - 5. Collision:
  no overlapping pair collides; 9 safe separate pairs do (head with hands / forearms, calves and feet with each other,
  the two hands). C++ helpers `GetPhysicsAssetBodyPairs` / `SetPhysicsAssetBodiesCollide` (ForestOpsEditorLibrary).
- Test harness `Tools/characters/ue_death_test.py`: kills enemy bots in front of the player with damage from the
  player's ability system (Lyra's `DamageTarget` cheat makes the target damage itself: no direction), watches from the
  side, takes `Shot` screenshots at fixed times and samples bones per frame.

Measured (PIE, editor not throttled): 26 deaths, every corpse frozen 2.05 - 3.03 s after death - 14 at rest (key
points within 2.9 - 3.9 cm), 12 at the 3 s cap while still sliding slowly on slopes (4.6 - 22.8 cm in 0.4 s); before,
no corpse rested by 4 s (110 - 700 deg/s). Directions: kills from the left / right / back / front logged Left -90,
Right 90, Back 180, Front 0 deg with the matching montages. Side-view captures: stagger at 0.35 s, on the ground at
0.8 s, lying flat afterwards, blood under the corpse; legs no longer thrown up. 0 errors in the 80 s run. Not verified:
the user's eye; falls against trees (collision from the first frame is the guarantee).

Trap: with "Use Less CPU when in Background" the editor runs a few fps while another app is in front, and ragdolls
explode at those time steps (a corpse jumped 110 m). Turn it off for physics tests (`bThrottleCPUWhenNotForeground`),
then back on.

## 15. Tougher, self-healing player; weapons that refill their spare ammo (2026-11-28)

User: "make me tougher, and able to heal", "can the 3 guns regenerate ammo, if not make them".

`UForestOpsRegenComponent` (C++, `RegenComponent` on `B_Hero_Forest`, server side):
- Human player only: max health 200 (Lyra and the bots: 100). It lives on the player state's ability system, so it
  survives respawns and Lyra refills health to it at every spawn. 4 s after the last damage, +25 health per second up
  to the max. Base-value changes on Lyra's health set followed by the health component's `OnMaxHealthChanged` /
  `OnHealthChanged` broadcasts (Lyra only broadcasts on effect executions): the HUD bar, nameplate and damage
  feedback follow; increases never trigger the hurt flash. Not Lyra's `GE_Heal_SetByCaller` (it plays
  `GameplayCue.Character.Heal` at every step), not a mod on the `Healing` meta attribute (first try: measured, health
  stayed at 80 - a base change on Healing never reaches Health).
- Every soldier (bots too, so they do not run dry): each weapon's spare ammo refills to its starting amount (SetStats
  fragment: AR4 60, KA-74U 60, KA-Val 30) over 20 s; magazines still fill by reloading. Lyra's item instance and
  SetStats classes are not exported from LyraGame: their UFUNCTIONs (`GetStatTagStackCount`, `AddStatTagStack`) and
  properties (`ItemDef`, `Fragments`, `InitialItemStats`) are reached through reflection.

Measured in PIE: player 200 / 200, every bot max 100; `DamageSelf 120` -> 80, unchanged for 4 s, then 93, 117, 142,
167, 193, 200 one second apart; spare ammo after removing 50 rounds: AR4 / KA-74U 11 -> 50 (+3 / s), KA-Val 0 -> 20
(+1.5 / s). 80 s with the 12 soldiers: 0 errors, 13 deaths, 13 corpses frozen.

HUD health bar scaled to max health (user: "my health bar still only shows 100, because 100 is full"). Lyra's
`/Game/UI/Hud/W_Healthbar` divided health by a constant 100 for the bar material (`Health_Current` / `Health_Updated`)
and multiplied the normalized health by 100 for the number, so with 200 max the bar stayed full down to 100 health.
Now `Health Changed` divides by `GetMaxHealth` of the health component that broadcast, and `InitializeBarVisuals`
multiplies by a new `HealthMax` variable, set from the health component on possession. When the regen component
raises max health 100 -> 200 at full health (first spawn of a match) it broadcasts "no change" (200 -> 200), as Lyra does
at spawn, instead of 100 -> 200, which the scaled bar would have shown as a heal from half a bar.
Measured (`Tools/tests/ue_healthbar_test.py`, PIE): first spawn bar 1.0 throughout (number 100 for 0.25 s, then 200);
`DamageSelf 100` -> health 100 / 200, bar 0.50, number counts 200 -> 100; regeneration bar = health / 200 on every
frame (0 mismatches in 838 frames); `Docs/screenshots/hud_healthbar_200.png`. 83 s with the 12 soldiers: 0 errors.

## 16. Pause menu and the Options > Controls page (2026-11-29)

User: "Esc shows this menu, it should pause the game; and Options has no controls guide".

- Pause: Lyra's escape menu (`W_LyraGameMenu`, pushed by `ULyraHUDLayout::HandleEscapeAction` onto `UI.Layer.Menu`)
  never paused, since Lyra is built for online play. `ULyraHUDLayout::NativeOnInitialized` now listens to the menu
  layer's `OnDisplayedWidgetChanged`: in an offline match (`NM_Standalone`) the game is paused while any widget is shown
  on that layer (the escape menu, the options screen it opens, the controller-disconnected screen) and resumes when
  the layer is empty. Online matches are unchanged.
- Controls page: Lyra's "Mouse & Keyboard" tab lists the player-mappable bindings, grouped by display category. Lyra's
  basic controls (`IMC_Default`: move, jump, crouch, dash, auto-run, fire, reload) never appeared. ShooterCore's game
  feature action adds `IMC_Default`, but registers it with the Enhanced Input user settings when the local player is
  added, before those settings exist; only the experience-level contexts (`IMC_ShooterGame` from
  `LAS_ShooterGame_SharedInput`, `IMC_ForestOps`) were registered. `UGameFeatureAction_AddInputContextMapping::
  AddInputMappingForPlayer` now also registers each context marked `bRegisterWithSettings` that is not registered yet.
  V (switch shoulder) had no player-mappable settings at all.
  - The tab is now "Controls" (`ULyraGameSettingRegistry::InitializeMouseAndKeyboardSettings`): bindings sorted into
    Movement, Combat, Weapons, Camera and Other, in a fixed row order (unknown categories and rows follow in
    registration order; bindings without a category go to Other).
  - `Tools/input/ue_controls.py`: display names and categories on the 18 input actions and on Lyra's W/A/S/D mapping
    overrides; `IA_SwitchShoulder` got PlayerMappableKeySettings ("Switch Shoulder", Camera); the weapon slots read
    "Weapon 1 - AR4", "Weapon 2 - KA-74U", "Weapon 3 - KA-Val".
- The on-screen "Error querying Sample Rate: 2003332927" in every PIE session (macOS CoreAudio cannot report the output
  device's nominal rate; the mixer runs at 48 kHz anyway) is silenced: `[Core.Log] LogAudioMixerAudioUnit=Error`.

Measured in PIE (12 soldiers, 30 fps cap, final build): Esc -> paused, game time stays 98.06 s and a bot stays at the
same spot for 2 s; options opened from the menu -> still paused; Esc back to the menu -> still paused; Esc again ->
running (game time +2.02 s in 2 s, the bot moving). Controls page: Movement 8 rows, Combat 6, Weapons 5, Camera 1,
Other 2 (`Docs/screenshots/controls_tab_1.png` .. `_3.png`). Session log: 0 errors, no sample-rate warning.
Not tested: clicking OPTIONS with the mouse (the test editor sat behind other windows, so the settings screen was
pushed the way that button does it), the Gamepad page. Known, Lyra's: key buttons cut long key names
("LEFT MOUSE BUTTON" shows as ".EFT MOUSE BU").

## 17. Late-match bots piled up at one point -> they roam the map's areas (2026-11-29)

User: "why do the enemies end up stuck at one point later in the match". Cause: all three lanes (C road, NE and SW
trails) run from the blue spawn (-100, -95) to the red spawn (100, 95), and `UForestBotSquadComponent::GetNextLaneGoal`
returned the lane's last waypoint once a bot was near it - the bot reached the enemy spawn and stayed there (+-3 m
jitter) until it saw someone. No navigation errors in the user's 9-minute session log.

Fix (user's pick, "go to the areas"): the lane push is unchanged; once a bot comes within `LaneEndRadius` (45 m) of its
lane's end it roams until it dies (the next life starts on the lane again): it walks to one of 14 roam areas, then
another. Areas (`Tools/terrain/ue_place_lanes.place_roam`, TargetPoints tagged `ForestRoam`, folder Gameplay/Roam): the
cabins, sawmill, NE outpost, SW trenches, four bridges, the middle of three link trails and three lane thirds, nothing
within 45 m of a spawn, points closer than 20 m merged. Weighted pick: base 1, +3 near (40 m) an enemy a teammate's bot
saw in the last 30 s (its AI focus), x nearness (half at 150 m), / (1 + teammates already heading there); the area the
bot just left and areas within 30 m are skipped; the target is jittered +-7 m and projected onto the navmesh; a target
not reached within 90 s is given up.

Measured (`Tools/tests/ue_bot_spread_test.py`: PIE 6v6, time x3, 540 game s, positions every 5 s, rendering off) - per
game minute, bots standing within 45 m of the enemy spawn / biggest group of one team's bots within 15 m:

| minute | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| before | 1 / 2 | 4 / 2 | 6 / 4 | 8 / 4 | 9 / 4 | 11 / 6 | 11 / 6 | 11 / 6 |
| after | 1 / 2 | 2 / 2 | 1 / 2 | 0 / 3 | 0 / 2 | 0 / 2 | 1 / 2 | 1 / 2 |

Log of the after run: 0 errors. The CharacterMovement "Max iterations hit" warnings come from the x3 time dilation of
the test, not from play at normal speed. Not measured: how the roaming feels in play at normal speed.

## 18. No blood: the Vefects blood pack is out of the game (2026-11-29)

User: "remove the blood", then "delete the whole blood pack from the game". The blood came from the Vefects "Free Blood
VFX" pack (section 12, fifth round) in two places; nothing else referenced the pack (asset strings of every package
under 4 MB outside it, code, config and tools searched):

| Where | What it did | Now |
|---|---|---|
| `/Game/GameplayCueNotifies/GCNL_Character_DamageTaken`, `OnBurst` | Camera-channel trace 55 cm behind the hit soldier + `SpawnDecalAtLocation` of `M_ForestBloodDecal` (Vefects splat textures), fading out at 30-40 s | the branch and the shot-direction node only it used are deleted (BlueprintDslToolset edit, done in the user's editor with PIE off and nothing unsaved); broadcast, hit montage, hit lens effect, hit-marker and pain sounds kept; compiles (`BS_UpToDate`) |
| `UForestOpsDeathComponent` | `BloodPool` (Vefects `NS_Blood_Splat_01_Floor_Rot_Once`) spawned under `spine_03` when the corpse froze | `BloodPool`, `BloodPoolBone`, `SpawnBloodPool` and the Niagara includes removed; ForestOpsRuntime rebuilt |

Files: `Content/Vefects` (only the pack: 191 files, 97 MB) and `Content/ForestOpsShared/Effects` (only
`M_ForestBloodDecal`) were moved, with every editor closed, to the macOS Trash as "LyraForest Vefects blood pack
2026-11-29" and "LyraForest ForestOpsShared Effects 2026-11-29". To undo: move them back with the editor closed (or
re-install the free Fab listing) and restore the code from this section's diff. `Tools/fx/ue_blood_decal.py` is kept
as a record only.

Kept on purpose: the red hit vignette (`UForestOpsDamageFeedbackComponent`, its own texture `T_ForestDamageVignette`,
not from the pack).

Checked after an editor restart: the asset registry has 0 assets under `/Game/Vefects` and
`/Game/ForestOpsShared/Effects`, and 0 referencers of the removed packages. 60 s PIE 6v6 at normal speed (rendering
off): 4 deaths, 3 corpses frozen, the log has 0 errors, 0 warnings, no missing-package or Blueprint runtime lines.
Not judged by eye: how hits look without the splat.

## 19. Anisotropic filtering 2x vs 8x at Medium - measured (2026-11-29)

User (playing at Medium): "distant detail is only clear up close" -> "does 8x cost fps?". Measured in the user's editor
(PIE 6v6, Medium: 71 % resolution, `r.Streaming.MipBias` 1; viewport 2027 x 1090; the player at the spawn looking down
the gravel road), `r.MaxAnisotropy` switched with `setcvar ... -setby=Temp -tag=AFTest` (removed afterwards with
`unsetcvartag`, so the preset value and priority come back: `LastSetBy: Scalability`), eight 4 s phases in the order
2-8-8-2-2-8-8-2, first 0.6 s of each phase skipped, ~105 frames per phase:

| r.MaxAnisotropy | GPU ms (median, mean of phases) | frame ms | per-phase GPU medians |
|---|---|---|---|
| 2 (Medium) | 29.18 | 30.23 | 29.29, 29.22, 29.25, 28.95 |
| 8 | 29.11 | 30.23 | 29.12, 29.24, 28.93, 29.15 |

No cost - and no visible change: captures at 2x and 8x of the same view have the same gradient energy in every band
(road crop 14.41 vs 14.51; two 2x captures differ as much). Cause: all 32 textures of the landscape material
(`M_ForestLandscape` / `MI_ForestLandscape`, 8 Megascans surfaces x B/H/N/ORM, 4K, not virtual textures) have
`Filter = TF_Trilinear`, which bypasses anisotropic filtering at every preset (Epic's 8x never reached the ground
either). The engine does refresh sampler states when `r.MaxAnisotropy` changes at run time (`RefreshSamplerStatesCallback`),
so the test itself was valid. Not set by any tool here (it came with the surfaces). Proposed: `Filter = TF_Default`
(World group = anisotropic) on those 32 textures, then measure 2x vs 8x again on the ground.

## 20. Public repository (2026-11-30)

User: "set up git, then create a public repository on GitHub". `.gitignore` is an allow-list: it ignores everything, then
lists the files made for this game, so a new file or folder stays on this computer until it is added there. Published:
the ForestOps C++, tags and descriptor, the four LyraGame files marked "not part of Epic's Lyra sample", the scripts in
`Tools`, this log, three screenshots, the README and the macOS launcher. **It is not a backup of the game.**

| Kept out | Why |
|---|---|
| Lyra: its source (including the files with `LyraForest` edits), config, content, `LyraForest.uproject`, `Build`, `Platforms` | Epic's work. The Unreal Engine EULA lets licensees share "Examples", meaning the Samples and Templates folders of the engine install; this copy of Lyra came from Fab. Only the version of 2023-05-11 could be read (a PDF on Epic's CDN; the current page refuses automated readers) |
| Fab, Megascans and MetaHuman packs | Fab's licence summary allows sharing through a private repository with collaborators and forbids free standalone redistribution; the full Fab EULA and the MetaHuman terms were not read |
| Every `.uasset` and `.umap` (`Content` is 34 GB) | many contain or derive from the above; GitHub also refuses files over 100 MB |
| `Tools/fab`; generated `out*` folders; `Tools/audio/wading` and `Docs/audio_tests`; `Docs/lyra59_compat.patch` | uses the Epic login and holds layouts captured from a pack; generated, with one dump of a pack's material; sounds made from pack recordings; lines of Epic's source |
| The other screenshots | size, and some show the blood removed in section 18 |

Before the first push: 19 of the 872 long code lines (2.2 %) also occur in Lyra's source, all boilerplate such as
`PrimaryComponentTick.bCanEverTick = true;`. The only personal path in the published files (`Tools/ui/ue_minimap.py`) is
now relative to the script. The three screenshots show only bot names and carry no metadata. Commits use the GitHub
account name and GitHub's no-reply e-mail address.

After the first push, a clone made without signing in had the same 90 files as the local commit (7 MB of git data), a
search of every file and git object found no private e-mail address, and the three README images loaded on GitHub.

## 21. Bots choose a gun for the distance (2026-11-30)

User: "do bots know how to switch guns, and how to reload?", then "yes, do it" to switching by distance.

**Before** (read from the behaviour tree, abilities and code, then measured in a 4 min match): bots reload, 62 times.
`GA_Weapon_AutoReload` starts 0.66-0.9 s after the last shot of an empty magazine, and `BTS_ReloadWeapon` reloads when no
enemy is in sight. They never change guns: 0 changes, AR4 all match. Lyra's `BTS_Shoot` only changes when the gun in hand
has no ammo at all, and spare ammo refills (section 15): the lowest magazine + spare was 57. Without the refill a
simulated bot runs dry after 26-30 s of firing.

**Now** (`ALyraForestBotController`, C++ only, no asset changed; every 0.25 s):
- With an enemy in focus: KA-74U under 15 m, AR4 from 15 m, KA-Val from 50 m. Each life multiplies these distances by its
  own factor from 0.8 to 1.2, and the gun in hand keeps its range 3 m longer on both sides. The new gun's magazine must
  be loaded. At least 3 s between changes and never during a reload, except to take the KA-74U.
- After 4 s without an enemy: reload the empty guns, then carry the AR4.
- Guns change through the same gameplay event as the player's 1 / 2 / 3 keys (`GA_QuickbarSlots`).
- KA-74U: each shot has a 50 % chance of another one 0.1 s later, so bursts average 2 shots. `BTS_Shoot` fires every gun
  at the same pace (every 0-0.4 s), so its 857 rpm meant nothing, and Lyra starts a gun just taken out at medium spread.

**Where the values come from.** The bots' sight ends at 50 m (60 m to lose a target), and all three guns do half damage
beyond 28 m. 57 % of the fighting is at 45-50 m, 90 % beyond 30 m and 3 % under 15 m. A far limit of 30 m would have
made the KA-Val the main gun; 50 m +- 20 % gives it to some of the bots. No accuracy penalty for the KA-Val: bots do not
aim down sights, and it does no more damage than the AR4 in their hands.

Bot weapon test (`Tools/tests/ue_bot_weapon_test.py`; PIE, 11 bots, rendering off, 2x speed; +- = sampling error from
the number of hits or kills). "After" is six matches: four with 20 m and a 35 % chance of another shot, two (8 min) with
the final values. The KA-Val's settings were the same in all six.

| | Before (4 min) | After (28 min) |
|---|---|---|
| Gun changes | 0 | 299 (about 1 per bot and minute), all at an allowed distance except 5 right after a respawn (fixed, below) |
| Share of the fighting: AR4 / KA-74U / KA-Val | 100 / 0 / 0 % | 81 / 3 / 17 % |
| Damage per second beyond 40 m: AR4 / KA-Val | 11.0 +- 0.6 / - | 9.8 +- 0.2 / 8.4 +- 0.8 |
| Kills by bots per minute | 11.8 +- 1.7 | 10.5 +- 0.6 |
| Hit rate, all guns | 24.6 +- 1.0 % | 22.1 +- 0.4 % |
| Hit rate: AR4 / KA-74U / KA-Val (beyond 40 m) | 24.6 +- 1.0 % / - / - | 22.6 +- 0.4 % / 31.1 +- 2.2 % / 11.5 +- 1.1 % |

The aiming code and all its settings are unchanged (compared line by line). More shots miss than before mainly because
the KA-Val hits half as often as the AR4; each hit does about four times the damage.

Natural fights under 15 m are too rare to compare guns, so three 5 min matches had the bots' sight cut to 14 m (in
memory):

| Damage per second | 0-15 m, all guns | KA-74U, 0-15 m | 0-25 m, all guns |
|---|---|---|---|
| AR4 only | 31.4 +- 2.5 | - | 31.7 +- 2.1 |
| Own choice, 60 % | 36.3 +- 2.3 | 38.0 +- 2.6 | 37.6 +- 2.1 |
| Own choice, 50 % (final) | 34.7 +- 2.5 | 37.2 +- 3.0 | 30.8 +- 1.9 |

In the final match at 14 m sight, the KA-74U had 85 % of the fighting under 10 m. With a 35 % chance (four normal
matches, 48 s of KA-74U fighting under 15 m) it did 25.9 +- 2.9, so 35 % was too weak. A first model had predicted parity
at 35 % because it left out the starting spread. The six matches that tried it (four normal, two at 14 m sight) each
emptied one bot's KA-74U and another's KA-Val: every bot took its gun out, reloaded it and had the AR4 back in hand 4 to
5.5 s later. Both guns sit correctly in a bot's hands (checked by eye on base colour captures).

**Found on the way and fixed:** a bot that had just respawned sometimes took out the KA-Val for an enemy 75-270 m away
(5 times in a 6 min match, none in a 4 min one). The perception component belongs to the controller and outlives the
soldier, so an enemy the last soldier saw could still be the target for up to 2 s. Every new life now starts with
`ForgetAll()`: 113 respawns checked, none still knew an enemy from the last life (the same reading does find enemies
during fights).

**KA-Val fire rate (found here, fixed in section 22):** it fired about every 0.53 s instead of every 1 s. That also cost
the bots accuracy, because the spread had no time to recover: a model (open view, 45 m) put the spread at the moment of
firing at 3.9 degrees, and at 2.1 with one shot per second, with a hit rate of 15 % and 24 %.

Final build: a 2 min match passed all 11 checks that had enough data; the 12th (the KA-74U under 10 m) was covered by the
matches at 14 m sight. No match after the change has an error in its log. The first one had one stalled frame of about
0.9 s, several seconds away from any gun change. The test then started recording frames over 0.15 s, and none of the
eight matches measured since has one. The log line "Sequence evaluator does not have an anim sequence to play" came up
twice in about 540 gun changes, both times in matches with gun changes. It also came up once on 2026-11-29, before this
change.
A link with gun changes is possible; the cause was not looked into.

Traps: an editor in the background runs at about 3 fps ("Use Less CPU when in Background"), which makes bots shoot and
think at the wrong pace. The first match was thrown away; the test now turns this off in memory and calls a run with too
few samples invalid. Changing a property on a Blueprint's class default in memory does not reach the actors it
spawns: only the properties that differed from the C++ defaults when the Blueprint was loaded are copied (the sight
radius is in a component template, which does work). MetaHuman bodies only update their pose while they are rendered,
so an offscreen capture shows old poses unless the first capture is followed by a few frames before the second.

## 22. Giant muzzle flashes after a quick gun switch; KA-Val at one shot per second (2026-11-30)

User, with three screenshots of flashes several metres long: "when I switch guns fast and then shoot early, the VFX
breaks like this". Also a yes to the KA-Val firing exactly once per second.

**Flash: cause.** Lyra hides a gun that has just been taken out. For the first 0.43 s of `AM_MM_Rifle_Equip` (used by all
three guns), the curve `ScaleDownWeaponR` makes a Modify Bone node in `ABP_ItemAnimLayersBase` scale `weapon_r`, and the
gun on it, to 5 %. Firing is allowed meanwhile. The fire montage is in the same montage group, so it cuts the equip
montage short: in one capture the gun was full size again 0.03 s after the shot, 0.18 s after the switch. Our one-shot
flash (third play-test, "New muzzle flash not showing") was attached with `KeepWorldPosition`, which stores its size
and direction relative to the gun at that moment: a relative scale of 1 / 0.05 = 20, and a direction that turned with
the gun. Bots can do the same since they change guns in fights (section 21).

**Flash: fix** (`B_Weapon.Fire`, a Lyra asset). After the spawn, the flash still follows the muzzle but gets its own
rotation and scale (`SetAbsolute`): the shooter's `GetBaseAimRotation` and a world scale of 1. It used to point from the
muzzle to the impact. While the gun is hidden, its muzzle is in the drawing hand, so for a hit about 1.5 m away that
line was 29-44 degrees off the aim. If the flash cannot be spawned, `Fire` carries on with the tracer, shell and
impacts.

`Tools/tests/ue_muzzle_flash_test.py`: the player switches to a gun, fires one short press and the test looks at each
flash on every frame. Rendering must be on: the bones only follow the animation while the soldier is rendered.

| Fired after the switch | Gun size when firing | Before (KA-74U, KA-Val): size, off the aim | After (all three guns) |
|---|---|---|---|
| 0.1 s | 5 % | 20 times, 50-52 degrees | 1.0, 0 degrees |
| 0.3 s | 5 % | 20 times, 83-92 degrees | 1.0, 0 degrees |
| 1 s | 100 % | 1.0, 9-26 degrees (turned with the recoil) | 1.0, 0 degrees |

After the fix, all 18 cases (three guns, six delays from 0.05 to 1 s) passed in three matches, one of them after an
editor restart, with the flash 0.0 cm from the muzzle. One run in between failed four KA-Val cases for lack of ammo;
the test now fills the magazine first. Four bots that were made to switch and fire early: size 1.0 and 0 degrees, one
of them with its gun at 5 %. Captures of an early KA-Val and KA-74U shot show a small flash at the muzzle
(`Docs/screenshots/muzzle_flash_fixed_*.png`, not published). The KA-Val's flash is blue because
`FXS_NS_MuzzleFlash_05` is.

In two early runs the view turned during some shots (141 degrees in the one case where it was recorded). It did not
in the 54 cases recorded since, where the game received no mouse movement either. The cause was not found; the flash
kept the direction of its shot.

**KA-Val: cause and fix** (`GA_Weapon_Fire`, a Lyra asset). The fire montage's `OnCompleted`, `OnInterrupted` and
`OnCancelled` ended the ability as well as the `FireDelayTimeSecs` timer, so the ability never lasted longer than the
0.533 s montage. Those three links are gone and only the timer ends it. Only the KA-Val has a longer delay than that.

`Tools/tests/ue_fire_rate_test.py` (the player holds the trigger, 60 fps):

| Gun | Before | After |
|---|---|---|
| KA-Val (1 s) | 0.533 s, 112 rpm | 1.017 s, 59 rpm |
| AR4 (0.1 s) | 0.117 s, 513 rpm | 0.117 s, 514 rpm |
| KA-74U (0.07 s) | 0.100 s, 600 rpm | 0.100 s, 600 rpm |

| Bots (section 21's test; +- = sampling error) | Before (six matches, 28 min) | One shot per second (three matches, 16 min) |
|---|---|---|
| KA-Val hit rate beyond 40 m | 11.5 +- 1.1 % | 16.7 +- 1.6 % |
| KA-Val damage per second beyond 40 m | 8.4 +- 0.8 (AR4: 9.8 +- 0.2) | 7.9 +- 0.8 (AR4: 9.8 +- 0.3) |
| Kills by bots per minute | 10.5 +- 0.6 | 9.8 +- 0.8 |
| Hit rate, all guns | 22.1 +- 0.4 % | 13.2 % (odd match, see below), 24.9 % and 21.4 % |
| Share of the fighting: AR4 / KA-74U / KA-Val | 81 / 3 / 17 % | 72 / 1 / 26 % |

The second and third match passed all checks with enough data. The first failed one: a bot switched to a KA-Val that
showed 0 rounds at the next sample. The test now looks at the magazine just before the switch. That value was not saved
in the first match, so a last round fired between two samples is likely there, not proven.

**Found here, fixed in section 23 after the user's yes (it makes the bots stronger): two bugs in how bots take cover.**
Both were older than this section: `BT_Forest_Bot` and `UBTService_ForestCombatState` were last changed on 2026-11-27.

1. Bots fire blind in the tree's cover branch. Its `BTS_SetFocus` has `SetFocus = false` and its target key is still
   `SelfActor`. It clears the focus when the branch starts, while `BTS_Shoot` keeps firing wherever the bot is facing.
2. The cooldown for taking cover does not work. `UBTService_ForestCombatState` should ask for 3.5 s of cover at most
   every 7 s. It sits on the composite below the root, and a tree that loops removes its services and starts them again
   (`UBehaviorTreeComponent::OnTreeFinished`). Our `OnBecomeRelevant` then clears the cooldown. Bots do not regenerate,
   so a bot below 40 % health asks for cover again after every loop and stays in the branch while it sees an enemy.

| Third match (6 min, 68 lives) | Design | Measured |
|---|---|---|
| Below 40 % health: time with `NeedsCover` set | at most 62 % for these lives (288 s) | 87 % (403 of 465 s) |
| Longest `NeedsCover` in one go | 3.5 s | 29 s; above 4.5 s in 23 lives |
| Shots without an enemy in focus | - | 24.3 % (592 of 2433), 371 of them by bots below 40 % health |

The design allows the first 3.5 s of every 7 s. That is 50 % over a long time, but many bots die soon after they fall
below 40 %, and the whole rest of such a life can be cover. A first version of this table compared with 50 %, which was
wrong. The second match had 20.7 % shots without an enemy in focus (305 of 1475). In both together, 831 of the 897 were
fired with `NeedsCover` set.

The odd first match is very likely the same two bugs. Its bots fired 8.0 AR4 shots for every second they held the AR4
with an enemy in focus. All the other matches had 3.9-5.0, so about 1100-1500 shots were extra, and they hit almost
nothing. Gaps of 0.5-0.6 s between two shots, the pace of the cover branch, came up 233 times a minute (46-100 in the
other matches where gaps were recorded), from early in the match to its end. Shorter gaps were not more common than
usual. Two wounded enemies that see each other could both stay in that branch without aiming, but this was not
reproduced, and the numbers per life were only added to the test after that match. This section's changes do not
explain it: `BTDecorator_AllowedToFire` only checks a developer setting and `BTS_Shoot` only the ammo, so neither
depends on how long the fire ability lasts. The flash change is visual only.

No match after the changes has an error in its log, the third one included. Copies of both assets from before the
change are in `Saved/Backup/2026-11-30_muzzle_flash_fire_rate`.

Traps: `BlueprintDslToolset.Edit` rebuilds every node of the event it edits, so compare the result with a duplicate made
before the edit. A multi-exec call such as `IsValid` leaves an exec output unconnected unless its section is written
(`(:`Is Not Valid` _)`): here, a flash that could not be spawned would have skipped the tracer, shell and impacts.

## 23. Bots aim while they run to cover, and the cover cooldown works (2026-11-30)

The user said yes to fixing both cover bugs from section 22.

**Test first.** `Tools/tests/ue_bot_weapon_test.py` now also checks that bots take cover, that fewer than 5 % of the
shots are fired without an enemy in focus, that no cover request lasts longer than 3.5 s, and that two requests of one
life start at least 7 s apart (both with 0.5 s of slack for the service's ticks and the samples). On the unfixed game,
the last three failed and everything else with enough data passed.

**Fix 1: aim** (`BT_Forest_Bot`, the cover branch). Four values now match the fight branch: `BTS_SetFocus_C_2` has
`SetFocus = true` and the key `TargetEnemy`, and `BTS_Shoot_C_1` has the keys `TargetEnemy` and `OutOfAmmo` (the three
keys were `SelfActor`). Text exports of the whole tree from before and after (`AssetExportTask` with
`ObjectExporterT3D`) differ in these four values only.

**Fix 2: cooldown** (`UBTService_ForestCombatState`). Its memory is now set up in `InitializeMemory`, as in the engine's
own `UBTDecorator_Cooldown`, and no longer in `OnBecomeRelevant`, which runs again after every loop of the tree. A
respawn still starts fresh: the controller stops the tree when its bot dies, `StopTree` deletes that memory, and the
tree starts again with the next soldier. The service's own check for a respawn now clears the cooldown too.

| 6 min matches | Not fixed | Fix 1 only | Both fixes (two matches) |
|---|---|---|---|
| Shots without an enemy in focus | 27.0 % (657 of 2433) | 1.8 % (32 of 1785) | 1.8 % and 1.0 % |
| Longest cover request | 15.3 s; above 4 s in 26 of 76 lives | 17.0 s; 27 of 85 lives | 3.7 and 3.6 s; none above 4 s |
| Shortest time between two requests of one life | 1.3 s; under 6.5 s for 27 of 73 | 1.7 s; 28 of 74 | 6.9 and 7.0 s; none under 6.5 s |
| Below 40 % health: time with `NeedsCover` (most the design allows for those lives) | 96 % (64 %) | 93 % (64 %) | 54 % and 55 % (62 %) |

Both matches with both fixes passed every check with enough data.

| Bots against bots (+- = sampling error), KA-Val at one shot per second | Not fixed (three matches, 16 min) | Both fixes (two matches, 12 min) |
|---|---|---|
| Kills by bots per minute | 10.8 +- 0.8 | 12.9 +- 1.0 (+2.1 +- 1.3) |
| Hits per minute | 93 +- 2 | 103 +- 3 (+9.9 +- 3.8) |
| Damage per minute | 1159 | 1345 |
| Shots per minute | 396 | 305 |
| Hit rate, all shots | 23.4 +- 0.5 % | 33.7 +- 0.8 % |
| Hits per shot with an enemy in focus | 31.0 +- 0.7 % | 34.2 +- 0.8 % |

"Not fixed" leaves out section 22's odd match. No aim setting changed. The aimed shots probably hit more often because
bots keep following their target and need not find it again after cover. The one match with fix 1 alone had 12.8 +- 1.5
kills a minute, so the extra kills seem to come from fix 1. How much harder the bots are for a player was not measured:
the player stands idle in these matches and only rarely meets a bot (798 damage in the three matches without the fixes,
189 in the two with both).

Aim in cover mode, sampled for 24 real seconds at x3 speed: bots that saw an enemy had one in focus in 316 of 321
samples. Their view was 0.5 degrees off it (median; 1.5 degrees at the 90th percentile), and within 7 degrees in 99 % of
the samples. In 70 % of the 57 samples on the move, they ran more than 45 degrees away from where they looked: sideways
or backwards, still aiming.

`Tools/tests/ue_bot_spread_test.py` with both fixes (9 min at x3 speed; it does not turn off the editor's background
throttle itself, so that was done by hand): at most one bot near the enemy spawn. The biggest group of one team had 2-3
bots, apart from two samples with 5 (at 6 s and 511 s). Both are match starts with everyone at their own spawn: at about
500 s a team had reached 50 eliminations and a new match began.

None of the five matches has an error in its log. The warning "corrupted RegisteredOwner" also came up before these
fixes. 1-2 % of the shots (17-29 per match) are still fired without an enemy in focus, nearly all outside cover. Their
cause was not looked into. A copy of the tree from before is in `Saved/Backup/2026-11-30_bot_cover`.
