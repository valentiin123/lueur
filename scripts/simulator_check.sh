#!/bin/bash
# Runs the simulator build on one iPhone and one iPad, keeps a screenshot and the log.
# usage: simulator_check.sh <Noolume.app> <output directory>
set -euo pipefail
app=$1
out=$2
mkdir -p "$out"
for family in iPhone iPad; do
  udid=$(xcrun simctl list devices available -j | python3 -c '
import json, sys
devices = json.load(sys.stdin)["devices"]
for runtime in sorted((r for r in devices if "iOS" in r), reverse=True):
    for d in devices[runtime]:
        if d["name"].startswith(sys.argv[1]):
            print(d["udid"]); sys.exit()
sys.exit("no simulator")' "$family")
  xcrun simctl boot "$udid"
  xcrun simctl bootstatus "$udid" -b > /dev/null
  xcrun simctl install "$udid" "$app"
  # A plain start, shot as fast as the simulator allows: the launch animation.
  (for i in $(seq 10 29); do xcrun simctl io "$udid" screenshot "$out/sim-$family-start$i.png" > /dev/null 2>&1; done) &
  shots=$!
  xcrun simctl launch "$udid" com.valentiin.noolum
  wait "$shots"
  xcrun simctl terminate "$udid" com.valentiin.noolum
  xcrun simctl launch --stdout="$PWD/$out/sim-$family.log" --stderr="$PWD/$out/sim-$family.err" \
    "$udid" com.valentiin.noolum -stats -probe
  sleep 40
  xcrun simctl io "$udid" screenshot "$out/sim-$family.png"
  # Layout of the report, with made-up figures.
  xcrun simctl terminate "$udid" com.valentiin.noolum
  xcrun simctl launch "$udid" com.valentiin.noolum -report
  sleep 15
  xcrun simctl io "$udid" screenshot "$out/sim-$family-report.png"
  # Fails if the app is not running any more.
  xcrun simctl terminate "$udid" com.valentiin.noolum
  cat "$out/sim-$family.log"
  grep -q "^NOOLUME " "$out/sim-$family.log"
  xcrun simctl shutdown "$udid"
done
