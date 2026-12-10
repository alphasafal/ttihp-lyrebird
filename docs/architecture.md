# Lyrebird architecture

Lyrebird is a protocol emulator: four small processors that read pins, write pins and keep
time, so that a wire protocol is a short program instead of a block of hardware.

## The idea in one paragraph

Bit-banging has one hard problem: *when*. In a cycle-counted design (RP2040 PIO delays, PRU
instruction counting) the waveform is a side effect of how many instructions the code takes,
so every branch has to be padded and every protocol decision risks moving an edge. Lyrebird
separates the two. Each engine has a bit timer, and any instruction can be **pinned** to it
with `@`: it executes on the timer tick and nowhere else. Code between two pinned instructions
is free to branch, compute a CRC, or check a FIFO; as long as it fits in the period the edges
do not move by a single clock. Receivers re-phase the same timer from an input edge with one
instruction, which makes clock recovery a three-instruction idiom instead of a hardware block.

Because timing is explicit, it can be checked three ways that agree with each other:

1. **Statically.** The assembler computes, for every program, a `PERIOD` at which every
   pinned instruction is reached before its tick (`tools/lyre-as` prints it, and lists any
   pinned instruction that also waits for the outside world, which no `PERIOD` can make safe).
2. **In silicon.** Every engine has a sticky `LATE` flag that is set when a pinned instruction
   misses its tick. Real-time violations are visible from the host instead of silent.
3. **Formally.** It is proved by induction, for every possible program, that a pinned
   instruction which is ready when the timer expires runs exactly `PERIOD + 1` clocks after
   the previous one, that none ever runs early, and that `LATE` is raised if and only if a
   chained one ran later (`formal/`).

## Block diagram

```
                 +----------------------------------------------------------+
  ui_in[2:0] --->|  host port (SPI target)  <-> registers, FIFOs, debug     |---> uo_out[3] (MISO)
                 |        |                                                 |
                 |        v                                                 |
                 |  program memory, 128 x 16 bit, shared                    |
                 |    |        |        |        |      (one read port each)|
                 |  +----+  +----+  +----+  +----+                          |
                 |  | E0 |  | E1 |  | E2 |  | E3 |   4 engines, each:       |
                 |  +----+  +----+  +----+  +----+   4 regs, timer, C flag, |
                 |    | 4 in / 4 out slots each      2 FIFOs to the host    |
                 |    v                                                     |
  ui_in[7:0] --->|  input select: any slot <- any pin, any output, any flag |
  uio[7:0]  <--->|  pin map: any output pin <- any engine slot              |---> uo_out[7:0]
                 |  (push-pull, open-drain, inverted for differential pairs)|
                 +----------------------------------------------------------+
```

| Block | File | What it is |
|---|---|---|
| Engine | `src/lyre_engine.v` | the processor; one instruction per clock |
| Unit | `src/lyre_unit.v` | engine + its configuration registers + two 4-byte FIFOs |
| Host port | `src/lyre_host.v` | SPI target: load, configure, FIFO data, debug |
| Top | `src/lyre_top.v` | reset and input synchronisers, program memory, pin map, flags |
| Wrapper | `src/project.v` | Tiny Tapeout pinout |

## The engine

State: `pc`, `r0`-`r3` (16 bit), `C`, timer `T` and `PERIOD` (16 bit), four output values and
four direction bits, and three bits of timing bookkeeping (`stale`, `chain`, `LATE`).

Every clock (or every `PRESC + 1` clocks) the engine fetches `mem[pc]` and either executes it
completely or stalls. It stalls for exactly three reasons: an `@` instruction whose tick has
not come, a `wait` whose events have not happened, a blocking FIFO access. There is no
pipeline and no multi-cycle instruction, so "one instruction = one clock" has no exceptions.

### Time

`T` counts down to zero and stops. An `@` instruction can execute when `T == 0` and it is
otherwise ready (a pinned `wait` needs its event, a pinned blocking `pull`/`push` its FIFO);
executing it reloads `T = PERIOD`. So:

* consecutive `@` instructions are `PERIOD + 1` clocks apart;
* up to `PERIOD` free-running instructions fit between them;
* an `@` instruction that arrives after `T` has already been sitting at zero is *late*. It
  still executes at once, and the next period is measured from there (no burst of catch-up
  ticks).

`thalf` (`T = PERIOD/2`) and `tld r` (`T = r`) re-phase the timer. The UART receiver is the
smallest example: wait for the start edge, `thalf`, and every following `@ shi` samples
mid-bit. The same idiom, repeated on every edge, is a digital PLL for self-clocked codes:
`fw/manchester_rx.s` re-phases on every mid-bit edge and decodes a transmitter whose bit
period is 10% shorter to 30% longer than nominal.

### Deadlines

