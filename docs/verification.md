# Verification

State of this document: results of the runs made on December 3-10, 2026 with the tools named
below. Re-run the commands to reproduce them; update the numbers whenever the RTL changes.

## The approach in six layers

The RTL was generated quickly (see "AI usage"), so nothing in it is trusted because it looks
right. Each layer below checks the layer before it from a different direction.

| # | Layer | Question it answers | Command |
|---|---|---|---|
| 1 | Golden model + separate device models | Is the firmware right? | `python3 test/test_model.py` |
| 2 | RTL against device models, golden model in lock-step | Is the RTL the golden model? | `cd test && make` |
| 3 | Functional coverage | Did the random tests go everywhere? | part of 2 |
| 4 | Mutation testing | Does the suite notice a planted bug? | `python3 test/mutate.py` |
| 5 | Formal proof | Is the timing guarantee true for all programs? Does one firmware meet its spec? | `sh formal/run.sh` |
| 6 | Cross-language equivalence | Is the engine written in Hardcaml the same circuit as the Verilog one? | `sh formal/equiv.sh` |

Plus a synthesis check: the same protocol tests on the gate-level netlist.

### 1. An executable specification

`tools/lyre/sim.py` is a cycle-accurate model of the whole chip in about 220 lines of Python.
One call is one clock edge. It is the specification: when the RTL and the model disagree, one
of them has a bug, and we decide which by reading `docs/isa.md`.

`tools/lyre/models.py` contains the outside world: a UART transmitter and receiver, an SPI
peripheral for all four modes, an I2C EEPROM with clock stretching, and controllers and
devices for the other protocols. They share no code with the chip model. Several check the
wire, not just the bytes: the UART monitor checks that every bit lasts exactly the programmed
number of clocks; `I2cTiming` measures START hold, repeated-START setup, STOP setup, SCL low,
SCL high and bus-free time against the I2C specification's minimums; the SPI controller
checks that MISO does not move while SCK is high.

`test/test_model.py` runs the firmware on the model against these devices. It needs only
Python, runs in under a minute, and is how firmware is developed.

### 2. Lock-step

`test/test.py` runs the RTL in Icarus Verilog under cocotb with the same device models, and
the golden model runs beside it. The testbench copies every bus access the host port makes
into the model, steps the model once per clock, and after every clock edge compares, for each
of the four engines: pc, r0-r3, C, timer, period, outputs, directions, LATE, the timing
bookkeeping bits, the event history, the prescaler and both FIFO levels; plus the shared flags
and the output and enable pins (all except `uo[3]`, the host port's MISO, which the model
does not produce). Any difference stops the test with the clock number and the field.

Two limits of that comparison: the host port's strobes (write, FIFO pop, program read) are
taken from the RTL and copied into the model, so the port's own decoding is checked end to end
and by mutants rather than by comparison; and the clocks while reset is held are not compared.

So every protocol test is also an equivalence test, and a protocol test cannot pass by
accident of timing: the model would have to make the same mistake on the same clock.

The last test loads random programs into all four engines (legal encodings with random
operands, and 8% arbitrary bit patterns), with random pin activity, random host FIFO traffic,
random stops, restarts and resets. It checks nothing but agreement.

### 3. Functional coverage

While the random test runs, the testbench records what was actually executed. Which variant:
every opcode both pinned and free-running, every ALU function, every timer operation, every
`wait` source and type, every combination of shift direction, width, shift / no-shift and
side action for both `sho` and `shi`, blocking and non-blocking FIFO accesses. And what it
did: outputs rising and falling, pins being driven and released, every branch taken and not
taken, which of the two `wait` events fired, non-blocking FIFO accesses succeeding and being
refused, all FIFO fill levels, LATE clear and set. 171 bins. Random programs alone do not
close this (they spend most of their time in small loops), so a directed sweep runs every
variant, and short sequences that set up each state-dependent case, once on engine 0. The
test fails if any bin is empty.

### 4. Mutation testing

`test/mutate.py` plants one bug at a time in a copy of the RTL (38 hand-written mutants:
off-by-one in the timer reload, a missing synchroniser stage, a wrong carry, a FIFO that is
never full, and so on) and runs the suite. A test suite that still passes has a hole.

It found holes; they are listed with the results below.

### 5. Formal

Two different kinds of statement, both checked with Yosys and yosys-smtbmc (Z3).

**For every program, stated independently.** `formal/fv_engine.v` writes the engine's timing
rules a second time, from `docs/isa.md`, using only the engine's ports: when an engine clock
happens (prescaler, run, single step, hold), when an instruction must execute, what the bit
timer holds, what a chain is. With the instruction word, pins, FIFOs and host left free on
every clock, it then proves that the engine does exactly that:

