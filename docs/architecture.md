# Lyrebird architecture

Lyrebird is a protocol emulator: four small processors that read pins, write pins and keep
time, so that a wire protocol is a program instead of a block of hardware.

## The idea in one paragraph

Bit-banging has one hard problem: *when*. In a cycle-counted design (RP2040 PIO delays, PRU
instruction counting) the waveform is a side effect of how many instructions the code takes,
so every branch has to be padded and every protocol decision risks moving an edge. Lyrebird
separates the two. Each engine has a bit timer, and any instruction can be **pinned** to it
with `@`: it executes on the timer tick and nowhere else. Code between two pinned instructions
is free to branch, compute a CRC, look something up in a table, or check a FIFO; as long as it
fits in the period the edges do not move by a single clock. Receivers re-phase the same timer
from an input edge with one instruction, which makes clock recovery a three-instruction idiom
instead of a hardware block.

Because timing is explicit, it can be checked three ways that agree with each other:

1. **Statically.** The assembler computes, for every program, a `PERIOD` at which every
   pinned instruction is reached before its tick (`tools/lyre-as` prints it, and lists any
   pinned instruction that also waits for the outside world, which no `PERIOD` can make safe).
2. **In silicon.** Every engine has a sticky `LATE` flag that is set when a pinned instruction
   misses its tick. Real-time violations are visible from the host instead of silent.
3. **Formally.** It is proved by induction, for every possible program, that a pinned
   instruction which is ready when the timer expires runs exactly one period after the
   previous one, that none ever runs early, and that `LATE` is raised if and only if a
   chained one ran later (`formal/`).

## Block diagram

```
                 +-----------------------------------------------------------+
  ui_in[2:0] --->|  host port (SPI target)  <-> registers, FIFOs, memories   |---> uo_out[3] (MISO)
                 |                                                           |
                 |  +------+   +------+   +------+   +------+                |
                 |  | SRAM |   | SRAM |   | SRAM |   | SRAM |  512 x 16 each |
                 |  +------+   +------+   +------+   +------+  code and data |
                 |  |  E0  |-->|  E1  |-->|  E2  |-->|  E3  |--> back to E0  |
                 |  +------+   +------+   +------+   +------+  (take)        |
                 |     | 4 in / 4 out slots each; 2 FIFOs to the host each   |
                 |     v                                                     |
  ui_in[7:0] --->|  input select: any slot <- any pin, any output, any flag  |
  uio[7:0]  <--->|  pin map: any output pin <- any engine slot               |---> uo_out[7:0]
                 |  (push-pull, open-drain, inverted for differential pairs) |
                 +-----------------------------------------------------------+
```

| Block | File | What it is |
|---|---|---|
| Engine | `src/lyre_engine.v` | the processor; one instruction per clock, two for a load or store |
| Memory | `src/lyre_mem.v` | one IHP SRAM macro, 512 x 16, per engine (`RM_IHPSG13_1P_512x16_c2_bm_bist`) |
| Unit | `src/lyre_unit.v` | engine + its configuration registers + two 16-byte FIFOs |
| Host port | `src/lyre_host.v` | SPI target: load, configure, FIFO data, debug |
| Top | `src/lyre_top.v` | reset and input synchronisers, the memories' ports, pin map, flags |
| Wrapper | `src/project.v` | Tiny Tapeout pinout |

## The engine

State: `pc` and `LINK` (9 bit), `r0`-`r3` (16 bit), `C`, timer `T` and `PERIOD` (16 bit), an
8-bit fraction accumulator, four output values and four direction bits, and a few bits of
bookkeeping (`stale`, `chain`, `LATE` for timing; three for the memory port).

Every clock (or every `PRESC + 1` clocks) the engine looks at the instruction its memory is
showing and either executes it completely or stalls. It stalls for exactly three reasons: an
`@` instruction whose tick has not come, a `wait` whose events have not happened, a blocking
FIFO access. There is no pipeline.

### Memory

