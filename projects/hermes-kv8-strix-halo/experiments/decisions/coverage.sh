#!/bin/bash
set -eu
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here"
export PYTHONDONTWRITEBYTECODE=1 HERMES_ANALYTICS=0
export PYTHONPATH="$here/scripts:$here/scripts/dialog"
export HERMES_HOME="$here/empty"
export HALOGEN_URL="${HALOGEN_URL:-http://localhost:8080}"
for k in 128 72 192; do
  grep -q '^done ' "changes-$k/run.log"
  mkdir "coverage-$k"
  echo "$(date -Is) starting coverage-$k"
  (cd "coverage-$k" && python3 -B -u "$here/scripts/coverage.py" "$k" "$here" >run.log 2>&1)
  echo "$(date -Is) finished coverage-$k"
done
