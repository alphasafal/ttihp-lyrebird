# Lyrebird instruction set

Every instruction is one 16-bit word. An instruction takes one clock, with one exception: a
load or store (`ldm`, `stm`) takes two (one, in an engine that runs on a prescaler: see
"Memory").

```
 15   14..11   10..0
+---+--------+-----------+
| @ | opcode |  operands |
+---+--------+-----------+
```

**Bit 15 is the `@` bit.** An instruction with `@` set waits until the engine's bit timer `T`
is zero, executes on that clock, and reloads `T` with `PERIOD` (except `@ thalf` and `@ tld`,
whose own timer load wins: `PERIOD / 2` and `r`). Two consecutive `@` instructions therefore
run exactly `PERIOD + 1` clocks apart, however much ordinary code runs in between, as long as
the second one is reached, and is ready, by the time `T` reaches zero. A pinned `wait` is
ready only when its event fires, and a pinned blocking `pull`/`push` only when its FIFO allows
it; otherwise the instruction runs as soon as it is ready, late (see "Deadlines" in
`architecture.md`). `T` stops at zero; it does not reload by itself.

Each engine has four 16-bit registers `r0`-`r3`, a 1-bit flag `C`, four input slots
`in0`-`in3`, four output slots `0`-`3` (each with a value and a direction bit), a 9-bit
program counter, a return address `LINK`, the timer `T`, two 16-byte FIFOs to the host, and a
memory of 512 words of its own that holds its program and its data.

## Assembler syntax

```
; comment
.equ NAME, expression        ; constant (integers, + - * // << >> & | ^ ~, earlier names)
label:  mnemonic operands    ; free-running instruction
      @ mnemonic operands    ; pinned to the next timer tick
        .word expr [, expr]  ; raw 16-bit words (constants, a table, a variable): -32768..65535 each
        .org  expression     ; continue at a later address; the words in between are 0
```

A name is a letter or `_` followed by letters, digits and `_`; any such name can be a label
or a constant. `assemble()` returns the words and a dictionary of the names, so a script can
find a variable by its label.

The memory is in two pages of 256 words. `jmp`, `call` and `djnz` reach any address;
the conditional branches (`jz`, `jnz`, `jhi`, `jlo`, `jc`, `jnc`) reach only the page they
are in, and the assembler refuses one that would leave it (use the opposite condition
around a `jmp`).

## Instructions

`r`, `rd`, `rs` are registers. `L` is a label or address. `src` is one of
`in0 in1 in2 in3 tick txne rxnf c` (`tick` = timer is zero, `txne` = host has sent data,
`rxnf` = room in the FIFO to the host, `c` = the C flag).

