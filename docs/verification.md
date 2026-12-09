# Verification

State of this document: results of the runs made on December 3-8, 2026 with the tools named
below. Re-run the commands to reproduce them; update the numbers whenever the RTL changes.

## The approach in five layers

The RTL was generated quickly (see "AI usage"), so nothing in it is trusted because it looks
right. Each layer below checks the layer before it from a different direction.

| # | Layer | Question it answers | Command |
|---|---|---|---|
| 1 | Golden model + independent device models | Is the firmware right? | `python3 test/test_model.py` |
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

**For every program.** `src/lyre_engine.v` ends with a block of properties (under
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
forever. The first attempt at the invariant was wrong (it allowed a wrapped 17-bit sum); the
induction step found the unreachable state and the invariant was strengthened.

**For one firmware.** `formal/fv_uart_tx.v` puts the engine RTL together with the assembled
`fw/uart_tx.s` and an independent definition of a UART frame, and asks the model checker
whether any data byte, delivered by the host at any moment, can produce anything other than a
cycle-exact 8N1 frame, a missed deadline, or a frame that does not finish within
`10 x (PERIOD + 1) + 3` clocks of the moment the host delivered the byte. The deadline counts
from delivery, so a firmware or engine bug that left the byte waiting in the FIFO fails it:
`formal/run.sh` plants exactly that bug (an engine that never pulls 0x42) and requires the
proof to fail. The script exits non-zero if any proof fails, any cover is unreached, or the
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

## Results (December 8, 2026)

Tools: Icarus Verilog 12.0, cocotb 2.1.0, Yosys 0.33, Z3 4.8.12, Verilator 5.020 (lint),
Python 3.13.

| Check | Result |
|---|---|
| Lint | Verilator `-Wall`: clean |
| Firmware on the golden model | 19 of 19 tests pass. UART TX bit-exact from 2 to 200,000 clocks per bit (with the prescaler); UART RX including a dropped bad frame, back-to-back frames with no idle time at 8, 16 and 286 clocks per bit (and a check that 4 fails without an idle bit); SPI controller modes 0-3; SPI target to 8 clocks per SCK half period with MISO stable while SCK is high (and a check that 6 is not reliable); I2C controller write, repeated start, read, NAK, absent device, with and without clock stretching, and wire timing within the I2C minimums at Standard mode (PERIOD 82) and Fast mode (PERIOD 21) with and without stretching (and a check that PERIOD 20 violates SCL low); I2C target ignoring another address, write, repeated start, read with NAK and a transfer after it, NAK of a byte the full FIFO refused and recovery; 1-Wire reset/presence, write, read, empty bus; WS2812 pulse widths and exact bit period; PS/2 with a parity error dropped; Manchester transmit on the exact half-bit grid, and receive with the transmitter's bit period 10% shorter or longer (clock recovery); pin turnaround; CRC-16/USB check value 0xB4C8; deadline bound |
| RTL suite | 13 of 13 tests pass (about 100 s), including four protocols running at once (twice), the I2C target with FIFO overflow, I2C wire timing checked at Fast mode, UART back-to-back frames, a single step landing inside a program read-back, and FIFO reads abandoned part-way |
| Lock-step | about 760,000 clocks in one run of the suite, every engine compared on every clock, no mismatch. The random test alone: 348,055 clocks, 144,602 instructions executed. Seeds 1-4 of the random test were also run during development, each about 330,000 clocks |
| Functional coverage | 171 of 171 bins |
| Mutation testing | 38 mutants, full campaign on the final code: 37 killed, 0 survived, 1 equivalent (a redundant guard in the FIFO: nothing in the design can pop an empty FIFO) |
| Formal, all programs | 10 assertions in `lyre_engine`: bounded check to depth 12 and induction (k = 2) both pass |
| Hardcaml equivalence | the Hardcaml engine (`hardcaml/src/engine.ml`, 1,676 lines of generated Verilog) equals `src/lyre_engine.v`: base case over 8 clocks (24 s), induction (1 s), cover reached; the planted difference fails the proof. Compiled and proved in CI, and the proof repeated locally on the generated Verilog |
| FPGA build (Tang Nano 20K) | the unchanged RTL builds with the open-source Gowin flow: 9,361 of 20,736 LUT4 (45%), 1,841 flip-flops (11%), the program memory in 144 small RAMs, all 26 pins placed; timing met at 27 MHz (maximum 36.8 MHz). Not yet run on a board |
| Formal, UART TX firmware | PERIOD = 1 to depth 36 (5 min) and PERIOD = 2 to depth 46 (14 min): pass for all 256 bytes and all arrival times in the window, frame finished within 10 x (PERIOD + 1) + 3 clocks of delivery; cover reached (a complete frame by step 27); the planted 0x42 bug fails the proof (2 min), and `formal/run.sh` exits 1 if the solver is broken |
| Synthesis (Yosys, IHP sg13cmos5l) | 16,600 cells, 3,273 flip-flops, no latches, 0.402 mm2 of cells = 33% of the 1724 x 711 um tile (December 8); longest logic path 6.2 ns (typical) and 9.7 ns (slow corner) before wiring (ABC estimates, December 3). Layout results below |
| Gate level | 13 of 13 tests pass on the December 8 Yosys netlist with the IHP cell models (9 min; the random lock-step test has no golden model to compare with there). The `gl_test` action runs them on the real hardened netlist |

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

| Run | Design | Result |
|---|---|---|
| 1 (Dec 4, 3 h 40 min) | as above, `CLOCK_PERIOD` 16 ns | Placed and routed: 42% utilisation, 65% global-routing demand, routing DRC, Magic DRC and LVS clean, no hold violations. **Failed: setup violations at the slow corner** (1.08 V, 125 C). Typical and fast corners met timing at 62.5 MHz. Max-slew and max-capacitance warnings at all corners. |
| 2 (Dec 4, 45 min) | fetch both successors one clock early (two memory read ports per engine), 20 ns | Logic depth at the slow corner fell from 9.7 to 5.8 ns (Yosys/ABC estimate), but the extra read ports took wire length from 4.3 m to 7.4 m and routing demand to 116% (Metal3 168%). **Failed: detailed routing could not connect the design.** |
| 3 (Dec 4, 5 h 6 min) | design of run 1, `CLOCK_PERIOD` 30 ns | **Passed.** 47.7% utilisation after timing repair, 65% global-routing demand, 4.3 m of wire. No setup or hold violations at any corner; routing DRC, Magic DRC and LVS clean. The official gate-level test (`gl_test`, on the hardened netlist) passed. Tiny Tapeout precheck passed. Max-slew and max-capacitance warnings at all corners (warnings, not errors; worth cleaning up). |
| 4 (Dec 7, 2 h 31 min) | run 3 plus a reset synchroniser (2 flip-flops), 30 ns | **Failed: hold.** 29 violations at the fast corner (1.32 V, -40 C) and 1 at typical, all register to register. Setup met at every corner; routing DRC, Magic DRC and LVS clean; precheck and gate-level test did not run. |
| 5 (Dec 8, 42 min) | review fixes (below) and `PL_RESIZER_HOLD_SLACK_MARGIN` 0.1 -> 0.3 ns, 30 ns | **Failed: detailed routing.** The larger margin made the repair insert 7,529 hold buffers (3,318 in run 4): utilisation 53.5%, wire 5.4 m, Metal3 at 104% of its routing capacity (74% in run 4). |
| 6 (Dec 8, 1 h 23 min) | same design; margin 0.15 ns before routing, plus the hold repair after global routing (`RUN_POST_GRT_RESIZER_TIMING`, margin 0.05 ns) | **Failed: detailed routing** (a net whose global route was left broken). Hold is solved: 3,548 buffers before routing and **no hold violation left after global routing**. But the wiring did not fit: 5.3 m of wire, Metal3 at 103% of capacity. |

Runs 5 and 6 share a netlist and, up to the hold repair, a placement. That placement needs about
25% more wire than runs 3 and 4 (5.3 m against 4.0-4.3 m) for the same cell area, and the
placer's own congestion estimate was nearly three times run 4's (overflow 321 against 118).
So the routing failures of runs 5 and 6 come mostly from placement, not from hold buffers: the
small RTL changes of the review sent the placer to a worse solution. Horizontal wires can only
use Metal3 here, and Metal3 is the layer that overflows. Next change: a lower placement target
density (`PL_TARGET_DENSITY_PCT` 60 -> 50) to spread the cells, keeping run 6's hold settings.

| 7 (Dec 9) | run 6 with placement target density 50% (was 60%) | Pending. |

Why run 4 failed, from its log. Before repair, 3,148 of the 3,272 flip-flops had a hold
violation at the fast corner (worst -0.137 ns): many paths are one flip-flop straight into
another (shift registers, the program memory's write data), and the clock tree's skew at the
fast corner is larger than those paths. The post-clock-tree repair inserted 3,318 delay
buffers and reached +0.100 ns, the margin it was asked for. No repair step runs after routing
in this flow by default, so the margin is all there is to absorb what the real wires change,
and in run 4 it was not enough for 29 paths. Run 3 had the same picture (3,144 endpoints,
3,285 buffers, same margin) and came out just positive. The reset synchroniser is not the
cause. Why almost every flip-flop needs a buffer: the flow's constraints add 0.25 ns of clock
uncertainty to every hold check, more than a flip-flop-to-flip-flop path takes at the fast
corner. So each extra 0.1 ns of margin costs about 2,000 buffers, which is why run 5's 0.3 ns
did not route. Run 6 uses a little more margin (0.15 ns) and turns on the repair after global
routing, which sees estimates of the real wires and only has to fix the few paths they push
over. The clock period does not enter a hold check, so it stays at 30 ns. Sign-off counts only for the exact revision the run built: precheck and
`gl_test` must pass on run 5 too.

What the runs taught us: the clock is set by one loop, "read the 128-word program memory,
execute, choose the next pc", and in flip-flop memory the wires of that read dominate.
Breaking the loop with more read ports costs more routing than the 8x4 tile has. The way to
win speed back is a denser memory with shorter wires (latches or an SRAM macro), not more
ports. The prefetch work is not lost: its tests (host writes landing on the clock an
instruction is fetched, executed, or stalled on) stay in the suite, and they found two weak
spots in the existing tests along the way.

## Independent review (December 8, 2026)

A separate reviewer was given the repository and asked to break it, judging it against the
competition criteria and checking every claim. It reported eleven findings, each with a
reproduction. All eleven were reproduced here before anything was changed, and each fix comes
with a test that fails on the old code. Writing those tests found a twelfth bug.

| # | Finding | Fix | Test that now guards it |
|---|---|---|---|
| B1 | Run 4 failed hold at the fast and typical corners | hold repair margin 0.1 -> 0.3 ns; analysis in "Layout runs" | layout run 5, with precheck and `gl_test` |
| B2 | A single step that was waiting for the prescaler could land while the host read program memory, which borrows engine 0's fetch port: the engine executed the word the host was reading | engine 0 is frozen while it lends the port; the pending step waits | `test_host_port_corner_cases` (8 prescaler phases, lock-step); 2 new mutants |
| B3 | The assembler's bound is about reaching an `@` instruction in time; a pinned `wait` can still run late if its event is late, and a short `djnz` loop was reported as unbounded | `lyre-as` lists pinned instructions that wait for the outside world and says "cannot bound" instead of "unbounded"; the guarantee is now stated in terms of readiness (above and in `architecture.md`) | - |
| B4 | I2C controller: START hold, repeated-START setup and STOP setup were one tick (2.5 us at Standard mode, minimum 4.0-4.7 us); after clock stretching SCL high could be one tick; Fast mode SCL low was 1.27 us (minimum 1.3) | two ticks for each, the high phase timed from the moment SCL is seen high, Fast mode at PERIOD 21 (363 kHz) | `test_i2c_wire_timing`, `test_i2c` (RTL), with the new `I2cTiming` monitor |
| B5 | I2C target acknowledged a byte its full FIFO had dropped | the byte is NACKed; the target waits for the next START | `test_i2c_target_nacks_when_full`, `test_i2c_target` (RTL) |
| B6 | The UART proof's deadline started when the byte left the FIFO, so an engine that never took the byte passed | the deadline starts at delivery | `formal/run.sh` plants that bug and requires the proof to fail |
| B7 | `formal/run.sh` exited 0 when the solver reported failure | the script checks each solver's status and every cover | - |
| B8 | `rel` cannot release an open-drain pin whose output is 0 | documented: on an open-drain slot `set` releases and `clr` pulls low; `drv`/`rel` are for push-pull | `docs/isa.md` |
| B9 | UART RX lost back-to-back frames at 4 clocks per bit | start bit found by level; back-to-back frames verified from 8 clocks per bit, and at 4-7 an idle bit is needed (documented) | `test_uart_rx_back_to_back`, `test_uart` (RTL) |
| B10 | SPI target changed MISO while SCK was high (mode 0 changes on the falling edge) | first bit on select, the rest on the falling edge | `test_spi_target` and `test_four_more_protocols` check MISO stability |
| B11 | A host FIFO read abandoned after the first data bit lost the byte | the FIFO is popped on the word's last bit | `test_host_port_corner_cases` (reads cut at 1, 4 and 15 data bits); mutant updated |
| N1 | (found while writing the B5 test) the I2C target treated the controller's final NAK as an ACK and kept transmitting, so it ignored the next transfer: `tst` set C, then a `wait` overwrote C before the branch | branch before the wait | `test_i2c_target` (model and RTL) now runs a transfer after the read |

Documentation claims the review found overstated were corrected at the same time: the protocol
count, the lock-step wording above, the Manchester tolerance, the WS2812 part revision, the
layout status and the utilisation figure.

## What is not verified

* **Sign-off is per revision.** Only run 3's revision has a complete pass (GDS, precheck,
  gate level). The current revision is waiting on run 5.
* **No hardware.** Nothing has run on an FPGA or on silicon. The host-port pin choice for the
  demo board comes from reading the board firmware's pin map and has not been tried.
* **Asynchronous behaviour.** Simulation and proofs treat pin changes as synchronous. The
  two-flop synchronisers are standard, but metastability and real input timing are outside
  what was checked.
* **The host port is covered less deeply** than the engines. The lock-step model takes the
  host port's bus strobes from the RTL, so the port itself is checked only end to end (every
  test goes through it) and by the mutants in `lyre_host.v`. It has no formal properties.
  Reads abandoned part-way through a word are tested; SCK faster than clk/8 and an
  exhaustive sweep of CS/SCK phase are not.
