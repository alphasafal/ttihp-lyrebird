# Verification

State of this document: results of the runs made on December 3-7, 2026 with the tools named
below. Re-run the commands to reproduce them; update the numbers whenever the RTL changes.

## The approach in five layers

The RTL was generated quickly (see "AI usage"), so nothing in it is trusted because it looks
right. Each layer below checks the layer before it from a different direction.

| # | Layer | Question it answers | Command |
|---|---|---|---|
| 1 | Golden model + independent device models | Is the firmware right? | `python3 test/test_model.py` |
| 2 | RTL against device models, golden model in lock-step | Is the RTL the golden model? | `cd test && make` |
| 3 | Functional coverage | Did the random tests go everywhere? | part of 2 |
| 4 | Mutation testing | 36 mutants, full campaign on the final code: 35 killed, 0 survived, 1 equivalent (a redundant guard in the FIFO: nothing in the design can pop an empty FIFO) |
| 5 | Formal proof | Is the timing guarantee true for all programs? | `sh formal/run.sh` |

Plus a synthesis check: the same protocol tests on the gate-level netlist.

### 1. An executable specification

`tools/lyre/sim.py` is a cycle-accurate model of the whole chip in about 220 lines of Python.
One call is one clock edge. It is the specification: when the RTL and the model disagree, one
of them has a bug, and we decide which by reading `docs/isa.md`.

`tools/lyre/models.py` contains the outside world: a UART transmitter and receiver, an SPI
peripheral for all four modes, and an I2C EEPROM with clock stretching. They share no code
with the chip model. The UART monitor does more than decode: it checks that every bit lasts
exactly the programmed number of clocks, so "cycle-exact" is tested, not claimed.

`test/test_model.py` runs the firmware on the model against these devices. It needs only
Python, runs in under a minute, and is how firmware is developed.

### 2. Lock-step

`test/test.py` runs the RTL in Icarus Verilog under cocotb with the same device models, and
the golden model runs beside it. The testbench copies every bus access the host port makes
into the model, steps the model once per clock, and after every clock edge compares, for each
of the four engines: pc, r0-r3, C, timer, period, outputs, directions, LATE, the timing
bookkeeping bits, the event history, the prescaler and both FIFO levels; plus the shared flags
and all 24 pins. Any difference stops the test with the clock number and the field.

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

`test/mutate.py` plants one bug at a time in a copy of the RTL (35 hand-written mutants:
off-by-one in the timer reload, a missing synchroniser stage, a wrong carry, a FIFO that is
never full, and so on) and runs the suite. A test suite that still passes has a hole.

It found holes; they are listed with the results below.

### 5. Formal

Two different kinds of statement, both checked with Yosys and yosys-smtbmc (Z3).