Each engine has a memory of its own: 512 words for program and data together. It is a
synchronous single-port SRAM, and the engine is built around that:

* The engine gives the memory the address of the *next* instruction on every clock, so the
  instruction is there when the clock comes. A branch costs nothing extra: the address
  (taken or not) is decided in the clock of the branch itself.
* A load or store (`ldm`, `stm`) needs the port for its own address, so the next instruction
  is not there on the following clock. The engine sits that clock out and the memory reads
  the instruction again. A load or store therefore takes **two clocks**; everything else one.
* The host reaches a memory through the same port (to load a program, or to exchange data
  while the engine runs). A word written or read by the host costs that engine two clocks in
  the same way.

In a clock the engine sits out, nothing executes but **time passes**: the timer counts and
the prescaler runs. A program's edges do not move because of a load, a store or a host
access, as long as the code between two pinned instructions still fits in the period. If it
no longer fits, the pinned instruction is late by a clock or two and `LATE` says so.

`call` and `ret` use a single return register `LINK` (no stack), `jmpr` jumps to an address
in a register, and conditional branches reach the 256-word page they are in
(`docs/isa.md`).

### Time

`T` counts down to zero and stops. An `@` instruction can execute when `T == 0` and it is
otherwise ready (a pinned `wait` needs its event, a pinned blocking FIFO instruction its
FIFO); executing it reloads `T = PERIOD`. So:

* consecutive `@` instructions are `PERIOD + 1` clocks apart;
* up to `PERIOD` clocks of free-running code fit between them;
* an `@` instruction that arrives after `T` has already been sitting at zero is *late*. It
  still executes at once, and the next period is measured from there (no burst of catch-up
  ticks).

**Fractional periods.** `FRAC` adds a fraction of a clock to the period, in steps of 1/256:
each pinned instruction adds `FRAC` to an 8-bit accumulator, and on overflow that one period
is a clock longer (except at `PERIOD` = 0xFFFF, the longest the 16-bit timer can count, which
stays 65,536 clocks). The long-run period is exactly `PERIOD + 1 + FRAC/256` clocks and no edge
is more than one clock from where an ideal clock of that rate would put it. This is what
makes rates that do not divide the chip clock usable: low-speed USB at 40 MHz is 26.67
clocks per bit (`PERIOD` 25, `FRAC` 171).

`thalf` (`T = PERIOD/2`) and `tld r` (`T = r`) re-phase the timer. The UART receiver is the
smallest example: wait for the start edge, `thalf`, and every following `@ shi` samples
mid-bit. The same idiom, repeated on every edge, is a digital PLL for self-clocked codes:
`fw/manchester_rx.s` re-phases on every mid-bit edge and decodes a transmitter whose bit
period is 10% shorter to 30% longer than nominal, and `fw/usb_rx.s` follows a USB host that
is 1.5% off frequency with 2 clocks (50 ns) of jitter on every edge.

### Deadlines

A *chain* is a run of `@` instructions with only free-running code between them. A chain ends
at anything that waits for the outside world (`wait`, a blocking `pull`/`take`/`push`) or
re-phases the timer (`thalf`, `tld`): after those, the next `@` starts a fresh chain and is
never "late". Inside a chain, a late `@` sets the engine's `LATE` flag.

There are three ways for an `@` to be late, and they are checked differently:

* **Reached too late**: more free-running code sits between two `@` than the period allows.
  This depends only on the program and `PERIOD`. The assembler bounds it on the control-flow
  graph: the longest path of free-running instructions between two `@` instructions of a
  chain, a load or store counting two, through calls and back from each return to the call
  it belongs to. The bound is safe but not always exact: it does not count loop iterations,
  so a loop without `@` that a pinned instruction can follow (a short `djnz` delay before an
  `@`, say) is reported as "cannot bound" even if a bound exists (a loop that leads only to
  a `wait` or a blocking FIFO access ends the chain and is not reported), and it is one
  bound for the whole program, so a program with a slow idle part and a fast part (such
  as `fw/eth_tx.s`, which changes `PERIOD` between them) has to be checked part by part.
  `test_deadline_monitor_and_debug` checks the analysis against real RTL: at the computed
  bound `LATE` stays 0, one below it `LATE` sets.
