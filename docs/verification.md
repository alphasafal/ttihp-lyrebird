# Verification

State of this document: results of the runs made on December 23 and 24, 2026 for the second version
of the hardware (each engine with its own SRAM), with the tools named below. Re-run the
commands to reproduce them; update the numbers whenever the RTL changes.

The first version (128 words of flip-flops shared by the four engines, signed off by layout
runs 7 and 8 on December 9 and 10) is on the `v1` branch with its own copy of this document.
What was learned there is kept below where it still applies, marked as such.

## The approach in seven layers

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
| 7 | The layout flow's own checks, and the gate-level netlist | Is what will be manufactured the RTL? | the `gds` workflow |

### 1. An executable specification

`tools/lyre/sim.py` is a cycle-accurate model of the whole chip in about 300 lines of Python.
One call is one clock edge. It is the specification: when the RTL and the model disagree, one
of them has a bug, and we decide which by reading `docs/isa.md`.

`tools/lyre/models.py` and `tools/lyre/usb.py` contain the outside world: a UART transmitter
and receiver, an SPI peripheral for all four modes, an I2C EEPROM with clock stretching,
controllers and devices for the other protocols, a low-speed USB host, a 10BASE-T receiver,
a Serial Wire Debug target, a JTAG test access port and a CAN node that sends. They share no
code with the chip model. Several check the
wire, not just the bytes: the UART monitor checks that every bit lasts exactly the programmed
number of clocks; `I2cTiming` measures START hold, repeated-START setup, STOP setup, SCL low,
SCL high and bus-free time against the I2C specification's minimums; the SPI controller
checks that MISO does not move while SCK is high; the USB host checks where every edge of an
answer falls and how long the answer took to start; the Ethernet receiver checks every half
bit; the SWD target checks that the host's bits are stable when it takes them and that
nobody else drives the line while it answers; the CAN node compares the bus with every bit
it sends and records the clocks on which the chip pulls the line.

`test/test_model.py` runs the firmware on the model against these devices. It needs only
Python, runs in about six minutes, and is how firmware is developed.

### 2. Lock-step