**For every program.** `src/lyre_engine.v` ends with a block of properties (under
`` `ifdef FORMAL``). The instruction input, the pins, the FIFOs and the host are left
completely unconstrained, so a proof covers every program that could ever be loaded:

* an `@` instruction never executes while the timer is non-zero;
* an `@` instruction that was already waiting when the timer expired executes exactly
  `PERIOD + 1` engine clocks after the previous one;
* one that arrives after the timer expired executes later than that, never earlier;
* `LATE` rises if and only if a chained `@` instruction executed behind its tick;
* nothing an instruction can observe (pc, registers, C, outputs, directions) changes on a
  clock in which no instruction executes.

These pass a bounded check from reset and the induction step, which together make them hold
forever. The first attempt at the invariant was wrong (it allowed a wrapped 17-bit sum); the
induction step found the unreachable state and the invariant was strengthened.

**For one firmware.** `formal/fv_uart_tx.v` puts the engine RTL together with the assembled
`fw/uart_tx.s` and an independent definition of a UART frame, and asks the model checker
whether any data byte, delivered by the host at any moment, can produce anything other than a
cycle-exact 8N1 frame, a missed deadline, or a frame that does not finish on time. This is a
bounded proof: one run per PERIOD value, deep enough for a whole frame plus a window of
arrival times. A cover statement confirms that complete frames are reachable, so the proof is
not vacuous.

### Synthesis and gate level

`syn/run.sh` synthesises the design with Yosys to the IHP sg13cmos5l cells. The protocol
tests were then run on that netlist with the foundry's cell models (lock-step is off there,
because the internals are gone; the device models still check everything at the pins).

Caveats: this is a Yosys netlist, not the netlist the Tiny Tapeout flow produces, and the
cell models had to be patched locally because Icarus Verilog 12 does not drive the delayed
nets of negative timing checks. The `gl_test` GitHub action is the real gate-level check.

## Results (December 3, 2026)

Tools: Icarus Verilog 12.0, cocotb 2.1.0, Yosys 0.33, Z3 4.8.12, Verilator 5.020 (lint),
Python 3.13.

| Check | Result |
|---|---|
| Lint | Verilator `-Wall`: clean |
| Firmware on the golden model | 16 of 16 tests pass. UART TX bit-exact from 2 to 200,000 clocks per bit (with the prescaler); UART RX including a dropped bad frame; SPI controller modes 0-3; SPI target to 8 clocks per SCK half period (and a check that 6 fails); I2C controller write, repeated start, read, NAK, absent device, with and without clock stretching; I2C target ignoring another address, write, repeated start, read with NAK; 1-Wire reset/presence, write, read, empty bus; WS2812 pulse widths and exact bit period; PS/2 with a parity error dropped; Manchester transmit on the exact half-bit grid, and receive from a transmitter 10% fast or slow (clock recovery); pin turnaround; CRC-16/USB check value 0xB4C8; deadline bound |
| RTL suite | 12 of 12 tests pass (93 s), including four new protocols running at once, the I2C target, and Manchester with a 7% clock error |
| Lock-step | about 720,000 clocks in one run of the suite, every engine compared on every clock, no mismatch. The random test alone: 348,069 clocks, 142,428 instructions executed. Seeds 1-4 of the random test were also run during development, each about 330,000 clocks |
| Functional coverage | 171 of 171 bins |
| Mutation testing | 36 mutants, full campaign on the final code: 35 killed, 0 survived, 1 equivalent (a redundant guard in the FIFO: nothing in the design can pop an empty FIFO) |
| Formal, all programs | 10 assertions in `lyre_engine`: bounded check to depth 12 and induction (k = 2) both pass |
| Formal, UART TX firmware | PERIOD = 1 to depth 36 (4 min) and PERIOD = 2 to depth 46 (13 min): pass for all 256 bytes and all arrival times in the window; cover reached (a complete frame by step 27) |
| Synthesis (Yosys, IHP sg13cmos5l) | 17,258 cells, 3,272 flip-flops, no latches, 0.406 mm2 of cells = 33% of the 1724 x 711 um tile; longest logic path 6.2 ns (typical) and 9.7 ns (slow corner) before wiring (ABC estimates). Layout results below |
| Gate level | all pin-level tests pass on the Yosys netlist with the IHP cell models (the `gl_test` action runs them on the real hardened netlist) |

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
| 4 (Dec 7) | run 3 plus a reset synchroniser (2 flip-flops), 30 ns | In progress (started December 7, 06:42 UTC). |

What the runs taught us: the clock is set by one loop, "read the 128-word program memory,
execute, choose the next pc", and in flip-flop memory the wires of that read dominate.
Breaking the loop with more read ports costs more routing than the 8x4 tile has. The way to
win speed back is a denser memory with shorter wires (latches or an SRAM macro), not more
ports. The prefetch work is not lost: its tests (host writes landing on the clock an
instruction is fetched, executed, or stalled on) stay in the suite, and they found two weak
spots in the existing tests along the way.

## What is not verified

* **No place and route.** The Tiny Tapeout GDS flow and precheck have not been run. Area and
  timing are pre-layout estimates.
* **No hardware.** Nothing has run on an FPGA or on silicon. The host-port pin choice for the
  demo board comes from reading the board firmware's pin map and has not been tried.
* **Asynchronous behaviour.** Simulation and proofs treat pin changes as synchronous. The
  two-flop synchronisers are standard, but metastability and real input timing are outside
  what was checked.
* **The host port is covered less deeply** than the engines. The lock-step model takes the
  host port's bus strobes from the RTL, so the port itself is checked only end to end (every
  test goes through it) and by the mutants in `lyre_host.v`. It has no formal properties, and
  malformed frames (CS released mid-word, SCK faster than clk/8) are not tested.
* **Same-clock collisions** between the host and an engine are covered for FIFOs, flags and
  PERIOD. A control write landing on the same clock as a `halt` is specified in the model but
  not deliberately tested.
* **Bounded firmware proof.** The UART proof covers the stated PERIOD values and depth, not
  all periods and not other firmware.
* **Mutants are hand-written.** 35 mutants is a sample, not a measure of all possible bugs.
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
* (Add here: what the team wrote, changed, reviewed and rejected after that date, and which
  tools were used for it.)
