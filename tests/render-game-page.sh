#!/usr/bin/env bash
# Runs tests/game-page-test.qml in the isolated render sandbox with a snapshot of this computer's games. Images and the snapshot stay in the temporary folder.
set -euo pipefail
source_dir=$(cd "$(dirname "$0")/.." && pwd)
fixture=$(mktemp /tmp/opal-game-fixture.XXXXXX.json)
trap 'rm -f "$fixture"' EXIT
python3 -B "$source_dir/tests/game-page-fixture.py" "$fixture"
chmod 644 "$fixture"
export OPAL_ENTRY=game-page-test.qml OPAL_TEST_FIXTURE="$fixture" QML_XHR_ALLOW_FILE_READ=1 OPAL_TIMEOUT="${OPAL_TIMEOUT:-120}"
output=$(bash "$source_dir/tests/render-offscreen.sh" 2>&1) || status=$?
printf '%s\n' "$output"
log=$(printf '%s\n' "$output" | sed -n 's/^Log: //p')
[[ -n $log ]] && grep -E 'PASS |FAIL |RESULT |qrc|\.qml:[0-9]+' "$log" | grep -v 'Failed to connect pipewire' || true
exit "${status:-0}"
