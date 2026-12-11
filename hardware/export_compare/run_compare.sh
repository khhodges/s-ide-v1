#!/usr/bin/env bash
# Lock-step simulation comparison of a frozen Genesis reference RTLIL and the
# optimized Verilog export synthesized from it. See README.md.
#
# Usage: run_compare.sh <reference.il> <optimized.v> <work-dir> [run-cycles]
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"
ref="$(realpath "$1")"; opt="$(realpath "$2")"; work="$3"; cycles="${4:-2100000}"
py="$root/.pythonlibs/bin/python3"; [ -x "$py" ] || py=python3
mkdir -p "$work"; cd "$work"

cat > gold.ys <<EOF
read_rtlil $ref
hierarchy -top top
proc
rename top gold_top
write_verilog -noattr gold.v
EOF
yosys -q gold.ys
# The optimized export is used byte-for-byte apart from provenance comments
# and the module name.
sed '/^\/\/ church-guarded-profile\|^\/\/ CM-HARDWARE/d; s/^module church_wukong_xc7a100t(/module gate_top(/' "$opt" > gate.v
PYTHONPATH="$root" "$py" "$here/gen_stimulus.py" "$cycles" --out .
iverilog -g2012 -o compare.vvp "$here/tb_compare.v" "$here/prims.v" gold.v gate.v
sha256sum "$ref" "$opt" gold.v gate.v "$here/prims.v" "$here/tb_compare.v" stimulus.txt > inputs.sha256
start=$(date +%s)
vvp -n compare.vvp > run.log 2>&1
echo $(( $(date +%s) - start )) > seconds
grep '^RESULT' run.log
grep -q '^RESULT PASS' run.log