A *chain* is a run of `@` instructions with only free-running code between them. A chain ends
at anything that waits for the outside world (`wait`, blocking `pull`/`push`) or re-phases the
timer (`thalf`, `tld`): after those, the next `@` starts a fresh chain and is never "late".
Inside a chain, a late `@` sets the engine's `LATE` flag.

There are two ways for an `@` to be late, and they are checked differently:

* **Reached too late**: more free-running instructions sit between two `@` than the period
  allows. This depends only on the program and `PERIOD`. The assembler bounds it on the
  control-flow graph: the longest path of free-running instructions between two `@`
  instructions of a chain. The bound is safe but not always exact: it does not count loop
  iterations, so a path through a loop without `@` (a short `djnz` delay, say) is reported as
  "cannot bound" even if a bound exists. `test_deadline_monitor_and_debug` checks the
  analysis against real RTL: at the computed bound `LATE` stays 0, one below it `LATE` sets.
* **Reached in time but not ready**: a pinned `wait` whose event comes after the tick, or a
  pinned blocking `pull`/`push` whose FIFO is not ready. No `PERIOD` prevents this; it depends
  on the outside world. The assembler lists every such instruction, and `LATE` reports it if
  it happens inside a chain. None of the protocol firmware pins a blocking instruction.
* **Not on a chain at all**: a receiver that resynchronises with `wait in.edge, tick.hi`
  starts a fresh chain at every wait, so neither check applies to it. Its bit spacing is
  `PERIOD + 1` plus the instructions executed between the wait and the next `@`, and it has
  to be counted by hand. The assembler's "fastest tick" line means nothing for such a
  program, nor for one without any `@`. A pinned `wait` for an edge fires only if the edge
  falls on a clock where the timer is already zero; pin a level, not an edge.

### Events

`wait a, b` blocks on two events at once (pin level, pin edge, timer, FIFO state) and reports
in `C` which one fired. "Edge or timeout" and "clock edge or data edge" (I2C start/stop
detection) are single instructions with zero-clock dispatch latency.

### Serial helpers

* `sho` / `shi`: shift one bit out to a pin or in from a pin, either bit order, with an
  optional side action on a second pin in the same clock (data and clock edge together).
* `lfsr rd, rs`: one step of a CRC or scrambler with any polynomial up to 16 bits. A CRC
  costs one extra instruction per bit (`fw/crc16.s` is checked against CRC-16/USB).
* `trd r`: read the timer, to measure pulse widths (auto-baud, pulse-coded protocols).

## Pins

Nothing about a pin is fixed except the four host pins.

* **Inputs.** Each engine has four input slots. A slot listens to one of 32 sources: the 8
  input pins, the 8 bidirectional pins, the 8 output pins as actually driven (internal
  loop-back, or one engine watching another), or the 8 shared flags. All pin inputs pass
  through a two-flop synchroniser.
* **Outputs.** Each of the 15 user output pins (7 `uo_out`, 8 `uio`) selects one slot of one
  engine. A slot can be open-drain (INSEL2 bits `[11:8]`: value 1 releases, 0 pulls low; the
  direction bit is ignored, so firmware uses `set`/`clr`, not `drv`/`rel`: I2C, 1-Wire), and a
  pin can drive the complement of its slot, so two pins on one slot form a differential pair.
* **Flags.** Eight shared bits that any engine can set, clear or toggle and any engine can
  wait on: the way engines synchronise with each other.

## Host port

SPI mode 0, MSB first, on `ui_in[0]` = CSn, `ui_in[1]` = SCK, `ui_in[2]` = MOSI,
`uo_out[3]` = MISO. These are the pins the RP2350's SPI0 can reach on the Tiny Tapeout demo
board (GP17, GP18, GP19, GP36); check this against your board revision before relying on it.

A frame is: command byte, address byte, then 16-bit words.
Command bit 7 = write, bit 0 = address space (0 = program memory, 1 = registers).
Program-memory addresses auto-increment; register addresses do not, so one frame can stream
many bytes into or out of a FIFO. SCK at most clk/8 (the fastest tested).

Reading program memory borrows engine 0's fetch port and is valid only while engine 0 is
stopped. While the port is lent, engine 0 is frozen: a single step that falls due during the
read waits for it to finish, so the engine never executes the word the host is reading.

A FIFO read pops the byte only when the host clocks the last bit of its 16-bit word; a frame
abandoned part-way through a word leaves the byte in the FIFO. On one clock, a full FIFO that
is popped does not also accept a push, and a byte pushed into an empty FIFO cannot be popped
on that same clock: either side simply sees the FIFO's state as of the previous clock.

### Registers (space 1)

Engine `e` lives at `e * 16 + n`:

