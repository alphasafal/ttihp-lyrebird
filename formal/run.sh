#!/bin/sh
# Formal checks with Yosys, yosys-smtbmc (z3) and the ABC that comes with Yosys.
#   formal/run.sh            run everything; exits non-zero if any proof fails, any situation
#                            that should be reachable is not, or any planted bug is not caught
#   formal/run.sh engine     parts 1 and 2;  formal/run.sh host   parts 3 and 4;
#   formal/run.sh firmware   parts 5 and 6
# 1. The engine against a reference written from docs/isa.md and docs/architecture.md, for
#    every program and every memory content, forever: formal/fv_engine.v. Induction.
# 2. Wrong engines must each fail (1): formal/wrong.py engine.
# 3. The host's read of a FIFO the next engine also takes from, for every sequence on the
#    SPI pins, forever: formal/fv_fifo_read.v. Induction; then each situation it speaks of
#    is found from reset, and the first 300 clocks from reset are checked a second time
#    with a different tool.
# 4. Wrong host ports and units must each fail (3): formal/wrong.py host.
# 5. UART TX firmware on the engine RTL with its memory: two frames, bounded model check + cover.
# 6. Two planted bugs must fail (5): an engine that never pulls 0x42, and a firmware that
#    sends one byte and stops.
set -e
cd "$(dirname "$0")"
PART="${1:-all}"
S="${SOLVER:-z3} --unroll --noprogress"
mkdir -p build build/once

# run yosys-smtbmc; print its verdict; succeed only if it exited 0 and reported PASSED
smt() {
  if out=$(yosys-smtbmc "$@" 2>&1); then st=0; else st=$?; fi
  echo "$out" | grep -E "Status:|Reached cover|Unreached cover" | tail -12
  [ "$st" -eq 0 ] && echo "$out" | grep -q "Status: PASSED" && ! echo "$out" | grep -q "Unreached cover"
}
# succeed only if the solver itself reported a failed property (a crash is not a catch)
fails() {
  out=$(yosys-smtbmc "$@" 2>&1 || true)
  echo "$out" | grep -q "Status: FAILED"
}
engine() {   # $1 = engine source, $2 = output
  yosys -q -p "read_verilog -formal $1 fv_engine.v; prep -top fv_engine; flatten; async2sync; dffunmap; write_smt2 -wires $2"
}
uart() {     # $1 = PERIOD, $2 = engine source, $3 = directory of the ROM, $4 = frames the cover must reach
  yosys -q -p "read_verilog -formal -DF_PERIOD=16'd$1 -DF_FRAMES=2'd$4 -I$3 $2 fv_uart_tx.v; prep -top fv_uart_tx; flatten; async2sync; dffunmap; write_smt2 -wires build/fv_uart_tx.smt2"
}
host() {     # $1 = extra options for read_verilog, $2 = output
  yosys -q -p "read_verilog -formal $1 cut_engine.v ../src/lyre_fifo.v ../src/lyre_unit.v ../src/lyre_host.v fv_fifo_read.v; prep -top fv_fifo_read; flatten; memory_map; async2sync; dffunmap; write_smt2 -wires $2"
}
aig() {      # $1 = extra options for read_verilog: the same bench for ABC
  yosys -q -p "read_verilog -formal $1 cut_engine.v ../src/lyre_fifo.v ../src/lyre_unit.v ../src/lyre_host.v fv_fifo_read.v; prep -top fv_fifo_read; flatten; memory_map; async2sync; setundef -undriven -anyseq; setattr -unset keep; delete -output; opt -full; techmap; opt -fast; dffunmap; abc -g AND -fast; opt_clean; write_aiger -I -B -zinit build/fv_fifo_read.aig"
  yosys-abc -c "read_aiger build/fv_fifo_read.aig; fold; strash; bmc3 -F 300 -T 1800" 2>&1 | grep -E "asserted in|No output asserted" | sed 's/Output [0-9]* of miter "[^"]*" was asserted/reached/; s/  *Time.*//; s/\. Resource.*//'
}