* **Same-clock collisions** between the host and an engine are covered for FIFOs, flags and
  PERIOD. A control write landing on the same clock as a `halt` is specified in the model but
  not deliberately tested.
* **Bounded firmware proof.** The UART proof covers the stated PERIOD values and depth, not
  all periods and not other firmware.
* **Mutants are hand-written.** 38 mutants is a sample, not a measure of all possible bugs.
* **Wire timing is checked for I2C and the SPI target only.** The other protocols are
  checked at the bit level (bit lengths, pulse widths) but not against a full electrical
  timing table, and pads, slew and board capacitance are not modelled.
* **The golden model and the RTL have the same author.** Lock-step finds differences between
  them; it cannot find a misunderstanding they share. The independent device models and the
  written ISA are the defence against that, and they only cover the protocols tested.

## AI usage

The competition rules ask for this. Keep this section accurate as the project evolves.

* The first version of everything in this repository (architecture, RTL, golden model,
  assembler, firmware, tests, formal properties, documents) was produced on December 3, 2026
  in one session with Claude (Anthropic), working from the competition page and the Tiny
  Tapeout template. Simulation, synthesis and formal runs reported above were executed in that
  session.
* What made that trustworthy enough to build on is the method above, not the tool: the RTL
  was only accepted after it matched an independently structured model on every clock,
  survived mutation testing, and the central timing claim was proved. Mutation testing and the
  induction proof each caught a real mistake in the first draft of the tests and of the
  invariant.
* December 4-8, also with Claude: the layout runs and their analysis, four more protocols
  (WS2812, 1-Wire, SPI target, PS/2) and Manchester with clock recovery, the reset
  synchroniser, and the fixes from the independent review.
* The independent review above was done by a separate AI agent working from the repository
  and a brief that asked it to check every claim and to treat the authors' description as a
  claim to verify; it ran its own simulations and proofs on a temporary branch, which was
  deleted afterwards. Every finding was reproduced before it was fixed.
* (Add here: what the team wrote, changed, reviewed and rejected, and which tools were used
  for it.)
