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
| 5 | Formal proof | Is the engine the instruction table, with its timing, for all programs? Can the host and an engine get the same byte? Does one firmware meet its spec? | `sh formal/run.sh` |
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

`test/mutate.py` plants one bug at a time in a copy of the RTL (94 hand-written mutants:
off-by-one in the timer reload, a missing synchroniser stage, a wrong carry, a FIFO that is
never full, a load that also writes, a return to the wrong address, a ring of engines that
runs the other way, and so on) and runs the suite. A test suite that still passes has a
hole. It found holes, in both versions; they are listed with the results below.

`test/break_fw.py` does the same to five programs: it plants errors in `fw/usb_dev.s`,
`fw/usb_rx.s`, `fw/can_rx.s`, `fw/jtag.s` and `fw/swd.s`, one at a time, and requires a
firmware test to fail for each. A protocol test can pass for the wrong reason as easily as
an RTL test can.

### 5. Formal

Three kinds of statement, checked with Yosys, yosys-smtbmc (Z3) and the ABC that comes with
Yosys.

**The engine, for every program and every memory content, forever.** `formal/fv_engine.v` is
a reference engine: the table of `docs/isa.md` written out one line per mnemonic, and the
timing rules of `docs/architecture.md`, using only the engine's ports. The instruction word,
the pins, the FIFOs and the host are free on every clock. The proof says that on every clock
the engine has the reference's program counter, return address, four registers, C, pin
values and directions, PERIOD, timer and LATE, and the reference's FIFO strobes and data,
flag strobes, halt, memory address, write enable and write data. From that follows what each
instruction computes, which way each branch goes and when each instruction runs, for all
programs.

Until December 24 this file was a monitor of the timing rules only, and in one place it
repeated the engine's own expression: the 16-bit timer reload. A period of 65,536 clocks
with a fraction that carried wrapped to 0 in both, and "two pinned instructions are PERIOD + 1
clocks apart" was proved for a case in which they were 2 apart. The review of that day found
it by reading. A reference that copies cannot find anything, so the rules about time are now
stated a second time, as counts, in arithmetic that cannot wrap:

* (A) two pinned instructions of a chain are at least `PERIOD + 1` engine clocks apart, and
  exactly that when the second was ready in time; one more when the fraction carries, never
  at `PERIOD` 0xFFFF. An 18-bit counter against a 17-bit sum; and, from outside, the engine's
  own timer after a reload plus one equals that sum;
* (B) the timer shows the engine clocks left to the tick and stops at zero;
* (C) `LATE` rises if and only if a pinned instruction of a chain ran later than (A), and
  falls only when the host clears it;
* (D) a stopped engine does nothing, and one step request buys one engine clock, never two
  (the old rule let a step that met a host access to the memory count twice; the engine and
  the old monitor agreed on that, too);
* (E) with no prescaler and the engine left running, engine clocks are chip clocks;
* (F) the clock after a load, a store or a host access to the memory executes nothing, and
  time passes in it.

Writing the reference from the documents instead of from the RTL also showed where the
documents were wrong or silent: `lfsr` was listed among the instructions that write C (it
reads C); a load or store costs one engine clock, not two, on an engine with a prescaler;
nothing said what the encodings the table leaves out do. `docs/isa.md` now says.

It is proved by induction (from reset, and from any state in which engine and reference
agree, one clock on), and 15 cover statements show that the situations it speaks of occur.
`formal/wrong.py` then puts 89 wrong engines through the same proof and requires each to
fail: every planted error of the mutation list that is in the engine (46), and 43 more, one
or two for every row of the instruction table, among them the three the review planted and
the old proof accepted (a `djnz` that always jumps, a `jz` that never does, a `pld` that does
nothing).

**The host port, for every sequence on the SPI pins, forever.** `formal/fv_fifo_read.v`
takes the host port and one unit as they are in the chip, cuts the engine out (its outputs
are free, so it pushes what and when it likes), leaves CSn, SCK and MOSI free on every clock
(any frame, frames given up half-way, SCK as fast as the clock) and lets the next engine ask
for a byte whenever it likes. A second SPI decoder, written from the frame format in
`docs/architecture.md`, then says of the read of an output FIFO: the 16 bits the host
receives are the FIFO's state and head at the falling edge before the word's first bit; on
the word's last bit the host removes a byte if and only if it was shown one, and it is that
byte; in between the next engine gets nothing and the byte stays; the host removes a byte at
no other time, and the next engine is held back at no other time; and the bytes are counted:
on every clock the FIFO holds what it held, plus one the engine pushed, minus one that went
to the host or to the next engine. Before December 24 the host removed whatever was at the
head by the end of the word; an engine that took the byte in between got the same byte as
the host and the next byte was lost. The proof is by induction; ABC checks the first 300
clocks from reset a second time and finds, from reset, each of the five situations the
proof speaks of (a byte received, "empty" reported while a byte arrives, the next engine
asking during a read, two bytes in one frame, a read given up). 19 wrong host ports, units
and FIFOs must fail it, the first being the hardware as it was.

