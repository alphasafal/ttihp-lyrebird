# Lyrebird instruction set

Every instruction is one 16-bit word and takes exactly one engine clock.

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
`in0`-`in3`, four output slots `0`-`3` (each with a value and a direction bit), a program
counter, the timer `T`, and two 4-byte FIFOs to the host.

## Assembler syntax

```
; comment
.equ NAME, expression        ; constant (integers, + - * // << >> & | ^ ~, earlier names)
label:  mnemonic operands    ; free-running instruction
      @ mnemonic operands    ; pinned to the next timer tick
        .word expression     ; raw 16-bit word
```

## Instructions

`r`, `rd`, `rs` are registers. `L` is a label or address. `src` is one of
`in0 in1 in2 in3 tick txne rxnf c` (`tick` = timer is zero, `txne` = host has sent data,
`rxnf` = room in the FIFO to the host, `c` = the C flag).

| Mnemonic | Effect | Op | Operand bits |
|---|---|---|---|
| `nop` | nothing | 0 | `[10:8]=0` |
| `halt` | stop this engine (host restarts it) | 0 | `[10:8]=1` |
| `thalf` | `T = PERIOD / 2` (re-phase: next tick in half a bit) | 0 | `[10:8]=2` |
| `tld r` | `T = r` | 0 | `[10:8]=3, [1:0]=r` |
| `pld r` | `PERIOD = r` | 0 | `[10:8]=4, [1:0]=r` |
| `trd r` | `r = T` (measure time) | 0 | `[10:8]=5, [1:0]=r` |
| `inp r` | `r = {in3, in2, in1, in0}` | 0 | `[10:8]=6, [1:0]=r` |
| `clc` / `sec` | `C = 0` / `C = 1` | 0 | `[10:8]=7, [0]=value` |
| `jmp L` | jump | 1 | `[7:0]=L` |
| `djnz r, L` | `r = r - 1`; jump if the result is not zero | 2 | `[9:8]=r, [7:0]=L` |
| `jz r, L` / `jnz r, L` | jump if `r` is / is not zero | 3 | `[10]=nz, [9:8]=r, [7:0]=L` |
| `jhi src, L` | jump if `src` is 1 | 4 | `[10:8]=src, [7:0]=L` |
| `jlo src, L` | jump if `src` is 0 | 5 | `[10:8]=src, [7:0]=L` |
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
| `pull r [, nb]` | `r` = next byte from the host; blocks unless `nb` | 13 | `[10]=0, [9:8]=r, [0]=nb` |
| `push r [, nb]` | send the low byte of `r` to the host; blocks unless `nb` | 13 | `[10]=1, [9:8]=r, [0]=nb` |
| `clrf n` / `setf n` / `tglf n` | clear / set / toggle shared flag n (0..7) | 14 | `[9:8]=0/1/2, [2:0]=n` |
| (reserved) | executes as `nop`; do not use | 15 | |

`pull`/`push` set `C = 1` when a byte moved and `C = 0` when the non-blocking form found the
FIFO empty / full.

### Events (`wait`)

An event is `src.type` with type `lo`, `hi`, `fall` or `rise`, for example `in0.fall` or
`tick.hi`. Encoding: `{src[2:0], type[1:0]}`. An edge is the pin differing from its value one
engine clock earlier, so it is seen only if the engine is at the `wait` on that clock. If both events fire on the same
clock, A wins and `C = 0`. Every `wait` writes `C`, including the one-event form (which
leaves `C = 0`), so test a flag *before* waiting if the branch needs it.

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
  the low byte shifts right and the bit enters at bit 7 (with `w16`: all 16 bits, at bit 15).
* `ns` = no shift: only drive the pin (`sho`) or only sample into `C` (`shi`).
* The side action changes a second output slot on the same clock: this is how a clock edge
  and a data bit are produced together.
* Both set `C` to the bit that moved.

Full-duplex SPI needs one register: `sho ..., ns` presents `r[7]`, then `shi ..., msb` shifts
the reply in at the bottom while the next bit moves up to `r[7]`.

## Details

Behaviour the sections above leave open. The golden model defines it and the RTL matches.

* Branch targets are 7 bits; the program counter wraps at 128.
* `C` is written by compares, `tst`, shifts, `lfsr`, `pull`/`push` and every `wait`. Loads,
  moves, pin instructions and branches leave it alone.
* `@ pld r` reloads the timer with the old `PERIOD`; the new one counts from the next `@`.
  The same holds for a host write to `PERIOD` on the clock of an `@`.
* `pull r, nb` on an empty FIFO leaves `r` unchanged (and `C = 0`).
* `thalf` loads `PERIOD / 2` rounded down. `PERIOD = 0` is legal: every engine clock is a tick.
* In `sho`/`shi` with a side action on the data slot, the side action wins; `tgl` toggles the
  old value.
* Flags: if engines set and clear one flag on the same clock, set wins; set or clear together
  with toggle gives the value 0 for `setf` + `tglf` and 1 for `clrf` + `tglf`.
* A host write to `CTRL` replaces the run and reset bits as written; there is no
  read-modify-write. A single step is one engine clock, not one instruction. Program
  read-back needs engine 0 stopped.
* An open-drain slot mapped to a `uo_out` pin (which cannot be released) drives high when
  its value is 1.
* Words of program memory that were never written are undefined on the chip. The model
  reads them as `nop`; load every word a program can reach.
* The timer and the edge history stand still while an engine is stopped.

## What blocks, and for how long

| Instruction | Waits for |
|---|---|
| any instruction with `@` | the timer `T` to reach zero |
| `wait` | one of its two events |
| `pull` / `push` without `nb` | data from / room towards the host |

Everything else always completes in the clock it starts. An engine with a prescaler
(`PRESC = n`) sees one engine clock every `n + 1` chip clocks; all of the above is then in
engine clocks.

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
I2C controller with clock stretching (62 words): `fw/i2c_ctrl.s`.
SPI target (20 words), I2C target (55), 1-Wire controller (34), WS2812 LED driver (8), PS/2
receiver (23), Manchester transmitter (10) and clock-recovering receiver (34):
`fw/spi_target.s`, `fw/i2c_target.s`, `fw/onewire.s`, `fw/ws2812.s`, `fw/ps2_rx.s`,
`fw/manchester_tx.s`, `fw/manchester_rx.s`.

CRC-16 (USB polynomial, reflected 0xA001) over the bits being shifted in, one instruction per
bit on top of the receive loop:

```
        ldw   r3, 0xA001
        ldw   r2, 0xFFFF      ; CRC register
bit:  @ shi   r0, lsb, 0      ; C = received bit
        lfsr  r2, r3          ; CRC step with that bit
        djnz  r1, bit
```