| n | Name | Bits |
|---|---|---|
| 0 | CTRL | write: `[0]` run, `[1]` reset, `[2]` single step, `[3]` clear LATE. read: `[0]` run, `[1]` reset, `[4]` LATE, `[5]` C, `[15:8]` pc |
| 1 | ENTRY | `[6:0]` start address, loaded while in reset |
| 2 | PERIOD | 16-bit bit period minus one |
| 3 | PRESC | `[7:0]` engine clock = clk / (PRESC + 1) |
| 4 | INSEL | `[4:0]` in0, `[9:5]` in1, `[14:10]` in2 source |
| 5 | INSEL2 | `[4:0]` in3 source, `[11:8]` open-drain slots, `[15:12]` reset level of the outputs |
| 6 | FIFO | write: push a byte to the engine. read: `[15]` valid, `[7:0]` byte from the engine |
| 7 | FSTAT | `[2:0]` bytes waiting for the engine, `[6:4]` bytes waiting for the host |
| 8-11 | R0-R3 | read only |
| 12 | T | read only |
| 13 | IO | read only: `[3:0]` outputs, `[7:4]` directions, `[11:8]` inputs |

Input sources: 0-7 `ui_in`, 8-15 `uio`, 16-23 `uo_out` as driven, 24-31 flags.

Global:

| Address | Name | Bits |
|---|---|---|
| 0x40 + k | PINMAP k | k = 0-7 `uo_out`, 8-15 `uio`. `[0]` enable, `[2:1]` engine, `[4:3]` slot, `[5]` level when disabled (`uo_out` only), `[6]` invert |
| 0x50 | FLAGS | the 8 shared flags |
| 0x51 | ID | 0x4C59 |
| 0x52 | PINS | `[7:0]` `ui_in`, `[15:8]` `uio`, after the synchronisers |

### Bring-up and debug

The host can hold any engine in reset, single-step it, and read its pc, registers, timer, flag
and pin state. Engines power up in reset with every user pin released, so a chip that has not
been programmed drives nothing but zeros on `uo_out`.

## Numbers (pre-layout estimates)

Synthesised with Yosys to the IHP sg13cmos5l cells (`syn/run.sh`); the Tiny Tapeout flow
will give the real figures.

| | |
|---|---|
| Cells | see `README.md` (regenerated by `syn/run.sh`) |
| Program memory | 128 words, flip-flops, four read ports |
| Clock target | 33 MHz (`CLOCK_PERIOD` 30 ns in `src/config.json`), met at every corner after layout (run 7). Post-layout maximum: 47.5 MHz at the slow corner (1.08 V, 125 C), 75 MHz typical |
| Fastest tick | clk/2 (PERIOD = 1): UART up to clk/2 baud, SPI SCK up to clk/4 |
| Input latency | 2 clocks (synchroniser) |

## Known limits (today)

* 128 instructions shared by four engines. Enough for UART TX + UART RX + SPI + I2C at once
  (100 words); not enough for a full USB device stack. Latches or an SRAM macro are the next
  step. The layout is at 48% utilisation, and the program memory is about 60% of the logic.
* No data memory instruction yet, so tables and packet buffers must come through the FIFOs.
* The host FIFOs are 4 bytes deep and the host port tops out near clk/16 bit/s of payload, so
  a 10 Mbit/s stream cannot be fed from the host in real time.
* Edges shorter than one engine clock, or that occur while the engine runs other
  instructions, are not seen. While an engine is stopped its edge history is frozen, so a
  pin that changed in the meantime looks like an edge to the first `wait` after restart.
* SPI: SCK reaches clk/4. For reads, the path from the SCK pad through the peripheral to the
  MISO pad must take less than PERIOD clocks in modes 0 and 2 and PERIOD - 1 in modes 1 and 3
  (the firmware samples as late as the two-clock synchroniser allows). On a real board that
  usually means clk/6 or slower.
* The UART receiver needs PERIOD >= 4 (5 clocks per bit).
* The clock is limited by the single-cycle loop "read program memory, execute, choose the next
  pc". Fetching both successors a clock early cut that path by 40% but doubled the memory's
  read ports, and the second layout run could not route it (116% routing demand). See
  `docs/verification.md`, "Layout runs".
* The host port expects well-formed frames; SCK at clk/8 is the fastest tested, so leave margin
  on real hardware. Minimum frame timing, in
  chip clocks at the chip's pins: CS low 2 clocks before the first SCK edge, low for 2 clocks
  after the last rising SCK edge, high for 3 clocks between frames (`test_host_frame_timing`
  runs every combination). A host that is not synchronous to the chip clock should add a
  clock to each. A write whose CS rises with the last SCK edge is lost.
* The host path has no flow control and no error flag: a byte written to a full FIFO, or to
  an engine held in reset, is dropped silently, and a read from an empty FIFO returns 0 with
  bit 15 clear. Poll `FSTAT` and keep streams to what the FIFO holds.