What these two proofs do not cover: "What is not verified".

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
| Firmware on the golden model | 44 of 44 tests pass. Those of the first version (UART, SPI, I2C, 1-Wire, WS2812, PS/2, Manchester, CRC, pin turnaround, deadline bound; the list is in `test/README.md`), with the I2C wire timing now checked for a 40 MHz clock: Standard mode at PERIOD 99 and Fast mode at PERIOD 26 with and without stretching, and a check that PERIOD 24 violates SCL low. New: engines as pipeline stages (a UART rate converter built from `take`); the 10BASE-T transmitter (frames of 64 to 718 bytes, back to back, link pulses); Serial Wire Debug (two tests); the USB device (three tests: enumeration and reports; errors, STALL and bus reset; a host off frequency with jitter); the CAN receiver (five tests: 40 frames back to back, each acknowledged in its slot to the clock; what is wrong is dropped and counted; 125 kbit/s to 1 Mbit/s, and senders with bits 2% shorter to 3% longer at 500 kbit/s; a host that does not read; a CAN-to-UART gateway on all four engines); a JTAG host against a TAP model that checks setup and hold; the assembler's statement of a resynchronising receiver's bit spacing, held to the model; and after the review of December 24: the USB device's standard requests and a second device on the hub, the USB receiver with its two lines up to 150 ns apart, the CAN receiver with spikes inside recessive bits and a frame at every distance from a broken one, the controller's own data hold time on I2C (300 ns), and the assembler (lists of data words, data kept out of the timing analysis, and its figure for how fast a program's inputs may change); and `fw/mimic.s`, which hears edges 6 to 65,535 engine clocks apart and says them again exact to the clock, also with a prescaler, loses edges 5 apart as its header says, and replays a UART frame that the UART monitor reads. Two tests came with the blind trial: the deadline analysis follows a return to its own call (the reproductions of the trial, and the bound of `fw/swd.s`, 8, exact on the model: never late at 8, late at 7), and the assembler's figures for inputs hold on the model (while the CAN, USB and SPI target tests run, the instructions between two waits never take more clocks than the figure, never fewer than the floor, and the figure is reached exactly at six waits) |
| Blind trial | six protocols that are not in the repository (NEC infrared remote, NES controller, DMX512, a Modbus RTU server, MDIO, a USB Power Delivery message with CRC-32) written by three participants who had the documents, the tools and one example; each judged by a decoder of the sigrok project, each rerun by `blind_trial/check.py`, each failing with a deliberately broken program. `blind_trial/README.md` says who the participants were (AI agents), what they found wrong and what the trial does not show |
| RTL suite | 30 of 30 tests pass, including four protocols running at once (twice), the USB enumeration with a stranger's ACK on the bus, the Ethernet transmitter, SWD, JTAG, the CAN receiver, loads, stores and calls in both pages, the fractional period up to the longest one, the 16-byte FIFOs and their overflow bits, bytes passed between engines with the host reading the same FIFO (the engine's request swept over every clock of the host's read), single steps counted on the timer, and what a host access to a memory costs its engine, measured. `test` workflow, run 51537145257 |
| Lock-step | every engine compared on every clock of the suite (about 2.7 million clocks a run, some 700,000 of them in the random test), no mismatch. In CI the seed of the random test is the run number, so every run uses a new one |
| Functional coverage | 217 of 217 bins (what the bins do not cover: "What is not verified") |
| Mutation testing | 94 planted errors, the 88 of December 23 and six for the corrections of December 24: 92 make a test fail, none survives unexplained, and 2 cannot be observed (a synchroniser stage, which a simulation without metastability cannot show, and a pop of an empty FIFO, which nothing in the repaired chip does; "What mutation testing changed", item 7). `verify` workflow, run 51555969274: 92 killed, none survived, 2 recorded as not observable. The run before it (51537145258) had left the FIFO mutant alive, which is how it was noticed that nothing pops an empty FIFO any more |
| Formal, all programs | `formal/fv_engine.v`, the engine against a reference written from the documents: from reset (2 s), by induction (10 s), 15 cover statements reached; 89 of 89 wrong engines rejected. `verify` workflow, `formal (engine)` job, run 51537145258 (5 minutes in all), and locally |
| Formal, host port | `formal/fv_fifo_read.v`, the read of a FIFO the next engine also takes from, for every sequence on the SPI pins: from reset and by induction (under a second each); ABC finds no failure in the first 300 clocks from reset and reaches the five situations the proof speaks of at clocks 98 to 160; 19 of 19 wrong host ports, units and FIFOs rejected, the first being the hardware of December 23. `formal (host)` job of the same run (1 minute) |
| Formal, UART TX firmware | PERIOD 1: two frames, bounded check to depth 56, for all byte pairs and all arrival times in the window: passes (17 min in CI); a cover reaches two whole frames. PERIOD 2: one frame, depth 46: passes. The engine that never pulls 0x42 and the firmware that sends one byte both fail the proof, as they must (`formal (firmware)` job of the same run) |
| Hardcaml equivalence | the Hardcaml engine (`hardcaml/src/engine.ml`, 1,996 lines of generated Verilog), changed with the Verilog one on December 24, equals `src/lyre_engine.v`: base case over 8 clocks, induction, cover reached; the planted difference fails the proof. Compiled and proved in CI (`hardcaml` workflow, run 51537145331) and locally (77 s). It is one module of four and was written beside the Verilog, signal for signal: the proof says the two say the same, not that either is right |
| Broken firmware | `test/break_fw.py`: 50 errors planted one at a time, each of which makes a model test fail: 14 in `fw/usb_dev.s` and 3 in `fw/usb_rx.s` (among them the device as the review of December 24 found it: a stranger's ACK taken for ours, a data toggle that survives SET_CONFIGURATION, GET_CONFIGURATION refused, unknown requests accepted, three clocks for D+ to follow D-, ...), 21 in `fw/can_rx.s` (the CRC not checked, a one-clock spike moving the bit clock, an acknowledge three clocks late, a byte dropped when the FIFO is full, ...), 6 in `fw/jtag.s` and 6 in `fw/swd.s` |
| Outside judges | `test/judge.py`: nine programs run on the golden model, the pins are recorded at 40 MHz, and the protocol decoders of the sigrok project (libsigrokdecode 0.5.x, which the author did not write) read the recordings: UART at 115,200 baud and 1 Mbaud; SPI in four modes, both directions; I2C with repeated START, the controller's ACK and NAK, and an address nobody answers; 12 CAN frames at 500 kbit/s and 1 Mbit/s, each with its acknowledge slot read as acknowledged; 168 low-speed USB packets of an enumeration and a key report with no SYNC, CRC5, CRC16 or signalling error; JTAG scans bit for bit; SWD with DPIDR and a posted read; 1-Wire; WS2812. All nine agree. One disagreement was with the decoder: it reads data bytes after a CAN remote frame whose length code is not zero, which a remote frame does not have |
| Host driver against the model | `test/test_quickstart.py`: the four demos of `fpga/README.md` run literally (UART, LED, I2C, the USB keyboard at 40.5 MHz), the driver's CAN functions against the sending node, and the two calls of `docs/bringup.md`: the memory test (which has to find a stuck bit, a shorted address line and a write that lands in two memories, planted in the model) and the UART self-test inside the chip |
| FPGA build (Tang Nano 20K) | the unchanged RTL builds with the open-source Gowin flow, the memories as block RAM: 8,896 of 20,736 LUT4 (42%), 1,288 flip-flops, 4 block RAMs; timing met at 27 MHz (maximum 43.0 MHz). With the PLL: 9,255 LUT4 (44%), timing met at 40.5 MHz (maximum 43.4 MHz). `tangnano20k` workflow, run 51537145278, on the corrected hardware. Not yet run on a board |
| Layout | runs 16 and 17 passed, with a clean antenna check, on the hardware as it is now; runs 13 to 15 passed on the hardware before the corrections of December 24: see "Layout runs" |
| Precheck | passed for all five |
| Gate level | run 13: the suite of that commit, 27 of 27 tests, on the netlist with the foundry's cell models and IHP's memory model (25 minutes). Run 14: the 29 tests that existed by then, among them SWD, the CAN receiver and the four same-clock cases that mutation testing asked for: 29 of 29 (36 minutes). Run 15, on `main`: all 30 RTL tests, the JTAG host among them: 30 of 30 (31 minutes). Run 16, the corrected hardware: the 30 tests of its commit, with the new parts for the three corrections (the engine's request on every clock of the host's FIFO read, the longest period, the timer over single steps): 30 of 30 (53 minutes). Three of the tests (`test_readback_all` and the two lock-step tests) need the RTL's internal signals and return at once on a netlist, so 24, 26, 27, 27 and 27 tests exercise it in the five runs. Run 17, the same hardware on `main` with the tests of its commit, among them the parts of the USB test added after run 16 was started (a stranger's ACK, GET_CONFIGURATION): 30 of 30 (45 minutes). The simulation is functional, without delays: it says nothing about timing |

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

7. (Version 2, December 24.) The mutant of item 5 that came alive, "a pop moves the read
   pointer of an empty FIFO", was a symptom that nobody read. A chip in which the host can
   pop an empty FIFO is a chip in which the host and the next engine can both remove the
   same byte, and that is the error the review found a day later. With the read repaired
   the mutant survives the suite again, and this time for a stated reason: an engine removes
   a byte only when it sees one and the host only a byte that was shown to it and kept for
   it, both proved (section 5). It is recorded as not observable, beside the synchroniser
   stage that a simulation without metastability cannot show. A mutant that changes sides
   deserves a question each time.
8. (Version 2, December 24.) Six mutants were written for the three corrections (the longest
   period lengthened after all, a single step that runs twice, a claim that comes a clock
   late or lingers, a read of any register hiding the FIFO). One survived at first: the
   engine in the test asked for a byte every second clock and never on the clock that
   mattered. The test now asks on every clock of the host's read.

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
| three trials (51519731703, 51519736774, 51519740715 on branches `v2-ant`, `v2-ant2`, `v2-ant3`) | the hardware of run 15 with three ways to get rid of its antenna entries: eight repair passes after detailed routing; heuristic diode insertion with a 20% margin; eight passes and a design repair after global routing | The first is clean at the eighth check (123, 17, 3, 3, 2, 1, 1, 0 entries; 386 diodes in all). The second is clean at once, with 21,657 diodes, which is not a repair. The third is clean at the fourth check, takes longer, and changes none of the slew violations. **All three then stopped in a step of our own**, `Project.SlewCapReport`, on its first run on real data: it could not read a report line that wraps. It was rewritten so that it cannot stop a run. |
| 16 (51537145340, `347c953` on `v2`, 76 min) | the hardware with the three corrections of December 24 (`lyre_engine.v`, `lyre_host.v`, `lyre_unit.v`, `lyre_top.v`, `lyre_fifo.v`); twelve antenna-repair passes after detailed routing where runs 13 to 15 had three; two steps of our own at the end, one that lists the pins over a slew or capacitance limit and one that stops the run if the last antenna check leaves anything | **Passed, with a clean antenna check.** First routing pass: 0 violations after 8 iterations. Antennas: 207 diodes after global routing; after detailed routing four passes add 191 more (the checks before them find 133, 13, 2 and 2 entries), the fifth and every later check finds none, and every pass ends with 0 routing violations. The final check lists no net, and `Project.AntennaGate` let the run go on. No setup or hold violation at any corner: 52.2 MHz at the slow corner, 83.5 MHz typical, 129.2 MHz fast. Power grid: every shape connected, nothing shorted; worst IR drop 0.17 mV at 9.86 mW. LVS: the circuits match. Precheck passed. Gate-level test: 30 of 30 (53 minutes). |
| two report runs (51552687240 and 51572075772, `c064539` and `4f2b93f` on branch `v2-rep`; 110 and 76 min) | the sources of run 16 with one more report: what the timing analysis has for the inputs of the memories (`src/sta_mem_pins.tcl` on that branch); the second run covers the address and control inputs too and names every memory pin over a limit | **Both passed, and both repeat run 16** in everything compared: the violation count of every routing iteration, the three corner frequencies to four decimals, hold buffers, diodes, cells and area, the list of pins over a limit, power and IR drop. What the reports say is under "Pins over a slew, capacitance or fanout limit" below. |
| 17 (51558939919, `8370209` on `main`, 82 min) | the same hardware, started by the push that made the corrected version `main`; the tests are those of that commit | **Passed, and repeats run 16** in everything compared (the same list as for the report run), the antenna gate included. Precheck passed. Gate-level test: 30 of 30 (45 minutes), this time with the parts of the USB test that were written after run 16 had started. |

Runs 9 to 13 were made with LibreLane 3.1.0rc1. Between run 13 and run 14 the Tiny Tapeout
action moved to the 3.1.0 release and a new tool image; runs 14 to 17 used those. Runs 16
and 17 built the hardware as it is now.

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
* **Timing.** 40 MHz is the constraint. The slow corner (1.08 V, 125 C) allows 52.2 MHz in
  run 16 (51.5 to 51.6 MHz in runs 13 to 15), the typical corner 83.5 MHz. The first version's limit was 47.5 MHz with a 128-word memory of
  flip-flops; the SRAM's access time (6.25 ns at the slow corner) is now a quarter of the
  clock period. Neither figure includes the pads and the Tiny Tapeout multiplexer.
* **Hold.** 2,761 hold buffers after the clock tree in run 16 (2,666 in runs 13 to 15) and
  none after global routing (the first version needed 3,623 and 3). The flow's default 0.25 ns of clock uncertainty on hold checks
  is still the reason for most of them.
* **Size.** 2,208 flip-flops, before and after the corrections of December 24; 25,010 cells
  in the finished layout of run 16 (24,633 in run 15), 398 of them antenna diodes, 0.37 mm2
  of standard cells and 0.18 mm2 of memory macros in a core of 1.21 mm2. The
  first version had 3,273 flip-flops and 0.49 mm2 of cells for a quarter of one of these
  memories.
* **Antennas.** Run 13 ended with none. Runs 14 and 15, made with the newer tools, end with
  three nets in the final check, two of them over the limit by the figures the log prints
  (3.5 and 2.0 times, on Metal3). The flow reports "Antenna Failed" and does not stop, and
  Tiny Tapeout's precheck runs no antenna rule. This document said until December 24 that
  the check was clean in all three runs. That was wrong: the result of run 13 was carried
  over to the later runs without reading their logs, and an independent reviewer found it.
  Two things changed. The repair after detailed routing now makes twelve passes (the tool
  makes all of them whether or not anything is left, about three and a half minutes each;
  the trials needed up to eight, run 16 needed four), and `Project.AntennaGate` stops the
  run if the last check leaves a net or a pin over the limit, or if no check reported. Run
  16 passed it. (The first version's signed-off layout had eleven nets over the limit.)
* **Pins over a slew, capacitance or fanout limit.** They exist at every corner in every
  run of both versions; the flow counts them and goes on. Since run 16
  `Project.SlewCapReport` names them. Run 16:

  | | slow (1.08 V, 125 C) | typical | fast (1.32 V, -40 C) |
  |---|---|---|---|
  | slew | 90: 54 at cell inputs (worst 3.33 ns against a limit of 2.51), 36 at memory inputs (33 data, 2 address, 1 write enable) | 27, all at memory inputs (25 data, 2 address) | 17, all at data inputs of the memories |
  | capacitance | 71: 59 cell outputs (worst 0.44 pF against 0.30), 12 memory outputs | 72 (60 and 12) | 74 (62 and 12) |
  | fanout | 36 cell outputs (worst 18 against 8) | the same 36 | the same 36 |

  The fanout and capacitance limits of the cells are the flow's own targets for its
  buffering, not limits of the cells' timing tables, and the 54 slow cell inputs exist only
  at the slow corner. The entries at the memories are of another kind. The slowest edges of
  the design arrive at the data inputs of the memory macros (`A_DIN`): 1.23 ns at the slow
  corner where the macro's timing tables end at 0.595 ns, 0.81 against 0.476 typical, 0.54
  against 0.38 fast, the worst at `mem1`, bit 9. Beyond the end of a table the timing
  analysis extrapolates. For the setup check that is harmless here: the requirement grows by
  0.7 to 0.9 ns for each ns of slew in the macro's tables, and every path of the design has
  at least 5.9 ns to spare at the slow corner. For the hold check it is not obviously
  harmless: the tables let the requirement fall at the same rate as the data edge gets
  slower, so the extrapolated figure is the optimistic one (by 0.12 ns at the fast corner,
  0.28 ns typical and 0.58 ns slow against a table held at its last value). So the question is how much room the
  hold check has at these pins, and the log of run 16 does not say. The report runs do,
  for every input of the four memories that has a timing check (64 data, 36 address, 4
  read and 4 write enables). The least hold slack anywhere among them is 0.39 ns at the
  fast corner, 0.66 ns typical and 1.10 ns slow; at the pin with the slowest edge it is
  0.96, 1.54 and 2.57 ns; at the address and enable inputs it is 0.48, 0.81 and 1.36 ns or
  more (all with the flow's 0.25 ns of clock uncertainty already taken off). Each is
  several times what the extrapolation can be worth at its corner, so the hold check also
  passes with the macro's tables held at their last value. The setup check has 10.4 ns or
  more at every data input and 5.9 ns at the tightest address input, which is the critical
  path of the whole design. The edges are slow because unit-strength gates drive these
  pins directly (an `o21ai_1` into 0.058 pF of wire and pin at the worst one), and the
  flow's repair neither replaced nor buffered them. They stay on the list as edges outside
  the macro's characterised range; by these figures they are not a timing risk.
  The 12 memory outputs over their limit drive up to 0.119 pF where their delay tables go to
  0.064 pF; their delays are extrapolated the same way, on paths with the slack above.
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
who compared 51 public entries, "not selected today, about tenth". What they found, and what
became of each finding in the hours after (commits `347c953` and `a33c1ee` and the two that
follow them):

| | Finding | Now |
|---|---|---|
| Hardware | A period of 65,535 clocks with a fraction wraps the timer's reload value to zero: edges two clocks apart, LATE set | **Fixed in the hardware.** The longest period is never lengthened. Test, mutant, and a proof that counts in 18 bits |
| Hardware | When the host and the next engine both remove bytes from one FIFO, the host can return a byte the engine also took and discard the next one | **Fixed in the hardware.** A byte is the host's from the moment its read is shown it. Test with the engine's request on every clock of the host's read; proof for every sequence on the SPI pins (`formal/fv_fifo_read.v`) |
| Hardware, documents | A single step that meets a host memory access advances the timer twice; a load or store costs one engine clock, not two, when the prescaler is above 0 | The first **fixed in the hardware** (test, mutant, proof). The second is how the hardware is: `docs/isa.md` now says so |
| Proof | The timing rule is "proved" although the first finding breaks it: the monitor repeats the RTL's 16-bit expression. The property on the next address accepts either successor of a branch | **Rewritten** as a reference engine from the documents; the rules about time counted in wide arithmetic; 89 wrong engines rejected, the reviewer's three among them (section 5) |
| Layout | Three antenna entries in runs 14 and 15, reported here as none; 94 slew violations nobody listed; I/O timing constrained only generically; nothing on the demo board's clock | Antennas: **fixed** in run 16 (twelve repair passes, a clean final check, and a step that stops the run otherwise). The pins over a limit are now **named and sorted** by a step of the flow ("Layout runs"); those at the inputs of the memories are not repaired. I/O timing: unchanged. The board's clock: `docs/bringup.md` (40 MHz is its 120 MHz divided by 3; the next step up, 60 MHz, is above what the slow corner allows) |
| Gate level | Three of the 30 tests do nothing on a netlist; no delays | **Stated** (27 of 30 exercise the netlist). Still without delays |
| USB | An ACK the host sends to another device on the hub is taken as ours; the data toggle is not reset by SET_CONFIGURATION or CLEAR_FEATURE; GET_CONFIGURATION and GET_REPORT are refused and unknown requests accepted (a test asserted one of these errors); a packet whose two lines switch more than 75 ns apart is not recognised | **Fixed in the programs**, each with a test that fails on the old program (`test/break_fw.py`), and the host model can now skew its lines and play a second device. Still open: the halt feature of endpoint 1 is refused, not implemented; suspend is ignored |
| CAN | The bit clock follows any falling edge with no limit, so a 25 ns spike can lose a frame; a start of frame exactly 11 bits after an error can be missed | A dominant pulse of up to two clocks is **ignored** (it cost the frame at 6 of 13 places before); a longer one still moves the bit clock all the way: there is no limit on the jump. The start of frame is taken by level; a sweep of 160 distances did not show the loss with the old program either |
| I2C, SWD, Ethernet, PS/2 | SDA is released 25 ns after SCL falls, and data hold times are not measured by the tests; a multidrop SWD target (an RP2040) cannot be selected; no carrier sense; the PS/2 receiver does not recover from a cut frame | I2C **fixed** (a quarter bit, measured by the monitor). The other three are **limits**, stated in the README |
| Assembler | `.word 1, 2, 3` emits only the 1 and `.word 70000` is cut to 16 bits, both silently; data words are analysed as code; the analysis of waits takes exponential time | **Fixed**, with a test |
| Timing analysis | 10 of the 23 programs get no bound from the assembler, and nothing flags a receiver that cannot keep up: the SPI target returns wrong bytes at a 6-clock half period with no flag set | **Partly.** The assembler now prints, for every program, how long it is away between two waits: how fast its inputs may change (9 clocks for the SPI target; it works at 8 and fails at 6), and where a loop leaves no such bound, the least it is away. Since the blind trial it follows a return to its own call, which removed false "cannot bound" answers, and its figures are checked against the model. It still cannot count loops, and the chip still has no flag for a missed edge |
| Flexibility | No trial in which someone who has not seen the design writes protocols for the second version; no judge of the waveforms other than the author's own models | Judges: **done** for nine programs (`test/judge.py`, the sigrok project's decoders). The trial: **done with agents** (`blind_trial/`: six protocols, three participants, sigrok as judge), **not done with a person**. The reviewer's record-and-replay program is now in the repository as `fw/mimic.s`, with a test |
| The field | The strongest other entries have run on FPGA boards against real devices and real USB hosts; one checks a program's timing on the chip and refuses to start it; another uses the same name, Lyrebird | **Unchanged.** Nothing here has run on hardware |
| Write-up | Too long, status before substance, no page for a judge in a hurry, no command that shows a protocol in seconds, no voice of the person who entered it | `demo.py` (ten seconds, Python only); a five-minute path at the top of the README, the status after the substance, the three long protocol descriptions moved to `docs/protocols.md`. The README is still some 4,000 words, and the voice of the person who entered is theirs to add |

### Blind trial of December 24

The review asked for a trial in which someone who has not seen the design writes protocols
for it, and for judges the author did not write. The second existed by the evening
(`test/judge.py`); the first was run the same day, with agents, not people, which is the
weaker form of it. Three agents on another model got the documents, the assembler, the
golden model, one example program and a new page, `docs/first-protocol.md`, and two tasks
each. All six protocols were judged correct by sigrok's decoders; four of the six programs
were right the first time they ran. The account, the assignments word for word, the
participants' reports and their programs are in `blind_trial/`.

What the trial found is as useful as what it showed. The participants reported six defects
in the tools and fourteen in the documents, none of them in the record of four rounds of
review: they are what one finds by using the tools on a program of one's own, with a
subroutine called twice or a label named `except`. The deadline analysis gave up on
programs that have a bound; corrected, it gives `fw/swd.s` a bound of 8 where it said 9,
and 8 is exact. Everything they reported is corrected (`blind_trial/README.md` has the
list). What they could not do anything about, the limits of four registers, one level of
call and a 16-bit `lfsr`, is listed there too.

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
* **What the engine proof covers.** One engine against a reference written from the
  documents by the same author: every register and output, for every program. A rule that
  is wrong in the documents is proved faithfully (the proof found three places where the
  documents and the engine disagreed, and each time it was the document that changed). It
  does not cover the unit around the engine (the registers the host writes, the FIFOs, the
  flags shared by four engines), the pin map, or four engines together: those rest on
  lock-step, coverage and mutation testing.
* **The firmware proof** covers two UART frames after reset at PERIOD 1 and one frame at
  PERIOD 2, not all periods and not other firmware.
* **Asynchronous behaviour.** Simulation and proofs treat pin changes as synchronous. The
  two-flop synchronisers are standard, but metastability, real input timing and reset
  without a clock are outside what was checked.
* **The host port** is proved for one thing: the read of an output FIFO (section 5). Its
  writes, its memory access and its other reads are not. The lock-step model takes the
  port's bus strobes from the RTL, so those are checked end to end, by the tests and by
  mutants, not against a second description. The proof holds for any SCK, but it starts
  after the synchronisers: a pin that changes near a clock edge is still outside every
  check here. In simulation, SCK faster than clk/8 is not tested, and the frame timing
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
* **Mutants are hand-written.** 94 is a sample, not a measure of all possible bugs, and the
  score flatters: a reviewer counted on December 24 that 57 of the 87 kills of that day fall
  to the random lock-step test, which compares everything with the model. That catches a
  planted difference and says little about a misreading the model shares. The random test's
  PERIOD never goes above 40, and no bin asks for the extremes of an operand.
* **Receivers other than the UART, USB and CAN ones are tested against ideal senders**:
  integer bit times in step with the chip's clock. The USB receiver is tested with the
  jitter and rate error a model generates, which is not the same as a real hub's; the CAN
  receiver with a sender that is off frequency but has no jitter, on a bus with no delay.
* **Firmware errors are planted in five programs only** (`fw/usb_dev.s`, `fw/usb_rx.s`,
  `fw/can_rx.s`, `fw/jtag.s`, `fw/swd.s`). The other nineteen have no such check.
* **Wire timing is checked for I2C, the SPI target, USB, 10BASE-T, SWD and the CAN
  acknowledge**, against the rules written into the models. Pads, slew, board capacitance
  and the analogue side of USB, Ethernet and CAN (levels, edge rates, the transformer, the
  transceiver) are not modelled.
* **The device models were written by the same author as the firmware.** A misreading of a
  specification can be in both, and both independent protocol reviews found such errors:
  in the first version, and on December 24 in the USB device, the CAN receiver and the I2C
  controller of the second. Since then the sigrok project's decoders read nine programs'
  pins (`test/judge.py`). A decoder judges what is on the wires in the sessions it is shown;
  it does not drive the chip, so what a program does with input its own models never send is
  still unjudged, and the Ethernet transmitter, PS/2, the Manchester pair and `fw/mimic.s`
  have no outside judge at all.
* **Checks the layout flow does not make.** Tiny Tapeout's configuration leaves the flow's
  own KLayout and Magic design-rule steps and the comparison of the two layout views off
  (the precheck runs a KLayout rule deck, and passed); LVS takes each memory macro as a
  black box; timing is analysed with the nominal wire model only; and the fast corner pairs
  cells characterised at -40 C with the macro's library for -55 C. The macro abstract in
  `src/macro` differs from the PDK's (16 obstruction rectangles removed, "Layout runs"):
  the pins are untouched, the macro's GDS has no metal there, and LVS and the power grid
  check pass, but it is a changed abstract and is said here so that nobody finds it later.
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
  extra steps, the FPGA build, the CI and these documents, in chat sessions between December 3 and 24, 2026. The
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
  model (Claude Opus 5.6), which the entrant asked for, and what it led to on the same day:
  three corrections to the hardware and layout run 16, the engine proof written again
  against a reference, a proof for the host's read of a FIFO, corrections to the USB, CAN
  and I2C programs and to the assembler, decoders from the sigrok project as judges, the
  bring-up plan, `demo.py`, `fw/mimic.s`, and the rewrite of the README; then, at the
  entrant's request, a trial with three more agents, again on a model other than the
  author's (Claude Opus), who wrote six protocols from the documents (`blind_trial/`), the page they started from
  (`docs/first-protocol.md`), and the corrections to the assembler and the documents that
  their reports led to.
* **Why any of it can be trusted.** Not because it reads well. The RTL was accepted only
  after it matched the model on every clock, and the tests were then attacked with planted
  bugs. Each review round of the first version still found real problems the authors' own
  checks had missed (twelve, then four, then several dozen), which is the honest measure of
  how far self-checking by one author goes. The review of the second version did it again:
  three errors in the hardware, one of them behind a property this document called proved,
  and two statements about the layout that were simply wrong.
* **The reviews are by AI agents too.** Round 1 and round 3 used agents of the same kind as
  the author, started without the author's conversation and told to distrust the documents;
  round 2 and the review of December 24 used a different model. They ran their own simulations, proofs and planted bugs.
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
  `MarcosAsh/protocol-emulator` use. The judges of `test/judge.py` are the protocol decoders
  of the sigrok project, used as they are. `fw/mimic.s` goes back to a program one of the
  reviewers of December 24 wrote from the documents, and recording a wire and playing it
  back is something several other entries had first.
* **What no person has done yet.** Nobody has run the design on hardware, and no person
  outside has written a protocol for it. `after_freeze/` was written by a review agent, and
  so were the three programs of the review of December 24 and the six of the blind trial
  (`blind_trial/`), whose participants were agents on another model, started by the
  author's assistant at the entrant's request, with tasks the assistant chose.
