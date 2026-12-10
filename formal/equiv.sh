#!/bin/sh
# Prove the Hardcaml engine equal to src/lyre_engine.v on every clock, for all inputs, forever.
#   formal/equiv.sh [engine.v]   (default: the committed hardcaml/generated/lyre_engine_hc.v)
# Exits non-zero if the proof fails, or if a planted one-line difference is NOT caught.
set -e
cd "$(dirname "$0")"
S="${SOLVER:-z3} --unroll --noprogress"
HC=$(realpath "${1:-../hardcaml/generated/lyre_engine_hc.v}")
mkdir -p build
smt() {
  if out=$(yosys-smtbmc "$@" 2>&1); then st=0; else st=$?; fi
  echo "$out" | grep -E "Status:|Reached cover|Unreached cover" | tail -2
  [ "$st" -eq 0 ] && echo "$out" | grep -q "Status: PASSED"
}
miter() {   # $1 = the hand-written engine
  yosys -q -p "read_verilog $1; read_verilog $HC; read_verilog -formal equiv.v; prep -top equiv; flatten; async2sync; dffunmap; write_smt2 -wires build/equiv.smt2"
}
echo "== Hardcaml engine == src/lyre_engine.v"
miter ../src/lyre_engine.v
smt -s $S -t 8 build/equiv.smt2              # base case, and the first 8 clocks
smt -s $S -i -t 2 build/equiv.smt2           # induction: then forever
smt -s $S -c -t 8 build/equiv.smt2           # not vacuous
echo "== a one-line difference must be caught"
sed 's/cnt       <= ce ? presc : cnt - 8.d1;/cnt       <= ce ? presc : cnt - 8'"'"'d2;/' ../src/lyre_engine.v > build/engine_mut.v
if cmp -s ../src/lyre_engine.v build/engine_mut.v; then echo "mutation did not apply"; exit 1; fi
miter build/engine_mut.v
if smt -s $S -t 8 build/equiv.smt2; then echo "difference NOT caught"; exit 1; fi
if [ "$st" -ne 1 ] || ! printf '%s\n' "$out" | grep -q "Status: FAILED"; then
  echo "expected a counterexample for the mutation"; exit 1
fi
echo "difference caught"
echo "== equivalent"
