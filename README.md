![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# Lyrebird: a time-triggered protocol emulator

An entry for the [Jane Street Protocol Emulator ASIC Competition](https://blog.janestreet.com/protocol-emulator-asic-competition/),
built on the Tiny Tapeout IHP template (IHP 130 nm CMOS5L, 8x4 tiles).

A lyrebird imitates any sound it hears. This chip imitates any wire protocol it is given:
four small processors read pins, write pins and keep time, so UART, SPI, I2C and whatever
comes next are short programs, loaded after fabrication.

**The idea.** Any instruction can be pinned to the engine's bit timer with `@`: it waits for
the timer to reach zero, runs, and reloads it. Pinned instructions in a row therefore run
exactly one bit period apart, and the code between them is free to branch and compute without
moving an edge. A receiver re-phases the same timer from an input edge.

Three things check whether a program keeps up: the assembler bounds the code between pinned
instructions, a sticky LATE flag in the chip records a miss, and a proof shows the timer rule
holds for every program. All three have the same limit, stated here because it matters: they
cover a *chain* of pinned instructions. A blocking FIFO access or a `wait` ends the chain, so
the first pinned instruction after one is not checked, and a receiver that waits for "an edge
or the tick" gets a bit spacing that depends on the instructions after the wait
(`docs/architecture.md`, "Deadlines").

**Prior art.** The structure is that of the RP2040's PIO: four small sequencers sharing one
program memory, FIFOs to a host, shared flags, a shift with a side action on a second pin.
The timing mechanism is the *deadline instruction* of Ip and Edwards (2006), later used in the
PRET processors, and close to XMOS timed ports and the Propeller's `waitcnt`. What this design
adds is small: the deadline is a one-bit prefix on any instruction, a miss sets a flag, the
assembler bounds each chain, and the rule is proved on the RTL. Unlike PIO, an engine has four
registers, an ALU and a CRC step, so bit stuffing, CRCs and bus arbitration run on the chip.
The price is code size: the same simple protocols take 2 to 5 times more words here than PIO
instructions (UART transmit 8 against 4, WS2812 8 against 4, I2C controller 62 against about
22 with help from the CPU), periods are whole clocks, and an engine has four pins each way.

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
per bit down to 2; on the RTL it is tested at 115200 baud and at clk/16.

Timing is measured on the wires, not assumed. Here is the I2C controller in Fast mode, every
interval checked against the I2C specification's minimum by the test suite
(`tools/wave_i2c.py` draws it from the simulation):

![I2C Fast-mode transfer with measured START hold, SCL low, SCL high and STOP setup](docs/img/i2c_fast_mode.svg)

## Status (December 10, 2026)

**The hardware in this repository passes the Tiny Tapeout flow, twice.**
[Layout run 8](https://github.com/alphasafal/ttihp-lyrebird/actions/runs/48479864125) built commit
`f0679d9` with the firmware and tests of that date. [Run 7](https://github.com/alphasafal/ttihp-lyrebird/actions/runs/48346770505)
had built the same hardware a day earlier (`src/` and `info.yaml` have not changed since
commit `0b7dd66`), and the two runs agree to the last hold buffer.

| Check | Result (run 8, December 10) |
|---|---|
| GDS | passed: 8x4 tiles, 48% utilisation, no setup or hold violation at any corner for the 33 MHz target; routing DRC, Magic DRC and LVS clean |
| Precheck | passed |
| Gate-level test on the hardened netlist | passed: 21 of 21 tests (18 that check pins; three need the golden model, which has nothing to compare with at gate level) |
| 3D viewer | [published](https://alphasafal.github.io/ttihp-lyrebird/) |

It took eight runs: five failed (setup once, hold once, routing three times), an earlier
revision passed as run 3, and runs 7 and 8 passed for this hardware. What each run showed, and how little margin the result has, is in
`docs/verification.md`, "Layout runs". Three rounds of adversarial review found several dozen problems. Those fixed and those still
open are listed in the same file and in `docs/ROADMAP.md`.

**Not yet on hardware**: no FPGA board and no silicon has run this design. See `docs/ROADMAP.md`.

| | |
|---|---|
| Engines | 4, running concurrently, 128 shared program words |
| Protocols shipped | UART, SPI, I2C, 1-Wire, WS2812, PS/2 keyboard receive and a Manchester line code, with SPI and I2C in both roles: 12 programs, plus a CRC-16 and a pin-turnaround example; see the table below. All in simulation |
| Written after the hardware was frozen | 11 more programs by a reviewer who was given the documents and not the authors' help (who the reviewers are: `docs/verification.md`, "AI usage"), on the golden model: low-speed USB bit layer (transmit, and receive with clock recovery, CRC16 check and ACK on chip), CAN transmit with arbitration, LIN with automatic baud rate, JTAG, DHT22, I2S, an 8-bit parallel bus; see `after_freeze/` |
| Not done | No stretch goal is complete. A full USB device does not fit (128 words, 4-byte FIFOs); 10 Mbit/s Ethernet is out of reach at 33 MHz. Nothing has run on hardware. See "Limits" |
| Four at once | four engines on four different programs: UART TX + UART RX + SPI controller + I2C controller in 100 of 128 words; WS2812 + 1-Wire + SPI target + PS/2 in 85 |
| Tests | 21 RTL tests and 22 model tests pass; RTL and golden model compared on every clock (about 1.2 million per run); 171/171 coverage bins; of 54 planted bugs, 16 of them from a reviewer, 52 are caught and 2 have no effect a simulation can see; the timer rule proved for all programs; I2C wire timing checked against the specification; the engine translated to Hardcaml and proved to be the same circuit. What these do not cover is listed in `docs/verification.md` |
| On an FPGA | builds for a Tang Nano 20K (45% of its logic, timing met at 27 MHz) with a guide for first demos; not yet run on a board |
| Size | 16,600 cells, 3,273 flip-flops, 0.40 mm2 of cells (Yosys estimate) = 33% of the 8x4 tile; 48.2% utilisation after layout and hold repair (run 7) |
| Speed | 33 MHz target, met at every corner after layout (run 7). The post-layout maximum is 47.5 MHz at the slow corner (1.08 V, 125 C) and 75 MHz at the typical corner (1.2 V, 25 C) |

## Protocols

Every one of these is a program for the same four engines; none needed a hardware change.
Each is tested against an independent model of the device on the other end of the wire, in
simulation (golden model and RTL); none has been tried with a real device yet. Rates are for a
33 MHz chip clock.

| Program | Role | Words | Tested |
|---|---|---|---|
| `fw/uart_tx.s` | UART transmitter, 8N1 | 8 | every bit exact to the clock, from 200,000 clocks per bit (165 baud at 33 MHz) to 2 (clk/2) |
| `fw/uart_rx.s` | UART receiver, 8N1 | 16 | samples mid-bit; framing errors dropped; an overrun drops the byte and sets flag 7. Takes a sender 2% fast or slow from 16 clocks per bit (2 Mbaud), 1.5% fast at 8 (4.1 Mbaud), back to back; from 5 clocks per bit with an idle bit between frames |
| `fw/spi_cpha0.s`, `fw/spi_cpha1.s` | SPI controller, modes 0-3 | 14, 12 | SCK up to clk/4. For reads the path SCK pad, peripheral, MISO pad must take less than PERIOD clocks in modes 0 and 2 (30 ns at clk/4, 60 ns at clk/6) and PERIOD - 1 in modes 1 and 3 |
| `fw/spi_target.s` | SPI target (peripheral), mode 0 | 20 | SCK half period down to 8 clocks (2 MHz); MISO changes only while SCK is low |
| `fw/i2c_ctrl.s` | I2C controller | 62 | Standard mode (98 kHz) and Fast mode (359 kHz) with every START, STOP, SCL low and SCL high interval measured against the specification minimums, also with clock stretching; repeated start, NAK |
| `fw/i2c_target.s` | I2C target (peripheral), 7-bit address | 55 | ignores other addresses; sees START and STOP in both directions; NAKs a byte when its FIFO is full; to 400 kHz |
| `fw/onewire.s` | 1-Wire controller | 34 | reset/presence, write and read slots, empty bus |
| `fw/ws2812.s` | WS2812 / NeoPixel LED driver | 8 | pulse widths decoded, every bit exactly 3 ticks; PERIOD 13 (0.42 / 0.85 us high) fits the original WS2812B; newer parts such as the WS2812B-V5 want a 0 pulse under 0.38 us and a reset pause over 280 us, e.g. PERIOD 10 (0.33 / 0.67 us); check the part's datasheet |
| `fw/ps2_rx.s` | PS/2 keyboard receiver (device to host only) | 23 | parity and framing errors dropped |
| `fw/manchester_tx.s` | Manchester (IEEE 802.3) transmitter | 10 | every edge on the half-bit grid |
| `fw/manchester_rx.s` | Manchester receiver with clock recovery in firmware | 34 | transmitter bit period 10% shorter to 30% longer than nominal |
| `fw/crc16.s` | CRC-16/USB with the `lfsr` instruction | 17 | check value 0xB4C8 |
| `fw/turnaround.s` | bidirectional pin drive / release | 17 | read-back after each change |

## Limits

* **Program memory**: 128 words shared by four engines, no call and return, no data memory.
* **Host path**: FIFOs are 4 bytes deep; the host port moves at most one byte per 128 clocks,
  has no interrupt and no overflow flag. A byte written to a full FIFO is dropped silently,
  and a receiver whose FIFO is full stalls. Streams longer than 4 bytes need a host that keeps
  pace exactly.
* **Pins**: four inputs and four outputs per engine; an 8-bit bus takes three engines.
* **Rates**: periods are whole clocks (2 Mbaud is 3% off at 33 MHz). Outputs toggle at up to
  clk/2; anything read back is limited to about clk/6. Inputs pass a two-clock synchroniser
  and edges are seen only while an engine waits for them.
* **Receivers**: the UART receiver is tested with a sender that is off frequency (figures
  in the protocol table). The other receivers (SPI target, I2C target, PS/2, 1-Wire) are tested with ideal
  senders only.
* **Stretch goals**: low-speed USB works at the bit layer on the model (above); a device that
  enumerates does not fit. 10BASE-T cannot be generated or received.
* **Evidence**: everything here is simulation. The device models were written by the same
  author as the firmware; an independent check found protocol errors they miss
  (`docs/ROADMAP.md`).

## How it was built

The competition asks entrants to say how AI tools were used. That account, with who did what
and how the result was reviewed, is in `docs/verification.md`, "AI usage".

## Try it

```sh
pip install -r test/requirements.txt          # cocotb, pytest
sudo apt-get install iverilog                 # RTL simulator

python3 test/test_model.py                    # firmware on the golden model, under a minute
cd test && make -B && cd ..                   # RTL in lock-step with the golden model, ~2 min
python3 test/mutate.py                        # mutation testing, ~25 min
sh formal/run.sh                              # proofs (needs yosys, yosys-smtbmc, z3), ~20 min
python3 tools/lyre-as fw/i2c_ctrl.s           # assemble: listing and deadline report
sh syn/run.sh <sg13cmos5l typ .lib> 7 4       # area estimate (needs yosys and the IHP PDK)
```

## Where things are

| Path | What |
|---|---|
| `docs/architecture.md` | the design, the host port, the register map, known limits |
| `docs/isa.md` | instruction set and assembler reference |
| `docs/verification.md` | how it is verified, results, what is not verified, AI usage |
| `hardcaml/` | the engine written again in Hardcaml, with a proof that it is the same circuit |
| `fpga/` | Lyrebird on a Tang Nano 20K FPGA board: wrapper, pins, build, first demos |
| `docs/ROADMAP.md` | open problems and what is left to do |
| `after_freeze/` | protocols written after the hardware freeze, from the documents alone |
| `src/` | RTL (about 650 lines of Verilog) |
| `tools/lyre/` | assembler with deadline analysis, golden model, device models |
| `fw/` | protocol firmware |
| `test/` | cocotb tests, model-only tests, mutation testing |
| `formal/` | proofs |
| `host/lyrebird.py` | MicroPython driver for the Tiny Tapeout demo board (not yet tried on hardware) |
| `syn/` | synthesis script for the area estimate |

## Pins

| Pin | Use |
|---|---|
| `ui[0]`, `ui[1]`, `ui[2]`, `uo[3]` | host port: CSn, SCK, MOSI, MISO (SPI mode 0) |
| `ui[3]`-`ui[7]` | inputs, any engine |
| `uo[0]`-`uo[2]`, `uo[4]`-`uo[7]` | outputs, any engine |
| `uio[0]`-`uio[7]` | bidirectional, any engine; push-pull or open-drain |

By convention the examples use the Tiny Tapeout pinouts: UART RX on `ui[3]`, TX on `uo[4]`;
SPI on `uio[0..3]` (CS, MOSI, MISO, SCK); I2C on `uio[6]` (SCL) and `uio[7]` (SDA).

## What is Tiny Tapeout?

Tiny Tapeout is an educational project that makes it easier and cheaper to get digital and
analog designs manufactured on a real chip. To learn more, visit https://tinytapeout.com.

## License

Apache-2.0, see `LICENSE`.