if [ "$PART" = all ] || [ "$PART" = engine ]; then
echo "== engine: it is the reference of formal/fv_engine.v, for all programs, forever"
engine ../src/lyre_engine.v build/fv_engine.smt2
smt -s $S -t 4 build/fv_engine.smt2          # from reset
smt -s $S -i -t 2 build/fv_engine.smt2       # and from any state that agrees, one clock on
smt -s $S -c -t 24 build/fv_engine.smt2      # the situations it speaks of occur

echo "== the proof is strong enough: wrong engines must fail"
python3 wrong.py engine
fi

if [ "$PART" = all ] || [ "$PART" = host ]; then
echo "== host port: a FIFO read against the next engine's take (formal/fv_fifo_read.v), for all SPI sequences, forever"
host "" build/fv_fifo_read.smt2
smt -s $S -t 6 build/fv_fifo_read.smt2
smt -s $S -i -t 2 build/fv_fifo_read.smt2
echo "the first 300 clocks from reset, again, with ABC:"
out=$(aig ""); echo "  $out"
echo "$out" | grep -q "No output asserted in 300 frames" || { echo "ABC disagrees"; exit 1; }
echo "each situation is reachable from reset (asserted not to happen; the assertion has to fail):"
for K in 0 1 2 3 4; do
  out=$(aig "-DFV_REACH=$K"); echo "  $K: $out"
  echo "$out" | grep -q "reached in frame" || { echo "situation $K was not reached"; exit 1; }
done

echo "== the proof is strong enough: wrong host ports and units must fail"
python3 wrong.py host
fi

if [ "$PART" = all ] || [ "$PART" = firmware ]; then
echo "== firmware: uart_tx sends any two bytes as exact 8N1 frames, on time"
python3 gen_rom.py ../fw/uart_tx.s > build/uart_tx_rom.vh
for P in ${PERIODS:-1 2}; do          # each extra period costs minutes with z3; add more with PERIODS="1 2 3"
  if [ "$P" -eq 1 ]; then FRAMES=2; else FRAMES=1; fi      # two whole frames at PERIOD 1, one above
  DEPTH=$((FRAMES * 10 * (P + 1) + 16))                    # the frames plus a window of arrival times
  uart $P ../src/lyre_engine.v build $FRAMES
  echo "PERIOD=$P frames=$FRAMES depth=$DEPTH"
  smt -s $S -t $DEPTH build/fv_uart_tx.smt2
  smt -s $S -c -t $DEPTH build/fv_uart_tx.smt2
done

echo "== the property is strong enough: an engine that never pulls 0x42 must fail it"
sed 's/wire f_ok    = f_push ? rx_nf : f_up ? up_ne : tx_ne;/wire f_ok    = f_push ? rx_nf : f_up ? up_ne : tx_ne \& (tx_data != 8'"'"'h42);/' \
  ../src/lyre_engine.v > build/engine_m42.v
if cmp -s ../src/lyre_engine.v build/engine_m42.v; then echo "the edit did not apply"; exit 1; fi
uart 1 build/engine_m42.v build 2
if ! fails -s $S -t 36 build/fv_uart_tx.smt2; then echo "planted bug NOT caught"; exit 1; fi
echo "  caught"

echo "== ... and so must a transmitter that sends one byte and then stops"
sed 's/^\( *\)jmp  *loop/dead:   jmp   dead/' ../fw/uart_tx.s > build/once/uart_tx.s
if cmp -s ../fw/uart_tx.s build/once/uart_tx.s; then echo "the edit did not apply"; exit 1; fi
python3 gen_rom.py build/once/uart_tx.s > build/once/uart_tx_rom.vh
uart 1 ../src/lyre_engine.v build/once 2
if ! fails -s $S -t 56 build/fv_uart_tx.smt2; then echo "planted bug NOT caught"; exit 1; fi
echo "  caught"
fi
echo "== all formal checks passed ($PART)"