* **Reached in time but not ready**: a pinned `wait` whose event comes after the tick, or a
  pinned blocking FIFO instruction whose FIFO is not ready. No `PERIOD` prevents this; it
  depends on the outside world. The assembler lists every such instruction, and `LATE`
  reports it if it happens inside a chain. None of the protocol firmware pins a blocking
  instruction.
* **Held up by the host**: a host access to the engine's memory takes two clocks from the
  code between two `@`. The assembler cannot know about it; `LATE` reports it. Load and read
  memory while the engine is idle or has slack, and check `LATE` afterwards.

One more case is not a deadline at all: a receiver that resynchronises with
`wait in.edge, tick.hi` starts a fresh chain at every wait, so neither check applies to it.
When such a wait ends on the tick, the next `@` runs after the wait's own clock and the
instructions in between and restarts the timer there, so the bit spacing is `PERIOD + 2` plus
those instructions (`wait`, `jc`, `@`: `PERIOD + 3`). The assembler prints the number for each
such wait. The assembler's "fastest tick" line means nothing for
such a program, nor for one without any `@`. A pinned `wait` for an edge fires only if the
edge falls on a clock where the timer is already zero; pin a level, not an edge.

So "the code between two edges is free" holds for what a program sends, on its own clock.
A program that takes its time from somebody else's edge still counts instructions in a few
places, and those counts are constants in the program: the sample point and the
resynchronisation of `fw/can_rx.s` (`s - 5`, `n - s - 14`, and a `PERIOD` of `n - 3` in one
engine and `n - 1` in another) are the instructions between an edge and the `tld` that
follows it. Change the code there and the constants change with it; the tests that measure
the acknowledge slot to the clock notice, the assembler does not.

For inputs there is no flag at all. An edge is seen only by a `wait` that is running on the
clock of the edge, so a program that is elsewhere misses it silently. The assembler prints
how long each program can be away between two waits (how fast its inputs may change), and
where a loop or a pinned instruction leaves no such bound, the least it is away.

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

### Engines as stages

`take r` reads a byte from the output FIFO of the engine before this one (0 from 3, 1 from 0,
2 from 1, 3 from 2), so a protocol can be split into stages that each keep their own time:
a receiver that does nothing but recover bits, a stage that checks and answers, a
transmitter. The shared flags carry the events between them. The USB device in `fw/usb_*.s`
is built this way (receiver, CRC checker, device logic, transmitter), and so is the
10BASE-T transmitter in `fw/eth_tx.s` (a stage that reads the frame from memory, and an
encoder that does nothing but put half bits on the wire every other clock).

## Pins

Nothing about a pin is fixed except the four host pins.

* **Inputs.** Each engine has four input slots. A slot listens to one of 32 sources: the 8
  input pins, the 8 bidirectional pins, the 8 output pins as actually driven (internal
  loop-back, or one engine watching another), or the 8 shared flags. All pin inputs pass
  through a two-flop synchroniser.
* **Outputs.** Each of the 15 user output pins (7 `uo_out`, 8 `uio`) selects one slot of one
  engine. A slot can be open-drain (INSEL2 bits `[11:8]`: value 1 releases, 0 pulls low; the
  direction bit is ignored, so firmware uses `set`/`clr`, not `drv`/`rel`: I2C, 1-Wire), and a
  pin can drive the complement of its slot, so two pins on one slot form a differential pair
  that switches on the same clock (USB D+/D-, 10BASE-T TX+/TX-).
* **Flags.** Eight shared bits that any engine can set, clear or toggle and any engine can
  wait on: the way engines synchronise with each other.
