![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# Lyrebird: a time-triggered protocol emulator

An entry for the [Jane Street Protocol Emulator ASIC Competition](https://blog.janestreet.com/protocol-emulator-asic-competition/),
built on the Tiny Tapeout IHP template (IHP 130 nm CMOS5L, 8x4 tiles).

A lyrebird imitates any sound it hears. This chip imitates any wire protocol it is given:
four small processors read pins, write pins and keep time, so UART, SPI, I2C, a USB keyboard
and whatever comes next are programs, loaded after fabrication.

## In five minutes

```sh
python3 demo.py                      # needs only Python 3; about ten seconds
```

prints three things from the chip's golden model (the executable specification the RTL is
compared with): the 8-word UART transmitter below as a waveform; a USB keyboard, which is
four programs on the four engines, being enumerated by a model of a PC's host controller;
and a 24-word program that knows no protocol at all, which writes down when a pin moved and
moves another pin the same way, clock for clock.

```sh
python3 tools/lyre-as fw/uart_tx.s   # the listing, and what the assembler can say about its timing
python3 test/judge.py                # decoders nobody here wrote (sigrok) read nine protocols off the pins; 25 s, needs sigrok-cli
sh formal/run.sh host                # one of the proofs, with 19 wrong designs it must reject; 2 min, needs yosys, yosys-abc and z3
```

To write a protocol: `docs/first-protocol.md` takes you from an empty file to a waveform
that somebody else's decoder reads, with two examples that run in a second each
(`examples/`). `docs/isa.md` is the whole instruction set in one file, `fw/` has 24 programs
to start from, and `after_freeze/` has eleven more that a reviewer wrote from the documents
alone. A new program is tested the way the others are: against a model of the device at the
other end of the wire (`tools/lyre/models.py`, `test/test_model.py`), then on the RTL with
the golden model in lock-step (`test/test.py`).

What has been checked, by what, and what has not: `docs/verification.md`. Nothing here has
run on hardware yet: every result on this page is from simulation or from the layout flow.

## The idea

Any instruction can be pinned to the engine's bit timer with `@`: it waits for the timer to
reach zero, runs, and reloads it. Pinned instructions in a row therefore run exactly one bit
period apart, and the code between them is free to branch, compute and read memory without
moving an edge. A receiver re-phases the same timer from an input edge.

```
        drv   0
loop:   pull  r0              ; wait for a byte from the host
      @ clr   0               ; start bit, on the tick
        ldi   r1, 8
bit:  @ sho   r0, lsb, 0      ; one data bit per tick
        djnz  r1, bit
      @ set   0               ; stop bit
        jmp   loop
```

That is a complete UART transmitter. On the golden model it is exact to the clock from
200,000 clocks per bit down to 2.

Because the timing is in the program text, it can be checked. The assembler bounds the code
between pinned instructions; a sticky LATE flag in the chip records a miss; and a proof
shows, for every program, that the engine does what the documents say on every clock, the
timer rule included. All three have the same limit: they cover a *chain* of pinned
instructions. A blocking FIFO access or a `wait` ends the chain, the first pinned
instruction after one is not checked, and a receiver that takes its time from an input edge
still counts instructions in places (`docs/architecture.md`, "Deadlines"). For inputs the
assembler says how long a program is away between two waits, which is how fast its inputs
may change; the chip has no flag for an edge nobody was waiting for.

## What it makes possible

**A protocol too big for one loop becomes a pipeline of small programs, each keeping its own
time.** An engine can `take` the bytes the engine before it pushes, and all four share
eight flags. The low-speed USB keyboard is built that way: one engine follows the bus
(clock recovery, NRZI, bit stuffing), one checks CRC16, one is the device (addresses,
control transfers, descriptors, the data toggle), one transmits. The CAN receiver is one
image on three engines; with a UART transmitter on the fourth, fed by `take`, the chip is a
CAN-to-serial monitor that needs no host once it is loaded.

What else is around the engines:

* **A memory per engine.** 512 words of SRAM for program and data: tables, packet buffers,
  variables, `call` and `ret`. A load or store takes two clocks, and in the second nothing
  executes but time still passes: data access cannot move an edge either.
* **Periods with a fraction.** A period is a whole number of clocks plus n/256. Low-speed USB
  is 26.67 clocks per bit at 40 MHz, and every edge still lands within one clock of the
  ideal grid.
* **A host port that sees everything.** Over SPI the host loads programs, reads and writes
  any engine's memory while it runs, single-steps an engine and reads its registers, timer
  and pins.

**Prior art, and what is and is not new.** The structure is that of the RP2040's PIO: four
small sequencers, FIFOs to a host, shared flags, a shift with a side action on a second pin.
The timing mechanism is the *deadline instruction* of Ip and Edwards (2006), later used in
the PRET processors, and close to XMOS timed ports and the Propeller's `waitcnt`. Checking
it is not new either: [FlexPRET](https://www2.eecs.berkeley.edu/Pubs/TechRpts/2015/EECS-2015-181.html)
has an instruction that raises an exception when a deadline expires, and XMOS's
[timing analyzer](https://www.xmos.ai/download/XMOS-Timing-Analyzer-Whitepaper(1_1).pdf)
times every path between two points of a program, takes loop counts from the user and
reports each requirement as met or not, which the assembler here cannot: it does not count
loops. Other entries in this competition record a wire and play it back, and one checks a
program's timing on the chip and refuses to start it. What this design adds is the
combination, kept small: the deadline is a one-bit prefix on any instruction, a miss sets a
flag, the assembler bounds each chain, the rule is proved on the RTL, and an engine is a
small computer (four registers, an ALU, a CRC step, its own memory, calls), so bit stuffing,
CRCs, bus arbitration and a USB device's descriptors live on the chip. The price is code
size: the same simple protocols take 2 to 5 times more words here than PIO instructions
(UART transmit 8 against 4, WS2812 8 against 4, I2C controller 63 against about 22 with help
from the CPU), and an engine has four pins each way.

Timing is measured on the wires, not assumed. Here is the I2C controller in Fast mode, every
interval checked against the I2C specification's minimum by the test suite
(`tools/wave_i2c.py` draws it from the simulation):

![I2C Fast-mode transfer with measured START hold, SCL low, SCL high and STOP setup](docs/img/i2c_fast_mode.svg)

## How it was checked

| | |
|---|---|
| A golden model | `tools/lyre/sim.py` is the specification in executable form. The RTL is compared with it on every clock of every test (about 2.7 million clocks a run) |
| Firmware against device models | 44 tests on the model: each protocol against a model of the other end of the wire that measures what it is sent |
| Written by others | six protocols that are not in `fw/` (an NEC infrared remote, a NES controller, DMX512, a Modbus RTU server, MDIO, a USB Power Delivery message with its CRC-32) were written in a trial by three participants who had only the documents, the tools and one example. sigrok's decoders judge all six, and four of the programs were right the first time they ran. The participants were AI agents, not people; `blind_trial/` has their programs, their reports, and the twenty defects in the tools and documents they found |
| Decoders nobody here wrote | the sigrok project's protocol decoders read nine programs' pins and agree (`test/judge.py`) |
| Planted errors | 94 in the RTL: 92 make a test fail, 2 cannot be seen in simulation and the reason is written down. 50 in five programs, the errors a review found among them: all make a test fail |
| Proofs | the engine against a second description written from the documents, for every program, with 89 wrong engines that must be rejected; the host's read of a FIFO the next engine also takes from, for every sequence on the SPI pins, with 19 wrong designs; a UART frame for every byte; the Hardcaml engine equal to the Verilog engine |
| Reviews | four rounds by separate agents told to distrust the documents, the last one told to find reasons not to select this entry. What each found (the last: three errors in the hardware, errors in four programs and two wrong statements on this page) and what became of each finding is kept in `docs/verification.md`, "Reviews" |

The method and its holes are in `docs/verification.md`: the model and the RTL have one
author, so a misreading can be in both; the proofs cover one engine and one path of the host
port, not the chip; and the simulation at gate level has no delays.

## Protocols

Every one of these is a program for the same four engines of this chip. (The first version of
the hardware could hold neither the USB device nor the Ethernet transmitter; that is why
this second version exists.)
Each is tested against a separate model of the device on the other end of the wire, on the
golden model and on the RTL. Rates are for a 40 MHz chip clock; the tests count in clocks.

| Program | Role | Words | Tested |
|---|---|---|---|
| `fw/uart_tx.s` | UART transmitter, 8N1 | 8 | every bit exact to the clock, from 200,000 clocks per bit (200 baud) to 2 (clk/2) |
| `fw/uart_rx.s` | UART receiver, 8N1 | 16 | samples mid-bit; framing errors dropped; an overrun drops the byte and sets flag 7. Takes a sender 2% fast or slow from 16 clocks per bit (2.5 Mbaud), 1.5% fast at 8 (5 Mbaud), back to back; from 5 clocks per bit with an idle bit between frames |
| `fw/spi_cpha0.s`, `fw/spi_cpha1.s` | SPI controller, modes 0-3 | 14, 12 | SCK up to clk/4. For reads the path SCK pad, peripheral, MISO pad must take less than PERIOD clocks in modes 0 and 2 (25 ns at clk/4, 50 ns at clk/6) and PERIOD - 1 in modes 1 and 3 |
| `fw/spi_target.s` | SPI target (peripheral), mode 0 | 20 | SCK half period down to 8 clocks (2.5 MHz); MISO changes only while SCK is low |
| `fw/i2c_ctrl.s` | I2C controller | 63 | Standard mode (99 kHz) and Fast mode (357 kHz) with every START, STOP, SCL low and SCL high interval measured against the specification minimums, also with clock stretching; repeated start, NAK |
| `fw/i2c_target.s` | I2C target (peripheral), 7-bit address | 55 | ignores other addresses; sees START and STOP in both directions; NAKs a byte when its FIFO is full; SCL half period down to 8 clocks |
| `fw/onewire.s` | 1-Wire controller | 34 | reset/presence, write and read slots, empty bus |
| `fw/ws2812.s` | WS2812 / NeoPixel LED driver | 8 | pulse widths decoded, every bit exactly 3 ticks; PERIOD 16 (0.43 / 0.85 us high) fits the original WS2812B; newer parts such as the WS2812B-V5 want a 0 pulse under 0.38 us and a reset pause over 280 us, e.g. PERIOD 12 (0.33 / 0.65 us); check the part's datasheet |
| `fw/ps2_rx.s` | PS/2 keyboard receiver (device to host only) | 23 | parity and framing errors dropped |
| `fw/manchester_tx.s` | Manchester (IEEE 802.3) transmitter | 10 | every edge on the half-bit grid |
| `fw/manchester_rx.s` | Manchester receiver with clock recovery in firmware | 34 | transmitter bit period 10% shorter to 30% longer than nominal |
| `fw/usb_rx.s`, `fw/usb_crc.s`, `fw/usb_dev.s`, `fw/usb_tx.s` | **low-speed USB device** (a HID keyboard), one program per engine | 75, 21, 510, 63 | below, and `docs/protocols.md` |
| `fw/eth_tx.s` | **10BASE-T transmitter** on two engines | 129 | below, and `docs/protocols.md` |
| `fw/swd.s` | Serial Wire Debug host (the debugger's side of ARM's two-wire protocol) | 128 | line reset and the JTAG-to-SWD sequence, reads and writes with turnaround and parity, against a debug-port model that checks every bit it is sent: DPIDR, power-up, a posted read through the access port, WAIT, FAULT, wrong parity, an empty line. SWCLK at 2 MHz with PERIOD 9 |
| `fw/jtag.s` | JTAG host: TMS and TDI out, TDO in, up to eight bits per command | 12 | against a TAP model that checks setup and hold of TMS and TDI: reset, IDCODE, an instruction scan, a data register written and read back, BYPASS. TCK up to clk/6 (6.7 MHz); at clk/4 TDO arrives a bit late, and the test shows that too |
| `fw/can_rx.s` | **CAN receiver that acknowledges**, on three engines running one image | 200 | below, and `docs/protocols.md` |
| `fw/two_line_rx.s` | a two-line pulse receiver (one line pulses for a 0, the other for a 1) | 8 | all 256 byte values with pulses and gaps of random length, 6 to 30 clocks |
| `fw/crc16.s` | CRC-16/USB with the `lfsr` instruction | 17 | check value 0xB4C8 |
| `fw/turnaround.s` | bidirectional pin drive / release | 17 | read-back after each change |
| `fw/mimic.s` | **no protocol**: writes down when a pin moved, then moves another pin at the same distances; the host can read and change the recording in between | 24 | any distances from 6 to 65,535 engine clocks come back exact to the clock, also with a prescaler; a UART frame it was never told about is read correctly from the replay. On the model only |

Six more protocols were written by the participants of a trial who had only the documents
(`blind_trial/`), one engine each, each judged by a decoder of the sigrok project: an NEC
infrared remote control (52 words), a NES game controller as the console sees it (16), a
DMX512 transmitter that sends a full universe from the engine's memory (40), a Modbus RTU
server with its CRC-16 and exceptions (240 with its registers), an MDIO controller (66), and
a USB Power Delivery GoodCRC message in biphase mark code with 4b5b symbols and a CRC-32
computed by the engine (165 with its tables). They run on the golden model only.

### The three large ones

`docs/protocols.md` describes them; in short:

* **Low-speed USB.** The four engines together are a HID keyboard: one follows the bus
  (clock recovery, NRZI, bit stuffing), one checks CRC16, one is the device, one transmits.
  A model of a host controller enumerates it and polls key reports, with a host 1.5% off
  frequency, jitter, lines that do not switch together, lost and foreign ACKs, corrupted
  packets and a bus reset in mid-session; every answer starts 2 to 7.5 bit times after the
  host's packet. The sigrok project's USB decoder reads a whole session without an error.

  ![A USB transaction: the host's IN packet, the chip's DATA0 answer 2.4 bit times later, the host's ACK](docs/img/usb_key_report.svg)

* **10BASE-T, transmit only.** Two engines send Ethernet frames of 64 to 718 bytes as
  Manchester code at 10 Mbit/s with preamble, frame check sequence and link pulses; a
  receiver model checks every half bit. There is no receiver: at 40 MHz a bit is four
  clocks, too few to follow a sender with another clock.
* **CAN, receive with acknowledge.** One image on three engines: the first follows the bus
  and removes stuff bits, the second runs the CRC-15, the third assembles the frame and
  drives the acknowledge slot, exact to the clock, at 125 kbit/s to 1 Mbit/s, at 500 kbit/s
  also for senders whose bits are 2% shorter to 3% longer. With a UART transmitter on the fourth engine the chip is a
  CAN-to-serial monitor without a host. It is not a complete node: no error frames, and the
  transmitter written for the first version is not joined with it.

  ![A CAN frame: the bus, the receiver's sample points with two stuff bits removed, and the chip's acknowledge in its slot](docs/img/can_frame.svg)

### The competition's list

| Named on the competition page | Here | How far |
|---|---|---|
| UART, SPI, I2C (required) | `fw/uart_*.s`, `fw/spi_*.s`, `fw/i2c_*.s` | both directions; SPI and I2C in both roles |
| Low-speed USB (stretch) | `fw/usb_*.s` | a complete device, enumerated by a host model |
| 10 Mbit Ethernet (stretch) | `fw/eth_tx.s` | transmit only |
| JTAG | `fw/jtag.s` | the host's side: TMS and TDI out, TDO in; walking the TAP states is left to the host computer |
| SWD | `fw/swd.s` | the debugger's side, against a debug-port model |
| PS/2 | `fw/ps2_rx.s` | keyboard to host only |
| CAN | `fw/can_rx.s`, `after_freeze/can_tx.s` | receive with acknowledge; transmit with arbitration; not joined into one node |


## Status (December 24, 2026)

| | |
|---|---|
| Layout | **the hardware in this repository passes the Tiny Tapeout flow**: [run 16](https://github.com/alphasafal/ttihp-lyrebird/actions/runs/51537145340) built commit `347c953`, [run 17](https://github.com/alphasafal/ttihp-lyrebird/actions/runs/51558939919) on `main` repeated it figure for figure, and nothing under `src/` or in `info.yaml` has changed since. 8x4 tiles, four SRAM macros, 25,010 cells; routing ends with 0 violations; no setup or hold violation at any corner for the 40 MHz target (52 MHz at the slow corner, 83 MHz typical); power grid connected, LVS matches; **no antenna violation**, and a step of our own now stops a run that has one. Pins over a slew or capacitance limit remain and are listed; the slowest edges arrive at the memories' data inputs, where the hold and setup checks were then shown to have room to spare without leaning on the macro's tables beyond their range (`docs/verification.md`, "Layout runs") |
| Precheck | passed |
| Gate level | the cocotb suite on the hardened netlist of that run, with the foundry's cell models and IHP's model of the memory: 30 of 30 tests pass. Three of them compare the RTL with the golden model through internal signals and return at once on a netlist, so 27 exercise it. The simulation is functional: it has no delays |
| FPGA | builds for a Tang Nano 20K (42% of its logic, timing met at its 27 MHz; 44% and timing met at 40.5 MHz from its PLL), with a guide for first demos (`fpga/README.md`) and a bring-up plan for the silicon (`docs/bringup.md`). **Not yet run on a board** |
| Size and speed | 2,208 flip-flops; 0.37 mm2 of standard cells and 0.18 mm2 of memory macros in a 1.21 mm2 core; 40 MHz, which is the demo board's 120 MHz divided by 3 |

This is the second version of the hardware. The first (128 words of flip-flop memory shared
by the engines, 33 MHz) could hold neither the USB device nor the Ethernet transmitter; it
passed the flow and is kept on the `v1` branch. The second took eight layout runs: one did
not route, three were stopped by the flow's power grid check, three passed (two of them
with antenna entries that this page wrongly called clean), and the eighth is the one above
(`docs/verification.md`, "Layout runs").

**Reviewed on December 24.** Five reviewers, each told to find reasons not to select this
entry, found three errors in the hardware (all in corners: a period of 65,535 clocks with a
fraction, a FIFO read by the host and by the next engine at once, a single step that meets
a host access), a hole in the timing proof, errors in the USB, CAN and I2C programs that
the tests shared with the device models, defects in the assembler, and two wrong statements
on this page. The hardware was corrected and laid out again, the proof was rewritten
against a second description of the engine, the programs and the assembler were fixed with
tests that fail on the old versions, and decoders from outside now judge nine protocols.
Still open from that review: nothing has run on hardware, no person from outside has
written a protocol for this version (agents have: `blind_trial/`), and the write-up is long. The list, finding by finding, is in
`docs/verification.md`, "Review of December 24"; what is left is in `docs/ROADMAP.md`.

## Limits

* **Memory**: 512 words per engine for program and data, one level of `call`. The USB device
  logic fills 510 of its 512 words.
* **Host path**: FIFOs are 16 bytes deep; the host port moves at most one byte per 128
  clocks and has no interrupt. A byte that does not fit is lost and sets a bit the host can
  read. A host access to an engine's memory takes two clocks from that engine.
* **Pins**: four inputs and four outputs per engine; an 8-bit bus takes three engines.
* **Rates**: outputs toggle at up to clk/2; anything read back is limited to about clk/6.
  Inputs pass a two-clock synchroniser and edges are seen only while an engine waits for
  them.
* **Receivers**: the UART, USB and CAN receivers are tested with a sender that is off
  frequency (figures above). The other receivers (SPI target, I2C target, PS/2, 1-Wire) are
  tested with ideal senders only. A receiver that is too slow for its input fails silently:
  the assembler prints how fast each program's inputs may change (9 clocks for the SPI
  target, which works at 8 and returns wrong bytes at 6), and nothing in the chip checks it.
* **Protocols, in particular**: the SWD host cannot select a target on a multidrop bus or
  wake a dormant one, so an RP2040 is out of reach; the PS/2 receiver does not find its way
  back after a frame that is cut short; the Ethernet transmitter does not listen before it
  sends; the CAN receiver sends no error frames.
* **Evidence**: everything here is simulation. The device models were written by the same
  author as the firmware, and twice now an independent check found protocol errors they
  share (`docs/verification.md`). Since then decoders from the sigrok project judge nine of
  the programs; the rest still have only the author's models.
* **The memories** are IHP's SRAM macros. Tiny Tapeout's own example for them says they are
  not yet proven in silicon on this process; an entry without them (the first version of
  this design, 128 words of flip-flops) is kept on the `v1` branch.

## How it was built

The competition asks entrants to say how AI tools were used. That account, with who did what
and how the result was reviewed, is in `docs/verification.md`, "AI usage".

## Try it

```sh
python3 demo.py                               # ten seconds, needs only Python 3

python3 -m venv .venv && . .venv/bin/activate # if you like
pip install -r test/requirements.txt          # cocotb, pytest
sudo apt-get install iverilog sigrok-cli      # the RTL simulator; the decoders test/judge.py asks

python3 test/test_model.py                    # 44 firmware tests on the golden model, about 8 minutes
python3 test/test_model.py usb                # only the tests with "usb" in their name
python3 test/judge.py                         # sigrok's decoders read nine programs' pins, 25 s
cd test && make -B && cd ..                   # 30 RTL tests in lock-step with the golden model, ~13 min
cd test && make -B COCOTB_TEST_FILTER=usb_device && cd ..   # one of them
python3 test/break_fw.py                      # 50 broken versions of five programs must fail, 10 min
python3 blind_trial/check.py --quick          # six protocols written by others, as they handed them in, 2 min
python3 test/mutate.py                        # 94 errors planted in the RTL, about 2 hours on one core
sh formal/run.sh                              # the proofs (yosys, yosys-abc, z3): engine 5 min, host 2, firmware 35
sh formal/equiv.sh                            # the Hardcaml engine equals the Verilog one, 2 minutes
python3 tools/lyre-as fw/i2c_ctrl.s           # assemble: listing, deadlines, how fast the inputs may change
sh syn/run.sh <sg13cmos5l typ .lib> 7 4       # area estimate (needs yosys and the IHP PDK)
```

## Where things are

| Path | What |
|---|---|
| `docs/architecture.md` | the design, the host port, the register map, known limits |
| `docs/first-protocol.md`, `examples/` | how to write a program and try it on the model, step by step |
| `docs/isa.md` | instruction set and assembler reference |
| `docs/protocols.md` | the USB device, the Ethernet transmitter and the CAN receiver in detail |
| `demo.py` | three scenes on the golden model in ten seconds |
| `docs/verification.md` | how it is verified, results, layout runs, the reviews and what became of their findings, what is not verified, AI usage |
| `docs/bringup.md` | what to do with the first chip: clock, memory test, self-test, first protocols |
| `docs/ROADMAP.md` | open problems and what is left to do |
| `src/` | RTL (about 800 lines of Verilog), layout configuration, the macro abstract |
| `tools/lyre/` | assembler with deadline analysis, golden model, device models (UART, SPI, I2C, USB host, Ethernet receiver, ...) |
| `fw/` | protocol firmware |
| `test/` | cocotb tests (`test.py`), model-only tests (`test_model.py`), errors planted in the RTL (`mutate.py`) and in programs (`break_fw.py`), outside decoders as judges (`judge.py`) |
| `formal/` | proofs: the engine against a reference written from the documents, the host's FIFO read, a UART frame, the Hardcaml equivalence; `wrong.py` holds the wrong designs each must reject |
| `hardcaml/` | the engine (one module of four, a third of the RTL) written again in Hardcaml, with a proof that it is the same circuit as the Verilog engine. The Verilog is what is fabricated |
| `blind_trial/` | six protocols written from the documents by participants who had not seen the chip: assignments, programs, reports, and a script that reruns them |
| `after_freeze/` | protocols written for the first version after its hardware was frozen, from the documents alone |
| `fpga/` | Lyrebird on a Tang Nano 20K FPGA board: wrapper, pins, build, first demos |
| `host/lyrebird.py` | MicroPython driver for the Tiny Tapeout demo board: load, run, FIFOs, the USB keyboard, the CAN receiver (not yet tried on hardware) |
| `syn/` | synthesis script for the area estimate |
| `librelane_plugin_*.py`, `odb_stripes.py`, `tools/sram_lef.py` | steps added to the layout flow for the SRAM macros |

## Pins

| Pin | Use |
|---|---|
| `ui[0]`, `ui[1]`, `ui[2]`, `uo[3]` | host port: CSn, SCK, MOSI, MISO (SPI mode 0) |
| `ui[3]`-`ui[7]` | inputs, any engine |
| `uo[0]`-`uo[2]`, `uo[4]`-`uo[7]` | outputs, any engine |
| `uio[0]`-`uio[7]` | bidirectional, any engine; push-pull or open-drain |

By convention the examples use the Tiny Tapeout pinouts: UART RX on `ui[3]`, TX on `uo[4]`;
SPI on `uio[0..3]` (CS, MOSI, MISO, SCK); I2C on `uio[6]` (SCL) and `uio[7]` (SDA); USB D- on
`uio[0]` and D+ on `uio[1]`.

## What is Tiny Tapeout?

Tiny Tapeout is an educational project that makes it easier and cheaper to get digital and
analog designs manufactured on a real chip. To learn more, visit https://tinytapeout.com.

## License

Apache-2.0, see `LICENSE`. `librelane_plugin_sram_pdn.py`, `odb_stripes.py` and
`src/pdn_cfg.tcl` come from Tiny Tapeout's SRAM example (Apache-2.0, with Ken Pettit's work
credited there); `src/macro/` is from the IHP Open PDK (Apache-2.0).
