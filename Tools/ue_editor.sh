#!/bin/sh
# Quit / launch the UE 5.9 editor on a given .uproject so the Unreal MCP server (127.0.0.1:8000) comes up cleanly.
#   sh ue_editor.sh quit   <path/to/Project.uproject>   SIGTERM (clean exit, no dialogs), SIGKILL after 30 s
#   sh ue_editor.sh quitall                              quit every running UnrealEditor
#   sh ue_editor.sh launch <path/to/Project.uproject>   start with MCP, wait (up to ~25 min for first shader compile)
#   UE_EXTRA_ARGS="-llm" sh ue_editor.sh launch ...     extra editor command-line arguments
# Lessons from earlier projects: a socket left in TIME_WAIT on :8000 makes the new editor's MCP listener fail to bind,
# so wait for the port; if the log says the listener could not start, close that editor and start again.
CMD="$1"; UP="$2"
E="/Users/Shared/Epic Games/UE_5.9/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor"
port_busy() { netstat -an -p tcp | awk '{print $4}' | grep -qE '^(127\.0\.0\.1|\*)\.8000$'; }
all_pids() { pgrep -f "MacOS/UnrealEditor "; }

if [ "$CMD" = "quitall" ]; then
  PIDS=$(all_pids); [ -z "$PIDS" ] && { echo "no editor running"; exit 0; }
  kill -TERM $PIDS 2>/dev/null
  i=0; while all_pids >/dev/null && [ $i -lt 15 ]; do sleep 2; i=$((i + 1)); done
  if all_pids >/dev/null; then kill -KILL $(all_pids) 2>/dev/null; sleep 2; echo "editor killed"; else echo "editors closed after $((i * 2)) s"; fi
  exit 0
fi

[ -f "$UP" ] || { echo "no such project: $UP"; exit 2; }
NAME="$(basename "$UP" .uproject)"
L="$HOME/Library/Logs/Unreal Engine/${NAME}Editor/${NAME}.log"
editor_pid() { pgrep -f "MacOS/UnrealEditor $UP"; }

if [ "$CMD" = "quit" ]; then
  PIDS=$(editor_pid); [ -z "$PIDS" ] && { echo "no editor running for $NAME"; exit 0; }
  kill -TERM $PIDS 2>/dev/null
  i=0; while editor_pid >/dev/null && [ $i -lt 15 ]; do sleep 2; i=$((i + 1)); done
  if editor_pid >/dev/null; then kill -KILL $(editor_pid) 2>/dev/null; sleep 2; echo "editor killed"; else echo "editor closed after $((i * 2)) s"; fi
  exit 0
fi

if [ "$CMD" = "launch" ]; then
  for try in 1 2 3; do
    if all_pids >/dev/null; then echo "an editor is still running (pids $(all_pids | tr '\n' ' ')): not starting another"; exit 1; fi
    i=0; while port_busy && [ $i -lt 45 ]; do sleep 2; i=$((i + 1)); done
    START=$(date +%s)
    (nice -n 5 "$E" "$UP" -ModelContextProtocolStartServer -NoSplash $UE_EXTRA_ARGS >/dev/null 2>&1 &)
    sleep 10
    i=0
    while [ $i -lt 400 ]; do
      if grep -q "MCP server listener could not start" "$L" 2>/dev/null; then
        echo "try $try: MCP port taken, restarting"; kill -TERM $(editor_pid) 2>/dev/null; sleep 6; break
      fi
      if grep -q "Engine is initialized" "$L" 2>/dev/null && curl -s -m 2 -o /dev/null -X POST http://127.0.0.1:8000/mcp -H 'Content-Type: application/json' -d '{}'; then
        echo "editor up (try $try, $(( $(date +%s) - START )) s)"; exit 0
      fi
      if ! editor_pid >/dev/null; then echo "try $try: editor exited while starting"; tail -5 "$L" | cut -c1-240; break; fi
      i=$((i + 1)); sleep 4
    done
  done
  echo "editor not up"; tail -8 "$L" | cut -c1-240; exit 1
fi
echo "usage: ue_editor.sh quit|launch <uproject> | quitall"; exit 2
