# First power-up

Nothing here has been done on hardware: no FPGA board and no silicon has run this design.
This page is the plan for the day one does, in the order that tells most about a chip that
does not work. Every step is a call in `host/lyrebird.py`, and `test/test_quickstart.py` runs
each of them against the golden model, so the plan is at least free of slips.

## 1. Clock: 40 MHz, or slower

The demo board's RP2350 makes the project clock from 120 MHz divided by a whole number
(the competition's FAQ; 60 MHz measured there). For this design:

| Divider | Clock | |
|---|---|---|
| 2 | 60 MHz | **too fast**: the layout's slowest corner (1.08 V, 125 C) reaches 52.2 MHz |
| 3 | 40 MHz | what the firmware in `fw/` is written for; the duty cycle is one third to two thirds |
| 4, 5, 6 | 30, 24, 20 MHz | every program works; the driver takes the clock as a parameter and scales `PERIOD` |

An uneven duty cycle does no harm in the logic: it uses the rising edge only. The four
memories are IHP's macros and have a minimum clock pulse width of their own; at 120 MHz / 3
the shorter phase is 8.3 ns. If a memory misbehaves at 40 MHz and not at 30 (step 3 tells),
that is the first thing to suspect.

Low-speed USB needs 26.67 clocks per bit, which the fraction of the period gives at 40 MHz
(`PERIOD` 25 and 23, `FRAC` 171). At 30 MHz a bit is 20 clocks exactly and at 24 MHz 16;
the tests run it at 40 and 40.5 MHz only.

## 2. Is anything there

```python
import lyrebird
ly = lyrebird.Lyrebird(clock_hz=40_000_000)     # selects the project, starts the clock, resets, reads the ID
```

The constructor reads the ID register over the host port and expects 0x4C32. After reset the
chip drives zeros on `uo_out`, releases all `uio` pins and holds the four engines in reset,
whatever the memories contain (they power up with anything in them, and nothing reads them
until an engine is released).

The host port is SPI mode 0 on `ui_in[0..2]` and `uo_out[3]`. The driver uses 1 MHz. The
fastest SCK tested is clk/8, and only in simulation without delays: MISO changes up to three
clocks after SCK falls (two for the synchroniser, one for the port), then has to cross the
pad and the board, so stay well below clk/8 on a real board.

## 3. The memories

```python
ly.memtest()            # {} when all 4 x 512 words are good; a third of a second of bus time at 1 MHz
```

This comes before any program, because every program lives in a memory, and because these
macros have not been on a Tiny Tapeout shuttle before. It writes four patterns into all four
memories through the host port and reads them back: all zeros, all ones, alternating
0xAAAA/0x5555, and each word's own address with the engine number above it. The last one
finds an address line that is stuck or shorted and a write that lands in more than one
memory. The result names the engine, the word, and what was written and read.

If one memory is bad, that engine is lost and the other three are not: every engine has a
macro of its own, and a program can be loaded into any of them. There is no second place for
programs: the macros' test pins are tied off, and there are no fuses or ROM.

## 4. An engine, a timer, two FIFOs and a pin, with no wires

```python
tx = lyrebird.read_hex("uart_tx.hex"); rx = lyrebird.read_hex("uart_rx.hex")
ly.selftest(tx, rx)     # b'Lyrebird\x00\xffU\xaa'
```

Engine 0 runs the UART transmitter on `uo_out[4]`; engine 1 runs the receiver with its input
taken from that same pin inside the chip (input sources 16 to 23 are the chip's own
`uo_out`). Twelve bytes go in through one FIFO and come back through another. A scope on
`uo_out[4]` shows 16 clocks per bit.

`ly.status(e)` reads an engine's program counter, registers, `LATE` and carry at any time;
`CTRL` bit 2 single-steps a stopped engine.

## 5. Wires

`fpga/README.md` has the wiring for the first demos (a UART to a PC, an RGB LED, an I2C
EEPROM, the USB keyboard); they are the same on the demo board, with the board's pin names.
Two notes that simulation cannot check:

* **Outputs are not aligned with each other to better than a clock.** Every pin comes from a
  flip-flop through the pin map (a multiplexer), the Tiny Tapeout multiplexer and a pad. The
  timing analysis of the layout constrains outputs only generically; the delay from clock to
  pad and the skew between two pads have not been measured or simulated. Protocols whose
  two lines must switch together (USB's D+ and D-) rely on the two paths being alike.
* **Inputs pass a two-stage synchroniser**, so every input is seen two clocks late and an
  edge may be seen one clock earlier or later than its neighbour's. The USB receiver takes
  150 ns of skew between its lines; the other receivers sample in the middle of a bit.

## What to report

For each step: the clock, the supply, and what came back. `ly.memtest()` and
`ly.selftest()` print nothing and return values; paste those. If step 2 fails, check the
project select, the clock and the reset before suspecting the chip.
