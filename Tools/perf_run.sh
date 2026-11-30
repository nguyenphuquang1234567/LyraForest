#!/bin/sh
# One measured -game run of Hollow Pines (6v6 with bots) for a scalability preset, rendered off screen (no window).
# Lyra re-applies the saved user quality a few frames in, so the preset is written to the GameUserSettings.ini the
# -game process reads (all groups = preset, sg.ResolutionQuality = 50/71/77/100 % for Low..Epic as in Config/DefaultScalability.ini).
#   sh Tools/perf_run.sh <preset 0-3> <frames> [ResX ResY] [extra args]      (WINDOWED=1: real window, not off screen)
# Writes Saved/Profiling/CSV/*.csv (CSV profiler, exits when the capture ends) and Saved/PerfRuns/run_<preset>.log.
P="$1"; N="${2:-2400}"; RX="${3:-1920}"; RY="${4:-1080}"; shift 4 2>/dev/null; EXTRA="$*"
UP="$(cd "$(dirname "$0")/.." && pwd)/LyraForest.uproject"
E="/Users/Shared/Epic Games/UE_5.9/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor"
LOGDIR="$(dirname "$UP")/Saved/PerfRuns"; mkdir -p "$LOGDIR"
GUS="$HOME/Library/Application Support/Epic/UnrealEngine/5.9/Saved/Config/MacEditor/GameUserSettings.ini"
python3 - "$GUS" "$P" <<'PY'
import re, sys
path, p = sys.argv[1], int(sys.argv[2])
res = {0: 50, 1: 71, 2: 77, 3: 100}[p]   # = PerfIndexValues_ResolutionQuality, Config/DefaultScalability.ini
s = open(path).read()
groups = ['ViewDistance', 'AntiAliasing', 'Shadow', 'GlobalIllumination', 'Reflection', 'PostProcess', 'Texture', 'Effects', 'Foliage', 'Shading', 'Landscape']
block = '[ScalabilityGroups]\nsg.ResolutionQuality=%d\n' % res + ''.join('sg.%sQuality=%d\n' % (g, p) for g in groups)
s = re.sub(r'\[ScalabilityGroups\]\n(?:sg\.[^\n]*\n)*', block, s)
open(path, 'w').write(s)
PY
OFFSCREEN="-RenderOffScreen"; [ -n "$WINDOWED" ] && OFFSCREEN=""
"$E" "$UP" /ForestOps/Maps/L_HollowPines -game $OFFSCREEN -ResX=$RX -ResY=$RY -windowed -nosplash -unattended \
  -csvCaptureFrames=$N -ExitAfterCsvProfiling -csvMetadata="preset=$P,res=${RX}x${RY}" \
  -ExecCmds="r.GPUCsvStatsEnabled 1" -abslog="$LOGDIR/run_$P.log" $EXTRA
echo "exit $?"
