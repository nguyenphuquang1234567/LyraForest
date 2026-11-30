# LyraForest

A third-person shooter in a realistic forest: 6v6 team deathmatch, you and 11 bots. It is built on Epic's
**Lyra Starter Game** in **Unreal Engine 5.9**, and developed and measured on a MacBook Pro (M4 Pro).

![A soldier on a forest road, sun through the trees](Docs/screenshots/shade_fill_pie.png)

| Minimap and understory | Marksman rifle scope |
|---|---|
| ![The player in the ferns, with the minimap in the top-left corner](Docs/screenshots/minimap_pie.png) | ![View through the rifle scope](Docs/screenshots/sniper_scope_pie.png) |

> **This repository holds code, not a playable game.** You cannot build or run LyraForest from a clone: Lyra and the
> asset packs belong to Epic Games and other creators and are not republished here. See
> [What is not here](#what-is-not-here).

## The game

- **Map:** Hollow Pines, a 250 x 250 m playable square on a 504 m landscape, with 7,895 trees, 14,696 understory
  plants, 582 rocks and logs, a stream, cabins, a sawmill, a military outpost and trenches. Three main routes connect
  the bases. Python scripts generate the terrain and place everything.
- **Rules:** the first team to 50 eliminations wins. If neither team gets there in 15 minutes, the one with more
  eliminations wins, and a tie is a draw.
- **Weapons:** AR4 assault rifle, KA-74U submachine gun, KA-Val marksman rifle with a scope, and grenades. Spare ammo
  refills over time.
- **Player:** 200 health that regenerates 4 seconds after the last hit. Bots have 100 and do not regenerate.
- **Bots:** they push along the three routes, then roam between areas of the map. They shoot back on their way to cover,
  lose sight of you in the undergrowth, aim more like people do and pick a gun to suit the distance.
- **Soldiers:** all 12 use one MetaHuman, with team-coloured armbands, animated through Unreal's IK Retargeter. The
  death animation matches the direction of the shot and is played through an active ragdoll.
- **HUD:** minimap, hit feedback, health bar, pause menu and a page listing every key.

### Controls

| Action | Key | Action | Key |
|---|---|---|---|
| Move | W A S D | Reload | R |
| Jump | Space | Melee | C or E |
| Crouch | Left Ctrl | Throw grenade | Q |
| Dash | Left Shift | Weapons | 1, 2, 3 or mouse wheel |
| Auto-run | = | Switch shoulder | V |
| Fire | Left mouse button | Scoreboard | Tab |
| Aim | Right mouse button | Emote | B |

### Performance

Median frame rate at 1080p output on a MacBook Pro 14" (M4 Pro, 16-core GPU, 24 GB), with all 12 soldiers fighting.
These are uncooked `-game` runs, not a packaged build. The method is in section 10 of the
[development log](Docs/DEV_LOG.md).

| Preset | Internal resolution | Median FPS |
|---|---|---|
| Low | 50 % | 76 |
| Medium | 71 % | 39 |
| High | 77 % | 31 |
| Epic | 100 % | 15 |

## What is in this repository

| Path | Contents |
|---|---|
| `Plugins/GameFeatures/ForestOps/` | C++ source, gameplay tags and descriptor of the ForestOps game feature: spawn selection, bot behaviour, deaths, health and ammo regeneration, rifle scope, hit feedback, soldier animation and input |
| `Source/LyraGame/Player/LyraForestBotController.*` | Bot controller: movement between trees, human-like aim and choice of gun |
| `Source/LyraGame/AbilitySystem/Abilities/LyraGameplayAbility_SwitchShoulder.*` | Ability that switches the camera to the other shoulder |
| `Tools/` | Python and shell scripts for the terrain, forest, buildings, weapons, soldiers, audio, HUD, tests and performance runs. Files named `ue_*.py` run inside the Unreal editor |
| `Docs/DEV_LOG.md` | What was built and why, what was measured, and what is still open |
| `Play LyraForest.command` | Starts the game on macOS. It needs the complete project |

## What is not here

- **Lyra:** Epic's source, config files and content, including the small edits LyraForest makes to Lyra's own files.
  The development log describes those edits. The C++ in this repository depends on them, so it does not compile
  against an unmodified Lyra.
- **Asset packs:** the Megascans, tree, cabin, weapon, MetaHuman, sound and effects packs from Fab. The development log
  names them.
- **The game's own Unreal assets:** every `.uasset` and `.umap`, including the map. Many are made from, or on top of,
  the content above.
- **Local files:** scripts and data for downloading packs, generated output, and sounds mixed from pack recordings.

## Licence

No licence has been chosen for this code, so all rights are reserved.

Lyra and Unreal Engine belong to Epic Games. Unreal® is a trademark or registered trademark of Epic Games, Inc. in the
United States of America and elsewhere. This project is not made or endorsed by Epic Games. The asset packs belong to
their creators.