* an instruction executes on the first engine clock on which it is ready, not earlier and
  not later, so a pinned instruction that is ready when the timer expires runs on that clock;
* two pinned instructions of a chain are at least `PERIOD + 1` engine clocks apart, and
  exactly that when the second was ready in time; with no prescaler and the engine left
  running this is `PERIOD + 1` chip clocks;
* `LATE` rises if and only if a pinned instruction of a chain ran later than that, and falls
  only when the host clears it.

Base case, induction and five cover statements (an on-time pinned instruction, a missed tick,
a late one excused by a wait, a single step, a prescaled clock) all pass. `formal/run.sh`
then builds seven wrong engines and requires each to fail; five of them satisfy the older
properties described next, which is why this file exists (review round 3).

**For every program, in the engine's own terms.** `src/lyre_engine.v` ends with a block of properties (under
`` `ifdef FORMAL``). The instruction input, the pins, the FIFOs and the host are left
completely unconstrained, so a proof covers every program that could ever be loaded:

* an `@` instruction never executes while the timer is non-zero;
* if an `@` instruction executes on the first clock the timer is zero, it executes exactly
  `PERIOD + 1` engine clocks after the previous `@` (unless `thalf` or `tld` re-phased the
  timer in between). "Executes on that clock" means it was at the PC *and ready*: a pinned
  `wait` whose event has not happened, or a pinned blocking `pull`/`push` whose FIFO is not
  ready, is not ready;
* otherwise it executes later than that, never earlier;
* `LATE` rises if and only if a chained `@` instruction executed behind its tick;
* nothing an instruction can observe (pc, registers, C, outputs, directions) changes on a
  clock in which no instruction executes.

These pass a bounded check from reset and the induction step, which together make them hold
forever. They are weaker than they read: they are written in terms of the engine's own
internal signals, and a reviewer found wrong engines that satisfy them ("What is not
verified"). The first attempt at the invariant was wrong (it allowed a wrapped 17-bit sum); the
induction step found the unreachable state and the invariant was strengthened.

**For one firmware.** `formal/fv_uart_tx.v` puts the engine RTL together with the assembled
`fw/uart_tx.s` and an independent definition of a UART frame, and asks the model checker
whether any two data bytes, delivered by the host at any moments (together, apart, or the
second during the first frame), can produce anything other than two cycle-exact 8N1 frames
and an idle line afterwards, a missed deadline, or a frame that does not finish within
`10 x (PERIOD + 1) + 3` clocks of the moment it could start. The deadline counts
from delivery, so a firmware or engine bug that left the byte waiting in the FIFO fails it:
`formal/run.sh` plants exactly that bug (an engine that never pulls 0x42) and requires the
proof to fail, and does the same with a firmware that sends one byte and then stops. The script exits non-zero if any proof fails, any cover is unreached, or the
planted bug is not caught. This is a bounded proof: one run per PERIOD value, deep enough for a whole frame plus a window of
arrival times. A cover statement confirms that complete frames are reachable, so the proof is
not vacuous.

### 6. The engine in Hardcaml, proved equal

`hardcaml/src/engine.ml` is the engine written a second time, in Hardcaml (Jane Street's
hardware language), by translating the Verilog section by section rather than by any
automatic conversion. `formal/equiv.sh` builds a miter: both engines get the same inputs from
the solver, and every output must be equal on every clock. The engine's outputs include all
of its state (program counter, registers, carry, timer, period, outputs and enables, LATE, and
the debug bits that expose the prescaler, step request, event history and timing chain), so
"all outputs equal" is an inductive invariant. A bounded check over the first 8 clocks from
reset plus a 2-step induction therefore prove the two engines equal for every input sequence,
forever. A cover statement shows the solver reaching real execution, and the script plants a
one-line difference in the Verilog (the prescaler counting down by two) and requires the proof
to fail. CI compiles the OCaml, generates the Verilog, checks it matches the committed
`hardcaml/generated/lyre_engine_hc.v`, and runs the proof.

### Synthesis and gate level

`syn/run.sh` synthesises the design with Yosys to the IHP sg13cmos5l cells. The protocol
tests were then run on that netlist with the foundry's cell models (lock-step is off there,
because the internals are gone; the device models still check everything at the pins).

Caveats: this is a Yosys netlist, not the netlist the Tiny Tapeout flow produces, and the
cell models had to be patched locally because Icarus Verilog 12 does not drive the delayed
nets of negative timing checks. The `gl_test` GitHub action is the real gate-level check.

## Results (December 8-10, 2026)

Tools: Icarus Verilog 12.0, cocotb 2.1.0, Yosys 0.33, Z3 4.8.12, Verilator 5.020 (lint),
Python 3.13.

| Check | Result |
|---|---|
| Lint | Verilator 5.020 `-Wall -Wno-DECLFILENAME`: clean |
| Firmware on the golden model | 22 of 22 tests pass (three added on December 10: a UART sender that is off frequency, UART overrun, and an I2C controller that stops or restarts while the target transmits). UART TX bit-exact from 2 to 200,000 clocks per bit (with the prescaler); UART RX including a dropped bad frame, back-to-back frames with no idle time at 8, 16 and 286 clocks per bit (and a check that 4 fails without an idle bit); SPI controller modes 0-3; SPI target to 8 clocks per SCK half period with MISO stable while SCK is high (and a check that 6 is not reliable); I2C controller write, repeated start, read, NAK, absent device, with and without clock stretching, and wire timing within the I2C minimums at Standard mode (PERIOD 82) and Fast mode (PERIOD 21) with and without stretching (and a check that PERIOD 20 violates SCL low); I2C target ignoring another address, write, repeated start, read with NAK and a transfer after it, NAK of a byte the full FIFO refused and recovery; 1-Wire reset/presence, write, read, empty bus; WS2812 pulse widths and exact bit period; PS/2 with a parity error dropped; Manchester transmit on the exact half-bit grid, and receive with the transmitter's bit period 10% shorter or longer (clock recovery); pin turnaround; CRC-16/USB check value 0xB4C8; deadline bound |
| RTL suite | 21 of 21 tests pass (13 at the time of layout run 7; added since: a two-line pulse receiver, three host-port tests, corner values and same-clock collisions, reset without a clock, host frame timing at its documented minimums, and the post-freeze programs in lock-step), including four protocols running at once (twice), the I2C target with FIFO overflow, I2C wire timing checked at Fast mode, UART back-to-back frames, a single step landing inside a program read-back, and FIFO reads abandoned part-way |
| Lock-step | about 1.2 million clocks in one run of the suite (760,000 with the 13 tests of December 8), every engine compared on every clock, no mismatch. The random test alone: 348,055 clocks, 144,602 instructions executed. In CI the seed is the run number, so every run uses a new one. Seeds 1-4 of the random test were also run during development, each about 330,000 clocks |
| Functional coverage | 171 of 171 bins (what the bins do not cover: "What is not verified") |
| Mutation testing | 54 mutants: 52 killed, 0 survived, 2 without an effect a simulation can see (a redundant guard in the FIFO; the host port tapping the first synchroniser stage, which only matters for metastability). 38 are from December 8; 16 were planted by a reviewer on December 10 and all passed the suite as it then was. Each of those is now killed by the test written for it. Run by CI (`verify` workflow, `mutation` job, about 85 min); run 48479833803 has the 52 kills, and stopped on a wrong search pattern in the last entry, fixed since |
| Formal, all programs | `formal/fv_engine.v` together with the 10 assertions inside `lyre_engine`: bounded check to depth 12, induction with k = 2, all five covers reached by step 7. Seven wrong engines each fail. Passed in CI (`verify` workflow, `formal` job, 39 min for all proofs; run 48479833803) and locally |
| Hardcaml equivalence | the Hardcaml engine (`hardcaml/src/engine.ml`, 1,676 lines of generated Verilog) equals `src/lyre_engine.v`: base case over 8 clocks (24 s), induction (1 s), cover reached; the planted difference fails the proof. Compiled and proved in CI, and the proof repeated locally on the generated Verilog. This shows the translation is exact; it is not a second opinion on the design |
| FPGA build (Tang Nano 20K) | the unchanged RTL builds with the open-source Gowin flow: 9,361 of 20,736 LUT4 (45%), 1,841 flip-flops (11%), the program memory in 144 small RAMs, all 26 pins placed; timing met at 27 MHz (maximum 36.8 MHz). Not yet run on a board |
| Formal, UART TX firmware | PERIOD 1: two frames, bounded check to depth 56, for all byte pairs and all arrival times in the window: passes (57 min locally under load); a cover reaches two whole frames at step 48. PERIOD 2: one frame, depth 46: passes. The engine that never pulls 0x42 and the firmware that sends one byte both fail the proof, as they must. All in the same CI job |
| Synthesis (Yosys, IHP sg13cmos5l) | 16,600 cells, 3,273 flip-flops, no latches, 0.402 mm2 of cells = 33% of the 1724 x 711 um tile (December 8); longest logic path 6.2 ns (typical) and 9.7 ns (slow corner) before wiring (ABC estimates, December 3). Layout results below |
| Gate level | 21 of 21 tests pass on the hardened netlist of layout run 8 (`gl_test`), with the firmware and tests of this revision; three of them (register read-back against the model, the post-freeze programs and the random test) need the golden model and check nothing there, so 18 that check pins. The same 21 pass locally on the Yosys netlist with the IHP cell models |

### What mutation testing changed

Mutation testing earned its place three times in one day, and the history is worth keeping.

1. Writing the mutant list showed two holes before anything ran: no test executed `halt`, and
   none read program memory while engine 0 ran. Both got tests.
2. The first full campaign left three mutants alive that were real holes, all of one kind: two
   sides touching the same thing on the same clock, which random traffic almost never
   produces. A host register read that popped a FIFO, the priority between setting and
   clearing a flag, and a byte arriving between "empty" being reported to the host and the
   read completing. `test_host_races` was written for them and a host-versus-engine priority
   mutant was added. It also showed a flaw in the tests themselves: a wait bounded in polls
   rather than clocks could hang for hours on a broken design.
3. A second full campaign, after those fixes, found a mutant alive that the first campaign
   had killed: "`dirm` cannot release a pin". The first kill had been luck. Random programs
   had happened to release a driven pin; after the random traffic changed they no longer did,
   and no directed test ever released a pin either. The coverage model had a bin for "a
   direction instruction ran" but none for "a pin was released". That is why coverage now
   records effects as well as variants (the last 18 bins), why the sweep sets up each
   state-dependent case, and why `fw/turnaround.s` exists.

The general lesson for the rest of the project: a mutant killed only by the random test is
not safely killed until the coverage model has a bin that explains why.

## Layout runs (Tiny Tapeout GDS action, LibreLane, IHP sg13cmos5l, 8x4 tiles)

Run numbers here count layout attempts. GitHub's own numbering of the `gds` workflow differs
(it also counts runs that were cancelled). Wire lengths in the table are the global router's
estimates; the routed length was 3.16 m in run 3 and 3.19 m in run 7.

| Run | Design | Result |
|---|---|---|
| 1 (Dec 4, 3 h 40 min) | as above, `CLOCK_PERIOD` 16 ns | Placed and routed: 42% utilisation, 65% global-routing demand, routing DRC, Magic DRC and LVS clean, no hold violations. **Failed: setup violations at the slow corner** (1.08 V, 125 C). Typical and fast corners met timing at 62.5 MHz. Max-slew and max-capacitance warnings at all corners. |
| 2 (Dec 4, 45 min) | fetch both successors one clock early (two memory read ports per engine), 20 ns | Logic depth at the slow corner fell from 9.7 to 5.8 ns (Yosys/ABC estimate), but the extra read ports took wire length from 4.3 m to 7.4 m and routing demand to 116% (Metal3 168%). **Failed: detailed routing could not connect the design.** |
| 3 (Dec 4, 5 h 6 min) | design of run 1, `CLOCK_PERIOD` 30 ns | **Passed.** 47.7% utilisation after timing repair, 65% global-routing demand, 4.3 m of wire. No setup or hold violations at any corner; routing DRC, Magic DRC and LVS clean. The official gate-level test (`gl_test`, on the hardened netlist) passed. Tiny Tapeout precheck passed. Max-slew and max-capacitance warnings at all corners (warnings, not errors; worth cleaning up). |
| 4 (Dec 7, 2 h 31 min) | run 3 plus a reset synchroniser (2 flip-flops), 30 ns | **Failed: hold.** 29 violations at the fast corner (1.32 V, -40 C) and 1 at typical, all register to register. Setup met at every corner; routing DRC, Magic DRC and LVS clean; precheck and gate-level test did not run. |
| 5 (Dec 8, 42 min) | review fixes (below) and `PL_RESIZER_HOLD_SLACK_MARGIN` 0.1 -> 0.3 ns, 30 ns | **Failed before detailed routing.** The router stopped while reading the global routes: one net's route was left disconnected (`DRT-0218`). The larger margin had made the repair insert 7,529 hold buffers (3,318 in run 4): utilisation 53.5%, estimated wire 5.4 m, Metal3 at 104% of its routing capacity (74% in run 4). |
| 6 (Dec 8, 1 h 23 min) | same design; margin 0.15 ns after the clock tree, plus the hold repair after global routing (`RUN_POST_GRT_RESIZER_TIMING`, margin 0.05 ns) | **Failed before detailed routing**, the same error on another net. 3,548 buffers, estimated wire 5.3 m, Metal3 at 103%. The repair after global routing reported no hold violation, but on estimated wires; this run has no timing after routing. |
| 7 (Dec 9, 4 h 43 min; GitHub run 48346770505, commit `0b7dd66`) | same RTL; `PL_TARGET_DENSITY_PCT` 60 -> 50 and run 6's hold settings. The flow had also moved: LibreLane 3.1.0rc1 and Yosys 0.71, against 3.1.0.dev8 and 0.70 in run 6 | **Passed.** Utilisation 42.0% before and 48.2% after hold repair; 66% global-routing demand (Metal2 77%, Metal3 82%, Metal4 36%). 3,623 hold buffers after the clock tree and 3 more after global routing. No setup or hold violation at any corner in the final timing check. Slack at the slow corner 8.96 ns on a 30 ns clock, which is 47.5 MHz (75 MHz typical, 114 MHz fast). Routing DRC, Magic DRC and LVS clean; Tiny Tapeout precheck passed; `gl_test` passed on the hardened netlist (13 tests, of which the random lock-step test has nothing to compare with at gate level, so 12 that check something). Max-slew and max-capacitance warnings remain, as in every run; they have not been examined one by one. |
| 8 (Dec 10, 2 h 50 min; GitHub run 48479864125, commit `f0679d9`) | the same `src/` and `info.yaml` as run 7, the same flow version; firmware and tests of December 10 | **Passed**, and identical to run 7 where the log can be compared: utilisation 42.0% and 48.2%, 3,196 hold endpoints and 3,623 buffers after the clock tree, 37 endpoints and 3 buffers after global routing, Metal2 77%, Metal3 82%, Metal4 36%, 3.19 m of routed wire, no setup or hold violation. Precheck passed. `gl_test` passed with 21 of 21 tests on the hardened netlist (18 that check pins). The 3D viewer was published by this run. |

What the logs show, and what they do not.

* **Why runs 5 and 6 stopped.** They share a netlist and, up to the hold repair, a placement.
  The global router estimated about 25% more wire than in runs 3 and 4 and put Metal3, the
  only layer for horizontal wires here, at 103-104% of capacity with about 52,000 overflowed
  edges. The detailed router then refused the global routes of one net. So detailed routing
  never ran; "the wiring did not fit" is the likely reason but was not observed directly.
* **Why run 7 passed is not established.** The placement density changed, and so did the
  version of the flow and with it the synthesised netlist. Run 7's routing figures (Metal3
  82.0%, estimate 4.33 m) are those of run 3 (80.5%, 4.30 m), which used 60% density. The
  flow version is not pinned (`tt-gds-action@ttihp27a` follows a branch), so a later run may
  differ again. With the flow unchanged it is repeatable: run 8 built the same hardware a day
  later and reproduced run 7's figures exactly.
* **Hold.** In run 4, 3,148 flip-flop inputs were below the +0.10 ns target before repair and
  about 970 of them were negative (worst -0.137 ns at the fast corner). The cause the logs
  support is the flow's default constraint file, which puts 0.25 ns of clock uncertainty on
  every hold check: more than a flip-flop-to-flip-flop path takes at the fast corner. The
  number of buffers against the margin is a step, not a slope. In run 7: 996 buffers for a
  margin of 0.00 ns, 3,040 for 0.02, 3,619 for 0.10 and 3,623 for 0.15; run 5 needed 7,529
  for 0.30. So about 3,600 delay cells are in the layout because of that uncertainty. A
  constraint file for this design with a smaller hold uncertainty would remove most of them;
  it needs a new layout run and has not been tried.
* **The margin is thin.** In run 7 the paths repaired to +0.15 ns on placement estimates were
  at -0.068 ns on global-route estimates (37 of them), a shift of 0.22 ns, and the repair
  after global routing fixed those with 3 buffers. That step is marked experimental in the
  flow and the pass depends on it. Run 4 failed by 30 paths without it. The job took 4 h 43
  min of the 6 hours GitHub allows.
* **Size.** The flow synthesises 27,213 cells with 0.492 mm2 of area, 40.7% of the core. The
  finished layout has 33,807 cells, of which 13,218 (39%) are buffers and delay cells. The
  program memory is about 60% of the logic area: 128 words of flip-flops with four read
  ports. The 16,600 cells and 33% quoted under "Results" come from this repository's own
  Yosys script, which maps differently.
* **Speed.** 33 MHz is the constraint and 47.5 MHz the slow-corner limit of the core. Neither
  includes the pads and the Tiny Tapeout multiplexer: a signal that goes out and comes back
  within a clock (SPI MISO, the host port) needs more time than that, which is why reads are
  specified at clk/6 or slower.

Sign-off counts only for the exact revision a run built. Run 7 built commit `0b7dd66` and run 8
commit `f0679d9`; nothing under `src/` or in `info.yaml` differs between them or has changed
since (`git diff 0b7dd66 -- src info.yaml` is empty). Any change there needs a complete new run, and the history above says a new run may
fail.

What the runs taught us: the clock is set by one loop, "read the 128-word program memory,
execute, choose the next pc", and in flip-flop memory the wires of that read dominate.
Breaking the loop with more read ports (run 2) costs more routing than the tile has. A denser
memory (latches, an SRAM macro, or clock-gated words) would give back area, wire and speed at
once. It is the largest improvement left and it is a hardware change.

## Reviews

Three rounds, all by AI agents (see "AI usage" for what that is worth).

### Round 1 (December 8)

A separate agent was given the repository and asked to break it. It reported eleven findings,
each with a reproduction. All were reproduced before anything was changed. Most fixes come
with a test that fails on the old code; B3, B7 and B8 were fixed in tools and documents and
have no test, and B1 is guarded only by the layout run. Writing the tests found a twelfth bug.

| # | Finding | Fix | Test that now guards it |
|---|---|---|---|
| B1 | Run 4 failed hold at the fast and typical corners | a 0.3 ns margin did not route (run 5); fixed by a 0.15 ns margin, the hold repair after global routing and a lower placement density; analysis in "Layout runs" | layout run 7: GDS, precheck and `gl_test` pass |
| B2 | A single step that was waiting for the prescaler could land while the host read program memory, which borrows engine 0's fetch port: the engine executed the word the host was reading | engine 0 is frozen while it lends the port; the pending step waits | `test_host_port_corner_cases` (8 prescaler phases, lock-step); 2 new mutants |
| B3 | The assembler's bound is about reaching an `@` instruction in time; a pinned `wait` can still run late if its event is late, and a short `djnz` loop was reported as unbounded | `lyre-as` lists pinned instructions that wait for the outside world and says "cannot bound" instead of "unbounded"; the guarantee is now stated in terms of readiness (above and in `architecture.md`) | - |
| B4 | I2C controller: START hold, repeated-START setup and STOP setup were one tick (2.5 us at Standard mode, minimum 4.0-4.7 us); after clock stretching SCL high could be one tick; Fast mode SCL low was 1.27 us (minimum 1.3) | two ticks for each, the high phase timed from the moment SCL is seen high, Fast mode at PERIOD 21 (359 kHz) | `test_i2c_wire_timing`, `test_i2c` (RTL), with the new `I2cTiming` monitor |
| B5 | I2C target acknowledged a byte its full FIFO had dropped | the byte is NACKed; the target waits for the next START | `test_i2c_target_nacks_when_full`, `test_i2c_target` (RTL) |
| B6 | The UART proof's deadline started when the byte left the FIFO, so an engine that never took the byte passed | the deadline starts at delivery | `formal/run.sh` plants that bug and requires the proof to fail |
| B7 | `formal/run.sh` exited 0 when the solver reported failure | the script checks each solver's status and every cover | - |
| B8 | `rel` cannot release an open-drain pin whose output is 0 | documented: on an open-drain slot `set` releases and `clr` pulls low; `drv`/`rel` are for push-pull | `docs/isa.md` |
| B9 | UART RX lost back-to-back frames at 4 clocks per bit | start bit found by level; back-to-back frames verified from 8 clocks per bit, and at 4-7 an idle bit is needed (documented) | `test_uart_rx_back_to_back`, `test_uart` (RTL) |
| B10 | SPI target changed MISO while SCK was high (mode 0 changes on the falling edge) | first bit on select, the rest on the falling edge | `test_spi_target` and `test_four_more_protocols` check MISO stability |
| B11 | A host FIFO read abandoned after the first data bit lost the byte | the FIFO is popped on the word's last bit | `test_host_port_corner_cases` (reads cut at 1, 4 and 15 data bits); mutant updated |
| N1 | (found while writing the B5 test) the I2C target treated the controller's final NAK as an ACK and kept transmitting, so it ignored the next transfer: `tst` set C, then a `wait` overwrote C before the branch | branch before the wait | `test_i2c_target` (model and RTL) now runs a transfer after the read |

### Round 2 (December 9-10)

A reviewer using a different model, commissioned by the entrant, found four more:

| Finding | Fix |
|---|---|
| Two CI steps were piped through `tee` without `pipefail`, so a failed proof or a failed FPGA build stayed green | `set -o pipefail`, and a missing bitstream is an error |
| The WS2812 demo in `fpga/README.md` sent one pixel as three SPI frames; the gaps are longer than the LED's reset time | `Lyrebird.stream()` sends the bytes in one frame; the limit (no flow control inside a frame) is documented |
| Documents still said layout sign-off was pending after run 7 had passed | corrected everywhere |
| Pin maps and running engines were left over from one demo to the next; a second run failed | the driver resets engines and pin maps when it connects; `engine()` releases its old pins |

`test/test_quickstart.py` now takes the three code blocks out of `fpga/README.md` and runs
them, with the real host driver, against the golden model through a model of the SPI port.

### Round 3 (December 10)

Seven agents, each with one area and the instruction to find faults: RTL, strength of the
verification, protocol compliance, flexibility (write protocols the authors did not, from the
documents alone), physical design, documents, and a judge who compared this entry with the
other public ones. None was given the authors' view of the design beyond the repository.
Their reports are long; this is the summary.

**No difference between RTL and golden model was found, and no bug in `src/`.** The findings
are about firmware, tests, proofs, the host path, the layout account and the documents.

Fixed since (no hardware change):

* the layout account above, rewritten from the logs (eight statements were wrong or stronger
  than the evidence);
* the novelty claim: the timing mechanism is known prior art (README, "Prior art");
* firmware, each with a test that fails on the old code, on the model and on the RTL:
  the I2C target now sees START and STOP while it transmits (P-01); the UART receiver samples
  mid-bit and takes a sender that is off frequency (P-02, V7); a UART overrun drops the byte
  and sets a flag instead of delivering wrong data (P-03); the SPI controller samples MISO a
  clock later in modes 0 and 2 (P-06);
* the engine proof: `formal/fv_engine.v`, which the five wrong engines of the review fail
  (V1); the UART proof covers two frames and rejects a transmitter that sends one byte (V6);
* tests for every planted bug that survived: compare operands, three same-clock priorities,
  a step requested in reset, reset without a clock, five read-back paths, a register read
  burst, MISO staying reserved (R3, V4, V5). All are in `test/mutate.py` now;
* the random test fails if lock-step is not active (V9) and CI uses a new seed on every run
  (V10);
* CI runs the model tests, the quick-start test, the post-freeze checks, the proofs, lint and
  the mutation campaign, and keeps their logs (V2, V3);
* the assembler says what it does not check: programs without `@`, a blocking FIFO access
  between pinned instructions and the PERIOD that keeps the grid across it, and waits that
  can end on the tick (FX-1, J7). It no longer calls `fw/ws2812.s` safe at PERIOD 1 without
  adding that PERIOD 4 is needed across the pull;
* the host driver (reset on connect, idle level written before a pin is enabled, `stream`);
* document errors: word counts, I2C rates (98 and 359 kHz), PS/2 scope, FPGA pin notes,
  stale status lines, behaviour the ISA had left open;
* eleven protocol programs written by the flexibility reviewer are in `after_freeze/`; their
  nominal results are checked in CI, and all of them run on the RTL in lock-step.

Open, with the reviewer's identifier (order of work in `docs/ROADMAP.md`):

| Area | Finding |
|---|---|
| Firmware | P-07 the I2C controller reports ACK when SDA is stuck low and hangs when SCL is. P-04 the I2C target cannot stretch the clock and sends 0xFF when the host is late. P-05, FX-9 the PS/2 and two-line receivers never resynchronise. P-11 1-Wire has no search and sits on the minimum times |
| Host path | R2, FX-2, FX-7: 4-byte FIFOs, one byte per 128 clocks, no overflow flag in hardware (the UART receiver now has one in firmware). R5: reads fail at clk/6 from a host that is not synchronous to the chip clock (clk/8 is the tested limit); the frame timing minimums are tested with a synchronous host only |
| Tests | V8: 24 of the 64 shift bins are duplicate encodings, and there are no bins for operand values. V11, P-15: apart from the UART sender, the device models are ideal and accept waveforms a real device would not |
| Design | 128 words, no call and return, four registers, two events per wait, 16-bit right-shifting CRC only, whole-clock periods. A complete USB device and 10BASE-T do not fit (flexibility report) |

## What is not verified

* **Sign-off is per revision, and its margin is small** ("Layout runs" above). Runs 7 and 8
  cover the hardware of this revision.
* **No hardware.** Nothing has run on an FPGA or on silicon. The FPGA build and the demo
  script have been checked in simulation only.
* **What the engine proof covers.** The timing of execution, the bit timer, the prescaler,
  single step, hold and LATE, for every program. It does not cover what an instruction
  computes (the ALU, shifts, pins, FIFOs, flags): that rests on lock-step, coverage and
  mutation testing. The monitor reads the engine's debug outputs to tie its own state to the
  engine's; the properties about `pc`, the registers and `LATE` do not depend on them.
* **The firmware proof** covers two UART frames after reset at PERIOD 1 and one frame at
  PERIOD 2, not all periods and not other firmware.
* **Asynchronous behaviour.** Simulation and proofs treat pin changes as synchronous. The
  two-flop synchronisers are standard, but metastability, real input timing and reset
  without a clock are outside what was checked.
* **The host port** has no formal properties. The lock-step model takes the port's bus
  strobes from the RTL, so the port is checked end to end, by the three read tests above and
  by mutants. SCK faster than clk/8 and a sweep of CS/SCK phase are not tested.
* **Same-clock collisions** between host and engine are covered for FIFOs, flags, PERIOD, a
  control write on the clock of a `halt`, a clear of LATE on the clock it is set, and a full
  FIFO pushed and popped together. Others may exist that nobody thought of.
* **Coverage is narrower than "171 of 171" sounds.** The bins are computed from the golden
  model and the sweep enumerates the same dimensions, so the model closes by construction.
  24 of the 64 shift bins are encodings that behave identically. Operand values, branch
  conditions per source, and host-side behaviour have no bins.
* **Mutants are hand-written.** 54 is a sample, not a measure of all possible bugs: the
  reviewer's 16 were found by one afternoon of looking, and a second look would find more.
* **Receivers other than the UART are tested against ideal senders**: integer bit times in
  step with the chip's clock. Jitter and slow edges are only in the reviewers' experiments.
* **Wire timing is checked for I2C and the SPI target only**, against minimum times, not
  data set-up and hold. Pads, slew and board capacitance are not modelled.
* **The golden model, the RTL and the Hardcaml engine are not independent.** The model
  mirrors the RTL's structure and the Hardcaml engine is a translation of it. Lock-step and
  the equivalence proof find differences between them; they cannot find a misreading all
  three share. Behaviour the written ISA left open was defined by the model (now listed in
  `docs/isa.md`, "Details").
* **Logs.** CI keeps the logs of the cocotb suite, the model tests, the proofs, the mutation
  campaign, the Hardcaml equivalence proof and the FPGA build. Synthesis figures and the
  gate-level run on the Yosys netlist were produced locally and have no stored log. Lint needs
  `-Wno-DECLFILENAME` on Verilator 5.020 (one warning about a file name), and Verilator
  5.054 adds a warning that the synchronised reset is used both ways.

## AI usage

The competition rules ask for this.

* **Who did what.** The entrant chose the competition, set the goal, decided when to spend
  layout runs, set up the repository, and commissioned and compared the reviews. An AI model
  (Claude, Anthropic) wrote the architecture, the RTL, the golden model, the assembler, the
  firmware, the tests, the formal properties, the Hardcaml engine, the FPGA build, the CI and
  these documents, in chat sessions between December 3 and 10, 2026. The simulations,
  synthesis runs and proofs reported here were run in those sessions or by GitHub Actions.
* **Timeline.** December 3: first version of everything, in one session. December 4-8: the
  layout runs and their analysis, five more protocols, the reset synchroniser, review round
  1 and its fixes. December 9-10: layout run 7, the Hardcaml engine and its equivalence
  proof, the Tang Nano 20K build, review rounds 2 and 3 and the corrections they led to.
* **Why any of it can be trusted.** Not because it reads well. The RTL was accepted only
  after it matched the model on every clock, and the tests were then attacked with planted
  bugs. Each review round still found real problems the authors' own checks had missed
  (twelve, then four, then several dozen), which is the honest measure of how far
  self-checking by one author goes.
* **The reviews are by AI agents too.** Round 1 and round 3 used agents of the same kind as
  the author, started without the author's conversation and told to distrust the documents;
  round 2 used a different model. They ran their own simulations, proofs and planted bugs.
  They are separate, not independent in the way a person from outside would be, and they
  may share blind spots with the author.
* **What no person has done yet.** Nobody has run the design on hardware, and nobody outside
  has written a protocol for it by hand. `after_freeze/` was written by a review agent.