`test/test.py` runs the RTL in Icarus Verilog under cocotb with the same device models, and
the golden model runs beside it. The memories are IHP's own simulation model of the SRAM
macro. The testbench copies every bus access the host port makes into the model, steps the
model once per clock, and after every clock edge compares, for each of the four engines: pc,
the return address, r0-r3, C, timer, period, the fraction accumulator, outputs, directions,
LATE, the timing bookkeeping bits, the event history, the prescaler, the three bits that
track the memory port, both FIFO levels and both overflow bits; plus the shared flags and the
output and enable pins (all except `uo[3]`, the host port's MISO). Any difference stops the
test with the clock number and the field.

Three limits of that comparison: the host port's strobes (write, FIFO pop, memory read) are
taken from the RTL and copied into the model, so the port's own decoding is checked end to end
and by mutants rather than by comparison; the contents of the memories are not compared word
by word, so a wrong word shows only when an engine executes or loads it or the host reads it
back; and the clocks while reset is held are not compared.

So every protocol test is also an equivalence test. It is no more than that. The model was
written beside the RTL by the same author, and where both make the same mistake lock-step
stays green: the review of December 24 found four such cases (below).

The last test loads random programs into all four engines (legal encodings with random
operands, and 8% arbitrary bit patterns), with random pin activity, random host FIFO traffic,
host reads and writes of the memories while the engines run, random stops, restarts and
resets. It checks nothing but agreement.

### 3. Functional coverage

While the random test runs, the testbench records what was actually executed. Which variant:
every opcode both pinned and free-running, every ALU function, every timer operation, every
`wait` source and type, every combination of shift direction, width, shift / no-shift and
side action for both `sho` and `shi`, blocking and non-blocking `pull`, `take` and `push`,
each kind of jump, loads and stores with and without the address moving on, both pages of
the memory. And what it did: outputs rising and falling, pins being driven and released,
every branch taken and not taken, which of the two `wait` events fired, non-blocking FIFO
accesses succeeding and being refused, all FIFO fill levels from 0 to 16, both overflow bits
clear and set, a clock sat out for the memory, a period stretched by the fraction, LATE
clear and set. 217 bins. Random programs alone do not close this (they spend most of their
time in small loops), so a directed sweep runs every variant, and short sequences that set
up each state-dependent case, once on engine 0. The test fails if any bin is empty.

### 4. Mutation testing

`test/mutate.py` plants one bug at a time in a copy of the RTL (88 hand-written mutants:
off-by-one in the timer reload, a missing synchroniser stage, a wrong carry, a FIFO that is
never full, a load that also writes, a return to the wrong address, a ring of engines that
runs the other way, and so on) and runs the suite. A test suite that still passes has a
hole. It found holes, in both versions; they are listed with the results below.

`test/break_fw.py` does the same to three programs: it plants errors in `fw/can_rx.s`,
`fw/jtag.s` and `fw/swd.s`, one at a time, and requires a firmware test to fail for each. A protocol test can pass for the wrong
reason as easily as an RTL test can.

### 5. Formal

Two kinds of statement, both checked with Yosys and yosys-smtbmc (Z3).

**For every program and every memory content.** `formal/fv_engine.v` writes the engine's
timing rules a second time, from `docs/isa.md`, using only the engine's ports: when an engine
clock happens (prescaler, run, single step), when the memory is not showing an instruction
(the clock after a load or store, or a host access), when an instruction must execute, what
the bit timer and the fraction accumulator hold, what a chain is, what the memory port must
carry and where the program counter must go. With the instruction word, pins, FIFOs and host
left free on every clock, it then proves that the engine does exactly that:

* an instruction executes on the first engine clock on which it is ready and the memory is
  showing it, not earlier and not later, so a pinned instruction that is ready when the
  timer expires runs on that clock;
* time passes on every engine clock, whether or not anything executes: the timer and the
  prescaler never stop for the memory;
* two pinned instructions of a chain are at least one period apart (`PERIOD + 1` clocks, one
  more when the fraction carries), and exactly that when the second was ready in time;
* `LATE` rises if and only if a pinned instruction of a chain ran later than that, and falls
  only when the host clears it;
* the memory port carries the address of the next instruction, or of the load or store being
  executed; it writes only for a store; the next address is the right one for every kind of
  jump, call and return, and conditional branches stay in their page;
* nothing an instruction can observe changes on a clock in which none executes, except the
  register a load fills.

Base case, induction and nine cover statements (an on-time pinned instruction, a missed
tick, a late one excused by a wait, a single step, a prescaled clock, a fraction carry, a
pinned instruction late by two clocks because the host was in the memory, and so on) all
pass. `formal/run.sh` then builds 16 wrong engines and requires each to fail. The monitor
keeps its own copy of everything it reasons about (including the return address, after a
wrong engine that returned to the call itself had slipped through a version that trusted the
engine's).

**For one firmware.** `formal/fv_uart_tx.v` puts the engine RTL together with a synchronous
memory holding the assembled `fw/uart_tx.s` and an independent definition of a UART frame,
and asks the model checker whether any two data bytes, delivered by the host at any moments
(together, apart, or the second during the first frame), can produce anything other than two
cycle-exact 8N1 frames and an idle line afterwards, a missed deadline, or a frame that does
not finish within `10 x (PERIOD + 1) + 3` clocks of the moment it could start. The deadline
counts from delivery, so a firmware or engine bug that left the byte waiting in the FIFO
fails it: `formal/run.sh` plants exactly that bug (an engine that never pulls 0x42) and
requires the proof to fail, and does the same with a firmware that sends one byte and then
stops. The script exits non-zero if any proof fails, any cover is unreached, or a planted bug
is not caught. This is a bounded proof: one run per PERIOD value, deep enough for the frames
plus a window of arrival times. A cover statement confirms that complete frames are
reachable, so the proof is not vacuous.

### 6. The engine in Hardcaml, proved equal

`hardcaml/src/engine.ml` is the engine written a second time, in Hardcaml (Jane Street's
hardware language), by translating the Verilog section by section rather than by any
automatic conversion. `formal/equiv.sh` builds a miter: both engines get the same inputs from
the solver, and every output must be equal on every clock. The engine's outputs include all
of its state (program counter, return address, registers, carry, timer, period, outputs and
enables, LATE, and the debug bits that expose the prescaler, the fraction accumulator, the
step request, the event history, the timing chain and the memory-port bookkeeping), so "all
outputs equal" is an inductive invariant. A bounded check over the first 8 clocks from reset
plus a 2-step induction therefore prove the two engines equal for every input sequence,
forever. A cover statement shows the solver reaching real execution, and the script plants a
one-line difference in the Verilog (the prescaler counting down by two) and requires the
proof to fail. CI compiles the OCaml, generates the Verilog, checks it matches the committed
`hardcaml/generated/lyre_engine_hc.v`, and runs the proof. This shows the translation is
exact; it is not a second opinion on the design.

### 7. The layout flow and the gate level

The Tiny Tapeout flow synthesises, places and routes the design, checks its timing at three
corners, compares the layout with the netlist (LVS) and runs the foundry's design rules in
the precheck. Its `gl_test` job then runs the same cocotb suite on the netlist it produced,
with the foundry's cell models and IHP's model of the memory, whose contents are unknown
until written, as they will be on the chip. Lock-step is off there (the internals are gone);
the device models still check everything at the pins.

Three steps were added to the flow for the SRAM macros, all in the repository root:

* `Project.CheckMacroAbstract` stops the run unless the macro abstract in `src/macro` is the
  PDK's own, less the 16 obstruction rectangles `tools/sram_lef.py` removes, and the PDK's
  layout of the macro is byte for byte the one in which that tool found no metal there.
* `Project.PowerGridReport` prints the verdict of OpenROAD's power grid check right after
  the macros are connected (the check that counts comes after routing).
* `Project.RouteReport` prints where detailed routing left violations, and what touches
  what, so that a run that does not route explains itself in its log.

## Results (December 23 and 24, 2026)

Tools: Icarus Verilog 12.0, cocotb 2.1.0, Yosys 0.33 locally and the versions of the GitHub
runners in CI, Z3 4.8.12 locally and 4.13.3 in CI, Verilator 5.020 (lint), Python 3.13,
OCaml 5.2 with Hardcaml 0.17.

| Check | Result |
|---|---|
| Lint | Verilator `-Wall -Wno-DECLFILENAME -Wno-SYNCASYNCNET`: clean, with the SRAM macro as a black box and with the generic memory of the FPGA build |
| Firmware on the golden model | 36 of 36 tests pass. Those of the first version (UART, SPI, I2C, 1-Wire, WS2812, PS/2, Manchester, CRC, pin turnaround, deadline bound; the list is in `test/README.md`), with the I2C wire timing now checked for a 40 MHz clock: Standard mode at PERIOD 99 and Fast mode at PERIOD 26 with and without stretching, and a check that PERIOD 24 violates SCL low. New: engines as pipeline stages (a UART rate converter built from `take`); the 10BASE-T transmitter (frames of 64 to 718 bytes, back to back, link pulses); Serial Wire Debug (two tests); the USB device (three tests: enumeration and reports; errors, STALL and bus reset; a host off frequency with jitter); the CAN receiver (five tests: 40 frames back to back, each acknowledged in its slot to the clock; what is wrong is dropped and counted; 125 kbit/s to 1 Mbit/s, and senders with bits 2% shorter to 3% longer at 500 kbit/s; a host that does not read; a CAN-to-UART gateway on all four engines); a JTAG host against a TAP model that checks setup and hold; the assembler's statement of a resynchronising receiver's bit spacing, held to the model |
| RTL suite | 30 of 30 tests pass, including four protocols running at once (twice), the USB enumeration, the Ethernet transmitter, SWD, JTAG, the CAN receiver, loads, stores and calls in both pages, the fractional period, the 16-byte FIFOs and their overflow bits, bytes passed between engines, and what a host access to a memory costs its engine, measured |
| Lock-step | every engine compared on every clock of the suite (about 2.7 million clocks a run, some 700,000 of them in the random test), no mismatch. In CI the seed of the random test is the run number, so every run uses a new one |
| Functional coverage | 217 of 217 bins (what the bins do not cover: "What is not verified") |
| Mutation testing | 88 mutants: 87 killed and none alive. One cannot show in simulation (the host port taking a pin from the first synchroniser stage: there is no metastability to see; checked by reading the source). `verify` workflow, run 51441989872 (the third in a row with this result), four jobs of 22 mutants. The first campaign on this version (run 51408921158) left four alive: "What mutation testing changed", item 5 |
| Formal, all programs | `formal/fv_engine.v`: bounded check to depth 12, induction with k = 2, all nine covers reached. 16 wrong engines each fail. In CI (`verify` workflow, `formal (engine)` job, run 51441989872) and locally |
| Formal, UART TX firmware | PERIOD 1: two frames, bounded check to depth 56, for all byte pairs and all arrival times in the window: passes (13 min in CI, 36 min locally); a cover reaches two whole frames at step 48. PERIOD 2: one frame, depth 46: passes. The engine that never pulls 0x42 and the firmware that sends one byte both fail the proof, as they must (`formal (firmware)` job of the same run) |
| Hardcaml equivalence | the Hardcaml engine (`hardcaml/src/engine.ml`, 1,926 lines of generated Verilog) equals `src/lyre_engine.v`: base case over 8 clocks (77 s), induction (5 s), cover reached; the planted difference fails the proof. Compiled and proved in CI (`hardcaml` workflow, run 51418156830) and locally |
| Broken firmware | `test/break_fw.py`: 20 errors planted one at a time in `fw/can_rx.s` (the CRC not checked, the bit clock not moved by edges, an acknowledge three clocks late, a byte dropped when the FIFO is full, ...), 6 in `fw/jtag.s` (TDI moving as TCK rises, ...) and 6 in `fw/swd.s` (the line not released for the answer, a parity inverted, ...); each makes a model test fail |
| Host driver against the model | `test/test_quickstart.py`: the four demos of `fpga/README.md` run literally (UART, LED, I2C, the USB keyboard at 40.5 MHz), and the driver's CAN functions against the sending node |
| FPGA build (Tang Nano 20K) | the unchanged RTL builds with the open-source Gowin flow, the memories as block RAM: 9,081 of 20,736 LUT4 (43%), 1,288 flip-flops, 4 block RAMs; timing met at 27 MHz (maximum 42.8 MHz). With the PLL: 9,150 LUT4, timing met at 40.5 MHz (maximum 41.4 MHz). Not yet run on a board |
| Layout | runs 13, 14 and 15 passed: see "Layout runs" |
| Precheck | passed for all three |
| Gate level | run 13: the suite of that commit, 27 of 27 tests, on the netlist with the foundry's cell models and IHP's memory model (25 minutes). Run 14: the 29 tests that existed by then, among them SWD, the CAN receiver and the four same-clock cases that mutation testing asked for: 29 of 29 (36 minutes). Run 15, on `main`: all 30 RTL tests, the JTAG host among them: 30 of 30 (31 minutes). Three of the tests (`test_readback_all` and the two lock-step tests) need the RTL's internal signals and return at once on a netlist, so 24, 26 and 27 tests exercise it in the three runs. The simulation is functional, without delays: it says nothing about timing |

### What mutation testing changed

Mutation testing earned its place several times, and the history is worth keeping.

1. (Version 1.) Writing the mutant list showed two holes before anything ran: no test
   executed `halt`, and none read program memory while engine 0 ran. Both got tests.
2. (Version 1.) The first full campaign left three mutants alive that were real holes, all
   of one kind: two sides touching the same thing on the same clock, which random traffic
   almost never produces. A host register read that popped a FIFO, the priority between
   setting and clearing a flag, and a byte arriving between "empty" being reported to the
   host and the read completing. `test_host_races` was written for them. It also showed a
   flaw in the tests themselves: a wait bounded in polls rather than clocks could hang for
   hours on a broken design.
3. (Version 1.) A second full campaign found a mutant alive that the first had killed:
   "`dirm` cannot release a pin". The first kill had been luck. That is why coverage now
   records effects as well as variants, why the sweep sets up each state-dependent case, and
   why `fw/turnaround.s` exists.
4. (Version 1.) A reviewer planted 16 more; all passed the suite as it then was. Each got a
   test.
5. (Version 2.) The first campaign on the second version (88 mutants, 34 of them new) left
   four alive, and all four were holes. Two were new behaviour without a test: a load that
   is single-stepped lost its word, and clearing an overflow bit beat setting it on the same
   clock. Two had tests in the first version that no longer hit the clock that matters: a
   single step that comes due exactly when the host has the engine's memory (the old test
   moved the prescaler in steps of 32 clocks; the collision is two clocks wide), and a host
   write into a full FIFO on the clock the engine takes a byte out (the FIFOs are four times
   deeper, and random traffic no longer fills them). Each now has a test that puts the two
   events on the same clock on purpose and shows from outside that it did: the step toggles
   a pin, so the clock it ran on is visible; the FIFO test moves the pull one clock at a
   time across the write and requires the outcome to change exactly once. The same campaign
   killed a mutant listed as equivalent since the first version ("a pop moves the read
   pointer of an empty FIFO"): with `take`, the next engine can empty a FIFO on the clock
   the host pops it.
6. (Version 2, firmware.) The same idea applied to programs: `test/break_fw.py` plants 20
   errors in `fw/can_rx.s`, 6 in `fw/jtag.s` and 6 in `fw/swd.s`. The first tries showed that the test of a
   host that does not read would have missed a dropped byte at three of the four places
   where a record can meet a full FIFO (it now fills the FIFO at each of them), and that the
   JTAG test said nothing about the unused bits of a reply or the level TCK rests at.

The general lesson: a mutant killed only by the random test is not safely killed until the
coverage model has a bin that explains why.

## Layout runs (Tiny Tapeout GDS action, LibreLane, IHP sg13cmos5l, 8x4 tiles)

Run numbers count layout attempts; GitHub's run numbers are given for the second version.

### Second version (December 23 and 24)

| Run | Design and settings | Result |
|---|---|---|
| 9 (GitHub 51276424298, commit `f51920f`, 6 h, cancelled) | four SRAM macros 450 um apart along the bottom edge with logic between them; 22 power stripe pairs over each macro (`EXTEND_STRIPES_SRAM_ARRAY_EVERY_OTHER`); default routing settings; 25 ns | **Did not route.** Everything up to detailed routing took 17 minutes. Detailed routing then ran 64 iterations in 4 h 42 min and still had 601 violations (563 of them shorts, 338 on Metal4), started a second pass and was cancelled by GitHub's 6 hour limit. No setup violation on estimated wires. |
| 10 (51392533715, `cf91890`, 77 min) | macros side by side at the right of the bottom edge, 33 um apart, no cells between them; 7 stripe pairs per macro; Metal2 derated by 35% and Metal3 and Metal4 by 10% in global routing; placement density 42% | Routed: 0 violations after 8 iterations. 52.3 MHz at the slow corner. **Stopped in the IR drop report**: the power grid check calls the stripes over the macros shorted (below). |
| 11 (51392540663, `374194b`, 53 min) | as 10, placement density 34%, two global-routing cells kept clear around each macro | Routed: 0 violations after 9 iterations. 51.5 MHz. **Stopped in the IR drop report**, the same way. |
| 12 (51392548477, `db5e67d`, 60 min) | the floorplan of run 9 with the stripes and routing settings of run 10 | Routed: 0 violations after 12 iterations. 49.8 MHz. **Stopped in the IR drop report**, the same way. |
| 13 (51406643181, `5e549cc`, 54 min) | as 11, with the macro abstract of `src/macro` (below) and three passes of antenna repair | **Passed.** Routing: 0 violations after 9 iterations and after each of the three antenna passes (148, 38 and 9 diodes); no antenna violation left. No setup or hold violation at any corner: 51.5 MHz at the slow corner, 82.4 MHz typical. Power grid: every shape connected on both nets, nothing shorted; worst IR drop 0.25 mV at 9.96 mW. LVS: the circuits match. Precheck passed. Gate-level test: 27 of 27. |
| 14 (51435318735, `d037611`, 89 min) | the sources of run 13 built again, started by hand so that the tests written after run 13 run on a netlist | **Passed.** The first routing pass repeats run 13 iteration for iteration; the antenna passes differ a little and also end with 0 routing violations. 51.6 MHz at the slow corner. Power grid and LVS as in run 13. **The final antenna check lists three nets, two of them over the limit** (709 and 393 against 200, on Metal3); the flow reports "Antenna Failed" and carries on. Precheck passed (it runs no antenna rule). Gate-level test: 29 of 29. |
| 15 (51458705720, `ad6aac4` on `main`, 87 min) | the same sources once more, started by the push that made the second version `main`; the documents and the JTAG test were new | **Passed.** The log repeats run 14 in every figure: each routing iteration, the three corner frequencies (51.6 MHz slow, 82.4 MHz typical, 128.1 MHz fast), IR drop, power, and the same three antenna entries. Precheck passed. Gate-level test: 30 of 30. |

Runs 9 to 13 were made with LibreLane 3.1.0rc1. Between run 13 and run 14 the Tiny Tapeout
action moved to the 3.1.0 release and a new tool image; runs 14 and 15 used those.

What the logs show, and what they do not.

* **Why run 9 did not route is not established.** Runs 10 to 12 changed three things at once
  against it (the number of stripes over the macros, the global-routing settings, and in two
  of them the floorplan), and all three routed in under 15 iterations, also run 12 with run
  9's floorplan. So the floorplan was not the cause. The routed wire on Metal4 fell from
  323 mm in run 9 to between 171 and 202 mm; Metal4 is where the power stripes are, and run
  9 had three times as many of them over the macros. Which of the two remaining changes
  mattered was not separated, and both stay. The step `Project.RouteReport` was written for
  a run that fails like run 9; it has not had to print a map since.
* **The power grid check.** Each supply column of the macro is two pins on one track, VDD!
  below and VDDARRAY! above, 6.64 um apart, and the PDK's abstract of the macro has an
  obstruction across the gap. The power stripes of Tiny Tapeout's recipe run straight up the
  columns. The version of OpenROAD the flow has used since early December checks power
  shapes against obstructions and reports each crossing as a short (`PSM-0043`), which
  fails the net (`PSM-0069`) and with it the IR drop report: 20 crossings in runs 10 to 12,
  five VPWR stripes on each macro. There is no metal in the gaps: `tools/sram_lef.py` reads
  the macro's GDS and finds none of its 3,591 Metal4 shapes within any of the 16 gaps,
  including the 0.26 um beside each column that the abstract keeps clear everywhere else.
  `src/macro` holds the PDK's abstract without those 16 rectangles, and
  `Project.CheckMacroAbstract` rebuilds it from the PDK of every run and compares. With it,
  run 13 reports "all shapes connected" for both supply nets three minutes into the run and
  again after routing, and LVS matches. Another entry's public notes pointed to the cause
  ("AI usage").
* **Timing.** 40 MHz is the constraint. The slow corner (1.08 V, 125 C) allows 51.5 MHz
  (51.6 MHz in runs 14 and 15), the typical corner 82 MHz. The first version's limit was 47.5 MHz with a 128-word memory of
  flip-flops; the SRAM's access time (6.25 ns at the slow corner) is now a quarter of the
  clock period. Neither figure includes the pads and the Tiny Tapeout multiplexer.
* **Hold.** 2,666 hold buffers after the clock tree and none after global routing (the first
  version needed 3,623 and 3). The flow's default 0.25 ns of clock uncertainty on hold checks
  is still the reason for most of them.
* **Size.** 2,208 flip-flops; 24,633 cells in the finished layout of run 15 (24,655 in run
  13), 0.37 mm2 of standard cells and 0.18 mm2 of memory macros in a core of 1.21 mm2. The
  first version had 3,273 flip-flops and 0.49 mm2 of cells for a quarter of one of these
  memories.
* **Antennas.** Run 13 ended with none. Runs 14 and 15, made with the newer tools, end with
  three nets in the final check, two of them over the limit by the figures the log prints
  (3.5 and 2.0 times, on Metal3). The flow reports "Antenna Failed" and does not stop, and
  Tiny Tapeout's precheck runs no antenna rule. This document said until December 24 that
  the check was clean in all three runs. That was wrong: the result of run 13 was carried
  over to the later runs without reading their logs, and an independent reviewer found it.
  The next layout run gets more repair passes and a step that stops it on any antenna
  violation. (The first version's signed-off layout had eleven nets over the limit.)
* **Max-slew and max-capacitance violations** remain at every corner (94 pins at the slow
  corner, 34 typical, 28 fast in run 15), as in every run of both versions. They have not
  been examined one by one; the next run prints them.
* **Repeatability.** Runs 11 and 13 (LibreLane 3.1.0rc1) share a netlist and a placement:
  the first routing pass has the same violation count in every iteration (18,900, 8,622,
  8,230, 609, 79, 21, 16, 16, 0). Runs 14 and 15 (the 3.1.0 release) repeat that pass too
  and then differ from run 13: the three antenna-repair passes take other paths to 0
  routing violations (and leave the antenna entries above), and the slow-corner limit is 51.58 MHz where run 13 had 51.46 MHz. Between
  themselves runs 14 and 15 agree in all 1,828 result lines of their logs (violations, wire
  lengths, slacks, corner frequencies, IR drop, cell counts), apart from the order in which
  the timing corners report. So the flow repeats itself when its tools do not change, and
  the hardware passes under both versions; but the action follows a branch
  (`tt-gds-action@ttihp27a`), and it changed once during this work, between two runs made
  two hours apart. The layout that counts is the one of the last run.

Sign-off counts only for the exact revision a run built. Any change under `src/` or to
`info.yaml` needs a complete new run.

### First version (December 4 to 10)

Eight runs for the design with a 128-word flip-flop memory: five failed (setup at the slow
corner once at 16 ns; detailed routing three times, twice because the hold repair's buffers
no longer fitted and once because a second read port per engine did not; hold at the fast
corner once), an earlier revision passed as run 3, and runs 7 and 8 passed for the final
hardware at 30 ns (48.2% utilisation, 8.96 ns of slack at the slow corner, precheck and the
gate-level test passed). The table and the analysis are in this document on the `v1`
branch. What carried over: the hold margins (0.15 ns after the clock tree, plus the repair
after global routing), the habit of reading every number from the log before writing it
down, and the conclusion those runs ended with, that a denser memory was "the largest
improvement left and a hardware change".

## Reviews

The first version had three rounds of review, all by AI agents (see "AI usage" for what
that is worth): a first one that found eleven problems and led to a twelfth, a second by a
different model that found four, and a third with seven agents, each given one area and the
instruction to find faults, that found several dozen. No difference between RTL and golden
model and no bug in `src/` was found in any of them; the findings were about firmware,
tests, proofs, the host path, the layout account and the documents. The tables are in this
document on the `v1` branch. What they changed is still here: the wire-timing monitors, the
independent engine proof, the tests for same-clock collisions, the mutants a reviewer
planted, the device models that are off frequency, the driver's reset on connect, and the
habit of stating what a result does not show.

Findings of those reviews that the second version removes: 128 words and no call or data
memory; 4-byte FIFOs with no overflow flag; whole-clock periods; a USB device and 10BASE-T
"do not fit". Findings that still stand are in "What is not verified" and in
`docs/ROADMAP.md`.

### Review of December 24 (second version, commit `f927de3`)

Five reviewers, each a separate AI agent (Claude Opus 5.6) that cloned the public repository
and was given the competition's rules, one seat on an imagined selection board, and the
instruction to assume every claim false until checked. They did not see each other's work or
the author's. Their verdicts: tapeout "yes, with conditions"; hardware and verification
"borderline"; flexibility "borderline, leaning reject as presented"; protocols "credible for
the required three, self-consistent rather than conformant for USB"; and from the reviewer
who compared 51 public entries, "not selected today, about tenth". What they found, none of
it fixed at the time of writing except the wrong statements:

| | Finding | Where |
|---|---|---|
| Hardware | A period of 65,535 clocks with a fraction wraps the timer's reload value to zero: edges two clocks apart, LATE set | `src/lyre_engine.v`, the reload of `t` |
| Hardware | When the host and the next engine both remove bytes from one FIFO, the host can return a byte the engine also took and discard the next one: it shows the head at the start of a word and removes whatever is the head at its end | `src/lyre_host.v`, `pop` |
| Hardware, documents | A load or store costs two chip clocks, which is one engine clock, not two, when the prescaler is above 0; a single step that meets a host memory access advances the timer twice | `docs/isa.md` |
| Proof | The timing rule is "proved" although the first finding breaks it: the monitor repeats the RTL's 16-bit expression. The property on the next address accepts either successor of a branch, so engines whose `djnz` always jumps pass it | `formal/fv_engine.v` |
| Layout | Three antenna entries in runs 14 and 15, reported here as none; 94 slew violations nobody listed; I/O timing constrained only generically; nothing on the demo board's clock (120 MHz divided by a whole number) | above |
| Gate level | Three of the 30 tests do nothing on a netlist; no delays | above |
| USB | An ACK the host sends to another low-speed device on the same hub is taken as ours; the data toggle is not reset by SET_CONFIGURATION or CLEAR_FEATURE; GET_CONFIGURATION and GET_REPORT are refused and unknown requests accepted (a test asserts one of these errors); a packet whose two lines switch more than 75 ns apart is not recognised | `fw/usb_dev.s`, `fw/usb_rx.s`, `tools/lyre/usb.py` |
| CAN | The bit clock follows any falling edge with no limit, so a 25 ns spike can lose a frame; a start of frame exactly 11 bits after an error can be missed | `fw/can_rx.s` |
| I2C, SWD, Ethernet, PS/2 | SDA is released 25 ns after SCL falls, and data hold times are not measured by the tests; a multidrop SWD target (an RP2040) cannot be selected; the Ethernet transmitter has no carrier sense; the PS/2 receiver does not recover from a cut frame | `fw/` |
| Assembler | `.word 1, 2, 3` emits only the 1 and `.word 70000` is cut to 16 bits, both silently; data words are analysed as code; the analysis of waits takes exponential time | `tools/lyre/asm.py` |
| Timing analysis | 10 of the 23 programs get no bound from the assembler (7 have no pinned instruction, 3 are receivers that resynchronise), and nothing flags a receiver that cannot keep up: the SPI target returns wrong bytes at a 6-clock half period with no flag set | `fw/`, README |
| Flexibility | No trial in which someone who has not seen the design writes protocols for the second version; no judge of the waveforms other than the author's own models | |
| The field | The strongest other entries have run on FPGA boards against real devices and real USB hosts; one checks a program's timing on the chip and refuses to start it; another uses the same name, Lyrebird | |
| Write-up | Too long, status before substance, no page for a judge in a hurry, no command that shows a protocol in seconds, no voice of the person who entered it | README |

What held: no reviewer found a difference between the RTL and the golden model, a value
that is unknown at power-up reaching a pin, or a fault in the edited macro abstract (one
reviewer flattened the macro's layout independently and checked all 56 stripe positions).
One reviewer wrote three protocols the repository does not contain from the documents alone
(a SENT receiver, an MDIO master, and a 25-word program that records the edges of an unknown
wire and plays them back), and all three worked on the golden model.

## What is not verified

* **Sign-off is per revision.** A layout run counts only for the exact commit it built.
* **No hardware.** Nothing has run on an FPGA or on silicon. The FPGA build and the demo
  script have been checked in simulation only. USB has not met a real host, Ethernet no real
  link partner, SWD no real debug port, CAN no transceiver and no other controller.
* **The SRAM macros.** Their layout, timing and simulation model are IHP's; the model is
  what the tests run against. Nothing here checks the macro itself, and Tiny Tapeout's
  example for it says it has not been proven in silicon on this process. The way the
  macros are powered follows that example and is checked by OpenROAD's power grid check and
  by LVS, not by a simulation of the supply.
* **What the engine proof covers.** The timing of execution, the bit timer and its fraction,
  the prescaler, single step, the clocks the memory takes, LATE, the memory port and the
  next address, for every program. It does not cover what an instruction computes (the ALU,
  shifts, pins, FIFOs, flags, the value a load delivers): that rests on lock-step, coverage
  and mutation testing.
* **The firmware proof** covers two UART frames after reset at PERIOD 1 and one frame at
  PERIOD 2, not all periods and not other firmware.
* **Asynchronous behaviour.** Simulation and proofs treat pin changes as synchronous. The
  two-flop synchronisers are standard, but metastability, real input timing and reset
  without a clock are outside what was checked.
* **The host port** has no formal properties. The lock-step model takes the port's bus
  strobes from the RTL, so the port is checked end to end, by the read tests and by mutants.
  SCK faster than clk/8 and a sweep of CS/SCK phase are not tested; the frame timing
  minimums are tested with a host that is synchronous to the chip clock.
* **Same-clock collisions** between host and engine are covered for FIFOs (including the
  host and the next engine reading the same byte), flags, PERIOD, a control write on the
  clock of a `halt`, a clear of LATE on the clock it is set, a host access to a memory on
  any clock of a running program (the random test), a single step on the clock of a host
  memory access, a full FIFO pushed and popped together, a host write into a full FIFO on
  the clock of a pull, and an overflow bit cleared on the clock it is set. Others may exist
  that nobody thought of; mutation testing found four of these only on the second version.
* **Coverage is narrower than "217 of 217" sounds.** The bins are computed from the golden
  model and the sweep enumerates the same dimensions, so the model closes by construction.
  24 of the 64 shift bins are encodings that behave identically. Operand values, branch
  conditions per source, memory addresses and host-side behaviour have no bins.
* **Mutants are hand-written.** 88 is a sample, not a measure of all possible bugs.
* **Receivers other than the UART, USB and CAN ones are tested against ideal senders**:
  integer bit times in step with the chip's clock. The USB receiver is tested with the
  jitter and rate error a model generates, which is not the same as a real hub's; the CAN
  receiver with a sender that is off frequency but has no jitter, on a bus with no delay.
* **Firmware errors are planted in three programs only** (`fw/can_rx.s`, `fw/jtag.s`,
  `fw/swd.s`). The other programs, the USB device among them, have no such check.
* **Wire timing is checked for I2C, the SPI target, USB, 10BASE-T, SWD and the CAN
  acknowledge**, against the rules written into the models. Pads, slew, board capacitance
  and the analogue side of USB, Ethernet and CAN (levels, edge rates, the transformer, the
  transceiver) are not modelled.
* **The device models were written by the same author as the firmware.** A misreading of a
  specification can be in both. The first version's independent protocol review found such
  errors; the USB host, the Ethernet receiver, the SWD target and the CAN node have had no
  such review.
* **The golden model, the RTL and the Hardcaml engine are not independent.** The model
  mirrors the RTL's structure and the Hardcaml engine is a translation of it. Lock-step and
  the equivalence proof find differences between them; they cannot find a misreading all
  three share. Behaviour the written ISA left open was defined by the model (now listed in
  `docs/isa.md`, "Details").
* **Logs.** CI keeps the logs of the cocotb suite, the model tests, the proofs, the mutation
  campaign, the FPGA build and the layout runs. Synthesis figures from `syn/run.sh` and the
  local gate-level run were produced locally and have no stored log.

## AI usage

The competition rules ask for this.

* **Who did what.** The entrant chose the competition, set the goal, decided when to spend
  layout runs and when to go for a second version of the hardware, set up the repository,
  and commissioned and compared the reviews. An AI model (Claude, Anthropic) wrote the
  architecture, the RTL, the golden model, the assembler, the firmware, the device models,
  the tests, the formal properties, the Hardcaml engine, the layout configuration and its
  extra steps, the FPGA build, the CI and these documents, in chat sessions between December 3 and 23, 2026. The
  simulations, synthesis runs and proofs reported here were run in those sessions or by
  GitHub Actions.
* **Timeline.** December 3: first version of everything, in one session. December 4-8: the
  layout runs and their analysis, five more protocols, the reset synchroniser, review round
  1 and its fixes. December 9-10: layout runs 7 and 8, the Hardcaml engine and its
  equivalence proof, the Tang Nano 20K build, review rounds 2 and 3 and the corrections they
  led to. December 23: the second version (a memory per engine, calls, fractional periods,
  bytes between engines), the USB device, the 10BASE-T transmitter, the SWD and JTAG hosts,
  the CAN receiver, the port of the proofs, the mutants and the Hardcaml engine, and the layout
  runs for it. December 24: a review of the second version by five agents on another
  model (Claude Opus 5.6), started by the entrant, and the corrections it led to.
* **Why any of it can be trusted.** Not because it reads well. The RTL was accepted only
  after it matched the model on every clock, and the tests were then attacked with planted
  bugs. Each review round of the first version still found real problems the authors' own
  checks had missed (twelve, then four, then several dozen), which is the honest measure of
  how far self-checking by one author goes, and the second version has not had that yet.
* **The reviews are by AI agents too.** Round 1 and round 3 used agents of the same kind as
  the author, started without the author's conversation and told to distrust the documents;
  round 2 used a different model. They ran their own simulations, proofs and planted bugs.
  They are separate, not independent in the way a person from outside would be, and they
  may share blind spots with the author.
* **What came from other people's public work.** The way the SRAM macros are powered is
  Tiny Tapeout's example (`ttihp-cmos5l-sram-example`, with Ken Pettit's plugin credited
  there). That the power grid check of the current flow rejects stripes over the macro's
  obstruction, and that a macro abstract without the obstruction in the gaps is the way
  through, was learned from the public notes of another entry (`jeddfadhley/
  protocol-emulator-asic`, `src/pdn_cfg.tcl`); the tool here that makes and checks the
  abstract was written for this project. The routing settings that made the layout converge
  (`GRT_LAYER_ADJUSTMENTS`, the macro halo) are the ones that entry and
  `MarcosAsh/protocol-emulator` use.
* **What no person has done yet.** Nobody has run the design on hardware, and no person
  outside has written a protocol for it. `after_freeze/` was written by a review agent, and
  so were the three programs of the review of December 24.
