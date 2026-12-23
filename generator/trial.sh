#!/bin/bash
# trial.sh TAG 'ANCHOR-JSON' PASSES : place, route, finish, maze, DRC on build/trial_TAG.kicad_pcb
set -e
cd "$(dirname "$0")/.."
export CC_TAG=$1 CC_ANCH="$2" CC_PCB=$PWD/build/trial_$1.kicad_pcb
P=/usr/bin/python3
$P generator/place.py
$P generator/route.py prep
$P generator/route.py run ${3:-30} > build/run_$1.log 2>&1
$P generator/route.py finish
kicad-cli pcb drc --schematic-parity -o build/drc$1.rpt $CC_PCB > /dev/null
timeout 1500 $P generator/finish_route.py > build/finish_$1.log 2>&1 || true
kicad-cli pcb drc --schematic-parity -o build/drc$1.rpt $CC_PCB | grep -E "violations|unconnected"
grep -E "^pass" build/run_$1.log | tail -1; tail -1 build/finish_$1.log