| Mnemonic | Effect | Op | Operand bits |
|---|---|---|---|
| `nop` | nothing | 0 | `[10:8]=0` |
| `halt` | stop this engine (host restarts it) | 0 | `[10:8]=1` |
| `thalf` | `T = PERIOD / 2` (re-phase: next tick in half a bit, whatever was left of the running period: it replaces, it does not add) | 0 | `[10:8]=2` |
| `tld r` | `T = r` | 0 | `[10:8]=3, [1:0]=r` |
| `pld r` | `PERIOD = r` | 0 | `[10:8]=4, [1:0]=r` |
| `trd r` | `r = T` (measure time) | 0 | `[10:8]=5, [1:0]=r` |
| `inp r` | `r = {in3, in2, in1, in0}` | 0 | `[10:8]=6, [1:0]=r` |
| `clc` / `sec` | `C = 0` / `C = 1` | 0 | `[10:8]=7, [0]=value` |
| `jmp L` | jump | 1 | `[10:9]=0, [8:0]=L` |
| `call L` | `LINK` = address of the next instruction; jump | 1 | `[10:9]=1, [8:0]=L` |
| `ret` | jump to `LINK` | 1 | `[10:9]=2` |
| `jmpr r` | jump to the address in `r` (low 9 bits): jump tables | 1 | `[10:9]=3, [1:0]=r` |
| `djnz r, L` | `r = r - 1`; jump if the result is not zero | 2 | `[10]=L[8], [9:8]=r, [7:0]=L[7:0]` |
| `jz r, L` / `jnz r, L` | jump if `r` is / is not zero (same page) | 3 | `[10]=nz, [9:8]=r, [7:0]=L` |
| `jhi src, L` | jump if `src` is 1 (same page) | 4 | `[10:8]=src, [7:0]=L` |
| `jlo src, L` | jump if `src` is 0 (same page) | 5 | `[10:8]=src, [7:0]=L` |
| `jc L` / `jnc L` | same as `jhi c, L` / `jlo c, L` | 4 / 5 | |
| `ldi r, n` | `r = n` (0..255) | 6 | `[10]=0, [9:8]=r, [7:0]=n` |
| `ldih r, n` | high byte of `r` = n | 6 | `[10]=1, [9:8]=r, [7:0]=n` |
| `ldw r, n` | `r = n` (16 bit; assembles to `ldi` + `ldih`) | 6 | two words |
| `addi r, n` | `r = r + n` (-128..127), C unchanged | 7 | `[10]=0, [9:8]=r, [7:0]=n` |
| `cmpi r, n` | `C = (r == n)` (0..255) | 7 | `[10]=1, [9:8]=r, [7:0]=n` |
| `mov rd, rs` | `rd = rs` | 8 | `[9:8]=rd, [7:4]=0, [1:0]=rs` |
| `add rd, rs` | `rd = rd + rs`, C = carry | 8 | `[7:4]=1` |
| `sub rd, rs` | `rd = rd - rs`, C = borrow | 8 | `[7:4]=2` |
| `and` / `or` / `xor rd, rs` | bitwise | 8 | `[7:4]=3 / 4 / 5` |
| `shl rd[, rs]` | `rd = rs << 1`, C = bit shifted out | 8 | `[7:4]=6` |
| `shr rd[, rs]` | `rd = rs >> 1`, C = bit shifted out | 8 | `[7:4]=7` |
| `lfsr rd, rs` | one CRC / LFSR step: `rd = (rd >> 1) ^ (rs if rd[0] ^ C else 0)` | 8 | `[7:4]=8` |
| `swap rd[, rs]` | `rd` = `rs` with its bytes swapped | 8 | `[7:4]=9` |
| `not rd[, rs]` | `rd = ~rs` | 8 | `[7:4]=10` |
| `cmp rd, rs` | `C = (rd == rs)` | 8 | `[7:4]=11` |
| `cmplt rd, rs` | `C = (rd < rs)`, unsigned | 8 | `[7:4]=12` |
| `wait evA[, evB]` | block until event A or event B; `C = 1` if only B fired | 9 | `[9:5]=evA, [4:0]=evB` |
| `set k` / `clr k` / `tgl k` | output slot k = 1 / 0 / toggled | 10 | see `outm`, `tglm` |
| `drv k` / `rel k` | drive / release (high-Z) slot k | 10 | see `dirm` |
| `outm mask, val` | output slots in `mask` = `val` | 10 | `[9:8]=0, [7:4]=mask, [3:0]=val` |
| `dirm mask, val` | direction bits in `mask` = `val` (1 = drive) | 10 | `[9:8]=1` |
| `tglm mask` | toggle the output slots in `mask` | 10 | `[9:8]=2` |
| `outr mask, r` | output slots in `mask` = low bits of `r` | 10 | `[9:8]=3, [1:0]=r` |
| `sho r, msb\|lsb, k [, w16][, ns][, set\|clr\|tgl j]` | shift one bit of `r` out to slot k | 11 | below |
| `shi r, msb\|lsb, k [, w16][, ns][, set\|clr\|tgl j]` | shift input slot k into `r` | 12 | below |
| `tst k` | `C` = input slot k (a `shi` with `ns`) | 12 | |
| `pull r [, nb]` | `r` = next byte from the host, 0 to 255 (the high byte of `r` is cleared); blocks unless `nb` | 13 | `[10]=0, [9:8]=r, [1]=0, [0]=nb` |
| `take r [, nb]` | `r` = next byte the engine before this one pushed; blocks unless `nb` | 13 | `[10]=0, [9:8]=r, [1]=1, [0]=nb` |
| `push r [, nb]` | put the low byte of `r` in the output FIFO; blocks unless `nb` | 13 | `[10]=1, [9:8]=r, [0]=nb` |
| `clrf n` / `setf n` / `tglf n` | clear / set / toggle shared flag n (0..7) | 14 | `[9:8]=0/1/2, [2:0]=n` |
| `ldm rd, [ra]` / `ldm rd, [ra]+` | `rd` = memory word at the address in `ra`; with `+`, `ra = ra + 1` | 15 | `[10]=0, [9:8]=rd, [4]=+, [1:0]=ra` |
| `stm rs, [ra]` / `stm rs, [ra]+` | memory word at the address in `ra` = `rs`; with `+`, `ra = ra + 1` | 15 | `[10]=1, [9:8]=rs, [4]=+, [1:0]=ra` |

