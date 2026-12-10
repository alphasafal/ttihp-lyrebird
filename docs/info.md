<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->

## How it works

Lyrebird is a protocol emulator. It contains four small processors ("engines") that share one
128-word program memory. Each engine can read pins, write pins and keep time, so a wire
protocol such as UART, SPI or I2C is a short program rather than fixed hardware, and new
protocols can be added after the chip is made.

Every instruction takes exactly one clock. An instruction marked `@` is pinned to the engine's
bit timer: it runs on the timer tick and nowhere else, so the code between two pinned
instructions can branch freely without moving an edge. Receivers re-phase the timer from an
input edge with one instruction (clock recovery in firmware). If a program is too slow for the
bit period it was given, a sticky LATE flag records it.

Any engine output can be routed to any output pin and any engine input can listen to any pin,
to any output, or to one of eight shared flags. Outputs can be push-pull, open-drain or
inverted (for differential pairs).

A host loads programs, configures the engines, exchanges data through small FIFOs and can
single-step and inspect every engine over an SPI port.

Full documentation: `docs/architecture.md` (design and register map) and `docs/isa.md`
(instruction set and assembler) in the repository.

## How to test

1. Reset the chip (`rst_n` low for a few clocks) and supply a clock (33 MHz is the design target, met at every corner after layout; see the repository README).
2. Talk to the host port: SPI mode 0, MSB first, `ui[0]` = CSn, `ui[1]` = SCK, `ui[2]` = MOSI,
   `uo[3]` = MISO, SCK at most clk/8. A frame is a command byte (bit 7 = write, bit 0 = 1 for
   registers, 0 for program memory), an address byte, then 16-bit words.
3. Read register 0x51: it returns 0x4C59 ("LY").
4. Load a program, for example the UART transmitter (`python3 tools/lyre-as fw/uart_tx.s` prints the
   words), into program memory from address 0.
5. Configure engine 0: PERIOD (register 2) = clk/baud - 1, e.g. 285 for 115200 baud at
   33 MHz; INSEL2 (register 5) = 0x1000 so the output idles high; PINMAP 4 (register 0x44)
   = 0x01 to put engine 0 slot 0 on `uo[4]`; CTRL (register 0) = 1 to run.
6. Write bytes to register 6 (the FIFO): they appear on `uo[4]` as 8N1 UART frames.

The repository's `test/test.py` does exactly this in simulation, and the same for UART
receive, SPI in all four modes and I2C.

## External hardware

None for UART and SPI at 3.3 V. I2C and other open-drain buses need pull-up resistors on the
bidirectional pins used (for example 4.7 kOhm to 3.3 V). Differential or higher-voltage
protocols need a transceiver or level shifter on a Pmod.
