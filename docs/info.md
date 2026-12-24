<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->

## How it works

Lyrebird is a protocol emulator. It contains four small processors ("engines"), each with a
512-word memory of its own for program and data. Each engine can read pins, write pins and
keep time, so a wire protocol such as UART, SPI or I2C is a program rather than fixed
hardware, and new protocols can be added after the chip is made.

An instruction marked `@` is pinned to the engine's bit timer: it runs on the timer tick and
nowhere else, so the code between two pinned instructions can branch, compute and read
memory without moving an edge. Receivers re-phase the timer from an input edge with one
instruction (clock recovery in firmware). The bit period can have a fraction of a clock. If
a program is too slow for the bit period it was given, a sticky LATE flag records it.

Any engine output can be routed to any output pin and any engine input can listen to any pin,
to any output, or to one of eight shared flags. Outputs can be push-pull, open-drain or
inverted (for differential pairs). An engine can take the bytes the engine before it
produces, so the four can work as the stages of one protocol: the repository has a low-speed
USB keyboard built that way, a 10BASE-T transmitter, and a CAN receiver that acknowledges
what it receives.

A host loads programs, configures the engines, exchanges data through FIFOs or through the
engines' memories, and can single-step and inspect every engine over an SPI port.

Full documentation: `docs/architecture.md` (design and register map) and `docs/isa.md`
(instruction set and assembler) in the repository.

## How to test

1. Reset the chip (`rst_n` low for a few clocks) and supply a clock (40 MHz is the design
   target; see the repository README for what the layout run achieved).
2. Talk to the host port: SPI mode 0, MSB first, `ui[0]` = CSn, `ui[1]` = SCK, `ui[2]` = MOSI,
   `uo[3]` = MISO, SCK at most clk/8. A frame is a command byte (bit 7 = write, bit 4 = write
   to all four engines' memories, bits 3:1 = address bits 10:8, bit 0 = 1 for registers and
   0 for memory), an address byte, then 16-bit words.
3. Read register 0x51: it returns 0x4C32 ("L2").
4. Load a program, for example the UART transmitter (`python3 tools/lyre-as fw/uart_tx.s`
   prints the words), into engine 0's memory from address 0.
5. Configure engine 0: PERIOD (register 2) = clk/baud - 1, e.g. 346 for 115200 baud at
   40 MHz (and 57 in the high byte of register 3 for the remaining quarter clock); INSEL2
   (register 5) = 0x1000 so the output idles high; PINMAP 4 (register 0x44) = 0x01 to put
   engine 0 slot 0 on `uo[4]`; CTRL (register 0) = 1 to run.
6. Write bytes to register 6 (the FIFO): they appear on `uo[4]` as 8N1 UART frames.

The repository's `test/test.py` does exactly this in simulation, and the same for UART
receive, SPI in all four modes, I2C in both roles, USB, Ethernet, CAN, Serial Wire Debug and
the other protocols.
`host/lyrebird.py` is a MicroPython driver for the demo board's RP2350, and
`docs/bringup.md` gives the order for a first chip: clock, a test of the four memories, a
self-test in which one engine sends UART frames to another, then the first protocols.

## External hardware

None for UART and SPI at 3.3 V. I2C and other open-drain buses need pull-up resistors on the
bidirectional pins used (for example 4.7 kOhm to 3.3 V). Low-speed USB needs a 1.5 kOhm
pull-up from D- to 3.3 V and series resistors; 10BASE-T needs a transformer and its
resistors, and a 40 MHz oscillator within 100 ppm. Other differential or higher-voltage
protocols need a transceiver or level shifter on a Pmod.