* **An engine reading its own output.** There is no instruction for it; an input slot does
  it. A slot on `uo_out` as driven (sources 16 to 23) shows a `set` or `clr` to the very next
  instruction. A slot on the `uio` pin itself shows what is really on the line, the other
  side included, but through the synchroniser: the third instruction after the change is
  the first to see it.

## Host port

SPI mode 0, MSB first, on `ui_in[0]` = CSn, `ui_in[1]` = SCK, `ui_in[2]` = MOSI,
`uo_out[3]` = MISO. These are the pins the RP2350's SPI0 can reach on the Tiny Tapeout demo
board (GP17, GP18, GP19, GP36); check this against your board revision before relying on it.

A frame is: command byte, address byte, then 16-bit words. SCK at most clk/8 (the fastest
tested).

| Command bit | Meaning |
|---|---|
| 7 | 1 = write, 0 = read |
| 4 | broadcast: a memory write goes to the same word of all four engines |
| 3:1 | address bits 10:8 (memory space) |
| 0 | address space: 0 = memory, 1 = registers |

**Memory space.** The address is `{engine[1:0], word[8:0]}`: engine 1's word 5 is
`1 << 9 | 5`. Addresses auto-increment, also from one engine's last word into the next
engine's first. Any engine's memory can be written or read at any time, also while the engine
runs; each word costs that engine two clocks (and a read fetches one word ahead, so a read of
n words costs n + 1 accesses). A program that exchanges data with the host this way gives the
host 512 words per engine instead of a 16-byte FIFO: `fw/eth_tx.s` takes its frame like that.

**Register space.** Addresses do not auto-increment, so one frame can stream many bytes into
or out of a FIFO. A FIFO read pops the byte only when the host clocks the last bit of its
16-bit word; a frame abandoned part-way through a word leaves the byte in the FIFO. From the
falling SCK edge that puts the word's first bit on MISO until then, that byte is reserved for
the host: the next engine's `take` finds the FIFO empty for that long, so the host and an
engine that both read one FIFO never get the same byte and none is lost. On one
clock, a full FIFO that is popped does not also accept a push, and a byte pushed into an
empty FIFO cannot be popped on that same clock: either side simply sees the FIFO's state as
of the previous clock.

### Registers (space 1)

Engine `e` lives at `e * 16 + n`:

| n | Name | Bits |
|---|---|---|
| 0 | CTRL | write: `[0]` run, `[1]` reset, `[2]` single step, `[3]` clear LATE. read: `[0]` run, `[1]` reset, `[4]` LATE, `[5]` C, `[15:7]` pc |
| 1 | ENTRY | `[8:0]` start address, loaded while in reset |
| 2 | PERIOD | 16-bit bit period minus one |
| 3 | PRESC | `[7:0]` engine clock = clk / (PRESC + 1); `[15:8]` FRAC, the fraction of the period in 1/256 clocks |
| 4 | INSEL | `[4:0]` in0, `[9:5]` in1, `[14:10]` in2 source |
| 5 | INSEL2 | `[4:0]` in3 source, `[11:8]` open-drain slots, `[15:12]` reset level of the outputs |
| 6 | FIFO | write: push a byte to the engine. read: `[15]` valid, `[7:0]` byte from the engine |
| 7 | FSTAT | `[4:0]` bytes waiting for the engine (0-16), `[12:8]` bytes waiting for the host (0-16), `[14]` the host wrote to a full FIFO and the byte was lost, `[15]` the engine's non-blocking `push` found the FIFO full and the byte was lost. Bits 14 and 15 stay set until the host writes a 1 to them |
| 8-11 | R0-R3 | read only |
| 12 | T | read only |
| 13 | IO | read only: `[3:0]` outputs, `[7:4]` directions, `[11:8]` inputs |
| 14 | LINK | read only: `[8:0]` the return address of the last `call` |

Input sources: 0-7 `ui_in`, 8-15 `uio`, 16-23 `uo_out` as driven, 24-31 flags.

Global:

