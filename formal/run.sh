#!/bin/sh
# Formal checks with Yosys + yosys-smtbmc (set SOLVER to any solver yosys-smtbmc supports; default z3).
#   formal/run.sh            run everything; exits non-zero if any proof fails or any cover is unreached
# 1. lyre_engine timing guarantees: base case + induction => true for every program, forever.
# 2. UART TX firmware on the engine RTL: bounded model check + cover.
# 3. The UART property must catch a planted bug (an engine that never pulls 0x42).
set -e
cd "$(dirname "$0")"
S="${SOLVER:-z3} --unroll --noprogress"
mkdir -p build
python3 gen_rom.py ../fw/uart_tx.s > build/uart_tx_rom.vh

# run yosys-smtbmc; print its verdict; succeed only if it exited 0 and reported PASSED
smt() {
  if out=$(yosys-smtbmc "$@" 2>&1); then st=0; else st=$?; fi
  echo "$out" | grep -E "Status:|Reached cover|Unreached cover" | tail -3
  [ "$st" -eq 0 ] && echo "$out" | grep -q "Status: PASSED"
}
uart() {   # $1 = PERIOD, $2 = engine source
  yosys -q -p "read_verilog -formal -DFORMAL -DF_PERIOD=16'd$1 -Ibuild $2 fv_uart_tx.v; prep -top fv_uart_tx; flatten; async2sync; dffunmap; write_smt2 -wires build/fv_uart_tx.smt2"
}

echo "== engine: timing guarantees for all programs"
yosys -q -p "read_verilog -formal -DFORMAL ../src/lyre_engine.v; prep -top lyre_engine; async2sync; dffunmap; write_smt2 -wires build/engine.smt2"
smt -s $S -t 12 build/engine.smt2
smt -s $S -i -t 2 build/engine.smt2

echo "== firmware: uart_tx sends every byte as an exact 8N1 frame, on time"
for P in ${PERIODS:-1 2}; do          # each extra period costs minutes with z3; add more with PERIODS="1 2 3"
  DEPTH=$((10 * (P + 1) + 16))          # a whole frame plus 12 possible arrival times
  uart $P ../src/lyre_engine.v
  echo "PERIOD=$P depth=$DEPTH"
  smt -s $S -t $DEPTH build/fv_uart_tx.smt2
  smt -s $S -c -t $DEPTH build/fv_uart_tx.smt2
done

echo "== the property is strong enough: an engine that never pulls 0x42 must fail it"
sed 's/wire f_ok    = f_push ? rx_nf : tx_ne;/wire f_ok    = f_push ? rx_nf : tx_ne \& (tx_data != 8'"'"'h42);/' \
  ../src/lyre_engine.v > build/engine_m42.v
! cmp -s ../src/lyre_engine.v build/engine_m42.v
uart 1 build/engine_m42.v
if smt -s $S -t 36 build/fv_uart_tx.smt2; then echo "planted bug NOT caught"; exit 1; fi
echo "planted bug caught"
echo "== all formal checks passed"