`pull`, `take` and `push` set `C = 1` when a byte moved and `C = 0` when the non-blocking form
found the FIFO empty / full. A non-blocking `push` that finds the FIFO full loses its byte and
sets the engine's overflow bit in `FSTAT`.

### Memory (`ldm`, `stm`)

Program and data share the engine's 512 words: a table, a packet buffer or a variable is a
`.word` next to the code, and a program can write to any word, its own instructions included.
Addresses are the low 9 bits of the address register.

The memory has one port, so a load or store takes two clocks: one for the access, and one in
which the memory reads the next instruction again. In that second clock nothing executes, but
time passes: the timer counts and a tick can come due. `ldm` delivers its word at the end of
the second clock. Count a load or store as two instructions when you fit code between two `@`
(the assembler does).

The second clock is a clock of the chip, not of the engine. An engine on a prescaler
(`PRESC` > 0) has chip clocks to spare between its own, the memory's second clock is one of
them, and a load or store costs that engine one engine clock instead of two. The assembler
counts two in either case, which is on the safe side.

```
        ldi   r1, table       ; r1 = address of the table
        ldm   r0, [r1]+       ; r0 = table[0], r1 moves on
        ...
table:  .word 0x1234
        .word 0x5678
```

### Calls

`call L` remembers the address after itself in `LINK` and `ret` jumps there. There is one
`LINK` and no stack: a subroutine that calls another must save the first return address
itself (the host can read `LINK`, a program cannot, so in practice subroutines are one level
deep). `jmpr r` jumps to a computed address, which is how a dispatch table is written.

### Engine to engine (`take`)

The four engines form a ring: engine 1 can `take` the bytes engine 0 pushes, engine 2 those
of engine 1, engine 3 those of engine 2, and engine 0 those of engine 3. The bytes come out
of the same 16-byte output FIFO the host reads, so a byte goes to whoever asks for it first,
and to nobody else: a byte is the host's from the moment its read is shown that byte, and
until that read ends the next engine finds the FIFO empty. A program whose output feeds the
next engine is normally not read by the host as well, but it can be (to watch a pipeline, for
instance) and no byte is lost or delivered twice. This makes
the engines stages of a pipeline: one receives bits, the next checks or converts bytes, the
third sends (`fw/usb_*.s`, `fw/eth_tx.s`).

### Events (`wait`)

An event is `src.type` with type `lo`, `hi`, `fall` or `rise`, for example `in0.fall` or
`tick.hi`. Encoding: `{src[2:0], type[1:0]}`. An edge is the pin differing from its value one
engine clock earlier, so it is seen only if the engine is at the `wait` on that clock. If both events fire on the same
clock, A wins and `C = 0`. Every `wait` writes `C`, including the one-event form (which
leaves `C = 0`), so test a flag *before* waiting if the branch needs it. A clock in which the
engine sits out a load, a store or a host access to its memory does not count as "one engine
clock earlier": an edge that falls in it is seen on the next clock.

```
        wait  in0.fall             ; one event
        wait  in1.rise, tick.hi    ; edge, or timeout when the timer expires (C = 1 on timeout)
```

### Outputs and open drain

Each output slot has a value and a direction bit. How they reach a pad depends on the pin map
(`docs/architecture.md`):

* **push-pull** (`OD` bit 0): the pad drives the value when the direction bit is 1 and is
  high-impedance when it is 0. `drv k` / `rel k` switch between the two.
* **open drain** (`OD` bit 1): the pad pulls low when the value is 0 and is released
  (high-impedance) when it is 1. The direction bit is ignored, so use `set k` to release
  and `clr k` to pull low; `rel k` does not release an open-drain slot whose value is 0.

### Shifts (`sho`, `shi`)

Operand bits: `[10]` direction (1 = msb first), `[9:8]` register, `[7]` w16, `[6]` ns,
`[5:4]` data slot, `[3:2]` side action (0 none, 1 clr, 2 set, 3 tgl), `[1:0]` side slot.

* `sho` puts one bit of `r` on output slot k and shifts `r` by one. `lsb`: the bit is `r[0]`
  and `r` shifts right. `msb`: the bit is `r[7]` (or `r[15]` with `w16`) and `r` shifts left.
* `shi` shifts input slot k into `r`. `msb`: `r` shifts left, the bit enters at bit 0. `lsb`:
  the low byte shifts right and the bit enters at bit 7, the high byte staying as it is
  (with `w16`: all 16 bits, at bit 15).
* `sho` and `shi ..., msb` always shift all 16 bits of `r`; `w16` only chooses which bit
  `sho ..., msb` puts out. So `sho r, lsb` sends two bytes from one word, the low one first.