| Address | Name | Bits |
|---|---|---|
| 0x40 + k | PINMAP k | k = 0-7 `uo_out`, 8-15 `uio`. `[0]` enable, `[2:1]` engine, `[4:3]` slot, `[5]` level when disabled (`uo_out` only), `[6]` invert |
| 0x50 | FLAGS | the 8 shared flags |
| 0x51 | ID | 0x4C32 ("L2") |
| 0x52 | PINS | `[7:0]` `ui_in`, `[15:8]` `uio`, after the synchronisers |

### Bring-up and debug

The host can hold any engine in reset, single-step it, and read its pc, registers, timer,
return address, flag and pin state, and every word of its memory. Engines power up in reset
with every user pin released, so a chip that has not been programmed drives nothing but zeros
on `uo_out`. The memories power up with unknown contents; nothing reads them until the host
has loaded a program and released an engine.

## Numbers

| | |
|---|---|
| Memory | 4 x 512 words of 16 bits, one SRAM macro of 236.8 x 191.34 um per engine (0.18 mm2 together) |
| Logic | see `README.md` (Yosys estimate from `syn/run.sh`, and the figures of the layout run) |
| Clock target | 40 MHz (`CLOCK_PERIOD` 25 ns in `src/config.json`) |
| Fastest tick | clk/2 (PERIOD = 1): UART up to clk/2 baud, SPI SCK up to clk/4, 10BASE-T half bits at 40 MHz |
| Input latency | 2 clocks (synchroniser) |

The clock is limited by one loop: the memory puts the instruction out (6.25 ns after the
clock edge at the slow corner), the engine decodes and executes it and chooses the next
address, and the address has to be at the memory before the next edge.

## Known limits

* 512 words per engine for program and data together, and one level of `call`. The USB
  device logic fills 510 of its engine's 512 words.
* The memory macros are IHP's and have not been used on a Tiny Tapeout shuttle before this
  one; Tiny Tapeout's own example for them says so. Their power connection follows that
  example.
* A load or store takes two clocks (one engine clock on a prescaled engine), and a host
  access to a memory takes two clocks from its engine. Code between two `@` has to allow for
  both.
* The host FIFOs are 16 bytes deep and the host port moves at most one byte per 128 clocks.
  A byte written to a full FIFO is lost, and so is one a non-blocking `push` finds no room
  for; both set a bit in `FSTAT`. There is no interrupt: the host polls.
* `take` reaches only the engine before this one, and a byte goes to whoever asks first, the
  host or the next engine. While the host reads a byte of a FIFO (16 SCK periods), the next
  engine cannot take from that FIFO.
* The fraction of the period does nothing at `PERIOD` = 0xFFFF.
* Edges shorter than one engine clock, or that occur while the engine runs other
  instructions, are not seen. While an engine is stopped its edge history is frozen, so a
  pin that changed in the meantime looks like an edge to the first `wait` after restart.
* SPI: SCK reaches clk/4. For reads, the path from the SCK pad through the peripheral to the
  MISO pad must take less than PERIOD clocks in modes 0 and 2 and PERIOD - 1 in modes 1 and 3
  (the firmware samples as late as the two-clock synchroniser allows). On a real board that
  usually means clk/6 or slower.
* The UART receiver needs PERIOD >= 4 (5 clocks per bit).
* The host port expects well-formed frames; SCK at clk/8 is the fastest tested, so leave margin
  on real hardware. Minimum frame timing, in chip clocks at the chip's pins: CS low 2 clocks
  before the first SCK edge, low for 2 clocks after the last rising SCK edge, high for 3
  clocks between frames (`test_host_frame_timing` runs every combination). A host that is not
  synchronous to the chip clock should add a clock to each. A write whose CS rises with the
  last SCK edge is lost.
* A read from an empty FIFO returns 0 with bit 15 clear, and a byte written to an engine held
  in reset is dropped (the FIFOs are held empty in reset) without setting the overflow bit.
