#!/bin/sh
# Waits until the LyraForest editor log has a line matching <grep -E pattern> appearing after this script starts
# (or the editor dies / times out).   sh wait_log.sh <timeout seconds> '<pattern>'
L="$HOME/Library/Logs/Unreal Engine/LyraForestEditor/LyraForest.log"
T="$1"; P="$2"
base=$(wc -l < "$L")
start=$(date +%s)
while :; do
  if tail -n +"$((base + 1))" "$L" | grep -qE "$P"; then
    echo "matched after $(( $(date +%s) - start )) s:"; tail -n +"$((base + 1))" "$L" | grep -E "$P" | tail -2 | cut -c1-200; exit 0
  fi
  if ! pgrep -f "MacOS/UnrealEditor .*LyraForest.uproject" >/dev/null; then echo "EDITOR DOWN"; exit 2; fi
  [ $(( $(date +%s) - start )) -ge "$T" ] && { echo "timeout"; tail -3 "$L" | cut -c1-200; exit 1; }
  sleep 4
done