* `ns` = no shift: only drive the pin (`sho`) or only sample into `C` (`shi`).
* The side action changes a second output slot on the same clock: this is how a clock edge
  and a data bit are produced together.
* Both set `C` to the bit that moved.

Full-duplex SPI needs one register: `sho ..., ns` presents `r[7]`, then `shi ..., msb` shifts
the reply in at the bottom while the next bit moves up to `r[7]`.

## Details

Behaviour the sections above leave open. The golden model defines it and the RTL matches.

* The program counter wraps from 511 to 0. A conditional branch in the last word of page 0
  (address 255) still targets page 0.
* `ldm rd, [ra]+` with `rd` = `ra`: the loaded word wins. `ret` before any `call` jumps to 0.
* A load or store with `@` waits for the tick like any pinned instruction; the access then
  takes its two clocks. A pinned instruction that comes due in the second clock of a load or
  store runs one clock late, and `LATE` records it if it is on a chain.
* The host can read and write an engine's memory while the engine runs. Each word costs the
  engine two clocks, in which time passes but nothing executes (`docs/architecture.md`,
  "Host port").
* `C` is written by `add`, `sub`, `shl`, `shr`, the compares, `clc`/`sec`, `tst`, `sho`/`shi`,
  `pull`/`take`/`push` and every `wait`. Everything else leaves it alone: loads, moves, logic,
  `addi`, `swap`, pin instructions, branches, and `lfsr`, which reads `C` and keeps it.
* Operand bits the table does not name are ignored, and an encoding it does not list (opcode
  8 with `[7:4]` above 12, opcode 14 with `[9:8]` = 3) does nothing.
* `@ pld r` reloads the timer with the old `PERIOD`; the new one counts from the next `@`.
  The same holds for a host write to `PERIOD` on the clock of an `@`.
* `pull r, nb` on an empty FIFO leaves `r` unchanged (and `C = 0`).
* `thalf` loads `PERIOD / 2` rounded down. `PERIOD = 0` is legal: every engine clock is a tick.
* In `sho`/`shi` with a side action on the data slot, the side action wins; `tgl` toggles the
  old value.
* Flags: if engines set and clear one flag on the same clock, set wins; set or clear together
  with toggle gives the value 0 for `setf` + `tglf` and 1 for `clrf` + `tglf`.
* A host write to `CTRL` replaces the run and reset bits as written; there is no
  read-modify-write. A single step is one engine clock, always: the timer moves by one. A
  load or store needs one step: its second clock, in which nothing executes, passes by itself
  before the next step can come. A step that comes due on a clock in which the host has the
  engine's memory waits for the next engine clock, and no time passes for the engine while it
  waits.
* An open-drain slot mapped to a `uo_out` pin (which cannot be released) drives high when
  its value is 1.
* Words of memory that were never written are undefined on the chip (an SRAM powers up with
  anything in it). The model reads them as 0, which is `nop`; load every word a program can
  reach or read.
* The timer and the edge history stand still while an engine is stopped.

## Easy to get wrong

Found by those who wrote programs from this document alone (a reviewer on December 24, and
the three participants of the trial in `blind_trial/`); none of it was said here before.

* **Addresses above 127.** `addi r, n` takes -128..127, so `addi r1, table` fails to assemble
  once the table is past word 127. Load the address (`ldi r, table` up to 255, `ldw` beyond)
  and `add`.
* **Measuring a time.** The timer only counts down, so a width is what is missing from a
  known start value. A pulse on `in0`, in clocks (3 or more; with a prescaler, in engine
  clocks):

  ```
          ldw   r1, 0xFFFF
          wait  in0.rise
          tld   r1              ; count down from 65535 from here
          wait  in0.fall
          trd   r0              ; what is left
          not   r0              ; 65535 - that
          addi  r0, 1           ; r0 = the width of the pulse
  ```

  (`fw/manchester_rx.s` and the receivers that follow a sender's clock use the same idea
  with `thalf` and `tld`.) A width above 65,535 clocks needs a prescaler.
* **A pin's value and its direction are two instructions.** `outm`/`set`/`clr` change values,
  `dirm`/`drv`/`rel` directions; there is no instruction that does both, so releasing a
  push-pull pin and changing its value takes two clocks. A line that is only ever pulled low
  or let go should be an open-drain slot: then `set` and `clr` are the whole of it.
* **A record of several bytes is not one thing.** `push` puts one byte into the FIFO and
  waits for room for that one byte. A program cannot ask whether five bytes fit, so a host
  that reads slowly sees a record arrive in pieces, and a program that must not block in
  the middle of a record has to check `rxnf` before every byte and decide what to do with
  the rest (`fw/can_rx.s` waits; `fw/uart_rx.s` drops and sets a flag).
