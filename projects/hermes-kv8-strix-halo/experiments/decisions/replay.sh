#!/bin/bash
set -eu
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here"
: "${HERMES_SOURCE:=$here/hermes}"
: "${HERMES_PYTHON:=$(cat "$here/interpreter")}"
export HERMES_SOURCE HERMES_PYTHON
export HALOGEN_URL="${HALOGEN_URL:-http://localhost:8080}" PYTHONDONTWRITEBYTECODE=1 HERMES_ANALYTICS=0
export PYTHONPATH="$here/scripts:$here/scripts/dialog:$HERMES_SOURCE"
export HERMES_HOME="$here/empty"
export HERMES_PRIORITY_COMPRESSION_PROFILE="$HERMES_HOME"
export HERMES_COMPRESSION_TOOL_EVIDENCE_PROFILE="$HERMES_HOME"
mkdir -p "$HERMES_HOME"
test -f "$HERMES_SOURCE/agent/context_compressor.py"
test -x "$HERMES_PYTHON"
for arm in "$@"; do
  case "$arm" in dual-128|dual-192|dual-72|changes-128|changes-192|changes-72) ;; *) exit 2 ;; esac
  mkdir "$arm"
  echo "$(date -Is) starting $arm"
  (cd "$arm" && "$HERMES_PYTHON" -B -u "$here/scripts/${arm%-*}.py" "${arm#*-}" >run.log 2>&1)
  echo "$(date -Is) finished $arm"
done
