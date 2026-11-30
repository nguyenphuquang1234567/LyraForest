#!/bin/sh
# Double-click in Finder to play LyraForest (6v6 forest team deathmatch vs bots) without the editor.
# Close the Unreal editor first (both together need more than 24 GB). Quality: Esc -> Settings in game.
cd "$(dirname "$0")"
pgrep -f "MacOS/UnrealEditor .*LyraForest.uproject" >/dev/null && { echo "LyraForest is already open in Unreal - close it first."; exit 1; }
exec "/Users/Shared/Epic Games/UE_5.9/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor" \
  "$PWD/LyraForest.uproject" /ForestOps/Maps/L_HollowPines -game -windowed -ResX=1920 -ResY=1080 -nosplash