* **Inputs that are faster than the program.** A `wait` sees an edge only on the clock of
  the edge. If the program is somewhere else, the edge is gone, the next `wait` waits for
  the one after, and no flag is set: a receiver that is too slow for its input fails
  silently. `tools/lyre-as` prints, for every program, how long it can be away between two
  waits ("inputs: ... may change every N clocks"); keep the input slower than that. Where a
  loop or a pinned instruction on the way leaves no such bound, it prints the least the
  program is away instead: an edge that comes sooner than that is certainly lost.
  The remedy, where the protocol allows it, is to wait for the level and not for the edge:
  `wait in0.lo` still finds a start bit that began while the program was busy, `wait
  in0.fall` does not.
* **`thalf` replaces, it does not add.** It sets the timer to half a period from now,
  whatever was left of the running one. Half a bit more *after* a full one is `@ nop` and
  then `thalf`, not `thalf` alone.
* **`pull` clears the high byte** of its register: what you kept there is gone.
* **Long times.** One tick is at most 65,536 engine clocks. Count ticks in a loop of `@ nop`
  and `djnz` (it keeps the grid and the LATE check), or slow the engine down with the
  prescaler.

## What blocks, and for how long

| Instruction | Waits for |
|---|---|
| any instruction with `@` | the timer `T` to reach zero |
| `wait` | one of its two events |
| `pull` / `take` / `push` without `nb` | a byte from the host / from the engine before / room in the output FIFO |

Everything else completes in the clock it starts (`ldm` and `stm` in two). An engine with a prescaler
(`PRESC = n`) sees one engine clock every `n + 1` chip clocks; all of the above is then in
engine clocks.

## Fractional periods

`PERIOD` counts whole clocks. `FRAC` (the high byte of the `PRESC` register) adds a fraction
in 1/256 of a clock: every pinned instruction adds `FRAC` to an 8-bit accumulator, and when
it overflows that period is one clock longer. The average period is `PERIOD + 1 + FRAC/256`
clocks, with no edge more than one clock from the ideal grid. Low-speed USB at 40 MHz is
26.67 clocks per bit: `PERIOD` 25, `FRAC` 171. `thalf` and `tld` do not use the fraction, and
the longest period, `PERIOD` = 0xFFFF (65,536 clocks), is never lengthened: the timer has 16
bits.

## Examples

UART transmitter, complete (8 words):

```
        drv   0
loop:   pull  r0              ; wait for a byte
      @ clr   0               ; start bit
        ldi   r1, 8
bit:  @ sho   r0, lsb, 0      ; one data bit per tick
        djnz  r1, bit
      @ set   0               ; stop bit
        jmp   loop
```

UART receiver with mid-bit sampling and an overrun flag (16 words): see `fw/uart_rx.s`.
SPI controller in all four modes (14 and 12 words): `fw/spi_cpha0.s`, `fw/spi_cpha1.s`.
Bidirectional pin turnaround (17 words): `fw/turnaround.s`.
I2C controller with clock stretching (63 words): `fw/i2c_ctrl.s`.
SPI target (20 words), I2C target (55), 1-Wire controller (34), WS2812 LED driver (8), PS/2
receiver (23), Manchester transmitter (10) and clock-recovering receiver (34):
`fw/spi_target.s`, `fw/i2c_target.s`, `fw/onewire.s`, `fw/ws2812.s`, `fw/ps2_rx.s`,
`fw/manchester_tx.s`, `fw/manchester_rx.s`.
A low-speed USB keyboard on all four engines (75 + 510 + 63 + 21 words): `fw/usb_rx.s`,
`fw/usb_dev.s`, `fw/usb_tx.s`, `fw/usb_crc.s`. A 10BASE-T transmitter on two (129 words):
`fw/eth_tx.s`. A Serial Wire Debug host (128 words): `fw/swd.s`. A JTAG host (12 words):
`fw/jtag.s`. A CAN receiver that
acknowledges, on three engines running one image (200 words): `fw/can_rx.s`. A program
that records a wire and plays it back (24 words): `fw/mimic.s`.

CRC-16 (USB polynomial, reflected 0xA001) over the bits being shifted in, one instruction per
bit on top of the receive loop:

```
        ldw   r3, 0xA001
        ldw   r2, 0xFFFF      ; CRC register
bit:  @ shi   r0, lsb, 0      ; C = received bit
        lfsr  r2, r3          ; CRC step with that bit
        djnz  r1, bit
```
