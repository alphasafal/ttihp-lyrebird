![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# Lyrebird: a time-triggered protocol emulator

An entry for the [Jane Street Protocol Emulator ASIC Competition](https://blog.janestreet.com/protocol-emulator-asic-competition/),
built on the Tiny Tapeout IHP template (IHP 130 nm CMOS5L, 8x4 tiles).

A lyrebird imitates any sound it hears. This chip imitates any wire protocol it is given:
four small processors read pins, write pins and keep time, so UART, SPI, I2C, a USB keyboard
and whatever comes next are programs, loaded after fabrication.

**The idea.** Any instruction can be pinned to the engine's bit timer with `@`: it waits for
the timer to reach zero, runs, and reloads it. Pinned instructions in a row therefore run
exactly one bit period apart, and the code between them is free to branch, compute and read
memory without moving an edge. A receiver re-phases the same timer from an input edge.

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

That is a complete UART transmitter. On the golden model it is bit-exact from 200,000 clocks
per bit down to 2.

Three things check whether a program keeps up: the assembler bounds the code between pinned
instructions, a sticky LATE flag in the chip records a miss, and a proof shows the timer rule
holds for every program. All three have the same limit, stated here because it matters: they
cover a *chain* of pinned instructions. A blocking FIFO access or a `wait` ends the chain, so
the first pinned instruction after one is not checked, and a receiver that waits for "an edge
or the tick" gets a bit spacing that depends on the instructions after the wait (the
assembler prints it; `docs/architecture.md`, "Deadlines").

**What is built around it.**

* **A memory per engine.** Each engine has 512 words of SRAM for its program and its data:
  tables, packet buffers, variables, `call` and `ret`. The memory has one port, so a load or
  store takes two clocks, and in the second one nothing executes but time still passes: data
  access cannot move an edge either.
* **Periods with a fraction.** A period is a whole number of clocks plus n/256. Low-speed USB
  is 26.67 clocks per bit at 40 MHz, and every edge still lands within one clock of the
  ideal grid.
* **Engines as stages.** An engine can `take` the bytes the engine before it pushes, and all
  four share eight flags. A protocol too big for one loop becomes a pipeline in which every
  stage keeps its own time: the USB device is a receiver, a CRC checker, the device logic and
  a transmitter.
* **A host port that sees everything.** Over SPI the host loads programs, reads and writes
  any engine's memory while it runs, single-steps an engine and reads its registers, timer
  and pins.

**Prior art.** The structure is that of the RP2040's PIO: four small sequencers, FIFOs to a
host, shared flags, a shift with a side action on a second pin. The timing mechanism is the
*deadline instruction* of Ip and Edwards (2006), later used in the PRET processors, and close
to XMOS timed ports and the Propeller's `waitcnt`. What this design adds is small: the
deadline is a one-bit prefix on any instruction, a miss sets a flag, the assembler bounds
each chain, and the rule is proved on the RTL. Unlike PIO, an engine is a small computer
(four registers, an ALU, a CRC step, its own memory, calls), so bit stuffing, CRCs, bus
arbitration and a USB device's descriptors live on the chip. The price is code size: the
same simple protocols take 2 to 5 times more words here than PIO instructions (UART transmit
8 against 4, WS2812 8 against 4, I2C controller 62 against about 22 with help from the CPU),
and an engine has four pins each way.

Timing is measured on the wires, not assumed. Here is the I2C controller in Fast mode, every
interval checked against the I2C specification's minimum by the test suite
(`tools/wave_i2c.py` draws it from the simulation):

![I2C Fast-mode transfer with measured START hold, SCL low, SCL high and STOP setup](docs/img/i2c_fast_mode.svg)

## Status (December 24, 2026)

**The hardware in this repository passes the Tiny Tapeout flow.** Layout run 13 built
commit `5e549cc`, and nothing under `src/` or in `info.yaml` has changed since. Runs 14 and
15 are that same hardware built again, with the tests written in the meantime run on the
netlist. [Run 15](https://github.com/alphasafal/ttihp-lyrebird/actions/runs/51458705720)
built `main`.

| Check | Result (runs 13 to 15, December 23 and 24) |
|---|---|
| GDS | passed each time: 8x4 tiles, four SRAM macros and about 24,600 cells; detailed routing ends with 0 violations; no setup or hold violation at any corner for the 40 MHz target; power grid connected with nothing shorted, LVS matches. **Antennas: clean in run 13 only.** Runs 14 and 15 end with three nets in the final antenna check, two of them over the limit (3.5 and 2.0 times); the flow reports that and does not stop |
| Precheck | passed each time |
| Gate-level test on the hardened netlist | passed each time: the cocotb suite on the netlist, with the foundry's cell models and IHP's model of the memory. 27 tests in run 13, 29 in run 14 (SWD, the CAN receiver and four same-clock cases added), 30 in run 15 (JTAG added). Three of those tests compare the RTL with the golden model through internal signals and return at once on a netlist, so 24, 26 and 27 tests really exercise it. The simulation is functional: it has no delays |

Between runs 13 and 14 the Tiny Tapeout action moved from LibreLane 3.1.0rc1 to the 3.1.0
release. The hardware passes under both, and runs 14 and 15, made with the same tools, agree
in every figure their logs give.

This is the second version of the hardware. The first (128 words of flip-flop memory shared
by the engines, 33 MHz) passed the flow on December 9 and 10 and is kept on the `v1` branch.
The second took five layout runs: one did not route, three routed and were stopped by the
flow's power grid check, and the fifth passed, as have the two repeats since. What each run showed is in
`docs/verification.md`, "Layout runs".

**Not yet on hardware**: no FPGA board and no silicon has run this design.

**Reviewed on December 24, and found wanting in places.** Five independent reviewers, each
told to find reasons not to select this entry, found two bugs in the hardware (both in
corners: a period of 65,535 clocks with a fraction, and a FIFO read by the host and by the
next engine at once), a hole in the timing proof, errors in the USB, CAN, I2C and SWD
programs that the tests share with the device models, defects in the assembler, and two
wrong statements on this page (the antenna result and the gate-level count above, now
corrected). None of it is fixed yet except the statements. The list is in
`docs/verification.md`, "Review of December 24". See also `docs/ROADMAP.md`.

| | |
|---|---|
| Engines | 4, running concurrently, each with 512 words of SRAM for program and data |
| Protocols shipped | UART, SPI, I2C, 1-Wire, WS2812, PS/2 keyboard receive, a Manchester line code, JTAG, Serial Wire Debug and CAN receive with acknowledge, with SPI and I2C in both roles; a low-speed USB keyboard; a 10BASE-T transmitter. 23 programs; see the table below. All in simulation |
| Stretch goals | **Low-speed USB: a complete device** in simulation, enumerated by a host model. **10 Mbit Ethernet: transmit only.** Neither has met real hardware. See "Low-speed USB" and "10BASE-T" |
| Written for the first version after its freeze | 11 more programs by a reviewer who was given the documents and not the authors' help, on the golden model: CAN transmit with arbitration, LIN with automatic baud rate, JTAG, DHT22, I2S, an 8-bit parallel bus and others; see `after_freeze/`. They run unchanged on this version |
| Four at once | four engines on four different programs: UART TX + UART RX + SPI controller + I2C controller; WS2812 + 1-Wire + SPI target + PS/2 |
| Tests | 36 firmware tests on the golden model against device models; 30 RTL tests with the golden model in lock-step on every clock (about 2.7 million clocks a run); 217 coverage bins; 88 bugs planted in the RTL (87 caught, none missed, one that simulation cannot show) and 32 in three programs (all caught); a proof of the timing rule for every program (the review found a corner it misses); a proof that the Hardcaml engine, one module of four, is the same circuit as the Verilog engine. Results and what they do not show: `docs/verification.md` |
| On an FPGA | builds for a Tang Nano 20K: 44% of its logic, timing met at the board's 27 MHz and at 40.5 MHz from its PLL (27 clocks per USB bit), with a guide for first demos including the USB keyboard; not yet run on a board |
| Size | 2,208 flip-flops; after layout 24,633 cells, 0.37 mm2 of standard cells and 0.18 mm2 of memory macros in a 1.21 mm2 core |
| Speed | 40 MHz target, met at every corner after layout. The post-layout maximum is 51.5 MHz at the slow corner (1.08 V, 125 C) and 82 MHz at the typical corner (1.2 V, 25 C) |

## Protocols

Every one of these is a program for the same four engines of this chip. (The first version of
the hardware could hold neither the USB device nor the Ethernet transmitter; that is why
this second version exists.)
Each is tested against a separate model of the device on the other end of the wire, in
simulation (golden model and RTL); none has been tried with a real device yet. Rates are for
a 40 MHz chip clock; the tests count in clocks.

| Program | Role | Words | Tested |
|---|---|---|---|
| `fw/uart_tx.s` | UART transmitter, 8N1 | 8 | every bit exact to the clock, from 200,000 clocks per bit (200 baud) to 2 (clk/2) |
| `fw/uart_rx.s` | UART receiver, 8N1 | 16 | samples mid-bit; framing errors dropped; an overrun drops the byte and sets flag 7. Takes a sender 2% fast or slow from 16 clocks per bit (2.5 Mbaud), 1.5% fast at 8 (5 Mbaud), back to back; from 5 clocks per bit with an idle bit between frames |
| `fw/spi_cpha0.s`, `fw/spi_cpha1.s` | SPI controller, modes 0-3 | 14, 12 | SCK up to clk/4. For reads the path SCK pad, peripheral, MISO pad must take less than PERIOD clocks in modes 0 and 2 (25 ns at clk/4, 50 ns at clk/6) and PERIOD - 1 in modes 1 and 3 |
| `fw/spi_target.s` | SPI target (peripheral), mode 0 | 20 | SCK half period down to 8 clocks (2.5 MHz); MISO changes only while SCK is low |
| `fw/i2c_ctrl.s` | I2C controller | 62 | Standard mode (99 kHz) and Fast mode (357 kHz) with every START, STOP, SCL low and SCL high interval measured against the specification minimums, also with clock stretching; repeated start, NAK |
| `fw/i2c_target.s` | I2C target (peripheral), 7-bit address | 55 | ignores other addresses; sees START and STOP in both directions; NAKs a byte when its FIFO is full; SCL half period down to 8 clocks |
| `fw/onewire.s` | 1-Wire controller | 34 | reset/presence, write and read slots, empty bus |
| `fw/ws2812.s` | WS2812 / NeoPixel LED driver | 8 | pulse widths decoded, every bit exactly 3 ticks; PERIOD 16 (0.43 / 0.85 us high) fits the original WS2812B; newer parts such as the WS2812B-V5 want a 0 pulse under 0.38 us and a reset pause over 280 us, e.g. PERIOD 12 (0.33 / 0.65 us); check the part's datasheet |
| `fw/ps2_rx.s` | PS/2 keyboard receiver (device to host only) | 23 | parity and framing errors dropped |
| `fw/manchester_tx.s` | Manchester (IEEE 802.3) transmitter | 10 | every edge on the half-bit grid |
| `fw/manchester_rx.s` | Manchester receiver with clock recovery in firmware | 34 | transmitter bit period 10% shorter to 30% longer than nominal |
| `fw/usb_rx.s`, `fw/usb_crc.s`, `fw/usb_dev.s`, `fw/usb_tx.s` | **low-speed USB device** (a HID keyboard), one program per engine | 73, 21, 487, 63 | see below |
| `fw/eth_tx.s` | **10BASE-T transmitter** on two engines | 129 | see below |
| `fw/swd.s` | Serial Wire Debug host (the debugger's side of ARM's two-wire protocol) | 128 | line reset and the JTAG-to-SWD sequence, reads and writes with turnaround and parity, against a debug-port model that checks every bit it is sent: DPIDR, power-up, a posted read through the access port, WAIT, FAULT, wrong parity, an empty line. SWCLK at 2 MHz with PERIOD 9 |
| `fw/jtag.s` | JTAG host: TMS and TDI out, TDO in, up to eight bits per command | 12 | against a TAP model that checks setup and hold of TMS and TDI: reset, IDCODE, an instruction scan, a data register written and read back, BYPASS. TCK up to clk/6 (6.7 MHz); at clk/4 TDO arrives a bit late, and the test shows that too |
| `fw/can_rx.s` | **CAN receiver that acknowledges**, on three engines running one image | 192 | see below |
| `fw/two_line_rx.s` | a two-line pulse receiver (one line pulses for a 0, the other for a 1) | 8 | all 256 byte values with pulses and gaps of random length, 6 to 30 clocks |
| `fw/crc16.s` | CRC-16/USB with the `lfsr` instruction | 17 | check value 0xB4C8 |
| `fw/turnaround.s` | bidirectional pin drive / release | 17 | read-back after each change |

### Low-speed USB

The four engines together are a USB device. Engine 0 follows the bus: it recovers the bit
clock from the edges, undoes NRZI and bit stuffing and passes on bytes. Engine 3 checks the
CRC16 of every packet from the bits engine 0 publishes on two flags. Engine 1 is the device:
address and endpoint matching with CRC5, the control transfers of enumeration, the HID
requests, DATA0/DATA1 toggling, an interrupt endpoint that sends the 8-byte reports the host
port delivers. Engine 2 transmits: SYNC, stuffing, CRC16, end of packet, both lines switching
on the same clock.

A host model (`tools/lyre/usb.py`, written against the USB 2.0 specification, sharing no code
with the firmware) enumerates it: bus reset, device descriptor, SET_ADDRESS, the
configuration, HID and string descriptors, SET_CONFIGURATION, then key reports. It checks
that every answer starts 2 to 7.5 bit times after the host's packet, is well formed and sits
on the bit grid. Also tested: a host 1.5% off frequency with 2 clocks (50 ns) of jitter on
every edge, a lost ACK (the report is repeated with the same toggle), corrupted packets
(ignored), packets for other devices (ignored), an unknown request (STALL), a bus reset in
mid-session. The enumeration and the key reports also run on the RTL, in lock-step with the
golden model.

One transaction as the simulation saw it, the host asking for a key report
(`tools/wave_usb.py` draws it):

![A USB transaction: the host's IN packet, the chip's DATA0 answer 2.3 bit times later, the host's ACK](docs/img/usb_key_report.svg)

What this is not: it has not met a real host. The receiver's tolerance is known only for the
jitter the model generates, the full-speed and high-speed parts of the specification do not
apply, suspend and remote wake-up are not implemented, and the pins need the usual 1.5 kOhm
pull-up on D- and 3.3 V signalling outside the chip.

### 10BASE-T

`fw/eth_tx.s` sends Ethernet frames: one engine reads the frame from its memory and feeds
bytes, the next puts them on the pair as Manchester code at 10 Mbit/s (a half bit every two
clocks), with preamble, start byte, the end-of-frame pulse, the gap between frames and a
link pulse every 16 ms. A receiver model (`EthMon`) checks every half bit, the frame check
sequence and the pulse timing, for frames of 64 to 718 bytes, one of them a UDP packet. A
frame can be at most 766 bytes (what is left of the engine's 512 words), not the full 1,518.

What this is not: there is no receiver. At 40 MHz a bit is four clocks, which leaves no room
to tell a mid-bit edge from an edge between bits when the sender's clock differs, so receive
would need a faster clock than this design closes timing at. The output needs a 10BASE-T
transformer and resistors, and a 40 MHz oscillator within 100 ppm.

### CAN

`fw/can_rx.s` receives classic CAN and acknowledges it. One image runs on three engines from
three entry points. The first follows the bus: it takes its bit clock from the start of
frame, moves it on every edge towards dominant, samples each bit, removes the stuff bits and
publishes the rest on two flags. The second runs the CRC-15 on those bits. The third puts
the frame together in its memory (11-bit and 29-bit identifiers, remote frames), and if the
CRC is right it drives the acknowledge slot and then hands the whole frame to the host.
Frames with a wrong CRC, a dominant bit after the CRC or six equal bits are not acknowledged
and are counted in two memory words the host can read. The bit rate is two words of the
image, written by the host, so the same image serves 125 kbit/s to 1 Mbit/s.

One frame as the simulation saw it (`tools/wave_can.py` draws it):

![A CAN frame: the bus, the receiver's sample points with two stuff bits removed, and the chip's acknowledge in its slot](docs/img/can_frame.svg)

A node model that builds its own frames and checks the bus (`CanSender`) sends 40 frames back
to back at 500 kbit/s: each is acknowledged in its slot to the clock, and the chip pulls the
line at no other time. Also tested: senders whose bits are 2% shorter or 3% longer than the
receiver expects (2.5% and 3.5% fail), 125 and 250 kbit/s, 1 Mbit/s with senders 1% off, a
stuff bit after the CRC, glitches on an idle bus, and a host that
stops reading (frames that cannot be stored are not acknowledged, and nothing is torn).
Twenty deliberately broken versions of the program each fail a test (`test/break_fw.py`, which
does the same to the JTAG and SWD programs; the first tries found three places where a
dropped byte went unnoticed, and the test was extended). A short run is also on the RTL in lock-step.

With the fourth engine running the UART transmitter, fed by `take` instead of by the host,
the chip is a CAN-to-serial monitor: frames in at 500 kbit/s, records out at 1 Mbaud, and the
host does nothing after loading the programs (`test_can_to_uart_gateway_without_a_host`).

What this is not: a complete node. It sends no error or overload frames; a frame is handed
to the host once it is acknowledged, so one that its sender repeats because of an error in
the last seven bits arrives twice; and the transmitter
(`after_freeze/can_tx.s`: stuffing, CRC, arbitration, acknowledge check, written for the
first version) has not been joined with it; together the receiver would acknowledge the
chip's own frames. It has met no transceiver and no other controller.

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

All of it in simulation, against models written by the same author as the firmware.

## Limits

* **Memory**: 512 words per engine for program and data, one level of `call`. The USB device
  logic fills 487 of its 512 words.
* **Host path**: FIFOs are 16 bytes deep; the host port moves at most one byte per 128
  clocks and has no interrupt. A byte that does not fit is lost and sets a bit the host can
  read. A host access to an engine's memory takes two clocks from that engine.
* **Pins**: four inputs and four outputs per engine; an 8-bit bus takes three engines.
* **Rates**: outputs toggle at up to clk/2; anything read back is limited to about clk/6.
  Inputs pass a two-clock synchroniser and edges are seen only while an engine waits for
  them.
* **Receivers**: the UART, USB and CAN receivers are tested with a sender that is off
  frequency (figures above). The other receivers (SPI target, I2C target, PS/2, 1-Wire) are
  tested with ideal senders only.
* **Evidence**: everything here is simulation. The device models were written by the same
  author as the firmware; an independent check of the first version found protocol errors
  they miss (`docs/verification.md`).
* **The memories** are IHP's SRAM macros. Tiny Tapeout's own example for them says they are
  not yet proven in silicon on this process; an entry without them (the first version of
  this design, 128 words of flip-flops) is kept on the `v1` branch.

## How it was built

The competition asks entrants to say how AI tools were used. That account, with who did what
and how the result was reviewed, is in `docs/verification.md`, "AI usage".

## Try it

```sh
pip install -r test/requirements.txt          # cocotb, pytest
sudo apt-get install iverilog                 # RTL simulator

python3 test/test_model.py                    # firmware on the golden model, about 6 minutes
cd test && make -B && cd ..                   # RTL in lock-step with the golden model, ~13 min
python3 test/break_fw.py                      # 32 broken versions of three programs must fail, 3 min
python3 test/mutate.py                        # mutation testing of the RTL, about 2 hours on one core
sh formal/run.sh                              # proofs (needs yosys, yosys-smtbmc, z3), about an hour
sh formal/equiv.sh                            # the Hardcaml engine equals the Verilog one, 2 minutes
python3 tools/lyre-as fw/i2c_ctrl.s           # assemble: listing and deadline report
sh syn/run.sh <sg13cmos5l typ .lib> 7 4       # area estimate (needs yosys and the IHP PDK)
```

## Where things are

| Path | What |
|---|---|
| `docs/architecture.md` | the design, the host port, the register map, known limits |
| `docs/isa.md` | instruction set and assembler reference |
| `docs/verification.md` | how it is verified, results, layout runs, what is not verified, AI usage |
| `docs/ROADMAP.md` | open problems and what is left to do |
| `src/` | RTL (about 800 lines of Verilog), layout configuration, the macro abstract |
| `tools/lyre/` | assembler with deadline analysis, golden model, device models (UART, SPI, I2C, USB host, Ethernet receiver, ...) |
| `fw/` | protocol firmware |
| `test/` | cocotb tests, model-only tests, mutation testing |
| `formal/` | proofs |
| `hardcaml/` | the engine (one module of four, a third of the RTL) written again in Hardcaml, with a proof that it is the same circuit as the Verilog engine. The Verilog is what is fabricated |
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
