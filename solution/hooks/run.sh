#!/bin/sh
# Precedent hook launcher. Without python3 it explains once (at session start) and stays out of the way.
event="$1"
if ! command -v python3 >/dev/null 2>&1; then
  if [ "$event" = "session-start" ]; then
    printf '%s\n' '{"systemMessage": "Precedent is inactive: python3 (3.9 or newer) was not found on PATH."}'
  fi
  exit 0
fi
exec python3 "$(dirname "$0")/../bin/precedent" hook "$event"
