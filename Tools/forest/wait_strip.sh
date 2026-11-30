#!/bin/sh
# Waits for ue_strip_lods progress: exits when DONE, the editor dies, or no new mesh finishes for STALL seconds.
LOG="$1"; T="${2:-570}"; STALL="${3:-240}"
start=$(date +%s); last=$(wc -l < "$LOG"); lastt=$start
while :; do
  n=$(wc -l < "$LOG")
  [ "$n" != "$last" ] && { last=$n; lastt=$(date +%s); }
  grep -q DONE "$LOG" && { echo "DONE ($((n-2)) meshes)"; exit 0; }
  pgrep -f "MacOS/UnrealEditor .*LyraForest.uproject" >/dev/null || { echo "EDITOR GONE at line $n"; exit 2; }
  now=$(date +%s)
  [ $((now - lastt)) -ge "$STALL" ] && { echo "STALL: no progress for $STALL s at line $n"; exit 3; }
  [ $((now - start)) -ge "$T" ] && { echo "still running: $((n-1)) meshes done"; exit 1; }
  sleep 5
done
