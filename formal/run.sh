#!/bin/sh
# Formal checks with Yosys + yosys-smtbmc (set SOLVER to any solver yosys-smtbmc supports; default z3).
#   formal/run.sh            run everything
# 1. lyre_engine timing guarantees: base case + induction => true for every program, forever.
# 2. UART TX firmware on the engine RTL: bounded model check + cover.
set -e
cd "$(dirname "$0")"
S="${SOLVER:-z3} --unroll --noprogress"
mkdir -p build
python3 gen_rom.py ../fw/uart_tx.s > build/uart_tx_rom.vh

echo "== engine: timing guarantees for all programs"
yosys -q -p "read_verilog -formal -DFORMAL ../src/lyre_engine.v; prep -top lyre_engine; async2sync; dffunmap; write_smt2 -wires build/engine.smt2"
yosys-smtbmc -s $S -t 12 build/engine.smt2 | tail -1
yosys-smtbmc -s $S -i -t 2 build/engine.smt2 | tail -1

echo "== firmware: uart_tx sends every byte as an exact 8N1 frame"
for P in ${PERIODS:-1 2}; do          # each extra period costs minutes with z3; add more with PERIODS="1 2 3"
  DEPTH=$((10 * (P + 1) + 16))          # a whole frame plus 12 possible arrival times
  yosys -q -p "read_verilog -formal -DFORMAL -DF_PERIOD=16'd$P -Ibuild ../src/lyre_engine.v fv_uart_tx.v; prep -top fv_uart_tx; flatten; async2sync; dffunmap; write_smt2 -wires build/fv_uart_tx.smt2"
  echo "PERIOD=$P depth=$DEPTH"
  yosys-smtbmc -s $S -t $DEPTH build/fv_uart_tx.smt2 | tail -1
  yosys-smtbmc -s $S -c -t $DEPTH build/fv_uart_tx.smt2 | grep -E "Reached cover|Status" | tail -2
done
