#!/bin/sh
set -eu
mkdir -p build
"${PY:-python3}" tools/board_synth.py >build/board_synthesis.log 2>&1
"${NEXTPNR:-yowasp-nextpnr-ecp5}" --85k --package CABGA381 --speed 6 --seed 7 --freq 100 --timing-allow-fail --lpf fpga/ulx3s-v20.lpf --json build/board.json --textcfg build/ulx3s.config --report build/route.json --threads 1 --router router2 >build/route.log 2>&1
"${PY:-python3}" tools/pack.py
