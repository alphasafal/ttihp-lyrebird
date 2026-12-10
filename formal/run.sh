#!/bin/sh
# Formal checks with Yosys + yosys-smtbmc (set SOLVER to any solver yosys-smtbmc supports; default z3).
#   formal/run.sh            run everything; exits non-zero if any proof fails, any cover is
#                            unreached, or any planted bug is not caught
# 1. Engine timing rules for every program: formal/fv_engine.v (an independent statement of
#    the rules) and the properties inside src/lyre_engine.v. Base case + induction + covers.
# 2. Seven wrong engines must each fail (1). Five of them satisfy the in-source properties.
# 3. UART TX firmware on the engine RTL: two frames, bounded model check + cover.
# 4. Two planted bugs must fail (3): an engine that never pulls 0x42, and a firmware that
#    sends one byte and stops.
set -e
cd "$(dirname "$0")"
S="${SOLVER:-z3} --unroll --noprogress"
mkdir -p build build/once

# run yosys-smtbmc; print its verdict; succeed only if it exited 0 and reported PASSED
smt() {
  if out=$(yosys-smtbmc "$@" 2>&1); then st=0; else st=$?; fi
  echo "$out" | grep -E "Status:|Reached cover|Unreached cover" | tail -6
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
  yosys -q -p "read_verilog -formal -DFORMAL -DF_PERIOD=16'd$1 -DF_FRAMES=2'd$4 -I$3 $2 fv_uart_tx.v; prep -top fv_uart_tx; flatten; async2sync; dffunmap; write_smt2 -wires build/fv_uart_tx.smt2"
}
wrong() {    # $1 = what is wrong, $2 = sed expression that makes it so
  sed "$2" ../src/lyre_engine.v > build/engine_w.v
  if cmp -s ../src/lyre_engine.v build/engine_w.v; then echo "$1: the edit did not apply"; exit 1; fi
  engine build/engine_w.v build/fv_engine_w.smt2
  if fails -s $S -t 12 build/fv_engine_w.smt2 || fails -s $S -i -t 2 build/fv_engine_w.smt2; then
    echo "  caught: $1"
  else
    echo "  NOT caught: $1"; exit 1
  fi
}

echo "== engine: the timing rules hold for all programs (properties in formal/fv_engine.v and in the engine)"
engine ../src/lyre_engine.v build/fv_engine.smt2
smt -s $S -t 12 build/fv_engine.smt2
smt -s $S -i -t 2 build/fv_engine.smt2
smt -s $S -c -t 24 build/fv_engine.smt2

echo "== the properties are strong enough: wrong engines must fail"
wrong "every pinned instruction runs one clock late" 's/wire ready   = (~sync | tz) \&/wire ready   = (~sync | (tz \& stale)) \&/'
wrong "a pinned instruction runs one clock early" "s/wire ready   = (~sync | tz) \&/wire ready   = (~sync | (t <= 16'd1)) \&/"
wrong "the prescaler counts by two" "s/cnt - 8'd1/cnt - 8'd2/"
wrong "the engine executes while stopped" 's/wire tick    = ce \& (run | step_pend) \& ~erst \& ~hold;/wire tick    = ce \& ~erst \& ~hold;/'
wrong "LATE can never rise" "s/chain <= ~brk \& (sync | chain);/chain <= 1'b0;/"
wrong "a wait does not end a chain" 's/chain <= ~brk \& (sync | chain);/chain <= sync | chain;/'
wrong "C changes on a clock without an instruction" 's/            c     <= c_n;//; s/          stale <= ~reload \& (stale | tz);/          stale <= ~reload \& (stale | tz); c <= c_n;/'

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
sed 's/wire f_ok    = f_push ? rx_nf : tx_ne;/wire f_ok    = f_push ? rx_nf : tx_ne \& (tx_data != 8'"'"'h42);/' \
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
echo "== all formal checks passed"
