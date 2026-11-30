#!/bin/sh
# Guards the user's 24 GB Mac: logs the LyraForest editor's memory footprint (Activity Monitor's "Memory", which the
# macOS out-of-memory dialog uses) every few seconds and quits the editor if it passes LIMIT_GB (SIGTERM, then SIGKILL).
#   sh mem_watchdog.sh [LIMIT_GB=14] [LOG=/tmp/ue_mem.log]
LIMIT_GB="${1:-14}"; LOG="${2:-$HOME/Library/Logs/Unreal Engine/${PROJ:-LyraForest}Editor/mem_watchdog.log}"
to_mb() { awk '{v=$1; u=substr(v,length(v)); n=substr(v,1,length(v)-1); if(u=="G") print n*1024; else if(u=="M") print n; else if(u=="K") print n/1024; else print v/1048576}'; }
while :; do
  PID=$(pgrep -f "MacOS/UnrealEditor .*${PROJ:-LyraForest}.uproject" | head -1)
  [ -z "$PID" ] && { echo "$(date +%T) editor not running, watchdog exit" >> "$LOG"; exit 0; }
  MEM=$(top -l 1 -pid "$PID" -stats mem 2>/dev/null | tail -1 | tr -d '+-')
  MB=$(echo "$MEM" | to_mb | cut -d. -f1)
  FREE=$(memory_pressure 2>/dev/null | awk -F': ' '/free percentage/{print $2}')
  echo "$(date +%T) pid=$PID footprint=${MB}MB sys_free=$FREE" >> "$LOG"
  if [ -n "$MB" ] && [ "$MB" -gt $((LIMIT_GB * 1024)) ]; then
    echo "$(date +%T) OVER ${LIMIT_GB}GB -> quitting editor" >> "$LOG"
    kill -TERM "$PID"; sleep 15; kill -KILL "$PID" 2>/dev/null; exit 3
  fi
  sleep 3
done
